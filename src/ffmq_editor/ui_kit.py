"""Look and spacing of every window, shared with FF4Workshop and FF6Workshop.

  * a dark theme with one accent colour (setup_app)
  * one spacing scale (S, M, L, XL) for every margin and gap
  * a wheel guard: combo boxes, spin boxes and sliders ignore the mouse wheel
    unless they were clicked first, so scrolling a panel never edits values
  * tidy(): the same margins in every dialog
  * WindowState: remember window sizes and splitter positions
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Sequence

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, QStandardPaths, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QDial, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLayout, QMainWindow, QPushButton, QScrollArea, QSlider, QSplitter, QStackedWidget, QStatusBar, QStyleFactory,
    QTabWidget, QToolBar, QTreeWidget, QVBoxLayout, QWidget,
)

# --------------------------------------------------------------------------- #
# Design tokens
# --------------------------------------------------------------------------- #
# Spacing scale (px). Use ONLY these for setContentsMargins / setSpacing.
S, M, L, XL = 4, 8, 12, 16

CONTROL_H = 30          # height of buttons, line edits, combos, spin boxes
RADIUS = 5              # corner radius for controls; panels use RADIUS + 1

ACCENT = "#4c8dff"      # the ONE accent colour; change per app if desired

COLORS = {
    "window":   "#1b1d21",  # app background
    "panel":    "#22252a",  # raised surfaces (group boxes, side panels)
    "field":    "#16181b",  # inputs, lists, tables
    "hover":    "#2b2f35",
    "border":   "#33373e",
    "border_hi": "#454a53",
    "text":     "#e3e5e8",
    "text_dim": "#9aa0a8",
    "text_off": "#5d636b",
    "danger":   "#e5534b",
    "success":  "#3fb950",
    "warning":  "#d29922",
}


def _accent_variants(hex_color: str) -> tuple[str, str, str]:
    c = QColor(hex_color)
    sel = f"rgba({c.red()}, {c.green()}, {c.blue()}, 70)"  # translucent accent for selections
    return c.lighter(115).name(), c.darker(120).name(), sel  # hover, pressed, selection


def _arrow_icons() -> dict[str, str]:
    """Write tiny chevron SVGs to a cache dir; QSS can only load images from files."""
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)) / "qt_kit_icons"
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, pts, col in (("down", "3,5 7,9 11,5", COLORS["text_dim"]),
                           ("up", "3,9 7,5 11,9", COLORS["text_dim"]),
                           ("down_off", "3,5 7,9 11,5", COLORS["text_off"]),
                           ("up_off", "3,9 7,5 11,9", COLORS["text_off"])):
        f = folder / f"{name}.svg"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
               f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.6" '
               f'stroke-linecap="round" stroke-linejoin="round"/></svg>')
        if not f.exists() or f.read_text() != svg:
            f.write_text(svg)
        paths[name] = f.as_posix()
    extra = {
        "check": '<polyline points="3,7.5 6,10.5 11,4" fill="none" stroke="#ffffff" stroke-width="2" '
                 'stroke-linecap="round" stroke-linejoin="round"/>',
        "check_off": '<polyline points="3,7.5 6,10.5 11,4" fill="none" stroke="%s" stroke-width="2" '
                     'stroke-linecap="round" stroke-linejoin="round"/>' % COLORS["text_off"],
        "dot": '<circle cx="7" cy="7" r="3" fill="#ffffff"/>',
    }
    for name, body in extra.items():
        f = folder / f"{name}.svg"
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">{body}</svg>'
        if not f.exists() or f.read_text() != svg:
            f.write_text(svg)
        paths[name] = f.as_posix()
    return paths


def build_qss(accent: str = ACCENT) -> str:
    c = COLORS
    ico = _arrow_icons()
    acc_hover, acc_pressed, acc_sel = _accent_variants(accent)
    return f"""
* {{ outline: 0; }}
QWidget {{ color: {c['text']}; }}
QMainWindow, QDialog {{ background: {c['window']}; }}
QToolTip {{
    background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border_hi']};
    padding: 4px 6px; border-radius: {RADIUS}px;
}}

