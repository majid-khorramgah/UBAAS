"""Movable viewport-local geometry review controls; no geometry writes."""
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


class _DragHandle(QLabel):
    def __init__(self, toolbar):
        super().__init__("Drag", toolbar)
        self.toolbar = toolbar
        self.offset = None
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("Move proposal controls")
        self.setToolTip("Drag to move the controls away from the box. Double-click to restore automatic placement.")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.offset = event.globalPosition().toPoint()-self.toolbar.mapToGlobal(QPoint())
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.offset is not None:
            point = self.toolbar.parentWidget().mapFromGlobal(event.globalPosition().toPoint()-self.offset)
            self.toolbar.move_manually(point)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.offset is not None:
            self.offset = None
            self.setCursor(Qt.OpenHandCursor)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.offset = None
            self.setCursor(Qt.OpenHandCursor)
            self.toolbar.reset_placement()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class ProposalControls(QFrame):
    def __init__(self, viewport, commands, reposition):
        super().__init__(viewport)
        self.setFrameShape(QFrame.StyledPanel)
        self.setAutoFillBackground(True)
        self.manual_position = None
        self.reposition = reposition
        row = QHBoxLayout(self); row.setContentsMargins(3,3,3,3)
        row.setSpacing(4)
        self.handle = _DragHandle(self)
        row.addWidget(self.handle)
        for label, callback in commands:
            button = QPushButton(label)
            row.addWidget(button)
            button.clicked.connect(lambda checked=False, cb=callback: cb())
        self.hide()

    def hideEvent(self, event):
        self.handle.offset = None
        self.handle.setCursor(Qt.OpenHandCursor)
        super().hideEvent(event)

    def _clamped(self, point):
        viewport = self.parentWidget()
        return QPoint(max(0,min(point.x(),viewport.width()-self.width())),
                      max(0,min(point.y(),viewport.height()-self.height())))

    def move_manually(self, point):
        self.manual_position = self._clamped(point)
        self.move(self.manual_position)

    def reset_placement(self):
        self.manual_position = None
        self.reposition()

    def place(self, box):
        """Prefer non-overlapping positions; preserve user placement during edits."""
        self.adjustSize()
        if self.manual_position is not None:
            self.move(self._clamped(self.manual_position))
        else:
            gap=6
            candidates = (
                QPoint(box.left(),box.bottom()+gap),
                QPoint(box.left(),box.top()-self.height()-gap),
                QPoint(box.right()+gap,box.top()),
                QPoint(box.left()-self.width()-gap,box.top()),
            )
            # Clamp first, then choose the candidate with least occlusion.
            from PySide6.QtCore import QRect
            def overlap(point):
                hit = QRect(point,self.size()).intersected(box)
                return max(0,hit.width())*max(0,hit.height())
            point = min(map(self._clamped,candidates),key=overlap)
            self.move(point)
        self.show()
        self.raise_()
