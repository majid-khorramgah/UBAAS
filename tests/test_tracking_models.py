"""Model-independent tracking contracts: no DB or tracker backend needed."""

from dataclasses import FrozenInstanceError, asdict, replace
import json

import numpy as np
import pytest

from src.detection import BoundingBox, Detection, DetectionResult, FrameInput
from src.tracking import (
    ObservationSource, TrackObservation, TrackState, TrackingInput,
    TrackingResult, VisibilityStatus,
)


A = BoundingBox(10, 20, 40, 80)
B = BoundingBox(50, 20, 100, 90)
C = BoundingBox(5, 5, 15, 15)


def detection(bbox=A, class_id=0, class_name="person", confidence=.9):
    return Detection(bbox, class_id, class_name, confidence)


def detected_frame(*detections, index=2, timestamp=.2, width=100, height=100, model_name="test.pt"):
    return DetectionResult(index, timestamp, width, height, detections, model_name, 4.5)


def observed(tracker_id=4, index=0, **changes):
    values = dict(tracker_id=tracker_id, class_id=0, class_name="person", bbox=A,
                  source=ObservationSource.DETECTION, state=TrackState.TRACKED,
                  detection_index=index, detection_confidence=.9)
    values.update(changes)
    return TrackObservation(**values)


def predicted(tracker_id=8, **changes):
    values = dict(tracker_id=tracker_id, class_id=0, class_name="person", bbox=C,
                  source=ObservationSource.PREDICTED, state=TrackState.LOST)
    values.update(changes)
    return TrackObservation(**values)


def unobserved(tracker_id=12, **changes):
    values = dict(tracker_id=tracker_id, class_id=0, class_name="person", bbox=None,
                  source=ObservationSource.UNOBSERVED, state=TrackState.REMOVED)
    values.update(changes)
    return TrackObservation(**values)


def output(detection_result, observations=(), **changes):
    values = dict(tracker_name="test-tracker", tracking_session_id="session-1",
                  observations=observations, processing_time_ms=2.5)
    values.update(changes)
    return TrackingResult.from_detection_result(detection_result, **values)


def raw_output(**changes):
    values = dict(frame_index=2, timestamp=.2, frame_width=100, frame_height=100,
                  detection_model_name="test.pt", input_detection_count=1,
                  tracker_name="test-tracker", tracking_session_id="session-1",
                  observations=(), processing_time_ms=2.5)
    values.update(changes)
    return TrackingResult(**values)


def test_tracking_input_reuses_detection_metadata():
    frame = detected_frame(detection())
    item = TrackingInput(frame)
    assert item.detection_result is frame
    assert (item.frame_index, item.timestamp, item.frame_width, item.frame_height) == (2, .2, 100, 100)
    assert item.detection_count == 1
    assert not item.has_image


def test_tracking_input_can_include_original_image_without_copy():
    frame = detected_frame(detection())
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    original = FrameInput(2, .2, image)
    item = TrackingInput(frame, original)
    assert item.has_image and item.frame.image is image
    assert item.frame is original


def test_empty_detection_input_is_valid():
    frame = detected_frame()
    assert TrackingInput(frame).detection_count == 0


@pytest.mark.parametrize("index,time,shape", [
    (3, .2, (100, 100, 3)), (2, .21, (100, 100, 3)),
    (2, .2, (100, 99, 3)), (2, .2, (99, 100, 3)),
])
def test_original_image_metadata_mismatch(index, time, shape):
    frame = detected_frame(detection())
    with pytest.raises(ValueError, match="metadata"):
        TrackingInput(frame, FrameInput(index, time, np.zeros(shape, dtype=np.uint8)))


def test_invalid_tracking_input_types():
    with pytest.raises(ValueError):
        TrackingInput(object())
    with pytest.raises(ValueError):
        TrackingInput(detected_frame(), object())


def test_detection_associated_observation_preserves_confidence():
    d = detection(B, 1, "bicycle", .62)
    track = TrackObservation.from_detection(0, d, 3)
    assert track.tracker_id == 0
    assert track.class_id == 1 and track.class_name == "bicycle"
    assert track.bbox is B and track.detection_index == 3
    assert track.detection_confidence == .62
    assert track.tracking_confidence is None
    assert track.state == TrackState.TRACKED
    assert track.source == ObservationSource.DETECTION
    assert track.visibility == VisibilityStatus.UNKNOWN
    assert track.is_detection_associated and not track.is_predicted


