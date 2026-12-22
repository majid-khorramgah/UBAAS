"""Cross-domain acceptance against the real existing PostgreSQL journals."""
from datetime import datetime, timezone
from dataclasses import FrozenInstanceError
import json

import pytest
from sqlalchemy import update

from src.database.connection import SessionLocal
from src.database.models import Video, Track
from src.services import (
    TrackService, TrackEditService, TrackStateService, BoundingBoxService,
    UnifiedRevisionService, RevisionCursor, TrackEditConflict, TrackRevisionConflict,
    TrackStateError, EntityNotFoundError, ValidationError,
)
from src.services.unified_revision_service import DOMAINS, JOURNALS
from test_track_subject_assignment import case, svc, make, key, approval, assign, event, event_data
from test_track_split_merge import split


@pytest.fixture
def unified():
    return UnifiedRevisionService(SessionLocal)


def approve(**kw):
    return dict(confirmed=True, reviewer_id="R-01", reason="reviewed evidence") | kw


def scope(t):
    return t.project_id, t.video_id


def fresh(svc, t):
    return svc.get(*key(t))


def apply(unified, t, domain, operation="undo", **kw):
    return unified.apply(*scope(t), domain=domain, operation=operation,
                        **(dict(track_id=t.track_id, expected_revision=t.revision) | approve() | kw))


def topology_apply(unified, svc, result, operation="undo", **kw):
    tracks = result.sources + result.results
    revs = {t.track_id:fresh(svc,t).revision for t in tracks}
    return unified.apply(*scope(tracks[0]), domain="topology", operation=operation,
        **(dict(topology_operation_id=result.decision.operation_id, expected_revisions=revs) | approve() | kw))


@pytest.fixture
def mixed(svc, unified, case):
    # A geometry/state/assignment Track and a separate topology Track.
    with SessionLocal.begin() as s:
        s.execute(update(Video).where(Video.id==case["vid"]).values(fps=25,width=100,height=100))
    t=make(svc,case,"MIXED")
    updated=svc.update(*key(t),expected_revision=t.revision,track_code="RENAMED")
    apply(unified,updated,"lifecycle")
    apply(unified,fresh(svc,t),"lifecycle","redo")
    a=assign(svc,fresh(svc,t),case["a"])
    apply(unified,a,"assignment")
    apply(unified,fresh(svc,t),"assignment","redo")
    current=fresh(svc,t)
    state=TrackStateService(SessionLocal).record(*key(t),dimension="visibility",state="lost",
        start_time=2,end_time=4,expected_revision=current.revision,**approve())
    apply(unified,fresh(svc,t),"state")
    apply(unified,fresh(svc,t),"state","redo")
    box=BoundingBoxService(SessionLocal).create(*key(t),frame_number=50,coordinates=(1,2,10,20),**approve())
    u=apply(unified,fresh(svc,t),"box",box_id=box.box_id,expected_revision=box.revision)
    assert not u.is_active
    r=apply(unified,fresh(svc,t),"box","redo",box_id=box.box_id,expected_revision=u.revision)
    assert r.is_active and r.coordinates==box.coordinates
    other=make(svc,case,"TOPO")
    eid=event(case,other)
    original_event=event_data(eid)
    result=split(TrackEditService(SessionLocal),other)
    topology_apply(unified,svc,result)
    assert event_data(eid)[3]==other.track_id
    topology_apply(unified,svc,result,"redo")
    assert event_data(eid)[3]==result.results[0].track_id
    assert event_data(eid)[:3]+event_data(eid)[4:8]==original_event[:3]+original_event[4:8]
    return t,other,result,box,state


def test_all_domains_and_payloads(svc,unified,mixed):
    t, other, result, box, state=mixed
    page=unified.history(*scope(t))
    entries=page.entries
    assert len(entries)==17 and page.next_cursor is None
    assert {e.domain for e in entries}==set(DOMAINS)
    assert {e.journal for e in entries}==set(JOURNALS)
    assert len({(e.journal,e.row_id) for e in entries})==len(entries)
    assert all(e.created_at.tzinfo is not None and e.project_id==t.project_id for e in entries)
    bs=[e for e in entries if e.domain=="box"]
    assert [e.operation for e in bs]==["create","undo","redo"]
    assert [e.entity_revision for e in bs]==[1,2,3]
    assert all(e.track_revision is None and e.entity_id==box.box_id for e in bs)
    assert bs[1].details["is_active"] is False and bs[2].details["coordinates"]==(1,2,10,20)
    ss=[e for e in entries if e.domain=="state"]
    assert [e.operation for e in ss]==["record","undo","redo"]
    assert ss[1].target_id==state.id and ss[1].details["state"]=="lost"
    aa=[e for e in entries if e.domain=="assignment"]
    assert aa[0].operation=="assign" and aa[1].details["new_subject_id"] is None
    ll=[e for e in entries if e.domain=="lifecycle" and e.track_ids==(t.track_id,)]
    assert [e.operation for e in ll]==["create","update","undo","redo"]
    assert ll[0].details["before"] is None and ll[0].reviewer_id is None
    assert ll[2].details["after"]["code"]=="MIXED"
    topo=[e for e in entries if e.domain=="topology"]
    assert [e.operation for e in topo]==["split","undo","redo"]
    assert all(e.entity_id==result.decision.operation_id and e.track_revision is None for e in topo)
    assert topo[1].details["moved_event_count"]==1
    assert set(topo[1].details["after_revisions"])==set(map(str,topo[1].track_ids))
    # Detached read data can be safely serialized and cannot mutate the journal.
    assert json.loads(json.dumps(bs[0].to_dict()))["details"]["coordinates"]==[1,2,10,20]
    with pytest.raises(TypeError):
        ll[2].details["after"]["code"]="bad"
    with pytest.raises(FrozenInstanceError):
        bs[0].operation="delete"


