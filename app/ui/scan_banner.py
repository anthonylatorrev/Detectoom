"""Banner de progreso del análisis en curso."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from app.core.models import ScanProgress, ScanSummary
from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.common import button, label
from app.utils.formatting import format_bytes, format_count, format_duration


class ScanBanner(QFrame):
    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Banner")
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 14, 12)
        layout.setSpacing(13)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(30, 30)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label)
        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(4)
        self.title_label = label("Analizando…", "H3")
        self.detail_label = label("Preparando el análisis…", "PathText")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedHeight(6)
        self.stats_label = label("", "Muted")
        center.addWidget(self.title_label)
        center.addWidget(self.detail_label)
        center.addWidget(self.progress)
        center.addWidget(self.stats_label)
        layout.addLayout(center, 1)
        self.cancel_button = button("Detener", kind="Ghost", icon_name="stop", callback=self.cancel_requested.emit)
        layout.addWidget(self.cancel_button)
        self.hide()
        self._apply_icon("search", "accent")

    def _apply_icon(self, name: str, token: str) -> None:
        self.icon_label.setPixmap(icons.pixmap(name, 24, theme_tokens()[token]))

    def start(self, label_text: str) -> None:
        self._timer.stop()
        self._apply_icon("search", "accent")
        self.title_label.setText(f"Analizando {label_text}")
        self.detail_label.setText("Preparando el análisis…")
        self.stats_label.setText("")
        self.progress.setRange(0, 0)
        self.cancel_button.show()
        self.show()

    def update_progress(self, progress: ScanProgress) -> None:
        if progress.cancelled or progress.phase == "cancelled":
            return
        self.title_label.setText(f"Analizando {progress.label}")
        path = progress.current_path or ""
        if len(path) > 110:
            path = path[:52] + "…" + path[-54:]
        self.detail_label.setText(path)
        root_text = (
            f" · ubicación {progress.root_index + 1}/{progress.root_total}"
            if progress.root_total > 1
            else ""
        )
        self.stats_label.setText(
            f"{format_bytes(progress.bytes)} · {format_count(progress.files)} archivos · "
            f"{format_count(progress.dirs)} carpetas · {format_duration(progress.elapsed)}{root_text}"
        )
        self.progress.setRange(0, 0)

    def show_summary(self, summary: ScanSummary) -> None:
        self._apply_icon("shield" if not summary.cancelled else "stop", "green" if not summary.cancelled else "yellow")
        state = "análisis cancelado" if summary.cancelled else "análisis completado"
        self.title_label.setText(f"{summary.location}: {state}")
        self.detail_label.setText(
            f"{format_bytes(summary.total_bytes)} en {format_count(summary.file_count)} archivos · "
            f"{format_count(summary.dir_count)} carpetas"
        )
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        hidden = summary.inaccessible_count
        hidden_text = f" · {format_count(hidden)} rutas sin acceso" if hidden else ""
        self.stats_label.setText(
            f"Duración {format_duration(summary.duration)} · "
            f"{format_bytes(summary.recoverable_bytes)} recuperables{hidden_text}"
        )
        self.cancel_button.hide()
        self.show()
        self._timer.start(6500)

    def show_error(self, message: str) -> None:
        self._apply_icon("warning", "red")
        self.title_label.setText("No se pudo completar el análisis")
        self.detail_label.setText(message)
        self.stats_label.setText("")
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.cancel_button.hide()
        self.show()
        self._timer.start(10000)
