"""Strict, reviewed pedestrian-only subset of MOTChallenge 9-column GT."""
from configparser import ConfigParser, Error as ConfigError
import csv
from hashlib import sha256
from io import StringIO
import math
from pathlib import Path

from src.detection.evaluation_reference import EvaluationClass
from src.detection.models import BoundingBox
from src.tracking.evaluation_reference import (
    ReferenceTrackBox, TrackingReferenceFrame, TrackingReference, TrackingReferenceError,
)

_MAX_BYTES = 64 * 1024 * 1024
_MAX_FRAMES = 100_000


def _bytes(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES:
        raise TrackingReferenceError("MOT reference input exceeds the 64 MiB file limit.")
    return raw


def import_curated_mot_reference(gt_path, seqinfo_path, *, reference_id, reference_version,
                                 video_id, source_sha256, annotation_provenance,
                                 approved_exhaustive=False):
    """Convert 1-based MOT17/20-style GT into zero-based XYXY reference data.

    Caller must independently review the entire sequence and confirm complete
    target coverage. Ignored rows, distractors, out-of-frame boxes and other
    classes are rejected; this is not official MOTChallenge preprocessing.
    """
    if approved_exhaustive is not True:
        raise TrackingReferenceError("Explicit exhaustive benchmark subset review is required.")
    metadata = _bytes(seqinfo_path)
    annotations = _bytes(gt_path)
    cfg = ConfigParser(interpolation=None, strict=True)
    try:
        cfg.read_string(metadata.decode("utf-8-sig"))
        item = cfg["Sequence"]
        count = item.getint("seqLength")
        width, height = item.getint("imWidth"), item.getint("imHeight")
        fps = item.getfloat("frameRate")
        if not (1 <= count <= _MAX_FRAMES and 1 <= width <= 2**31-1 and 1 <= height <= 2**31-1
                and math.isfinite(fps) and fps > 0):
            raise ValueError("Invalid sequence metadata.")
    except (ConfigError, KeyError, ValueError, TypeError, UnicodeError) as exc:
        raise TrackingReferenceError("Invalid MOT seqinfo.ini metadata.") from exc

    boxes = [[] for _ in range(count)]
    try:
        rows = csv.reader(StringIO(annotations.decode("utf-8-sig")), strict=True)
        for row in rows:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            try:
                if len(row) != 9:
                    raise ValueError("Expected 9-column ground truth, not tracker submission rows.")
                frame, identity = int(row[0]), int(row[1])
                x, y, w, h = (float(value) for value in row[2:6])
                mark, category = int(row[6]), int(row[7])
                visibility = float(row[8])
                if not 1 <= frame <= count or not 1 <= identity <= 2**63-1:
                    raise ValueError("Frame/identity outside allowed range.")
                if mark != 1 or category != 1:
                    raise ValueError("Ignore/distractor/non-pedestrian rows require an unsupported protocol.")
                if not all(math.isfinite(v) for v in (x,y,w,h)) or x < 1 or y < 1 or w <= 0 or h <= 0:
                    raise ValueError("Invalid MOT bounding box.")
                bbox = BoundingBox(x-1, y-1, x-1+w, y-1+h)
                boxes[frame-1].append(ReferenceTrackBox(identity, 0, bbox, visibility))
            except (ValueError, TypeError, OverflowError) as exc:
                raise TrackingReferenceError(f"Invalid MOT GT row {rows.line_num}: {exc}") from exc
    except (UnicodeError, csv.Error) as exc:
        raise TrackingReferenceError("Invalid MOT GT text.") from exc
    frames = tuple(
        TrackingReferenceFrame(index, width, height, "approved", True, tuple(items))
        for index, items in enumerate(boxes)
    )
    return TrackingReference(
        reference_id, reference_version, video_id, source_sha256, 1, "motchallenge_curated",
        annotation_provenance, (EvaluationClass(0, "person"),), frames,
        annotation_sha256=sha256(annotations).hexdigest(),
        metadata_sha256=sha256(metadata).hexdigest(),
    )
