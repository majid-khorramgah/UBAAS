"""Auditable temporal ID-switch and reference-presence fragmentation analysis.

This is a CLEAR-style UBAAS protocol, not an official challenge scorer.
It shares the exact Phase 8.2 evidence selection and frame validation.
"""
from dataclasses import dataclass, field
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from src.tracking.evaluation import (
    METRIC_PROTOCOL, PredictionCoverage, TrackingEvaluationOptions, _iou,
    _prepare_evaluation_inputs,
)
from src.tracking.evaluation_reference import TrackingReference

CONTINUITY_PROTOCOL = "ubaas-mot-continuity-v1"


@dataclass(frozen=True)
class ContinuityMatch:
    reference_track_id: int
    tracker_id: int
    iou: float


@dataclass(frozen=True)
class ContinuityFrame:
    frame_index: int
    timestamp: float
    class_id: int
    matches: tuple[ContinuityMatch, ...]
    missed_reference_ids: tuple[int, ...]
    unmatched_tracker_ids: tuple[int, ...]


@dataclass(frozen=True)
class IdentitySwitch:
    class_id: int
    reference_track_id: int
    previous_tracker_id: int
    tracker_id: int
    previous_frame: int
    frame_index: int
    previous_timestamp: float
    timestamp: float
    missed_reference_samples: int
    absent_reference_samples: int
    iou: float


@dataclass(frozen=True)
class TrackingRecovery:
    """A match after one or more sampled frames without a match.

    A fragmentation is counted iff reference evidence exists in at least
    one intervening unmatched sample. Absence-only recovery is separate.
    """
    class_id: int
    reference_track_id: int
    previous_tracker_id: int
    tracker_id: int
    previous_frame: int
    frame_index: int
    previous_timestamp: float
    timestamp: float
    first_missed_frame: int | None
    last_missed_frame: int | None
    missed_reference_samples: int
    absent_reference_samples: int
    is_fragmentation: bool


@dataclass(frozen=True)
class ReferenceContinuity:
    class_id: int
    reference_track_id: int
    first_reference_frame: int
    last_reference_frame: int
    first_matched_frame: int | None
    last_matched_frame: int | None
    reference_samples: int
    matched_samples: int
    missed_samples: int
    coverage_fraction: float
    coverage_category: str
    tracker_ids: tuple[int, ...]
    identity_switches: int
    fragmentations: int
    absence_only_recoveries: int
    leading_missed_samples: int
    trailing_missed_samples: int
    longest_consecutive_missed_samples: int


@dataclass(frozen=True)
class ContinuityCounts:
    reference_tracks: int
    prediction_tracks: int
    tp: int
    fp: int
    fn: int
    identity_switches: int
    fragmentations: int
    absence_only_recoveries: int
    mostly_tracked: int
    partially_tracked: int
    mostly_lost: int
    never_tracked: int
    precision: float
    recall: float
    mota: float | None
    mean_matched_iou: float | None


@dataclass(frozen=True)
class ClassContinuity:
    class_id: int
    class_name: str
    counts: ContinuityCounts
    references: tuple[ReferenceContinuity, ...]
    frames: tuple[ContinuityFrame, ...]
    identity_switch_events: tuple[IdentitySwitch, ...]
    recoveries: tuple[TrackingRecovery, ...]


@dataclass(frozen=True)
class TrackingContinuityAnalysis:
    protocol: str
    selection_protocol: str
    options: TrackingEvaluationOptions
    reference_id: str
    reference_version: str
    reference_sha256: str
    frame_step: int
    frame_count: int
    empty_reference_frames: int
    tracker_name: str
    tracking_session_id: str
    detection_model_name: str
    coverage: PredictionCoverage
    overall: ContinuityCounts
    per_class: tuple[ClassContinuity, ...]


@dataclass
class _History:
    first_reference: int
    last_reference: int
    reference_samples: int = 0
    matched_samples: int = 0
    first_match: int | None = None
    last_match: int | None = None
    last_match_timestamp: float | None = None
    last_tracker: int | None = None
    tracker_ids: set = field(default_factory=set)
    switches: int = 0
    fragments: int = 0
    absent_recoveries: int = 0
    leading: int = 0
    pending_misses: int = 0
    first_miss: int | None = None
    last_miss: int | None = None
    consecutive: int = 0
    longest: int = 0
    last_miss_index: int | None = None

    def summary(self, class_id, reference_id):
        # Integer comparisons make exact 20% and 80% unambiguous.
        category = ("mostly_tracked" if 5*self.matched_samples >= 4*self.reference_samples
                    else "mostly_lost" if 5*self.matched_samples < self.reference_samples
                    else "partially_tracked")
        return ReferenceContinuity(
            class_id, reference_id, self.first_reference, self.last_reference,
            self.first_match, self.last_match, self.reference_samples, self.matched_samples,
            self.reference_samples-self.matched_samples, self.matched_samples/self.reference_samples,
            category, tuple(sorted(self.tracker_ids)), self.switches, self.fragments,
            self.absent_recoveries, self.leading,
            self.pending_misses if self.first_match is not None else 0, self.longest,
        )


def _match_frame(gt, predictions, previous, threshold):
    """Retain valid prior-sample associations first, then maximize overlap.

    A finite priority larger than all possible summed IoUs implements the
    lexicographic objective for any frame size allowed by the IoU guard.
    Sorted reference and tracker IDs establish stable input order.
    """
    if not gt or not predictions:
        return ()
    sim = _iou(gt, predictions)
    valid = sim >= threshold
    prior_ids = np.array([previous.get(g.reference_track_id,-1) for g in gt],dtype=np.int64)
    tracker_ids = np.array([p.tracker_id for p in predictions],dtype=np.int64)
    prior = prior_ids[:,None] == tracker_ids[None,:]
    scores = np.where(valid, sim + prior * (min(sim.shape)+1), 0.0)
    rows, cols = linear_sum_assignment(-scores)
    return tuple(ContinuityMatch(gt[r].reference_track_id, predictions[c].tracker_id, float(sim[r,c]))
                 for r,c in zip(rows,cols) if valid[r,c])


