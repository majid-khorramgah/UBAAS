# Phase 11.3 — Entry and Exit Points

## Purpose

Represent the first and last observed points of a research trajectory and its contiguous fragments, including source evidence. Report conservative image-boundary entry/exit candidates separately from observation starts/ends, gaps and temporally censored endpoints. This is diagnostic information, not a confirmed physical entrance/exit, identity link, event annotation, or database write.

## Inputs and result

The pure `analyze_endpoints` function accepts ordered immutable Phase 11.1 `TrajectoryPointData` values, an immutable `EndpointScope` (original width, height, nominal fps, video duration, inclusive Track start/end times), an inclusive requested frame window and an immutable `EndpointPolicy`. It validates all input points against original image bounds and nominal CFR frame timing; duplicate/reversed frames or timestamps and out-of-scope points are rejected. No reordering, extrapolation or interpolation occurs.

The result includes:
- Number of points and first/last observed point (null for an empty sequence).
- Every consecutive-frame fragment, its point count, first and last endpoint evidence and observed time span.
- Every internal observation gap with previous/next frame and timestamps, elapsed seconds, and number of missing frame indices (= next - previous - 1).
- Each endpoint's start/end role, original point (including provenance IDs and confidence), classification, nearby edges, candidate edges, nearest same-fragment neighbor frame if present, and flags for exact Track interval boundary, video boundary and requested-window limitation.
- Scope, policy and requested frame window. Results are immutable; use `dataclasses.asdict` for JSON-compatible nested data.

A single point is both first and last observation but cannot establish a direction; its start/end roles remain separate. Its observed time span is zero. Empty sequences have no fragments, gaps or endpoints. Gaps always split fragments when successive observed frame indices differ by more than one, even if a separate Phase 11.2 motion policy allows sparse endpoint-average calculations. Fragment gap boundaries describe loss/resumption of *observation*, whether due to occlusion, skipped detection frames, sampling, annotation gaps or another cause; they do not prove physical exit/re-entry.

## Edge cue policy

Default `EndpointPolicy(edge_margin_fraction=0.05, min_normal_displacement_px=1.0)`:
- Spatial coordinates are continuous original image pixels, origin top-left. The left/right bands each cover 5% of image width; top/bottom bands each cover 5% of image height. Boundary inclusion is inclusive. Margin fraction is configurable from 0 to strictly less than 0.5.
- For an entry candidate, the first point must be in an image edge band, and the next consecutive observed point must be farther inside relative to the same edge by at least the minimum normal displacement and strictly more than zero.
- For an exit candidate, the last point must be in an edge band, and its preceding consecutive observed point must be farther inside relative to the same edge by at least the minimum normal displacement and strictly more than zero.
- The minimum is a nonnegative pixel displacement, not speed or physical distance. Direction parallel to an edge does not establish a candidate, nor does movement in the opposite direction. At corners report all qualifying edges in stable left/right/top/bottom order; do not choose an arbitrary edge. Merely nearby edges are separately reported.
- Evidence is a centre-point cue based on one adjacent observed pair. A person's bounding box can extend beyond an edge before its centre reaches the band. Camera perspective/motion, occlusion, sampling or changing box position can confound this cue. Do not equate it with a real-world crossing, a door/region entrance, gaze, orientation or movement intent.

## Classifications (priority order)

| Classification | Meaning |
| --- | --- |
| gap_boundary | Internal fragment starts or ends at an observation gap; never a candidate |
| video_censored | First observed frame is frame 0, or the next nominal frame after the last observation is at/after exclusive video duration |
| window_censored | First/last side has been restricted by caller's frame window, regardless of whether an observed point is exactly at the specified window boundary |
| insufficient_evidence | Outer fragment endpoint has no adjacent observed point |
| entry_candidate / exit_candidate | Weak outer image-boundary cue with adjacent inward/outward normal displacement |
| observed_start / observed_end | Observed endpoint without a qualifying edge cue |

Window censoring is deliberately conservative: any nonzero requested first_frame limits the start side, any explicit last_frame limits the end side; known video-boundary evidence takes priority. Full-window candidates remain conditioned on the research Track interval and selected data source. Exact Track boundary is recorded separately, but cannot prove a physical crossing. No distinction is claimed between a pedestrian standing still and a physically entered/exited camera view unless evidence supports even the weak candidate criteria. No endpoints are synthesized at the frame edge or at Track start/end times.

## API

```python
from src.trajectory import EndpointScope, EndpointPolicy, TrajectoryPointData, analyze_endpoints

scope = EndpointScope(width=100, height=80, fps=10, duration=10, track_start=0, track_end=10)
points = (
    TrajectoryPointData(10, 1.0, 2, 40, "manual"),
    TrajectoryPointData(11, 1.1, 10, 40, "manual"),
)
analysis = analyze_endpoints(points, scope=scope)
assert analysis.first_observation.classification == "entry_candidate"
assert analysis.first_observation.candidate_edges == ("left",)
```

Pure value analysis does not verify identities or evidence rows.

```python
from dataclasses import asdict
from src.database.connection import SessionLocal
from src.services import TrajectoryEndpointService, TrajectoryCalculationService, endpoints_from_report

service = TrajectoryEndpointService(SessionLocal)
# Substitute real project/video/Track IDs.
report = service.preview_boxes(1, 1, 1)
# report = service.preview_tracking(1, 1, 1, run_id=5, tracker_id=3)
# report = service.analyze_stored(1, 1, 1)
payload = asdict(report)

# Reuse an existing calculation snapshot without another DB read:
# calculation = TrajectoryCalculationService(SessionLocal).preview_boxes(1, 1, 1)
# report = endpoints_from_report(calculation)
```

The services delegate to Phase 11.2's scoped, repeatable-read, read-only snapshot and validated sources. The calculation report now includes optional `scope` metadata captured in the same transaction as the points; older positional report construction remains possible, but reports without metadata must be recalculated before endpoint analysis. No second DB transaction is opened for endpoint calculation. The endpoint report retains project/video/Track/Track revision, source and explicit raw run/tracker identifiers. Track revision is contextual evidence, not a future mutation token.

Source limitations are unchanged: active current research box revisions, explicit completed raw detection-associated observations (excluding predicted/unobserved), or existing active research trajectory points without recomputing manual coordinates. A deleted/inactive point does not produce an endpoint; it may create a gap. Source options are separate; no automatic identity association or source fusion. Max points inherited from the calculation service (default 10,000; reject larger result instead of silent truncation). A narrower query is deliberately window-censored; do not concatenate endpoint classifications as proof of crossings. In-memory fragment grouping is linear in observed points and limited by the service bound.

## Verification and roadmap

Dedicated numerical and real PostgreSQL service tests cover image edges, corners, configurable thresholds, temporal censoring, gaps, one/zero points, strict validation, provenance, source scope, inactive/deleted evidence, independence from sparse motion policy, snapshot consistency and no writes. No schema migration, dependency or checkpoint changes. Head remains `1110a1e00001`. This phase does not implement region-crossing events, reviewed trajectory writes, GUI or real-world calibration; next phase 11.4 visualises stored or previewed trajectories and endpoint evidence.
