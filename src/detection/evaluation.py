"""Reproducible, class-aware detection metrics on explicitly reviewed frames."""

from bisect import bisect_left
from dataclasses import dataclass
import math
from typing import Iterable

from src.detection.evaluation_reference import DetectionEvaluationError, DetectionReference, canonical_sha256
from src.detection.models import BoundingBox, DetectionResult

DEFAULT_AP_THRESHOLDS = tuple(i / 100 for i in range(50, 100, 5))
PROTOCOL_VERSION = "ubaas-detection-evaluation-v1"


def _threshold(value, name, minimum=0.0):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not minimum <= value <= 1 or not math.isfinite(value)):
        raise DetectionEvaluationError(f"{name} must be finite in [{minimum}, 1].")
    return float(value)


@dataclass(frozen=True)
class DetectionEvaluationOptions:
    iou_threshold: float = 0.5
    confidence_threshold: float = 0.25
    ap_iou_thresholds: tuple[float, ...] = DEFAULT_AP_THRESHOLDS

    def __post_init__(self):
        iou = _threshold(self.iou_threshold, "IoU threshold")
        if iou == 0:
            raise DetectionEvaluationError("IoU thresholds must be strictly positive.")
        object.__setattr__(self, "iou_threshold", iou)
        object.__setattr__(self, "confidence_threshold", _threshold(self.confidence_threshold, "Confidence threshold"))
        if not isinstance(self.ap_iou_thresholds, (tuple, list)) or not self.ap_iou_thresholds:
            raise DetectionEvaluationError("At least one AP IoU threshold is required.")
        values = tuple(_threshold(t, "AP IoU threshold") for t in self.ap_iou_thresholds)
        if 0 in values or len(set(values)) != len(values):
            raise DetectionEvaluationError("AP IoU thresholds must be unique and strictly positive.")
        object.__setattr__(self, "ap_iou_thresholds", tuple(sorted(values)))


def intersection_over_union(a: BoundingBox, b: BoundingBox) -> float:
    """Continuous XYXY pixel geometry, no inclusive-pixel +1 convention."""
    if not isinstance(a, BoundingBox) or not isinstance(b, BoundingBox):
        raise DetectionEvaluationError("IoU expects two BoundingBox objects.")
    overlap_w = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    overlap_h = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    intersection = overlap_w * overlap_h
    union = a.area + b.area - intersection
    if not math.isfinite(union) or not math.isfinite(intersection) or union <= 0:
        raise DetectionEvaluationError("Box areas are outside the supported numeric range.")
    return min(1.0, max(0.0, intersection / union))


