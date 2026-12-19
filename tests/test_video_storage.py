import pytest

from pathlib import Path

from src.video.storage import VideoStorageManager
from src.video.exceptions import VideoError


def test_create_project_directory(tmp_path):

    storage = VideoStorageManager(tmp_path)

    project_dir = storage.get_project_directory(1)

    assert project_dir.exists()
    assert project_dir.is_dir()
    assert project_dir.name == "1"


def test_video_exists(tmp_path):

    storage = VideoStorageManager(tmp_path)

    project_dir = storage.get_project_directory(1)

    video_file = project_dir / "test.mp4"
    video_file.write_bytes(b"video data")

    assert storage.video_exists(video_file)


def test_get_video_size(tmp_path):

    storage = VideoStorageManager(tmp_path)

    project_dir = storage.get_project_directory(1)

    video_file = project_dir / "test.mp4"
    video_file.write_bytes(b"1234567890")

    assert storage.get_video_size(video_file) == 10


def test_delete_video_file(tmp_path):

    storage = VideoStorageManager(tmp_path)

    project_dir = storage.get_project_directory(1)

    video_file = project_dir / "test.mp4"
    video_file.write_bytes(b"video data")

    result = storage.delete_video_file(video_file)

    assert result is True
    assert not video_file.exists()


def test_reject_external_file(tmp_path):

    storage = VideoStorageManager(tmp_path)

    external_file = tmp_path / "outside.mp4"
    external_file.write_bytes(b"external data")

    with pytest.raises(VideoError):
        storage.delete_video_file(external_file)


def test_reject_invalid_project_id(tmp_path):

    storage = VideoStorageManager(tmp_path)

    with pytest.raises(VideoError):
        storage.get_project_directory(-1)


def test_missing_video_returns_false(tmp_path):

    storage = VideoStorageManager(tmp_path)

    project_dir = storage.get_project_directory(1)

    missing_file = project_dir / "missing.mp4"

    assert storage.video_exists(missing_file) is False