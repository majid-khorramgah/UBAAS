"""Bounded subject-centred decoding from explicit researcher geometry.

Uses nominal CFR frame indices, never interpolates boxes or assigns identities.
Pixels are retained only in the returned immutable recognition window.
"""
from dataclasses import dataclass
from math import floor, ceil
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

import cv2
import numpy as np

from .contracts import (RecognitionError, RGBCrop, Pose, FrameSample, TrackSample,
    RecognitionWindow, positive, number, unit, string, digest, typed_tuple)

MAX_SAMPLES = 256
MAX_TRACKS = 16
MAX_SOURCE_INDEX = 1_000_000
MAX_SOURCE_PIXELS = 4096 * 4096
MAX_CROP_SIDE = 1024
MAX_OUTPUT_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ClipRange:
    first: int
    last: int
    step: int = 1

    def __post_init__(self):
        if (type(self.first) is not int or type(self.last) is not int
                or not 0 <= self.first <= self.last <= MAX_SOURCE_INDEX):
            raise RecognitionError("Invalid source frame range")
        positive(self.step,"Sampling step")
        if (self.last-self.first)//self.step+1 > MAX_SAMPLES:
            raise RecognitionError("Too many sampled frames; split the request")

    @property
    def indices(self):
        return tuple(range(self.first,self.last+1,self.step))


@dataclass(frozen=True, slots=True)
class ClipSource:
    project_id: int
    video_id: int
    video_sha256: str
    fps: float
    width: int
    height: int
    duration: float
    confirmed_cfr: bool

    def __post_init__(self):
        for value,label in ((self.project_id,"Project"),(self.video_id,"Video"),
                            (self.width,"Width"),(self.height,"Height")):
            positive(value,label)
        digest(self.video_sha256,"Expected original video hash")
        number(self.fps,"FPS");number(self.duration,"Duration")
        if not (0 < self.fps <= 1000 and self.duration > 0) or self.confirmed_cfr is not True:
            raise RecognitionError("Positive metadata and explicit constant-frame-rate confirmation required")
        if self.width*self.height > MAX_SOURCE_PIXELS:
            raise RecognitionError("Source frame exceeds pixel limit")


@dataclass(frozen=True, slots=True)
class TrackRevision:
    track_id: int
    revision: int

    def __post_init__(self):
        positive(self.track_id,"Track")
        positive(self.revision,"Track revision")


@dataclass(frozen=True, slots=True)
class BoxEvidence:
    box_id: int
    revision: int
    coordinates: tuple[float,float,float,float]

    def __post_init__(self):
        positive(self.box_id,"Research box")
        positive(self.revision,"Box revision")
        if not isinstance(self.coordinates,tuple) or len(self.coordinates)!=4:
            raise RecognitionError("Expected XYXY pixel coordinates")
        for value in self.coordinates:
            number(value,"Coordinate")
        x0,y0,x1,y1=self.coordinates
        if not (0<=x0<x1 and 0<=y0<y1):
            raise RecognitionError("Invalid research geometry")


@dataclass(frozen=True, slots=True)
class TrackFramePlan:
    track_id: int
    box: BoxEvidence | None = None
    gap: str | None = None

    def __post_init__(self):
        positive(self.track_id,"Track")
        if self.box is None:
            if self.gap not in ("missing_box","deleted_box","outside_track","fully_occluded",
                                "lost","unknown_visibility","partially_occluded","uncertain_identity"):
                raise RecognitionError("Missing geometry must have an explicit gap reason")
        elif not isinstance(self.box,BoxEvidence) or self.gap is not None:
            raise RecognitionError("Invalid geometry/gap combination")


@dataclass(frozen=True, slots=True)
class PlannedFrame:
    frame_index: int
    tracks: tuple[TrackFramePlan,...]

    def __post_init__(self):
        if type(self.frame_index) is not int or self.frame_index<0:
            raise RecognitionError("Invalid frame")
        typed_tuple(self.tracks,TrackFramePlan,"planned tracks",nonempty=True)


