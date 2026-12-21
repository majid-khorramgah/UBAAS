"""Real BoT-SORT, real camera motion compensation and evidence contracts."""
import os
from pathlib import Path
import sys

import cv2
import numpy as np
import pytest

from src.detection import BoundingBox, Detection, DetectionResult, FrameInput
from src.tracking import (
    BoTSortConfig, BoTSortTracker, ByteTrackTracker, InvalidTrackingInputError,
    InvalidTrackingResultError, MissingTrackingImageError, ObservationSource,
    TrackerClosedError, TrackerConfigurationError, TrackerInitializationError,
    TrackerResetRequiredError, TrackingInput, TrackingService, TrackingUpdateError,
    TrackState, VisibilityStatus, create_tracker,
)


def person(x=20, y=40, confidence=.9, *, width=30, height=60, class_id=0, name="person"):
    return Detection(BoundingBox(x, y, x+width, y+height), class_id, name, confidence)


def result(index=0, *items, timestamp=None, width=320, height=240):
    return DetectionResult(index, index / 25 if timestamp is None else timestamp,
                           width, height, tuple(items), "detector", 1.0)


def source_frame(index=0, image=None, timestamp=None):
    if image is None:
        image = np.zeros((240, 320, 3), dtype=np.uint8)
    return FrameInput(index, index/25 if timestamp is None else timestamp, image)


@pytest.fixture
def fixed():
    with BoTSortTracker(BoTSortConfig(gmc_method="none")) as tracker:
        yield tracker


@pytest.fixture
def moving():
    with BoTSortTracker() as tracker:
        yield tracker


def test_actual_backend_and_gmc(moving):
    from ultralytics.trackers.bot_sort import BOTSORT
    assert isinstance(moving._backend, BOTSORT)
    assert moving.backend_version
    assert moving.tracker_name == "botsort" and moving.requires_image
    assert moving._backend.gmc.method == "sparseOptFlow"
    assert moving._backend.args.with_reid is False
    assert getattr(moving._backend, "encoder", None) is None


def test_gmc_disabled_backend(fixed):
    assert not fixed.requires_image
    assert fixed._backend.gmc.method is None


def test_invalid_config():
    with pytest.raises(TrackerConfigurationError):
        BoTSortTracker({})


def test_missing_lap(monkeypatch):
    monkeypatch.setitem(sys.modules, "lap", None)
    with pytest.raises(TrackerInitializationError, match="requirements") as error:
        BoTSortTracker()
    assert error.value.__cause__ is not None


def test_incompatible_lap(monkeypatch):
    from src.tracking import botsort_tracker
    monkeypatch.setattr(botsort_tracker, "version", lambda _: "0.5.11")
    with pytest.raises(TrackerInitializationError) as error:
        BoTSortTracker()
    assert "lap must satisfy" in str(error.value.__cause__)


def test_required_matching_frame_missing_before_backend(moving):
    with pytest.raises(MissingTrackingImageError):
        moving.update(result(0, person()))
    assert not moving.needs_reset and moving._backend.frame_id == 0


def test_empty_frame_requires_image_too(moving):
    with pytest.raises(MissingTrackingImageError):
        moving.update(result(0))
    assert moving._backend.frame_id == 0
    assert moving.update(result(0), frame=source_frame()).observations == ()
    assert moving._backend.frame_id == 1


@pytest.mark.parametrize("bad_frame", [source_frame(1), source_frame(timestamp=.2),
                                       source_frame(image=np.zeros((200,320,3), np.uint8))])
def test_mismatched_source_frame_rejected(moving, bad_frame):
    with pytest.raises(InvalidTrackingInputError):
        moving.update(result(0, person()), frame=bad_frame)
    assert not moving.needs_reset and moving._backend.frame_id == 0


@pytest.mark.parametrize("dtype", [np.float32, np.uint16, np.int32, bool])
def test_unsupported_gmc_pixel_range_fails_closed(moving, dtype):
    image = np.zeros((240,320,3), dtype=dtype)
    with pytest.raises(InvalidTrackingInputError, match="uint8"):
        moving.update(result(0, person()), frame=source_frame(image=image))
    assert moving._backend.frame_id == 0 and moving.needs_reset
    moving.reset()
    assert moving.update(result(0, person()), frame=source_frame()).observation_count == 1


