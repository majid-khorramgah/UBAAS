"""Real ByteTrack on synthetic detections, plus adversarial adapter contracts."""
from dataclasses import replace
import os
from pathlib import Path
import sys

import numpy as np
import pytest

from src.detection import BoundingBox, Detection, DetectionResult, FrameInput
from src.tracking import (
    ByteTrackConfig, ByteTrackTracker, InvalidTrackingResultError,
    ObservationSource, TrackerClosedError, TrackerConfigurationError,
    TrackerInitializationError, TrackerResetRequiredError,
    TrackingService, TrackingUpdateError, TrackState, VisibilityStatus,
)


def person(x=20, y=20, confidence=.9, *, width=30, height=60, class_id=0, name="person"):
    return Detection(BoundingBox(x, y, x + width, y + height), class_id, name, confidence)


def result(index=0, *items, timestamp=None, width=320, height=240):
    return DetectionResult(index, index / 25 if timestamp is None else timestamp,
                           width, height, tuple(items), "detector", 1.2)


@pytest.fixture
def tracker():
    value = ByteTrackTracker()
    yield value
    value.close()


def test_construct_real_adapter(tracker):
    from ultralytics.trackers.byte_tracker import BYTETracker
    assert isinstance(tracker._backend, BYTETracker)
    assert tracker.backend_version
    assert tracker.tracker_name == "bytetrack" and not tracker.requires_image


def test_bad_config():
    with pytest.raises(TrackerConfigurationError):
        ByteTrackTracker({})


def test_missing_lap_gives_actionable_initialization_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "lap", None)
    with pytest.raises(TrackerInitializationError, match="requirements") as error:
        ByteTrackTracker()
    assert error.value.__cause__ is not None


def test_one_confirmed_track_preserves_evidence(tracker):
    d = person(confidence=.916543219)
    original = result(12, d, timestamp=3.123456789)
    value = tracker.update(original)
    assert value.frame_index == 12 and value.timestamp == original.timestamp
    assert value.frame_width == 320 and value.frame_height == 240
    assert value.detection_model_name == original.model_name
    assert value.tracking_session_id == tracker.tracking_session_id
    assert value.processing_time_ms >= 0
    assert value.input_detection_count == 1 and value.observation_count == 1
    o = value.observations[0]
    assert o.tracker_id == 1 and o.detection_index == 0
    assert o.class_name == d.class_name and o.class_id == d.class_id
    assert o.detection_confidence == d.confidence and o.tracking_confidence is None
    assert o.source == ObservationSource.DETECTION and o.state == TrackState.TRACKED
    assert o.visibility == VisibilityStatus.UNKNOWN
    assert o.bbox.to_xyxy() == pytest.approx(d.bbox.to_xyxy())


def test_motion_preserves_track_identity(tracker):
    ids = []
    for i in range(10):
        value = tracker.update(result(i, person(20 + i*2, 20+i)))
        ids.append(value.observations[0].tracker_id)
    assert len(set(ids)) == 1


def test_two_tracks_keep_ids_when_order_reverses(tracker):
    first = tracker.update(result(0, person(20), person(180)))
    second = tracker.update(result(1, person(181), person(21)))
    assert first.observation_count == second.observation_count == 2
    for o in first.observations:
        assert second.get_observation(o.tracker_id).detection_index == 1-o.detection_index


def test_class_filter_keeps_original_ordinals(tracker):
    first = tracker.update(result(0, person(150, class_id=2, name="car"), person(20)))
    assert first.input_detection_count == 2
    assert first.matched_detection_count == 1
    assert first.observations[0].detection_index == 1
    assert first.unmatched_detection_indices == (0,)
    next_ = tracker.update(result(1, person(21), person(150, class_id=2, name="car")))
    assert next_.observations[0].tracker_id == first.observations[0].tracker_id
    assert next_.observations[0].detection_index == 0


def test_custom_single_class():
    with ByteTrackTracker(ByteTrackConfig(class_id=2)) as tracker:
        value = tracker.update(result(0, person(20), person(180, class_id=2, name="custom")))
        assert value.observation_count == 1
        assert value.observations[0].detection_index == 1
        assert value.observations[0].class_name == "custom"


def test_low_score_cannot_create_new_track(tracker):
    value = tracker.update(result(0, person(confidence=.15)))
    assert value.observation_count == 0 and value.unmatched_detection_count == 1


def test_below_low_threshold_cannot_match(tracker):
    tracker.update(result(0, person()))
    value = tracker.update(result(1, person(confidence=.05)))
    assert value.observation_count == 0 and value.unmatched_detection_count == 1


def test_low_score_second_association_preserves_original_index_and_score(tracker):
    start = tracker.update(result(0, person(20), person(180)))
    low = person(21, confidence=.15123456)
    value = tracker.update(result(1, person(150, class_id=2, name="car"),
                                  person(181, confidence=.87), low))
    assert value.observation_count == 2
    left = value.get_observation(start.observations[0].tracker_id)
    assert left.detection_index == 2 and left.detection_confidence == low.confidence
    assert left.tracking_confidence is None
    assert value.unmatched_detection_indices == (0,)


