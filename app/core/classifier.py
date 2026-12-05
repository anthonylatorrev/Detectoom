"""Clasificación de archivos en categorías mutuamente excluyentes."""
from __future__ import annotations

import os

from app.core.models import CATEGORY_COLORS, CATEGORY_NAMES

VIDEO_EXT = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg",
    ".mpeg", ".ts", ".m2ts", ".3gp", ".vob", ".ogv", ".rmvb", ".divx",
}
IMAGE_EXT = {
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic",
    ".heif", ".raw", ".cr2", ".nef", ".arw", ".dng", ".orf", ".rw2", ".svg",
    ".ico", ".psd", ".xcf", ".ai", ".eps",
}
AUDIO_EXT = {
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".opus", ".aiff",
    ".alac", ".mid", ".midi", ".ape", ".wv", ".dsf",
}
DOC_EXT = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf",
    ".odt", ".ods", ".odp", ".csv", ".epub", ".mobi", ".msg", ".eml", ".md",
    ".one", ".vsd", ".vsdx", ".pages", ".numbers", ".keynote", ".log",
}
ARCHIVE_EXT = {
    ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".cab", ".zst", ".lz",
    ".tgz", ".tbz", ".lzma", ".arj", ".iso", ".img", ".dmg", ".pkg", ".deb",
    ".rpm",
}
INSTALLER_EXT = {".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".msp"}
EXEC_EXT = {".exe", ".dll", ".sys", ".scr", ".com", ".bat", ".cmd", ".ps1", ".msc"}
VM_EXT = {".vhd", ".vhdx", ".vmdk", ".vdi", ".ova", ".ovf", ".qcow2", ".vmem", ".vmsn", ".vmsd", ".nvram"}
GAME_EXT = {".pak", ".wad", ".bsa", ".ba2", ".pk3", ".pk4", ".vpk", ".assets", ".bundle"}

TEMP_MARKERS = (
    "\\appdata\\local\\temp\\",
    "\\windows\\temp\\",
    "\\tmp\\",
    "\\temp\\",
    "\\cache\\temp\\",
    "\\microsoft\\windows\\temporary internet files\\",
)
CACHE_MARKERS = (
    "\\cache\\",
    "\\caches\\",
    "\\cacheddata\\",
    "\\code cache\\",
    "\\gpucache\\",
    "\\service worker\\cachestorage\\",
    "\\service worker\\scriptcache\\",
    "\\crashpad\\",
    "\\.cache\\",
    "\\pip\\cache\\",
    "\\npm-cache\\",
    "\\_cacache\\",
    "\\nuget\\cache\\",
    "\\package cache\\",
    "\\softwaredistribution\\download\\",
    "\\inetcache\\",
    "\\thumbcache",
    "\\iconcache",
    "\\dxcache\\",
    "\\glcache\\",
    "\\shadercache\\",
    "\\webcache\\",
    "\\cache2\\",
    "\\user data\\default\\cache\\",
    "\\user data\\default\\code cache\\",
    "\\user data\\default\\gpucache\\",
    "\\user data\\default\\service worker\\",
)
VM_MARKERS = ("\\docker\\", "\\wsl\\", "\\virtualbox vms\\", "\\vmware\\", "\\hyper-v\\")
GAME_MARKERS = (
    "\\steamapps\\",
    "\\steam\\",
    "\\epic games\\",
    "\\gog games\\",
    "\\gog galaxy\\",
    "\\riot games\\",
    "\\battle.net\\",
    "\\xboxgames\\",
    "\\ubisoft\\",
    "\\ea games\\",
    "\\origin games\\",
)
APP_MARKERS = (
    "\\program files\\",
    "\\program files (x86)\\",
    "\\programdata\\",
    "\\appdata\\local\\",
    "\\appdata\\roaming\\",
    "\\appdata\\locallow\\",
    "\\windowsapps\\",
    "\\windows\\system32\\",
    "\\windows\\syswow64\\",
    "\\windows\\winsxs\\",
    "\\windows\\servicing\\",
)
SYSTEM_MARKERS = (
    "\\windows\\",
    "\\system volume information\\",
    "\\$recycle.bin\\",
    "\\recovery\\",
    "\\boot\\",
    "\\efi\\",
    "\\perflogs\\",
)
SYSTEM_FILES = {
    "pagefile.sys", "hiberfil.sys", "swapfile.sys", "bootmgr", "bootnxt",
    "ntldr", "ntdetect.com", "boot.ini", "bcd",
}
GAME_PATH_HINTS = ("steamapps", "epic games", "gog games", "riot games", "xboxgames")


def extension_of(name: str) -> str:
    return os.path.splitext(name)[1].lower()


def classify_file(path: str, name: str | None = None, attrs: int = 0) -> str:
    """Devuelve una única categoría para el archivo. La ubicación tiene prioridad."""
    name = name or os.path.basename(path)
    lower_path = "\\" + path.replace("/", "\\").lower().lstrip("\\")
    lower_name = name.lower()
    ext = extension_of(lower_name)

    if lower_name in SYSTEM_FILES:
        return "sistema"
    if any(marker in lower_path for marker in TEMP_MARKERS):
        return "temporales"
    if any(marker in lower_path for marker in CACHE_MARKERS):
        return "caches"
    if ext in VM_EXT or (any(marker in lower_path for marker in VM_MARKERS) and ext in {".vhdx", ".vhd", ".vmdk", ".vdi"}):
        return "maquinas_virtuales"
    if any(marker in lower_path for marker in GAME_MARKERS) or (
        ext in GAME_EXT and any(hint in lower_path for hint in GAME_PATH_HINTS)
    ):
        return "videojuegos"
    if any(marker in lower_path for marker in SYSTEM_MARKERS):
        return "sistema"
    if any(marker in lower_path for marker in APP_MARKERS):
        if ext in INSTALLER_EXT:
            return "instaladores"
        return "aplicaciones"
    if ext in INSTALLER_EXT:
        return "instaladores"
    if ext in EXEC_EXT and any(word in lower_name for word in ("setup", "install", "installer", "unins")):
        return "instaladores"
    if ext in ARCHIVE_EXT:
        return "comprimidos"
    if ext in VIDEO_EXT:
        return "videos"
    if ext in IMAGE_EXT:
        return "imagenes"
    if ext in AUDIO_EXT:
        return "musica"
    if ext in DOC_EXT:
        return "documentos"
    if ext in EXEC_EXT:
        return "otros"
    return "otros"


def category_name(category: str) -> str:
    return CATEGORY_NAMES.get(category, category.title())


def category_color(category: str) -> str:
    return CATEGORY_COLORS.get(category, CATEGORY_COLORS["otros"])


def is_probably_installer(path: str, name: str) -> bool:
    lower_name = name.lower()
    ext = extension_of(lower_name)
    if ext in INSTALLER_EXT:
        return True
    if ext == ".iso":
        return True
    return ext in {".exe", ".msi"} and any(
        word in lower_name for word in ("setup", "install", "installer", "update", "actualiza")
    )
