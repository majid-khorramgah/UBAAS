import cv2
import numpy as np
import pytest

from src.video.playback import VideoPlaybackEngine
from src.video.exceptions import InvalidVideoError


@pytest.fixture
def sample_video(tmp_path):

    video_path = tmp_path / "sample.avi"

    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        10.0,
        (320, 240),
    )

    if not writer.isOpened():
        pytest.skip("OpenCV video writer is unavailable.")

    for index in range(30):

        frame = np.full(
            (240, 320, 3),
            index * 5,
            dtype=np.uint8,
        )

        writer.write(frame)

    writer.release()

    return video_path


def test_open_video(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    assert engine.is_opened
    assert engine.fps > 0
    assert engine.frame_count == 30
    assert engine.width == 320
    assert engine.height == 240

    engine.close()


def test_play_pause(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    engine.play()

    assert engine.is_playing

    engine.pause()

    assert not engine.is_playing

    engine.close()


def test_stop_video(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    engine.seek_frame(10)
    engine.stop()

    assert engine.current_frame_index == 0

    engine.close()


def test_seek_frame(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    engine.seek_frame(10)

    assert engine.current_frame_index == 10

    engine.close()


def test_seek_time(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    engine.seek_time(1.0)

    assert engine.current_frame_index == 10

    engine.close()


def test_next_and_previous_frame(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    engine.seek_frame(5)

    next_frame = engine.next_frame()

    assert next_frame is not None
    assert engine.current_frame_index == 6

    previous_frame = engine.previous_frame()

    assert previous_frame is not None
    assert engine.current_frame_index == 5

    engine.close()


def test_read_frame(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)

    frame = engine.read_frame()

    assert frame is not None
    assert frame.shape == (240, 320, 3)

    engine.close()


def test_missing_video():

    engine = VideoPlaybackEngine()

    with pytest.raises(InvalidVideoError):
        engine.open("missing_video.mp4")


def test_close_video(sample_video):

    engine = VideoPlaybackEngine()

    engine.open(sample_video)
    engine.close()

    assert not engine.is_opened
    assert engine.frame_count == 0