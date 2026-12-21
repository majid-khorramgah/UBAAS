"""Sequence-level IDF1 and HOTA on approved, pre-aligned MOT evidence.

IDF1 uses a global one-to-one identity assignment; HOTA uses globally
weighted frame assignments and 19 localization thresholds. See the protocol
in docs/TRACKING_EVALUATION.md. No identities are changed or approved here.
"""
from collections import Counter
from dataclasses import dataclass
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.tracking._identity_assignment import MAX_SPARSE_PAIRS, maximum_identity_matches
from src.tracking.evaluation_reference import TrackingReference, TrackingReferenceError
from src.tracking.models import ObservationSource, TrackingResult, TrackState

METRIC_PROTOCOL = "ubaas-mot-iou-v1"
HOTA_THRESHOLDS = tuple(i / 20 for i in range(1, 20))
# Match TrackEval 1.3.0 floating-point threshold construction internally;
# report the nominal decimal values, not NumPy arange rounding artifacts.
_HOTA_MATCH_THRESHOLDS = tuple(np.arange(0.05, 0.99, 0.05))
_EPS = np.finfo(np.float64).eps
# Bound per-frame matrices and individual identity components.
_DENSE_GLOBAL_CELLS = 250_000
_MAX_MATRIX_CELLS = 10_000_000


@dataclass(frozen=True)
class TrackingEvaluationOptions:
    identity_iou_threshold: float = 0.5
    include_tentative: bool = False
    include_predicted: bool = False

    def __post_init__(self):
        threshold = self.identity_iou_threshold
        if (type(threshold) not in (int, float) or not 0 < threshold <= 1
                or not math.isfinite(threshold)):
            raise TrackingReferenceError("Identity IoU threshold must be in (0, 1].")
        object.__setattr__(self, "identity_iou_threshold", float(threshold))
        if type(self.include_tentative) is not bool or type(self.include_predicted) is not bool:
            raise TrackingReferenceError("Prediction inclusion flags must be booleans.")


@dataclass(frozen=True)
class IdentityMetrics:
    idtp: int
    idfp: int
    idfn: int
    idp: float
    idr: float
    idf1: float


@dataclass(frozen=True)
class HotaThresholdMetrics:
    alpha: float
    tp: int
    fp: int
    fn: int
    deta: float
    assa: float
    detre: float
    detpr: float
    assre: float
    asspr: float
    loca: float
    hota: float
    owta: float


@dataclass(frozen=True)
class HotaMetrics:
    hota: float
    deta: float
    assa: float
    detre: float
    detpr: float
    assre: float
    asspr: float
    loca: float
    owta: float
    thresholds: tuple[HotaThresholdMetrics, ...]


@dataclass(frozen=True)
class TrackingMetricScores:
    reference_tracks: int
    prediction_tracks: int
    reference_boxes: int
    prediction_boxes: int
    identity: IdentityMetrics
    hota: HotaMetrics


@dataclass(frozen=True)
class ClassTrackingMetrics:
    class_id: int
    class_name: str
    scores: TrackingMetricScores


@dataclass(frozen=True)
class PredictionCoverage:
    total_observations: int
    evaluated: int
    outside_taxonomy: int
    unobserved: int
    tentative: int
    predicted: int


@dataclass(frozen=True)
class TrackingEvaluationMetrics:
    protocol: str
    options: TrackingEvaluationOptions
    reference_id: str
    reference_version: str
    reference_sha256: str
    frame_count: int
    empty_reference_frames: int
    tracker_name: str
    tracking_session_id: str
    detection_model_name: str
    coverage: PredictionCoverage
    overall: TrackingMetricScores
    per_class: tuple[ClassTrackingMetrics, ...]


def _identity(tp, fp, fn):
    return IdentityMetrics(tp, fp, fn, tp / max(1, tp + fp),
                           tp / max(1, tp + fn), 2 * tp / max(1, 2 * tp + fp + fn))


def _threshold(alpha, tp, fp, fn, association, assoc_recall, assoc_precision, localization):
    # The last four inputs are sums over matched detections, not means.
    da = tp / max(1, tp + fp + fn)
    aa = association / max(1, tp)
    dr = tp / max(1, tp + fn)
    dp = tp / max(1, tp + fp)
    return HotaThresholdMetrics(
        alpha, tp, fp, fn, da, aa, dr, dp,
        assoc_recall / max(1, tp), assoc_precision / max(1, tp),
        localization / tp if tp else 1.0, math.sqrt(da * aa), math.sqrt(dr * aa),
    )


