"""Strict JSON reference datasets for local trajectory continuity evaluation."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from .evaluation import EvaluationReference, ReferencePair, ReferenceLabel, ContinuityPair
from .gallery import TrackKey


@dataclass(frozen=True)
class ReferenceDataset:
    reference: EvaluationReference
    annotation_source: str
    version: str
    sha256: str


def _unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _fields(value, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError('Unexpected or missing fields')


def load_reference_dataset(path: str | Path) -> ReferenceDataset:
    """Load a versioned, explicitly labelled reference; no inferred negatives."""
    with Path(path).open('rb') as stream:
        raw = stream.read(16 * 1024 * 1024 + 1)
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError('Reference exceeds 16 MiB')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
    _fields(data, ('schema_version', 'reference_id', 'video_id', 'tracking_session_id', 'annotation_source', 'version', 'pairs'))
    if type(data['schema_version']) is not int or data['schema_version'] != 1:
        raise ValueError('Unsupported schema version')
    for name in ('annotation_source', 'version'):
        if not isinstance(data[name], str) or not data[name].strip():
            raise ValueError(f'Invalid {name}')
    if not isinstance(data['pairs'], list):
        raise ValueError('Expected pairs array')
    pairs = []
    for item in data['pairs']:
        _fields(item, ('previous_tracker_id', 'following_tracker_id', 'label'))
        a, b = (TrackKey(data['video_id'], data['tracking_session_id'], item[k]) for k in ('previous_tracker_id', 'following_tracker_id'))
        pairs.append(ReferencePair(ContinuityPair(a, b), ReferenceLabel(item['label'])))
    reference = EvaluationReference(data['reference_id'], data['video_id'], data['tracking_session_id'], tuple(pairs))
    return ReferenceDataset(reference, data['annotation_source'], data['version'], hashlib.sha256(raw).hexdigest())
