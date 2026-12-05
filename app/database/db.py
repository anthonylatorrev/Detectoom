"""Base de datos SQLite de Detectoom: resultados de análisis, historial y estimaciones."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from app.core.cleanup import CandidateSpec, dedupe_candidates_for_total
from app.core.models import (
    CandidateRow,
    CATEGORY_NAMES,
    DirRow,
    FileRow,
    ScanSummary,
)
from app.utils.paths import database_path


def _now_text() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _parse_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default


SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    location TEXT NOT NULL,
    roots_json TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'location',
    status TEXT NOT NULL DEFAULT 'en_progreso',
    cancelled INTEGER NOT NULL DEFAULT 0,
    duration REAL NOT NULL DEFAULT 0,
    total_bytes INTEGER NOT NULL DEFAULT 0,
    alloc_bytes INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    dir_count INTEGER NOT NULL DEFAULT 0,
    inaccessible_count INTEGER NOT NULL DEFAULT 0,
    recoverable_bytes INTEGER NOT NULL DEFAULT 0,
    used_bytes INTEGER NOT NULL DEFAULT 0,
    free_bytes INTEGER NOT NULL DEFAULT 0,
    total_disk_bytes INTEGER NOT NULL DEFAULT 0,
    categories_json TEXT NOT NULL DEFAULT '{}',
    error TEXT NOT NULL DEFAULT '',
    app_version TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS dirs (
    scan_id INTEGER NOT NULL,
    id INTEGER NOT NULL,
    parent_id INTEGER,
    path TEXT NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    alloc_size INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    dir_count INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    attrs INTEGER NOT NULL DEFAULT 0,
    flags INTEGER NOT NULL DEFAULT 0,
    depth INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (scan_id, id)
);
CREATE TABLE IF NOT EXISTS files (
    scan_id INTEGER NOT NULL,
    id INTEGER NOT NULL,
    dir_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    alloc_size INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    attrs INTEGER NOT NULL DEFAULT 0,
    flags INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT 'otros',
    PRIMARY KEY (scan_id, id)
);
CREATE TABLE IF NOT EXISTS candidates (
    scan_id INTEGER NOT NULL,
    id INTEGER NOT NULL,
    path TEXT NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    is_dir INTEGER NOT NULL DEFAULT 0,
    level TEXT NOT NULL DEFAULT 'amarillo',
    reason TEXT NOT NULL DEFAULT '',
    consequence TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'otros',
    deletable INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (scan_id, id)
);
CREATE TABLE IF NOT EXISTS inaccessible (
    scan_id INTEGER NOT NULL,
    id INTEGER NOT NULL,
    path TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (scan_id, id)
);
CREATE TABLE IF NOT EXISTS deletions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER,
    batch_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    path TEXT NOT NULL,
    size INTEGER NOT NULL DEFAULT 0,
    level TEXT NOT NULL DEFAULT 'amarillo',
    success INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS app_estimates (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL DEFAULT 0,
    measured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scans_started ON scans(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_scans_location ON scans(location);
CREATE INDEX IF NOT EXISTS idx_dirs_parent ON dirs(scan_id, parent_id);
CREATE INDEX IF NOT EXISTS idx_dirs_size ON dirs(scan_id, size DESC);
CREATE INDEX IF NOT EXISTS idx_dirs_path ON dirs(scan_id, path);
CREATE INDEX IF NOT EXISTS idx_files_dir ON files(scan_id, dir_id);
CREATE INDEX IF NOT EXISTS idx_files_size ON files(scan_id, size DESC);
CREATE INDEX IF NOT EXISTS idx_files_category ON files(scan_id, category, size DESC);
CREATE INDEX IF NOT EXISTS idx_files_name ON files(scan_id, name);
CREATE INDEX IF NOT EXISTS idx_candidates_scan ON candidates(scan_id, level, size DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_candidates_unique ON candidates(scan_id, path, is_dir);
CREATE INDEX IF NOT EXISTS idx_inaccessible_scan ON inaccessible(scan_id);
CREATE INDEX IF NOT EXISTS idx_deletions_scan ON deletions(scan_id, timestamp DESC);
"""

VISIBLE_DIR = "((flags & 1) = 0)"
VISIBLE_FILE = "((flags & 1) = 0)"

