"""Vista de limpieza guiada con niveles de riesgo."""
from __future__ import annotations

import os

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.core.models import DeletionItem, LEVEL_COLORS
from app.ui import icons
from app.ui.delete_flow import confirm_and_delete
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    Badge,
    DataTable,
    EmptyState,
    KeyValueRow,
    Page,
    SectionHeader,
    StatCard,
    button,
    clear_layout,
    label,
)
from app.utils.formatting import format_bytes, format_count, short_path
from app.utils.winapi import open_folder


class CleanupPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Limpieza",
            "Oportunidades de espacio con una explicación clara del riesgo de cada elemento.",
            parent=parent,
        )
        self.win = window
        self._candidates: list = []
        self._by_key: dict[str, object] = {}
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        self._search_timer.timeout.connect(self._reload)
        self._build()

    def _build(self) -> None:
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_safe = StatCard("Recomendado", icon_name="shield", accent="green")
        self.stat_review = StatCard("Para revisar", icon_name="warning", accent="yellow")
        self.stat_protected = StatCard("Protegido", icon_name="shield", accent="red")
        stats.addWidget(self.stat_safe, 1)
        stats.addWidget(self.stat_review, 1)
        stats.addWidget(self.stat_protected, 1)
        self.body.addLayout(stats)

        self.warning = QFrame()
        self.warning.setObjectName("InfoBox")
        warning_layout = QHBoxLayout(self.warning)
        warning_layout.setContentsMargins(14, 10, 14, 10)
        warning_layout.setSpacing(9)
        warning_icon = label("", "H3")
        warning_icon.setPixmap(icons.pixmap("info", 20, theme_tokens()["blue"]))
        warning_layout.addWidget(warning_icon)
        warning_layout.addWidget(
            label(
                "Los elementos VERDES son regenerables. Los AMARILLOS requieren revisión: pueden ser personales "
                "o necesarios. Los ROJOS están protegidos y nunca se envían a la papelera.",
                "Subtitle",
                wrap=True,
            ),
            1,
        )
        self.body.addWidget(self.warning)

        filter_card = QFrame()
        filter_card.setObjectName("Inset")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(12, 9, 12, 9)
        filter_layout.setSpacing(8)
        self.level_combo = QComboBox()
        self.level_combo.addItem("Todo", ("verde", "amarillo", "rojo"))
        self.level_combo.addItem("Solo recomendado", ("verde",))
        self.level_combo.addItem("Solo para revisar", ("amarillo",))
        self.level_combo.addItem("Solo protegido", ("rojo",))
        self.level_combo.currentIndexChanged.connect(self._reload)
        filter_layout.addWidget(self.level_combo)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar candidato…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _text: self._search_timer.start())
        filter_layout.addWidget(self.search_edit, 1)
        filter_layout.addWidget(
            button("Seleccionar recomendados", kind="Ghost", icon_name="shield", callback=self._select_green)
        )
        filter_layout.addWidget(
            button("Enviar a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
        )
        self.body.addWidget(filter_card)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        table_card = QFrame()
        table_card.setObjectName("Card")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(12, 12, 12, 12)
        table_layout.setSpacing(8)
        header = SectionHeader("Candidatos de limpieza", "Ordenados por espacio recuperable")
        self.selection_label = label("", "Muted")
        header.add_action(self.selection_label)
        table_layout.addWidget(header)
        self.table = DataTable(["Elemento", "Tipo", "Tamaño", "Nivel", "Motivo"])
        self.table.set_widths([250, 105, 100, 100, None])
        self.table.setMinimumHeight(400)
        self.table.itemSelectionChanged.connect(self._update_details)
        self.table.itemDoubleClicked.connect(self._open_row)
        table_layout.addWidget(self.table, 1)
        splitter.addWidget(table_card)

        self.detail_panel = QWidget()
        self.detail_panel.setObjectName("DetailPanel")
        self.detail_layout = QVBoxLayout(self.detail_panel)
        self.detail_layout.setContentsMargins(17, 16, 17, 16)
        self.detail_layout.setSpacing(9)
        self.detail_panel.setMinimumWidth(290)
        self.detail_panel.setMaximumWidth(380)
        splitter.addWidget(self.detail_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        self.body.addWidget(splitter, 1)
        self._show_empty_details()

    def _show_empty_details(self) -> None:
        clear_layout(self.detail_layout)
        self.detail_layout.addWidget(
            EmptyState("Selecciona un candidato", "Verás por qué se sugiere y qué puede ocurrir.", "cleanup")
        )
        self.detail_layout.addStretch(1)

    def refresh(self) -> None:
        summary = self.win.current_summary()
        if summary is None:
            self.stat_safe.set_value("—", "Sin análisis")
            self.stat_review.set_value("—", "Sin análisis")
            self.stat_protected.set_value("—", "Sin análisis")
            self._reload()
            return
        total, green, yellow = self.win.database.get_recoverable_summary(summary.scan_id)
        green_count = self.win.database.count_candidates(summary.scan_id, ["verde"])
        yellow_count = self.win.database.count_candidates(summary.scan_id, ["amarillo"])
        red_count = self.win.database.count_candidates(summary.scan_id, ["rojo"])
        self.stat_safe.set_value(format_bytes(green), f"{format_count(green_count)} elementos regenerables")
        self.stat_review.set_value(format_bytes(yellow), f"{format_count(yellow_count)} elementos a revisar")
        self.stat_protected.set_value(format_count(red_count), f"Componentes críticos no eliminables")
        self._reload()

    def _reload(self) -> None:
        scan_id = self.win.current_scan_id
        self.table.setRowCount(0)
        self._candidates = []
        self._by_key = {}
        if scan_id is None:
            self.selection_label.setText("")
            return
        levels = tuple(self.level_combo.currentData() or ("verde", "amarillo", "rojo"))
        search = self.search_edit.text().strip()
        candidates = self.win.database.get_candidates(
            scan_id, levels=levels, search=search, limit=1500, sort_by="size"
        )
        self._candidates = candidates
        for candidate in candidates:
            key = candidate_key(candidate)
            self._by_key[key] = candidate
            color = LEVEL_COLORS.get(candidate.level, theme_tokens()["text_dim"])
            icon = icons.icon(
                "shield" if candidate.level == "verde" else ("warning" if candidate.level == "amarillo" else "stop"),
                color,
                18,
            )
            row = self.table.add_row(
                [
                    candidate.name,
                    "Carpeta" if candidate.is_dir else "Archivo",
                    format_bytes(candidate.size),
                    candidate.level_label,
                    candidate.reason,
                ],
                icon=icon,
                data=key,
            )
            self.table.item(row, 0).setToolTip(candidate.path)
            self.table.item(row, 1).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.table.item(row, 2).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.item(row, 3).setForeground(QColor(color))
            self.table.item(row, 4).setToolTip(candidate.reason)
        self.selection_label.setText(f"{len(candidates)} candidatos")
        self._show_empty_details()

    def _selected(self) -> list:
        return [
            self._by_key[key]
            for key in self.table.selected_data()
            if key in self._by_key
        ]

    def _select_green(self) -> None:
        self.table.clearSelection()
        for row in range(self.table.rowCount()):
            key = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            candidate = self._by_key.get(key)
            if candidate is not None and candidate.level == "verde" and candidate.deletable:
                self.table.selectRow(row)

    def _update_details(self) -> None:
        selected = self._selected()
        self.selection_label.setText(
            f"{len(selected)} seleccionados" if len(selected) > 1 else (selected[0].name if selected else "")
        )
        if not selected:
            self._show_empty_details()
            return
        if len(selected) > 1:
            total = sum(candidate.size for candidate in selected)
            clear_layout(self.detail_layout)
            self.detail_layout.addWidget(label("Selección de limpieza", "H3"))
            self.detail_layout.addWidget(label(f"{len(selected)} elementos", "Subtitle"))
            self.detail_layout.addWidget(label(format_bytes(total), "BigNumber"))
            self.detail_layout.addWidget(
                label(
                    "Se enviarán a la papelera solo los elementos no protegidos. "
                    "Los rojos se omiten automáticamente.",
                    "Muted",
                    wrap=True,
                )
            )
            self.detail_layout.addStretch(1)
            self.detail_layout.addWidget(
                button("Enviar selección a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
            )
            return
        candidate = selected[0]
        clear_layout(self.detail_layout)
        icon = QFrame()
        icon.setObjectName("Inset")
        icon_layout = QHBoxLayout(icon)
        icon_layout.setContentsMargins(10, 8, 10, 8)
        icon_label = label("")
        icon_label.setPixmap(
            icons.pixmap(
                "shield" if candidate.level == "verde" else ("warning" if candidate.level == "amarillo" else "stop"),
                26,
                LEVEL_COLORS.get(candidate.level, theme_tokens()["text_dim"]),
            )
        )
        icon_layout.addWidget(icon_label)
        icon_layout.addWidget(label(candidate.level_label, "H3"), 1)
        icon_layout.addWidget(Badge(candidate.category, "neutro"))
        self.detail_layout.addWidget(icon)
        self.detail_layout.addWidget(label(candidate.name, "H3", wrap=True))
        self.detail_layout.addWidget(label(format_bytes(candidate.size), "BigNumber"))
        self.detail_layout.addWidget(
            label(short_path(candidate.path, 74), "PathText", wrap=True, selectable=True)
        )
        divider = QFrame()
        divider.setObjectName("Divider")
        self.detail_layout.addWidget(divider)
        self.detail_layout.addWidget(KeyValueRow("Tipo", "Carpeta" if candidate.is_dir else "Archivo"))
        self.detail_layout.addWidget(KeyValueRow("Categoría", candidate.category))
        self.detail_layout.addWidget(label("¿Por qué aparece?", "StatLabel"))
        self.detail_layout.addWidget(label(candidate.reason, "Subtitle", wrap=True))
        consequence = QFrame()
        consequence.setObjectName("WarningBox" if candidate.level != "verde" else "SuccessBox")
        consequence_layout = QVBoxLayout(consequence)
        consequence_layout.setContentsMargins(12, 10, 12, 10)
        consequence_layout.setSpacing(3)
        consequence_layout.addWidget(label("Qué puede ocurrir", "StatLabel"))
        consequence_layout.addWidget(label(candidate.consequence, "PathText", wrap=True))
        self.detail_layout.addWidget(consequence)
        self.detail_layout.addStretch(1)
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(6)
        action_row.addWidget(
            button(
                "Mostrar carpeta",
                kind="Ghost",
                icon_name="folder",
                callback=lambda: open_folder(candidate.path if candidate.is_dir else os.path.dirname(candidate.path), select=not candidate.is_dir),
            )
        )
        self.detail_layout.addLayout(action_row)
        if candidate.deletable:
            self.detail_layout.addWidget(
                button("Enviar a la papelera", kind="Danger", icon_name="trash", callback=self._delete_selected)
            )
        else:
            disabled = button("Elemento protegido", kind="Secondary", icon_name="shield")
            disabled.setEnabled(False)
            self.detail_layout.addWidget(disabled)

    def _open_row(self, item) -> None:
        key = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        candidate = self._by_key.get(key)
        if candidate is not None:
            open_folder(candidate.path if candidate.is_dir else os.path.dirname(candidate.path), select=not candidate.is_dir)

    def _delete_selected(self) -> None:
        selected = [candidate for candidate in self._selected() if candidate.deletable]
        if not selected:
            self.win.show_toast("La selección no contiene elementos eliminables.", "warning")
            return
        items = [
            DeletionItem(
                path=candidate.path,
                size=int(candidate.size),
                mtime=0.0,
                is_dir=bool(candidate.is_dir),
                level=candidate.level,
                category=candidate.category,
                reason=candidate.reason,
                consequence=candidate.consequence,
            )
            for candidate in selected
        ]
        confirm_and_delete(self.win, self.win.database, self.win.current_scan_id, items, self._after_delete)

    def _after_delete(self, _result) -> None:
        self.win.refresh_all()


def candidate_key(candidate) -> str:
    return f"{candidate.path}\x1f{1 if candidate.is_dir else 0}"
