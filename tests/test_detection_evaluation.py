"""Known-answer unit tests for the evaluation protocol and reference schema."""

from dataclasses import replace
import json

import pytest

from src.detection import (
    BoundingBox, Detection, DetectionResult, DetectionEvaluationError,
    DetectionEvaluationOptions, DetectionReference, EvaluationClass,
    ReferenceBox, ReferenceFrame, evaluate_detections, intersection_over_union,
    load_detection_reference,
)

A = BoundingBox(0, 0, 10, 10)
B = BoundingBox(20, 20, 30, 30)
C = BoundingBox(40, 40, 50, 50)
PERSON = EvaluationClass(0, "person")
BIKE = EvaluationClass(1, "bicycle")


def frame(index, *boxes, width=100, height=100):
    return ReferenceFrame(index, width, height, "approved", True, boxes)


def reference(*frames, classes=(PERSON,)):
    return DetectionReference("test-reference", "v1", 1, "a" * 64, classes, frames)


def pred(box=A, confidence=.9, cls=0, label="person"):
    return Detection(box, cls, label, confidence)


def result(index, *detections, width=100, height=100, model_name="test.pt"):
    return DetectionResult(index, index / 10, width, height, detections, model_name, 1.0)


def counts(report):
    c = report.operating_point
    return c.true_positives, c.false_positives, c.false_negatives


@pytest.mark.parametrize("a,b,expected", [
    (A, A, 1.0), (A, B, 0.0), (A, BoundingBox(10, 0, 20, 10), 0.0),
    (A, BoundingBox(0, 0, 5, 10), 0.5),
    (A, BoundingBox(5, 0, 15, 10), 1 / 3),
])
def test_iou_geometry(a, b, expected):
    assert intersection_over_union(a, b) == pytest.approx(expected)
    assert intersection_over_union(b, a) == pytest.approx(expected)


def test_perfect_detection():
    ref = reference(frame(0, ReferenceBox(0, A)), frame(3, ReferenceBox(0, B)))
    r = evaluate_detections(ref, [result(3, pred(B)), result(0, pred(A))])
    assert counts(r) == (2, 0, 0)
    assert r.operating_point.precision == r.operating_point.recall == r.operating_point.f1 == 1
    assert r.mean_ap == r.map_50 == r.map_75 == r.map_50_95 == 1
    assert r.evaluated_frames == 2 and r.supported_classes == 1
    assert [f.frame_index for f in r.per_frame] == [0, 3]


def test_empty_prediction_frame_is_false_negative_not_missing():
    r = evaluate_detections(reference(frame(0, ReferenceBox(0, A))), [result(0)])
    assert counts(r) == (0, 0, 1)
    assert r.operating_point.precision is None
    assert r.operating_point.recall == r.operating_point.f1 == r.mean_ap == 0


def test_empty_approved_frame_penalizes_false_positive():
    r = evaluate_detections(reference(frame(0)), [result(0, pred())])
    assert counts(r) == (0, 1, 0)
    assert r.operating_point.precision == 0 and r.operating_point.recall is None
    assert r.operating_point.f1 == 0
    assert r.mean_ap is None and r.supported_classes == 0


def test_empty_both_undefined_not_perfect():
    r = evaluate_detections(reference(frame(0)), [result(0)])
    assert counts(r) == (0, 0, 0)
    assert r.operating_point.precision is None and r.operating_point.recall is None
    assert r.operating_point.f1 is None and r.mean_ap is None


def test_duplicate_prediction_can_match_reference_only_once():
    r = evaluate_detections(reference(frame(0, ReferenceBox(0, A))),
                            [result(0, pred(A, .9), pred(A, .8))])
    assert counts(r) == (1, 1, 0)
    assert r.operating_point.precision == .5 and r.operating_point.recall == 1
    assert r.operating_point.f1 == pytest.approx(2/3)
    assert r.map_50 == 1  # lower-ranked duplicate is after full recall


def test_one_prediction_cannot_match_two_references():
    r = evaluate_detections(reference(frame(0, ReferenceBox(0, A), ReferenceBox(0, B))),
                            [result(0, pred())])
    assert counts(r) == (1, 0, 1)
    assert r.map_50 == pytest.approx(51 / 101)


