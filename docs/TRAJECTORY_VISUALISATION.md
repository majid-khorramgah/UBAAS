# Phase 11.4 — Single and Multiple Trajectory Visualisation

## Purpose

Provide a reusable PySide6 image-plane widget and a pure display model for the UBAAS research trajectory workflow. Render one selected Track or multiple Tracks over an original-sized video frame; alternatively render a static blank image-plane canvas. This is a standalone component, not the final integrated application GUI. No database or annotation writes occur.

## Data flow and scope

```text
TrajectoryCalculationService read-only snapshot
  -> TrajectoryVisualisationService (one transaction for all requested Tracks)
  -> immutable TrajectoryScene (validated same-video display inputs)
  -> plan_overlay (selection, chronological prefix, independent visual layers)
  -> TrajectoryView (QPainter, aspect-fit original frame, selection signal)
```

- Project/video identifiers, dimensions, nominal fps and duration must match; all requested reports must share the same frame window and have distinct research Track IDs.
- The service takes explicit `VisualTrackRequest(track_id, source="stored")` values. It reads all chosen Tracks in one PostgreSQL REPEATABLE READ / READ ONLY transaction using the existing Phase 11.2 source and scope validation. It does not discover or automatically approve Track/Subject associations. Sources: existing active stored points, current active research box revisions, or explicitly selected completed raw tracking run/local tracker ID. A raw proposal label identifies run and local tracker ID and marks Subject as unconfirmed, regardless of the owning research Track's current assignment.
- Calculation reports now append optional current Track code and Subject ID from the same snapshot. Older positional construction still works. For a raw proposal this metadata is context only; the display suppresses the Subject ID.
- Limits: 1–32 Tracks, at most 10,000 points per Track and 50,000 total points, explicit error rather than silent truncation. For larger scenes request a shorter common frame window or fewer Tracks. Current implementation builds the display plan in memory when the view changes; performance at the maximum limits is not a real-time guarantee.
- Scene color assignment is deterministic for the same sorted Track membership. Colors are distinct within a scene (golden-angle hues); when membership changes, colors may shift. A selected Track is drawn last with thicker path and larger points; other Tracks are dimmed. No data are changed by selection.

## Visual semantics and controls

| Symbol / control | Meaning |
| --- | --- |
| Colored line and points | Observed consecutive-frame fragment; never bridge missing frames |
| Arrow | Direction of the last available moving adjacent pair of each visible fragment; not body orientation or inferred motion |
| Start circle / end square | First/last observed point, not necessarily a physical crossing |
| Green filled circle / red filled square | Phase 11.3 candidate entry/exit only, not confirmed events |
| Amber hollow diamond | Observation gap boundary |
| Text label | Track ID/code, current Subject ID if available (or unassigned/unconfirmed) and last observed frame |
| Single mode | Selected Track only |
| Multiple mode | All supplied Tracks; optional selected Track emphasis |

All paths, points, directions, endpoint symbols, gap symbols and labels can be toggled independently. In frame-prefix display only points with frame number <= current frame are drawn. A gap end is revealed only once the next observed fragment begins; an entry candidate is not shown before its adjacent evidence is available. The analysis is an offline snapshot, not an online tracker; endpoints and labels still describe observations from the selected analysis. The label is at the last displayed point, not a claim that the person remains there in the current frame. No interpolation, line bridging at gaps, or geographic heading.

`TrajectoryView` uses uniform aspect-fit scaling, with letterboxing/pillarboxing and clipping to image bounds. Coordinates remain in original image pixels and all render primitives map through a common viewport. The frame must be a non-null QImage with exact source dimensions; the image is copied to avoid aliasing mutable video buffers. `image_from_bgr` converts/copies a uint8 HxWx3 OpenCV frame. Caller must ensure the frame is from the scene's actual video and supply its correct frame index; dimensions alone do not authenticate video identity. Selecting a new scene clears stale image/frame/selection. Click near a visible path/point (8 display pixels) to select; topmost wins ties. Arrows, labels and endpoint symbols alone are not separate hit targets. Labels are clipped/elided at edges; dense labels can overlap, collision avoidance is not implemented. Full playback controls, keyboard shortcuts, zoom, point editing and persistent user preferences are later work.

## Run the standalone demonstration

From the repository root within the existing virtual environment:

```powershell
python -m scripts.demo_trajectory_visualisation
```

The demonstration uses synthetic coordinates and a blank/grid image, with Track selector, toggle controls, full path checkbox and frame slider. No database, models or real video needed. A real frame can be provided by the existing playback engine via the integration API below. The demo is deliberately separate from `main.py` and is not the final main window.

## Integrate with real video

```python
from PySide6.QtWidgets import QApplication
from src.database.connection import SessionLocal
from src.services import TrajectoryVisualisationService, VisualTrackRequest
from src.gui.trajectory_view import TrajectoryView, image_from_bgr
from src.trajectory.visualisation import OverlayOptions
from src.video.playback import VideoPlaybackEngine

app = QApplication([])
# Replace example IDs with actual project/video/Track IDs.
scene = TrajectoryVisualisationService(SessionLocal).load_scene(
    1, 1, [VisualTrackRequest(1), VisualTrackRequest(2, "research_box")]
)
view = TrajectoryView()
view.set_scene(scene)
view.set_options(OverlayOptions(mode="multiple", selected_track_id=1))
# Load/seek the corresponding original video using VideoPlaybackEngine.
# engine = VideoPlaybackEngine()
# engine.open(actual_video_path)
# engine.seek_frame(25)
# frame = engine.get_current_frame()
# if frame is not None:
#     view.set_video_frame(image_from_bgr(frame), 25)
view.track_selected.connect(print)
view.resize(960, 540)
view.show()
app.exec()
```

Only call the widget on the Qt GUI thread; production data-loading work should be moved off the GUI thread before integrating the complete application. Scene loading is synchronous in the service. No background playback scheduling or final workstation UI is introduced.

## Verification

Pure scene tests cover scope/duplicate/limits, source labels, color determinism, selection, gap-safe rendering plan, frame-prefix semantics, viewport transforms and hit testing. Real PostgreSQL tests cover same-snapshot multi-Track loading, explicit raw proposals, limits and data preservation. Offscreen PySide6 tests cover actual painting, clicking, single/multiple selection, image ownership, stale-state reset and BGR conversion. A synthetic static and frame-rendered screenshot were inspected locally. No new dependencies, migrations, weights or checkpoints; head remains 1110a1e00001. Next: Phase 11.5 — Point editing and deletion.
