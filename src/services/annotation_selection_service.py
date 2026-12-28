"""Scoped selection catalogues and stale-target protection for manual annotation."""
from sqlalchemy import select, text

from src.annotation import (SelectionContext, SelectionCatalog, SelectionToken,
                            SubjectChoice, TrackChoice)
from src.annotation.domain import _number
from src.database.models import Video, Subject, Track
from src.database.repositories import SubjectRepository, TrackRepository
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError


class StaleAnnotationSelection(InvalidAnnotationError):
    """Selected identity or track changed; reload explicitly."""


def _subject(row):
    return SubjectChoice(row.id, row.revision, row.subject_code)


def _track(row, subject):
    return TrackChoice(row.id, row.revision, row.track_code, row.start_time, row.end_time, subject)


class AnnotationSelectionService:
    """Caller owns the session/transaction. Selection itself never writes.

    A subject is a project identity, not proof of presence in this frame.
    A track is only selectable within its inclusive recorded time interval;
    this is not a guarantee of frame-level visibility.
    """
    def __init__(self, session):
        self.session = session

    def _video(self, context):
        if not isinstance(context, SelectionContext):
            raise InvalidAnnotationError("Expected a selection context")
        video = self.session.scalar(select(Video).where(
            Video.id == context.video_id, Video.project_id == context.project_id
        ).execution_options(populate_existing=True))
        if video is None:
            raise EntityNotFoundError("Video not found in project")
        _number(video.duration, "video duration")
        if not 0 <= context.timestamp <= video.duration:
            raise InvalidAnnotationError("Selection timestamp outside video")
        return video

    def catalog(self, context, *, video_only=False):
        self._video(context)
        query=select(Subject).where(Subject.project_id == context.project_id, Subject.is_active.is_(True))
        if video_only:
            from src.services.subject_video_service import subject_membership
            query=query.where(subject_membership(context.video_id,context.project_id))
        rows = self.session.scalars(query.order_by(Subject.subject_code, Subject.id).execution_options(populate_existing=True)).all()
        subjects = tuple(_subject(s) for s in rows)
        by_id = {s.subject_id:s for s in subjects}
        tracks = self.session.scalars(select(Track).where(
            Track.video_id == context.video_id, Track.is_active.is_(True),
            Track.start_time <= context.timestamp, Track.end_time >= context.timestamp
        ).order_by(Track.track_code,Track.id).execution_options(populate_existing=True)).all()
        # A track with an unavailable linked subject cannot be treated as unassigned.
        choices = tuple(_track(t,by_id.get(t.subject_id)) for t in tracks
                        if t.subject_id is None or t.subject_id in by_id)
        return SelectionCatalog(context,subjects,choices)

    def resolve(self, token, *, start_time=None, end_time=None, for_write=False):
        """Revalidate a detached token; optional locks for the future event-write transaction.

        With for_write=True, acquire the same video advisory lock used by managed
        behaviour revisions, then Track -> sorted Subjects. Caller must perform
        the managed write in THIS transaction and release promptly. Read-only
        resolve is point-in-time advice, never an authorization token.
        """
        if not isinstance(token, SelectionToken) or type(for_write) is not bool:
            raise InvalidAnnotationError("Invalid selection token or lock flag")
        context=token.context
        video=self._video(context)
        if (start_time is None) != (end_time is None):
            raise InvalidAnnotationError("Supply both annotation interval endpoints")
        if start_time is None:
            start_time=end_time=context.timestamp
        _number(start_time,"annotation start")
        _number(end_time,"annotation end")
        if not 0 <= start_time <= end_time <= video.duration:
            raise InvalidAnnotationError("Annotation interval outside video")
        if for_write:
            # Same lock order as BehaviourRevisionService; avoid stale assignment
            # across a managed submit in the caller's transaction.
            if self.session.scalar(text("SHOW transaction_isolation")) != "read committed":
                raise InvalidAnnotationError("Managed selection requires READ COMMITTED isolation")
            self.session.execute(text("SELECT pg_advisory_xact_lock(1270, :video)"),{"video":context.video_id})
        track=None
        if token.track is not None:
            if for_write:
                track=TrackRepository(self.session).lock_track(token.track.track_id,video_id=context.video_id)
            else:
                track=self.session.scalar(select(Track).where(
                    Track.id==token.track.track_id,Track.video_id==context.video_id
                ).execution_options(populate_existing=True))
            if track is None or not track.is_active or track.subject_id != token.subject_id:
                raise StaleAnnotationSelection("Track unavailable or subject assignment changed")
        subjects=[]
        for choice in token.subjects:
            if for_write:
                row=SubjectRepository(self.session).lock_subject(choice.subject_id,project_id=context.project_id)
            else:
                row=self.session.scalar(select(Subject).where(
                    Subject.id==choice.subject_id,Subject.project_id==context.project_id
                ).execution_options(populate_existing=True))
            if row is None or not row.is_active or _subject(row)!=choice:
                raise StaleAnnotationSelection("Subject unavailable or changed")
            subjects.append(_subject(row))
        if track is not None:
            if _track(track,subjects[0] if subjects else None)!=token.track:
                raise StaleAnnotationSelection("Track changed")
            if not track.start_time <= start_time <= end_time <= track.end_time:
                raise InvalidAnnotationError(f"Annotation interval {start_time:g}–{end_time:g}s outside selected track {track.start_time:g}–{track.end_time:g}s")
        return token