def _counts(refs, prediction_tracks, tp, fp, fn, iou_sum):
    switches = sum(r.identity_switches for r in refs)
    fragments = sum(r.fragmentations for r in refs)
    return ContinuityCounts(
        len(refs), prediction_tracks, tp, fp, fn, switches, fragments,
        sum(r.absence_only_recoveries for r in refs),
        sum(r.coverage_category=="mostly_tracked" for r in refs),
        sum(r.coverage_category=="partially_tracked" for r in refs),
        sum(r.coverage_category=="mostly_lost" for r in refs),
        sum(r.matched_samples==0 for r in refs),
        tp/max(1,tp+fp), tp/max(1,tp+fn),
        1-(fn+fp+switches)/(tp+fn) if tp+fn else None,
        iou_sum/tp if tp else None,
    )


def _analyze_class(class_id, class_name, aligned, results, options, step):
    histories = {}
    prediction_ids = set()
    switches, recoveries, frame_reports = [], [], []
    previous = {}
    tp = fp = fn = 0
    iou_sum = 0.0
    for (gt, predictions), result in zip(aligned, results):
        f, timestamp = result.frame_index, result.timestamp
        matches = _match_frame(gt, predictions, previous, options.identity_iou_threshold)
        paired = {m.reference_track_id: m for m in matches}
        match_ids = {m.tracker_id for m in matches}
        prediction_ids.update(p.tracker_id for p in predictions)
        missed = tuple(g.reference_track_id for g in gt if g.reference_track_id not in paired)
        unmatched = tuple(p.tracker_id for p in predictions if p.tracker_id not in match_ids)
        frame_reports.append(ContinuityFrame(f,timestamp,class_id,matches,missed,unmatched))
        tp += len(matches)
        fp += len(unmatched)
        fn += len(missed)
        iou_sum += math.fsum(m.iou for m in matches)
        for g in gt:
            rid = g.reference_track_id
            h = histories.setdefault(rid,_History(f,f))
            h.last_reference = f
            h.reference_samples += 1
            m = paired.get(rid)
            if m is None:
                h.consecutive = h.consecutive+1 if h.last_miss_index == f-step else 1
                h.longest = max(h.longest,h.consecutive)
                h.last_miss_index = f
                if h.last_match is None:
                    h.leading += 1
                else:
                    h.pending_misses += 1
                    if h.first_miss is None:
                        h.first_miss = f
                    h.last_miss = f
                continue
            h.matched_samples += 1
            h.consecutive = 0
            h.last_miss_index = None
            if h.last_match is None:
                h.first_match = f
            else:
                between = (f-h.last_match)//step-1
                absent = between-h.pending_misses
                if between:
                    fragmentation = h.pending_misses > 0
                    h.fragments += int(fragmentation)
                    h.absent_recoveries += int(not fragmentation)
                    recoveries.append(TrackingRecovery(
                        class_id,rid,h.last_tracker,m.tracker_id,h.last_match,f,
                        h.last_match_timestamp,timestamp,h.first_miss,h.last_miss,
                        h.pending_misses,absent,fragmentation,
                    ))
                if h.last_tracker != m.tracker_id:
                    h.switches += 1
                    switches.append(IdentitySwitch(
                        class_id,rid,h.last_tracker,m.tracker_id,h.last_match,f,
                        h.last_match_timestamp,timestamp,h.pending_misses,absent,m.iou,
                    ))
            h.last_match, h.last_match_timestamp, h.last_tracker = f,timestamp,m.tracker_id
            h.tracker_ids.add(m.tracker_id)
            h.pending_misses = 0
            h.first_miss = h.last_miss = None
        # A truly empty frame also resets consecutive matching continuity.
        previous = {m.reference_track_id: m.tracker_id for m in matches}

    refs = tuple(h.summary(class_id,rid) for rid,h in sorted(histories.items()))
    return ClassContinuity(class_id,class_name,_counts(refs,len(prediction_ids),tp,fp,fn,iou_sum),
                           refs,tuple(frame_reports),tuple(switches),tuple(recoveries))


def analyze_tracking_continuity(reference: TrackingReference, results,
                                options: TrackingEvaluationOptions | None = None) -> TrackingContinuityAnalysis:
    """Analyze one approved aligned interval without changing any identity.

    The IDF1 IoU threshold option is reused as the continuity match threshold,
    not as an IDF1 assignment. No global trajectory association is used.
    """
    results,options,taxonomy,frames,coverage = _prepare_evaluation_inputs(reference,results,options)
    classes = tuple(_analyze_class(key,name,frames[key],results,options,reference.frame_step)
                    for key,name in taxonomy.items())
    all_refs = tuple(r for c in classes for r in c.references)
    totals = [c.counts for c in classes]
    pooled = _counts(
        all_refs, *(sum(getattr(c,key) for c in totals) for key in ("prediction_tracks","tp","fp","fn")),
        math.fsum(c.tp*c.mean_matched_iou for c in totals if c.tp),
    )
    first = results[0]
    return TrackingContinuityAnalysis(
        CONTINUITY_PROTOCOL,METRIC_PROTOCOL,options,reference.reference_id,reference.reference_version,
        reference.content_sha256,reference.frame_step,len(results),reference.empty_frame_count,
        first.tracker_name,first.tracking_session_id,first.detection_model_name,coverage,pooled,classes,
    )
