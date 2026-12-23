"""Immutable reference bundles and explicit, hash-linked dataset history."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from datetime import datetime, timezone
from .manifest import DatasetManifest, canonical, digest
from .splitting import DatasetSplit
from .leakage import audit_split
from .distribution import analyze_distribution


@dataclass(frozen=True, slots=True)
class VersionRecord:
    project_id: int
    dataset_id: str
    version: int
    parent_sha256: str | None
    manifest_sha256: str
    split_sha256: str
    audit_sha256: str
    distribution_sha256: str
    code_sha256: str
    reviewer: str
    reason: str
    timestamp: str
    added: tuple[int, ...]
    removed: tuple[int, ...]
    changed: tuple[int, ...]

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False


@dataclass(frozen=True, slots=True)
class VersionBundle:
    record: VersionRecord
    manifest: DatasetManifest
    split: DatasetSplit
    audit_json: bytes
    distribution_json: bytes

    def to_json(self):
        return canonical({'record': self.record.to_json().decode('ascii'),
                          'manifest': self.manifest.to_json().decode('ascii'),
                          'split': canonical({'schema_version': 1, **asdict(self.split)}).decode('ascii'),
                          'audit': self.audit_json.decode('ascii'),
                          'distribution': self.distribution_json.decode('ascii')})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def register_version(manifest, split, *, code_sha256, reviewer, reason,
                     confirmed, history=(), minimum_events=10, expected_classes=()):
    """Return a new bundle; caller retains prior bundles and controls persistence."""
    if not isinstance(manifest, DatasetManifest) or not isinstance(split, DatasetSplit):
        raise ValueError('Invalid inputs')
    digest(code_sha256)
    if confirmed is not True:
        raise ValueError('Explicit confirmation required')
    for value in (reviewer, reason):
        if not isinstance(value, str) or not value.strip() or len(value)>500 or '\x00' in value:
            raise ValueError('Invalid review metadata')
    if type(history) is not tuple or len(history) != manifest.version-1:
        raise ValueError('Incomplete history')
    previous = None
    for index, bundle in enumerate(history, 1):
        if not isinstance(bundle, VersionBundle):
            raise ValueError('Invalid history bundle')
        r = bundle.record
        if (r.project_id,r.dataset_id,r.version) != (manifest.project_id,manifest.dataset_id,index) or (bundle.manifest.project_id,bundle.manifest.dataset_id,bundle.manifest.version) != (r.project_id,r.dataset_id,index):
            raise ValueError('History scope mismatch')
        if r.parent_sha256 != (previous.sha256 if previous else None):
            raise ValueError('Broken history chain')
        if (r.manifest_sha256,r.split_sha256,r.audit_sha256,r.distribution_sha256) != (bundle.manifest.sha256,bundle.split.sha256,sha256(bundle.audit_json).hexdigest(),sha256(bundle.distribution_json).hexdigest()):
            raise ValueError('History integrity mismatch')
        previous = bundle
    audit = audit_split(manifest, split)
    if not audit.passed:
        raise ValueError('Split failed leakage audit')
    distribution = analyze_distribution(manifest, split, minimum_events=minimum_events, expected_classes=expected_classes)
    old = {s.event_id:s for s in previous.manifest.samples} if previous else {}
    new = {s.event_id:s for s in manifest.samples}
    changed = tuple(sorted(k for k in old.keys() & new.keys() if old[k]!=new[k]))
    if any(new[k].annotation_revision < old[k].annotation_revision for k in old.keys() & new.keys()):
        raise ValueError('Annotation revision regression')
    record = VersionRecord(manifest.project_id,manifest.dataset_id,manifest.version,
        previous.sha256 if previous else None,manifest.sha256,split.sha256,audit.sha256,
        distribution.sha256,code_sha256,reviewer,reason,datetime.now(timezone.utc).isoformat(),
        tuple(sorted(new.keys()-old.keys())),tuple(sorted(old.keys()-new.keys())),changed)
    return VersionBundle(record,manifest,split,audit.to_json(),distribution.to_json())


def save_bundle(bundle, path):
    """Exclusive creation; never overwrite. Return digest for independent storage."""
    from pathlib import Path
    if not isinstance(bundle, VersionBundle):
        raise ValueError('Invalid bundle')
    payload = bundle.to_json()
    with Path(path).open('xb') as f:
        f.write(payload)
    return sha256(payload).hexdigest()
