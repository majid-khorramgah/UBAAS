import numpy as np
import pytest
from src.detection.models import BoundingBox, FrameInput
from src.reid import *

M = ModelIdentity('mock', '1', 'test-only', 2)
K = ObservationKey(1, 'session', 1, 0, 0.)

class Mock(ReIDExtractor):
    def _extract(self, crop):
        crop[:] = 0
        return [3, 4]


def item():
    return ReIDInput(K, FrameInput(0, 0., np.ones((10, 10, 3), dtype=np.uint8)), BoundingBox(1, 2, 5, 6))


def test_extract():
    x = item()
    result = Mock(M).extract(x)
    assert result.vector == pytest.approx((.6, .8))
    assert result.observation == K and result.model == M
    assert x.frame.image.all()

@pytest.mark.parametrize('v', [[0,0], [1], [1,2,3], [float('nan'),1], [float('inf'),1], ['1','2'], [True,False], [[1,2]]])
def test_invalid_vector(v):
    with pytest.raises(ValueError):
        AppearanceEmbedding(K,M,v)

@pytest.mark.parametrize('v', [[1e308,1e308], [1e-300,1e-300], [3,4]])
def test_normalization(v):
    assert np.linalg.norm(AppearanceEmbedding(K,M,v).vector) == pytest.approx(1)

@pytest.mark.parametrize('dim', [0,-1,True,1.5])
def test_invalid_dimension(dim):
    with pytest.raises(ValueError):
        ModelIdentity('m','v','f',dim)

@pytest.mark.parametrize('field,value', [('video_id',0),('tracker_id',-1),('frame_index',True),('timestamp',float('nan')),('timestamp',-1),('tracking_session_id','')])
def test_invalid_key(field,value):
    from dataclasses import replace
    with pytest.raises(ValueError):
        replace(K, **{field:value})


def test_crop():
    assert item().crop().shape == (4,4,3)

@pytest.mark.parametrize('image', [np.zeros((10,10)),np.zeros((10,10,3)),np.zeros((10,10,4),dtype=np.uint8)])
def test_invalid_image(image):
    with pytest.raises(ValueError):
        ReIDInput(K,FrameInput(0,0,image),BoundingBox(1,1,2,2)).crop()


def test_mismatch():
    with pytest.raises(ValueError):
        ReIDInput(K,FrameInput(1,0,item().frame.image),item().bbox).crop()


def test_bounds():
    with pytest.raises(ValueError):
        ReIDInput(K,item().frame,BoundingBox(1,1,11,11)).crop()


def test_similarity():
    a = AppearanceEmbedding(K,M,[1,0])
    assert cosine_similarity(a,a) == 1
    assert cosine_similarity(a,AppearanceEmbedding(K,M,[-1,0])) == -1
    with pytest.raises(ValueError):
        cosine_similarity(a,AppearanceEmbedding(K,ModelIdentity('mock','2','test-only',2),[1,0]))


def test_close():
    with Mock(M) as extractor:
        assert not extractor.is_closed
    extractor.close()
    with pytest.raises(ReIDError):
        extractor.extract(item())


def test_backend_error():
    class Broken(Mock):
        def _extract(self,crop):
            return [0,0]
    with pytest.raises(ReIDError):
        Broken(M).extract(item())
