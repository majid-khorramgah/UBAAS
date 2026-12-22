"""Immutable trajectory scene, display planning, and image-space geometry.

No Qt, database writes or fabricated connections across unobserved frames.
"""
from dataclasses import dataclass, replace
from colorsys import hsv_to_rgb
from math import hypot, isfinite

from src.trajectory.models import TrajectoryPointData, _integer, _number
from src.trajectory.calculations import motion_between
from src.trajectory.endpoints import EndpointEvidence, EndpointPolicy, EndpointScope, analyze_endpoints

MAX_TRACKS = 32
MAX_SCENE_POINTS = 50000


@dataclass(frozen=True)
class VisualTrack:
    track_id: int
    track_revision: int
    track_code: str | None
    subject_id: int | None
    source: str
    run_id: int | None
    tracker_id: int | None
    scope: EndpointScope
    first_frame: int
    last_frame: int | None
    points: tuple[TrajectoryPointData, ...]
    color: tuple[int, int, int]
    fragments: tuple[tuple[TrajectoryPointData, ...], ...]
    endpoints: tuple[EndpointEvidence, ...]

    @property
    def label(self):
        track = f"Track {self.track_id}"
        if self.track_code:
            track += f" ({self.track_code})"
        if self.source == "tracking_observation":
            return f"{track} | proposal {self.run_id}/{self.tracker_id} | Subject unconfirmed"
        subject = f"Subject {self.subject_id}" if self.subject_id is not None else "Subject unassigned"
        return f"{track} | {subject}"


@dataclass(frozen=True)
class TrajectoryScene:
    project_id: int
    video_id: int
    width: int
    height: int
    fps: float
    duration: float
    tracks: tuple[VisualTrack, ...]


def _color(index):
    # Fixed high-saturation/value palette sampled at golden-angle increments.
    # Deterministic for the same sorted scene membership, independent of order.
    return tuple(round(v * 255) for v in hsv_to_rgb((.58 + index * .618033988749895) % 1, .72, .98))


def build_scene(reports, *, endpoint_policy=EndpointPolicy()):
    """Build a bounded same-video scene from validated calculation reports."""
    from src.services.trajectory_calculation_service import TrajectoryCalculationReport
    reports = tuple(reports)
    if not 1 <= len(reports) <= MAX_TRACKS:
        raise ValueError(f"Select between 1 and {MAX_TRACKS} tracks.")
    if not all(isinstance(r, TrajectoryCalculationReport) for r in reports):
        raise TypeError("Expected calculation reports.")
    head = reports[0]
    if head.scope is None:
        raise ValueError("Missing video/Track scope.")
    scope = head.scope
    if sum(len(r.points) for r in reports)>MAX_SCENE_POINTS:
        raise ValueError("Scene point limit exceeded.")
    seen=set()
    tracks=[]
    for i,r in enumerate(sorted(reports,key=lambda r:r.track_id)):
        if r.scope is None or (r.project_id,r.video_id,r.scope.width,r.scope.height,r.scope.fps,r.scope.duration)!=(
                head.project_id,head.video_id,scope.width,scope.height,scope.fps,scope.duration):
            raise ValueError("Reports must refer to the same project/video and source image geometry.")
        if (r.first_frame,r.last_frame)!=(head.first_frame,head.last_frame):
            raise ValueError("Reports must use the same frame window.")
        _integer(r.track_id,"Track ID",1)
        if r.track_id in seen:
            raise ValueError("Duplicate Track in scene.")
        seen.add(r.track_id)
        if r.source not in ("stored","research_box","tracking_observation"):
            raise ValueError("Unknown trajectory source.")
        if r.source=="tracking_observation":
            _integer(r.run_id,"run ID",1)
            _integer(r.tracker_id,"tracker ID")
        elif r.run_id is not None or r.tracker_id is not None:
            raise ValueError("Unexpected tracking proposal metadata.")
        if r.subject_id is not None:
            _integer(r.subject_id,"Subject ID",1)
        analysis=analyze_endpoints(r.points,scope=r.scope,policy=endpoint_policy,
                                   first_frame=r.first_frame,last_frame=r.last_frame)
        pieces=[]; index=0; marks=[]
        for f in analysis.fragments:
            pieces.append(tuple(r.points[index:index+f.point_count]))
            index+=f.point_count
            marks.extend((f.first,f.last))
        # Never display a confirmed Subject assignment on an unconfirmed algorithm proposal.
        tracks.append(VisualTrack(r.track_id,r.track_revision,r.track_code,
                                  r.subject_id if r.source!="tracking_observation" else None,
                                  r.source,r.run_id,r.tracker_id,r.scope,r.first_frame,r.last_frame,
                                  tuple(r.points),_color(i),tuple(pieces),tuple(marks)))
    return TrajectoryScene(head.project_id,head.video_id,scope.width,scope.height,scope.fps,scope.duration,tuple(tracks))