def test_microscopic_frame_rejected(moving):
    with pytest.raises(InvalidTrackingInputError, match="at least"):
        moving.update(result(0, width=1, height=1),
                      frame=source_frame(image=np.zeros((1,1,3), np.uint8)))
    assert moving._backend.frame_id == 0


@pytest.mark.parametrize("layout", ["gray", "gray1", "bgr", "bgra", "strided"])
def test_gmc_handles_byte_pixels_privately(moving, monkeypatch, layout):
    rng = np.random.default_rng(42)
    if layout == "gray":
        image = rng.integers(0,256,(240,320),dtype=np.uint8)
    elif layout == "gray1":
        image = rng.integers(0,256,(240,320,1),dtype=np.uint8)
    elif layout == "bgra":
        image = rng.integers(0,256,(240,320,4),dtype=np.uint8)
    elif layout == "strided":
        image = rng.integers(0,256,(240,640,3),dtype=np.uint8)[:,::2]
    else:
        image = rng.integers(0,256,(240,320,3),dtype=np.uint8)
    before = image.copy()
    expected = moving._backend.update
    captured = []
    def capture(boxes, img=None):
        captured.append(img)
        assert img.dtype == np.uint8 and img.shape == (240,320,3)
        assert img.flags.c_contiguous
        assert not np.shares_memory(img, image)
        return expected(boxes, img=img)
    monkeypatch.setattr(moving._backend, "update", capture)
    value = moving.update(TrackingInput(result(0, person()), source_frame(image=image)))
    assert value.observation_count == 1 and np.array_equal(image, before)
    assert len(captured) == 1


def test_fixed_mode_does_not_pass_unused_pixels(fixed, monkeypatch):
    original = fixed._backend.update
    def capture(boxes, img=None):
        assert img is None
        return original(boxes, img=img)
    monkeypatch.setattr(fixed._backend, "update", capture)
    assert fixed.update(result(0, person()), frame=source_frame()).observation_count == 1


def test_original_metadata_and_evidence(fixed):
    d = person(confidence=.916543219)
    v = fixed.update(result(12, d, timestamp=.987654321))
    assert (v.frame_index, v.timestamp, v.frame_width, v.frame_height) == (12,.987654321,320,240)
    assert v.detection_model_name == "detector"
    assert v.tracker_name == "botsort" and v.tracking_session_id == fixed.tracking_session_id
    assert v.processing_time_ms >= 0
    o = v.observations[0]
    assert o.tracker_id == 1 and o.detection_index == 0
    assert o.source == ObservationSource.DETECTION and o.state == TrackState.TRACKED
    assert o.visibility == VisibilityStatus.UNKNOWN and o.tracking_confidence is None
    assert o.class_name == d.class_name and o.detection_confidence == d.confidence
    assert o.bbox.to_xyxy() == pytest.approx(d.bbox.to_xyxy())


def test_motion_and_reversed_detection_order(fixed):
    first = fixed.update(result(0, person(20), person(180)))
    for i in range(1,8):
        v = fixed.update(result(i, person(180+i), person(20+i)))
        assert v.observation_count == 2
        assert v.get_observation(first.observations[0].tracker_id).detection_index == 1
        assert v.get_observation(first.observations[1].tracker_id).detection_index == 0


def test_class_and_confidence_subsets_preserve_original_ordinals(fixed):
    v = fixed.update(result(0, person(20), person(100,confidence=.05),
                            person(150,class_id=2,name="car"), person(180)))
    assert {o.detection_index for o in v.observations} == {0,3}
    assert v.unmatched_detection_indices == (1,2)
    next_ = fixed.update(result(1, person(150,class_id=2,name="car"),
                                person(181,confidence=.87), person(21,confidence=.15)))
    left = next_.get_observation(v.observations[0].tracker_id)
    assert left.detection_index == 2 and left.detection_confidence == .15
    assert next_.unmatched_detection_indices == (0,)


def test_custom_class():
    with BoTSortTracker(BoTSortConfig(gmc_method="none",class_id=2)) as tracker:
        value = tracker.update(result(0, person(20), person(180,class_id=2,name="custom")))
        assert value.observation_count == 1 and value.observations[0].detection_index == 1


