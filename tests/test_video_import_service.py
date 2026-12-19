import pytest

from pathlib import Path

from src.database.session import session_scope
from src.database.repositories.project_repository import ProjectRepository
from src.video.import_service import VideoImportService
from src.video.exceptions import VideoError
from src.video import import_service


def test_import_video_success(tmp_path, monkeypatch):

    source = tmp_path / "sample.mp4"
    source.write_bytes(b"fake video content")

    video_dir = tmp_path / "videos"

    monkeypatch.setattr(
        import_service.settings,
        "VIDEO_DIR",
        video_dir,
    )

    def fake_metadata(path):
        class Metadata:
            filename = "sample.mp4"
            extension = ".mp4"
            duration = 120.0
            width = 1920
            height = 1080
            fps = 30.0
            codec = "mp4v"
            file_size = 100

        return Metadata()

    monkeypatch.setattr(
        import_service,
        "extract_video_metadata",
        fake_metadata,
    )

    with session_scope() as session:

        project = ProjectRepository(session).create(
            name="Video Import Test"
        )

        service = VideoImportService(session)

        video = service.import_video(
            project_id=project.id,
            source_path=source,
        )

        assert video.id is not None
        assert video.filename == "sample.mp4"
        assert video.duration == 120.0

        stored_file = Path(video.file_path)

        assert stored_file.exists()
        assert stored_file.read_bytes() == source.read_bytes()


def test_import_video_invalid_extension(tmp_path):

    source = tmp_path / "sample.txt"
    source.write_text("not a video")

    with session_scope() as session:

        project = ProjectRepository(session).create(
            name="Invalid Format Test"
        )

        service = VideoImportService(session)

        with pytest.raises(VideoError):
            service.import_video(
                project_id=project.id,
                source_path=source,
            )


def test_import_video_nonexistent_project(tmp_path):

    source = tmp_path / "sample.mp4"
    source.write_bytes(b"fake video")

    with session_scope() as session:

        service = VideoImportService(session)

        with pytest.raises(VideoError):
            service.import_video(
                project_id=999999,
                source_path=source,
            )