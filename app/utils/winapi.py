"""Integración de bajo nivel con APIs de Windows mediante ctypes."""
from __future__ import annotations

import ctypes
import os
import subprocess
import uuid
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from app.utils.paths import normalize_path, path_is_within

FILE_ATTRIBUTE_READONLY = 0x00000001
FILE_ATTRIBUTE_HIDDEN = 0x00000002
FILE_ATTRIBUTE_SYSTEM = 0x00000004
FILE_ATTRIBUTE_DIRECTORY = 0x00000010
FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
FILE_ATTRIBUTE_SPARSE_FILE = 0x00000200
FILE_ATTRIBUTE_COMPRESSED = 0x00000800

DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3
DRIVE_REMOTE = 4
DRIVE_CDROM = 5
DRIVE_RAMDISK = 6

INVALID_FILE_SIZE = 0xFFFFFFFF
INVALID_HANDLE_VALUE = -1


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, value: str) -> "GUID":
        raw = uuid.UUID(value).bytes_le
        return cls.from_buffer_copy(raw)


FOLDERS: dict[str, tuple[str, str]] = {
    "desktop": ("Escritorio", "B4BFCC3A-DB2C-424C-B029-7FE99A87C641"),
    "downloads": ("Descargas", "374DE290-123F-4565-9164-39C4925E467B"),
    "documents": ("Documentos", "FDD39AD0-238F-46AF-ADB4-6C85480369C7"),
    "pictures": ("Imágenes", "33E28130-4E1E-4676-835A-98395C3BC3BB"),
    "videos": ("Videos", "18989B1D-99B5-455B-841C-AB7C74E4DDFC"),
    "music": ("Música", "4BD8D571-6D19-48D3-BE97-422220080E43"),
    "profile": ("Carpeta personal", "5E6C858F-0E22-4760-9AFE-EA3317B67173"),
    "appdata": ("AppData", "3EB685DB-65F9-4CF6-A03A-E3EF65729F3D"),
    "programdata": ("ProgramData", "62AB5D82-FDC1-4DC3-A9DD-070D1D495D97"),
    "windows": ("Windows", "F38BF404-1D43-42F2-9305-67DE0B28FC23"),
}


def _shell32():
    return ctypes.windll.shell32


def _kernel32():
    return ctypes.windll.kernel32


def get_known_folder_path(guid_string: str) -> str | None:
    if os.name != "nt":
        return None
    try:
        guid = GUID.from_string(guid_string)
        result = ctypes.c_wchar_p()
        hr = _shell32().SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(result))
        if hr != 0 or not result.value:
            return None
        value = result.value
        ctypes.windll.ole32.CoTaskMemFree(result)
        return normalize_path(value)
    except (AttributeError, OSError, ValueError):
        return None


def get_known_folders() -> list[tuple[str, str]]:
    """Devuelve pares (etiqueta, ruta) usando las carpetas reales de Windows."""
    folders: list[tuple[str, str]] = []
    seen: set[str] = set()
    for key, (label, guid) in FOLDERS.items():
        path = get_known_folder_path(guid)
        if key == "appdata" and path:
            path = str(Path(path).parent)
        if key == "profile":
            continue
        if path and os.path.isdir(path):
            key_norm = os.path.normcase(path)
            if key_norm not in seen:
                seen.add(key_norm)
                folders.append((label, path))

    profile = get_known_folder_path(FOLDERS["profile"][1]) or str(Path.home())
    if profile and profile not in seen:
        folders.insert(0, ("Carpeta personal", profile))
    local_low = Path(profile) / "AppData" / "LocalLow"
    if local_low.is_dir():
        folders.append(("AppData LocalLow", str(local_low)))
    return folders


def get_quick_access_locations(drives: list[str] | None = None) -> list[tuple[str, str]]:
    items = get_known_folders()
    system_drive = get_primary_drive()
    if system_drive and system_drive not in [p for _, p in items]:
        items.append(("Disco local (C:)", system_drive))
    for drive in drives or []:
        if drive not in [p for _, p in items]:
            items.append((f"Unidad {drive.rstrip(chr(92))}", drive))
    return items


