"""Punto de entrada de Detectoom."""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from app.database.db import Database
from app.services.logging_service import setup_logging
from app.services.settings import SettingsService
from app.ui import icons
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme
from app.version import APP_AUTHOR, APP_ID, APP_NAME, APP_VERSION


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Detectoom: descubre qué ocupa tu espacio.")
    parser.add_argument(
        "--no-autoscan",
        action="store_true",
        help="No iniciar ningún análisis automático al abrir la aplicación.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Abrir la interfaz, comprobar que se construye y cerrar automáticamente.",
    )
    return parser.parse_args(argv)


def install_exception_hook(logger) -> None:
    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical(
            "Excepción no controlada",
            exc_info=(exc_type, exc_value, exc_traceback),
        )
        try:
            detail = "".join(traceback.format_exception_only(exc_type, exc_value)).strip()
            QMessageBox.critical(
                None,
                "Error inesperado de Detectoom",
                "Detectoom encontró un error inesperado.\n\n"
                f"{detail}\n\n"
                "Puedes consultar los detalles en el registro local de la aplicación.",
            )
        except Exception:
            pass

    sys.excepthook = handle_exception


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(list(sys.argv[1:] if argv is None else argv))
    if args.smoke_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("DETECTOOM_NO_AUTOSCAN", "1")

    logger = setup_logging()
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass

    app = QApplication(sys.argv[:1])
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setOrganizationName(APP_AUTHOR)
    QApplication.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(True)
    app.setWindowIcon(icons.app_icon())
    install_exception_hook(logger)

    settings = SettingsService()
    apply_theme(app, str(settings.get("theme", "dark")))
    database = Database()
    logger.info("Iniciando %s %s", APP_NAME, APP_VERSION)

    window = MainWindow(
        database,
        settings,
        autoscan=not args.no_autoscan and not args.smoke_test,
    )
    app.aboutToQuit.connect(window.shutdown)
    window.show()

    if args.smoke_test:
        QTimer.singleShot(2200, app.quit)

    exit_code = app.exec()
    logger.info("Detectoom cerrado con código %s", exit_code)
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
