"""Optional TrackEval CLEAR comparison under a shared, restricted protocol.

Use TrackEval 1.3.0 in a separate verification environment. All reference
identities are present in every sample, and every frame has predictions;
therefore differing empty-frame/reference-absence conventions do not apply.
"""
import argparse
from contextlib import redirect_stdout
import importlib.metadata
import json
import random
import sys

import numpy as np

from scripts.verify_tracking_metrics import _similarity
from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    ReferenceTrackBox, TrackingReference, TrackingReferenceFrame, TrackingResult,
    TrackObservation, ObservationSource, TrackState, TrackingEvaluationOptions,
    analyze_tracking_continuity,
)


def scene(rng, index):
    count=rng.randint(1,4)
    length=rng.randint(1,12)
    # Separate identities geometrically; random jitter changes IoU and
    # ID assignments, missed boxes, false positives and interruption patterns.
    boxes=tuple(BoundingBox(10+40*i,10,30+40*i,50) for i in range(count))
    frames,results=[],[]
    for t in range(length):
        gt=tuple(ReferenceTrackBox(101+3*i,0,b) for i,b in enumerate(boxes))
        frames.append(TrackingReferenceFrame(t,240,100,"approved",True,gt))
        pr=[]
        allocated=rng.sample(range(1,20),count+1)
        for i,b in enumerate(boxes):
            if rng.random()<.30:
                continue
            shift=rng.choice((0,0,1,3,7,10,15))
            box=BoundingBox(b.x1+shift,b.y1,b.x2+shift,b.y2)
            tid=allocated[i] if rng.random()<.4 else 100+i
            pr.append(TrackObservation(tid,0,"person",box,ObservationSource.DETECTION,
                      TrackState.TRACKED,detection_index=len(pr),detection_confidence=.9))
        # Never leave the prediction side globally empty.
        if not pr or rng.random()<.4:
            pr.append(TrackObservation(allocated[-1],0,"person",BoundingBox(205,10,225,50),
                ObservationSource.DETECTION,TrackState.TRACKED,detection_index=len(pr),detection_confidence=.9))
        results.append(TrackingResult(t,t/25,240,100,"synthetic",len(pr),"synthetic","verify",tuple(pr),0))
    ref=TrackingReference(str(index),"v1",1,"a"*64,1,"synthetic","CLEAR comparison",
                          (EvaluationClass(0,"person"),),tuple(frames))
    gs=sorted({g.reference_track_id for f in frames for g in f.boxes})
    ps=sorted({p.tracker_id for f in results for p in f.observations})
    data={"num_timesteps":length,"num_gt_ids":len(gs),"num_tracker_ids":len(ps),
          "num_gt_dets":sum(len(f.boxes) for f in frames),
          "num_tracker_dets":sum(len(f.observations) for f in results),
          "gt_ids":[np.array([gs.index(g.reference_track_id) for g in f.boxes],dtype=int) for f in frames],
          "tracker_ids":[np.array([ps.index(p.tracker_id) for p in f.observations],dtype=int) for f in results],
          "similarity_scores":[_similarity(g.boxes,p.observations) for g,p in zip(frames,results)]}
    return ref,results,data


def verify(cases=300,seed=8371):
    with redirect_stdout(sys.stderr):
        from trackeval.metrics import CLEAR
    rng=random.Random(seed)
    tools={t:CLEAR({"THRESHOLD":t,"PRINT_CONFIG":False}) for t in (.25,.5,.75,1.)}
    checks=0
    maximum=0.
    for i in range(cases):
        threshold=(.25,.5,.75,1.)[i%4]
        ref,results,data=scene(rng,i)
        actual=analyze_tracking_continuity(ref,results,TrackingEvaluationOptions(threshold)).overall
        expected=tools[threshold].eval_sequence(data)
        for field,key in (("tp","CLR_TP"),("fp","CLR_FP"),("fn","CLR_FN"),
                          ("identity_switches","IDSW"),("fragmentations","Frag"),("mota","MOTA")):
            a,b=getattr(actual,field),expected[key]
            np.testing.assert_allclose(a,b,rtol=0,atol=1e-12,err_msg=f"Scene {i} {field}")
            maximum=max(maximum,abs(float(a-b)))
            checks+=1
    return {"reference_tool":"TrackEval CLEAR","version":importlib.metadata.version("trackeval"),
            "scenes":cases,"seed":seed,"scalar_comparisons":checks,
            "absolute_tolerance":1e-12,"maximum_absolute_difference":maximum,
            "scope":"synthetic continuous reference presence; nonempty predictions in every frame; no competing overlaps",
            "status":"passed"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases",type=int,default=300)
    parser.add_argument("--seed",type=int,default=8371)
    args=parser.parse_args()
    if args.cases<1:
        parser.error("--cases must be positive")
    print(json.dumps(verify(args.cases,args.seed),indent=2))


if __name__=="__main__":
    main()
