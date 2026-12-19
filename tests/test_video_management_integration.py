
import json

import cv2
import numpy as np
import pytest

from pathlib import Path
from sqlalchemy.orm import Session

from src.database.connection import engine
from src.database.repositories.project_repository import ProjectRepository

from src.video.exceptions import VideoError
from src.video.import_service import VideoImportService
from src.video.playback import VideoPlaybackEngine
from src.video.frame_extractor import FrameExtractor
from src.video.timestamp_navigation import VideoTimestampNavigator

from src.video import import_service


# ---------------------------------------------------------
# Database fixture
# ---------------------------------------------------------

@pytest.fixture
def db_session():
    """
    Provide an isolated database transaction for each test.

    All database changes are rolled back after the test.
    """

    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session

    finally:
        session.close()
        transaction.rollback()
        connection.close()


# ---------------------------------------------------------
# Synthetic video fixture
# ---------------------------------------------------------

@pytest.fixture
def synthetic_video(tmp_path):
    """
    Create a small real AVI video for integration testing.

    The video contains 20 frames at 10 FPS.
    Each frame has a different intensity.
    """

    video_path = tmp_path / "synthetic_video.avi"

    fps = 10.0
    width = 64
    height = 48
    frame_count = 20

    fourcc = cv2.VideoWriter_fourcc(*"MJPG")

    writer = cv2.VideoWriter(
        str(video_path),
        fourcc,
        fps,
        (width, height),
    )

    if not writer.isOpened():
        writer.release()
        pytest.skip("OpenCV MJPG video writer is unavailable.")

    try:
        for index in range(frame_count):

            intensity = min(255, index * 10)

            frame = np.full(
                (height, width, 3),
                intensity,
                dtype=np.uint8,
            )

            writer.write(frame)

    finally:
        writer.release()

    assert video_path.exists()
    assert video_path.stat().st_size > 0

    return video_path


# ---------------------------------------------------------
# Storage configuration
# ---------------------------------------------------------

@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    """
    Redirect video storage to a temporary directory.
    """

    storage_root = tmp_path / "ubaas_storage"

    monkeypatch.setattr(
        import_service.settings,
        "STORAGE_ROOT",
        storage_root,
    )

    return storage_root


# ---------------------------------------------------------
# Full video management integration
# ---------------------------------------------------------

def test_video_management_full_integration(
    db_session,
    synthetic_video,
    isolated_storage,
    tmp_path,
):
    """
    Test the complete workflow:

    1. Create project.
    2. Import video.
    3. Verify database record and stored file.
    4. Open imported video.
    5. Navigate to a timestamp.
    6. Extract the corresponding frame.
    7. Verify image and JSON metadata.
    """

    original_content = synthetic_video.read_bytes()

    # 1. Create project

    project = ProjectRepository(db_session).create(
        name="Video Integration Test",
        description="Temporary integration test project",
    )

    # 2. Import video

    service = VideoImportService(db_session)

    video = service.import_video(
        project_id=project.id,
        source_path=synthetic_video,
    )

    # 3. Verify database record

    assert video.id is not None
    assert video.project_id == project.id
    assert video.filename == synthetic_video.name

    assert video.duration == pytest.approx(2.0, abs=0.15)
    assert video.width == 64
    assert video.height == 48
    assert video.fps == pytest.approx(10.0, abs=0.1)

    stored_path = Path(video.file_path)

    assert stored_path.exists()
    assert stored_path.is_file()

    assert stored_path.read_bytes() == original_content

    # Original file must remain untouched.

    assert synthetic_video.read_bytes() == original_content

    # Stored video must be inside project-specific storage.

    expected_directory = (
        isolated_storage
        / "videos"
        / str(project.id)
    ).resolve()

    assert stored_path.parent == expected_directory

    # 4. Open imported video

    playback = VideoPlaybackEngine()

    try:
        playback.open(stored_path)

        assert playback.is_opened
        assert playback.frame_count == 20
        assert playback.fps == pytest.approx(10.0, abs=0.1)

        assert playback.width == 64
        assert playback.height == 48

        # 5. Timestamp navigation

        navigator = VideoTimestampNavigator(playback)

        position = navigator.seek_timestamp(0.5)

        assert position.frame_index == 5
        assert position.timestamp == pytest.approx(0.5)

        assert playback.current_frame_index == 5

        # Verify actual frame can be read.

        current_frame = playback.get_current_frame()

        assert current_frame is not None
        assert current_frame.shape == (48, 64, 3)

        # 6. Extract the corresponding frame

        frame_storage = tmp_path / "extracted_frames"

        extractor = FrameExtractor(
            storage_root=frame_storage,
        )

        extracted = extractor.extract_frame_at_time(
            video_path=stored_path,
            timestamp=0.5,
        )

        assert extracted.frame_index == 5
        assert extracted.timestamp == pytest.approx(0.5)

        assert extracted.image_path.exists()
        assert extracted.metadata_path.exists()

        assert extracted.width == 64
        assert extracted.height == 48

        # 7. Verify saved image

        saved_image = cv2.imread(
            str(extracted.image_path)
        )

        assert saved_image is not None
        assert saved_image.shape == (48, 64, 3)

        # 8. Verify JSON metadata

        metadata = json.loads(
            extracted.metadata_path.read_text(
                encoding="utf-8"
            )
        )

        assert metadata["source_video"] == str(stored_path.resolve())
        assert metadata["frame_index"] == 5

        assert metadata["timestamp_seconds"] == pytest.approx(0.5)
        assert metadata["source_fps"] == pytest.approx(10.0, abs=0.1)

        assert metadata["width"] == 64
        assert metadata["height"] == 48

        assert metadata["image_filename"] == extracted.image_path.name

    finally:
        playback.close()


