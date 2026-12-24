import cv2,numpy as np,pytest
from pathlib import Path
from src.database.connection import SessionLocal
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.video_catalogue_service import VideoCatalogue,hash_file

def tiny_video(path):
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
    assert writer.isOpened()
    for i in range(5):writer.write(np.full((48,64,3),i*30,np.uint8))
    writer.release()
    return path

def test_real_import_and_archive(tmp_path):
    p=ProjectCatalogue(SessionLocal).create("Media test")
    svc=VideoCatalogue(SessionLocal)
    record=svc.import_video(p.id,tiny_video(tmp_path/"video.avi"))
    assert record.width==64 and record.height==48
    assert record.content_sha256==hash_file(record.path)
    assert svc.get(p.id,record.id)==record
    assert svc.update(record,archive=True).archived
    assert Path(record.path).exists()
    assert not svc.list(p.id)

def test_relink_mismatch(tmp_path):
    p=ProjectCatalogue(SessionLocal).create("Relink test")
    svc=VideoCatalogue(SessionLocal)
    r=svc.import_video(p.id,tiny_video(tmp_path/"video.avi"))
    different=Path(r.path).parent/"different.avi";different.write_bytes(b"not equal")
    with pytest.raises(ValueError):svc.update(r,relink=different)

def test_cross_project_blocked(tmp_path):
    p=ProjectCatalogue(SessionLocal).create("First")
    q=ProjectCatalogue(SessionLocal).create("Second")
    svc=VideoCatalogue(SessionLocal);r=svc.import_video(p.id,tiny_video(tmp_path/"video.avi"))
    with pytest.raises(ValueError):svc.get(q.id,r.id)
