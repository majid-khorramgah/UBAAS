
from src.database.connection import SessionLocal

from src.database.repositories import (
    ProjectRepository,
    VideoRepository,
    SubjectRepository,
    TrackRepository,
    BehaviourCategoryRepository,
    BehaviouralEventRepository,
)


def test_behaviour_category_and_event_repositories():

    session = SessionLocal()

    try:
        projects = ProjectRepository(session)
        videos = VideoRepository(session)
        subjects = SubjectRepository(session)
        tracks = TrackRepository(session)
        categories = BehaviourCategoryRepository(session)
        events = BehaviouralEventRepository(session)

        # 1. Create project
        project = projects.create(
            name="UBAAS Annotation Test",
        )

        # 2. Create video
        video = videos.create(
            project_id=project.id,
            filename="annotation_test.mp4",
            file_path="data/videos/annotation_test.mp4",
            duration=120.0,
            width=1920,
            height=1080,
            fps=30.0,
        )

        # 3. Create subject
        subject = subjects.create(
            project_id=project.id,
            subject_code="S001",
        )

        # 4. Create track
        track = tracks.create(
            video_id=video.id,
            track_code="T001",
            start_time=0.0,
            end_time=120.0,
            subject_id=subject.id,
            is_manual=True,
        )

        # 5. Create behaviour category
        category = categories.create(
            project_id=project.id,
            code="WALK",
            name="Walking",
            definition="Pedestrian walking",
            color="#2ECC71",
        )

        # 6. Create behavioural event
        event = events.create(
            project_id=project.id,
            video_id=video.id,
            behaviour_category_id=category.id,
            start_time=10.0,
            end_time=20.0,
            subject_id=subject.id,
            track_id=track.id,
            confidence=0.95,
            validation_status="pending",
        )

        assert category.id is not None
        assert event.id is not None

        # Test category queries
        assert categories.get_by_id(category.id) is not None

        assert categories.get_by_code(
            project.id, "WALK"
        ) is not None

        assert len(
            categories.get_by_project(
                project.id,
                active_only=True,
            )
        ) == 1

        # Test event queries
        retrieved_event = events.get_by_id(event.id)

        assert retrieved_event is not None
        assert retrieved_event.start_time == 10.0
        assert retrieved_event.validation_status == "pending"

        assert len(events.get_by_video(video.id)) == 1
        assert len(events.get_by_subject(subject.id)) == 1

        assert len(
            events.get_by_status(
                project.id,
                "pending",
            )
        ) == 1

        # Test updates
        updated_category = categories.update(
            category.id,
            name="Walking Behaviour",
        )

        assert updated_category is not None
        assert updated_category.name == "Walking Behaviour"

        updated_event = events.update(
            event.id,
            validation_status="approved",
            notes="Reviewed by researcher",
        )

        assert updated_event is not None
        assert updated_event.validation_status == "approved"
        assert updated_event.notes == "Reviewed by researcher"

        # Test deletion of an event
        assert events.delete(event.id) is True
        assert events.get_by_id(event.id) is None

    finally:
        session.rollback()
        session.close()
