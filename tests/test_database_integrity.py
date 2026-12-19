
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
)


def create_project_data(session, suffix):
    projects = ProjectRepository(session)
    videos = VideoRepository(session)
    subjects = SubjectRepository(session)
    tracks = TrackRepository(session)
    categories = BehaviourCategoryRepository(session)

    project = projects.create(
        name=f"UBAAS Integrity Test {suffix}"
    )

    video = videos.create(
        project_id=project.id,
        filename=f"integrity_{suffix}.mp4",
        file_path=f"data/videos/integrity_{suffix}.mp4",
        duration=120.0,
        width=1920,
        height=1080,
        fps=30.0,
    )

    subject = subjects.create(
        project_id=project.id,
        subject_code=f"S{suffix}",
    )

    track = tracks.create(
        video_id=video.id,
        track_code=f"T{suffix}",
        start_time=10.0,
        end_time=50.0,
        subject_id=subject.id,
    )

    category = categories.create(
        project_id=project.id,
        code=f"WALK{suffix}",
        name="Walking",
    )

    return project, video, subject, track, category


def test_annotation_must_be_inside_track_interval():
    session = SessionLocal()

    try:
        _, video, subject, track, category = (
            create_project_data(session, "101")
        )

        service = AnnotationService(session)

        with pytest.raises(InvalidAnnotationError):
            service.create_event(
                video_id=video.id,
                behaviour_category_id=category.id,
                subject_id=subject.id,
                track_id=track.id,
                start_time=5.0,
                end_time=20.0,
            )

    finally:
        session.rollback()
        session.close()


def test_annotation_rejects_track_from_another_video():
    session = SessionLocal()

    try:
        projects = ProjectRepository(session)
        videos = VideoRepository(session)
        subjects = SubjectRepository(session)
        tracks = TrackRepository(session)
        categories = BehaviourCategoryRepository(session)

        project = projects.create(
            name="UBAAS Track Consistency Test"
        )

        video1 = videos.create(
            project_id=project.id,
            filename="video1.mp4",
            file_path="data/videos/video1.mp4",
            duration=120.0,
            width=1920,
            height=1080,
            fps=30.0,
        )

        video2 = videos.create(
            project_id=project.id,
            filename="video2.mp4",
            file_path="data/videos/video2.mp4",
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
            video_id=video1.id,
            track_code="T001",
            start_time=0.0,
            end_time=100.0,
            subject_id=subject.id,
        )

        category = categories.create(
            project_id=project.id,
            code="WALK",
            name="Walking",
        )

        service = AnnotationService(session)

        with pytest.raises(InvalidAnnotationError):
            service.create_event(
                video_id=video2.id,
                behaviour_category_id=category.id,
                start_time=10.0,
                end_time=20.0,
                track_id=track.id,
            )

    finally:
        session.rollback()
        session.close()


def test_inactive_category_cannot_be_used():
    session = SessionLocal()

    try:
        _, video, _, _, category = (
            create_project_data(session, "102")
        )

        categories = BehaviourCategoryRepository(session)

        categories.update(
            category.id,
            is_active=False,
        )

        service = AnnotationService(session)

        with pytest.raises(InvalidAnnotationError):
            service.create_event(
                video_id=video.id,
                behaviour_category_id=category.id,
                start_time=15.0,
                end_time=20.0,
            )

    finally:
        session.rollback()
        session.close()


def test_pending_event_is_not_ground_truth():
    session = SessionLocal()

    try:
        project, video, _, _, category = (
            create_project_data(session, "103")
        )

        service = AnnotationService(session)

        event = service.create_event(
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=15.0,
            end_time=20.0,
        )

        approved_events = service.get_approved_events(
            project.id
        )

        assert event.validation_status == "pending"
        assert event.id not in [
            item.id for item in approved_events
        ]

    finally:
        session.rollback()
        session.close()


def test_rejected_event_is_not_ground_truth():
    session = SessionLocal()

    try:
        project, video, _, _, category = (
            create_project_data(session, "104")
        )

        service = AnnotationService(session)

        event = service.create_event(
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=15.0,
            end_time=20.0,
        )

        service.review_event(
            event.id,
            decision="rejected",
        )

        approved_events = service.get_approved_events(
            project.id
        )

        assert event.id not in [
            item.id for item in approved_events
        ]

    finally:
        session.rollback()
        session.close()
