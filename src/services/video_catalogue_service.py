"""Media catalogue with scoped lifecycle and content verification."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from sqlalchemy import select
from src.database.models import Video,Project
from src.services.project_catalogue_service import clean

@dataclass(frozen=True)
class VideoRecord:
    id:int
    project_id:int
    filename:str
    path:str
    duration:float|None
    fps:float|None
    width:int|None
    height:int|None
    revision:int
    archived:bool
    content_sha256:str|None
    description:str|None=None
    codec:str|None=None
    file_size:int|None=None

def snapshot(v):
    return VideoRecord(v.id,v.project_id,v.filename,v.file_path,v.duration,v.fps,v.width,v.height,v.catalogue_revision,v.archived_at is not None,v.content_sha256,v.description,v.codec,v.file_size)

def hash_file(path):
    digest=sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):digest.update(chunk)
    return digest.hexdigest()

class VideoCatalogue:
    def __init__(self,factory):self.factory=factory
    def _project(self,s,pid,lock=False):
        q=select(Project).where(Project.id==pid,Project.archived_at.is_(None))
        if lock:q=q.with_for_update()
        if s.scalar(q) is None:raise ValueError("Project unavailable or archived")
    def list(self,pid,include_archived=False):
        with self.factory() as s:
            self._project(s,pid)
            q=select(Video).where(Video.project_id==pid).order_by(Video.filename,Video.id)
            if not include_archived:q=q.where(Video.archived_at.is_(None))
            return tuple(map(snapshot,s.scalars(q)))
    def get(self,pid,vid):
        with self.factory() as s:
            self._project(s,pid)
            row=s.scalar(select(Video).where(Video.id==vid,Video.project_id==pid,Video.archived_at.is_(None)))
            if row is None:raise ValueError("Video unavailable or archived")
            return snapshot(row)
    def import_video(self,pid,path):
        from src.video.import_service import VideoImportService
        copied=None
        # The existing import compensates before flush. On pre-commit failures
        # here, remove the newly copied file. On uncertain commit, preserve it.
        with self.factory() as s:
            try:
                self._project(s,pid,True)
                row=VideoImportService(s).import_video(pid,path)
                copied=Path(row.file_path)
                row.content_sha256=hash_file(copied)
                duplicate=s.scalar(select(Video.id).where(Video.project_id==pid,Video.id!=row.id,Video.content_sha256==row.content_sha256).limit(1))
                if duplicate is not None:raise ValueError(f"Identical media already registered as video #{duplicate}; restore if archived")
                s.flush()
                result=snapshot(row)
            except Exception:
                s.rollback()
                if copied is not None:copied.unlink(missing_ok=True)
                raise
            s.commit()
            return result
    def update(self,record,*,filename=None,archive=None,relink=None,description=None):
        with self.factory.begin() as s:
            self._project(s,record.project_id,True)
            row=s.scalar(select(Video).where(Video.id==record.id,Video.project_id==record.project_id).with_for_update())
            if row is None or row.catalogue_revision!=record.revision:raise ValueError("Video changed; reload")
            if archive is not None:
                if type(archive) is not bool or (row.archived_at is not None)==archive:raise ValueError("Invalid archive action")
                row.archived_at=datetime.now(timezone.utc) if archive else None
            else:
                if row.archived_at is not None:raise ValueError("Restore first")
                if filename is not None:row.filename=clean(filename,255,True)
                if description is not None:row.description=clean(description,10000)
                if relink is not None:
                    # Only allow verified identical bytes already copied into managed storage.
                    from src.video.storage import VideoStorageManager
                    manager=VideoStorageManager()
                    path=manager.resolve_video_path(relink)
                    if not path.is_relative_to(manager.get_project_directory(record.project_id)):
                        raise ValueError("Relink must be inside this project's managed video folder")
                    expected=row.content_sha256
                    if expected is None:
                        if not Path(row.file_path).is_file():raise ValueError("No previous identity hash; cannot safely relink")
                        expected=hash_file(row.file_path)
                    if hash_file(path)!=expected:raise ValueError("Different media content")
                    row.file_path=str(path);row.content_sha256=expected
            row.catalogue_revision+=1;s.flush();return snapshot(row)
