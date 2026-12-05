"""Flujo asíncrono de confirmación y envío a la papelera."""
from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog, QWidget

from app.core.models import DeletionItem, DeletionResult
from app.database.db import Database
from app.services.deletion_service import delete_items
from app.services.logging_service import setup_logging
from app.ui.dialogs import ConfirmDeleteDialog, DeletionResultDialog


class DeleteWorker(QThread):
    progress = Signal(int, int, str)
    result = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        db_path: str,
        scan_id: int | None,
        items: list[DeletionItem],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db_path = db_path
        self.scan_id = scan_id
        self.items = items

    def run(self) -> None:
        logger = setup_logging()
        database = Database(self.db_path)
        try:
            result = delete_items(
                database,
                self.scan_id,
                self.items,
                progress_callback=lambda index, total, path: self.progress.emit(index, total, path),
            )
            self.result.emit(result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error inesperado durante el borrado")
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            database.close()


def confirm_and_delete(
    parent: QWidget,
    database: Database,
    scan_id: int | None,
    items: Iterable[DeletionItem],
    on_finished: Callable[[DeletionResult], None] | None = None,
) -> bool:
    item_list = [item for item in items if item.level != "rojo"]
    if not item_list:
        QMessageBox.information(
            parent,
            "Nada que eliminar",
            "No hay elementos eliminables en la selección. Los componentes protegidos no se procesan.",
        )
        return False
    dialog = ConfirmDeleteDialog(item_list, parent)
    if dialog.exec() != ConfirmDeleteDialog.DialogCode.Accepted:
        return False
    progress = QProgressDialog("Preparando el envío a la papelera…", "", 0, len(item_list), parent)
    progress.setWindowTitle("Limpiando espacio")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setCancelButton(None)
    progress.setMinimumDuration(0)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    progress.setValue(0)
    progress.show()

    worker = DeleteWorker(str(database.path), scan_id, item_list, parent)
    state = {"finished": False}

    def cleanup() -> None:
        if progress.isVisible():
            progress.close()
        worker.deleteLater()

    def on_progress(index: int, total: int, path: str) -> None:
        progress.setMaximum(max(1, total))
        progress.setValue(index)
        if path:
            progress.setLabelText(f"Enviando a la papelera:\n{path[-90:]}")

    def on_result(result: DeletionResult) -> None:
        if state["finished"]:
            return
        state["finished"] = True
        progress.close()
        DeletionResultDialog(result, parent).exec()
        if on_finished is not None:
            on_finished(result)

    def on_failed(message: str) -> None:
        if state["finished"]:
            return
        state["finished"] = True
        progress.close()
        QMessageBox.critical(parent, "No se pudo completar la limpieza", message)

    worker.progress.connect(on_progress)
    worker.result.connect(on_result)
    worker.failed.connect(on_failed)
    worker.finished.connect(cleanup)
    parent._delete_worker = worker
    worker.start()
    return True
