"""Rutas de datos, recursos y utilidades de sistema de archivos."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_windows() -> bool:
    return os.name == "nt"


def app_data_dir() -> Path:
    """Carpeta de datos persistentes, siempre fuera del directorio temporal de PyInstaller."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    path = Path(base) / "Detectoom"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return app_data_dir() / "detectoom.db"


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def resource_path(relative: str) -> Path:
    """Devuelve la ruta de un recurso incluido en el ejecutable o en el código fuente."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parents[2]
    return base / relative


def assets_path(*parts: str) -> Path:
    return resource_path("assets").joinpath(*parts)


def normalize_path(path: str | os.PathLike[str]) -> str:
    text = os.path.normpath(os.path.expandvars(os.path.expanduser(str(path))))
    if len(text) > 3 and text.endswith(("\\", "/")):
        text = text.rstrip("\\/")
    return text


def path_key(path: str | os.PathLike[str]) -> str:
    return normalize_path(path).replace("/", "\\").casefold()


def path_is_within(child: str | os.PathLike[str], parent: str | os.PathLike[str]) -> bool:
    child_key = path_key(child)
    parent_key = path_key(parent)
    if child_key == parent_key:
        return True
    return child_key.startswith(parent_key.rstrip("\\") + "\\")


def path_depth(path: str | os.PathLike[str]) -> int:
    return len([p for p in normalize_path(path).split("\\") if p])


def ensure_extended_path(path: str) -> str:
    """Prefija rutas largas para las APIs de Windows cuando sea necesario."""
    if not is_windows():
        return path
    if path.startswith("\\\\?\\"):
        return path
    if len(path) >= 248:
        if path.startswith("\\\\"):
            return "\\\\?\\UNC\\" + path[2:]
        return "\\\\?\\" + path
    return path


def drive_of(path: str) -> str:
    drive, _ = os.path.splitdrive(normalize_path(path))
    return (drive + "\\") if drive else path


def human_drive(drive: str) -> str:
    drive = drive.rstrip("\\/")
    return drive.upper() if drive else drive


def safe_user_name() -> str:
    return os.environ.get("USERNAME") or Path.home().name or "Usuario"
