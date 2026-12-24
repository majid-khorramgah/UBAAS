import numpy as np,pytest
from PySide6.QtCore import Qt,QPointF
from src.gui.box_draft import normalized_box
from src.gui.video_canvas import VideoCanvas
from src.gui.workspace import WorkspaceController,VideoScope,StaleWorkspaceContext

def test_clipped_and_reversed():
    assert normalized_box((20,30),(-5,2),100,100)==(0,2,20,30)
    for a,b in [((0,0),(0,0)),((200,200),(210,210)),((float("nan"),1),(5,5))]:
        with pytest.raises(ValueError):normalized_box(a,b,100,100)

def test_draft_frame_scope(qtbot):
    controller=WorkspaceController();controller.select_project(1)
    controller.complete_video(controller.request_video(2),VideoScope(1,2,100,50,10,5))
    controller.complete_frame(controller.request_frame(0),0)
    canvas=VideoCanvas(controller);qtbot.addWidget(canvas);canvas.resize(500,400);canvas.show()
    canvas.display(np.zeros((50,100,3),np.uint8))
    canvas.set_draw_mode(True);canvas.set_draft((10,10),(40,30))
    ctx=canvas.draft.context
    assert canvas.draft.xyxy==(10,10,40,30)
    controller.complete_frame(controller.request_frame(1),1)
    canvas.display(np.zeros((50,100,3),np.uint8))
    assert canvas.draft is None
    with pytest.raises(StaleWorkspaceContext):controller.require_current(ctx)

def test_mouse_rectangle(qtbot):
    c=WorkspaceController();c.select_project(1)
    c.complete_video(c.request_video(2),VideoScope(1,2,100,50,10,5))
    c.complete_frame(c.request_frame(0),0)
    v=VideoCanvas(c);qtbot.addWidget(v);v.resize(500,400);v.show()
    v.display(np.zeros((50,100,3),np.uint8));v.set_draw_mode(True)
    start=v.mapFromScene(QPointF(10,10));end=v.mapFromScene(QPointF(50,30))
    qtbot.mousePress(v.viewport(),Qt.LeftButton,pos=start)
    qtbot.mouseMove(v.viewport(),end)
    qtbot.mouseRelease(v.viewport(),Qt.LeftButton,pos=end)
    assert v.draft is not None
    assert abs(v.draft.xyxy[0]-10)<1
    assert abs(v.draft.xyxy[2]-50)<1
