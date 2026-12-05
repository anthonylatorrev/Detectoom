"""Temas visuales y hoja de estilos de Detectoom."""
from __future__ import annotations

from string import Template

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0A0D12",
        "bg2": "#0E131A",
        "sidebar": "#0B1016",
        "surface": "#121822",
        "surface2": "#172030",
        "surface3": "#1D2839",
        "border": "#273448",
        "border_soft": "#1E293A",
        "text": "#EAF0FA",
        "text_dim": "#9AA8BC",
        "muted": "#6F7F95",
        "accent": "#21D4B4",
        "accent_hover": "#3BE7C7",
        "accent_press": "#17B99C",
        "accent_soft": "#123B38",
        "accent_text": "#04241F",
        "accent2": "#5B7CFA",
        "accent2_soft": "#1A2440",
        "green": "#35C98B",
        "green_soft": "#123428",
        "yellow": "#F4B740",
        "yellow_soft": "#3A2D10",
        "red": "#F05D6B",
        "red_soft": "#3A1920",
        "blue": "#5AA7FF",
        "blue_soft": "#142B45",
        "shadow": "#000000",
        "scroll": "#2A374B",
        "table_alt": "#141C28",
    },
    "light": {
        "bg": "#F3F6FB",
        "bg2": "#FFFFFF",
        "sidebar": "#FFFFFF",
        "surface": "#FFFFFF",
        "surface2": "#F2F5FA",
        "surface3": "#E8EEF7",
        "border": "#D7E0EC",
        "border_soft": "#E4EAF3",
        "text": "#17202E",
        "text_dim": "#5B6A80",
        "muted": "#8391A5",
        "accent": "#0FB39B",
        "accent_hover": "#14C9AD",
        "accent_press": "#0A8F7C",
        "accent_soft": "#DDF7F2",
        "accent_text": "#FFFFFF",
        "accent2": "#4C6EF5",
        "accent2_soft": "#E7ECFE",
        "green": "#0F9F63",
        "green_soft": "#DFF6EC",
        "yellow": "#B77900",
        "yellow_soft": "#FFF2D6",
        "red": "#D64550",
        "red_soft": "#FDE4E6",
        "blue": "#2F7FE0",
        "blue_soft": "#E2EFFD",
        "shadow": "#22314A",
        "scroll": "#C9D4E2",
        "table_alt": "#F8FAFD",
    },
}

_current_theme = "dark"


def theme_tokens(theme: str | None = None) -> dict[str, str]:
    return THEMES.get(theme or _current_theme, THEMES["dark"])


def current_theme() -> str:
    return _current_theme


def color(token: str, theme: str | None = None) -> QColor:
    return QColor(theme_tokens(theme).get(token, "#9AA8BC"))


