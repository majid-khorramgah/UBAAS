"""Linked zoomed crop inspection of the current original-pixel draft."""
from math import floor,ceil,hypot
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton

class CropInspector(QWidget):
    def __init__(self,window):
        super().__init__();self.window=window;self.crop=None
        layout=QVBoxLayout(self)
        self.preview=QLabel("Draw a box to inspect");self.preview.setMinimumSize(140,120);self.preview.setAlignment(Qt.AlignCenter)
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
