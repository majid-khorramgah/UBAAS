"""Conservative interval partition planning. Never changes event kind or identity."""
from math import isfinite
from .timeline import TimelineEvent
from .domain import EventKind,ValidationStatus

def split_interval(event, at):
    if not isinstance(event,TimelineEvent) or event.kind is not EventKind.DURATION:
        raise ValueError("Choose a duration event")
    if event.operational or event.participants:
        raise ValueError("Operational and shared events require separate researcher evidence for each interval")
    if event.status is ValidationStatus.REJECTED:
        raise ValueError("Reopen rejected event before partition")
    if type(at) not in (int,float) or not isfinite(at) or not event.start<at<event.end:
        raise ValueError("Split time must be strictly inside the duration")
    return (event.start,at),(at,event.end)


def merge_interval(first,second):
    """Union of touching/overlapping pending, ordinary duration observations."""
    if not all(isinstance(e,TimelineEvent) and e.kind is EventKind.DURATION and
               e.status is ValidationStatus.PENDING and not e.operational and not e.participants
               for e in (first,second)):
        raise ValueError("Choose two pending ordinary single-identity duration events")
    if first.target.event_id==second.target.event_id or (
        first.target.project_id,first.target.video_id,first.track_id,first.subject_id,first.code)!=(
        second.target.project_id,second.target.video_id,second.track_id,second.subject_id,second.code):
        raise ValueError("Distinct events with identical scope, identity and behaviour required")
    if first.track_id is None and first.subject_id is None:raise ValueError("Explicit identity required")
    if max(first.start,second.start)>min(first.end,second.end):
        raise ValueError("No merge across unannotated time")
    return min(first.start,second.start),max(first.end,second.end)
