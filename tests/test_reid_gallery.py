import pytest
from src.reid import AppearanceGallery, TrackKey, ModelIdentity, ObservationKey, AppearanceEmbedding, FrameAppearanceResult

MODEL = ModelIdentity('test', 'v1', 'hash', 2)
KEY = TrackKey(1, 'session', 1)

def evidence(frame=0, video=1, session='session', tracker=1, model=MODEL, vector=(1, 0), timestamp=None):
    return AppearanceEmbedding(ObservationKey(video, session, tracker, frame, float(frame) if timestamp is None else timestamp), model, vector)

@pytest.mark.parametrize('capacity', [0, -1, True, 1.5])
def test_invalid_capacity(capacity):
    with pytest.raises(ValueError): AppearanceGallery(MODEL, capacity)

def test_retention():
    g = AppearanceGallery(MODEL, 2)
    assert g.add_many(evidence(i) for i in range(4)) == 4
    assert [s.observation.frame_index for s in g.samples(KEY)] == [2, 3]

def test_duplicate():
    g = AppearanceGallery(MODEL)
    assert g.add(evidence()) == 1
    assert g.add(evidence()) == 0

def test_conflict():
    g = AppearanceGallery(MODEL)
    g.add(evidence())
    with pytest.raises(ValueError): g.add(evidence(vector=(0, 1)))
    assert g.samples(KEY) == (evidence(),)

@pytest.mark.parametrize('kwargs', [{'video':2}, {'session':'other'}, {'tracker':2}])
def test_scope(kwargs):
    g = AppearanceGallery(MODEL)
    g.add_many([evidence(), evidence(**kwargs)])
    assert len(g.keys()) == 2

def test_model_mismatch():
    g = AppearanceGallery(MODEL)
    with pytest.raises(ValueError): g.add(evidence(model=ModelIdentity('test','v2','hash',2)))
    assert not g.keys()

def test_atomic_batch():
    g = AppearanceGallery(MODEL)
    with pytest.raises(ValueError): g.add_many([evidence(1), evidence(0)])
    assert not g.keys()

def test_time_order():
    g = AppearanceGallery(MODEL)
    g.add(evidence(1))
    with pytest.raises(ValueError): g.add(evidence(2,timestamp=1))

def test_evicted_replay():
    g = AppearanceGallery(MODEL, 1)
    g.add_many([evidence(), evidence(1)])
    with pytest.raises(ValueError): g.add(evidence())

def test_frame():
    g = AppearanceGallery(MODEL)
    assert g.add_frame(FrameAppearanceResult((evidence(),), ())) == 1
    assert g.add_frame(FrameAppearanceResult((), ())) == 0

def test_remove_clear():
    g = AppearanceGallery(MODEL)
    g.add(evidence())
    assert g.remove(KEY) == (evidence(),)
    assert g.remove(KEY) == ()
    g.add(evidence())
    g.clear()
    assert not g.keys()

def test_track_limit():
    g = AppearanceGallery(MODEL, max_tracks=1)
    with pytest.raises(ValueError): g.add_many([evidence(), evidence(tracker=2)])
    assert not g.keys()

def test_invalid_key():
    with pytest.raises(ValueError): TrackKey(0,'session',1)

def test_snapshot():
    g = AppearanceGallery(MODEL)
    g.add(evidence())
    snapshot = g.samples(KEY)
    g.add(evidence(1))
    assert snapshot == (evidence(),)
