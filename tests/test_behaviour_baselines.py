from dataclasses import replace
import pytest
import numpy as np
from scripts.demo_behaviour_baselines import example,specification
from src.behaviour.baselines import *

@pytest.mark.parametrize('algorithm',ALGORITHMS)
def test_train_evaluate(algorithm):
    model=train_baseline(specification(),[example(i) for i in range(12)],algorithm)
    result=recognize(model,example(15).window)
    assert len(result.candidates)==2 and not result.eligible_for_training
    assert all(0<=c.score<=1 for c in result.candidates)
    assert evaluate_baseline(model,[example(12),example(13)])[1]['count']==2

@pytest.mark.parametrize('algorithm',ALGORITHMS)
def test_unknown_not_negative(algorithm):
    rows=[replace(example(i),labels=((1,i%2),)) for i in range(8)]
    with pytest.raises(RecognitionError,match='positives and negatives'):
        train_baseline(specification(),rows,algorithm)

@pytest.mark.parametrize('field,value',[('approved',False),('group',''),('review_reference',''),('labels',((1,2),)),('labels',((1,0),(1,1)))])
def test_invalid_review(field,value):
    with pytest.raises(RecognitionError): replace(example(0),**{field:value})

@pytest.mark.parametrize('kind',['group','video','hash'])
def test_leakage(kind):
    a,b=example(0),example(1)
    if kind=='group': b=replace(b,group=a.group)
    elif kind=='video': b=replace(b,window=replace(b.window,video_id=a.window.video_id))
    else: b=replace(b,window=replace(b.window,video_sha256=a.window.video_sha256))
    with pytest.raises(RecognitionError,match='leakage'): check_split([a],[b])

def test_features():
    a,b=[features(example(i).window,specification()) for i in range(2)]
    assert a.shape==b.shape==(18,) and np.isfinite(a).all() and not np.array_equal(a,b)

def test_duplicate():
    with pytest.raises(RecognitionError,match='Duplicate'): train_baseline(specification(),[example(0)]*2)

def test_parameters():
    with pytest.raises(RecognitionError,match='parameter'): train_baseline(specification(),[example(0),example(1)],parameters={'n_jobs':5})

def test_project():
    with pytest.raises(RecognitionError,match='Project'): features(example(0).window,replace(specification(),project_id=2))

def test_artifact(tmp_path):
    model=train_baseline(specification(),[example(i) for i in range(8)])
    path=tmp_path/'model.pkl'
    digest=save_baseline(model,path)
    with pytest.raises(RecognitionError): load_baseline(path,digest)
    with pytest.raises(RecognitionError): load_baseline(path,'0'*64,trusted=True)
    with pytest.raises(FileExistsError): save_baseline(model,path)
    loaded=load_baseline(path,digest,trusted=True)
    assert loaded.spec.weights_sha256==digest
    assert loaded.predict(example(9).window)==model.predict(example(9).window)
    with pytest.raises(RecognitionError): evaluate_baseline(loaded,[example(0)])

def test_svm_group_calibration():
    rows=[example(i) for i in range(12)]
    rows[1]=replace(rows[1],group=rows[0].group)
    rows[2]=replace(rows[2],window=replace(rows[2].window,video_id=rows[1].window.video_id))
    folds=calibration_splits(rows,[i%2 for i in range(12)],42)
    assert sorted(i for _,b in folds for i in b)==list(range(12))
    for a,b in folds:
        check_split([rows[i] for i in a],[rows[i] for i in b])


def test_svm_insufficient_groups():
    with pytest.raises(RecognitionError,match='independent'):
        train_baseline(specification(),[example(0),example(1)],'svm')


def test_svm_artifact(tmp_path):
    model=train_baseline(specification(),[example(i) for i in range(12)],'svm')
    path=tmp_path/'svm.pkl'
    digest=save_baseline(model,path)
    loaded=load_baseline(path,digest,trusted=True)
    assert loaded.predict(example(15).window)==model.predict(example(15).window)
