from dataclasses import replace
import numpy as np
import pytest
from src.detection.models import BoundingBox, Detection, DetectionResult, FrameInput
from src.tracking.models import TrackingInput, TrackingResult, TrackObservation, TrackState, VisibilityStatus, ObservationSource
from src.reid import ExtractionPolicy, ModelIdentity, ReIDExtractor, ReIDError, extract_frame_appearance


class Extractor(ReIDExtractor):
    def __init__(self):
        super().__init__(ModelIdentity('mock', '1', 'mock', 2))
        self.crops = []

    def _extract(self, crop):
        self.crops.append(crop.copy())
        crop[:] = 0
        return [3, 4]


def setup(confidence=.9, name='person', box=BoundingBox(2, 3, 22, 43), state=TrackState.TRACKED, visibility=VisibilityStatus.UNKNOWN):
    frame = FrameInput(7, .7, np.ones((60, 60, 3), dtype=np.uint8))
    d = Detection(box, 0, name, confidence)
    dr = DetectionResult(7, .7, 60, 60, (d,), 'mock', 0)
    obs = TrackObservation.from_detection(4, d, 0, bbox=BoundingBox(0, 0, 10, 10), state=state, visibility=visibility)
    result = TrackingResult.from_detection_result(dr, tracker_name='mock', tracking_session_id='s', observations=[obs], processing_time_ms=0)
    return TrackingInput(dr, frame), result, Extractor()


def test_original_crop_and_provenance():
    s,r,e = setup()
    out = extract_frame_appearance(8,s,r,e)
    assert len(out.embeddings) == 1 and not out.skipped
    assert e.crops[0].shape == (40,20,3)
    assert s.frame.image.all()
    k = out.embeddings[0].observation
    assert (k.video_id,k.tracking_session_id,k.tracker_id,k.frame_index,k.timestamp) == (8,'s',4,7,.7)
    assert out.embeddings[0].vector == pytest.approx((.6,.8))


@pytest.mark.parametrize('kwargs,reason', [({'confidence':.4},'low_confidence'),({'name':'car'},'not_person'),({'box':BoundingBox(1,1,3,4)},'small_crop'),({'state':TrackState.TENTATIVE},'tentative'),({'visibility':VisibilityStatus.OCCLUDED},'occluded')])
def test_skip(kwargs,reason):
    s,r,e = setup(**kwargs)
    out = extract_frame_appearance(1,s,r,e)
    assert not out.embeddings and not e.crops and out.skipped[0].reason == reason


def test_tentative_opt_in():
    s,r,e = setup(state=TrackState.TENTATIVE)
    assert extract_frame_appearance(1,s,r,e,ExtractionPolicy(include_tentative=True)).embeddings


def test_no_detection():
    s,r,e = setup()
    obs = TrackObservation(4,0,'person',BoundingBox(1,1,20,40),ObservationSource.PREDICTED,TrackState.TRACKED)
    out = extract_frame_appearance(1,s,replace(r,observations=(obs,)),e)
    assert out.skipped[0].reason == 'no_detection' and not e.crops


def test_empty():
    s,r,e = setup()
    out = extract_frame_appearance(1,s,replace(r,observations=()),e)
    assert not out.embeddings and not out.skipped


@pytest.mark.parametrize('field,value',[('frame_index',8),('timestamp',.8),('frame_width',61),('detection_model_name','other')])
def test_mismatch(field,value):
    s,r,e = setup()
    with pytest.raises(ValueError):
        extract_frame_appearance(1,s,replace(r,**{field:value}),e)
    assert not e.crops


def test_missing_frame():
    s,r,e = setup()
    with pytest.raises(ValueError):
        extract_frame_appearance(1,TrackingInput(s.detection_result),r,e)


def test_closed():
    s,r,e = setup(); e.close()
    with pytest.raises(ReIDError):
        extract_frame_appearance(1,s,r,e)


@pytest.mark.parametrize('kwargs',[{'min_confidence':True},{'min_confidence':float('nan')},{'min_width':0},{'min_height':1.5},{'include_tentative':1}])
def test_policy(kwargs):
    with pytest.raises(ValueError):
        ExtractionPolicy(**kwargs)
