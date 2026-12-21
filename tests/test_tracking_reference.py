"""Reference models, canonical JSON, split checks and curated MOT conversion."""
from dataclasses import replace
from hashlib import sha256
import json

import pytest

from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    ReferenceTrackBox, TrackingReferenceFrame, TrackingReference, TrackingReferenceDataset,
    TrackingReferenceError, load_tracking_reference, load_tracking_reference_dataset,
    validate_disjoint_tracking_datasets, import_curated_mot_reference,
)
from scripts.prepare_tracking_reference import main


def box(identity=101, class_id=0, visibility=None):
    return ReferenceTrackBox(identity, class_id, BoundingBox(10,20,30,50), visibility)


def frame(index, boxes=()):
    return TrackingReferenceFrame(index,320,240,"approved",True,boxes)


def ref(**kwargs):
    values=dict(reference_id="sequence-a",reference_version="v1",video_id=1,
                source_sha256="a"*64,frame_step=1,origin="reviewed",
                annotation_provenance="test-only",
                classes=(EvaluationClass(0,"person"),),
                frames=(frame(0,(box(),)),frame(1),frame(2,(box(),box(202,visibility=.4)))))
    return TrackingReference(**(values|kwargs))


def dataset(**kwargs):
    return TrackingReferenceDataset(**(dict(dataset_id="study",dataset_version="v1",split="development",
                                            sequences=(ref(),))|kwargs))


def test_reference_counts_and_round_trip():
    original=ref()
    assert original.track_count==2 and original.box_count==3 and original.empty_frame_count==1
    assert TrackingReference.from_dict(original.to_dict())==original
    assert len(original.content_sha256)==64


def test_dataset_hash_and_order():
    first,second=ref(),ref(reference_id="sequence-b",video_id=2,source_sha256="b"*64)
    a=dataset(sequences=(first,second))
    b=dataset(sequences=(second,first))
    assert a==b
    assert a.content_sha256==b.content_sha256
    assert TrackingReferenceDataset.from_dict(a.to_dict())==a


def test_frame_and_box_order_canonical():
    original=ref()
    reversed_frames=tuple(replace(f,boxes=tuple(reversed(f.boxes))) for f in reversed(original.frames))
    assert replace(original,frames=reversed_frames).content_sha256==original.content_sha256


def test_reference_hash_changes_with_identity_and_visibility():
    original=ref()
    new=ref(frames=(frame(0,(box(111),)),frame(1),frame(2,(box(111),box(202,visibility=.4)))))
    assert original.content_sha256!=new.content_sha256
    assert box(101,visibility=0).visibility_fraction == 0
    assert box(101,visibility=1).visibility_fraction == 1


@pytest.mark.parametrize("changes",[
 {"reference_track_id":0},{"reference_track_id":True},{"reference_track_id":-1},
 {"class_id":-1},{"class_id":False},{"bbox":None},
 {"visibility_fraction":-0.1},{"visibility_fraction":1.1},{"visibility_fraction":True},
 {"visibility_fraction":float("inf")},{"visibility_fraction":float("nan")},{"visibility_fraction":"0.5"},
])
def test_bad_box(changes):
    with pytest.raises(TrackingReferenceError):
        replace(box(),**changes)


@pytest.mark.parametrize("changes",[
 {"frame_index":-1},{"frame_index":True},{"frame_width":0},{"frame_height":True},
 {"validation_status":"pending"},{"exhaustive":False},{"exhaustive":1},{"boxes":None},
 {"boxes":(box(),box())},
 {"boxes":(ReferenceTrackBox(1,0,BoundingBox(0,0,321,240)),)},
])
def test_bad_frame(changes):
    with pytest.raises(TrackingReferenceError):
        replace(frame(0,(box(),)),**changes)


@pytest.mark.parametrize("changes",[
 {"reference_id":""},{"reference_version":None},{"video_id":0},{"video_id":True},
 {"source_sha256":"A"*64},{"source_sha256":"a"*63},{"frame_step":0},{"frame_step":True},
 {"origin":"algorithm"},{"annotation_provenance":" "},{"annotation_sha256":"bad"},
 {"metadata_sha256":"bad"},{"origin":"motchallenge_curated"},
 {"classes":()},{"classes":(EvaluationClass(0,"person"),EvaluationClass(0,"bike"))},
 {"classes":(EvaluationClass(0,"person"),EvaluationClass(1,"person"))},
 {"frames":()},{"frames":(frame(0),frame(0))},{"frames":(frame(0),frame(2))},
 {"frames":(frame(0),replace(frame(1),frame_width=640))},
 {"frames":(frame(0,(box(class_id=1),)),)},
])
def test_bad_reference(changes):
    with pytest.raises(TrackingReferenceError):
        ref(**changes)


