"""Standalone synthetic trajectory view demo; no DB or checkpoints required."""
from dataclasses import replace
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QPen
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QCheckBox,QSlider,QLabel
from src.gui.trajectory_view import TrajectoryView
from src.services.trajectory_calculation_service import TrajectoryCalculationReport
from src.trajectory import TrajectoryPointData, EndpointScope, MotionPolicy, calculate_motion
from src.trajectory.visualisation import build_scene, OverlayOptions


def demo_scene():
    scope=EndpointScope(640,360,25,10,0,9)
    reports=[]
    for tid,coords in (
        (1,[(10,250),(100,220),(195,165),(300,148),(410,90),(630,30)]),
        (2,[(630,290),(535,264),(450,242),(355,260),(210,293),(12,320)]),
        (3,[(110,50),(160,80),(200,110),(260,180),(330,230),(440,320)]),
    ):
        frames=[8,9,10,11,14,15] if tid==3 else [8,9,10,11,12,13]
        points=tuple(TrajectoryPointData(f,f/25,x,y,"manual") for f,(x,y) in zip(frames,coords))
        reports.append(TrajectoryCalculationReport(1,1,tid,1,"stored",None,None,0,None,
                       MotionPolicy(),points,calculate_motion(points),scope,tid+100,f"T{tid}"))
    return build_scene(reports)


def canvas():
    image=QImage(640,360,QImage.Format.Format_RGB32)
    image.fill(QColor("#233342"))
    p=QPainter(image)
    try:
        p.setPen(QPen(QColor("#33485b"),1))
        for x in range(0,641,40): p.drawLine(x,0,x,360)
        for y in range(0,361,40): p.drawLine(0,y,640,y)
    finally:
        p.end()
    return image


def main():
    app=QApplication.instance() or QApplication(sys.argv)
    window=QWidget(); window.setWindowTitle("UBAAS — Trajectory visualisation (synthetic demo)")
    layout=QVBoxLayout(window)
    view=TrajectoryView(); scene=demo_scene();view.set_scene(scene)
    controls=QHBoxLayout();layout.addLayout(controls)
    choice=QComboBox()
    choice.addItem("All trajectories",None)
    for t in scene.tracks: choice.addItem(f"Track {t.track_id}",t.track_id)
    controls.addWidget(choice)
    def choose(_):
        tid=choice.currentData()
        view.set_options(replace(view.options,mode="multiple" if tid is None else "single",selected_track_id=tid))
    choice.currentIndexChanged.connect(choose)
    for label,field in (("Paths","show_paths"),("Points","show_points"),("Directions","show_directions"),
                        ("Endpoints","show_endpoints"),("Gaps","show_gaps"),("Labels","show_labels")):
        cb=QCheckBox(label);cb.setChecked(True);controls.addWidget(cb)
        cb.toggled.connect(lambda checked,f=field:view.set_options(replace(view.options,**{f:checked})))
    layout.addWidget(view,1)
    timeline=QHBoxLayout();layout.addLayout(timeline)
    all_frames=QCheckBox("Full path");all_frames.setChecked(True);timeline.addWidget(all_frames)
    slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(0,15);slider.setValue(15);timeline.addWidget(slider,1)
    label=QLabel("Full path");timeline.addWidget(label)
    grid=canvas()
    def change(*_):
        slider.setEnabled(not all_frames.isChecked())
        if all_frames.isChecked():
            view.clear_video_frame();label.setText("Full path")
        else:
            view.set_video_frame(grid,slider.value());label.setText(f"Frame {slider.value()}")
    all_frames.toggled.connect(change);slider.valueChanged.connect(change);change()
    layout.addWidget(QLabel("Synthetic data | circle: start | square: end | amber diamond: gap | green/red: entry/exit candidate"))
    window.resize(980,650);window.show()
    return app.exec()


if __name__=="__main__":
    raise SystemExit(main())
