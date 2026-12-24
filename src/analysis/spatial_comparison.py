"""Descriptive comparisons of explicitly assigned events in observation segments."""
from dataclasses import dataclass, asdict
from collections import defaultdict
from hashlib import sha256
from src.datasets.manifest import DatasetManifest, positive, canonical
from src.analysis.behaviour_frequency import Observation, analyze_frequency, FrequencyReport


@dataclass(frozen=True, slots=True)
class Segment:
    segment_id: int
    location: str
    window: Observation

    def __post_init__(self):
        positive(self.segment_id)
        if not isinstance(self.location, str) or not self.location.strip() or len(self.location)>500 or '\x00' in self.location:
            raise ValueError('Invalid location')
        if not isinstance(self.window, Observation):
            raise ValueError('Invalid observation')


@dataclass(frozen=True, slots=True)
class Assignment:
    sample_id: str
    segment_id: int

    def __post_init__(self):
        from src.datasets.manifest import digest
        digest(self.sample_id)
        positive(self.segment_id)


@dataclass(frozen=True, slots=True)
class SegmentSummary:
    segment: Segment
    event_ids: tuple[int, ...]
    unique_subjects: int
    statistics: FrequencyReport | None
    # Includes zero counts for classes present elsewhere in the manifest.
    class_counts: tuple[tuple[int,int,int], ...]
    events_per_hour: float


@dataclass(frozen=True, slots=True)
class SpatialReport:
    manifest_sha256: str
    assignments: tuple[Assignment, ...]
    segments: tuple[SegmentSummary, ...]
    unassigned_event_ids: tuple[int, ...]

    def to_json(self):
        return canonical({'schema_version':1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def compare_segments(manifest: DatasetManifest, segments: tuple[Segment,...], assignments: tuple[Assignment,...]) -> SpatialReport:
    """Use explicit revision-bound assignments; never infer or clip events."""
    if not isinstance(manifest, DatasetManifest):
        raise ValueError('Expected manifest')
    if type(segments) is not tuple or not 1 <= len(segments) <= 100000 or type(assignments) is not tuple or len(assignments)>len(manifest.samples):
        raise ValueError('Invalid inputs')
    videos, hashes, by_id, windows = {}, {}, {}, defaultdict(list)
    def scope(v,h):
        if videos.setdefault(v,h)!=h or hashes.setdefault(h,v)!=v:
            raise ValueError('Ambiguous video identity')
    samples = {s.sample_id:s for s in manifest.samples}
    for s in manifest.samples:
        scope(s.video_id,s.video_sha256)
    for seg in segments:
        if not isinstance(seg,Segment) or seg.segment_id in by_id or seg.window.project_id!=manifest.project_id:
            raise ValueError('Invalid segment scope or duplicate ID')
        w=seg.window
        scope(w.video_id,w.video_sha256)
        by_id[seg.segment_id]=seg
        windows[w.video_id].append((w.start,w.end))
    for intervals in windows.values():
        previous=-1
        for start,end in sorted(intervals):
            if start<previous:
                raise ValueError('Overlapping segment observation windows')
            previous=end
    assigned=set()
    groups=defaultdict(list)
    for a in assignments:
        if not isinstance(a,Assignment) or a.sample_id not in samples or a.sample_id in assigned or a.segment_id not in by_id:
            raise ValueError('Invalid or duplicate assignment')
        s=samples[a.sample_id]; w=by_id[a.segment_id].window
        if s.video_id!=w.video_id or s.video_sha256!=w.video_sha256 or s.start<w.start or s.end>w.end or s.start>=w.end:
            raise ValueError('Event outside assigned segment')
        assigned.add(a.sample_id)
        groups[a.segment_id].append(s)
    classes=sorted({(s.category_id,s.definition_version) for s in manifest.samples})
    # Bound dense output before constructing zero-count rows.
    if len(classes)*len(segments)>1000000:
        raise ValueError('Comparison matrix too large')
    rows=[]
    for sid,seg in sorted(by_id.items()):
        ss=groups[sid]; w=seg.window
        stats=analyze_frequency(DatasetManifest(manifest.project_id,manifest.dataset_id,manifest.version,tuple(ss)),observations=(w,)) if ss else None
        counts={(c.category_id,c.definition_version):c.frequency for c in stats.classes} if stats else {}
        rows.append(SegmentSummary(seg,tuple(sorted(s.event_id for s in ss)),len({x for s in ss for x in s.subject_ids}),stats,tuple((c,d,counts.get((c,d),0)) for c,d in classes),len(ss)/(w.end-w.start)*3600))
    report=SpatialReport(manifest.sha256,tuple(sorted(assignments,key=lambda a:a.sample_id)),tuple(rows),tuple(sorted(s.event_id for k,s in samples.items() if k not in assigned)))
    report.to_json()
    return report