def test_constant_class_for_identity_across_gap():
    with pytest.raises(TrackingReferenceError,match="changed class"):
        ref(classes=(EvaluationClass(0,"person"),EvaluationClass(1,"bike")),
            frames=(frame(0,(box(),)),frame(1),frame(2,(box(class_id=1),))))


def test_nonzero_start_and_sample_step():
    result=ref(frame_step=3,frames=(frame(5),frame(8,(box(),)),frame(11)))
    assert result.frames[0].frame_index==5
    assert result.track_count==1
    assert result.empty_frame_count==2


def test_all_empty_is_valid():
    result=ref(frames=(frame(0),frame(1)))
    assert result.track_count==result.box_count==0


@pytest.mark.parametrize("changes",[
 {"dataset_id":""},{"dataset_version":""},{"split":"train"},{"sequences":()},
 {"sequences":(ref(),ref(reference_id="b",video_id=2))},
 {"sequences":(ref(),ref(reference_id="b",source_sha256="b"*64))},
 {"sequences":(ref(),ref(video_id=2,source_sha256="b"*64))},
 {"sequences":(ref(),ref(reference_id="b",video_id=2,source_sha256="b"*64,
    classes=(EvaluationClass(0,"person"),EvaluationClass(1,"car"))))},
 {"split":"test","sequences":(ref(origin="synthetic"),)},
 {"split":"validation","sequences":(ref(origin="synthetic"),)},
])
def test_invalid_dataset(changes):
    with pytest.raises(TrackingReferenceError):
        dataset(**changes)


@pytest.mark.parametrize("same_hash,same_video", [(True,False),(False,True),(True,True)])
def test_split_overlap(same_hash,same_video):
    other=ref(reference_id="b",video_id=1 if same_video else 2,source_sha256="a"*64 if same_hash else "b"*64)
    with pytest.raises(TrackingReferenceError,match="overlap"):
        validate_disjoint_tracking_datasets(dataset(),dataset(split="test",sequences=(other,)))


def test_split_disjoint_and_same_split():
    other=ref(reference_id="b",video_id=2,source_sha256="b"*64)
    validate_disjoint_tracking_datasets(dataset(),dataset(split="validation",sequences=(other,)))
    validate_disjoint_tracking_datasets(dataset(),dataset(dataset_version="v2"))


def test_load_json_and_cli(tmp_path,capsys):
    path=tmp_path/"dataset.json"
    original=dataset()
    path.write_text(json.dumps(original.to_dict()),encoding="utf-8-sig")
    assert load_tracking_reference_dataset(path)==original
    assert main(["validate","--dataset",str(path)])==0
    report=json.loads(capsys.readouterr().out)
    assert report["content_sha256"]==original.content_sha256
    assert report["sequences"][0]["reference_tracks"]==2
    path.write_text(json.dumps(ref().to_dict()),encoding="utf-8")
    assert load_tracking_reference(path)==ref()


@pytest.mark.parametrize("value", ['{"x":1,"x":2}','{"x":NaN}','{"x":Infinity}','{bad'])
def test_invalid_json(tmp_path,value):
    path=tmp_path/"bad.json"
    path.write_text(value)
    with pytest.raises(TrackingReferenceError):
        load_tracking_reference_dataset(path)


@pytest.mark.parametrize("mutate", [
 lambda x:x.update(schema_version=True),
 lambda x:x.update(extra_field=1),
 lambda x:x.pop("sequences"),
 lambda x:x["sequences"][0].update(schema_version=2),
 lambda x:x["sequences"][0]["frames"][0]["boxes"][0].update(bbox_xyxy=[1,2,3]),
 lambda x:x["sequences"][0]["frames"][0]["boxes"][0].update(bbox_xyxy=[3,2,1,1]),
 lambda x:x["sequences"][0]["classes"][0].update(class_id=True),
])
def test_strict_dict(mutate):
    value=dataset().to_dict()
    mutate(value)
    with pytest.raises(TrackingReferenceError):
        TrackingReferenceDataset.from_dict(value)


