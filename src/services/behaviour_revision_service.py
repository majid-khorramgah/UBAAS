"""Researcher-controlled validation, revision and historical recovery.

Caller owns the outer transaction. Each mutation is an atomic savepoint.
"""
from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import datetime
import json

from sqlalchemy import select, text, delete
from src.annotation import (BehaviourEventDraft, MultiSubjectEventDraft, OperationalEvidence,
                            ValidationEvent, ValidationStatus, validate_event, validate_operational_event)
from src.annotation.domain import BehaviourDomainError, _id
from src.annotation.event_metadata import MetadataEdit, changed_values, validate_notes
from src.database.models import BehaviouralEvent, BehaviourEventRevision, EventSubject
from src.database.repositories import BehaviouralEventRepository, SubjectRepository, SpatialSegmentRepository
from src.services.annotation_service import AnnotationService
from src.services.behaviour_domain_service import BehaviourDomainService
from src.services.multi_subject_event_service import MultiSubjectEventService
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


class StaleBehaviourRevision(InvalidAnnotationError):
    """The supplied expected revision is not the current revision."""


@dataclass(frozen=True, slots=True)
class BehaviourRevisionEntry:
    event_id: int
    revision: int
    action: str
    actor: str
    reason: str
    recorded_at: datetime
    source_revision: int | None
    _before_json: str | None
    _after_json: str

    @property
    def before(self):
        return json.loads(self._before_json) if self._before_json is not None else None

    @property
    def after(self):
        return json.loads(self._after_json)

    @property
    def eligible_for_training(self):
        """Status of this historical revision ONLY, not current dataset eligibility."""
        return self.after["validation_status"] == "approved"


def _entry(row):
    return BehaviourRevisionEntry(row.event_id, row.revision, row.action, row.actor, row.reason,
                                  row.recorded_at, row.source_revision,
                                  json.dumps(row.before_state) if row.before_state is not None else None,
                                  json.dumps(row.after_state))


def _metadata(actor, reason):
    for value, maximum in ((actor, 200), (reason, 10000)):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or "\x00" in value:
            raise InvalidAnnotationError("A nonempty actor and reason are required")
        try:
            value.encode("utf-8")
        except UnicodeError as exc:
            raise InvalidAnnotationError("Invalid metadata encoding") from exc
    return actor.strip(), reason.strip()


def _draft(state):
    return BehaviourEventDraft(**{f.name: state[f.name] for f in fields(BehaviourEventDraft)})


def _validation_event(state):
    definition = state["ethogram_snapshot"] or {}
    return ValidationEvent(state["id"], _draft(state), ValidationStatus(state["validation_status"]),
                           definition.get("code"), definition.get("exclusive_group"),
                           tuple(state["participant_ids"]))


