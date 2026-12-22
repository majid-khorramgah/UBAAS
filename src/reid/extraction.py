"""Frame-local appearance evidence for pseudonymous research tracks."""
from dataclasses import dataclass
import math
import numpy as np
from src.detection.models import FrameInput
from src.tracking.models import TrackingInput, TrackingResult, TrackState, ObservationSource, VisibilityStatus
from .interfaces import ReIDExtractor, ReIDError
from .models import AppearanceEmbedding, ObservationKey, ReIDInput


@dataclass(frozen=True)
class ExtractionPolicy:
    min_confidence: float = 0.5
    min_width: int = 16
    min_height: int = 32
    include_tentative: bool = False

    def __post_init__(self):
        if isinstance(self.min_confidence, bool) or not isinstance(self.min_confidence, (int, float)) or not math.isfinite(self.min_confidence) or not 0 <= self.min_confidence <= 1:
            raise ValueError('Invalid confidence threshold')
        if any(type(v) is not int or v < 1 for v in (self.min_width, self.min_height)) or type(self.include_tentative) is not bool:
            raise ValueError('Invalid extraction policy')


@dataclass(frozen=True)
class SkippedObservation:
    observation: ObservationKey
    reason: str


@dataclass(frozen=True)
class FrameAppearanceResult:
    embeddings: tuple[AppearanceEmbedding, ...]
    skipped: tuple[SkippedObservation, ...]


def extract_frame_appearance(video_id: int, source: TrackingInput, result: TrackingResult,
                             extractor: ReIDExtractor, policy: ExtractionPolicy = ExtractionPolicy()) -> FrameAppearanceResult:
    """Use original detector boxes, never extrapolated tracker geometry.

    Caller supplies the matching original video frame and video ID. No identity
    assignment, persistence, or extractor ownership transfer. Fail fast on errors.
    """
    if type(video_id) is not int or video_id < 1:
        raise ValueError('Invalid video ID')
    if not isinstance(source, TrackingInput) or not isinstance(result, TrackingResult) or not isinstance(extractor, ReIDExtractor) or not isinstance(policy, ExtractionPolicy):
        raise ValueError('Invalid extraction arguments')
    if extractor.is_closed:
        raise ReIDError('Extractor closed')
    result.validate_against(source.detection_result)
    frame = source.frame
    if not isinstance(frame, FrameInput):
        raise ValueError('Original frame required')
    TrackingInput(source.detection_result, frame)
    if frame.image.dtype != np.uint8 or frame.image.ndim != 3 or frame.image.shape[2] != 3:
        raise ValueError('Expected uint8 BGR frame')
    embeddings, skipped = [], []
    for obs in result.observations:
        key = ObservationKey(video_id, result.tracking_session_id, obs.tracker_id, result.frame_index, result.timestamp)
        reason = None
        if obs.source != ObservationSource.DETECTION:
            reason = 'no_detection'
        elif obs.class_name.casefold() != 'person':
            reason = 'not_person'
        elif obs.state == TrackState.TENTATIVE and not policy.include_tentative:
            reason = 'tentative'
        elif obs.visibility == VisibilityStatus.OCCLUDED:
            reason = 'occluded'
        elif obs.detection_confidence < policy.min_confidence:
            reason = 'low_confidence'
        else:
            box = source.detection_result.detections[obs.detection_index].bbox
            if box.width < policy.min_width or box.height < policy.min_height:
                reason = 'small_crop'
        if reason:
            skipped.append(SkippedObservation(key, reason))
        else:
            evidence = extractor.extract(ReIDInput(key, frame, box))
            if not isinstance(evidence, AppearanceEmbedding) or evidence.observation != key or evidence.model != extractor.model:
                raise ReIDError('Extractor returned mismatched provenance')
            embeddings.append(evidence)
    return FrameAppearanceResult(tuple(embeddings), tuple(skipped))
