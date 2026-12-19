import cv2
import numpy as np
import pytest

from src.video.playback import VideoPlaybackEngine
from src.video.timestamp_navigation import (
    VideoTimestampNavigator,
    NavigationPosition,
)
from src.video.exceptions import InvalidVideoError


@pytest.fixture
def synthetic_video(tmp_path):
    video_path = tmp_path / "navigation_test.avi"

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
        frame = np.full(
            (height, width, 3),
            index * 5,
            dtype=np.uint8,
        )
        writer.write(frame)

    writer.release()

    return video_path


@pytest.fixture
def navigator(synthetic_video):
    playback = VideoPlaybackEngine()
    playback.open(synthetic_video)

    nav = VideoTimestampNavigator(playback)

    yield nav

    playback.close()


def test_timestamp_to_frame(navigator):
    assert navigator.timestamp_to_frame(0.0) == 0
    assert navigator.timestamp_to_frame(1.0) == 10
    assert navigator.timestamp_to_frame(2.5) == 25


def test_frame_to_timestamp(navigator):
    assert navigator.frame_to_timestamp(0) == pytest.approx(
        0.0
    )

    assert navigator.frame_to_timestamp(10) == pytest.approx(
        1.0
    )

    assert navigator.frame_to_timestamp(25) == pytest.approx(
        2.5
    )


def test_seek_timestamp(navigator):
    position = navigator.seek_timestamp(1.5)

    assert isinstance(position, NavigationPosition)
    assert position.frame_index == 15
    assert position.timestamp == pytest.approx(1.5)

    assert navigator.playback.current_frame_index == 15


def test_seek_frame(navigator):
    position = navigator.seek_frame(20)

    assert position.frame_index == 20
    assert position.timestamp == pytest.approx(2.0)


def test_next_frame(navigator):
    navigator.seek_frame(10)

    position = navigator.next_frame()

    assert position.frame_index == 11
    assert position.timestamp == pytest.approx(1.1)


def test_previous_frame(navigator):
    navigator.seek_frame(10)

    position = navigator.previous_frame()

    assert position.frame_index == 9
    assert position.timestamp == pytest.approx(0.9)


def test_step_multiple_frames(navigator):
    navigator.seek_frame(10)

    position = navigator.step_frames(5)

    assert position.frame_index == 15

    position = navigator.step_frames(-3)

    assert position.frame_index == 12


def test_step_time_forward(navigator):
    navigator.seek_timestamp(1.0)

    position = navigator.step_time(0.5)

    assert position.frame_index == 15
    assert position.timestamp == pytest.approx(1.5)


def test_step_time_backward(navigator):
    navigator.seek_timestamp(2.0)

    position = navigator.step_time(-0.5)

    assert position.frame_index == 15
    assert position.timestamp == pytest.approx(1.5)


def test_jump_to_start(navigator):
    navigator.seek_frame(20)

    position = navigator.jump_to_start()

    assert position.frame_index == 0
    assert position.timestamp == 0.0


def test_jump_to_end(navigator):
    position = navigator.jump_to_end()

    assert position.frame_index == 29
    assert position.timestamp == pytest.approx(2.9)


def test_timestamp_clamped_to_end(navigator):
    position = navigator.seek_timestamp(100)

    assert position.frame_index == 29


def test_negative_timestamp_rejected(navigator):
    with pytest.raises(ValueError):
        navigator.seek_timestamp(-1)


def test_non_finite_timestamp_rejected(navigator):
    with pytest.raises(ValueError):
        navigator.seek_timestamp(float("nan"))

    with pytest.raises(ValueError):
        navigator.seek_timestamp(float("inf"))


def test_invalid_frame_index_type(navigator):
    with pytest.raises(ValueError):
        navigator.seek_frame(1.5)

    with pytest.raises(ValueError):
        navigator.seek_frame(True)


def test_frame_index_clamped(navigator):
    position = navigator.seek_frame(100)

    assert position.frame_index == 29

    position = navigator.seek_frame(-10)

    assert position.frame_index == 0


def test_step_time_clamped_at_boundaries(navigator):
    navigator.seek_frame(0)

    position = navigator.step_time(-5)

    assert position.frame_index == 0

    position = navigator.step_time(100)

    assert position.frame_index == 29


def test_current_position_tracks_playback(navigator):
    navigator.playback.seek_frame(12)

    position = navigator.current_position

    assert position.frame_index == 12
    assert position.timestamp == pytest.approx(1.2)


def test_navigation_requires_open_video():
    playback = VideoPlaybackEngine()
    navigator = VideoTimestampNavigator(playback)

    with pytest.raises(InvalidVideoError):
        navigator.current_position

    with pytest.raises(InvalidVideoError):
        navigator.seek_timestamp(1.0)