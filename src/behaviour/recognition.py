"""Replaceable backend registry and checked inference. No database or approval writes."""
from dataclasses import dataclass
from typing import Protocol
from .contracts import (RecognitionError, ModelSpec, RecognitionWindow, ModelCandidate,
                        ThresholdPolicy, Modality, PROTOCOL, typed_tuple)


class BehaviourRecognizer(Protocol):
    @property
    def spec(self) -> ModelSpec: ...
    def predict(self, window: RecognitionWindow) -> tuple[ModelCandidate, ...]: ...


@dataclass(frozen=True, slots=True)
class RecognitionResult:
    model: ModelSpec
    project_id: int
    video_id: int
    video_sha256: str
    input_sha256: str
    track_ids: tuple[int, ...]
    window_start: float
    window_end: float
    policy: ThresholdPolicy
    candidates: tuple[ModelCandidate, ...]

    @property
    def suggestions(self):
        return tuple(c for c in self.candidates if c.score >= self.policy.threshold(c.category_id))

    @property
    def protocol(self):
        return PROTOCOL

    @property
    def eligible_for_training(self):
        # Recognition results are not annotations and never confer approval.
        return False


def frame_usable(frame,window,spec):
    if {t.track_id for t in frame.tracks} != set(window.track_ids):
        return False
    if Modality.CONTEXT_RGB in spec.modalities and frame.context_rgb is None:
        return False
    return all((Modality.RGB not in spec.modalities or t.rgb is not None) and
               (Modality.POSE not in spec.modalities or
                t.pose is not None and t.pose.schema == spec.pose_schema)
               for t in frame.tracks)


def recognize(backend: BehaviourRecognizer, window: RecognitionWindow,
              policy: ThresholdPolicy=ThresholdPolicy()) -> RecognitionResult:
    if not isinstance(window,RecognitionWindow) or not isinstance(policy,ThresholdPolicy):
        raise RecognitionError("Invalid inference request")
    spec=backend.spec
    if not isinstance(spec,ModelSpec) or spec.project_id!=window.project_id:
        raise RecognitionError("Model project mismatch")
    labels={l.category_id:l for l in spec.labels}
    compatible={i:l for i,l in labels.items() if l.target is window.target_kind}
    if not compatible:
        raise RecognitionError("Model does not support this target cardinality")
    if set(dict(policy.overrides))-labels.keys():
        raise RecognitionError("Unknown threshold category")
    usable=tuple(f for f in window.frames if frame_usable(f,window,spec))
    if len(usable)<spec.min_frames:
        raise RecognitionError("Insufficient jointly observed frames with required modalities")
    fingerprint=window.content_sha256
    candidates=backend.predict(window)
    if backend.spec != spec:
        raise RecognitionError("Backend changed model spec during inference")
    typed_tuple(candidates,ModelCandidate,"raw candidates")
    seen=set()
    for c in candidates:
        label=compatible.get(c.category_id)
        if label is None or c.kind not in label.kinds:
            raise RecognitionError("Unsupported candidate label or event kind")
        if not window.start<=c.start<=c.end<=window.end:
            raise RecognitionError("Candidate outside inference window")
        if not any(c.start<=f.timestamp<=c.end for f in usable):
            raise RecognitionError("Candidate lacks usable observed evidence")
        key=(c.category_id,c.start,c.end)
        if key in seen:
            raise RecognitionError("Duplicate candidate")
        seen.add(key)
    ordered=tuple(sorted(candidates,key=lambda c:(c.start,c.end,c.category_id)))
    return RecognitionResult(spec,window.project_id,window.video_id,window.video_sha256,
        fingerprint,window.track_ids,window.start,window.end,policy,ordered)


class RecognizerRegistry:
    """Process-local catalogue; explicit version selection, no implicit replacement."""
    def __init__(self):
        self._models={}

    def register(self,backend: BehaviourRecognizer):
        spec=backend.spec
        if not isinstance(spec,ModelSpec) or not callable(getattr(backend,"predict",None)):
            raise RecognitionError("Invalid backend interface")
        if spec.key in self._models:
            raise RecognitionError("Model version already registered")
        self._models[spec.key]=(spec,backend)
        return spec.key

    def list(self,project_id):
        return tuple(spec for key,(spec,_) in sorted(self._models.items()) if key[0]==project_id)

    def remove(self,key):
        if key not in self._models:
            raise RecognitionError("Unknown model version")
        del self._models[key]

    def predict(self,key,window,policy=ThresholdPolicy()):
        if key not in self._models:
            raise RecognitionError("Unknown model version")
        spec,backend=self._models[key]
        if backend.spec!=spec:
            raise RecognitionError("Registered model spec changed")
        return recognize(backend,window,policy)


def verify_label_catalogue(spec, categories):
    """Check a caller-provided active project catalogue against training-time mapping.

    Callers are responsible for fetching the correct project's current catalogue.
    Does not access a database, lock definitions, or authorize annotation writes.
    """
    from src.annotation import EventCategoryChoice
    if not isinstance(spec,ModelSpec):
        raise RecognitionError("Expected model specification")
    typed_tuple(categories,EventCategoryChoice,"active catalogue")
    current={c.category_id:c for c in categories}
    if len(current)!=len(categories):
        raise RecognitionError("Duplicate catalogue identifiers")
    for label in spec.labels:
        choice=current.get(label.category_id)
        if choice is None or (choice.code,choice.definition_version,choice.operational_profile)!=(
                label.code,label.definition_version,label.operational_profile):
            raise RecognitionError(f"Stale or unavailable label: {label.code}")