def _hota(rows):
    names = ("hota", "deta", "assa", "detre", "detpr", "assre", "asspr", "loca", "owta")
    return HotaMetrics(**{name: math.fsum(getattr(row, name) for row in rows) / len(rows)
                          for name in names}, thresholds=tuple(rows))


def _check_size(rows, cols):
    if rows * cols > _MAX_MATRIX_CELLS:
        raise TrackingReferenceError("Identity/IoU matrix exceeds evaluation resource limit; "
                                     "use a smaller independently defined reference sequence.")


def _iou(gt, pred):
    if not gt or not pred:
        return np.zeros((len(gt), len(pred)), dtype=np.float64)
    _check_size(len(gt), len(pred))
    a = np.array([b.bbox.to_xyxy() for b in gt], dtype=np.float64)
    b = np.array([x.bbox.to_xyxy() for x in pred], dtype=np.float64)
    # Continuous XYXY image geometry, no inclusive-pixel +1 correction.
    width = np.maximum(0, np.minimum(a[:, None, 2], b[None, :, 2])
                       - np.maximum(a[:, None, 0], b[None, :, 0]))
    height = np.maximum(0, np.minimum(a[:, None, 3], b[None, :, 3])
                        - np.maximum(a[:, None, 1], b[None, :, 1]))
    intersection = width * height
    union = ((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]))[:, None] + (
        (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]))[None, :] - intersection
    return np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)


def _class_metrics(frames, options):
    gt_counts = Counter(b.reference_track_id for gt, _ in frames for b in gt)
    pr_counts = Counter(b.tracker_id for _, pr in frames for b in pr)
    ng, npred = sum(gt_counts.values()), sum(pr_counts.values())
    gmap = {key: i for i, key in enumerate(sorted(gt_counts))}
    pmap = {key: i for i, key in enumerate(sorted(pr_counts))}
    shape = (len(gmap), len(pmap))
    if shape[0] * shape[1] > min(_DENSE_GLOBAL_CELLS, _MAX_MATRIX_CELLS):
        return _sparse_class_metrics(frames, options, gt_counts, pr_counts, gmap, pmap)
    gc = np.array([gt_counts[k] for k in sorted(gmap)], dtype=np.float64)
    pc = np.array([pr_counts[k] for k in sorted(pmap)], dtype=np.float64)
    identity_pairs = np.zeros(shape, dtype=np.int64)
    alignment = np.zeros(shape, dtype=np.float64)

    def inputs(gt, pr):
        return ([gmap[b.reference_track_id] for b in gt],
                [pmap[b.tracker_id] for b in pr], _iou(gt, pr))

    # First pass: sufficient statistics over the entire aligned sequence.
    for gt, pr in frames:
        if not gt or not pr:
            continue
        gi, pi, sim = inputs(gt, pr)
        ix = np.ix_(gi, pi)
        identity_pairs[ix] += sim >= options.identity_iou_threshold
        denominator = sim.sum(axis=1)[:, None] + sim.sum(axis=0)[None, :] - sim
        alignment[ix] += np.divide(sim, denominator, out=np.zeros_like(sim),
                                   where=denominator > _EPS)
    r, c = linear_sum_assignment(identity_pairs, maximize=True)
    identity_tp = int(identity_pairs[r, c].sum())
    identity = _identity(identity_tp, npred - identity_tp, ng - identity_tp)
    del identity_pairs
    denominator = gc[:, None] + pc[None, :] - alignment
    np.divide(alignment, denominator, out=alignment, where=denominator > 0)
    del denominator

    # Second pass: one association-weighted assignment per frame. Thresholds
    # retain subsets of that same assignment; they are not independent LAPs.
    matches = [Counter() for _ in HOTA_THRESHOLDS]
    locations = [0.0] * len(HOTA_THRESHOLDS)
    for gt, pr in frames:
        if not gt or not pr:
            continue
        gi, pi, sim = inputs(gt, pr)
        rows, cols = linear_sum_assignment(-(alignment[np.ix_(gi, pi)] * sim))
        for row, col in zip(rows, cols):
            overlap = float(sim[row, col])
            pair = (gi[row], pi[col])
            for i, alpha in enumerate(_HOTA_MATCH_THRESHOLDS):
                if overlap < alpha - _EPS:
                    break
                matches[i][pair] += 1
                locations[i] += overlap

    thresholds = []
    for alpha, pairs, loc in zip(HOTA_THRESHOLDS, matches, locations):
        tp = sum(pairs.values())
        association = math.fsum(n * n / (gc[g] + pc[p] - n) for (g, p), n in pairs.items())
        recall = math.fsum(n * n / gc[g] for (g, p), n in pairs.items())
        precision = math.fsum(n * n / pc[p] for (g, p), n in pairs.items())
        thresholds.append(_threshold(alpha, tp, npred - tp, ng - tp,
                                     association, recall, precision, loc))
    return TrackingMetricScores(*shape, ng, npred, identity, _hota(thresholds))


