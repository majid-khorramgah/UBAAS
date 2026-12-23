"""Reusable batch draft editor; keyboard capture never writes to the database."""
from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QListWidget,
    QSplitter,QScrollArea)
from src.annotation import BatchDraft,ShortcutMap,SelectionContext,MAX_BATCH_SIZE
from src.gui.event_editor import EventEditorPanel


class ShortcutPad(QLabel):
    category_key=Signal(str)
    queue_key=Signal()

    def __init__(self,parent=None):
        super().__init__("Click here for shortcut mode · letters/digits select behaviour · Enter queues draft",parent)
        self.setWordWrap(True);self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFrameStyle(self.Shape.StyledPanel|self.Shadow.Sunken)
        self.setMinimumHeight(44)

    def mousePressEvent(self,event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def keyPressEvent(self,event):
        if event.isAutoRepeat():
            event.accept();return
        if event.modifiers() not in (Qt.KeyboardModifier.NoModifier,Qt.KeyboardModifier.ShiftModifier):
            super().keyPressEvent(event);return
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
            self.queue_key.emit();event.accept();return
        key=event.text()
        if len(key)==1 and key.isascii() and key.isalnum():
            self.category_key.emit(key.upper());event.accept();return
        super().keyPressEvent(event)

    def focusInEvent(self,event):
        self.setStyleSheet("QLabel { border: 2px solid palette(highlight); padding: 5px; }")
        super().focusInEvent(event)

    def focusOutEvent(self,event):
        self.setStyleSheet("")
        super().focusOutEvent(event)


class BatchEditorPanel(QWidget):
    save_requested=Signal(object)
    identity_reset_requested=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.batch=None;self.context=None;self.shortcuts=None;self.edit_index=None;self.busy=False
        self.categories=();self.segments=()
        layout=QVBoxLayout(self)
        self.pad=ShortcutPad();layout.addWidget(self.pad)
        self.binding_label=QLabel("No shortcuts loaded");self.binding_label.setWordWrap(True);layout.addWidget(self.binding_label)
        splitter=QSplitter(Qt.Orientation.Horizontal);layout.addWidget(splitter,1)
        self.editor=EventEditorPanel();self.editor.save_button.setText("Add draft to batch")
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(self.editor);splitter.addWidget(scroll)
        right=QWidget();column=QVBoxLayout(right);splitter.addWidget(right);splitter.setSizes([520,330])
        self.count=QLabel("0 drafts");column.addWidget(self.count)
        self.queue=QListWidget();column.addWidget(self.queue,1)
        row=QHBoxLayout();column.addLayout(row)
        self.edit_button=QPushButton("Edit selected");self.remove_button=QPushButton("Remove selected")
        row.addWidget(self.edit_button);row.addWidget(self.remove_button)
        self.clear_button=QPushButton("Clear unsaved batch");column.addWidget(self.clear_button)
        self.save_button=QPushButton("Save all as pending");column.addWidget(self.save_button)
        self.status=QLabel();self.status.setWordWrap(True);column.addWidget(self.status)
        self.editor.save_requested.connect(self._queue_request)
        self.editor.new_requested.connect(self.new_draft)
        self.pad.category_key.connect(self._shortcut)
        self.pad.queue_key.connect(self._keyboard_queue)
        self.edit_button.clicked.connect(self.edit_selected);self.remove_button.clicked.connect(self.remove_selected)
        self.clear_button.clicked.connect(self.clear);self.save_button.clicked.connect(self._save)
        self.queue.currentRowChanged.connect(self._buttons)
        self._buttons()

    def set_context(self,context,categories=(),segments=(),shortcuts=None):
        if self.busy:raise ValueError("Batch write in progress")
        if context is not None and not isinstance(context,SelectionContext):raise ValueError("Invalid context")
        if shortcuts is not None and (not isinstance(shortcuts,ShortcutMap) or context is None or shortcuts.project_id!=context.project_id):
            raise ValueError("Shortcut map outside current project")
        if context is not None and self.batch is not None and self.batch.items and (context.project_id,context.video_id)!=(self.batch.project_id,self.batch.video_id):
            raise ValueError("Save or clear unsaved batch before changing project/video")
        if context is not None and (self.batch is None or (context.project_id,context.video_id)!=(self.batch.project_id,self.batch.video_id)):
            self.batch=BatchDraft(context.project_id,context.video_id)
        self.context=context;self.categories=tuple(categories);self.segments=tuple(segments);self.shortcuts=shortcuts
        self.edit_index=None;self.editor.set_context(context,self.categories,self.segments)
        self.editor.save_button.setText("Add draft to batch")
        self.identity_reset_requested.emit()
        self.binding_label.setText("   ·   ".join(f"{b.key}: {b.category.code}" for b in shortcuts.bindings) if shortcuts and shortcuts.bindings else "No shortcuts assigned")
        self._refresh()

    def set_selection(self,token):
        if not self.busy:self.editor.set_selection(token)

    def _shortcut(self,key):
        if self.busy or self.shortcuts is None:return
        category=self.shortcuts.lookup(key)
        if category is None:
            self.status.setText(f"No behaviour assigned to {key}");return
        i=next((i for i in range(self.editor.category.count()) if self.editor.category.itemData(i)==category),-1)
        if i<0:
            self.status.setText("Shortcut definition is stale; reload catalogue");return
        self.editor.category.setCurrentIndex(i)
        self.status.setText(f"{key}: {category.code} selected; enter observation details before queuing")

    def _keyboard_queue(self):
        if not self.busy and self.editor.save_button.isEnabled():self.editor.save_button.click()

    def _refresh(self):
        self.queue.clear()
        if self.batch:
            for i,r in enumerate(self.batch.items,1):
                s=r.selection;identity=f"subjects {s.participant_ids}" if s.participant_ids else f"track {s.track_id}" if s.track_id else f"subject {s.subject_id}"
                self.queue.addItem(f"{i}. {r.category.code} · {r.start_time:g}–{r.end_time:g}s · {identity}")
        self.count.setText(f"{len(self.batch.items) if self.batch else 0} / {MAX_BATCH_SIZE} drafts")
        self._buttons()

    def _buttons(self,*_):
        valid=not self.busy and self.batch is not None
        has=valid and bool(self.batch.items)
        selected=has and self.queue.currentRow()>=0 and self.context is not None
        self.edit_button.setEnabled(bool(selected));self.remove_button.setEnabled(bool(selected))
        self.clear_button.setEnabled(bool(has))
        self.save_button.setEnabled(bool(has and self.context is not None and self.edit_index is None))
        self.pad.setEnabled(not self.busy and self.context is not None)

    def new_draft(self):
        if self.busy:return
        self.edit_index=None
        self.editor.set_context(self.context,self.categories,self.segments)
        self.editor.save_button.setText("Add draft to batch")
        self.identity_reset_requested.emit();self._buttons()

    def _queue_request(self,request):
        if self.busy or self.context is None or self.batch is None:
            self.editor.save_failed("Load a catalogue first");return
        try:
            self.batch=self.batch.add(request) if self.edit_index is None else self.batch.change(self.edit_index,request)
        except ValueError as exc:
            self.editor.save_failed(str(exc));return
        self.edit_index=None;self.editor.save_failed("Draft queued; no database write")
        self.editor.save_button.setText("Add draft to batch")
        self.identity_reset_requested.emit();self.editor.set_selection(None)
        # Never silently carry researcher-specific evidence/notes to a different identity.
        self.editor.cues.clearSelection();self.editor.observation.clear()
        self.editor.notes.clear();self.editor.confidence.clear();self.editor.reason.clear()
        self._refresh();self.status.setText("Draft added to unsaved batch")

    def edit_selected(self):
        i=self.queue.currentRow()
        if self.busy or self.batch is None or i<0 or self.context is None:return
        r=self.batch.items[i]
        self.new_draft();self.edit_index=i
        e=self.editor
        category_index=next((j for j in range(e.category.count()) if e.category.itemData(j)==r.category),-1)
        e.category.setCurrentIndex(max(0,category_index))
        e.kind.setCurrentIndex(int(r.start_time!=r.end_time));e.start.setText(str(r.start_time));e.end.setText(str(r.end_time))
        e.actor.setText(r.actor);e.reason.setText(r.reason)
        e.notes.setPlainText(r.notes or "");e.confidence.setText("" if r.confidence is None else str(r.confidence))
        segment="auto" if r.auto_associate_segment else r.segment_id
        e.segment.setCurrentIndex(next((j for j in range(e.segment.count()) if e.segment.itemData(j)==segment),-1))
        if r.evidence and category_index>0:
            e.observation.setPlainText(r.evidence.observation)
            for j in range(e.cues.count()):
                item=e.cues.item(j);item.setSelected(item.text() in [c.value for c in r.evidence.cues])
        e.save_button.setText("Replace selected draft")
        e.heading.setText(f"Edit draft {i+1} — reselect identity")
        self._buttons();self.status.setText("Re-select identity and current category before replacing; New event cancels editing.")

    def remove_selected(self):
        if self.busy or self.batch is None or self.queue.currentRow()<0:return
        self.batch=self.batch.remove(self.queue.currentRow());self.new_draft();self._refresh()
        self.status.setText("Unsaved draft removed")

    def clear(self):
        if self.busy or self.batch is None:return
        self.batch=self.batch.clear();self.new_draft();self._refresh();self.status.setText("Unsaved batch cleared")

    def _save(self):
        if self.busy or self.batch is None or not self.batch.items or self.context is None or self.edit_index is not None:return
        self.busy=True;self.editor.setEnabled(False);self.queue.setEnabled(False);self._buttons()
        self.save_requested.emit(self.batch)

    def save_failed(self,message):
        self.busy=False;self.editor.setEnabled(True);self.queue.setEnabled(True);self._buttons();self.status.setText(message)

    def saved(self,entries):
        """Host confirms commit, not only flush. Failed saves retain the entire draft."""
        self.busy=False;self.editor.setEnabled(True);self.queue.setEnabled(True)
        self.clear();self.status.setText(f"{len(entries)} pending events committed")
