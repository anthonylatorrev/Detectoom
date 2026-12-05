"""Gráficos ligeros dibujados con QPainter."""
from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from app.ui.theme import theme_tokens
from app.utils.formatting import format_bytes


class DonutChart(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._segments: list[tuple[str, float, str]] = []
        self._center_value = "—"
        self._center_label = ""
        self._ring_width = 18
        self.setMinimumSize(170, 170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def set_data(
        self,
        segments: list[tuple[str, float, str]],
        center_value: str = "",
        center_label: str = "",
    ) -> None:
        self._segments = [(name, max(0.0, float(value)), color) for name, value, color in segments if value > 0]
        if center_value:
            self._center_value = center_value
        else:
            self._center_value = format_bytes(sum(item[1] for item in self._segments))
        self._center_label = center_label
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = min(self.width(), self.height()) - 12
        if side <= 0:
            painter.end()
            return
        rect = QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side,
            side,
        )
        ring = max(10, int(side * 0.11))
        inner = rect.adjusted(ring / 2, ring / 2, -ring / 2, -ring / 2)
        base_pen = QPen(QColor(theme_tokens()["surface3"]), ring)
        base_pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(base_pen)
        painter.drawArc(inner, 0, 360 * 16)
        total = sum(item[1] for item in self._segments)
        if total > 0:
            start = 90.0
            gap = min(2.2, 140.0 / max(1, len(self._segments) * 10))
            for _name, value, color in self._segments:
                span = value / total * 360.0
                visible = max(0.5, span - gap)
                pen = QPen(QColor(color), ring)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                painter.setPen(pen)
                painter.drawArc(inner, int(round((start - visible) * 16)), int(round(visible * 16)))
                start -= span
        text_color = QColor(theme_tokens()["text"])
        painter.setPen(text_color)
        value_font = painter.font()
        value_font.setPointSizeF(max(11.0, side * 0.095))
        value_font.setBold(True)
        painter.setFont(value_font)
        value_rect = QRectF(rect.left(), rect.center().y() - side * 0.14, rect.width(), side * 0.2)
        painter.drawText(value_rect, Qt.AlignmentFlag.AlignCenter, self._center_value)
        if self._center_label:
            painter.setPen(QColor(theme_tokens()["text_dim"]))
            label_font = painter.font()
            label_font.setPointSizeF(max(7.5, side * 0.052))
            label_font.setBold(False)
            painter.setFont(label_font)
            label_rect = QRectF(rect.left(), rect.center().y() + side * 0.07, rect.width(), side * 0.12)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, self._center_label)
        painter.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        total = sum(item[1] for item in self._segments)
        if total <= 0:
            self.setToolTip("")
            return
        side = min(self.width(), self.height()) - 12
        center_x = self.width() / 2
        center_y = self.height() / 2
        dx = event.position().x() - center_x
        dy = center_y - event.position().y()
        distance = math.hypot(dx, dy)
        if distance < side * 0.24 or distance > side * 0.55:
            self.setToolTip("")
            return
        angle = math.degrees(math.atan2(dy, dx)) % 360
        start = 90.0
        for name, value, _color in self._segments:
            span = value / total * 360.0
            low = (start - span) % 360
            high = start % 360
            inside = low <= angle <= high if low <= high else angle >= low or angle <= high
            if inside:
                self.setToolTip(
                    f"{name}: {format_bytes(value)} ({value / total * 100:.1f} %)".replace(".", ",")
                )
                return
            start -= span
        self.setToolTip("")
