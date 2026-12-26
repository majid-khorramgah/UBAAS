"""Connect the existing versioned ethogram editor to the desktop project."""
from src.gui.ethogram_editor import EthogramEditorPanel
from src.services.batch_annotation_service import EditableEthogramService
from src.services.ethogram_service import EthogramService

class EthogramBinding:
    def __init__(self,window):
        self.window=window;self.panel=EthogramEditorPanel()
        self.panel.reload_requested.connect(lambda:window.guarded(self.reload))
        self.panel.save_requested.connect(self.save)
        window.scope_changed.connect(self.clear)
        window.projects.project_selected.connect(lambda _:window.guarded(self.reload))
    def clear(self):
        if self.panel.project_id!=self.window.workspace.state.project_id:self.panel.set_rows(None,())
    def reload(self):
        p=self.window.workspace.state.project_id
        if p is None:self.panel.set_rows(None,());return
        with self.window.db()() as s:rows=EditableEthogramService(s).rows(p)
        self.panel.set_rows(p,rows)
    def save(self,change):
        try:
            if change.project_id!=self.window.workspace.state.project_id:raise ValueError("Project changed")
            self.window.scope_panel.actor()
            with self.window.db().begin() as s:
                service=EditableEthogramService(s);service.save(change);rows=service.rows(change.project_id)
            self.panel.saved(change.project_id,rows)
            self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
        except Exception as exc:self.panel.save_failed(f"Not saved: {type(exc).__name__}")
    def defaults(self):
        p=self.window.workspace.state.project_id
        if p is None:raise ValueError("Open a project")
        self.window.scope_panel.actor()
        with self.window.db().begin() as s:EthogramService(s).install_social_group(p)
        self.reload();self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()

def install(window):
    binding=EthogramBinding(window);window.ethogram=binding
    window.add_panel("Ethogram","Behaviour definitions",binding.panel)
    window.add_action(window.research_menu,"Install SOCIAL and GROUP definitions",binding.defaults)
