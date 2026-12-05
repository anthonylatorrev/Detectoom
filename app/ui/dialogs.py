"""Diálogos propios de Detectoom."""
from __future__ import annotations

import os
from typing import Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.models import DeletionItem, DeletionResult
from app.services.disk_info import get_drives
from app.ui.widgets.common import Badge, button, hbox, label, vbox
from app.utils.formatting import format_bytes, short_path
from app.utils.winapi import get_known_folders, open_recycle_bin


class ScanDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, last_location: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Analizar espacio")
        self.setModal(True)
        self.setMinimumWidth(540)
        self.roots: list[str] = []
        self.scan_label: str = ""
        self.scan_mode: str = "computer"
        self._drives = get_drives()
        self._build(last_location)

    def _build(self, last_location: str) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(16)
        root.addWidget(label("¿Qué quieres analizar?", "H2"))
        root.addWidget(
            label(
                "Detectoom recorre la ubicación y guarda un índice local para mostrar qué ocupa el espacio.",
                "Subtitle",
                wrap=True,
            )
        )

        form = QFrame()
        form.setObjectName("Inset")
        form_layout = QVBoxLayout(form)
        form_layout.setContentsMargins(16, 16, 16, 16)
        form_layout.setSpacing(12)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Este equipo (unidades locales)", "computer")
        self.mode_combo.addItem("Una unidad concreta", "drive")
        self.mode_combo.addItem("Una carpeta concreta", "folder")
        form_layout.addWidget(label("Alcance", "StatLabel"))
        form_layout.addWidget(self.mode_combo)

        self.drive_combo = QComboBox()
        for drive in self._drives:
            self.drive_combo.addItem(f"{drive.display_name}  ·  {format_bytes(drive.free)} libres", drive.mountpoint)
        if not self._drives:
            self.drive_combo.addItem("No se han detectado unidades", "")
        self.drive_label = label("Unidad", "StatLabel")
        form_layout.addWidget(self.drive_label)
        form_layout.addWidget(self.drive_combo)

        self.folder_label = label("Carpeta", "StatLabel")
        folder_row_widget = QWidget()
        folder_row = QHBoxLayout(folder_row_widget)
        folder_row.setContentsMargins(0, 0, 0, 0)
        folder_row.setSpacing(8)
        self.folder_edit = QLineEdit(last_location)
        self.folder_edit.setPlaceholderText("C:\\Users\\…\\Descargas")
        browse = button("Examinar", icon_name="folder", callback=self._browse)
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(browse)
        form_layout.addWidget(self.folder_label)
        form_layout.addWidget(folder_row_widget)

        self.quick_label = label("Accesos rápidos", "StatLabel")
        self.quick_combo = QComboBox()
        for name, path in get_known_folders()[:9]:
            self.quick_combo.addItem(f"{name}  ·  {short_path(path, 44)}", path)
        self.quick_combo.addItem("Elegir otra carpeta…", "")
        form_layout.addWidget(self.quick_label)
        form_layout.addWidget(self.quick_combo)

        self.error_label = label("", "Muted", wrap=True)
        self.error_label.setStyleSheet("color: #F05D6B;")
        form_layout.addWidget(self.error_label)
        root.addWidget(form)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch(1)
        cancel = button("Cancelar", kind="Ghost", callback=self.reject)
        start = button("Analizar ahora", kind="Primary", icon_name="search", callback=self._accept)
        footer.addWidget(cancel)
        footer.addWidget(start)
        root.addLayout(footer)

        self.mode_combo.currentIndexChanged.connect(self._update_mode)
        self.quick_combo.currentIndexChanged.connect(self._quick_selected)
        self._update_mode()

    def _update_mode(self) -> None:
        mode = self.mode_combo.currentData()
        is_drive = mode == "drive"
        is_folder = mode == "folder"
        self.drive_combo.setVisible(is_drive)
        self.drive_label.setVisible(is_drive)
        self.folder_edit.setVisible(is_folder)
        self.folder_label.setVisible(is_folder)
        self.quick_combo.setVisible(is_folder)
        self.quick_label.setVisible(is_folder)
        for widget in self.folder_edit.parentWidget().findChildren(QPushButton):
            widget.setVisible(is_folder)
        self.error_label.setText("")

    def _quick_selected(self) -> None:
        path = self.quick_combo.currentData()
        if path:
            self.folder_edit.setText(path)

    def _browse(self) -> None:
        start = self.folder_edit.text().strip() or os.environ.get("USERPROFILE", "")
        selected = QFileDialog.getExistingDirectory(self, "Elegir carpeta para analizar", start)
        if selected:
            self.folder_edit.setText(os.path.normpath(selected))

    def _selection(self) -> tuple[list[str], str, str] | None:
        mode = str(self.mode_combo.currentData())
        if mode == "computer":
            roots = [drive.mountpoint for drive in self._drives if drive.is_fixed]
            if not roots:
                roots = [drive.mountpoint for drive in self._drives]
            return roots, "Este equipo", "computer"
        if mode == "drive":
            root = self.drive_combo.currentData()
            if not root:
                self.error_label.setText("No hay una unidad disponible para analizar.")
                return None
            selected = self.drive_combo.currentText().split("  ·  ")[0]
            return [str(root)], selected, "drive"
        path = os.path.normpath(self.folder_edit.text().strip())
        if not path or not os.path.isdir(path):
            self.error_label.setText("Selecciona una carpeta válida que exista en este equipo.")
            return None
        name = os.path.basename(path.rstrip("\\/")) or path
        return [path], name, "location"

    def _accept(self) -> None:
        selection = self._selection()
        if selection is None:
            return
        self.roots, self.scan_label, self.scan_mode = selection
        if not self.roots:
            self.error_label.setText("No hay ninguna ubicación válida para analizar.")
            return
        self.accept()


