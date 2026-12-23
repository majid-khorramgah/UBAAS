"""Manual annotation facade: stale-safe selection, definition, and revision handoff."""
from sqlalchemy import select
from src.annotation import EventCategoryChoice, ManualEventRequest, SelectionContext
from src.database.models import BehaviourCategory, BehaviouralEvent, BehaviourEventRevision, SpatialSegment
from src.database.repositories import TrackRepository
from src.services.annotation_selection_service import AnnotationSelectionService
from src.services.behaviour_revision_service import BehaviourRevisionService, StaleBehaviourRevision, _entry
from src.services.exceptions import InvalidAnnotationError


class StaleEventCategory(InvalidAnnotationError):
    """The chosen definition is no longer current."""


def _choice(row):
    return EventCategoryChoice(row.id,row.definition_version,row.code,row.name,row.definition,row.operational_profile)


class ManualEventService:
    def __init__(self, session):
        self.session = session
        self.selection = AnnotationSelectionService(session)
        self.revisions = BehaviourRevisionService(session)

    def categories(self, context):
        self.selection._video(context)
        rows = self.session.scalars(select(BehaviourCategory).where(
            BehaviourCategory.project_id==context.project_id, BehaviourCategory.is_active.is_(True)
        ).order_by(BehaviourCategory.code,BehaviourCategory.id).execution_options(populate_existing=True))
        return tuple(_choice(row) for row in rows)

    def segments(self, context):
        self.selection._video(context)
        rows = self.session.scalars(select(SpatialSegment).where(SpatialSegment.video_id==context.video_id)
            .order_by(SpatialSegment.start_time,SpatialSegment.id).execution_options(populate_existing=True))
        return tuple((r.id, f"{r.location_name} ({r.start_time:g}–{r.end_time:g} s)") for r in rows)

    def events(self, project_id, video_id):
        """Current managed revisions only, detached; no automatic legacy adoption."""
        self.selection._video(SelectionContext(project_id,video_id,0))
        rows = self.session.scalars(select(BehaviourEventRevision).join(BehaviouralEvent,
            (BehaviouralEvent.id==BehaviourEventRevision.event_id)&
            (BehaviouralEvent.revision==BehaviourEventRevision.revision)).where(
                BehaviouralEvent.project_id==project_id,BehaviouralEvent.video_id==video_id
            ).order_by(BehaviouralEvent.start_time,BehaviouralEvent.id).execution_options(populate_existing=True))
        return tuple(_entry(row) for row in rows)

    def save(self, request):
        if not isinstance(request, ManualEventRequest):
            raise InvalidAnnotationError("Expected a manual event request")
        c = request.selection.context
        with self.session.begin_nested():
            self.revisions._serialize(c.video_id)
            if request.target is not None:
                t = request.target
                current = self.revisions.current(c.project_id,c.video_id,t.event_id)
                if current.revision != t.expected_revision:
                    raise StaleBehaviourRevision("Stale annotation revision; reload before editing")
                # Match managed lock order before acquiring the new selection's locks.
                for tid in sorted({i for i in (current.after["track_id"],request.selection.track_id) if i is not None}):
                    TrackRepository(self.session).lock_track(tid,video_id=c.video_id)
            self.selection.resolve(request.selection,start_time=request.start_time,end_time=request.end_time,for_write=True)
            row = self.session.scalar(select(BehaviourCategory).where(
                BehaviourCategory.id==request.category.category_id,BehaviourCategory.project_id==c.project_id
                ).with_for_update().execution_options(populate_existing=True))
            if row is None or not row.is_active or _choice(row)!=request.category:
                raise StaleEventCategory("Category changed or unavailable; reload definition")
            kwargs = dict(actor=request.actor,reason=request.reason,auto_associate_segment=request.auto_associate_segment)
            if request.target is None:
                return self.revisions.submit(request.to_draft(),**kwargs)
            return self.revisions.correct(c.project_id,c.video_id,request.target.event_id,
                request.to_draft(),expected_revision=request.target.expected_revision,**kwargs)
