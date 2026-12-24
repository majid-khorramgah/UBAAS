"""Explicit scoped catalogue transactions for the desktop."""
from dataclasses import dataclass
from pathlib import Path
from sqlalchemy import select
from src.database.models import Project, Video

@dataclass(frozen=True)
class ProjectRow:
    id: int
    name: str
    description: str | None
    city: str | None
    country: str | None
    is_archived: bool

@dataclass(frozen=True)
class VideoRow:
    id: int
    project_id: int
    filename: str
    file_path: str
    duration: float | None
    is_archived: bool

def _project(row):
    return ProjectRow(row.id,row.name,row.description,row.city,row.country,row.is_archived)

def _video(row):
    return VideoRow(row.id,row.project_id,row.filename,row.file_path,row.duration,row.is_archived)

def validated_text(value, limit, required=False):
    if not isinstance(value, str) or len(value.strip()) > limit or "\x00" in value or (required and not value.strip()):
        raise ValueError("Invalid text value")
    return value.strip() or None

class WorkspaceCatalog:
    def __init__(self, factory):
        self.factory = factory

    def projects(self, archived=False):
        with self.factory() as s:
            q = select(Project).order_by(Project.name, Project.id)
            if not archived: q = q.where(Project.is_archived.is_(False))
            return tuple(_project(r) for r in s.scalars(q))

    def project(self, name, description="", city="", country="", *, previous=None):
        values = dict(name=validated_text(name,200,True), description=validated_text(description,10000),
                      city=validated_text(city,100),country=validated_text(country,100))
        with self.factory.begin() as s:
            if previous is None:
                row=Project(**values); s.add(row)
            else:
                row=s.get(Project,previous.id,with_for_update=True)
                if row is None or _project(row)!=previous or row.is_archived:
                    raise ValueError("Project changed or archived; refresh")
                for k,v in values.items(): setattr(row,k,v)
            s.flush(); return _project(row)

    def archive_project(self, previous, archived):
        with self.factory.begin() as s:
            row=s.get(Project,previous.id,with_for_update=True)
            if row is None or _project(row)!=previous: raise ValueError("Project changed; refresh")
            row.is_archived=bool(archived)

    def videos(self, project_id, archived=False):
        with self.factory() as s:
            q=select(Video).where(Video.project_id==project_id).order_by(Video.filename,Video.id)
            if not archived: q=q.where(Video.is_archived.is_(False))
            return tuple(_video(r) for r in s.scalars(q))

    def audit(self):
        """Read-only candidates, not proof of test provenance."""
        rows=[]
        for p in self.projects(True):
            videos=self.videos(p.id,True)
            flags=[]
            if p.name in ("Video Import Test","Invalid Format Test"): flags.append("Known test-like name")
            for v in videos:
                try:
                    path=Path(v.file_path)
                    if not path.is_file(): flags.append(f"Missing file: {v.filename}")
                    elif path.stat().st_size<=100: flags.append(f"Unusually small file: {v.filename}")
                except OSError: flags.append(f"Unavailable file: {v.filename}")
            if flags: rows.append((p,tuple(flags)))
        return tuple(rows)

    def import_video(self, project_id, source):
        from src.video.import_service import VideoImportService
        with self.factory.begin() as s:
            project=s.get(Project,project_id,with_for_update=True)
            if project is None or project.is_archived: raise ValueError("Select an active project")
            row=VideoImportService(s).import_video(project_id,source)
            return _video(row)

    def rename_video(self, previous, name):
        with self.factory.begin() as s:
            row=s.get(Video,previous.id,with_for_update=True)
            project=s.get(Project,previous.project_id,with_for_update=True)
            if row is None or _video(row)!=previous or row.is_archived or project is None or project.is_archived:
                raise ValueError("Video changed or archived; refresh")
            row.filename=validated_text(name,255,True)

    def archive_video(self, previous, archived):
        with self.factory.begin() as s:
            row=s.get(Video,previous.id,with_for_update=True)
            project=s.get(Project,previous.project_id,with_for_update=True)
            if row is None or _video(row)!=previous or project is None or project.is_archived:
                raise ValueError("Video changed or project archived; refresh")
            row.is_archived=bool(archived)

    def scope(self, project_id, video_id):
        with self.factory() as s:
            p=s.get(Project,project_id);v=s.get(Video,video_id)
            if p is None or p.is_archived or v is None or v.project_id!=project_id or v.is_archived:
                raise ValueError("Select an active video belonging to the active project")
            return _video(v)
