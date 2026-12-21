"""Audit ID switches and fragmentation for aligned tracking runs or a synthetic demo."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    ReferenceTrackBox, TrackingReferenceFrame, TrackingReference, TrackingResult,
    TrackObservation, ObservationSource, TrackState, TrackingEvaluationOptions,
    analyze_tracking_continuity, load_tracking_reference_dataset,
)


def demo(options=None):
    """Known-answer fixture: switch, recovered miss, then absence-only return."""
    box=BoundingBox(10,10,30,50)
    # GT: present at 0,1,2,3 and 5; not annotated at 4.
    frames=tuple(TrackingReferenceFrame(i,100,100,"approved",True,
                 () if i==4 else (ReferenceTrackBox(101,0,box),)) for i in range(6))
    reference=TrackingReference("continuity-demo","v1",1,"0"*64,1,"synthetic",
               "Analytical six-frame fixture; no source video",(EvaluationClass(0,"person"),),frames)
    ids=(1,2,None,2,None,3)
    results=tuple(TrackingResult(i,i/25,100,100,"synthetic",int(tid is not None),"synthetic","demo",
                 () if tid is None else (TrackObservation(tid,0,"person",box,ObservationSource.DETECTION,
                    TrackState.TRACKED,detection_index=0,detection_confidence=1.0),),0)
                 for i,tid in enumerate(ids))
    return {"schema_version":1,"reference_origin":"synthetic",
            "note":"Known-answer synthetic demonstration; not measured tracker performance.",
            "analysis":asdict(analyze_tracking_continuity(reference,results,options))}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("demo","run"):
        cmd=sub.add_parser(name)
        cmd.add_argument("--match-iou",type=float,default=.5)
        cmd.add_argument("--include-tentative",action="store_true")
        cmd.add_argument("--include-predicted",action="store_true")
        cmd.add_argument("--output",type=Path)
        if name=="run":
            cmd.add_argument("--dataset",type=Path,required=True)
            cmd.add_argument("--reference-id",required=True)
            cmd.add_argument("--run-id",type=int,required=True)
    args=parser.parse_args(argv)
    try:
        options=TrackingEvaluationOptions(args.match_iou,args.include_tentative,args.include_predicted)
        if args.command=="demo":
            report=demo(options)
        else:
            from src.database.connection import SessionLocal
            from src.services import TrackingContinuityService
            dataset=load_tracking_reference_dataset(args.dataset)
            report=asdict(TrackingContinuityService(SessionLocal).analyze_run(
                args.run_id,dataset,args.reference_id,options))
        content=json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)
        if args.output is not None:
            with args.output.open("x",encoding="utf-8") as handle:
                handle.write(content+"\n")
        print(content)
        return 0
    except Exception as exc:
        print(f"Tracking continuity analysis failed: {exc}",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
