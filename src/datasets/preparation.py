"""Bind manifest samples to bounded RGB/pose extraction, without training authorization."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from math import ceil, floor
from .manifest import DatasetManifest, canonical
from src.behaviour.clip_extraction import ClipPlan, ClipRange, ClipResult, extract_clip


def sample_range(sample, source, *, step=1):
    """Use half-open duration intervals; point events require an exact CFR frame."""
    if (sample.project_id, sample.video_id, sample.video_sha256) != (source.project_id, source.video_id, source.video_sha256):
        raise ValueError('Source mismatch')
    if sample.end > source.duration:
        raise ValueError('Event outside source')
    if sample.start == sample.end:
        first = round(sample.start * source.fps)
        if abs(first/source.fps - sample.start) > 1e-9:
            raise ValueError('Point event not on frame clock')
        last = first
    else:
        first = ceil(sample.start * source.fps)
        last = ceil(sample.end * source.fps)-1
    return ClipRange(first, last, step)


@dataclass(frozen=True, slots=True)
class PreparedSample:
    manifest_sha256: str
    sample_id: str
    category_id: int
    definition_version: int
    clip: ClipResult
    rgb_coverage: float
    pose_coverage: float

    @property
    def sha256(self):
        return sha256(canonical({'schema':1,'manifest':self.manifest_sha256,
            'sample':self.sample_id,'category':self.category_id,'definition':self.definition_version,
            'plan':asdict(self.clip.plan),'pose_spec':None if self.clip.pose_spec is None else asdict(self.clip.pose_spec),
            'window':self.clip.window.content_sha256,'gaps':[asdict(g) for g in self.clip.gaps]})).hexdigest()

    @property
    def eligible_for_training(self):
        return False


def prepare_sample(manifest, sample_id, path, plan, *, pose_extractor=None, require_pose=False):
    """One event per call; retain gaps and positive label only, never infer negatives."""
    if not isinstance(manifest, DatasetManifest) or not isinstance(plan, ClipPlan):
        raise ValueError('Expected manifest and clip plan')
    if type(require_pose) is not bool or (require_pose and pose_extractor is None):
        raise ValueError('Explicit pose backend required')
    sample = next((s for s in manifest.samples if s.sample_id == sample_id), None)
    if sample is None:
        raise ValueError('Unknown sample')
    if tuple(t.track_id for t in plan.tracks) != sample.track_ids:
        raise ValueError('Track mismatch')
    if plan.span != sample_range(sample, plan.source, step=plan.span.step):
        raise ValueError('Plan does not cover requested event interval')
    clip = extract_clip(path, plan, pose_extractor)
    total = len(plan.frames)*len(plan.tracks)
    observations = [t for f in clip.window.frames for t in f.tracks]
    rgb = sum(t.rgb is not None for t in observations)/total
    pose = sum(t.pose is not None for t in observations)/total
    if require_pose and any(not any(t.track_id == track and t.pose is not None for t in observations) for track in sample.track_ids):
        raise ValueError('Missing pose for target track')
    return PreparedSample(manifest.sha256, sample.sample_id, sample.category_id, sample.definition_version, clip, rgb, pose)
