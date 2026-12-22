"""Read-only calibrated movement estimates based on separately reviewed ground contacts."""
from dataclasses import dataclass
from math import atan2, degrees, hypot, isfinite, fsum

from sqlalchemy import select, text

from src.database.models import BoundingBoxRevision, TrackingObservationRecord
from src.services.exceptions import ValidationError
from src.services.track_edit_service import _approval
from src.services.trajectory_calculation_service import TrajectoryCalculationService, MAX_POINTS
from src.trajectory import MotionPolicy
from src.trajectory.models import _integer, _number
from src.trajectory.calibration import CalibrationSpec, FittedCalibration, fit_calibration, OutsideCalibration


@dataclass(frozen=True)
class GroundContact:
    frame_number: int
    x: float
    y: float

    def __post_init__(self):
        _integer(self.frame_number,"frame_number")
        for f in ("x","y"):
            object.__setattr__(self,f,_number(getattr(self,f),f))


@dataclass(frozen=True)
class GroundContactProposal:
    frame_number: int
    candidate: GroundContact | None
    basis: str


@dataclass(frozen=True)
class GroundContactReview:
    project_id: int
    video_id: int
    track_id: int
    track_revision: int
    contacts: tuple[GroundContact,...]
    confirmed: bool
    reviewer_id: str
    reason: str

    def __post_init__(self):
        for f in ("project_id","video_id","track_id","track_revision"):
            _integer(getattr(self,f),f,1)
        actor,reason=_approval(self.confirmed,self.reviewer_id,self.reason)
        object.__setattr__(self,"reviewer_id",actor)
        object.__setattr__(self,"reason",reason)
        if not isinstance(self.contacts,(tuple,list)) or len(self.contacts)>MAX_POINTS or not all(
                isinstance(c,GroundContact) for c in self.contacts):
            raise ValueError("Invalid ground contacts.")
        contacts=tuple(sorted(self.contacts,key=lambda c:c.frame_number))
        if len({c.frame_number for c in contacts})!=len(contacts):
            raise ValueError("Duplicate ground-contact frame.")
        object.__setattr__(self,"contacts",contacts)


@dataclass(frozen=True)
class GroundContactPreview:
    image_report: object
    proposals: tuple[GroundContactProposal,...]


@dataclass(frozen=True)
class ProjectedPoint:
    frame_number: int
    status: str
    contact: GroundContact | None
    ground_x_m: float | None = None
    ground_y_m: float | None = None


@dataclass(frozen=True)
class MetricSegment:
    start_frame: int
    end_frame: int
    status: str
    elapsed_seconds: float
    distance_m: float | None = None
    speed_m_per_second: float | None = None
    direction_degrees: float | None = None


@dataclass(frozen=True)
class CalibratedMovementReport:
    image_report: object
    calibration: FittedCalibration | None
    calibration_sha256: str | None
    ground_review: GroundContactReview | None
    points: tuple[ProjectedPoint,...]
    segments: tuple[MetricSegment,...]
    measured_segments: int
    observed_distance_m: float | None
    measured_elapsed_seconds: float
    mean_measured_speed_m_per_second: float | None
    measured_segment_fraction: float | None
    stationary_threshold_m: float


