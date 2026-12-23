from dataclasses import replace
import pytest
from src.annotation import (BehaviourEventDraft, ValidationEvent, ValidationStatus,
                            Severity, validate_event)

def event(eid=1, code="WALK", group="MOVEMENT", start=1, end=4, subject=1,
          status=ValidationStatus.PENDING, video=1, members=(), track=None):
    return ValidationEvent(eid, BehaviourEventDraft(1, video, eid, start, end,
        subject_id=subject, track_id=track, segment_id=1), status, code, group, members)

@pytest.mark.parametrize("start,end,blocked", [(2,3,True),(4,5,False),(0,1,False),
    (1,1,True),(4,4,False),(0,2,True)])
def test_half_open_conflicts(start,end,blocked):
    other=event(2,"RUN",start=start,end=end,status=ValidationStatus.APPROVED)
    assert validate_event(event(),[other]).can_approve is not blocked

@pytest.mark.parametrize("code,group,subject,video,status", [
    ("PHONE",None,1,1,ValidationStatus.APPROVED),
    ("RUN","OTHER",1,1,ValidationStatus.APPROVED),
    ("RUN","MOVEMENT",2,1,ValidationStatus.APPROVED),
    ("RUN","MOVEMENT",1,2,ValidationStatus.APPROVED),
    ("RUN","MOVEMENT",1,1,ValidationStatus.REJECTED),
    ("RUN","MOVEMENT",1,1,ValidationStatus.PENDING)])
def test_permitted_overlap(code,group,subject,video,status):
    assert validate_event(event(),[event(2,code,group,subject=subject,video=video,status=status)]).can_approve

def test_pending_conflict_warns():
    report=validate_event(event(),[event(2,"RUN")])
    assert report.findings[0].severity is Severity.WARNING

def test_shared_intersection():
    assert not validate_event(event(subject=None,members=(1,2)),[
        event(2,"RUN",subject=None,members=(2,3),status=ValidationStatus.APPROVED)]).can_approve

def test_track_identity_even_without_subject():
    assert not validate_event(event(subject=None,track=1),[
        event(2,"RUN",subject=None,track=1,status=ValidationStatus.APPROVED)]).can_approve

def test_duplicates_warn_not_block():
    report=validate_event(event(),[event(2)])
    assert report.can_approve and report.findings[0].code=="possible_duplicate"

def test_unknown_definition_blocks():
    assert not validate_event(event(code=None),[]).can_approve

def test_unknown_peer_does_not_invent_definition():
    report=validate_event(event(),[event(2,code=None,status=ValidationStatus.APPROVED)])
    assert report.can_approve and report.findings[0].code=="unknown_peer_definition"
