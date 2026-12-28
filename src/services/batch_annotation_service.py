"""Atomic new-event batch and editable ethogram/shortcut catalogue."""
from sqlalchemy import select
from src.annotation import (BatchDraft,ShortcutMap,ShortcutBinding,EthogramRow,EthogramChange)
from src.annotation.domain import _id
from src.database.models import BehaviourCategory,Project
from src.database.repositories import TrackRepository,SubjectRepository
from src.services.manual_event_service import ManualEventService,_choice,StaleEventCategory
from src.services.ethogram_service import EthogramService
from src.services.exceptions import InvalidAnnotationError,EntityNotFoundError


class BatchAnnotationError(InvalidAnnotationError):
    def __init__(self,index,detail):
        self.index=index
        super().__init__(f"Draft {index+1}: {detail}; batch rolled back")


class BatchAnnotationService:
    def __init__(self,session):
        self.session=session
        self.manual=ManualEventService(session)

    def save(self,batch):
        """One outer savepoint, all-or-none. Caller must commit before reporting success."""
        if not isinstance(batch,BatchDraft) or not batch.items:
            raise InvalidAnnotationError("Nonempty batch required")
        p,v=batch.project_id,batch.video_id
        with self.session.begin_nested():
            self.manual.revisions._serialize(v)
            # Across all drafts, lock in a stable order before any event write.
            for tid in sorted({r.selection.track_id for r in batch.items if r.selection.track_id is not None}):
                TrackRepository(self.session).lock_track(tid,video_id=v)
            for sid in sorted({s.subject_id for r in batch.items for s in r.selection.subjects}):
                SubjectRepository(self.session).lock_subject(sid,project_id=p)
            categories={}
            for cid in sorted({r.category.category_id for r in batch.items}):
                categories[cid]=self.session.scalar(select(BehaviourCategory).where(
                    BehaviourCategory.id==cid,BehaviourCategory.project_id==p
                ).with_for_update().execution_options(populate_existing=True))
            result=[]
            for i,r in enumerate(batch.items):
                try:
                    row=categories[r.category.category_id]
                    if row is None or not row.is_active or _choice(row)!=r.category:
                        raise StaleEventCategory("Category changed or unavailable")
                    result.append(self.manual.save(r))
                except Exception as exc:
                    # Report row index and keep original exception as cause.
                    raise BatchAnnotationError(i,str(exc)) from exc
            return tuple(result)


def _row(row):
    return EthogramRow(row.project_id,_choice(row),row.dimension,row.exclusive_group,
                       row.color,row.shortcut,row.is_active,row.parent_code,row.event_kind,tuple(row.alternate_shortcuts or []),row.custom_fields)


class EditableEthogramService:
    """Detached catalogue and version-checked create/edit/archive operations."""
    def __init__(self,session):
        self.session=session;self.ethogram=EthogramService(session)

    def rows(self,project_id):
        _id(project_id,"Project")
        if self.session.scalar(select(Project.id).where(Project.id==project_id)) is None:
            raise EntityNotFoundError("Project not found")
        rows=self.session.scalars(select(BehaviourCategory).where(BehaviourCategory.project_id==project_id)
            .order_by(BehaviourCategory.code,BehaviourCategory.id).execution_options(populate_existing=True))
        return tuple(_row(r) for r in rows)

    def shortcuts(self,project_id):
        return ShortcutMap(project_id,tuple(ShortcutBinding(r.category,r.shortcut) for r in self.rows(project_id)
            if r.is_active and r.shortcut is not None))

    def save(self,change):
        if not isinstance(change,EthogramChange):
            raise InvalidAnnotationError("Expected ethogram change")
        with self.session.begin_nested():
            if change.category_id is None:
                row=self.ethogram.create(change.project_id,change.spec)
            else:
                row=self.ethogram.edit(change.project_id,change.category_id,change.spec,
                                       expected_version=change.expected_version)
            return _row(row)
