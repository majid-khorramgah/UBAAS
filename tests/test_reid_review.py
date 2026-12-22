from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

import pytest

from src.reid import (
    CandidatePolicy, CandidateReviewQueue, ReviewAction, ReviewConflictError,
    ReviewStatus, TrackEndpoint, TrackKey, TrackSpan, generate_continuity_candidates,
)

T = datetime(2026, 12, 22, 7, tzinfo=timezone.utc)


def span(track, time, x=10):
    e=TrackEndpoint(TrackKey(1,'synthetic-review',track),time,float(time),x,20)
    return TrackSpan(e,e)


def batch():
    # A->B, A->C, A->D, B->D and C->D. Competing alternatives are intentional.
    return generate_continuity_candidates(
        [span(1,0),span(2,1,11),span(3,1,12),span(4,2,10)],
        CandidatePolicy(2,20))


@pytest.fixture
def q():
    return CandidateReviewQueue(batch())


def cid(queue, a, b):
    return next(c.candidate.candidate_id for c in queue.cases()
                if (c.candidate.proposal.previous.key.tracker_id,
                    c.candidate.proposal.following.key.tracker_id)==(a,b))


def decide(queue, candidate, action, rev=0, **kwargs):
    options = {'reviewer_id':'researcher-1', 'reason':'Checked local synthetic evidence',
               'reviewed_at':T, 'expected_revision': rev} | kwargs
    return queue.review(candidate,action,**options)


def test_initial_pending(q):
    assert q.summary().pending==q.summary().total==5
    assert not q.history()
    assert q.cases('pending')==q.cases()
    assert [c.candidate.rank for c in q.cases()]==list(range(1,6))
    assert all(c.revision==0 and c.latest_event is None for c in q.cases())


@pytest.mark.parametrize('action,status',[
    (ReviewAction.APPROVE,ReviewStatus.APPROVED),
    ('reject',ReviewStatus.REJECTED),
    ('mark_uncertain',ReviewStatus.UNCERTAIN),
    ('defer',ReviewStatus.DEFERRED),
])
def test_explicit_decision(q,action,status):
    key=cid(q,1,2)
    case=decide(q,key,action)
    assert case.status==status and case.revision==1
    assert case.latest_event.previous_status==ReviewStatus.PENDING
    assert case.latest_event.candidate_id==key
    assert case.latest_event.reviewer_id=='researcher-1'
    assert q.history(key)==q.history()==(case.latest_event,)
    assert q.get(key)==case
    assert len(q.cases(status))==1 and q.summary().pending==4
    assert case.candidate.proposal.status=='pending'


@pytest.mark.parametrize('action',['approve','reject','mark_uncertain','defer'])
def test_reopen_required(q,action):
    key=cid(q,1,2)
    first=decide(q,key,action)
    with pytest.raises(ReviewConflictError,match='reopening'):
        decide(q,key,'reject',rev=1)
    assert q.get(key)==first and len(q.history())==1


@pytest.mark.parametrize('action',['approve','reject','mark_uncertain','defer'])
def test_reopen_then_correct(q,action):
    key=cid(q,1,2)
    decide(q,key,action)
    now=T+timedelta(seconds=1)
    reopened=decide(q,key,'reopen',rev=1,reviewed_at=now,reason='Second review')
    assert reopened.status==ReviewStatus.PENDING and reopened.revision==2
    final=decide(q,key,'reject',rev=2,reviewed_at=now)
    assert final.status==ReviewStatus.REJECTED and final.revision==3
    assert [e.sequence for e in q.history(key)]==[1,2,3]
    assert [e.revision for e in q.history(key)]==[1,2,3]


def test_no_reopen_pending(q):
    with pytest.raises(ReviewConflictError):
        decide(q,cid(q,1,2),'reopen')
    assert not q.history()


def test_stale_revision(q):
    key=cid(q,1,2)
    decide(q,key,'defer')
    with pytest.raises(ReviewConflictError,match='Stale'):
        decide(q,key,'reopen',rev=0)
    assert len(q.history())==1


@pytest.mark.parametrize('kwargs',[
    {'reviewer_id':''},{'reviewer_id':'  '},{'reviewer_id':'x'*129},
    {'reviewer_id':'a\x00b'},{'reason':''},{'reason':'x'*2001},
    {'reason':None},{'reviewed_at':datetime(2026,12,22)},
    {'reviewed_at':'2026-12-22'},{'expected_revision':True},{'expected_revision':-1},
])
def test_invalid_decisions_are_atomic(q,kwargs):
    before=q.cases()
    with pytest.raises(ValueError):
        decide(q,cid(q,1,2),'approve',**kwargs)
    assert q.cases()==before and not q.history()


def test_unknown_action_id_status(q):
    with pytest.raises(ValueError):
        decide(q,cid(q,1,2),'merge')
    with pytest.raises(KeyError):
        decide(q,'unknown','approve')
    with pytest.raises(KeyError):
        q.history('unknown')
    with pytest.raises(ValueError):
        q.cases('bad')
    assert not q.history()


