"""Native Qt regression: isolated database, no weights or external video needed."""
import cv2
import numpy as np
import pytest
from PySide6.QtCore import Qt, QSettings, QPoint, QPointF, QEvent
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDockWidget, QScrollArea, QWidget, QVBoxLayout, QPushButton
from src.gui.desktop import MainWindow
from src.gui.workspace import VideoScope
from src.gui.dock_workspace import dock_host
from src.gui.compact_controls import CompactControls
from src.services.project_catalogue_service import ProjectCatalogue
from src.services.video_catalogue_service import VideoCatalogue
from src.database.connection import SessionLocal
from src.annotation.timeline import TimelineEvent, TimelineSnapshot
from src.annotation.event_editing import EventEditTarget
from src.annotation.domain import ValidationStatus


def make_window(qtbot, tmp_path):
    settings=QSettings(str(tmp_path/"layout.ini"),QSettings.IniFormat)
    w=MainWindow(session_factory=SessionLocal,settings=settings)
    qtbot.addWidget(w)
    w.resize(1480,900);w.show();qtbot.wait(80)
    for name in ("Projects","Scope","Timeline"):
        w.docks[name].show();w.docks[name].raise_()
    qtbot.wait(80)
    return w


def resize_docks(w, qtbot, side, bottom):
    w.resizeDocks([w.docks["Projects"],w.docks["Scope"]],[side,side],Qt.Horizontal)
    w.resizeDocks([w.docks["Timeline"]],[bottom],Qt.Vertical)
    qtbot.wait(100)


def test_dock_resize_fit_and_zoom(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path)
    canvas=w.viewer.surface
    canvas.display(np.zeros((720,1280,3),np.uint8))
    resize_docks(w,qtbot,200,200)
    before=(canvas.width(),canvas.height(),canvas.transform().m11())
    widths=(w.docks["Projects"].width(),w.docks["Scope"].width(),w.docks["Timeline"].height())
    resize_docks(w,qtbot,340,330)
    after=(canvas.width(),canvas.height(),canvas.transform().m11())
    actual=(w.docks["Projects"].width(),w.docks["Scope"].width(),w.docks["Timeline"].height())
    assert all(b>a for a,b in zip(widths,actual))
    assert all(b<a for a,b in zip(before,after))
    assert canvas.transform().m11()==pytest.approx(canvas.transform().m22())
    canvas.zoom(5);canvas.centerOn(QPointF(640,360));qtbot.wait(30)
    scale=canvas.transform().m11()
    center=canvas.mapToScene(canvas.viewport().rect().center())
    resize_docks(w,qtbot,200,200)
    assert canvas.transform().m11()==pytest.approx(scale)
    assert (canvas.mapToScene(canvas.viewport().rect().center())-center).manhattanLength()<15
    canvas.fit_image()
    assert canvas.transform().m11()==pytest.approx(before[2],abs=.02)
    assert canvas.original.width()==1280 and canvas.original.height()==720


def test_native_splitter_drag(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path)
    resize_docks(w,qtbot,220,210)
    dock=w.docks["Projects"]
    before=dock.width()
    pos=QPoint(dock.geometry().right()+2,dock.geometry().center().y())
    def send(kind,p,button,buttons):
        QApplication.sendEvent(w,QMouseEvent(kind,QPointF(p),QPointF(w.mapToGlobal(p)),
                                button,buttons,Qt.NoModifier))
        qtbot.wait(40)
    send(QEvent.MouseMove,pos,Qt.NoButton,Qt.NoButton)
    send(QEvent.MouseButtonPress,pos,Qt.LeftButton,Qt.LeftButton)
    send(QEvent.MouseMove,pos+QPoint(65,0),Qt.NoButton,Qt.LeftButton)
    send(QEvent.MouseButtonRelease,pos+QPoint(65,0),Qt.LeftButton,Qt.NoButton)
    assert dock.width()>before+10


