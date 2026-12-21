"""Evaluate a completed detection run against approved reference JSON (read-only DB)."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from src.detection import DetectionEvaluationOptions, load_detection_reference
from src.services import DetectionEvaluationService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, type=int, help="Completed detection run ID")
    parser.add_argument("--reference", required=True, type=Path, help="Approved reference JSON")
    parser.add_argument("--iou", type=float, default=0.5, help="Operating-point IoU threshold")
    parser.add_argument("--confidence", type=float, default=0.25, help="Operating-point score threshold")
    parser.add_argument("--ap-ious", nargs="+", type=float, help="Optional custom AP IoU thresholds")
    parser.add_argument("--output", type=Path, help="Write a NEW JSON report (never overwrite)")
    args = parser.parse_args(argv)
    try:
        # Fail fast before calculation when output already exists.
        if args.output is not None and args.output.exists():
            raise FileExistsError(f"Output already exists: {args.output}")
        from src.database.connection import SessionLocal
        reference = load_detection_reference(args.reference)
        kwargs = {} if args.ap_ious is None else {"ap_iou_thresholds": tuple(args.ap_ious)}
        options = DetectionEvaluationOptions(args.iou, args.confidence, **kwargs)
        report = DetectionEvaluationService(SessionLocal).evaluate_run(args.run_id, reference, options)
        payload = json.dumps(asdict(report), indent=2, ensure_ascii=False, allow_nan=False)
        if args.output is None:
            print(payload)
        else:
            # Exclusive file creation prevents accidental input/report overwrite.
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(payload + "\n")
            print(f"Saved evaluation report: {args.output}", file=sys.stderr)
        return 0
    except Exception as exc:
        print(f"Detection evaluation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
