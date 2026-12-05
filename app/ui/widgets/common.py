"""Componentes visuales reutilizables de Detectoom."""
from __future__ import annotations

from typing import Iterable, Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.ui import icons
from app.ui.theme import repolish, theme_tokens


def label(
    text: str = "",
    object_name: str | None = None,
    *,
    wrap: bool = False,
    selectable: bool = False,
) -> QLabel:
    widget = QLabel(text)
    if object_name:
        widget.setObjectName(object_name)
    widget.setWordWrap(wrap)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def hbox(
    *items: QWidget,
    spacing: int = 10,
    margins: tuple[int, int, int, int] = (0, 0, 0, 0),
) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    for item in items:
        if isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


def vbox(
    *items: QWidget,
    spacing: int = 10,
    margins: tuple[int, int, int, int] = (0, 0, 0, 0),
) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    for item in items:
        if isinstance(item, QWidget):
            layout.addWidget(item)
        else:
            layout.addLayout(item)
    return layout


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child = item.layout()
        if widget is not None:
            widget.deleteLater()
        elif child is not None:
            clear_layout(child)


def button(
    text: str,
    *,
    kind: str = "Secondary",
    icon_name: str | None = None,
    tooltip: str = "",
    callback=None,
) -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(kind)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        widget.setIcon(icons.icon(icon_name, theme_tokens()["text"], 18))
        widget.setIconSize(QSize(18, 18))
    if tooltip:
        widget.setToolTip(tooltip)
    if callback is not None:
        widget.clicked.connect(callback)
    return widget


def icon_button(
    icon_name: str,
    *,
    tooltip: str = "",
    size: int = 32,
    color: str | None = None,
    callback=None,
) -> QPushButton:
    widget = QPushButton()
    widget.setObjectName("IconButton")
    widget.setFixedSize(size, size)
    widget.setIcon(icons.icon(icon_name, color or theme_tokens()["text_dim"], 18))
    widget.setIconSize(QSize(18, 18))
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        widget.setToolTip(tooltip)
    if callback is not None:
        widget.clicked.connect(callback)
    return widget


class ClickableRow(QFrame):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class Card(QFrame):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        padding: int = 18,
        spacing: int = 12,
        horizontal: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QHBoxLayout(self) if horizontal else QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)

    def add(self, item) -> None:
        if isinstance(item, QWidget):
            self.body.addWidget(item)
        else:
            self.body.addLayout(item)


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(4)
        self.title = label(title, "H1")
        self.subtitle = label(subtitle, "Subtitle", wrap=True)
        text_col.addWidget(self.title)
        text_col.addWidget(self.subtitle)
        row.addLayout(text_col, 1)
        self.actions = QHBoxLayout()
        self.actions.setContentsMargins(0, 0, 0, 0)
        self.actions.setSpacing(8)
        row.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget)

    def set_title(self, text: str) -> None:
        self.title.setText(text)

    def set_subtitle(self, text: str) -> None:
        self.subtitle.setText(text)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        self.title = label(title, "SectionTitle")
        text_col.addWidget(self.title)
        if subtitle:
            self.subtitle = label(subtitle, "Muted")
            text_col.addWidget(self.subtitle)
        row.addLayout(text_col, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        row.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> None:
        self.actions.addWidget(widget)


class Badge(QLabel):
    def __init__(self, text: str = "", level: str = "neutro", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_level(level)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_level(self, level: str) -> None:
        self.setProperty("level", level)
        repolish(self)


class StatCard(Card):
    def __init__(
        self,
        title: str,
        value: str = "—",
        hint: str = "",
        icon_name: str = "database",
        accent: str = "accent",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, padding=16, spacing=10)
        self.setMinimumWidth(150)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(34, 34)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setPixmap(icons.pixmap(icon_name, 20, theme_tokens()[accent]))
        self.icon_label.setStyleSheet(
            f"background: {theme_tokens()[accent + '_soft'] if accent + '_soft' in theme_tokens() else theme_tokens()['surface2']};"
            "border-radius: 9px;"
        )
        title_label = label(title, "StatLabel")
        top.addWidget(self.icon_label)
        top.addWidget(title_label, 1)
        self.body.addLayout(top)
        self.value_label = label(value, "StatValue")
        self.body.addWidget(self.value_label)
        self.hint_label = label(hint, "StatHint", wrap=True)
        self.body.addWidget(self.hint_label)

    def set_value(self, value: str, hint: str | None = None) -> None:
        self.value_label.setText(value)
        if hint is not None:
            self.hint_label.setText(hint)


class EmptyState(QWidget):
    def __init__(
        self,
        title: str,
        description: str = "",
        icon_name: str = "search",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 34, 24, 34)
        layout.setSpacing(9)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.pixmap(icon_name, 42, theme_tokens()["muted"]))
        layout.addWidget(icon_label)
        title_label = label(title, "H3")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        if description:
            description_label = label(description, "Subtitle", wrap=True)
            description_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            description_label.setMaximumWidth(470)
            layout.addWidget(description_label, 0, Qt.AlignmentFlag.AlignHCenter)
        self.root_layout = layout

    def add_action(self, widget: QWidget) -> None:
        self.root_layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)


