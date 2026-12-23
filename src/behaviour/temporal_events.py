"""Deterministic temporal proposals from checked recognition results; no writes."""
from dataclasses import dataclass
from collections import defaultdict, deque
from math import fsum
from .contracts import RecognitionError, ModelCandidate, unit, interval, digest, ids, positive, number
from .recognition import RecognitionResult

@dataclass(frozen=True, slots=True)
class TemporalPolicy:
    enter: float = .6
    exit: float = .4
    min_duration: float = 0.
    max_gap: float = 0.
    smoothing: int = 1
    def __post_init__(self):
        unit(self.enter, 'enter'); unit(self.exit, 'exit')
        interval(0, self.min_duration); interval(0, self.max_gap)
        positive(self.smoothing, 'smoothing')
        if self.exit > self.enter or self.smoothing > 1000:
            raise RecognitionError('Invalid hysteresis or smoothing')

@dataclass(frozen=True, slots=True)
class TemporalProposal:
    model: object
    project_id: int
    video_id: int
    video_sha256: str
    track_ids: tuple
    candidate: ModelCandidate
    input_hashes: tuple
    policy: TemporalPolicy
    evidence: tuple
    @property
    def eligible_for_training(self):
        return False


def generate_events(results, policies=None, default=TemporalPolicy()):
    """One model/video/target per call. Missing scores break runs; no gap filling.

    Overlapping duration scores for a category are rejected rather than silently
    double-counted. max_gap bounds smoothing continuity only; gaps never become
    event evidence. Point candidates are thresholded independently.
    """
    policies = {} if policies is None else dict(policies)
    if not isinstance(default, TemporalPolicy) or any(not isinstance(p, TemporalPolicy) for p in policies.values()):
        raise RecognitionError('Invalid temporal policy')
    results = tuple(results)
    if not results:
        return ()
    if any(not isinstance(r, RecognitionResult) for r in results):
        raise RecognitionError('Expected recognition results')
    first = results[0]
    scope = lambda r: (r.model,r.project_id,r.video_id,r.video_sha256,r.track_ids)
    labels = {l.category_id:l for l in first.model.labels}
    if set(policies)-labels.keys():
        raise RecognitionError('Unknown policy category')
    rows = defaultdict(list)
    seen = set()
    for r in results:
        if scope(r) != scope(first) or r.project_id != r.model.project_id:
            raise RecognitionError('Mixed recognition scope')
        digest(r.input_sha256,'Input hash'); digest(r.video_sha256,'Video hash'); ids(r.track_ids,'Track IDs'); positive(r.video_id,'Video ID')
        interval(r.window_start,r.window_end)
        for c in r.candidates:
            if not isinstance(c,ModelCandidate) or c.category_id not in labels or c.kind not in labels[c.category_id].kinds or not r.window_start <= c.start <= c.end <= r.window_end:
                raise RecognitionError('Invalid candidate')
            if (labels[c.category_id].target.value == 'individual') != (len(r.track_ids)==1):
                raise RecognitionError('Invalid target cardinality')
            key = (c.category_id,c.start,c.end)
            if key in seen:
                raise RecognitionError('Duplicate temporal evidence')
            seen.add(key)
            rows[c.category_id,c.start==c.end].append((c,r.input_sha256))
    output=[]
    for (cat,point), items in sorted(rows.items()):
        p=policies.get(cat,default)
        items.sort(key=lambda x:(x[0].start,x[0].end))
        run=[]; history=deque(maxlen=p.smoothing); previous=None
        def emit():
            if not run: return
            start=run[0][0].start; end=run[-1][0].end
            if point or end-start >= p.min_duration:
                weights=[c.end-c.start for c,_ in run]
                score=run[0][0].score if point else fsum(c.score*w for (c,_),w in zip(run,weights))/fsum(weights)
                output.append(TemporalProposal(first.model,first.project_id,first.video_id,first.video_sha256,first.track_ids,ModelCandidate(cat,start,end,score),tuple(sorted({h for _,h in run})),p,tuple(run)))
            run.clear()
        for c,h in items:
            if point:
                if c.score >= p.enter:
                    run.append((c,h)); emit()
                continue
            if previous is not None:
                if c.start < previous:
                    raise RecognitionError('Overlapping duration evidence')
                if c.start > previous:
                    emit()
                    if c.start-previous > p.max_gap: history.clear()
            history.append(c.score)
            smoothed=fsum(history)/len(history)
            if smoothed >= (p.exit if run else p.enter):
                run.append((c,h))
            else:
                emit()
            previous=c.end
        emit()
    return tuple(sorted(output,key=lambda x:(x.candidate.start,x.candidate.end,x.candidate.category_id)))
