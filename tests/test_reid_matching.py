import pytest
from src.reid import (AppearanceGallery, AppearanceEmbedding, ModelIdentity,
                      ObservationKey, TrackKey, compare_tracks)


@pytest.fixture
def gallery():
    model = ModelIdentity('test', '1', 'hash', 2)
    g = AppearanceGallery(model)
    for track, vectors in [(1, [(1, 0), (0, 1)]), (2, [(1, 0), (-1, 0)])]:
        for i, v in enumerate(vectors):
            g.add(AppearanceEmbedding(ObservationKey(1, 's', track, i, float(i)), model, v))
    return g


A, B = TrackKey(1, 's', 1), TrackKey(1, 's', 2)


@pytest.mark.parametrize('strategy,k,expected', [('mean',3,0), ('max',3,1), ('top_k',1,1), ('top_k',2,.5), ('top_k',3,1/3), ('top_k',4,0), ('top_k',10,0)])
def test_scores(gallery, strategy, k, expected):
    r = compare_tracks(gallery,A,B,strategy,k)
    assert r.score == pytest.approx(expected)
    assert r.pair_count == 4
    assert compare_tracks(gallery,B,A,strategy,k).score == pytest.approx(expected)


@pytest.mark.parametrize('key', [A, TrackKey(2,'s',2), TrackKey(1,'other',2), TrackKey(1,'s',99), None])
def test_invalid_key(gallery,key):
    with pytest.raises(ValueError):
        compare_tracks(gallery,A,key)


@pytest.mark.parametrize('strategy,k', [('bad',3), ('mean',0), ('top_k',True), ('top_k',1.5)])
def test_invalid_config(gallery,strategy,k):
    with pytest.raises(ValueError):
        compare_tracks(gallery,A,B,strategy,k)


def test_read_only(gallery):
    before = gallery.keys(), gallery.samples(A), gallery.samples(B)
    compare_tracks(gallery,A,B)
    assert before == (gallery.keys(), gallery.samples(A), gallery.samples(B))
