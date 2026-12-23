import pytest
from src.annotation import BehaviourEventDraft as Draft, BehaviourDomainError, EventKind, active_at, overlaps


def event(start, end, **kwargs):
    return Draft(1, 2, 3, start, end, **kwargs)


@pytest.mark.parametrize('start,end,kind', [(0,0,EventKind.INSTANTANEOUS),(2,2,EventKind.INSTANTANEOUS),(0,1,EventKind.DURATION)])
def test_kind(start,end,kind):
    assert event(start,end).kind is kind
    assert event(start,end).duration == end-start


def test_factories():
    assert Draft.instantaneous(1,2,3,4).kind is EventKind.INSTANTANEOUS
    assert Draft.interval(1,2,3,4,5).kind is EventKind.DURATION
    with pytest.raises(BehaviourDomainError):
        Draft.interval(1,2,3,4,4)


@pytest.mark.parametrize('a,b,expected', [((0,5),(5,8),False),((0,5),(2,8),True),((0,5),(0,5),True),((0,5),(2,2),True),((0,5),(5,5),False),((5,5),(5,5),True),((5,5),(6,6),False),((0,5),(0,0),True)])
def test_overlap(a,b,expected):
    assert overlaps(event(*a),event(*b)) is expected
    assert overlaps(event(*b),event(*a)) is expected


@pytest.mark.parametrize('time,expected', [(0,True),(2,True),(5,False),(6,False)])
def test_active(time,expected):
    assert active_at(event(0,5),time) is expected


@pytest.mark.parametrize('time', [-1, float('nan'),float('inf'),True,'2'])
def test_invalid_time(time):
    with pytest.raises(BehaviourDomainError):
        active_at(event(0,5),time)


def test_scope():
    assert not overlaps(event(0,5),Draft(1,9,3,0,5))
    assert not overlaps(event(0,5),Draft(9,2,3,0,5))