@dataclass(frozen=True, slots=True)
class ClipPolicy:
    max_crop_side: int = 224
    min_crop_side: int = 4
    include_context: bool = False
    include_partially_occluded: bool = False
    min_joint_score: float = .25
    max_output_bytes: int = MAX_OUTPUT_BYTES

    def __post_init__(self):
        positive(self.max_crop_side,"Maximum crop side")
        positive(self.min_crop_side,"Minimum crop side")
        positive(self.max_output_bytes,"Memory limit")
        if not self.min_crop_side<=self.max_crop_side<=MAX_CROP_SIDE or self.max_output_bytes>MAX_OUTPUT_BYTES:
            raise RecognitionError("Invalid crop or output limits")
        if type(self.include_context) is not bool or type(self.include_partially_occluded) is not bool:
            raise RecognitionError("Expected explicit extraction flags")
        unit(self.min_joint_score,"Joint threshold")


@dataclass(frozen=True, slots=True)
class ClipPlan:
    source: ClipSource
    span: ClipRange
    tracks: tuple[TrackRevision,...]
    frames: tuple[PlannedFrame,...]
    policy: ClipPolicy = ClipPolicy()

    def __post_init__(self):
        if not isinstance(self.source,ClipSource) or not isinstance(self.span,ClipRange) or not isinstance(self.policy,ClipPolicy):
            raise RecognitionError("Invalid clip plan")
        typed_tuple(self.tracks,TrackRevision,"track revisions",nonempty=True)
        typed_tuple(self.frames,PlannedFrame,"planned frames",nonempty=True)
        track_ids=tuple(t.track_id for t in self.tracks)
        if track_ids!=tuple(sorted(set(track_ids))) or len(track_ids)>MAX_TRACKS:
            raise RecognitionError("Track list must be bounded, sorted and unique")
        if tuple(f.frame_index for f in self.frames)!=self.span.indices:
            raise RecognitionError("Plan must include every sampled frame")
        if self.span.last/self.source.fps>=self.source.duration:
            raise RecognitionError("Requested range exceeds video duration")
        for f in self.frames:
            if tuple(t.track_id for t in f.tracks)!=track_ids:
                raise RecognitionError("Each frame must explicitly describe every target")
            for t in f.tracks:
                if t.box is not None:
                    _,_,x1,y1=t.box.coordinates
                    if x1>self.source.width or y1>self.source.height:
                        raise RecognitionError("Research box outside source dimensions")


@dataclass(frozen=True, slots=True)
class PoseExtractorSpec:
    model_id: str
    version: str
    schema: str
    joint_count: int
    weights_sha256: str | None = None

    def __post_init__(self):
        for value in (self.model_id,self.version,self.schema):
            string(value,"Pose identity")
        positive(self.joint_count,"Joint count")
        if self.joint_count>256:
            raise RecognitionError("Joint count exceeds limit")
        if self.weights_sha256 is not None:
            digest(self.weights_sha256,"Weights hash")


class PoseExtractor(Protocol):
    @property
    def spec(self) -> PoseExtractorSpec: ...
    def extract(self,crop: RGBCrop) -> Pose | None: ...


@dataclass(frozen=True, slots=True)
class ClipGap:
    frame_index: int
    track_id: int
    reason: str


@dataclass(frozen=True, slots=True)
class ClipResult:
    plan: ClipPlan
    window: RecognitionWindow
    pose_spec: PoseExtractorSpec | None
    gaps: tuple[ClipGap,...]
    stored_pixel_bytes: int


def _pixel_box(coordinates):
    x0,y0,x1,y1=coordinates
    return floor(x0),floor(y0),ceil(x1),ceil(y1)


