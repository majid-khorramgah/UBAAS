"""Reference visibility and missed-track episodes using continuity matching."""
from dataclasses import dataclass
from collections import Counter
import numpy as np
from scipy.optimize import linear_sum_assignment
from src.tracking.continuity import analyze_tracking_continuity

PROTOCOL = 'ubaas-visibility-v2'
BANDS = ('visible', 'partial', 'fully_occluded', 'unknown')


def visibility_band(fraction):
    if fraction is None:
        return 'unknown'
    if fraction == 0:
        return 'fully_occluded'
    return 'visible' if fraction == 1 else 'partial'


@dataclass(frozen=True)
class Episode:
    class_id: int
    reference_track_id: int
    kind: str
    first_frame: int
    last_frame: int
    samples: int
    elapsed_seconds: float
    missed_samples: int
    previous_tracker_id: int | None
    recovery_tracker_id: int | None
    recovery_frame: int | None
    recovery_delay_seconds: float | None
    outcome: str


def analyze_tracking_occlusion(reference, results, options=None, *, recovery_window=5):
    """Read-only diagnostic; absence and unknown visibility never imply occlusion.

    Episodes end at absence or unknown visibility (for occlusion), or at a
    match (for loss). Recovery is assessed over consecutive visible samples (occlusion) or
    consecutive reference-present samples (loss).
    """
    if type(recovery_window) is not int or recovery_window < 1:
        raise ValueError("recovery_window must be a positive integer")
    audit = analyze_tracking_continuity(reference, tuple(results), options)
    pairs = {b: Counter() for b in BANDS}
    counts = {b: {'reference_samples': 0, 'matched_samples': 0} for b in BANDS}
    episodes = []
    for cls in audit.per_class:
        histories = {}
        for ref, frame in zip(reference.frames, cls.frames):
            matched = {m.reference_track_id: m.tracker_id for m in frame.matches}
            for box in ref.boxes:
                if box.class_id != cls.class_id:
                    continue
                rid = box.reference_track_id
                band = visibility_band(box.visibility_fraction)
                tid = matched.get(rid)
                counts[band]['reference_samples'] += 1
                counts[band]['matched_samples'] += int(tid is not None)
                if tid is not None:
                    pairs[band][(cls.class_id, rid, tid)] += 1
                histories.setdefault(rid, []).append((frame.frame_index, frame.timestamp, band, tid))
        for rid, rows in sorted(histories.items()):
            for kind in ('occlusion', 'missed_track'):
                def active(row):
                    return row[2] in ('partial','fully_occluded') if kind == 'occlusion' else row[3] is None
                i = 0
                while i < len(rows):
                    if not active(rows[i]):
                        i += 1
                        continue
                    j = i + 1
                    while j < len(rows) and rows[j][0]-rows[j-1][0] == reference.frame_step and active(rows[j]):
                        j += 1
                    group = rows[i:j]
                    prior = rows[i-1] if i and rows[i][0]-rows[i-1][0] == reference.frame_step else None
                    after = rows[j] if j < len(rows) and rows[j][0]-rows[j-1][0] == reference.frame_step else None
                    old = prior[3] if prior else None
                    new = None
                    outcome = 'censored'
                    for offset in range(recovery_window):
                        k = j + offset
                        if k >= len(rows) or rows[k][0]-rows[k-1][0] != reference.frame_step:
                            break
                        candidate = rows[k]
                        if kind == 'occlusion' and candidate[2] != 'visible':
                            break
                        if candidate[3] is not None:
                            after, new = candidate, candidate[3]
                            outcome = ('matched_no_baseline' if old is None else
                                       'same_id' if old == new else 'different_id')
                            break
                    else:
                        outcome = 'failed_recovery'
                    if new is None:
                        after = None
                    episodes.append(Episode(cls.class_id,rid,kind,group[0][0],group[-1][0],len(group),
                        group[-1][1]-group[0][1],sum(r[3] is None for r in group),old,new,
                        after[0] if after and new is not None else None,
                        after[1]-group[-1][1] if after and new is not None else None,outcome))
                    i = j
    from dataclasses import asdict
    for c in counts.values():
        c['recall'] = c['matched_samples']/c['reference_samples'] if c['reference_samples'] else None
    # Conditional identity score: only predictions attributed by continuity
    # matching to a reference visibility band. Unmatched predictions have no
    # known visibility and are deliberately excluded, not treated as true negatives.
    for band, c in counts.items():
        tp = 0
        for cls in audit.per_class:
            entries = {(r,t): n for (k,r,t),n in pairs[band].items() if k == cls.class_id}
            rr = sorted({r for r,t in entries}); tt = sorted({t for r,t in entries})
            if rr and tt:
                matrix = np.array([[entries.get((r,t),0) for t in tt] for r in rr])
                x,y = linear_sum_assignment(matrix, maximize=True)
                tp += int(matrix[x,y].sum())
        denominator = c['reference_samples'] + c['matched_samples']
        c['conditional_idf1'] = 2*tp/denominator if denominator else None
        c['conditional_idtp'] = tp
        c['conditional_idfp'] = c['matched_samples'] - tp
        c['conditional_idfn'] = c['reference_samples'] - tp
    summary = {}
    for kind in ('occlusion','missed_track'):
        group = [e for e in episodes if e.kind == kind]
        eligible = [e for e in group if e.previous_tracker_id is not None and e.outcome != 'censored']
        recovered = [e for e in eligible if e.recovery_tracker_id is not None]
        summary[kind] = {'episodes':len(group),'eligible':len(eligible),'recovered':len(recovered),
            'censored':sum(e.outcome=='censored' for e in group),
            'mean_recovery_delay_seconds':sum(e.recovery_delay_seconds for e in recovered)/len(recovered) if recovered else None,
            'recovery_rate':len(recovered)/len(eligible) if eligible else None,
            'identity_preservation_rate':sum(e.outcome=='same_id' for e in recovered)/len(recovered) if recovered else None}
    return {'protocol':PROTOCOL,'reference_sha256':audit.reference_sha256,'tracking_session_id':audit.tracking_session_id,
            'recovery_window':recovery_window,'options':asdict(audit.options),'visibility':counts,'summary':summary,'episodes':[asdict(e) for e in episodes]}
