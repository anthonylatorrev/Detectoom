"""Vista de archivos grandes con filtros y acciones seguras."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from app.core.classifier import category_name
from app.core.models import CATEGORY_NAMES, DeletionItem
from app.core.protection import risk_for_path
from app.ui import icons
from app.ui.delete_flow import confirm_and_delete
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    DataTable,
    Page,
    SectionHeader,
    button,
    label,
)
from app.utils.formatting import format_bytes, format_count, format_datetime
from app.utils.paths import normalize_path
from app.utils.winapi import open_folder, show_properties


class LargeFilesPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Archivos grandes",
            "Localiza los archivos que más espacio consumen y actúa con seguridad.",
            parent=parent,
        )
        self.win = window
        self._items: list[dict] = []
        self._items_by_key: dict[str, dict] = {}
        self._loaded_scan: int | None = None
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._reload)
        self._build()

    def _build(self) -> None:
        self.header.add_action(
            button(" Analizar", kind="Secondary", icon_name="search", callback=self.win.start_scan_dialog)
        )
        filters = QFrame()
        filters.setObjectName("Inset")
        outer = QVBoxLayout(filters)
        outer.setContentsMargins(13, 12, 13, 12)
        outer.setSpacing(10)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por nombre…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _text: self._search_timer.start())
        row.addWidget(self.search_edit, 2)
        self.category_combo = QComboBox()
        self.category_combo.addItem("Todas las categorías", "")
        for key, name in CATEGORY_NAMES.items():
            self.category_combo.addItem(name, key)
        self.category_combo.currentIndexChanged.connect(self._reload)
        row.addWidget(self.category_combo, 1)
        self.min_combo = QComboBox()
        for text, mb in (
            ("Desde 50 MB", 50),
            ("Desde 100 MB", 100),
            ("Desde 250 MB", 250),
            ("Desde 500 MB", 500),
            ("Desde 1 GB", 1024),
            ("Desde 5 GB", 5 * 1024),
            ("Desde 10 GB", 10 * 1024),
        ):
            self.min_combo.addItem(text, mb)
        default_mb = int(self.win.settings.get("large_file_min_mb", 100))
        for index in range(self.min_combo.count()):
            if self.min_combo.itemData(index) == default_mb:
                self.min_combo.setCurrentIndex(index)
                break
        self.min_combo.currentIndexChanged.connect(self._reload)
        row.addWidget(self.min_combo, 1)
        self.date_combo = QComboBox()
        self.date_combo.addItem("Cualquier fecha", 0)
        self.date_combo.addItem("Últimos 30 días", 30)
        self.date_combo.addItem("Últimos 90 días", 90)
        self.date_combo.addItem("Último año", 365)
        self.date_combo.addItem("Más de un año", -365)
        self.date_combo.currentIndexChanged.connect(self._reload)
        row.addWidget(self.date_combo, 1)
        outer.addLayout(row)
        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(8)
        self.location_combo = QComboBox()
        self.location_combo.addItem("Toda la ubicación analizada", "")
        self.location_combo.currentIndexChanged.connect(self._reload)
        row2.addWidget(self.location_combo, 1)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Mayor tamaño", ("size", True))
        self.sort_combo.addItem("Menor tamaño", ("size", False))
        self.sort_combo.addItem("Nombre A-Z", ("name", False))
        self.sort_combo.addItem("Más recientes", ("date", True))
        self.sort_combo.currentIndexChanged.connect(self._reload)
        row2.addWidget(self.sort_combo, 1)
        self.hint_label = label("", "Muted")
        row2.addWidget(self.hint_label, 2)
        outer.addLayout(row2)
        self.body.addWidget(filters)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(8)
        header = SectionHeader("Resultados", "Doble clic para mostrar la carpeta contenedora")
        self.selection_label = label("", "Muted")
        header.add_action(self.selection_label)
        header.add_action(
            button("Mostrar carpeta", kind="Ghost", icon_name="folder", callback=self._open_selected)
        )
        header.add_action(
            button("Enviar a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
        )
        card_layout.addWidget(header)
        self.table = DataTable(["Archivo", "Tamaño", "Categoría", "Ubicación", "Modificado"])
        self.table.set_widths([230, 100, 135, None, 130])
        self.table.setMinimumHeight(420)
        self.table.itemDoubleClicked.connect(self._activate_row)
        self.table.itemSelectionChanged.connect(self._update_selection)
        card_layout.addWidget(self.table, 1)
        self.body.addWidget(card, 1)

    def refresh(self) -> None:
        scan_id = self.win.current_scan_id
        if scan_id != self._loaded_scan:
            self._loaded_scan = scan_id
            self._fill_locations()
        self._reload()

    def _fill_locations(self) -> None:
        current = self.location_combo.currentData()
        self.location_combo.blockSignals(True)
        self.location_combo.clear()
        self.location_combo.addItem("Toda la ubicación analizada", "")
        summary = self.win.current_summary()
        if summary:
            for root in summary.roots:
                root_text = normalize_path(root)
                self.location_combo.addItem(os.path.basename(root_text) or root_text, root_text)
        for index in range(self.location_combo.count()):
            if self.location_combo.itemData(index) == current:
                self.location_combo.setCurrentIndex(index)
                break
        self.location_combo.blockSignals(False)

    def _filters(self) -> dict:
        days = int(self.date_combo.currentData() or 0)
        date_from = time.time() - days * 86400 if days > 0 else None
        date_to = time.time() + days * 86400 if days < 0 else None
        min_mb = int(self.min_combo.currentData() or 100)
        sort_by, descending = self.sort_combo.currentData()
        return {
            "min_size": min_mb * 1024 * 1024,
            "name_filter": self.search_edit.text().strip(),
            "category": str(self.category_combo.currentData() or ""),
            "location_filter": str(self.location_combo.currentData() or ""),
            "date_from": date_from,
            "date_to": date_to,
            "show_hidden": bool(self.win.settings.get("show_hidden", False)),
            "sort_by": sort_by,
            "descending": descending,
        }

    def _reload(self) -> None:
        scan_id = self.win.current_scan_id
        self.table.setRowCount(0)
        self._items = []
        self._items_by_key = {}
        if scan_id is None:
            self.hint_label.setText("Inicia un análisis para ver los archivos grandes.")
            self.selection_label.setText("")
            return
        filters = self._filters()
        count = self.win.database.count_large_files(
            scan_id,
            filters["min_size"],
            name_filter=filters["name_filter"],
            category=filters["category"],
            location_filter=filters["location_filter"],
            date_from=filters["date_from"],
            date_to=filters["date_to"],
            show_hidden=filters["show_hidden"],
        )
        items = self.win.database.get_large_files(
            scan_id,
            filters["min_size"],
            limit=1000,
            **{key: value for key, value in filters.items() if key != "min_size"},
        )
        self._items = [
            {
                "path": item.path,
                "name": item.name,
                "size": item.size,
                "mtime": item.mtime,
                "category": item.category,
            }
            for item in items
        ]
        self._items_by_key = {os.path.normcase(item["path"]): item for item in self._items}
        total = sum(item["size"] for item in self._items)
        self.hint_label.setText(
            f"{format_count(count)} archivo(s) · {format_bytes(total)} en esta página"
        )
        for item in self._items:
            icon = icons.icon("file", theme_tokens()["blue"], 18)
            row = self.table.add_row(
                [
                    item["name"],
                    format_bytes(item["size"]),
                    category_name(item["category"]),
                    short_dir(item["path"]),
                    format_datetime(item["mtime"], include_time=False),
                ],
                icon=icon,
                data=item["path"],
            )
            self.table.item(row, 0).setToolTip(item["path"])
            self.table.item(row, 1).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.item(row, 3).setToolTip(os.path.dirname(item["path"]))
        self._update_selection()

    def _selected(self) -> list[dict]:
        return [
            self._items_by_key[os.path.normcase(path)]
            for path in self.table.selected_data()
            if os.path.normcase(path) in self._items_by_key
        ]

    def _update_selection(self) -> None:
        selected = self._selected()
        self.selection_label.setText(f"{len(selected)} seleccionados" if selected else "")

    def _activate_row(self, item) -> None:
        data = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        path = str(data)
        self.win.open_explorer(os.path.dirname(path))

    def _open_selected(self) -> None:
        selected = self._selected()
        if selected:
            open_folder(os.path.dirname(selected[0]["path"]), select=True)

    def _delete_selected(self) -> None:
        selected = self._selected()
        if not selected:
            return
        items = [
            DeletionItem(
                path=item["path"],
                size=int(item["size"]),
                mtime=float(item["mtime"]),
                is_dir=False,
                level=risk_for_path(item["path"], item["category"], False),
                category=item["category"],
            )
            for item in selected
        ]
        confirm_and_delete(self.win, self.win.database, self.win.current_scan_id, items, self._after_delete)

    def _after_delete(self, _result) -> None:
        self.win.refresh_all()


def short_dir(path: str) -> str:
    parent = os.path.dirname(path)
    if len(parent) <= 42:
        return parent
    return parent[:18] + "…\\" + "\\".join(parent.split("\\")[-2:])
