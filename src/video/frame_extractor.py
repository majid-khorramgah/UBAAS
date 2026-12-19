import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

import cv2

from src.config import settings
from src.video.exceptions import VideoError


@dataclass(frozen=True)
class ExtractedFrame:
    frame_index: int
    timestamp: float
    image_path: Path
    metadata_path: Path
    width: int
    height: int


class FrameExtractionError(VideoError):
    """Raised when a video frame cannot be extracted or saved."""


class FrameExtractor:
    """
    Extracts frames from videos and saves them to UBAAS frame storage.

    Pixel data is processed one frame at a time. Only paths and metadata
    are retained in the returned results.
    """

    def __init__(self, storage_root: Path | None = None):
        self.frame_root = (
            Path(storage_root).expanduser().resolve()
            if storage_root is not None
            else Path(settings.FRAME_DIR).expanduser().resolve()
        )
        self.frame_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_video_path(video_path: str | Path) -> Path:
        path = Path(video_path).expanduser().resolve()

        if not path.exists() or not path.is_file():
            raise FrameExtractionError(
                f"Video file does not exist: {path}"
            )

        return path

    @staticmethod
    def _validate_frame_index(frame_index: int) -> int:
        if isinstance(frame_index, bool) or not isinstance(
            frame_index, int
        ):
            raise ValueError("Frame index must be an integer.")

        if frame_index < 0:
            raise ValueError("Frame index cannot be negative.")

        return frame_index

    @staticmethod
    def _validate_timestamp(timestamp: float) -> float:
        if isinstance(timestamp, bool) or not isinstance(
            timestamp, (int, float)
        ):
            raise ValueError("Timestamp must be numeric.")

        timestamp = float(timestamp)

        if not math.isfinite(timestamp) or timestamp < 0:
            raise ValueError(
                "Timestamp must be finite and non-negative."
            )

        return timestamp

    @staticmethod
    def _validate_fps(fps: float) -> float:
        if isinstance(fps, bool) or not isinstance(
            fps, (int, float)
        ):
            raise ValueError("FPS must be numeric.")

        fps = float(fps)

        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("FPS must be finite and positive.")

        return fps

    def _get_output_directory(
        self,
        video_path: Path,
        output_dir: str | Path | None,
    ) -> Path:
        if output_dir is not None:
            directory = Path(output_dir).expanduser().resolve()
        else:
            source_id = hashlib.sha256(
                str(video_path).encode("utf-8")
            ).hexdigest()[:12]

            directory = self.frame_root / (
                f"{video_path.stem}_{source_id}"
            )

        directory.mkdir(parents=True, exist_ok=True)
        return directory

    @staticmethod
    def _get_video_info(capture: cv2.VideoCapture) -> tuple:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(
            capture.get(cv2.CAP_PROP_FRAME_COUNT)
        )
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

        if (
            not math.isfinite(fps)
            or fps <= 0
            or frame_count <= 0
            or width <= 0
            or height <= 0
        ):
            raise FrameExtractionError(
                "Invalid video metadata."
            )

        return fps, frame_count, width, height

    @staticmethod
    def _safe_stem(filename: str) -> str:
        return re.sub(r"[^A-Za-z0-9_.-]+", "_", filename)

    def _save_frame(
        self,
        frame,
        video_path: Path,
        output_dir: Path,
        frame_index: int,
        fps: float,
    ) -> ExtractedFrame:
        timestamp = frame_index / fps
        stem = self._safe_stem(video_path.stem)

        filename = f"{stem}_frame_{frame_index:09d}.jpg"
        image_path = output_dir / filename
        metadata_path = output_dir / (
            f"{stem}_frame_{frame_index:09d}.json"
        )

        height, width = frame.shape[:2]

        # Avoid extracting and encoding an existing frame again.
        if image_path.is_file() and metadata_path.is_file():
            return ExtractedFrame(
                frame_index=frame_index,
                timestamp=timestamp,
                image_path=image_path,
                metadata_path=metadata_path,
                width=width,
                height=height,
            )

        success = cv2.imwrite(str(image_path), frame)

        if not success:
            raise FrameExtractionError(
                f"Could not save frame: {image_path}"
            )

        metadata = {
            "source_video": str(video_path),
            "frame_index": frame_index,
            "timestamp_seconds": timestamp,
            "source_fps": fps,
            "width": width,
            "height": height,
            "image_filename": filename,
        }

        temporary_metadata_path = metadata_path.with_suffix(
            ".json.tmp"
        )

        try:
            temporary_metadata_path.write_text(
                json.dumps(
                    metadata,
                    indent=4,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            temporary_metadata_path.replace(metadata_path)
        except OSError as exc:
            temporary_metadata_path.unlink(missing_ok=True)
            raise FrameExtractionError(
                f"Could not save frame metadata: {exc}"
            ) from exc

        return ExtractedFrame(
            frame_index=frame_index,
            timestamp=timestamp,
            image_path=image_path,
            metadata_path=metadata_path,
            width=width,
            height=height,
        )

    def _extract_indices(
        self,
        video_path: Path,
        frame_indices: list[int],
        output_dir: str | Path | None = None,
    ) -> list[ExtractedFrame]:
        if not frame_indices:
            return []

        output_directory = self._get_output_directory(
            video_path,
            output_dir,
        )

        capture = cv2.VideoCapture(str(video_path))

        if not capture.isOpened():
            capture.release()
            raise FrameExtractionError(
                "Cannot open video file."
            )

        results = []

        try:
            fps, frame_count, _, _ = self._get_video_info(
                capture
            )

            for frame_index in frame_indices:
                if frame_index >= frame_count:
                    raise ValueError(
                        f"Frame index {frame_index} is outside "
                        f"the video range (0-{frame_count - 1})."
                    )

                capture.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    frame_index,
                )

                success, frame = capture.read()

                if not success or frame is None:
                    raise FrameExtractionError(
                        f"Could not read frame {frame_index}."
                    )

                result = self._save_frame(
                    frame=frame,
                    video_path=video_path,
                    output_dir=output_directory,
                    frame_index=frame_index,
                    fps=fps,
                )

                results.append(result)

        finally:
            capture.release()

        return results

    def extract_frame_by_number(
        self,
        video_path: str | Path,
        frame_number: int,
        output_dir: str | Path | None = None,
    ) -> ExtractedFrame:
        """Extract one frame using its zero-based frame index."""

        path = self._validate_video_path(video_path)
        frame_number = self._validate_frame_index(frame_number)

        results = self._extract_indices(
            path,
            [frame_number],
            output_dir,
        )

        return results[0]

    def extract_frame_at_time(
        self,
        video_path: str | Path,
        timestamp: float,
        output_dir: str | Path | None = None,
    ) -> ExtractedFrame:
        """Extract the frame corresponding to a timestamp in seconds."""

        path = self._validate_video_path(video_path)
        timestamp = self._validate_timestamp(timestamp)

        capture = cv2.VideoCapture(str(path))

        if not capture.isOpened():
            capture.release()
            raise FrameExtractionError(
                "Cannot open video file."
            )

        try:
            fps, frame_count, _, _ = self._get_video_info(
                capture
            )

            frame_number = int(timestamp * fps)

            if frame_number >= frame_count:
                raise ValueError(
                    "Timestamp is outside the video duration."
                )
        finally:
            capture.release()

        return self.extract_frame_by_number(
            path,
            frame_number,
            output_dir,
        )

    def extract_time_range(
        self,
        video_path: str | Path,
        start_time: float,
        end_time: float,
        output_dir: str | Path | None = None,
    ) -> list[ExtractedFrame]:
        """
        Extract every source frame within the inclusive time range.

        The returned list contains metadata and file paths, not pixel
        arrays, so the video frames themselves are not accumulated
        in memory.
        """

        path = self._validate_video_path(video_path)
        start_time = self._validate_timestamp(start_time)
        end_time = self._validate_timestamp(end_time)

        if end_time < start_time:
            raise ValueError(
                "End time must not be earlier than start time."
            )

        capture = cv2.VideoCapture(str(path))

        if not capture.isOpened():
            capture.release()
            raise FrameExtractionError(
                "Cannot open video file."
            )

        try:
            fps, frame_count, _, _ = self._get_video_info(
                capture
            )

            first_index = math.ceil(start_time * fps)
            last_index = math.floor(end_time * fps)

            if first_index >= frame_count:
                raise ValueError(
                    "Start time is outside the video duration."
                )

            last_index = min(last_index, frame_count - 1)

            if last_index < first_index:
                return []

            indices = list(
                range(first_index, last_index + 1)
            )
        finally:
            capture.release()

        return self._extract_indices(
            path,
            indices,
            output_dir,
        )

    def extract_by_fps(
        self,
        video_path: str | Path,
        target_fps: float,
        output_dir: str | Path | None = None,
    ) -> list[ExtractedFrame]:
        """
        Extract frames at approximately the requested sampling FPS.

        Sampling starts at timestamp zero. If target_fps is greater
        than source FPS, duplicate frame indices are removed.
        """

        path = self._validate_video_path(video_path)
        target_fps = self._validate_fps(target_fps)

        capture = cv2.VideoCapture(str(path))

        if not capture.isOpened():
            capture.release()
            raise FrameExtractionError(
                "Cannot open video file."
            )

        try:
            source_fps, frame_count, _, _ = (
                self._get_video_info(capture)
            )

            duration = frame_count / source_fps
            indices = []
            seen = set()

            sample_number = 0

            while True:
                timestamp = sample_number / target_fps

                if timestamp >= duration:
                    break

                frame_index = int(timestamp * source_fps)

                if frame_index >= frame_count:
                    break

                if frame_index not in seen:
                    indices.append(frame_index)
                    seen.add(frame_index)

                sample_number += 1

        finally:
            capture.release()

        return self._extract_indices(
            path,
            indices,
            output_dir,
        )