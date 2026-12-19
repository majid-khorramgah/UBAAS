import json

import cv2
import numpy as np
import pytest

from src.video.frame_extractor import (
    FrameExtractor,
    FrameExtractionError,
)


@pytest.fixture
def synthetic_video(tmp_path):
    video_path = tmp_path / "synthetic.avi"

    fps = 10
    width = 64
    height = 48
    frame_count = 30

    fourcc = cv2.VideoWriter_fourcc(*"MJPG")

    writer = cv2.VideoWriter(
        str(video_path),
        fourcc,
        fps,
        (width, height),
    )

    if not writer.isOpened():
        pytest.skip("MJPG video writer is unavailable.")

    for index in range(frame_count):
        frame = np.zeros(
            (height, width, 3),
            dtype=np.uint8,
        )

        frame[:, :, 0] = index * 5
        frame[:, :, 1] = 100
        frame[:, :, 2] = 200

        writer.write(frame)

    writer.release()

    return video_path


@pytest.fixture
def extractor(tmp_path):
    return FrameExtractor(
        storage_root=tmp_path / "frames"
    )


def test_extract_frame_by_number(
    extractor,
    synthetic_video,
):
    result = extractor.extract_frame_by_number(
        synthetic_video,
        10,
    )

    assert result.frame_index == 10
    assert result.timestamp == pytest.approx(1.0)
    assert result.image_path.is_file()
    assert result.metadata_path.is_file()

    image = cv2.imread(str(result.image_path))

    assert image is not None
    assert image.shape[:2] == (48, 64)


def test_extract_frame_at_time(
    extractor,
    synthetic_video,
):
    result = extractor.extract_frame_at_time(
        synthetic_video,
        2.0,
    )

    assert result.frame_index == 20
    assert result.timestamp == pytest.approx(2.0)


def test_extract_time_range(
    extractor,
    synthetic_video,
):
    results = extractor.extract_time_range(
        synthetic_video,
        start_time=1.0,
        end_time=1.5,
    )

    indices = [
        result.frame_index
        for result in results
    ]

    assert indices == [10, 11, 12, 13, 14, 15]

    assert all(
        result.image_path.is_file()
        for result in results
    )


def test_extract_by_fps(
    extractor,
    synthetic_video,
):
    results = extractor.extract_by_fps(
        synthetic_video,
        target_fps=2,
    )

    indices = [
        result.frame_index
        for result in results
    ]

    assert indices == [0, 5, 10, 15, 20, 25]


def test_extract_by_fps_above_source_fps(
    extractor,
    synthetic_video,
):
    results = extractor.extract_by_fps(
        synthetic_video,
        target_fps=20,
    )

    indices = [
        result.frame_index
        for result in results
    ]

    assert len(indices) == len(set(indices))
    assert indices == list(range(30))


def test_metadata_preserves_original_timestamp(
    extractor,
    synthetic_video,
):
    result = extractor.extract_frame_by_number(
        synthetic_video,
        15,
    )

    metadata = json.loads(
        result.metadata_path.read_text(
            encoding="utf-8"
        )
    )

    assert metadata["frame_index"] == 15
    assert metadata["timestamp_seconds"] == pytest.approx(
        1.5
    )
    assert metadata["source_fps"] == pytest.approx(10)


def test_duplicate_extraction_reuses_existing_files(
    extractor,
    synthetic_video,
):
    first = extractor.extract_frame_by_number(
        synthetic_video,
        5,
    )

    original_image_bytes = (
        first.image_path.read_bytes()
    )

    second = extractor.extract_frame_by_number(
        synthetic_video,
        5,
    )

    assert first.image_path == second.image_path
    assert first.metadata_path == second.metadata_path

    assert (
        second.image_path.read_bytes()
        == original_image_bytes
    )


@pytest.mark.parametrize(
    "frame_number",
    [-1, 30, 100],
)
def test_invalid_frame_number(
    extractor,
    synthetic_video,
    frame_number,
):
    with pytest.raises(ValueError):
        extractor.extract_frame_by_number(
            synthetic_video,
            frame_number,
        )


@pytest.mark.parametrize(
    "timestamp",
    [-1, float("nan"), float("inf"), 3.0],
)
def test_invalid_timestamp(
    extractor,
    synthetic_video,
    timestamp,
):
    with pytest.raises(ValueError):
        extractor.extract_frame_at_time(
            synthetic_video,
            timestamp,
        )


def test_invalid_time_range(
    extractor,
    synthetic_video,
):
    with pytest.raises(ValueError):
        extractor.extract_time_range(
            synthetic_video,
            start_time=2.0,
            end_time=1.0,
        )


def test_invalid_target_fps(
    extractor,
    synthetic_video,
):
    with pytest.raises(ValueError):
        extractor.extract_by_fps(
            synthetic_video,
            target_fps=0,
        )


def test_missing_video_raises_error(
    extractor,
    tmp_path,
):
    missing_path = tmp_path / "missing.avi"

    with pytest.raises(FrameExtractionError):
        extractor.extract_frame_by_number(
            missing_path,
            0,
        )