from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest
from src.behaviour.clip_extraction import *
from src.behaviour import Keypoint,Pose,RecognitionError
from scripts.demo_behaviour_clip import create_video,synthetic_plan,SyntheticPoseExtractor,report

@pytest.fixture
def clip(tmp_path):
    path=tmp_path/"test.avi";create_video(path)
    return path,synthetic_plan(path)


@pytest.mark.parametrize("args",[(-1,1,1),(3,2,1),(0,1,0),(0,1,True),(False,1,1),(0,256,1),(0,MAX_SOURCE_INDEX+1,1)])
def test_bad_range(args):
    with pytest.raises(RecognitionError):ClipRange(*args)


def test_sampling():
    assert ClipRange(2,9,3).indices==(2,5,8)


@pytest.mark.parametrize("change",[dict(max_crop_side=0),dict(max_crop_side=1025),dict(min_crop_side=225),
    dict(max_output_bytes=MAX_OUTPUT_BYTES+1),dict(include_context=1),dict(min_joint_score=float("nan"))])
def test_bad_policy(change):
    with pytest.raises(RecognitionError):ClipPolicy(**change)


@pytest.mark.parametrize("change",[dict(fps=0),dict(fps=float("inf")),dict(confirmed_cfr=False),
    dict(duration=0),dict(video_sha256="wrong"),dict(width=1000000)])
def test_bad_source(clip,change):
    with pytest.raises(RecognitionError):replace(clip[1].source,**change)


@pytest.mark.parametrize("coords",[(0,0,0,1),(-1,0,2,3),(0,1,2,float("nan")),[0,0,1,1]])
def test_bad_coordinates(coords):
    with pytest.raises(RecognitionError):BoxEvidence(1,1,coords)


@pytest.mark.parametrize("change",[dict(box=None,gap=None),dict(gap="made_up"),dict(box=BoxEvidence(1,1,(0,0,2,2)),gap="missing_box")])
def test_bad_gap(change):
    with pytest.raises(RecognitionError):TrackFramePlan(1,**change)


def test_invalid_plan(clip):
    _,p=clip
    with pytest.raises(RecognitionError):replace(p,frames=p.frames[:-1])
    with pytest.raises(RecognitionError):replace(p,tracks=p.tracks[::-1])
    with pytest.raises(RecognitionError):replace(p,span=ClipRange(0,6))
    with pytest.raises(RecognitionError):replace(p,frames=(replace(p.frames[0],tracks=p.frames[0].tracks[:1]),)+p.frames[1:])
    bad=TrackFramePlan(1,BoxEvidence(100,1,(0,0,65,40)))
    with pytest.raises(RecognitionError):replace(p,frames=(replace(p.frames[0],tracks=(bad,p.frames[0].tracks[1])),)+p.frames[1:])


def test_real_video_crops(clip):
    path,plan=clip
    result=extract_clip(path,plan)
    w=result.window
    assert [f.frame_index for f in w.frames]==list(range(6))
    assert w.track_ids==(1,2)
    assert w.frames[2].tracks[0].track_id==1 and len(w.frames[2].tracks)==1
    assert w.frames[2].context_rgb is None
    assert w.frames[0].context_rgb is not None
    crop=w.frames[0].tracks[0].rgb
    assert (crop.width,crop.height)==(16,32)
    pixels=np.frombuffer(crop.pixels,np.uint8).reshape(32,16,3)
    assert pixels[10,7,0]>200 and pixels[10,7,2]<40 # RGB, not BGR
    assert result.gaps==(ClipGap(2,2,"missing_box"),)
    assert result.stored_pixel_bytes==sum(len(c.pixels) for f in w.frames for c in
        ([t.rgb for t in f.tracks]+[f.context_rgb]) if c is not None)


def test_resize_preserves_aspect(clip):
    path,p=clip;r=extract_clip(path,replace(p,policy=ClipPolicy(max_crop_side=16)))
    assert (r.window.frames[0].tracks[0].rgb.width,r.window.frames[0].tracks[0].rgb.height)==(8,16)
    assert all(f.context_rgb is None for f in r.window.frames)


