"""Carga y recoloreado de los iconos SVG de Detectoom."""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from app.ui.theme import theme_tokens
from app.utils.paths import assets_path


def _read_svg(name: str) -> str:
    path = assets_path("icons", f"{name}.svg")
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


@lru_cache(maxsize=256)
def _renderer(name: str, color: str) -> QSvgRenderer | None:
    source = _read_svg(name)
    if not source:
        return None
    source = source.replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(source.encode("utf-8")))
    return renderer if renderer.isValid() else None


@lru_cache(maxsize=512)
def icon(name: str, color: str | None = None, size: int = 20) -> QIcon:
    tint = color or theme_tokens()["text_dim"]
    renderer = _renderer(name, tint)
    result = QIcon()
    if renderer is None:
        return result
    for edge in {size, size * 2, 24, 32, 48}:
        pixmap = QPixmap(edge, edge)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        renderer.render(painter, QRectF(0, 0, edge, edge))
        painter.end()
        result.addPixmap(pixmap)
    return result


def pixmap(name: str, size: int = 20, color: str | None = None) -> QPixmap:
    return icon(name, color, size).pixmap(size, size)


@lru_cache(maxsize=8)
def logo_pixmap(size: int = 44) -> QPixmap:
    renderer = _renderer("logo", "#FFFFFF")
    result = QPixmap(size, size)
    result.fill(Qt.GlobalColor.transparent)
    if renderer is None:
        return result
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return result


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    result = QIcon(str(assets_path("icons", "detectoom.ico")))
    if result.isNull():
        result = QIcon(str(assets_path("icons", "detectoom.png")))
    return result
