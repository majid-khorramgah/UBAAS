"""Local appearance profiles; profile files never contain observations or secrets."""
import json
from pathlib import Path
from base64 import b64encode,b64decode
from PySide6.QtCore import QByteArray,Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QListWidget,QListWidgetItem,QDialogButtonBox,QInputDialog,QFileDialog,QLabel,QMessageBox
from PySide6.QtGui import QAction

class WorkspaceProfiles:
    def __init__(self,window):
        self.w=window
    def profile(self):
        return {"schema":1,"layout":b64encode(bytes(self.w.saveState(18))).decode(),
            "toolbar":[a.objectName() for a in self.w.toolbar.actions() if a in self.w.command_actions],
            "theme":str(self.w.settings.value("theme","system")),
            "font_size":int(self.w.settings.value("font_size",10)),"overlays":self.w.overlays.profile() if hasattr(self.w,"overlays") else None}
    def apply_toolbar(self,names):
        actions={a.objectName():a for a in self.w.command_actions}
        if not isinstance(names,list) or len(names)!=len(set(names)) or any(n not in actions for n in names):raise ValueError("Invalid command list")
        for a in tuple(self.w.toolbar.actions()):
            if a in self.w.command_actions:self.w.toolbar.removeAction(a)
        for name in names:self.w.toolbar.addAction(actions[name])
        self.w.settings.setValue("workspace_toolbar",json.dumps(names))
    def apply(self,data):
        if not isinstance(data,dict) or data.get("schema")!=1 or data.get("theme") not in ("light","dark","system") or type(data.get("font_size")) is not int or not 8<=data["font_size"]<=24:
            raise ValueError("Invalid workspace profile")
        layout=b64decode(data["layout"],validate=True)
        if len(layout)>1_000_000:raise ValueError("Layout too large")
        from src.annotation.overlay_preferences import validate_overlay
        if data.get("overlays") is not None:validate_overlay(data["overlays"])
        previous=self.profile()
        try:
            self.apply_toolbar(data["toolbar"])
            if not self.w.restoreState(QByteArray(layout),18):raise ValueError("Incompatible dock state")
            self.w.settings.setValue("font_size",data["font_size"]);self.w.set_theme(data["theme"])
            if data.get("overlays") is not None and hasattr(self.w,"overlays"):self.w.overlays.apply_profile(data["overlays"])
        except Exception:
            self.apply_toolbar(previous["toolbar"]);self.w.restoreState(QByteArray(b64decode(previous["layout"])),18)
            self.w.settings.setValue("font_size",previous["font_size"]);self.w.set_theme(previous["theme"])
            if previous.get("overlays") is not None:self.w.overlays.apply_profile(previous["overlays"])
            raise
    def customize(self):
        d=QDialog(self.w);d.setWindowTitle("Workspace toolbar");d.resize(510,600);layout=QVBoxLayout(d)
        layout.addWidget(QLabel("Check commands to include; drag rows to reorder. Mode controls stay visible."))
        view=QListWidget();view.setDragDropMode(QListWidget.InternalMove);layout.addWidget(view)
        selected=self.profile()["toolbar"];commands={a.objectName():a for a in self.w.command_actions}
        for key in selected+[k for k in commands if k not in selected]:
            i=QListWidgetItem(commands[key].text());i.setData(Qt.UserRole,key);i.setFlags(i.flags()|Qt.ItemIsUserCheckable);i.setCheckState(Qt.Checked if key in selected else Qt.Unchecked);view.addItem(i)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if d.exec():self.apply_toolbar([view.item(i).data(Qt.UserRole) for i in range(view.count()) if view.item(i).checkState()==Qt.Checked])
    def export(self):
        path,_=QFileDialog.getSaveFileName(self.w,"Save workspace profile","ubaas-workspace.json","JSON (*.json)")
        if path:Path(path).write_text(json.dumps(self.profile(),indent=2),encoding="utf-8")
    def load(self):
        path,_=QFileDialog.getOpenFileName(self.w,"Open workspace profile","","JSON (*.json)")
        if path:
            if Path(path).stat().st_size>2_000_000:raise ValueError("Profile too large")
            self.apply(json.loads(Path(path).read_text(encoding="utf-8")))
    def restore_toolbar(self):
        try:
            names=json.loads(str(self.w.settings.value("workspace_toolbar","null")))
            if names is not None:self.apply_toolbar(names)
        except (ValueError,TypeError):self.w.statusBar().showMessage("Invalid stored toolbar; retained defaults")

def install(window):
    window.profiles=WorkspaceProfiles(window)
    for title,fn in (("Customize workspace toolbar",window.profiles.customize),("Save workspace profile",window.profiles.export),("Load workspace profile",window.profiles.load)):
        window.add_action(window.view_menu,title,fn)
