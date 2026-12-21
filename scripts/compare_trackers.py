"""Run a bounded saved-detection comparison from a JSON experiment plan."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',required=True,type=Path)
    parser.add_argument('--plan',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    from src.database.connection import SessionLocal
    from src.tracking.evaluation_reference import load_tracking_reference_dataset
    from src.services.tracking_comparison_service import TrackingComparisonService
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    report = TrackingComparisonService(SessionLocal).compare(load_tracking_reference_dataset(args.dataset),plan['sources'],plan['grids'])
    with args.output.open('x',encoding='utf-8') as out:
        json.dump(report,out,indent=2,allow_nan=False)


if __name__ == '__main__':
    main()