def _crop(image,bounds,policy):
    x0,y0,x1,y1=bounds
    pixels=image[y0:y1,x0:x1]
    h,w=pixels.shape[:2]
    if min(h,w)<policy.min_crop_side:
        return None
    scale=min(1.,policy.max_crop_side/max(h,w))
    if scale<1.:
        pixels=cv2.resize(pixels,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
    h,w=pixels.shape[:2]
    return RGBCrop(w,h,cv2.cvtColor(pixels,cv2.COLOR_BGR2RGB).tobytes())


def _pose(extractor,spec,crop,policy):
    if extractor is None:
        return None
    output=extractor.extract(crop)
    if extractor.spec!=spec:
        raise RecognitionError("Pose backend version changed during extraction")
    if output is None:
        return None
    if not isinstance(output,Pose) or output.schema!=spec.schema or len(output.points)!=spec.joint_count:
        raise RecognitionError("Pose backend returned incompatible schema or joint count")
    points=tuple(p if p is not None and p.score>=policy.min_joint_score else None for p in output.points)
    return Pose(spec.schema,points) if any(p is not None for p in points) else None


def extract_clip(path: str | Path, plan: ClipPlan, pose_extractor: PoseExtractor | None=None) -> ClipResult:
    """Sequential decode + original hash verification; no database or file writes."""
    from src.services._tracking_comparison_frames import VerifiedVideoFrames
    if not isinstance(plan,ClipPlan):
        raise RecognitionError("Expected validated clip plan")
    spec=None if pose_extractor is None else pose_extractor.spec
    if pose_extractor is not None and (not isinstance(spec,PoseExtractorSpec) or not callable(getattr(pose_extractor,"extract",None))):
        raise RecognitionError("Invalid pose backend")
    source=plan.source
    frames=[];gaps=[];total=0
    def account(crop):
        nonlocal total
        if crop is not None:
            total+=len(crop.pixels)
            if total>plan.policy.max_output_bytes:
                raise RecognitionError("Clip exceeds pixel memory limit; split the window")
    with VerifiedVideoFrames(path,source.video_sha256,source.fps,plan.span.indices[-1]) as decoder:
        for f in plan.frames:
            timestamp=f.frame_index/source.fps
            frame=decoder.read(SimpleNamespace(frame_index=f.frame_index,timestamp=timestamp,
                frame_width=source.width,frame_height=source.height))
            image=frame.image
            if image.dtype!=np.uint8 or image.shape!=(source.height,source.width,3):
                raise RecognitionError("Expected original uint8 BGR frame")
            samples=[];bounds=[]
            for t in f.tracks:
                if t.box is None:
                    gaps.append(ClipGap(f.frame_index,t.track_id,t.gap));continue
                region=_pixel_box(t.box.coordinates)
                crop=_crop(image,region,plan.policy)
                if crop is None:
                    gaps.append(ClipGap(f.frame_index,t.track_id,"small_crop"));continue
                account(crop)
                pose=_pose(pose_extractor,spec,crop,plan.policy)
                if pose_extractor is not None and pose is None:
                    gaps.append(ClipGap(f.frame_index,t.track_id,"pose_missing"))
                x0,y0,x1,y1=t.box.coordinates
                samples.append(TrackSample(t.track_id,(x0/source.width,y0/source.height,x1/source.width,y1/source.height),crop,pose))
                bounds.append(region)
            context=None
            if plan.policy.include_context and len(bounds)>=2:
                union=(min(b[0] for b in bounds),min(b[1] for b in bounds),max(b[2] for b in bounds),max(b[3] for b in bounds))
                context=_crop(image,union,plan.policy);account(context)
            frames.append(FrameSample(f.frame_index,timestamp,tuple(samples),context))
    window=RecognitionWindow(source.project_id,source.video_id,source.video_sha256,
        tuple(t.track_id for t in plan.tracks),plan.span.first/source.fps,plan.span.last/source.fps,tuple(frames))
    return ClipResult(plan,window,spec,tuple(gaps),total)
