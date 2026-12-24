"""Revision-aware project catalogue; archive is non-destructive."""
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy import select
from src.database.models import Project

@dataclass(frozen=True)
class ProjectRecord:
    id: int
    name: str
    description: str | None
    city: str | None
    country: str | None
    revision: int
    archived: bool

def snapshot(p):
    return ProjectRecord(p.id,p.name,p.description,p.city,p.country,p.catalogue_revision,p.archived_at is not None)

def clean(value, maximum, required=False):
    if value is None and not required: return None
    if not isinstance(value,str) or len(value.strip())>maximum or "\x00" in value or (required and not value.strip()):
        raise ValueError("Invalid catalogue field")
    return value.strip() or None

class ProjectCatalogue:
    def __init__(self,factory): self.factory=factory

    def list(self,*,include_archived=False):
        with self.factory() as s:
            q=select(Project).order_by(Project.name,Project.id)
            if not include_archived: q=q.where(Project.archived_at.is_(None))
            return tuple(map(snapshot,s.scalars(q)))

    def create(self,name,description=None,city=None,country=None):
        with self.factory.begin() as s:
            row=Project(name=clean(name,200,True),description=clean(description,10000),city=clean(city,100),country=clean(country,100))
            s.add(row); s.flush(); return snapshot(row)

    def update(self, record, *, name=None, description=None, city=None, country=None, archive=None):
        if not isinstance(record,ProjectRecord): raise ValueError("Project record required")
        with self.factory.begin() as s:
            row=s.scalar(select(Project).where(Project.id==record.id).with_for_update())
            if row is None or row.catalogue_revision!=record.revision: raise ValueError("Project revision changed; reload")
            if archive is None:
                if row.archived_at is not None: raise ValueError("Restore archived project before editing")
                row.name=clean(name,200,True); row.description=clean(description,10000)
                row.city=clean(city,100); row.country=clean(country,100)
            elif type(archive) is bool:
                if (row.archived_at is not None)==archive: raise ValueError("Project already has requested archive state")
                row.archived_at=datetime.now(timezone.utc) if archive else None
            else: raise ValueError("Invalid archive action")
            row.catalogue_revision+=1; s.flush(); return snapshot(row)
