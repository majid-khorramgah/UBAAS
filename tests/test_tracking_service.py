"""Offline sequencing and integration tests; fakes are not tracker algorithms."""

from dataclasses import FrozenInstanceError, replace

import numpy as np
import pytest

from src.detection import (
    BoundingBox, Detection, DetectionInferenceError, DetectionResult,
    DetectionService, DetectorInterface, FrameInput, InvalidDetectionResultError,
)
from src.tracking import (
    InvalidTrackingInputError, InvalidTrackingResultError, MissingTrackingImageError,
    ObservationSource, TrackerClosedError, TrackerConfigurationError,
    TrackerInterface, TrackerResetError, TrackerResetRequiredError,
    TrackerResourceError, TrackerStateError, TrackingInput, TrackingProgress,
    TrackingResult, TrackingSequenceError, TrackingService, TrackingUpdateError,
    TrackObservation, TrackState,
)


PERSON = Detection(BoundingBox(1, 1, 4, 5), 0, "person", .8)


def result(index=0, timestamp=None, width=8, height=8, model="detector", items=(PERSON,)):
    return DetectionResult(index, index / 25 if timestamp is None else timestamp,
                           width, height, tuple(items), model, 1.0)


def frame(index=0, timestamp=None, shape=(8, 8, 3)):
    return FrameInput(index, index / 25 if timestamp is None else timestamp,
                      np.zeros(shape, dtype=np.uint8))


class FakeDetector(DetectorInterface):
    def __init__(self):
        self.name = "detector"
        self.calls = []
        self.failure = None
        self.close_calls = 0
        self.transform = lambda x: x

    @property
    def model_name(self):
        return self.name

    def detect(self, item):
        self.calls.append(item)
        if self.failure:
            raise self.failure
        return self.transform(result(item.frame_index, item.timestamp,
                                     item.width, item.height, self.name))

    def close(self):
        self.close_calls += 1


class FakeTracker(TrackerInterface):
    def __init__(self, *, requires_image=False):
        super().__init__()
        self.image_required = requires_image
        self.calls = []
        self.reset_calls = 0
        self.close_calls = 0
        self.failure = None
        self.reset_failure = None
        self.close_failure = None
        self.transform = lambda x: x
        self.extra = ()

    @property
    def tracker_name(self):
        return "fake"

    @property
    def requires_image(self):
        return self.image_required

    def _update(self, item):
        self.calls.append(item)
        if self.failure:
            raise self.failure
        rows = [TrackObservation.from_detection(i + 1, detection, i)
                for i, detection in enumerate(item.detection_result.detections)]
        return self.transform(TrackingResult.from_detection_result(
            item.detection_result, tracker_name=self.tracker_name,
            tracking_session_id=self.tracking_session_id,
            observations=tuple(rows) + self.extra, processing_time_ms=1.0,
        ))

    def _reset(self):
        self.reset_calls += 1
        if self.reset_failure:
            raise self.reset_failure
        self.calls.clear()

    def _close(self):
        self.close_calls += 1
        if self.close_failure:
            raise self.close_failure


@pytest.fixture
def components():
    tracker = FakeTracker()
    detector = FakeDetector()
    detection = DetectionService(detector)
    service = TrackingService(tracker, detector=detection)
    return service, tracker, detection, detector


@pytest.mark.parametrize("value", [0, -1, True, 1.1, "1", None, 2**63])
def test_bad_stride_does_not_adopt_tracker(value):
    tracker = FakeTracker()
    with pytest.raises(TrackerConfigurationError):
        TrackingService(tracker, frame_step=value)
    assert tracker.reset_calls == 0


@pytest.mark.parametrize("value", [None, object(), FakeDetector()])
def test_bad_tracker(value):
    with pytest.raises(TrackerConfigurationError):
        TrackingService(value)


def test_closed_tracker_rejected():
    tracker = FakeTracker()
    tracker.close()
    with pytest.raises(TrackerClosedError):
        TrackingService(tracker)


@pytest.mark.parametrize("bad_detector", [object(), FakeDetector()])
def test_invalid_detector_rejected_before_reset(bad_detector):
    tracker = FakeTracker()
    with pytest.raises(TrackerConfigurationError):
        TrackingService(tracker, detector=bad_detector)
    assert tracker.reset_calls == 0


def test_closed_detector_rejected_before_reset():
    tracker = FakeTracker()
    detection = DetectionService(FakeDetector())
    detection.close()
    with pytest.raises(TrackerConfigurationError):
        TrackingService(tracker, detector=detection)
    assert tracker.reset_calls == 0


