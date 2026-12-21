"""Evaluate an aligned completed tracking run or a deterministic synthetic demo."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    ReferenceTrackBox, TrackingReferenceFrame, TrackingReference,
    TrackingResult, TrackObservation, ObservationSource, TrackState,
    TrackingEvaluationOptions, evaluate_tracking, load_tracking_reference_dataset,
)


def demo(options=None):
    """Two perfect boxes with a changed tracker identity, not video accuracy."""
    box = BoundingBox(10, 10, 30, 50)
    ref = TrackingReference("identity-change-demo", "v1", 1, "0"*64, 1, "synthetic",
                            "Analytical two-frame fixture; no source video",
                            (EvaluationClass(0, "person"),),
                            tuple(TrackingReferenceFrame(i, 100, 100, "approved", True,
                                  (ReferenceTrackBox(101, 0, box),)) for i in range(2)))
    results = tuple(TrackingResult(
        i, i / 25, 100, 100, "synthetic", 1, "synthetic", "demo",
        (TrackObservation(i + 1, 0, "person", box, ObservationSource.DETECTION,
                          TrackState.TRACKED, detection_index=0, detection_confidence=1.0),), 0,
    ) for i in range(2))
    return {"schema_version": 1, "reference_origin": "synthetic",
            "note": "Analytical demonstration only; not measured tracker performance.",
            "metrics": asdict(evaluate_tracking(ref, results, options))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "run"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--identity-iou", type=float, default=0.5)
        cmd.add_argument("--include-tentative", action="store_true")
        cmd.add_argument("--include-predicted", action="store_true")
        cmd.add_argument("--output", type=Path)
        if name == "run":
            cmd.add_argument("--dataset", type=Path, required=True)
            cmd.add_argument("--reference-id", required=True)
            cmd.add_argument("--run-id", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        options = TrackingEvaluationOptions(args.identity_iou, args.include_tentative, args.include_predicted)
        if args.command == "demo":
            report = demo(options)
        else:
            from src.database.connection import SessionLocal
            from src.services import TrackingEvaluationService
            dataset = load_tracking_reference_dataset(args.dataset)
            report = asdict(TrackingEvaluationService(SessionLocal).evaluate_run(
                args.run_id, dataset, args.reference_id, options))
        content = json.dumps(report, indent=2, allow_nan=False, ensure_ascii=False)
        if args.output is not None:
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(content + "\n")
        print(content)
        return 0
    except Exception as exc:
        print(f"Tracking evaluation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
