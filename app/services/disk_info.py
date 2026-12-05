"""Información de unidades de almacenamiento."""
from __future__ import annotations

import string

import psutil

from app.core.models import DriveInfo
from app.utils.winapi import (
    DRIVE_CDROM,
    DRIVE_FIXED,
    DRIVE_REMOVABLE,
    get_drive_type,
    get_volume_label,
)


def get_drives() -> list[DriveInfo]:
    drives: list[DriveInfo] = []
    seen: set[str] = set()
    try:
        partitions = psutil.disk_partitions(all=False)
    except (OSError, RuntimeError):
        partitions = []
    for partition in partitions:
        mountpoint = partition.mountpoint
        if not mountpoint or mountpoint in seen:
            continue
        seen.add(mountpoint)
        try:
            drive_type = get_drive_type(mountpoint)
        except OSError:
            drive_type = DRIVE_FIXED
        if drive_type in (DRIVE_CDROM,):
            continue
        try:
            usage = psutil.disk_usage(mountpoint)
        except (OSError, PermissionError):
            continue
        letter = mountpoint.rstrip("\\/")[:2] if len(mountpoint) >= 2 else mountpoint
        total = int(usage.total)
        used = int(usage.used)
        free = int(usage.free)
        percent = (used / total * 100.0) if total else 0.0
        label = get_volume_label(mountpoint)
        drives.append(
            DriveInfo(
                letter=letter,
                mountpoint=mountpoint,
                label=label,
                fs=partition.fstype or "",
                total=total,
                used=used,
                free=free,
                percent=percent,
                drive_type=drive_type,
                is_removable=drive_type == DRIVE_REMOVABLE,
            )
        )
    primary = (__import__("os").environ.get("SystemDrive") or "C:").upper()
    drives.sort(key=lambda d: (0 if d.letter.upper() == primary else 1, d.letter.upper()))
    return drives


def get_drive(path_or_letter: str) -> DriveInfo | None:
    key = path_or_letter.rstrip("\\/").upper()
    if len(key) >= 2:
        key = key[:2]
    for drive in get_drives():
        if drive.letter.upper() == key:
            return drive
    return None


def get_primary_drive() -> DriveInfo | None:
    import os

    key = (os.environ.get("SystemDrive") or "C:").upper()
    return get_drive(key)


def all_available_letters() -> list[str]:
    letters: list[str] = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        try:
            if psutil.disk_usage(root).total > 0:
                letters.append(letter)
        except (OSError, PermissionError):
            continue
    return letters


def total_summary(drives: list[DriveInfo]) -> tuple[int, int, int, float]:
    total = sum(d.total for d in drives)
    used = sum(d.used for d in drives)
    free = sum(d.free for d in drives)
    percent = (used / total * 100.0) if total else 0.0
    return total, used, free, percent
