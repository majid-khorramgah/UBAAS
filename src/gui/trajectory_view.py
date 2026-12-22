"""Reusable Qt image-plane overlay widget, independent of the application shell."""
from dataclasses import replace
from math import hypot

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QBrush, QPolygonF, QPainterPath
from PySide6.QtWidgets import QWidget

from src.trajectory.visualisation import (
    TrajectoryScene, OverlayOptions, plan_overlay, fit_viewport, hit_test,
)


def image_from_bgr(frame):
    """Copy an OpenCV BGR frame into an owned Qt image (no mutable shared buffer)."""
    if not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3:
        raise ValueError("Expected uint8 HxWx3 BGR frame.")
    height,width=frame.shape[:2]
    if min(height,width)<=0:
        raise ValueError("Empty frame.")
    frame=np.ascontiguousarray(frame)
    return QImage(frame.data,width,height,frame.strides[0],QImage.Format.Format_BGR888).copy()


class TrajectoryView(QWidget):
    """Display single/multiple paths on a background frame or image-plane canvas.

    All Qt calls belong on the GUI thread. Clicking visible paths/points selects
    an existing Track; no persistence or annotation changes occur.
    """
    track_selected=Signal(object)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._scene=None
        self._options=OverlayOptions()
        self._frame=None
        self._current_frame=None
        self._display=()
        self.setMinimumSize(160,120)

    @property
    def scene(self):
        return self._scene

    @property
    def options(self):
        return self._options

    @property
    def current_frame(self):
        return self._current_frame

    @property
    def display_tracks(self):
        return self._display

    def _refresh(self):
        self._display=() if self._scene is None else plan_overlay(
            self._scene,options=self._options,current_frame=self._current_frame)
        self.update()

    def set_scene(self,scene):
        if not isinstance(scene,TrajectoryScene):
            raise TypeError("Expected TrajectoryScene.")
        # Validate before atomically replacing the scene; stale image/selection
        # are cleared because matching dimensions do not prove video identity.
        display=plan_overlay(scene,options=OverlayOptions())
        self._scene=scene
        self._options=OverlayOptions()
        self._frame=None
        self._current_frame=None
        self._display=display
        self.update()

    def clear_scene(self):
        self._scene=None
        self._options=OverlayOptions()
        self._frame=None
        self._current_frame=None
        self._refresh()

    def set_options(self,options):
        if not isinstance(options,OverlayOptions):
            raise TypeError("Expected OverlayOptions.")
        if self._scene is None:
            raise ValueError("Set a scene first.")
        display=plan_overlay(self._scene,options=options,current_frame=self._current_frame)
        changed=options.selected_track_id!=self._options.selected_track_id
        self._options=options
        self._display=display
        self.update()
        if changed:
            self.track_selected.emit(options.selected_track_id)

    def set_selected_track(self,track_id):
        # Clearing selection from single mode returns to multiple mode.
        self.set_options(replace(self._options,selected_track_id=track_id,
                                 mode="multiple" if track_id is None else self._options.mode))

    def set_video_frame(self,image,frame_number):
        """Show owned original-size QImage and paths observed up to this frame.

        Caller must supply the actual frame from the scene's video; dimensions
        are validated but pixels do not establish video identity.
        """
        if self._scene is None:
            raise ValueError("Set a scene first.")
        if not isinstance(image,QImage) or image.isNull():
            raise ValueError("Expected non-null QImage.")
        if (image.width(),image.height())!=(self._scene.width,self._scene.height):
            raise ValueError("Frame dimensions differ from scene.")
        if frame_number is None:
            raise ValueError("Video frame number is required.")
        display=plan_overlay(self._scene,options=self._options,current_frame=frame_number)
        owned=image.copy()
        owned.setDevicePixelRatio(1)
        self._frame=owned
        self._current_frame=frame_number
        self._display=display
        self.update()

    def clear_video_frame(self):
        """Return to static full-trajectory image-plane canvas."""
        self._frame=None
        self._current_frame=None
        self._refresh()

    def viewport_transform(self):
        if self._scene is None or min(self.width(),self.height())<=0:
            return None
        return fit_viewport(self._scene.width,self._scene.height,self.width(),self.height())

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self._scene is not None:
            v=self.viewport_transform()
            if v is not None:
                pos=event.position()
                track_id=hit_test(self._display,v,pos.x(),pos.y(),options=self._options)
                if track_id is not None:
                    self.set_selected_track(track_id)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor("#101722"))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            v=self.viewport_transform()
            if v is None:
                painter.setPen(QColor("#cbd5e1"))
                painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"No trajectory scene")
                return
            rect=QRectF(v.x,v.y,v.width,v.height)
            painter.fillRect(rect,QColor("#253341"))
            if self._frame is not None:
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawImage(rect,self._frame)
            painter.save()
            painter.setClipRect(rect)
            for d in self._display:
                self._draw_track(painter,v,d,rect)
            painter.restore()
        finally:
            painter.end()

    def _draw_track(self,painter,v,d,rect):
        opt=self._options
        color=QColor(*d.track.color)
        if opt.selected_track_id is not None and not d.selected:
            color.setAlpha(145)
        thickness=3.5 if d.selected else 1.8
        pen=QPen(color,thickness)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        def xy(p):
            return QPointF(*v.map(p.x,p.y))
        for frag in d.fragments:
            poly=QPolygonF([xy(p) for p in frag])
            if opt.show_paths and len(poly)>1:
                painter.drawPolyline(poly)
            if opt.show_points or opt.show_paths and len(poly)==1:
                painter.setBrush(QBrush(color))
                radius=3.2 if d.selected else 2.2
                for p in poly:
                    painter.drawEllipse(p,radius,radius)
                painter.setBrush(Qt.BrushStyle.NoBrush)
        for a,b in d.arrows:
            start,end=xy(a),xy(b)
            dx,dy=end.x()-start.x(),end.y()-start.y()
            length=hypot(dx,dy)
            if length<2:
                continue
            ux,uy=dx/length,dy/length
            size=min(10,max(3,length*.6))
            painter.setPen(QPen(color,2))
            painter.drawLine(start,end)
            painter.drawLine(end,QPointF(end.x()-ux*size-uy*size*.48,end.y()-uy*size+ux*size*.48))
            painter.drawLine(end,QPointF(end.x()-ux*size+uy*size*.48,end.y()-uy*size-ux*size*.48))
        for mark in d.endpoint_marks:
            p=xy(mark.point)
            candidate=mark.classification in ("entry_candidate","exit_candidate")
            gap=mark.classification=="gap_boundary"
            ink=QColor("#fbbf24") if gap else QColor("#4ade80") if candidate and mark.role=="start" else QColor("#fb7185") if candidate else color
            painter.setPen(QPen(ink,2))
            painter.setBrush(QBrush(ink) if candidate else QBrush(Qt.BrushStyle.NoBrush))
            x,y=p.x(),p.y()
            if gap:
                painter.drawPolygon(QPolygonF([QPointF(x,y-5),QPointF(x+5,y),QPointF(x,y+5),QPointF(x-5,y)]))
            elif mark.role=="start":
                painter.drawEllipse(p,6,6)
            else:
                painter.drawRect(QRectF(x-5,y-5,10,10))
        if opt.show_labels and d.latest is not None:
            p=xy(d.latest)
            # Last observed point is not claimed to be the current position.
            text=f"{d.track.label} | f{d.latest.frame_number}"
            metrics=painter.fontMetrics()
            max_width=max(1,int(rect.width()-12))
            text=metrics.elidedText(text,Qt.TextElideMode.ElideRight,max_width)
            width=min(rect.width(),metrics.horizontalAdvance(text)+12)
            height=metrics.height()+8
            x=max(rect.left(),min(p.x()+8,rect.right()-width))
            y=max(rect.top(),min(p.y()-height-8,rect.bottom()-height))
            box=QRectF(x,y,width,height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(13,20,30,220))
            painter.drawRoundedRect(box,4,4)
            painter.setPen(QColor("#f1f5f9"))
            painter.drawText(box.adjusted(6,0,-6,0),Qt.AlignmentFlag.AlignVCenter,text)
