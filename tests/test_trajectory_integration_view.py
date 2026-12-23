"""Real service snapshots through the Qt point selection boundary."""
import pytest
from src.database.connection import SessionLocal
from src.services import TrajectoryVisualisationService, VisualTrackRequest, ValidationError
from src.gui.trajectory_view import TrajectoryView
from src.gui.trajectory_point_editing import pick_editable_point, resolve_edit_target
from test_trajectory_point_editing import editor, add, change
from test_trajectory_revision_service import revisions, recover
from test_trajectory_calculation_service import geometry
from test_trajectory_models import data
from test_track_subject_assignment import case, svc, key


def test_scene_selection_edit_recovery(qtbot, editor, revisions, geometry):
    t = geometry
    original = add(editor, t, data(x=40, y=60))
    visual = TrajectoryVisualisationService(SessionLocal)
    view = TrajectoryView()
    qtbot.addWidget(view)
    view.resize(320, 240)
    def reload():
        view.set_scene(visual.load_scene(t.project_id, t.video_id, [VisualTrackRequest(t.track_id)]))
    def pick(x, y):
        return pick_editable_point(view, *view.viewport_transform().map(x, y))
    reload()
    target = pick(40, 60)
    assert resolve_edit_target(editor, target).points == original.points
    change(editor, t, original, 'move', coordinates=(80, 90))
    with pytest.raises(ValidationError, match='stale'):
        resolve_edit_target(editor, target)
    reload()
    assert pick(40, 60) is None
    assert resolve_edit_target(editor, pick(80, 90)).points[0].data.x == 80
    recover(revisions, t, original.trajectory_revision)
    reload()
    assert resolve_edit_target(editor, pick(40, 60)).points[0].data == original.points[0].data
    assert pick(80, 90) is None
