"""Mapa de espacio interactivo basado en el algoritmo squarified."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from app.core.treemap import RectF, squarify
from app.ui.theme import theme_tokens
from app.utils.formatting import format_bytes


@dataclass(slots=True)
class TreemapEntry:
    name: str
    size: int
    color: str
    data: object = None
    subtitle: str = ""


class TreemapWidget(QWidget):
    item_clicked = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._entries: list[TreemapEntry] = []
        self._rects: list[RectF] = []
        self._hover = -1
        self.setMinimumHeight(210)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_entries(self, entries: list[TreemapEntry]) -> None:
        self._entries = [entry for entry in entries if entry.size > 0]
        self._relayout()
        self.update()

    def clear(self) -> None:
        self._entries = []
        self._rects = []
        self._hover = -1
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self) -> None:
        if not self._entries:
            self._rects = []
            return
        self._rects = squarify(
            [entry.size for entry in self._entries],
            0,
            0,
            max(1.0, float(self.width())),
            max(1.0, float(self.height())),
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme_tokens()["surface2"]))
        if not self._entries:
            painter.setPen(QColor(theme_tokens()["muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sin datos para mostrar")
            painter.end()
            return
        metrics = QFontMetrics(self.font())
        for index, (entry, rect) in enumerate(zip(self._entries, self._rects)):
            area = QRectF(rect.x, rect.y, rect.w, rect.h).adjusted(1.5, 1.5, -1.5, -1.5)
            if area.width() < 3 or area.height() < 3:
                continue
            color = QColor(entry.color)
            if index == self._hover:
                color = color.lighter(118)
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(area, 5, 5)
            if area.width() >= 76 and area.height() >= 36:
                painter.setPen(QColor("#FFFFFF"))
                font = painter.font()
                font.setBold(True)
                font.setPointSizeF(max(7.5, min(10.0, area.height() / 7.5)))
                painter.setFont(font)
                name = metrics.elidedText(entry.name, Qt.TextElideMode.ElideRight, int(area.width()) - 16)
                painter.drawText(
                    area.adjusted(8, 6, -8, -6),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                    name,
                )
                if area.height() >= 54:
                    font.setBold(False)
                    font.setPointSizeF(max(7.0, font.pointSizeF() - 1.2))
                    painter.setFont(font)
                    painter.setPen(QColor(255, 255, 255, 205))
                    painter.drawText(
                        area.adjusted(8, 6, -8, -6),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                        format_bytes(entry.size),
                    )
        painter.end()

    def _index_at(self, x: float, y: float) -> int:
        for index, rect in enumerate(self._rects):
            if rect.x <= x <= rect.x + rect.w and rect.y <= y <= rect.y + rect.h:
                return index
        return -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        index = self._index_at(event.position().x(), event.position().y())
        if index != self._hover:
            self._hover = index
            self.update()
        if 0 <= index < len(self._entries):
            entry = self._entries[index]
            extra = f"\n{entry.subtitle}" if entry.subtitle else ""
            self.setToolTip(f"{entry.name}\n{format_bytes(entry.size)}{extra}")
        else:
            self.setToolTip("")

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.setToolTip("")
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position().x(), event.position().y())
            if 0 <= index < len(self._entries):
                self.item_clicked.emit(self._entries[index].data)
        super().mouseReleaseEvent(event)
