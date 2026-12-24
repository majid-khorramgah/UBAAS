"""Original, accessible Qt palette and restrained desktop workspace styling."""
from PySide6.QtGui import QColor, QPalette, QFont
from PySide6.QtWidgets import QApplication

THEMES = {
    "light": dict(window="#f4f6f9", base="#ffffff", alternate="#edf1f5",
                  text="#182332", muted="#5b6776", border="#cad3df", accent="#1768b5", accent_text="#ffffff"),
    "dark": dict(window="#20252d", base="#151a20", alternate="#2a313b",
                 text="#e5edf6", muted="#a6b3c2", border="#3d4856", accent="#72baf5", accent_text="#102131"),
}
MODES = ("system", "light", "dark")


def apply_theme(app: QApplication, mode: str):
    if mode not in MODES:
        raise ValueError("Unsupported theme")
    if mode == "system":
        app.setStyleSheet("")
        app.setPalette(app.style().standardPalette())
        return
    t = THEMES[mode]
    palette = QPalette()
    for role, name in (
        (QPalette.Window, "window"), (QPalette.Base, "base"),
        (QPalette.AlternateBase, "alternate"), (QPalette.WindowText, "text"),
        (QPalette.Text, "text"), (QPalette.Button, "alternate"),
        (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
        (QPalette.HighlightedText, "accent_text"), (QPalette.PlaceholderText, "muted"),
        (QPalette.ToolTipBase, "base"), (QPalette.ToolTipText, "text"),
        (QPalette.Link, "accent"),
    ):
        palette.setColor(role,QColor(t[name]))
    for role in (QPalette.Text,QPalette.ButtonText,QPalette.WindowText):
        palette.setColor(QPalette.Disabled,role,QColor(t["muted"]))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QDockWidget::title {{ padding: 6px; background: {t['alternate']}; }}
        QToolBar {{ spacing: 5px; padding: 5px; border-bottom: 1px solid {t['border']}; }}
        QPushButton, QToolButton {{ padding: 6px 10px; border: 1px solid {t['border']}; border-radius: 4px; }}
        QPushButton:hover, QToolButton:hover {{ border-color: {t['accent']}; }}
        QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus {{ border: 2px solid {t['accent']}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {t['muted']}; }}
        QHeaderView::section {{ padding: 5px; background: {t['alternate']}; border: 0; border-right: 1px solid {t['border']}; }}
        QStatusBar {{ border-top: 1px solid {t['border']}; }}
    """)


def configure_application(app, mode="system", point_size=10):
    if type(point_size) is not int or not 8 <= point_size <= 22:
        raise ValueError("Font size must be 8–22 points")
    font = QFont(app.font())
    font.setPointSize(point_size)
    app.setFont(font)
    apply_theme(app, mode)
