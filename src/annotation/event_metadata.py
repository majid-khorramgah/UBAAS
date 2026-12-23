"""Explicit, independent notes/confidence changes. Missing is not zero."""
from dataclasses import dataclass
from enum import Enum
from .domain import BehaviourDomainError, ValidationStatus, _number
from .event_editing import EventEditTarget

MAX_NOTE_LENGTH=10000


class FieldOperation(str,Enum):
    KEEP="keep"
    SET="set"
    CLEAR="clear"


class ConfidenceFilter(str,Enum):
    ALL="all"
    UNRATED="unrated"
    BELOW="below"
    AT_OR_ABOVE="at_or_above"


def validate_notes(value):
    """Validate newly supplied notes; legacy stored notes are not truncated."""
    if value is None:return
    if (not isinstance(value,str) or not value.strip() or len(value)>MAX_NOTE_LENGTH or
        "\x00" in value or any(0xD800<=ord(c)<=0xDFFF for c in value)):
        raise BehaviourDomainError(f"Notes must be 1–{MAX_NOTE_LENGTH} valid characters, or explicitly cleared")


def validate_confidence(value):
    if value is None:return
    _number(value,"Confidence")
    if not 0<=value<=1:
        raise BehaviourDomainError("Confidence must be between 0 and 1")


@dataclass(frozen=True,slots=True)
class NotesPatch:
    operation: FieldOperation=FieldOperation.KEEP
    value: str | None=None

    def __post_init__(self):
        if not isinstance(self.operation,FieldOperation):
            raise BehaviourDomainError("Invalid notes operation")
        if self.operation is FieldOperation.SET:
            if self.value is None:raise BehaviourDomainError("Set requires notes")
            validate_notes(self.value)
        elif self.value is not None:
            raise BehaviourDomainError("Keep/clear cannot carry a notes value")

    def apply(self,old):
        return old if self.operation is FieldOperation.KEEP else self.value


@dataclass(frozen=True,slots=True)
class ConfidencePatch:
    operation: FieldOperation=FieldOperation.KEEP
    value: float | None=None

    def __post_init__(self):
        if not isinstance(self.operation,FieldOperation):
            raise BehaviourDomainError("Invalid confidence operation")
        if self.operation is FieldOperation.SET:
            if self.value is None:raise BehaviourDomainError("Set requires confidence")
            validate_confidence(self.value)
        elif self.value is not None:
            raise BehaviourDomainError("Keep/clear cannot carry a confidence value")

    def apply(self,old):
        return old if self.operation is FieldOperation.KEEP else self.value


@dataclass(frozen=True,slots=True)
class MetadataEdit:
    target: EventEditTarget
    actor: str
    reason: str
    notes: NotesPatch=NotesPatch()
    confidence: ConfidencePatch=ConfidencePatch()

    def __post_init__(self):
        if not isinstance(self.target,EventEditTarget) or not isinstance(self.notes,NotesPatch) or not isinstance(self.confidence,ConfidencePatch):
            raise BehaviourDomainError("Invalid metadata edit")
        for value,limit in ((self.actor,200),(self.reason,10000)):
            if (not isinstance(value,str) or not value.strip() or len(value.strip())>limit
                or "\x00" in value or any(0xD800<=ord(c)<=0xDFFF for c in value)):
                raise BehaviourDomainError("Valid researcher and reason required")
        if self.notes.operation is self.confidence.operation is FieldOperation.KEEP:
            raise BehaviourDomainError("Choose at least one field to change")


@dataclass(frozen=True,slots=True)
class EventMetadataSnapshot:
    target: EventEditTarget
    code: str
    start: float
    end: float
    status: ValidationStatus
    notes: str | None
    confidence: float | None

    def __post_init__(self):
        if not isinstance(self.target,EventEditTarget) or not isinstance(self.status,ValidationStatus):
            raise BehaviourDomainError("Invalid metadata target/status")
        if not isinstance(self.code,str) or not self.code.strip():raise BehaviourDomainError("Invalid category code")
        _number(self.start,"Start");_number(self.end,"End")
        if not 0<=self.start<=self.end:raise BehaviourDomainError("Invalid interval")
        if self.notes is not None and not isinstance(self.notes,str):raise BehaviourDomainError("Invalid stored notes")
        validate_confidence(self.confidence)


def changed_values(edit,old_notes,old_confidence):
    if not isinstance(edit,MetadataEdit):raise BehaviourDomainError("Expected metadata edit")
    notes=edit.notes.apply(old_notes);confidence=edit.confidence.apply(old_confidence)
    if (notes,confidence)==(old_notes,old_confidence):
        raise BehaviourDomainError("No metadata change")
    return notes,confidence


def filter_confidence(events,mode=ConfidenceFilter.ALL,threshold=.5):
    """Thresholds are display filters only; no approval or calibration inference."""
    if not isinstance(mode,ConfidenceFilter):raise BehaviourDomainError("Invalid confidence filter")
    validate_confidence(threshold)
    if threshold is None:raise BehaviourDomainError("Threshold required")
    result=[]
    for event in events:
        if not isinstance(event,EventMetadataSnapshot):raise BehaviourDomainError("Invalid metadata snapshot")
        c=event.confidence
        if (mode is ConfidenceFilter.ALL or
            mode is ConfidenceFilter.UNRATED and c is None or
            mode is ConfidenceFilter.BELOW and c is not None and c<threshold or
            mode is ConfidenceFilter.AT_OR_ABOVE and c is not None and c>=threshold):
            result.append(event)
    return tuple(result)
