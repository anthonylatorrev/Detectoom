"""Vista de detección y limpieza de archivos duplicados."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.core.classifier import classify_file
from app.core.duplicates import DuplicateWorker
from app.core.models import DeletionItem, DuplicateGroup
from app.core.protection import risk_for_path
from app.ui import icons
from app.ui.delete_flow import confirm_and_delete
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    DataTable,
    Page,
    SectionHeader,
    StatCard,
    button,
    label,
)
from app.utils.formatting import format_bytes, format_count, format_datetime, short_path
from app.utils.paths import normalize_path


class DuplicatesPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Duplicados",
            "Compara contenido real con hashes SHA-256 y conserva siempre una copia.",
            parent=parent,
        )
        self.win = window
        self._roots: list[str] = []
        self._groups: list[DuplicateGroup] = []
        self._current: DuplicateGroup | None = None
        self._worker: DuplicateWorker | None = None
        self._cancel_requested = False
        self._build()

    def _build(self) -> None:
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_groups = StatCard("Grupos", icon_name="duplicates", accent="accent2")
        self.stat_recoverable = StatCard("Recuperable", icon_name="cleanup", accent="green")
        self.stat_copies = StatCard("Copias", icon_name="files", accent="blue")
        stats.addWidget(self.stat_groups, 1)
        stats.addWidget(self.stat_recoverable, 1)
        stats.addWidget(self.stat_copies, 1)
        self.body.addLayout(stats)

        setup = QFrame()
        setup.setObjectName("Inset")
        setup_layout = QVBoxLayout(setup)
        setup_layout.setContentsMargins(13, 12, 13, 12)
        setup_layout.setSpacing(10)
        root_row = QHBoxLayout()
        root_row.setContentsMargins(0, 0, 0, 0)
        root_row.setSpacing(8)
        self.roots_label = label("Sin ubicación seleccionada", "PathText", wrap=True)
        root_row.addWidget(self.roots_label, 1)
        root_row.addWidget(
            button("Usar análisis actual", kind="Ghost", icon_name="database", callback=self._use_current_scan)
        )
        root_row.addWidget(
            button(" Elegir carpeta", kind="Secondary", icon_name="folder", callback=self._choose_folder)
        )
        setup_layout.addLayout(root_row)
        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(8)
        controls.addWidget(label("Tamaño mínimo", "StatLabel"))
        self.min_combo = QComboBox()
        for text, size in (
            ("1 KB", 1024),
            ("100 KB", 100 * 1024),
            ("1 MB", 1024 * 1024),
            ("10 MB", 10 * 1024 * 1024),
            ("100 MB", 100 * 1024 * 1024),
        ):
            self.min_combo.addItem(text, size)
        self.min_combo.setCurrentIndex(2)
        controls.addWidget(self.min_combo)
        self.start_button = button(
            " Buscar duplicados", kind="Primary", icon_name="search", callback=self._start_scan
        )
        controls.addWidget(self.start_button)
        self.cancel_button = button(" Cancelar", kind="Ghost", icon_name="stop", callback=self._cancel_scan)
        self.cancel_button.hide()
        controls.addWidget(self.cancel_button)
        self.progress_label = label("", "Muted")
        controls.addWidget(self.progress_label, 1)
        setup_layout.addLayout(controls)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(7)
        self.progress.hide()
        setup_layout.addWidget(self.progress)
        self.body.addWidget(setup)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        groups_card = QFrame()
        groups_card.setObjectName("Card")
        groups_layout = QVBoxLayout(groups_card)
        groups_layout.setContentsMargins(12, 12, 12, 12)
        groups_layout.setSpacing(8)
        groups_layout.addWidget(SectionHeader("Grupos encontrados", "Selecciona uno para revisar sus copias"))
        self.groups_list = QListWidget()
        self.groups_list.setMinimumWidth(270)
        self.groups_list.setMaximumWidth(360)
        self.groups_list.currentRowChanged.connect(self._show_group)
        groups_layout.addWidget(self.groups_list, 1)
        splitter.addWidget(groups_card)

        copies_card = QFrame()
        copies_card.setObjectName("Card")
        copies_layout = QVBoxLayout(copies_card)
        copies_layout.setContentsMargins(12, 12, 12, 12)
        copies_layout.setSpacing(8)
        copies_header = SectionHeader("Copias del grupo", "Marca las copias que quieras enviar a la papelera")
        self.copies_label = label("", "Muted")
        copies_header.add_action(self.copies_label)
        copies_header.add_action(
            button("Marcar adicionales", kind="Ghost", icon_name="duplicates", callback=self._mark_extra)
        )
        copies_header.add_action(
            button("Enviar marcados", kind="Danger", icon_name="trash", callback=self._delete_marked)
        )
        copies_layout.addWidget(copies_header)
        self.files_table = DataTable(["Archivo", "Tamaño", "Modificado", "Ubicación"])
        self.files_table.set_widths([230, 100, 135, None])
        self.files_table.setMinimumHeight(320)
        copies_layout.addWidget(self.files_table, 1)
        splitter.addWidget(copies_card)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.body.addWidget(splitter, 1)
        self._show_empty_copies()

    def refresh(self) -> None:
        if not self._roots:
            summary = self.win.current_summary()
            if summary and summary.roots:
                self._roots = list(summary.roots)
                self._update_roots_label()
            else:
                profile = os.environ.get("USERPROFILE")
                if profile:
                    self._roots = [profile]
                    self._update_roots_label()

    def _use_current_scan(self) -> None:
        summary = self.win.current_summary()
        if summary and summary.roots:
            self._roots = list(summary.roots)
            self._update_roots_label()
        else:
            self.win.show_toast("Todavía no hay un análisis del que tomar la ubicación.", "warning")

    def _choose_folder(self) -> None:
        start = self._roots[0] if self._roots else os.environ.get("USERPROFILE", "")
        selected = QFileDialog.getExistingDirectory(self, "Elegir carpeta para buscar duplicados", start)
        if selected:
            self._roots = [normalize_path(selected)]
            self._update_roots_label()

    def _update_roots_label(self) -> None:
        if not self._roots:
            self.roots_label.setText("Sin ubicación seleccionada")
            return
        self.roots_label.setText(
            " · ".join(short_path(path, 58) for path in self._roots)
        )
        self.roots_label.setToolTip("\n".join(self._roots))

    def _start_scan(self) -> None:
        if self._worker is not None:
            return
        if not self._roots:
            self.win.show_toast("Elige una carpeta antes de buscar duplicados.", "warning")
            return
        self._groups = []
        self._current = None
        self.groups_list.clear()
        self._show_empty_copies()
        self.progress.show()
        self.progress.setRange(0, 0)
        self.progress_label.setText("Recopilando archivos…")
        self.start_button.setEnabled(False)
        self.cancel_button.show()
        self._cancel_requested = False
        worker = DuplicateWorker(
            list(self._roots),
            int(self.min_combo.currentData()),
            list(self.win.settings.excluded_paths),
            self,
        )
        worker.progress.connect(self._on_progress)
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _cancel_scan(self) -> None:
        if self._worker is not None:
            self._cancel_requested = True
            self._worker.cancel()
            self.progress_label.setText("Cancelando…")

    def _on_progress(self, progress) -> None:
        if progress.phase == "scan":
            self.progress.setRange(0, 0)
            self.progress_label.setText(f"Recopilando archivos · {format_count(progress.files)} encontrados")
        elif progress.phase == "hash":
            self.progress.setRange(0, max(1, progress.total_to_hash))
            self.progress.setValue(min(progress.hashed, max(1, progress.total_to_hash)))
            self.progress_label.setText(
                f"Comparando contenido · {format_count(progress.hashed)} de {format_count(progress.total_to_hash)}"
            )
        elif progress.phase == "done":
            self.progress.setRange(0, 1)
            self.progress.setValue(1)
            self.progress_label.setText(f"{format_count(progress.groups)} grupos · {format_count(progress.errors)} errores")

    def _on_done(self, groups) -> None:
        self._groups = list(groups)
        if self._cancel_requested:
            self.win.show_toast("Búsqueda de duplicados cancelada.", "info")
        self.progress.hide()
        self.start_button.setEnabled(True)
        self.cancel_button.hide()
        self._rebuild_groups()
        if not self._groups and not self._cancel_requested:
            self.win.show_toast("No se encontraron duplicados con el tamaño mínimo elegido.", "info")
        elif self._groups:
            self.win.show_toast(
                f"{len(self._groups)} grupo(s) de duplicados encontrados.", "success"
            )

    def _on_failed(self, message: str) -> None:
        self.progress.hide()
        self.start_button.setEnabled(True)
        self.cancel_button.hide()
        self.progress_label.setText("La búsqueda falló")
        self.win.show_toast(f"Error buscando duplicados: {message}", "error")

    def _on_finished(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

    def _rebuild_groups(self) -> None:
        self.groups_list.blockSignals(True)
        self.groups_list.clear()
        total_recoverable = 0
        total_copies = 0
        for index, group in enumerate(self._groups):
            total_recoverable += group.recoverable
            total_copies += len(group.files)
            item = QListWidgetItem(
                f"{format_bytes(group.size)} · {len(group.files)} copias"
            )
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setToolTip(f"Recuperable: {format_bytes(group.recoverable)}\nSHA-256: {group.digest[:16]}…")
            item.setSizeHint(QSize(0, 38))
            self.groups_list.addItem(item)
        self.groups_list.blockSignals(False)
        self.stat_groups.set_value(
            format_count(len(self._groups)),
            "Coincidencias exactas de contenido",
        )
        self.stat_recoverable.set_value(
            format_bytes(total_recoverable),
            "Conservando una copia de cada grupo",
        )
        self.stat_copies.set_value(
            format_count(total_copies),
            "Archivos idénticos detectados",
        )
        if self._groups:
            self.groups_list.setCurrentRow(0)
        else:
            self._show_empty_copies()

    def _show_group(self, row: int) -> None:
        if row < 0 or row >= len(self._groups):
            self._current = None
            self._show_empty_copies()
            return
        self._current = self._groups[row]
        self._fill_copies()

    def _fill_copies(self) -> None:
        group = self._current
        self.files_table.setRowCount(0)
        if group is None:
            self._show_empty_copies()
            return
        for file in group.files:
            row = self.files_table.add_row(
                [os.path.basename(file.path), format_bytes(file.size), format_datetime(file.mtime), os.path.dirname(file.path)],
                icon=icons.icon("file", theme_tokens()["accent2"], 18),
                data=file.path,
            )
            item = self.files_table.item(row, 0)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setToolTip(file.path)
            self.files_table.item(row, 1).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.files_table.item(row, 3).setToolTip(file.path)
        self.copies_label.setText(f"{len(group.files)} copias · SHA-256 {group.digest[:10]}…")

    def _show_empty_copies(self) -> None:
        self.files_table.setRowCount(0)
        self.copies_label.setText("")

    def _mark_extra(self) -> None:
        if self.files_table.rowCount() < 2:
            return
        for row in range(1, self.files_table.rowCount()):
            self.files_table.item(row, 0).setCheckState(Qt.CheckState.Checked)

    def _delete_marked(self) -> None:
        group = self._current
        if group is None:
            return
        marked = []
        unchecked = 0
        for row in range(self.files_table.rowCount()):
            item = self.files_table.item(row, 0)
            path = str(item.data(Qt.ItemDataRole.UserRole))
            file = next((entry for entry in group.files if entry.path == path), None)
            if file is None:
                continue
            if item.checkState() == Qt.CheckState.Checked:
                marked.append(file)
            else:
                unchecked += 1
        if not marked:
            self.win.show_toast("Marca al menos una copia duplicada para eliminar.", "warning")
            return
        if unchecked == 0:
            self.win.show_toast(
                "Debes conservar al menos una copia. Desmarca el archivo que quieras mantener.",
                "warning",
            )
            return
        items = []
        for file in marked:
            category = classify_file(file.path)
            items.append(
                DeletionItem(
                    path=file.path,
                    size=int(file.size),
                    mtime=float(file.mtime),
                    is_dir=False,
                    level=risk_for_path(file.path, category, False),
                    category=category,
                    reason="Duplicado exacto verificado con SHA-256.",
                    consequence="Se conserva al menos otra copia idéntica en este grupo.",
                )
            )
        confirm_and_delete(self.win, self.win.database, self.win.current_scan_id, items, self._after_delete)

    def _after_delete(self, result) -> None:
        deleted = {
            os.path.normcase(outcome.path)
            for outcome in result.outcomes
            if outcome.success
        }
        if not deleted:
            return
        updated: list[DuplicateGroup] = []
        for group in self._groups:
            files = [file for file in group.files if os.path.normcase(file.path) not in deleted]
            if len(files) >= 2:
                updated.append(
                    DuplicateGroup(size=group.size, digest=group.digest, files=files)
                )
        self._groups = updated
        self._rebuild_groups()
        self.win.show_toast("Copias duplicadas actualizadas.", "success")

    def page_state(self) -> dict:
        return {
            "roots": list(self._roots),
            "groups": list(self._groups),
            "current": self.groups_list.currentRow(),
        }

    def restore_page_state(self, state: dict) -> None:
        roots = state.get("roots")
        if isinstance(roots, list):
            self._roots = [str(path) for path in roots]
            self._update_roots_label()
        groups = state.get("groups")
        if isinstance(groups, list):
            self._groups = groups
            self._rebuild_groups()
            current = state.get("current", -1)
            if isinstance(current, int) and 0 <= current < len(self._groups):
                self.groups_list.setCurrentRow(current)

    def shutdown(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._worker.wait(5000)