/* ---- Text inputs ---------------------------------------------------- */
QLineEdit, QComboBox, QAbstractSpinBox, QDateTimeEdit {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: {RADIUS}px;
    padding: 0 8px; min-height: {CONTROL_H - 2}px;
    selection-background-color: {accent}; selection-color: #ffffff;
}}
QTextEdit, QPlainTextEdit {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: {RADIUS}px;
    padding: 4px; selection-background-color: {accent}; selection-color: #ffffff;
}}
QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover,
QTextEdit:hover, QPlainTextEdit:hover {{ border-color: {c['border_hi']}; }}
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus,
QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {accent}; }}
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
    color: {c['text_off']}; background: {c['window']};
}}
QLineEdit[readOnly="true"] {{ background: {c['window']}; color: {c['text_dim']}; }}

QComboBox {{ padding-right: 24px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right;
    width: 24px; border: none; }}
QComboBox::down-arrow {{ image: url({ico['down']}); width: 14px; height: 14px; }}
QComboBox::down-arrow:disabled {{ image: url({ico['down_off']}); }}
QComboBox QAbstractItemView {{
    background: {c['panel']}; border: 1px solid {c['border_hi']}; padding: 4px;
    selection-background-color: {c['hover']}; selection-color: {c['text']};
}}
QAbstractSpinBox {{ padding-right: 22px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: border; width: 20px; border: none; background: transparent; }}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin: 2px 2px 0 0; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 2px 2px 0; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{
    background: {c['hover']}; border-radius: 3px; }}
QAbstractSpinBox::up-arrow {{ image: url({ico['up']}); width: 10px; height: 10px; }}
QAbstractSpinBox::down-arrow {{ image: url({ico['down']}); width: 10px; height: 10px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off {{ image: url({ico['up_off']}); }}
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: url({ico['down_off']}); }}

/* ---- Buttons -------------------------------------------------------- */
QPushButton, QToolButton {{
    background: {c['hover']}; border: 1px solid {c['border']}; border-radius: {RADIUS}px;
    padding: 0 14px; min-height: {CONTROL_H - 2}px;
}}
QToolButton {{ padding: 0 6px; }}
QPushButton:hover, QToolButton:hover {{ background: #33383f; border-color: {c['border_hi']}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {c['border']}; }}
QPushButton:checked, QToolButton:checked {{ background: {acc_sel}; border-color: {accent}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c['text_off']}; background: {c['panel']}; }}
QPushButton:default, QPushButton[primary="true"] {{
    background: {accent}; border-color: {accent}; color: #ffffff;
}}
QPushButton:default:hover, QPushButton[primary="true"]:hover {{ background: {acc_hover}; }}
QPushButton:default:pressed, QPushButton[primary="true"]:pressed {{ background: {acc_pressed}; }}
QPushButton[primary="true"]:disabled {{ background: {c['hover']}; border-color: {c['border']};
    color: {c['text_off']}; }}
QPushButton[danger="true"] {{ color: {c['danger']}; }}
QPushButton[flat="true"], QToolButton[autoRaise="true"] {{ background: transparent; border: none; }}
QPushButton[flat="true"]:hover, QToolButton[autoRaise="true"]:hover {{ background: {c['hover']}; }}

QToolBar QToolButton {{ padding: 0 8px; background: transparent; border: 1px solid transparent; }}
QToolBar QToolButton:hover {{ background: {c['hover']}; }}
QToolBar QToolButton:checked {{ background: {acc_sel}; border-color: {accent}; }}
QToolBar QToolButton:disabled {{ background: transparent; }}

QCheckBox, QRadioButton, QGroupBox::title {{ spacing: 8px; }}
QCheckBox::indicator, QGroupBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #59606a; background: {c['field']}; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 8px;
    border: 1px solid #59606a; background: {c['field']}; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover, QGroupBox::indicator:hover {{
    border-color: {accent}; }}
QCheckBox::indicator:checked, QGroupBox::indicator:checked {{
    background: {accent}; border-color: {accent}; image: url({ico['check']}); }}
QRadioButton::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({ico['dot']}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{
    border-color: {c['border']}; background: {c['window']}; }}
