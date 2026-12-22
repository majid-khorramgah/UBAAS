"""Read-only integrity check of one UBAAS research video."""
import argparse
import json
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", required=True, type=int)
    parser.add_argument("--video-id", required=True, type=int)
    args = parser.parse_args(argv)
    from src.database.connection import SessionLocal
    from src.services import TrackIntegrityService, EntityNotFoundError, ValidationError
    try:
        report = TrackIntegrityService(SessionLocal).inspect(args.project_id,args.video_id)
    except (EntityNotFoundError, ValidationError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
