"""Read-only evaluation. Explicit exhaustive review windows; no inferred negatives."""
from dataclasses import dataclass
from collections import defaultdict
from math import isfinite


def _time(x):
    if type(x) not in (int,float) or not isfinite(x) or x < 0:
        raise ValueError('Invalid time')

@dataclass(frozen=True)
class Scope:
    project_id: int
    video_id: int
    video_sha256: str
    track_ids: tuple
    category_id: int
    definition_version: int
    def __post_init__(self):
        import re
        if any(type(x) is not int or x<=0 for x in (self.project_id,self.video_id,self.category_id,self.definition_version)):
            raise ValueError('Invalid scope IDs')
        if not isinstance(self.video_sha256,str) or not re.fullmatch('[a-f0-9]{64}',self.video_sha256): raise ValueError('Invalid hash')
        if not isinstance(self.track_ids,tuple) or not self.track_ids or any(type(x) is not int or x<=0 for x in self.track_ids) or tuple(sorted(set(self.track_ids)))!=self.track_ids: raise ValueError('Invalid tracks')

@dataclass(frozen=True)
class Event:
    scope: Scope
    start: float
    end: float
    def __post_init__(self):
        _time(self.start); _time(self.end)
        if not isinstance(self.scope,Scope) or self.end<self.start: raise ValueError('Invalid event')

@dataclass(frozen=True)
class ReviewedWindow:
    scope: Scope
    start: float
    end: float
    def __post_init__(self):
        Event(self.scope,self.start,self.end)
        if self.end<=self.start: raise ValueError('Empty review window')
    def contains(self,e):
        return self.scope==e.scope and self.start<=e.start<self.end and e.end<=self.end

@dataclass(frozen=True)
class Counts:
    tp: int=0
    fp: int=0
    fn: int=0
    unknown: int=0
    @property
    def support(self): return self.tp+self.fn
    @property
    def precision(self): return self.tp/(self.tp+self.fp) if self.tp+self.fp else None
    @property
    def recall(self): return self.tp/self.support if self.support else None
    @property
    def f1(self):
        d=2*self.tp+self.fp+self.fn
        return 2*self.tp/d if d else None

@dataclass(frozen=True)
class Report:
    per_class: dict
    micro: Counts
    macro: dict
    iou_threshold: float
    point_tolerance: float


def from_proposal(p):
    from .temporal_events import TemporalProposal
    if not isinstance(p,TemporalProposal): raise ValueError('Expected temporal proposal')
    c=p.candidate
    label=next(l for l in p.model.labels if l.category_id==c.category_id)
    return Event(Scope(p.project_id,p.video_id,p.video_sha256,p.track_ids,c.category_id,label.definition_version),c.start,c.end)


def _similarity(a,b,iou,tolerance):
    if a.scope!=b.scope: return None
    if a.start==a.end or b.start==b.end:
        if a.start!=a.end or b.start!=b.end: return None
        d=abs(a.start-b.start)
        return 1/(1+d) if d<=tolerance else None
    overlap=max(0,min(a.end,b.end)-max(a.start,b.start))
    score=overlap/(max(a.end,b.end)-min(a.start,b.start))
    return score if overlap>0 and score>=iou else None


def evaluate_events(predictions, approved_reference, reviewed_windows, *, iou_threshold=.5, point_tolerance=.2):
    """Caller attests reference approval and exhaustive windows; one model per call.

    Maximum-cardinality bipartite matching, deterministic similarity-first traversal.
    Predictions not fully covered by a reviewed window are unknown, not FP.
    No TN is defined for event detection. No database or training writes.
    """
    _time(iou_threshold); _time(point_tolerance)
    if not 0<iou_threshold<=1: raise ValueError('Invalid IoU threshold')
    pred,ref,windows=tuple(predictions),tuple(approved_reference),tuple(reviewed_windows)
    for seq,cls in ((pred,Event),(ref,Event),(windows,ReviewedWindow)):
        if any(not isinstance(x,cls) for x in seq) or len(set(seq))!=len(seq): raise ValueError('Invalid or duplicate evidence')
    groups=defaultdict(list)
    for w in windows: groups[w.scope].append(w)
    for ws in groups.values():
        ws.sort(key=lambda w:w.start)
        if any(a.end>b.start for a,b in zip(ws,ws[1:])): raise ValueError('Overlapping review windows')
    def covered(e): return any(w.contains(e) for w in groups[e.scope])
    if any(not covered(e) for e in ref): raise ValueError('Reference outside reviewed coverage')
    totals=defaultdict(lambda:[0,0,0,0])
    for s in set(groups)|{e.scope for e in pred}:
        key=(s.project_id,s.category_id,s.definition_version)
        t=totals[key]
        pp=sorted((e for e in pred if e.scope==s and covered(e)),key=lambda e:(e.start,e.end))
        rr=sorted((e for e in ref if e.scope==s),key=lambda e:(e.start,e.end))
        t[3]+=sum(e.scope==s and not covered(e) for e in pred)
        edges=[]
        for p in pp:
            candidates=[(v,j) for j,r in enumerate(rr) if (v:=_similarity(p,r,iou_threshold,point_tolerance)) is not None]
            edges.append([j for _,j in sorted(candidates,key=lambda x:(-x[0],x[1]))])
        # Iterative augmenting paths avoid recursion limits.
        match={}
        for root in range(len(pp)):
            queue=[root]; parents={root:None}; seen=set(); found=None
            for i in queue:
                for j in edges[i]:
                    if j in seen: continue
                    seen.add(j)
                    if j not in match: found=(i,j); break
                    k=match[j]
                    if k not in parents: parents[k]=(i,j); queue.append(k)
                if found is not None: break
            if found is not None:
                i,j=found
                while True:
                    match[j]=i
                    if parents[i] is None: break
                    i,j=parents[i]
        n=len(match); t[0]+=n; t[1]+=len(pp)-n; t[2]+=len(rr)-n
    per={k:Counts(*v) for k,v in sorted(totals.items())}
    micro=Counts(*(sum(v[i] for v in totals.values()) for i in range(4)))
    macro={}
    for name in ('precision','recall','f1'):
        values=[getattr(c,name) for c in per.values() if getattr(c,name) is not None]
        macro[name]=sum(values)/len(values) if values else None
    return Report(per,micro,macro,iou_threshold,point_tolerance)
