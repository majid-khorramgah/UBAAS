"""Independent, read-only audit of reference partitions; not training permission."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from .manifest import DatasetManifest, canonical, digest
from .splitting import DatasetSplit, SplitPolicy, SplitMode


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    severity: str
    key: str
    partitions: tuple[str, ...] = ()
    samples: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LeakageReport:
    manifest_sha256: str
    split_sha256: str
    findings: tuple[Finding, ...]

    @property
    def passed(self):
        return not any(f.severity == 'error' for f in self.findings)

    @property
    def eligible_for_training(self):
        return False

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def audit_split(manifest: DatasetManifest, split: DatasetSplit) -> LeakageReport:
    if not isinstance(manifest, DatasetManifest) or not isinstance(split, DatasetSplit) or not isinstance(split.policy, SplitPolicy):
        raise ValueError('Invalid audit input')
    digest(split.manifest_sha256)
    names = ('train', 'validation', 'test')
    rows = {s.sample_id: s for s in manifest.samples}
    findings = []
    def add(code, key, parts=(), samples=(), severity='error'):
        findings.append(Finding(code, severity, str(key), tuple(parts), tuple(samples)))
    if split.manifest_sha256 != manifest.sha256:
        add('manifest_mismatch', split.manifest_sha256)
    owners = {}
    groups = {}
    ranges = {}
    for p in names:
        values = getattr(split, p)
        if type(values) is not tuple or len(values) > 100000:
            raise ValueError('Invalid partition')
        if not values:
            add('empty_partition', p, (p,))
        seen = set()
        for sid in values:
            digest(sid)
            if sid in seen:
                add('duplicate_sample', sid, (p,), (sid,))
                continue
            seen.add(sid)
            owners.setdefault(sid, []).append(p)
            if sid not in rows:
                add('unknown_sample', sid, (p,), (sid,))
                continue
            s = rows[sid]
            keys = [('subject', x) for x in s.subject_ids] + [('track', x) for x in s.track_ids] + [('video', s.video_sha256)]
            for key in keys:
                groups.setdefault(key, {}).setdefault(p, sid)
            ranges.setdefault(s.video_sha256, []).append((s.start, s.end, p, sid))
    for sid, parts in owners.items():
        if len(parts) > 1:
            add('cross_partition_sample', sid, parts, (sid,))
    for sid in sorted(rows.keys() - owners.keys()):
        add('missing_sample', sid, samples=(sid,))
    for (kind, key), parts in sorted(groups.items()):
        if len(parts) > 1:
            severity = 'warning' if kind == 'video' and split.policy.mode != SplitMode.VIDEO else 'error'
            add('shared_' + kind, key, parts, parts.values(), severity)
    # Sweep each source; keep maximum end per partition. One witness per
    # source/partition pair suffices, avoiding quadratic pair enumeration.
    for video, intervals in sorted(ranges.items()):
        latest = {}
        reported = set()
        for start, end, p, sid in sorted(intervals):
            for other, (stop, witness) in latest.items():
                pair = tuple(sorted((p, other)))
                if other != p and start - stop <= split.policy.gap and pair not in reported:
                    add('temporal_conflict', video, (other, p), (witness, sid))
                    reported.add(pair)
            if p not in latest or end > latest[p][0]:
                latest[p] = (end, sid)
    return LeakageReport(manifest.sha256, split.sha256, tuple(findings))
