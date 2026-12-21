"""Reference visibility and missed-track episodes using continuity matching."""
from dataclasses import dataclass
from src.tracking.continuity import analyze_tracking_continuity

PROTOCOL = 'ubaas-visibility-v1'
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


def analyze_tracking_occlusion(reference, results, options=None):
    """Read-only diagnostic; absence and unknown visibility never imply occlusion.

    Episodes end at absence or unknown visibility (for occlusion), or at a
    match (for loss). Recovery is assessed only at the next sampled frame.
    """
    audit = analyze_tracking_continuity(reference, results, options)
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
                    new = after[3] if after else None
                    if after is None or (kind == 'occlusion' and after[2] == 'unknown'):
                        outcome = 'censored'
                        after = None
                        new = None
                    elif new is None:
                        outcome = 'not_recovered_next_sample'
                    elif old is None:
                        outcome = 'matched_no_baseline'
                    else:
                        outcome = 'same_id' if old == new else 'different_id'
                    episodes.append(Episode(cls.class_id,rid,kind,group[0][0],group[-1][0],len(group),
                        group[-1][1]-group[0][1],sum(r[3] is None for r in group),old,new,
                        after[0] if after and new is not None else None,
                        after[1]-group[-1][1] if after and new is not None else None,outcome))
                    i = j
    from dataclasses import asdict
    for c in counts.values():
        c['recall'] = c['matched_samples']/c['reference_samples'] if c['reference_samples'] else None
    summary = {}
    for kind in ('occlusion','missed_track'):
        group = [e for e in episodes if e.kind == kind]
        eligible = [e for e in group if e.previous_tracker_id is not None and e.outcome != 'censored']
        recovered = [e for e in eligible if e.recovery_tracker_id is not None]
        summary[kind] = {'episodes':len(group),'eligible':len(eligible),'recovered':len(recovered),
            'recovery_rate':len(recovered)/len(eligible) if eligible else None,
            'identity_preservation_rate':sum(e.outcome=='same_id' for e in recovered)/len(recovered) if recovered else None}
    return {'protocol':PROTOCOL,'reference_sha256':audit.reference_sha256,'tracking_session_id':audit.tracking_session_id,
            'options':asdict(audit.options),'visibility':counts,'summary':summary,'episodes':[asdict(e) for e in episodes]}
