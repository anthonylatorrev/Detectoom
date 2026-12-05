"""Barra lateral de navegación principal."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.ui import icons
from app.ui.theme import theme_tokens
from app.ui.widgets.common import label
from app.utils.formatting import format_bytes
from app.version import APP_TAGLINE, APP_VERSION

NAV_ITEMS = [
    ("home", "Inicio", "home"),
    ("explorer", "Explorar", "explore"),
    ("large", "Archivos grandes", "files"),
    ("apps", "Aplicaciones", "apps"),
    ("cleanup", "Limpieza", "cleanup"),
    ("duplicates", "Duplicados", "duplicates"),
    ("history", "Historial", "history"),
    ("settings", "Configuración", "settings"),
]


class Sidebar(QFrame):
    navigate = Signal(str)
    scan_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(236)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(7)

        brand = QHBoxLayout()
        brand.setContentsMargins(4, 0, 0, 10)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(38))
        logo.setFixedSize(38, 38)
        brand.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        brand_text.addWidget(label("Detectoom", "Brand"))
        brand_text.addWidget(label(APP_TAGLINE, "BrandTag"))
        brand.addLayout(brand_text, 1)
        layout.addLayout(brand)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for key, title, icon_name in NAV_ITEMS:
            item = QPushButton(title)
            item.setObjectName("NavButton")
            item.setCheckable(True)
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            item.setIcon(icons.icon(icon_name, theme_tokens()["text_dim"], 19))
            item.setIconSize(QSize(19, 19))
            item.clicked.connect(lambda _checked=False, page=key: self.navigate.emit(page))
            self.group.addButton(item)
            self.buttons[key] = item
            layout.addWidget(item)

        layout.addStretch(1)
        self.status_card = QFrame()
        self.status_card.setObjectName("Inset")
        status = QVBoxLayout(self.status_card)
        status.setContentsMargins(12, 11, 12, 11)
        status.setSpacing(4)
        self.status_title = label("Sin análisis reciente", "StatLabel")
        self.status_detail = label("Analiza una ubicación para empezar.", "Muted", wrap=True)
        status.addWidget(self.status_title)
        status.addWidget(self.status_detail)
        layout.addWidget(self.status_card)

        self.scan_button = QPushButton(" Analizar espacio")
        self.scan_button.setObjectName("Primary")
        self.scan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_button.setIcon(icons.icon("search", theme_tokens()["accent_text"], 18))
        self.scan_button.setIconSize(QSize(18, 18))
        self.scan_button.clicked.connect(self.scan_requested.emit)
        layout.addWidget(self.scan_button)

        version = label(f"Detectoom {APP_VERSION} · 100 % local", "Version")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)
        self.set_active("home")

    def set_active(self, key: str) -> None:
        button = self.buttons.get(key)
        if button is not None:
            button.setChecked(True)

    def set_scanning(self, active: bool) -> None:
        self.scan_button.setEnabled(not active)
        self.scan_button.setText(" Analizando…" if active else " Analizar espacio")
        if active:
            self.status_title.setText("Análisis en curso")
            self.status_detail.setText("Puedes seguir navegando mientras Detectoom trabaja.")
        else:
            self.status_title.setText("Análisis disponible")
            self.status_detail.setText("Consulta los resultados o inicia uno nuevo.")

    def set_last_scan(self, location: str, total: int) -> None:
        self.status_title.setText("Último análisis")
        self.status_detail.setText(f"{location}\n{format_bytes(total)} indexados")

    def set_theme_icons(self) -> None:
        for key, _title, icon_name in NAV_ITEMS:
            self.buttons[key].setIcon(icons.icon(icon_name, theme_tokens()["text_dim"], 19))
        self.scan_button.setIcon(icons.icon("search", theme_tokens()["accent_text"], 18))
