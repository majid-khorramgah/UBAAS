"""Pluggable behaviour recognition contracts; predictions are proposals only."""
from .contracts import (PROTOCOL, RecognitionError, Modality, TargetKind, RGBCrop,
    Keypoint, Pose, TrackSample, FrameSample, RecognitionWindow, BehaviourLabel,
    ModelSpec, ModelCandidate, ThresholdPolicy)
from .recognition import BehaviourRecognizer, RecognitionResult, RecognizerRegistry, recognize, verify_label_catalogue
