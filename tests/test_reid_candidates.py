import pytest
from src.reid.candidates import TrackEndpoint, propose_continuity
from src.reid.gallery import TrackKey


def endpoint(track=1, frame=1, time=1., x=10., video=1, session='s'):
    return TrackEndpoint(TrackKey(video, session, track), frame, time, x, 10.)


def propose(a,b):
    return propose_continuity(a,b,max_gap_seconds=2,max_distance_pixels=20)


def test_pending():
    p=propose(endpoint(),endpoint(2,2,2.,15.))
    assert (p.status,p.gap_seconds,p.distance_pixels)==('pending',1.,5.)


@pytest.mark.parametrize('b',[endpoint(1,2,2.),endpoint(2,2,2.,video=2),endpoint(2,2,2.,session='other'),endpoint(2,1,2.),endpoint(2,2,1.),endpoint(2,2,4.),endpoint(2,2,2.,31.)])
def test_reject(b):
    assert propose(endpoint(),b) is None


@pytest.mark.parametrize('limit',[0,-1,float('nan'),float('inf'),True])
def test_invalid_limit(limit):
    with pytest.raises(ValueError):
        propose_continuity(endpoint(),endpoint(2,2,2.),max_gap_seconds=limit,max_distance_pixels=20)


def test_boundary():
    assert propose(endpoint(),endpoint(2,3,3.,30.)) is not None
