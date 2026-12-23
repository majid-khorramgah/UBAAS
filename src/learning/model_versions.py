"""Local offline model lifecycle; never authorizes production inference."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
import re
from threading import RLock
from .orchestration import TrainingReport, TrainingConfig, Metrics


def report_digest(report):
    payload = asdict(report)
    payload.update(approved=False, meets_threshold=report.meets_threshold, scope='offline-synthetic')
    return sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Version:
    number: int
    report: TrainingReport
    sha256: str
    status: str = 'candidate'


@dataclass(frozen=True, slots=True)
class Decision:
    revision: int
    action: str
    version: int
    previous_active: int | None
    active: int | None
    reviewer: str
    reason: str
    timestamp: str


class ModelVersions:
    """One project/model family, process-local journal, optimistic global revision."""
    def __init__(self, project_id, model_id):
        if type(project_id) is not int or project_id <= 0 or not isinstance(model_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', model_id):
            raise ValueError('Invalid scope')
        self._scope = (project_id, model_id)
        self._versions = {}
        self._history = []
        self._active = None
        self._lock = RLock()

    @property
    def scope(self):
        return self._scope

    def snapshot(self):
        with self._lock:
            return len(self._history), self._active, tuple(self._versions.values())

    def history(self):
        with self._lock:
            return tuple(self._history)

    def _check(self, expected_revision, reviewer, reason, confirmed):
        if type(expected_revision) is not int or expected_revision != len(self._history):
            raise ValueError('Stale revision')
        if confirmed is not True or any(not isinstance(s,str) or not s.strip() or len(s)>500 or '\x00' in s for s in (reviewer,reason)):
            raise ValueError('Explicit reviewer confirmation and reason required')

    def _record(self, action, version, previous, reviewer, reason):
        d = Decision(len(self._history)+1, action, version, previous, self._active, reviewer, reason, datetime.now(timezone.utc).isoformat())
        self._history.append(d)
        return d

    def register(self, report, *, expected_revision, reviewer, reason, confirmed):
        if type(report) is not TrainingReport or type(report.config) is not TrainingConfig or type(report.metrics) is not Metrics:
            raise ValueError('Invalid report')
        if not re.fullmatch(r'[0-9a-f]{64}', report.dataset_sha256) or not re.fullmatch(r'[0-9a-f]{32}', report.run_id):
            raise ValueError('Invalid provenance')
        vectors = (report.coefficients, report.scaler_mean, report.scaler_scale)
        if any(type(v) is not tuple or not v for v in vectors) or len({len(v) for v in vectors}) != 1:
            raise ValueError('Invalid model dimensions')
        if any(type(x) not in (int,float) or not isfinite(x) for x in (*report.coefficients,*report.scaler_mean,*report.scaler_scale,report.intercept)) or any(x<=0 for x in report.scaler_scale):
            raise ValueError('Invalid model parameters')
        counts = (report.metrics.tp,report.metrics.fp,report.metrics.fn,report.metrics.tn)
        if any(type(x) is not int or x<0 for x in counts) or any(type(x) is not int or x<=0 for x in (report.train_count,report.validation_count)) or sum(counts)!=report.validation_count:
            raise ValueError('Invalid counts')
        digest = report_digest(report)
        with self._lock:
            self._check(expected_revision, reviewer, reason, confirmed)
            if any(v.report.run_id == report.run_id for v in self._versions.values()):
                raise ValueError('Duplicate source run')
            n = len(self._versions)+1
            self._versions[n] = Version(n,report,digest)
            return self._record('register',n,self._active,reviewer,reason)

    def decide(self, version, action, *, expected_revision, reviewer, reason, confirmed):
        with self._lock:
            self._check(expected_revision,reviewer,reason,confirmed)
            if type(version) is not int or version not in self._versions:
                raise ValueError('Unknown version')
            v = self._versions[version]
            previous = self._active
            if action in ('approve','reject') and v.status == 'candidate':
                if action == 'approve' and not v.report.meets_threshold:
                    raise ValueError('Performance criterion not met')
                self._versions[version] = Version(version,v.report,v.sha256,'approved' if action=='approve' else 'rejected')
            elif action in ('activate','rollback') and v.status == 'approved' and version != previous:
                if action == 'rollback' and (previous is None or version >= previous or not any(d.version==version and d.action in ('activate','rollback') for d in self._history)):
                    raise ValueError('Rollback requires previously active older version')
                self._active = version
            else:
                raise ValueError('Invalid transition')
            return self._record(action,version,previous,reviewer,reason)
