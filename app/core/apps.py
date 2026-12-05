"""Aplicaciones instaladas mediante el registro de Windows y estimación de tamaños."""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime
from typing import Callable

from PySide6.QtCore import QThread, Signal

from app.core.models import InstalledApp
from app.services.logging_service import setup_logging
from app.utils.paths import normalize_path
from app.utils.winapi import is_cloud_placeholder, is_reparse_point

try:
    import winreg
except ImportError:  # pragma: no cover - solo Windows
    winreg = None  # type: ignore[assignment]

UNINSTALL_KEYS = (
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "HKLM") if winreg else (0, "", ""),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall", "HKLM-32") if winreg else (0, "", ""),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "HKCU") if winreg else (0, "", ""),
)


def _value(key, name, default=""):
    try:
        value, _ = winreg.QueryValueEx(key, name)
        return value
    except (OSError, ValueError):
        return default


def _parse_install_date(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"\d{8}", text):
        try:
            return datetime.strptime(text, "%Y%m%d").strftime("%d/%m/%Y")
        except ValueError:
            return text
    return text


def parse_icon_path(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith('"'):
        end = text.find('"', 1)
        text = text[1:end] if end > 0 else text.strip('"')
    else:
        if "," in text:
            text = text.rsplit(",", 1)[0]
    text = os.path.expandvars(text.strip())
    if not text:
        return ""
    if os.path.isfile(text):
        return text
    return ""


def read_installed_apps() -> list[InstalledApp]:
    if winreg is None:
        return []
    apps: list[InstalledApp] = []
    seen: set[tuple[str, str, str]] = set()
    for hive, path, hive_name in UNINSTALL_KEYS:
        if not path:
            continue
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(root, index)
                    index += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, subkey_name) as subkey:
                        name = str(_value(subkey, "DisplayName", "")).strip()
                        if not name:
                            continue
                        system_component = _value(subkey, "SystemComponent", 0)
                        try:
                            if int(system_component) == 1:
                                continue
                        except (TypeError, ValueError):
                            pass
                        release_type = str(_value(subkey, "ReleaseType", "")).strip().lower()
                        if release_type in {"update", "hotfix", "security update"}:
                            continue
                        if _value(subkey, "ParentKeyName", ""):
                            continue
                        location = normalize_path(str(_value(subkey, "InstallLocation", "")).strip()) if _value(subkey, "InstallLocation", "") else ""
                        version = str(_value(subkey, "DisplayVersion", "")).strip()
                        key = (name.casefold(), version.casefold(), location.casefold())
                        if key in seen:
                            continue
                        seen.add(key)
                        estimated = _value(subkey, "EstimatedSize", None)
                        try:
                            estimated_size = int(estimated) * 1024 if estimated not in (None, "") else None
                            if estimated_size is not None and estimated_size <= 0:
                                estimated_size = None
                        except (TypeError, ValueError):
                            estimated_size = None
                        apps.append(
                            InstalledApp(
                                name=name,
                                publisher=str(_value(subkey, "Publisher", "")).strip(),
                                version=version,
                                install_date=_parse_install_date(_value(subkey, "InstallDate", "")),
                                estimated_size=estimated_size,
                                size_source="reportado" if estimated_size else "desconocido",
                                location=location,
                                display_icon=str(_value(subkey, "DisplayIcon", "")).strip(),
                                uninstall_key=str(subkey_name),
                                hive=hive_name,
                            )
                        )
                except OSError:
                    continue
    apps.sort(key=lambda app: app.name.casefold())
    return apps


def size_of_directory(path: str, cancel_check: Callable[[], bool] | None = None) -> tuple[int, int]:
    """Calcula tamaño y archivos de una carpeta sin seguir enlaces."""
    total = 0
    files = 0
    if not path or not os.path.isdir(path):
        return 0, 0
    stack = [path]
    while stack:
        if cancel_check and cancel_check():
            break
        current = stack.pop()
        try:
            iterator = os.scandir(current)
        except OSError:
            continue
        with iterator:
            for entry in iterator:
                if cancel_check and cancel_check():
                    break
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                attrs = getattr(st, "st_file_attributes", 0)
                if is_reparse_point(attrs) or is_cloud_placeholder(attrs):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    else:
                        total += int(st.st_size)
                        files += 1
                except OSError:
                    continue
    return total, files


class AppSizeEstimator(QThread):
    progress = Signal(object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, paths: list[str], parent=None) -> None:
        super().__init__(parent)
        self.paths = list(dict.fromkeys(p for p in paths if p))
        self.cancel_event = threading.Event()

    def run(self) -> None:
        logger = setup_logging()
        results: dict[str, int] = {}
        try:
            total = len(self.paths)
            started = time.monotonic()
            for index, path in enumerate(self.paths):
                if self.cancel_event.is_set():
                    break
                self.progress.emit(
                    {
                        "current": path,
                        "index": index,
                        "total": total,
                        "elapsed": time.monotonic() - started,
                    }
                )
                size, _files = size_of_directory(path, self.cancel_event.is_set)
                if self.cancel_event.is_set():
                    break
                results[path] = size
            self.done.emit(results)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error estimando tamaños de aplicaciones")
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def cancel(self) -> None:
        self.cancel_event.set()