@dataclass(frozen=True)
class OverlayOptions:
    mode: str = "multiple"
    selected_track_id: int | None = None
    show_paths: bool = True
    show_points: bool = True
    show_directions: bool = True
    show_endpoints: bool = True
    show_gaps: bool = True
    show_labels: bool = True

    def __post_init__(self):
        if self.mode not in ("single","multiple"):
            raise ValueError("Unknown display mode.")
        if self.selected_track_id is not None:
            _integer(self.selected_track_id,"selected Track ID",1)
        if self.mode=="single" and self.selected_track_id is None:
            raise ValueError("Single mode requires a selected Track.")
        for field in ("show_paths","show_points","show_directions","show_endpoints","show_gaps","show_labels"):
            if type(getattr(self,field)) is not bool:
                raise ValueError("Display flags must be booleans.")


@dataclass(frozen=True)
class DisplayTrack:
    track: VisualTrack
    fragments: tuple[tuple[TrajectoryPointData, ...], ...]
    endpoint_marks: tuple[EndpointEvidence, ...]
    arrows: tuple[tuple[TrajectoryPointData,TrajectoryPointData], ...]
    latest: TrajectoryPointData | None
    selected: bool


def plan_overlay(scene, *, options=OverlayOptions(), current_frame=None):
    """Clip visible prefixes to the current frame; never connect fragments."""
    if not isinstance(scene,TrajectoryScene) or not isinstance(options,OverlayOptions):
        raise TypeError("Expected scene and options.")
    if current_frame is not None:
        _integer(current_frame,"current frame")
        if current_frame/scene.fps>=scene.duration:
            raise ValueError("Current frame outside video.")
    if options.selected_track_id is not None and options.selected_track_id not in {t.track_id for t in scene.tracks}:
        raise ValueError("Selected Track not in scene.")
    result=[]
    for t in scene.tracks:
        selected=t.track_id==options.selected_track_id
        if options.mode=="single" and not selected:
            continue
        pieces=tuple(tuple(p for p in f if current_frame is None or p.frame_number<=current_frame)
                     for f in t.fragments)
        pieces=tuple(f for f in pieces if f)
        marks=[]
        successors={a[-1].frame_number:b[0].frame_number for a,b in zip(t.fragments,t.fragments[1:])}
        for mark in t.endpoints:
            if current_frame is not None and mark.point.frame_number>current_frame:
                continue
            if mark.classification=="gap_boundary":
                if not options.show_gaps:
                    continue
                # A gap is known only once the next observed fragment begins.
                if current_frame is not None and mark.role=="end":
                    successor=successors.get(mark.point.frame_number)
                    if successor is None or successor>current_frame:
                        continue
            elif not options.show_endpoints:
                continue
            # An entry cue depends on the following observed point. Do not expose it early.
            if (current_frame is not None and mark.classification=="entry_candidate"
                    and mark.neighbor_frame is not None and mark.neighbor_frame>current_frame):
                mark=replace(mark,classification="observed_start",candidate_edges=(),neighbor_frame=None)
            marks.append(mark)
        arrows=[]
        if options.show_directions:
            for f in pieces:
                if len(f)>1 and motion_between(f[-2],f[-1]).status=="moving":
                    arrows.append((f[-2],f[-1]))
        result.append(DisplayTrack(t,pieces,tuple(marks),tuple(arrows),
                                   pieces[-1][-1] if pieces else None,selected))
    # Selected last so its path is visible over other paths.
    return tuple(sorted(result,key=lambda d:(d.selected,d.track.track_id)))


@dataclass(frozen=True)
class ImageViewport:
    x: float
    y: float
    width: float
    height: float
    scale: float

    def map(self,x,y):
        return self.x+x*self.scale,self.y+y*self.scale

    def unmap(self,x,y):
        return (x-self.x)/self.scale,(y-self.y)/self.scale


def fit_viewport(image_width,image_height,view_width,view_height):
    """Uniform aspect fit (including letterbox/pillarbox), never crop."""
    iw,ih,vw,vh=(_number(v,"dimension") for v in (image_width,image_height,view_width,view_height))
    if min(iw,ih,vw,vh)<=0:
        raise ValueError("Dimensions must be positive.")
    scale=min(vw/iw,vh/ih)
    if not isfinite(scale) or scale<=0:
        raise ValueError("Invalid scale.")
    w,h=iw*scale,ih*scale
    return ImageViewport((vw-w)/2,(vh-h)/2,w,h,scale)


def distance_to_segment(x,y,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay
    length=dx*dx+dy*dy
    t=0 if length==0 else max(0,min(1,((x-ax)*dx+(y-ay)*dy)/length))
    return hypot(x-(ax+t*dx),y-(ay+t*dy))


def hit_test(display,viewport,x,y,*,options=OverlayOptions(),radius=8):
    """Nearest visible rendered path/point in device-independent display pixels."""
    if not (viewport.x<=x<=viewport.x+viewport.width and viewport.y<=y<=viewport.y+viewport.height):
        return None
    radius=_number(radius,"hit radius")
    best=radius; track_id=None
    for d in reversed(display):  # topmost wins equal-distance ties
        for f in d.fragments:
            pts=[viewport.map(p.x,p.y) for p in f]
            distances=[]
            if options.show_points or options.show_paths and len(pts)==1:
                distances.extend(hypot(x-a,y-b) for a,b in pts)
            if options.show_paths:
                distances.extend(distance_to_segment(x,y,*a,*b) for a,b in zip(pts,pts[1:]))
            if distances:
                value=min(distances)
                if value<best or value==best and track_id is None:
                    best=value;track_id=d.track.track_id
    return track_id