def test_keyset_pagination_and_scope(svc, unified, mixed,case):
    t,other,result,box,state=mixed
    expected=unified.history(*scope(t)).entries
    collected=[]
    cursor=None
    while True:
        page=unified.history(*scope(t),limit=2,after=cursor)
        collected.extend(page.entries)
        cursor=page.next_cursor
        if cursor is None:
            break
    assert tuple(collected)==expected
    assert unified.history(*scope(t),after=expected[-1].cursor).entries==()
    assert len(unified.history(*scope(t),track_id=t.track_id).entries)==13
    for part in result.sources+result.results:
        filtered=unified.history(*scope(t),track_id=part.track_id,domain="topology")
        assert len(filtered.entries)==3
    assert unified.history(case["pid"],case["other"]).entries==()
    with pytest.raises(EntityNotFoundError):
        unified.history(case["qid"],case["vid"])
    with pytest.raises(EntityNotFoundError):
        unified.history(case["pid"],case["other"],track_id=t.track_id)


@pytest.mark.parametrize("domain", DOMAINS)
def test_domain_filter_and_page(unified,mixed,domain):
    t,*_=mixed
    all_entries=unified.history(*scope(t),domain=domain).entries
    assert all(e.domain==domain for e in all_entries)
    first=unified.history(*scope(t),domain=domain,limit=1)
    assert first.next_cursor==all_entries[0].cursor
    assert unified.history(*scope(t),domain=domain,after=first.next_cursor).entries==all_entries[1:]


@pytest.mark.parametrize("kwargs",[
    {"limit":0},{"limit":1001},{"limit":True},{"track_id":True},{"domain":"invalid"},
    {"after":"cursor"},
    {"after":RevisionCursor(datetime(2026,1,1),"box_revision",1)},
    {"after":RevisionCursor(datetime(2026,1,1,tzinfo=timezone.utc),"unknown",1)},
    {"after":RevisionCursor(datetime(2026,1,1,tzinfo=timezone.utc),"box_revision",True)},
    {"after":RevisionCursor(datetime(2026,1,1,tzinfo=timezone.utc),"box_revision",1),"domain":"state"},
])
def test_bad_history_arguments(unified,case,kwargs):
    with pytest.raises(ValidationError):
        unified.history(case["pid"],case["vid"],**kwargs)


@pytest.mark.parametrize("changes",[
    {"confirmed":False},{"reviewer_id":" "},{"operation":"erase"},{"domain":"unknown"},
    {"box_id":1},{"topology_operation_id":1},{"expected_revisions":{}},
    {"expected_revision":True},{"track_id":None},
])
def test_dispatch_invalid_arguments(svc,unified,case,changes):
    t=make(svc,case)
    args=dict(domain="lifecycle",operation="undo",track_id=t.track_id,expected_revision=t.revision)|approve()|changes
    with pytest.raises(ValidationError):
        unified.apply(*scope(t),**args)
    assert fresh(svc,t)==t
    assert len(unified.history(*scope(t)).entries)==1


def test_dispatch_stale_and_conflicting_evidence(svc,unified,case):
    t=make(svc,case)
    b=assign(svc,t,case["a"])
    with pytest.raises(TrackRevisionConflict):
        apply(unified,t,"assignment")
    # Independent stacks are not converted into unsafe global undo.
    with pytest.raises(TrackRevisionConflict):
        apply(unified,b,"lifecycle")
    e=event(case,b)
    original=event_data(e)
    apply(unified,b,"assignment")
    assert event_data(e)==original
    assert fresh(svc,t).subject_id is None


def test_topology_bad_arguments_and_concurrent_guard(svc,unified,case):
    t=make(svc,case)
    r=split(TrackEditService(SessionLocal),t)
    before=unified.history(*scope(t))
    for kw in (dict(track_id=t.track_id),dict(expected_revision=1),dict(box_id=1),dict(expected_revisions=None)):
        with pytest.raises(ValidationError):
            topology_apply(unified,svc,r,**kw)
    left=r.results[0]
    svc.update(*key(left),expected_revision=left.revision,track_code="EDITED")
    with pytest.raises(TrackEditConflict):
        topology_apply(unified,svc,r)
    assert unified.history(*scope(t),domain="topology").entries==tuple(e for e in before.entries if e.domain=="topology")


def test_legacy_track_no_fake_history(svc,unified,case):
    from src.database.repositories import TrackRepository
    with SessionLocal.begin() as s:
        t=TrackRepository(s).create(case["vid"],"LEGACY",0,10)
        tid=t.id
    assert unified.history(case["pid"],case["vid"],track_id=tid).entries==()