def _sparse_class_metrics(frames, options, gt_counts, pr_counts, gmap, pmap):
    """Same two-pass protocol; store only positive global overlap pairs."""
    shape = (len(gmap), len(pmap))
    ng, npred = sum(gt_counts.values()), sum(pr_counts.values())
    gc = np.array([gt_counts[k] for k in sorted(gmap)], dtype=np.float64)
    pc = np.array([pr_counts[k] for k in sorted(pmap)], dtype=np.float64)
    identity_pairs, alignment = Counter(), {}

    def inputs(gt, pr):
        return ([gmap[b.reference_track_id] for b in gt],
                [pmap[b.tracker_id] for b in pr], _iou(gt, pr))

    for gt, pr in frames:
        if not gt or not pr:
            continue
        gi, pi, sim = inputs(gt, pr)
        denominator = sim.sum(axis=1)[:, None] + sim.sum(axis=0)[None, :] - sim
        contribution = np.divide(sim, denominator, out=np.zeros_like(sim), where=denominator > _EPS)
        for row, col in zip(*np.nonzero(contribution)):
            pair = (gi[row], pi[col])
            if pair not in alignment and len(alignment) >= MAX_SPARSE_PAIRS:
                raise TrackingReferenceError("Sparse alignment exceeds evaluation resource limit.")
            alignment[pair] = alignment.get(pair, 0.0) + float(contribution[row, col])
        for row, col in zip(*np.nonzero(sim >= options.identity_iou_threshold)):
            pair = (gi[row], pi[col])
            if pair not in identity_pairs and len(identity_pairs) >= MAX_SPARSE_PAIRS:
                raise TrackingReferenceError("Sparse identity pairs exceed evaluation resource limit.")
            identity_pairs[pair] += 1
    identity_tp = maximum_identity_matches(identity_pairs, max_cells=_MAX_MATRIX_CELLS)
    identity = _identity(identity_tp, npred - identity_tp, ng - identity_tp)
    del identity_pairs
    for (g, p), value in alignment.items():
        alignment[g, p] = value / (gc[g] + pc[p] - value)
    matches = [Counter() for _ in HOTA_THRESHOLDS]
    locations = [0.0] * len(HOTA_THRESHOLDS)
    for gt, pr in frames:
        if not gt or not pr:
            continue
        gi, pi, sim = inputs(gt, pr)
        weights = np.zeros_like(sim)
        for row, col in zip(*np.nonzero(sim)):
            weights[row, col] = alignment.get((gi[row], pi[col]), 0.0) * sim[row, col]
        rows, cols = linear_sum_assignment(-weights)
        for row, col in zip(rows, cols):
            overlap = float(sim[row, col])
            pair = (gi[row], pi[col])
            for i, alpha in enumerate(_HOTA_MATCH_THRESHOLDS):
                if overlap < alpha - _EPS:
                    break
                matches[i][pair] += 1
                locations[i] += overlap
    thresholds = []
    for alpha, pairs, loc in zip(HOTA_THRESHOLDS, matches, locations):
        tp = sum(pairs.values())
        association = math.fsum(n * n / (gc[g] + pc[p] - n) for (g, p), n in pairs.items())
        recall = math.fsum(n * n / gc[g] for (g, p), n in pairs.items())
        precision = math.fsum(n * n / pc[p] for (g, p), n in pairs.items())
        thresholds.append(_threshold(alpha, tp, npred - tp, ng - tp,
                                     association, recall, precision, loc))
    return TrackingMetricScores(*shape, ng, npred, identity, _hota(thresholds))


def _pool(scores):
    """Class-isolated micro pooling; never matches identities across classes."""
    identity = _identity(*(sum(getattr(s.identity, key) for s in scores)
                           for key in ("idtp", "idfp", "idfn")))
    rows = []
    for alpha, group in zip(HOTA_THRESHOLDS, zip(*(s.hota.thresholds for s in scores))):
        rows.append(_threshold(
            alpha, *(sum(getattr(row, key) for row in group) for key in ("tp", "fp", "fn")),
            *(math.fsum(row.tp * getattr(row, key) for row in group)
              for key in ("assa", "assre", "asspr", "loca")),
        ))
    return TrackingMetricScores(
        *(sum(getattr(s, key) for s in scores) for key in (
            "reference_tracks", "prediction_tracks", "reference_boxes", "prediction_boxes")),
        identity, _hota(rows),
    )


