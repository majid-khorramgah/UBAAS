import math
from dataclasses import dataclass

from src.video.exceptions import InvalidVideoError
from src.video.playback import VideoPlaybackEngine


@dataclass(frozen=True)
class NavigationPosition:
    """Represents the current position in a video."""

    frame_index: int
    timestamp: float


class VideoTimestampNavigator:
    """
    Provides timestamp-based and frame-based navigation.

    Navigation is synchronized with an existing VideoPlaybackEngine.
    """

    def __init__(self, playback: VideoPlaybackEngine):
        if not isinstance(playback, VideoPlaybackEngine):
            raise TypeError(
                "playback must be a VideoPlaybackEngine instance."
            )

        self.playback = playback

    def _ensure_video_open(self) -> None:
        if not self.playback.is_opened:
            raise InvalidVideoError(
                "No video is currently open."
            )

    @staticmethod
    def _validate_number(value, name: str) -> float:
        if isinstance(value, bool) or not isinstance(
            value, (int, float)
        ):
            raise ValueError(f"{name} must be numeric.")

        value = float(value)

        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite.")

        return value

    @staticmethod
    def _validate_frame_index(frame_index: int) -> int:
        if isinstance(frame_index, bool) or not isinstance(
            frame_index, int
        ):
            raise ValueError(
                "Frame index must be an integer."
            )

        return frame_index

    @property
    def current_position(self) -> NavigationPosition:
        self._ensure_video_open()

        return NavigationPosition(
            frame_index=self.playback.current_frame_index,
            timestamp=self.frame_to_timestamp(
                self.playback.current_frame_index
            ),
        )

    def timestamp_to_frame(self, timestamp: float) -> int:
        """
        Convert timestamp in seconds to a zero-based frame index.

        Values outside the video duration are clamped to the
        first or last frame.
        """

        self._ensure_video_open()

        timestamp = self._validate_number(
            timestamp,
            "Timestamp",
        )

        if timestamp < 0:
            raise ValueError(
                "Timestamp cannot be negative."
            )

        frame_index = int(
            timestamp * self.playback.fps
        )

        return max(
            0,
            min(
                frame_index,
                self.playback.frame_count - 1,
            ),
        )

    def frame_to_timestamp(self, frame_index: int) -> float:
        """
        Convert a zero-based frame index to seconds.

        Frame indices outside the video range are clamped.
        """

        self._ensure_video_open()

        frame_index = self._validate_frame_index(
            frame_index
        )

        frame_index = max(
            0,
            min(
                frame_index,
                self.playback.frame_count - 1,
            ),
        )

        return frame_index / self.playback.fps

    def seek_timestamp(
        self,
        timestamp: float,
    ) -> NavigationPosition:
        """Move playback to a specific timestamp."""

        self._ensure_video_open()

        frame_index = self.timestamp_to_frame(timestamp)

        self.playback.seek_frame(frame_index)

        return self.current_position

    def seek_frame(
        self,
        frame_index: int,
    ) -> NavigationPosition:
        """Move playback to a specific frame index."""

        self._ensure_video_open()

        frame_index = self._validate_frame_index(
            frame_index
        )

        self.playback.seek_frame(frame_index)

        return self.current_position

    def step_frames(
        self,
        frame_offset: int,
    ) -> NavigationPosition:
        """
        Move forward or backward by a number of frames.

        Positive values move forward.
        Negative values move backward.
        """

        self._ensure_video_open()

        frame_offset = self._validate_frame_index(
            frame_offset
        )

        target = (
            self.playback.current_frame_index
            + frame_offset
        )

        target = max(
            0,
            min(
                target,
                self.playback.frame_count - 1,
            ),
        )

        self.playback.seek_frame(target)

        return self.current_position

    def step_time(
        self,
        seconds: float,
    ) -> NavigationPosition:
        """
        Move forward or backward by a time interval in seconds.
        """

        self._ensure_video_open()

        seconds = self._validate_number(
            seconds,
            "Time interval",
        )

        target_timestamp = (
            self.playback.current_time + seconds
        )

        target_timestamp = max(
            0.0,
            min(
                target_timestamp,
                self.playback.duration,
            ),
        )

        return self.seek_timestamp(target_timestamp)

    def next_frame(self) -> NavigationPosition:
        """Move exactly one frame forward."""

        return self.step_frames(1)

    def previous_frame(self) -> NavigationPosition:
        """Move exactly one frame backward."""

        return self.step_frames(-1)

    def jump_to_start(self) -> NavigationPosition:
        """Move to the first frame."""

        return self.seek_frame(0)

    def jump_to_end(self) -> NavigationPosition:
        """Move to the last frame."""

        self._ensure_video_open()

        return self.seek_frame(
            self.playback.frame_count - 1
        )