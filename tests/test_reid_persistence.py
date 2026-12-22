"""Real PostgreSQL round trips, source scope, transactions and concurrency."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, inspect, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from src.database.connection import SessionLocal, engine
from src.database.models import (
    DetectionRun, Project, Video, Track, TrackingRun, TrackingFrame, TrackingObservationRecord,
    ReIDReviewBatch, ReIDReviewCandidate, ReIDReviewEvent,
)
from src.detection import BoundingBox, Detection, DetectionResult, DetectionRunProvenance
from src.reid import (
    CandidatePolicy, ReviewConflictError, ReviewStatus, collect_track_spans,
    generate_continuity_candidates,
)
from src.services import DetectionPersistenceService, TrackingPersistenceService, ReIDPersistenceService, ReIDPersistenceError
from src.tracking import (
    ObservationSource, TrackLifecycleTransition, TrackObservation, TrackState, TrackingResult,
)

T = datetime(2026,12,22,7,tzinfo=timezone.utc)


def raw(i):
    detections=() if i==4 else (Detection(BoundingBox(10+i,10,30+i,50),0,'person',.9),)
    return DetectionResult(i,i/25,320,240,detections,'test-detector',1.0)


@pytest.fixture
def source():
    with SessionLocal.begin() as s:
        project=Project(name=f'Synthetic continuity review {uuid4()}')
        video=Video(project=project,filename='test.mp4',file_path='test-only',
                    width=320,height=240,fps=25,duration=1)
        s.add(project)
        s.flush()
        pid,vid=project.id,video.id
    try:
        detection=DetectionPersistenceService(SessionLocal)
        d=detection.open_run(vid,DetectionRunProvenance(
            backend='test',model_name='test-detector',model_version='v1',
            configuration={},environment={},timestamp_basis='nominal_fps')).run_id
        detection.save_results(d,[raw(i) for i in range(5)])
        detection.complete_run(d)
        tracking=TrackingPersistenceService(SessionLocal)
        run=tracking.open_run(detection_run_id=d,tracking_session_id=uuid4().hex,
                              tracker_name='test-tracker',backend_version='v1',
                              configuration={'emit_lifecycle':True})
        # Track 1 at frame 0, track 2 at frame 1, track 3 at frames 2/3.
        # Explicit lifecycle states persist in the real tracking repository.
        specs=[
            [(1,'tracked',None)],
            [(1,'lost','tracked'),(2,'tracked',None)],
            [(1,'removed','lost'),(2,'lost','tracked'),(3,'tracked',None)],
            [(2,'removed','lost'),(3,'tracked','tracked')],
            [(3,'lost','tracked')],
        ]
        results=[]
        for i,items in enumerate(specs):
            observations,transitions=[],[]
            for tid,state,previous in items:
                if state=='tracked':
                    observations.append(TrackObservation.from_detection(tid,raw(i).detections[0],0,state=TrackState.TRACKED))
                else:
                    observations.append(TrackObservation(tid,0,'person',None,ObservationSource.UNOBSERVED,TrackState(state)))
                if previous!=state:
                    transitions.append(TrackLifecycleTransition(tid,previous,state))
            result=TrackingResult.from_detection_result(raw(i),tracker_name=run.tracker_name,
                tracking_session_id=run.tracking_session_id,observations=observations,
                processing_time_ms=1,lifecycle_transitions=transitions)
            results.append(result)
            tracking.save_result(run.run_id,result)
        tracking.complete_run(run.run_id)
        yield dict(project_id=pid,video_id=vid,run_id=run.run_id,detection_run_id=d,results=tuple(results))
    finally:
        with SessionLocal.begin() as s:
            s.execute(delete(Project).where(Project.id==pid))


@pytest.fixture
def svc():
    return ReIDPersistenceService(SessionLocal)


def policy(**kw):
    return CandidatePolicy(**({'max_gap_seconds':1,'max_distance_pixels':20}|kw))


def create(svc,source,**kw):
    return svc.create_batch(source['run_id'],**({'first_frame':0,'last_frame':4,'policy':policy()}|kw))


def candidate(snapshot,a,b):
    return next(c.candidate_id for c in snapshot.batch.candidates
                if (c.proposal.previous.key.tracker_id,c.proposal.following.key.tracker_id)==(a,b))


def review(svc,bid,cid,action='approve',rev=0,**kw):
    args={'reviewer_id':'researcher-test','reason':'Synthetic review','reviewed_at':T,
          'expected_revision':rev}|kw
    return svc.review(bid,cid,action,**args)


def test_schema():
    schema=inspect(engine)
    assert {'reid_review_batches','reid_review_candidates','reid_review_events'} <= set(schema.get_table_names())
    assert 'uq_reid_batch_fingerprint' in {c['name'] for c in schema.get_unique_constraints('reid_review_batches')}
    assert 'uq_reid_event_revision' in {c['name'] for c in schema.get_unique_constraints('reid_review_events')}
    assert {'fk_reid_candidate_batch_scope','fk_reid_candidate_previous_track','fk_reid_candidate_following_track'} <= {
        c['name'] for c in schema.get_foreign_keys('reid_review_candidates')}


def test_round_trip_and_source_parity(svc,source):
    bid=create(svc,source)
    saved=svc.load(bid)
    expected=generate_continuity_candidates(collect_track_spans(source['video_id'],source['results']),policy())
    assert saved.batch==expected
    assert saved.summary.pending==3
    assert saved.video_id==source['video_id'] and saved.tracking_run_id==source['run_id']
    assert (saved.first_frame,saved.last_frame)==(0,4)
    assert len(saved.fingerprint)==64


def test_idempotent_preserves_history(svc,source):
    bid=create(svc,source)
    cid=candidate(svc.load(bid),1,2)
    review(svc,bid,cid)
    assert create(svc,source)==bid
    assert svc.load(bid).summary.approved==1
    assert svc.list_batches(source['run_id'])==(bid,)


def test_distinct_policy_and_slice(svc,source):
    ids=[create(svc,source),create(svc,source,policy=policy(max_candidates=1)),
         create(svc,source,last_frame=3)]
    assert len(set(ids))==3 and svc.list_batches(source['run_id'])==tuple(ids)
    assert svc.load(ids[1]).batch.omitted_candidate_count==2


def test_empty_slice(svc,source):
    snap=svc.load(create(svc,source,first_frame=4,last_frame=4))
    assert snap.summary.total==0 and snap.batch.unique_track_count==0 and not snap.history


@pytest.mark.parametrize('kwargs',[
    {'first_frame':-1},{'first_frame':True},{'first_frame':3,'last_frame':2},
    {'last_frame':5},{'first_frame':5,'last_frame':5},{'policy':None},
    {'policy':policy(max_candidates=10001)},{'policy':policy(max_input_spans=100001)},
    {'policy':policy(max_pair_checks=1000001)},{'max_events':0},{'max_events':100001},
])
def test_invalid_creation_is_atomic(svc,source,kwargs):
    with pytest.raises(ValueError):
        create(svc,source,**kwargs)
    assert not svc.list_batches(source['run_id'])


def test_frame_budget(source):
    with pytest.raises(ReIDPersistenceError,match='frame budget'):
        create(ReIDPersistenceService(SessionLocal,max_frames=2),source)


@pytest.mark.parametrize('kwargs',[
    {'max_input_spans':1},{'max_pair_checks':1},
])
def test_candidate_budgets(svc,source,kwargs):
    with pytest.raises(ValueError):
        create(svc,source,policy=policy(**kwargs))
    assert not svc.list_batches(source['run_id'])


def test_missing_run_and_batch(svc):
    with pytest.raises(ReIDPersistenceError):
        svc.create_batch(2**63-1,first_frame=0,last_frame=1,policy=policy())
    with pytest.raises(ReIDPersistenceError):
        svc.load(2**63-1)


def test_requires_completed_run(svc,source):
    with SessionLocal.begin() as s:
        s.execute(update(TrackingRun).where(TrackingRun.id==source['run_id'])
                  .values(status='running',finished_at=None))
    with pytest.raises(ReIDPersistenceError,match='completed tracking run'):
        create(svc,source)


def test_requires_completed_detection(svc,source):
    with SessionLocal.begin() as s:
        s.execute(update(DetectionRun).where(DetectionRun.id==source['detection_run_id'])
                  .values(status='failed'))
    with pytest.raises(ReIDPersistenceError,match='source detection'):
        create(svc,source)


def test_missing_middle_frame(svc,source):
    with SessionLocal.begin() as s:
        frame=s.scalars(select(TrackingFrame).where(TrackingFrame.run_id==source['run_id'])
                        .order_by(TrackingFrame.id)).all()[1]
        s.delete(frame)
    with pytest.raises(ReIDPersistenceError,match='Missing'):
        create(svc,source)


def test_review_persists_across_service_restart(svc,source):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    first=review(svc,bid,cid,reviewed_at=T.astimezone(timezone(timedelta(hours=4))))
    restored=ReIDPersistenceService(SessionLocal).load(bid)
    assert restored.history==(first.latest_event,)
    assert restored.history[0].reviewed_at==T
    assert restored.summary.approved==1
    review(svc,bid,cid,'reopen',rev=1,reviewed_at=T+timedelta(seconds=1))
    review(svc,bid,cid,'reject',rev=2,reviewed_at=T+timedelta(seconds=2))
    restored=ReIDPersistenceService(SessionLocal).load(bid)
    assert restored.summary.rejected==1
    assert [e.sequence for e in restored.history]==[1,2,3]
    assert [e.revision for e in restored.history]==[1,2,3]


@pytest.mark.parametrize('action,status',[('reject',ReviewStatus.REJECTED),
    ('mark_uncertain',ReviewStatus.UNCERTAIN),('defer',ReviewStatus.DEFERRED)])
def test_other_decisions(svc,source,action,status):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    review(svc,bid,cid,action)
    assert svc.load(bid).history[0].status==status


@pytest.mark.parametrize('kwargs',[{'reason':''},{'reviewer_id':''},{'expected_revision':1},
    {'reviewed_at':datetime(2026,12,22)}, {'reviewed_at':'bad'}])
def test_invalid_review_rollback(svc,source,kwargs):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    with pytest.raises(ValueError):
        review(svc,bid,cid,**kwargs)
    assert svc.load(bid).summary.pending==3 and not svc.load(bid).history


def test_conflict_rolls_back(svc,source):
    bid=create(svc,source); snap=svc.load(bid); a,b=candidate(snap,1,2),candidate(snap,1,3)
    review(svc,bid,a)
    with pytest.raises(ReviewConflictError):
        review(svc,bid,b)
    with pytest.raises(ReviewConflictError):
        review(svc,bid,a,'reopen',rev=0)
    assert svc.load(bid).summary.approved==1 and len(svc.load(bid).history)==1
    review(svc,bid,a,'reopen',rev=1)
    review(svc,bid,b)
    assert svc.load(bid).summary.approved==1 and len(svc.load(bid).history)==3


def test_audit_budget(svc,source):
    bid=create(svc,source,max_events=1); cid=candidate(svc.load(bid),1,2)
    review(svc,bid,cid,'defer')
    with pytest.raises(ValueError,match='event limit'):
        review(svc,bid,cid,'reopen',rev=1)
    assert svc.load(bid).summary.deferred==1


def test_no_track_subject_or_observation_mutation(svc,source):
    bid=create(svc,source)
    with SessionLocal.begin() as s:
        before=s.scalar(select(func.count()).select_from(Track).where(Track.video_id==source['video_id']))
        obs_before=s.execute(select(TrackingObservationRecord.id,TrackingObservationRecord.state)
                             .where(TrackingObservationRecord.run_id==source['run_id'])
                             .order_by(TrackingObservationRecord.id)).all()
    review(svc,bid,candidate(svc.load(bid),1,2))
    with SessionLocal.begin() as s:
        assert s.scalar(select(func.count()).select_from(Track).where(Track.video_id==source['video_id']))==before
        assert s.execute(select(TrackingObservationRecord.id,TrackingObservationRecord.state)
                         .where(TrackingObservationRecord.run_id==source['run_id'])
                         .order_by(TrackingObservationRecord.id)).all()==obs_before


def test_concurrent_duplicate_creation(svc,source):
    gate=Barrier(2)
    def call():
        gate.wait(timeout=10)
        return create(ReIDPersistenceService(SessionLocal),source)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=[f.result(timeout=20) for f in [pool.submit(call),pool.submit(call)]]
    assert a==b and svc.list_batches(source['run_id'])==(a,)


@pytest.mark.parametrize('competing',[False,True])
def test_concurrent_review_conflict(svc,source,competing):
    bid=create(svc,source); snap=svc.load(bid)
    a=candidate(snap,1,2); b=candidate(snap,1,3) if competing else a
    gate=Barrier(2)
    def call(cid):
        gate.wait(timeout=10)
        try:
            review(ReIDPersistenceService(SessionLocal),bid,cid)
            return 'success'
        except ReviewConflictError:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=[f.result(timeout=20) for f in [pool.submit(call,a),pool.submit(call,b)]]
    assert sorted(outcomes)==['conflict','success']
    assert len(svc.load(bid).history)==1 and svc.load(bid).summary.approved==1


def test_persisted_candidate_tamper_detected(svc,source):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    with SessionLocal.begin() as s:
        s.execute(update(ReIDReviewCandidate).where(ReIDReviewCandidate.batch_id==bid,
                  ReIDReviewCandidate.candidate_id==cid).values(distance_pixels=100))
    with pytest.raises(ReIDPersistenceError,match='fingerprint'):
        svc.load(bid)


def test_audit_replay_detects_invalid_sequence(svc,source):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    review(svc,bid,cid)
    with SessionLocal.begin() as s:
        s.execute(update(ReIDReviewEvent).where(ReIDReviewEvent.batch_id==bid).values(sequence=2))
    with pytest.raises(ReIDPersistenceError,match='audit history'):
        svc.load(bid)


def test_db_rejects_bad_transition(svc,source):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    review(svc,bid,cid)
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as s:
            s.execute(update(ReIDReviewEvent).where(ReIDReviewEvent.batch_id==bid).values(status='rejected'))
    assert svc.load(bid).summary.approved==1


def test_review_database_failure_rolls_back(svc,source):
    bid=create(svc,source); cid=candidate(svc.load(bid),1,2)
    class FailAfterInsert(Session):
        def flush(self,*a,**kw):
            super().flush(*a,**kw)
            raise RuntimeError('Simulated failure after SQL insert')
    failing=ReIDPersistenceService(sessionmaker(bind=engine,class_=FailAfterInsert,autoflush=False))
    with pytest.raises(RuntimeError,match='Simulated'):
        review(failing,bid,cid)
    assert not svc.load(bid).history


def test_project_deletion_cascades(svc,source):
    bid=create(svc,source); review(svc,bid,candidate(svc.load(bid),1,2))
    with SessionLocal.begin() as s:
        s.execute(delete(Project).where(Project.id==source['project_id']))
    with SessionLocal.begin() as s:
        assert s.get(ReIDReviewBatch,bid) is None
        assert s.scalar(select(func.count()).select_from(ReIDReviewCandidate).where(ReIDReviewCandidate.batch_id==bid))==0
        assert s.scalar(select(func.count()).select_from(ReIDReviewEvent).where(ReIDReviewEvent.batch_id==bid))==0
