"""Immutable references to research samples; never a training authorization."""
from dataclasses import dataclass, asdict
import hashlib
import json
import math
import re


def positive(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Expected positive integer')


def digest(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        raise ValueError('Expected SHA256')


def ids(value):
    if type(value) is not tuple or not value:
        raise ValueError('Expected nonempty tuple of IDs')
    for x in value:
        positive(x)
    if tuple(sorted(set(value))) != value:
        raise ValueError('IDs must be sorted and unique')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


@dataclass(frozen=True, slots=True)
class SampleReference:
    project_id: int
    video_id: int
    video_sha256: str
    event_id: int
    annotation_revision: int
    subject_ids: tuple[int, ...]
    track_ids: tuple[int, ...]
    category_id: int
    definition_version: int
    start: float
    end: float

    def __post_init__(self):
        for v in (self.project_id, self.video_id, self.event_id, self.annotation_revision, self.category_id, self.definition_version):
            positive(v)
        digest(self.video_sha256)
        ids(self.subject_ids)
        ids(self.track_ids)
        for name in ('start', 'end'):
            v = getattr(self, name)
            if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
                raise ValueError('Invalid timestamp')
            object.__setattr__(self, name, float(v) if v else 0.0)
        if self.end < self.start:
            raise ValueError('Reversed interval')

    @property
    def sample_id(self):
        return hashlib.sha256(canonical(asdict(self))).hexdigest()


@dataclass(frozen=True, slots=True)
class DatasetManifest:
    project_id: int
    dataset_id: str
    version: int
    samples: tuple[SampleReference, ...]

    def __post_init__(self):
        positive(self.project_id)
        positive(self.version)
        if not isinstance(self.dataset_id, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', self.dataset_id):
            raise ValueError('Invalid dataset ID')
        if type(self.samples) is not tuple or not 1 <= len(self.samples) <= 100000:
            raise ValueError('Invalid sample count')
        events, videos = set(), {}
        for s in self.samples:
            if not isinstance(s, SampleReference) or s.project_id != self.project_id:
                raise ValueError('Invalid sample scope')
            if s.event_id in events:
                raise ValueError('Duplicate event or conflicting revision')
            events.add(s.event_id)
            if videos.setdefault(s.video_id, s.video_sha256) != s.video_sha256:
                raise ValueError('Conflicting video hash')
        object.__setattr__(self, 'samples', tuple(sorted(self.samples, key=lambda s: s.event_id)))

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return hashlib.sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False

    @classmethod
    def from_json(cls, payload, *, expected_sha256):
        digest(expected_sha256)
        if type(payload) is not bytes or len(payload) > 64 * 1024 * 1024:
            raise ValueError('Invalid manifest payload')
        if hashlib.sha256(payload).hexdigest() != expected_sha256:
            raise ValueError('Manifest integrity mismatch')
        def unique(pairs):
            result = {}
            for k, v in pairs:
                if k in result:
                    raise ValueError('Duplicate JSON key')
                result[k] = v
            return result
        data = json.loads(payload, object_pairs_hook=unique)
        if not isinstance(data, dict) or set(data) != {'schema_version','project_id','dataset_id','version','samples'} or type(data['schema_version']) is not int or data['schema_version'] != 1:
            raise ValueError('Unsupported manifest schema')
        if not isinstance(data['samples'], list):
            raise ValueError('Invalid samples')
        try:
            samples = tuple(SampleReference(**{**s, 'subject_ids': tuple(s['subject_ids']), 'track_ids': tuple(s['track_ids'])}) for s in data['samples'])
            manifest = cls(data['project_id'], data['dataset_id'], data['version'], samples)
        except (TypeError, KeyError) as exc:
            raise ValueError('Invalid sample schema') from exc
        if manifest.to_json() != payload:
            raise ValueError('Noncanonical manifest')
        return manifest