def test_frame_sampling(clip):
    path,p=clip
    plan=replace(p,span=ClipRange(1,5,2),frames=tuple(p.frames[i] for i in (1,3,5)))
    r=extract_clip(path,plan)
    assert [f.timestamp for f in r.window.frames]==[.1,.3,.5]


def test_hash_and_fps_validation(clip):
    path,p=clip
    with pytest.raises(ValueError,match="SHA-256"):extract_clip(path,replace(p,source=replace(p.source,video_sha256="a"*64)))
    with pytest.raises(ValueError,match="FPS"):extract_clip(path,replace(p,source=replace(p.source,fps=20)))
    with pytest.raises(ValueError,match="dimensions"):extract_clip(path,replace(p,source=replace(p.source,width=65)))


def test_memory_limit(clip):
    path,p=clip
    with pytest.raises(RecognitionError,match="memory"):extract_clip(path,replace(p,policy=ClipPolicy(max_output_bytes=2)))


def test_missing_entire_track(clip):
    path,p=clip
    frames=tuple(replace(f,tracks=(f.tracks[0],TrackFramePlan(2,gap="missing_box"))) for f in p.frames)
    with pytest.raises(RecognitionError,match="Each requested track"):extract_clip(path,replace(p,frames=frames))


def test_pose_extractor(clip):
    path,p=clip;r=extract_clip(path,p,SyntheticPoseExtractor())
    assert r.pose_spec.schema=="synthetic-three-joints"
    assert r.window.frames[0].tracks[0].pose.points[2] is None
    r2=extract_clip(path,replace(p,policy=ClipPolicy(min_joint_score=.95)),SyntheticPoseExtractor())
    assert all(t.pose is None for f in r2.window.frames for t in f.tracks)
    assert sum(g.reason=="pose_missing" for g in r2.gaps)==11


def test_bad_pose_schema(clip):
    path,p=clip;b=SyntheticPoseExtractor()
    b.extract=lambda crop:Pose("other",(Keypoint(.5,.5,1),))
    with pytest.raises(RecognitionError,match="schema"):extract_clip(path,p,b)


def test_pose_failure_propagates(clip):
    path,p=clip;b=SyntheticPoseExtractor()
    def fail(_):raise RuntimeError("backend failed")
    b.extract=fail
    with pytest.raises(RuntimeError,match="backend failed"):extract_clip(path,p,b)


def test_deterministic_fingerprint_and_no_pixels_in_report(clip):
    path,p=clip
    a=extract_clip(path,p,SyntheticPoseExtractor());b=extract_clip(path,p,SyntheticPoseExtractor())
    assert a.window.content_sha256==b.window.content_sha256
    data=report(a,True)
    assert "pixels" not in repr(data).lower()
    assert data["synthetic"] and data["window_sha256"]==a.window.content_sha256


@pytest.fixture
def db_clip(tmp_path):
    from uuid import uuid4
    from sqlalchemy import delete
    from src.database.connection import SessionLocal
    from src.database.models import Project,Video
    from src.services import TrackService,BoundingBoxService
    path=tmp_path/"db.avi";create_video(path);p=synthetic_plan(path)
    with SessionLocal.begin() as s:
        project=Project(name=f"clip-{uuid4()}");s.add(project);s.flush()
        video=Video(project_id=project.id,filename=path.name,file_path=str(path),duration=.6,fps=10,width=64,height=48)
        s.add(video);s.flush();pid,vid=project.id,video.id
    approval=dict(confirmed=True,reviewer_id="researcher",reason="Observed")
    try:
        track=TrackService(SessionLocal).create(pid,vid,"TEST",0,.5)
        svc=BoundingBoxService(SessionLocal)
        box=svc.create(pid,vid,track.track_id,frame_number=0,coordinates=(8,8,24,40),**approval)
        svc.create(pid,vid,track.track_id,frame_number=2,coordinates=(10,8,26,40),**approval)
        yield pid,vid,track.track_id,box,p.source.video_sha256,path,approval
    finally:
        with SessionLocal.begin() as s:s.execute(delete(Project).where(Project.id==pid))


