"""Only empty archived catalogue entries can be permanently deleted.
Never cascade research data or unlink media files from the filesystem.
"""
from dataclasses import dataclass
from sqlalchemy import inspect,Table,MetaData,select,func,and_
from src.database.models import Project,Video,CatalogueDeletion
from src.services.track_edit_service import _approval

@dataclass(frozen=True)
class DeletionPreview:
    kind:str
    entity_id:int
    project_id:int
    revision:int
    archived:bool
    dependencies:tuple

    @property
    def allowed(self):return self.archived and not any(count for _,count in self.dependencies)

class CatalogueDeletionService:
    def __init__(self,factory):self.factory=factory
    def _inspect(self,s,kind,pid,eid,lock=False):
        if kind not in ("project","video"):raise ValueError("Invalid catalogue kind")
        model=Project if kind=="project" else Video
        query=select(model).where(model.id==eid)
        if kind=="project":
            if eid!=pid:raise ValueError("Wrong project")
        else:query=query.where(Video.project_id==pid)
        if lock:query=query.with_for_update()
        row=s.scalar(query)
        if row is None:raise ValueError("Catalogue record unavailable")
        # Inspect actual FK metadata including extensions, not just known ORM relations.
        connection=s.connection();inspector=inspect(connection);metadata=MetaData();dependencies=[]
        parent=model.__tablename__
        for table_name in inspector.get_table_names(schema="public"):
            for fk in inspector.get_foreign_keys(table_name,schema="public"):
                if fk["referred_table"]!=parent or fk["referred_schema"] not in (None,"public"):continue
                table=Table(table_name,metadata,schema="public",autoload_with=connection)
                clauses=[table.c[col]==getattr(row,target) for col,target in zip(fk["constrained_columns"],fk["referred_columns"])]
                count=s.scalar(select(func.count()).select_from(table).where(and_(*clauses)))
                dependencies.append((f"{table_name} ({fk['name']})",count))
        return row,DeletionPreview(kind,eid,pid,row.catalogue_revision,row.archived_at is not None,tuple(sorted(dependencies)))
    def preview(self,kind,pid,eid):
        with self.factory() as s:return self._inspect(s,kind,pid,eid)[1]
    def delete(self,preview,*,actor,reason,confirmation):
        if not isinstance(preview,DeletionPreview) or confirmation!=f"DELETE {preview.kind.upper()} {preview.entity_id}":
            raise ValueError("Typed confirmation required")
        actor,reason=_approval(True,actor,reason)
        with self.factory.begin() as s:
            row,current=self._inspect(s,preview.kind,preview.project_id,preview.entity_id,lock=True)
            if current!=preview or not current.allowed:raise ValueError("Record changed, is not archived, or still has dependencies")
            # Keep a durable metadata receipt. No media bytes or cascade are deleted.
            fields=("name","description","city","country") if preview.kind=="project" else (
                "filename","description","file_path","duration","width","height","fps","codec","file_size","content_sha256")
            metadata={k:getattr(row,k) for k in fields}
            metadata["catalogue_revision"]=preview.revision
            metadata["archived_at"]=row.archived_at.isoformat()
            s.add(CatalogueDeletion(entity_kind=preview.kind,entity_id=preview.entity_id,
                project_id=preview.project_id,reviewer_id=actor,reason=reason,snapshot=metadata))
            s.delete(row)
