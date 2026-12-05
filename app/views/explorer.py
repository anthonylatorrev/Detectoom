"""Explorador jerárquico de los resultados del análisis."""
from __future__ import annotations

import os

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.core.classifier import category_name
from app.core.models import DeletionItem
from app.core.protection import risk_for_path
from app.ui import icons
from app.ui.delete_flow import confirm_and_delete
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    DataTable,
    EmptyState,
    KeyValueRow,
    Page,
    SectionHeader,
    button,
    clear_layout,
    icon_button,
    label,
)
from app.utils.formatting import format_bytes, format_count, format_datetime, short_path
from app.utils.paths import normalize_path
from app.utils.winapi import open_folder, open_path, show_properties


class ExplorerPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__("Explorar", "Navega por el árbol de carpetas y archivos analizados.", parent=parent)
        self.win = window
        self._scan_id: int | None = None
        self._current_path = ""
        self._back_stack: list[str] = []
        self._items_by_key: dict[str, dict] = {}
        self._items: list[dict] = []
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        self._search_timer.timeout.connect(self._reload_table)
        self._build()

    def _build(self) -> None:
        toolbar = QFrame()
        toolbar.setObjectName("Inset")
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(7)
        self.back_button = icon_button("chevron", tooltip="Atrás", callback=self._go_back)
        self.up_button = icon_button("open", tooltip="Subir un nivel", callback=self._go_up)
        self.path_label = label("Sin análisis", "PathText", selectable=True)
        self.path_label.setMinimumWidth(240)
        self.path_label.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.open_folder_button = icon_button(
            "external", tooltip="Abrir esta carpeta en el Explorador", callback=self._open_current_folder
        )
        row.addWidget(self.back_button)
        row.addWidget(self.up_button)
        row.addWidget(self.path_label, 1)
        row.addWidget(self.open_folder_button)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar en esta carpeta…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(220)
        self.search_edit.textChanged.connect(lambda _text: self._search_timer.start())
        row.addWidget(self.search_edit)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Tamaño", "size")
        self.sort_combo.addItem("Nombre", "name")
        self.sort_combo.addItem("Fecha", "date")
        self.sort_combo.addItem("Tipo", "type")
        self.sort_combo.currentIndexChanged.connect(self._reload_table)
        row.addWidget(self.sort_combo)
        self.order_button = icon_button("chevron", tooltip="Cambiar orden", callback=self._toggle_order)
        row.addWidget(self.order_button)
        self.body.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        table_card = QFrame()
        table_card.setObjectName("Card")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(12, 12, 12, 12)
        table_layout.setSpacing(8)
        header = SectionHeader("Contenido", "Doble clic para abrir")
        self.selection_label = label("", "Muted")
        header.add_action(self.selection_label)
        table_layout.addWidget(header)
        self.table = DataTable(["Nombre", "Tamaño", "Tipo", "Modificado"])
        self.table.set_widths([None, 105, 135, 145])
        self.table.setMinimumHeight(380)
        self.table.itemDoubleClicked.connect(self._activate_row)
        self.table.itemSelectionChanged.connect(self._update_details)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        table_layout.addWidget(self.table, 1)
        splitter.addWidget(table_card)

        self.detail_panel = QWidget()
        self.detail_panel.setObjectName("DetailPanel")
        self.detail_layout = QVBoxLayout(self.detail_panel)
        self.detail_layout.setContentsMargins(17, 16, 17, 16)
        self.detail_layout.setSpacing(9)
        self.detail_panel.setMinimumWidth(280)
        self.detail_panel.setMaximumWidth(360)
        splitter.addWidget(self.detail_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        self.body.addWidget(splitter, 1)
        self._show_empty_details()

    def _show_empty_details(self) -> None:
        clear_layout(self.detail_layout)
        self.detail_layout.addWidget(
            EmptyState("Selecciona un elemento", "Aquí verás sus detalles y acciones.", "info")
        )
        self.detail_layout.addStretch(1)

    def open_path(self, path: str) -> None:
        normalized = normalize_path(path)
        if not normalized:
            return
        if self._navigate(normalized, push=True):
            self.win.navigate("explorer")

    def refresh(self) -> None:
        scan_id = self.win.current_scan_id
        if scan_id != self._scan_id:
            self._scan_id = scan_id
            self._current_path = ""
            self._back_stack.clear()
            self.search_edit.clear()
        if scan_id is None:
            self._items = []
            self.table.setRowCount(0)
            self.path_label.setText("Sin análisis")
            self._show_empty_details()
            return
        if self._current_path and self.win.database.get_dir_by_path(scan_id, self._current_path):
            self._reload_table()
        else:
            roots = self.win.database.get_root_dirs(scan_id)
            if roots:
                self._current_path = roots[0].path
                self._reload_table()
            else:
                self._current_path = ""
                self.table.setRowCount(0)
                self._show_empty_details()

    def _navigate(self, path: str, *, push: bool = False) -> bool:
        scan_id = self.win.current_scan_id
        if scan_id is None:
            return False
        normalized = normalize_path(path)
        dir_row = self.win.database.get_dir_by_path(scan_id, normalized)
        if dir_row is None:
            self.win.show_toast("Esa carpeta no forma parte del análisis actual.", "warning")
            return False
        if push and self._current_path and self._current_path != normalized:
            self._back_stack.append(self._current_path)
        self._current_path = dir_row.path
        self.search_edit.blockSignals(True)
        self.search_edit.clear()
        self.search_edit.blockSignals(False)
        self._reload_table()
        return True

    def _go_back(self) -> None:
        if not self._back_stack:
            return
        path = self._back_stack.pop()
        self._navigate(path)

    def _go_up(self) -> None:
        if not self._current_path:
            return
        parent = os.path.dirname(self._current_path.rstrip("\\"))
        if parent and parent != self._current_path:
            self._navigate(parent, push=True)

    def _open_current_folder(self) -> None:
        if self._current_path:
            open_folder(self._current_path)

    def _toggle_order(self) -> None:
        self._descending = not getattr(self, "_descending", True)
        self._reload_table()

    def _reload_table(self) -> None:
        scan_id = self.win.current_scan_id
        if scan_id is None or not self._current_path:
            self.table.setRowCount(0)
            return
        dir_row = self.win.database.get_dir_by_path(scan_id, self._current_path)
        if dir_row is None:
            return
        self.path_label.setText(short_path(self._current_path, 92))
        self.path_label.setToolTip(self._current_path)
        self.up_button.setEnabled(os.path.dirname(self._current_path.rstrip("\\")) != self._current_path)
        self.back_button.setEnabled(bool(self._back_stack))
        search = self.search_edit.text().strip()
        sort_by = str(self.sort_combo.currentData())
        descending = getattr(self, "_descending", True)
        if sort_by == "name" and descending:
            descending = False
        items = self.win.database.get_dir_table(
            scan_id,
            dir_row.id,
            limit=1200,
            search=search,
            show_hidden=bool(self.win.settings.get("show_hidden", False)),
            sort_by=sort_by,
            descending=descending,
        )
        self._items = items
        self._items_by_key = {os.path.normcase(item["path"]): item for item in items}
        self.table.setRowCount(0)
        for item in items:
            if item["is_dir"]:
                icon = icons.icon("folder", theme_tokens()["accent2"], 18)
                kind = f"Carpeta · {format_count(item['file_count'])} archivos"
            else:
                token = "blue" if item["category"] == "documentos" else "text_dim"
                icon = icons.icon("file", theme_tokens()[token], 18)
                kind = category_name(item["category"])
            date_text = format_datetime(item["mtime"], include_time=False)
            row = self.table.add_row(
                [item["name"], format_bytes(item["size"]), kind, date_text],
                icon=icon,
                data=item["path"],
            )
            self.table.item(row, 0).setToolTip(item["path"])
            self.table.item(row, 1).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self._show_empty_details()

    def _selected_items(self) -> list[dict]:
        return [
            self._items_by_key[os.path.normcase(path)]
            for path in self.table.selected_data()
            if os.path.normcase(path) in self._items_by_key
        ]

    def _activate_row(self, item) -> None:
        data = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        entry = self._items_by_key.get(os.path.normcase(str(data)))
        if entry is None:
            return
        if entry["is_dir"]:
            self._navigate(entry["path"], push=True)
        else:
            open_path(entry["path"])

    def _update_details(self) -> None:
        selected = self._selected_items()
        self.selection_label.setText(
            f"{len(selected)} seleccionados" if len(selected) > 1 else ""
        )
        if not selected:
            self._show_empty_details()
            return
        if len(selected) > 1:
            total = sum(int(item["size"]) for item in selected)
            clear_layout(self.detail_layout)
            self.detail_layout.addWidget(label("Selección múltiple", "H3"))
            self.detail_layout.addWidget(label(f"{len(selected)} elementos", "Subtitle"))
            self.detail_layout.addWidget(label(format_bytes(total), "BigNumber"))
            self.detail_layout.addWidget(
                label("Puedes enviarlos juntos a la papelera o seleccionar uno para ver sus detalles.", "Muted", wrap=True)
            )
            self.detail_layout.addStretch(1)
            self.detail_layout.addWidget(
                button("Enviar selección a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
            )
            return
        item = selected[0]
        clear_layout(self.detail_layout)
        icon_label = QLabel()
        icon_label.setPixmap(
            icons.pixmap("folder" if item["is_dir"] else "file", 42, theme_tokens()["accent2"])
        )
        self.detail_layout.addWidget(icon_label)
        self.detail_layout.addWidget(label(item["name"], "H3", wrap=True))
        self.detail_layout.addWidget(
            label("Carpeta" if item["is_dir"] else category_name(item["category"]), "Subtitle")
        )
        self.detail_layout.addWidget(label(format_bytes(item["size"]), "BigNumber"))
        self.detail_layout.addWidget(label(short_path(item["path"], 70), "PathText", wrap=True, selectable=True))
        divider = QFrame()
        divider.setObjectName("Divider")
        self.detail_layout.addWidget(divider)
        self.detail_layout.addWidget(KeyValueRow("Modificado", format_datetime(item["mtime"])))
        self.detail_layout.addWidget(
            KeyValueRow("Tamaño asignado", format_bytes(item.get("alloc_size", item["size"])))
        )
        if item["is_dir"]:
            self.detail_layout.addWidget(KeyValueRow("Archivos", format_count(item["file_count"])))
            self.detail_layout.addWidget(KeyValueRow("Subcarpetas", format_count(item["dir_count"])))
        else:
            self.detail_layout.addWidget(KeyValueRow("Categoría", category_name(item["category"])))
        self.detail_layout.addStretch(1)
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        actions.addWidget(button("Abrir", kind="Secondary", icon_name="external", callback=lambda: self._open_selected(item)))
        actions.addWidget(button("Propiedades", kind="Ghost", icon_name="info", callback=lambda: show_properties(item["path"])))
        self.detail_layout.addLayout(actions)
        self.detail_layout.addWidget(
            button("Enviar a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
        )

    def _open_selected(self, item: dict) -> None:
        if item["is_dir"]:
            self._navigate(item["path"], push=True)
        else:
            open_path(item["path"])

    def _show_context_menu(self, position) -> None:
        if not self.table.selectedItems():
            return
        menu = QMenu(self)
        open_action = menu.addAction("Abrir")
        location_action = menu.addAction("Mostrar en el Explorador")
        properties_action = menu.addAction("Propiedades")
        menu.addSeparator()
        delete_action = menu.addAction("Enviar a la papelera")
        chosen = menu.exec(self.table.viewport().mapToGlobal(position))
        selected = self._selected_items()
        if not selected:
            return
        if chosen == open_action:
            self._open_selected(selected[0])
        elif chosen == location_action:
            path = selected[0]["path"]
            open_folder(path if selected[0]["is_dir"] else os.path.dirname(path), select=not selected[0]["is_dir"])
        elif chosen == properties_action:
            show_properties(selected[0]["path"])
        elif chosen == delete_action:
            self._delete_selected()

    def _delete_selected(self) -> None:
        selected = self._selected_items()
        if not selected:
            return
        items = [
            DeletionItem(
                path=item["path"],
                size=int(item["size"]),
                mtime=float(item["mtime"]),
                is_dir=bool(item["is_dir"]),
                level=risk_for_path(item["path"], item["category"], bool(item["is_dir"])),
                category=item["category"],
            )
            for item in selected
        ]
        confirm_and_delete(self.win, self.win.database, self.win.current_scan_id, items, self._after_delete)

    def page_state(self) -> dict:
        return {
            "scan_id": self._scan_id,
            "path": self._current_path,
            "back": list(self._back_stack),
            "search": self.search_edit.text(),
            "sort": self.sort_combo.currentData(),
            "descending": bool(getattr(self, "_descending", True)),
        }

    def restore_page_state(self, state: dict) -> None:
        self._scan_id = state.get("scan_id", self.win.current_scan_id)
        self._current_path = str(state.get("path", ""))
        back = state.get("back", [])
        if isinstance(back, list):
            self._back_stack = [str(path) for path in back]
        self._descending = bool(state.get("descending", True))
        sort_by = str(state.get("sort", "size"))
        index = self.sort_combo.findData(sort_by)
        if index >= 0:
            self.sort_combo.blockSignals(True)
            self.sort_combo.setCurrentIndex(index)
            self.sort_combo.blockSignals(False)
        self.search_edit.blockSignals(True)
        self.search_edit.setText(str(state.get("search", "")))
        self.search_edit.blockSignals(False)

    def _after_delete(self, _result) -> None:
        self.win.refresh_all()
