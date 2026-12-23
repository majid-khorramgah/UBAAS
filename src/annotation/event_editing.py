"""Detached manual event commands; no approval or persistence side effects."""
from dataclasses import dataclass
from .domain import BehaviourDomainError, BehaviourEventDraft, EventKind, _id
from .selection import SelectionToken
from .multi_subject import MultiSubjectEventDraft
from .operational import OperationalEvidence, validate_operational_event, operational_rule


@dataclass(frozen=True, slots=True)
class EventCategoryChoice:
    category_id: int
    definition_version: int
    code: str
    name: str
    definition: str | None = None
    operational_profile: str | None = None

    def __post_init__(self):
        _id(self.category_id, "category ID")
        _id(self.definition_version, "definition version")
        if not all(isinstance(s, str) and s.strip() for s in (self.code, self.name)):
            raise BehaviourDomainError("Invalid category")
        if self.operational_profile is not None:
            operational_rule(self.operational_profile)


@dataclass(frozen=True, slots=True)
class EventEditTarget:
    project_id: int
    video_id: int
    event_id: int
    expected_revision: int

    def __post_init__(self):
        for key in ("project_id", "video_id", "event_id", "expected_revision"):
            _id(getattr(self, key), key)


@dataclass(frozen=True, slots=True)
class ManualEventRequest:
    selection: SelectionToken
    category: EventCategoryChoice
    kind: EventKind
    start_time: float
    end_time: float
    actor: str
    reason: str
    segment_id: int | None = None
    auto_associate_segment: bool = True
    confidence: float | None = None
    notes: str | None = None
    evidence: OperationalEvidence | None = None
    target: EventEditTarget | None = None

    def __post_init__(self):
        if not isinstance(self.selection, SelectionToken) or not isinstance(self.category, EventCategoryChoice):
            raise BehaviourDomainError("Explicit selection and category required")
        if not isinstance(self.kind, EventKind):
            raise BehaviourDomainError("Choose event kind")
        if type(self.auto_associate_segment) is not bool or (self.auto_associate_segment and self.segment_id is not None):
            raise BehaviourDomainError("Choose automatic OR explicit segment association")
        for value, maximum in ((self.actor, 200), (self.reason, 10000)):
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or "\x00" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
                raise BehaviourDomainError("Valid actor and reason required")
        # A correction may preserve legacy notes byte-for-byte; the managed
        # writer validates changed values against its locked current snapshot.
        if self.notes is not None and (not isinstance(self.notes,str) or "\x00" in self.notes or any(0xD800 <= ord(c) <= 0xDFFF for c in self.notes)):
            raise BehaviourDomainError("Invalid notes")
        if self.target is None:
            from .event_metadata import validate_notes
            validate_notes(self.notes)
        if self.target is not None:
            c = self.selection.context
            if not isinstance(self.target, EventEditTarget) or (self.target.project_id,self.target.video_id)!=(c.project_id,c.video_id):
                raise BehaviourDomainError("Edit target outside selection scope")
        d = self._event()
        if d.kind is not self.kind:
            raise BehaviourDomainError("Event kind does not match interval")
        validate_operational_event(self.category.operational_profile, self.evidence,
            is_multi_subject=bool(self.selection.participant_ids), start_time=d.start_time,end_time=d.end_time)

    def _event(self):
        token = self.selection
        return BehaviourEventDraft(token.context.project_id, token.context.video_id, self.category.category_id,
            self.start_time, self.end_time, subject_id=token.subject_id, track_id=token.track_id,
            segment_id=self.segment_id, confidence=self.confidence, notes=self.notes)

    def to_draft(self):
        d = self._event()
        if self.selection.participant_ids:
            return MultiSubjectEventDraft(d, self.selection.participant_ids,self.evidence)
        return d
