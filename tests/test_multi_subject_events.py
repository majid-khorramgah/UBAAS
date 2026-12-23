"""Pure data-contract coverage for multi-subject annotations."""
from dataclasses import FrozenInstanceError, replace

import pytest

from src.annotation import (
    BehaviourDomainError, BehaviourEventDraft, BehaviourEventSnapshot,
    EventKind, MultiSubjectEventDraft, MultiSubjectEventSnapshot, ValidationStatus,
)


def event():
    return BehaviourEventDraft.interval(1, 2, 3, 5, 15)


@pytest.mark.parametrize("ids", [(1, 2), [2, 1], (4, 2, 3, 1)])
def test_membership_is_canonical(ids):
    draft = MultiSubjectEventDraft(event(), ids)
    assert draft.participant_ids == tuple(sorted(ids))
    assert draft.event.kind is EventKind.DURATION


@pytest.mark.parametrize("ids", [(), (1,), [], [1], (1, 1), (2, 3, 2),
    (0, 1), (-1, 2), (True, 2), (1.0, 2), ("1", 2), (None, 2),
    (1, 2**31), "12", {1, 2}, None])
def test_invalid_membership(ids):
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventDraft(event(), ids)


@pytest.mark.parametrize("fields", [{"subject_id": 1}, {"track_id": 2},
                                     {"subject_id": 1, "track_id": 2}])
def test_scalar_identity_cannot_coexist(fields):
    with pytest.raises(BehaviourDomainError, match="primary"):
        MultiSubjectEventDraft(replace(event(), **fields), (1, 2))


def test_requires_domain_draft():
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventDraft(None, (1, 2))


def test_input_copy_and_immutable():
    ids = [2, 1]
    result = MultiSubjectEventDraft(event(), ids)
    ids.append(3)
    assert result.participant_ids == (1, 2)
    with pytest.raises(FrozenInstanceError):
        result.participant_ids = (3, 4)


@pytest.mark.parametrize("status", list(ValidationStatus))
def test_snapshot_preserves_status_and_training_gate(status):
    snapshot = MultiSubjectEventSnapshot(BehaviourEventSnapshot(42, event(), status), (2, 1))
    assert snapshot.event_id == 42
    assert snapshot.participant_ids == (1, 2)
    assert snapshot.eligible_for_training == (status is ValidationStatus.APPROVED)


def test_snapshot_validates_type_and_membership():
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventSnapshot(event(), (1, 2))
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventSnapshot(BehaviourEventSnapshot(1, event(), ValidationStatus.PENDING), (1,))
    with pytest.raises(BehaviourDomainError):
        MultiSubjectEventSnapshot(BehaviourEventSnapshot(1, replace(event(), subject_id=1),
                                                         ValidationStatus.PENDING), (1, 2))


def test_instantaneous_event():
    draft = MultiSubjectEventDraft(BehaviourEventDraft.instantaneous(1, 2, 3, 5), (1, 2))
    assert draft.event.kind is EventKind.INSTANTANEOUS and draft.event.duration == 0
