from dataclasses import FrozenInstanceError, replace
import pytest
from src.annotation import (BehaviourDomainError, BehaviourEventDraft,
                            BehaviourEventSnapshot, ValidationStatus)


def draft():
    return BehaviourEventDraft(1, 2, 3, 0, 4)


@pytest.mark.parametrize('field,value', [
    ('project_id', True), ('video_id', 0), ('behaviour_category_id', -1),
    ('subject_id', False), ('track_id', 1.5), ('segment_id', '1'),
    ('start_time', -1), ('end_time', -1), ('start_time', float('nan')),
    ('end_time', float('inf')), ('end_time', True), ('confidence', -0.1),
    ('confidence', 1.1), ('confidence', float('nan')), ('confidence', False),
    ('notes', 123), ('end_time', 10**400), ('start_time', 5),
])
def test_invalid_draft(field, value):
    with pytest.raises(BehaviourDomainError):
        replace(draft(), **{field: value})


@pytest.mark.parametrize('status', list(ValidationStatus))
def test_approval_gate(status):
    event = BehaviourEventSnapshot(1, draft(), status)
    assert event.eligible_for_training == (status is ValidationStatus.APPROVED)


def test_immutable():
    with pytest.raises(FrozenInstanceError):
        draft().start_time = 3


def test_duration():
    assert draft().duration == 4
    assert replace(draft(), end_time=0).duration == 0


def test_invalid_snapshot():
    with pytest.raises(BehaviourDomainError):
        BehaviourEventSnapshot(1, draft(), 'approved')
