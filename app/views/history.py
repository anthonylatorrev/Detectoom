"""Vista de historial de análisis y eliminaciones."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    DataTable,
    Page,
    SectionHeader,
    button,
    label,
)
from app.utils.formatting import format_bytes, format_count, format_datetime, format_duration, short_path


class HistoryPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Historial",
            "Consulta análisis anteriores, eliminaciones y compara la evolución del espacio.",
            parent=parent,
        )
        self.win = window
        self._scans: list[dict] = []
        self._build()

    def _build(self) -> None:
        self.header.add_action(
            button(" Actualizar", kind="Secondary", icon_name="refresh", callback=self.refresh)
        )
        self.header.add_action(
            button("Borrar historial", kind="Danger", icon_name="trash", callback=self._clear_all)
        )

        scans_card = QFrame()
        scans_card.setObjectName("Card")
        scans_layout = QVBoxLayout(scans_card)
        scans_layout.setContentsMargins(12, 12, 12, 12)
        scans_layout.setSpacing(8)
        header = SectionHeader("Análisis realizados", "Doble clic para cargar un análisis")
        self.scan_actions = label("", "Muted")
        header.add_action(self.scan_actions)
        header.add_action(button("Cargar", kind="Ghost", icon_name="open", callback=self._load_selected))
        header.add_action(button("Eliminar", kind="Ghost", icon_name="trash", callback=self._delete_selected))
        scans_layout.addWidget(header)
        self.scans_table = DataTable(["Fecha", "Ubicación", "Tamaño", "Archivos", "Duración", "Estado"])
        self.scans_table.set_widths([140, None, 105, 95, 105, 110])
        self.scans_table.setMinimumHeight(255)
        self.scans_table.itemSelectionChanged.connect(self._selection_changed)
        self.scans_table.itemDoubleClicked.connect(lambda _item: self._load_selected())
        scans_layout.addWidget(self.scans_table, 1)
        self.body.addWidget(scans_card)

        compare_card = QFrame()
        compare_card.setObjectName("Card")
        compare_layout = QHBoxLayout(compare_card)
        compare_layout.setContentsMargins(18, 16, 18, 16)
        compare_layout.setSpacing(14)
        self.compare_icon = label("")
        self.compare_icon.setPixmap(icons.pixmap("history", 34, theme_tokens()["accent2"]))
        compare_layout.addWidget(self.compare_icon)
        compare_text = QVBoxLayout()
        compare_text.setContentsMargins(0, 0, 0, 0)
        compare_text.setSpacing(4)
        self.compare_title = label("Selecciona un análisis", "H3")
        self.compare_detail = label("Aquí verás la comparación con el análisis anterior de la misma ubicación.", "Subtitle", wrap=True)
        compare_text.addWidget(self.compare_title)
        compare_text.addWidget(self.compare_detail)
        compare_layout.addLayout(compare_text, 1)
        self.compare_delta = label("", "BigNumber")
        compare_layout.addWidget(self.compare_delta)
        self.body.addWidget(compare_card)

        deletions_card = QFrame()
        deletions_card.setObjectName("Card")
        deletions_layout = QVBoxLayout(deletions_card)
        deletions_layout.setContentsMargins(12, 12, 12, 12)
        deletions_layout.setSpacing(8)
        deletions_header = SectionHeader("Eliminaciones registradas", "Todo lo enviado a la papelera desde Detectoom")
        self.deletions_label = label("", "Muted")
        deletions_header.add_action(self.deletions_label)
        deletions_layout.addWidget(deletions_header)
        self.deletions_table = DataTable(["Fecha", "Elemento", "Tamaño", "Resultado"])
        self.deletions_table.set_widths([140, None, 110, 125])
        self.deletions_table.setMinimumHeight(220)
        deletions_layout.addWidget(self.deletions_table, 1)
        self.body.addWidget(deletions_card)

    def refresh(self) -> None:
        self._scans = self.win.database.list_scans(limit=200)
        selected_id = self._selected_scan_id()
        self.scans_table.setRowCount(0)
        for scan in self._scans:
            status = status_label(str(scan.get("status", "")))
            token = status_token(str(scan.get("status", "")))
            row = self.scans_table.add_row(
                [
                    format_datetime(scan.get("started_at", "")),
                    scan.get("location", ""),
                    format_bytes(scan.get("total_bytes", 0)),
                    format_count(scan.get("file_count", 0)),
                    format_duration(scan.get("duration", 0)),
                    status,
                ],
                icon=icons.icon("database", theme_tokens()[token], 18),
                data=int(scan["id"]),
            )
            self.scans_table.item(row, 2).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.scans_table.item(row, 3).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            if scan.get("status") == "en_progreso":
                self.scans_table.item(row, 5).setForeground(QColor(theme_tokens()["yellow"]))
        if selected_id is not None:
            for row in range(self.scans_table.rowCount()):
                if self.scans_table.item(row, 0).data(Qt.ItemDataRole.UserRole) == selected_id:
                    self.scans_table.selectRow(row)
                    break
        self._selection_changed()
        self._fill_deletions()
        self.scan_actions.setText(f"{len(self._scans)} análisis guardados")

    def _fill_deletions(self) -> None:
        deletions = self.win.database.list_deletions(300)
        self.deletions_table.setRowCount(0)
        for deletion in deletions:
            ok = bool(deletion.get("success"))
            result_text = "Enviado a papelera" if ok else "Omitido o fallido"
            row = self.deletions_table.add_row(
                [
                    format_datetime(deletion.get("timestamp", "")),
                    short_path(deletion.get("path", ""), 76),
                    format_bytes(deletion.get("size", 0)),
                    result_text,
                ],
                icon=icons.icon("trash", theme_tokens()["green" if ok else "red"], 17),
            )
            self.deletions_table.item(row, 0).setToolTip(deletion.get("location", ""))
            self.deletions_table.item(row, 1).setToolTip(deletion.get("path", ""))
            if deletion.get("error"):
                self.deletions_table.item(row, 3).setToolTip(deletion["error"])
            self.deletions_table.item(row, 2).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.deletions_label.setText(f"{len(deletions)} registros")

    def _selected_scan_id(self) -> int | None:
        row = self.scans_table.currentRow()
        if row < 0:
            return None
        item = self.scans_table.item(row, 0)
        return int(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None

    def _selected_scan(self) -> dict | None:
        scan_id = self._selected_scan_id()
        if scan_id is None:
            return None
        return next((scan for scan in self._scans if int(scan["id"]) == scan_id), None)

    def _selection_changed(self) -> None:
        scan = self._selected_scan()
        if scan is None:
            self.compare_title.setText("Selecciona un análisis")
            self.compare_detail.setText(
                "Aquí verás la comparación con el análisis anterior de la misma ubicación."
            )
            self.compare_delta.setText("")
            return
        self.compare_title.setText(f"{scan.get('location', 'Análisis')} · {format_datetime(scan.get('started_at', ''))}")
        previous = self.win.database.previous_scan_same_location(
            int(scan["id"]), str(scan.get("location", ""))
        )
        if previous is None:
            self.compare_detail.setText(
                f"{format_bytes(scan.get('total_bytes', 0))} en {format_count(scan.get('file_count', 0))} archivos. "
                "Este es el primer análisis de esta ubicación."
            )
            self.compare_delta.setText("")
            return
        delta = int(scan.get("total_bytes", 0)) - int(previous.get("total_bytes", 0))
        if delta > 0:
            self.compare_delta.setText(f"+{format_bytes(delta)}")
            self.compare_delta.setStyleSheet(f"color: {theme_tokens()['yellow']};")
        elif delta < 0:
            self.compare_delta.setText(f"−{format_bytes(abs(delta))}")
            self.compare_delta.setStyleSheet(f"color: {theme_tokens()['green']};")
        else:
            self.compare_delta.setText("Sin cambios")
            self.compare_delta.setStyleSheet(f"color: {theme_tokens()['text_dim']};")
        self.compare_detail.setText(
            f"Anterior: {format_bytes(previous.get('total_bytes', 0))} · "
            f"{format_datetime(previous.get('finished_at', ''))}. "
            f"Ahora: {format_bytes(scan.get('total_bytes', 0))}."
        )

    def _load_selected(self) -> None:
        scan = self._selected_scan()
        if scan is None:
            return
        if scan.get("status") == "en_progreso":
            self.win.show_toast("Ese análisis todavía está en curso.", "warning")
            return
        self.win.load_scan(int(scan["id"]))
        self.win.navigate("home")
        self.win.show_toast(f"Análisis cargado: {scan.get('location', '')}", "success")

    def _delete_selected(self) -> None:
        scan = self._selected_scan()
        if scan is None:
            return
        if scan.get("status") == "en_progreso":
            self.win.show_toast("No puedes eliminar un análisis en curso.", "warning")
            return
        answer = QMessageBox.question(
            self,
            "Eliminar análisis del historial",
            f"¿Eliminar el análisis de «{scan.get('location', '')}» del historial?\n\n"
            "No se eliminará ningún archivo del disco.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.win.database.delete_scan(int(scan["id"]))
        if self.win.current_scan_id == int(scan["id"]):
            self.win.load_latest_scan()
        self.win.refresh_all()
        self.win.show_toast("Análisis eliminado del historial.", "success")

    def _clear_all(self) -> None:
        if getattr(self.win.scan_manager, "is_running", False):
            self.win.show_toast("Detén el análisis en curso antes de borrar el historial.", "warning")
            return
        answer = QMessageBox.question(
            self,
            "Borrar historial",
            "Se borrarán todos los análisis y el registro de eliminaciones de Detectoom.\n\n"
            "No se eliminará ningún archivo personal del disco.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.win.database.delete_all_history()
        self.win.current_scan_id = None
        self.win.refresh_all()
        self.win.show_toast("Historial borrado.", "success")


def status_label(status: str) -> str:
    return {
        "completado": "Completado",
        "cancelado": "Cancelado",
        "en_progreso": "En curso",
        "error": "Error",
    }.get(status, status)


def status_token(status: str) -> str:
    return {
        "completado": "green",
        "cancelado": "yellow",
        "en_progreso": "accent2",
        "error": "red",
    }.get(status, "text_dim")
