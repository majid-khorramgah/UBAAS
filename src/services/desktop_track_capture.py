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
    capture_revision:int|None=None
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
    def start(self,scope,frame,coords,code,actor,subject_id=None,*,new_subject_code=None,with_point=False):
        timestamp=scope.timestamp(frame)
        _approval(True,actor,"Start observed track")
        with self.factory.begin() as s:
            self._scope(s,scope);tracks,boxes,_=self._services(s)
            if new_subject_code is not None:
                if subject_id is not None:raise ValueError("Choose new or existing subject")
                from src.services.subject_service import SubjectService
                subject_id=SubjectService(lambda:BorrowedSession(s)).create(scope.project_id,new_subject_code).subject_id
            track=tracks.create(scope.project_id,scope.video_id,code,timestamp,timestamp)
            key=scope.project_id,scope.video_id,track.track_id
            box=boxes.create(*key,frame_number=frame,coordinates=coords,confirmed=True,reviewer_id=actor,reason="First observed box")
            if with_point:
                from src.services.geometry_review_service import add_centre
                add_centre(s,scope,track.track_id,box,actor,"Centre of first observed box")
            track=tracks.get(*key)
            if subject_id is not None:
                track=tracks.assign_subject(*key,subject_id=subject_id,expected_revision=track.revision,confirmed=True,reviewer_id=actor,reason="Explicit researcher identity selection")
            s.add(DesktopTrackCapture(track_id=track.track_id,first_frame=frame,last_observed_frame=frame,started_by=actor))
            s.flush();return track
    def list(self,scope,*,include_archived=False):
        with self.factory() as s:
            capture={r.track_id:r for r in s.scalars(select(DesktopTrackCapture).join(Track).where(Track.video_id==scope.video_id))}
            tracks=[];after=0
            service=TrackService(lambda:BorrowedSession(s))
            while True:
                page=service.list_tracks(scope.project_id,scope.video_id,status="all" if include_archived else "active",after_id=after,limit=1000)
                tracks.extend(page)
                if len(page)<1000:break
                after=page[-1].track_id
            return tuple(CaptureRecord(t,c.first_frame,c.last_observed_frame,c.end_frame,c.end_reason,c.capture_revision) if (c:=capture.get(t.track_id)) else CaptureRecord(t,None,None,None,None) for t in tracks)
    def _lock(self,s,scope,record):
        self._scope(s,scope);tracks,boxes,states=self._services(s)
        track=TrackService._locked(tracks,s,scope.project_id,scope.video_id,record.track.track_id,record.track.revision)[1]
        # _locked returns ORM track and holds row lock.
        row=s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==track.id).with_for_update())
        if row is None or row.end_frame is not None or not track.is_active or record.capture_revision!=row.capture_revision:raise ValueError("Capture not open")
        return row,tracks,boxes,states
    @staticmethod
    def _capture_state(row):
        return {k:getattr(row,k) for k in ("first_frame","last_observed_frame","end_frame","end_reason","ended_by")}
    def _decision(self,s,row,before,operation,actor,reason):
        from src.database.models import CaptureDecision
        row.capture_revision+=1
        s.add(CaptureDecision(track_id=row.track_id,capture_revision=row.capture_revision,operation=operation,
            before=before,after=self._capture_state(row),reviewer_id=actor,reason=reason))
    def reopen(self,scope,record,*,actor,reason,confirmed):
        actor,reason=_approval(confirmed,actor,reason)
        with self.factory.begin() as s:
            self._scope(s,scope);tracks,_,_=self._services(s)
            _,track=tracks._locked(s,scope.project_id,scope.video_id,record.track.track_id,record.track.revision)
            row=s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==track.id).with_for_update())
            if row is None or row.capture_revision!=record.capture_revision or row.end_frame is None or not track.is_active:raise ValueError("Capture not closed or changed")
            if row.end_reason=="video_ended":raise ValueError("Video-ended tracks cannot be extended beyond media")
            before=self._capture_state(row)
            row.end_frame=row.end_reason=row.ended_by=None
            self._decision(s,row,before,"reopen",actor,reason);s.flush()
            return tracks.get(scope.project_id,scope.video_id,track.id)
    def keyframe(self,scope,record,frame,coords,actor,*,finish_reason=None,with_point=False):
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
                box=boxes.create(*key,frame_number=frame,coordinates=coords,confirmed=True,reviewer_id=actor,reason="Observed keyframe")
            else:
                if not old.is_active:raise ValueError("Restore deleted geometry before editing")
                box=boxes.change(*key,old.id,operation="correct",expected_revision=old.revision,coordinates=coords,confirmed=True,reviewer_id=actor,reason="Observed correction")
            if with_point:
                from src.services.geometry_review_service import add_centre
                add_centre(s,scope,current.track_id,box,actor,"Accepted observed box centre")
            before=self._capture_state(row)
            row.last_observed_frame=max(row.last_observed_frame,frame)
            if finish_reason:
                row.end_frame=frame;row.end_reason=finish_reason;row.ended_by=actor
            self._decision(s,row,before,"end" if finish_reason else "keyframe",actor,"Observed keyframe"+(" and "+finish_reason if finish_reason else ""))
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
            before=self._capture_state(row)
            row.end_frame=frame;row.end_reason=reason;row.ended_by=actor
            self._decision(s,row,before,"end",actor,"End without visible box: "+reason)
            s.flush();return tracks.get(*key)

    def extend_boundary(self,scope,record,frame,coords,*,actor,reason,confirmed,with_point=False):
        """Extend with verified boundary box, preserving gaps and capture history."""
        actor,reason=_approval(confirmed,actor,reason)
        if type(with_point) is not bool:raise ValueError("Invalid centre choice")
        ts=scope.timestamp(frame)
        with self.factory.begin() as s:
            self._scope(s,scope);tracks,boxes,_=self._services(s)
            _,track=tracks._locked(s,scope.project_id,scope.video_id,record.track.track_id,record.track.revision)
            row=s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==track.id).with_for_update())
            if row is None or row.capture_revision!=record.capture_revision or not track.is_active:raise ValueError("Capture changed or unavailable")
            if track.start_time<=ts<=track.end_time:raise ValueError("Draw box outside track interval")
            if ts>track.end_time and row.end_reason=="video_ended":raise ValueError("Cannot extend past final source frame")
            before=self._capture_state(row);key=scope.project_id,scope.video_id,track.id
            earlier=ts<track.start_time
            tracks.update(*key,expected_revision=track.revision,**({"start_time":ts} if earlier else {"end_time":ts}))
            box=boxes.create(*key,frame_number=frame,coordinates=coords,confirmed=True,reviewer_id=actor,reason=reason)
            if with_point:
                from src.services.geometry_review_service import add_centre
                add_centre(s,scope,track.id,box,actor,reason)
            if earlier:row.first_frame=frame
            else:
                row.last_observed_frame=frame;row.end_frame=row.end_reason=row.ended_by=None
            self._decision(s,row,before,"extend_start" if earlier else "extend_end",actor,reason)
            s.flush();return tracks.get(*key)

    def revise_end_reason(self,scope,record,new_reason,*,actor,reason,confirmed):
        actor,reason=_approval(confirmed,actor,reason)
        if new_reason not in ("exited","lost","video_ended","manual_stop"):raise ValueError("Unknown classification")
        with self.factory.begin() as s:
            self._scope(s,scope);tracks,_,_=self._services(s)
            _,track=tracks._locked(s,scope.project_id,scope.video_id,record.track.track_id,record.track.revision)
            row=s.scalar(select(DesktopTrackCapture).where(DesktopTrackCapture.track_id==track.id).with_for_update())
            if row is None or row.capture_revision!=record.capture_revision or row.end_frame is None or not track.is_active:raise ValueError("Ended capture unavailable")
            if row.end_reason==new_reason:raise ValueError("No change")
            if new_reason=="video_ended" and row.end_frame!=scope.frame_count-1:raise ValueError("Video end must be final frame")
            if new_reason=="exited" and s.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.track_id==track.id,ResearchBoundingBox.frame_number==row.end_frame,ResearchBoundingBox.is_active.is_(True))) is None:raise ValueError("Exit requires observed final box")
            if "lost" in (row.end_reason,new_reason):raise ValueError("Review loss evidence in visibility editor")
            before=self._capture_state(row);row.end_reason=new_reason;row.ended_by=actor
            self._decision(s,row,before,"correct_end",actor,reason);s.flush();return tracks.get(scope.project_id,scope.video_id,track.id)
