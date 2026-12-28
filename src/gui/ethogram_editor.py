"""Project ethogram management — create/edit/archive/reactivate and shortcut assignment."""
import json
from src.gui.compact_controls import CompactControls
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QComboBox,QLineEdit,
    QPlainTextEdit,QLabel,QPushButton,QCheckBox)
from src.annotation import EthogramDefinition,EthogramChange,OperationalProfile


class EthogramEditorPanel(QWidget):
    save_requested=Signal(object)
    reload_requested=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.project_id=None;self.rows=();self.busy=False
        layout=QVBoxLayout(self);row=CompactControls();layout.addLayout(row)
        self.picker=QComboBox();row.add_control(self.picker,1)
        self.reload=QPushButton("Reload");row.addWidget(self.reload)
        form=QFormLayout();layout.addLayout(form)
        self.code=QLineEdit();self.name=QLineEdit();self.definition=QPlainTextEdit()
        self.dimension=QLineEdit();self.group=QLineEdit();self.color=QLineEdit();self.shortcut=QLineEdit()
        self.profile=QComboBox();self.profile.addItem("None",None)
        for p in OperationalProfile:self.profile.addItem(p.value,p.value)
        self.parent_code=QLineEdit();self.kind=QComboBox()
        for label,value in (("Either","any"),("Point Event","point"),("State Event","state")):self.kind.addItem(label,value)
        self.alternates=QLineEdit();self.custom_fields=QPlainTextEdit();self.custom_fields.setMaximumHeight(100)
        self.custom_fields.setPlaceholderText('{"example": {"type": "text", "value": "definition metadata"}}')
        for label,w in (("Parent behaviour code",self.parent_code),("Allowed event kind",self.kind),("Alternate keys (semicolon)",self.alternates),("Typed definition fields (JSON)",self.custom_fields)):form.addRow(label,w)
        self.active=QCheckBox("Active (uncheck to archive; check to reactivate)")
        for label,w in (("Code (stable identifier)",self.code),("Name",self.name),("Definition",self.definition),
                        ("Dimension",self.dimension),("Exclusive group",self.group),("Colour #RRGGBB",self.color),
                        ("Shortcut (A–Z / 0–9 or blank)",self.shortcut),("Operational profile",self.profile)):
            form.addRow(label,w)
        form.addRow(self.active)
        self.save_button=QPushButton("Save definition");layout.addWidget(self.save_button)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status);layout.addStretch(1)
        self.picker.currentIndexChanged.connect(self._load)
        self.save_button.clicked.connect(self._save)
        self.reload.clicked.connect(self.reload_requested)
        self.set_rows(None,())

    def set_rows(self,project_id,rows):
        self.project_id=project_id;self.rows=tuple(rows)
        self.picker.blockSignals(True);self.picker.clear();self.picker.addItem("New behaviour",None)
        for r in rows:
            self.picker.addItem(f"{r.category.code} — {r.category.name} ({'active' if r.is_active else 'archived'})",r)
        self.picker.blockSignals(False);self._load();self.status.clear();self._busy(False)

    def _load(self,*_):
        r=self.picker.currentData();c=r.category if r else None
        self.code.setText(c.code if c else "");self.code.setReadOnly(bool(r))
        self.name.setText(c.name if c else "");self.definition.setPlainText(c.definition or "" if c else "")
        self.dimension.setText(r.dimension if r else "ACTIVITY")
        self.group.setText(r.exclusive_group or "" if r else "")
        self.color.setText(r.color if r else "#3498DB");self.shortcut.setText(r.shortcut or "" if r else "")
        self.profile.setCurrentIndex(max(0,self.profile.findData(c.operational_profile if c else None)))
        self.profile.setEnabled(not (c and c.operational_profile))
        self.active.setChecked(r.is_active if r else True)
        self.parent_code.setText((r.parent_code or "") if r else "")
        self.kind.setCurrentIndex(self.kind.findData(r.event_kind if r else "any"))
        self.alternates.setText("; ".join(r.alternate_shortcuts) if r else "")
        self.custom_fields.setPlainText(json.dumps(r.custom_fields or {},ensure_ascii=False,indent=2) if r else "{}")

    def request(self):
        if self.project_id is None:raise ValueError("Load a project")
        r=self.picker.currentData()
        spec=EthogramDefinition(self.code.text().strip().upper(),self.name.text(),self.definition.toPlainText(),
            self.dimension.text().strip().upper(),self.group.text().strip().upper() or None,self.color.text().strip(),
            self.shortcut.text().strip() or None,self.active.isChecked(),self.profile.currentData(),
            self.parent_code.text().strip().upper() or None,self.kind.currentData(),
            [x.strip() for x in self.alternates.text().split(";") if x.strip()],
            json.loads(self.custom_fields.toPlainText() or "{}"))
        return EthogramChange(self.project_id,spec,r.category.category_id if r else None,
                              r.category.definition_version if r else None)

    def _busy(self,value):
        self.busy=value
        for w in (self.picker,self.reload,self.code,self.name,self.definition,self.dimension,self.group,self.color,self.shortcut,self.active,self.parent_code,self.kind,self.alternates,self.custom_fields):
            w.setEnabled(not value)
        r=self.picker.currentData();self.profile.setEnabled(not value and not (r and r.category.operational_profile))
        self.save_button.setEnabled(not value and self.project_id is not None)

    def _save(self):
        if self.busy:return
        try:change=self.request()
        except ValueError as exc:self.status.setText(str(exc));return
        self._busy(True);self.save_requested.emit(change)

    def save_failed(self,message):
        self._busy(False);self.status.setText(message)

    def saved(self,project_id,rows):
        self.set_rows(project_id,rows);self.status.setText("Definition saved; archived items remain in history")
