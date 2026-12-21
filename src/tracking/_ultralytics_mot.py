"""Private Ultralytics MOT compatibility and evidence conversion (ByteTrack/BoT-SORT)."""

from inspect import signature
from types import SimpleNamespace

import numpy as np

from src.detection.models import BoundingBox, DetectionResult
from src.tracking.bytetrack_config import MAX_EXACT_BACKEND_ID
from src.tracking.exceptions import (
    InvalidTrackingInputError,
    InvalidTrackingResultError,
    TrackerInitializationError,
)
from src.tracking.models import TrackObservation


def create_backend(config, *, tracker_type: str, lap_version):
    """Lazy imports and session-local ID allocation on both backend APIs.

    Do not run Ultralytics' optional dependency installer: lap is declared
    in the single project requirements file. No model or image is loaded.
    """
    try:
        # Fail before importing trackers (older releases try to install lap).
        from lap import lapjv  # noqa: F401
        from packaging.version import Version
        if not Version("0.5.12") <= Version(lap_version("lap")) < Version("1"):
            raise ImportError("lap must satisfy >=0.5.12,<1.")
        from ultralytics import __version__ as backend_version
        from ultralytics.engine.results import Boxes
        from ultralytics.trackers.byte_tracker import BYTETracker
        from ultralytics.trackers.bot_sort import BOTSORT

        backend_class = BYTETracker if tracker_type == "bytetrack" else BOTSORT

        class IndexedBoxes(Boxes):
            # Some 8.3 releases filter Boxes before assigning local indices.
            # Keep the original filtered-input ordinal through every slice.
            def __init__(self, data, orig_shape, input_ordinals=None):
                super().__init__(data, orig_shape)
                self.input_ordinals = (np.arange(len(self.data), dtype=np.int64)
                                       if input_ordinals is None else np.atleast_1d(input_ordinals))

            def __getitem__(self, index):
                return type(self)(self.data[index], self.orig_shape, self.input_ordinals[index])

        class SessionTracker(backend_class):
            # Older releases call a process-global BaseTrack counter.
            # Give candidate tracks a local ID allocator; newer releases
            # already use this instance's _ids iterator in update().
            def reset_id(self):
                self._ids = iter(range(1, MAX_EXACT_BACKEND_ID + 1))

            def init_track(self, *args, **kwargs):
                tracks = super().init_track(*args, **kwargs)
                for track in tracks:
                    track.next_id = self._ids.__next__
                candidates = args[0] if args else kwargs.get("results")
                if isinstance(candidates, IndexedBoxes):
                    if len(tracks) != len(candidates.input_ordinals):
                        raise InvalidTrackingResultError("Backend changed candidate count during initialization.")
                    for track, ordinal in zip(tracks, candidates.input_ordinals):
                        track.idx = int(ordinal)
                # The older array-based API already appends full input
                # ordinals before filtering. The newest API sets them again
                # using its own full-frame masks after init_track.
                return tracks

        args = SimpleNamespace(
            tracker_type=tracker_type,
            track_high_thresh=config.track_high_thresh,
            track_low_thresh=config.track_low_thresh,
            new_track_thresh=config.new_track_thresh,
            track_buffer=config.track_buffer,
            match_thresh=config.match_thresh,
            fuse_score=config.fuse_score,
        )
        if tracker_type == "botsort":
            # Appearance-based Re-ID is deliberately disabled in Phase 7.5.
            # Older and newer APIs both accept these fields.
            args.gmc_method = config.gmc_method
            args.proximity_thresh = 0.5
            args.appearance_thresh = 0.8
            args.with_reid = False
            args.model = "auto"
        kwargs = {"frame_rate": 30} if "frame_rate" in signature(backend_class).parameters else {}
        return SessionTracker(args, **kwargs), IndexedBoxes, str(backend_version)
    except Exception as exc:
        raise TrackerInitializationError(
            f"Cannot initialize Ultralytics {tracker_type}. Install the project requirements "
            "(including lap) and verify Ultralytics compatibility."
        ) from exc


def encode_detections(result: DetectionResult, class_id: int, *, backend_name: str):
    """Build copied N x 6 XYXY/score/class array and explicit ordinal map."""
    ordinals = tuple(i for i, d in enumerate(result.detections) if d.class_id == class_id)
    if len(ordinals) > MAX_EXACT_BACKEND_ID:
        raise InvalidTrackingInputError("Too many detections for exact float32 backend indices.")
    data = np.empty((len(ordinals), 6), dtype=np.float32)
    for index, ordinal in enumerate(ordinals):
        d = result.detections[ordinal]
        data[index, :4] = d.bbox.to_xyxy()
        data[index, 4:] = (d.confidence, d.class_id)
    if len(data) and (not np.isfinite(data).all()
                      or np.any(data[:, 2] <= data[:, 0])
                      or np.any(data[:, 3] <= data[:, 1])):
        raise InvalidTrackingInputError(f"Detection geometry cannot be represented safely by {backend_name}.")
    return data, ordinals


def result_observations(rows, result: DetectionResult, ordinals: tuple[int, ...], *, backend_name: str):
    """Translate only returned confirmed rows with exact original evidence.

    Backend output is XYXY, local ID, detector score, class, local ordinal.
    A coordinate estimate can extend beyond the image; clip, but do not
    fabricate a positive box if the estimate is degenerate or wholly outside.
    """
    if not isinstance(rows, np.ndarray) or rows.dtype.kind not in "iuf":
        raise InvalidTrackingResultError(f"{backend_name} must return a numeric NumPy array.")
    # Current and older upstream return either (0,) or (0, 8).
    if rows.shape in ((0,), (0, 8)):
        return ()
    if rows.ndim != 2 or rows.shape[1] != 8 or not np.isfinite(rows).all():
        raise InvalidTrackingResultError(f"Expected finite axis-aligned {backend_name} rows of shape (N, 8).")
    observations = []
    used_ids = set()
    used_ordinals = set()
    for x1, y1, x2, y2, raw_id, score, raw_class, raw_index in rows:
        track_id, local_index = int(raw_id), int(raw_index)
        if (raw_id != track_id or not 1 <= track_id <= MAX_EXACT_BACKEND_ID
                or raw_index != local_index or not 0 <= local_index < len(ordinals)):
            raise InvalidTrackingResultError(f"Invalid {backend_name} track ID or detection index.")
        original_index = ordinals[local_index]
        detection = result.detections[original_index]
        if (raw_class != detection.class_id
                or not 0 <= score <= 1
                or not np.isclose(score, np.float32(detection.confidence), rtol=0, atol=1e-7)):
            raise InvalidTrackingResultError(f"{backend_name} row class/score differs from its referenced detection.")
        if track_id in used_ids or original_index in used_ordinals:
            raise InvalidTrackingResultError(f"Duplicate {backend_name} ID or original detection association.")
        used_ids.add(track_id)
        used_ordinals.add(original_index)
        width, height = result.frame_width, result.frame_height
        try:
            bbox = BoundingBox(
                max(0.0, min(float(x1), width)),
                max(0.0, min(float(y1), height)),
                max(0.0, min(float(x2), width)),
                max(0.0, min(float(y2), height)),
            )
        except ValueError as exc:
            raise InvalidTrackingResultError(f"{backend_name} returned a degenerate or out-of-frame track estimate.") from exc
        observations.append(TrackObservation.from_detection(
            track_id, detection, original_index, bbox=bbox,
        ))
    return tuple(observations)

