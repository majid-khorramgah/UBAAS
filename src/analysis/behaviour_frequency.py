"""Descriptive statistics over versioned event references, not approval authority."""
from dataclasses import dataclass, asdict
from collections import defaultdict, Counter
from statistics import mean, median, pstdev
from math import isfinite, fsum
from hashlib import sha256
from src.datasets.manifest import DatasetManifest, positive, digest, canonical


@dataclass(frozen=True, slots=True)
class Observation:
    project_id: int
    video_id: int
    video_sha256: str
    start: float
    end: float

    def __post_init__(self):
        positive(self.project_id)
        positive(self.video_id)
        digest(self.video_sha256)
        for name in ('start', 'end'):
            v = getattr(self, name)
            if type(v) not in (int, float) or not isfinite(v) or v < 0:
                raise ValueError('Invalid observation timestamp')
            object.__setattr__(self, name, float(v) if v else 0.0)
        if self.end <= self.start:
            raise ValueError('Observation must have positive duration')


def _union(intervals):
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


def _coverage(groups):
    return fsum(b-a for intervals in groups.values() for a,b in _union(intervals))


def _concurrent(samples):
    # Distinct versioned classes active in the same video, not necessarily same subject.
    by_video = defaultdict(list)
    for s in samples:
        if s.end > s.start:
            key = (s.category_id, s.definition_version)
            by_video[s.video_id].extend(((s.start,key,1),(s.end,key,-1)))
    durations = []
    for changes in by_video.values():
        active = Counter()
        previous = 0.0
        for t,k,delta in sorted(changes):
            if len(active) >= 2:
                durations.append(t-previous)
            active[k] += delta
            if not active[k]:
                del active[k]
            previous = t
    return fsum(durations)


@dataclass(frozen=True, slots=True)
class ClassStatistics:
    category_id: int
    definition_version: int
    frequency: int
    relative_frequency: float
    point_events: int
    duration_events: int
    total_duration: float
    mean_duration: float | None
    median_duration: float | None
    min_duration: float | None
    max_duration: float | None
    std_duration: float | None
    unique_subjects: int
    net_video_duration: float
    net_subject_duration: float
    events_per_observation_hour: float | None


@dataclass(frozen=True, slots=True)
class FrequencyReport:
    manifest_sha256: str
    observations: tuple[Observation, ...] | None
    observation_seconds: float | None
    classes: tuple[ClassStatistics, ...]
    total_events: int
    total_duration: float
    net_video_duration: float
    net_subject_duration: float
    concurrent_video_duration: float

    def to_json(self):
        return canonical({'schema_version':1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def _durations(samples):
    video, subject = defaultdict(list), defaultdict(list)
    for s in samples:
        if s.end > s.start:
            interval = (s.start,s.end)
            video[s.video_id].append(interval)
            for sid in s.subject_ids:
                subject[s.video_id,sid].append(interval)
    return _coverage(video), _coverage(subject)


def analyze_frequency(manifest: DatasetManifest, *, observations: tuple[Observation,...] | None = None):
    if not isinstance(manifest, DatasetManifest):
        raise ValueError('Expected DatasetManifest')
    # Reject duplicate byte-identical sources under different video IDs rather than double count exposure.
    hashes, videos = {}, {}
    def scope(video, h):
        if hashes.setdefault(h,video) != video or videos.setdefault(video,h) != h:
            raise ValueError('Ambiguous video identity')
    for s in manifest.samples:
        scope(s.video_id,s.video_sha256)
    seconds = None
    if observations is not None:
        if type(observations) is not tuple or not 1 <= len(observations) <= 100000:
            raise ValueError('Invalid observations')
        groups = defaultdict(list)
        for o in observations:
            if not isinstance(o, Observation) or o.project_id != manifest.project_id:
                raise ValueError('Invalid observation scope')
            scope(o.video_id,o.video_sha256)
            groups[o.video_id].append((o.start,o.end))
        from bisect import bisect_right
        merged = {k:_union(v) for k,v in groups.items()}
        starts = {k:[a for a,b in v] for k,v in merged.items()}
        for s in manifest.samples:
            intervals = merged.get(s.video_id,[])
            i = bisect_right(starts.get(s.video_id,[]),s.start)-1
            if i < 0 or s.end > intervals[i][1]:
                raise ValueError('Event outside observation coverage')
        seconds = _coverage(groups)
        observations = tuple(sorted(set(observations),key=lambda o:(o.video_id,o.start,o.end)))
    grouped = defaultdict(list)
    for s in manifest.samples:
        grouped[s.category_id,s.definition_version].append(s)
    rows = []
    for (cid,dv), samples in sorted(grouped.items()):
        ds = [s.end-s.start for s in samples if s.end>s.start]
        n = len(samples)
        v,u = _durations(samples)
        rows.append(ClassStatistics(cid,dv,n,n/len(manifest.samples),n-len(ds),len(ds),fsum(ds),mean(ds) if ds else None,median(ds) if ds else None,min(ds) if ds else None,max(ds) if ds else None,pstdev(ds) if ds else None,len({sid for s in samples for sid in s.subject_ids}),v,u,n/seconds*3600 if seconds is not None else None))
    v,u = _durations(manifest.samples)
    report = FrequencyReport(manifest.sha256,observations,seconds,tuple(rows),len(manifest.samples),fsum(r.total_duration for r in rows),v,u,_concurrent(manifest.samples))
    report.to_json()  # reject nonfinite results
    return report
