"""Contract tests using a deterministic fake tracker (no tracking algorithm)."""

from dataclasses import replace
from uuid import UUID

import numpy as np
import pytest

from src.detection import BoundingBox, Detection, DetectionResult, FrameInput
from src.tracking import (
    TrackerInterface, normalize_tracking_input,
    ObservationSource, TrackObservation, TrackState, TrackingInput, TrackingResult,
    InvalidTrackingInputError, InvalidTrackingResultError, MissingTrackingImageError,
    TrackerClosedError, TrackerConfigurationError, TrackerInitializationError,
    TrackerResetError, TrackerResetRequiredError, TrackerResourceError, TrackingUpdateError,
)


A = BoundingBox(10, 10, 20, 20)
B = BoundingBox(30, 30, 50, 50)


def detections(*objects, index=2, timestamp=.2, width=100, height=100):
    return DetectionResult(index, timestamp, width, height, objects, "example-detector", 4.0)


def person(box=A, confidence=.9):
    return Detection(box, 0, "person", confidence)


def image_frame(index=2, timestamp=.2, shape=(100, 100, 3)):
    return FrameInput(index, timestamp, np.zeros(shape, dtype=np.uint8))


class FakeTracker(TrackerInterface):
    """Contract double, deliberately not an actual matching/tracking algorithm."""

    def __init__(self, *, requires_image=False):
        super().__init__()
        self._name = "fake-tracker"
        self._requires_image = requires_image
        self.calls = []
        self.reset_calls = 0
        self.close_calls = 0
        self.update_failure = None
        self.reset_failure = None
        self.close_failure = None
        self.transform_result = None

    @property
    def tracker_name(self):
        return self._name

    @property
    def requires_image(self):
        return self._requires_image

    def _update(self, tracking_input):
        self.calls.append(tracking_input)
        if self.update_failure is not None:
            raise self.update_failure
        frame = tracking_input.detection_result
        observations = [
            TrackObservation.from_detection(i + 1, detection, i)
            for i, detection in enumerate(frame.detections)
        ]
        output = TrackingResult.from_detection_result(
            frame, tracker_name=self.tracker_name,
            tracking_session_id=self.tracking_session_id,
            observations=observations, processing_time_ms=1.0,
        )
        return output if self.transform_result is None else self.transform_result(output)

    def _reset(self):
        self.reset_calls += 1
        if self.reset_failure is not None:
            raise self.reset_failure
        self.calls.clear()

    def _close(self):
        self.close_calls += 1
        if self.close_failure is not None:
            raise self.close_failure


@pytest.fixture
def tracker():
    return FakeTracker()


def test_abstract_interface_is_not_instantiable():
    with pytest.raises(TypeError):
        TrackerInterface()


@pytest.mark.parametrize("missing", ["tracker_name", "_update", "_reset"])
def test_required_hooks_are_abstract(missing):
    members = {
        "tracker_name": property(lambda self: "demo"),
        "_update": lambda self, item: None,
        "_reset": lambda self: None,
    }
    del members[missing]
    incomplete = type("IncompleteTracker", (TrackerInterface,), members)
    with pytest.raises(TypeError):
        incomplete()


def test_default_image_requirement_and_cleanup_hook():
    class MinimalTracker(TrackerInterface):
        @property
        def tracker_name(self):
            return "minimal"

        def _update(self, tracking_input):
            return TrackingResult.from_detection_result(
                tracking_input.detection_result, tracker_name=self.tracker_name,
                tracking_session_id=self.tracking_session_id, observations=(), processing_time_ms=0,
            )

        def _reset(self):
            pass

    tracker = MinimalTracker()
    assert tracker.requires_image is False
    assert tracker.update(detections()).observation_count == 0
    assert tracker.close() is None and tracker.is_closed


def test_new_session_tokens_are_unique(tracker):
    other = FakeTracker()
    assert UUID(tracker.tracking_session_id).version == 4
    assert tracker.tracking_session_id != other.tracking_session_id
    assert not tracker.is_closed and not tracker.needs_reset


def test_normalization_accepts_raw_detection_result():
    det = detections(person())
    item = normalize_tracking_input(det)
    assert isinstance(item, TrackingInput)
    assert item.detection_result is det and item.frame is None


