"""Frame-scoped bracket proposals and explicit, atomic geometry acceptance."""
from dataclasses import dataclass
from math import isclose
from sqlalchemy import select
from src.database.models import (Track, ResearchBoundingBox, ResearchTrackState,
    BoundingBoxRevision, Trajectory, TrajectoryPoint)
from src.services.bounding_box_service import BoundingBoxService, validate_geometry
from src.services.desktop_track_capture import BorrowedSession, TrackCaptureService
from src.services.trajectory_point_edit_service import TrajectoryPointEditService
from src.services.track_edit_service import _approval
from src.services.exceptions import ValidationError
from src.trajectory import point_from_box

@dataclass(frozen=True)
class GeometryProposal:
    scope: object
    track_id: int
    track_revision: int
    frame: int
    left: int
    right: int
    coordinates: tuple
    max_gap: int | None
    method: str


def _proposal(session, scope, tid, frame, max_gap, method):
    timestamp = scope.timestamp(frame)
    if max_gap is not None and (type(max_gap) is not int or max_gap < 1):
        raise ValueError("Gap must be positive or unlimited")
    if method not in ("linear", "smoothstep"):
        raise ValueError("Unknown interpolation method")
    video, track = BoundingBoxService._track(session, scope.project_id, scope.video_id, tid, True)
    if not track.start_time <= timestamp <= track.end_time:
        raise ValueError("Frame outside track")
    if (video.width, video.height) != (scope.width, scope.height) or not isclose(video.fps,scope.fps,rel_tol=1e-4):
        raise ValueError("Video metadata changed")
    query = select(ResearchBoundingBox).where(ResearchBoundingBox.track_id == tid)
    if session.scalar(query.where(ResearchBoundingBox.frame_number == frame)) is not None:
        raise ValueError("Frame already reserved; use correction or restore")
    # Include inactive boxes in the neighbor search: never silently bridge deletions.
    left = session.scalar(query.where(ResearchBoundingBox.frame_number < frame)
        .order_by(ResearchBoundingBox.frame_number.desc()).limit(1))
    right = session.scalar(query.where(ResearchBoundingBox.frame_number > frame)
        .order_by(ResearchBoundingBox.frame_number).limit(1))
    if left is None or right is None or not left.is_active or not right.is_active:
        raise ValueError("No valid bracketed observation gap")
    gap = right.frame_number - left.frame_number
    if max_gap is not None and gap > max_gap:
        raise ValueError(f"Gap {gap} frames exceeds configured limit {max_gap}")
    # Honor explicit undo/redo of uncertainty decisions. A still-active
    # uncertain interval blocks interpolation conservatively even if another
    # visibility judgement overlaps it.
    from src.services.track_state_revision_service import load_history,replay_states
    decisions,compensations=load_history(session,tid)
    active,_=replay_states(decisions,compensations)
    if any(d.id in active and d.dimension=="visibility" and d.state in
           ("lost","fully_occluded","partially_occluded","unknown")
           and d.start_time<=scope.timestamp(right.frame_number)
           and d.end_time>=scope.timestamp(left.frame_number) for d in decisions):
        raise ValueError("Visibility uncertainty inside gap")
    t = (frame-left.frame_number)/gap
    if method == "smoothstep":
        t = t*t*(3-2*t)
    a = (left.x1,left.y1,left.x2,left.y2)
    b = (right.x1,right.y1,right.x2,right.y2)
    coords = tuple(x+(y-x)*t for x,y in zip(a,b))
    validate_geometry(video,track,frame,coords)
    return GeometryProposal(scope,tid,track.revision,frame,left.frame_number,right.frame_number,coords,max_gap,method)


def propose(factory, scope, tid, frame, max_gap=20, method="linear"):
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,scope)
        return _proposal(s,scope,tid,frame,max_gap,method)


def add_centre(session, scope, track_id, box, actor, reason):
    """Add a centre tied to the exact new box revision; never overwrite a point."""
    track = session.get(Track,track_id)
    trajectory = session.scalar(select(Trajectory).where(Trajectory.track_id == track_id).with_for_update())
    if trajectory and session.scalar(select(TrajectoryPoint.id).where(
        TrajectoryPoint.trajectory_id == trajectory.id,
        TrajectoryPoint.frame_number == box.frame_number)) is not None:
        raise ValueError("Point already exists (possibly manual/deleted); choose box only")
    revision = session.scalar(select(BoundingBoxRevision.id).where(
        BoundingBoxRevision.box_id == box.box_id, BoundingBoxRevision.revision == box.revision))
    point = point_from_box(frame_number=box.frame_number,timestamp=box.timestamp,
        coordinates=box.coordinates,source="research_box",box_revision_id=revision,
        width=scope.width,height=scope.height)
    return TrajectoryPointEditService(lambda: BorrowedSession(session)).add_point(
        scope.project_id,scope.video_id,track_id,point=point,expected_track_revision=track.revision,
        expected_trajectory_revision=trajectory.revision if trajectory else 0,
        confirmed=True,reviewer_id=actor,reason=reason)


def accept(factory, proposal, *, coordinates=None, with_point=False, confirmed, actor, reason):
    """Revalidate the bracket and track revision under lock, then save once.
    With point=True, point failure rolls back box and audit revisions as well.
    """
    if not isinstance(proposal,GeometryProposal) or type(with_point) is not bool:
        raise ValueError("Invalid proposal")
    actor,reason = _approval(confirmed,actor,reason)
    s0 = proposal.scope
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,s0)
        current = _proposal(s,s0,proposal.track_id,proposal.frame,proposal.max_gap,proposal.method)
        if current != proposal:
            raise ValueError("Proposal stale; preview again")
        audit = f"Accepted {proposal.method} interpolation [{proposal.left},{proposal.right}]; {reason}"
        _approval(True,actor,audit)
        box = BoundingBoxService(lambda: BorrowedSession(s)).create(
            s0.project_id,s0.video_id,proposal.track_id,frame_number=proposal.frame,
            coordinates=proposal.coordinates if coordinates is None else coordinates,
            confirmed=True,reviewer_id=actor,reason=audit)
        if with_point:
            add_centre(s,s0,proposal.track_id,box,actor,audit)
        return box


