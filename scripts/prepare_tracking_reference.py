"""Validate tracking datasets, convert curated MOT GT, or check persisted coverage."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from src.tracking import (
    TrackingReferenceDataset, load_tracking_reference_dataset,
    validate_disjoint_tracking_datasets, import_curated_mot_reference,
)


def describe(dataset):
    return {
        "dataset_id": dataset.dataset_id, "dataset_version": dataset.dataset_version,
        "split": dataset.split, "content_sha256": dataset.content_sha256,
        "sequences": [{
            "reference_id": ref.reference_id, "reference_version": ref.reference_version,
            "origin": ref.origin, "video_id": ref.video_id, "content_sha256": ref.content_sha256,
            "first_frame": ref.frames[0].frame_index, "last_frame": ref.frames[-1].frame_index,
            "frame_step": ref.frame_step, "frames": len(ref.frames),
            "empty_frames": ref.empty_frame_count, "reference_tracks": ref.track_count,
            "reference_boxes": ref.box_count,
        } for ref in dataset.sequences],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--dataset", required=True, type=Path)
    validate.add_argument("--compare-split", action="append", type=Path, default=[])
    mot = sub.add_parser("import-mot")
    mot.add_argument("--gt", required=True, type=Path)
    mot.add_argument("--seqinfo", required=True, type=Path)
    for name in ("dataset-id", "dataset-version", "reference-id", "reference-version",
                 "source-sha256", "annotation-provenance"):
        mot.add_argument("--"+name, required=True)
    mot.add_argument("--video-id", required=True, type=int)
    mot.add_argument("--split", required=True, choices=["development","validation","test"])
    mot.add_argument("--approved-exhaustive", action="store_true", required=True)
    mot.add_argument("--output", required=True, type=Path)
    align = sub.add_parser("align")
    align.add_argument("--dataset", required=True, type=Path)
    align.add_argument("--reference-id", required=True)
    align.add_argument("--run-id", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "import-mot":
            if args.output.exists():
                raise FileExistsError("Output already exists.")
            reference = import_curated_mot_reference(
                args.gt, args.seqinfo, reference_id=args.reference_id,
                reference_version=args.reference_version, video_id=args.video_id,
                source_sha256=args.source_sha256, annotation_provenance=args.annotation_provenance,
                approved_exhaustive=args.approved_exhaustive,
            )
            dataset = TrackingReferenceDataset(args.dataset_id, args.dataset_version, args.split, (reference,))
            content = json.dumps(dataset.to_dict(), indent=2, ensure_ascii=False, allow_nan=False)
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(content + "\n")
        else:
            dataset = load_tracking_reference_dataset(args.dataset)
        report = describe(dataset)
        if args.command == "validate":
            validate_disjoint_tracking_datasets(dataset, *(load_tracking_reference_dataset(p) for p in args.compare_split))
        if args.command == "align":
            ref = next((r for r in dataset.sequences if r.reference_id == args.reference_id), None)
            if ref is None:
                raise ValueError("Reference ID not found in dataset.")
            from src.database.connection import SessionLocal
            from src.services import TrackingReferenceService
            prepared = TrackingReferenceService(SessionLocal).prepare_run(args.run_id, ref)
            report["alignment"] = {
                "run": asdict(prepared.run), "reference_id": ref.reference_id,
                "aligned_frames": len(prepared.results), "excluded_frames": prepared.excluded_frame_count,
                "reference_sha256": ref.content_sha256,
            }
        print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
        return 0
    except Exception as exc:
        print(f"Tracking reference preparation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
