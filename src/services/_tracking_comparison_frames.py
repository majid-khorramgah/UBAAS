"""Sequential original-video decoding for image-based comparison trials."""
from math import isclose
from pathlib import Path

import cv2

from src.detection.models import FrameInput
from src.detection.provenance import file_sha256


class VerifiedVideoFrames:
    """Verify source bytes and nominal clock; never seek or fabricate pixels."""

    def __init__(self, path, source_sha256, fps, last_index):
        self.path = Path(path).resolve()
        self.source_sha256 = source_sha256
        self.fps = fps
        self.last_index = last_index
        self.capture = None
        self.next_index = 0

    def _fingerprint(self):
        stat = self.path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns

    def _verify(self):
        if self._fingerprint() != self.fingerprint:
            raise ValueError("Original video changed during replay")
        if file_sha256(self.path) != self.source_sha256:
            raise ValueError("Original video SHA-256 differs from saved detections")
        if self._fingerprint() != self.fingerprint:
            raise ValueError("Original video changed during hashing")

    def __enter__(self):
        self.fingerprint = self._fingerprint()
        self._verify()
        self.capture = cv2.VideoCapture(str(self.path))
        try:
            actual_fps = self.capture.get(cv2.CAP_PROP_FPS)
            if not self.capture.isOpened() or not isclose(actual_fps, self.fps, rel_tol=1e-5, abs_tol=1e-6):
                raise ValueError("Cannot decode original video at the recorded nominal FPS")
        except BaseException:
            self.capture.release()
            raise
        return self

    def __exit__(self, *exc):
        self.capture.release()

    def read(self, result):
        index = result.frame_index
        if not self.next_index <= index <= self.last_index:
            raise ValueError("Original video frame requests must strictly increase")
        if self._fingerprint() != self.fingerprint:
            raise ValueError("Original video changed during replay")
        if not isclose(result.timestamp, index / self.fps, rel_tol=0, abs_tol=1e-5):
            raise ValueError("Stored timestamp differs from the nominal frame clock")
        while self.next_index < index:
            if not self.capture.grab():
                raise ValueError(f"Cannot decode original frame {self.next_index}")
            self.next_index += 1
        ok, pixels = self.capture.read()
        if not ok or pixels.shape[:2] != (result.frame_height, result.frame_width):
            raise ValueError(f"Missing original frame or inconsistent dimensions at {index}")
        self.next_index += 1
        if index == self.last_index:
            self._verify()
        return FrameInput(index, result.timestamp, pixels)
