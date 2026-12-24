import cv2
import numpy as np
import pytest
from src.gui.video_session import VideoSession

@pytest.fixture
def video(tmp_path):
    path=tmp_path/'sample.avi'
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'MJPG'),10,(64,48))
    assert writer.isOpened()
    for i in range(5): writer.write(np.full((48,64,3),i*40,dtype=np.uint8))
    writer.release()
    return path

@pytest.fixture
def session(video):
    s=VideoSession(); s.open(video)
    yield s
    s.close()

def test_first(session):
    assert session.engine.current_frame_index==0
    assert session.frame.mean()<5

def test_seek(session):
    session.seek(3)
    assert session.engine.current_frame_index==3
    assert abs(session.frame.mean()-120)<5

def test_advance(session):
    assert session.advance()
    assert session.engine.current_frame_index==1

def test_end(session):
    session.seek(4)
    assert not session.advance()
    assert session.engine.current_frame_index==4

def test_clamp(session):
    session.seek(-1); assert session.engine.current_frame_index==0
    session.seek(100); assert session.engine.current_frame_index==4

def test_failed_open_preserves(session,tmp_path):
    with pytest.raises(Exception): session.open(tmp_path/'missing.avi')
    assert session.engine.is_opened and session.frame is not None

def test_close(session):
    session.close(); session.close()
    assert session.frame is None and not session.engine.is_opened
    assert not session.advance()

def test_empty_seek():
    with pytest.raises(ValueError): VideoSession().seek(0)

def test_decode_failure(session,monkeypatch):
    monkeypatch.setattr(session.engine,'read_frame',lambda:None)
    with pytest.raises(ValueError): session.seek(1)
    assert session.frame is None and not session.engine.is_opened
