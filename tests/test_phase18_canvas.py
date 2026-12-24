import numpy as np
from PySide6.QtCore import QPointF
from src.gui.video_canvas import VideoCanvas

def test_image_mapping_and_zoom(qtbot):
    canvas=VideoCanvas();qtbot.addWidget(canvas);canvas.resize(800,600);canvas.show()
    canvas.display(np.zeros((240,320,3),np.uint8))
    before=canvas.transform().m11()
    canvas.zoom(1.2)
    assert canvas.transform().m11()>before
    image=QPointF(100,80)
    actual=canvas.image_point(canvas.mapFromScene(image))
    assert abs(actual.x()-image.x())<1 and abs(actual.y()-image.y())<1
    canvas.fit_image()
    assert abs(canvas.transform().m11()-before)<.05

def test_preserve_scale_across_frames(qtbot):
    canvas=VideoCanvas();qtbot.addWidget(canvas)
    canvas.display(np.zeros((240,320,3),np.uint8));canvas.zoom(1.2)
    zoom=canvas.transform().m11()
    canvas.display(np.full((240,320,3),150,np.uint8))
    assert canvas.transform().m11()==zoom
    canvas.reset()
    assert canvas.original is None