def test_filtered_tracking_bbox_and_independent_tracking_confidence():
    track = TrackObservation.from_detection(1, detection(), 0, bbox=C,
                                             tracking_confidence=.55,
                                             state=TrackState.TENTATIVE,
                                             visibility=VisibilityStatus.VISIBLE)
    assert track.bbox == C and track.detection_confidence == .9
    assert track.tracking_confidence == .55
    assert track.state == TrackState.TENTATIVE
    assert track.visibility == VisibilityStatus.VISIBLE
    assert track.center == (10, 10)
    assert track.bottom_center == (10, 15)
    assert output(detected_frame(detection()), [track]).matched_detection_count == 1


def test_predicted_and_unobserved_are_distinct():
    p = predicted()
    u = unobserved()
    assert p.is_predicted and not p.is_detection_associated
    assert p.bbox == C and p.center == C.center
    assert p.detection_confidence is None and p.detection_index is None
    assert p.visibility == VisibilityStatus.UNKNOWN
    assert u.source == ObservationSource.UNOBSERVED and not u.is_predicted
    assert u.bbox is None and u.center is None and u.bottom_center is None
    assert u.detection_confidence is None and u.detection_index is None


@pytest.mark.parametrize("state", [TrackState.TENTATIVE, TrackState.TRACKED, TrackState.LOST])
def test_predicted_state_choices(state):
    p = predicted(state=state, visibility=VisibilityStatus.OCCLUDED)
    assert p.state == state


@pytest.mark.parametrize("state", [TrackState.LOST, TrackState.REMOVED])
def test_unobserved_state_choices(state):
    u = unobserved(state=state, visibility=VisibilityStatus.LOST)
    assert u.state == state


def test_enum_string_normalization_and_json():
    item = observed(source="detection", state="tracked", visibility="visible", class_name=" person ")
    assert item.source is ObservationSource.DETECTION
    assert item.state is TrackState.TRACKED
    assert item.visibility is VisibilityStatus.VISIBLE
    assert item.class_name == "person"
    raw = json.loads(json.dumps(asdict(item)))
    assert raw["source"] == "detection" and raw["state"] == "tracked"


@pytest.mark.parametrize("changes", [
    {"tracker_id": -1}, {"tracker_id": True}, {"tracker_id": 1.5},
    {"tracker_id": 2**63}, {"class_id": -1}, {"class_id": True}, {"class_id": 2**31},
    {"class_name": ""}, {"class_name": " "}, {"class_name": "x"*151},
    {"class_name": "person\x00"}, {"class_name": 1}, {"bbox": [1,2,3,4]},
    {"source": "manual"}, {"state": "approved"}, {"visibility": "certain"},
    {"detection_index": -1}, {"detection_index": True}, {"detection_index": 2**31},
    {"detection_confidence": -0.1}, {"detection_confidence": 1.01},
    {"detection_confidence": float("nan")}, {"detection_confidence": True},
    {"tracking_confidence": -1}, {"tracking_confidence": 1.1},
    {"tracking_confidence": float("inf")}, {"tracking_confidence": "0.5"},
    {"tracking_confidence": 10**400},
])
def test_invalid_observation_values(changes):
    values = dict(tracker_id=1, class_id=0, class_name="person", bbox=A,
                  source="detection", state="tracked", detection_index=0,
                  detection_confidence=.9)
    with pytest.raises(ValueError):
        TrackObservation(**{**values, **changes})


@pytest.mark.parametrize("changes", [
    {"bbox": None}, {"detection_index": None}, {"detection_confidence": None},
    {"state": TrackState.LOST}, {"state": TrackState.REMOVED},
    {"visibility": VisibilityStatus.LOST},
])
def test_detection_observation_requires_consistent_evidence(changes):
    with pytest.raises(ValueError):
        observed(**changes)


@pytest.mark.parametrize("changes", [
    {"bbox": None}, {"detection_index": 0}, {"detection_confidence": .9},
    {"visibility": VisibilityStatus.VISIBLE}, {"state": TrackState.REMOVED},
])
def test_invalid_predicted_observation(changes):
    with pytest.raises(ValueError):
        predicted(**changes)


