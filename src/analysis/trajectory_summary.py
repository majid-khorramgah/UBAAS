"""Read-only trajectory summaries; no inferred identities or physical crossings."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from math import hypot, fsum, atan2, degrees, isfinite
from src.datasets.manifest import canonical, positive, digest
from src.trajectory import (TrajectoryPointData, EndpointScope, EndpointPolicy,
                            analyze_endpoints, CalibrationSpec, fit_calibration)
from src.trajectory.calibration import OutsideCalibration

@dataclass(frozen=True, slots=True)
class ContactReview:
    track_id: int
    revision: int
    source_sha256: str
    reviewer: str
    reason: str
    confirmed: bool
    contacts: tuple[tuple[int, float, float], ...]

@dataclass(frozen=True, slots=True)
class MovementSummary:
    unit: str
    coordinate_frame: str
    measured_pairs: int
    elapsed_seconds: float
    distance: float | None
    mean_speed: float | None
    displacement: float | None
    direction_degrees: float | None
    straightness: float | None

@dataclass(frozen=True, slots=True)
class TrajectorySummary:
    project_id: int
    video_id: int
    video_sha256: str
    track_id: int
    revision: int
    source_sha256: str
    endpoints: object
    observation_span: float | None
    image: MovementSummary
    metric: MovementSummary | None
    calibration_sha256: str | None
    review_sha256: str | None
    def to_json(self):
        return canonical({'schema_version': 1, **asdict(self)})
    @property
    def sha256(self):
        return sha256(self.to_json()).hexdigest()


def _summary(points, coords, unit, frame):
    pairs = [(a,b,coords[a.frame_number],coords[b.frame_number])
             for a,b in zip(points,points[1:]) if b.frame_number-a.frame_number==1
             and a.frame_number in coords and b.frame_number in coords]
    elapsed=fsum(b.timestamp-a.timestamp for a,b,_,_ in pairs)
    distance=fsum(hypot(q[0]-p[0],q[1]-p[1]) for _,_,p,q in pairs) if pairs else None
    speed=distance/elapsed if pairs else None
    displacement=direction=straightness=None
    # Endpoint displacement and straightness require complete contiguous evidence.
    if pairs and len(pairs)==len(points)-1:
        p,q=pairs[0][2],pairs[-1][3]
        dx,dy=q[0]-p[0],q[1]-p[1]
        displacement=hypot(dx,dy)
        direction=degrees(atan2(dy,dx))%360 if displacement else None
        straightness=min(1.,displacement/distance) if distance else None
    if any(v is not None and not isfinite(v) for v in (distance,speed,displacement,direction,straightness)):
        raise ValueError('Nonfinite movement statistic')
    return MovementSummary(unit,frame,len(pairs),elapsed,distance,speed,displacement,direction,straightness)


def summarize_trajectory(points, *, project_id, video_id, video_sha256, track_id, revision,
                         scope, policy=EndpointPolicy(), first_frame=0,last_frame=None,
                         calibration=None, review=None):
    for value in (project_id,video_id,track_id,revision): positive(value)
    digest(video_sha256)
    if type(points) is not tuple or len(points)>100000:
        raise ValueError('Expected bounded tuple of points')
    endpoints=analyze_endpoints(points,scope=scope,policy=policy,first_frame=first_frame,last_frame=last_frame)
    source=sha256(canonical(dict(project_id=project_id,video_id=video_id,video_sha256=video_sha256,
        track_id=track_id,revision=revision,scope=asdict(scope),points=[asdict(p) for p in points],
        first_frame=first_frame,last_frame=last_frame))).hexdigest()
    image=_summary(points,{p.frame_number:(p.x,p.y) for p in points},'px','image XY (y down)')
    metric=cal_hash=review_hash=None
    if (calibration is None)!=(review is None):
        raise ValueError('Calibration and reviewed contacts required together')
    if calibration is not None:
        if not isinstance(calibration,CalibrationSpec) or not isinstance(review,ContactReview):
            raise TypeError('Invalid calibration or review')
        if (calibration.project_id,calibration.video_id,calibration.width,calibration.height)!=(project_id,video_id,scope.width,scope.height) or calibration.last_frame/scope.fps>=scope.duration:
            raise ValueError('Calibration scope mismatch')
        if (review.track_id,review.revision,review.source_sha256)!=(track_id,revision,source) or review.confirmed is not True:
            raise ValueError('Stale or unconfirmed contact review')
        if any(not isinstance(s,str) or not s.strip() or len(s)>500 or '\0' in s for s in (review.reviewer,review.reason)):
            raise ValueError('Review metadata required')
        if type(review.contacts) is not tuple or len(review.contacts)>len(points):
            raise ValueError('Invalid contacts')
        fitted=fit_calibration(calibration)
        known={p.frame_number for p in points}; seen=set(); coords={}
        for contact in review.contacts:
            if type(contact) is not tuple or len(contact)!=3: raise ValueError('Invalid contact')
            f,x,y=contact
            if type(f) is not int or f not in known or f in seen: raise ValueError('Unknown or duplicate contact')
            seen.add(f)
            if any(type(v) not in (int,float) or not isfinite(v) or not 0<=v<=limit for v,limit in ((x,scope.width),(y,scope.height))):
                raise ValueError('Invalid contact coordinate')
            if calibration.first_frame<=f<=calibration.last_frame:
                try: coords[f]=fitted.project(x,y)
                except OutsideCalibration: pass
        metric=_summary(points,coords,'m',calibration.coordinate_frame)
        cal_hash=calibration.fingerprint
        review_hash=sha256(canonical(asdict(review))).hexdigest()
    return TrajectorySummary(project_id,video_id,video_sha256,track_id,revision,source,endpoints,
        points[-1].timestamp-points[0].timestamp if points else None,image,metric,cal_hash,review_hash)
