"""Ventana principal, navegación y coordinación de servicios."""
from __future__ import annotations

import os
from typing import Callable

from PySide6.QtCore import QByteArray, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.models import ScanSummary
from app.database.db import Database
from app.services.scan_manager import ScanManager
from app.services.settings import SettingsService
from app.ui import icons
from app.ui.dialogs import ScanDialog
from app.ui.scan_banner import ScanBanner
from app.ui.sidebar import NAV_ITEMS, Sidebar
from app.ui.theme import apply_theme
from app.ui.toast import Toast
from app.version import APP_NAME
from app.views.apps import AppsPage
from app.views.cleanup import CleanupPage
from app.views.dashboard import DashboardPage
from app.views.duplicates import DuplicatesPage
from app.views.explorer import ExplorerPage
from app.views.history import HistoryPage
from app.views.large_files import LargeFilesPage
from app.views.settings import SettingsPage
from app.utils.formatting import format_bytes
from app.utils.paths import normalize_path
from app.utils.winapi import get_known_folder_path

PAGE_CLASSES = {
    "home": DashboardPage,
    "explorer": ExplorerPage,
    "large": LargeFilesPage,
    "apps": AppsPage,
    "cleanup": CleanupPage,
    "duplicates": DuplicatesPage,
    "history": HistoryPage,
    "settings": SettingsPage,
}

PAGE_KEYS = [key for key, _title, _icon in NAV_ITEMS]


