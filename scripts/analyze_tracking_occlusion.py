"""Run visibility diagnostics against a persisted tracking run."""
import argparse
import json
from src.tracking.evaluation_reference import load_tracking_reference_dataset
from src.tracking.evaluation import TrackingEvaluationOptions


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',required=True)
    parser.add_argument('--reference-id',required=True)
    parser.add_argument('--run-id',required=True,type=int)
    parser.add_argument('--match-iou',type=float,default=.5)
    parser.add_argument('--recovery-window',type=int,default=5)
    args=parser.parse_args()
    from src.database.connection import SessionLocal
    from src.services.tracking_occlusion_service import TrackingOcclusionService
    report=TrackingOcclusionService(SessionLocal).analyze_run(args.run_id,load_tracking_reference_dataset(args.dataset),args.reference_id,TrackingEvaluationOptions(args.match_iou),recovery_window=args.recovery_window)
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=='__main__':
    main()
