
from src.database.connection import SessionLocal
from src.database.repositories import (
    ProjectRepository,
    VideoRepository,
    SubjectRepository,
    TrackRepository,
)


def test_video_subject_and_track_repositories():
    session = SessionLocal()

    try:
        projects = ProjectRepository(session)
        videos = VideoRepository(session)
        subjects = SubjectRepository(session)
        tracks = TrackRepository(session)

        # Create a project
        project = projects.create(
            name="UBAAS Media Repository Test",
            description="Integration test",
        )

        # Create a video
        video = videos.create(
            project_id=project.id,
            filename="test_video.mp4",
            file_path="data/videos/test_video.mp4",
            duration=120.0,
            width=1920,
            height=1080,
            fps=30.0,
            codec="H264",
            file_size=1024000,
        )

        # Create a research subject
        subject = subjects.create(
            project_id=project.id,
            subject_code="S001",
            notes="Test subject",
        )

        # Create an initially unassigned track
        track = tracks.create(
            video_id=video.id,
            track_code="T001",
            start_time=0.0,
            end_time=30.0,
            tracker_name="manual",
            is_manual=True,
        )

        assert video.id is not None
        assert subject.id is not None
        assert track.id is not None
        assert track.subject_id is None

        # Assign track to subject
        assigned_track = tracks.assign_subject(
            track_id=track.id,
            subject_id=subject.id,
        )

        assert assigned_track is not None
        assert assigned_track.subject_id == subject.id

        # Verify repository queries
        assert videos.get_by_id(video.id) is not None
        assert len(videos.get_by_project(project.id)) == 1

        assert subjects.get_by_code(
            project.id, "S001"
        ) is not None

        assert len(subjects.get_by_project(project.id)) == 1
        assert len(tracks.get_by_video(video.id)) == 1
        assert len(tracks.get_by_subject(subject.id)) == 1

    finally:
        session.rollback()
        session.close()