def test_empty_and_reactivation(fixed):
    first = fixed.update(result(0, person()))
    for i in (1,2):
        assert fixed.update(result(i)).observations == ()
    assert fixed._backend.frame_id == 3
    assert fixed.update(result(3, person(21))).observations[0].tracker_id == first.observations[0].tracker_id


def test_only_filtered_detections_is_true_backend_empty_frame(fixed):
    fixed.update(result(0, person()))
    v = fixed.update(result(1, person(class_id=2,name="car")))
    assert v.input_detection_count == 1 and not v.observations
    assert fixed._backend.frame_id == 2


def test_moving_camera_real_gmc_estimates_translation_and_preserves_id(moving, monkeypatch):
    # Deterministic textured background translated in image coordinates.
    # Record actual upstream warp; do not mock the camera-motion algorithm.
    rng = np.random.default_rng(314)
    base = rng.integers(0,256,(240,320,3),dtype=np.uint8)
    base = cv2.GaussianBlur(base, (3,3), 0)
    transform = np.float32([[1,0,12],[0,1,8]])
    shifted = cv2.warpAffine(base, transform, (320,240), borderMode=cv2.BORDER_REFLECT)
    warps = []
    original = moving._backend.gmc.apply
    def capture(*args, **kwargs):
        warp = original(*args, **kwargs)
        warps.append(warp.copy())
        return warp
    monkeypatch.setattr(moving._backend.gmc, "apply", capture)
    first = moving.update(result(0, person(80,80)), frame=source_frame(0,base))
    second = moving.update(result(1, person(92,88)), frame=source_frame(1,shifted))
    assert len(warps) == 2
    assert np.isfinite(warps[1]).all()
    assert warps[1][:,2] == pytest.approx([12,8], abs=3)
    assert second.observations[0].tracker_id == first.observations[0].tracker_id


def test_camera_history_advances_on_empty_and_clears_on_reset(moving, monkeypatch):
    images = [np.random.default_rng(i).integers(0,256,(240,320,3),dtype=np.uint8) for i in range(3)]
    calls = []
    original = moving._backend.gmc.apply
    def capture(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)
    monkeypatch.setattr(moving._backend.gmc, "apply", capture)
    moving.update(result(0, person()), frame=source_frame(0,images[0]))
    moving.update(result(1), frame=source_frame(1,images[1]))
    assert len(calls) == 2 and moving._backend.frame_id == 2
    previous = moving.tracking_session_id
    moving.reset()
    assert moving.tracking_session_id != previous
    assert moving._backend.gmc.prevFrame is None
    assert moving._backend.gmc.prevKeyPoints is None
    assert not moving._backend.gmc.initializedFirstFrame
    value = moving.update(result(20, person()), frame=source_frame(20,images[2]))
    assert value.observations[0].tracker_id == 1


def test_independent_algorithms_and_cross_reset():
    with ByteTrackTracker() as byte, BoTSortTracker(BoTSortConfig(gmc_method="none")) as bot:
        v1 = byte.update(result(0, person()))
        bot.update(result(0, person(80)))
        bot.reset()
        bot.update(result(0, person(100)))
        byte.update(result(1, person(21), person(180)))
        v2 = byte.update(result(2, person(22), person(181)))
        assert {o.tracker_id for o in v2.observations} == {1,2}
        assert v2.get_observation(v1.observations[0].tracker_id).detection_index == 0
        assert byte.tracking_session_id != bot.tracking_session_id


def test_independent_botsort_sessions(fixed):
    with BoTSortTracker(BoTSortConfig(gmc_method="none")) as second:
        fixed.update(result(0, person()))
        second.reset()
        second.update(result(0, person(100)))
        fixed.update(result(1, person(21), person(180)))
        v = fixed.update(result(2, person(22), person(181)))
        assert {o.tracker_id for o in v.observations} == {1,2}


@pytest.mark.parametrize("name", ["bytetrack", "botsort"])
def test_facade_accepts_same_evidence_with_different_tracker(name):
    cfg = BoTSortConfig(gmc_method="none") if name == "botsort" else None
    with TrackingService(create_tracker(name,cfg)) as service:
        first,last = list(service.iter_results([result(10,person()),result(11,person(21))]))
        assert first.tracker_name == last.tracker_name == name
        assert first.observations[0].tracker_id == last.observations[0].tracker_id
        assert service.progress.processed_frames == 2