@pytest.mark.parametrize("changes", [
    {"bbox": A}, {"detection_index": 0}, {"detection_confidence": .9},
    {"state": TrackState.TENTATIVE}, {"state": TrackState.TRACKED},
    {"visibility": VisibilityStatus.VISIBLE},
])
def test_invalid_unobserved_track(changes):
    with pytest.raises(ValueError):
        unobserved(**changes)


def test_confidence_boundaries_and_zero_not_missing():
    a = observed(detection_confidence=0, tracking_confidence=1)
    assert a.detection_confidence == 0.0 and isinstance(a.detection_confidence, float)
    assert a.tracking_confidence == 1.0
    b = predicted(tracking_confidence=0)
    assert b.tracking_confidence == 0.0 and b.detection_confidence is None


def test_from_detection_rejects_non_detection():
    with pytest.raises(ValueError):
        TrackObservation.from_detection(1, object(), 0)


def test_observation_frozen():
    a = observed()
    with pytest.raises(FrozenInstanceError):
        a.tracker_id = 19


def test_tracking_result_frame_metadata_order_and_counts():
    d0, d1, d2 = detection(), detection(B, confidence=.7), detection(C)
    frame = detected_frame(d0, d1, d2)
    a = TrackObservation.from_detection(7, d0, 0)
    b = TrackObservation.from_detection(2, d1, 1)
    p, u = predicted(), unobserved()
    supplied = [u, a, p, b]
    r = output(frame, supplied)
    assert [o.tracker_id for o in r.observations] == [2, 7, 8, 12]
    assert [o.tracker_id for o in supplied] == [12, 7, 8, 2]
    supplied.clear()
    assert isinstance(r.observations, tuple) and r.observation_count == 4
    assert r.frame_index == frame.frame_index and r.timestamp == frame.timestamp
    assert (r.frame_width, r.frame_height) == (frame.frame_width, frame.frame_height)
    assert r.detection_model_name == frame.model_name
    assert r.input_detection_count == 3
    assert r.matched_detection_count == 2 and r.unmatched_detection_count == 1
    assert r.unmatched_detection_indices == (2,)
    assert r.predicted_count == 1 and r.unobserved_count == 1
    assert r.has_observations and r.get_observation(7) == a
    assert r.get_observation(999) is None
    assert r.processing_time_ms == 2.5
    assert r.validate_against(frame) is None


def test_empty_detection_and_empty_tracking_result_valid():
    frame = detected_frame()
    r = output(frame)
    assert not r.has_observations and r.observation_count == 0
    assert r.input_detection_count == r.matched_detection_count == r.unmatched_detection_count == 0
    assert r.unmatched_detection_indices == ()


def test_empty_detection_can_still_have_lost_or_predicted_observations():
    r = output(detected_frame(), [predicted(), unobserved()])
    assert r.input_detection_count == 0 and r.matched_detection_count == 0
    assert r.observation_count == 2 and r.predicted_count == 1 and r.unobserved_count == 1


def test_detections_may_remain_unassigned():
    r = output(detected_frame(detection(), detection(B)))
    assert r.unmatched_detection_count == 2
    assert r.unmatched_detection_indices == (0, 1)


def test_session_local_tracker_ids_are_not_research_identities():
    frame = detected_frame(detection())
    first = output(frame, [observed()], tracking_session_id="session-a")
    other = output(frame, [observed()], tracking_session_id="session-b")
    assert first.observations[0].tracker_id == other.observations[0].tracker_id
    assert first.tracking_session_id != other.tracking_session_id
    fields = asdict(first)
    assert "subject_id" not in fields and "track_id" not in fields
    assert "subject_id" not in fields["observations"][0]
    assert "track_id" not in fields["observations"][0]


def test_tracker_id_may_repeat_in_later_frame_of_same_session():
    first = output(detected_frame(detection(), index=0, timestamp=0), [observed()])
    second = output(detected_frame(detection(), index=1, timestamp=.1), [observed()])
    assert first.tracking_session_id == second.tracking_session_id
    assert first.observations[0].tracker_id == second.observations[0].tracker_id
    assert first.frame_index != second.frame_index


def test_duplicate_tracker_id_rejected_even_different_source():
    with pytest.raises(ValueError, match="Duplicate tracker ID"):
        output(detected_frame(detection()), [observed(4), predicted(4)])


