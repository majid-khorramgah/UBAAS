"""Portable per-video lane preferences; no saved events or authorization tokens."""
from dataclasses import dataclass,asdict
from .domain import EventKind

@dataclass(frozen=True)
class LaneSpec:
    track_id:int|None
    subject_id:int|None
    assigned_subject_id:int|None
    category_id:int
    definition_version:int
    kind:str

    def __post_init__(self):
        if (self.track_id is None)==(self.subject_id is None):raise ValueError("Exactly one identity required")
        for value in (self.track_id,self.subject_id,self.assigned_subject_id):
            if value is not None and (type(value) is not int or value<=0):raise ValueError("Invalid identity")
        if self.track_id is None and self.assigned_subject_id is not None:raise ValueError("Assignment is track-only")
        if any(type(x) is not int or x<=0 for x in (self.category_id,self.definition_version)):
            raise ValueError("Invalid definition")
        EventKind(self.kind)

    @property
    def key(self):
        return self.track_id,self.subject_id,self.category_id,self.kind

def decode_lanes(data):
    if not isinstance(data,list) or len(data)>500:raise ValueError("Invalid lane preferences")
    try:lanes=tuple(LaneSpec(**x) for x in data)
    except TypeError as exc:raise ValueError("Invalid lane preferences") from exc
    if len({x.key for x in lanes})!=len(lanes):raise ValueError("Duplicate lane preference")
    return lanes

def encode_lanes(lanes):
    result=[asdict(x) for x in lanes]
    decode_lanes(result)
    return result
