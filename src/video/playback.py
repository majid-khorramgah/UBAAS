
import math
from pathlib import Path

import cv2
import numpy as np

from src.video.exceptions import (
    InvalidVideoError,
    VideoMetadataError,
)


class VideoPlaybackEngine:
    """
    Backend-independent video playback engine.

    This class handles video reading and frame navigation.
    GUI scheduling will be handled separately by PySide6.
    """

    def __init__(self):
        self._capture = None
        self._file_path = None

        self._fps = 0.0
        self._frame_count = 0
        self._width = 0
        self._height = 0

        self._is_playing = False
        self._current_frame_index = 0

    @property
    def is_opened(self) -> bool:
        return (
            self._capture is not None
            and self._capture.isOpened()
        )

    @property
    def is_playing(self) -> bool:
        return self._is_playing

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def frame_count(self) -> int:
        return self._frame_count

    @property
    def duration(self) -> float:
        if self._fps <= 0:
            return 0.0

        return self._frame_count / self._fps

    @property
    def width(self) -> int:
        return self._width

    @property
    def height(self) -> int:
        return self._height

    @property
    def current_frame_index(self) -> int:
        if not self.is_opened:
            return 0

        return self._current_frame_index

    @property
    def current_time(self) -> float:
        if self._fps <= 0:
            return 0.0

        return self.current_frame_index / self._fps

    def open(self, file_path: str | Path) -> None:
        """
        Open a video file and read its metadata.
        """

        self.close()

        path = Path(file_path).expanduser()

        if not path.exists() or not path.is_file():
            raise InvalidVideoError(
                f"Video file does not exist: {path}"
            )

        capture = cv2.VideoCapture(str(path))

        if not capture.isOpened():
            capture.release()

            raise InvalidVideoError(
                "Cannot open video file."
            )

        fps = float(
            capture.get(cv2.CAP_PROP_FPS)
        )

        frame_count = int(
            capture.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        width = int(
            capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        )

        height = int(
            capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        )

        if (
            not math.isfinite(fps)
            or fps <= 0
            or frame_count <= 0
            or width <= 0
            or height <= 0
        ):
            capture.release()

            raise VideoMetadataError(
                "Invalid video properties."
            )

        self._capture = capture
        self._file_path = path.resolve()

        self._fps = fps
        self._frame_count = frame_count
        self._width = width
        self._height = height

        self._is_playing = False
        self._current_frame_index = 0

        self.seek_frame(0)

    def close(self) -> None:
        """
        Close the current video and reset all properties.
        """

        self._is_playing = False

        if self._capture is not None:
            self._capture.release()

        self._capture = None
        self._file_path = None

        self._fps = 0.0
        self._frame_count = 0
        self._width = 0
        self._height = 0

        self._current_frame_index = 0

    def play(self) -> None:
        """
        Start playback.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        if self.current_frame_index >= self._frame_count - 1:
            self.seek_frame(0)

        self._is_playing = True

    def pause(self) -> None:
        """
        Pause playback.
        """

        self._is_playing = False

    def stop(self) -> None:
        """
        Stop playback and return to the first frame.
        """

        if not self.is_opened:
            return

        self._is_playing = False
        self.seek_frame(0)

    def read_frame(self) -> np.ndarray | None:
        """
        Read the next frame from the video.

        Returns:
            Frame as numpy array, or None if video has ended.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        frame_index = int(
            self._capture.get(
                cv2.CAP_PROP_POS_FRAMES
            )
        )

        success, frame = self._capture.read()

        if not success:
            self._is_playing = False
            return None

        self._current_frame_index = frame_index

        return frame

    def seek_frame(self, frame_index: int) -> None:
        """
        Seek to a specific frame index.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        if isinstance(frame_index, bool) or not isinstance(
            frame_index, int
        ):
            raise ValueError(
                "Frame index must be an integer."
            )

        frame_index = max(
            0,
            min(frame_index, self._frame_count - 1),
        )

        success = self._capture.set(
            cv2.CAP_PROP_POS_FRAMES,
            frame_index,
        )

        if not success:
            raise InvalidVideoError(
                f"Cannot seek to frame {frame_index}."
            )

        self._current_frame_index = frame_index
        self._is_playing = False

    def seek_time(self, seconds: float) -> None:
        """
        Seek to a specific time in seconds.
        """

        if isinstance(seconds, bool) or not isinstance(
            seconds, (int, float)
        ):
            raise ValueError(
                "Time must be numeric."
            )

        if not math.isfinite(seconds):
            raise ValueError(
                "Time must be finite."
            )

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        seconds = max(
            0.0,
            min(float(seconds), self.duration),
        )

        frame_index = int(
            seconds * self._fps
        )

        frame_index = min(
            frame_index,
            self._frame_count - 1,
        )

        self.seek_frame(frame_index)

    def next_frame(self) -> np.ndarray | None:
        """
        Move to the next frame and return it.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        self._is_playing = False

        if self.current_frame_index >= self._frame_count - 1:
            return None

        target = self.current_frame_index + 1

        self.seek_frame(target)

        return self.read_frame()

    def previous_frame(self) -> np.ndarray | None:
        """
        Move to the previous frame and return it.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        self._is_playing = False

        target = max(
            0,
            self.current_frame_index - 1,
        )

        self.seek_frame(target)

        return self.read_frame()

    def get_current_frame(self) -> np.ndarray | None:
        """
        Return the current frame without changing its index.
        """

        if not self.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

        current = self.current_frame_index

        self.seek_frame(current)

        return self.read_frame()
