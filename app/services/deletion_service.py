"""Envío seguro de archivos a la papelera de reciclaje, con validación previa."""
from __future__ import annotations

import os
import uuid
from typing import Callable, Iterable

from send2trash import send2trash

from app.core.models import DeletionItem, DeletionOutcome, DeletionResult
from app.core.protection import can_delete
from app.database.db import Database
from app.services.logging_service import setup_logging
from app.utils.paths import normalize_path
from app.utils.winapi import (
    get_file_flags,
    get_recycle_bin_info,
    is_cloud_placeholder,
    is_reparse_point,
)


def _drive_roots(items: Iterable[DeletionItem]) -> list[str]:
    roots: list[str] = []
    for item in items:
        drive, _ = os.path.splitdrive(normalize_path(item.path))
        if drive:
            root = drive + "\\"
            if root not in roots:
                roots.append(root)
    return roots


def _recycle_total(roots: Iterable[str]) -> tuple[int, int]:
    size = items = 0
    for root in roots:
        s, c = get_recycle_bin_info(root)
        size += s
        items += c
    return size, items


def delete_items(
    database: Database,
    scan_id: int | None,
    items: Iterable[DeletionItem],
    *,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> DeletionResult:
    logger = setup_logging()
    item_list = list(items)
    roots = _drive_roots(item_list)
    before_size, _before_items = _recycle_total(roots)
    result = DeletionResult(scan_id=scan_id)
    successful_paths: list[str] = []
    total = len(item_list)
    for index, item in enumerate(item_list):
        if progress_callback:
            progress_callback(index, total, item.path)
        path = normalize_path(item.path)
        allowed, reason = can_delete(path, item.is_dir)
        if not allowed:
            result.outcomes.append(
                DeletionOutcome(path=path, size=item.size, success=False, error=reason)
            )
            continue
        try:
            st = os.stat(path, follow_symlinks=False)
        except OSError as exc:
            result.outcomes.append(
                DeletionOutcome(path=path, size=item.size, success=False, error=str(exc))
            )
            continue
        attrs = getattr(st, "st_file_attributes", 0)
        if is_reparse_point(attrs):
            result.outcomes.append(
                DeletionOutcome(
                    path=path, size=item.size, success=False,
                    error="Es un enlace o punto de reanálisis; no se elimina por seguridad.",
                )
            )
            continue
        if is_cloud_placeholder(attrs):
            result.outcomes.append(
                DeletionOutcome(
                    path=path, size=item.size, success=False,
                    error="El archivo solo está disponible en la nube. No se descarga ni se elimina.",
                )
            )
            continue
        is_dir_now = bool(attrs & 0x10)
        if is_dir_now != item.is_dir:
            result.outcomes.append(
                DeletionOutcome(
                    path=path, size=item.size, success=False,
                    error="El elemento cambió de tipo desde el análisis.",
                )
            )
            continue
        if not item.is_dir:
            current_size = int(st.st_size)
            if abs(current_size - item.size) > 0:
                result.outcomes.append(
                    DeletionOutcome(
                        path=path, size=item.size, success=False,
                        error="El archivo cambió de tamaño desde el análisis.",
                    )
                )
                continue
            if item.mtime and abs(float(st.st_mtime) - float(item.mtime)) > 2.0:
                result.outcomes.append(
                    DeletionOutcome(
                        path=path, size=item.size, success=False,
                        error="El archivo fue modificado desde el análisis.",
                    )
                )
                continue
        try:
            send2trash(path)
        except Exception as exc:  # noqa: BLE001 - Send2Trash lanza varias excepciones
            logger.warning("No se pudo enviar a la papelera %s: %s", path, exc)
            result.outcomes.append(
                DeletionOutcome(
                    path=path, size=item.size, success=False,
                    error=f"No se pudo enviar a la papelera: {exc}",
                )
            )
            continue
        result.outcomes.append(DeletionOutcome(path=path, size=item.size, success=True))
        result.bytes_sent += int(item.size)
        successful_paths.append(path)

    if progress_callback:
        progress_callback(total, total, "")

    batch_id = uuid.uuid4().hex
    if successful_paths and scan_id is not None:
        try:
            database.apply_deletions(scan_id, successful_paths)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudieron actualizar los resultados tras la eliminación")

    try:
        database.record_deletions(scan_id, batch_id, result.outcomes)
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo registrar la eliminación en el historial")

    after_size, after_items = _recycle_total(roots)
    result.recycle_bin_bytes = after_size
    result.recycle_bin_items = after_items
    logger.info(
        "Eliminación: %s correctos, %s fallidos, %s bytes enviados a papelera",
        result.success_count,
        result.failure_count,
        result.bytes_sent,
    )
    return result