SORT_DIR_COLUMNS = {
    "name": "name",
    "size": "size",
    "date": "mtime",
    "type": "name",
    "files": "file_count",
}
SORT_FILE_COLUMNS = {
    "name": "name",
    "size": "size",
    "date": "mtime",
    "type": "category",
}


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or database_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self._configure(self.conn)
        self._migrate()

    @staticmethod
    def _configure(conn: sqlite3.Connection) -> None:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-16000")
        conn.execute("PRAGMA temp_store=FILE")
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("PRAGMA busy_timeout=30000")

    def _migrate(self) -> None:
        self.conn.executescript(SCHEMA)
        version = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
        if version < 1:
            self.conn.execute("PRAGMA user_version=1")

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------ scans
    def create_scan(self, label: str, roots: Sequence[str], mode: str) -> int:
        now = _now_text()
        cursor = self.conn.execute(
            """INSERT INTO scans (started_at, location, roots_json, mode, status)
               VALUES (?, ?, ?, ?, 'en_progreso')""",
            (now, label, _json(list(roots)), mode),
        )
        return int(cursor.lastrowid)

    def update_scan_started(self, scan_id: int, used: int, free: int, total: int) -> None:
        self.conn.execute(
            "UPDATE scans SET used_bytes=?, free_bytes=?, total_disk_bytes=? WHERE id=?",
            (used, free, total, scan_id),
        )

    def finalize_scan(
        self,
        scan_id: int,
        *,
        status: str,
        cancelled: bool,
        duration: float,
        total_bytes: int,
        alloc_bytes: int,
        file_count: int,
        dir_count: int,
        inaccessible_count: int,
        used_bytes: int,
        free_bytes: int,
        total_disk_bytes: int,
        categories: dict[str, int],
        error: str = "",
    ) -> None:
        recoverable = self.get_recoverable_summary(scan_id)[0]
        self.conn.execute(
            """UPDATE scans SET finished_at=?, status=?, cancelled=?, duration=?,
               total_bytes=?, alloc_bytes=?, file_count=?, dir_count=?,
               inaccessible_count=?, recoverable_bytes=?, used_bytes=?, free_bytes=?,
               total_disk_bytes=?, categories_json=?, error=? WHERE id=?""",
            (
                _now_text(),
                status,
                1 if cancelled else 0,
                duration,
                total_bytes,
                alloc_bytes,
                file_count,
                dir_count,
                inaccessible_count,
                recoverable,
                used_bytes,
                free_bytes,
                total_disk_bytes,
                _json(categories),
                error,
                scan_id,
            ),
        )

    def mark_scan_error(self, scan_id: int, message: str) -> None:
        self.conn.execute(
            "UPDATE scans SET status='error', finished_at=?, error=? WHERE id=?",
            (_now_text(), message, scan_id),
        )

    def get_scan_row(self, scan_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()

    def latest_scan_id(self, only_with_data: bool = True) -> int | None:
        if only_with_data:
            row = self.conn.execute(
                "SELECT id FROM scans WHERE status IN ('completado','cancelado') ORDER BY id DESC LIMIT 1"
            ).fetchone()
        else:
            row = self.conn.execute("SELECT id FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        return int(row[0]) if row else None

    def get_summary(self, scan_id: int) -> ScanSummary | None:
        row = self.get_scan_row(scan_id)
        if not row:
            return None
        categories = _parse_json(row["categories_json"], {})
        if not categories:
            categories = self.get_categories(scan_id)
        return ScanSummary(
            scan_id=int(row["id"]),
            location=row["location"],
            roots=_parse_json(row["roots_json"], []),
            mode=row["mode"],
            total_bytes=int(row["total_bytes"]),
            alloc_bytes=int(row["alloc_bytes"]),
            file_count=int(row["file_count"]),
            dir_count=int(row["dir_count"]),
            inaccessible_count=int(row["inaccessible_count"]),
            duration=float(row["duration"]),
            cancelled=bool(row["cancelled"]),
            status=row["status"],
            recoverable_bytes=int(row["recoverable_bytes"]),
            used_reported=int(row["used_bytes"]),
            free_reported=int(row["free_bytes"]),
            total_disk=int(row["total_disk_bytes"]),
            categories=categories,
            started_at=row["started_at"],
            finished_at=row["finished_at"] or "",
        )

    def list_scans(self, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM scans ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["categories"] = _parse_json(item.pop("categories_json", "{}"), {})
            item["roots"] = _parse_json(item.pop("roots_json", "[]"), [])
            result.append(item)
        return result

    def previous_scan_same_location(self, scan_id: int, location: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """SELECT * FROM scans WHERE id < ? AND location=? AND status IN ('completado','cancelado')
               ORDER BY id DESC LIMIT 1""",
            (scan_id, location),
        ).fetchone()
        if not row:
            return None
        item = dict(row)
        item["categories"] = _parse_json(item.pop("categories_json", "{}"), {})
        item["roots"] = _parse_json(item.pop("roots_json", "[]"), [])
        return item

    def delete_scan(self, scan_id: int) -> None:
        with self._transaction():
            for table in ("files", "dirs", "candidates", "inaccessible", "deletions"):
                self.conn.execute(f"DELETE FROM {table} WHERE scan_id=?", (scan_id,))
            self.conn.execute("DELETE FROM scans WHERE id=?", (scan_id,))

    def delete_all_history(self) -> None:
        with self._transaction():
            for table in ("files", "dirs", "candidates", "inaccessible", "deletions", "scans"):
                self.conn.execute(f"DELETE FROM {table}")

    def prune_scans(self, keep: int) -> None:
        keep = max(1, int(keep))
        rows = self.conn.execute(
            "SELECT id FROM scans WHERE status != 'en_progreso' ORDER BY id DESC LIMIT -1 OFFSET ?",
            (keep,),
        ).fetchall()
        for row in rows:
            self.delete_scan(int(row[0]))

    def count_scans(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM scans").fetchone()[0])

    # ------------------------------------------------------------- categories
    def get_categories(self, scan_id: int) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT category, SUM(size) AS total FROM files WHERE scan_id=? GROUP BY category",
            (scan_id,),
        ).fetchall()
        return {row["category"]: int(row["total"] or 0) for row in rows}

    def _recompute_scan_totals(self, scan_id: int) -> None:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(size),0) AS total, COALESCE(SUM(alloc_size),0) AS alloc FROM files WHERE scan_id=?",
            (scan_id,),
        ).fetchone()
        categories = self.get_categories(scan_id)
        recoverable = self.get_recoverable_summary(scan_id)[0]
        self.conn.execute(
            "UPDATE scans SET total_bytes=?, alloc_bytes=?, categories_json=?, recoverable_bytes=? WHERE id=?",
            (int(row["total"]), int(row["alloc"]), _json(categories), recoverable, scan_id),
        )

    # ------------------------------------------------------------------- dirs
    def get_dir(self, scan_id: int, dir_id: int) -> DirRow | None:
        row = self.conn.execute(
            "SELECT * FROM dirs WHERE scan_id=? AND id=?", (scan_id, dir_id)
        ).fetchone()
        return self._dir_row(row) if row else None

    def get_dir_by_path(self, scan_id: int, path: str) -> DirRow | None:
        row = self.conn.execute(
            "SELECT * FROM dirs WHERE scan_id=? AND path=? ORDER BY id LIMIT 1", (scan_id, path)
        ).fetchone()
        return self._dir_row(row) if row else None

    def get_root_dirs(self, scan_id: int) -> list[DirRow]:
        rows = self.conn.execute(
            "SELECT * FROM dirs WHERE scan_id=? AND parent_id IS NULL ORDER BY id", (scan_id,)
        ).fetchall()
        return [self._dir_row(row) for row in rows]

    @staticmethod
    def _dir_row(row: sqlite3.Row) -> DirRow:
        return DirRow(
            id=int(row["id"]),
            scan_id=int(row["scan_id"]),
            parent_id=int(row["parent_id"]) if row["parent_id"] is not None else None,
            path=row["path"],
            name=row["name"],
            size=int(row["size"]),
            alloc_size=int(row["alloc_size"]),
            file_count=int(row["file_count"]),
            dir_count=int(row["dir_count"]),
            mtime=float(row["mtime"]),
            attrs=int(row["attrs"]),
            flags=int(row["flags"]),
            depth=int(row["depth"]),
        )

    def get_dir_children(
        self,
        scan_id: int,
        parent_id: int,
        *,
        limit: int = 5000,
        offset: int = 0,
        search: str = "",
        show_hidden: bool = True,
        sort_by: str = "size",
        descending: bool = True,
    ) -> list[DirRow]:
        conditions = ["scan_id=?", "parent_id=?"]
        params: list[Any] = [scan_id, parent_id]
        if search:
            conditions.append("name LIKE ?")
            params.append(f"%{search}%")
        if not show_hidden:
            conditions.append(VISIBLE_DIR)
        column = SORT_DIR_COLUMNS.get(sort_by, "size")
        direction = "DESC" if descending else "ASC"
        params.extend([limit, offset])
        rows = self.conn.execute(
            f"SELECT * FROM dirs WHERE {' AND '.join(conditions)} "
            f"ORDER BY {column} {direction}, name COLLATE NOCASE LIMIT ? OFFSET ?",
            params,
        ).fetchall()
        return [self._dir_row(row) for row in rows]

    def get_files_in_dir(
        self,
        scan_id: int,
        dir_id: int,
        *,
        limit: int = 5000,
        offset: int = 0,
        search: str = "",
        show_hidden: bool = True,
        sort_by: str = "size",
        descending: bool = True,
    ) -> list[FileRow]:
        conditions = ["f.scan_id=?", "f.dir_id=?"]
        params: list[Any] = [scan_id, dir_id]
        if search:
            conditions.append("f.name LIKE ?")
            params.append(f"%{search}%")
        if not show_hidden:
            conditions.append("(f.flags & 1) = 0")
        column = SORT_FILE_COLUMNS.get(sort_by, "f.size")
        if column == "size":
            column = "f.size"
        elif column == "name":
            column = "f.name"
        elif column == "mtime":
            column = "f.mtime"
        elif column == "category":
            column = "f.category"
        direction = "DESC" if descending else "ASC"
        params.extend([limit, offset])
        rows = self.conn.execute(
            f"""SELECT f.*, d.path AS dir_path FROM files f
                JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                WHERE {' AND '.join(conditions)}
                ORDER BY {column} {direction}, f.name COLLATE NOCASE LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
        return [self._file_row(row) for row in rows]

    def get_dir_table(
        self,
        scan_id: int,
        dir_id: int,
        *,
        limit: int = 2000,
        offset: int = 0,
        search: str = "",
        show_hidden: bool = True,
        sort_by: str = "size",
        descending: bool = True,
    ) -> list[dict[str, Any]]:
        fetch = max(limit + offset, limit)
        dirs = self.get_dir_children(
            scan_id,
            dir_id,
            limit=fetch,
            offset=0,
            search=search,
            show_hidden=show_hidden,
            sort_by=sort_by,
            descending=descending,
        )
        files = self.get_files_in_dir(
            scan_id,
            dir_id,
            limit=fetch,
            offset=0,
            search=search,
            show_hidden=show_hidden,
            sort_by=sort_by,
            descending=descending,
        )
        items: list[dict[str, Any]] = []
        for item in dirs:
            items.append(
                {
                    "kind": "dir",
                    "id": item.id,
                    "name": item.name,
                    "path": item.path,
                    "size": item.size,
                    "alloc_size": item.alloc_size,
                    "mtime": item.mtime,
                    "category": "",
                    "flags": item.flags,
                    "file_count": item.file_count,
                    "dir_count": item.dir_count,
                    "is_dir": True,
                }
            )
        for item in files:
            items.append(
                {
                    "kind": "file",
                    "id": item.id,
                    "name": item.name,
                    "path": item.path,
                    "size": item.size,
                    "alloc_size": item.alloc_size,
                    "mtime": item.mtime,
                    "category": item.category,
                    "flags": item.flags,
                    "file_count": 0,
                    "dir_count": 0,
                    "is_dir": False,
                }
            )
        hidden_filter = lambda item: show_hidden or not (int(item["flags"]) & 1)
        items = [item for item in items if hidden_filter(item)]
        reverse = descending
        if sort_by == "size":
            items.sort(key=lambda i: (i["size"], i["name"].casefold()), reverse=reverse)
        elif sort_by == "name":
            items.sort(key=lambda i: i["name"].casefold(), reverse=reverse)
        elif sort_by == "date":
            items.sort(key=lambda i: (i["mtime"], i["name"].casefold()), reverse=reverse)
        elif sort_by == "type":
            items.sort(key=lambda i: (i["is_dir"], i["category"], i["name"].casefold()), reverse=reverse)
        return items[offset : offset + limit]

    @staticmethod
    def _file_row(row: sqlite3.Row) -> FileRow:
        dir_path = row["dir_path"] if "dir_path" in row.keys() else ""
        return FileRow(
            id=int(row["id"]),
            scan_id=int(row["scan_id"]),
            dir_id=int(row["dir_id"]),
            dir_path=dir_path,
            name=row["name"],
            size=int(row["size"]),
            alloc_size=int(row["alloc_size"]),
            mtime=float(row["mtime"]),
            attrs=int(row["attrs"]),
            flags=int(row["flags"]),
            category=row["category"],
        )

    def count_dir_children(self, scan_id: int, parent_id: int) -> int:
        return int(
            self.conn.execute(
                "SELECT COUNT(*) FROM dirs WHERE scan_id=? AND parent_id=?", (scan_id, parent_id)
            ).fetchone()[0]
        )

    def count_files_in_dir(self, scan_id: int, dir_id: int) -> int:
        return int(
            self.conn.execute(
                "SELECT COUNT(*) FROM files WHERE scan_id=? AND dir_id=?", (scan_id, dir_id)
            ).fetchone()[0]
        )

    # ------------------------------------------------------------------ files
    def get_file(self, scan_id: int, file_id: int) -> FileRow | None:
        row = self.conn.execute(
            """SELECT f.*, d.path AS dir_path FROM files f
               JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
               WHERE f.scan_id=? AND f.id=?""",
            (scan_id, file_id),
        ).fetchone()
        return self._file_row(row) if row else None

    def get_file_by_path(self, scan_id: int, path: str) -> FileRow | None:
        dir_path, name = os.path.split(path)
        row = self.conn.execute(
            """SELECT f.*, d.path AS dir_path FROM files f
               JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
               WHERE f.scan_id=? AND f.name=? AND d.path=? LIMIT 1""",
            (scan_id, name, dir_path),
        ).fetchone()
        return self._file_row(row) if row else None

    def get_top_files(self, scan_id: int, limit: int = 10, show_hidden: bool = True) -> list[FileRow]:
        conditions = ["f.scan_id=?"]
        params: list[Any] = [scan_id]
        if not show_hidden:
            conditions.append("(f.flags & 1) = 0")
        params.append(limit)
        rows = self.conn.execute(
            f"""SELECT f.*, d.path AS dir_path FROM files f
                JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                WHERE {' AND '.join(conditions)}
                ORDER BY f.size DESC, f.name COLLATE NOCASE LIMIT ?""",
            params,
        ).fetchall()
        return [self._file_row(row) for row in rows]

    def get_top_dirs(self, scan_id: int, limit: int = 10, show_hidden: bool = True) -> list[DirRow]:
        conditions = ["scan_id=?", "parent_id IS NOT NULL"]
        params: list[Any] = [scan_id]
        if not show_hidden:
            conditions.append(VISIBLE_DIR)
        params.append(limit)
        rows = self.conn.execute(
            f"""SELECT * FROM dirs WHERE {' AND '.join(conditions)}
                ORDER BY size DESC, name COLLATE NOCASE LIMIT ?""",
            params,
        ).fetchall()
        return [self._dir_row(row) for row in rows]

    def get_large_files(
        self,
        scan_id: int,
        min_size: int,
        *,
        limit: int = 500,
        offset: int = 0,
        name_filter: str = "",
        ext_filter: str = "",
        category: str = "",
        location_filter: str = "",
        date_from: float | None = None,
        date_to: float | None = None,
        show_hidden: bool = True,
        sort_by: str = "size",
        descending: bool = True,
    ) -> list[FileRow]:
        conditions = ["f.scan_id=?", "f.size >= ?"]
        params: list[Any] = [scan_id, int(min_size)]
        if name_filter:
            conditions.append("f.name LIKE ?")
            params.append(f"%{name_filter}%")
        if ext_filter:
            ext = ext_filter if ext_filter.startswith(".") else "." + ext_filter
            conditions.append("f.name LIKE ?")
            params.append(f"%{ext}")
        if category:
            conditions.append("f.category=?")
            params.append(category)
        if location_filter:
            conditions.append("(d.path = ? OR substr(d.path,1,?) = ?)")
            prefix = location_filter.rstrip("\\") + "\\"
            params.extend([location_filter, len(prefix), prefix])
        if date_from is not None:
            conditions.append("f.mtime >= ?")
            params.append(date_from)
        if date_to is not None:
            conditions.append("f.mtime <= ?")
            params.append(date_to)
        if not show_hidden:
            conditions.append("(f.flags & 1) = 0")
        column = {"size": "f.size", "name": "f.name", "date": "f.mtime", "type": "f.category"}.get(
            sort_by, "f.size"
        )
        direction = "DESC" if descending else "ASC"
        params.extend([limit, offset])
        rows = self.conn.execute(
            f"""SELECT f.*, d.path AS dir_path FROM files f
                JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                WHERE {' AND '.join(conditions)}
                ORDER BY {column} {direction}, f.name COLLATE NOCASE LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
        return [self._file_row(row) for row in rows]

    def count_large_files(
        self,
        scan_id: int,
        min_size: int,
        *,
        name_filter: str = "",
        ext_filter: str = "",
        category: str = "",
        location_filter: str = "",
        date_from: float | None = None,
        date_to: float | None = None,
        show_hidden: bool = True,
    ) -> int:
        conditions = ["f.scan_id=?", "f.size >= ?"]
        params: list[Any] = [scan_id, int(min_size)]
        if name_filter:
            conditions.append("f.name LIKE ?")
            params.append(f"%{name_filter}%")
        if ext_filter:
            ext = ext_filter if ext_filter.startswith(".") else "." + ext_filter
            conditions.append("f.name LIKE ?")
            params.append(f"%{ext}")
        if category:
            conditions.append("f.category=?")
            params.append(category)
        if location_filter:
            conditions.append("(d.path = ? OR substr(d.path,1,?) = ?)")
            prefix = location_filter.rstrip("\\") + "\\"
            params.extend([location_filter, len(prefix), prefix])
        if date_from is not None:
            conditions.append("f.mtime >= ?")
            params.append(date_from)
        if date_to is not None:
            conditions.append("f.mtime <= ?")
            params.append(date_to)
        if not show_hidden:
            conditions.append("(f.flags & 1) = 0")
        return int(
            self.conn.execute(
                f"""SELECT COUNT(*) FROM files f
                    JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                    WHERE {' AND '.join(conditions)}""",
                params,
            ).fetchone()[0]
        )

    def get_files_by_category(
        self,
        scan_id: int,
        category: str,
        *,
        limit: int = 500,
        offset: int = 0,
        search: str = "",
        show_hidden: bool = True,
    ) -> list[FileRow]:
        conditions = ["f.scan_id=?", "f.category=?"]
        params: list[Any] = [scan_id, category]
        if search:
            conditions.append("f.name LIKE ?")
            params.append(f"%{search}%")
        if not show_hidden:
            conditions.append("(f.flags & 1) = 0")
        params.extend([limit, offset])
        rows = self.conn.execute(
            f"""SELECT f.*, d.path AS dir_path FROM files f
                JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                WHERE {' AND '.join(conditions)}
                ORDER BY f.size DESC, f.name COLLATE NOCASE LIMIT ? OFFSET ?""",
            params,
        ).fetchall()
        return [self._file_row(row) for row in rows]

    def get_largest_file(self, scan_id: int) -> FileRow | None:
        rows = self.get_top_files(scan_id, limit=1)
        return rows[0] if rows else None

    def get_largest_dir(self, scan_id: int) -> DirRow | None:
        rows = self.get_top_dirs(scan_id, limit=1)
        return rows[0] if rows else None

    # ------------------------------------------------------------- candidates
    def get_candidates(
        self,
        scan_id: int,
        *,
        levels: Sequence[str] | None = None,
        search: str = "",
        limit: int = 1000,
        offset: int = 0,
        sort_by: str = "size",
    ) -> list[CandidateRow]:
        conditions = ["scan_id=?"]
        params: list[Any] = [scan_id]
        if levels:
            placeholders = ",".join("?" for _ in levels)
            conditions.append(f"level IN ({placeholders})")
            params.extend(levels)
        if search:
            conditions.append("(name LIKE ? OR path LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])
        column = {"size": "size", "name": "name", "level": "level"}.get(sort_by, "size")
        params.extend([limit, offset])
        rows = self.conn.execute(
            f"SELECT * FROM candidates WHERE {' AND '.join(conditions)} "
            f"ORDER BY {column} DESC, path COLLATE NOCASE LIMIT ? OFFSET ?",
            params,
        ).fetchall()
        return [self._candidate_row(row) for row in rows]

    def count_candidates(self, scan_id: int, levels: Sequence[str] | None = None) -> int:
        if levels:
            placeholders = ",".join("?" for _ in levels)
            return int(
                self.conn.execute(
                    f"SELECT COUNT(*) FROM candidates WHERE scan_id=? AND level IN ({placeholders})",
                    [scan_id, *levels],
                ).fetchone()[0]
            )
        return int(
            self.conn.execute(
                "SELECT COUNT(*) FROM candidates WHERE scan_id=?", (scan_id,)
            ).fetchone()[0]
        )

    def get_candidate(self, scan_id: int, candidate_id: int) -> CandidateRow | None:
        row = self.conn.execute(
            "SELECT * FROM candidates WHERE scan_id=? AND id=?", (scan_id, candidate_id)
        ).fetchone()
        return self._candidate_row(row) if row else None

    @staticmethod
    def _candidate_row(row: sqlite3.Row) -> CandidateRow:
        return CandidateRow(
            id=int(row["id"]),
            scan_id=int(row["scan_id"]),
            path=row["path"],
            name=row["name"],
            size=int(row["size"]),
            is_dir=bool(row["is_dir"]),
            level=row["level"],
            reason=row["reason"],
            consequence=row["consequence"],
            category=row["category"],
            deletable=bool(row["deletable"]),
        )

    def get_recoverable_summary(self, scan_id: int) -> tuple[int, int, int]:
        rows = self.conn.execute(
            "SELECT * FROM candidates WHERE scan_id=? AND level IN ('verde','amarillo') AND deletable=1",
            (scan_id,),
        ).fetchall()
        specs = [
            CandidateSpec(
                path=row["path"],
                name=row["name"],
                size=int(row["size"]),
                is_dir=bool(row["is_dir"]),
                level=row["level"],
                reason=row["reason"],
                consequence=row["consequence"],
                category=row["category"],
            )
            for row in rows
        ]
        return dedupe_candidates_for_total(specs)

    # ----------------------------------------------------------- inaccessible
    def get_inaccessible(self, scan_id: int, limit: int = 500) -> list[dict[str, str]]:
        rows = self.conn.execute(
            "SELECT path, error FROM inaccessible WHERE scan_id=? ORDER BY id LIMIT ?",
            (scan_id, limit),
        ).fetchall()
        return [{"path": row["path"], "error": row["error"]} for row in rows]

    def count_inaccessible(self, scan_id: int) -> int:
        return int(
            self.conn.execute(
                "SELECT COUNT(*) FROM inaccessible WHERE scan_id=?", (scan_id,)
            ).fetchone()[0]
        )

    # ------------------------------------------------------------- deletions
    def record_deletions(self, scan_id: int | None, batch_id: str, outcomes: Iterable[Any]) -> None:
        timestamp = _now_text()
        rows = []
        for outcome in outcomes:
            rows.append(
                (
                    scan_id,
                    batch_id,
                    timestamp,
                    outcome.path,
                    int(outcome.size),
                    getattr(outcome, "level", "amarillo"),
                    1 if outcome.success else 0,
                    outcome.error,
                )
            )
        if rows:
            self.conn.executemany(
                """INSERT INTO deletions (scan_id,batch_id,timestamp,path,size,level,success,error)
                   VALUES (?,?,?,?,?,?,?,?)""",
                rows,
            )

    def apply_deletions(self, scan_id: int, paths: Sequence[str]) -> None:
        normalized = [os.path.normpath(p) for p in paths]
        if not normalized:
            return
        with self._transaction():
            handled: list[str] = []
            for path in sorted(normalized, key=len):
                if any(_is_within_norm(path, parent) for parent in handled):
                    continue
                dir_row = self.conn.execute(
                    "SELECT * FROM dirs WHERE scan_id=? AND path=? ORDER BY id LIMIT 1",
                    (scan_id, path),
                ).fetchone()
                if dir_row:
                    self._remove_dir_subtree(scan_id, dir_row)
                    handled.append(path)
                    continue
                parent_path, name = os.path.split(path)
                file_row = self.conn.execute(
                    """SELECT f.* FROM files f
                       JOIN dirs d ON d.scan_id=f.scan_id AND d.id=f.dir_id
                       WHERE f.scan_id=? AND f.name=? AND d.path=? LIMIT 1""",
                    (scan_id, name, parent_path),
                ).fetchone()
                if file_row:
                    self._remove_file_row(scan_id, file_row)
                    handled.append(path)
            self._recompute_after_deletions(scan_id)
            self._reindex_if_needed(scan_id)

    def _remove_file_row(self, scan_id: int, file_row: sqlite3.Row) -> None:
        dir_id = int(file_row["dir_id"])
        size = int(file_row["size"])
        self._decrement_ancestors(scan_id, dir_id, size, 1, 0)
        self.conn.execute(
            "DELETE FROM files WHERE scan_id=? AND id=?", (scan_id, int(file_row["id"]))
        )
        self._remove_candidate_path(scan_id, os.path.join(
            self.conn.execute(
                "SELECT path FROM dirs WHERE scan_id=? AND id=?", (scan_id, dir_id)
            ).fetchone()["path"],
            file_row["name"],
        ))

    def _remove_dir_subtree(self, scan_id: int, dir_row: sqlite3.Row) -> None:
        path = dir_row["path"]
        prefix = path.rstrip("\\") + "\\"
        desc_rows = self.conn.execute(
            "SELECT * FROM dirs WHERE scan_id=? AND (path=? OR substr(path,1,?)=?)",
            (scan_id, path, len(prefix), prefix),
        ).fetchall()
        ids = {int(row["id"]) for row in desc_rows}
        if ids:
            placeholders = ",".join("?" for _ in ids)
            self.conn.execute(
                f"DELETE FROM files WHERE scan_id=? AND dir_id IN ({placeholders})",
                [scan_id, *ids],
            )
            self.conn.execute(
                f"DELETE FROM dirs WHERE scan_id=? AND id IN ({placeholders})",
                [scan_id, *ids],
            )
        self.conn.execute(
            "DELETE FROM candidates WHERE scan_id=? AND (path=? OR substr(path,1,?)=?)",
            (scan_id, path, len(prefix), prefix),
        )
        parent_id = dir_row["parent_id"]
        size = int(dir_row["size"])
        file_count = int(dir_row["file_count"])
        dir_count = 1 + int(dir_row["dir_count"])
        if parent_id is not None:
            self._decrement_ancestors(scan_id, int(parent_id), size, file_count, dir_count)

    def _decrement_ancestors(
        self, scan_id: int, dir_id: int, size: int, files: int, dirs_count: int
    ) -> None:
        current = dir_id
        seen: set[int] = set()
        while current is not None and current not in seen:
            seen.add(current)
            row = self.conn.execute(
                "SELECT parent_id FROM dirs WHERE scan_id=? AND id=?", (scan_id, current)
            ).fetchone()
            if not row:
                break
            self.conn.execute(
                """UPDATE dirs SET size=MAX(0,size-?), alloc_size=MAX(0,alloc_size-?),
                   file_count=MAX(0,file_count-?), dir_count=MAX(0,dir_count-?)
                   WHERE scan_id=? AND id=?""",
                (size, size, files, dirs_count, scan_id, current),
            )
            current = int(row["parent_id"]) if row["parent_id"] is not None else None

    def _remove_candidate_path(self, scan_id: int, path: str) -> None:
        norm = os.path.normpath(path)
        self.conn.execute(
            "DELETE FROM candidates WHERE scan_id=? AND path=?", (scan_id, norm)
        )

    def _recompute_after_deletions(self, scan_id: int) -> None:
        row = self.conn.execute(
            "SELECT total_bytes, alloc_bytes, file_count, dir_count FROM scans WHERE id=?",
            (scan_id,),
        ).fetchone()
        if not row:
            return
        files = self.conn.execute(
            "SELECT COUNT(*) AS c, COALESCE(SUM(size),0) AS s, COALESCE(SUM(alloc_size),0) AS a FROM files WHERE scan_id=?",
            (scan_id,),
        ).fetchone()
        dirs = self.conn.execute(
            "SELECT COUNT(*) AS c FROM dirs WHERE scan_id=?", (scan_id,)
        ).fetchone()
        categories = self.get_categories(scan_id)
        recoverable = self.get_recoverable_summary(scan_id)[0]
        self.conn.execute(
            """UPDATE scans SET total_bytes=?, alloc_bytes=?, file_count=?, dir_count=?,
               categories_json=?, recoverable_bytes=? WHERE id=?""",
            (
                int(files["s"]),
                int(files["a"]),
                int(files["c"]),
                int(dirs["c"]),
                _json(categories),
                recoverable,
                scan_id,
            ),
        )

    def _reindex_if_needed(self, scan_id: int) -> None:
        return

    def list_deletions(self, limit: int = 500) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """SELECT d.*, COALESCE(s.location, '') AS location
               FROM deletions d LEFT JOIN scans s ON s.id=d.scan_id
               ORDER BY d.id DESC LIMIT ?""",
            (int(limit),),
        ).fetchall()
        return [dict(row) for row in rows]

    def count_deletions(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM deletions").fetchone()[0])

    # ---------------------------------------------------------- app estimates
    def get_app_estimate(self, path: str) -> int | None:
        row = self.conn.execute(
            "SELECT size FROM app_estimates WHERE path=?", (os.path.normpath(path),)
        ).fetchone()
        return int(row["size"]) if row else None

    def set_app_estimate(self, path: str, size: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO app_estimates (path,size,measured_at) VALUES (?,?,?)",
            (os.path.normpath(path), int(size), _now_text()),
        )

    # --------------------------------------------------------------- helpers
    def _transaction(self):
        db = self

        class _Ctx:
            def __enter__(self_inner):
                db.conn.execute("BEGIN IMMEDIATE")

            def __exit__(self_inner, exc_type, exc, tb):
                if exc_type is None:
                    db.conn.execute("COMMIT")
                else:
                    db.conn.execute("ROLLBACK")
                return False

        return _Ctx()


def _is_within_norm(child: str, parent: str) -> bool:
    c = os.path.normcase(os.path.normpath(child))
    p = os.path.normcase(os.path.normpath(parent))
    return c == p or c.startswith(p.rstrip("\\") + "\\")


class ScanWriter:
    """Escritor dedicado para el hilo de escaneo; mantiene la UI independiente."""

    def __init__(self, path: str | Path, scan_id: int) -> None:
        self.path = str(path)
        self.scan_id = scan_id
        self.conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        Database._configure(self.conn)
        self._files: list[tuple[Any, ...]] = []
        self._pending = 0
        self._last_commit = time.monotonic()
        self.conn.execute("BEGIN")

    def add_dir(
        self,
        dir_id: int,
        parent_id: int | None,
        path: str,
        name: str,
        mtime: float,
        attrs: int,
        flags: int,
        depth: int,
    ) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO dirs
               (scan_id,id,parent_id,path,name,size,alloc_size,file_count,dir_count,mtime,attrs,flags,depth)
               VALUES (?,?,?,?,?,0,0,0,0,?,?,?,?)""",
            (self.scan_id, dir_id, parent_id, path, name, mtime, attrs, flags, depth),
        )
        self._pending += 1
        self.maybe_commit()

    def update_dir(
        self,
        dir_id: int,
        size: int,
        alloc: int,
        file_count: int,
        dir_count: int,
    ) -> None:
        self.conn.execute(
            """UPDATE dirs SET size=?, alloc_size=?, file_count=?, dir_count=?
               WHERE scan_id=? AND id=?""",
            (size, alloc, file_count, dir_count, self.scan_id, dir_id),
        )
        self._pending += 1
        self.maybe_commit()

    def add_file(
        self,
        file_id: int,
        dir_id: int,
        name: str,
        size: int,
        alloc: int,
        mtime: float,
        attrs: int,
        flags: int,
        category: str,
    ) -> None:
        self._files.append(
            (self.scan_id, file_id, dir_id, name, size, alloc, mtime, attrs, flags, category)
        )
        if len(self._files) >= 500:
            self.flush_files()

    def add_candidate(self, candidate_id: int, spec: CandidateSpec) -> None:
        self.conn.execute(
            """INSERT OR IGNORE INTO candidates
               (scan_id,id,path,name,size,is_dir,level,reason,consequence,category,deletable)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                self.scan_id,
                candidate_id,
                spec.path,
                spec.name,
                spec.size,
                1 if spec.is_dir else 0,
                spec.level,
                spec.reason,
                spec.consequence,
                spec.category,
                1 if spec.deletable else 0,
            ),
        )
        self._pending += 1
        self.maybe_commit()

    def add_inaccessible(self, item_id: int, path: str, error: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO inaccessible (scan_id,id,path,error) VALUES (?,?,?,?)",
            (self.scan_id, item_id, path, error[:500]),
        )
        self._pending += 1
        self.maybe_commit()

    def candidate_path_exists(self, path: str, is_dir: bool) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM candidates WHERE scan_id=? AND path=? AND is_dir=? LIMIT 1",
            (self.scan_id, os.path.normpath(path), 1 if is_dir else 0),
        ).fetchone()
        return row is not None

    def flush_files(self) -> None:
        if self._files:
            self.conn.executemany(
                """INSERT OR REPLACE INTO files
                   (scan_id,id,dir_id,name,size,alloc_size,mtime,attrs,flags,category)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                self._files,
            )
            self._pending += len(self._files)
            self._files.clear()
        self.maybe_commit()

    def maybe_commit(self) -> None:
        now = time.monotonic()
        if self._pending >= 1500 or (self._pending and now - self._last_commit >= 2.0):
            self.commit()

    def commit(self) -> None:
        self.flush_files_no_commit()
        if self.conn.in_transaction:
            self.conn.execute("COMMIT")
        self._pending = 0
        self._last_commit = time.monotonic()
        self.conn.execute("BEGIN")

    def flush_files_no_commit(self) -> None:
        if self._files:
            self.conn.executemany(
                """INSERT OR REPLACE INTO files
                   (scan_id,id,dir_id,name,size,alloc_size,mtime,attrs,flags,category)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                self._files,
            )
            self._pending += len(self._files)
            self._files.clear()

    def close(self) -> None:
        try:
            self.flush_files_no_commit()
            if self.conn.in_transaction:
                self.conn.execute("COMMIT")
        finally:
            self.conn.close()

    def update_scan_usage(self, used: int, free: int, total: int) -> None:
        self.conn.execute(
            "UPDATE scans SET used_bytes=?, free_bytes=?, total_disk_bytes=? WHERE id=?",
            (used, free, total, self.scan_id),
        )

    def finalize(
        self,
        *,
        status: str,
        cancelled: bool,
        duration: float,
        total_bytes: int,
        alloc_bytes: int,
        file_count: int,
        dir_count: int,
        inaccessible_count: int,
        used_bytes: int,
        free_bytes: int,
        total_disk_bytes: int,
        categories: dict[str, int],
        error: str = "",
    ) -> None:
        self.flush_files()
        recoverable = self._compute_recoverable()
        self.conn.execute(
            """UPDATE scans SET finished_at=?, status=?, cancelled=?, duration=?,
               total_bytes=?, alloc_bytes=?, file_count=?, dir_count=?,
               inaccessible_count=?, recoverable_bytes=?, used_bytes=?, free_bytes=?,
               total_disk_bytes=?, categories_json=?, error=? WHERE id=?""",
            (
                _now_text(),
                status,
                1 if cancelled else 0,
                duration,
                total_bytes,
                alloc_bytes,
                file_count,
                dir_count,
                inaccessible_count,
                recoverable,
                used_bytes,
                free_bytes,
                total_disk_bytes,
                _json(categories),
                error,
                self.scan_id,
            ),
        )
        if self.conn.in_transaction:
            self.conn.commit()

    def _compute_recoverable(self) -> int:
        rows = self.conn.execute(
            "SELECT * FROM candidates WHERE scan_id=? AND level IN ('verde','amarillo') AND deletable=1",
            (self.scan_id,),
        ).fetchall()
        specs = [
            CandidateSpec(
                path=row["path"],
                name=row["name"],
                size=int(row["size"]),
                is_dir=bool(row["is_dir"]),
                level=row["level"],
                reason=row["reason"],
                consequence=row["consequence"],
                category=row["category"],
            )
            for row in rows
        ]
        return dedupe_candidates_for_total(specs)[0]