def test_initial_adoption_resets_previous_backend_state():
    tracker = FakeTracker()
    token = tracker.tracking_session_id
    tracker.update(result(2))
    service = TrackingService(tracker)
    assert tracker.reset_calls == 1 and not tracker.calls
    assert service.tracking_session_id != token
    assert service.tracking_session_id == tracker.tracking_session_id
    assert service.progress == TrackingProgress(service.tracking_session_id, 1)


def test_failed_initial_reset_does_not_close_caller_resources():
    tracker = FakeTracker()
    tracker.reset_failure = RuntimeError("reset")
    token = tracker.tracking_session_id
    with pytest.raises(TrackerResetError):
        TrackingService(tracker)
    assert tracker.needs_reset and not tracker.is_closed
    assert tracker.tracking_session_id == token


def test_progress_is_immutable_and_old_snapshot_is_stable(components):
    service, *_ = components
    before = service.progress
    service.update(result(7))
    with pytest.raises(FrozenInstanceError):
        before.processed_frames = 99
    assert before.processed_frames == 0 and before.next_frame_index is None
    assert service.progress.processed_frames == 1
    assert service.progress.first_frame_index == 7
    assert service.progress.last_frame_index == 7
    assert service.progress.next_frame_index == 8


def test_sequence_and_progress_preserve_true_empty_frames(components):
    service, tracker, *_ = components
    rows = [result(4), result(5, items=()), result(6, items=(PERSON, PERSON))]
    values = list(service.iter_results(rows))
    assert [r.frame_index for r in values] == [4, 5, 6]
    assert [x.detection_count for x in tracker.calls] == [1, 0, 2]
    assert all(r.tracking_session_id == service.tracking_session_id for r in values)
    p = service.progress
    assert (p.processed_frames, p.first_frame_index, p.last_frame_index, p.last_timestamp) == (3, 4, 6, 6 / 25)
    assert (p.frame_width, p.frame_height, p.detection_model_name) == (8, 8, "detector")
    assert (p.input_detections, p.matched_detections, p.unmatched_detections, p.observations) == (3, 3, 0, 3)


def test_progress_counts_predicted_and_unobserved_not_unique_ids(components):
    service, tracker, *_ = components
    tracker.extra = (
        TrackObservation(8, 0, "person", PERSON.bbox, ObservationSource.PREDICTED, TrackState.LOST),
        TrackObservation(9, 0, "person", None, ObservationSource.UNOBSERVED, TrackState.REMOVED),
    )
    service.update(result(0))
    service.update(result(1, items=()))
    p = service.progress
    assert (p.observations, p.predicted_observations, p.unobserved_observations) == (5, 2, 2)
    assert p.matched_detections == 1


def test_unmatched_detections(components):
    service, tracker, *_ = components
    tracker.transform = lambda value: replace(value, observations=())
    service.update(result(0))
    assert service.progress.input_detections == 1
    assert service.progress.unmatched_detections == 1


@pytest.mark.parametrize("bad", [
    result(1), result(0), result(3), result(2, timestamp=.04),
    result(2, timestamp=.01), result(2, width=9), result(2, height=9),
    result(2, model="other"),
])
def test_rejected_sequence_is_recoverable_without_reset(components, bad):
    service, tracker, *_ = components
    service.update(result(1))
    snapshot = service.progress
    with pytest.raises(TrackingSequenceError):
        service.update(bad)
    assert service.progress is snapshot
    assert len(tracker.calls) == 1 and not service.needs_reset
    service.update(result(2))
    assert service.progress.processed_frames == 2


def test_explicit_fixed_stride_preserves_index_and_time():
    tracker = FakeTracker()
    service = TrackingService(tracker, frame_step=3)
    service.update(result(14))
    with pytest.raises(TrackingSequenceError):
        service.update(result(15))
    with pytest.raises(TrackingSequenceError):
        service.update(result(20))
    r = service.update(result(17))
    assert r.frame_index == 17 and r.timestamp == 17 / 25
    assert service.progress.next_frame_index == 20
    service.reset()
    assert service.progress.frame_step == 3 and service.progress.next_frame_index is None


def test_variable_timestamp_spacing_allowed(components):
    service, *_ = components
    for i, t in enumerate([0.0, 0.001, 12.5]):
        service.update(result(i, timestamp=t))
    assert service.progress.last_timestamp == 12.5


