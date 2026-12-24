"""Image-space QGraphicsView; zoom and pan never mutate research geometry."""
import cv2
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QImage,QPixmap,QPainter
from PySide6.QtWidgets import QGraphicsView,QGraphicsScene,QGraphicsPixmapItem

class VideoCanvas(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.image=QGraphicsPixmapItem();self.scene().addItem(self.image)
        self.original=None
        self.setMinimumSize(320,220)
        self.setBackgroundBrush(Qt.black)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self._fit=True
        self.setAccessibleName("Video canvas; wheel zoom and drag to pan")

    def display(self,frame):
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

    def zoom(self,factor):
        if self.original is None:return
        if not 0.1<=self.transform().m11()*factor<=32:return
        self.scale(factor,factor);self._fit=False

    def wheelEvent(self,event):
        if self.original is None:return super().wheelEvent(event)
        self.zoom(1.2 if event.angleDelta().y()>0 else 1/1.2);event.accept()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self._fit:self.fit_image()

    def reset(self):
        self.original=None;self.image.setPixmap(QPixmap());self.resetTransform();self._fit=True

    def image_point(self,viewport_point):
        """Return floating-point original-pixel coordinates."""
        return self.mapToScene(viewport_point)
