"""Lifecycle contracts and real ByteTrack/BoT-SORT integration."""

from dataclasses import replace

import numpy as np
import pytest

from src.detection import (
    BoundingBox, Detection, DetectionResult, FrameInput,
)
from src.tracking import (
    ByteTrackConfig, ByteTrackTracker,
    BoTSortConfig, BoTSortTracker,
    ObservationSource, TrackState, VisibilityStatus,
    TrackLifecycleTransition, TrackerConfigurationError,
)


def person(x=20, confidence=.9, class_id=0, name="person"):
    return Detection(
        BoundingBox(x, 30, x + 30, 90),
        class_id, name, confidence,
    )


def frame_result(index, *detections):
    return DetectionResult(
        index, index / 25, 320, 240,
        tuple(detections), "detector", 1.0,
    )


@pytest.fixture(params=["bytetrack", "botsort_fixed", "botsort_gmc"])
def tracker(request):
    options = dict(emit_lifecycle=True, track_buffer=2)

    if request.param == "bytetrack":
        obj = ByteTrackTracker(ByteTrackConfig(**options))
    else:
        gmc = (
            "none" if request.param == "botsort_fixed"
            else "sparseOptFlow"
        )
        obj = BoTSortTracker(
            BoTSortConfig(gmc_method=gmc, **options)
        )

    with obj:
        yield obj


def update(tracker, index, *detections):
    result = frame_result(index, *detections)

    if tracker.requires_image:
        frame = FrameInput(
            index, index / 25,
            np.zeros((240, 320, 3), dtype=np.uint8),
        )
        return tracker.update(result, frame=frame)

    return tracker.update(result)


def test_empty_initial_frames(tracker):
    for index in range(3):
        value = update(tracker, index)
        assert value.observations == ()
        assert value.lifecycle_transitions == ()


def test_initial_tracked_transition(tracker):
    value = update(tracker, 0, person())
    observation = value.observations[0]
    assert observation.state == TrackState.TRACKED
    assert value.lifecycle_transitions == (
        TrackLifecycleTransition(
            observation.tracker_id, None, TrackState.TRACKED,
        ),
    )


def test_stable_track_has_no_transition(tracker):
    update(tracker, 0, person())
    value = update(tracker, 1, person())
    assert value.lifecycle_transitions == ()
    assert value.observations[0].state == TrackState.TRACKED


def test_lost_does_not_invent_evidence(tracker):
    first = update(tracker, 0, person())
    track_id = first.observations[0].tracker_id

    value = update(tracker, 1)
    observation = value.get_observation(track_id)

    assert observation.state == TrackState.LOST
    assert observation.source == ObservationSource.UNOBSERVED
    assert observation.visibility == VisibilityStatus.UNKNOWN
    assert observation.bbox is None
    assert observation.detection_index is None
    assert observation.detection_confidence is None
    assert observation.tracking_confidence is None

    assert value.matched_detection_count == 0
    assert value.unobserved_count == 1
    assert value.predicted_count == 0

    assert value.lifecycle_transitions == (
        TrackLifecycleTransition(
            track_id, TrackState.TRACKED, TrackState.LOST,
        ),
    )


def test_repeated_loss_does_not_duplicate_transition(tracker):
    update(tracker, 0, person())
    update(tracker, 1)
    value = update(tracker, 2)

    assert value.observations[0].state == TrackState.LOST
    assert value.lifecycle_transitions == ()


def test_reactivation_preserves_local_id(tracker):
    first = update(tracker, 0, person())
    track_id = first.observations[0].tracker_id

    update(tracker, 1)
    value = update(tracker, 2, person())

    assert value.get_observation(track_id).state == TrackState.TRACKED
    transition = value.lifecycle_transitions[0]
    assert transition.tracker_id == track_id
    assert transition.is_reactivation


def test_retirement_exactly_once(tracker):
    first = update(tracker, 0, person())
    track_id = first.observations[0].tracker_id

    removed = []

    for index in range(1, 10):
        value = update(tracker, index)
        for observation in value.observations:
            if observation.state == TrackState.REMOVED:
                removed.append(observation.tracker_id)
                assert observation.bbox is None
                assert observation.source == ObservationSource.UNOBSERVED

    assert removed == [track_id]

    update(tracker, 10, person())
    recovered = update(tracker, 11, person())

    assert recovered.observations[0].tracker_id != track_id
    assert recovered.observations[0].state == TrackState.TRACKED