@pytest.mark.parametrize("bad", [
    result(2**63), result(0, width=2**31), result(0, height=2**31),
    result(0, model="x"*256), result(0, model="a\x00b"),
])
def test_invalid_domain_metadata_is_rejected_before_backend(components, bad):
    service, tracker, *_ = components
    with pytest.raises(InvalidTrackingInputError):
        service.update(bad)
    assert not tracker.calls and not service.needs_reset


@pytest.mark.parametrize("form", ["separate", "wrapped", "raw"])
def test_matching_pixels_reach_backend_unchanged(components, form):
    service, tracker, _, detector = components
    tracker.image_required = True
    image = frame(3)
    evidence = result(3)
    if form == "separate":
        output = service.update(evidence, frame=image)
    elif form == "wrapped":
        output = service.update(TrackingInput(evidence, image))
    else:
        output = service.process_frame(image)
    assert tracker.calls[0].frame is image
    assert tracker.calls[0].frame.image is image.image
    assert output.frame_index == 3
    assert len(detector.calls) == (form == "raw")


def test_missing_image_rejected_without_progress_even_if_empty(components):
    service, tracker, *_ = components
    tracker.image_required = True
    with pytest.raises(MissingTrackingImageError):
        service.update(result(items=()))
    assert not tracker.calls and not service.needs_reset
    service.update(result(items=()), frame=frame())
    assert service.progress.processed_frames == 1


@pytest.mark.parametrize("bad", [None, object(), frame()])
def test_update_rejects_non_detection_input(components, bad):
    service, tracker, *_ = components
    with pytest.raises(InvalidTrackingInputError):
        service.update(bad)
    assert not tracker.calls


def test_separate_frame_metadata_must_match(components):
    service, tracker, *_ = components
    with pytest.raises(InvalidTrackingInputError):
        service.update(result(), frame=frame(2))
    assert not tracker.calls


def test_ambiguous_frame_rejected(components):
    service, tracker, *_ = components
    with pytest.raises(InvalidTrackingInputError):
        service.update(TrackingInput(result(), frame()), frame=frame())
    assert not tracker.calls


def test_process_frame_without_detector():
    service = TrackingService(FakeTracker())
    with pytest.raises(TrackerConfigurationError):
        service.process_frame(frame())
    assert service.progress.processed_frames == 0
    service.update(result())


def test_detector_closed_after_adoption(components):
    service, tracker, detection, _ = components
    detection.close()
    with pytest.raises(TrackerConfigurationError):
        service.process_frame(frame())
    assert not tracker.calls and not service.is_closed
    service.update(result())


@pytest.mark.parametrize("bad", [None, object(), result()])
def test_raw_frame_type_validation(components, bad):
    service, tracker, _, detector = components
    with pytest.raises(InvalidTrackingInputError):
        service.process_frame(bad)
    assert not detector.calls and not tracker.calls


def test_mutated_raw_buffer_is_rejected_before_detection(components):
    service, tracker, _, detector = components
    image = frame()
    image.image.shape = (192,)
    with pytest.raises(InvalidTrackingInputError):
        service.process_frame(image)
    assert not detector.calls and not tracker.calls


@pytest.mark.parametrize("bad", [frame(0), frame(2), frame(1, timestamp=0),
                                 frame(1, shape=(4, 8, 3))])
def test_raw_sequence_preflight_precedes_detector(components, bad):
    service, tracker, _, detector = components
    service.process_frame(frame())
    with pytest.raises(TrackingSequenceError):
        service.process_frame(bad)
    assert len(detector.calls) == len(tracker.calls) == 1


def test_changed_detector_name_preflight(components):
    service, tracker, _, detector = components
    service.process_frame(frame())
    detector.name = "other"
    with pytest.raises(TrackingSequenceError):
        service.process_frame(frame(1))
    assert len(detector.calls) == len(tracker.calls) == 1


def test_detection_failure_does_not_advance_tracker(components):
    service, tracker, _, detector = components
    service.process_frame(frame())
    previous = service.progress
    detector.failure = RuntimeError("inference")
    with pytest.raises(DetectionInferenceError) as err:
        service.process_frame(frame(1))
    assert err.value.__cause__ is detector.failure
    assert not service.needs_reset and service.progress is previous
    assert len(tracker.calls) == 1
    detector.failure = None
    service.process_frame(frame(1))
    assert service.progress.processed_frames == 2


def test_detector_bad_output_does_not_advance_tracker(components):
    service, tracker, _, detector = components
    detector.transform = lambda r: replace(r, frame_index=10)
    with pytest.raises(InvalidDetectionResultError):
        service.process_frame(frame())
    assert not tracker.calls and not service.needs_reset


