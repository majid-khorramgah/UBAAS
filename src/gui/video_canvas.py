"""Image-space QGraphicsView; zoom and pan never mutate research geometry."""
import cv2
from PySide6.QtCore import Qt,QPointF,QRectF,Signal
from PySide6.QtGui import QImage,QPixmap,QPainter,QPen,QColor
from PySide6.QtWidgets import QGraphicsView,QGraphicsScene,QGraphicsPixmapItem,QGraphicsRectItem
from src.gui.box_draft import BoxDraft,normalized_box

class VideoCanvas(QGraphicsView):
    view_changed=Signal()
    draft_changed=Signal(object)
    track_picked=Signal(int)
    observed_box_picked=Signal(int)
    trajectory_picked=Signal(int,int)
    draft_moving=Signal(object)
    trajectory_moved=Signal(int,int,object)

    def __init__(self,workspace=None):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.image=QGraphicsPixmapItem();self.scene().addItem(self.image)
        self.original=None;self.active_track=None
        self.workspace=workspace;self.draw_enabled=False;self.draft=None;self._start=None
        self._edit_mode=None;self._initial=None;self._context=None
        self.point_edit_enabled=False;self.edit_observed_enabled=False;self._point_drag=None;self._point_preview=None
        self.draft_item=QGraphicsRectItem()
        pen=QPen(QColor("#42d9c8"),2,Qt.DashLine);pen.setCosmetic(True)
        self.draft_item.setPen(pen);self.draft_item.setZValue(100)
        self.scene().addItem(self.draft_item);self.draft_item.hide()
        self.setMinimumSize(320,220)
        self.setBackgroundBrush(Qt.black)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self._fit=True
        self.setAccessibleName("Video canvas; wheel zoom and drag to pan")

    def display(self,frame):
        self.clear_draft()
        rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB);h,w=rgb.shape[:2]
        pix=QPixmap.fromImage(QImage(rgb.data,w,h,rgb.strides[0],QImage.Format_RGB888).copy())
        new_size=self.original is None or self.original.size()!=pix.size()
        self.original=pix;self.image.setPixmap(pix)
        self.setSceneRect(QRectF(0,0,w,h))
        if new_size:self.fit_image()

    def fit_image(self):
        if self.original is not None:
            self.resetTransform()
            self.fitInView(self.image,Qt.KeepAspectRatio)
            self._fit=True
            self.view_changed.emit()

    def zoom(self,factor):
        if self.original is None:return
        if not 0.1<=self.transform().m11()*factor<=32:return
        self.scale(factor,factor);self._fit=False;self.view_changed.emit()

    def wheelEvent(self,event):
        if self.original is None:return super().wheelEvent(event)
        self.zoom(1.2 if event.angleDelta().y()>0 else 1/1.2);event.accept()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self._fit:self.fit_image()
        self.view_changed.emit()

    def reset(self):
        self.clear_draft()
        self.original=None;self.active_track=None;self.image.setPixmap(QPixmap());self.resetTransform();self._fit=True

    def image_point(self,viewport_point):
        """Return floating-point original-pixel coordinates."""
        return self.mapToScene(viewport_point)

    def set_draft_color(self,color):
        pen=QPen(color,2,Qt.DashLine);pen.setCosmetic(True);self.draft_item.setPen(pen)

    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            for item in self.items(event.position().toPoint()):
                tid=item.data(0)
                if type(tid) is int:
                    frame=item.data(1)
                    if type(frame) is int:self.trajectory_picked.emit(tid,frame)
                    else:self.track_picked.emit(tid)
                    event.accept();return
        super().mouseDoubleClickEvent(event)

    def set_draw_mode(self,enabled):
        self.point_edit_enabled=False;self.cancel_point_drag()
        self.draw_enabled=bool(enabled)
        self.setDragMode(QGraphicsView.NoDrag if enabled else QGraphicsView.ScrollHandDrag)

    def set_point_edit_mode(self):
        self.set_draw_mode(False);self.point_edit_enabled=True
        self.setDragMode(QGraphicsView.NoDrag)
    def cancel_point_drag(self):
        self._point_drag=None
        if self._point_preview is not None:
            self.scene().removeItem(self._point_preview);self._point_preview=None
    def point_coordinates(self,event):
        point=self.mapToScene(event.position().toPoint())
        return (max(0,min(self.original.width(),point.x())),max(0,min(self.original.height(),point.y())))

    def set_draft(self,a,b):
        if self.workspace is None or self.original is None:raise ValueError("No current decoded frame")
        context=self.workspace.capture_context()
        coords=normalized_box(a,b,self.original.width(),self.original.height())
        self.draft=BoxDraft(context,coords);self._show_box(coords);self.draft_changed.emit(self.draft)
        return self.draft

    def _show_box(self,coords):
        x1,y1,x2,y2=coords;self.draft_item.setRect(QRectF(x1,y1,x2-x1,y2-y1));self.draft_item.show()

    def clear_draft(self):
        self.cancel_point_drag()
        self.draft=None;self._start=None;self._initial=None;self._context=None
        self.draft_item.hide();self.draft_changed.emit(None)

    def mousePressEvent(self,event):
        if self.edit_observed_enabled and self.draft is None and self.original is not None and event.button()==Qt.LeftButton:
            for item in self.items(event.position().toPoint()):
                if item.data(2)=="observed_box":
                    self.observed_box_picked.emit(item.data(0));event.accept();return
        if self.point_edit_enabled and self.original is not None and event.button()==Qt.LeftButton:
            ctx=self.workspace.capture_context()
            for item in self.items(event.position().toPoint()):
                tid,frame=item.data(0),item.data(1)
                if type(tid) is int and frame==ctx.frame_index:
                    self._point_drag=(tid,frame,ctx)
                    pen=QPen(QColor("#42d9c8"),2,Qt.DashLine);pen.setCosmetic(True)
                    x,y=self.point_coordinates(event)
                    self._point_preview=self.scene().addEllipse(x-5,y-5,10,10,pen)
                    self._point_preview.setZValue(120)
                    event.accept();return
            return
        if not self.draw_enabled or self.original is None or event.button()!=Qt.LeftButton:
            return super().mousePressEvent(event)
        try:self._context=self.workspace.capture_context()
        except ValueError:return
        point=self.mapToScene(event.position().toPoint())
        if not self.sceneRect().contains(point):return
        self._start=point;self._initial=self.draft.xyxy if self.draft else None
        self._edit_mode="draw"
        if self._initial is not None:
            x1,y1,x2,y2=self._initial
            threshold=8/max(self.transform().m11(),.001)
            for name,x,y in (("tl",x1,y1),("tr",x2,y1),("bl",x1,y2),("br",x2,y2)):
                if abs(point.x()-x)<=threshold and abs(point.y()-y)<=threshold:
                    self._edit_mode=name;break
            else:
                if x1<=point.x()<=x2 and y1<=point.y()<=y2:self._edit_mode="move"
        event.accept()

    def _candidate(self,point):
        if self._edit_mode=="draw":
            return normalized_box((self._start.x(),self._start.y()),(point.x(),point.y()),self.original.width(),self.original.height())
        x1,y1,x2,y2=self._initial
        if self._edit_mode=="move":
            dx=max(-x1,min(self.original.width()-x2,point.x()-self._start.x()))
            dy=max(-y1,min(self.original.height()-y2,point.y()-self._start.y()))
            return x1+dx,y1+dy,x2+dx,y2+dy
        if self._edit_mode[0]=="t":y1=min(point.y(),y2-1)
        else:y2=max(point.y(),y1+1)
        if self._edit_mode[1]=="l":x1=min(point.x(),x2-1)
        else:x2=max(point.x(),x1+1)
        return normalized_box((x1,y1),(x2,y2),self.original.width(),self.original.height())

    def mouseMoveEvent(self,event):
        if self._point_drag:
            x,y=self.point_coordinates(event);self._point_preview.setRect(x-5,y-5,10,10);event.accept();return
        if self._start is None:return super().mouseMoveEvent(event)
        try:
            coords=self._candidate(self.mapToScene(event.position().toPoint()))
            self._show_box(coords);self.draft_moving.emit(coords)
        except ValueError:pass
        event.accept()

    def mouseReleaseEvent(self,event):
        if self._point_drag:
            tid,frame,ctx=self._point_drag;xy=self.point_coordinates(event);self.cancel_point_drag()
            try:self.workspace.require_current(ctx)
            except ValueError:return
            self.trajectory_moved.emit(tid,frame,xy);event.accept();return
        if self._start is None:return super().mouseReleaseEvent(event)
        try:
            self.workspace.require_current(self._context)
            coords=self._candidate(self.mapToScene(event.position().toPoint()))
            self.draft=BoxDraft(self._context,coords);self._show_box(coords);self.draft_changed.emit(self.draft)
        except ValueError:
            self.clear_draft()
        finally:self._start=None
        event.accept()

    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Delete,Qt.Key_Escape):
            self.clear_draft();event.accept()
        else:super().keyPressEvent(event)