class MainWindow(QMainWindow):
    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        *,
        autoscan: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.database = database
        self.settings = settings
        self.scan_manager = ScanManager(database, settings, self)
        self.current_scan_id: int | None = database.latest_scan_id()
        self._current_key = "home"
        self._dirty: set[str] = set(PAGE_KEYS)
        self._pages: dict[str, QWidget] = {}
        self._autoscan_enabled = autoscan
        self._shutdown_done = False
        self._theme_rebuild_scheduled = False

        self.setWindowTitle(f"{APP_NAME} · Descubre qué ocupa tu espacio")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(1024, 640)
        self._restore_window()

        root = QWidget()
        root.setObjectName("AppRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.sidebar = Sidebar(root)
        root_layout.addWidget(self.sidebar)

        content = QWidget()
        content.setObjectName("ContentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.banner = ScanBanner(content)
        content_layout.addWidget(self.banner)
        self.stack = QStackedWidget(content)
        content_layout.addWidget(self.stack, 1)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)
        self._root = root
        self.toast = Toast(root)

        self.sidebar.navigate.connect(self.navigate)
        self.sidebar.scan_requested.connect(self.start_scan_dialog)
        self.banner.cancel_requested.connect(self.scan_manager.cancel)
        self.scan_manager.scan_started.connect(self._on_scan_started)
        self.scan_manager.progress.connect(self._on_progress)
        self.scan_manager.scan_finished.connect(self._on_scan_finished)
        self.scan_manager.scan_failed.connect(self._on_scan_failed)
        self.scan_manager.active_changed.connect(self._on_active_changed)
        self.scan_manager.results_changed.connect(self._on_results_changed)

        self._build_pages()
        self._update_sidebar_summary()
        last_page = str(settings.get("last_page", "home"))
        self.set_page(last_page if last_page in PAGE_CLASSES else "home", force_refresh=True)
        self.sidebar.set_active(self._current_key)

        if self._autoscan_enabled:
            QTimer.singleShot(850, self._maybe_autoscan)

    # --------------------------------------------------------------- pages
    def _build_pages(self, states: dict[str, dict] | None = None) -> None:
        for key in PAGE_KEYS:
            page_class = PAGE_CLASSES[key]
            page = page_class(self)
            self._pages[key] = page
            self.stack.addWidget(page)
            state = states.get(key) if states else None
            restore = getattr(page, "restore_page_state", None)
            if state is not None and callable(restore):
                restore(state)
        self._dirty = set(PAGE_KEYS)

    def set_page(self, key: str, *, force_refresh: bool = False) -> None:
        page = self._pages.get(key)
        if page is None:
            return
        self._current_key = key
        self.stack.setCurrentWidget(page)
        self.sidebar.set_active(key)
        self.settings.set("last_page", key, save=False)
        if force_refresh or key in self._dirty:
            self._refresh_page(page)
            self._dirty.discard(key)

    def navigate(self, key: str) -> None:
        self.set_page(key)

    def _refresh_page(self, page: QWidget) -> None:
        refresh: Callable | None = getattr(page, "refresh", None)
        if callable(refresh):
            try:
                refresh()
            except Exception:
                import logging

                logging.getLogger("detectoom").exception("Error actualizando la vista")
                self.show_toast("No se pudo actualizar esta vista.", "error")

    def refresh_all(self) -> None:
        self._update_sidebar_summary()
        self._dirty = set(PAGE_KEYS)
        page = self._pages.get(self._current_key)
        if page is not None:
            self._refresh_page(page)
            self._dirty.discard(self._current_key)

    def _update_sidebar_summary(self) -> None:
        summary = self.current_summary()
        if summary is None:
            return
        self.sidebar.set_last_scan(summary.location, summary.total_bytes)

    # --------------------------------------------------------------- state
    def current_summary(self) -> ScanSummary | None:
        if self.current_scan_id is None:
            return None
        return self.database.get_summary(self.current_scan_id)

    def load_scan(self, scan_id: int) -> None:
        self.current_scan_id = int(scan_id)
        self.refresh_all()

    def load_latest_scan(self) -> None:
        self.current_scan_id = self.database.latest_scan_id()
        self.refresh_all()

    def open_explorer(self, path: str) -> None:
        self.set_page("explorer")
        page = self._pages.get("explorer")
        open_path = getattr(page, "open_path", None)
        if callable(open_path):
            open_path(path)

    # --------------------------------------------------------------- scanning
    def start_scan_dialog(self) -> None:
        if self.scan_manager.is_running:
            self.show_toast("Ya hay un análisis en curso. Puedes detenerlo desde el aviso superior.", "warning")
            return
        dialog = ScanDialog(self, str(self.settings.get("last_location", "")))
        if dialog.exec() != ScanDialog.DialogCode.Accepted:
            return
        if not self.scan_manager.start_scan(dialog.roots, dialog.scan_label, dialog.scan_mode):
            self.show_toast("No se pudo iniciar el análisis.", "error")
            return
        if dialog.roots:
            self.settings.set("last_location", dialog.roots[0])

    def _maybe_autoscan(self) -> None:
        if not self._autoscan_enabled or self.scan_manager.is_running:
            return
        if os.environ.get("DETECTOOM_NO_AUTOSCAN"):
            return
        if not bool(self.settings.get("auto_scan", True)):
            return
        target = str(self.settings.get("last_location", "") or "")
        if not target or not os.path.isdir(target):
            target = get_known_folder_path("{5E6C858F-0E22-4760-9AFE-EA3317B67173}") or os.environ.get(
                "USERPROFILE", ""
            )
        if not target or not os.path.isdir(target):
            return
        target = normalize_path(target)
        first_run = not bool(self.settings.get("has_run_before", False))
        self.settings.update({"has_run_before": True, "last_location": target})
        label = "Primer análisis" if first_run else os.path.basename(target.rstrip("\\/")) or target
        if self.scan_manager.start_scan([target], label, "location"):
            self.show_toast(
                f"Analizando {label} automáticamente. Puedes seguir usando Detectoom.",
                "info",
            )

    def _on_scan_started(self, data: object) -> None:
        payload = data if isinstance(data, dict) else {}
        scan_id = payload.get("scan_id")
        if scan_id is not None:
            self.current_scan_id = int(scan_id)
        label = str(payload.get("label", "la ubicación elegida"))
        self.banner.start(label)
        self.sidebar.set_scanning(True)
        self.set_page("home")

    def _on_progress(self, progress) -> None:
        self.banner.update_progress(progress)

    def _on_scan_finished(self, scan_id: int, summary: ScanSummary) -> None:
        self.current_scan_id = int(scan_id)
        self.banner.show_summary(summary)
        self.sidebar.set_scanning(False)
        self.sidebar.set_last_scan(summary.location, summary.total_bytes)
        self.settings.set("last_location", summary.roots[0] if summary.roots else summary.location)
        self._dirty = set(PAGE_KEYS)
        page = self._pages.get(self._current_key)
        if page is not None:
            self._refresh_page(page)
            self._dirty.discard(self._current_key)
        if summary.cancelled:
            self.show_toast("Análisis cancelado. Se conservan los resultados parciales.", "warning")
        else:
            self.show_toast(
                f"Análisis completado: {format_bytes(summary.total_bytes)} indexados.", "success"
            )

    def _on_scan_failed(self, scan_id: int, message: str) -> None:
        self.current_scan_id = int(scan_id)
        self.banner.show_error(message)
        self.sidebar.set_scanning(False)
        self.show_toast(f"El análisis falló: {message}", "error")
        self.refresh_all()

    def _on_active_changed(self, active: bool) -> None:
        self.sidebar.set_scanning(active)
        if not active:
            summary = self.current_summary()
            if summary is not None:
                self.sidebar.set_last_scan(summary.location, summary.total_bytes)

    def _on_results_changed(self, _scan_id: int) -> None:
        self.refresh_all()

    # --------------------------------------------------------------- theme
    def set_theme(self, theme: str, *, persist: bool = True) -> None:
        if theme not in {"dark", "light"}:
            theme = "dark"
        if persist:
            self.settings.set("theme", theme)
        apply_theme(QApplication.instance(), theme)
        self.sidebar.set_theme_icons()
        if not self._theme_rebuild_scheduled:
            self._theme_rebuild_scheduled = True
            QTimer.singleShot(0, self._rebuild_for_theme)

    def _rebuild_for_theme(self) -> None:
        self._theme_rebuild_scheduled = False
        key = self._current_key
        states: dict[str, dict] = {}
        for page_key, page in self._pages.items():
            capture = getattr(page, "page_state", None)
            if callable(capture):
                try:
                    states[page_key] = capture()
                except Exception:
                    pass
        for page in self._pages.values():
            shutdown = getattr(page, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    pass
            self.stack.removeWidget(page)
            page.deleteLater()
        self._pages.clear()
        self._build_pages(states)
        self.set_page(key, force_refresh=True)
        self.show_toast("Tema actualizado.", "success")

    # --------------------------------------------------------------- UI
    def show_toast(self, text: str, kind: str = "info") -> None:
        self.toast.show_message(text, kind)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.toast.isVisible():
            self.toast.reposition()

    # --------------------------------------------------------------- lifecycle
    def _restore_window(self) -> None:
        geometry = self.settings.get("window_geometry")
        restored = False
        if isinstance(geometry, str) and geometry:
            try:
                restored = self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
            except (ValueError, TypeError):
                restored = False
        if not restored:
            screen = QApplication.primaryScreen()
            available = screen.availableGeometry() if screen is not None else None
            width = min(1280, available.width() - 80) if available else 1280
            height = min(820, available.height() - 80) if available else 820
            self.resize(max(1024, width), max(640, height))
            if available is not None:
                self.move(
                    available.x() + (available.width() - self.width()) // 2,
                    available.y() + (available.height() - self.height()) // 2,
                )

    def _save_window(self) -> None:
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.settings.update(
            {
                "window_geometry": geometry,
                "last_page": self._current_key,
            }
        )

    def shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        if self.scan_manager.is_running:
            self.scan_manager.cancel()
            self.scan_manager.wait_for_finish(6000)
            QApplication.processEvents()
        delete_worker = getattr(self, "_delete_worker", None)
        if delete_worker is not None and delete_worker.isRunning():
            delete_worker.wait(8000)
        for page in self._pages.values():
            shutdown = getattr(page, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    pass
        self._save_window()
        self.database.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.scan_manager.is_running:
            answer = QMessageBox.question(
                self,
                "Análisis en curso",
                "Hay un análisis en curso. ¿Quieres detenerlo y salir de Detectoom?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.scan_manager.cancel()
            if not self.scan_manager.wait_for_finish(8000):
                self.show_toast(
                    "El análisis todavía se está deteniendo. Inténtalo de nuevo en unos segundos.",
                    "warning",
                )
                event.ignore()
                return
        delete_worker = getattr(self, "_delete_worker", None)
        if delete_worker is not None and delete_worker.isRunning():
            if not delete_worker.wait(10000):
                QMessageBox.information(
                    self,
                    "Operación en curso",
                    "Detectoom está terminando de enviar archivos a la papelera. "
                    "Espera unos segundos antes de cerrar.",
                )
                event.ignore()
                return
        self.shutdown()
        super().closeEvent(event)
