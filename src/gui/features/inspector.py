"""Linked zoomed crop inspection of the current original-pixel draft."""
from math import floor,ceil,hypot
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QSizePolicy
from src.gui.image_viewport import ImageViewport
from src.gui.compact_controls import CompactControls

class CropInspector(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.crop=None
        layout=QVBoxLayout(self)
        self.preview=QLabel("Draw a box to inspect");self.preview.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);self.preview.setMinimumSize(100,80);self.preview.setAlignment(Qt.AlignCenter)
        self.metrics=QLabel("Pixel measurements only");self.metrics.setWordWrap(True)
        reset=QPushButton("Fit main view");reset.clicked.connect(window.viewer.surface.fit_image)
        layout.addWidget(self.preview,1);layout.addWidget(self.metrics);layout.addWidget(reset)
        window.viewer.surface.draft_changed.connect(self.show_draft)
    def show_draft(self,draft):
        canvas=self.window.viewer.surface
        if draft is None or canvas.original is None:
            self.crop=None;self.preview.clear();self.preview.setText("Draw a box to inspect");self.metrics.setText("Pixel measurements only");return
        x1,y1,x2,y2=draft.xyxy
        l,t,r,b=floor(x1),floor(y1),ceil(x2),ceil(y2)
        self.crop=canvas.original.copy(l,t,r-l,b-t)
        self.rescale()
        self.metrics.setText(f"Source pixels: {x2-x1:.1f} × {y2-y1:.1f}\nDiagonal: {hypot(x2-x1,y2-y1):.1f} px\nFrame: {draft.context.frame_index}")
    def rescale(self):
        if self.crop is not None:self.preview.setPixmap(self.crop.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))
    def resizeEvent(self,event):
        super().resizeEvent(event);self.rescale()

def install(window):
    window.inspector=CropInspector(window)
    window.add_panel("CropInspector","Crop inspector",window.inspector,Qt.RightDockWidgetArea)
    window.reference_view=LinkedFrameView(window)
    window.add_panel("ReferenceView","Linked / frozen frame",window.reference_view,Qt.RightDockWidgetArea)

class LinkedFrameView(QWidget):
    """Independent pan/zoom and freeze of the same video; no annotation writes."""
    def __init__(self,window):
        super().__init__();self.window=window;self.frozen=False;self.frame=None
        from PySide6.QtWidgets import QGraphicsView,QGraphicsScene,QGraphicsPixmapItem,QHBoxLayout,QCheckBox
        layout=QVBoxLayout(self);self.view=ImageViewport();self.scene=QGraphicsScene(self.view)
        self.view.setScene(self.scene);self.image=QGraphicsPixmapItem();self.scene.addItem(self.image);self.view.image=self.image
        self.view.setDragMode(QGraphicsView.ScrollHandDrag);layout.addWidget(self.view,1)
        self.info=QLabel("Open a registered video");layout.addWidget(self.info)
        row=CompactControls();layout.addLayout(row)
        self.freeze=QCheckBox("Freeze reference frame");row.addWidget(self.freeze);self.freeze.toggled.connect(self.toggle)
        for label,fn in (("Fit",self.fit),("Zoom +",lambda:self.zoom(1.25)),("Zoom −",lambda:self.zoom(.8))):
            b=QPushButton(label);row.addWidget(b);b.clicked.connect(fn)
        window.frame_changed.connect(self.refresh);window.scope_changed.connect(self.clear)
    def toggle(self,checked):
        self.frozen=checked
        if not checked:self.refresh()
        elif self.frame is not None:self.info.setText(f"Frozen reference: frame {self.frame}")
    def clear(self):
        self.freeze.blockSignals(True);self.freeze.setChecked(False);self.freeze.blockSignals(False)
        self.frozen=False;self.frame=None;self.image.setPixmap(QPixmap());self.view.reset_view();self.info.setText("Open registered video")
    def refresh(self):
        if self.frozen:return
        state=self.window.workspace.state;pix=self.window.viewer.surface.original
        if not state.frame_ready or pix is None:self.clear();return
        first=self.frame is None;self.frame=state.frame_index;self.image.setPixmap(pix)
        self.scene.setSceneRect(self.image.boundingRect())
        self.info.setText(f"Linked source frame {self.frame} · independent viewport")
        if first:self.fit()
    def fit(self):
        self.view.fit_image()
    def zoom(self,factor):
        self.view.zoom(factor)
