from dataclasses import replace
from PySide6.QtGui import QImage
import pytest
from src.gui.trajectory_point_editing import image_coordinates, pick_editable_point, resolve_edit_target
from src.trajectory.visualisation import build_scene
from test_trajectory_view import view
from test_trajectory_visualisation import report
from src.services import ValidationError


def test_mapping(view):
    assert image_coordinates(view,100,100)==(50,40)
    assert image_coordinates(view,100,10) is None
    assert image_coordinates(view,float("nan"),10) is None


def test_ambiguous_and_single(view):
    assert pick_editable_point(view,4,100) is None
    view.set_selected_track(1)
    view.set_options(replace(view.options,mode="single"))
    target=pick_editable_point(view,4,100)
    assert (target.track_id,target.frame_number,target.track_revision)==(1,1,1)
    assert pick_editable_point(view,22,100) is None  # line midpoint
    assert pick_editable_point(view,100,100) is None  # gap


def test_hidden_future_and_preview(view):
    view.set_scene(build_scene([report()]))
    img=QImage(100,80,QImage.Format.Format_RGB32);img.fill(0)
    view.set_video_frame(img,2)
    assert pick_editable_point(view,160,100) is None
    view.set_options(replace(view.options,show_points=False))
    assert pick_editable_point(view,4,100) is None
    view.set_scene(build_scene([report(source="tracking_observation",run_id=1,tracker_id=1)]))
    assert pick_editable_point(view,4,100) is None


def test_stale_target(view):
    view.set_scene(build_scene([report()]))
    target=pick_editable_point(view,4,100)
    from src.services import TrajectoryEditSnapshot
    class Fake:
        def read(self,*args,**kwargs): return TrajectoryEditSnapshot(2,1,())
    with pytest.raises(ValidationError,match="stale"): resolve_edit_target(Fake(),target)
