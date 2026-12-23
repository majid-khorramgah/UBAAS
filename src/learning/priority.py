"""Read-only, deterministic review priority; scores are heuristics, not probabilities."""
from dataclasses import dataclass
from collections import Counter
from math import isfinite, fsum
from .review_queue import ReviewItem

PROTOCOL = 'ubaas-review-priority-v1'

def unit(x):
    if type(x) not in (int, float) or not isfinite(x) or not 0 <= x <= 1:
        raise ValueError('Expected finite score in [0,1]')
    return float(x)

@dataclass(frozen=True, slots=True)
class PriorityPolicy:
    uncertainty: float = .5
    diversity: float = .3
    importance: float = .2
    decision_boundary: float = .5
    default_importance: float = .5
    def __post_init__(self):
        for x in (self.uncertainty,self.diversity,self.importance,self.decision_boundary,self.default_importance):
            unit(x)
        if fsum((self.uncertainty,self.diversity,self.importance)) <= 0:
            raise ValueError('At least one positive weight required')
        if not 0 < self.decision_boundary < 1:
            raise ValueError('Boundary must be interior')

@dataclass(frozen=True, slots=True)
class RankedReview:
    item: ReviewItem
    uncertainty: float
    diversity: float
    importance: float
    priority: float
    rank: int
    policy: PriorityPolicy
    @property
    def eligible_for_training(self):
        return False


def rank_items(items, *, policy=PriorityPolicy(), importance=None, limit=100):
    """Rank one project snapshot. Diversity is inverse video/category frequency.

    This is a static coverage proxy, not embedding diversity or batch optimization.
    Caller supplies category importance; no protected attributes or identity features.
    Equal priorities retain input order. No queue mutation or label approval.
    """
    if not isinstance(policy, PriorityPolicy):
        raise TypeError('Expected PriorityPolicy')
    if type(limit) is not int or not 1 <= limit <= 100000:
        raise ValueError('Invalid limit')
    importance = {} if importance is None else dict(importance)
    for key,value in importance.items():
        if type(key) is not int or key <= 0:
            raise ValueError('Invalid category ID')
        unit(value)
    rows = tuple(items)
    if len(rows)>100000 or any(not isinstance(i,ReviewItem) for i in rows):
        raise ValueError('Invalid snapshot')
    if len({i.project_id for i in rows})>1 or len({i.item_id for i in rows})!=len(rows):
        raise ValueError('Mixed projects or duplicate items')
    counts=Counter((i.video_id,i.category_id) for i in rows)
    weights=(policy.uncertainty,policy.diversity,policy.importance)
    total=fsum(weights)
    scored=[]
    for i in rows:
        s=unit(i.score); b=policy.decision_boundary
        u=s/b if s<=b else (1-s)/(1-b)
        d=1/counts[i.video_id,i.category_id]
        v=importance.get(i.category_id,policy.default_importance)
        score=fsum(w*x for w,x in zip(weights,(u,d,v)))/total
        scored.append((i,u,d,v,score))
    scored.sort(key=lambda r:-r[-1])
    return tuple(RankedReview(*r,n,policy) for n,r in enumerate(scored[:limit],1))
