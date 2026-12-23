"""Explicit local MLflow tracking of offline training reports; never activates models."""
from dataclasses import asdict
from pathlib import Path
from hashlib import sha256
import json
import re
from .orchestration import TrainingReport


def log_report(report: TrainingReport, *, database: Path, experiment='UBAAS-offline', client=None):
    """Log one attempt. Repeated calls create separate runs with the same source ID.

    Client injection is for tests; production uses a local SQLite tracking store.
    Failed writes are marked FAILED where possible and the exception propagates.
    """
    if not isinstance(report, TrainingReport):
        raise TypeError('Expected TrainingReport')
    if not re.fullmatch(r'[0-9a-f]{64}', report.dataset_sha256):
        raise ValueError('Invalid dataset digest')
    if not isinstance(experiment, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', experiment):
        raise ValueError('Invalid experiment name')
    payload = asdict(report)
    payload.update(approved=False, meets_threshold=report.meets_threshold, scope='offline-synthetic')
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if client is None:
        from mlflow import MlflowClient
        path = Path(database).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        client = MlflowClient(tracking_uri='sqlite:///' + path.as_posix())
    exp = client.get_experiment_by_name(experiment)
    eid = exp.experiment_id if exp else client.create_experiment(experiment, artifact_location=Path(database).resolve().parent.joinpath('artifacts').as_uri())
    run = client.create_run(eid, tags={'ubaas.source_run_id':report.run_id, 'ubaas.dataset_sha256':report.dataset_sha256, 'ubaas.approved':'false', 'ubaas.scope':'offline-synthetic', 'ubaas.report_sha256':sha256(canonical.encode()).hexdigest()})
    rid = run.info.run_id
    try:
        for k,v in asdict(report.config).items():
            client.log_param(rid,k,v)
        for k in ('train_count','validation_count'):
            client.log_param(rid,k,getattr(report,k))
        for k in ('tp','fp','fn','tn','precision','recall','f1'):
            client.log_metric(rid,k,getattr(report.metrics,k))
        client.log_text(rid,canonical,'training_report.json')
        client.set_terminated(rid,status='FINISHED')
    except Exception:
        try:
            client.set_terminated(rid,status='FAILED')
        except Exception:
            pass
        raise
    return rid
