"""Notificaciones flotantes no intrusivas."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QTimer, Qt
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.common import icon_button, label


class Toast(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setMaximumWidth(430)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 10, 10, 10)
        layout.setSpacing(9)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(20, 20)
        self.text_label = label("", "PathText", wrap=True)
        self.text_label.setMinimumWidth(220)
        self.close_button = icon_button("close", tooltip="Cerrar", callback=self.hide)
        self.close_button.setFixedSize(26, 26)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.text_label, 1)
        layout.addWidget(self.close_button)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._animation = QPropertyAnimation(self._effect, b"opacity", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.finished.connect(self._fade_finished)
        self._hide_after_fade = False
        self.hide()

    def show_message(self, text: str, kind: str = "info", duration_ms: int = 4200) -> None:
        palette = {"info": "accent2", "success": "green", "warning": "yellow", "error": "red"}
        token = palette.get(kind, "accent2")
        self.icon_label.setPixmap(icons.pixmap("info" if kind == "info" else "shield", 18, theme_tokens()[token]))
        self.text_label.setText(text)
        self.text_label.setStyleSheet(f"color: {theme_tokens()['text']};")
        self.setStyleSheet(
            f"QFrame#Toast {{ background: {theme_tokens()['surface3']}; "
            f"border: 1px solid {theme_tokens()[token]}; border-radius: 12px; }}"
        )
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._fade_in()
        self._timer.start(duration_ms)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 24
        target = QPoint(parent.width() - self.width() - margin, parent.height() - self.height() - margin)
        self.move(max(margin, target.x()), max(margin, target.y()))

    def _fade_in(self) -> None:
        self._animation.stop()
        self._hide_after_fade = False
        self._effect.setOpacity(0.0)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.start()

    def _fade_out(self) -> None:
        self._animation.stop()
        self._hide_after_fade = True
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(0.0)
        self._animation.start()

    def _fade_finished(self) -> None:
        if self._hide_after_fade:
            self._hide_after_fade = False
            self.hide()
