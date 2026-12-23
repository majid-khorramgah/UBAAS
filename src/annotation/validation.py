"""Pure overlap/validation contracts over captured annotation definitions."""
from dataclasses import dataclass
from enum import Enum
from .domain import BehaviourEventDraft, ValidationStatus
from .temporal import overlaps


class Severity(str, Enum):
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class ValidationFinding:
    code: str
    severity: Severity
    related_event_id: int | None = None


@dataclass(frozen=True, slots=True)
class ValidationReport:
    findings: tuple[ValidationFinding, ...]

    @property
    def can_approve(self):
        return not any(f.severity is Severity.ERROR for f in self.findings)


@dataclass(frozen=True, slots=True)
class ValidationEvent:
    event_id: int
    draft: BehaviourEventDraft
    status: ValidationStatus
    code: str | None
    exclusive_group: str | None
    participant_ids: tuple[int, ...] = ()

    @property
    def subjects(self):
        return frozenset(self.participant_ids) | (
            frozenset((self.draft.subject_id,)) if self.draft.subject_id is not None else frozenset())

    def shares_identity(self, other):
        # A track is only a local identity when the same track is linked.
        return bool(self.subjects & other.subjects) or (
            self.draft.track_id is not None and self.draft.track_id == other.draft.track_id)


def validate_event(target: ValidationEvent, others) -> ValidationReport:
    """Only explicit exclusivity conflicts prevent approval; pending conflicts warn."""
    findings = []
    if not target.code:
        findings.append(ValidationFinding("unknown_definition", Severity.ERROR))
    if not target.subjects and target.draft.track_id is None:
        findings.append(ValidationFinding("unassigned_identity", Severity.WARNING))
    if target.draft.segment_id is None:
        findings.append(ValidationFinding("unassigned_segment", Severity.WARNING))
    for other in sorted(others, key=lambda x: x.event_id):
        if (other.event_id == target.event_id or other.status is ValidationStatus.REJECTED
                or not overlaps(target.draft, other.draft) or not target.shares_identity(other)):
            continue
        if not other.code:
            findings.append(ValidationFinding("unknown_peer_definition", Severity.WARNING, other.event_id))
        elif target.code == other.code:
            if (target.draft.start_time, target.draft.end_time, target.subjects, target.draft.track_id) == (
                    other.draft.start_time, other.draft.end_time, other.subjects, other.draft.track_id):
                findings.append(ValidationFinding("possible_duplicate", Severity.WARNING, other.event_id))
        elif target.exclusive_group and target.exclusive_group == other.exclusive_group:
            severity = Severity.ERROR if other.status is ValidationStatus.APPROVED else Severity.WARNING
            findings.append(ValidationFinding("exclusive_overlap", severity, other.event_id))
    return ValidationReport(tuple(findings))
