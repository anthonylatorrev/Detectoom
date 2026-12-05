"""Vista de preferencias y seguridad."""
from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QListWidget,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.ui import icons
from app.ui.theme import apply_theme, theme_tokens
from app.ui.widgets.common import (
    Badge,
    KeyValueRow,
    Page,
    SectionHeader,
    button,
    label,
)
from app.utils.paths import (
    app_data_dir,
    cache_dir,
    database_path,
    logs_dir,
    normalize_path,
    settings_path,
)
from app.utils.winapi import open_folder, open_recycle_bin


class SettingsPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Configuración",
            "Ajusta el aspecto, el comportamiento del análisis y las exclusiones.",
            parent=parent,
        )
        self.win = window
        self._loading = False
        self._build()
        self.refresh()

    def _build(self) -> None:
        self.header.add_action(
            button("Restablecer", kind="Ghost", icon_name="refresh", callback=self._reset)
        )

        columns = QHBoxLayout()
        columns.setSpacing(16)

        appearance = QFrame()
        appearance.setObjectName("Card")
        appearance_layout = QVBoxLayout(appearance)
        appearance_layout.setContentsMargins(18, 16, 18, 16)
        appearance_layout.setSpacing(12)
        appearance_layout.addWidget(SectionHeader("Aspecto", "El cambio se aplica al instante"))
        theme_row = QHBoxLayout()
        theme_row.addWidget(label("Tema visual", "StatLabel"))
        theme_row.addStretch(1)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Oscuro", "dark")
        self.theme_combo.addItem("Claro", "light")
        self.theme_combo.setMinimumWidth(150)
        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        theme_row.addWidget(self.theme_combo)
        appearance_layout.addLayout(theme_row)
        hint = label(
            "La interfaz usa Segoe UI y conserva el contraste y los tamaños al cambiar de tema.",
            "Muted",
            wrap=True,
        )
        appearance_layout.addWidget(hint)
        appearance_layout.addStretch(1)
        columns.addWidget(appearance, 1)

        behavior = QFrame()
        behavior.setObjectName("Card")
        behavior_layout = QVBoxLayout(behavior)
        behavior_layout.setContentsMargins(18, 16, 18, 16)
        behavior_layout.setSpacing(12)
        behavior_layout.addWidget(SectionHeader("Análisis", "Preferencias para futuros escaneos"))
        self.auto_scan_check = QCheckBox("Analizar automáticamente al iniciar Detectoom")
        self.auto_scan_check.toggled.connect(lambda value: self._save("auto_scan", value))
        behavior_layout.addWidget(self.auto_scan_check)
        self.hidden_check = QCheckBox("Incluir archivos y carpetas ocultos")
        self.hidden_check.toggled.connect(lambda value: self._save("show_hidden", value))
        behavior_layout.addWidget(self.hidden_check)

        threshold_row = QHBoxLayout()
        threshold_row.addWidget(label("Tamaño mínimo de archivo grande", "StatLabel"))
        threshold_row.addStretch(1)
        self.large_spin = QSpinBox()
        self.large_spin.setRange(1, 102400)
        self.large_spin.setSingleStep(10)
        self.large_spin.setSuffix(" MB")
        self.large_spin.valueChanged.connect(
            lambda value: self._save("large_file_min_mb", int(value))
        )
        threshold_row.addWidget(self.large_spin)
        behavior_layout.addLayout(threshold_row)

        history_row = QHBoxLayout()
        history_row.addWidget(label("Análisis a conservar en el historial", "StatLabel"))
        history_row.addStretch(1)
        self.history_spin = QSpinBox()
        self.history_spin.setRange(1, 100)
        self.history_spin.valueChanged.connect(
            lambda value: self._save("max_history", int(value))
        )
        history_row.addWidget(self.history_spin)
        behavior_layout.addLayout(history_row)
        behavior_layout.addStretch(1)
        columns.addWidget(behavior, 1)
        self.body.addLayout(columns)

        exclusions = QFrame()
        exclusions.setObjectName("Card")
        exclusions_layout = QVBoxLayout(exclusions)
        exclusions_layout.setContentsMargins(18, 16, 18, 16)
        exclusions_layout.setSpacing(10)
        ex_header = SectionHeader(
            "Carpetas excluidas",
            "Se omitirán en análisis, duplicados y estimaciones de tamaño.",
        )
        ex_header.add_action(
            button(" Añadir carpeta", kind="Secondary", icon_name="folder", callback=self._add_exclusion)
        )
        ex_header.add_action(
            button("Quitar", kind="Ghost", icon_name="trash", callback=self._remove_exclusion)
        )
        exclusions_layout.addWidget(ex_header)
        self.exclusions_list = QListWidget()
        self.exclusions_list.setMaximumHeight(150)
        exclusions_layout.addWidget(self.exclusions_list)
        self.exclusions_empty = label("No hay exclusiones configuradas.", "Muted")
        exclusions_layout.addWidget(self.exclusions_empty)
        self.body.addWidget(exclusions)

        safety = QFrame()
        safety.setObjectName("Card")
        safety_layout = QVBoxLayout(safety)
        safety_layout.setContentsMargins(18, 16, 18, 16)
        safety_layout.setSpacing(10)
        safety_layout.addWidget(
            SectionHeader("Seguridad", "Estas protecciones no se pueden desactivar")
        )
        safety_layout.addWidget(
            self._safety_row(
                "trash",
                "Confirmación antes de borrar",
                "Cada eliminación muestra una vista previa y requiere tu confirmación.",
            )
        )
        safety_layout.addWidget(
            self._safety_row(
                "shield",
                "Protección de rutas críticas",
                "Windows, Program Files, credenciales y carpetas del sistema quedan bloqueados.",
            )
        )
        safety_layout.addWidget(
            self._safety_row(
                "history",
                "Eliminación recuperable",
                "Los elementos se envían a la papelera de reciclaje; nunca se borran de forma permanente.",
            )
        )
        self.body.addWidget(safety)

        data = QFrame()
        data.setObjectName("Card")
        data_layout = QVBoxLayout(data)
        data_layout.setContentsMargins(18, 16, 18, 16)
        data_layout.setSpacing(7)
        data_header = SectionHeader("Datos locales", "Detectoom no envía información a internet")
        data_header.add_action(
            button("Abrir datos", kind="Secondary", icon_name="folder", callback=lambda: open_folder(str(app_data_dir())))
        )
        data_header.add_action(
            button("Papelera", kind="Ghost", icon_name="trash", callback=open_recycle_bin)
        )
        data_layout.addWidget(data_header)
        data_layout.addWidget(KeyValueRow("Base de datos", str(database_path())))
        data_layout.addWidget(KeyValueRow("Preferencias", str(settings_path())))
        data_layout.addWidget(KeyValueRow("Registros", str(logs_dir())))
        data_layout.addWidget(KeyValueRow("Caché", str(cache_dir())))
        self.version_label = label("", "Muted")
        data_layout.addWidget(self.version_label)
        self.body.addWidget(data)

    def _safety_row(self, icon_name: str, title: str, detail: str) -> QWidget:
        row = QFrame()
        row.setObjectName("TopRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(11)
        icon_label = label("")
        icon_label.setPixmap(icons.pixmap(icon_name, 24, theme_tokens()["green"]))
        layout.addWidget(icon_label)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(2)
        text.addWidget(label(title, "StatLabel"))
        text.addWidget(label(detail, "Muted", wrap=True))
        layout.addLayout(text, 1)
        layout.addWidget(Badge("Bloqueado", "verde"))
        return row

    def refresh(self) -> None:
        settings = self.win.settings
        self._loading = True
        index = self.theme_combo.findData(str(settings.get("theme", "dark")))
        self.theme_combo.setCurrentIndex(max(0, index))
        self.auto_scan_check.setChecked(bool(settings.get("auto_scan", True)))
        self.hidden_check.setChecked(bool(settings.get("show_hidden", False)))
        self.large_spin.setValue(int(settings.get("large_file_min_mb", 100)))
        self.history_spin.setValue(int(settings.get("max_history", 10)))
        self._fill_exclusions()
        self._loading = False
        from app import __version__

        self.version_label.setText(
            f"Detectoom {__version__} · Python {__import__('sys').version.split()[0]} · "
            "Datos almacenados únicamente en este equipo."
        )

    def _fill_exclusions(self) -> None:
        paths = list(self.win.settings.excluded_paths)
        self.exclusions_list.clear()
        self.exclusions_list.addItems(paths)
        for index, path in enumerate(paths):
            self.exclusions_list.item(index).setToolTip(path)
        self.exclusions_empty.setVisible(not paths)
        self.exclusions_list.setVisible(bool(paths))

    def _save(self, key: str, value) -> None:
        if self._loading:
            return
        self.win.settings.set(key, value)

    def _theme_changed(self) -> None:
        if self._loading:
            return
        theme = str(self.theme_combo.currentData())
        if hasattr(self.win, "set_theme"):
            self.win.set_theme(theme, persist=True)
        else:
            self.win.settings.set("theme", theme)
            apply_theme(QApplication.instance(), theme)
        self.refresh()

    def _add_exclusion(self) -> None:
        start = os.environ.get("USERPROFILE", "")
        selected = QFileDialog.getExistingDirectory(self, "Elegir carpeta a excluir", start)
        if not selected:
            return
        path = normalize_path(selected)
        paths = list(self.win.settings.excluded_paths)
        if any(os.path.normcase(existing) == os.path.normcase(path) for existing in paths):
            self.win.show_toast("Esa carpeta ya está excluida.", "info")
            return
        paths.append(path)
        self.win.settings.set("excluded_paths", paths)
        self._fill_exclusions()
        self.win.show_toast("Carpeta excluida de futuros análisis.", "success")

    def _remove_exclusion(self) -> None:
        item = self.exclusions_list.currentItem()
        if item is None:
            self.win.show_toast("Selecciona una exclusión para quitarla.", "warning")
            return
        path = item.text()
        paths = [
            existing
            for existing in self.win.settings.excluded_paths
            if os.path.normcase(existing) != os.path.normcase(path)
        ]
        self.win.settings.set("excluded_paths", paths)
        self._fill_exclusions()
        self.win.show_toast("Exclusión eliminada.", "success")

    def _reset(self) -> None:
        answer = QMessageBox.question(
            self,
            "Restablecer preferencias",
            "Se restaurarán el tema, el análisis automático y las exclusiones predeterminadas.\n\n"
            "El historial y los archivos del disco no se modificarán.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.win.settings.reset()
        if hasattr(self.win, "set_theme"):
            self.win.set_theme("dark", persist=False)
        else:
            apply_theme(QApplication.instance(), "dark")
        self.refresh()
        self.win.show_toast("Preferencias restablecidas.", "success")
