"""Offscreen PySide6 rendering, frame ownership, controls and interaction."""
from dataclasses import replace
import numpy as np
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtGui import QImage,QColor
from src.gui.trajectory_view import TrajectoryView,image_from_bgr
from src.trajectory.visualisation import build_scene,OverlayOptions
from test_trajectory_visualisation import report


@pytest.fixture
def view(qtbot):
    v=TrajectoryView();qtbot.addWidget(v)
    v.resize(200,200);v.set_scene(build_scene([report(),report(2)]))
    v.show();qtbot.wait(10)
    return v


def test_render_and_select(qtbot,view):
    v=view.viewport_transform()
    assert (v.y,v.width,v.height)==(20,200,160)
    grab=view.grab().toImage()
    assert not grab.isNull()
    assert grab.pixelColor(100,2)==QColor("#101722")
    # Path location maps to the image rect, above blank canvas background.
    assert grab.pixelColor(20,100)!=QColor("#253341")
    with qtbot.waitSignal(view.track_selected) as signal:
        qtbot.mouseClick(view,Qt.MouseButton.LeftButton,pos=QPoint(20,100))
    assert signal.args==[2]
    assert view.options.selected_track_id==2
    view.set_options(replace(view.options,mode="single"))
    assert [d.track.track_id for d in view.display_tracks]==[2]
    view.set_selected_track(None)
    assert view.options.mode=="multiple"


def test_frame_ownership_prefix_and_clear(view):
    image=QImage(100,80,QImage.Format.Format_RGB32);image.fill(QColor("#c02020"))
    view.set_video_frame(image,2)
    image.fill(QColor("#2020c0"))
    assert view.current_frame==2
    assert all(d.latest.frame_number==2 for d in view.display_tracks)
    view.set_options(OverlayOptions(show_paths=False,show_points=False,show_directions=False,
                                    show_endpoints=False,show_gaps=False,show_labels=False))
    assert view.grab().toImage().pixelColor(100,100)==QColor("#c02020")
    view.clear_video_frame()
    assert view.current_frame is None and all(d.latest.frame_number==5 for d in view.display_tracks)


def test_wrong_frame_and_invalid_selection_atomic(view):
    old=view.display_tracks
    image=QImage(99,80,QImage.Format.Format_RGB32)
    with pytest.raises(ValueError): view.set_video_frame(image,1)
    with pytest.raises(ValueError): view.set_selected_track(999)
    assert view.display_tracks==old and view.current_frame is None


def test_set_scene_clears_stale_state(view):
    view.set_selected_track(1)
    image=QImage(100,80,QImage.Format.Format_RGB32);image.fill(0)
    view.set_video_frame(image,2)
    view.set_scene(build_scene([report(3)]))
    assert view.current_frame is None and view.options.selected_track_id is None
    assert [d.track.track_id for d in view.display_tracks]==[3]
    view.clear_scene()
    assert view.scene is None and view.display_tracks==()


def test_bgr_conversion_owns_data():
    frame=np.zeros((4,5,3),dtype=np.uint8)
    frame[:]=(10,20,30)
    image=image_from_bgr(frame[:,::-1])
    frame[:]=0
    assert (image.width(),image.height())==(5,4)
    assert image.pixelColor(0,0).getRgb()[:3]==(30,20,10)


@pytest.mark.parametrize("frame",[None,np.zeros((2,3)),np.zeros((2,3,3),dtype=np.float32),np.zeros((0,3,3),dtype=np.uint8)])
def test_bad_bgr(frame):
    with pytest.raises(ValueError): image_from_bgr(frame)
