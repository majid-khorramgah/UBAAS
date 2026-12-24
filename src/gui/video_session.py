"""Read-only local video session; displayed frame is authoritative."""
from src.video.playback import VideoPlaybackEngine

class VideoSession:
    def __init__(self, factory=VideoPlaybackEngine):
        self.factory = factory
        self.engine = factory()
        self.frame = None
        self.path = None

    def open(self, path):
        candidate = self.factory()
        try:
            candidate.open(path)
            if candidate.frame_count > 2147483647:
                raise ValueError('Video exceeds slider capacity')
            frame = candidate.read_frame()
            if frame is None:
                raise ValueError('Cannot decode first frame')
        except Exception:
            candidate.close()
            raise
        self.engine.close()
        self.engine, self.frame, self.path = candidate, frame, str(path)

    def seek(self, index):
        if self.frame is None:
            raise ValueError('Open a video first')
        try:
            self.engine.seek_frame(index)
            frame = self.engine.read_frame()
            if frame is None:
                raise ValueError('Cannot decode requested frame')
        except Exception:
            self.close()
            raise
        self.frame = frame

    def advance(self):
        if self.frame is None or self.engine.current_frame_index >= self.engine.frame_count - 1:
            return False
        try:
            frame = self.engine.read_frame()
            if frame is None:
                raise ValueError("Unexpected end of video")
        except Exception:
            self.close()
            raise
        self.frame = frame
        return True

    def close(self):
        self.engine.close()
        self.frame = self.path = None