def test_duplicate_detection_association_rejected():
    with pytest.raises(ValueError, match="multiple tracks"):
        output(detected_frame(detection()), [observed(4), observed(5)])


def test_out_of_range_detection_index_rejected():
    with pytest.raises(ValueError, match="Detection index"):
        output(detected_frame(detection()), [observed(index=1)])


def test_association_for_zero_detections_rejected():
    with pytest.raises(ValueError, match="Detection index"):
        output(detected_frame(), [observed()])


@pytest.mark.parametrize("item", [
    observed(bbox=BoundingBox(0,0,101,100)),
    predicted(bbox=BoundingBox(0,0,100,101)),
])
def test_tracking_result_box_within_original_dimensions(item):
    with pytest.raises(ValueError, match="exceeds original frame"):
        output(detected_frame(detection()), [item])


def test_boundary_aligned_track_box_valid():
    item = observed(bbox=BoundingBox(0,0,100,100))
    assert output(detected_frame(detection()), [item]).observation_count == 1


@pytest.mark.parametrize("changes", [
    {"class_id": 1}, {"class_name": "bicycle"}, {"detection_confidence": .8},
])
def test_associated_evidence_matches_original_detection(changes):
    with pytest.raises(ValueError, match="differs from the original detection"):
        output(detected_frame(detection()), [observed(**changes)])


@pytest.mark.parametrize("changes", [
    {"frame_index": 3}, {"timestamp": .21}, {"frame_width": 101},
    {"frame_height": 101}, {"detection_model_name": "other.pt"}, {"input_detection_count": 2},
])
def test_direct_tracking_result_validates_against_input(changes):
    r = raw_output(**changes)
    with pytest.raises(ValueError, match="does not match"):
        r.validate_against(detected_frame(detection()))


@pytest.mark.parametrize("changes", [
    {"frame_index": -1}, {"frame_index": True}, {"frame_index": 2**63},
    {"timestamp": -1}, {"timestamp": float("nan")}, {"timestamp": True},
    {"frame_width": 0}, {"frame_height": -1}, {"frame_width": True}, {"frame_height": 2**31},
    {"input_detection_count": -1}, {"input_detection_count": True}, {"input_detection_count": 2**31},
    {"tracker_name": ""}, {"tracker_name": "x"*101}, {"tracking_session_id": " "},
    {"tracking_session_id": "x"*129}, {"detection_model_name": ""}, {"detection_model_name": "x"*256},
    {"processing_time_ms": -1}, {"processing_time_ms": float("inf")}, {"processing_time_ms": True},
    {"observations": None}, {"observations": [object()]},
])
def test_invalid_tracking_result_metadata(changes):
    with pytest.raises(ValueError):
        raw_output(**changes)


def test_tracking_result_normalizes_text_and_time():
    r = raw_output(tracker_name=" tracker ", tracking_session_id=" run ",
                   detection_model_name=" model.pt ", timestamp=0, processing_time_ms=0)
    assert (r.tracker_name, r.tracking_session_id, r.detection_model_name) == ("tracker", "run", "model.pt")
    assert isinstance(r.timestamp, float) and isinstance(r.processing_time_ms, float)


def test_input_and_result_are_frozen():
    item = TrackingInput(detected_frame())
    r = output(item.detection_result)
    with pytest.raises(FrozenInstanceError):
        item.frame = None
    with pytest.raises(FrozenInstanceError):
        r.frame_index = 9


def test_result_serializable_no_images_or_database_identity():
    frame = detected_frame(detection())
    item = TrackingInput(frame, FrameInput(2, .2, np.zeros((100, 100, 3), dtype=np.uint8)))
    r = output(item.detection_result, [observed(), predicted(), unobserved()])
    data = json.loads(json.dumps(asdict(r), allow_nan=False))
    assert data["tracking_session_id"] == "session-1"
    assert data["observations"][0]["detection_index"] == 0
    assert data["observations"][1]["detection_confidence"] is None
    assert data["observations"][2]["bbox"] is None
    assert "image" not in data and "frame" not in data


def test_validation_rejects_invalid_input_type():
    with pytest.raises(ValueError):
        output(object())
    with pytest.raises(ValueError):
        raw_output().validate_against(object())
    with pytest.raises(ValueError):
        raw_output().get_observation(True)
