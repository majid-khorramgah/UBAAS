"""Offline training orchestration. No production authorization or model activation."""
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from uuid import uuid4
from .experiments import Sample

@dataclass(frozen=True, slots=True)
class TrainingConfig:
    seed: int = 42
    max_iter: int = 1000
    threshold: float = .5
    minimum_f1: float = .7
    def __post_init__(self):
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError('Invalid seed')
        if type(self.max_iter) is not int or not 1 <= self.max_iter <= 100000:
            raise ValueError('Invalid iterations')
        for v in (self.threshold,self.minimum_f1):
            if type(v) not in (int,float) or not isfinite(v) or not 0 <= v <= 1:
                raise ValueError('Invalid threshold')

@dataclass(frozen=True, slots=True)
class Metrics:
    tp: int
    fp: int
    fn: int
    tn: int
    @property
    def precision(self):
        return self.tp/(self.tp+self.fp) if self.tp+self.fp else 0.
    @property
    def recall(self):
        return self.tp/(self.tp+self.fn) if self.tp+self.fn else 0.
    @property
    def f1(self):
        return 2*self.tp/(2*self.tp+self.fp+self.fn) if 2*self.tp+self.fp+self.fn else 0.

@dataclass(frozen=True, slots=True)
class TrainingReport:
    run_id: str
    dataset_sha256: str
    config: TrainingConfig
    train_count: int
    validation_count: int
    metrics: Metrics
    coefficients: tuple[float,...]
    intercept: float
    scaler_mean: tuple[float,...]
    scaler_scale: tuple[float,...]
    @property
    def meets_threshold(self):
        return self.metrics.f1 >= self.config.minimum_f1
    @property
    def eligible_for_training(self):
        return False
    @property
    def approved(self):
        return False


def run_offline(train, validation, *, config=TrainingConfig()):
    """Synthetic binary baseline only; validation is development, not final test.

    No test partition is consumed, no model is activated, no real labels authorized.
    Caller supplies independent group/video keys; their correctness is not verified.
    """
    from dataclasses import asdict
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    if not isinstance(config,TrainingConfig):
        raise TypeError('Invalid configuration')
    train,validation=tuple(train),tuple(validation)
    rows=train+validation
    if not train or not validation or any(not isinstance(s,Sample) for s in rows):
        raise ValueError('Expected nonempty synthetic partitions')
    if len({s.key for s in rows}) != len(rows) or len({len(s.features) for s in rows}) != 1:
        raise ValueError('Duplicate sample or inconsistent feature dimension')
    for field in ('group','video'):
        if {getattr(s,field) for s in train}&{getattr(s,field) for s in validation}:
            raise ValueError('Partition leakage: '+field)
    if any({s.label for s in part}!={0,1} for part in (train,validation)):
        raise ValueError('Both classes required in each partition')
    payload=json.dumps({'train':[asdict(s) for s in train],'validation':[asdict(s) for s in validation]},sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    scaler=StandardScaler().fit([s.features for s in train])
    model=LogisticRegression(random_state=config.seed,max_iter=config.max_iter)
    model.fit(scaler.transform([s.features for s in train]),[s.label for s in train])
    probs=model.predict_proba(scaler.transform([s.features for s in validation]))[:,1]
    pred=[int(p>=config.threshold) for p in probs]
    pairs=list(zip(pred,[s.label for s in validation]))
    metrics=Metrics(pairs.count((1,1)),pairs.count((1,0)),pairs.count((0,1)),pairs.count((0,0)))
    return TrainingReport(uuid4().hex,sha256(payload).hexdigest(),config,len(train),len(validation),metrics,tuple(map(float,model.coef_[0])),float(model.intercept_[0]),tuple(map(float,scaler.mean_)),tuple(map(float,scaler.scale_)))
