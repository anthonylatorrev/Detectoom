"""Motor de análisis recursivo de Detectoom."""
from __future__ import annotations

import os
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterator

import psutil

from app.core.classifier import classify_file
from app.core.cleanup import (
    CandidateSpec,
    candidate_for_dir,
    candidate_for_file,
    special_components,
)
from app.core.models import (
    CATEGORY_NAMES,
    FLAG_CLOUD,
    FLAG_HARDLINK_DUP,
    FLAG_INACCESSIBLE,
    FLAG_PROTECTED,
    FLAG_REPARSE,
    ScanConfig,
    ScanProgress,
)
from app.core.protection import protected_reason
from app.database.db import ScanWriter
from app.utils.paths import app_data_dir, normalize_path, path_is_within
from app.utils.winapi import (
    FILE_ATTRIBUTE_COMPRESSED,
    FILE_ATTRIBUTE_SPARSE_FILE,
    get_allocated_size,
    get_drive_type,
    get_file_flags,
    is_cloud_placeholder,
    is_reparse_point,
    FILE_ATTRIBUTE_DIRECTORY,
)

MAX_INACCESSIBLE_ROWS = 5000
ALLOC_CHECK_THRESHOLD = 10 * 1024 * 1024


@dataclass(slots=True)
class _Frame:
    path: str
    name: str
    dir_id: int
    parent_id: int | None
    depth: int
    mtime: float = 0.0
    attrs: int = 0
    flags: int = 0
    size: int = 0
    alloc: int = 0
    file_count: int = 0
    dir_count: int = 0
    iterator: Iterator[os.DirEntry] | None = None
    is_root: bool = False


