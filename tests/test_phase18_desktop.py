from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QLabel
from src.gui.desktop import MainWindow
from src.gui.workspace import WorkingMode

def test_window_launch(qtbot,tmp_path):
    settings=QSettings(str(tmp_path/"prefs.ini"),QSettings.IniFormat)
    window=MainWindow(settings=settings)
    qtbot.addWidget(window); window.show()
    assert window.isVisible()
    assert window.windowTitle().startswith("UBAAS")
    assert window.centralWidget() is not None

def test_dock_and_restore(qtbot,tmp_path):
    window=MainWindow(settings=QSettings(str(tmp_path/"prefs.ini"),QSettings.IniFormat))
    qtbot.addWidget(window)
    dock=window.add_panel("research_test","Test",QLabel("Test"),Qt.LeftDockWidgetArea)
    assert window.docks["research_test"] is dock
    assert window.dockWidgetArea(dock)==Qt.LeftDockWidgetArea
    window.close()
    assert window.settings.contains("layout")

def test_mode_switch(qtbot,tmp_path):
    window=MainWindow(settings=QSettings(str(tmp_path/"prefs.ini"),QSettings.IniFormat))
    qtbot.addWidget(window)
    window.mode.setCurrentIndex(1)
    assert window.workspace.state.mode is WorkingMode.SEMI_AUTOMATIC
    assert window.workspace.state.selection is None
