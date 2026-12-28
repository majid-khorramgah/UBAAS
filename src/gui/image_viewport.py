"""Aspect-preserving image viewport with explicit fit/manual view modes."""
from math import isfinite
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGraphicsView


class ImageViewport(QGraphicsView):
    view_changed = Signal()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fit = True
        self._fitting = False
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self._fit_scrollbars(True)

    def _fit_scrollbars(self, fit):
        # fitInView during resize can otherwise cause a recursive resize
        # through scrollbar show/hide. Manual zoom restores native scrollbars.
        policy = Qt.ScrollBarAlwaysOff if fit else Qt.ScrollBarAsNeeded
        if self.horizontalScrollBarPolicy() != policy:
            self.setHorizontalScrollBarPolicy(policy)
        if self.verticalScrollBarPolicy() != policy:
            self.setVerticalScrollBarPolicy(policy)

    def _has_image(self):
        item = getattr(self, "image", None)
        return item is not None and not item.pixmap().isNull()

    def fit_image(self):
        if not self._has_image() or self._fitting:
            return
        self._fit = True
        self._fitting = True
        try:
            self._fit_scrollbars(True)
            self.resetTransform()
            self.fitInView(self.image, Qt.KeepAspectRatio)
        finally:
            self._fitting = False
        self.view_changed.emit()

    def zoom(self, factor):
        if not self._has_image() or not isfinite(factor) or factor <= 0:
            return
        target = self.transform().m11()*factor
        # A tiny fitted 4K video can start below the manual zoom minimum;
        # allow movement back toward the valid range.
        if (target < .01 and factor < 1) or (target > 32 and factor > 1):
            return
        self._fit = False
        self._fit_scrollbars(False)
        self.scale(factor, factor)
        self.view_changed.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fitting:
            return
        if self._fit and self._has_image():
            self.fit_image()
        else:
            # AnchorViewCenter preserves manual zoom/scene center where
            # scrollbar extents allow it. Never reset or rewrite geometry.
            self.view_changed.emit()

    def reset_view(self):
        self._fit = True
        self._fitting = True
        try:
            self.resetTransform()
            self._fit_scrollbars(True)
        finally:
            self._fitting = False
        self.view_changed.emit()
