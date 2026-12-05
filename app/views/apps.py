"""Vista de aplicaciones instaladas y estimación de su espacio."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from app.core.apps import AppSizeEstimator, read_installed_apps
from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.common import (
    DataTable,
    EmptyState,
    Page,
    SectionHeader,
    StatCard,
    button,
    label,
)
from app.utils.formatting import format_bytes, format_count, short_path
from app.utils.winapi import open_apps_settings, open_folder


class AppsPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(
            "Aplicaciones",
            "Consulta los programas instalados y estima cuánto espacio ocupan sus carpetas.",
            parent=parent,
        )
        self.win = window
        self._apps = []
        self._apps_by_key: dict[str, object] = {}
        self._worker: AppSizeEstimator | None = None
        self._build()

    def _build(self) -> None:
        self.header.add_action(
            button(" Actualizar", kind="Secondary", icon_name="refresh", callback=self.refresh)
        )
        self.header.add_action(
            button(" Calcular tamaños", kind="Primary", icon_name="database", callback=self._estimate_sizes)
        )
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_total = StatCard("Programas", icon_name="apps", accent="accent2")
        self.stat_known = StatCard("Tamaño estimado", icon_name="database", accent="accent")
        self.stat_unknown = StatCard("Sin ubicación", icon_name="info", accent="yellow")
        stats.addWidget(self.stat_total, 1)
        stats.addWidget(self.stat_known, 1)
        stats.addWidget(self.stat_unknown, 1)
        self.body.addLayout(stats)

        filter_card = QFrame()
        filter_card.setObjectName("Inset")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(12, 9, 12, 9)
        filter_layout.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar aplicación o fabricante…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._fill_table)
        filter_layout.addWidget(self.search_edit, 1)
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Nombre A-Z", "name")
        self.sort_combo.addItem("Mayor tamaño", "size_desc")
        self.sort_combo.addItem("Menor tamaño", "size_asc")
        self.sort_combo.addItem("Fecha de instalación", "date")
        self.sort_combo.currentIndexChanged.connect(self._fill_table)
        filter_layout.addWidget(self.sort_combo)
        self.progress_label = label("", "Muted")
        filter_layout.addWidget(self.progress_label)
        self.body.addWidget(filter_card)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(8)
        header = SectionHeader(
            "Programas instalados",
            "El tamaño es una estimación de la carpeta de instalación, no una medición de Windows.",
        )
        self.selection_label = label("", "Muted")
        header.add_action(self.selection_label)
        header.add_action(
            button("Abrir ubicación", kind="Ghost", icon_name="folder", callback=self._open_selected)
        )
        header.add_action(
            button("Desinstalar en Windows", kind="Secondary", icon_name="settings", callback=self._uninstall)
        )
        card_layout.addWidget(header)
        self.table = DataTable(["Aplicación", "Fabricante", "Versión", "Tamaño", "Instalado"])
        self.table.set_widths([None, 190, 110, 112, 115])
        self.table.setMinimumHeight(420)
        self.table.itemSelectionChanged.connect(self._update_selection)
        self.table.itemDoubleClicked.connect(lambda _item: self._open_selected())
        card_layout.addWidget(self.table, 1)
        self.body.addWidget(card, 1)

    def refresh(self) -> None:
        self._apps = read_installed_apps()
        self._apps_by_key = {}
        known_total = 0
        for app in self._apps:
            size = app.estimated_size
            if app.location:
                cached = self.win.database.get_app_estimate(app.location)
                if cached is not None:
                    size = cached
                    app.size_source = "carpeta medida"
            app.estimated_size = size
            if size:
                known_total += int(size)
            self._apps_by_key[app_key(app)] = app
        self.stat_total.set_value(format_count(len(self._apps)), "Detectadas en el registro de Windows")
        self.stat_known.set_value(
            format_bytes(known_total),
            "Suma de tamaños reportados o medidos" if known_total else "Pulsa Calcular tamaños",
        )
        unknown = sum(1 for app in self._apps if not app.location)
        self.stat_unknown.set_value(
            format_count(unknown),
            "Sin carpeta de instalación declarada" if unknown else "Todas tienen ubicación conocida",
        )
        self._fill_table()

    def _fill_table(self) -> None:
        query = self.search_edit.text().strip().casefold()
        apps = [
            app
            for app in self._apps
            if not query or query in app.name.casefold() or query in app.publisher.casefold()
        ]
        sort_key = str(self.sort_combo.currentData())
        if sort_key == "size_desc":
            apps.sort(key=lambda app: (app.estimated_size is not None, app.estimated_size or 0), reverse=True)
        elif sort_key == "size_asc":
            apps.sort(key=lambda app: (app.estimated_size is None, app.estimated_size or 0))
        elif sort_key == "date":
            apps.sort(key=lambda app: app.install_date, reverse=True)
        else:
            apps.sort(key=lambda app: app.name.casefold())
        self.table.setRowCount(0)
        for app in apps:
            size_text = format_bytes(app.estimated_size) if app.estimated_size else "—"
            row = self.table.add_row(
                [
                    app.name,
                    app.publisher or "—",
                    app.version or "—",
                    size_text,
                    app.install_date or "—",
                ],
                icon=icons.icon("apps", theme_tokens()["accent2"], 18),
                data=app_key(app),
            )
            self.table.item(row, 0).setToolTip(
                f"{app.name}\n{short_path(app.location, 80) if app.location else 'Sin ubicación'}"
            )
            self.table.item(row, 3).setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.selection_label.setText(f"{len(apps)} de {len(self._apps)}")
        self._update_selection()

    def _selected_app(self):
        data = self.table.selected_data()
        if not data:
            return None
        return self._apps_by_key.get(str(data[0]))

    def _update_selection(self) -> None:
        app = self._selected_app()
        self.selection_label.setText(app.name if app else "")

    def _open_selected(self) -> None:
        app = self._selected_app()
        if app is None:
            return
        if app.location:
            open_folder(app.location)
        else:
            self.win.show_toast("Esta aplicación no declara una carpeta de instalación.", "warning")

    def _uninstall(self) -> None:
        app = self._selected_app()
        if app is not None:
            self.win.show_toast(
                f"Abriendo Configuración de Windows para desinstalar {app.name}.", "info"
            )
        open_apps_settings()

    def _estimate_sizes(self) -> None:
        if self._worker is not None:
            return
        paths = [app.location for app in self._apps if app.location]
        paths = [path for path in dict.fromkeys(paths) if self.win.database.get_app_estimate(path) is None]
        if not paths:
            self.win.show_toast("Los tamaños conocidos ya están calculados.", "info")
            return
        self.progress_label.setText("Calculando tamaños…")
        worker = AppSizeEstimator(paths, self)
        worker.progress.connect(self._on_estimate_progress)
        worker.done.connect(self._on_estimates)
        worker.failed.connect(self._on_estimate_failed)
        worker.finished.connect(self._on_estimate_finished)
        self._worker = worker
        worker.start()

    def _on_estimate_progress(self, data: dict) -> None:
        current = data.get("current", "")
        index = data.get("index", 0)
        total = data.get("total", 0)
        self.progress_label.setText(f"Estimando {index + 1}/{total}: {short_path(current, 45)}")

    def _on_estimates(self, results: dict) -> None:
        for path, size in results.items():
            self.win.database.set_app_estimate(path, int(size))
        self.refresh()
        self.progress_label.setText(f"{len(results)} carpeta(s) medidas")
        self.win.show_toast("Tamaños de aplicaciones actualizados.", "success")

    def _on_estimate_failed(self, message: str) -> None:
        self.progress_label.setText("No se pudieron calcular todos los tamaños")
        self.win.show_toast(f"Error estimando aplicaciones: {message}", "error")

    def _on_estimate_finished(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

    def shutdown(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._worker.wait(3000)


def app_key(app) -> str:
    return f"{app.name}\x1f{app.version}\x1f{app.location}"