def test_service_passes_wrapped_images_and_preserves_empty(moving):
    with TrackingService(moving) as service:
        v = list(service.iter_results([TrackingInput(result(i,*((person(),) if i!=1 else ())),
                                                    source_frame(i)) for i in range(3)]))
        assert [x.frame_index for x in v] == [0,1,2]
        assert v[1].observation_count == 0 and service.progress.processed_frames == 3


def test_service_missing_image_does_not_advance(moving):
    with TrackingService(moving) as service:
        with pytest.raises(MissingTrackingImageError):
            service.update(result(0,person()))
        assert service.progress.processed_frames == 0
        assert not service.needs_reset
        assert service.update(result(0,person()),frame=source_frame()).observation_count == 1


def row(*, xyxy=(20,40,50,100), tracker_id=1, score=.9, cls=0, idx=0):
    return np.array([*xyxy,tracker_id,score,cls,idx],dtype=float)


@pytest.mark.parametrize("rows", [
    None, [], np.empty((0,9)), np.ones((1,7)), np.ones((1,9)),
    np.full((1,8),np.nan), np.array([row(tracker_id=0)]),
    np.array([row(tracker_id=1.5)]), np.array([row(tracker_id=2**24)]),
    np.array([row(idx=-1)]), np.array([row(idx=1)]),
    np.array([row(score=.8)]), np.array([row(cls=1)]),
    np.array([row(xyxy=(400,20,450,50))]), np.array([row(),row()]),
])
def test_invalid_backend_rows_fail_closed(fixed, monkeypatch, rows):
    monkeypatch.setattr(fixed._backend,"update",lambda boxes,img=None: rows)
    with pytest.raises(InvalidTrackingResultError):
        fixed.update(result(0,person()))
    assert fixed.needs_reset
    with pytest.raises(TrackerResetRequiredError):
        fixed.update(result(1,person()))


def test_clip_valid_estimate(fixed, monkeypatch):
    monkeypatch.setattr(fixed._backend,"update",lambda boxes,img=None: np.array([row(xyxy=(-5,-2,321,242))]))
    value = fixed.update(result(0,person()))
    assert value.observations[0].bbox.to_xyxy() == (0,0,320,240)


def test_backend_error_requires_reset(fixed, monkeypatch):
    original = fixed._backend.update
    def fail(*args,**kwargs):
        raise RuntimeError("association failed")
    monkeypatch.setattr(fixed._backend,"update",fail)
    with pytest.raises(TrackingUpdateError) as error:
        fixed.update(result(0,person()))
    assert isinstance(error.value.__cause__,RuntimeError) and fixed.needs_reset
    monkeypatch.setattr(fixed._backend,"update",original)
    fixed.reset()
    assert fixed.update(result(0,person())).observation_count == 1


def test_close_releases_backend_and_terminal(moving):
    moving.close()
    moving.close()
    assert moving._backend is None and moving.is_closed
    with pytest.raises(TrackerClosedError):
        moving.update(result(0),frame=source_frame())
    with pytest.raises(TrackerClosedError):
        moving.reset()


def test_real_yolo_and_real_botsort():
    """Opt-in genuine YOLO/BoT-SORT with actual source images and GMC."""
    from src.detection import DetectionService, YOLODetector, YOLODetectorConfig
    weights = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weights:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS for genuine YOLO/BoT-SORT integration.")
    assert Path(weights).is_file()
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample,dtype=np.uint8),cv2.IMREAD_COLOR)
        assert image is not None
        image = cv2.resize(image,(640,480))
    else:
        image = np.zeros((480,640,3),dtype=np.uint8)
    detection = DetectionService(YOLODetector(YOLODetectorConfig(
        model_path=weights,device=os.environ.get("UBAAS_YOLO_DEVICE","cpu"), confidence_threshold=.1,
    )))
    try:
        with TrackingService(BoTSortTracker(),detector=detection) as service:
            values = list(service.iter_results(FrameInput(i,i/25,image.copy()) for i in range(3)))
            assert [v.frame_index for v in values] == [0,1,2]
            assert all(v.tracker_name == "botsort" and v.tracking_session_id == service.tracking_session_id for v in values)
            assert service.progress.processed_frames == 3
            if sample:
                assert service.progress.matched_detections > 0
                assert set.intersection(*(set(o.tracker_id for o in v.observations) for v in values))
    finally:
        detection.close()
