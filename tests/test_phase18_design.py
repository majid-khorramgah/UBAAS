import pytest
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtGui import QPalette, QColor
from src.gui.design_system import apply_theme, configure_application, THEMES

@pytest.mark.parametrize("mode", ["light","dark"])
def test_palette(qapp, mode):
    apply_theme(qapp, mode)
    button = QPushButton("Test")
    assert button.palette().color(QPalette.Window) == QColor(THEMES[mode]["window"])
    assert button.palette().color(QPalette.WindowText) != button.palette().color(QPalette.Window)

def test_system_reset(qapp):
    apply_theme(qapp,"dark")
    assert qapp.styleSheet()
    apply_theme(qapp,"system")
    assert not qapp.styleSheet()

def test_font_preferences(qapp):
    configure_application(qapp,"light",14)
    assert qapp.font().pointSize()==14
    configure_application(qapp,"system",10)

def test_invalid(qapp):
    with pytest.raises(ValueError): apply_theme(qapp,"bad")
    with pytest.raises(ValueError): configure_application(qapp,"light",1)