def test_all_docks_scroll_and_future_panels_use_same_host(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path)
    for d in w.docks.values():
        assert isinstance(d.widget(),QScrollArea)
        assert d.widget().widgetResizable()
        assert d.allowedAreas()==Qt.AllDockWidgetAreas
        assert d.features() & QDockWidget.DockWidgetFloatable
        assert d.features() & QDockWidget.DockWidgetMovable
        assert d.features() & QDockWidget.DockWidgetClosable
    panel=QWidget();layout=QVBoxLayout(panel)
    huge=QPushButton("Oversized content");huge.setMinimumSize(900,600);layout.addWidget(huge)
    d=w.add_panel("Regression","Regression",panel,Qt.LeftDockWidgetArea)
    w.tabifyDockWidget(w.docks["Projects"],d);d.raise_()
    w.resizeDocks([d],[170],Qt.Horizontal);qtbot.wait(80)
    assert d.widget().horizontalScrollBar().maximum()>0
    assert d.widget().verticalScrollBar().maximum()>0
    d.widget().verticalScrollBar().setValue(d.widget().verticalScrollBar().maximum())
    assert d.widget().widget() is panel
    assert w.dock_contents["Regression"] is panel
    existing=QScrollArea();existing.setWidget(QWidget())
    assert dock_host(existing,Qt.RightDockWidgetArea) is existing


def test_layout_restore_and_reset(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path)
    d=w.docks["Projects"];w.addDockWidget(Qt.RightDockWidgetArea,d)
    d.show();d.raise_();w.docks["Timeline"].hide();qtbot.wait(60)
    d.setFloating(True);qtbot.wait(60)
    assert d.isFloating()
    d.setFloating(False);w.addDockWidget(Qt.RightDockWidgetArea,d)
    qtbot.wait(60)
    w.close()
    w2=MainWindow(session_factory=SessionLocal,settings=w.settings)
    qtbot.addWidget(w2);w2.show();qtbot.wait(100)
    assert w2.dockWidgetArea(w2.docks["Projects"])==Qt.RightDockWidgetArea
    assert w2.docks["Timeline"].isHidden()
    w2.reset_layout();qtbot.wait(100)
    assert w2.dockWidgetArea(w2.docks["Projects"])==Qt.LeftDockWidgetArea
    assert not w2.docks["Timeline"].isHidden()


def test_box_draft_survives_resize_and_reset(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path);c=w.workspace
    c.select_project(1);c.complete_video(c.request_video(2),VideoScope(1,2,1280,720,10,5))
    c.complete_frame(c.request_frame(0),0)
    canvas=w.viewer.surface;canvas.display(np.zeros((720,1280,3),np.uint8))
    draft=canvas.set_draft((10,20),(180,210))
    w.viewer.timer.start(60000)
    resize_docks(w,qtbot,340,330);w.reset_layout();qtbot.wait(50)
    assert canvas.draft is draft and canvas.draft.xyxy==(10,20,180,210)
    assert c.state.frame_index==0 and w.viewer.timer.isActive()
    w.viewer.timer.stop()


def test_timeline_draft_survives_layout_changes(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path);p=w.timeline.panel
    e=TimelineEvent(EventEditTarget(1,2,1,1),10,20,"WALK",ValidationStatus.PENDING,track_id=3)
    p.set_snapshot(TimelineSnapshot(1,2,100,(e,)))
    p.set_coverage({3:(0,100)},10)
    p.stage_interval(e.target,12,24)
    resize_docks(w,qtbot,320,150)
    w.docks["Timeline"].hide();w.docks["Timeline"].show()
    w.reset_layout();qtbot.wait(50)
    assert p.drafts.items[1].start==12 and p.drafts.items[1].end==24
    p.drafts.clear()


def test_real_playback_continues_while_resizing(qtbot,tmp_path):
    w=make_window(qtbot,tmp_path)
    p=ProjectCatalogue(SessionLocal).create("Dock playback test")
    path=tmp_path/"motion.avi"
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
    assert writer.isOpened()
    for i in range(100):writer.write(np.full((48,64,3),i%255,np.uint8))
    writer.release()
    record=VideoCatalogue(SessionLocal).import_video(p.id,path)
    w.select_project(p.id);w.viewer.open_video(record,cfr_confirmed=True)
    w.viewer.play()
    resize_docks(w,qtbot,340,330)
    qtbot.waitUntil(lambda:w.workspace.state.frame_index>=2,timeout=4000)
    assert w.viewer.timer.isActive() and w.viewer.engine.is_opened
    w.viewer.pause()


def test_compact_row_reflows_without_recreating_buttons(qtbot):
    panel=QWidget();qtbot.addWidget(panel)
    row=CompactControls(panel)
    buttons=[QPushButton("Command "+str(i)) for i in range(7)]
    for b in buttons:row.addWidget(b)
    panel.resize(1100,300);panel.show();qtbot.wait(40)
    assert max(b.y() for b in buttons)-min(b.y() for b in buttons)<5
    panel.resize(210,300);qtbot.wait(40)
    assert max(b.y() for b in buttons)-min(b.y() for b in buttons)>10
    assert all(panel.rect().contains(b.geometry()) for b in buttons)
