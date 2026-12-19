
import pytest

from pathlib import Path

from src.video import (
    extract_video_metadata,
    InvalidVideoError,
    VideoMetadataError,
)

from src.video import metadata as metadata_module


class FakeVideoCapture:
    """Mock OpenCV VideoCapture for unit testing."""

    def __init__(self, path, properties=None, opened=True):
        self.path = path
        self.properties = properties or {}
        self.opened = opened
        self.released = False

    def isOpened(self):
        return self.opened

    def get(self, property_id):
        return self.properties.get(property_id, 0)

    def release(self):
        self.released = True


def valid_properties():
    return {
        metadata_module.cv2.CAP_PROP_FPS: 30.0,
        metadata_module.cv2.CAP_PROP_FRAME_COUNT: 3600,
        metadata_module.cv2.CAP_PROP_FRAME_WIDTH: 1920,
        metadata_module.cv2.CAP_PROP_FRAME_HEIGHT: 1080,
        metadata_module.cv2.CAP_PROP_FOURCC: float(
            metadata_module.cv2.VideoWriter_fourcc(*"mp4v")
        ),
    }


def test_extract_video_metadata_success(tmp_path, monkeypatch):
    video_file = tmp_path / "test_video.mp4"
    video_file.write_bytes(b"fake video content")

    fake_capture = FakeVideoCapture(
        str(video_file),
        valid_properties(),
    )

    monkeypatch.setattr(
        metadata_module.cv2,
        "VideoCapture",
        lambda path: fake_capture,
    )

    result = extract_video_metadata(video_file)

    assert result.filename == "test_video.mp4"
    assert result.duration == 120.0
    assert result.width == 1920
    assert result.height == 1080
    assert result.fps == 30.0
    assert result.frame_count == 3600
    assert result.file_size > 0
    assert result.extension == ".mp4"
    assert fake_capture.released is True


def test_missing_video_file():
    with pytest.raises(InvalidVideoError):
        extract_video_metadata(
            Path("non_existing_video.mp4")
        )


def test_empty_video_file(tmp_path):
    video_file = tmp_path / "empty.mp4"
    video_file.write_bytes(b"")

    with pytest.raises(InvalidVideoError):
        extract_video_metadata(video_file)


def test_unreadable_video_file(tmp_path, monkeypatch):
    video_file = tmp_path / "broken.mp4"
    video_file.write_bytes(b"invalid video")

    fake_capture = FakeVideoCapture(
        str(video_file),
        opened=False,
    )

    monkeypatch.setattr(
        metadata_module.cv2,
        "VideoCapture",
        lambda path: fake_capture,
    )

    with pytest.raises(InvalidVideoError):
        extract_video_metadata(video_file)

    assert fake_capture.released is True


def test_invalid_fps(tmp_path, monkeypatch):
    video_file = tmp_path / "invalid_fps.mp4"
    video_file.write_bytes(b"fake video")

    properties = valid_properties()
    properties[metadata_module.cv2.CAP_PROP_FPS] = 0

    fake_capture = FakeVideoCapture(
        str(video_file),
        properties,
    )

    monkeypatch.setattr(
        metadata_module.cv2,
        "VideoCapture",
        lambda path: fake_capture,
    )

    with pytest.raises(VideoMetadataError):
        extract_video_metadata(video_file)

    assert fake_capture.released is True
