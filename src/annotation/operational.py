"""Versioned, observable SOCIAL/GROUP coding protocol (not an inference model)."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite

from .domain import BehaviourDomainError


class OperationalProfile(str, Enum):
    SOCIAL_V1 = "SOCIAL_V1"
    GROUP_V1 = "GROUP_V1"


class EvidenceCue(str, Enum):
    RECIPROCAL_COMMUNICATION = "RECIPROCAL_COMMUNICATION"
    GESTURE_AND_RESPONSE = "GESTURE_AND_RESPONSE"
    DIRECTED_PHYSICAL_EXCHANGE = "DIRECTED_PHYSICAL_EXCHANGE"
    COORDINATED_MOVEMENT = "COORDINATED_MOVEMENT"
    SHARED_ACTIVITY_COORDINATION = "SHARED_ACTIVITY_COORDINATION"
    COORDINATED_STOP_START = "COORDINATED_STOP_START"
    PROXIMITY_ONLY = "PROXIMITY_ONLY"
    PARALLEL_MOVEMENT_ONLY = "PARALLEL_MOVEMENT_ONLY"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True, slots=True)
class OperationalRule:
    profile: OperationalProfile
    code: str
    dimension: str
    name: str
    definition: str
    included_cues: tuple[EvidenceCue, ...]
    duration_required: bool


RULES = (
    OperationalRule(
        OperationalProfile.SOCIAL_V1, "SOCIAL", "SOCIAL_INTERACTION",
        "Social interaction",
        "Observable directed exchange between at least two identified research subjects, "
        "such as reciprocal communication, a gesture with a visible response, or a directed "
        "physical exchange. Mere proximity, unconfirmed speech, co-movement, or assumed "
        "relationships are not sufficient. Code the observed exchange, not group membership.",
        (EvidenceCue.RECIPROCAL_COMMUNICATION, EvidenceCue.GESTURE_AND_RESPONSE,
         EvidenceCue.DIRECTED_PHYSICAL_EXCHANGE), False,
    ),
    OperationalRule(
        OperationalProfile.GROUP_V1, "GROUP", "GROUP_MEMBERSHIP",
        "Group activity",
        "Observable coordination or sustained joint activity of at least two identified "
        "research subjects, such as coordinated movement, a coordinated shared activity, "
        "or coordinated stops and starts. Mere proximity, parallel movement, and a single "
        "social exchange do not establish group membership. Code only the observed interval, "
        "not an assumed relationship or permanent group identity.",
        (EvidenceCue.COORDINATED_MOVEMENT, EvidenceCue.SHARED_ACTIVITY_COORDINATION,
         EvidenceCue.COORDINATED_STOP_START), True,
    ),
)


def operational_rule(profile: str | OperationalProfile) -> OperationalRule:
    try:
        version = OperationalProfile(profile)
    except (TypeError, ValueError) as exc:
        raise BehaviourDomainError("Unknown operational profile") from exc
    return next(rule for rule in RULES if rule.profile is version)


@dataclass(frozen=True, slots=True)
class OperationalEvidence:
    """Researcher-attested, structured cues; not automatic proof of behaviour."""
    profile: OperationalProfile
    cues: tuple[EvidenceCue, ...]
    observation: str

    def __post_init__(self):
        rule = operational_rule(self.profile)
        if not isinstance(self.cues, (tuple, list)) or not self.cues:
            raise BehaviourDomainError("At least one observed evidence cue is required")
        try:
            cues = tuple(EvidenceCue(cue) for cue in self.cues)
        except (ValueError, TypeError) as exc:
            raise BehaviourDomainError("Unknown evidence cue") from exc
        if len(set(cues)) != len(cues):
            raise BehaviourDomainError("Duplicate evidence cue")
        if any(cue not in rule.included_cues for cue in cues):
            raise BehaviourDomainError("Evidence cue does not support this operational profile")
        if (not isinstance(self.observation, str) or not self.observation.strip()
                or len(self.observation.strip()) > 2000
                or "\x00" in self.observation
                or any(0xD800 <= ord(c) <= 0xDFFF for c in self.observation)):
            raise BehaviourDomainError("Observation must be 1–2000 valid characters")
        object.__setattr__(self, "profile", rule.profile)
        object.__setattr__(self, "cues", tuple(sorted(cues, key=lambda cue: cue.value)))
        object.__setattr__(self, "observation", self.observation.strip())

    def to_record(self) -> dict:
        return {"profile": self.profile.value, "cues": [cue.value for cue in self.cues],
                "observation": self.observation}

    @classmethod
    def from_record(cls, record: dict) -> "OperationalEvidence":
        if not isinstance(record, dict) or set(record) != {"profile", "cues", "observation"}:
            raise BehaviourDomainError("Invalid operational evidence record")
        return cls(record["profile"], record["cues"], record["observation"])


def validate_operational_event(profile, evidence, *, is_multi_subject, start_time, end_time):
    """Validate semantics against the captured profile, not mutable display text."""
    if profile is None:
        if evidence is not None:
            raise BehaviourDomainError("Evidence requires an enabled operational profile")
        return
    rule = operational_rule(profile)
    if is_multi_subject is not True:
        raise BehaviourDomainError("Operational event requires multiple identified subjects")
    if not isinstance(evidence, OperationalEvidence) or evidence.profile is not rule.profile:
        raise BehaviourDomainError("Matching operational evidence is required")
    try:
        valid = all(type(t) in (int, float) and isfinite(t) for t in (start_time, end_time))
    except OverflowError:
        valid = False
    if not valid or not 0 <= start_time <= end_time:
        raise BehaviourDomainError("Invalid operational event interval")
    if rule.duration_required and end_time <= start_time:
        raise BehaviourDomainError("GROUP requires a positive observed duration")
