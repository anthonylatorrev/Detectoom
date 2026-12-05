"""Formateo de magnitudes para la interfaz."""
from __future__ import annotations

from datetime import datetime


def format_bytes(value: float | int | None, decimals: int | None = None) -> str:
    if value is None:
        return "—"
    value = float(value)
    if value < 0:
        value = 0
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024.0
        index += 1
    if decimals is None:
        decimals = 0 if index <= 1 else (1 if index == 2 else 2)
    text = f"{value:,.{decimals}f}"
    text = text.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} {units[index]}"


def format_count(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", ".")


def format_percent(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "—"
    text = f"{float(value):.{decimals}f}"
    return text.replace(".", ",") + " %"


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} s"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min {sec:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def format_datetime(value: str | float | datetime | None, include_time: bool = True) -> str:
    if not value:
        return "—"
    try:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(value)
        else:
            text = str(value)
            try:
                dt = datetime.fromisoformat(text)
            except ValueError:
                dt = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except (ValueError, OSError, OverflowError):
        return str(value)
    if include_time:
        return dt.strftime("%d/%m/%Y %H:%M")
    return dt.strftime("%d/%m/%Y")


def short_path(path: str, limit: int = 60) -> str:
    if len(path) <= limit:
        return path
    parts = path.split("\\")
    if len(parts) <= 3:
        return path[: limit - 1] + "…"
    return parts[0] + "\\…\\" + "\\".join(parts[-3:])
