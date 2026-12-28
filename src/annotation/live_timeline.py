"""Pure frame-aware timeline geometry, no persistence or Qt dependencies."""
from dataclasses import dataclass
from math import isfinite, ceil, floor
from .timeline import TimelineOperation
from .domain import EventKind

@dataclass(frozen=True)
class LiveInterval:
    start: float
    end: float
    target: float
    scrub: float
    valid: bool
    message: str


def live_interval(event, operation, target, duration, *, bounds=None, fps=None,
                  clamp=False, grabbed_offset=0.0):
    """Return solid draft geometry even when invalid; never authorize a write.
    Move preserves duration; resize preserves opposite edge. Time is video-relative.
    """
    if not isfinite(target):
        raise ValueError("Invalid timeline time")
    lower, upper = bounds if bounds is not None else (0., duration)
    lower=max(0.,lower);upper=min(duration,upper)
    if fps:
        target=round(target*fps)/fps
    a,b=event.start,event.end
    if operation is TimelineOperation.MOVE:
        span=b-a
        if clamp and upper-lower>=span:
            lo,hi=lower,upper-span
            if fps:
                lo=ceil(lo*fps-1e-8)/fps;hi=floor(hi*fps+1e-8)/fps
            if lo<=hi:target=max(lo,min(hi,target))
        a,b=target,target+span
        scrub=a+grabbed_offset
    elif operation is TimelineOperation.RESIZE_START:
        if clamp and a<b:
            hi=b-(1/fps if fps else 1e-9)
            lo=lower
            if fps:lo=ceil(lo*fps-1e-8)/fps;hi=floor(hi*fps+1e-8)/fps
            if lo<=hi:target=max(lo,min(hi,target))
        a=target;scrub=a
    elif operation is TimelineOperation.RESIZE_END:
        if clamp and a<b:
            lo=a+(1/fps if fps else 1e-9)
            hi=upper
            if fps:lo=ceil(lo*fps-1e-8)/fps;hi=floor(hi*fps+1e-8)/fps
            if lo<=hi:target=max(lo,min(hi,target))
        b=target;scrub=b
    else:raise ValueError("Unknown operation")
    valid=lower<=a<=b<=upper and (event.kind is EventKind.INSTANTANEOUS and a==b
        and operation is TimelineOperation.MOVE or event.kind is EventKind.DURATION and a<b)
    msg=(f"Draft {a:.6g}–{b:.6g}s · duration {max(0,b-a):.6g}s" if valid else
         f"Invalid {a:.6g}–{b:.6g}s; permitted {lower:.6g}–{upper:.6g}s; preserve event kind")
    if fps:msg+=f" · frames {round(a*fps)}–{round(b*fps)}"
    return LiveInterval(a,b,target,max(0.,min(duration,scrub)),valid,msg)