def test_tentative_confirmation_and_evidence(tracker):
    update(tracker, 0)

    original = person(confidence=.916543219)

    value = update(
        tracker, 1,
        person(180, class_id=2, name="car"),
        original,
    )

    observation = value.observations[0]
    assert observation.state == TrackState.TENTATIVE
    assert observation.detection_index == 1
    assert observation.detection_confidence == original.confidence
    assert observation.source == ObservationSource.DETECTION
    assert value.unmatched_detection_indices == (0,)

    confirmed = update(tracker, 2, person())
    assert confirmed.observations[0].tracker_id == observation.tracker_id
    assert confirmed.lifecycle_transitions == (
        TrackLifecycleTransition(
            observation.tracker_id,
            TrackState.TENTATIVE,
            TrackState.TRACKED,
        ),
    )


def test_tentative_removed_without_confirmation(tracker):
    update(tracker, 0)
    tentative = update(tracker, 1, person())
    track_id = tentative.observations[0].tracker_id

    removed = update(tracker, 2)
    assert removed.get_observation(track_id).state == TrackState.REMOVED
    assert removed.lifecycle_transitions == (
        TrackLifecycleTransition(
            track_id, TrackState.TENTATIVE, TrackState.REMOVED,
        ),
    )

    assert update(tracker, 3).observations == ()


def test_filtered_frame_ages_track(tracker):
    first = update(tracker, 0, person())
    track_id = first.observations[0].tracker_id

    value = update(
        tracker, 1,
        person(class_id=2, name="car"),
    )

    assert value.get_observation(track_id).state == TrackState.LOST
    assert value.input_detection_count == 1
    assert value.unmatched_detection_indices == (0,)


def test_mixed_active_and_lost(tracker):
    first = update(tracker, 0, person(), person(180))
    left = first.observations[0].tracker_id
    right = first.observations[1].tracker_id

    value = update(tracker, 1, person(180))

    assert value.get_observation(left).state == TrackState.LOST
    assert value.get_observation(right).state == TrackState.TRACKED
    assert value.matched_detection_count == 1
    assert value.unobserved_count == 1


def test_reset_discards_previous_lifecycle(tracker):
    first = update(tracker, 0, person())
    update(tracker, 1)

    tracker.reset()
    assert tracker.tracking_session_id != first.tracking_session_id

    value = update(tracker, 0)
    assert value.observations == ()
    assert value.lifecycle_transitions == ()

    second = update(tracker, 1, person())
    assert second.observations[0].tracker_id == 1
    assert second.lifecycle_transitions[0].previous_state is None


def test_transitions_match_current_observations(tracker):
    value = update(tracker, 0, person())

    with pytest.raises(ValueError):
        replace(value, lifecycle_transitions=(
            TrackLifecycleTransition(
                999, None, TrackState.TRACKED,
            ),
        ))


@pytest.mark.parametrize("config", [ByteTrackConfig, BoTSortConfig])
@pytest.mark.parametrize("invalid", [1, 0, None, "true", []])
def test_config_boolean_validation(config, invalid):
    with pytest.raises(TrackerConfigurationError):
        config(emit_lifecycle=invalid)


@pytest.mark.parametrize(
    "previous,current",
    [
        (None, TrackState.LOST),
        (None, TrackState.REMOVED),
        (TrackState.TRACKED, TrackState.TRACKED),
        (TrackState.LOST, TrackState.TENTATIVE),
        (TrackState.REMOVED, TrackState.TRACKED),
        (TrackState.REMOVED, TrackState.LOST),
    ],
)
def test_invalid_transitions(previous, current):
    with pytest.raises(ValueError):
        TrackLifecycleTransition(1, previous, current)


@pytest.mark.parametrize("kind", ["bytetrack", "botsort"])
def test_legacy_default_remains_confirmed_only(kind):
    if kind == "bytetrack":
        tracker = ByteTrackTracker()
    else:
        tracker = BoTSortTracker(
            BoTSortConfig(gmc_method="none")
        )

    with tracker:
        first = update(tracker, 0, person())
        assert first.lifecycle_transitions is None

        empty = update(tracker, 1)
        assert empty.observations == ()
        assert empty.lifecycle_transitions is None
