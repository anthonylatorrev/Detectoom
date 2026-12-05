"""Algoritmo de treemap squarified independiente de Qt."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class RectF:
    x: float
    y: float
    w: float
    h: float


def _worst(row: list[float], length: float) -> float:
    total = sum(row)
    if total <= 0 or length <= 0:
        return float("inf")
    biggest = max(row)
    smallest = max(min(row), 1e-9)
    return max(
        (length * length * biggest) / (total * total),
        (total * total) / (length * length * smallest),
    )


def _layout_row(
    row: list[float],
    x: float,
    y: float,
    w: float,
    h: float,
    output: list[RectF],
) -> tuple[float, float, float, float]:
    total = sum(row)
    if total <= 0 or w <= 0 or h <= 0:
        return x, y, w, h
    if w >= h:
        row_width = total / h
        offset = 0.0
        for area in row:
            height = area / row_width if row_width else 0.0
            output.append(RectF(x, y + offset, row_width, height))
            offset += height
        return x + row_width, y, max(0.0, w - row_width), h
    row_height = total / w
    offset = 0.0
    for area in row:
        width = area / row_height if row_height else 0.0
        output.append(RectF(x + offset, y, width, row_height))
        offset += width
    return x, y + row_height, w, max(0.0, h - row_height)


def squarify(values: list[float], x: float, y: float, w: float, h: float) -> list[RectF]:
    """Distribuye áreas proporcionales en el rectángulo indicado."""
    if not values or w <= 0 or h <= 0:
        return []
    positive = [max(0.0, float(v)) for v in values]
    total = sum(positive)
    if total <= 0:
        return []
    scale = (w * h) / total
    areas = [max(v * scale, 0.0) for v in positive]
    output: list[RectF] = []
    row: list[float] = []
    cx, cy, cw, ch = x, y, w, h
    index = 0
    while index < len(areas):
        length = min(cw, ch)
        candidate = row + [areas[index]]
        if not row or _worst(candidate, length) <= _worst(row, length):
            row.append(areas[index])
            index += 1
        else:
            cx, cy, cw, ch = _layout_row(row, cx, cy, cw, ch, output)
            row = []
    if row:
        _layout_row(row, cx, cy, cw, ch, output)
    while len(output) < len(values):
        output.append(RectF(x, y, 0, 0))
    return output[: len(values)]