def test_utc_and_monotonic_audit(q):
    local=T.astimezone(timezone(timedelta(hours=3,minutes=30)))
    one=decide(q,cid(q,1,2),'reject',reviewed_at=local,reviewer_id='  reviewer  ',reason='  note  ')
    assert one.latest_event.reviewed_at==T
    assert one.latest_event.reviewed_at.tzinfo is timezone.utc
    assert one.latest_event.reviewer_id=='reviewer' and one.latest_event.reason=='note'
    with pytest.raises(ValueError,match='precedes'):
        decide(q,cid(q,1,3),'reject',reviewed_at=T-timedelta(seconds=1))
    two=decide(q,cid(q,1,3),'reject',reviewed_at=T)
    assert two.latest_event.sequence==2 and len(q.history(cid(q,1,3)))==1


def test_competing_outgoing_approval_and_reopen(q):
    a,b=cid(q,1,2),cid(q,1,3)
    decide(q,a,'approve')
    with pytest.raises(ReviewConflictError,match='Competing'):
        decide(q,b,'approve')
    assert q.get(b).status==ReviewStatus.PENDING and len(q.history())==1
    decide(q,a,'reopen',rev=1)
    assert decide(q,b,'approve').status==ReviewStatus.APPROVED


def test_competing_incoming_and_chain(q):
    decide(q,cid(q,1,2),'approve')
    decide(q,cid(q,2,4),'approve')
    with pytest.raises(ReviewConflictError,match='Competing'):
        decide(q,cid(q,3,4),'approve')
    assert q.summary().approved==2
    assert q.batch==batch()


def test_deferred_pending_order_and_summary(q):
    decide(q,cid(q,1,2),'defer')
    decide(q,cid(q,1,3),'mark_uncertain')
    decide(q,cid(q,2,4),'reject')
    decide(q,cid(q,3,4),'approve')
    counts=q.summary()
    assert (counts.pending,counts.approved,counts.rejected,counts.uncertain,counts.deferred)==(1,1,1,1,1)
    assert counts.total==5


def test_immutable_snapshot(q):
    key=cid(q,1,2)
    snapshot=q.cases()
    result=decide(q,key,'approve')
    assert all(c.status==ReviewStatus.PENDING for c in snapshot)
    with pytest.raises(FrozenInstanceError):
        result.status=ReviewStatus.REJECTED
    with pytest.raises(FrozenInstanceError):
        result.latest_event.reason='changed'
    assert q.batch==batch()


def test_event_budget():
    q=CandidateReviewQueue(batch(),max_events=1)
    key=cid(q,1,2)
    decide(q,key,'defer')
    with pytest.raises(ValueError,match='audit event limit'):
        decide(q,key,'reopen',rev=1)
    assert q.get(key).status==ReviewStatus.DEFERRED and len(q.history())==1


@pytest.mark.parametrize('limit',[0,-1,True,1.5])
def test_invalid_event_budget(limit):
    with pytest.raises(ValueError):
        CandidateReviewQueue(batch(),max_events=limit)


def test_empty():
    q=CandidateReviewQueue(generate_continuity_candidates([],CandidatePolicy(1,1)))
    assert q.summary().total==0 and not q.cases() and not q.history()


@pytest.mark.parametrize('mutate',[
    lambda b: replace(b,protocol='unknown'),
    lambda b: replace(b,candidates=list(b.candidates)),
    lambda b: replace(b,input_count=-1),
    lambda b: replace(b,unique_track_count=1),
    lambda b: replace(b,pair_checks=True),
    lambda b: replace(b,eligible_count=0),
    lambda b: replace(b,candidates=(replace(b.candidates[0],rank=2),)+b.candidates[1:]),
    lambda b: replace(b,candidates=(replace(b.candidates[0],candidate_id='fake'),)+b.candidates[1:]),
    lambda b: replace(b,candidates=(replace(b.candidates[0],proposal=replace(b.candidates[0].proposal,status='approved')),)+b.candidates[1:]),
    lambda b: replace(b,candidates=(replace(b.candidates[0],proposal=replace(b.candidates[0].proposal,gap_seconds=True)),)+b.candidates[1:]),
    lambda b: replace(b,candidates=(b.candidates[0],replace(b.candidates[0],rank=2))+b.candidates[2:]),
    lambda b: replace(b,candidates=(replace(b.candidates[1],rank=1),replace(b.candidates[0],rank=2))+b.candidates[2:]),
])
def test_invalid_batch(mutate):
    with pytest.raises(ValueError):
        CandidateReviewQueue(mutate(batch()))


def test_truncated_batch_accepted():
    b=generate_continuity_candidates([span(1,0),span(2,1),span(3,1)],CandidatePolicy(2,20,max_candidates=1))
    q=CandidateReviewQueue(b)
    assert q.summary().total==1 and q.batch.omitted_candidate_count==1
