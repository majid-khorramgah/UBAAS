"""Synthetic, dependency-free preview of the new workspace state contract.

Run as python -m scripts.demo_phase18_workspace from the repository root.
No database, model weights, media, GUI, or research evidence is involved.
"""
import json

from src.annotation.selection import SelectionCatalog, SubjectChoice, TrackChoice
from src.gui.workspace import (
    StaleWorkspaceContext, VideoScope, WorkingMode, WorkspaceController,
)


def main():
    c = WorkspaceController()
    c.select_project(1)
    c.complete_video(c.request_video(2), VideoScope(1, 2, 1920, 1080, 25, 100))
    c.complete_frame(c.request_frame(25), 25)
    context = c.capture_context()
    subject = SubjectChoice(8, 1, "S08")
    track = TrackChoice(9, 1, "T09", 0, 3, subject)
    catalog = SelectionCatalog(context.annotation_context, (subject,), (track,))
    c.apply_selection(context, catalog.select_track(9))
    selected = c.state.selection
    old_context = c.capture_context()
    c.set_mode(WorkingMode.SEMI_AUTOMATIC)
    old_seek = c.request_frame(30)
    latest_seek = c.request_frame(40)
    stale_response_rejected = False
    stale_editor_rejected = False
    try:
        c.complete_frame(old_seek, 30)
    except StaleWorkspaceContext:
        stale_response_rejected = True
    c.complete_frame(latest_seek, 40)
    try:
        c.require_current(old_context)
    except StaleWorkspaceContext:
        stale_editor_rejected = True
    print(json.dumps({
        "synthetic": True,
        "database_accessed": False,
        "research_validation": "not_assessed",
        "selection_example": {"subject_id": selected.subject_id, "track_id": selected.track_id},
        "current": {
            "project_id": c.state.project_id,
            "video_id": c.state.scope.video_id,
            "frame": c.state.frame_index,
            "seconds": c.capture_context().annotation_context.timestamp,
            "mode": c.state.mode.value,
            "selection": None,
        },
        "stale_response_rejected": stale_response_rejected,
        "stale_editor_rejected": stale_editor_rejected,
    }, indent=2))
    if not (stale_response_rejected and stale_editor_rejected and c.state.selection is None):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