def _prepare_evaluation_inputs(reference, results, options):
    """Shared alignment and observation selection for metric/continuity protocols."""
    if not isinstance(reference, TrackingReference):
        raise TypeError("Expected TrackingReference.")
    if options is None:
        options = TrackingEvaluationOptions()
    if not isinstance(options, TrackingEvaluationOptions):
        raise TypeError("Expected TrackingEvaluationOptions.")
    results = tuple(results)
    if len(results) != len(reference.frames) or any(not isinstance(x, TrackingResult) for x in results):
        raise TrackingReferenceError("Expected one TrackingResult for every reference frame.")
    first = results[0]
    taxonomy = {c.class_id: c.class_name for c in reference.classes}
    class_ids = {name: key for key, name in taxonomy.items()}
    class_frames = {key: [] for key in taxonomy}
    coverage = Counter()
    identity_classes = {}
    last_timestamp = -1.0
    for frame, result in zip(reference.frames, results):
        if (frame.frame_index, frame.frame_width, frame.frame_height) != (
                result.frame_index, result.frame_width, result.frame_height):
            raise TrackingReferenceError("Prediction frame coverage or dimensions differ from reference.")
        if (result.tracking_session_id, result.tracker_name, result.detection_model_name) != (
                first.tracking_session_id, first.tracker_name, first.detection_model_name):
            raise TrackingReferenceError("All results must share one session, tracker and detector.")
        if result.timestamp <= last_timestamp:
            raise TrackingReferenceError("Prediction timestamps must strictly increase.")
        last_timestamp = result.timestamp
        selected = {key: [] for key in taxonomy}
        for obs in result.observations:
            coverage["total_observations"] += 1
            if ((obs.class_id in taxonomy and taxonomy[obs.class_id] != obs.class_name)
                    or (obs.class_name in class_ids and class_ids[obs.class_name] != obs.class_id)):
                raise TrackingReferenceError("Reference and prediction taxonomy differ.")
            if obs.class_id not in taxonomy:
                reason = "outside_taxonomy"
            elif obs.source == ObservationSource.UNOBSERVED:
                reason = "unobserved"
            elif obs.state == TrackState.TENTATIVE and not options.include_tentative:
                reason = "tentative"
            elif obs.source == ObservationSource.PREDICTED and not options.include_predicted:
                reason = "predicted"
            else:
                # A class-changing eligible identity has no single class-local
                # trajectory meaning; reject rather than silently split it.
                if identity_classes.setdefault(obs.tracker_id, obs.class_id) != obs.class_id:
                    raise TrackingReferenceError("An evaluated tracker identity changed class.")
                selected[obs.class_id].append(obs)
                reason = "evaluated"
            coverage[reason] += 1
        for key in taxonomy:
            class_frames[key].append((tuple(b for b in frame.boxes if b.class_id == key),
                                      tuple(selected[key])))
    summary = PredictionCoverage(*(coverage[key] for key in (
        "total_observations", "evaluated", "outside_taxonomy", "unobserved", "tentative", "predicted")))
    return results, options, taxonomy, class_frames, summary


def evaluate_tracking(reference: TrackingReference, results,
                      options: TrackingEvaluationOptions | None = None) -> TrackingEvaluationMetrics:
    """Evaluate one aligned interval; caller must establish source provenance.

    For persisted predictions use TrackingEvaluationService instead of bare
    results. Each class and each local identity is evaluated only within this
    sequence. Input order must exactly match approved reference coverage.
    """
    results, options, taxonomy, class_frames, coverage = _prepare_evaluation_inputs(
        reference, results, options)
    first = results[0]
    classes = tuple(ClassTrackingMetrics(key, taxonomy[key], _class_metrics(class_frames[key], options))
                    for key in taxonomy)
    return TrackingEvaluationMetrics(
        METRIC_PROTOCOL, options, reference.reference_id, reference.reference_version,
        reference.content_sha256, len(results), reference.empty_frame_count,
        first.tracker_name, first.tracking_session_id, first.detection_model_name,
        coverage,
        _pool(tuple(c.scores for c in classes)), classes,
    )
