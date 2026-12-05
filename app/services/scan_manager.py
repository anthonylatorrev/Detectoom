"""Gestión del escaneo en segundo plano y su ciclo de vida."""
from __future__ import annotations

import threading
import time
from typing import Sequence

from PySide6.QtCore import QObject, QThread, Signal

from app.core.models import ScanConfig, ScanProgress, ScanSummary
from app.core.scanner import RecursiveScanner
from app.database.db import Database
from app.services.logging_service import setup_logging
from app.services.settings import SettingsService


class ScanWorker(QThread):
    progress = Signal(object)
    done = Signal(int)
    failed = Signal(int, str)

    def __init__(
        self,
        config: ScanConfig,
        db_path: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.db_path = db_path
        self.cancel_event = threading.Event()

    def run(self) -> None:  # noqa: D401 - método de QThread
        logger = setup_logging()
        scanner = RecursiveScanner(
            self.config,
            self.db_path,
            progress_callback=self.progress.emit,
            cancel_check=self.cancel_event.is_set,
        )
        try:
            self.config.scan_id = scanner.run()
            self.done.emit(self.config.scan_id)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error durante el escaneo %s", self.config.scan_id)
            self.failed.emit(self.config.scan_id, f"{type(exc).__name__}: {exc}")

    def cancel(self) -> None:
        self.cancel_event.set()


class ScanManager(QObject):
    scan_started = Signal(object)  # dict con scan_id, label, roots, mode
    progress = Signal(object)  # ScanProgress
    scan_finished = Signal(int, object)  # scan_id, ScanSummary
    scan_failed = Signal(int, str)
    active_changed = Signal(bool)
    results_changed = Signal(int)

    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.db = database
        self.settings = settings
        self.worker: ScanWorker | None = None
        self.current_scan_id: int | None = None
        self.logger = setup_logging()
        self._last_start = 0.0

    @property
    def is_running(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def start_scan(self, roots: Sequence[str], label: str, mode: str = "location") -> int | None:
        if self.is_running:
            return None
        roots = [r for r in roots if r]
        if not roots:
            return None
        if time.monotonic() - self._last_start < 1.0 and self.current_scan_id:
            return None
        self._last_start = time.monotonic()
        scan_id = self.db.create_scan(label, roots, mode)
        self.db.prune_scans(int(self.settings.get("max_history", 10)))
        config = ScanConfig(
            roots=list(roots),
            label=label,
            mode=mode,
            exclusions=list(self.settings.excluded_paths),
            min_large_bytes=self.settings.large_file_min_bytes,
            scan_id=scan_id,
        )
        worker = ScanWorker(config, str(self.db.path), self)
        worker.progress.connect(self._on_progress)
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_thread_finished)
        self.worker = worker
        self.current_scan_id = scan_id
        self.scan_started.emit(
            {"scan_id": scan_id, "label": label, "roots": list(roots), "mode": mode}
        )
        self.active_changed.emit(True)
        worker.start()
        self.logger.info("Escaneo iniciado: id=%s modo=%s raíces=%s", scan_id, mode, roots)
        return scan_id

    def cancel(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.logger.info("Cancelación solicitada para el escaneo %s", self.current_scan_id)
            self.worker.cancel()

    def wait_for_finish(self, timeout_ms: int = 4000) -> bool:
        if self.worker is not None:
            return self.worker.wait(timeout_ms)
        return True

    def _on_progress(self, progress: ScanProgress) -> None:
        self.progress.emit(progress)

    def _on_done(self, scan_id: int) -> None:
        summary = self.db.get_summary(scan_id)
        self.logger.info(
            "Escaneo finalizado: id=%s estado=%s archivos=%s carpetas=%s",
            scan_id,
            summary.status if summary else "?",
            summary.file_count if summary else "?",
            summary.dir_count if summary else "?",
        )
        if summary is not None:
            self.scan_finished.emit(scan_id, summary)
        self.current_scan_id = scan_id
        self.active_changed.emit(False)

    def _on_failed(self, scan_id: int, message: str) -> None:
        self.db.mark_scan_error(scan_id, message)
        self.logger.error("Fallo del escaneo %s: %s", scan_id, message)
        self.scan_failed.emit(scan_id, message)
        self.current_scan_id = scan_id
        self.active_changed.emit(False)

    def _on_thread_finished(self) -> None:
        worker = self.sender()
        if isinstance(worker, ScanWorker):
            worker.deleteLater()
        if self.worker is worker:
            self.worker = None
        if self.worker is None:
            self.active_changed.emit(False)

    def notify_results_changed(self, scan_id: int) -> None:
        self.results_changed.emit(scan_id)