def test_new_track_threshold_can_be_stricter_than_high():
    with ByteTrackTracker(ByteTrackConfig(new_track_thresh=.8)) as tracker:
        assert tracker.update(result(0, person(confidence=.7))).observation_count == 0


def test_empty_frames_advance_actual_backend(tracker):
    first = tracker.update(result(0, person()))
    for i in (1, 2):
        empty = tracker.update(result(i))
        assert empty.observations == ()
        assert empty.input_detection_count == 0
    assert tracker._backend.frame_id == 3
    recovered = tracker.update(result(3, person(21)))
    assert recovered.observations[0].tracker_id == first.observations[0].tracker_id


def test_only_filtered_detections_is_empty_backend_frame(tracker):
    tracker.update(result(0, person()))
    v = tracker.update(result(1, person(class_id=3, name="motorcycle")))
    assert not v.observations and v.input_detection_count == 1
    assert tracker._backend.frame_id == 2


def test_empty_initial_frame_and_tentative_confirmation(tracker):
    assert tracker.update(result(0)).observation_count == 0
    first = tracker.update(result(1, person()))
    assert first.observation_count == 0   # later-born unconfirmed track
    confirmed = tracker.update(result(2, person(21)))
    assert confirmed.observation_count == 1


def test_old_track_not_reused_after_long_absence():
    with ByteTrackTracker(ByteTrackConfig(track_buffer=2)) as tracker:
        first_id = tracker.update(result(0, person())).observations[0].tracker_id
        for i in range(1, 8):
            assert not tracker.update(result(i)).observations
        tracker.update(result(8, person()))
        final = tracker.update(result(9, person(21)))
        assert final.observation_count == 1
        assert final.observations[0].tracker_id != first_id


def test_reset_rotates_session_and_restarts_ids(tracker):
    first = tracker.update(result(0, person(), person(180)))
    tracker.reset()
    assert tracker.tracking_session_id != first.tracking_session_id
    second = tracker.update(result(40, person(100)))
    assert second.observations[0].tracker_id == 1
    assert tracker._backend.frame_id == 1


def test_instances_remain_independent_when_other_tracker_resets():
    with ByteTrackTracker() as a, ByteTrackTracker() as b:
        first = a.update(result(0, person(20)))
        a_id = first.observations[0].tracker_id
        other = b.update(result(0, person(80)))
        b.reset()
        b.update(result(0, person(100)))
        # A must allocate a second local ID after B's reset, not collide.
        a.update(result(1, person(21), person(180)))
        updated = a.update(result(2, person(22), person(181)))
        assert updated.observation_count == 2
        assert updated.get_observation(a_id).detection_index == 0
        assert set(o.tracker_id for o in updated.observations) == {1, 2}
        assert first.tracking_session_id != other.tracking_session_id


def test_optional_image_is_not_required_or_modified(tracker):
    image = np.zeros((240, 320, 3), dtype=np.uint8)
    frame = FrameInput(0, 0, image)
    original = result(0, person())
    value = tracker.update(original, frame=frame)
    assert value.observation_count == 1 and not image.any()
    assert original.detections[0].bbox == person().bbox


def test_service_integration_handles_sampled_indices_and_empty():
    with TrackingService(ByteTrackTracker(), frame_step=2) as service:
        first, blank, last = list(service.iter_results([
            result(10, person()), result(12), result(14, person(21)),
        ]))
        assert [x.frame_index for x in (first, blank, last)] == [10, 12, 14]
        assert [x.timestamp for x in (first, blank, last)] == [10/25, 12/25, 14/25]
        assert last.observations[0].tracker_id == first.observations[0].tracker_id
        assert service.progress.processed_frames == 3 and service.progress.matched_detections == 2


def test_close_terminal(tracker):
    tracker.close()
    tracker.close()
    assert tracker.is_closed
    with pytest.raises(TrackerClosedError):
        tracker.update(result(0))
    with pytest.raises(TrackerClosedError):
        tracker.reset()


def row(*, coordinates=(20., 20., 50., 80.), track_id=1, score=.9, cls=0, index=0):
    return np.array([*coordinates, track_id, score, cls, index], dtype=np.float64)


@pytest.mark.parametrize("rows", [
    None, [], np.array([1.]), np.empty((0, 9)), np.ones((1, 9)),
    np.ones((1, 7)), np.ones((1, 8), dtype=complex), np.full((1, 8), np.nan),
    np.array([row(track_id=0)]), np.array([row(track_id=-1)]),
    np.array([row(track_id=1.5)]), np.array([row(track_id=2**24)]),
    np.array([row(index=1)]), np.array([row(index=-1)]), np.array([row(index=.5)]),
    np.array([row(cls=1)]), np.array([row(cls=.5)]),
    np.array([row(score=.8)]), np.array([row(score=1.01)]), np.array([row(score=-.1)]),
    np.array([row(coordinates=(20, 20, 20, 80))]),
    np.array([row(coordinates=(400, 20, 450, 80))]),
    np.array([row(coordinates=(50, 20, 20, 80))]),
    np.array([row(), row()]),
    np.array([row(), row(track_id=2)]),
])
def test_malformed_backend_rows_fail_closed(tracker, monkeypatch, rows):
    monkeypatch.setattr(tracker._backend, "update", lambda _: rows)
    with pytest.raises(InvalidTrackingResultError):
        tracker.update(result(0, person()))
    assert tracker.needs_reset
    with pytest.raises(TrackerResetRequiredError):
        tracker.update(result(1, person()))