def test_raw_empty_detection_frame_forwarded(components):
    service, tracker, _, detector = components
    detector.transform = lambda r: replace(r, detections=())
    service.process_frame(frame())
    assert tracker.calls[0].detection_count == 0
    assert service.progress.processed_frames == 1


@pytest.mark.parametrize("error,expected", [
    (RuntimeError("backend"), TrackingUpdateError),
    (KeyboardInterrupt(), KeyboardInterrupt),
    (SystemExit(), SystemExit),
])
def test_backend_failure_blocks_until_reset(components, error, expected):
    service, tracker, *_ = components
    service.update(result(1))
    before = service.progress
    tracker.failure = error
    with pytest.raises(expected):
        service.update(result(2))
    assert service.needs_reset and service.progress is before
    with pytest.raises(TrackerResetRequiredError):
        service.update(result(2))
    with pytest.raises(TrackerResetRequiredError):
        service.process_frame(frame(2))
    assert len(tracker.calls) == 2
    tracker.failure = None
    service.reset()
    assert not service.needs_reset and service.progress.processed_frames == 0
    assert before.tracking_session_id != service.tracking_session_id
    service.update(result(0))


def test_invalid_backend_result_blocks_reuse(components):
    service, tracker, *_ = components
    tracker.transform = lambda r: replace(r, frame_index=r.frame_index+1)
    with pytest.raises(InvalidTrackingResultError):
        service.update(result())
    assert service.progress.processed_frames == 0 and service.needs_reset


def test_failed_reset_keeps_snapshot_and_token(components):
    service, tracker, *_ = components
    service.update(result())
    before = service.progress
    tracker.reset_failure = RuntimeError("reset")
    with pytest.raises(TrackerResetError):
        service.reset()
    assert service.progress is before and service.needs_reset
    tracker.reset_failure = None
    service.reset()
    assert service.progress.processed_frames == 0 and not service.needs_reset


def test_external_reset_requires_service_reset(components):
    service, tracker, *_ = components
    service.update(result())
    before = service.progress
    tracker.reset()
    assert service.needs_reset and service.progress is before
    with pytest.raises(TrackerResetRequiredError):
        service.update(result(1))
    service.reset()
    service.update(result(5))
    assert service.progress.first_frame_index == 5


def test_reset_accepts_new_source_dimensions_and_model(components):
    service, *_ = components
    service.update(result(8))
    service.reset()
    service.update(result(0, width=10, height=12, model="other"))
    assert service.progress.detection_model_name == "other"


def test_iterator_laziness_and_prefix(components):
    service, _, _, detector = components
    requested = []
    def source():
        for i in range(3):
            requested.append(i)
            yield frame(i)
    iterator = service.iter_results(source())
    assert requested == [] and detector.calls == []
    assert next(iterator).frame_index == 0
    assert requested == [0]
    iterator.close()
    assert service.progress.processed_frames == 1
    service.process_frame(frame(1))


def test_iterator_mixed_inputs(components):
    service, _, _, detector = components
    values = list(service.iter_results([frame(), result(1), TrackingInput(result(2), frame(2))]))
    assert [r.frame_index for r in values] == [0, 1, 2]
    assert len(detector.calls) == 1


def test_iterator_stops_at_error_preserves_valid_prefix(components):
    service, tracker, *_ = components
    values = service.iter_results([result(), result(2), result(3)])
    assert next(values).frame_index == 0
    with pytest.raises(TrackingSequenceError):
        next(values)
    assert len(tracker.calls) == 1
    service.update(result(1))


def test_source_failure_keeps_successful_prefix(components):
    service, tracker, *_ = components
    def source():
        yield result()
        raise OSError("read")
    with pytest.raises(OSError):
        list(service.iter_results(source()))
    assert len(tracker.calls) == 1 and service.progress.processed_frames == 1
    assert not service.needs_reset


def test_empty_iterator_does_not_change_session(components):
    service, tracker, *_ = components
    before = service.progress
    assert list(service.iter_results([])) == []
    assert not tracker.calls and service.progress is before


@pytest.mark.parametrize("operation", ["update", "reset", "close"])
def test_reentrant_operation_rejected(components, operation):
    service, tracker, *_ = components
    def reenter(value):
        if operation == "update":
            service.update(result(1))
        else:
            getattr(service, operation)()
        return value
    tracker.transform = reenter
    with pytest.raises(TrackerStateError):
        service.update(result())
    assert service.needs_reset and service.progress.processed_frames == 0
    assert not service.is_closed