# ---------------------------------------------------------
# Duplicate video import
# ---------------------------------------------------------

def test_duplicate_video_import_creates_unique_files(
    db_session,
    synthetic_video,
    isolated_storage,
):
    """
    Importing the same source twice must create two unique
    destination filenames.
    """

    project = ProjectRepository(db_session).create(
        name="Duplicate Import Test",
    )

    service = VideoImportService(db_session)

    first_video = service.import_video(
        project.id,
        synthetic_video,
    )

    second_video = service.import_video(
        project.id,
        synthetic_video,
    )

    first_path = Path(first_video.file_path)
    second_path = Path(second_video.file_path)

    assert first_video.id != second_video.id

    assert first_path.exists()
    assert second_path.exists()

    assert first_path != second_path

    assert first_path.read_bytes() == synthetic_video.read_bytes()
    assert second_path.read_bytes() == synthetic_video.read_bytes()


# ---------------------------------------------------------
# Invalid video file
# ---------------------------------------------------------

def test_import_corrupted_video_fails_without_storing_file(
    db_session,
    tmp_path,
    isolated_storage,
):
    """
    A file with a supported extension but invalid video content
    must not be imported.
    """

    corrupted_video = tmp_path / "corrupted_video.mp4"

    corrupted_video.write_bytes(
        b"This is not a valid video file."
    )

    project = ProjectRepository(db_session).create(
        name="Corrupted Video Test",
    )

    service = VideoImportService(db_session)

    with pytest.raises(VideoError):
        service.import_video(
            project.id,
            corrupted_video,
        )

    project_video_directory = (
        isolated_storage
        / "videos"
        / str(project.id)
    )

    # No imported video should have been stored.

    assert (
        not project_video_directory.exists()
        or not list(project_video_directory.iterdir())
    )


# ---------------------------------------------------------
# Database registration failure
# ---------------------------------------------------------

def test_import_removes_copied_file_when_database_registration_fails(
    db_session,
    synthetic_video,
    isolated_storage,
    monkeypatch,
):
    """
    If database registration fails after file copying,
    the copied video must be removed.
    """

    project = ProjectRepository(db_session).create(
        name="Import Failure Test",
    )

    def fail_video_creation(*args, **kwargs):
        raise RuntimeError(
            "Simulated database registration failure."
        )

    monkeypatch.setattr(
        import_service.VideoRepository,
        "create",
        fail_video_creation,
    )

    service = VideoImportService(db_session)

    with pytest.raises(RuntimeError):
        service.import_video(
            project.id,
            synthetic_video,
        )

    project_video_directory = (
        isolated_storage
        / "videos"
        / str(project.id)
    )

    assert project_video_directory.exists()

    assert list(
        project_video_directory.iterdir()
    ) == []
