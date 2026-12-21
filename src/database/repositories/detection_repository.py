"""Transactional storage and retrieval of raw detector observations."""

import json
import math
import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from src.database.models import DetectionFrame, DetectionRecord, DetectionRun, Video
from src.detection.models import BoundingBox, Detection, DetectionResult


class DetectionRepositoryError(ValueError):
    """Invalid detection persistence request."""


class DetectionRunNotFoundError(DetectionRepositoryError):
    """The requested detector run does not exist."""


class DuplicateDetectionFrameError(DetectionRepositoryError):
    """A frame has already been saved for this run."""


_INT_MAX = 2**31 - 1
_BIGINT_MAX = 2**63 - 1
_TIMESTAMP_TOLERANCE = 1e-6


def _integer(value, name, minimum=0, maximum=_BIGINT_MAX):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise DetectionRepositoryError(f"{name} must be an integer in [{minimum}, {maximum}].")
    return value


def _number(value, name, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DetectionRepositoryError(f"{name} must be numeric.")
    try:
        value = float(value)
    except OverflowError as exc:
        raise DetectionRepositoryError(f"{name} must be finite.") from exc
    if not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        raise DetectionRepositoryError(f"{name} is outside the permitted range.")
    return value


def _string(value, name, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or "\x00" in value:
        raise DetectionRepositoryError(f"{name} must be nonempty text of at most {maximum} characters.")
    return value.strip()


def _hash(value, name):
    if value is not None and (not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)):
        raise DetectionRepositoryError(f"{name} must be a lowercase SHA-256 hex digest.")
    return value


def _json_object(value, name):
    if not isinstance(value, dict):
        raise DetectionRepositoryError(f"{name} must be a JSON object.")

    def check_keys(item):
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError("JSON object keys must be strings.")
                check_keys(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                check_keys(child)

    try:
        check_keys(value)
        # Snapshot mutable inputs and reject non-finite/nonserializable metadata.
        return json.loads(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise DetectionRepositoryError(f"{name} must contain valid JSON data.") from exc


class DetectionRepository:
    """Use a caller-owned Session; never commit or roll back its outer transaction.

    A result is append-only within a run. Writes use a savepoint, and a run
    row lock serializes concurrent repository writers until outer commit/rollback.
    """

    def __init__(self, session: Session):
        self.session = session

    def create_run(
        self, *, video_id: int, backend: str, model_name: str,
        model_version: str, configuration: dict, environment: dict,
        timestamp_basis: str, weights_sha256: str | None = None,
        source_sha256: str | None = None,
    ) -> DetectionRun:
        video_id = _integer(video_id, "Video ID", 1, _INT_MAX)
        values = dict(
            video_id=video_id,
            backend=_string(backend, "Backend", 100),
            model_name=_string(model_name, "Model name", 255),
            model_version=_string(model_version, "Model version", 255),
            configuration=_json_object(configuration, "Configuration"),
            environment=_json_object(environment, "Environment"),
            weights_sha256=_hash(weights_sha256, "Weights SHA-256"),
            source_sha256=_hash(source_sha256, "Source SHA-256"),
        )
        if timestamp_basis not in ("nominal_fps", "pts", "provided"):
            raise DetectionRepositoryError("Unknown timestamp basis.")
        video = self.session.get(Video, video_id)
        if video is None:
            raise DetectionRepositoryError(f"Video {video_id} does not exist.")
        if timestamp_basis == "nominal_fps":
            self._nominal_fps(video)
        with self.session.begin_nested():
            run = DetectionRun(**values, timestamp_basis=timestamp_basis, status="pending")
            self.session.add(run)
            self.session.flush()
        return run

    def get_run(self, run_id: int) -> DetectionRun | None:
        return self.session.get(DetectionRun, _integer(run_id, "Run ID", 1))

    def lock_run(self, run_id: int) -> DetectionRun:
        """Lock and refresh a run for a caller-owned write transaction."""
        run_id = _integer(run_id, "Run ID", 1)
        run = self.session.scalar(
            select(DetectionRun).where(DetectionRun.id == run_id)
            .with_for_update().execution_options(populate_existing=True)
        )
        if run is None:
            raise DetectionRunNotFoundError(f"Detection run {run_id} does not exist.")
        return run

    def get_run_statistics(self, run_id: int):
        """One statement: run and counts from a consistent database snapshot."""
        run_id = _integer(run_id, "Run ID", 1)
        counts = (
            select(DetectionRecord.frame_id, func.count(DetectionRecord.id).label("total"))
            .join(DetectionRecord.frame)
            .where(DetectionFrame.run_id == run_id)
            .group_by(DetectionRecord.frame_id)
            .subquery()
        )
        statement = (
            select(
                DetectionRun,
                func.count(DetectionFrame.id),
                func.coalesce(func.sum(counts.c.total), 0),
                func.count(DetectionFrame.id).filter(counts.c.total.is_(None)),
                func.coalesce(func.sum(DetectionFrame.processing_time_ms), 0),
                func.max(DetectionFrame.frame_index),
            )
            .outerjoin(DetectionFrame, DetectionFrame.run_id == DetectionRun.id)
            .outerjoin(counts, counts.c.frame_id == DetectionFrame.id)
            .where(DetectionRun.id == run_id)
            .group_by(DetectionRun.id)
            .execution_options(populate_existing=True)
        )
        return self.session.execute(statement).one_or_none()

    def list_runs(self, video_id: int) -> list[DetectionRun]:
        statement = (
            select(DetectionRun)
            .where(DetectionRun.video_id == _integer(video_id, "Video ID", 1, _INT_MAX))
            .order_by(DetectionRun.id)
        )
        return list(self.session.scalars(statement))

    @staticmethod
    def _nominal_fps(video: Video) -> float:
        fps = _number(video.fps, "Video FPS")
        if fps <= 0:
            raise DetectionRepositoryError("Nominal-FPS runs require positive video FPS.")
        return fps

    @staticmethod
    def _validated_result(result: DetectionResult) -> DetectionResult:
        if not isinstance(result, DetectionResult):
            raise DetectionRepositoryError("Expected DetectionResult.")
        try:
            # Revalidate the domain boundary, including nested geometry.
            if not isinstance(result.detections, (list, tuple)):
                raise ValueError("Expected a sequence of detections.")
            detections = []
            for item in result.detections:
                if not isinstance(item, Detection) or not isinstance(item.bbox, BoundingBox):
                    raise ValueError("Expected a Detection with a BoundingBox.")
                detections.append(Detection(
                    bbox=BoundingBox(*item.bbox.to_xyxy()),
                    class_id=_integer(item.class_id, "Class ID", 0, _INT_MAX),
                    class_name=_string(item.class_name, "Class name", 150),
                    confidence=item.confidence,
                ))
            return DetectionResult(
                frame_index=_integer(result.frame_index, "Frame index"),
                timestamp=result.timestamp,
                frame_width=_integer(result.frame_width, "Frame width", 1, _INT_MAX),
                frame_height=_integer(result.frame_height, "Frame height", 1, _INT_MAX),
                detections=tuple(detections),
                model_name=_string(result.model_name, "Model name", 255),
                processing_time_ms=result.processing_time_ms,
            )
        except (ValueError, TypeError, OverflowError) as exc:
            raise DetectionRepositoryError(f"Invalid detection result: {exc}") from exc

    def save_result(self, run_id: int, result: DetectionResult) -> DetectionFrame:
        run_id = _integer(run_id, "Run ID", 1)
        result = self._validated_result(result)
        try:
            with self.session.begin_nested():
                run = self.lock_run(run_id)
                if run.status not in ("pending", "running"):
                    raise DetectionRepositoryError("Cannot append to a terminal detection run.")
                if run.model_name != result.model_name:
                    raise DetectionRepositoryError("Result model does not match the run model.")
                # Coordinates describe the decoded source frame. Verify against
                # imported dimensions when present; never silently rescale boxes.
                video = run.video
                if ((video.width is not None and result.frame_width != video.width)
                        or (video.height is not None and result.frame_height != video.height)):
                    raise DetectionRepositoryError("Frame dimensions do not match the source video.")
                if run.timestamp_basis == "nominal_fps":
                    expected = result.frame_index / self._nominal_fps(video)
                    if not math.isclose(result.timestamp, expected, rel_tol=0,
                                        abs_tol=_TIMESTAMP_TOLERANCE):
                        raise DetectionRepositoryError("Timestamp does not match frame index / nominal FPS.")
                if self.session.scalar(select(DetectionFrame.id).where(
                    DetectionFrame.run_id == run_id, DetectionFrame.frame_index == result.frame_index
                )) is not None:
                    raise DuplicateDetectionFrameError(f"Run {run_id} already contains frame {result.frame_index}.")
                frame = DetectionFrame(
                    run_id=run_id, frame_index=result.frame_index,
                    timestamp_seconds=result.timestamp, frame_width=result.frame_width,
                    frame_height=result.frame_height, processing_time_ms=result.processing_time_ms,
                    detections=[
                        DetectionRecord(
                            detection_index=index, class_id=item.class_id, class_name=item.class_name,
                            confidence=item.confidence, x1=item.bbox.x1, y1=item.bbox.y1,
                            x2=item.bbox.x2, y2=item.bbox.y2,
                        )
                        for index, item in enumerate(result.detections)
                    ],
                )
                self.session.add(frame)
                self.session.flush()
            return frame
        except IntegrityError as exc:
            # The database uniqueness constraint also protects against writers
            # that did not use the repository's parent-row locking convention.
            constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint == "uq_detection_frame_run_index":
                raise DuplicateDetectionFrameError(
                    f"Run {run_id} already contains frame {result.frame_index}."
                ) from exc
            raise

    def get_frame(self, run_id: int, frame_index: int) -> DetectionFrame | None:
        statement = (
            select(DetectionFrame)
            .where(DetectionFrame.run_id == _integer(run_id, "Run ID", 1),
                   DetectionFrame.frame_index == _integer(frame_index, "Frame index"))
            .options(selectinload(DetectionFrame.detections), selectinload(DetectionFrame.run))
        )
        return self.session.scalar(statement)

    def get_result(self, run_id: int, frame_index: int) -> DetectionResult | None:
        """Reconstruct the original domain result, preserving detection order."""
        frame = self.get_frame(run_id, frame_index)
        if frame is None:
            return None
        return self._to_result(frame)

    @staticmethod
    def _to_result(frame: DetectionFrame) -> DetectionResult:
        return DetectionResult(
            frame_index=frame.frame_index, timestamp=frame.timestamp_seconds,
            frame_width=frame.frame_width, frame_height=frame.frame_height,
            model_name=frame.run.model_name, processing_time_ms=frame.processing_time_ms,
            detections=tuple(
                Detection(bbox=BoundingBox(row.x1, row.y1, row.x2, row.y2),
                          class_id=row.class_id, class_name=row.class_name, confidence=row.confidence)
                for row in frame.detections
            ),
        )

    def count_frames(self, run_id: int) -> int:
        """Count stored frames without loading observations."""
        return int(self.session.scalar(select(func.count(DetectionFrame.id)).where(
            DetectionFrame.run_id == _integer(run_id, "Run ID", 1))))

    def get_results_for_frames(
        self, run_id: int, frame_indices: list[int] | tuple[int, ...],
    ) -> list[DetectionResult]:
        """Get a bounded batch of specific original frame indices, ascending.

        Missing frames are omitted (callers must check coverage). Empty
        detection results are preserved, not treated as missing.
        """
        run_id = _integer(run_id, "Run ID", 1)
        if not isinstance(frame_indices, (list, tuple)) or len(frame_indices) > 500:
            raise DetectionRepositoryError("Provide up to 500 frame indices.")
        indices = tuple(_integer(i, "Frame index") for i in frame_indices)
        if not indices:
            return []
        if len(set(indices)) != len(indices):
            raise DetectionRepositoryError("Duplicate requested frame indices.")
        statement = (
            select(DetectionFrame)
            .where(DetectionFrame.run_id == run_id, DetectionFrame.frame_index.in_(indices))
            .options(selectinload(DetectionFrame.detections), selectinload(DetectionFrame.run))
            .order_by(DetectionFrame.frame_index)
        )
        return [self._to_result(frame) for frame in self.session.scalars(statement)]

    @staticmethod
    def _frame_filters(run_id, start_frame, end_frame, start_time, end_time):
        filters = [DetectionFrame.run_id == _integer(run_id, "Run ID", 1)]
        for start, end, column, validator, label in (
            (start_frame, end_frame, DetectionFrame.frame_index, _integer, "Frame index"),
            (start_time, end_time, DetectionFrame.timestamp_seconds, _number, "Timestamp"),
        ):
            if start is not None:
                start = validator(start, label)
                filters.append(column >= start)
            if end is not None:
                end = validator(end, label)
                filters.append(column <= end)
            if start is not None and end is not None and start > end:
                raise DetectionRepositoryError(f"{label} range is reversed.")
        return filters

    def list_frames(
        self, run_id: int, *, start_frame: int | None = None, end_frame: int | None = None,
        start_time: float | None = None, end_time: float | None = None,
        limit: int = 100, offset: int = 0,
    ) -> list[DetectionFrame]:
        """Return frame-index ordered results using inclusive optional bounds."""
        statement = (
            select(DetectionFrame)
            .where(*self._frame_filters(run_id, start_frame, end_frame, start_time, end_time))
            .options(selectinload(DetectionFrame.detections), selectinload(DetectionFrame.run))
            .order_by(DetectionFrame.frame_index)
            .limit(_integer(limit, "Limit", 1, _INT_MAX))
            .offset(_integer(offset, "Offset"))
        )
        return list(self.session.scalars(statement))

    def list_detections(
        self, run_id: int, *, class_id: int | None = None, min_confidence: float | None = None,
        start_frame: int | None = None, end_frame: int | None = None,
        start_time: float | None = None, end_time: float | None = None,
        limit: int = 100, offset: int = 0,
    ) -> list[DetectionRecord]:
        """Return raw observations, ordered by frame index then detection index."""
        filters = self._frame_filters(run_id, start_frame, end_frame, start_time, end_time)
        if class_id is not None:
            filters.append(DetectionRecord.class_id == _integer(class_id, "Class ID", 0, _INT_MAX))
        if min_confidence is not None:
            filters.append(DetectionRecord.confidence >= _number(min_confidence, "Confidence", 1))
        statement = (
            select(DetectionRecord).join(DetectionRecord.frame)
            .where(*filters).options(selectinload(DetectionRecord.frame))
            .order_by(DetectionFrame.frame_index, DetectionRecord.detection_index)
            .limit(_integer(limit, "Limit", 1, _INT_MAX))
            .offset(_integer(offset, "Offset"))
        )
        return list(self.session.scalars(statement))
