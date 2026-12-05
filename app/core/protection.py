"""Protecciones de rutas críticas y clasificación de riesgo de eliminación."""
from __future__ import annotations

import os
from pathlib import Path

from app.utils.paths import app_data_dir, normalize_path, path_is_within
from app.utils.winapi import (
    get_known_folder_path,
    get_primary_drive,
    is_windows_protected_file,
)

SYSTEM_FOLDER_GUIDS = {
    "windows": "F38BF404-1D43-42F2-9305-67DE0B28FC23",
    "programdata": "62AB5D82-FDC1-4DC3-A9DD-070D1D495D97",
    "profile": "5E6C858F-0E22-4760-9AFE-EA3317B67173",
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
    "music": "4BD8D571-6D19-48D3-BE97-422220080E43",
}

PROTECTED_ROOT_FOLDERS = (
    "C:\\Windows",
    "C:\\Program Files",
    "C:\\Program Files (x86)",
    "C:\\ProgramData",
    "C:\\System Volume Information",
    "C:\\$Recycle.Bin",
    "C:\\Recovery",
    "C:\\Boot",
    "C:\\EFI",
)

SENSITIVE_FILE_NAMES = {
    "ntuser.dat",
    "ntuser.ini",
    "sam",
    "security",
    "system",
    "software",
    "bcd",
    "bootmgr",
    "pagefile.sys",
    "hiberfil.sys",
    "swapfile.sys",
}

SENSITIVE_DIR_NAMES = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
    ".kube",
    "system volume information",
    "$recycle.bin",
}

SENSITIVE_MARKERS = (
    "\\microsoft\\protect\\",
    "\\microsoft\\credentials\\",
    "\\microsoft\\crypto\\",
    "\\appdata\\roaming\\microsoft\\windows\\start menu\\",
    "\\appdata\\roaming\\microsoft\\windows\\recent\\",
)


def _protected_roots() -> list[str]:
    env = os.environ
    roots: list[str] = []
    for path in PROTECTED_ROOT_FOLDERS:
        roots.append(path)
    windows = env.get("WINDIR")
    if windows:
        roots.append(windows)
    for key in ("PROGRAMFILES", "PROGRAMW6432", "PROGRAMFILES(X86)", "PROGRAMDATA"):
        value = env.get(key)
        if value:
            roots.append(value)
    for key in ("windows", "programdata"):
        value = get_known_folder_path(SYSTEM_FOLDER_GUIDS[key])
        if value:
            roots.append(value)
    system_drive = get_primary_drive()
    if system_drive:
        roots.append(str(Path(system_drive) / "Windows.old"))
    roots.append(str(app_data_dir()))
    return list(dict.fromkeys(normalize_path(path) for path in roots if path))


def _user_folder_roots() -> list[str]:
    roots: list[str] = []
    for key in ("profile", "desktop", "downloads", "documents", "pictures", "videos", "music"):
        value = get_known_folder_path(SYSTEM_FOLDER_GUIDS[key])
        if value:
            roots.append(value)
    profile = get_known_folder_path(SYSTEM_FOLDER_GUIDS["profile"])
    if profile:
        for sub in ("AppData", "AppData\\Local", "AppData\\Roaming", "AppData\\LocalLow"):
            roots.append(str(Path(profile) / sub))
    return list(dict.fromkeys(normalize_path(path) for path in roots if path))


PROTECTED_ROOTS = _protected_roots()
USER_FOLDER_ROOTS = _user_folder_roots()


def is_drive_root(path: str) -> bool:
    normalized = normalize_path(path)
    drive, tail = os.path.splitdrive(normalized)
    return bool(drive) and tail.replace("\\", "").replace("/", "") == ""


def protected_reason(path: str, is_dir: bool | None = None) -> str | None:
    """Devuelve el motivo de protección o None si la ruta puede gestionarse."""
    normalized = normalize_path(path)
    if not normalized:
        return "Ruta no válida."
    if is_drive_root(normalized):
        return "Es la raíz de una unidad; Windows no permite enviarla a la papelera."
    name = os.path.basename(normalized).casefold()
    lower = normalized.casefold()

    if name in SENSITIVE_FILE_NAMES:
        return "Archivo crítico del sistema o de configuración de Windows."
    if name in SENSITIVE_DIR_NAMES:
        return "Carpeta sensible del sistema o de credenciales."
    if is_windows_protected_file(normalized):
        return "Archivo protegido de Windows o datos sensibles del navegador."
    if any(marker in lower + "\\" for marker in SENSITIVE_MARKERS):
        return "Ubicación con datos sensibles de usuario o credenciales."

    for root in PROTECTED_ROOTS:
        if path_is_within(normalized, root):
            return (
                f"Está dentro de una ubicación crítica de Windows ({root}). "
                "Utilice las herramientas oficiales de limpieza."
            )

    for root in USER_FOLDER_ROOTS:
        if os.path.normcase(normalized) == os.path.normcase(root):
            return "Es una carpeta personal principal; puede gestionar su contenido, no la carpeta."
        if path_is_within(normalized, root):
            return None

    if is_dir is False and lower.endswith(("\\desktop.ini", "\\thumbs.db")):
        return None
    return None


def is_protected_path(path: str, is_dir: bool | None = None) -> bool:
    return protected_reason(path, is_dir) is not None


def risk_for_path(path: str, category: str, is_dir: bool = False) -> str:
    """Nivel de precaución para un elemento arbitrario."""
    if is_protected_path(path, is_dir):
        return "rojo"
    if category in {"temporales", "caches"}:
        return "verde"
    return "amarillo"


def can_delete(path: str, is_dir: bool = False) -> tuple[bool, str]:
    reason = protected_reason(path, is_dir)
    if reason:
        return False, reason
    if not os.path.lexists(path):
        return False, "La ruta ya no existe."
    return True, ""


def has_protected_ancestor(path: str) -> bool:
    normalized = normalize_path(path)
    for root in PROTECTED_ROOTS:
        if path_is_within(normalized, root) and os.path.normcase(normalized) != os.path.normcase(root):
            return True
    return False


def is_user_personal_path(path: str) -> bool:
    normalized = normalize_path(path)
    for key in ("desktop", "downloads", "documents", "pictures", "videos", "music"):
        root = get_known_folder_path(SYSTEM_FOLDER_GUIDS[key])
        if root and path_is_within(normalized, root):
            return True
    return False


__all__ = [
    "PROTECTED_ROOTS",
    "USER_FOLDER_ROOTS",
    "is_drive_root",
    "protected_reason",
    "is_protected_path",
    "risk_for_path",
    "can_delete",
    "has_protected_ancestor",
    "is_user_personal_path",
]
