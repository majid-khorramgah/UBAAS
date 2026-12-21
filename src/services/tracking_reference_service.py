"""Read-only, provenance-checked preparation for later tracking metrics."""
from dataclasses import dataclass
import json
from typing import Callable

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from src.database.models import DetectionFrame, DetectionRun, TrackingFrame
from src.database.repositories import TrackingRepository
from src.tracking.evaluation_reference import TrackingReference, TrackingReferenceError
from src.tracking.models import TrackingResult


@dataclass(frozen=True)
class TrackingReferenceRun:
    run_id: int
    detection_run_id: int
    video_id: int
    tracking_session_id: str
    tracker_name: str
    backend_version: str
    configuration_json: str
    source_sha256: str
    frame_step: int
    timestamp_basis: str
    stored_frame_count: int
    first_stored_frame: int
    last_stored_frame: int
    detection_model_name: str
    detection_model_version: str
    detection_weights_sha256: str | None


@dataclass(frozen=True)
class PreparedTrackingReference:
    """Raw aligned prediction/reference pair, not a metric or approved identity."""
    reference: TrackingReference
    run: TrackingReferenceRun
    results: tuple[TrackingResult, ...]

    @property
    def excluded_frame_count(self):
        return self.run.stored_frame_count - len(self.results)


class TrackingReferenceService:
    def __init__(self, session_factory: Callable[[], Session]):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session.")
        self._session_factory = session_factory

    def prepare_run(self, run_id: int, reference: TrackingReference) -> PreparedTrackingReference:
        """Align every approved frame; fail on missing/inconsistent evidence."""
        if not isinstance(reference, TrackingReference):
            raise TypeError("Expected TrackingReference.")
        if type(run_id) is not int or not 1 <= run_id <= 2**63-1:
            raise TrackingReferenceError("Invalid tracking run ID.")
        with self._session_factory() as session, session.begin():
            session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            repo = TrackingRepository(session)
            run = repo.get_run(run_id)
            if run is None or run.status != "completed":
                raise TrackingReferenceError("An existing completed tracking run is required.")
            source = session.get(DetectionRun, run.detection_run_id)
            if source is None or source.status != "completed":
                raise TrackingReferenceError("The source detection run must be completed.")
            if source.video_id != reference.video_id:
                raise TrackingReferenceError("Reference video ID differs from source run.")
            if source.source_sha256 != reference.source_sha256:
                raise TrackingReferenceError("Reference source SHA-256 differs or is missing from the persisted run.")
            if run.frame_step != reference.frame_step:
                raise TrackingReferenceError("Tracking run and reference must have the same frame step.")

            count, first, last = session.execute(select(
                func.count(TrackingFrame.id), func.min(DetectionFrame.frame_index),
                func.max(DetectionFrame.frame_index),
            ).select_from(TrackingFrame).join(
                DetectionFrame, TrackingFrame.detection_frame_id == DetectionFrame.id
            ).where(TrackingFrame.run_id == run.id)).one()
            results = []
            class_names = {item.class_id: item.class_name for item in reference.classes}
            class_ids = {item.class_name: item.class_id for item in reference.classes}
            for frame in reference.frames:
                result = repo.get_result(run.id, frame.frame_index)
                if result is None:
                    raise TrackingReferenceError(
                        f"Run did not process approved reference frame {frame.frame_index}; "
                        "a missing result is not an empty observation."
                    )
                if (result.frame_width, result.frame_height) != (frame.frame_width, frame.frame_height):
                    raise TrackingReferenceError("Reference and prediction dimensions differ.")
                if results and result.timestamp <= results[-1].timestamp:
                    raise TrackingReferenceError("Stored timestamps must strictly increase.")
                for item in result.observations:
                    if ((item.class_id in class_names and class_names[item.class_id] != item.class_name)
                        or (item.class_name in class_ids and class_ids[item.class_name] != item.class_id)):
                        raise TrackingReferenceError("Reference and tracker class taxonomy differ.")
                results.append(result)
            provenance = TrackingReferenceRun(
                run.id, source.id, source.video_id, run.tracking_session_id,
                run.tracker_name, run.backend_version,
                json.dumps(run.configuration, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
                source.source_sha256, run.frame_step, source.timestamp_basis,
                count, first, last, source.model_name, source.model_version, source.weights_sha256,
            )
        return PreparedTrackingReference(reference, provenance, tuple(results))
