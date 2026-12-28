"""Immutable editable batch drafts and versioned, project-scoped keyboard bindings."""
from dataclasses import dataclass, replace
import re
from .domain import BehaviourDomainError, _id
from .event_editing import ManualEventRequest, EventCategoryChoice
from .ethogram import EthogramDefinition

MAX_BATCH_SIZE=100


def _key(request):
    s=request.selection
    return (s.subject_id,s.track_id,s.participant_ids,request.category.category_id,
            request.start_time,request.end_time)


@dataclass(frozen=True, slots=True)
class BatchDraft:
    project_id: int
    video_id: int
    items: tuple[ManualEventRequest,...]=()

    def __post_init__(self):
        _id(self.project_id,"Project");_id(self.video_id,"Video")
        if not isinstance(self.items,tuple) or len(self.items)>MAX_BATCH_SIZE:
            raise BehaviourDomainError("Batch must be an immutable sequence of at most 100 drafts")
        keys=set()
        for r in self.items:
            if not isinstance(r,ManualEventRequest) or r.target is not None:
                raise BehaviourDomainError("Batch accepts new observations only; use the event editor for saved revisions")
            c=r.selection.context
            if (c.project_id,c.video_id)!=(self.project_id,self.video_id):
                raise BehaviourDomainError("Batch must belong to one project/video")
            key=_key(r)
            if key in keys:raise BehaviourDomainError("Duplicate observation in batch")
            keys.add(key)

    def add(self,request):
        return replace(self,items=(*self.items,request))

    def _index(self,index):
        if type(index) is not int or not 0<=index<len(self.items):
            raise BehaviourDomainError("Select a valid draft")

    def change(self,index,request):
        self._index(index)
        return replace(self,items=(*self.items[:index],request,*self.items[index+1:]))

    def remove(self,index):
        self._index(index)
        return replace(self,items=(*self.items[:index],*self.items[index+1:]))

    def clear(self):
        return replace(self,items=())


@dataclass(frozen=True, slots=True)
class ShortcutBinding:
    category: EventCategoryChoice
    key: str

    def __post_init__(self):
        if not isinstance(self.category,EventCategoryChoice) or not isinstance(self.key,str) or not re.fullmatch(r"[A-Za-z0-9]",self.key):
            raise BehaviourDomainError("Shortcut must be one ASCII letter or digit")
        object.__setattr__(self,"key",self.key.upper())


@dataclass(frozen=True, slots=True)
class ShortcutMap:
    project_id: int
    bindings: tuple[ShortcutBinding,...]=()

    def __post_init__(self):
        _id(self.project_id,"Project")
        if not isinstance(self.bindings,tuple) or not all(isinstance(b,ShortcutBinding) for b in self.bindings):
            raise BehaviourDomainError("Expected immutable bindings")
        if len({b.key for b in self.bindings})!=len(self.bindings) or len({b.category.category_id for b in self.bindings})!=len(self.bindings):
            raise BehaviourDomainError("Conflicting shortcut assignments")

    def lookup(self,key):
        if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9]",key):return None
        return next((b.category for b in self.bindings if b.key==key.upper()),None)


@dataclass(frozen=True, slots=True)
class EthogramRow:
    project_id: int
    category: EventCategoryChoice
    dimension: str
    exclusive_group: str | None
    color: str
    shortcut: str | None
    is_active: bool
    parent_code: str | None=None
    event_kind: str="any"
    alternate_shortcuts: tuple=()
    custom_fields: dict | None=None


@dataclass(frozen=True, slots=True)
class EthogramChange:
    project_id: int
    spec: EthogramDefinition
    category_id: int | None=None
    expected_version: int | None=None

    def __post_init__(self):
        _id(self.project_id,"Project")
        if not isinstance(self.spec,EthogramDefinition):
            raise BehaviourDomainError("Expected ethogram definition")
        if (self.category_id is None)!=(self.expected_version is None):
            raise BehaviourDomainError("Edit requires ID and expected version")
        _id(self.category_id,"Category",True);_id(self.expected_version,"Version",True)
