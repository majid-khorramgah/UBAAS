"""Common resizable dock host; a content widget never fixes the main-window size.

Qt owns native dock splitters, tabification, floating geometry and state.
When a dock is smaller than its contents, its viewport provides scrolling.
No layout operation reloads research data or recreates feature widgets.
"""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QAbstractScrollArea, QScrollArea, QSizePolicy,
                               QFrame, QFormLayout, QLabel, QComboBox)

# Logical pixels: independent of the content's potentially huge size hint.
DOCK_MIN_WIDTH = 126
DOCK_MIN_HEIGHT = 74

SEPARATOR_STYLE = """
QMainWindow::separator {
    width: 7px; height: 7px; background: palette(mid);
}
QMainWindow::separator:hover {
    background: palette(highlight);
}
"""


class DockViewport(QScrollArea):
    """Bound its preferred size without constraining the actual dock."""
    def __init__(self, content, area):
        super().__init__()
        self._preferred = QSize(820, 300) if area in (
            Qt.BottomDockWidgetArea, Qt.TopDockWidgetArea) else QSize(310, 340)
        self.setWidget(content)

    def sizeHint(self):
        return QSize(self._preferred)

    def minimumSizeHint(self):
        return QSize(DOCK_MIN_WIDTH, DOCK_MIN_HEIGHT)


def _responsive_form_controls(content):
    """Apply non-destructive presentation rules to existing form widgets."""
    forms = content.findChildren(QFormLayout)
    if isinstance(content.layout(), QFormLayout) and content.layout() not in forms:
        forms.append(content.layout())
    for form in forms:
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    # Large imported labels or codes must not set the dock's width. The
    # combo popup still exposes full entries (current text is available as
    # a tooltip when a selection changes).
    for combo in content.findChildren(QComboBox):
        if combo.sizeAdjustPolicy() != QComboBox.AdjustToMinimumContentsLengthWithIcon:
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(max(8, combo.minimumContentsLength()))
        if not combo.toolTip():
            combo.setToolTip(combo.currentText())
            combo.currentTextChanged.connect(combo.setToolTip)
    for label in content.findChildren(QLabel):
        # Don't alter pixmap layout in the crop inspector or reference views.
        if label.pixmap() is None or label.pixmap().isNull():
            label.setWordWrap(True)


def dock_host(widget, area):
    # Some earlier features already supplied a scroll area. Reuse it rather
    # than stacking an unnecessary second viewport or reparenting content.
    if isinstance(widget, QScrollArea):
        host = widget
        content = widget.widget()
    else:
        content = widget
        host = DockViewport(widget, area)
    if content is not None:
        _responsive_form_controls(content)
    host.setWidgetResizable(True)
    host.setFrameShape(QFrame.NoFrame)
    host.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    host.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    host.setSizeAdjustPolicy(QAbstractScrollArea.AdjustIgnored)
    host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    host.setMinimumSize(DOCK_MIN_WIDTH, DOCK_MIN_HEIGHT)
    return host
