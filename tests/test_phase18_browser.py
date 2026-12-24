from src.database.connection import SessionLocal
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.subject_service import SubjectService
from src.gui.features.browser import rows

def test_browser_project_scope():
    svc=ProjectCatalogue(SessionLocal)
    a=svc.create("Browser A");b=svc.create("Browser B")
    SubjectService(SessionLocal).create(a.id,"Alpha")
    SubjectService(SessionLocal).create(b.id,"Beta")
    data=rows(SessionLocal,a.id,None)
    assert [n for _,n in data["Subjects"]]==["Alpha"]
    assert "Tracks" not in data
