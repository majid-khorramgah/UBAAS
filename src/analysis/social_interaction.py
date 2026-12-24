"""Versioned, descriptive co-participation networks; no inferred interpersonal ties."""
from collections import defaultdict
from dataclasses import dataclass, asdict
from hashlib import sha256
from itertools import combinations
from math import fsum
from src.datasets.manifest import DatasetManifest, positive, canonical
from src.analysis.behaviour_frequency import _coverage

@dataclass(frozen=True, slots=True)
class SocialClass:
    category_id: int
    definition_version: int
    kind: str

    def __post_init__(self):
        positive(self.category_id)
        positive(self.definition_version)
        if self.kind not in ('SOCIAL', 'GROUP'):
            raise ValueError('Unknown operational class')

@dataclass(frozen=True, slots=True)
class Participation:
    subject_id: int
    event_ids: tuple[int, ...]
    total_duration: float
    net_duration: float
    degree: int

@dataclass(frozen=True, slots=True)
class SharedEdge:
    subjects: tuple[int, int]
    event_ids: tuple[int, ...]
    total_duration: float
    net_duration: float

@dataclass(frozen=True, slots=True)
class SocialSummary:
    definition: SocialClass
    event_ids: tuple[int, ...]
    point_events: int
    total_duration: float
    mean_duration: float | None
    group_sizes: tuple[tuple[int, int], ...]
    participants: tuple[Participation, ...]
    edges: tuple[SharedEdge, ...]
    components: tuple[tuple[int, ...], ...]
    density: float | None

@dataclass(frozen=True, slots=True)
class SocialReport:
    manifest_sha256: str
    classes: tuple[SocialSummary, ...]
    excluded_event_ids: tuple[int, ...]

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def _duration(events):
    groups = defaultdict(list)
    for e in events:
        groups[e.video_id].append((e.start, e.end))
    return fsum(e.end-e.start for e in events), _coverage(groups)


def analyze_social(manifest: DatasetManifest, definitions: tuple[SocialClass, ...]):
    """Explicit version mapping; edges mean shared event membership, not direct ties.

    GROUP is summarized without pair projection. SOCIAL projection is descriptive.
    """
    if not isinstance(manifest, DatasetManifest):
        raise ValueError('Expected manifest')
    if type(definitions) is not tuple or not 1 <= len(definitions) <= 10000:
        raise ValueError('Invalid definitions')
    mapping = {}
    for d in definitions:
        if not isinstance(d, SocialClass):
            raise ValueError('Invalid definition')
        key = d.category_id, d.definition_version
        if key in mapping:
            raise ValueError('Duplicate definition')
        mapping[key] = d
    grouped = defaultdict(list)
    excluded = []
    hashes = {}
    budget = 0
    for e in manifest.samples:
        if hashes.setdefault(e.video_sha256, e.video_id) != e.video_id:
            raise ValueError('Duplicate video source')
        key = e.category_id, e.definition_version
        if key not in mapping:
            excluded.append(e.event_id)
            continue
        n = len(e.subject_ids)
        if n < 2 or (mapping[key].kind == 'GROUP' and e.start == e.end):
            raise ValueError('Invalid social event cardinality or duration')
        budget += n + (n*(n-1)//2 if mapping[key].kind == 'SOCIAL' else 0)
        if budget > 1000000:
            raise ValueError('Participation budget exceeded')
        grouped[key].append(e)
    results = []
    for key, definition in sorted(mapping.items()):
        events = grouped[key]
        members, pairs, sizes = defaultdict(list), defaultdict(list), defaultdict(int)
        for e in events:
            sizes[len(e.subject_ids)] += 1
            for s in e.subject_ids:
                members[s].append(e)
            if definition.kind == 'SOCIAL':
                for pair in combinations(e.subject_ids, 2):
                    pairs[pair].append(e)
        neighbours = {s:set() for s in members}
        edges = []
        for (a,b), es in sorted(pairs.items()):
            neighbours[a].add(b)
            neighbours[b].add(a)
            edges.append(SharedEdge((a,b), tuple(e.event_id for e in es), *_duration(es)))
        participants = tuple(Participation(s, tuple(e.event_id for e in es), *_duration(es), len(neighbours[s])) for s,es in sorted(members.items()))
        components = []
        if definition.kind == 'SOCIAL':
            seen = set()
            for s in sorted(members):
                if s in seen:
                    continue
                stack, component = [s], []
                seen.add(s)
                while stack:
                    a = stack.pop()
                    component.append(a)
                    for b in neighbours[a] - seen:
                        seen.add(b)
                        stack.append(b)
                components.append(tuple(sorted(component)))
        n = len(members)
        durations = [e.end-e.start for e in events if e.end>e.start]
        total = fsum(durations)
        results.append(SocialSummary(definition, tuple(e.event_id for e in events), len(events)-len(durations), total, total/len(durations) if durations else None, tuple(sorted(sizes.items())), participants, tuple(edges), tuple(components), 2*len(edges)/(n*(n-1)) if n>1 and definition.kind=='SOCIAL' else None))
    return SocialReport(manifest.sha256, tuple(results), tuple(excluded))
