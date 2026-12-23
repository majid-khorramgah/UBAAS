"""Exercise real persistence with a fixed research subject and track."""
from sqlalchemy import select
from src.annotation import BehaviourEventDraft as Draft, EventKind, ValidationStatus, overlaps
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent
from src.services.behaviour_domain_service import BehaviourDomainService
from test_annotation_service import create_test_data
from src.database.repositories import BehaviourCategoryRepository


def test_sequential_concurrent_repeated_and_instantaneous():
    with SessionLocal() as session:
        try:
            project, video, subject, track, walk = create_test_data(session)
            phone = BehaviourCategoryRepository(session).create(project_id=project.id, code='PHONE', name='Phone')
            service = BehaviourDomainService(session)
            drafts = [Draft(project.id, video.id, category.id, start, end, subject_id=subject.id, track_id=track.id)
                      for category,start,end in [(walk,0,10),(phone,5,15),(walk,20,30),(phone,10,10)]]
            results = [service.submit(d) for d in drafts]
            assert len({r.event_id for r in results}) == 4
            assert all(r.status is ValidationStatus.PENDING for r in results)
            assert all(r.draft.subject_id == subject.id and r.draft.track_id == track.id for r in results)
            assert results[-1].draft.kind is EventKind.INSTANTANEOUS
            assert overlaps(results[0].draft,results[1].draft)
            assert not overlaps(results[0].draft,results[2].draft)
            session.expire_all()
            rows = session.scalars(select(BehaviouralEvent).where(BehaviouralEvent.video_id == video.id)).all()
            assert len(rows) == 4
            assert all(row.ethogram_snapshot is not None for row in rows)
            assert {(row.start_time,row.end_time) for row in rows} == {(0,10),(5,15),(20,30),(10,10)}
        finally:
            session.rollback()
