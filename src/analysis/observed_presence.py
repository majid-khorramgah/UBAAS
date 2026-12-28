"""Frame-evidence summaries; never infer uninterrupted presence across gaps."""
from collections import defaultdict
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class PresenceSummary:
    unique_subjects: int
    tracks: int
    unassigned_tracks: int
    observed_subject_seconds: float
    unassigned_track_seconds: float
    identities_with_observations: int

def summarize_presence(tracks,boxes,fps):
    """tracks: (track_id, subject_id), boxes: (track_id, frame).
    Each observed CFR frame represents one sample interval of 1/fps.
    Distinct frames are unioned across tracks of the same subject.
    No duration is inferred between observations.
    """
    if type(fps) not in (int,float) or not isfinite(fps) or fps<=0:raise ValueError("Valid CFR fps required")
    identities=dict(tracks)
    groups=defaultdict(set)
    for tid,frame in boxes:
        if tid not in identities or type(frame) is not int or frame<0:raise ValueError("Invalid observed frame identity")
        sid=identities[tid];groups[("subject",sid) if sid is not None else ("unassigned",tid)].add(frame)
    return PresenceSummary(len({s for s in identities.values() if s is not None}),len(identities),
        sum(s is None for s in identities.values()),
        sum(len(frames) for (kind,_),frames in groups.items() if kind=="subject")/fps,
        sum(len(frames) for (kind,_),frames in groups.items() if kind=="unassigned")/fps,len(groups))
