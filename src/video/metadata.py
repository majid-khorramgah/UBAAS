
import math
import struct

from dataclasses import dataclass
from pathlib import Path

import cv2

from src.video.exceptions import (
    InvalidVideoError,
    VideoMetadataError,
)


@dataclass(frozen=True)
class VideoMetadata:
    """Technical metadata extracted from a video file."""

    filename: str
    file_path: str
    file_size: int

    duration: float
    width: int
    height: int
    fps: float
    frame_count: int

    codec: str | None
    extension: str


def _extract_codec(fourcc_value: float) -> str | None:
    """Convert OpenCV FOURCC value into a readable string."""

    if not math.isfinite(fourcc_value):
        return None

    fourcc_integer = int(fourcc_value)

    if fourcc_integer <= 0:
        return None

    try:
        codec = struct.pack(
            "<I",
            fourcc_integer,
        ).decode(
            "ascii",
            errors="ignore",
        ).strip("\x00 ")

        return codec or None

    except (OverflowError, struct.error):
        return None


def extract_video_metadata(
    file_path: str | Path,
) -> VideoMetadata:
    """
    Extract technical metadata from a video file.

    This function does not modify or copy the original file.
    """

    path = Path(file_path).expanduser()

    if not path.exists():
        raise InvalidVideoError(
            f"Video file does not exist: {path}"
        )

    if not path.is_file():
        raise InvalidVideoError(
            "The provided path is not a file."
        )

    file_size = path.stat().st_size

    if file_size <= 0:
        raise InvalidVideoError(
            "Video file is empty."
        )

    capture = cv2.VideoCapture(str(path))

    if not capture.isOpened():
        capture.release()

        raise InvalidVideoError(
            "OpenCV cannot open this video file."
        )

    try:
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

        fourcc_value = float(
            capture.get(cv2.CAP_PROP_FOURCC)
        )

        if not math.isfinite(fps) or fps <= 0:
            raise VideoMetadataError(
                "Invalid video frame rate."
            )

        if frame_count <= 0:
            raise VideoMetadataError(
                "Invalid video frame count."
            )

        if width <= 0 or height <= 0:
            raise VideoMetadataError(
                "Invalid video resolution."
            )

        duration = frame_count / fps

        if not math.isfinite(duration) or duration <= 0:
            raise VideoMetadataError(
                "Invalid video duration."
            )

        codec = _extract_codec(fourcc_value)

        return VideoMetadata(
            filename=path.name,
            file_path=str(path.resolve()),
            file_size=file_size,
            duration=duration,
            width=width,
            height=height,
            fps=fps,
            frame_count=frame_count,
            codec=codec,
            extension=path.suffix.lower(),
        )

    finally:
        capture.release()
