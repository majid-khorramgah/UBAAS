"""Audited desktop saves and all-or-nothing imports against preview versions."""
from sqlalchemy import select
from src.annotation import EthogramDefinition
from src.annotation.ethogram_templates import preview_import
from dataclasses import fields
from src.database.models import BehaviourCategory,EthogramDefinitionRevision,Project
from src.services.ethogram_service import EthogramService,category_snapshot
from src.services.track_edit_service import _approval

class EthogramExchangeService:
    def __init__(self,session):
        self.s=session;self.service=EthogramService(session)
    def _active(self,pid):
        if self.s.scalar(select(Project.id).where(Project.id==pid,Project.archived_at.is_(None)).with_for_update()) is None:
            raise ValueError("Project unavailable")
    def save(self,pid,spec,category_id,version,actor,reason):
        actor,reason=_approval(True,actor,reason)
        self._active(pid)
        old=self.s.scalar(select(BehaviourCategory).where(BehaviourCategory.project_id==pid,BehaviourCategory.id==category_id).with_for_update()) if category_id is not None else None
        before=category_snapshot(old) if old is not None else None
        row=(self.service.edit(pid,category_id,spec,expected_version=version) if category_id is not None else self.service.create(pid,spec))
        after=category_snapshot(row)
        if before!=after:self.s.add(EthogramDefinitionRevision(category_id=row.id,definition_version=row.definition_version,
            before=before,after=after,reviewer_id=actor,reason=reason))
        self.s.flush()
        return row
    def versions(self,pid):
        return {r.code:(r.id,r.definition_version) for r in self.service.list(pid)}
    def import_selected(self,pid,items,preview_versions,*,policy,actor,reason):
        if policy not in ("skip","update","reject"):raise ValueError("Choose conflict policy")
        if not items or not all(isinstance(x,EthogramDefinition) for x in items):raise ValueError("Select valid definitions")
        if len({x.code for x in items})!=len(items):raise ValueError("Duplicate selected code")
        with self.s.begin_nested():
            self._active(pid);now=self.versions(pid)
            if now!=preview_versions:raise ValueError("Catalogue changed since preview; reload")
            count=0
            current=tuple(EthogramDefinition(**{f.name:getattr(r,f.name) for f in fields(EthogramDefinition)}) for r in self.service.list(pid))
            ordered,skipped=preview_import(current,items,policy)
            for x in ordered:
                existing=now.get(x.code)
                try:self.save(pid,x,*(existing or (None,None)),actor,reason)
                except ValueError as exc:raise ValueError(f"{x.code}: {exc}; all selected writes rolled back") from exc
                count+=1
            return count,skipped
    def history(self,pid,cid):
        return tuple(self.s.scalars(select(EthogramDefinitionRevision).join(BehaviourCategory).where(
            BehaviourCategory.project_id==pid,BehaviourCategory.id==cid).order_by(EthogramDefinitionRevision.definition_version)))

    def deletion_preview(self,pid,cid):
        from sqlalchemy import inspect,Table,MetaData,func,and_
        row=self.s.scalar(select(BehaviourCategory).where(BehaviourCategory.project_id==pid,BehaviourCategory.id==cid))
        if row is None:raise ValueError("Definition unavailable")
        inspector=inspect(self.s.connection());metadata=MetaData();dependencies=[]
        for name in inspector.get_table_names(schema="public"):
            for fk in inspector.get_foreign_keys(name,schema="public"):
                if fk["referred_table"]!="behaviour_categories" or fk["referred_schema"] not in (None,"public"):continue
                if name=="ethogram_definition_revisions":continue  # copied to the durable deletion receipt
                table=Table(name,metadata,schema="public",autoload_with=self.s.connection())
                clauses=[table.c[col]==getattr(row,target) for col,target in zip(fk["constrained_columns"],fk["referred_columns"])]
                n=self.s.scalar(select(func.count()).select_from(table).where(and_(*clauses)))
                dependencies.append((name,n))
        # Historical event snapshots may point to a formerly used category even after a correction.
        from src.database.models import BehaviourEventRevision
        from sqlalchemy import or_
        historical=self.s.scalar(select(func.count()).select_from(BehaviourEventRevision).where(or_(
            BehaviourEventRevision.before_state["behaviour_category_id"].as_integer()==cid,
            BehaviourEventRevision.after_state["behaviour_category_id"].as_integer()==cid)))
        dependencies.append(("historical event revisions",historical))
        from src.database.models import DesktopDurationDraft
        drafts=self.s.scalar(select(func.count()).select_from(DesktopDurationDraft).where(
            DesktopDurationDraft.project_id==pid,DesktopDurationDraft.payload["category"]["category_id"].as_integer()==cid))
        dependencies.append(("unsaved duration drafts",drafts))
        return (cid,row.definition_version,row.code,row.is_active,tuple(sorted(dependencies)))

    def delete_unreferenced(self,pid,preview,*,actor,reason,confirmation):
        from src.database.models import CatalogueDeletion
        actor,reason=_approval(True,actor,reason)
        self._active(pid)
        cid,version,code,active,deps=preview
        row=self.s.scalar(select(BehaviourCategory).where(BehaviourCategory.project_id==pid,BehaviourCategory.id==cid).with_for_update())
        if row is None or self.deletion_preview(pid,cid)!=preview or active or any(n for _,n in deps) or confirmation!=f"DELETE {code}":
            raise ValueError("Archive unreferenced definition first; dependencies, stale preview or confirmation block deletion")
        history=[dict(version=r.definition_version,before=r.before,after=r.after,actor=r.reviewer_id,reason=r.reason,created_at=r.created_at.isoformat())
                 for r in self.history(pid,cid)]
        self.s.add(CatalogueDeletion(entity_kind="category",entity_id=cid,project_id=pid,reviewer_id=actor,reason=reason,
                    snapshot={"definition":category_snapshot(row),"history":history}))
        self.s.delete(row);self.s.flush()


    def delete_many_unreferenced(self,pid,previews,*,actor,reason,confirmation):
        """One savepoint for explicitly checked, archived, unused definitions."""
        previews=tuple(previews)
        ids=[p[0] for p in previews]
        if not 1<=len(ids)<=100 or len(set(ids))!=len(ids) or confirmation!=f"DELETE {len(ids)} DEFINITIONS":
            raise ValueError("Confirm 1–100 distinct definitions")
        with self.s.begin_nested():
            self._active(pid)
            for p in sorted(previews,key=lambda item:item[0]):
                if self.deletion_preview(pid,p[0])!=p or p[3] or any(n for _,n in p[4]):
                    raise ValueError("Definition changed, is active, or is referenced")
            for p in sorted(previews,key=lambda item:item[0]):
                self.delete_unreferenced(pid,p,actor=actor,reason=reason,confirmation=f"DELETE {p[2]}")
        return len(ids)
