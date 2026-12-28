"""Portable, typed, unsaved duration draft. Never an approved event."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from math import isfinite
from .selection import SelectionContext, SelectionMode, SubjectChoice, TrackChoice, SelectionToken
from .event_editing import EventCategoryChoice

def identity(token):
    return token.mode,token.subject_id,token.track_id,token.participant_ids

@dataclass(frozen=True)
class DurationDraft:
    selection: SelectionToken
    category: EventCategoryChoice
    start: float
    actor: str

    def __post_init__(self):
        if not isinstance(self.selection,SelectionToken) or not isinstance(self.category,EventCategoryChoice):
            raise ValueError("Invalid draft identity or behaviour")
        if isinstance(self.start,bool) or not isinstance(self.start,(float,int)) or not isfinite(self.start) or self.start!=self.selection.context.timestamp:
            raise ValueError("Draft must begin at its observed selection timestamp")
        if not isinstance(self.actor,str) or not self.actor.strip() or len(self.actor)>80:
            raise ValueError("Invalid researcher")

    @property
    def key(self):
        return (self.selection.context.project_id,self.selection.context.video_id,identity(self.selection),self.category.category_id)

    @property
    def draft_id(self):
        return sha256(json.dumps([self.key,self.actor],sort_keys=True).encode()).hexdigest()

    def finish(self,token,category,end,actor):
        if (token.context.project_id,token.context.video_id,identity(token),category.category_id)!=self.key:
            raise ValueError("Re-select the same identity and definition at the end frame")
        if actor!=self.actor or category!=self.category or token.subjects!=self.selection.subjects:
            raise ValueError("Researcher, definition or subject revision changed; discard and review draft")
        if not isfinite(end) or end<=self.start:raise ValueError("Duration requires a later frame")
        return self.start,end

    def encode(self):
        # JSON normalization turns tuples and string-enums into a portable encoding.
        return json.loads(json.dumps(asdict(self),allow_nan=False))

    @classmethod
    def decode(cls,payload):
        if not isinstance(payload,dict) or set(payload)!={"selection","category","start","actor"}:
            raise ValueError("Invalid saved draft")
        s=payload["selection"]
        subjects=tuple(SubjectChoice(**x) for x in s["subjects"])
        t=s["track"]
        if t:
            t=dict(t);t["subject"]=SubjectChoice(**t["subject"]) if t["subject"] else None
            t=TrackChoice(**t)
        token=SelectionToken(SelectionContext(**s["context"]),SelectionMode(s["mode"]),subjects,t)
        return cls(token,EventCategoryChoice(**payload["category"]),payload["start"],payload["actor"])