def get_volume_label(root: str) -> str:
    if os.name != "nt":
        return ""
    try:
        volume_name = ctypes.create_unicode_buffer(261)
        fs_name = ctypes.create_unicode_buffer(261)
        serial = wintypes.DWORD()
        max_len = wintypes.DWORD()
        flags = wintypes.DWORD()
        ok = _kernel32().GetVolumeInformationW(
            ctypes.c_wchar_p(root),
            volume_name,
            261,
            ctypes.byref(serial),
            ctypes.byref(max_len),
            ctypes.byref(flags),
            fs_name,
            261,
        )
        if not ok:
            return ""
        return volume_name.value.strip()
    except (AttributeError, OSError):
        return ""


def get_drive_type(root: str) -> int:
    if os.name != "nt":
        return DRIVE_FIXED
    try:
        return int(_kernel32().GetDriveTypeW(ctypes.c_wchar_p(root)))
    except (AttributeError, OSError):
        return DRIVE_FIXED


def get_primary_drive() -> str:
    system_drive = os.environ.get("SystemDrive")
    if system_drive:
        return system_drive.rstrip("\\") + "\\"
    return "C:\\"


def get_allocated_size(path: str, logical_size: int) -> int:
    if os.name != "nt":
        return logical_size
    try:
        high = wintypes.DWORD(0)
        low = int(_kernel32().GetCompressedFileSizeW(ctypes.c_wchar_p(path), ctypes.byref(high)))
        if low == INVALID_FILE_SIZE and ctypes.get_last_error() != 0:
            return logical_size
        value = (int(high.value) << 32) | low
        return value if value >= 0 else logical_size
    except (AttributeError, OSError, ValueError):
        return logical_size


def is_cloud_placeholder(attrs: int) -> bool:
    return bool(
        attrs
        & (
            FILE_ATTRIBUTE_OFFLINE
            | FILE_ATTRIBUTE_RECALL_ON_OPEN
            | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
        )
    )


def is_reparse_point(attrs: int) -> bool:
    return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)


def get_file_flags(attrs: int) -> int:
    from app.core.models import FLAG_CLOUD, FLAG_HIDDEN, FLAG_REPARSE, FLAG_SYSTEM

    flags = 0
    if attrs & FILE_ATTRIBUTE_HIDDEN:
        flags |= FLAG_HIDDEN
    if attrs & FILE_ATTRIBUTE_SYSTEM:
        flags |= FLAG_SYSTEM
    if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
        flags |= FLAG_REPARSE
    if is_cloud_placeholder(attrs):
        flags |= FLAG_CLOUD
    return flags


def open_path(path: str) -> bool:
    try:
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except (OSError, AttributeError):
        return False


def open_folder(path: str, select: bool = False) -> bool:
    try:
        if select:
            subprocess.Popen(["explorer", "/select,", normalize_path(path)])
        else:
            if os.name == "nt":
                os.startfile(normalize_path(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", normalize_path(path)])
        return True
    except (OSError, AttributeError):
        return False


def copy_to_clipboard_placeholder() -> None:
    """La copia al portapapeles se implementa en la capa Qt."""


def show_properties(path: str) -> bool:
    """Abre el diálogo nativo de propiedades del Explorador de Windows."""
    if os.name != "nt":
        return open_folder(os.path.dirname(path))
    try:
        SEE_MASK_INVOKEIDLIST = 0x0000000C
        SEE_MASK_NOCLOSEPROCESS = 0x00000040

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("fMask", ctypes.c_ulong),
                ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR),
                ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int),
                ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR),
                ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD),
                ("hIcon", wintypes.HANDLE),
                ("hProcess", wintypes.HANDLE),
            ]

        info = SHELLEXECUTEINFOW()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = SEE_MASK_INVOKEIDLIST | SEE_MASK_NOCLOSEPROCESS
        info.lpVerb = "properties"
        info.lpFile = normalize_path(path)
        info.nShow = 5
        ok = _shell32().ShellExecuteExW(ctypes.byref(info))
        return bool(ok)
    except (AttributeError, OSError):
        return False


def open_recycle_bin() -> bool:
    try:
        if os.name == "nt":
            os.startfile("shell:RecycleBinFolder")  # type: ignore[attr-defined]
        return os.name == "nt"
    except (OSError, AttributeError):
        return False


def open_storage_settings() -> bool:
    return _start_uri("ms-settings:storagesense")


