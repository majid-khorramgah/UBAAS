"""Pure interface, inference boundary and provenance tests; no weights or database."""
from dataclasses import replace
import pytest
from src.annotation import EventKind
from src.behaviour import *
from scripts.demo_behaviour_recognition import synthetic_window, ScriptedDemoRecognizer


@pytest.fixture
def window():
    return synthetic_window()


@pytest.fixture
def backend():
    return ScriptedDemoRecognizer()


@pytest.mark.parametrize("bad",[True,0,-1,1.2,"1"])
def test_track_id(bad):
    with pytest.raises(RecognitionError):TrackSample(bad,(0,0,1,1))


@pytest.mark.parametrize("box",[(0,0,0,1),(0,1,1,0),(-.1,0,1,1),(0,0,2,1),
                                (0,0,1,float("nan")),[0,0,1,1],(0,0,1)])
def test_bad_box(box):
    with pytest.raises(RecognitionError):TrackSample(1,box)


@pytest.mark.parametrize("size,data",[((1,1),b""),((0,1),b""),((1,1),bytearray(3)),
                                      ((2,1),b"123")])
def test_bad_pixels(size,data):
    with pytest.raises(RecognitionError):RGBCrop(*size,data)


@pytest.mark.parametrize("score",[True,-.01,1.01,float("nan"),float("inf"),"0.5",10**1000])
def test_invalid_score(score):
    with pytest.raises(RecognitionError):ModelCandidate(1,0,1,score)


@pytest.mark.parametrize("changes",[
    dict(project_id=0),dict(video_id=True),dict(video_sha256="bad"),dict(track_ids=(101,101)),
    dict(track_ids=(102,)),dict(start=-1),dict(end=1),dict(frames=()),
])
def test_window_invalid(window,changes):
    with pytest.raises(RecognitionError):replace(window,**changes)


def test_frame_sequence(window):
    with pytest.raises(RecognitionError):replace(window,frames=window.frames[::-1])
    with pytest.raises(RecognitionError):replace(window,frames=(window.frames[0],window.frames[0]))
    with pytest.raises(RecognitionError):FrameSample(0,0,(window.frames[0].tracks[0],)*2)


def test_gap_preserved(window):
    gap=replace(window,frames=(window.frames[0],FrameSample(1,1),window.frames[2]))
    assert gap.frames[1].tracks==()
    assert gap.content_sha256!=window.content_sha256


def test_content_digest(window):
    assert window.content_sha256==synthetic_window().content_sha256
    assert replace(window,video_sha256="b"*64).content_sha256!=window.content_sha256
    assert replace(window,video_id=2).content_sha256!=window.content_sha256
    crop=RGBCrop(1,1,b"abc")
    altered=replace(window,frames=(replace(window.frames[0],tracks=(replace(window.frames[0].tracks[0],rgb=crop),)),)+window.frames[1:])
    assert altered.content_sha256!=window.content_sha256
    assert altered.frames[0].tracks[0].rgb.fingerprint()!=RGBCrop(1,1,b"abd").fingerprint()


def test_pose():
    pose=Pose("coco17-test",(Keypoint(.5,.4,.9),None))
    assert pose.points[1] is None
    with pytest.raises(RecognitionError):Pose("schema",(None,))
    with pytest.raises(RecognitionError):Keypoint(1.1,0,1)


def test_multi_label(window,backend):
    result=recognize(backend,window)
    assert [c.category_id for c in result.suggestions]==[1,2]
    assert len(result.candidates)==3
    assert sum(c.score for c in result.suggestions)>1
    assert result.track_ids==(101,) and not result.eligible_for_training
    assert result.input_sha256==window.content_sha256
    assert result.model==backend.spec


def test_threshold(window,backend):
    r=recognize(backend,window,ThresholdPolicy(0,((2,.73),(1,.81))))
    assert {c.category_id for c in r.suggestions}=={1,3}
    assert len(r.candidates)==3
    with pytest.raises(RecognitionError):recognize(backend,window,ThresholdPolicy(.1,((999,.5),)))


@pytest.mark.parametrize("overrides", [((1,.5),(1,.6)),((True,.5),),((1,float("nan")),),[(1,.5)]])
def test_invalid_thresholds(overrides):
    with pytest.raises(RecognitionError):ThresholdPolicy(.5,overrides)


def test_project_mismatch(window,backend):
    with pytest.raises(RecognitionError):recognize(backend,replace(window,project_id=2))


def test_model_versions(window,backend):
    r=RecognizerRegistry()
    key=r.register(backend)
    with pytest.raises(RecognitionError):r.register(backend)
    b2=ScriptedDemoRecognizer();b2.spec=replace(backend.spec,version="v2")
    k2=r.register(b2)
    assert len(r.list(1))==2 and not r.list(2)
    assert r.predict(k2,window).model.version=="v2"
    r.remove(key)
    with pytest.raises(RecognitionError):r.predict(key,window)
    assert r.predict(k2,window).model.version=="v2"


def test_mutated_backend(window,backend):
    r=RecognizerRegistry();key=r.register(backend)
    backend.spec=replace(backend.spec,version="other")
    with pytest.raises(RecognitionError):r.predict(key,window)


