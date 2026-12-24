"""Descriptive summaries of researcher-assigned subject IDs."""
from dataclasses import dataclass, asdict, replace
from collections import defaultdict
from hashlib import sha256
from math import fsum
from src.datasets.manifest import DatasetManifest, positive, canonical
from src.analysis.behaviour_frequency import Observation, analyze_frequency, ClassStatistics


@dataclass(frozen=True, slots=True)
class SubjectObservation:
    subject_id: int
    window: Observation

    def __post_init__(self):
        positive(self.subject_id)
        if not isinstance(self.window, Observation):
            raise ValueError('Expected Observation')


@dataclass(frozen=True, slots=True)
class SubjectSummary:
    subject_id: int
    event_ids: tuple[int, ...]
    video_ids: tuple[int, ...]
    individual_track_ids: tuple[int, ...]
    multi_subject_events: int
    partner_ids: tuple[int, ...]
    classes: tuple[ClassStatistics, ...]
    total_duration: float
    net_duration: float
    concurrent_duration: float
    observation_seconds: float | None
    events_per_observation_hour: float | None

    @property
    def frequency(self):
        return len(self.event_ids)


@dataclass(frozen=True, slots=True)
class SubjectReport:
    manifest_sha256: str
    observations: tuple[SubjectObservation, ...] | None
    subjects: tuple[SubjectSummary, ...]
    total_events: int
    total_participations: int
    net_person_seconds: float

    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})

    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def analyze_subjects(manifest: DatasetManifest, *, observations: tuple[SubjectObservation, ...] | None = None):
    """Count each group event once per participant; never infer track ownership."""
    base = analyze_frequency(manifest)
    groups = defaultdict(list)
    for s in manifest.samples:
        for sid in s.subject_ids:
            groups[sid].append(s)
    windows = defaultdict(list)
    if observations is not None:
        if type(observations) is not tuple or not 1 <= len(observations) <= 100000:
            raise ValueError('Invalid subject observations')
        for o in observations:
            if not isinstance(o, SubjectObservation) or o.subject_id not in groups:
                raise ValueError('Unknown subject observation')
            windows[o.subject_id].append(o.window)
        # Validate source identity globally, including observation-only videos.
        analyze_frequency(manifest, observations=tuple(o.window for o in observations))
        if set(windows) != set(groups):
            raise ValueError('Incomplete subject observation coverage')
        observations = tuple(sorted(set(observations), key=lambda o: (o.subject_id, o.window.video_id, o.window.start, o.window.end)))
    rows = []
    for sid, samples in sorted(groups.items()):
        subset = DatasetManifest(manifest.project_id, manifest.dataset_id, manifest.version, tuple(replace(s, subject_ids=(sid,)) for s in samples))
        r = analyze_frequency(subset, observations=tuple(windows[sid]) if observations is not None else None)
        rows.append(SubjectSummary(sid, tuple(s.event_id for s in samples),
            tuple(sorted({s.video_id for s in samples})),
            tuple(sorted({t for s in samples if len(s.subject_ids)==1 for t in s.track_ids})),
            sum(len(s.subject_ids)>1 for s in samples),
            tuple(sorted({p for s in samples for p in s.subject_ids if p!=sid})),
            r.classes, r.total_duration, r.net_video_duration, r.concurrent_video_duration,
            r.observation_seconds, len(samples)/r.observation_seconds*3600 if r.observation_seconds is not None else None))
    report = SubjectReport(manifest.sha256, observations, tuple(rows), base.total_events,
                           sum(r.frequency for r in rows), fsum(r.net_duration for r in rows))
    report.to_json()
    return report
