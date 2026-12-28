"""Embeddable PySide6 identity-selection panel; no database writes or assignment."""
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,
                               QListWidget,QListWidgetItem,QAbstractItemView,
                               QPushButton,QStackedWidget)
from src.annotation import SelectionCatalog, SelectionMode, BehaviourDomainError


class AnnotationSelectionPanel(QWidget):
    """Host supplies refreshed catalogues and revalidates emitted tokens before writing."""
    selection_changed = Signal(object)
    refresh_requested = Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.catalog=None
        self.selection=None
        layout=QVBoxLayout(self)
        self.context_label=QLabel("No video selected")
        layout.addWidget(self.context_label)
        row=QHBoxLayout()
        row.addWidget(QLabel("Selection mode"))
        self.mode_combo=QComboBox()
        for label,mode in (("Subject",SelectionMode.SUBJECT),("Track",SelectionMode.TRACK),
                           ("Multiple subjects",SelectionMode.PARTICIPANTS)):
            self.mode_combo.addItem(label,mode.value)
        row.addWidget(self.mode_combo,1)
        self.refresh_button=QPushButton("Reload")
        row.addWidget(self.refresh_button)
        layout.addLayout(row)
        self.stack=QStackedWidget()
        self.subject_combo=QComboBox()
        self.track_combo=QComboBox()
        self.participant_list=QListWidget()
        self.participant_list.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self.stack.addWidget(self.subject_combo)
        self.stack.addWidget(self.track_combo)
        self.stack.addWidget(self.participant_list)
        layout.addWidget(self.stack,1)
        self.detail_label=QLabel("")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)
        layout.addStretch(1)
        actions=QHBoxLayout()
        self.clear_button=QPushButton("Clear")
        self.apply_button=QPushButton("Use selection")
        actions.addStretch(1);actions.addWidget(self.clear_button);actions.addWidget(self.apply_button)
        layout.addLayout(actions)
        self.mode_combo.currentIndexChanged.connect(self._change_mode)
        self.subject_combo.currentIndexChanged.connect(self._candidate_changed)
        self.track_combo.currentIndexChanged.connect(self._candidate_changed)
        self.participant_list.itemSelectionChanged.connect(self._candidate_changed)
        self.clear_button.clicked.connect(self.clear_selection)
        self.apply_button.clicked.connect(self._apply)
        self.refresh_button.clicked.connect(self._request_refresh)
        self._change_mode(0)
        self.set_catalog(None)

    def _invalidate(self):
        if self.selection is not None:
            self.selection=None
            self.selection_changed.emit(None)

    def _request_refresh(self):
        self.set_catalog(None)
        self.refresh_requested.emit()

    def set_catalog(self,catalog):
        """Always clear old selection on reload, seek, or context switch."""
        if catalog is not None and not isinstance(catalog,SelectionCatalog):
            raise TypeError("Expected SelectionCatalog or None")
        self._invalidate()
        self.catalog=catalog
        controls=(self.subject_combo,self.track_combo,self.participant_list)
        for control in controls: control.blockSignals(True)
        try:
            self.subject_combo.clear(); self.track_combo.clear(); self.participant_list.clear()
            self.subject_combo.addItem("Select subject",None)
            self.track_combo.addItem("Select track",None)
            if catalog is not None:
                for s in catalog.subjects:
                    label=f"{s.code}  (ID {s.subject_id})"
                    self.subject_combo.addItem(label,s.subject_id)
                    item=QListWidgetItem(label)
                    item.setData(Qt.ItemDataRole.UserRole,s.subject_id)
                    self.participant_list.addItem(item)
                for t in catalog.tracks:
                    linked=f"Subject {t.subject.code}" if t.subject else "Unassigned"
                    self.track_combo.addItem(f"{t.code}  (ID {t.track_id}) — {linked}",t.track_id)
                c=catalog.context
                self.context_label.setText(f"Project {c.project_id} · Video {c.video_id} · {c.timestamp:.3f} s")
            else:
                self.context_label.setText("No video selected")
        finally:
            for control in controls: control.blockSignals(False)
        self._candidate_changed()

    def restore_explicit(self,token):
        """Restore a previously explicit selection only from this fresh catalogue."""
        if self.catalog is None or token.context!=self.catalog.context:
            raise BehaviourDomainError("Selection belongs to another frame")
        if token.mode is SelectionMode.TRACK:
            expected=self.catalog.select_track(token.track_id)
        elif token.mode is SelectionMode.SUBJECT:
            expected=self.catalog.select_subject(token.subject_id)
        else:
            expected=self.catalog.select_participants(token.participant_ids)
        if expected!=token:raise BehaviourDomainError("Selection changed")
        self.mode_combo.setCurrentIndex(self.mode_combo.findData(token.mode.value))
        if token.mode is SelectionMode.TRACK:self.track_combo.setCurrentIndex(self.track_combo.findData(token.track_id))
        elif token.mode is SelectionMode.SUBJECT:self.subject_combo.setCurrentIndex(self.subject_combo.findData(token.subject_id))
        else:
            for i in range(self.participant_list.count()):
                item=self.participant_list.item(i);item.setSelected(item.data(Qt.ItemDataRole.UserRole) in token.participant_ids)
        self._apply()

    def clear_selection(self):
        self._invalidate()
        self.subject_combo.setCurrentIndex(0)
        self.track_combo.setCurrentIndex(0)
        self.participant_list.clearSelection()
        self._candidate_changed()

    def _change_mode(self,index):
        self.stack.setCurrentIndex(index)
        self.stack.setMaximumHeight(16777215 if index == 2 else max(36, self.subject_combo.sizeHint().height(), self.track_combo.sizeHint().height()))
        self.clear_selection()

    def _candidate(self):
        if self.catalog is None:
            return None
        mode=SelectionMode(self.mode_combo.currentData())
        try:
            if mode is SelectionMode.SUBJECT:
                sid=self.subject_combo.currentData()
                return self.catalog.select_subject(sid) if sid is not None else None
            if mode is SelectionMode.TRACK:
                tid=self.track_combo.currentData()
                return self.catalog.select_track(tid) if tid is not None else None
            ids=[item.data(Qt.ItemDataRole.UserRole) for item in self.participant_list.selectedItems()]
            return self.catalog.select_participants(ids) if len(ids)>=2 else None
        except BehaviourDomainError:
            return None

    def _candidate_changed(self,*_):
        self._invalidate()
        token=self._candidate()
        self.apply_button.setEnabled(token is not None)
        self.clear_button.setEnabled(self.catalog is not None)
        if token is None:
            self.detail_label.setText("Select at least two subjects." if self.catalog is not None and
                                      self.mode_combo.currentData()==SelectionMode.PARTICIPANTS.value else
                                      "Choose an identity or track." if self.catalog is not None else
                                      "Load a project and video to select annotation targets.")
        elif token.track is not None:
            track=token.track
            linked=f"Linked subject: {track.subject.code}" if track.subject else "No subject assignment; track-only selection"
            self.detail_label.setText(f"{linked} · Track interval {track.start_time:g}–{track.end_time:g} s")
        elif token.participant_ids:
            self.detail_label.setText(f"{len(token.participant_ids)} distinct subjects selected. Confirm observed membership.")
        else:
            self.detail_label.setText("Subject selected; presence at this time must be confirmed by researcher.")

    def _apply(self):
        token=self._candidate()
        if token is not None and token!=self.selection:
            self.selection=token
            self.selection_changed.emit(token)
