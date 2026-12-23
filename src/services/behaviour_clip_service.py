"""Read-only, revision-bound snapshot of researcher-approved track geometry."""
from sqlalchemy import select
from src.behaviour.clip_extraction import (ClipPlan,ClipRange,ClipSource,TrackRevision,
    PlannedFrame,TrackFramePlan,BoxEvidence,ClipPolicy,MAX_TRACKS)
from src.behaviour.contracts import RecognitionError, typed_tuple, positive, digest
from src.database.models import Video, ResearchBoundingBox
from src.database.repositories.track_repository import TrackRepository
from src.services.bounding_box_service import validate_geometry
from src.services.track_state_revision_service import load_history,replay_states
from src.services.exceptions import EntityNotFoundError, ValidationError
from src.services.track_service import TrackRevisionConflict


class BehaviourClipService:
    def __init__(self,session_factory):
        self._session_factory=session_factory

    def prepare(self,project_id,video_id,video_sha256,span,tracks,*,confirmed_cfr=False,policy=ClipPolicy()):
        """Return (original path, immutable plan). Locks released before decoding."""
        positive(project_id,"Project");positive(video_id,"Video")
        digest(video_sha256,"Expected original video hash")
        typed_tuple(tracks,TrackRevision,"track revisions",nonempty=True)
        ids=tuple(t.track_id for t in tracks)
        if (not isinstance(span,ClipRange) or not isinstance(policy,ClipPolicy)
                or ids!=tuple(sorted(set(ids))) or len(ids)>MAX_TRACKS):
            raise RecognitionError("Invalid clip request")
        with self._session_factory() as session,session.begin():
            video=session.scalar(select(Video).where(Video.project_id==project_id,Video.id==video_id)
                                 .with_for_update(read=True))
            if video is None:
                raise EntityNotFoundError("Video not in project")
            source=ClipSource(project_id,video_id,video_sha256,video.fps,video.width,video.height,video.duration,confirmed_cfr)
            if span.last/source.fps>=source.duration:
                raise RecognitionError("Requested range exceeds video duration")
            repo=TrackRepository(session)
            snapshots={}
            # Existing managed writers lock the Track before changing its geometry/state.
            for ref in tracks:
                row=repo.lock_track(ref.track_id,video_id=video_id)
                if row is None:
                    raise EntityNotFoundError("Track not in video")
                if row.revision!=ref.revision:
                    raise TrackRevisionConflict("Track revision changed; reload before extraction")
                if not row.is_active or repo.is_consumed(row.id):
                    raise ValidationError("Track archived or consumed")
                boxes={b.frame_number:b for b in session.scalars(select(ResearchBoundingBox).where(
                    ResearchBoundingBox.track_id==row.id,ResearchBoundingBox.frame_number.in_(span.indices)))}
                decisions,compensations=load_history(session,row.id)
                active=set(replay_states(decisions,compensations)[0])
                states=tuple(s for s in decisions if s.id in active)
                snapshots[row.id]=(row,boxes,states)
            frames=[]
            for index in span.indices:
                timestamp=index/source.fps
                items=[]
                for ref in tracks:
                    row,boxes,states=snapshots[ref.track_id]
                    gap=None;box=boxes.get(index)
                    if not row.start_time<=timestamp<=row.end_time:
                        gap="outside_track"
                    else:
                        latest={dimension:max((s for s in states if s.dimension==dimension and s.start_time<=timestamp<=s.end_time),
                                             key=lambda s:s.track_revision,default=None) for dimension in ("visibility","identity")}
                        visibility=latest["visibility"].state if latest["visibility"] else None
                        if visibility in ("lost","fully_occluded"):
                            gap=visibility
                        elif visibility=="unknown":
                            gap="unknown_visibility"
                        elif visibility=="partially_occluded" and not policy.include_partially_occluded:
                            gap=visibility
                        elif latest["identity"] and latest["identity"].state=="uncertain":
                            gap="uncertain_identity"
                        elif box is None:
                            gap="missing_box"
                        elif not box.is_active:
                            gap="deleted_box"
                    if gap:
                        items.append(TrackFramePlan(ref.track_id,gap=gap));continue
                    clock,coords=validate_geometry(video,row,index,(box.x1,box.y1,box.x2,box.y2))
                    if abs(clock-box.timestamp)>1e-6:
                        raise ValidationError("Stored geometry timestamp differs from video clock")
                    items.append(TrackFramePlan(ref.track_id,BoxEvidence(box.id,box.revision,coords)))
                frames.append(PlannedFrame(index,tuple(items)))
            return video.file_path,ClipPlan(source,span,tracks,tuple(frames),policy)