def test_normalization_accepts_raw_detection_result_and_frame():
    det = detections(person())
    frame = image_frame()
    item = normalize_tracking_input(det, frame=frame)
    assert item.detection_result is det and item.frame is frame
    assert item.frame.image is frame.image and item.has_image


def test_normalization_accepts_wrapped_input():
    item = TrackingInput(detections(person()), image_frame())
    actual = normalize_tracking_input(item)
    assert actual.detection_result is item.detection_result and actual.frame is item.frame


def test_ambiguous_wrapped_input_rejected():
    wrapped = TrackingInput(detections(), image_frame())
    with pytest.raises(InvalidTrackingInputError, match="separate frame"):
        normalize_tracking_input(wrapped, frame=image_frame())


@pytest.mark.parametrize("invalid", [None, [], {}, object(), "frame"])
def test_invalid_input_rejected_before_backend(tracker, invalid):
    with pytest.raises(InvalidTrackingInputError):
        tracker.update(invalid)
    assert not tracker.calls and not tracker.needs_reset


@pytest.mark.parametrize("frame", [
    object(), image_frame(index=1), image_frame(timestamp=.3),
    image_frame(shape=(99, 100, 3)), image_frame(shape=(100, 99, 3)),
])
def test_invalid_frame_rejected_before_backend(tracker, frame):
    with pytest.raises(InvalidTrackingInputError):
        tracker.update(detections(person()), frame=frame)
    assert not tracker.calls and not tracker.needs_reset


def test_mutated_image_is_revalidated():
    frame = image_frame()
    wrapped = TrackingInput(detections(), frame)
    frame.image.shape = (10000, 3)
    with pytest.raises(InvalidTrackingInputError):
        normalize_tracking_input(wrapped)


def test_update_preserves_all_original_metadata(tracker):
    det = detections(person(), person(B, .6), index=11, timestamp=.431)
    r = tracker.update(det)
    assert tracker.calls[0].detection_result is det
    assert r.frame_index == 11 and r.timestamp == .431
    assert r.frame_width == r.frame_height == 100
    assert r.detection_model_name == det.model_name
    assert r.tracking_session_id == tracker.tracking_session_id
    assert r.tracker_name == tracker.tracker_name
    assert r.processing_time_ms == 1
    assert r.matched_detection_count == 2 and r.unmatched_detection_count == 0
    assert [o.detection_confidence for o in r.observations] == [.9, .6]
    assert all(o.tracking_confidence is None for o in r.observations)
    assert r.validate_against(det) is None


def test_consecutive_updates_share_session_token(tracker):
    first = tracker.update(detections(person(), index=0, timestamp=0))
    second = tracker.update(detections(person(), index=1, timestamp=.1))
    assert first.tracking_session_id == second.tracking_session_id == tracker.tracking_session_id


def test_empty_frame_is_forwarded_to_backend(tracker):
    det = detections()
    r = tracker.update(det)
    assert tracker.calls[0].detection_result is det
    assert r.input_detection_count == 0 and not r.has_observations


def test_zero_detections_can_return_predicted_track(tracker):
    det = detections()
    prediction = TrackObservation(8, 0, "person", A, ObservationSource.PREDICTED, TrackState.LOST)
    tracker.transform_result = lambda r: replace(r, observations=(prediction,))
    result = tracker.update(det)
    assert result.predicted_count == 1 and result.input_detection_count == 0


def test_image_requiring_tracker_rejects_missing_image():
    tracker = FakeTracker(requires_image=True)
    with pytest.raises(MissingTrackingImageError):
        tracker.update(detections(person()))
    assert not tracker.calls and not tracker.needs_reset
    frame = image_frame()
    r = tracker.update(detections(person()), frame=frame)
    assert r.observation_count == 1 and tracker.calls[0].frame is frame


def test_image_requiring_tracker_also_needs_image_for_empty_frame():
    tracker = FakeTracker(requires_image=True)
    with pytest.raises(MissingTrackingImageError):
        tracker.update(detections())
    wrapped = TrackingInput(detections(), image_frame())
    assert tracker.update(wrapped).input_detection_count == 0
    assert len(tracker.calls) == 1


@pytest.mark.parametrize("name", ["", " ", " padded ", "x" * 101, "bad\x00name", None, 7])
def test_invalid_tracker_name_rejected_before_backend(tracker, name):
    tracker._name = name
    with pytest.raises(TrackerConfigurationError):
        tracker.update(detections())
    assert not tracker.calls and not tracker.needs_reset


