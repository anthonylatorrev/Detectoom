"""Vista de inicio con resumen del almacenamiento y accesos rápidos."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.classifier import category_color, category_name
from app.core.models import CATEGORY_COLORS, CATEGORY_NAMES
from app.services.disk_info import get_drives
from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.charts import DonutChart
from app.ui.widgets.common import (
    Badge,
    Card,
    ClickableRow,
    DataTable,
    EmptyState,
    Page,
    SectionHeader,
    StatCard,
    button,
    clear_layout,
    label,
)
from app.ui.widgets.storage_bar import StorageBar
from app.ui.widgets.treemap import TreemapEntry, TreemapWidget
from app.utils.formatting import (
    format_bytes,
    format_count,
    format_datetime,
    format_duration,
    format_percent,
    short_path,
)

TREEMAP_COLORS = ["#21D4B4", "#5B7CFA", "#5AA7FF", "#B58CFF", "#F4B740", "#35C98B", "#F26D6D", "#E06CB4"]


class DashboardPage(Page):
    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__("Inicio", "Una visión clara de lo que ocupa tu disco.", parent=parent)
        self.win = window
        self._build()

    def _build(self) -> None:
        hero = QFrame()
        hero.setObjectName("Banner")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(22, 18, 20, 18)
        hero_layout.setSpacing(18)
        hero_text = QVBoxLayout()
        hero_text.setContentsMargins(0, 0, 0, 0)
        hero_text.setSpacing(6)
        hero_text.addWidget(label("Tu disco, sin secretos.", "H2"))
        hero_text.addWidget(
            label(
                "Analiza una unidad o carpeta para descubrir archivos grandes, duplicados y espacio recuperable. "
                "Todo se procesa en tu equipo.",
                "Subtitle",
                wrap=True,
            )
        )
        self.hero_hint = label("", "Muted")
        hero_text.addWidget(self.hero_hint)
        hero_layout.addLayout(hero_text, 1)
        self.scan_button = button(
            " Analizar ahora", kind="Primary", icon_name="search", callback=self.win.start_scan_dialog
        )
        self.scan_button.setMinimumHeight(42)
        hero_layout.addWidget(self.scan_button, 0, Qt.AlignmentFlag.AlignVCenter)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(66))
        logo.setFixedSize(66, 66)
        hero_layout.addWidget(logo)
        self.body.addWidget(hero)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_space = StatCard("Espacio indexado", icon_name="database", accent="accent")
        self.stat_recoverable = StatCard("Recuperable", icon_name="cleanup", accent="green")
        self.stat_files = StatCard("Archivos", icon_name="files", accent="accent2")
        self.stat_dirs = StatCard("Carpetas", icon_name="folder", accent="blue")
        for card in (self.stat_space, self.stat_recoverable, self.stat_files, self.stat_dirs):
            stats_row.addWidget(card, 1)
        self.body.addLayout(stats_row)

        self.storage_card = self._make_card("Almacenamiento", "Uso del disco principal")
        self.storage_bar = StorageBar()
        self.storage_card.body.addWidget(self.storage_bar)
        self.storage_labels = QHBoxLayout()
        self.storage_labels.setContentsMargins(0, 0, 0, 0)
        self.storage_free = label("", "StatLabel")
        self.storage_total = label("", "Muted")
        self.storage_total.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.storage_labels.addWidget(self.storage_free)
        self.storage_labels.addStretch(1)
        self.storage_labels.addWidget(self.storage_total)
        self.storage_card.body.addLayout(self.storage_labels)
        self.storage_detail = label("", "Muted", wrap=True)
        self.storage_card.body.addWidget(self.storage_detail)

        self.categories_card = self._make_card("Categorías", "Distribución de los archivos indexados")
        categories_body = QHBoxLayout()
        categories_body.setContentsMargins(0, 0, 0, 0)
        categories_body.setSpacing(14)
        self.donut = DonutChart()
        self.donut.setFixedSize(178, 178)
        categories_body.addWidget(self.donut)
        self.legend_layout = QVBoxLayout()
        self.legend_layout.setContentsMargins(0, 0, 0, 0)
        self.legend_layout.setSpacing(5)
        categories_body.addLayout(self.legend_layout, 1)
        self.categories_card.body.addLayout(categories_body)

        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.storage_card, 3)
        row.addWidget(self.categories_card, 2)
        self.body.addLayout(row)

        self.treemap_card = self._make_card("Mapa de espacio", "Las carpetas más pesadas del análisis")
        self.treemap = TreemapWidget()
        self.treemap.item_clicked.connect(self._open_treemap_item)
        self.treemap_card.body.addWidget(self.treemap, 1)
        self.treemap_card.body.addWidget(
            label("Haz clic en un bloque para abrirlo en el explorador.", "Muted")
        )

        self.files_card = self._make_card("Archivos más pesados", "Los que más espacio consumen")
        self.files_table = DataTable(["Archivo", "Tamaño", "Categoría"])
        self.files_table.set_widths([None, 92, 125])
        self.files_table.setMinimumHeight(238)
        self.files_table.itemDoubleClicked.connect(self._open_file_row)
        self.files_card.body.addWidget(self.files_table)

        row2 = QHBoxLayout()
        row2.setSpacing(12)
        row2.addWidget(self.treemap_card, 3)
        row2.addWidget(self.files_card, 2)
        self.body.addLayout(row2)

        self.dirs_card = self._make_card("Carpetas más grandes", "Ordenadas por tamaño")
        self.dirs_layout = QVBoxLayout()
        self.dirs_layout.setContentsMargins(0, 0, 0, 0)
        self.dirs_layout.setSpacing(3)
        self.dirs_card.body.addLayout(self.dirs_layout)
        self.dirs_card.body.addStretch(1)

        self.compare_card = self._make_card("Comparativa", "Frente al análisis anterior")
        self.compare_icon = QLabel()
        self.compare_icon.setPixmap(icons.pixmap("history", 28, theme_tokens()["accent2"]))
        self.compare_card.body.addWidget(self.compare_icon)
        self.compare_title = label("Sin comparación disponible", "H3", wrap=True)
        self.compare_detail = label("", "Subtitle", wrap=True)
        self.compare_card.body.addWidget(self.compare_title)
        self.compare_card.body.addWidget(self.compare_detail)
        self.compare_card.body.addStretch(1)

        row3 = QHBoxLayout()
        row3.setSpacing(12)
        row3.addWidget(self.dirs_card, 2)
        row3.addWidget(self.compare_card, 1)
        self.body.addLayout(row3)

    def _make_card(self, title: str, subtitle: str) -> Card:
        card = Card()
        header = SectionHeader(title, subtitle)
        card.body.addWidget(header)
        return card

    def _open_treemap_item(self, data) -> None:
        if isinstance(data, str) and data:
            self.win.open_explorer(data)

    def _open_file_row(self, item) -> None:
        data = self.files_table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if data:
            self.win.open_explorer(str(data).rsplit("\\", 1)[0])

    def refresh(self) -> None:
        summary = self.win.current_summary()
        drives = get_drives()
        primary = drives[0] if drives else None
        if summary is None:
            self.hero_hint.setText(
                "Todavía no hay resultados. Elige una ubicación y Detectoom preparará un índice local."
            )
            self.stat_space.set_value("—", "Sin análisis todavía")
            self.stat_recoverable.set_value("—", "Inicia un análisis para calcularlo")
            self.stat_files.set_value("—", "El índice aparecerá aquí")
            self.stat_dirs.set_value("—", "También se contabilizan subcarpetas")
            self.donut.set_data([], "Sin datos", "analiza para empezar")
            clear_layout(self.legend_layout)
            self.legend_layout.addWidget(label("Aún no hay categorías.", "Muted", wrap=True))
            self.treemap.clear()
            self.files_table.setRowCount(0)
            clear_layout(self.dirs_layout)
            self.dirs_layout.addWidget(
                EmptyState("Sin carpetas analizadas", "Ejecuta un análisis para construir el mapa.", "folder")
            )
            self.compare_title.setText("Primer análisis pendiente")
            self.compare_detail.setText(
                "Cuando analices la misma ubicación dos veces podrás comparar cuánto espacio cambió."
            )
        else:
            recovered = summary.recoverable_bytes
            self.hero_hint.setText(
                f"Último análisis: {summary.location} · {format_datetime(summary.finished_at)} · "
                f"duración {format_duration(summary.duration)}"
            )
            self.stat_space.set_value(
                format_bytes(summary.total_bytes),
                f"{format_count(summary.file_count)} archivos indexados",
            )
            self.stat_recoverable.set_value(
                format_bytes(recovered),
                "Candidatos de limpieza seguros" if recovered else "Sin oportunidades claras",
            )
            self.stat_files.set_value(
                format_count(summary.file_count),
                f"{format_percent((summary.total_bytes / summary.total_disk * 100) if summary.total_disk else 0, 0)} del disco",
            )
            self.stat_dirs.set_value(
                format_count(summary.dir_count),
                f"{format_count(summary.inaccessible_count)} rutas sin acceso" if summary.inaccessible_count else "Todas las rutas accesibles",
            )
            self._fill_categories(summary)
            self._fill_storage(summary, primary)
            self._fill_detailed_rows(summary)
            self._fill_comparison(summary)

    def _fill_categories(self, summary) -> None:
        categories = sorted(summary.categories.items(), key=lambda item: item[1], reverse=True)
        segments = [
            (category_name(key), value, category_color(key)) for key, value in categories if value > 0
        ]
        total = sum(value for _key, value in categories)
        self.donut.set_data(segments, format_bytes(total), "archivos indexados")
        clear_layout(self.legend_layout)
        if not segments:
            self.legend_layout.addWidget(label("Sin categorías disponibles.", "Muted"))
            return
        for name, value, color in segments[:7]:
            row = QWidget()
            row.setObjectName("LegendRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(5, 3, 5, 3)
            layout.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(9, 9)
            dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
            layout.addWidget(dot)
            layout.addWidget(label(name, "ChipLabel"), 1)
            layout.addWidget(label(format_bytes(value), "RowSize"))
            percent = (value / total * 100) if total else 0
            layout.addWidget(label(f"{percent:.0f} %".replace(".", ","), "Muted"))
            self.legend_layout.addWidget(row)
        self.legend_layout.addStretch(1)

    def _fill_storage(self, summary, primary) -> None:
        total = summary.total_disk or (primary.total if primary else 0)
        free = summary.free_reported if summary.total_disk else (primary.free if primary else 0)
        used = summary.used_reported if summary.total_disk else (primary.used if primary else 0)
        categories = sorted(summary.categories.items(), key=lambda item: item[1], reverse=True)
        segment_total = total or max(1, used)
        segments = [
            (category_name(key), value, category_color(key)) for key, value in categories if value > 0
        ]
        indexed = sum(value for _key, value in categories)
        other = max(0, used - indexed)
        if other:
            segments.append(("Otros datos del volumen", other, theme_tokens()["surface3"]))
        if free:
            segments.append(("Espacio libre", free, theme_tokens()["border_soft"]))
        self.storage_bar.set_segments(segments, segment_total)
        self.storage_free.setText(f"{format_bytes(free)} libres")
        self.storage_total.setText(f"de {format_bytes(total)} · {format_percent((used / total * 100) if total else 0, 0)} usado")
        label_text = primary.display_name if primary else "Disco principal"
        self.storage_detail.setText(
            f"{label_text}. {format_bytes(indexed)} pertenecen a archivos indexados; "
            "el resto puede ser espacio del sistema, puntos de restauración o datos fuera del alcance analizado."
        )

    def _fill_detailed_rows(self, summary) -> None:
        scan_id = summary.scan_id
        show_hidden = bool(self.win.settings.get("show_hidden", False))
        dirs = self.win.database.get_top_dirs(scan_id, 7, show_hidden=show_hidden)
        clear_layout(self.dirs_layout)
        if not dirs:
            self.dirs_layout.addWidget(EmptyState("Sin carpetas destacadas", "No hay datos para esta vista.", "folder"))
        for index, item in enumerate(dirs):
            row = ClickableRow()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(7, 6, 7, 6)
            layout.setSpacing(9)
            icon = QLabel()
            icon.setPixmap(icons.pixmap("folder", 20, TREEMAP_COLORS[index % len(TREEMAP_COLORS)]))
            layout.addWidget(icon)
            text = QVBoxLayout()
            text.setContentsMargins(0, 0, 0, 0)
            text.setSpacing(0)
            text.addWidget(label(item.name, "RowName"))
            text.addWidget(label(short_path(item.path, 56), "RowPath"))
            layout.addLayout(text, 1)
            layout.addWidget(label(format_bytes(item.size), "RowSize"))
            layout.addWidget(label("›", "Muted"))
            row.clicked.connect(lambda path=item.path: self.win.open_explorer(path))
            self.dirs_layout.addWidget(row)

        entries = [
            TreemapEntry(
                name=item.name,
                size=item.size,
                color=TREEMAP_COLORS[index % len(TREEMAP_COLORS)],
                data=item.path,
                subtitle=short_path(item.path, 60),
            )
            for index, item in enumerate(dirs)
        ]
        if entries:
            self.treemap.set_entries(entries)
        else:
            categories = sorted(summary.categories.items(), key=lambda item: item[1], reverse=True)
            self.treemap.set_entries(
                [
                    TreemapEntry(
                        name=CATEGORY_NAMES.get(key, key),
                        size=value,
                        color=CATEGORY_COLORS.get(key, theme_tokens()["accent2"]),
                        data="",
                        subtitle="Categoría",
                    )
                    for key, value in categories
                    if value > 0
                ]
            )

        files = self.win.database.get_top_files(scan_id, 7, show_hidden=show_hidden)
        self.files_table.setRowCount(0)
        for item in files:
            row = self.files_table.add_row(
                [item.name, format_bytes(item.size), category_name(item.category)],
                icon=icons.icon("file", theme_tokens()[self._category_token(item.category)], 18),
                data=item.path,
            )
            self.files_table.item(row, 1).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.files_table.item(row, 0).setToolTip(item.path)

    def _category_token(self, category: str) -> str:
        mapping = {
            "videos": "red",
            "imagenes": "yellow",
            "musica": "accent2",
            "documentos": "blue",
            "comprimidos": "yellow",
            "instaladores": "green",
            "aplicaciones": "blue",
            "temporales": "muted",
            "caches": "accent2",
            "maquinas_virtuales": "red",
            "videojuegos": "green",
            "sistema": "muted",
        }
        return mapping.get(category, "text_dim")

    def _fill_comparison(self, summary) -> None:
        previous = self.win.database.previous_scan_same_location(summary.scan_id, summary.location)
        if not previous:
            self.compare_title.setText("Primer análisis de esta ubicación")
            self.compare_detail.setText(
                "Vuelve a analizarla más adelante para ver cuánto espacio ganaste o perdiste."
            )
            return
        delta = summary.total_bytes - int(previous.get("total_bytes", 0))
        if delta > 0:
            self.compare_title.setText(f"+{format_bytes(delta)} desde el análisis anterior")
            self.compare_detail.setText(
                f"Antes: {format_bytes(previous.get('total_bytes', 0))} · "
                f"{format_datetime(previous.get('finished_at', ''))}"
            )
        elif delta < 0:
            self.compare_title.setText(f"Se liberaron {format_bytes(abs(delta))}")
            self.compare_detail.setText(
                f"Antes: {format_bytes(previous.get('total_bytes', 0))} · "
                f"{format_datetime(previous.get('finished_at', ''))}"
            )
        else:
            self.compare_title.setText("Sin cambios de tamaño")
            self.compare_detail.setText(
                f"El total se mantiene en {format_bytes(summary.total_bytes)} desde el análisis anterior."
            )