def store_observed_centres(factory,scope,tid,first,last,*,actor,reason,confirmed):
    """Atomic range operation, skipping all already reserved point frames."""
    actor,reason=_approval(confirmed,actor,reason)
    scope.timestamp(first);scope.timestamp(last)
    if first>last or last-first>10000:raise ValueError("Choose ordered range of at most 10,001 frames")
    from src.services.bounding_box_service import _snapshot
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,scope)
        BoundingBoxService._track(s,scope.project_id,scope.video_id,tid,True)
        rows=tuple(s.scalars(select(ResearchBoundingBox).where(
            ResearchBoundingBox.track_id==tid,ResearchBoundingBox.is_active.is_(True),
            ResearchBoundingBox.frame_number.between(first,last)).order_by(ResearchBoundingBox.frame_number)))
        reserved=set(s.scalars(select(TrajectoryPoint.frame_number).join(Trajectory).where(
            Trajectory.track_id==tid,TrajectoryPoint.frame_number.between(first,last))))
        count=0;skipped=0
        for row in rows:
            if row.frame_number in reserved:skipped+=1;continue
            add_centre(s,scope,tid,_snapshot(row),actor,reason);count+=1
        return count,skipped

@dataclass(frozen=True)
class GeometryBatch:
    scope: object
    track_id: int
    proposals: tuple
    blocked: tuple

def preview_batch(factory,scope,tid,first,last,max_gap,method):
    """Bounded preview only; none of these proposals are observations yet."""
    scope.timestamp(first);scope.timestamp(last)
    if first>last or last-first>=500:raise ValueError("Choose an ordered batch of at most 500 frames")
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,scope)
        proposals=[];blocked=[]
        for frame in range(first,last+1):
            try:proposals.append(_proposal(s,scope,tid,frame,max_gap,method))
            except (ValueError,ValidationError) as exc:blocked.append((frame,str(exc)))
        return GeometryBatch(scope,tid,tuple(proposals),tuple(blocked))

def accept_batch(factory,batch,frames,*,with_point,confirmed,actor,reason):
    """Revalidate all proposals before any insertion changes the bracket/track revision."""
    actor,reason=_approval(confirmed,actor,reason)
    if not isinstance(batch,GeometryBatch) or type(with_point) is not bool:raise ValueError("Invalid batch")
    frames=tuple(frames)
    if not frames or len(set(frames))!=len(frames):raise ValueError("Select distinct proposals")
    by_frame={p.frame:p for p in batch.proposals}
    if not set(frames)<=set(by_frame):raise ValueError("Unknown selected frame")
    scope=batch.scope
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,scope)
        selected=[by_frame[f] for f in sorted(frames)]
        for p in selected:
            if p.scope!=scope or p.track_id!=batch.track_id or _proposal(s,scope,batch.track_id,p.frame,p.max_gap,p.method)!=p:
                raise ValueError("Batch changed; preview again")
        service=BoundingBoxService(lambda:BorrowedSession(s));results=[]
        for p in selected:
            audit=f"Batch accepted {p.method} interpolation [{p.left},{p.right}]; {reason}"
            _approval(True,actor,audit)
            b=service.create(scope.project_id,scope.video_id,p.track_id,frame_number=p.frame,coordinates=p.coordinates,
                confirmed=True,reviewer_id=actor,reason=audit)
            if with_point:add_centre(s,scope,p.track_id,b,actor,audit)
            results.append(b)
        return tuple(results)


def accept_point_only(factory, proposal, coordinates, *, actor, reason, confirmed):
    """Independently verify and store a manual point, not a fictional box.
    A reserved point is never overwritten, even if inactive.
    """
    from src.trajectory import TrajectoryPointData
    if not isinstance(proposal,GeometryProposal):raise ValueError("Expected reviewed proposal")
    actor,reason=_approval(confirmed,actor,reason)
    scope=proposal.scope;tid=proposal.track_id
    with factory.begin() as s:
        TrackCaptureService(factory)._scope(s,scope)
        if _proposal(s,scope,tid,proposal.frame,proposal.max_gap,proposal.method)!=proposal:
            raise ValueError("Proposal stale; preview again")
        trajectory=s.scalar(select(Trajectory).where(Trajectory.track_id==tid).with_for_update())
        if trajectory is not None and s.scalar(select(TrajectoryPoint.id).where(
            TrajectoryPoint.trajectory_id==trajectory.id,TrajectoryPoint.frame_number==proposal.frame)) is not None:
            raise ValueError("Point frame reserved; use explicit point correction or restore")
        point=TrajectoryPointData(proposal.frame,scope.timestamp(proposal.frame),*coordinates,"manual")
        audit=f"Manually verified point from {proposal.method} preview [{proposal.left},{proposal.right}]; box not stored; {reason}"
        return TrajectoryPointEditService(lambda:BorrowedSession(s)).add_point(scope.project_id,scope.video_id,tid,
            point=point,expected_track_revision=proposal.track_revision,expected_trajectory_revision=trajectory.revision if trajectory else 0,
            confirmed=True,reviewer_id=actor,reason=audit)
