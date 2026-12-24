"""Video-relative temporal distributions with explicit observation exposure."""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, asdict, replace
from hashlib import sha256
from math import fsum, isfinite
from src.datasets.manifest import DatasetManifest, canonical
from src.analysis.behaviour_frequency import Observation, _union, _concurrent


@dataclass(frozen=True, slots=True)
class TemporalClass:
    category_id: int
    definition_version: int
    onsets: int
    active_events: int
    point_events: int
    duration_seconds: float
    unique_subjects: int
    onsets_per_hour: float | None


@dataclass(frozen=True, slots=True)
class TemporalBin:
    start: float
    end: float
    observation_seconds: float
    classes: tuple[TemporalClass, ...]
    concurrent_video_seconds: float


@dataclass(frozen=True, slots=True)
class TemporalReport:
    manifest_sha256: str
    observations: tuple[Observation, ...]
    edges: tuple[float, ...]
    bins: tuple[TemporalBin, ...]

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False

    def peak_onsets(self, category_id, definition_version):
        """All tied positive peak onset bins; no peak for an absent class."""
        counts = [next((c.onsets for c in b.classes if
                        (c.category_id, c.definition_version) ==
                        (category_id, definition_version)), 0) for b in self.bins]
        maximum = max(counts, default=0)
        return tuple(b for b, n in zip(self.bins, counts) if n == maximum and n > 0)


def analyze_temporal(manifest: DatasetManifest, *, edges: tuple[float, ...],
                     observations: tuple[Observation, ...]) -> TemporalReport:
    """Pool elapsed video time, not wall-clock time; half-open bins and windows.

    All events and observation windows must be covered by the requested edges.
    Duration events contribute clipped duration; points contribute zero duration.
    """
    if not isinstance(manifest, DatasetManifest):
        raise ValueError('Expected DatasetManifest')
    if type(edges) is not tuple or not 2 <= len(edges) <= 10001:
        raise ValueError('Invalid bin edges')
    if any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in edges):
        raise ValueError('Invalid bin timestamp')
    edges = tuple(float(x) if x else 0.0 for x in edges)
    if any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError('Edges must strictly increase')
    if type(observations) is not tuple or not 1 <= len(observations) <= 100000:
        raise ValueError('Invalid observations')
    videos, hashes, groups = {}, {}, defaultdict(list)
    for o in observations:
        if not isinstance(o, Observation) or o.project_id != manifest.project_id:
            raise ValueError('Invalid observation scope')
        if o.start < edges[0] or o.end > edges[-1]:
            raise ValueError('Observation outside bin range')
        if videos.setdefault(o.video_id, o.video_sha256) != o.video_sha256 or hashes.setdefault(o.video_sha256, o.video_id) != o.video_id:
            raise ValueError('Ambiguous video identity')
        groups[o.video_id].append((o.start, o.end))
    merged = {v: _union(w) for v, w in groups.items()}
    starts = {v: [a for a, b in w] for v, w in merged.items()}
    exposure = [[] for _ in edges[:-1]]
    fragments = [[] for _ in edges[:-1]]
    work = 0
    def indices(a, b):
        first = bisect_right(edges, a)-1
        if a == b:
            return range(first, first+1)
        from bisect import bisect_left
        return range(first, bisect_left(edges, b))
    for windows in merged.values():
        for a, b in windows:
            ix = indices(a, b)
            work += len(ix)
            if work > 1000000:
                raise ValueError('Temporal analysis work limit exceeded')
            for i in ix:
                exposure[i].append(min(b, edges[i+1])-max(a, edges[i]))
    keys = sorted({(s.category_id, s.definition_version) for s in manifest.samples})
    if len(keys)*(len(edges)-1) > 1000000:
        raise ValueError('Temporal report size limit exceeded')
    for s in manifest.samples:
        if videos.get(s.video_id) != s.video_sha256:
            raise ValueError('Event video not observed')
        j = bisect_right(starts[s.video_id], s.start)-1
        if j < 0 or s.start >= merged[s.video_id][j][1] or s.end > merged[s.video_id][j][1]:
            raise ValueError('Event outside observation coverage')
        ix = indices(s.start, s.end)
        work += len(ix)
        if work > 1000000:
            raise ValueError('Temporal analysis work limit exceeded')
        for i in ix:
            fragments[i].append((s, replace(s, start=max(s.start, edges[i]), end=min(s.end, edges[i+1]))))
    bins = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        seconds = fsum(exposure[i])
        grouped = defaultdict(list)
        for original, clipped in fragments[i]:
            grouped[original.category_id, original.definition_version].append((original, clipped))
        rows = []
        for cid, dv in keys:
            pairs = grouped[cid, dv]
            onsets = sum(a <= s.start < b for s, _ in pairs)
            rows.append(TemporalClass(cid, dv, onsets, len(pairs),
                        sum(s.start == s.end for s, _ in pairs),
                        fsum(c.end-c.start for _, c in pairs),
                        len({sid for s, _ in pairs for sid in s.subject_ids}),
                        onsets/seconds*3600 if seconds else None))
        bins.append(TemporalBin(a, b, seconds, tuple(rows),
                               _concurrent([c for _, c in fragments[i]])))
    report = TemporalReport(manifest.sha256, tuple(sorted(set(observations), key=lambda o: (o.video_id,o.start,o.end))), edges, tuple(bins))
    report.to_json()
    return report
