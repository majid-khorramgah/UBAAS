"""Immutable manual annotation identity selections; no identity assignments."""
from dataclasses import dataclass
from enum import Enum
from .domain import BehaviourDomainError, _id, _number


class SelectionMode(str, Enum):
    SUBJECT = "subject"
    TRACK = "track"
    PARTICIPANTS = "participants"


@dataclass(frozen=True, slots=True)
class SelectionContext:
    project_id: int
    video_id: int
    timestamp: float

    def __post_init__(self):
        _id(self.project_id, "project ID")
        _id(self.video_id, "video ID")
        _number(self.timestamp, "timestamp")
        if self.timestamp < 0:
            raise BehaviourDomainError("Negative timestamp")


@dataclass(frozen=True, slots=True)
class SubjectChoice:
    subject_id: int
    revision: int
    code: str

    def __post_init__(self):
        _id(self.subject_id, "subject ID")
        _id(self.revision, "subject revision")
        if not isinstance(self.code, str) or not self.code.strip():
            raise BehaviourDomainError("Invalid subject code")


@dataclass(frozen=True, slots=True)
class TrackChoice:
    track_id: int
    revision: int
    code: str
    start_time: float
    end_time: float
    subject: SubjectChoice | None = None

    def __post_init__(self):
        _id(self.track_id, "track ID")
        _id(self.revision, "track revision")
        if not isinstance(self.code, str) or not self.code.strip():
            raise BehaviourDomainError("Invalid track code")
        _number(self.start_time, "track start")
        _number(self.end_time, "track end")
        if not 0 <= self.start_time <= self.end_time:
            raise BehaviourDomainError("Invalid track interval")
        if self.subject is not None and not isinstance(self.subject, SubjectChoice):
            raise BehaviourDomainError("Invalid linked subject")


@dataclass(frozen=True, slots=True)
class SelectionToken:
    context: SelectionContext
    mode: SelectionMode
    subjects: tuple[SubjectChoice, ...] = ()
    track: TrackChoice | None = None

    def __post_init__(self):
        if not isinstance(self.context, SelectionContext) or not isinstance(self.mode, SelectionMode):
            raise BehaviourDomainError("Invalid selection context or mode")
        if not isinstance(self.subjects, tuple) or not all(isinstance(s, SubjectChoice) for s in self.subjects):
            raise BehaviourDomainError("Expected immutable subject selections")
        ids = [s.subject_id for s in self.subjects]
        if len(set(ids)) != len(ids):
            raise BehaviourDomainError("Select distinct subjects")
        object.__setattr__(self, "subjects", tuple(sorted(self.subjects, key=lambda s:s.subject_id)))
        if self.mode is SelectionMode.TRACK:
            if not isinstance(self.track, TrackChoice):
                raise BehaviourDomainError("Track required")
            expected = (self.track.subject,) if self.track.subject is not None else ()
            if self.subjects != expected:
                raise BehaviourDomainError("Track identity must match its recorded subject link")
            if not self.track.start_time <= self.context.timestamp <= self.track.end_time:
                raise BehaviourDomainError("Track outside playhead interval")
        elif self.track is not None or (
            len(ids) != 1 if self.mode is SelectionMode.SUBJECT else len(ids) < 2
        ):
            raise BehaviourDomainError("Select one subject or at least two distinct participants, without a track")

    @property
    def subject_id(self):
        return self.subjects[0].subject_id if self.mode is not SelectionMode.PARTICIPANTS and self.subjects else None

    @property
    def track_id(self):
        return self.track.track_id if self.track is not None else None

    @property
    def participant_ids(self):
        return tuple(s.subject_id for s in self.subjects) if self.mode is SelectionMode.PARTICIPANTS else ()


@dataclass(frozen=True, slots=True)
class SelectionCatalog:
    context: SelectionContext
    subjects: tuple[SubjectChoice, ...]
    tracks: tuple[TrackChoice, ...]

    def __post_init__(self):
        if not isinstance(self.context, SelectionContext):
            raise BehaviourDomainError("Invalid selection context")
        if not isinstance(self.subjects, tuple) or not all(isinstance(s,SubjectChoice) for s in self.subjects):
            raise BehaviourDomainError("Invalid subject catalogue")
        if not isinstance(self.tracks, tuple) or not all(isinstance(t,TrackChoice) for t in self.tracks):
            raise BehaviourDomainError("Invalid track catalogue")
        if len({s.subject_id for s in self.subjects}) != len(self.subjects) or len({t.track_id for t in self.tracks}) != len(self.tracks):
            raise BehaviourDomainError("Duplicate catalogue identity")
        for track in self.tracks:
            if not track.start_time <= self.context.timestamp <= track.end_time:
                raise BehaviourDomainError("Track outside playhead interval")
            if track.subject is not None and track.subject not in self.subjects:
                raise BehaviourDomainError("Track subject missing from catalogue")

    def _subject(self, subject_id):
        _id(subject_id, "subject ID")
        for s in self.subjects:
            if s.subject_id == subject_id:
                return s
        raise BehaviourDomainError("Subject unavailable")

    def select_subject(self, subject_id):
        return SelectionToken(self.context, SelectionMode.SUBJECT, (self._subject(subject_id),))

    def select_track(self, track_id):
        _id(track_id, "track ID")
        for t in self.tracks:
            if t.track_id == track_id:
                return SelectionToken(self.context, SelectionMode.TRACK,
                                      (t.subject,) if t.subject else (), t)
        raise BehaviourDomainError("Track unavailable")

    def select_participants(self, subject_ids):
        if not isinstance(subject_ids, (list, tuple)):
            raise BehaviourDomainError("Expected a sequence of subject IDs")
        return SelectionToken(self.context, SelectionMode.PARTICIPANTS,
                              tuple(self._subject(sid) for sid in subject_ids))
