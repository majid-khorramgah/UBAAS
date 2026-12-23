from types import SimpleNamespace
from unittest.mock import Mock
from dataclasses import replace
import json
import pytest
from src.learning.orchestration import TrainingReport, TrainingConfig, Metrics
from src.learning.mlflow_tracking import log_report

@pytest.fixture
def report():
    return TrainingReport('source','a'*64,TrainingConfig(),4,4,Metrics(2,0,0,2),(1.,),0.,(0.,),(1.,))

@pytest.fixture
def client():
    c=Mock()
    c.get_experiment_by_name.return_value=None
    c.create_experiment.return_value='1'
    c.create_run.return_value=SimpleNamespace(info=SimpleNamespace(run_id='run'))
    return c

def test_log(report,client,tmp_path):
    assert log_report(report,database=tmp_path/'runs.db',client=client)=='run'
    client.log_metric.assert_any_call('run','f1',1.)
    client.set_terminated.assert_called_once_with('run',status='FINISHED')
    assert json.loads(client.log_text.call_args.args[1])['approved'] is False

def test_existing(report,client,tmp_path):
    client.get_experiment_by_name.return_value=SimpleNamespace(experiment_id='2')
    log_report(report,database=tmp_path/'runs.db',client=client)
    client.create_experiment.assert_not_called()

@pytest.mark.parametrize('method',['log_param','log_metric','log_text'])
def test_failure(report,client,tmp_path,method):
    getattr(client,method).side_effect=RuntimeError('failure')
    with pytest.raises(RuntimeError): log_report(report,database=tmp_path/'runs.db',client=client)
    client.set_terminated.assert_called_once_with('run',status='FAILED')

def test_invalid(report,client,tmp_path):
    with pytest.raises(ValueError): log_report(replace(report,dataset_sha256='bad'),database=tmp_path/'runs.db',client=client)
    client.create_run.assert_not_called()

def test_real(report,tmp_path):
    mlflow=pytest.importorskip('mlflow')
    db=tmp_path/'runs.db'
    rid=log_report(report,database=db)
    run=mlflow.MlflowClient(tracking_uri='sqlite:///'+db.resolve().as_posix()).get_run(rid)
    assert run.info.status=='FINISHED' and run.data.metrics['f1']==1.
    assert run.data.tags['ubaas.approved']=='false'
