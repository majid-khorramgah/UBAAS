"""User-editable command bindings. Profiles store display preferences only."""
import json
from pathlib import Path
from PySide6.QtGui import QKeySequence
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QTableWidget,QTableWidgetItem,
    QDialogButtonBox,QPushButton,QFileDialog,QLabel,QHBoxLayout,QMessageBox)

from src.annotation.shortcut_conflicts import conflicts,check_bindings

def sequence_parts(sequence):
    key=QKeySequence.fromString(sequence.strip(),QKeySequence.PortableText)
    if not 1<=key.count()<=4 or any(key[i].key()==Qt.Key_unknown or key[i].key().value==0 for i in range(key.count())):
        raise ValueError(f"Invalid keyboard sequence: {sequence}")
    return tuple(key[i].toCombined() for i in range(key.count()))

def canonical(sequence):
    sequence_parts(sequence)
    key=QKeySequence.fromString(sequence.strip(),QKeySequence.PortableText)
    value=key.toString(QKeySequence.PortableText)
    if not value:raise ValueError(f"Invalid keyboard sequence: {sequence}")
    return value

def command_conflicts(key,commands):
    return any(conflicts(sequence_parts(key),sequence_parts(other)) for other in commands)

def validated(profile,ids):
    if not isinstance(profile,dict) or set(profile)-set(ids):raise ValueError("Unknown command in profile")
    used=[];out={}
    for command,bindings in profile.items():
        if not isinstance(bindings,list) or len(bindings)>4 or not all(isinstance(x,str) for x in bindings):
            raise ValueError("Use up to four alternate sequences per command")
        keys=[]
        for binding in bindings:
            key=canonical(binding)
            used.append((command,sequence_parts(key)));keys.append(key)
        out[command]=keys
    check_bindings(used)
    return out

class Shortcuts:
    def __init__(self,window):
        self.window=window;self.actions={a.objectName():a for a in window.command_actions}
        self.default={k:[x.toString(QKeySequence.PortableText) for x in a.shortcuts()] for k,a in self.actions.items()}
        self.current=self.default.copy()
        try:
            stored=json.loads(str(window.settings.value("command_shortcuts","{}")))
            self.apply(self.default|validated(stored,self.actions),persist=False)
        except (ValueError,TypeError):
            window.statusBar().showMessage("Invalid shortcut profile; defaults retained")
            self.current=self.default.copy()
    def apply(self,profile,persist=True):
        if set(profile)!=set(self.actions):raise ValueError("Incomplete shortcut profile")
        result=validated(profile,self.actions)
        if persist and hasattr(self.window,"annotations"):
            behaviour_keys={k for r in self.window.annotations.palette_rows for k in (r.shortcut,*r.alternate_shortcuts) if k}
            if any(command_conflicts(k,[x for values in result.values() for x in values]) for k in behaviour_keys):
                raise ValueError("A command conflicts with an active Ethogram shortcut")
        for key,bindings in result.items():
            self.actions[key].setShortcuts([QKeySequence.fromString(x,QKeySequence.PortableText) for x in bindings])
        self.current=result
        if persist:
            self.window.settings.setValue("command_shortcuts",json.dumps(result));self.window.settings.sync()
            if hasattr(self.window,"annotations"):self.window.annotations.load_palette()
    def edit(self):
        d=QDialog(self.window);d.setWindowTitle("Keyboard shortcuts");d.resize(750,570)
        layout=QVBoxLayout(d);layout.addWidget(QLabel("Enter up to 4 alternate sequences separated by semicolons. Chords: Ctrl+K, Ctrl+R. Blank removes the binding."))
        table=QTableWidget(len(self.actions),2);table.setHorizontalHeaderLabels(["Command","Keys (portable format)"])
        layout.addWidget(table);keys=list(self.actions)
        def fill(profile):
            for i,k in enumerate(keys):
                name=QTableWidgetItem(self.actions[k].text());name.setFlags(name.flags() & ~Qt.ItemIsEditable)
                table.setItem(i,0,name);table.setItem(i,1,QTableWidgetItem("; ".join(profile[k])))
            table.resizeColumnsToContents()
        def candidate():
            return validated({k:[x.strip() for x in table.item(i,1).text().split(";") if x.strip()] for i,k in enumerate(keys)},keys)
        fill(self.current)
        row=QHBoxLayout();layout.addLayout(row)
        def load():
            path,_=QFileDialog.getOpenFileName(d,"Load shortcut profile","","JSON (*.json)")
            if path:
                try:fill(validated(self.default|validated(json.loads(Path(path).read_text(encoding="utf-8")),keys),keys))
                except (ValueError,OSError) as exc:QMessageBox.warning(d,"Invalid profile",str(exc))
        def save():
            path,_=QFileDialog.getSaveFileName(d,"Export shortcuts","shortcuts.json","JSON (*.json)")
            if path:
                try:Path(path).write_text(json.dumps(candidate(),indent=2),encoding="utf-8")
                except (ValueError,OSError) as exc:QMessageBox.warning(d,"Invalid profile",str(exc))
        def reset_selected():
            i=table.currentRow()
            if i>=0:table.item(i,1).setText("; ".join(self.default[keys[i]]))
        for title,fn in (("Reset selected",reset_selected),("Defaults",lambda:fill(self.default)),("Import",load),("Export",save)):
            b=QPushButton(title);row.addWidget(b);b.clicked.connect(fn)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons)
        def submit():
            try:self.apply(candidate())
            except ValueError as exc:QMessageBox.warning(d,"Shortcut conflict",str(exc));return
            d.accept()
        buttons.accepted.connect(submit);buttons.rejected.connect(d.reject);d.exec()

def install(window):
    # Register the settings action too, before freezing the catalogue.
    window.add_action(window.edit_menu,"Keyboard shortcuts…",lambda:window.shortcuts.edit())
    window.shortcuts=Shortcuts(window)