class BehaviourRevisionService:
    def __init__(self, session):
        self.session = session
        self.repo = BehaviouralEventRepository(session)
        self.annotations = AnnotationService(session)

    def _scope(self, project_id, video_id, event_id):
        for value in (project_id, video_id, event_id):
            _id(value, "scope ID")
        event = self.session.scalar(select(BehaviouralEvent).where(
            BehaviouralEvent.id == event_id, BehaviouralEvent.project_id == project_id,
            BehaviouralEvent.video_id == video_id).execution_options(populate_existing=True))
        if event is None:
            raise EntityNotFoundError("Event not found in project/video")
        return event

    def _lock(self, project_id, video_id, event_id, expected_revision, target_track_id=None):
        if type(expected_revision) is not int or expected_revision < 0:
            raise InvalidAnnotationError("Expected revision must be a nonnegative integer")
        self._scope(project_id, video_id, event_id)
        event = self.repo._lock_event_for_change(event_id, target_track_id=target_track_id)
        if event is None or (event.project_id, event.video_id) != (project_id, video_id):
            raise EntityNotFoundError("Event not found in project/video")
        if event.revision != expected_revision:
            raise StaleBehaviourRevision("Stale annotation revision; reload before editing")
        return event

    def _serialize(self, video_id):
        _id(video_id, "Video ID")
        # Advisory lock only for contract writers; existing legacy APIs remain compatible.
        if self.session.scalar(text("SHOW transaction_isolation")) != "read committed":
            raise InvalidAnnotationError("Annotation revisions require READ COMMITTED isolation")
        self.session.execute(text("SELECT pg_advisory_xact_lock(1270, :video)"), {"video": video_id})

    @contextmanager
    def _authorized(self, event_id):
        previous = self.session.scalar(text("SELECT current_setting('ubaas.annotation_revision_event',true)"))
        self.session.execute(text("SELECT set_config('ubaas.annotation_revision_event', :v, true)"),
                             {"v": str(event_id)})
        # On an exception the surrounding savepoint rolls back the setting.
        yield
        self.session.execute(text("SELECT set_config('ubaas.annotation_revision_event', :v, true)"),
                             {"v": previous or ""})

    def _state(self, event_id):
        self.session.flush()
        return self.session.scalar(text("SELECT ubaas_behaviour_state(:id)"), {"id": event_id})

    def _record(self, event, action, actor, reason, before, source_revision=None):
        event.revision += 1
        self.session.flush()
        row = BehaviourEventRevision(event_id=event.id, revision=event.revision,
            action=action, actor=actor, reason=reason, before_state=before,
            after_state=self._state(event.id), source_revision=source_revision)
        self.session.add(row)
        self.session.flush()
        return _entry(row)

    @staticmethod
    def _unpack(draft):
        if isinstance(draft, MultiSubjectEventDraft):
            return draft.event, draft.participant_ids, draft.operational_evidence
        if isinstance(draft, BehaviourEventDraft):
            return draft, (), None
        raise InvalidAnnotationError("Expected ordinary or multi-subject draft")

    def submit(self, draft, *, actor, reason, auto_associate_segment=True):
        actor, reason = _metadata(actor, reason)
        event_draft, _, _ = self._unpack(draft)
        validate_notes(event_draft.notes)
        with self.session.begin_nested():
            self._serialize(event_draft.video_id)
            if isinstance(draft, MultiSubjectEventDraft):
                created = MultiSubjectEventService(self.session).submit(draft, auto_associate_segment=auto_associate_segment)
            else:
                created = BehaviourDomainService(self.session).submit(draft, auto_associate_segment=auto_associate_segment)
            event = self.session.get(BehaviouralEvent, created.event_id)
            with self._authorized(event.id):
                return self._record(event, "submit", actor, reason, None)

    def adopt(self, project_id, video_id, event_id, *, actor, reason, expected_revision=0):
        """Start tracking a legacy event without fabricating historical decisions."""
        actor, reason = _metadata(actor, reason)
        with self.session.begin_nested():
            self._serialize(video_id)
            event = self._lock(project_id, video_id, event_id, expected_revision)
            if event.revision != 0:
                raise InvalidAnnotationError("Event already has a managed history")
            before = self._state(event.id)
            with self._authorized(event.id):
                event.validation_status = "pending"
                return self._record(event, "adopt", actor, reason, before)

    def history(self, project_id, video_id, event_id):
        self._scope(project_id, video_id, event_id)
        rows = self.session.scalars(select(BehaviourEventRevision).where(
            BehaviourEventRevision.event_id == event_id).order_by(BehaviourEventRevision.revision)
            .execution_options(populate_existing=True))
        return tuple(_entry(row) for row in rows)

    def current(self, project_id, video_id, event_id):
        """Read the current managed revision in one scoped SQL statement."""
        self._scope(project_id, video_id, event_id)
        row = self.session.scalar(select(BehaviourEventRevision).join(
            BehaviouralEvent, (BehaviouralEvent.id == BehaviourEventRevision.event_id) &
            (BehaviouralEvent.revision == BehaviourEventRevision.revision)).where(
            BehaviouralEvent.project_id == project_id, BehaviouralEvent.video_id == video_id,
            BehaviouralEvent.id == event_id).execution_options(populate_existing=True))
        if row is None:
            raise InvalidAnnotationError("Event has no managed history")
        return _entry(row)

    def is_training_eligible(self, project_id, video_id, event_id):
        """Current approval gate only; dataset quality checks remain necessary."""
        return self.current(project_id, video_id, event_id).eligible_for_training

    def _validate_segment(self, segment_id, video_id, project_id, start, end):
        try:
            SpatialSegmentRepository(self.session).validate_link(segment_id, video_id, project_id, start, end)
        except LookupError as exc:
            raise EntityNotFoundError(str(exc)) from exc
        except BehaviourDomainError as exc:
            raise InvalidAnnotationError(str(exc)) from exc

    def validate(self, project_id, video_id, event_id):
        self._scope(project_id, video_id, event_id)
        states = self.session.execute(text(
            "SELECT ubaas_behaviour_state(id) FROM behavioural_events "
            "WHERE project_id=:p AND video_id=:v ORDER BY id"), {"p": project_id, "v": video_id}).scalars().all()
        target = next((state for state in states if state["id"] == event_id), None)
        if target is None:
            raise EntityNotFoundError("Event not found")
        return validate_event(_validation_event(target), (
            _validation_event(state) for state in states if state["id"] != event_id))

    def _validate_links(self, state):
        draft = _draft(state)
        fields_ = self.annotations._prepare_event(
            draft.video_id, draft.behaviour_category_id, draft.start_time, draft.end_time,
            draft.subject_id, draft.track_id, draft.segment_id, draft.confidence, draft.notes,
            auto_associate_segment=False)
        if fields_["subject_id"] != draft.subject_id:
            raise InvalidAnnotationError("Track assignment changed; correct event before approval")
        self._validate_segment(
            draft.segment_id, draft.video_id, draft.project_id, draft.start_time, draft.end_time)
        members = tuple(state["participant_ids"])
        self._validate_members(draft.project_id, members)
        snapshot = state["ethogram_snapshot"] or {}
        evidence = snapshot.get("operational_evidence")
        validate_operational_event(snapshot.get("operational_profile"),
            OperationalEvidence.from_record(evidence) if evidence is not None else None,
            is_multi_subject=state["is_multi_subject"], start_time=draft.start_time, end_time=draft.end_time)

    def review(self, project_id, video_id, event_id, *, expected_revision, decision, actor, reason):
        actor, reason = _metadata(actor, reason)
        if decision not in ("approved", "rejected"):
            raise InvalidAnnotationError("Invalid review decision")
        with self.session.begin_nested():
            self._serialize(video_id)
            event = self._lock(project_id, video_id, event_id, expected_revision)
            if event.revision == 0 or event.validation_status != "pending":
                raise InvalidAnnotationError("Review requires a pending managed event")
            before = self._state(event.id)
            if decision == "approved":
                self._validate_links(before)
                report = self.validate(project_id, video_id, event_id)
                if not report.can_approve:
                    raise InvalidAnnotationError("Approval blocked: " + ", ".join(
                        f.code for f in report.findings if f.severity.value == "error"))
            with self._authorized(event.id):
                event.validation_status = decision
                return self._record(event, "approve" if decision == "approved" else "reject",
                                    actor, reason, before)

    def _validate_members(self, project_id, members):
        repo = SubjectRepository(self.session)
        for sid in members:
            subject = repo.lock_subject(sid, project_id=project_id)
            if subject is None or not subject.is_active:
                raise InvalidAnnotationError("Participant missing, archived or outside project")

    def _correct(self, event, draft, actor, reason, action, source_revision, auto_associate_segment):
        if event.revision == 0:
            raise InvalidAnnotationError("Adopt a legacy event before correction")
        d, members, evidence = self._unpack(draft)
        if (d.project_id, d.video_id) != (event.project_id, event.video_id):
            raise InvalidAnnotationError("Correction cannot change project/video")
        before = self._state(event.id)
        if action == "correct" and d.notes != before["notes"]:
            validate_notes(d.notes)
        prepared = self.annotations._prepare_event(
            d.video_id, d.behaviour_category_id, d.start_time, d.end_time, d.subject_id, d.track_id,
            d.segment_id, d.confidence, d.notes, auto_associate_segment=auto_associate_segment)
        self._validate_members(d.project_id, members)
        self._validate_segment(
            prepared["segment_id"], d.video_id, d.project_id, d.start_time, d.end_time)
        snapshot = self.repo._ethogram_snapshot(d.behaviour_category_id, d.project_id)
        validate_operational_event(snapshot.get("operational_profile"), evidence,
            is_multi_subject=bool(members), start_time=d.start_time, end_time=d.end_time)
        if evidence is not None:
            snapshot["operational_evidence"] = evidence.to_record()
        with self._authorized(event.id):
            # Reopen first, preserving 12.6 reviewed-segment protection.
            event.validation_status = "pending"
            self.session.flush()
            for name, value in prepared.items():
                setattr(event, name, value)
            event.ethogram_snapshot = snapshot
            event.is_multi_subject = bool(members)
            self.session.flush()
            old_members = set(before["participant_ids"])
            new_members = set(members)
            if old_members - new_members:
                self.session.execute(delete(EventSubject).where(
                    EventSubject.event_id == event.id,
                    EventSubject.subject_id.in_(old_members - new_members)))
            self.session.add_all(EventSubject(event_id=event.id, subject_id=sid, project_id=d.project_id)
                                 for sid in sorted(new_members - old_members))
            self.session.flush()
            return self._record(event, action, actor, reason, before, source_revision)

    def correct(self, project_id, video_id, event_id, draft, *, expected_revision, actor, reason,
                auto_associate_segment=False):
        actor, reason = _metadata(actor, reason)
        d, _, _ = self._unpack(draft)
        with self.session.begin_nested():
            self._serialize(video_id)
            event = self._lock(project_id, video_id, event_id, expected_revision, d.track_id)
            return self._correct(event, draft, actor, reason, "correct", None, auto_associate_segment)

    def correct_metadata(self, edit):
        """Audited time/identity-independent notes/confidence correction.

        Keep historical definition/segment/evidence snapshots exactly as recorded.
        Do not rebind historical identity or recapture mutable catalogue metadata.
        Any actual edit reopens pending review, even on archived identities.
        """
        if not isinstance(edit, MetadataEdit):
            raise InvalidAnnotationError("Expected metadata edit")
        actor, reason = _metadata(edit.actor, edit.reason)
        t = edit.target
        with self.session.begin_nested():
            self._serialize(t.video_id)
            event = self._lock(t.project_id,t.video_id,t.event_id,t.expected_revision)
            if event.revision == 0:
                raise InvalidAnnotationError("Adopt a legacy event before correction")
            before = self._state(event.id)
            notes,confidence = changed_values(edit,before["notes"],before["confidence"])
            with self._authorized(event.id):
                event.validation_status = "pending"
                event.notes = notes
                event.confidence = confidence
                return self._record(event,"correct",actor,reason,before)

    def restore(self, project_id, video_id, event_id, source_revision, *, expected_revision, actor, reason):
        """Restore historical content as a new pending revision using today's valid catalogue."""
        actor, reason = _metadata(actor, reason)
        _id(source_revision, "Source revision")
        if type(expected_revision) is not int or expected_revision < 1:
            raise InvalidAnnotationError("Expected revision must be a positive integer")
        with self.session.begin_nested():
            self._serialize(video_id)
            self._scope(project_id, video_id, event_id)
            source = self.session.get(BehaviourEventRevision, (event_id, source_revision))
            if source is None or source_revision >= expected_revision:
                raise InvalidAnnotationError("Restore requires an earlier recorded revision")
            state = source.after_state
            d = _draft(state)
            event = self._lock(project_id, video_id, event_id, expected_revision, d.track_id)
            definition = state["ethogram_snapshot"] or {}
            record = definition.get("operational_evidence")
            draft = MultiSubjectEventDraft(d, tuple(state["participant_ids"]),
                OperationalEvidence.from_record(record) if record is not None else None) if state["is_multi_subject"] else d
            return self._correct(event, draft, actor, reason, "restore", source_revision, False)