def test_close_owns_tracker_only_and_is_idempotent(components):
    service, tracker, detection, detector = components
    service.close()
    service.close()
    assert service.is_closed and tracker.is_closed
    assert tracker.close_calls == 1
    assert not detection.is_closed and detector.close_calls == 0


@pytest.mark.parametrize("operation", ["update", "process_frame", "reset", "enter"])
def test_closed_service_rejects_processing(components, operation):
    service, *_ = components
    service.close()
    with pytest.raises(TrackerClosedError):
        if operation == "update":
            service.update(result())
        elif operation == "process_frame":
            service.process_frame(frame())
        elif operation == "enter":
            service.__enter__()
        else:
            service.reset()


def test_externally_closed_tracker_blocks_service(components):
    service, tracker, *_ = components
    tracker.close()
    with pytest.raises(TrackerClosedError):
        service.update(result())
    service.close()
    assert tracker.close_calls == 1


def test_cleanup_failure_still_leaves_terminal_service(components):
    service, tracker, *_ = components
    tracker.close_failure = RuntimeError("close")
    with pytest.raises(TrackerResourceError):
        service.close()
    assert service.is_closed
    service.close()
    assert tracker.close_calls == 1


def test_context_manager_cleanup(components):
    service, tracker, detection, _ = components
    with service as current:
        assert current is service
        current.update(result())
    assert tracker.is_closed and not detection.is_closed


def test_context_preserves_primary_error(components):
    service, tracker, *_ = components
    tracker.close_failure = RuntimeError("close")
    with pytest.raises(ValueError) as err:
        with service:
            raise ValueError("primary")
    assert str(err.value) == "primary"
    assert any("cleanup" in note for note in err.value.__notes__)
    assert service.is_closed


@pytest.mark.parametrize("operation", ["reset", "update"])
def test_paused_iterator_rejects_interleaved_session_changes(components, operation):
    service, tracker, *_ = components
    source = service.iter_results([result(), result(1)])
    next(source)
    if operation == "reset":
        service.reset()
    else:
        service.update(result(1))
    snapshot = service.progress
    count = len(tracker.calls)
    with pytest.raises(TrackerStateError):
        next(source)
    assert service.progress is snapshot and len(tracker.calls) == count


def test_source_that_mutates_session_cannot_silently_mix_runs(components):
    service, tracker, *_ = components
    def source():
        service.reset()
        yield result()
    with pytest.raises(TrackerStateError):
        list(service.iter_results(source()))
    assert not tracker.calls


def test_closed_iterator_rejected_before_consuming_source(components):
    service, *_ = components
    service.close()
    requested = []
    def source():
        requested.append(1)
        yield result()
    with pytest.raises(TrackerClosedError):
        next(service.iter_results(source()))
    assert not requested


def test_real_yolo_detection_to_tracking_service():
    """Opt-in genuine detector, two frames, contract double downstream."""
    import os
    from pathlib import Path
    import cv2
    from src.detection import YOLODetector, YOLODetectorConfig

    weights = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weights:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS for genuine checkpoint inference.")
    assert Path(weights).is_file()
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None
        image = cv2.resize(image, (640, 480))
    else:
        image = np.zeros((480, 640, 3), dtype=np.uint8)
    detector = DetectionService(YOLODetector(YOLODetectorConfig(
        model_path=weights, device=os.environ.get("UBAAS_YOLO_DEVICE", "cpu"))))
    tracker = FakeTracker(requires_image=True)
    try:
        with TrackingService(tracker, detector=detector) as service:
            values = list(service.iter_results(
                FrameInput(i, i / 25, image.copy()) for i in range(2)))
            assert [r.frame_index for r in values] == [0, 1]
            assert [r.timestamp for r in values] == [0.0, .04]
            assert all(r.detection_model_name == detector.model_name for r in values)
            assert all(r.tracking_session_id == service.tracking_session_id for r in values)
            assert all(r.frame_width == 640 and r.frame_height == 480 for r in values)
            for value, input_item in zip(values, tracker.calls):
                value.validate_against(input_item.detection_result)
                assert input_item.has_image
            assert service.progress.processed_frames == 2
            assert service.progress.input_detections == sum(r.input_detection_count for r in values)
            if sample:
                assert service.progress.input_detections > 0
        assert not detector.is_closed
    finally:
        detector.close()
