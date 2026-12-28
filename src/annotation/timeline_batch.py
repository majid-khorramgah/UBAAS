"""Portable interval preview; writes revalidate the full requests."""
from dataclasses import dataclass
from math import isfinite
from .timeline import TimelineEdit,TimelineOperation,TimelineSegmentPolicy,edited_interval

@dataclass(frozen=True)
class BatchInterval:
    edit:TimelineEdit
    old:tuple
    new:tuple

def preview_batch(snapshot,ids,operation,delta,coverage,*,actor,reason,segment_policy=TimelineSegmentPolicy.KEEP,fps=None,evidence_reconfirmed=False):
    ids=tuple(ids)
    if not ids or len(ids)>100 or len(set(ids))!=len(ids):raise ValueError("Choose 1–100 distinct events")
    if type(delta) not in (int,float) or not isfinite(delta) or delta==0:raise ValueError("Choose a finite nonzero delta")
    if fps is not None and (type(fps) not in (int,float) or not isfinite(fps) or fps<=0):raise ValueError("Invalid fps")
    out=[]
    for i in ids:
        event=snapshot.event(i)
        if event.operational and not evidence_reconfirmed:raise ValueError("Operational event requires individual evidence review")
        t=(event.end if operation is TimelineOperation.RESIZE_END else event.start)+delta
        if fps is not None:t=round(t*fps)/fps
        a,b=edited_interval(event,operation,t,snapshot.duration)
        if event.track_id is not None:
            bounds=coverage.get(event.track_id)
            if bounds is None or not bounds[0]<=a<=b<=bounds[1]:raise ValueError(f"Event #{i}: {a:g}–{b:g}s outside track {bounds}")
        out.append(BatchInterval(TimelineEdit(event.target,operation,t,actor,reason,segment_policy,evidence_reconfirmed),(event.start,event.end),(a,b)))
    return tuple(out)
