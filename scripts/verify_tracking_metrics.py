"""Optional independent TrackEval differential verification (no dataset download).

Install the separately versioned reference tool only in a verification
environment: python -m pip install trackeval==1.3.0
It is not a UBAAS runtime requirement.
"""
import argparse
from contextlib import redirect_stdout
import importlib.metadata
import json
import random
import sys

import numpy as np

from src.detection import BoundingBox, EvaluationClass
from src.tracking import (
    ReferenceTrackBox, TrackingReference, TrackingReferenceFrame,
    TrackingResult, TrackObservation, TrackState, ObservationSource,
    TrackingEvaluationOptions, evaluate_tracking,
)


def _similarity(gt, pr):
    # Independent scalar XYXY computation for the reference evaluator.
    matrix = np.zeros((len(gt), len(pr)))
    for i, g in enumerate(gt):
        for j, p in enumerate(pr):
            a, b = g.bbox, p.bbox
            inter = max(0, min(a.x2, b.x2)-max(a.x1, b.x1)) * max(0, min(a.y2, b.y2)-max(a.y1, b.y1))
            area_a = (a.x2-a.x1)*(a.y2-a.y1)
            area_b = (b.x2-b.x1)*(b.y2-b.y1)
            matrix[i, j] = inter / (area_a + area_b - inter)
    return matrix


def _scene(rng, trial):
    # Deliberately include ambiguous overlaps, occlusion-like gaps, identity
    # changes, empty sides, repeated boxes and arbitrary non-contiguous IDs.
    def box():
        x, y = rng.randrange(0, 7)*5, rng.randrange(0, 4)*5
        return BoundingBox(x, y, x + rng.choice((10,20,30)), y + rng.choice((20,30,40)))
    frames, results = [], []
    for t in range(rng.randint(1, 12)):
        gt = tuple(ReferenceTrackBox(10 + 3*i, 0, box()) for i in range(rng.randrange(6))
                   if trial % 13 != 0 and rng.random() < .8)
        pr = tuple(TrackObservation(100 + 7*i, 0, "person", box(), ObservationSource.DETECTION,
                                    TrackState.TRACKED, detection_index=i, detection_confidence=.9)
                   for i in range(rng.randrange(7)) if trial % 11 != 0 and rng.random() < .8)
        frames.append(TrackingReferenceFrame(t,100,100,"approved",True,gt))
        results.append(TrackingResult(t,t/25,100,100,"synthetic",7,"synthetic","verification",pr,0))
    ref = TrackingReference(str(trial),"v1",1,"a"*64,1,"synthetic","randomized comparison",
                            (EvaluationClass(0,"person"),),tuple(frames))
    gs = sorted({x.reference_track_id for frame in frames for x in frame.boxes})
    ps = sorted({x.tracker_id for frame in results for x in frame.observations})
    data = {
        "num_timesteps": len(frames),
        "num_gt_ids": len(gs), "num_tracker_ids": len(ps),
        "num_gt_dets": sum(len(f.boxes) for f in frames),
        "num_tracker_dets": sum(len(f.observations) for f in results),
        "gt_ids": [np.array([gs.index(x.reference_track_id) for x in f.boxes],dtype=int) for f in frames],
        "tracker_ids": [np.array([ps.index(x.tracker_id) for x in f.observations],dtype=int) for f in results],
        "similarity_scores": [_similarity(g.boxes,p.observations) for g,p in zip(frames,results)],
    }
    return ref, results, data


def verify(cases=300, seed=8271):
    # The reference package may print optional dataset-import warnings.
    # Keep stdout valid JSON; send third-party diagnostics to stderr.
    with redirect_stdout(sys.stderr):
        from trackeval.metrics import HOTA, Identity
    rng = random.Random(seed)
    hota = HOTA()
    identity = {t: Identity({"THRESHOLD": t, "PRINT_CONFIG": False}) for t in (.25,.5,.75,1.0)}
    checks = 0
    maximum = 0.0
    for i in range(cases):
        ref, predictions, data = _scene(rng, i)
        threshold = (.25,.5,.75,1.0)[i%4]
        metrics = evaluate_tracking(ref, predictions, TrackingEvaluationOptions(threshold)).overall
        expected_identity = identity[threshold].eval_sequence(data)
        expected_hota = hota.eval_sequence(data)
        for actual, expected in [
            *[(getattr(metrics.identity,key.lower()),expected_identity[key])
              for key in ("IDTP","IDFP","IDFN","IDP","IDR","IDF1")],
            *[([getattr(row,key.lower()) for row in metrics.hota.thresholds],expected_hota[key])
              for key in ("HOTA","DetA","AssA","DetRe","DetPr","AssRe","AssPr","LocA","OWTA")],
            *[([getattr(row,key.lower()) for row in metrics.hota.thresholds],expected_hota["HOTA_"+key])
              for key in ("TP","FP","FN")],
        ]:
            np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12,
                                       err_msg=f"Scene {i}, identity threshold {threshold}")
            maximum = max(maximum, float(np.max(np.abs(np.asarray(actual)-np.asarray(expected)))))
            checks += np.size(actual)
    return {"reference_tool": "TrackEval", "version": importlib.metadata.version("trackeval"),
            "seed": seed, "scenes": cases, "scalar_comparisons": int(checks),
            "absolute_tolerance": 1e-12, "maximum_absolute_difference": maximum,
            "status": "passed", "evidence": "synthetic mathematical comparison only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=300)
    parser.add_argument("--seed", type=int, default=8271)
    args = parser.parse_args()
    if args.cases < 1:
        parser.error("--cases must be positive")
    print(json.dumps(verify(args.cases, args.seed), indent=2))


if __name__ == "__main__":
    main()