def open_apps_settings() -> bool:
    return _start_uri("ms-settings:appsfeatures")


def open_windows_update_settings() -> bool:
    return _start_uri("ms-settings:windowsupdate")


def open_disk_cleanup(drive: str | None = None) -> bool:
    try:
        args = ["cleanmgr.exe"]
        if drive:
            letter = drive.rstrip("\\/")[:2]
            args.extend(["/d", letter])
        subprocess.Popen(args)
        return True
    except OSError:
        return False


def _start_uri(uri: str) -> bool:
    try:
        if os.name == "nt":
            os.startfile(uri)  # type: ignore[attr-defined]
        return os.name == "nt"
    except (OSError, AttributeError):
        return False


def get_recycle_bin_info(root: str) -> tuple[int, int]:
    """Devuelve (bytes, elementos) de la papelera para la unidad indicada."""
    if os.name != "nt":
        return 0, 0

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("i64Size", ctypes.c_longlong),
            ("i64NumItems", ctypes.c_longlong),
        ]

    try:
        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(info)
        root_text = root.rstrip("\\/") + "\\"
        hr = _shell32().SHQueryRecycleBinW(ctypes.c_wchar_p(root_text), ctypes.byref(info))
        if hr != 0:
            return 0, 0
        return int(info.i64Size), int(info.i64NumItems)
    except (AttributeError, OSError):
        return 0, 0


def get_environment_paths() -> dict[str, str]:
    values = {}
    for key in ("TEMP", "TMP", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "WINDIR", "USERPROFILE"):
        value = os.environ.get(key)
        if value:
            values[key] = normalize_path(value)
    return values


def is_windows_protected_file(path: str) -> bool:
    normalized = normalize_path(path).casefold()
    name = os.path.basename(normalized)
    if name in {
        "pagefile.sys",
        "hiberfil.sys",
        "swapfile.sys",
        "bootmgr",
        "bootnxt",
        "ntldr",
        "ntdetect.com",
        "boot.ini",
        "desktop.ini",
        "bcd",
    }:
        return True
    sensitive_markers = (
        "\\microsoft\\protect\\",
        "\\microsoft\\credentials\\",
        "\\microsoft\\crypto\\",
        "\\google\\chrome\\user data\\",
        "\\microsoft\\edge\\user data\\",
        "\\mozilla\\firefox\\profiles\\",
    )
    sensitive_names = {
        "login data",
        "cookies",
        "web data",
        "key4.db",
        "logins.json",
        "key3.db",
        "signons.sqlite",
        "places.sqlite",
    }
    if name in sensitive_names:
        return True
    return any(marker in normalized for marker in sensitive_markers) and name.endswith(
        (".db", ".sqlite", ".json", ".key", ".pem")
    )


def path_is_cloud(path: str) -> bool:
    try:
        st = os.stat(path, follow_symlinks=False)
        attrs = getattr(st, "st_file_attributes", 0)
        return is_cloud_placeholder(attrs)
    except OSError:
        return False


def ensure_no_trailing_slash(path: str) -> str:
    if len(path) > 3:
        return path.rstrip("\\/")
    return path


__all__ = [
    "FILE_ATTRIBUTE_HIDDEN",
    "FILE_ATTRIBUTE_SYSTEM",
    "FILE_ATTRIBUTE_REPARSE_POINT",
    "FILE_ATTRIBUTE_OFFLINE",
    "FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS",
    "FILE_ATTRIBUTE_COMPRESSED",
    "FILE_ATTRIBUTE_SPARSE_FILE",
    "DRIVE_FIXED",
    "DRIVE_REMOVABLE",
    "DRIVE_REMOTE",
    "get_known_folders",
    "get_known_folder_path",
    "get_quick_access_locations",
    "get_volume_label",
    "get_drive_type",
    "get_primary_drive",
    "get_allocated_size",
    "is_cloud_placeholder",
    "is_reparse_point",
    "get_file_flags",
    "open_path",
    "open_folder",
    "show_properties",
    "open_recycle_bin",
    "open_storage_settings",
    "open_apps_settings",
    "open_windows_update_settings",
    "open_disk_cleanup",
    "get_recycle_bin_info",
    "get_environment_paths",
    "is_windows_protected_file",
    "path_is_cloud",
    "path_is_within",
]
