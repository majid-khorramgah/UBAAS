"""Bounded same-video OSNet comparison of two explicitly selected research boxes.
No embeddings, inferred identity, or approval are written to research tables.
"""
from dataclasses import dataclass,asdict
from math import isclose

@dataclass(frozen=True)
class AppearanceReview:
    project_id:int
    video_id:int
    media_sha256:str
    model_fingerprint:str
    model_version:str
    first:tuple
    second:tuple
    cosine:float

    def to_dict(self):return asdict(self)


def compare_observed_boxes(factory,scope,first,second,config,*,cancelled=lambda:False,extractor_factory=None):
    """first/second: (research track ID, zero-based observed frame).
    Revalidate exact observed geometry and media identity; score is not probability.
    """
    from src.services.video_catalogue_service import VideoCatalogue,hash_file
    from src.services.bounding_box_service import BoundingBoxService
    from src.database.models import Track
    from sqlalchemy import select
    from src.reid.osnet import OSNetExtractor
    from src.reid.models import ObservationKey,ReIDInput,cosine_similarity
    from src.detection.models import FrameInput,BoundingBox
    from src.video.playback import VideoPlaybackEngine
    if first[0]==second[0]:raise ValueError("Choose distinct research tracks")
    pid,vid=scope.project_id,scope.video_id
    def read(target):
        tid,frame=target;scope.timestamp(frame)
        with factory() as s:
            row=s.scalar(select(Track).where(Track.id==tid,Track.video_id==vid,Track.is_active.is_(True)))
            if row is None:raise ValueError("Research track unavailable")
            rev=row.revision
        rows=BoundingBoxService(factory).list_boxes(pid,vid,tid,after_frame=frame-1,limit=1)
        if not rows or rows[0].frame_number!=frame:raise ValueError("Choose an actual accepted box frame")
        box=rows[0]
        if box.coordinates[2]-box.coordinates[0]<16 or box.coordinates[3]-box.coordinates[1]<32:
            raise ValueError("Observed crop too small for appearance review")
        return rev,box
    def stop():
        if cancelled():raise ValueError("Appearance review cancelled")
    stop();record=VideoCatalogue(factory).get(pid,vid)
    if not record.content_sha256 or hash_file(record.path)!=record.content_sha256:
        raise ValueError("Verified registered media identity required")
    evidence=(read(first),read(second));stop()
    engine=VideoPlaybackEngine()
    try:
        engine.open(record.path)
        if (engine.width,engine.height,engine.frame_count)!=(scope.width,scope.height,scope.frame_count) or not isclose(engine.fps,scope.fps,rel_tol=1e-4):
            raise ValueError("Decoder metadata differs from registered source")
        with (extractor_factory or OSNetExtractor)(config) as extractor:
            values=[]
            for rev,box in evidence:
                stop();engine.seek_frame(box.frame_number);image=engine.read_frame()
                if image is None or engine.current_frame_index!=box.frame_number or image.shape[:2]!=(scope.height,scope.width):
                    raise ValueError("Exact source frame unavailable")
                timestamp=scope.timestamp(box.frame_number)
                key=ObservationKey(vid,f"research-box-review:{vid}",box.track_id,box.frame_number,timestamp)
                values.append(extractor.extract(ReIDInput(key,FrameInput(box.frame_number,timestamp,image),BoundingBox(*box.coordinates))))
            score=cosine_similarity(*values);identity=extractor.model
    finally:engine.close()
    stop()
    if (read(first),read(second))!=evidence or VideoCatalogue(factory).get(pid,vid)!=record or hash_file(record.path)!=record.content_sha256:
        raise ValueError("Research evidence changed during comparison")
    stop()
    def entry(item):
        rev,box=item
        return (box.track_id,rev,box.box_id,box.revision,box.frame_number,box.coordinates)
    return AppearanceReview(pid,vid,record.content_sha256,identity.fingerprint,identity.version,entry(evidence[0]),entry(evidence[1]),score)
