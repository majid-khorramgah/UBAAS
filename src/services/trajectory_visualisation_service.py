"""Bounded same-snapshot, multi-Track visualisation service."""
from dataclasses import dataclass

from sqlalchemy import text

from src.services.exceptions import ValidationError
from src.services.trajectory_calculation_service import TrajectoryCalculationService, MAX_POINTS
from src.trajectory import MotionPolicy, EndpointPolicy
from src.trajectory.visualisation import build_scene, MAX_TRACKS, MAX_SCENE_POINTS
from src.trajectory.models import _integer


@dataclass(frozen=True)
class VisualTrackRequest:
    track_id: int
    source: str = "stored"
    run_id: int | None = None
    tracker_id: int | None = None

    def __post_init__(self):
        _integer(self.track_id,"Track ID",1)
        if self.source not in ("stored","research_box","tracking_observation"):
            raise ValueError("Invalid visualisation source.")
        if self.source=="tracking_observation":
            _integer(self.run_id,"run ID",1)
            _integer(self.tracker_id,"tracker ID")
        elif self.run_id is not None or self.tracker_id is not None:
            raise ValueError("Raw proposal IDs require tracking_observation source.")


class TrajectoryVisualisationService:
    def __init__(self,session_factory):
        if not callable(session_factory):
            raise TypeError("Expected session factory.")
        self._factory=session_factory
        self._calculation=TrajectoryCalculationService(session_factory)

    def load_scene(self,project_id,video_id,requests,*,first_frame=0,last_frame=None,
                   max_points_per_track=MAX_POINTS,endpoint_policy=EndpointPolicy()):
        requests=tuple(requests)
        if not 1<=len(requests)<=MAX_TRACKS or not all(isinstance(r,VisualTrackRequest) for r in requests):
            raise ValidationError(f"Provide 1 to {MAX_TRACKS} visual Track requests.")
        if len({r.track_id for r in requests})!=len(requests):
            raise ValidationError("Duplicate Track request.")
        if not isinstance(endpoint_policy,EndpointPolicy):
            raise ValidationError("Expected EndpointPolicy.")
        with self._factory() as session,session.begin():
            session.connection(execution_options={"isolation_level":"REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            reports=[]
            total=0
            for r in requests:
                report=self._calculation._read_snapshot(session,project_id,video_id,r.track_id,r.source,
                    first_frame=first_frame,last_frame=last_frame,max_points=max_points_per_track,
                    policy=MotionPolicy(),run_id=r.run_id,tracker_id=r.tracker_id)
                total+=len(report.points)
                if total>MAX_SCENE_POINTS:
                    raise ValidationError("Scene point limit exceeded; shorten the frame window.")
                reports.append(report)
            try:
                return build_scene(reports,endpoint_policy=endpoint_policy)
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