def _report(image, spec, review, threshold):
    try:
        threshold=_number(threshold,"stationary_threshold_m")
        if spec is not None and not isinstance(spec,CalibrationSpec):
            raise ValueError("Expected CalibrationSpec.")
        if review is not None and not isinstance(review,GroundContactReview):
            raise ValueError("Expected GroundContactReview.")
        if spec is not None:
            if (spec.project_id,spec.video_id,spec.width,spec.height)!=(
                    image.project_id,image.video_id,image.scope.width,image.scope.height):
                raise ValueError("Calibration scope or original dimensions mismatch.")
            if spec.last_frame/image.scope.fps>=image.scope.duration:
                raise ValueError("Calibration interval exceeds video duration.")
            fitted=fit_calibration(spec)
        else:
            fitted=None
        if review is not None:
            if (review.project_id,review.video_id,review.track_id,review.track_revision)!=(
                    image.project_id,image.video_id,image.track_id,image.track_revision):
                raise ValueError("Stale or mismatched ground-contact review.")
            contacts={c.frame_number:c for c in review.contacts}
            if set(contacts)-{p.frame_number for p in image.points}:
                raise ValueError("Ground contact does not match an active point in the requested window.")
            if any(c.x>image.scope.width or c.y>image.scope.height for c in contacts.values()):
                raise ValueError("Ground contact outside original image.")
        else:
            contacts={}
        projected=[]
        for p in image.points:
            c=contacts.get(p.frame_number)
            status=("uncalibrated" if fitted is None else
                    "outside_calibration_interval" if not spec.first_frame<=p.frame_number<=spec.last_frame else
                    "unreviewed_ground_contact" if c is None else "projected")
            if status=="projected":
                try:
                    x,y=fitted.project(c.x,c.y)
                except OutsideCalibration:
                    status="outside_calibrated_region"
                else:
                    projected.append(ProjectedPoint(p.frame_number,status,c,x,y))
                    continue
            projected.append(ProjectedPoint(p.frame_number,status,c))
        segments=[]
        for a,b,seg in zip(projected,projected[1:],image.segments):
            base=(seg.start_frame,seg.end_frame)
            if seg.status=="gap":
                status="gap"
            elif a.status!="projected" or b.status!="projected":
                status="unavailable"
            else:
                dx,dy=b.ground_x_m-a.ground_x_m,b.ground_y_m-a.ground_y_m
                distance=hypot(dx,dy)
                speed=distance/seg.elapsed_seconds
                if not isfinite(speed):
                    raise ValueError("Metric speed exceeds numeric range.")
                stationary=distance<=threshold
                angle=None if stationary else degrees(atan2(dy,dx))%360
                if angle==360: angle=0.
                segments.append(MetricSegment(*base,"stationary" if stationary else "moving",
                    seg.elapsed_seconds,distance,speed,angle))
                continue
            segments.append(MetricSegment(*base,status,seg.elapsed_seconds))
        measured=[s for s in segments if s.distance_m is not None]
        total=fsum(s.distance_m for s in measured) if measured else None
        elapsed=fsum(s.elapsed_seconds for s in measured)
        return CalibratedMovementReport(image,fitted,spec.fingerprint if spec else None,review,
            tuple(projected),tuple(segments),len(measured),total,elapsed,
            total/elapsed if measured else None,len(measured)/len(segments) if segments else None,threshold)
    except (ValueError,TypeError,OverflowError) as exc:
        raise ValidationError(str(exc)) from exc


class CalibratedMovementService:
    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("Expected session factory.")
        self._factory=session_factory
        self._calc=TrajectoryCalculationService(session_factory)

    def analyze_stored(self,project_id,video_id,track_id,*,calibration=None,ground_review=None,
                       first_frame=0,last_frame=None,max_points=MAX_POINTS,policy=MotionPolicy(),
                       stationary_threshold_m=0.):
        image=self._calc.analyze_stored(project_id,video_id,track_id,first_frame=first_frame,
            last_frame=last_frame,max_points=max_points,policy=policy)
        return _report(image,calibration,ground_review,stationary_threshold_m)

    def preview_ground_contacts(self,project_id,video_id,track_id,*,first_frame=0,last_frame=None,
                                max_points=MAX_POINTS,policy=MotionPolicy()):
        """Box bottom-centres are only proposals; manual centres are never assumed feet."""
        with self._factory() as session,session.begin():
            session.connection(execution_options={"isolation_level":"REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            image=self._calc._read_snapshot(session,project_id,video_id,track_id,"stored",
                first_frame=first_frame,last_frame=last_frame,max_points=max_points,policy=policy)
            box_ids=[p.box_revision_id for p in image.points if p.box_revision_id is not None]
            obs_ids=[p.observation_id for p in image.points if p.observation_id is not None]
            boxes={r.id:r for r in session.scalars(select(BoundingBoxRevision).where(BoundingBoxRevision.id.in_(box_ids)))}
            observations={r.id:r for r in session.scalars(select(TrackingObservationRecord).where(TrackingObservationRecord.id.in_(obs_ids)))}
            proposals=[]
            for point in image.points:
                row=boxes.get(point.box_revision_id) if point.source=="research_box" else observations.get(point.observation_id)
                contact=None
                if row is not None and all(getattr(row,f) is not None for f in ("x1","x2","y1","y2")):
                    try:
                        x1,y1,x2,y2=(_number(getattr(row,f),f) for f in ("x1","y1","x2","y2"))
                        if x1<x2<=image.scope.width and y1<y2<=image.scope.height:
                            contact=GroundContact(point.frame_number,x1+(x2-x1)/2,y2)
                    except ValueError:
                        pass
                proposals.append(GroundContactProposal(point.frame_number,contact,
                    "box_bottom_centre_proposal" if contact else "manual_review_required"))
            return GroundContactPreview(image,tuple(proposals))
