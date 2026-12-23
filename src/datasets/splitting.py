"""Deterministic, group-preserving reference splits; not training authorization."""
from dataclasses import dataclass, asdict
from enum import Enum
import hashlib
import math
import random
from .manifest import DatasetManifest, canonical


class SplitMode(str, Enum):
    VIDEO = 'video'
    SUBJECT = 'subject'
    INDEPENDENT_RANGE = 'independent_range'


@dataclass(frozen=True, slots=True)
class SplitPolicy:
    mode: SplitMode = SplitMode.VIDEO
    ratios: tuple[float, float, float] = (.70, .15, .15)
    seed: int = 42
    gap: float = 0.0

    def __post_init__(self):
        if not isinstance(self.mode, SplitMode):
            raise ValueError('Invalid mode')
        if type(self.ratios) is not tuple or len(self.ratios) != 3 or any(type(x) not in (int,float) or not math.isfinite(x) or x <= 0 for x in self.ratios) or not math.isclose(sum(self.ratios), 1, abs_tol=1e-9, rel_tol=0):
            raise ValueError('Expected three positive ratios summing to one')
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError('Invalid seed')
        if type(self.gap) not in (int,float) or not math.isfinite(self.gap) or self.gap < 0:
            raise ValueError('Invalid gap')
        if self.mode != SplitMode.INDEPENDENT_RANGE and self.gap:
            raise ValueError('Gap applies only to range mode')


@dataclass(frozen=True, slots=True)
class DatasetSplit:
    manifest_sha256: str
    policy: SplitPolicy
    train: tuple[str, ...]
    validation: tuple[str, ...]
    test: tuple[str, ...]

    @property
    def sha256(self):
        return hashlib.sha256(canonical({'schema_version':1, **asdict(self)})).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def split_manifest(manifest: DatasetManifest, policy: SplitPolicy = SplitPolicy()) -> DatasetSplit:
    if not isinstance(manifest, DatasetManifest) or not isinstance(policy, SplitPolicy):
        raise ValueError('Invalid manifest or policy')
    samples = manifest.samples
    parent = list(range(len(samples)))
    size = [1] * len(samples)
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(a,b):
        a,b = root(a),root(b)
        if a != b:
            if size[a] < size[b]:
                a,b = b,a
            parent[b] = a
            size[a] += size[b]
    seen = {}
    ranges = {}
    for i,s in enumerate(samples):
        # All modes preserve known research subjects and track IDs.
        keys = [('subject',x) for x in s.subject_ids] + [('track',x) for x in s.track_ids]
        if policy.mode == SplitMode.VIDEO:
            keys += [('video',s.video_sha256)]
        for key in keys:
            union(i, seen.setdefault(key,i))
        # Even subject mode must not split overlapping source intervals.
        if policy.mode != SplitMode.VIDEO:
            ranges.setdefault(s.video_sha256, []).append((s.start,s.end,i))
    for intervals in ranges.values():
        end = -1.0
        anchor = None
        for start,stop,i in sorted(intervals):
            if anchor is not None and start - end <= policy.gap:
                union(anchor,i)
            else:
                anchor = i
            end = max(end,stop)
    groups = {}
    for i,s in enumerate(samples):
        groups.setdefault(root(i), []).append(s.sample_id)
    if len(groups) < 3:
        raise ValueError('At least three independent groups required')
    blocks = list(groups.values())
    random.Random(policy.seed).shuffle(blocks)
    blocks.sort(key=len, reverse=True)
    partitions = [[],[],[]]
    targets = [len(samples)*r for r in policy.ratios]
    for i,block in enumerate(blocks):
        empty = [j for j,p in enumerate(partitions) if not p]
        choices = empty if len(blocks)-i == len(empty) else range(3)
        # Minimize incremental squared deviation from requested counts.
        j = min(choices, key=lambda j: (2*(len(partitions[j])-targets[j])+len(block),j))
        partitions[j].extend(block)
    return DatasetSplit(manifest.sha256, policy, *(tuple(sorted(p)) for p in partitions))