class RecursiveScanner:
    """Escáner síncrono, cancelable y de memoria acotada."""

    def __init__(
        self,
        config: ScanConfig,
        db_path: str,
        *,
        progress_callback: Callable[[ScanProgress], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> None:
        self.config = config
        self.db_path = db_path
        self.progress_callback = progress_callback
        self.cancel_check = cancel_check or (lambda: False)
        self.started = time.monotonic()
        self._last_progress = 0.0
        self._current_path = ""
        self._files = 0
        self._dirs = 0
        self._bytes = 0
        self._alloc = 0
        self._inaccessible = 0
        self._cancelled = False
        self._canonical_roots: list[str] = []
        self._exclusions: list[str] = []
        self._categories: dict[str, int] = defaultdict(int)
        self._writer: ScanWriter | None = None
        self._seen_hardlinks: set[tuple[int, int]] = set()
        self._next_dir_id = 1
        self._next_file_id = 1
        self._next_candidate_id = 1
        self._next_inaccessible_id = 1
        self._root_index = 0
        self._root_total = 0
        self._error_text = ""
        self._last_commit_check = 0.0

    # ------------------------------------------------------------------ public
    def run(self) -> int:
        self._prepare_roots()
        self._writer = ScanWriter(self.db_path, self.config.scan_id)
        self._root_total = len(self._canonical_roots)
        used, free, total = self._drive_usage()
        self._writer.update_scan_usage(used, free, total)
        status = "completado"
        try:
            for index, root in enumerate(self._canonical_roots):
                self._root_index = index
                if self._is_cancelled():
                    break
                self._scan_root(root)
            if not self._is_cancelled():
                self._add_special_components()
            if self._is_cancelled():
                status = "cancelado"
            self._emit_progress(force=True)
            self._writer.finalize(
                status=status,
                cancelled=self._cancelled,
                duration=time.monotonic() - self.started,
                total_bytes=self._bytes,
                alloc_bytes=self._alloc,
                file_count=self._files,
                dir_count=self._dirs,
                inaccessible_count=self._inaccessible,
                used_bytes=used,
                free_bytes=free,
                total_disk_bytes=total,
                categories={k: v for k, v in self._categories.items() if v},
                error=self._error_text,
            )
        except Exception as exc:  # noqa: BLE001 - se registra y se devuelve al hilo
            self._error_text = f"{type(exc).__name__}: {exc}"
            try:
                self._writer.finalize(
                    status="error",
                    cancelled=self._cancelled,
                    duration=time.monotonic() - self.started,
                    total_bytes=self._bytes,
                    alloc_bytes=self._alloc,
                    file_count=self._files,
                    dir_count=self._dirs,
                    inaccessible_count=self._inaccessible,
                    used_bytes=used,
                    free_bytes=free,
                    total_disk_bytes=total,
                    categories={k: v for k, v in self._categories.items() if v},
                    error=self._error_text,
                )
            except Exception:
                pass
            raise
        finally:
            if self._writer is not None:
                self._writer.close()
        return self.config.scan_id

    # --------------------------------------------------------------- internals
    def _prepare_roots(self) -> None:
        roots: list[str] = []
        candidates: list[str] = []
        for root in self.config.roots:
            normalized = normalize_path(root)
            if not normalized or not os.path.lexists(normalized):
                continue
            if normalized not in candidates:
                candidates.append(normalized)
        candidates.sort(key=len)
        for candidate in candidates:
            if any(path_is_within(candidate, existing) for existing in roots):
                continue
            roots.append(candidate)
        self._canonical_roots = roots
        exclusions = list(self.config.exclusions) + [str(app_data_dir())]
        self._exclusions = [os.path.normcase(normalize_path(p)).rstrip("\\") + "\\" for p in exclusions if p]

    def _is_excluded(self, path: str) -> bool:
        key = os.path.normcase(path)
        for prefix in self._exclusions:
            if key == prefix.rstrip("\\") or key.startswith(prefix):
                return True
        return False

    def _is_cancelled(self) -> bool:
        if self._cancelled:
            return True
        if self.cancel_check():
            self._cancelled = True
            return True
        return False

    def _drive_usage(self) -> tuple[int, int, int]:
        drives: list[str] = []
        for root in self._canonical_roots:
            drive, _ = os.path.splitdrive(root)
            if not drive:
                continue
            try:
                drive_type = get_drive_type(drive + "\\")
            except OSError:
                drive_type = 3
            if drive_type in (2, 3):
                drive_root = drive + "\\"
                if drive_root not in drives:
                    drives.append(drive_root)
        used = free = total = 0
        for drive in drives:
            try:
                usage = psutil.disk_usage(drive)
                used += int(usage.used)
                free += int(usage.free)
                total += int(usage.total)
            except (OSError, PermissionError):
                continue
        return used, free, total

    def _scan_root(self, root: str) -> None:
        try:
            st = os.stat(root, follow_symlinks=False)
        except OSError as exc:
            self._add_inaccessible(root, exc)
            return
        attrs = getattr(st, "st_file_attributes", 0)
        flags = get_file_flags(attrs)
        name = os.path.basename(root.rstrip("\\/")) or root.rstrip("\\/")
        dir_id = self._new_dir_id()
        self._dirs += 1
        frame = _Frame(
            path=root,
            name=name,
            dir_id=dir_id,
            parent_id=None,
            depth=0,
            mtime=float(st.st_mtime),
            attrs=attrs,
            flags=flags,
            is_root=True,
        )
        self._writer.add_dir(dir_id, None, root, name, frame.mtime, attrs, flags, 0)
        self._open_frame(frame)
        stack: list[_Frame] = [frame]
        while stack:
            if self._is_cancelled():
                break
            current = stack[-1]
            if current.iterator is None:
                self._close_frame(stack)
                continue
            try:
                entry = next(current.iterator)
            except StopIteration:
                self._close_frame(stack)
                continue
            except OSError as exc:
                self._add_inaccessible(current.path, exc)
                self._close_frame(stack)
                continue
            self._current_path = entry.path
            self._process_entry(entry, current, stack)
            self._emit_progress()
        if self._is_cancelled():
            while stack:
                self._close_frame(stack, partial=True)

    def _open_frame(self, frame: _Frame) -> None:
        try:
            frame.iterator = os.scandir(frame.path)
        except OSError as exc:
            self._add_inaccessible(frame.path, exc)
            frame.iterator = None

    def _new_dir_id(self) -> int:
        value = self._next_dir_id
        self._next_dir_id += 1
        return value

    def _new_file_id(self) -> int:
        value = self._next_file_id
        self._next_file_id += 1
        return value

    def _new_candidate_id(self) -> int:
        value = self._next_candidate_id
        self._next_candidate_id += 1
        return value

    def _new_inaccessible_id(self) -> int:
        value = self._next_inaccessible_id
        self._next_inaccessible_id += 1
        return value

    def _process_entry(
        self, entry: os.DirEntry, frame: _Frame, stack: list[_Frame]
    ) -> None:
        path = entry.path
        if self._is_excluded(path):
            return
        try:
            # os.stat (a diferencia de DirEntry.stat en Windows) rellena st_nlink,
            # st_ino y st_dev, necesarios para no contar enlaces físicos dos veces.
            st = os.stat(path, follow_symlinks=False)
        except OSError as exc:
            self._add_inaccessible(path, exc)
            return
        attrs = getattr(st, "st_file_attributes", 0)
        flags = get_file_flags(attrs)
        is_directory = bool(attrs & FILE_ATTRIBUTE_DIRECTORY)
        if is_directory:
            self._process_directory(entry, frame, stack, st, attrs, flags)
        else:
            self._process_file(entry, frame, st, attrs, flags)

    def _process_directory(
        self,
        entry: os.DirEntry,
        frame: _Frame,
        stack: list[_Frame],
        st: os.stat_result,
        attrs: int,
        flags: int,
    ) -> None:
        path = entry.path
        if self._is_cancelled():
            return
        if is_reparse_point(attrs) or is_cloud_placeholder(attrs):
            dir_id = self._new_dir_id()
            self._dirs += 1
            flag_text = flags | FLAG_REPARSE
            reason = "Enlace, punto de reanálisis o carpeta en la nube omitida"
            self._writer.add_dir(
                dir_id,
                frame.dir_id,
                path,
                entry.name,
                float(st.st_mtime),
                attrs,
                flag_text,
                frame.depth + 1,
            )
            self._writer.update_dir(dir_id, 0, 0, 0, 0)
            self._add_inaccessible(path, OSError(reason), count_only=False)
            frame.dir_count += 1
            return
        dir_id = self._new_dir_id()
        self._dirs += 1
        reason = protected_reason(path, True)
        if reason:
            flags |= FLAG_PROTECTED
        child = _Frame(
            path=path,
            name=entry.name,
            dir_id=dir_id,
            parent_id=frame.dir_id,
            depth=frame.depth + 1,
            mtime=float(st.st_mtime),
            attrs=attrs,
            flags=flags,
        )
        self._writer.add_dir(
            dir_id, frame.dir_id, path, entry.name, child.mtime, attrs, flags, child.depth
        )
        self._open_frame(child)
        stack.append(child)

    def _process_file(
        self,
        entry: os.DirEntry,
        frame: _Frame,
        st: os.stat_result,
        attrs: int,
        flags: int,
    ) -> None:
        path = entry.path
        logical = max(0, int(st.st_size))
        mtime = float(st.st_mtime)
        category = classify_file(path, entry.name, attrs)
        counted_size = logical
        alloc = logical
        if is_reparse_point(attrs):
            flags |= FLAG_REPARSE
            counted_size = 0
            alloc = 0
        elif is_cloud_placeholder(attrs):
            flags |= FLAG_CLOUD
            alloc = 0
        else:
            nlink = int(getattr(st, "st_nlink", 1) or 1)
            if nlink > 1:
                inode = (int(getattr(st, "st_dev", 0) or 0), int(getattr(st, "st_ino", 0) or 0))
                if inode in self._seen_hardlinks:
                    flags |= FLAG_HARDLINK_DUP
                    counted_size = 0
                    alloc = 0
                else:
                    self._seen_hardlinks.add(inode)
            if counted_size and (
                counted_size >= ALLOC_CHECK_THRESHOLD
                or attrs & (FILE_ATTRIBUTE_COMPRESSED | FILE_ATTRIBUTE_SPARSE_FILE)
            ):
                alloc = get_allocated_size(path, counted_size)
                if alloc < 0:
                    alloc = counted_size

        file_id = self._new_file_id()
        self._writer.add_file(
            file_id,
            frame.dir_id,
            entry.name,
            counted_size,
            alloc,
            mtime,
            attrs,
            flags,
            category,
        )
        self._files += 1
        self._bytes += counted_size
        self._alloc += alloc
        frame.file_count += 1
        frame.size += counted_size
        frame.alloc += alloc
        self._categories[category] += counted_size

        if self._should_check_candidate(entry.name, counted_size, category):
            reason = protected_reason(path, False)
            if reason:
                flags |= FLAG_PROTECTED
            spec = candidate_for_file(path, entry.name, counted_size, mtime, category)
            if spec is not None:
                self._writer.add_candidate(self._new_candidate_id(), spec)

    @staticmethod
    def _should_check_candidate(name: str, size: int, category: str) -> bool:
        lower_name = name.casefold()
        if lower_name in {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "bootmgr", "bcd", "thumbs.db", "desktop.ini"}:
            return True
        if category in {"temporales", "caches"}:
            return True
        if size >= 25 * 1024 * 1024:
            return True
        return False

    def _close_frame(self, stack: list[_Frame], partial: bool = False) -> None:
        if not stack:
            return
        frame = stack.pop()
        try:
            if frame.iterator is not None:
                frame.iterator.close()
        except (OSError, ValueError):
            pass
        frame.iterator = None
        self._writer.update_dir(
            frame.dir_id, frame.size, frame.alloc, frame.file_count, frame.dir_count
        )
        if not partial and not frame.is_root and frame.size > 0:
            spec = candidate_for_dir(
                frame.path, frame.name, frame.size, frame.mtime, self._category_for_dir(frame)
            )
            if spec is not None:
                self._writer.add_candidate(self._new_candidate_id(), spec)
        if stack:
            parent = stack[-1]
            parent.size += frame.size
            parent.alloc += frame.alloc
            parent.file_count += frame.file_count
            parent.dir_count += 1 + frame.dir_count

    @staticmethod
    def _category_for_dir(frame: _Frame) -> str:
        lower = "\\" + frame.path.replace("/", "\\").lower()
        if "\\windows" in lower and ("\\temp\\" in lower or "\\cache" in lower):
            return "temporales" if "\\temp\\" in lower else "caches"
        if "\\temp" in lower or "\\tmp" in lower:
            return "temporales"
        if "\\cache" in lower or "\\cacheddata" in lower or "\\gpucache" in lower:
            return "caches"
        if any(marker in lower for marker in ("node_modules", "__pycache__", ".gradle", ".m2", ".nuget")):
            return "caches"
        if any(marker in lower for marker in ("\\docker", "\\wsl")):
            return "maquinas_virtuales"
        if any(marker in lower for marker in ("steamapps", "epic games", "gog games")):
            return "videojuegos"
        return "otros"

    def _add_inaccessible(self, path: str, exc: BaseException, count_only: bool = False) -> None:
        self._inaccessible += 1
        if self._inaccessible <= MAX_INACCESSIBLE_ROWS and not count_only:
            self._writer.add_inaccessible(
                self._new_inaccessible_id(), path, f"{type(exc).__name__}: {exc}"
            )

    def _add_special_components(self) -> None:
        drive_roots: list[str] = []
        for root in self._canonical_roots:
            if os.path.splitdrive(root)[1].strip("\\/") == "":
                drive_roots.append(root)
        if not drive_roots:
            return
        for spec in special_components(drive_roots):
            if self._writer.candidate_path_exists(spec.path, spec.is_dir):
                continue
            self._writer.add_candidate(self._new_candidate_id(), spec)

    def _emit_progress(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_progress < self.config.progress_interval:
            return
        self._last_progress = now
        if self.progress_callback:
            self.progress_callback(
                ScanProgress(
                    scan_id=self.config.scan_id,
                    label=self.config.label,
                    current_path=self._current_path,
                    files=self._files,
                    dirs=self._dirs,
                    bytes=self._bytes,
                    elapsed=now - self.started,
                    inaccessible=self._inaccessible,
                    root_index=self._root_index,
                    root_total=self._root_total,
                    cancelled=self._cancelled,
                )
            )
        # Deja respirar al hilo de interfaz en escaneos muy rápidos.
        if self._writer is not None and now - self._last_commit_check >= 0.5:
            self._last_commit_check = now
            self._writer.maybe_commit()