class ConfirmDeleteDialog(QDialog):
    def __init__(
        self,
        items: Iterable[DeletionItem],
        parent: QWidget | None = None,
        *,
        title: str = "Enviar a la papelera",
    ) -> None:
        super().__init__(parent)
        self.items = [item for item in items if item.level != "rojo"]
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(560)
        total = sum(int(item.size) for item in self.items)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(15)
        heading = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(
            self.style().standardIcon(self.style().StandardPixmap.SP_MessageBoxWarning).pixmap(28, 28)
        )
        heading.addWidget(icon)
        heading.addWidget(label(title, "H2"), 1)
        root.addLayout(heading)
        root.addWidget(
            label(
                f"Se enviarán {len(self.items)} elemento(s) y se liberarán {format_bytes(total)} "
                "cuando vacíes la papelera de reciclaje.",
                "Subtitle",
                wrap=True,
            )
        )
        box = QFrame()
        box.setObjectName("InfoBox")
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(14, 12, 14, 12)
        box_layout.setSpacing(7)
        for item in self.items[:7]:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            name = label(("📁 " if item.is_dir else "") + short_path(item.path, 74), "PathText", wrap=False)
            size = label(format_bytes(item.size), "RowSize")
            size.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(name, 1)
            row.addWidget(size)
            box_layout.addLayout(row)
        if len(self.items) > 7:
            box_layout.addWidget(label(f"y {len(self.items) - 7} elemento(s) más…", "Muted"))
        root.addWidget(box)
        warning = QFrame()
        warning.setObjectName("WarningBox")
        warning_layout = QVBoxLayout(warning)
        warning_layout.setContentsMargins(14, 11, 14, 11)
        warning_layout.setSpacing(4)
        warning_layout.addWidget(label("Borrado recuperable y validado", "H3"))
        warning_layout.addWidget(
            label(
                "Detectoom comprueba que el elemento no haya cambiado desde el análisis y lo envía a la "
                "papelera. No se elimina permanentemente. Las rutas protegidas nunca se procesan.",
                "Subtitle",
                wrap=True,
            )
        )
        root.addWidget(warning)
        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(button("Cancelar", kind="Ghost", callback=self.reject))
        footer.addWidget(button("Enviar a la papelera", kind="Danger", icon_name="trash", callback=self.accept))
        root.addLayout(footer)


class DeletionResultDialog(QDialog):
    def __init__(self, result: DeletionResult, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Resultado de la limpieza")
        self.setModal(True)
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        success = result.success_count
        failures = result.failure_count
        root.addWidget(label("Limpieza completada" if failures == 0 else "Limpieza completada con avisos", "H2"))
        root.addWidget(
            label(
                f"{success} elemento(s) enviados a la papelera. "
                f"Espacio recuperable: {format_bytes(result.bytes_sent)}.",
                "Subtitle",
                wrap=True,
            )
        )
        if failures:
            box = QFrame()
            box.setObjectName("WarningBox")
            layout = QVBoxLayout(box)
            layout.setContentsMargins(14, 12, 14, 12)
            layout.setSpacing(6)
            layout.addWidget(label(f"{failures} elemento(s) no se pudieron procesar:", "H3"))
            for outcome in [item for item in result.outcomes if not item.success][:6]:
                layout.addWidget(label(f"• {short_path(outcome.path, 74)}", "Muted", wrap=True))
                if outcome.error:
                    layout.addWidget(label(outcome.error, "PathText", wrap=True))
            root.addWidget(box)
        footer = QHBoxLayout()
        footer.addWidget(button("Abrir papelera", kind="Secondary", icon_name="trash", callback=open_recycle_bin))
        footer.addStretch(1)
        footer.addWidget(button("Cerrar", kind="Primary", callback=self.accept))
        root.addLayout(footer)