def test_high_score_false_positive_before_true_positive_ap():
    ref = reference(frame(0, ReferenceBox(0, A)))
    r = evaluate_detections(ref, [result(0, pred(B, .99), pred(A, .8))])
    assert counts(r) == (1, 1, 0)
    assert r.map_50 == pytest.approx(.5)


def test_iou_threshold_sweep_known_map():
    ref = reference(frame(0, ReferenceBox(0, A)))
    r = evaluate_detections(ref, [result(0, pred(BoundingBox(0, 0, 7.5, 10)))])
    assert r.map_50 == r.map_75 == 1
    assert r.map_50_95 == pytest.approx(.6)
    assert [x.average_precision for x in r.map_by_iou] == [1] * 6 + [0] * 4


def test_confidence_threshold_ap_uses_all_stored_predictions():
    ref = reference(frame(0, ReferenceBox(0, A)))
    low = pred(A, .1)
    r = evaluate_detections(ref, [result(0, low)],
                            DetectionEvaluationOptions(confidence_threshold=.25))
    assert counts(r) == (0, 0, 1)
    assert r.map_50 == 1 and r.stored_prediction_count == 1


def test_inclusive_iou_and_confidence():
    ref = reference(frame(0, ReferenceBox(0, A)))
    r = evaluate_detections(ref, [result(0, pred(BoundingBox(0, 0, 5, 10), .25))])
    assert counts(r) == (1, 0, 0)
    assert r.map_50 == 1 and r.map_75 == 0


def test_class_aware_matching_and_absent_class_ap():
    ref = reference(frame(0, ReferenceBox(0, A)), classes=(PERSON, BIKE))
    r = evaluate_detections(ref, [result(0, pred(A, cls=1, label="bicycle"))])
    assert counts(r) == (0, 1, 1)
    assert r.per_class[0].mean_ap == 0 and r.per_class[1].mean_ap is None
    assert r.mean_ap == 0 and r.supported_classes == 1


def test_multiclass_ap_macro_vs_micro():
    ref = reference(frame(0, ReferenceBox(0, A), ReferenceBox(0, B), ReferenceBox(1, C)),
                    classes=(PERSON, BIKE))
    r = evaluate_detections(ref, [result(0, pred(A), pred(B))])
    assert counts(r) == (2, 0, 1)
    assert r.operating_point.recall == pytest.approx(2/3)
    assert r.map_50 == .5  # class macro, person AP 1, bicycle AP 0


def test_unselected_prediction_class_reported_and_ignored():
    ref = reference(frame(0, ReferenceBox(0, A)))
    r = evaluate_detections(ref, [result(0, pred(A), pred(C, cls=7, label="truck"))])
    assert counts(r) == (1, 0, 0)
    assert r.stored_prediction_count == 1 and r.ignored_prediction_count == 1
    assert r.per_frame[0].ignored_prediction_count == 1


def test_tie_break_by_original_detection_ordinal():
    ref = reference(frame(0, ReferenceBox(0, A)))
    first = evaluate_detections(ref, [result(0, pred(A, .8), pred(B, .8))])
    second = evaluate_detections(ref, [result(0, pred(B, .8), pred(A, .8))])
    assert first.map_50 == 1 and second.map_50 == .5
    assert first.predictions_sha256 != second.predictions_sha256


def test_global_confidence_tie_break_by_frame_not_input_order():
    ref = reference(frame(1), frame(3, ReferenceBox(0, A)))
    predictions = [result(3, pred(A, .8)), result(1, pred(B, .8))]
    a = evaluate_detections(ref, predictions)
    b = evaluate_detections(ref, reversed(predictions))
    assert a == b and a.map_50 == .5


def test_greedy_can_match_second_best_unmatched_reference():
    # First prediction consumes A; second overlaps both but can still claim B.
    a = BoundingBox(0, 0, 10, 10)
    b = BoundingBox(4, 0, 14, 10)
    r = evaluate_detections(reference(frame(0, ReferenceBox(0, a), ReferenceBox(0, b))),
                            [result(0, pred(a, .9), pred(BoundingBox(2, 0, 12, 10), .8))])
    assert counts(r) == (2, 0, 0)


def test_no_matching_across_frames():
    ref = reference(frame(0, ReferenceBox(0, A)), frame(1))
    r = evaluate_detections(ref, [result(0), result(1, pred(A))])
    assert counts(r) == (0, 1, 1) and r.mean_ap == 0