@pytest.mark.parametrize("change", [dict(labels=()),dict(min_frames=0),dict(weights_sha256="bad"),
    dict(modalities=(Modality.POSE,)),dict(modalities=(Modality.BOX,Modality.BOX)),
    dict(pose_schema="not-used")])
def test_invalid_spec(backend,change):
    with pytest.raises(RecognitionError):replace(backend.spec,**change)


def test_duplicate_labels(backend):
    with pytest.raises(RecognitionError):replace(backend.spec,labels=(backend.spec.labels[0],)*2)


@pytest.mark.parametrize("modality",[Modality.RGB,Modality.CONTEXT_RGB,Modality.POSE])
def test_required_modalities(window,backend,modality):
    backend.spec=replace(backend.spec,modalities=(modality,),pose_schema="coco17" if modality is Modality.POSE else None)
    with pytest.raises(RecognitionError):recognize(backend,window)


def test_pose_schema_mismatch(window,backend):
    pose=Pose("other",(Keypoint(.2,.2,1),))
    w=replace(window,frames=tuple(replace(f,tracks=(replace(f.tracks[0],pose=pose),)) for f in window.frames))
    backend.spec=replace(backend.spec,modalities=(Modality.POSE,),pose_schema="coco17")
    with pytest.raises(RecognitionError):recognize(backend,w)


def test_rgb_available(window,backend):
    crop=RGBCrop(1,1,b"123")
    w=replace(window,frames=tuple(replace(f,tracks=(replace(f.tracks[0],rgb=crop),),context_rgb=crop) for f in window.frames))
    backend.spec=replace(backend.spec,modalities=(Modality.RGB,Modality.CONTEXT_RGB))
    assert len(recognize(backend,w).candidates)==3


@pytest.mark.parametrize("output",[
    (ModelCandidate(99,0,1,.9),),
    (ModelCandidate(1,0,0,.9),),
    (ModelCandidate(1,0,3,.9),),
    (ModelCandidate(1,0,1,.9),ModelCandidate(1,0,1,.8)),
    (ModelCandidate(2,.1,.9,.9),),
    [ModelCandidate(1,0,1,.9)],
    None,
])
def test_invalid_backend_output(window,backend,output):
    backend.predict=lambda w:output
    with pytest.raises(RecognitionError):recognize(backend,window)


def test_empty_output(window,backend):
    backend.predict=lambda w:()
    assert recognize(backend,window).suggestions==()


def test_repeated_behaviour(window,backend):
    backend.predict=lambda w:(ModelCandidate(2,2,2,.8),ModelCandidate(2,0,0,.9))
    assert [c.start for c in recognize(backend,window).suggestions]==[0,2]


def test_multi_target(window,backend):
    t2=TrackSample(102,(.5,.1,.8,.9))
    w=replace(window,track_ids=(101,102),frames=tuple(replace(f,tracks=f.tracks+(t2,)) for f in window.frames))
    with pytest.raises(RecognitionError):recognize(backend,w)
    labels=(BehaviourLabel(4,"SOCIAL",1,TargetKind.MULTI_TRACK,operational_profile="SOCIAL_V1"),
        BehaviourLabel(5,"GROUP",1,TargetKind.MULTI_TRACK,(EventKind.DURATION,),operational_profile="GROUP_V1"))
    backend.spec=replace(backend.spec,labels=labels,min_frames=2)
    backend.predict=lambda w:(ModelCandidate(4,1,1,.65),ModelCandidate(5,0,2,.75))
    assert len(recognize(backend,w).suggestions)==2
    gap=replace(w,frames=(w.frames[0],replace(w.frames[1],tracks=(t2,)),replace(w.frames[2],tracks=(t2,))))
    with pytest.raises(RecognitionError):recognize(backend,gap)


def test_operational_requires_multi():
    with pytest.raises(RecognitionError):BehaviourLabel(1,"SOCIAL",1,TargetKind.INDIVIDUAL,operational_profile="SOCIAL_V1")
    with pytest.raises(RecognitionError):BehaviourLabel(1,"GROUP",1,TargetKind.MULTI_TRACK,operational_profile="GROUP_V1")


def test_backend_exception_not_silent(window,backend):
    def fail(_):raise RuntimeError("model failed")
    backend.predict=fail
    with pytest.raises(RuntimeError,match="model failed"):recognize(backend,window)


@pytest.mark.parametrize("code",["SOCIAL","GROUP","walk","bad-code"])
def test_profile_or_code_required(code):
    with pytest.raises(RecognitionError):BehaviourLabel(1,code,1,TargetKind.INDIVIDUAL)


def test_current_catalogue_binding(backend):
    from src.annotation import EventCategoryChoice
    catalogue=tuple(EventCategoryChoice(l.category_id,l.definition_version,l.code,l.code) for l in backend.spec.labels)
    verify_label_catalogue(backend.spec,catalogue)
    with pytest.raises(RecognitionError):verify_label_catalogue(backend.spec,catalogue[:-1])
    with pytest.raises(RecognitionError):verify_label_catalogue(backend.spec,(replace(catalogue[0],definition_version=2),)+catalogue[1:])
    with pytest.raises(RecognitionError):verify_label_catalogue(backend.spec,catalogue+(catalogue[0],))