QSS = Template(
    """
* { outline: 0; }
QWidget {
    font-family: "Segoe UI", "Segoe UI Variable", Arial;
    font-size: 10pt;
    color: $text;
}
QMainWindow, QDialog { background: $bg; }
QWidget#AppRoot { background: $bg; }
QFrame#Sidebar {
    background: $sidebar;
    border-right: 1px solid $border_soft;
}
QWidget#ContentArea { background: $bg; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }

QLabel { background: transparent; }
QLabel#H1 { font-size: 23pt; font-weight: 700; color: $text; }
QLabel#H2 { font-size: 15pt; font-weight: 700; color: $text; }
QLabel#H3 { font-size: 11.5pt; font-weight: 700; color: $text; }
QLabel#Subtitle { font-size: 10pt; color: $text_dim; }
QLabel#Muted { color: $muted; font-size: 9pt; }
QLabel#StatValue { font-size: 21pt; font-weight: 700; color: $text; }
QLabel#StatLabel { font-size: 9pt; color: $text_dim; font-weight: 600; }
QLabel#StatHint { font-size: 8.5pt; color: $muted; }
QLabel#Brand { font-size: 16pt; font-weight: 800; color: $text; }
QLabel#BrandTag { font-size: 8.5pt; color: $muted; }
QLabel#Version { font-size: 8.5pt; color: $muted; }
QLabel#PathText { color: $text_dim; font-size: 9pt; }
QLabel#BigNumber { font-size: 27pt; font-weight: 700; color: $text; }
QLabel#SectionTitle { font-size: 12.5pt; font-weight: 700; color: $text; }
QLabel#ChipLabel { color: $text_dim; font-size: 8.8pt; }
QLabel#Divider { background: $border_soft; max-height: 1px; min-height: 1px; }

QFrame#Card {
    background: $surface;
    border: 1px solid $border_soft;
    border-radius: 16px;
}
QFrame#Card:hover { border-color: $border; }
QFrame#Inset {
    background: $surface2;
    border: 1px solid $border_soft;
    border-radius: 12px;
}
QFrame#Chip {
    background: $surface2;
    border: 1px solid $border_soft;
    border-radius: 10px;
}
QFrame#Toast {
    background: $surface3;
    border: 1px solid $border;
    border-radius: 12px;
}
QFrame#Banner {
    background: $accent2_soft;
    border: 1px solid $border;
    border-radius: 14px;
}
QFrame#WarningBox {
    background: $yellow_soft;
    border: 1px solid $yellow;
    border-radius: 12px;
}
QFrame#InfoBox {
    background: $blue_soft;
    border: 1px solid $border_soft;
    border-radius: 12px;
}
QFrame#DangerBox {
    background: $red_soft;
    border: 1px solid $red;
    border-radius: 12px;
}
QFrame#SuccessBox {
    background: $green_soft;
    border: 1px solid $green;
    border-radius: 12px;
}

QPushButton {
    font-weight: 600;
    border-radius: 9px;
    padding: 8px 14px;
    border: 1px solid transparent;
    background: transparent;
    color: $text;
}
QPushButton:disabled { color: $muted; background: $surface2; border-color: $border_soft; }
QPushButton#Primary {
    background: $accent;
    color: $accent_text;
    border: 1px solid $accent;
}
QPushButton#Primary:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#Primary:pressed { background: $accent_press; }
QPushButton#Secondary {
    background: $surface2;
    border: 1px solid $border;
    color: $text;
}
QPushButton#Secondary:hover { background: $surface3; border-color: $border; }
QPushButton#Ghost {
    background: transparent;
    border: 1px solid transparent;
    color: $text_dim;
    padding: 7px 10px;
}
QPushButton#Ghost:hover { background: $surface2; color: $text; }
QPushButton#Danger {
    background: $red_soft;
    border: 1px solid $red;
    color: $red;
}
QPushButton#Danger:hover { background: $red; color: #FFFFFF; }
QPushButton#Success {
    background: $green_soft;
    border: 1px solid $green;
    color: $green;
}
QPushButton#IconButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px;
}
QPushButton#IconButton:hover { background: $surface2; border-color: $border_soft; }
QPushButton#Segment {
    background: transparent;
    color: $text_dim;
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 6px 12px;
    font-size: 9pt;
}
QPushButton#Segment:hover { color: $text; background: $surface2; }
QPushButton#Segment:checked {
    background: $surface;
    color: $accent;
    border: 1px solid $border;
}
QPushButton#NavButton {
    text-align: left;
    background: transparent;
    color: $text_dim;
    border: none;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 9.8pt;
    font-weight: 600;
}
QPushButton#NavButton:hover { background: $surface2; color: $text; }
QPushButton#NavButton:checked {
    background: $accent_soft;
    color: $accent;
}
QPushButton#QuickChip {
    background: $surface2;
    border: 1px solid $border_soft;
    color: $text_dim;
    border-radius: 9px;
    padding: 7px 11px;
    font-size: 9pt;
    font-weight: 600;
}
QPushButton#QuickChip:hover { color: $text; border-color: $accent; background: $surface3; }
QPushButton#LinkButton {
    background: transparent;
    border: none;
    color: $accent2;
    padding: 2px 4px;
    font-size: 9pt;
}
QPushButton#LinkButton:hover { color: $accent_hover; text-decoration: underline; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background: $surface2;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 7px 10px;
    color: $text;
    selection-background-color: $accent;
    selection-color: $accent_text;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border-color: $accent;
    background: $surface;
}
QLineEdit::placeholder { color: $muted; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: $surface;
    border: 1px solid $border;
    selection-background-color: $accent_soft;
    selection-color: $text;
    padding: 4px;
    outline: 0;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 16px; border: none; background: transparent;
}

QCheckBox, QRadioButton { spacing: 8px; color: $text; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 17px; height: 17px;
    border: 1.5px solid $border;
    background: $surface;
}
QCheckBox::indicator { border-radius: 5px; }
QRadioButton::indicator { border-radius: 9px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QRadioButton::indicator:checked { background: $accent; border: 4px solid $surface; outline: 2px solid $accent; }

QProgressBar {
    background: $surface2;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: $accent; border-radius: 4px; }

QTableWidget, QTreeWidget, QListWidget {
    background: $surface;
    alternate-background-color: $table_alt;
    border: 1px solid $border_soft;
    border-radius: 12px;
    gridline-color: $border_soft;
    selection-background-color: $accent_soft;
    selection-color: $text;
    outline: 0;
}
QTableWidget::item, QTreeWidget::item { padding: 5px 6px; }
QTableWidget::item:selected, QTreeWidget::item:selected {
    background: $accent_soft;
    color: $text;
}
QHeaderView::section {
    background: $surface2;
    color: $text_dim;
    border: none;
    border-bottom: 1px solid $border_soft;
    border-right: 1px solid $border_soft;
    padding: 8px 8px;
    font-weight: 700;
    font-size: 8.8pt;
}
QTableCornerButton::section { background: $surface2; border: none; }
QTreeWidget::branch { background: transparent; }
QTreeWidget::branch:has-children:closed { image: none; }
QListWidget::item { padding: 7px 8px; border-radius: 7px; }
QListWidget::item:hover { background: $surface2; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: $accent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 4px; min-width: 28px; }
QScrollBar::handle:horizontal:hover { background: $accent; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

QToolTip {
    background: $surface3;
    color: $text;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 6px 9px;
    font-size: 9pt;
}
QMenu {
    background: $surface;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item { padding: 7px 24px 7px 12px; border-radius: 6px; }
QMenu::item:selected { background: $accent_soft; color: $text; }
QMenu::separator { height: 1px; background: $border_soft; margin: 5px 8px; }

QSplitter::handle { background: transparent; width: 10px; }
QScrollBar::corner { background: transparent; }
QGroupBox {
    border: 1px solid $border_soft;
    border-radius: 12px;
    margin-top: 12px;
    padding: 12px;
    font-weight: 700;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: $text_dim; }

QLabel[level="verde"] { color: $green; background: $green_soft; border: 1px solid $green; border-radius: 8px; padding: 3px 8px; font-size: 8.3pt; font-weight: 700; }
QLabel[level="amarillo"] { color: $yellow; background: $yellow_soft; border: 1px solid $yellow; border-radius: 8px; padding: 3px 8px; font-size: 8.3pt; font-weight: 700; }
QLabel[level="rojo"] { color: $red; background: $red_soft; border: 1px solid $red; border-radius: 8px; padding: 3px 8px; font-size: 8.3pt; font-weight: 700; }
QLabel[level="azul"] { color: $blue; background: $blue_soft; border: 1px solid $blue; border-radius: 8px; padding: 3px 8px; font-size: 8.3pt; font-weight: 700; }
QLabel[level="neutro"] { color: $text_dim; background: $surface2; border: 1px solid $border_soft; border-radius: 8px; padding: 3px 8px; font-size: 8.3pt; font-weight: 700; }

QFrame#TopRow { background: transparent; border-radius: 9px; }
QFrame#TopRow:hover { background: $surface2; }
QLabel#RowName { font-weight: 600; color: $text; }
QLabel#RowPath { color: $muted; font-size: 8.3pt; }
QLabel#RowSize { color: $text_dim; font-weight: 600; }

QWidget#DetailPanel { background: $surface; border: 1px solid $border_soft; border-radius: 14px; }
QWidget#LegendRow { background: transparent; border-radius: 7px; }
QWidget#LegendRow:hover { background: $surface2; }
QWidget#CategoryRow { background: transparent; border-radius: 8px; }
QWidget#CategoryRow:hover { background: $surface2; }
"""
)


def app_stylesheet(theme: str) -> str:
    return QSS.substitute(theme_tokens(theme))


def apply_theme(app: QApplication, theme: str) -> None:
    global _current_theme
    _current_theme = theme if theme in THEMES else "dark"
    app.setStyle("Fusion")
    font = QFont("Segoe UI")
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(app_stylesheet(_current_theme))


def apply_shadow(widget, *, blur: int = 30, alpha: int = 45, y_offset: int = 6) -> None:
    from PySide6.QtWidgets import QGraphicsDropShadowEffect

    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y_offset)
    tokens = theme_tokens()
    shadow = QColor(tokens["shadow"])
    shadow.setAlpha(alpha)
    effect.setColor(shadow)
    widget.setGraphicsEffect(effect)


def repolish(widget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
