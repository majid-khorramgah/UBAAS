"""Typed scalar table for subject fields, with explicit removal in bulk mode."""
import json
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,
    QComboBox,QPushButton,QLabel,QLineEdit,QDialogButtonBox,QMessageBox)
from src.annotation.subject_attributes import validate_attributes,patch_attributes

class SubjectAttributeEditor(QDialog):
    def __init__(self,parent,values=None,*,bulk=False):
        super().__init__(parent)
        self.bulk=bulk;self.result_values=None;self.setWindowTitle("Bulk subject attributes" if bulk else "Subject attributes")
        self.resize(690,460);layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Set or explicitly remove fields on every selected subject." if bulk else "Add, edit or remove fields; values are researcher-entered."))
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(["Field","Type / action","Value"]);layout.addWidget(self.table)
        self.table.horizontalHeader().setStretchLastSection(True)
        for k,v in (values or {}).items():
            kind={str:"text",int:"integer",float:"number",bool:"boolean",type(None):"null"}[type(v)]
            self.add(k,kind,v if kind=="text" else json.dumps(v))
        row=QHBoxLayout();layout.addLayout(row)
        add=QPushButton("Add field");remove=QPushButton("Remove row")
        row.addWidget(add);row.addWidget(remove);add.clicked.connect(lambda:self.add());remove.clicked.connect(lambda:self.table.removeRow(self.table.currentRow()) if self.table.currentRow()>=0 else None)
        self.reason=QLineEdit(placeholderText="Research reason (required)");layout.addWidget(self.reason)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(self.confirm);buttons.rejected.connect(self.reject)
    def add(self,key="",kind="text",value=""):
        i=self.table.rowCount();self.table.insertRow(i);self.table.setItem(i,0,QTableWidgetItem(key))
        box=QComboBox();box.addItems(["text","integer","number","boolean","null"]+(["remove"] if self.bulk else []));box.setCurrentText(kind)
        self.table.setCellWidget(i,1,box);self.table.setItem(i,2,QTableWidgetItem(str(value)))
    def confirm(self):
        try:
            values={};remove=[];seen=set()
            for i in range(self.table.rowCount()):
                key=self.table.item(i,0).text().strip();kind=self.table.cellWidget(i,1).currentText();raw=self.table.item(i,2).text()
                if key in seen:raise ValueError("Duplicate field name")
                seen.add(key)
                if kind=="remove":remove.append(key);continue
                if kind=="text":value=raw
                elif kind=="null":value=None
                elif kind=="integer":value=int(raw)
                elif kind=="number":value=float(raw)
                elif kind=="boolean":
                    if raw.strip().lower() not in ("true","false"):raise ValueError("Boolean must be true or false")
                    value=raw.strip().lower()=="true"
                values[key]=value
            validate_attributes(values);patch_attributes({},values,remove)
            if not self.reason.text().strip():raise ValueError("Research reason required")
        except ValueError as exc:QMessageBox.warning(self,"Invalid fields",str(exc));return
        self.result_values=(values,remove,self.reason.text());self.accept()