@pytest.mark.parametrize("value", [1, None, "true", [], object()])
def test_invalid_capability_type(tracker, value):
    tracker._requires_image = value
    with pytest.raises(TrackerConfigurationError):
        tracker.update(detections())
    assert not tracker.calls and not tracker.needs_reset


def test_capability_property_failure_wrapped():
    class BrokenCapability(FakeTracker):
        @property
        def requires_image(self):
            raise RuntimeError("capability unavailable")

    tracker = BrokenCapability()
    with pytest.raises(TrackerConfigurationError) as caught:
        tracker.update(detections())
    assert isinstance(caught.value.__cause__, RuntimeError)
    assert not tracker.calls and not tracker.needs_reset


def test_missing_base_initialization_is_explicit_error():
    class MissingSuper(FakeTracker):
        def __init__(self):
            pass

    tracker = MissingSuper()
    with pytest.raises(TrackerInitializationError, match="super"):
        tracker.update(detections())
    with pytest.raises(TrackerInitializationError):
        _ = tracker.tracking_session_id


def test_update_wraps_unexpected_backend_exception_and_blocks_next_update(tracker):
    original = RuntimeError("backend state damaged")
    tracker.update_failure = original
    token = tracker.tracking_session_id
    with pytest.raises(TrackingUpdateError) as caught:
        tracker.update(detections(person()))
    assert caught.value.__cause__ is original
    assert tracker.needs_reset and tracker.tracking_session_id == token
    tracker.update_failure = None
    with pytest.raises(TrackerResetRequiredError):
        tracker.update(detections())
    assert len(tracker.calls) == 1


def test_update_preserves_typed_backend_error(tracker):
    original = TrackerInitializationError("backend initialization failed")
    tracker.update_failure = original
    with pytest.raises(TrackerInitializationError) as caught:
        tracker.update(detections())
    assert caught.value is original and tracker.needs_reset


def test_update_interruption_propagates_and_requires_reset(tracker):
    tracker.update_failure = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        tracker.update(detections())
    assert tracker.needs_reset


@pytest.mark.parametrize("changes", [
    {"frame_index": 3}, {"timestamp": .5}, {"frame_width": 101}, {"frame_height": 101},
    {"detection_model_name": "wrong-model"}, {"input_detection_count": 2},
    {"tracker_name": "other-tracker"}, {"tracking_session_id": "other-session"},
])
def test_output_mismatch_rejected_and_blocks_updates(tracker, changes):
    tracker.transform_result = lambda r: replace(r, **changes)
    with pytest.raises(InvalidTrackingResultError):
        tracker.update(detections(person()))
    assert tracker.needs_reset
    assert len(tracker.calls) == 1
    with pytest.raises(TrackerResetRequiredError):
        tracker.update(detections(person()))


@pytest.mark.parametrize("change", [{"class_id": 1}, {"class_name": "wrong"}, {"detection_confidence": .1}])
def test_wrong_associated_detection_evidence_rejected(tracker, change):
    tracker.transform_result = lambda r: replace(r, observations=(replace(r.observations[0], **change),))
    with pytest.raises(InvalidTrackingResultError, match="differs from the original"):
        tracker.update(detections(person()))
    assert tracker.needs_reset


@pytest.mark.parametrize("value", [None, {}, [], "invalid", detections()])
def test_wrong_output_type_rejected(tracker, value):
    tracker.transform_result = lambda _: value
    with pytest.raises(InvalidTrackingResultError, match="TrackingResult"):
        tracker.update(detections())
    assert tracker.needs_reset


def test_successful_reset_clears_state_and_rotates_session(tracker):
    before = tracker.update(detections(person()))
    token = before.tracking_session_id
    assert tracker.reset() is None
    assert tracker.reset_calls == 1 and not tracker.calls and not tracker.needs_reset
    assert tracker.tracking_session_id != token
    after = tracker.update(detections(person()))
    assert after.tracking_session_id == tracker.tracking_session_id
    assert before.observations[0].tracker_id == after.observations[0].tracker_id
    assert before.tracking_session_id != after.tracking_session_id


