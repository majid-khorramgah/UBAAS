"""Offline synthetic active-learning benchmark; never authorizes production training."""
from dataclasses import dataclass
from collections import Counter
from math import isfinite, fsum
from random import Random
from enum import Enum

class Strategy(str, Enum):
    RANDOM='random'
    UNCERTAINTY='uncertainty'
    DIVERSITY='diversity'
    IMPORTANCE='importance'
    HYBRID='hybrid'

@dataclass(frozen=True, slots=True)
class Sample:
    key: str
    group: str
    video: str  # content digest or synthetic video key
    features: tuple[float, ...]
    label: int  # synthetic oracle only
    importance: float = .5
    def __post_init__(self):
        if any(not isinstance(x,str) or not x.strip() for x in (self.key,self.group,self.video)):
            raise ValueError('Missing scope')
        if not isinstance(self.features,tuple) or not self.features or any(type(x) not in (int,float) or not isfinite(x) for x in self.features):
            raise ValueError('Invalid features')
        if type(self.label) is not int or self.label not in (0,1):
            raise ValueError('Expected binary synthetic label')
        if type(self.importance) not in (int,float) or not 0<=self.importance<=1:
            raise ValueError('Invalid importance')

@dataclass(frozen=True, slots=True)
class Point:
    budget: int
    selected: tuple[str,...]
    precision: float
    recall: float
    f1: float

@dataclass(frozen=True, slots=True)
class Run:
    strategy: Strategy
    seed: int
    curve: tuple[Point,...]
    @property
    def eligible_for_training(self):
        return False


def run_synthetic(initial, pool, evaluation, *, strategy=Strategy.HYBRID, budget=10, batch_size=1, seed=42, weights=(.5,.3,.2)):
    """Fixed held-out evaluation; refit each round; no real annotation ingestion.

    Pool labels are accessed only after selection. Diversity uses video coverage,
    not identity embeddings. Evaluation is development-only, not final test.
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    initial,pool,evaluation=map(tuple,(initial,pool,evaluation))
    rows=initial+pool+evaluation
    if not all((initial,pool,evaluation)) or any(not isinstance(s,Sample) for s in rows):
        raise ValueError('Invalid partitions')
    if len({s.key for s in rows})!=len(rows) or len({len(s.features) for s in rows})!=1:
        raise ValueError('Duplicate key or inconsistent features')
    for field in ('group','video'):
        if {getattr(s,field) for s in initial+pool}&{getattr(s,field) for s in evaluation}:
            raise ValueError('Evaluation leakage')
    if {s.label for s in initial}!={0,1} or {s.label for s in evaluation}!={0,1}:
        raise ValueError('Both classes required in initial and evaluation sets')
    if not isinstance(strategy,Strategy) or type(seed) is not int or not 0<=seed<2**32:
        raise ValueError('Invalid strategy or seed')
    if type(budget) is not int or not 0<=budget<=len(pool) or type(batch_size) is not int or batch_size<1:
        raise ValueError('Invalid budget or batch size')
    if len(weights)!=3 or any(type(w) not in (int,float) or not isfinite(w) or not 0<=w<=1 for w in weights) or not sum(weights):
        raise ValueError('Invalid weights')
    rng=Random(seed); labelled=list(initial); remaining=sorted(pool,key=lambda s:s.key); selected=[]; curve=[]
    while True:
        model=make_pipeline(StandardScaler(),LogisticRegression(random_state=seed,max_iter=1000))
        model.fit([s.features for s in labelled],[s.label for s in labelled])
        pred=model.predict([s.features for s in evaluation])
        tp=sum(p==1 and s.label==1 for p,s in zip(pred,evaluation)); fp=sum(p==1 and s.label==0 for p,s in zip(pred,evaluation)); fn=sum(p==0 and s.label==1 for p,s in zip(pred,evaluation))
        precision=tp/(tp+fp) if tp+fp else 0.; recall=tp/(tp+fn)
        curve.append(Point(len(selected),tuple(selected),precision,recall,2*tp/(2*tp+fp+fn)))
        if len(selected)==budget: break
        probs=model.predict_proba([s.features for s in remaining])[:,1]
        uncertainty={s.key:1-abs(2*float(p)-1) for s,p in zip(remaining,probs)}
        counts=Counter(s.video for s in labelled)
        for _ in range(min(batch_size,budget-len(selected))):
            def score(s):
                u=uncertainty[s.key]; d=1/(1+counts[s.video]); i=s.importance
                return {Strategy.UNCERTAINTY:u,Strategy.DIVERSITY:d,Strategy.IMPORTANCE:i,Strategy.HYBRID:fsum(w*x for w,x in zip(weights,(u,d,i)))/sum(weights)}.get(strategy,0.)
            chosen=rng.choice(remaining) if strategy is Strategy.RANDOM else max(remaining,key=score)
            remaining.remove(chosen); selected.append(chosen.key); labelled.append(chosen); counts[chosen.video]+=1
    return Run(strategy,seed,tuple(curve))