@dataclass(frozen=True)
class DetectionCounts:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float | None
    recall: float | None
    f1: float | None

    @classmethod
    def from_counts(cls, tp: int, fp: int, fn: int):
        return cls(tp, fp, fn, tp / (tp + fp) if tp + fp else None,
                   tp / (tp + fn) if tp + fn else None,
                   2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


@dataclass(frozen=True)
class APAtIoU:
    iou_threshold: float
    average_precision: float | None


@dataclass(frozen=True)
class ClassEvaluation:
    class_id: int
    class_name: str
    reference_count: int
    stored_prediction_count: int
    operating_point: DetectionCounts
    ap_by_iou: tuple[APAtIoU, ...]
    mean_ap: float | None


@dataclass(frozen=True)
class FrameEvaluation:
    frame_index: int
    timestamp: float
    reference_count: int
    stored_prediction_count: int
    ignored_prediction_count: int
    operating_point: DetectionCounts


@dataclass(frozen=True)
class DetectionEvaluationMetrics:
    protocol_version: str
    options: DetectionEvaluationOptions
    evaluated_frames: int
    reference_count: int
    stored_prediction_count: int
    ignored_prediction_count: int
    supported_classes: int
    operating_point: DetectionCounts
    per_class: tuple[ClassEvaluation, ...]
    per_frame: tuple[FrameEvaluation, ...]
    map_by_iou: tuple[APAtIoU, ...]
    mean_ap: float | None
    map_50: float | None
    map_75: float | None
    map_50_95: float | None
    predictions_sha256: str


@dataclass(frozen=True)
class _Candidate:
    frame_index: int
    ordinal: int
    confidence: float
    # (IoU, reference ordinal), sorted best-first. Shared across thresholds.
    matches: tuple[tuple[float, int], ...]


def _match(ranked: list[_Candidate], threshold: float) -> list[bool]:
    used = set()
    outcomes = []
    for candidate in ranked:
        matched = False
        for iou, ref_ordinal in candidate.matches:
            if iou < threshold:
                break
            key = (candidate.frame_index, ref_ordinal)
            if key not in used:
                used.add(key)
                matched = True
                break
        outcomes.append(matched)
    return outcomes


def _ap101(outcomes: list[bool], reference_count: int) -> float | None:
    if reference_count == 0:
        return None
    if not outcomes:
        return 0.0
    true_counts, precisions = [], []
    tp = 0
    for rank, match in enumerate(outcomes, 1):
        tp += int(match)
        true_counts.append(tp)
        precisions.append(tp / rank)
    # Precision envelope, then 101 equally spaced recall samples (0 ... 1).
    for pos in range(len(precisions) - 2, -1, -1):
        precisions[pos] = max(precisions[pos], precisions[pos + 1])
    sampled = []
    for percent in range(101):
        required_tp = (percent * reference_count + 99) // 100
        pos = bisect_left(true_counts, required_tp)
        sampled.append(precisions[pos] if pos < len(precisions) else 0.0)
    return math.fsum(sampled) / 101


def _mean(values):
    supported = [v for v in values if v is not None]
    return math.fsum(supported) / len(supported) if supported else None


def _prediction_fingerprint(results):
    return canonical_sha256([{
        "frame_index": f.frame_index, "timestamp": f.timestamp,
        "frame_width": f.frame_width, "frame_height": f.frame_height,
        "model_name": f.model_name,
        "detections": [{"class_id": d.class_id, "class_name": d.class_name,
                        "confidence": d.confidence, "bbox_xyxy": list(d.bbox.to_xyxy())}
                       for d in f.detections],
    } for f in results])


def evaluate_detections(
    reference: DetectionReference,
    predictions: Iterable[DetectionResult],
    options: DetectionEvaluationOptions | None = None,
) -> DetectionEvaluationMetrics:
    """Evaluate the exact reviewed frame set, not unprocessed or unreviewed frames.

    Class-aware one-to-one greedy matching uses descending confidence, then
    frame index and source detection ordinal for ties. AP uses every supplied
    stored prediction of an evaluated class, irrespective of the operating
    confidence threshold. Classes with no reference positives have undefined AP.
    """
    if not isinstance(reference, DetectionReference):
        raise TypeError("Expected DetectionReference.")
    if options is None:
        options = DetectionEvaluationOptions()
    if not isinstance(options, DetectionEvaluationOptions):
        raise TypeError("Expected DetectionEvaluationOptions.")

    by_index = {}
    for result in predictions:
        if not isinstance(result, DetectionResult):
            raise DetectionEvaluationError("Each prediction must be a DetectionResult.")
        if result.frame_index in by_index:
            raise DetectionEvaluationError("Duplicate prediction frame.")
        by_index[result.frame_index] = result
    expected = {f.frame_index for f in reference.frames}
    missing, extra = expected - by_index.keys(), by_index.keys() - expected
    if missing or extra:
        raise DetectionEvaluationError(
            f"Prediction frames must exactly cover approved reference frames; "
            f"missing={len(missing)}, extra={len(extra)}."
        )
    results = [by_index[f.frame_index] for f in reference.frames]
    if len({r.model_name for r in results}) != 1:
        raise DetectionEvaluationError("Predictions must belong to one model name.")

    candidates = {c.class_id: [] for c in reference.classes}
    supports = {c.class_id: 0 for c in reference.classes}
    names = {c.class_id: c.class_name for c in reference.classes}
    # Each entry: reference count, in-scope stored predictions, ignored predictions, TP, FP.
    frame_stats = {}
    min_iou = min(options.iou_threshold, *options.ap_iou_thresholds)
    for frame, result in zip(reference.frames, results):
        if (frame.frame_width, frame.frame_height) != (result.frame_width, result.frame_height):
            raise DetectionEvaluationError(f"Dimensions differ for reference frame {frame.frame_index}.")
        refs_by_class = {}
        for ordinal, box in enumerate(frame.boxes):
            refs_by_class.setdefault(box.class_id, []).append((ordinal, box.bbox))
            supports[box.class_id] += 1
        stats = [len(frame.boxes), 0, 0, 0, 0]
        frame_stats[frame.frame_index] = stats
        for ordinal, prediction in enumerate(result.detections):
            class_id = prediction.class_id
            if class_id not in names:
                stats[2] += 1
                continue
            if prediction.class_name != names[class_id]:
                raise DetectionEvaluationError(f"Class name mismatch for class ID {class_id}.")
            stats[1] += 1
            overlaps = []
            for ref_ordinal, box in refs_by_class.get(class_id, ()):
                iou = intersection_over_union(prediction.bbox, box)
                if iou >= min_iou:
                    overlaps.append((iou, ref_ordinal))
            overlaps.sort(key=lambda t: (-t[0], t[1]))
            candidates[class_id].append(_Candidate(frame.frame_index, ordinal,
                                                   prediction.confidence, tuple(overlaps)))

    per_class = []
    for cls in reference.classes:
        class_id = cls.class_id
        ranked = sorted(candidates[class_id], key=lambda c: (-c.confidence, c.frame_index, c.ordinal))
        support = supports[class_id]
        operating_matches = _match(ranked, options.iou_threshold)
        tp = fp = 0
        for candidate, matched in zip(ranked, operating_matches):
            if candidate.confidence < options.confidence_threshold:
                break
            tp += int(matched)
            fp += int(not matched)
            frame_stats[candidate.frame_index][3 if matched else 4] += 1
        aps = tuple(APAtIoU(threshold, _ap101(
            operating_matches if threshold == options.iou_threshold else _match(ranked, threshold),
            support,
        )) for threshold in options.ap_iou_thresholds)
        per_class.append(ClassEvaluation(
            class_id, cls.class_name, support, len(ranked),
            DetectionCounts.from_counts(tp, fp, support - tp), aps,
            _mean(a.average_precision for a in aps),
        ))

    per_frame = []
    for result in results:
        support, stored, ignored, tp, fp = frame_stats[result.frame_index]
        per_frame.append(FrameEvaluation(result.frame_index, result.timestamp, support, stored, ignored,
                                         DetectionCounts.from_counts(tp, fp, support - tp)))
    map_by_iou = tuple(APAtIoU(threshold, _mean(c.ap_by_iou[index].average_precision for c in per_class))
                       for index, threshold in enumerate(options.ap_iou_thresholds))
    lookup = {item.iou_threshold: item.average_precision for item in map_by_iou}
    mean_ap = _mean(item.average_precision for item in map_by_iou)
    overall = DetectionCounts.from_counts(
        sum(c.operating_point.true_positives for c in per_class),
        sum(c.operating_point.false_positives for c in per_class),
        sum(c.operating_point.false_negatives for c in per_class),
    )
    return DetectionEvaluationMetrics(
        PROTOCOL_VERSION, options, len(results), sum(supports.values()),
        sum(c.stored_prediction_count for c in per_class),
        sum(f.ignored_prediction_count for f in per_frame),
        sum(c.reference_count > 0 for c in per_class), overall,
        tuple(per_class), tuple(per_frame), map_by_iou, mean_ap, lookup.get(0.5), lookup.get(0.75),
        mean_ap if options.ap_iou_thresholds == DEFAULT_AP_THRESHOLDS else None,
        _prediction_fingerprint(results),
    )