def test_reset_recovers_failed_update(tracker):
    old_token = tracker.tracking_session_id
    tracker.update_failure = RuntimeError()
    with pytest.raises(TrackingUpdateError):
        tracker.update(detections())
    tracker.update_failure = None
    tracker.reset()
    assert not tracker.needs_reset and tracker.tracking_session_id != old_token
    assert tracker.update(detections()).frame_index == 2


def test_reset_failure_blocks_updates_and_preserves_old_token(tracker):
    original = RuntimeError("reset failed")
    old_token = tracker.tracking_session_id
    tracker.reset_failure = original
    with pytest.raises(TrackerResetError) as caught:
        tracker.reset()
    assert caught.value.__cause__ is original
    assert tracker.tracking_session_id == old_token and tracker.needs_reset
    with pytest.raises(TrackerResetRequiredError):
        tracker.update(detections())
    tracker.reset_failure = None
    tracker.reset()
    assert tracker.reset_calls == 2 and not tracker.needs_reset
    assert tracker.tracking_session_id != old_token


def test_typed_reset_error_preserved(tracker):
    original = TrackerResetError("typed failure")
    tracker.reset_failure = original
    with pytest.raises(TrackerResetError) as caught:
        tracker.reset()
    assert caught.value is original and tracker.needs_reset


def test_reset_interruption_needs_reset(tracker):
    token = tracker.tracking_session_id
    tracker.reset_failure = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        tracker.reset()
    assert tracker.needs_reset and tracker.tracking_session_id == token


def test_close_is_idempotent_and_operations_rejected_after_close(tracker):
    tracker.close()
    tracker.close()
    assert tracker.close_calls == 1 and tracker.is_closed
    with pytest.raises(TrackerClosedError):
        tracker.update(detections())
    with pytest.raises(TrackerClosedError):
        tracker.reset()
    with pytest.raises(TrackerClosedError):
        with tracker:
            pass
    assert not tracker.calls and tracker.reset_calls == 0


def test_close_permitted_after_failed_update(tracker):
    tracker.update_failure = RuntimeError()
    with pytest.raises(TrackingUpdateError):
        tracker.update(detections())
    tracker.close()
    assert tracker.is_closed and tracker.close_calls == 1


def test_cleanup_failure_wrapped_closed_instance_unusable(tracker):
    original = RuntimeError("resource unavailable")
    tracker.close_failure = original
    with pytest.raises(TrackerResourceError) as caught:
        tracker.close()
    assert caught.value.__cause__ is original
    assert tracker.is_closed and tracker.close_calls == 1
    tracker.close()
    assert tracker.close_calls == 1
    with pytest.raises(TrackerClosedError):
        tracker.update(detections())


def test_typed_cleanup_error_propagates(tracker):
    original = TrackerResourceError("typed cleanup")
    tracker.close_failure = original
    with pytest.raises(TrackerResourceError) as caught:
        tracker.close()
    assert caught.value is original and tracker.is_closed


def test_context_manager_closes_after_success(tracker):
    with tracker as active:
        assert active is tracker
        active.update(detections())
    assert tracker.is_closed and tracker.close_calls == 1


def test_context_manager_closes_when_body_raises(tracker):
    original = RuntimeError("body failed")
    with pytest.raises(RuntimeError) as caught:
        with tracker:
            raise original
    assert caught.value is original and tracker.is_closed


def test_context_manager_keeps_body_error_when_cleanup_also_fails(tracker):
    tracker.close_failure = RuntimeError("cleanup failed")
    original = ValueError("primary")
    with pytest.raises(ValueError) as caught:
        with tracker:
            raise original
    assert caught.value is original and tracker.is_closed
    assert "Tracker cleanup also failed" in original.__notes__[0]


def test_context_manager_propagates_cleanup_failure_on_success(tracker):
    tracker.close_failure = RuntimeError("cleanup failed")
    with pytest.raises(TrackerResourceError):
        with tracker:
            pass
    assert tracker.is_closed


def test_interface_does_not_invent_sequence_policy(tracker):
    # Sequence/stride validation will live in TrackingService, not this
    # per-frame contract. No synthetic empty frames are inserted here.
    tracker.update(detections(index=10, timestamp=1.0))
    tracker.update(detections(index=12, timestamp=1.2))
    assert [call.frame_index for call in tracker.calls] == [10, 12]
