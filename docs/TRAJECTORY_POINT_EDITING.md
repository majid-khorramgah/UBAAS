# Phase 11.5 — Point Editing and Deletion

Stored research trajectories are curated separately from the detector, tracker and
research bounding-box evidence. Coordinates are original image pixels (continuous
edge coordinates), timestamps use nominal CFR frame_number / fps. No ground-plane
calibration, interpolation, or identity confirmation is performed.

## Researcher workflow

1. Load a stored trajectory via TrajectoryVisualisationService (or preview the
   current research boxes or an explicitly selected tracker proposal).
2. Read the editable snapshot with TrajectoryPointEditService.read. A missing
   trajectory has revision 0. Points have stable IDs, local revision and active status.
3. Propose a manual point, accept an evidence centre, move a point, logically
   delete it, or restore a deleted point.
4. Require explicit confirmation, researcher pseudonym, and nonempty reason.
5. Apply using the revision tokens from the reviewed snapshot. Reload the scene
   after success, or reload/review on conflict. Never silently retry a stale edit.

Each transaction locks the Track first, then trajectory, then affected point;
every successful edit advances the Track revision and trajectory revision
(the first creation initializes trajectory revision 1). Existing point revisions
advance on each state change. Archived or consumed Tracks are read-only.
One point per Track/frame is maintained even after deletion. Move preserves frame
and timestamp and changes source to manual; retained source IDs in the journal
continue referencing the original evidence. Delete preserves coordinates and
provenance; restore reactivates the very same point, not the current bounding box.
No source observation, box, event, Subject or video is altered by the service.
Raw proposal acceptance does not approve any Subject identity.

## API example

```python
from src.database.connection import SessionLocal
from src.services import TrajectoryPointEditService
from src.trajectory import TrajectoryPointData

editor = TrajectoryPointEditService(SessionLocal)
scope = (project_id, video_id, track_id)  # actual database IDs
snapshot = editor.read(*scope, include_deleted=True)
# Example only: actual video is 25 fps; frame 25 belongs to the Track.
candidate = TrajectoryPointData(25, 1.0, 100, 120, "manual")
result = editor.add_point(
    *scope, point=candidate,
    expected_track_revision=snapshot.track_revision,
    expected_trajectory_revision=snapshot.trajectory_revision,
    confirmed=True, reviewer_id="R01", reason="Visible pedestrian centre",
)
point = result.points[0]
result = editor.change_point(
    *scope, point.point_id, operation="move", coordinates=(104, 120),
    expected_track_revision=result.track_revision,
    expected_trajectory_revision=result.trajectory_revision,
    expected_point_revision=point.revision,
    confirmed=True, reviewer_id="R01", reason="Corrected centre",
)
# For delete or restore, omit coordinates and use the latest reviewed tokens.
```

For evidence-backed creation, pass an actual point returned by
TrajectoryCalculationService.preview_boxes or preview_tracking. The service
validates exact centre, confidence, scope, current box revision, completed nominal
tracking/detection runs and dimensions. Review the proposal and its Track
revision; do not silently substitute a later revision after review. One point is
edited per transaction; the result contains only that affected point. Read supports
keyset pagination using after_frame and limit (maximum 10,000).

## Qt integration

src/gui/trajectory_point_editing.py exposes image_coordinates(view, x, y),
pick_editable_point(view, x, y), and resolve_edit_target(service, target). Picking
only considers visible stored vertices, not line segments, raw previews, hidden
future points or letterbox pixels. Ambiguous coincident vertices require a more
specific selection (e.g. single Track mode). The target includes the scene Track
revision; resolve returns reviewed revision tokens and stable point ID without
writing. Convert the desired click position with image_coordinates and submit the
change only after confirmation and reason entry. Reload via the visualisation
service and reset scene after commit. This is a reusable integration API, not a
finished mouse-drag editor or application-wide editing panel.

## Persistence and migration

Migration 1150a1e00001 adds trajectory_point_revisions, with point revision,
Track/trajectory revision, actor, reason, operation, before/after JSONB snapshots,
time, and deferred historical evidence foreign keys. Legacy points are preserved
without fabricating create history; their first edit records the actual before state.
The service appends journal rows (not a DB-level immutable audit trigger).
Whole-project hard deletion retains the existing cascade policy; do not purge
research projects that must be retained for audit. Downgrade refuses to drop a
populated journal. No requirement or model checkpoint changes.

Phase 11.6 will build trajectory revision browsing/recovery and fuller integrity
verification on this journal. Phase 11.5 does not implement general undo/redo.
