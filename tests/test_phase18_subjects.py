from PySide6.QtCore import QSettings
from src.database.connection import SessionLocal
from src.database.models import Video
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.subject_service import SubjectService
from src.gui.desktop import MainWindow
from src.gui.workspace import VideoScope

def test_select_subject_from_existing_catalogue(qtbot,tmp_path):
    p=ProjectCatalogue(SessionLocal).create("Subject panel")
    r=SubjectService(SessionLocal).create(p.id,"Researcher_subject")
    with SessionLocal.begin() as s:
        v=Video(project_id=p.id,filename="sample.mp4",file_path="unused",duration=2,width=100,height=100,fps=10)
        s.add(v);s.flush();vid=v.id
    w=MainWindow(session_factory=SessionLocal,settings=QSettings(str(tmp_path/"prefs"),QSettings.IniFormat))
    qtbot.addWidget(w);c=w.workspace;c.select_project(p.id)
    c.complete_video(c.request_video(vid),VideoScope(p.id,vid,100,100,10,20));c.complete_frame(c.request_frame(0),0)
    from src.services.subject_video_service import SubjectVideoService
    SubjectVideoService(SessionLocal).link(p.id,vid,r.subject_id,actor="tester",reason="Observed identity",confirmed=True)
    w.subjects.reload();w.subjects.items.setCurrentRow(0);w.subjects.select()
    assert c.state.selection.subject_id==r.subject_id
    w.subjects.clear_selection()
    assert c.state.selection is None
