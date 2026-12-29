"""Unified UBAAS desktop entry point. Features register on one workspace."""
import importlib
import sys
from PySide6.QtCore import Qt, QSettings, Signal, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QDockWidget, QLabel, QWidget, QVBoxLayout,
    QToolBar, QMessageBox, QComboBox, QInputDialog,
)
from src.gui.design_system import MODES, configure_application
from src.gui.dock_workspace import dock_host, SEPARATOR_STYLE
from src.gui.dock_sizing import recommended_dock_sizes
from src.gui.workspace import WorkspaceController, WorkingMode

FEATURES = ("src.gui.features.projects", "src.gui.features.media", "src.gui.features.scope", "src.gui.features.browser", "src.gui.features.playback", "src.gui.features.overlays", "src.gui.features.inspector", "src.gui.features.subjects", "src.gui.features.tracks", "src.gui.features.keyframes", "src.gui.features.trajectories", "src.gui.features.regions", "src.gui.features.ethogram", "src.gui.features.annotations", "src.gui.features.timeline", "src.gui.features.review", "src.gui.features.recovery", "src.gui.features.continuity_review", "src.gui.features.workspace_profiles", "src.gui.features.shortcuts")


class MainWindow(QMainWindow):
    scope_changed = Signal()
    frame_changed = Signal()
    research_changed = Signal()

    def __init__(self, *, session_factory=None, settings=None):
        super().__init__()
        self.setWindowTitle("UBAAS | Research Workspace")
        self.setObjectName("ResearchWorkspace")
        self.resize(1320, 850)
        self.settings = settings if settings is not None else QSettings("UBAAS", "ResearchWorkspace")
        self.workspace = WorkspaceController()
        self.session_factory = session_factory
        self.docks = {};self.dock_contents={};self.command_actions=[]
        self.setStyleSheet(SEPARATOR_STYLE)
        self._needs_default_sizes=True
        self.setDockNestingEnabled(True)
        self.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks)
        # Top/bottom panels can span the full workspace; native Qt handles
        # the draggable separators in both orientations.
        self.setCorner(Qt.TopLeftCorner,Qt.TopDockWidgetArea)
        self.setCorner(Qt.TopRightCorner,Qt.TopDockWidgetArea)
        self.setCorner(Qt.BottomLeftCorner,Qt.BottomDockWidgetArea)
        self.setCorner(Qt.BottomRightCorner,Qt.BottomDockWidgetArea)
        self.file_menu = self.menuBar().addMenu("&File")
        self.edit_menu = self.menuBar().addMenu("&Edit")
        self.view_menu = self.menuBar().addMenu("&View")
        self.research_menu = self.menuBar().addMenu("&Research")
        self.ai_menu = self.menuBar().addMenu("&AI")
        self.analysis_menu = self.menuBar().addMenu("&Analysis")
        self.help_menu = self.menuBar().addMenu("&Help")
        self.toolbar = QToolBar("Workspace", self)
        self.toolbar.setObjectName("WorkspaceToolbar")
        self.addToolBar(self.toolbar)
        self.mode = QComboBox()
        self.mode.setAccessibleName("Working mode")
        for value, label in ((WorkingMode.MANUAL, "Researcher"), (WorkingMode.SEMI_AUTOMATIC, "Assisted"), (WorkingMode.AUTOMATIC, "Automatic")):
            self.mode.addItem(label, value)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.toolbar.addWidget(QLabel("Mode: "))
        self.toolbar.addWidget(self.mode)
        empty = QLabel("Open a registered project and video to start.")
        empty.setAlignment(Qt.AlignCenter)
        empty.setAccessibleName("Video workspace")
        self.setCentralWidget(empty)
        self.statusBar().showMessage("No active project or video")
        self._theme_menu()
        self.add_action(self.file_menu, "Exit", self.close, "Ctrl+Q")
        self.add_action(self.help_menu, "About UBAAS", self._about)
        self.add_action(self.view_menu, "Reset workspace layout", self.reset_layout)
        self.add_action(self.view_menu, "Resize dock panel…", self.resize_panel)
        for module in FEATURES:
            importlib.import_module(module).install(self)
        self.default_state = self.saveState(18)
        self._restore_layout()
        self.profiles.restore_toolbar()

    def db(self):
        if self.session_factory is None:
            from src.database.connection import SessionLocal
            self.session_factory = SessionLocal
        return self.session_factory

    def add_action(self, menu, name, handler, shortcut=None, toolbar=False):
        action = QAction(name, self)
        action.setObjectName(name)
        self.command_actions.append(action)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(lambda checked=False: self.guarded(handler))
        menu.addAction(action)
        if toolbar:
            self.toolbar.addAction(action)
        return action

    def guarded(self, fn):
        try:
            return fn()
        except Exception as err:
            self.statusBar().showMessage(f"Operation failed: {type(err).__name__}", 10000)
            # Avoid exposing connection URLs, secrets or SQL parameter dumps.
            from src.annotation.domain import BehaviourDomainError
            from src.services.exceptions import InvalidAnnotationError
            detail=str(err) if isinstance(err,(BehaviourDomainError,InvalidAnnotationError)) else f"Operation failed ({type(err).__name__}). Check configuration or current selection."
            QMessageBox.warning(self, "UBAAS", detail)
            return None

    def add_panel(self, name, title, widget, area=Qt.RightDockWidgetArea):
        if name in self.docks:
            raise ValueError(f"Duplicate dock: {name}")
        dock=QDockWidget(title,self)
        dock.setObjectName(name)
        dock.setWidget(dock_host(widget,area))
        dock.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        dock.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.addDockWidget(area,dock)
        self.view_menu.addAction(dock.toggleViewAction())
        self.docks[name]=dock
        self.dock_contents[name]=widget
        return dock

    def select_project(self, project_id):
        self.workspace.select_project(project_id)
        self.scope_changed.emit()

    def _mode_changed(self):
        self.workspace.set_mode(WorkingMode(self.mode.currentData()))
        self.research_changed.emit()
        self.statusBar().showMessage(f"{self.mode.currentText()} mode — predictions require review")

    def _theme_menu(self):
        theme = self.view_menu.addMenu("Theme")
        group=QActionGroup(self)
        group.setExclusive(True)
        current=str(self.settings.value("theme","system"))
        if current not in MODES: current="system"
        for mode in MODES:
            action=QAction(mode.title(),self,checkable=True)
            group.addAction(action); theme.addAction(action)
            action.setChecked(mode==current)
            action.triggered.connect(lambda _,m=mode:self.set_theme(m))
        self.set_theme(current)

    def set_theme(self, theme):
        configure_application(QApplication.instance(),theme,int(self.settings.value("font_size",10)))
        self.settings.setValue("theme",theme)

    def _about(self):
        from src.desktop_release.version import VERSION, DEVELOPMENT_PHASE
        QMessageBox.information(self,"UBAAS",f"Urban Behaviour Analysis and Annotation System\nVersion {VERSION} — Development Preview\n{DEVELOPMENT_PHASE}\nAI proposes; the researcher reviews and approves.")

    def _restore_layout(self):
        if self.settings.contains("geometry"):
            try:self.restoreGeometry(self.settings.value("geometry"))
            except (TypeError,ValueError):pass
        if self.settings.contains("layout"):
            try:self._needs_default_sizes=not self.restoreState(self.settings.value("layout"),18)
            except (TypeError,ValueError):self._needs_default_sizes=True
        if self._needs_default_sizes:
            self.restoreState(self.default_state,18)

    def showEvent(self,event):
        super().showEvent(event)
        if self._needs_default_sizes:
            self._needs_default_sizes=False
            QTimer.singleShot(0,self._default_dock_sizes)

    def _default_dock_sizes(self):
        """One-time initial/reset sizing; never fight user or restored sizes."""
        if not self.isVisible():
            self._needs_default_sizes=True
            return
        sides=[self.docks[n] for n in ("Projects","Scope") if n in self.docks]
        width,height=recommended_dock_sizes(self.width(),self.height())
        if sides:
            self.resizeDocks(sides,[width]*len(sides),Qt.Horizontal)
        bottom=self.docks.get("Timeline")
        if bottom is not None:
            self.resizeDocks([bottom],[height],Qt.Vertical)

    def reset_layout(self):
        self.restoreState(self.default_state,18)
        if self.isVisible():
            self._needs_default_sizes=False
            self._default_dock_sizes()
        else:self._needs_default_sizes=True

    def resize_panel(self):
        """Keyboard/menu alternative to dragging the native dock separator."""
        choices=[d for d in self.docks.values() if not d.isHidden() and not d.isFloating()]
        if not choices:raise ValueError("Show and dock a panel first")
        titles=[d.windowTitle() for d in choices]
        title,ok=QInputDialog.getItem(self,"Resize docked panel","Panel",titles,0,False)
        if not ok:return
        dock=choices[titles.index(title)]
        area=self.dockWidgetArea(dock)
        axes=["Width","Height"]
        axis,ok=QInputDialog.getItem(self,"Resize docked panel","Dimension",axes,
            int(area in (Qt.TopDockWidgetArea,Qt.BottomDockWidgetArea)),False)
        if not ok:return
        horizontal=axis==axes[0]
        size,ok=QInputDialog.getInt(self,"Resize docked panel","Requested size (logical pixels)",
            max(1,dock.width() if horizontal else dock.height()),74 if not horizontal else 126,
            max(126,self.width() if horizontal else self.height()),1)
        if ok:
            self.resizeDocks([dock],[size],Qt.Horizontal if horizontal else Qt.Vertical)
            self.statusBar().showMessage("Dock size adjusted within available workspace",3000)

    def closeEvent(self,event):
        if hasattr(self,"timeline") and self.timeline.panel.has_unsaved():
            if QMessageBox.question(self,"Unsaved timeline changes","Close and discard session-local interval drafts? Apply them before closing to retain the changes.")!=QMessageBox.Yes:
                event.ignore();return
        if hasattr(self,"annotations") and self.annotations.drafts:
            if QMessageBox.question(self,"Unsaved duration drafts","Close workspace? Open duration drafts remain stored separately and can be recovered.") != QMessageBox.Yes:
                event.ignore();return
        if hasattr(self,"viewer"): self.viewer.close_media()
        self.settings.setValue("geometry",self.saveGeometry())
        self.settings.setValue("layout",self.saveState(18))
        self.settings.sync()
        super().closeEvent(event)


def main():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("UBAAS")
    window=MainWindow()
    window.show()
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
