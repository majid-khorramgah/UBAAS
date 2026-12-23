from dataclasses import replace
import pytest
from src.annotation import (SelectionContext, SelectionCatalog, SelectionToken, SelectionMode,
                            SubjectChoice, TrackChoice, BehaviourDomainError)

def catalogue():
    a,b=SubjectChoice(1,1,"A"),SubjectChoice(2,2,"B")
    return SelectionCatalog(SelectionContext(1,2,5),(a,b),
                            (TrackChoice(10,1,"TA",0,5,a),TrackChoice(11,2,"TB",2,8)))

def test_subject_only():
    token=catalogue().select_subject(1)
    assert (token.subject_id,token.track_id,token.participant_ids)==(1,None,())

def test_assigned_track():
    token=catalogue().select_track(10)
    assert (token.subject_id,token.track_id,token.participant_ids)==(1,10,())

def test_unassigned_track():
    token=catalogue().select_track(11)
    assert token.subject_id is None and token.track_id==11

def test_participants_canonical():
    token=catalogue().select_participants([2,1])
    assert token.participant_ids==(1,2) and token.subject_id is None and token.track_id is None

@pytest.mark.parametrize("ids",[[],[1],[1,1],[1,3],[True,2],"12"])
def test_invalid_participants(ids):
    with pytest.raises(BehaviourDomainError): catalogue().select_participants(ids)

@pytest.mark.parametrize("time",[-1,True,float("nan"),float("inf"),"5"])
def test_invalid_time(time):
    with pytest.raises(BehaviourDomainError): SelectionContext(1,2,time)

def test_stale_catalogue_shape():
    c=catalogue()
    with pytest.raises(BehaviourDomainError): replace(c,context=SelectionContext(1,2,6))
    with pytest.raises(BehaviourDomainError): replace(c,subjects=(c.subjects[1],))

def test_track_identity_cannot_be_overridden():
    c=catalogue()
    with pytest.raises(BehaviourDomainError):
        SelectionToken(c.context,SelectionMode.TRACK,(c.subjects[1],),c.tracks[0])

def test_unknown_ids():
    with pytest.raises(BehaviourDomainError): catalogue().select_track(100)
    with pytest.raises(BehaviourDomainError): catalogue().select_subject(100)
