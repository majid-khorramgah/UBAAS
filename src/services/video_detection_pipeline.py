"""Sequential, model-independent video inference with bounded persistence."""

from dataclasses import asdict, dataclass, replace
import math
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from src.database.models import Video
from src.detection import DetectionService, FrameInput, YOLODetector, YOLODetectorConfig
from src.detection.provenance import DetectionRunProvenance, capture_yolo_provenance, file_sha256
from src.services.detection_persistence_service import (
    DetectionPersistenceService, DetectionRunCancelled, DetectionRunSummary,
)
from src.services.exceptions import EntityNotFoundError, ValidationError
from src.video.playback import VideoPlaybackEngine


class VideoDetectionPipelineError(ValidationError):
    """Invalid source, selection or inconsistent decoded video data."""


def _integer(value, name: str, minimum: int):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise VideoDetectionPipelineError(f"{name} must be an integer >= {minimum}.")
    return value


@dataclass(frozen=True)
class VideoDetectionOptions:
    """Zero-based start-inclusive, end-exclusive selection, relative stride."""

    start_frame: int = 0
    end_frame: int | None = None
    frame_step: int = 1
    max_frames: int | None = None
    batch_size: int = 32

    def __post_init__(self):
        _integer(self.start_frame, "start_frame", 0)
        _integer(self.frame_step, "frame_step", 1)
        _integer(self.batch_size, "batch_size", 1)
        if self.end_frame is not None:
            _integer(self.end_frame, "end_frame", 1)
            if self.end_frame <= self.start_frame:
                raise VideoDetectionPipelineError("end_frame must be greater than start_frame.")
        if self.max_frames is not None:
            _integer(self.max_frames, "max_frames", 1)

    def selection(self, source_frame_count: int) -> range:
        """A lazy range: no materialization of long video frame selections."""
        _integer(source_frame_count, "source_frame_count", 1)
        end = source_frame_count if self.end_frame is None else self.end_frame
        if not self.start_frame < end <= source_frame_count:
            raise VideoDetectionPipelineError("Selection is outside the reported source frame range.")
        indices = range(self.start_frame, end, self.frame_step)
        return indices if self.max_frames is None else indices[:self.max_frames]


@dataclass(frozen=True)
class VideoDetectionProgress:
    run_id: int
    planned_frames: int
    decoded_frames: int
    committed_frames: int
    detection_count: int
    last_committed_frame_index: int | None

    @property
    def fraction(self) -> float:
        """Committed fraction of the selected frames, not the full source video."""
        return self.committed_frames / self.planned_frames


@dataclass(frozen=True)
class VideoDetectionReport:
    summary: DetectionRunSummary
    progress: VideoDetectionProgress
    source_frame_count: int
    nominal_fps: float


@dataclass(frozen=True)
class _VideoSource:
    path: Path
    fps: float
    width: int | None
    height: int | None
    file_size: int | None


def _fingerprint(path: Path) -> tuple:
    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)


