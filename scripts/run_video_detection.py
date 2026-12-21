"""Explicit database-writing CLI for an already imported UBAAS video."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from src.detection import YOLODetectorConfig
from src.services import (
    DetectionRunCancelled, VideoDetectionOptions, VideoDetectionPipeline,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video-id", required=True, type=int, help="Existing imported video ID")
    parser.add_argument("--weights", required=True, type=Path, help="Trusted local YOLO .pt checkpoint")
    parser.add_argument("--device", default=None, help="Requested backend device, e.g. cpu or 0")
    parser.add_argument("--confidence", type=float, default=0.25)
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--end-frame", type=int, default=None, help="Exclusive source frame index")
    parser.add_argument("--frame-step", type=int, default=1)
    parser.add_argument("--max-frames", type=int, default=None, help="Cap on selected frames")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args(argv)

    def progress(update):
        print(f"Run {update.run_id}: {update.committed_frames}/{update.planned_frames} "
              f"frames committed; {update.detection_count} raw observations",
              file=sys.stderr, flush=True)

    try:
        # Import DB connection only after arguments are parsed.
        from src.database.connection import SessionLocal
        options = VideoDetectionOptions(args.start_frame, args.end_frame, args.frame_step,
                                        args.max_frames, args.batch_size)
        config = YOLODetectorConfig(model_path=args.weights, device=args.device,
                                    confidence_threshold=args.confidence)
        report = VideoDetectionPipeline(SessionLocal).run_yolo(
            args.video_id, config, options, on_progress=progress,
        )
        print(json.dumps(asdict(report), default=str, indent=2))
        return 0
    except (DetectionRunCancelled, KeyboardInterrupt) as exc:
        print(f"Cancelled: {exc}", file=sys.stderr)
        for note in getattr(exc, "__notes__", ()):
            print(note, file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Video detection failed: {exc}", file=sys.stderr)
        for note in getattr(exc, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