def test_duplicate_track_id_distinct_detections_rejected(tracker, monkeypatch):
    monkeypatch.setattr(tracker._backend, "update", lambda _: np.array([row(), row(index=1)]))
    with pytest.raises(InvalidTrackingResultError):
        tracker.update(result(0, person(), person(180)))


@pytest.mark.parametrize("shape", [(0,), (0, 8)])
def test_upstream_empty_shapes_supported(tracker, monkeypatch, shape):
    monkeypatch.setattr(tracker._backend, "update", lambda _: np.empty(shape))
    assert tracker.update(result(0)).observations == ()


def test_outside_estimate_clipped_preserving_evidence(tracker, monkeypatch):
    monkeypatch.setattr(tracker._backend, "update",
                        lambda _: np.array([row(coordinates=(-2, -3, 322, 243))]))
    value = tracker.update(result(0, person()))
    assert value.observations[0].bbox.to_xyxy() == (0, 0, 320, 240)
    assert value.observations[0].detection_confidence == .9


def test_backend_error_requires_reset_and_retains_cause(tracker, monkeypatch):
    original = tracker._backend.update
    def fail(_):
        raise RuntimeError("association failed")
    monkeypatch.setattr(tracker._backend, "update", fail)
    with pytest.raises(TrackingUpdateError) as error:
        tracker.update(result(0, person()))
    assert isinstance(error.value.__cause__, RuntimeError) and tracker.needs_reset
    monkeypatch.setattr(tracker._backend, "update", original)
    tracker.reset()
    assert tracker.update(result(0, person())).observation_count == 1


def test_backend_failure_preserves_service_progress(tracker, monkeypatch):
    with TrackingService(tracker) as service:
        service.update(result(0, person()))
        previous = service.progress
        monkeypatch.setattr(tracker._backend, "update", lambda _: np.ones((1, 4)))
        with pytest.raises(InvalidTrackingResultError):
            service.update(result(1, person()))
        assert service.progress is previous and service.needs_reset


def test_real_yolo_and_real_bytetrack():
    """Opt-in actual YOLO plus actual ByteTrack, ordered repeated source frames."""
    import cv2
    from src.detection import DetectionService, YOLODetector, YOLODetectorConfig
    weights = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weights:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS for genuine YOLO/ByteTrack integration.")
    assert Path(weights).is_file()
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None
        image = cv2.resize(image, (640, 480))
    else:
        image = np.zeros((480, 640, 3), dtype=np.uint8)
    detection = DetectionService(YOLODetector(YOLODetectorConfig(
        model_path=weights, device=os.environ.get("UBAAS_YOLO_DEVICE", "cpu"),
        confidence_threshold=.1,
    )))
    try:
        with TrackingService(ByteTrackTracker(), detector=detection) as service:
            values = list(service.iter_results(FrameInput(i, i/25, image.copy()) for i in range(3)))
            assert [v.frame_index for v in values] == [0, 1, 2]
            assert [v.timestamp for v in values] == [0, .04, .08]
            assert all(v.tracker_name == "bytetrack" for v in values)
            assert all(v.tracking_session_id == service.tracking_session_id for v in values)
            assert service.progress.processed_frames == 3
            if sample:
                assert service.progress.matched_detections > 0
                ids = [set(o.tracker_id for o in v.observations) for v in values]
                assert set.intersection(*ids)
    finally:
        detection.close()


def test_full_frame_ordinals_survive_confidence_subsets_with_equal_scores(tracker):
    # Older result-slicing APIs renumber each high/low subset from zero.
    # A rejected low-score detection can shift every following ordinal;
    # equal scores/classes cannot safely be used to reconstruct indices.
    value = tracker.update(result(0, person(20, confidence=.9),
                                  person(100, confidence=.05),
                                  person(180, confidence=.9)))
    assert value.matched_detection_count == 2
    assert {o.detection_index for o in value.observations} == {0, 2}
    assert value.unmatched_detection_indices == (1,)
    assert value.get_observation(2).bbox.x1 == pytest.approx(180)


def test_incompatible_lap_version_rejected_before_backend(monkeypatch):
    from src.tracking import bytetrack_tracker
    monkeypatch.setattr(bytetrack_tracker, "version", lambda _: "0.5.11")
    with pytest.raises(TrackerInitializationError) as error:
        ByteTrackTracker()
    assert "lap must satisfy" in str(error.value.__cause__)