class KeyValueRow(QWidget):
    def __init__(self, key: str, value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(12)
        key_label = label(key, "Muted")
        self.value_label = label(value, "PathText", wrap=True, selectable=True)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(key_label, 0)
        row.addWidget(self.value_label, 1)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class DataTable(QTableWidget):
    def __init__(self, columns: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(0, len(columns), parent)
        self.setHorizontalHeaderLabels(list(columns))
        self.verticalHeader().setVisible(False)
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWordWrap(False)
        self.setSortingEnabled(False)
        self.setMinimumHeight(180)
        self.horizontalHeader().setHighlightSections(False)
        self.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.setIconSize(QSize(20, 20))
        self.setCornerButtonEnabled(False)
        self.setStyleSheet("QTableWidget::item { padding-left: 8px; padding-right: 8px; }")

    def set_widths(self, widths: Sequence[int | None]) -> None:
        header = self.horizontalHeader()
        for index, width in enumerate(widths):
            if width is None:
                header.setSectionResizeMode(index, header.ResizeMode.Stretch)
            else:
                header.setSectionResizeMode(index, header.ResizeMode.Interactive)
                self.setColumnWidth(index, width)

    def add_row(self, values: Sequence[str], *, icon: QIcon | None = None, data=None) -> int:
        row = self.rowCount()
        self.insertRow(row)
        for column, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            if column == 0 and icon is not None:
                item.setIcon(icon)
            self.setItem(row, column, item)
        if data is not None:
            self.item(row, 0).setData(Qt.ItemDataRole.UserRole, data)
        return row

    def selected_data(self) -> list:
        rows = sorted({index.row() for index in self.selectedIndexes()})
        result = []
        for row in rows:
            item = self.item(row, 0)
            if item is not None:
                result.append(item.data(Qt.ItemDataRole.UserRole))
        return [item for item in result if item is not None]

    def set_empty_message(self, text: str) -> None:
        self.setToolTip(text)


class ScrollBody(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ContentArea")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName("ContentArea")
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 0, 4)
        self.body.setSpacing(16)
        self.scroll.setWidget(self.content)
        self.outer.addWidget(self.scroll)

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self.body.addWidget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        self.body.addLayout(layout, stretch)

    def add_stretch(self, stretch: int = 1) -> None:
        self.body.addStretch(stretch)


class Page(QWidget):
    def __init__(
        self,
        title: str,
        subtitle: str = "",
        *,
        scroll: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ContentArea")
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(16)
        self.header = PageHeader(title, subtitle)
        root.addWidget(self.header)
        if scroll:
            scroll_body = ScrollBody(self)
            root.addWidget(scroll_body, 1)
            self.body = scroll_body.body
            self.scroll_area = scroll_body.scroll
        else:
            holder = QWidget()
            holder.setObjectName("ContentArea")
            self.body = QVBoxLayout(holder)
            self.body.setContentsMargins(0, 0, 0, 0)
            self.body.setSpacing(16)
            root.addWidget(holder, 1)
            self.scroll_area = None

    def refresh(self) -> None:
        return


def apply_label_color(widget: QLabel, token: str) -> None:
    palette = widget.palette()
    palette.setColor(widget.foregroundRole(), QColor(theme_tokens()[token]))
    widget.setPalette(palette)


def bold_font(widget: QWidget, weight: int = QFont.Weight.DemiBold) -> None:
    font = widget.font()
    font.setWeight(weight)
    widget.setFont(font)


def empty_state_layout(widget: QWidget) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    return layout


__all__ = [
    "Badge",
    "Card",
    "ClickableRow",
    "DataTable",
    "EmptyState",
    "KeyValueRow",
    "Page",
    "PageHeader",
    "SectionHeader",
    "StatCard",
    "apply_label_color",
    "bold_font",
    "button",
    "clear_layout",
    "empty_state_layout",
    "hbox",
    "icon_button",
    "label",
    "vbox",
]