def test_custom_thresholds_distinguished_from_standard_sweep():
    ref = reference(frame(0, ReferenceBox(0, A)))
    r = evaluate_detections(ref, [result(0, pred())],
                            DetectionEvaluationOptions(ap_iou_thresholds=(.8, .5)))
    assert r.mean_ap == r.map_50 == 1 and r.map_75 is None and r.map_50_95 is None
    assert [x.iou_threshold for x in r.map_by_iou] == [.5, .8]


@pytest.mark.parametrize("kwargs", [
    {"iou_threshold": 0}, {"iou_threshold": 1.1}, {"iou_threshold": float("nan")},
    {"confidence_threshold": -1}, {"confidence_threshold": True},
    {"ap_iou_thresholds": []}, {"ap_iou_thresholds": [0]},
    {"ap_iou_thresholds": [.5, .5]}, {"ap_iou_thresholds": [float("inf")]},
])
def test_invalid_options(kwargs):
    with pytest.raises(DetectionEvaluationError):
        DetectionEvaluationOptions(**kwargs)


@pytest.mark.parametrize("invalid", [
    [], [result(1)], [result(0), result(0)], [result(0), result(1)],
    [result(0, width=200)], [result(0, pred(A, label="wrong"))],
])
def test_invalid_prediction_coverage_dimensions_class_names(invalid):
    with pytest.raises(DetectionEvaluationError):
        evaluate_detections(reference(frame(0, ReferenceBox(0, A))), invalid)


def test_multiple_model_names_rejected():
    with pytest.raises(DetectionEvaluationError, match="one model"):
        evaluate_detections(reference(frame(0), frame(1)), [result(0), result(1, model_name="other.pt")])


def test_reference_round_trip_hash_stable_and_content_sensitive(tmp_path):
    ref = reference(frame(3), frame(1, ReferenceBox(0, A)), classes=(BIKE, PERSON))
    data = ref.to_dict()
    data["frames"].reverse()
    data["classes"].reverse()
    path = tmp_path / "references.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = load_detection_reference(path)
    assert loaded == ref and loaded.content_sha256 == ref.content_sha256
    assert replace(ref, reference_version="v2").content_sha256 != ref.content_sha256
    assert len(ref.content_sha256) == 64


@pytest.mark.parametrize("change", [
    "unapproved", "incomplete", "unknown_class", "out_of_bounds", "invalid_box",
    "duplicate_frame", "duplicate_class", "bad_hash", "no_frames", "no_classes",
    "invalid_schema", "unexpected_field", "bad_bbox_type", "bool_index",
])
def test_reference_schema_rejects_bad_data(change):
    payload = reference(frame(0, ReferenceBox(0, A))).to_dict()
    f = payload["frames"][0]
    if change == "unapproved":
        f["validation_status"] = "pending"
    elif change == "incomplete":
        f["exhaustive"] = False
    elif change == "unknown_class":
        f["boxes"][0]["class_id"] = 9
    elif change == "out_of_bounds":
        f["boxes"][0]["bbox_xyxy"] = [0, 0, 101, 100]
    elif change == "invalid_box":
        f["boxes"][0]["bbox_xyxy"] = [1, 1, 0, 0]
    elif change == "duplicate_frame":
        payload["frames"].append(f)
    elif change == "duplicate_class":
        payload["classes"].append(payload["classes"][0])
    elif change == "bad_hash":
        payload["source_sha256"] = "???"
    elif change == "no_frames":
        payload["frames"] = []
    elif change == "no_classes":
        payload["classes"] = []
    elif change == "invalid_schema":
        payload["schema_version"] = True
    elif change == "unexpected_field":
        f["approval"] = True
    elif change == "bad_bbox_type":
        f["boxes"][0]["bbox_xyxy"] = [0, 0, 10]
    else:
        f["frame_index"] = True
    with pytest.raises(DetectionEvaluationError):
        DetectionReference.from_dict(payload)


@pytest.mark.parametrize("content", ['{"schema_version": 1, "schema_version": 2}', '{"x": NaN}'])
def test_json_duplicate_key_and_nonfinite_rejected(tmp_path, content):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(DetectionEvaluationError):
        load_detection_reference(path)
