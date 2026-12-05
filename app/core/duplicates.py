"""Detección de archivos duplicados por tamaño, hash parcial y SHA-256 completo."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from app.core.models import DuplicateFile, DuplicateGroup
from app.services.logging_service import setup_logging
from app.utils.paths import cache_dir, normalize_path, path_is_within
from app.utils.winapi import is_cloud_placeholder, is_reparse_point

PARTIAL_CHUNK = 64 * 1024
FULL_CHUNK = 1024 * 1024


@dataclass(slots=True)
class DuplicateProgress:
    phase: str
    files: int
    groups: int
    hashed: int
    total_to_hash: int
    current: str
    elapsed: float
    errors: int = 0


class DuplicateFinder:
    def __init__(
        self,
        roots: list[str],
        min_size: int,
        exclusions: list[str] | None = None,
        *,
        progress_callback: Callable[[DuplicateProgress], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> None:
        self.roots = [normalize_path(r) for r in roots if r and os.path.exists(r)]
        self.min_size = max(1, int(min_size))
        self.exclusions = [os.path.normcase(normalize_path(p)) for p in (exclusions or [])]
        self.progress_callback = progress_callback
        self.cancel_check = cancel_check or (lambda: False)
        self.cancelled = False
        self.errors = 0
        self.files = 0
        self.started = time.monotonic()
        self._last_progress = 0.0
        self._staging_path = cache_dir() / f"duplicates_{os.getpid()}_{int(time.time())}.sqlite"
        self._staging: sqlite3.Connection | None = None
        self._cancelled_cleanup = False

    def run(self) -> list[DuplicateGroup]:
        self._staging = sqlite3.connect(str(self._staging_path), timeout=30, isolation_level=None)
        self._staging.execute("PRAGMA journal_mode=OFF")
        self._staging.execute("PRAGMA synchronous=OFF")
        self._staging.execute("PRAGMA temp_store=FILE")
        self._staging.execute(
            "CREATE TABLE staged (path TEXT PRIMARY KEY, size INTEGER NOT NULL, mtime REAL)"
        )
        try:
            self._collect()
            if self._is_cancelled():
                return []
            groups = self._find_duplicates()
            return [] if self._is_cancelled() else groups
        finally:
            try:
                self._staging.close()
            except sqlite3.Error:
                pass
            try:
                self._staging_path.unlink(missing_ok=True)
            except OSError:
                pass

    # --------------------------------------------------------------- scanning
    def _collect(self) -> None:
        seen_inodes: set[tuple[int, int]] = set()
        seen_paths: set[str] = set()
        buffer: list[tuple[str, int, float]] = []
        for root in self.roots:
            if self._is_cancelled():
                return
            stack = [root]
            while stack:
                if self._is_cancelled():
                    return
                current = stack.pop()
                try:
                    iterator = os.scandir(current)
                except OSError:
                    self.errors += 1
                    continue
                with iterator:
                    for entry in iterator:
                        if self._is_cancelled():
                            return
                        path = entry.path
                        if self._excluded(path):
                            continue
                        try:
                            st = os.stat(path, follow_symlinks=False)
                        except OSError:
                            self.errors += 1
                            continue
                        attrs = getattr(st, "st_file_attributes", 0)
                        if is_reparse_point(attrs) or is_cloud_placeholder(attrs):
                            continue
                        try:
                            is_dir = entry.is_dir(follow_symlinks=False)
                        except OSError:
                            is_dir = bool(attrs & 0x10)
                        if is_dir:
                            stack.append(path)
                            continue
                        size = int(st.st_size)
                        if size < self.min_size:
                            continue
                        nlink = int(getattr(st, "st_nlink", 1) or 1)
                        dev = int(getattr(st, "st_dev", 0) or 0)
                        ino = int(getattr(st, "st_ino", 0) or 0)
                        if nlink > 1:
                            key = (dev, ino)
                            if key in seen_inodes:
                                continue
                            seen_inodes.add(key)
                        norm = os.path.normcase(path)
                        if norm in seen_paths:
                            continue
                        seen_paths.add(norm)
                        buffer.append((path, size, float(st.st_mtime)))
                        self.files += 1
                        if len(buffer) >= 1000:
                            self._flush(buffer)
                            buffer.clear()
                        self._emit_progress("scan")
            if buffer:
                self._flush(buffer)
                buffer.clear()
        self._emit_progress("scan", force=True)

    def _flush(self, buffer: list[tuple[str, int, float]]) -> None:
        if self._staging is None or not buffer:
            return
        self._staging.executemany(
            "INSERT OR IGNORE INTO staged (path,size,mtime) VALUES (?,?,?)",
            buffer,
        )
        self._emit_progress("scan")

    def _excluded(self, path: str) -> bool:
        key = os.path.normcase(path)
        for prefix in self.exclusions:
            if key == prefix or key.startswith(prefix.rstrip("\\") + "\\"):
                return True
        return False

    # ------------------------------------------------------------ comparison
    def _find_duplicates(self) -> list[DuplicateGroup]:
        if self._staging is None:
            return []
        self._staging.execute("CREATE INDEX idx_staged_size ON staged(size)")
        groups = self._staging.execute(
            "SELECT size, COUNT(*) AS c FROM staged GROUP BY size HAVING c > 1 ORDER BY size DESC"
        ).fetchall()
        total_sizes = sum(int(row[1]) for row in groups)
        self._emit_progress("hash", force=True)
        result: list[DuplicateGroup] = []
        hashed = 0
        for size, _count in groups:
            if self._is_cancelled():
                break
            rows = self._staging.execute(
                "SELECT path,size,mtime FROM staged WHERE size=? ORDER BY path", (int(size),)
            ).fetchall()
            if len(rows) < 2:
                continue
            partial_groups: dict[str, list[sqlite3.Row]] = {}
            for row in rows:
                if self._is_cancelled():
                    break
                try:
                    digest = self._partial_hash(row[0], int(row[1]))
                except OSError:
                    self.errors += 1
                    continue
                partial_groups.setdefault(digest, []).append(row)
            for partial_rows in partial_groups.values():
                if len(partial_rows) < 2:
                    continue
                full_groups: dict[str, list[sqlite3.Row]] = {}
                for row in partial_rows:
                    if self._is_cancelled():
                        break
                    try:
                        digest = self._full_hash(row[0])
                    except OSError:
                        self.errors += 1
                        continue
                    finally:
                        hashed += 1
                        self._emit_progress("hash", hashed=hashed, total=total_sizes)
                    full_groups.setdefault(digest, []).append(row)
                for digest, final_rows in full_groups.items():
                    if len(final_rows) < 2:
                        continue
                    files = [
                        DuplicateFile(path=row[0], size=int(row[1]), mtime=float(row[2] or 0))
                        for row in final_rows
                    ]
                    result.append(
                        DuplicateGroup(size=int(size), digest=digest, files=files)
                    )
            self._emit_progress("hash", hashed=hashed, total=total_sizes)
        result.sort(key=lambda group: group.recoverable, reverse=True)
        self._emit_progress("done", hashed=hashed, total=total_sizes, force=True,
                            groups=len(result))
        return result

    def _partial_hash(self, path: str, size: int) -> str:
        hasher = hashlib.sha256()
        with open(path, "rb") as handle:
            if size <= PARTIAL_CHUNK * 2:
                while True:
                    chunk = handle.read(FULL_CHUNK)
                    if not chunk:
                        break
                    hasher.update(chunk)
            else:
                hasher.update(handle.read(PARTIAL_CHUNK))
                handle.seek(-PARTIAL_CHUNK, os.SEEK_END)
                hasher.update(handle.read(PARTIAL_CHUNK))
        return hasher.hexdigest()

    def _full_hash(self, path: str) -> str:
        hasher = hashlib.sha256()
        with open(path, "rb") as handle:
            while True:
                if self._is_cancelled():
                    break
                chunk = handle.read(FULL_CHUNK)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()

    def _is_cancelled(self) -> bool:
        if self.cancelled:
            return True
        if self.cancel_check():
            self.cancelled = True
            return True
        return False

    def _emit_progress(
        self,
        phase: str,
        *,
        hashed: int = 0,
        total: int = 0,
        groups: int = 0,
        force: bool = False,
    ) -> None:
        now = time.monotonic()
        if not force and now - self._last_progress < 0.3:
            return
        self._last_progress = now
        if self.progress_callback:
            self.progress_callback(
                DuplicateProgress(
                    phase=phase,
                    files=self.files,
                    groups=groups,
                    hashed=hashed,
                    total_to_hash=total,
                    current="",
                    elapsed=now - self.started,
                    errors=self.errors,
                )
            )


class DuplicateWorker(QThread):
    progress = Signal(object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        roots: list[str],
        min_size: int,
        exclusions: list[str] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.roots = roots
        self.min_size = min_size
        self.exclusions = exclusions or []
        self.cancel_event = threading.Event()

    def run(self) -> None:
        logger = setup_logging()
        finder = DuplicateFinder(
            self.roots,
            self.min_size,
            self.exclusions,
            progress_callback=self.progress.emit,
            cancel_check=self.cancel_event.is_set,
        )
        try:
            groups = finder.run()
            self.done.emit(groups)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error en la detección de duplicados")
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def cancel(self) -> None:
        self.cancel_event.set()
