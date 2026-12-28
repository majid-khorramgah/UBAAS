"""Small wrapping control rows for docked research tools.

The same widgets and signal connections survive layout changes. Controls fit
in one horizontal row when there is room, wrap on a narrow dock, and never
force the timeline canvas below a stack of full-width form fields.
"""
from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtWidgets import QLayout, QWidget, QHBoxLayout, QLabel, QSizePolicy

class CompactControls(QLayout):
    def __init__(self, parent=None, *, spacing=6):
        super().__init__(parent)
        self._items = []
        self._stretch = {}
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)
        self.invalidate()

    def add_control(self, widget, stretch=0):
        self.addWidget(widget)
        if stretch:
            self._stretch[widget] = stretch

    def add_field(self, label, widget, stretch=0):
        group = QWidget()
        row = QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        caption = QLabel(label)
        caption.setBuddy(widget)
        row.addWidget(caption)
        row.addWidget(widget, 1)
        group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.add_control(group, stretch)
        return group

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        if not 0 <= index < len(self._items):
            return None
        item = self._items.pop(index)
        self._stretch.pop(item.widget(), None)
        return item

    def expandingDirections(self):
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, max(1, width), 0), False)

    def minimumHeightForWidth(self, width):
        return self.heightForWidth(width)

    def minimumSize(self):
        sizes = [item.minimumSize() for item in self._items if not item.isEmpty()]
        m = self.contentsMargins()
        return QSize(max((s.width() for s in sizes), default=0) + m.left() + m.right(),
                     max((s.height() for s in sizes), default=0) + m.top() + m.bottom())

    def sizeHint(self):
        sizes = [item.sizeHint() for item in self._items if not item.isEmpty()]
        width = min(1200, sum(s.width() for s in sizes) + max(0, len(sizes)-1)*self.spacing())
        width = max(width, self.minimumSize().width())
        return QSize(width, self.heightForWidth(width))

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    def _arrange(self, rect, place):
        m = self.contentsMargins()
        available = max(1, rect.width()-m.left()-m.right())
        gap = self.spacing()
        rows = []
        row = []
        used = 0
        for item in self._items:
            if item.isEmpty():
                continue
            hint = item.sizeHint().expandedTo(item.minimumSize())
            width = min(available, hint.width())
            if row and used + gap + width > available:
                rows.append(row)
                row = []; used = 0
            used += width + (gap if row else 0)
            row.append((item, width, hint.height()))
        if row:
            rows.append(row)
        y = rect.y()+m.top()
        for row in rows:
            height = max(h for _, _, h in row)
            extra = max(0, available-sum(w for _, w, _ in row)-gap*(len(row)-1))
            weight = sum(self._stretch.get(i.widget(), 0) for i, _, _ in row)
            x = rect.x()+m.left()
            for item, width, h in row:
                if weight:
                    width += extra*self._stretch.get(item.widget(), 0)//weight
                if place:
                    item.setGeometry(QRect(x, y+(height-h)//2, width, h))
                x += width+gap
            y += height+gap
        return y-rect.y()-(gap if rows else 0)+m.bottom()