QCheckBox::indicator:checked:disabled {{ image: url({ico['check_off']}); }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {c['text_off']}; }}

/* ---- Containers ----------------------------------------------------- */
QGroupBox {{
    background: {c['panel']}; border: 1px solid {c['border']}; border-radius: {RADIUS + 1}px;
    margin-top: 22px; padding: {L}px {L}px {L}px {L}px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 2px; top: 2px; padding: 0; color: {c['text_dim']}; font-weight: 600;
}}
QFrame[panel="true"] {{
    background: {c['panel']}; border: 1px solid {c['border']}; border-radius: {RADIUS + 1}px;
}}
QSplitter::handle {{ background: {c['window']}; }}
QSplitter::handle:horizontal {{ width: 6px; }}
QSplitter::handle:vertical {{ height: 6px; }}
QSplitter::handle:hover {{ background: {c['border']}; }}

QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: {RADIUS}px; top: -1px;
    background: {c['panel']}; }}
QTabBar::tab {{ background: transparent; color: {c['text_dim']}; padding: 7px 14px;
    border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom-color: {accent}; }}
QTabBar::tab:hover:!selected {{ color: {c['text']}; }}

/* ---- Item views ----------------------------------------------------- */
QListView, QTreeView, QTableView, QListWidget, QTreeWidget, QTableWidget {{
    background: {c['field']}; alternate-background-color: #1a1c20;
    border: 1px solid {c['border']}; border-radius: {RADIUS}px;
    selection-background-color: {acc_sel}; selection-color: {c['text']};
    gridline-color: {c['border']};
}}
QTreeView {{ show-decoration-selected: 1; selection-background-color: transparent; }}
QListView::item, QTreeView::item {{ padding: 4px 6px; }}
QTableView::item {{ padding: 0 8px; }}
QListView::item:hover, QTreeView::item:hover {{ background: {c['hover']}; }}
QTreeView::branch:selected:!has-children {{ background: transparent; }}
QListView::item:selected, QTreeView::item:selected {{ background: {acc_sel}; color: {c['text']}; }}
QHeaderView::section {{
    background: {c['panel']}; color: {c['text_dim']}; border: none;
    border-right: 1px solid {c['border']}; border-bottom: 1px solid {c['border']};
    padding: 5px 8px; font-weight: 600;
}}
QHeaderView::section:last {{ border-right: none; }}
QTableCornerButton::section {{ background: {c['panel']}; border: none; }}

/* ---- Scrollbars (slim, no arrows) ----------------------------------- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c['border_hi']}; border-radius: 3px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: #5a606a; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

/* ---- Progress, sliders --------------------------------------------- */
QProgressBar {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: {RADIUS}px;
    text-align: center; color: {c['text_dim']}; min-height: 18px; max-height: 18px;
}}
QProgressBar::chunk {{ background: {accent}; border-radius: {RADIUS - 1}px; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['text']}; width: 14px; height: 14px;
    margin: -5px 0; border-radius: 7px; }}

/* ---- Menus, bars ---------------------------------------------------- */
QMenuBar {{ background: {c['window']}; padding: 2px; }}
QMenuBar::item {{ padding: 4px 10px; border-radius: {RADIUS}px; }}
QMenuBar::item:selected {{ background: {c['hover']}; }}
QMenu {{ menu-scrollable: 1; background: {c['panel']}; border: 1px solid {c['border_hi']}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c['hover']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 6px; }}
QToolBar::handle {{ width: 0; height: 0; image: none; }}
QToolBar {{ background: {c['window']}; border: none; border-bottom: 1px solid {c['border']};
    padding: 4px; spacing: 4px; }}
QToolBar:vertical {{ border-bottom: none; }}
QStatusBar {{ background: {c['window']}; color: {c['text_dim']}; border-top: 1px solid {c['border']}; }}
QStatusBar::item {{ border: none; }}

