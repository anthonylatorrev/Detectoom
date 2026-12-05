"""Configuración persistente de Detectoom."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from app.utils.paths import settings_path

DEFAULTS: dict[str, Any] = {
    "theme": "dark",
    "auto_scan": True,
    "large_file_min_mb": 100,
    "excluded_paths": [],
    "show_hidden": False,
    "sort_by": "size",
    "sort_descending": True,
    "max_history": 10,
    "confirm_delete": True,
    "protect_critical": True,
    "window_geometry": None,
    "sidebar_collapsed": False,
    "last_location": "",
    "has_run_before": False,
    "last_page": "home",
}

LOCKED_TRUE = {"confirm_delete", "protect_critical"}


def _sanitize(data: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return result
    result.update({k: v for k, v in data.items() if k in DEFAULTS})
    theme = str(result.get("theme", "dark")).lower()
    result["theme"] = theme if theme in {"dark", "light"} else "dark"
    result["auto_scan"] = bool(result.get("auto_scan", True))
    try:
        result["large_file_min_mb"] = max(1, min(1024 * 100, int(result.get("large_file_min_mb", 100))))
    except (TypeError, ValueError):
        result["large_file_min_mb"] = 100
    try:
        result["max_history"] = max(1, min(100, int(result.get("max_history", 10))))
    except (TypeError, ValueError):
        result["max_history"] = 10
    paths = result.get("excluded_paths")
    if not isinstance(paths, list):
        paths = []
    result["excluded_paths"] = [str(p) for p in paths if p]
    result["show_hidden"] = bool(result.get("show_hidden", False))
    result["sort_by"] = str(result.get("sort_by", "size"))
    result["sort_descending"] = bool(result.get("sort_descending", True))
    result["sidebar_collapsed"] = bool(result.get("sidebar_collapsed", False))
    result["last_location"] = str(result.get("last_location", "") or "")
    result["last_page"] = str(result.get("last_page", "home") or "home")
    for key in LOCKED_TRUE:
        result[key] = True
    return result


class SettingsService(QObject):
    changed = Signal(str)

    def __init__(self, path: str | Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path or settings_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, ValueError, TypeError):
            data = {}
        self._data = _sanitize(data)

    def save(self) -> None:
        self._data = _sanitize(self._data)
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            try:
                self.path.write_text(
                    json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except OSError:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any, *, save: bool = True) -> None:
        if key in LOCKED_TRUE:
            value = True
        self._data[key] = value
        self._data = _sanitize(self._data)
        if save:
            self.save()
        self.changed.emit(key)

    def update(self, values: dict[str, Any], *, save: bool = True) -> None:
        for key, value in values.items():
            if key in LOCKED_TRUE:
                value = True
            if key in DEFAULTS:
                self._data[key] = value
        self._data = _sanitize(self._data)
        if save:
            self.save()
        self.changed.emit("*")

    def reset(self) -> None:
        has_run = self._data.get("has_run_before", False)
        geometry = self._data.get("window_geometry")
        self._data = copy.deepcopy(DEFAULTS)
        self._data["has_run_before"] = has_run
        self._data["window_geometry"] = geometry
        self.save()
        self.changed.emit("*")

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    @property
    def large_file_min_bytes(self) -> int:
        return int(self._data.get("large_file_min_mb", 100)) * 1024 * 1024

    @property
    def excluded_paths(self) -> list[str]:
        return list(self._data.get("excluded_paths", []))

    @property
    def show_hidden(self) -> bool:
        return bool(self._data.get("show_hidden", False))
