"""Barra apilada para representar el uso del almacenamiento."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui.theme import theme_tokens
from app.utils.formatting import format_bytes


class StorageBar(QWidget):
    def __init__(self, parent: QWidget | None = None, height: int = 14) -> None:
        super().__init__(parent)
        self._segments: list[tuple[str, float, str]] = []
        self._total: float = 0.0
        self._empty_color = theme_tokens()["surface3"]
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def set_segments(
        self,
        segments: list[tuple[str, float, str]],
        total: float | None = None,
    ) -> None:
        self._segments = [
            (name, max(0.0, float(value)), color) for name, value, color in segments if value > 0
        ]
        self._total = float(total) if total is not None else sum(item[1] for item in self._segments)
        self.update()

    def set_empty_color(self, color: str) -> None:
        self._empty_color = color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = rect.height() / 2
        base = QPainterPath()
        base.addRoundedRect(rect, radius, radius)
        painter.fillPath(base, QColor(self._empty_color))
        if self._total <= 0 or not self._segments:
            painter.end()
            return
        painter.setClipPath(base)
        x = rect.left()
        positive = [item for item in self._segments if item[1] > 0]
        for index, (_name, value, color) in enumerate(positive):
            width = rect.width() * (value / self._total)
            if index == len(positive) - 1:
                width = rect.right() - x
            segment = QRectF(x, rect.top(), max(width, 2.0), rect.height())
            painter.fillRect(segment, QColor(color))
            x += width
        painter.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._total <= 0:
            self.setToolTip("")
            return
        x = event.position().x()
        width = max(1, self.width())
        accumulator = 0.0
        for name, value, _color in self._segments:
            accumulator += value
            if x <= width * (accumulator / self._total):
                percent = value / self._total * 100
                self.setToolTip(f"{name}: {format_bytes(value)} ({percent:.1f} %)".replace(".", ","))
                return
        self.setToolTip("")
