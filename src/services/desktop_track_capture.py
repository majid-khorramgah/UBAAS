"""Compose existing Track/box/assignment services in a single transaction."""
from dataclasses import dataclass
from math import isclose
from sqlalchemy import select
from src.database.models import Video,Project,Track,ResearchBoundingBox,DesktopTrackCapture
from src.services.track_service import TrackService
from src.services.bounding_box_service import BoundingBoxService
from src.services.track_state_service import TrackStateService
from src.services.track_edit_service import _approval

class BorrowedSession:
    """Service context manager bound to an outer owned session.

    Existing service begin() blocks become savepoints, never independent commits.
    """
    def __init__(self,session):self.session=session
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def begin(self):return self.session.begin_nested()
    def __getattr__(self,key):
        if key in ("commit","rollback","close"):raise RuntimeError("Only outer session owns transaction lifecycle")
        return getattr(self.session,key)

@dataclass(frozen=True)
class CaptureRecord:
    track:object
    first_frame:int|None
    last_observed_frame:int|None
    end_frame:int|None
    end_reason:str|None
    @property
    def open(self):return self.first_frame is not None and self.end_frame is None

class TrackCaptureService:
    def __init__(self,factory):self.factory=factory
    def _scope(self,s,scope):
        q=select(Video).join(Project,Project.id==Video.project_id).where(
            Video.id==scope.video_id,Video.project_id==scope.project_id,
            Video.archived_at.is_(None),Project.archived_at.is_(None)).with_for_update(of=(Project,Video))
        v=s.scalar(q)
        if v is None or (v.width,v.height)!=(scope.width,scope.height) or not v.fps or not isclose(v.fps,scope.fps,rel_tol=1e-4):
            raise ValueError("Video scope changed")
        return v
    def _services(self,s):
        factory=lambda:BorrowedSession(s)
        return TrackService(factory),BoundingBoxService(factory),TrackStateService(factory)
    def start(self,scope,frame,coords,code,actor,subject_id=None):
        timestamp=scope.timestamp(frame)
        _approval(True,actor,"Start observed track")
        with self.factory.begin() as s:
            self._scope(s,scope);tracks,boxes,_=self._services(s)
            track=tracks.create(scope.project_id,scope.video_id,code,timestamp,timestamp)
            key=scope.project_id,scope.video_id,track.track_id
            boxes.create(*key,frame_number=frame,coordinates=coords,confirmed=True,reviewer_id=actor,reason="First observed box")
            track=tracks.get(*key)
            if subject_id is not None:
                track=tracks.assign_subject(*key,subject_id=subject_id,expected_revision=track.revision,confirmed=True,reviewer_id=actor,reason="Explicit researcher identity selection")
            s.add(DesktopTrackCapture(track_id=track.track_id,first_frame=frame,last_observed_frame=frame,started_by=actor))
            s.flush();return track
    def list(self,scope):
        with self.factory() as s:
            capture={r.track_id:r for r in s.scalars(select(DesktopTrackCapture).join(Track).where(Track.video_id==scope.video_id))}
            tracks=TrackService(self.factory).list_tracks(scope.project_id,scope.video_id)
            return tuple(CaptureRecord(t,c.first_frame,c.last_observed_frame,c.end_frame,c.end_reason) if (c:=capture.get(t.track_id)) else CaptureRecord(t,None,None,None,None) for t in tracks)
    def _lock(self,s,scope,record):
        self._scope(s,scope);tracks,boxes,states=self._services(s)
        track=TrackService._locked(tracks,s,scope.project_id,scope.video_id,record.track.track_id,record.track.revision)[1]
        # _locked returns ORM track and holds row lock.
        row=s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==track.id).with_for_update())
        if row is None or row.end_frame is not None or not track.is_active:raise ValueError("Capture not open")
        return row,tracks,boxes,states
    def keyframe(self,scope,record,frame,coords,actor,*,finish_reason=None):
        timestamp=scope.timestamp(frame)
        _approval(True,actor,"Observed keyframe")
        if finish_reason=="video_ended" and frame!=scope.frame_count-1:raise ValueError("Video end must be final frame")
        if finish_reason not in (None,"exited","video_ended","manual_stop"):raise ValueError("Unsupported observed end")
        with self.factory.begin() as s:
            row,tracks,boxes,_=self._lock(s,scope,record)
            key=scope.project_id,scope.video_id,record.track.track_id
            if frame<row.first_frame:raise ValueError("Frame before track start")
            if finish_reason is not None and frame<row.last_observed_frame:raise ValueError("End before last observation")
            current=tracks.get(*key)
            if timestamp>current.end_time:
                current=tracks.update(*key,end_time=timestamp,expected_revision=current.revision)
            old=s.scalar(select(ResearchBoundingBox).where(ResearchBoundingBox.track_id==current.track_id,ResearchBoundingBox.frame_number==frame))
            if old is None:
                boxes.create(*key,frame_number=frame,coordinates=coords,confirmed=True,reviewer_id=actor,reason="Observed keyframe")
            else:
                if not old.is_active:raise ValueError("Restore deleted geometry before editing")
                boxes.change(*key,old.id,operation="correct",expected_revision=old.revision,coordinates=coords,confirmed=True,reviewer_id=actor,reason="Observed correction")
            row.last_observed_frame=max(row.last_observed_frame,frame)
            if finish_reason:
                row.end_frame=frame;row.end_reason=finish_reason;row.ended_by=actor
            s.flush();return tracks.get(*key)
    def close_unobserved(self,scope,record,frame,actor,reason):
        timestamp=scope.timestamp(frame)
        _approval(True,actor,"End without visible box")
        if reason=="video_ended" and frame!=scope.frame_count-1:raise ValueError("Video end must be final frame")
        if reason not in ("lost","video_ended","manual_stop"):raise ValueError("Exit requires observed final box")
        with self.factory.begin() as s:
            row,tracks,_,states=self._lock(s,scope,record)
            if frame<row.last_observed_frame:raise ValueError("Cannot end before observed keyframe")
            key=scope.project_id,scope.video_id,record.track.track_id
            current=tracks.get(*key)
            if timestamp>current.end_time:current=tracks.update(*key,end_time=timestamp,expected_revision=current.revision)
            if reason=="lost":
                states.record(*key,dimension="visibility",state="lost",start_time=timestamp,end_time=timestamp,expected_revision=current.revision,confirmed=True,reviewer_id=actor,reason="Researcher marked lost")
            row.end_frame=frame;row.end_reason=reason;row.ended_by=actor
            s.flush();return tracks.get(*key)
