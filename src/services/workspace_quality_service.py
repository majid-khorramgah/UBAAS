"""Read-only scoped integrity/annotation/geometry findings; never alters research."""
from dataclasses import dataclass
from collections import Counter
from sqlalchemy import select
from src.database.models import Track,ResearchBoundingBox,Trajectory,TrajectoryPoint,Video,Subject,BoundingBoxRevision
from src.services.manual_review_service import ManualReviewService
from src.services.track_integrity_service import TrackIntegrityService
from src.analysis.observed_presence import summarize_presence

@dataclass(frozen=True)
class WorkspaceQuality:
    summary:str
    findings:tuple

def quality_report(factory,pid,vid):
    integrity=TrackIntegrityService(factory).inspect(pid,vid)
    findings=[(f.severity,f.domain,f.entity_id,f"{f.code}: {f.message}") for f in integrity.findings]
    with factory() as s:
        video=s.scalar(select(Video).where(Video.id==vid,Video.project_id==pid))
        if video is None:raise ValueError("Wrong video")
        tracks=list(s.execute(select(Track.id,Track.subject_id).where(Track.video_id==vid,Track.is_active.is_(True))))
        boxes=list(s.execute(select(ResearchBoundingBox.track_id,ResearchBoundingBox.frame_number).join(Track).where(
            Track.video_id==vid,Track.is_active.is_(True),ResearchBoundingBox.is_active.is_(True))))
        present=summarize_presence(tracks,boxes,video.fps)
        observed={tid for tid,_ in boxes}
        for tid,sid in tracks:
            if sid is None:findings.append(("warning","track",tid,"unassigned subject"))
            elif s.scalar(select(Subject.id).where(Subject.id==sid,Subject.project_id==pid,Subject.is_active.is_(True))) is None:
                findings.append(("warning","track",tid,"assigned subject is unavailable/archived"))
            if tid not in observed:findings.append(("warning","track",tid,"no accepted research boxes"))
        points=s.execute(select(TrajectoryPoint,Trajectory.track_id).join(Trajectory).join(Track).where(
            Track.video_id==vid,Track.is_active.is_(True),TrajectoryPoint.is_active.is_(True)))
        for p,tid in points:
            if not (0<=p.x<=video.width and 0<=p.y<=video.height):
                findings.append(("error","trajectory point",p.id,"outside image dimensions"))
            if p.box_revision_id:
                rev=s.get(BoundingBoxRevision,p.box_revision_id)
                box=s.get(ResearchBoundingBox,rev.box_id) if rev else None
                if rev is None or box is None or box.track_id!=tid or box.frame_number!=p.frame_number:
                    findings.append(("error","trajectory point",p.id,"invalid box evidence"))
                elif not box.is_active or box.revision!=rev.revision:
                    findings.append(("warning","trajectory point",p.id,"derived from historical box revision; review alignment"))
        svc=ManualReviewService(s);events=svc.queue(pid,vid,status=None)
        for e in events:
            report=svc.inspect(e.target)
            findings.extend((f.severity.value,"event",e.target.event_id,f.code) for f in report.findings)
        status=Counter(e.status.value for e in events)
    summary=(f"Active tracks: {present.tracks} | Distinct linked subjects: {present.unique_subjects} | Unassigned tracks: {present.unassigned_tracks}\n"
        f"Observed frame-sample subject-seconds: {present.observed_subject_seconds:.3f}; unassigned track-seconds: {present.unassigned_track_seconds:.3f}. No gaps filled.\n"
        f"Pending {status['pending']} | Approved {status['approved']} | Rejected {status['rejected']}\n"
        f"{sum(x[0]=='error' for x in findings)} errors, {sum(x[0]=='warning' for x in findings)} warnings. Diagnostic only; not scientific approval.")
    return WorkspaceQuality(summary,tuple(findings))
