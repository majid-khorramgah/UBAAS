"""Model-independent, immutable recognition input and output contracts.

Coordinates are normalized (x0,y0,x1,y1) in the source image for boxes,
and normalized within the subject crop for keypoints. No identity assignment.
"""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from math import isfinite
import re

from src.annotation.domain import EventKind
from src.annotation.operational import RULES, operational_rule
from src.annotation.ethogram import token

PROTOCOL = "ubaas-behaviour-recognition-v1"


class RecognitionError(ValueError):
    """Invalid or incompatible recognition data."""


def positive(value, name):
    if type(value) is not int or value < 1:
        raise RecognitionError(f"{name} must be a positive integer")


def number(value, name):
    try:
        valid = type(value) in (float, int) and isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise RecognitionError(f"{name} must be a finite number")


def unit(value, name):
    number(value, name)
    if not 0 <= value <= 1:
        raise RecognitionError(f"{name} outside [0, 1]")


def string(value, name):
    if not isinstance(value, str) or not value.strip() or "\x00" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise RecognitionError(f"{name} must be nonempty valid text")


def digest(value, name):
    if not isinstance(value, str) or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise RecognitionError(f"{name} must be a lowercase SHA-256 digest")


def typed_tuple(items, cls, name, *, nonempty=False):
    if not isinstance(items, tuple) or (nonempty and not items) or any(not isinstance(x, cls) for x in items):
        raise RecognitionError(f"Invalid {name} tuple")


def ids(items, name):
    if not isinstance(items, tuple) or not items:
        raise RecognitionError(f"{name} must be a nonempty tuple")
    for value in items:
        positive(value, name)
    if tuple(sorted(set(items))) != items:
        raise RecognitionError(f"{name} must be sorted and unique")


def interval(start, end):
    number(start, "Start")
    number(end, "End")
    if not 0 <= start <= end:
        raise RecognitionError("Invalid interval")


class Modality(str, Enum):
    BOX = "box"
    RGB = "rgb"
    POSE = "pose"
    CONTEXT_RGB = "context_rgb"


class TargetKind(str, Enum):
    INDIVIDUAL = "individual"
    MULTI_TRACK = "multi_track"


@dataclass(frozen=True, slots=True)
class RGBCrop:
    """Immutable contiguous RGB uint8 rows, with no EXIF or external file paths."""
    width: int
    height: int
    pixels: bytes

    def __post_init__(self):
        positive(self.width, "Width")
        positive(self.height, "Height")
        if type(self.pixels) is not bytes or len(self.pixels) != self.width * self.height * 3:
            raise RecognitionError("Expected packed RGB bytes")

    def fingerprint(self):
        return [self.width, self.height, sha256(self.pixels).hexdigest()]


@dataclass(frozen=True, slots=True)
class Keypoint:
    x: float
    y: float
    score: float

    def __post_init__(self):
        unit(self.x, "Keypoint x")
        unit(self.y, "Keypoint y")
        unit(self.score, "Keypoint score")


@dataclass(frozen=True, slots=True)
class Pose:
    schema: str
    points: tuple[Keypoint | None, ...]

    def __post_init__(self):
        string(self.schema, "Pose schema")
        if not isinstance(self.points, tuple) or not self.points or any(
                p is not None and not isinstance(p, Keypoint) for p in self.points):
            raise RecognitionError("Expected indexed pose points; None represents a missing joint")
        if all(p is None for p in self.points):
            raise RecognitionError("Use absent pose for an entirely missing pose")


@dataclass(frozen=True, slots=True)
class TrackSample:
    track_id: int
    box: tuple[float, float, float, float]
    rgb: RGBCrop | None = None
    pose: Pose | None = None

    def __post_init__(self):
        positive(self.track_id, "Track ID")
        if not isinstance(self.box, tuple) or len(self.box) != 4:
            raise RecognitionError("Expected normalized xyxy box")
        for coordinate in self.box:
            unit(coordinate, "Box coordinate")
        x0, y0, x1, y1 = self.box
        if not (x0 < x1 and y0 < y1):
            raise RecognitionError("Box must have positive area")
        if self.rgb is not None and not isinstance(self.rgb, RGBCrop):
            raise RecognitionError("Invalid crop")
        if self.pose is not None and not isinstance(self.pose, Pose):
            raise RecognitionError("Invalid pose")

    def record(self):
        return [self.track_id, self.box, None if self.rgb is None else self.rgb.fingerprint(),
                None if self.pose is None else [self.pose.schema,
                  [None if p is None else [p.x,p.y,p.score] for p in self.pose.points]]]


@dataclass(frozen=True, slots=True)
class FrameSample:
    frame_index: int
    timestamp: float
    tracks: tuple[TrackSample, ...] = ()
    context_rgb: RGBCrop | None = None

    def __post_init__(self):
        if type(self.frame_index) is not int or self.frame_index < 0:
            raise RecognitionError("Invalid source frame index")
        interval(self.timestamp, self.timestamp)
        typed_tuple(self.tracks, TrackSample, "tracks")
        track_ids = tuple(t.track_id for t in self.tracks)
        if track_ids != tuple(sorted(set(track_ids))):
            raise RecognitionError("Frame tracks must be sorted and unique")
        if self.context_rgb is not None and not isinstance(self.context_rgb, RGBCrop):
            raise RecognitionError("Invalid context image")


