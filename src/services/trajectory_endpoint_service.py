"""Endpoint analysis of the existing consistent trajectory calculation snapshot."""
from dataclasses import dataclass

from src.services.exceptions import ValidationError
from src.services.trajectory_calculation_service import (
    TrajectoryCalculationService, TrajectoryCalculationReport, MAX_POINTS,
)
from src.trajectory import EndpointAnalysis, EndpointPolicy, MotionPolicy, analyze_endpoints


@dataclass(frozen=True)
class TrajectoryEndpointReport:
    project_id: int
    video_id: int
    track_id: int
    track_revision: int
    source: str
    run_id: int | None
    tracker_id: int | None
    analysis: EndpointAnalysis


def endpoints_from_report(report: TrajectoryCalculationReport, *,
                          policy: EndpointPolicy = EndpointPolicy()) -> TrajectoryEndpointReport:
    """Use metadata captured in the same DB snapshot as the trajectory points."""
    if not isinstance(report, TrajectoryCalculationReport):
        raise TypeError("Expected TrajectoryCalculationReport.")
    if report.scope is None:
        raise ValidationError("Report lacks video/Track metadata; recalculate before analyzing endpoints.")
    if not isinstance(policy, EndpointPolicy):
        raise ValidationError("Expected EndpointPolicy.")
    try:
        analysis = analyze_endpoints(report.points, scope=report.scope, policy=policy,
                                     first_frame=report.first_frame, last_frame=report.last_frame)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return TrajectoryEndpointReport(report.project_id, report.video_id, report.track_id,
                                    report.track_revision, report.source, report.run_id,
                                    report.tracker_id, analysis)


class TrajectoryEndpointService:
    """Read-only endpoint reports; delegates source checks to phase 11.2."""
    def __init__(self, session_factory):
        self._calculation = TrajectoryCalculationService(session_factory)

    def preview_boxes(self, project_id, video_id, track_id, *, first_frame=0,
                      last_frame=None, max_points=MAX_POINTS, policy=EndpointPolicy()):
        return endpoints_from_report(self._calculation.preview_boxes(
            project_id, video_id, track_id, first_frame=first_frame, last_frame=last_frame,
            max_points=max_points, policy=MotionPolicy()), policy=policy)

    def preview_tracking(self, project_id, video_id, track_id, *, run_id, tracker_id,
                         first_frame=0,last_frame=None,max_points=MAX_POINTS,policy=EndpointPolicy()):
        return endpoints_from_report(self._calculation.preview_tracking(
            project_id, video_id, track_id, run_id=run_id, tracker_id=tracker_id,
            first_frame=first_frame, last_frame=last_frame, max_points=max_points,
            policy=MotionPolicy()), policy=policy)

    def analyze_stored(self, project_id, video_id, track_id, *, first_frame=0,
                       last_frame=None,max_points=MAX_POINTS,policy=EndpointPolicy()):
        return endpoints_from_report(self._calculation.analyze_stored(
            project_id, video_id, track_id, first_frame=first_frame, last_frame=last_frame,
            max_points=max_points, policy=MotionPolicy()), policy=policy)