def mot_files(tmp_path, rows="1,7,11,21,20,30,1,1,0.5\n3,7,13,22,20,30,1,1,1\n",
              metadata="[Sequence]\nname=test\nseqLength=3\nimWidth=320\nimHeight=240\nframeRate=25\n"):
    gt=tmp_path/"gt.txt";seq=tmp_path/"seqinfo.ini"
    gt.write_text(rows);seq.write_text(metadata)
    return gt,seq


def convert(gt,seq,**changes):
    params=dict(reference_id="curated",reference_version="1",video_id=1,
                source_sha256="a"*64,annotation_provenance="test fixture",
                approved_exhaustive=True)
    return import_curated_mot_reference(gt,seq,**(params|changes))


def test_mot_coordinate_conversion_and_hashes(tmp_path):
    gt,seq=mot_files(tmp_path)
    result=convert(gt,seq)
    assert result.origin=="motchallenge_curated"
    assert result.annotation_sha256==sha256(gt.read_bytes()).hexdigest()
    assert result.metadata_sha256==sha256(seq.read_bytes()).hexdigest()
    assert [f.frame_index for f in result.frames]==[0,1,2]
    assert result.frames[0].boxes[0].bbox.to_xyxy()==(10,20,30,50)
    assert result.frames[0].boxes[0].reference_track_id==7
    assert result.frames[0].boxes[0].class_id==0
    assert result.frames[0].boxes[0].visibility_fraction==.5
    assert result.frames[1].boxes==()
    assert result.track_count==1


@pytest.mark.parametrize("row",[
 "1,7,11,21,20,30,0,1,0.5","1,7,11,21,20,30,1,8,0.5",
 "0,7,11,21,20,30,1,1,0.5","4,7,11,21,20,30,1,1,0.5",
 "1,0,11,21,20,30,1,1,0.5","1,7,0,21,20,30,1,1,0.5",
 "1,7,11,21,0,30,1,1,0.5","1,7,11,21,500,30,1,1,0.5",
 "1,7,NaN,21,20,30,1,1,0.5","1,7,11,21,20,30,1,1,1.5",
 "1,7,11,21,20,30,1,1,0.5,-1","1,7,11,21,20,30,1,1,NaN",
 "1,7,11,21,20,30,1,1,0.5\n1,7,11,21,20,30,1,1,0.5",
 ",,,,,,,,",
])
def test_invalid_mot_rows(tmp_path,row):
    gt,seq=mot_files(tmp_path,rows=row)
    with pytest.raises(TrackingReferenceError):
        convert(gt,seq)


@pytest.mark.parametrize("metadata",["[Sequence]\nseqLength=3", "[Other]\nseqLength=3",
 "[Sequence]\nseqLength=0\nimWidth=320\nimHeight=240\nframeRate=25",
 "[Sequence]\nseqLength=3\nimWidth=320\nimHeight=240\nframeRate=nan"])
def test_invalid_mot_metadata(tmp_path,metadata):
    gt,seq=mot_files(tmp_path,metadata=metadata)
    with pytest.raises(TrackingReferenceError):
        convert(gt,seq)


def test_explicit_mot_review_required(tmp_path):
    gt,seq=mot_files(tmp_path)
    with pytest.raises(TrackingReferenceError,match="review"):
        convert(gt,seq,approved_exhaustive=False)


def test_cli_import_no_overwrite(tmp_path,capsys):
    gt,seq=mot_files(tmp_path)
    output=tmp_path/"out.json"
    args=["import-mot","--gt",str(gt),"--seqinfo",str(seq),"--output",str(output),
          "--dataset-id","d","--dataset-version","1","--reference-id","s","--reference-version","1",
          "--video-id","1","--source-sha256","a"*64,"--annotation-provenance","test fixture",
          "--split","development","--approved-exhaustive"]
    assert main(args)==0
    first=output.read_bytes()
    assert load_tracking_reference_dataset(output).sequences[0].track_count==1
    assert main(args)==1
    assert output.read_bytes()==first
    capsys.readouterr()


def test_mot_empty_sequence_requires_review_and_preserves_every_frame(tmp_path):
    gt,seq=mot_files(tmp_path,rows="")
    result=convert(gt,seq)
    assert result.box_count==0 and result.empty_frame_count==3
    assert [f.frame_index for f in result.frames]==[0,1,2]