def test_db_snapshot_and_deleted_gap(db_clip):
    from src.database.connection import SessionLocal
    from src.database.models import Track
    from src.services import BehaviourClipService,BoundingBoxService
    pid,vid,tid,box,h,path,approval=db_clip
    with SessionLocal() as s:rev=s.get(Track,tid).revision
    svc=BehaviourClipService(SessionLocal)
    _,plan=svc.prepare(pid,vid,h,ClipRange(0,3),(TrackRevision(tid,rev),),confirmed_cfr=True)
    assert plan.frames[0].tracks[0].box.box_id==box.box_id
    assert plan.frames[1].tracks[0].gap=="missing_box"
    assert extract_clip(path,plan).window.track_ids==(tid,)
    BoundingBoxService(SessionLocal).change(pid,vid,tid,box.box_id,operation="delete",expected_revision=box.revision,**approval)
    with SessionLocal() as s:rev=s.get(Track,tid).revision
    _,updated=svc.prepare(pid,vid,h,ClipRange(0,3),(TrackRevision(tid,rev),),confirmed_cfr=True)
    assert updated.frames[0].tracks[0].gap=="deleted_box"
    assert plan.frames[0].tracks[0].box is not None


def test_db_stale_and_wrong_scope(db_clip):
    from src.database.connection import SessionLocal
    from src.services import BehaviourClipService
    from src.services.track_service import TrackRevisionConflict
    from src.services.exceptions import EntityNotFoundError
    pid,vid,tid,box,h,path,approval=db_clip
    svc=BehaviourClipService(SessionLocal)
    with pytest.raises(TrackRevisionConflict):svc.prepare(pid,vid,h,ClipRange(0,3),(TrackRevision(tid,1),),confirmed_cfr=True)
    with pytest.raises(EntityNotFoundError):svc.prepare(pid+999999,vid,h,ClipRange(0,3),(TrackRevision(tid,1),),confirmed_cfr=True)


def test_db_visibility_and_recovery(db_clip):
    from src.database.connection import SessionLocal
    from src.database.models import Track
    from src.services import BehaviourClipService,TrackStateService,TrackStateRevisionService
    pid,vid,tid,box,h,path,approval=db_clip
    with SessionLocal() as s:rev=s.get(Track,tid).revision
    decision=TrackStateService(SessionLocal).record(pid,vid,tid,dimension="visibility",state="fully_occluded",
        start_time=0,end_time=.1,expected_revision=rev,**approval)
    svc=BehaviourClipService(SessionLocal)
    _,plan=svc.prepare(pid,vid,h,ClipRange(0,3),(TrackRevision(tid,decision.track_revision),),confirmed_cfr=True)
    assert plan.frames[0].tracks[0].gap=="fully_occluded"
    undone=TrackStateRevisionService(SessionLocal).apply(pid,vid,tid,operation="undo",expected_revision=decision.track_revision,**approval)
    _,plan=svc.prepare(pid,vid,h,ClipRange(0,3),(TrackRevision(tid,undone.track_revision),),confirmed_cfr=True)
    assert plan.frames[0].tracks[0].box is not None


def test_pose_only_called_for_present_crops(clip):
    path,p=clip
    backend=SyntheticPoseExtractor()
    calls=[]
    original=backend.extract
    def counted(crop):
        calls.append(crop.fingerprint())
        return original(crop)
    backend.extract=counted
    extract_clip(path,p,backend)
    assert len(calls)==11


def test_pose_backend_mutation(clip):
    path,p=clip
    backend=SyntheticPoseExtractor()
    original=backend.extract
    def mutate(crop):
        result=original(crop)
        backend.spec=replace(backend.spec,version="v2")
        return result
    backend.extract=mutate
    with pytest.raises(RecognitionError,match="version changed"):
        extract_clip(path,p,backend)


def test_tiny_crop_explicit_gap(clip):
    path,p=clip
    a,b=p.frames[0].tracks
    a=replace(a,box=replace(a.box,coordinates=(1.1,1.1,2.1,2.1)))
    r=extract_clip(path,replace(p,frames=(replace(p.frames[0],tracks=(a,b)),)+p.frames[1:]))
    assert ClipGap(0,1,"small_crop") in r.gaps
    assert r.window.frames[0].context_rgb is None
