"""Immutable timeline projections and time-only edit commands, in video seconds."""
from dataclasses import dataclass
from enum import Enum
from .domain import BehaviourDomainError, EventKind, ValidationStatus, _id, _number
from .event_editing import EventEditTarget


class TimelineOperation(str, Enum):
    MOVE = "move"
    RESIZE_START = "resize_start"
    RESIZE_END = "resize_end"


class TimelineSegmentPolicy(str, Enum):
    KEEP = "keep"
    AUTOMATIC = "automatic"
    UNASSIGNED = "unassigned"


@dataclass(frozen=True, slots=True)
class TimelineEvent:
    target: EventEditTarget
    start: float
    end: float
    code: str
    status: ValidationStatus
    subject_id: int | None = None
    track_id: int | None = None
    participants: tuple[int, ...] = ()
    color: str = "#527a9a"
    operational: bool = False

    def __post_init__(self):
        if not isinstance(self.target, EventEditTarget) or not isinstance(self.status, ValidationStatus):
            raise BehaviourDomainError("Invalid timeline identity or status")
        _number(self.start, "Start")
        _number(self.end, "End")
        if not 0 <= self.start <= self.end:
            raise BehaviourDomainError("Invalid event interval")
        if not isinstance(self.code, str) or not self.code.strip():
            raise BehaviourDomainError("Invalid category code")
        _id(self.subject_id,"Subject",True)
        _id(self.track_id,"Track",True)
        if not isinstance(self.participants,tuple):
            raise BehaviourDomainError("Expected immutable participants")
        for sid in self.participants:
            _id(sid,"Participant")
        if self.participants and (len(self.participants)<2 or len(set(self.participants))!=len(self.participants)
                                  or self.subject_id is not None or self.track_id is not None):
            raise BehaviourDomainError("Invalid shared event")
        if type(self.operational) is not bool:
            raise BehaviourDomainError("Invalid operational flag")
        object.__setattr__(self,"participants",tuple(sorted(self.participants)))

    @property
    def kind(self):
        return EventKind.INSTANTANEOUS if self.start==self.end else EventKind.DURATION

    @property
    def lanes(self):
        if self.participants:
            return tuple(("subject",sid) for sid in self.participants)
        if self.subject_id is not None:
            return (("subject",self.subject_id),)
        if self.track_id is not None:
            return (("track",self.track_id),)
        return (("unassigned",0),)


@dataclass(frozen=True, slots=True)
class TimelineSnapshot:
    project_id: int
    video_id: int
    duration: float
    events: tuple[TimelineEvent, ...]

    def __post_init__(self):
        _id(self.project_id,"Project")
        _id(self.video_id,"Video")
        _number(self.duration,"Video duration")
        if self.duration<0 or not isinstance(self.events,tuple):
            raise BehaviourDomainError("Invalid timeline snapshot")
        ids=set()
        for e in self.events:
            if not isinstance(e,TimelineEvent) or (e.target.project_id,e.target.video_id)!=(self.project_id,self.video_id):
                raise BehaviourDomainError("Event outside timeline scope")
            if e.target.event_id in ids or e.end>self.duration:
                raise BehaviourDomainError("Duplicate event or interval outside video")
            ids.add(e.target.event_id)

    def event(self,event_id):
        _id(event_id,"Event ID")
        for event in self.events:
            if event.target.event_id==event_id:return event
        raise BehaviourDomainError("Event not in timeline")


@dataclass(frozen=True, slots=True)
class TimelineEdit:
    target: EventEditTarget
    operation: TimelineOperation
    timestamp: float
    actor: str
    reason: str
    segment_policy: TimelineSegmentPolicy = TimelineSegmentPolicy.KEEP
    evidence_reconfirmed: bool = False

    def __post_init__(self):
        if not isinstance(self.target,EventEditTarget) or not isinstance(self.operation,TimelineOperation):
            raise BehaviourDomainError("Invalid timeline edit target or operation")
        _number(self.timestamp,"Target time")
        if self.timestamp<0:
            raise BehaviourDomainError("Negative timestamp")
        if not isinstance(self.segment_policy,TimelineSegmentPolicy) or type(self.evidence_reconfirmed) is not bool:
            raise BehaviourDomainError("Invalid segment policy or evidence flag")
        for value,limit in ((self.actor,200),(self.reason,10000)):
            if not isinstance(value,str) or not value.strip() or len(value.strip())>limit or "\x00" in value or any(0xD800<=ord(c)<=0xDFFF for c in value):
                raise BehaviourDomainError("Valid researcher and reason required")


def edited_interval(event, operation, timestamp, duration):
    """Move by new start; resize only one edge. No clipping or kind conversion."""
    if not isinstance(event,TimelineEvent) or not isinstance(operation,TimelineOperation):
        raise BehaviourDomainError("Invalid timeline operation")
    _number(timestamp,"Target time")
    _number(duration,"Video duration")
    a,b=event.start,event.end
    if operation is TimelineOperation.MOVE:
        if timestamp == a:
            raise BehaviourDomainError("No timeline change")
        a,b=timestamp,timestamp+(b-a)
    elif event.kind is EventKind.INSTANTANEOUS:
        raise BehaviourDomainError("Point events can move but cannot resize")
    elif operation is TimelineOperation.RESIZE_START:
        a=timestamp
    else:
        b=timestamp
    if not 0<=a<=b<=duration or (event.kind is EventKind.DURATION and a==b):
        raise BehaviourDomainError("Invalid interval; event must retain its kind and fit the video")
    if (a,b)==(event.start,event.end):
        raise BehaviourDomainError("No timeline change")
    return a,b


@dataclass(frozen=True, slots=True)
class TimelineRow:
    lane: tuple[str,int]
    level: int
    events: tuple[TimelineEvent,...]


def layout_rows(snapshot, *, subject_id=None, code=None, status=None):
    """Pack overlap into subrows. Shared events appear on every participant lane,
    always with the same event ID; touching endpoints are separated visually."""
    if subject_id is not None:_id(subject_id,"Filter subject")
    if status is not None and not isinstance(status,ValidationStatus):
        raise BehaviourDomainError("Invalid status filter")
    groups={}
    for e in sorted(snapshot.events,key=lambda e:(e.start,e.end,e.target.event_id)):
        if code is not None and e.code!=code or status is not None and e.status is not status:
            continue
        for lane in e.lanes:
            if subject_id is not None and lane!=("subject",subject_id):continue
            groups.setdefault(lane,[]).append(e)
    result=[]
    for lane,events in sorted(groups.items()):
        levels=[]
        for e in events:
            for level in levels:
                if level[-1].end<e.start:
                    level.append(e);break
            else:
                levels.append([e])
        result.extend(TimelineRow(lane,i,tuple(es)) for i,es in enumerate(levels))
    return tuple(result)
