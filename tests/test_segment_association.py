"""Pure video-relative segment resolution, no database required."""
import pytest
from dataclasses import FrozenInstanceError, replace

from src.annotation import (BehaviourDomainError, SegmentWindow, SegmentResolutionStatus,
                            resolve_segments)
from src.annotation.segment_association import validate_interval


def window(sid=1, start=0, end=10, video=1):
    return SegmentWindow(sid, video, start, end, "Observation location")


@pytest.mark.parametrize("start,end,expected", [(0,10,True),(1,9,True),(0,0,True),
    (9,9,True),(10,10,False),(10,11,False),(9,11,False),(11,12,False)])
def test_containment(start,end,expected):
    assert window().contains(start,end) is expected


def test_explicit_point_at_end_preserves_legacy_convention():
    assert not window().contains(10,10)
    assert window().contains(10,10,explicit=True)


@pytest.mark.parametrize("start,end,status,selected,overlap", [
    (0,10,"unique",1,(1,)),
    (10,20,"unique",2,(2,)),
    (10,10,"unique",2,(2,)),
    (0,0,"unique",1,(1,)),
    (20,20,"no_match",None,()),
    (5,15,"crosses_boundary",None,(1,2)),
    (18,25,"crosses_boundary",None,(2,)),
    (25,30,"no_match",None,()),
])
def test_adjacent_windows(start,end,status,selected,overlap):
    result=resolve_segments(1,start,end,(window(2,10,20),window()))
    assert result.status.value==status
    assert result.selected_segment_id==selected
    assert tuple(w.segment_id for w in result.overlapping)==overlap


def test_overlapping_windows_ambiguous():
    result=resolve_segments(1,5,7,[window(2,3,12),window()])
    assert result.status is SegmentResolutionStatus.AMBIGUOUS
    assert result.selected_segment_id is None and len(result.candidates)==2


def test_unique_full_containment_even_if_partial_overlap():
    result=resolve_segments(1,5,9,[window(2,8,12),window()])
    assert result.selected_segment_id==1
    assert len(result.overlapping)==2


def test_other_video_never_matches():
    assert resolve_segments(1,1,2,[window(2,0,20,video=2)]).status is SegmentResolutionStatus.NO_MATCH


@pytest.mark.parametrize("value", [(0,0),(-1,1),(3,2),(0,float("inf")),(0,float("nan")),
                                  (False,1),("0",1),(0,10**500)])
def test_bad_segment_ranges(value):
    with pytest.raises(BehaviourDomainError):
        validate_interval(*value,positive=True)


@pytest.mark.parametrize("fields", [
    {"segment_id":0},{"video_id":True},{"location_name":""},{"location_name":"a"*201},
    {"city":"a"*101},{"country":1},{"city":"\x00"},{"location_name":"\ud800"},
])
def test_invalid_window(fields):
    with pytest.raises(BehaviourDomainError):
        replace(window(),**fields)


def test_duplicate_invalid_input():
    with pytest.raises(BehaviourDomainError,match="Duplicate"):
        resolve_segments(1,1,2,[window(),window()])
    with pytest.raises(BehaviourDomainError):
        resolve_segments(1,1,2,[None])


def test_windows_are_immutable():
    with pytest.raises(FrozenInstanceError):
        window().location_name="New"
