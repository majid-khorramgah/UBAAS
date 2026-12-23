"""Generate a small synthetic AVI and extract a subject-centred clip, or read a scoped DB plan."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import tempfile

import cv2
import numpy as np

from src.behaviour.clip_extraction import (ClipRange,ClipSource,TrackRevision,BoxEvidence,
    TrackFramePlan,PlannedFrame,ClipPlan,ClipPolicy,PoseExtractorSpec,extract_clip)
from src.behaviour import Keypoint,Pose
from src.detection.provenance import file_sha256


class SyntheticPoseExtractor:
    """Only an interface test double; not real pose estimation."""
    spec=PoseExtractorSpec("synthetic-pose","v1","synthetic-three-joints",3)

    def extract(self,crop):
        return Pose(self.spec.schema,(Keypoint(.5,.2,.9),Keypoint(.5,.5,.8),None))


def create_video(path):
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
    if not writer.isOpened():
        writer.release()
        raise RuntimeError("Cannot create synthetic MJPG AVI")
    try:
        for i in range(6):
            frame=np.zeros((48,64,3),np.uint8)
            frame[8:40,8+i:24+i]=(10,50,230)
            frame[8:40,36:52]=(200,40,10)
            writer.write(frame)
    finally:
        writer.release()


def synthetic_plan(path,policy=ClipPolicy(include_context=True)):
    src=ClipSource(1,1,file_sha256(path),10.,64,48,.6,True)
    span=ClipRange(0,5)
    tracks=(TrackRevision(1,1),TrackRevision(2,1))
    frames=tuple(PlannedFrame(i,(
        TrackFramePlan(1,BoxEvidence(i+1,1,(8+i,8,24+i,40))),
        TrackFramePlan(2,BoxEvidence(i+10,1,(36,8,52,40))) if i!=2 else TrackFramePlan(2,gap="missing_box")
        )) for i in span.indices)
    return ClipPlan(src,span,tracks,frames,policy)


def report(result,synthetic):
    w=result.window
    return dict(protocol="ubaas-clip-extraction-v1",synthetic=synthetic,
        project_id=w.project_id,video_id=w.video_id,source_sha256=w.video_sha256,window_sha256=w.content_sha256,
        track_revisions=[asdict(t) for t in result.plan.tracks],policy=asdict(result.plan.policy),
        source_metadata=asdict(result.plan.source),sampling=asdict(result.plan.span),
        frame_plan=[asdict(f) for f in result.plan.frames],
        pose_spec=asdict(result.pose_spec) if result.pose_spec else None,stored_pixel_bytes=result.stored_pixel_bytes,
        frames=[dict(index=f.frame_index,timestamp=f.timestamp,observations=[dict(
            track_id=t.track_id,box=t.box,rgb_shape=[t.rgb.height,t.rgb.width,3],
            pose_schema=t.pose.schema if t.pose else None) for t in f.tracks],
            context_shape=[f.context_rgb.height,f.context_rgb.width,3] if f.context_rgb else None)
            for f in w.frames],gaps=[asdict(g) for g in result.gaps])


def track_revision(value):
    try:
        a,b=value.split(":");return TrackRevision(int(a),int(b))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use TRACK_ID:REVISION") from exc


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=int);p.add_argument("--video",type=int)
    p.add_argument("--video-sha256");p.add_argument("--track",type=track_revision,action="append")
    p.add_argument("--first",type=int);p.add_argument("--last",type=int);p.add_argument("--step",type=int,default=1)
    p.add_argument("--confirm-cfr",action="store_true");p.add_argument("--context",action="store_true")
    args=p.parse_args()
    live=any(v is not None for v in (args.project,args.video,args.video_sha256,args.track,args.first,args.last))
    if live:
        if not all(v is not None for v in (args.project,args.video,args.video_sha256,args.track,args.first,args.last)) or not args.confirm_cfr:
            p.error("Live mode requires project, video, expected SHA-256, track revisions, frame range and CFR confirmation")
        from src.database.connection import SessionLocal
        from src.services.behaviour_clip_service import BehaviourClipService
        path,plan=BehaviourClipService(SessionLocal).prepare(args.project,args.video,args.video_sha256,
            ClipRange(args.first,args.last,args.step),tuple(sorted(args.track,key=lambda t:t.track_id)),
            confirmed_cfr=True,policy=ClipPolicy(include_context=args.context))
        data=report(extract_clip(path,plan),False)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"synthetic.avi";create_video(path)
            data=report(extract_clip(path,synthetic_plan(path),SyntheticPoseExtractor()),True)
    print(json.dumps(data,indent=2));return 0

if __name__=="__main__":
    raise SystemExit(main())