@dataclass(frozen=True, slots=True)
class RecognitionWindow:
    project_id: int
    video_id: int
    video_sha256: str
    track_ids: tuple[int, ...]
    start: float
    end: float
    frames: tuple[FrameSample, ...]

    def __post_init__(self):
        positive(self.project_id, "Project ID")
        positive(self.video_id, "Video ID")
        digest(self.video_sha256, "Video hash")
        ids(self.track_ids, "Target track IDs")
        interval(self.start,self.end)
        typed_tuple(self.frames, FrameSample, "frames", nonempty=True)
        for f in self.frames:
            if not self.start <= f.timestamp <= self.end:
                raise RecognitionError("Frame outside window")
            if not set(t.track_id for t in f.tracks).issubset(self.track_ids):
                raise RecognitionError("Observation outside target tracks")
        if any(a.frame_index >= b.frame_index or a.timestamp >= b.timestamp for a,b in zip(self.frames,self.frames[1:])):
            raise RecognitionError("Frames and timestamps must increase strictly")
        if set(self.track_ids) != {t.track_id for f in self.frames for t in f.tracks}:
            raise RecognitionError("Each requested track requires an observation")

    @property
    def target_kind(self):
        return TargetKind.INDIVIDUAL if len(self.track_ids)==1 else TargetKind.MULTI_TRACK

    @property
    def content_sha256(self):
        payload = [PROTOCOL, self.project_id, self.video_id,self.video_sha256, self.track_ids,self.start,self.end,
                   [[f.frame_index,f.timestamp,[t.record() for t in f.tracks],
                     None if f.context_rgb is None else f.context_rgb.fingerprint()] for f in self.frames]]
        return sha256(json.dumps(payload,separators=(",",":"),allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class BehaviourLabel:
    category_id: int
    code: str
    definition_version: int
    target: TargetKind
    kinds: tuple[EventKind, ...] = (EventKind.INSTANTANEOUS,EventKind.DURATION)
    operational_profile: str | None = None

    def __post_init__(self):
        positive(self.category_id,"Category ID")
        positive(self.definition_version,"Definition version")
        try:
            token(self.code,"Label code")
        except ValueError as exc:
            raise RecognitionError(str(exc)) from exc
        if not isinstance(self.target,TargetKind):
            raise RecognitionError("Invalid target kind")
        typed_tuple(self.kinds,EventKind,"event kinds",nonempty=True)
        if len(set(self.kinds)) != len(self.kinds):
            raise RecognitionError("Duplicate event kind")
        reserved = next((r for r in RULES if r.code == self.code), None)
        if reserved is not None and self.operational_profile != reserved.profile.value:
            raise RecognitionError("Canonical SOCIAL/GROUP labels require their operational profile")
        if self.operational_profile is not None:
            try:
                rule=operational_rule(self.operational_profile)
            except ValueError as exc:
                raise RecognitionError(str(exc)) from exc
            if (self.code!=rule.code or self.target is not TargetKind.MULTI_TRACK
                    or rule.duration_required and self.kinds!=(EventKind.DURATION,)):
                raise RecognitionError("Incompatible operational label")


@dataclass(frozen=True, slots=True)
class ModelSpec:
    project_id: int
    model_id: str
    version: str
    backend: str
    labels: tuple[BehaviourLabel, ...]
    modalities: tuple[Modality, ...] = (Modality.BOX,)
    min_frames: int = 1
    weights_sha256: str | None = None
    pose_schema: str | None = None

    def __post_init__(self):
        positive(self.project_id,"Project ID")
        for name in ("model_id","version","backend"):
            string(getattr(self,name),name)
        typed_tuple(self.labels,BehaviourLabel,"labels",nonempty=True)
        for attr in ("category_id","code"):
            if len({getattr(l,attr) for l in self.labels}) != len(self.labels):
                raise RecognitionError("Duplicate label mapping")
        typed_tuple(self.modalities,Modality,"modalities",nonempty=True)
        if len(set(self.modalities)) != len(self.modalities):
            raise RecognitionError("Duplicate modality")
        positive(self.min_frames,"Minimum frames")
        if self.weights_sha256 is not None:
            digest(self.weights_sha256,"Weights hash")
        if Modality.POSE in self.modalities:
            string(self.pose_schema,"Required pose schema")
        elif self.pose_schema is not None:
            raise RecognitionError("Pose schema without pose modality")

    @property
    def key(self):
        return self.project_id,self.model_id,self.version


@dataclass(frozen=True, slots=True)
class ModelCandidate:
    """One raw candidate score, independent of all other labels."""
    category_id: int
    start: float
    end: float
    score: float

    def __post_init__(self):
        positive(self.category_id,"Category ID")
        interval(self.start,self.end)
        unit(self.score,"Model score")

    @property
    def kind(self):
        return EventKind.INSTANTANEOUS if self.start==self.end else EventKind.DURATION


@dataclass(frozen=True, slots=True)
class ThresholdPolicy:
    default: float = .5
    overrides: tuple[tuple[int,float], ...] = ()

    def __post_init__(self):
        unit(self.default,"Default threshold")
        if not isinstance(self.overrides,tuple):
            raise RecognitionError("Threshold overrides must be immutable")
        seen=set()
        for pair in self.overrides:
            if not isinstance(pair,tuple) or len(pair)!=2:
                raise RecognitionError("Expected category/threshold pair")
            cat,value=pair
            positive(cat,"Category ID")
            unit(value,"Threshold")
            if cat in seen:
                raise RecognitionError("Duplicate threshold")
            seen.add(cat)

    def threshold(self,category_id):
        return dict(self.overrides).get(category_id,self.default)