/* ---- Semantic labels: setProperty("role", "...") -------------------- */
QLabel[role="title"] {{ font-size: 15pt; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: 11pt; font-weight: 600; }}
QLabel[role="hint"] {{ color: {c['text_dim']}; }}
QLabel[role="error"] {{ color: {c['danger']}; }}
QLabel[role="success"] {{ color: {c['success']}; }}
QLabel[role="warning"], QToolButton[role="warning"] {{ color: {c['warning']}; }}
QToolButton[role="error"] {{ color: {c['danger']}; }}
QListWidget#tiles::item {{ padding: 0; border: 2px solid transparent; }}
QListWidget#tiles::item:hover {{ background: {c['border_hi']}; }}
QListWidget#tiles::item:selected {{ background: transparent; border-color: #ffffff; }}
"""


def _dark_palette(accent: str) -> QPalette:
    c = COLORS
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: c["window"], QPalette.ColorRole.WindowText: c["text"],
        QPalette.ColorRole.Base: c["field"], QPalette.ColorRole.AlternateBase: "#1a1c20",
        QPalette.ColorRole.Text: c["text"], QPalette.ColorRole.Button: c["hover"], QPalette.ColorRole.ButtonText: c["text"],
        QPalette.ColorRole.ToolTipBase: c["panel"], QPalette.ColorRole.ToolTipText: c["text"],
        QPalette.ColorRole.PlaceholderText: c["text_off"], QPalette.ColorRole.Highlight: accent,
        QPalette.ColorRole.HighlightedText: "#ffffff", QPalette.ColorRole.Link: accent, QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.Mid: c["border"], QPalette.ColorRole.Dark: "#111214", QPalette.ColorRole.Light: c["border_hi"],
    }
    for role, col in roles.items():
        p.setColor(role, QColor(col))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(c["text_off"]))
    return p


# --------------------------------------------------------------------------- #
# Wheel guard
# --------------------------------------------------------------------------- #
_wheel_guard: QObject | None = None
_WHEEL_SENSITIVE = (QComboBox, QAbstractSpinBox, QSlider, QDial)


def scrolled(page: QWidget) -> QScrollArea:
    """A column of controls that scrolls when the window is too low for it."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(page)
    area.setMinimumWidth(max(page.minimumWidth(), page.minimumSizeHint().width()) + area.verticalScrollBar().sizeHint().width())
    return area


