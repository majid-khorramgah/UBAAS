"""Descriptive statistics of positive event references, not training permission."""
from collections import defaultdict
from dataclasses import dataclass, asdict
from hashlib import sha256
from math import fsum
from .manifest import DatasetManifest, canonical, positive
from .splitting import DatasetSplit
from .leakage import audit_split


@dataclass(frozen=True, slots=True)
class ClassStats:
    category_id: int
    definition_version: int
    events: int
    point_events: int
    duration_seconds: float
    subjects: int
    videos: int
    fraction: float
    rare: bool


@dataclass(frozen=True, slots=True)
class PartitionStats:
    name: str
    events: int
    classes: tuple[ClassStats, ...]
    imbalance_ratio: float | None


@dataclass(frozen=True, slots=True)
class DistributionReport:
    manifest_sha256: str
    split_sha256: str | None
    audit_sha256: str | None
    minimum_events: int
    partitions: tuple[PartitionStats, ...]

    @property
    def eligible_for_training(self):
        return False

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def analyze_distribution(manifest: DatasetManifest, split: DatasetSplit | None = None,
                         *, minimum_events: int = 10,
                         expected_classes: tuple[tuple[int, int], ...] = ()) -> DistributionReport:
    """Count event references by category AND definition version; no negative labels inferred."""
    if not isinstance(manifest, DatasetManifest):
        raise ValueError('Invalid manifest')
    positive(minimum_events)
    if type(expected_classes) is not tuple or len(expected_classes) > 100000:
        raise ValueError('Invalid expected classes')
    keys = set()
    for key in expected_classes:
        if type(key) is not tuple or len(key) != 2:
            raise ValueError('Expected category/version pair')
        for value in key:
            positive(value)
        if key in keys:
            raise ValueError('Duplicate expected class')
        keys.add(key)
    rows = {s.sample_id: s for s in manifest.samples}
    keys.update((s.category_id, s.definition_version) for s in rows.values())
    groups = [('all', manifest.samples)]
    audit = None
    if split is not None:
        audit = audit_split(manifest, split)
        if not audit.passed:
            raise ValueError('Split failed leakage audit')
        groups.extend((name, tuple(rows[sid] for sid in getattr(split, name)))
                      for name in ('train', 'validation', 'test'))
    result = []
    for name, samples in groups:
        buckets = defaultdict(list)
        for s in samples:
            buckets[s.category_id, s.definition_version].append(s)
        stats = []
        for category, version in sorted(keys):
            items = buckets[category, version]
            count = len(items)
            stats.append(ClassStats(category, version, count,
                sum(s.start == s.end for s in items),
                fsum(s.end - s.start for s in items),
                len({x for s in items for x in s.subject_ids}),
                len({s.video_sha256 for s in items}),
                count / len(samples) if samples else 0.0,
                count < minimum_events))
        counts = [s.events for s in stats]
        ratio = max(counts) / min(counts) if counts and min(counts) else None
        result.append(PartitionStats(name, len(samples), tuple(stats), ratio))
    return DistributionReport(manifest.sha256, split.sha256 if split else None,
                              audit.sha256 if audit else None, minimum_events, tuple(result))