class VideoDetectionPipeline:
    """Synchronous pipeline for one imported video and one model execution.

    The caller owns a supplied DetectionService. run_yolo owns/cleans up its
    own detector. No database transaction spans decoding, hashing or inference.
    """

    def __init__(
        self, session_factory: Callable[[], Session], *, max_batch_size: int = 128,
    ):
        self._session_factory = session_factory
        self._persistence = DetectionPersistenceService(session_factory, max_batch_size=max_batch_size)

    def _source(self, video_id: int) -> _VideoSource:
        _integer(video_id, "video_id", 1)
        if video_id > 2**31 - 1:
            raise VideoDetectionPipelineError("video_id exceeds the database ID range.")
        with self._session_factory() as session:
            video = session.get(Video, video_id)
            if video is None:
                raise EntityNotFoundError(f"Video {video_id} does not exist.")
            if video.fps is None or not math.isfinite(video.fps) or video.fps <= 0:
                raise VideoDetectionPipelineError("Imported video requires finite positive FPS.")
            return _VideoSource(Path(video.file_path).expanduser().resolve(),
                                float(video.fps), video.width, video.height, video.file_size)

    @staticmethod
    def _check_cancel(should_cancel):
        if should_cancel is not None and should_cancel():
            raise DetectionRunCancelled("Video detection cancelled.")

    @staticmethod
    def _check_metadata(source: _VideoSource, player: VideoPlaybackEngine):
        if not math.isclose(source.fps, player.fps, rel_tol=1e-6, abs_tol=1e-6):
            raise VideoDetectionPipelineError("Decoder FPS differs from imported FPS; verify/re-import source.")
        if ((source.width is not None and source.width != player.width)
                or (source.height is not None and source.height != player.height)):
            raise VideoDetectionPipelineError("Decoder dimensions differ from imported dimensions.")

    def run(
        self, video_id: int, detector: DetectionService, provenance: DetectionRunProvenance,
        options: VideoDetectionOptions | None = None, *,
        on_progress: Callable[[VideoDetectionProgress], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> VideoDetectionReport:
        """Read, detect, persist and finalize one run. Errors propagate unchanged."""
        if not isinstance(detector, DetectionService) or detector.is_closed:
            raise VideoDetectionPipelineError("An open DetectionService is required.")
        if not isinstance(provenance, DetectionRunProvenance):
            raise TypeError("Expected DetectionRunProvenance.")
        if provenance.model_name != detector.model_name:
            raise VideoDetectionPipelineError("Detector model name differs from run provenance.")
        if provenance.timestamp_basis != "nominal_fps":
            raise VideoDetectionPipelineError("This decoder pipeline supports nominal_fps timestamps only.")
        if options is None:
            options = VideoDetectionOptions()
        if not isinstance(options, VideoDetectionOptions):
            raise TypeError("Expected VideoDetectionOptions.")
        if options.batch_size > self._persistence.max_batch_size:
            raise VideoDetectionPipelineError("Batch size exceeds the persistence service limit.")
        if on_progress is not None and not callable(on_progress):
            raise TypeError("on_progress must be callable.")
        if should_cancel is not None and not callable(should_cancel):
            raise TypeError("should_cancel must be callable.")
        if not isinstance(provenance.configuration, dict) or "video_pipeline" in provenance.configuration:
            raise VideoDetectionPipelineError("Provenance configuration must be a dict without reserved video_pipeline.")

        self._check_cancel(should_cancel)
        source = self._source(video_id)
        if not source.path.is_file():
            raise VideoDetectionPipelineError("Imported video source is missing.")
        before = _fingerprint(source.path)
        if source.file_size is not None and before[2] != source.file_size:
            raise VideoDetectionPipelineError("Source size differs from imported metadata.")
        actual_hash = file_sha256(source.path)
        if _fingerprint(source.path) != before:
            raise VideoDetectionPipelineError("Source changed during hashing.")
        if provenance.source_sha256 is not None and provenance.source_sha256 != actual_hash:
            raise VideoDetectionPipelineError("Source hash differs from supplied provenance.")
        self._check_cancel(should_cancel)

        player = VideoPlaybackEngine()
        run_id = None
        try:
            player.open(source.path)
            self._check_metadata(source, player)
            indices = options.selection(player.frame_count)
            planned = len(indices)
            source_frame_count = player.frame_count
            if _fingerprint(source.path) != before:
                raise VideoDetectionPipelineError("Source changed before processing.")
            configuration = dict(provenance.configuration)
            configuration["video_pipeline"] = {
                **asdict(options), "source_frame_count": source_frame_count,
                "nominal_fps": source.fps, "decoder_fps": player.fps,
                "decoder_width": player.width, "decoder_height": player.height,
                "planned_frames": planned, "last_selected_frame_index": indices[-1],
                "selection_policy": "start_inclusive_end_exclusive_relative_stride",
            }
            metadata = replace(provenance, configuration=configuration, source_sha256=actual_hash)
            self._check_cancel(should_cancel)

            with self._persistence.managed_run(video_id, metadata) as run_id:
                progress = VideoDetectionProgress(run_id, planned, 0, 0, 0, None)
                if on_progress is not None:
                    on_progress(progress)
                batch = []

                def commit_batch(decoded_count: int):
                    nonlocal progress
                    self._check_cancel(should_cancel)
                    saved = self._persistence.save_results(run_id, batch)
                    progress = VideoDetectionProgress(
                        run_id, planned, decoded_count, progress.committed_frames + len(saved),
                        progress.detection_count + sum(item.detection_count for item in saved),
                        saved[-1].frame_index,
                    )
                    batch.clear()
                    if on_progress is not None:
                        on_progress(progress)

                # Sequentially decode from frame zero; skipped frames are not inferred.
                for expected in range(indices[-1] + 1):
                    self._check_cancel(should_cancel)
                    image = player.read_frame()
                    if image is None:
                        raise VideoDetectionPipelineError(f"Decoder ended prematurely at frame {expected}.")
                    if player.current_frame_index != expected:
                        raise VideoDetectionPipelineError(
                            f"Decoder frame index {player.current_frame_index} differs from expected {expected}."
                        )
                    if image.shape[:2] != (player.height, player.width):
                        raise VideoDetectionPipelineError(f"Decoded dimensions changed at frame {expected}.")
                    if expected in indices:
                        # Canonical imported FPS matches repository timestamp validation.
                        batch.append(detector.detect(FrameInput(expected, expected / source.fps, image)))
                        self._check_cancel(should_cancel)
                        if len(batch) == options.batch_size:
                            commit_batch(expected + 1)
                if batch:
                    commit_batch(indices[-1] + 1)
                self._check_cancel(should_cancel)
                if _fingerprint(source.path) != before:
                    raise VideoDetectionPipelineError("Source changed during processing.")
                if progress.committed_frames != planned:
                    raise VideoDetectionPipelineError("Committed frame count differs from the plan.")

            summary = self._persistence.get_summary(run_id)
            if summary is None:
                raise VideoDetectionPipelineError("Completed run no longer exists.")
            return VideoDetectionReport(summary, progress, source_frame_count, source.fps)
        except (Exception, KeyboardInterrupt) as exc:
            if run_id is not None:
                exc.add_note(f"Video detection run ID: {run_id}; inspect persisted status and committed frames.")
            raise
        finally:
            player.close()

    def run_yolo(
        self, video_id: int, config: YOLODetectorConfig, options: VideoDetectionOptions | None = None,
        *, model_version: str | None = None, runtime_details: dict | None = None,
        on_progress: Callable[[VideoDetectionProgress], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> VideoDetectionReport:
        """Convenience entry point: trusted local YOLO weights, auto source hash."""
        self._check_cancel(should_cancel)
        metadata = capture_yolo_provenance(config, model_version=model_version,
                                           runtime_details=runtime_details)
        service = DetectionService(YOLODetector(config))
        try:
            return self.run(video_id, service, metadata, options,
                            on_progress=on_progress, should_cancel=should_cancel)
        finally:
            service.close()