def keep_readable(dialog: QDialog) -> None:
    """A smallest size. By itself Qt lets a dialog shrink until its texts are cut off."""
    layout, now, least = dialog.layout(), dialog.size(), dialog.minimumSizeHint().expandedTo(dialog.minimumSize())
    layout.activate()
    width = min(now.width(), max(least.width(), now.width() * 3 // 4))
    needs = layout.totalHeightForWidth if layout.hasHeightForWidth() else lambda _: 0
    if needs(width) > now.height():
        width = now.width()
    height = max(least.height(), now.height() * 2 // 3, needs(width))
    dialog.setMinimumSize(width, min(height, now.height()))


def fit_screen(window: QWidget) -> None:
    """Windows open at a comfortable size, but not larger than the screen: small or scaled screens have less room."""
    # Called on the class, because some windows have a move or a width of their own.
    room, now, title = QWidget.screen(window).availableGeometry(), QWidget.size(window), 32
    if window.isMaximized() or window.isFullScreen() or (now.width() <= room.width() and now.height() + title <= room.height()):
        return
    now = now.boundedTo(QSize(room.width(), room.height() - title))
    QWidget.resize(window, now)
    QWidget.move(window, max(room.left(), min(QWidget.pos(window).x(), room.right() + 1 - now.width())), room.top() + title)


class DialogTidier(QObject):
    """Gives every window of the program the standard margins when it first opens."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Show and isinstance(obj, (QDialog, QMainWindow)) and obj.property("tidy") is None:
            # Qt's own message boxes and file dialogs know their margins.
            if type(obj) is QDialog or not type(obj).__module__.startswith("PySide6"):
                obj.setProperty("tidy", True)
                tidy(obj)
                fit_screen(obj)
                if isinstance(obj, QDialog) and obj.layout() is not None:
                    keep_readable(obj)
        return False


class WheelGuard(QObject):
    """App-wide filter: value widgets only react to the wheel when focused.

    Unfocused, the wheel event is passed to the parent so the surrounding
    scroll area keeps scrolling instead of the combo/spin/slider changing.
    Also gives those widgets StrongFocus so the wheel cannot focus them.
    """

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.Polish and isinstance(obj, _WHEEL_SENSITIVE):
            obj.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        elif et == QEvent.Type.Wheel and isinstance(obj, _WHEEL_SENSITIVE) and not obj.hasFocus():
            # Hand the event to the nearest enclosing scroll area (QScrollArea,
            # list/table views, text edits...) so the panel scrolls instead.
            p = obj.parentWidget()
            while p is not None and not isinstance(p, QAbstractScrollArea):
                p = p.parentWidget()
            if p is not None:
                QApplication.sendEvent(p.viewport(), event)
            return True
        elif et == QEvent.Type.ShortcutOverride and (isinstance(obj, QAbstractSpinBox) or isinstance(obj.parent(), QAbstractSpinBox)) and (
                event.matches(QKeySequence.StandardKey.Undo) or event.matches(QKeySequence.StandardKey.Redo)):
            # A number box would keep the keys to undo its own typing. The window's Undo is what is meant.
            event.ignore()
            return True
        return False


# --------------------------------------------------------------------------- #
# Setup
# --------------------------------------------------------------------------- #
def setup_app(app: QApplication, *, accent: str = ACCENT, org: str = "MyTools",
              name: str | None = None, font_pt: float = 10) -> None:
    """Theme the app, install the wheel guard, set QSettings identity."""
    app.setOrganizationName(org)
    if name:
        app.setApplicationName(name)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_dark_palette(accent))
    font = QFont("Segoe UI Variable Text" if sys.platform == "win32" else app.font().family())
    if not QFont(font).exactMatch() and sys.platform == "win32":
        font = QFont("Segoe UI")
    font.setPointSizeF(font_pt)
    app.setFont(font)
    app.setStyleSheet(build_qss(accent))
    global _wheel_guard, _dialog_tidier
    _dialog_tidier = DialogTidier(app)
    app.installEventFilter(_dialog_tidier)
    _wheel_guard = WheelGuard(app)  # module-level reference keeps it alive
    app.installEventFilter(_wheel_guard)


def set_margins(layout: QLayout, margin: int = L, spacing: int = M) -> QLayout:
    """Apply scale values to a layout in one call. Returns the layout."""
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return layout


def mark(widget: QWidget, **props: Any) -> QWidget:
    """Set dynamic properties used by the QSS (primary, danger, role, panel)
    and re-polish so the style updates. e.g. mark(btn, primary=True)."""
    for k, v in props.items():
        widget.setProperty(k, v)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    return widget


def tidy_table(view, *, stretch_col: int | None = 0, row_height: int = 30) -> None:
    """Sensible defaults for record tables (QTableView/QTableWidget) that QSS can't set:
    no grid, left-aligned headers, row selection, alternating rows, compact rows,
    one stretching column (others sized to content), hidden row numbers."""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView
    view.setShowGrid(False)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(row_height)
    view.setWordWrap(False)
    h = view.horizontalHeader()
    h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    h.setHighlightSections(False)
    h.setStretchLastSection(stretch_col is None)
    model = view.model()
    if stretch_col is not None and model is not None:
        for col in range(model.columnCount()):
            mode = (QHeaderView.ResizeMode.Stretch if col == stretch_col
                    else QHeaderView.ResizeMode.ResizeToContents)
            h.setSectionResizeMode(col, mode)


def narrow(combo: QComboBox, letters: int = 8) -> QComboBox:
    """Let a panel be narrower than the longest entry of a list."""
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(letters)
    return combo


def tidy(window: QWidget, margin: int = XL, spacing: int = M) -> QWidget:
    """Give a dialog's layouts the standard margins, whatever Qt's defaults are."""
    outer = window.centralWidget() if isinstance(window, QMainWindow) else window
    # Qt lets Enter press whichever button has the focus or comes first, and paints it as the main one.
    for button in window.findChildren(QPushButton):
        button.setAutoDefault(button.isDefault())
    # Rows that were measured before the theme applied would stay too low.
    for tree in window.findChildren(QTreeWidget):
        tree.scheduleDelayedItemsLayout()
    for widget in [outer, *outer.findChildren(QWidget)]:
        layout = widget.layout()
        if layout is None or type(layout).__module__ != QLayout.__module__ or widget.property("tidy") is False:
            continue
        if widget is outer:
            edge = margin
        elif isinstance(widget, (QTabWidget, QStackedWidget, QSplitter, QDialogButtonBox, QMainWindow, QToolBar, QStatusBar)):
            continue
        elif QWidget.window(widget) is not window:
            continue
        else:
            edge = L if _is_page(widget) else 0
        _space(layout, spacing)
        layout.setContentsMargins(edge, edge, edge, edge)
        # A button below everything else belongs in the corner, not across the window.
        if (widget is outer or edge == L) and isinstance(layout, QVBoxLayout) and layout.count():
            last = layout.itemAt(layout.count() - 1)
            row = last.layout()
            if isinstance(last.widget(), QPushButton):
                layout.setAlignment(last.widget(), Qt.AlignmentFlag.AlignRight)
            elif isinstance(row, QHBoxLayout) and all(isinstance(row.itemAt(i).widget(), QPushButton) for i in range(row.count())):
                row.insertStretch(0, 1)
    return window


def _is_page(widget: QWidget) -> bool:
    """A tab page, or what scrolls inside one."""
    parent = widget.parentWidget()
    if isinstance(parent, QStackedWidget):
        return isinstance(parent.parentWidget(), QTabWidget) and not isinstance(widget, QScrollArea)
    area = parent.parentWidget() if parent is not None else None
    return isinstance(area, QScrollArea) and isinstance(area.parentWidget(), QStackedWidget)


def _space(layout: QLayout, spacing: int) -> None:
    layout.setSpacing(spacing)
    if isinstance(layout, QFormLayout):
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.setHorizontalSpacing(L)
    for i in range(layout.count()):
        inner = layout.itemAt(i).layout()
        if inner is not None:
            inner.setContentsMargins(0, 0, 0, 0)
            _space(inner, spacing)


# --------------------------------------------------------------------------- #
# Persisted state
# --------------------------------------------------------------------------- #
class WindowState:
    """Remember geometry, window state, splitters and arbitrary values.

        self.state = WindowState("main")
        self.state.restore(self, splitters=[self.split])   # in __init__, after building UI
        self.state.save(self, splitters=[self.split])      # in closeEvent
        self.state.value("last_dir", str(Path.home()))     # read with default
        self.state.set_value("last_dir", folder)
    """

    def __init__(self, key: str = "main"):
        from .session import settings
        self.s = settings()
        self.key = key

    def restore(self, window: QWidget, splitters: Sequence[QSplitter] = ()) -> bool:
        geo = self.s.value(f"{self.key}/geometry")
        ok = isinstance(geo, QByteArray) and window.restoreGeometry(geo)
        st = self.s.value(f"{self.key}/state")
        if isinstance(st, QByteArray) and isinstance(window, QMainWindow):
            window.restoreState(st)
        for i, sp in enumerate(splitters):
            v = self.s.value(f"{self.key}/splitter{i}")
            if isinstance(v, QByteArray):
                sp.restoreState(v)
        return bool(ok)

    def save(self, window: QWidget, splitters: Sequence[QSplitter] = ()) -> None:
        self.s.setValue(f"{self.key}/geometry", window.saveGeometry())
        if isinstance(window, QMainWindow):
            self.s.setValue(f"{self.key}/state", window.saveState())
        for i, sp in enumerate(splitters):
            self.s.setValue(f"{self.key}/splitter{i}", sp.saveState())

    def value(self, name: str, default: Any = None, type_: type | None = None) -> Any:
        if type_ is not None:
            return self.s.value(f"{self.key}/v/{name}", default, type=type_)
        return self.s.value(f"{self.key}/v/{name}", default)

    def set_value(self, name: str, value: Any) -> None:
        self.s.setValue(f"{self.key}/v/{name}", value)
