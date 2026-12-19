
import pytest

from src.database.connection import SessionLocal
from src.database.repositories import (
    ProjectRepository,
    VideoRepository,
    SubjectRepository,
    TrackRepository,
    BehaviourCategoryRepository,
)

from src.services import (
    AnnotationService,
    InvalidAnnotationError,
    EntityNotFoundError,
)


def create_test_data(session):
    projects = ProjectRepository(session)
    videos = VideoRepository(session)
    subjects = SubjectRepository(session)
    tracks = TrackRepository(session)
    categories = BehaviourCategoryRepository(session)

    project = projects.create(
        name="UBAAS Service Test",
    )

    video = videos.create(
        project_id=project.id,
        filename="service_test.mp4",
        file_path="data/videos/service_test.mp4",
        duration=120.0,
        width=1920,
        height=1080,
        fps=30.0,
    )

    subject = subjects.create(
        project_id=project.id,
        subject_code="S001",
    )

    track = tracks.create(
        video_id=video.id,
        track_code="T001",
        start_time=0.0,
        end_time=120.0,
        subject_id=subject.id,
    )

    category = categories.create(
        project_id=project.id,
        code="WALK",
        name="Walking",
    )

    return project, video, subject, track, category


def test_create_and_review_annotation():
    session = SessionLocal()

    try:
        project, video, subject, track, category = (
            create_test_data(session)
        )

        service = AnnotationService(session)

        event = service.create_event(
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=10.0,
            end_time=20.0,
            subject_id=subject.id,
            track_id=track.id,
            confidence=0.95,
        )

        assert event.id is not None
        assert event.project_id == project.id
        assert event.validation_status == "pending"

        reviewed_event = service.review_event(
            event_id=event.id,
            decision="approved",
            notes="Verified by researcher",
        )

        assert reviewed_event.validation_status == "approved"

        approved_events = service.get_approved_events(project.id)

        assert len(approved_events) == 1
        assert approved_events[0].id == event.id

    finally:
        session.rollback()
        session.close()


def test_annotation_rejects_invalid_time():
    session = SessionLocal()

    try:
        _, video, _, _, category = create_test_data(session)

        service = AnnotationService(session)

        with pytest.raises(InvalidAnnotationError):
            service.create_event(
                video_id=video.id,
                behaviour_category_id=category.id,
                start_time=110.0,
                end_time=130.0,
            )

    finally:
        session.rollback()
        session.close()


def test_annotation_rejects_invalid_confidence():
    session = SessionLocal()

    try:
        _, video, _, _, category = create_test_data(session)

        service = AnnotationService(session)

        with pytest.raises(InvalidAnnotationError):
            service.create_event(
                video_id=video.id,
                behaviour_category_id=category.id,
                start_time=10.0,
                end_time=20.0,
                confidence=1.5,
            )

    finally:
        session.rollback()
        session.close()


def test_annotation_rejects_missing_video():
    session = SessionLocal()

    try:
        service = AnnotationService(session)

        with pytest.raises(EntityNotFoundError):
            service.create_event(
                video_id=999999,
                behaviour_category_id=999999,
                start_time=10.0,
                end_time=20.0,
            )

    finally:
        session.rollback()
        session.close()


def test_annotation_cannot_be_reviewed_twice():
    session = SessionLocal()

    try:
        _, video, _, _, category = create_test_data(session)

        service = AnnotationService(session)

        event = service.create_event(
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=10.0,
            end_time=20.0,
        )

        service.review_event(
            event_id=event.id,
            decision="approved",
        )

        with pytest.raises(InvalidAnnotationError):
            service.review_event(
                event_id=event.id,
                decision="rejected",
            )

    finally:
        session.rollback()
        session.close()
