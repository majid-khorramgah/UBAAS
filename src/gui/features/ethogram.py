"""Connect the existing versioned ethogram editor to the desktop project."""
from src.gui.ethogram_editor import EthogramEditorPanel
from src.services.batch_annotation_service import EditableEthogramService
from src.services.ethogram_service import EthogramService
from src.services.ethogram_exchange_service import EthogramExchangeService
from src.annotation.ethogram_exchange import read_file,write_file,file_headers,validate_mapping,COLUMNS
from src.annotation import EthogramDefinition
from PySide6.QtWidgets import (QPushButton,QColorDialog,QFileDialog,QInputDialog,QMessageBox,
    QScrollArea,QDialog,QVBoxLayout,QTableWidget,QTableWidgetItem,QDialogButtonBox,QComboBox,QLabel,QLineEdit)
from PySide6.QtGui import QColor,QKeySequence
from PySide6.QtCore import Qt
import json

class EthogramBinding:
    def __init__(self,window):
        self.window=window;self.panel=EthogramEditorPanel()
        self.panel.reload_requested.connect(lambda:window.guarded(self.reload))
        self.panel.save_requested.connect(self.save)
        layout=self.panel.layout()
        self.search=QLineEdit(placeholderText="Find behaviour code / name / definition")
        layout.insertWidget(1,self.search);self.search.textChanged.connect(self.filter)
        for title,fn in (("Choose colour",self.color),("Reset behaviour shortcuts",self.reset_shortcuts),("Import definitions (CSV / Excel / JSON)",self.load_file),
                         ("Export all definitions",self.export),("Export selected definition",lambda:self.export(True)),("Browse / export checked definitions",self.browse),
                         ("Blank import template",lambda:self.template(False)),("Example import template",lambda:self.template(True)),
                         ("Save versioned Ethogram template",self.versioned_template),("Definition history",self.history),("Bulk archive/reactivate",self.bulk_active),("Bulk edit definition metadata",self.bulk_metadata),("Delete archived unreferenced definition",self.delete_definition),("Bulk delete unused archived definitions",self.bulk_delete)):
            b=QPushButton(title);layout.addWidget(b);b.clicked.connect(lambda _,f=fn:window.guarded(f))
        window.scope_changed.connect(self.clear)
        window.projects.project_selected.connect(lambda _:window.guarded(self.reload))
    def clear(self):
        if self.panel.project_id!=self.window.workspace.state.project_id:self.panel.set_rows(None,())
    def reload(self):
        p=self.window.workspace.state.project_id
        if p is None:self.panel.set_rows(None,());return
        with self.window.db()() as s:rows=EditableEthogramService(s).rows(p)
        self.panel.set_rows(p,rows);self.filter(self.search.text())
    def save(self,change):
        try:
            if change.project_id!=self.window.workspace.state.project_id:raise ValueError("Project changed")
            actor=self.window.scope_panel.actor()
            self.check_shortcuts((change.spec,))
            reason,ok=QInputDialog.getText(self.panel,"Definition revision","Scientific reason for change")
            if not ok:self.panel.save_failed("Cancelled");return
            with self.window.db().begin() as s:
                EthogramExchangeService(s).save(change.project_id,change.spec,change.category_id,change.expected_version,actor,reason)
                rows=EditableEthogramService(s).rows(change.project_id)
            self.panel.saved(change.project_id,rows)
            self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
            if hasattr(self.window,"annotations"):self.window.annotations.load_palette()
        except Exception as exc:self.panel.save_failed(f"Not saved: {str(exc) if isinstance(exc,ValueError) else type(exc).__name__}")
    def check_shortcuts(self,specs):
        from src.gui.features.shortcuts import command_conflicts
        commands={k.toString(QKeySequence.PortableText) for a in self.window.command_actions for k in a.shortcuts()}
        for spec in specs:
            if spec.is_active and any(command_conflicts(k,commands) for k in (spec.shortcut,*spec.alternate_shortcuts) if k):raise ValueError(f"{spec.code}: shortcut conflicts with a global command")
    def project(self):
        p=self.window.workspace.state.project_id
        if p is None:raise ValueError("Open project")
        return p
    def filter(self,text):
        needle=text.casefold()
        for i in range(1,self.panel.picker.count()):
            row=self.panel.picker.itemData(i)
            value=" ".join(str(x or "") for x in (row.category.code,row.category.name,row.category.definition,row.dimension,row.exclusive_group,row.shortcut,row.event_kind,row.parent_code,*row.alternate_shortcuts,"active" if row.is_active else "archived"))
            self.panel.picker.view().setRowHidden(i,needle not in value.casefold()) if hasattr(self.panel.picker.view(),"setRowHidden") else None
    def color(self):
        c=QColorDialog.getColor(QColor(self.panel.color.text()),self.panel,"Behaviour colour")
        if c.isValid():self.panel.color.setText(c.name().upper())
    def reset_shortcuts(self):
        row=self.panel.picker.currentData()
        if row is None:raise ValueError("Choose definition")
        with self.window.db()() as s:
            history=EthogramExchangeService(s).history(self.project(),row.category.category_id)
            records=[(r.definition_version,r.after) for r in history if r.after]
        choices=["Remove all shortcuts"]+[f"Restore keys from definition version {v}" for v,_ in records]
        label,ok=QInputDialog.getItem(self.panel,"Reset behaviour shortcuts","Prepare change (Save and provide reason to commit)",choices,editable=False)
        if not ok:return
        data={} if label==choices[0] else records[choices.index(label)-1][1]
        self.panel.shortcut.setText(data.get("shortcut") or "")
        self.panel.alternates.setText("; ".join(data.get("alternate_shortcuts") or []))
        self.panel.status.setText("Shortcut reset prepared. Save definition to validate conflicts and commit an audited revision.")

    def file_path(self,title):
        path,_=QFileDialog.getSaveFileName(self.panel,title,"ethogram.xlsx","Excel (*.xlsx);;CSV (*.csv);;JSON (*.json)")
        return path
    def specs(self,selected=False):
        with self.window.db()() as s:
            rows=EthogramService(s).list(self.project())
            if selected:
                row=self.panel.picker.currentData()
                if row is None:raise ValueError("Choose definition")
                rows=[r for r in rows if r.id==row.category.category_id]
            return tuple(EthogramDefinition(r.code,r.name,r.definition,r.dimension,r.exclusive_group,r.color,r.shortcut,r.is_active,r.operational_profile,r.parent_code,r.event_kind,r.alternate_shortcuts,r.custom_fields) for r in rows)
    def export(self,selected=False):
        specs=self.specs(selected);path=self.file_path("Export definitions only")
        if path:write_file(path,specs);self.panel.status.setText(f"Exported {len(specs)} definitions.")
    def template(self,example):
        path=self.file_path("Save template")
        if path:
            samples=tuple(EthogramDefinition(f"EXAMPLE_{i+1}",f"Example {i+1}","Replace with operational definition","ACTIVITY") for i in range(10)) if example else ()
            write_file(path,samples)
    def versioned_template(self):
        from pathlib import Path
        from src.annotation.ethogram_templates import make_template,verify_template
        from src.annotation.ethogram_exchange import _size
        pid=self.project()
        prior=QMessageBox.question(self.panel,"Versioned template","Create a new revision of a previously exported template?",QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel)
        if prior==QMessageBox.Cancel:return
        if prior==QMessageBox.Yes:
            path,_=QFileDialog.getOpenFileName(self.panel,"Previous version","","JSON (*.json)")
            if not path:return
            old=json.loads(_size(path).read_text(encoding="utf-8-sig"));verify_template(old)
            name,version,parent=old["name"],old["version"]+1,old["sha256"]
        else:
            name,ok=QInputDialog.getText(self.panel,"Template name","Name")
            if not ok:return
            version,parent=1,None
        if pid!=self.project():raise ValueError("Project changed")
        obj=make_template(name,version,self.specs(),previous_sha256=parent)
        path,_=QFileDialog.getSaveFileName(self.panel,"Save template version",f"ethogram-v{version}.json","JSON (*.json)")
        if path:
            # Distinct output versions; never overwrite a previous template.
            with Path(path).open("x",encoding="utf-8") as file:json.dump(obj,file,ensure_ascii=False,indent=2)
            self.panel.status.setText(f"Saved template version {version}; {len(obj['definitions'])} definitions; checksum {obj['sha256'][:12]}.")

    def bulk_metadata(self):
        from src.annotation.ethogram_templates import bulk_patch,preview_import
        from PySide6.QtWidgets import QListWidget,QListWidgetItem
        pid=self.project()
        with self.window.db()() as s:versions=EthogramExchangeService(s).versions(pid)
        specs=self.specs();d=QDialog(self.panel);d.setWindowTitle("Bulk metadata correction");layout=QVBoxLayout(d)
        layout.addWidget(QLabel("Only checked definitions change. Existing event snapshots remain unchanged."))
        items=QListWidget();layout.addWidget(items)
        for spec in specs:
            item=QListWidgetItem(f"{spec.code} · {spec.name}");item.setCheckState(Qt.Unchecked);items.addItem(item)
        field=QComboBox()
        for key in ("color","dimension","exclusive_group","event_kind"):field.addItem(key,key)
        layout.addWidget(field)
        value=QLineEdit(placeholderText="New value (#RRGGBB, uppercase code, or any/point/state)");layout.addWidget(value)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons)
        buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        selected=[spec for i,spec in enumerate(specs) if items.item(i).checkState()==Qt.Checked]
        if not selected:return
        key=field.currentData();val=value.text().strip()
        changed=bulk_patch(selected,{key:None if key=="exclusive_group" and not val else val})
        preview_import(specs,changed,"update")
        reason,ok=QInputDialog.getText(self.panel,"Confirm bulk revision",f"{len(changed)} definitions: {key} → {val or '(none)'}. Scientific reason")
        if not ok:return
        if pid!=self.project():raise ValueError("Project changed")
        with self.window.db().begin() as s:EthogramExchangeService(s).import_selected(pid,changed,versions,policy="update",actor=self.window.scope_panel.actor(),reason=reason)
        self.reload();self.window.research_changed.emit();self.window.annotations.load_palette()

    def map_columns(self,headers):
        d=QDialog(self.panel);d.setWindowTitle("Map source columns");d.resize(650,490)
        layout=QVBoxLayout(d);layout.addWidget(QLabel("Map each source column to a definition field, or explicitly ignore it."))
        table=QTableWidget(len(headers),2);table.setHorizontalHeaderLabels(["Source","Destination"]);layout.addWidget(table)
        combos=[]
        for i,h in enumerate(headers):
            cell=QTableWidgetItem(h);cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable);table.setItem(i,0,cell)
            combo=QComboBox();combo.addItem("Ignore",None)
            for column in COLUMNS:combo.addItem(column,column)
            combo.setCurrentIndex(max(0,combo.findData(h)));table.setCellWidget(i,1,combo);combos.append(combo)
        table.resizeColumnsToContents()
        result={}
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.rejected.connect(d.reject)
        def confirm():
            try:result.update(validate_mapping(headers,{h:c.currentData() for h,c in zip(headers,combos)}))
            except ValueError as exc:QMessageBox.warning(d,"Invalid mapping",str(exc));return
            d.accept()
        buttons.accepted.connect(confirm)
        return result if d.exec() else None

    def browse(self):
        from src.annotation.ethogram_browse import browse_definitions,SORT_FIELDS
        from PySide6.QtWidgets import QCheckBox,QHBoxLayout
        pid=self.project();specs=self.specs();d=QDialog(self.panel);d.setWindowTitle("Behaviour catalogue");d.resize(1000,620)
        layout=QVBoxLayout(d);search=QLineEdit(placeholderText="Code, name, definition, group, shortcut…");layout.addWidget(search)
        row=QHBoxLayout();layout.addLayout(row)
        status=QComboBox();status.addItem("All statuses",None);status.addItem("Active",True);status.addItem("Archived",False)
        dimension=QComboBox();dimension.addItem("All dimensions",None)
        for dim in sorted({s.dimension for s in specs}):dimension.addItem(dim,dim)
        kind=QComboBox();kind.addItem("All kinds",None)
        for k in ("any","point","state"):kind.addItem(k,k)
        sort=QComboBox();sort.addItems(SORT_FIELDS);descending=QCheckBox("Descending")
        for w in (status,dimension,kind,sort,descending):row.addWidget(w)
        table=QTableWidget(0,8);table.setHorizontalHeaderLabels(["Export","Code","Name","Dimension","Group","Kind","Shortcuts","Status"]);layout.addWidget(table)
        checked=set();visible=[];updating=False
        def mark(item):
            if not updating and item.column()==0:
                code=item.data(Qt.UserRole)
                if item.checkState()==Qt.Checked:checked.add(code)
                else:checked.discard(code)
        table.itemChanged.connect(mark)
        def refresh(*_):
            nonlocal visible,updating
            visible=browse_definitions(specs,query=search.text(),active=status.currentData(),dimension=dimension.currentData(),event_kind=kind.currentData(),sort=sort.currentText(),descending=descending.isChecked())
            updating=True
            try:
                table.setRowCount(len(visible))
                for i,spec in enumerate(visible):
                    c=QTableWidgetItem();c.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable);c.setData(Qt.UserRole,spec.code);c.setCheckState(Qt.Checked if spec.code in checked else Qt.Unchecked);table.setItem(i,0,c)
                    for j,v in enumerate((spec.code,spec.name,spec.dimension,spec.exclusive_group or "",spec.event_kind,", ".join(k for k in (spec.shortcut,*spec.alternate_shortcuts) if k),"active" if spec.is_active else "archived"),1):
                        cell=QTableWidgetItem(v);cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable);table.setItem(i,j,cell)
                table.resizeColumnsToContents()
            finally:updating=False
        for combo in (status,dimension,kind,sort):combo.currentIndexChanged.connect(refresh)
        search.textChanged.connect(refresh);descending.toggled.connect(refresh)
        def export():
            if self.project()!=pid:raise ValueError("Project changed")
            chosen=[s for s in specs if s.code in checked]
            if not chosen:QMessageBox.information(d,"Export","Check definitions first");return
            path=self.file_path("Export checked definitions")
            if path:write_file(path,chosen);QMessageBox.information(d,"Export",f"Exported {len(chosen)} definitions. Include parent definitions if importing to a new project.")
        def edit():
            r=table.currentRow()
            if r<0:return
            code=visible[r].code
            idx=next((i for i in range(1,self.panel.picker.count()) if self.panel.picker.itemData(i).category.code==code),None)
            if idx is not None:
                self.search.clear();self.panel.picker.setCurrentIndex(idx);d.accept()
        buttons=QHBoxLayout();layout.addLayout(buttons)
        for label,cb in (("Check visible",lambda:(checked.update(s.code for s in visible),refresh())),("Clear checks",lambda:(checked.clear(),refresh())),("Export checked",lambda:self.window.guarded(export)),("Edit selected",edit),("Close",d.reject)):
            b=QPushButton(label);buttons.addWidget(b);b.clicked.connect(cb)
        refresh();d.exec()

    def load_file(self):
        pid=self.project()
        path,_=QFileDialog.getOpenFileName(self.panel,"Import definition template","","Ethogram (*.xlsx *.csv *.json)")
        if not path:return
        mapping=None
        if not path.lower().endswith(".json"):
            headers=file_headers(path)
            if set(headers)-set(COLUMNS) or not {"code","name","definition","dimension"}<=set(headers):
                mapping=self.map_columns(headers)
                if mapping is None:return
        records=read_file(path,mapping=mapping)
        with self.window.db()() as s:versions=EthogramExchangeService(s).versions(pid)
        dialog=QDialog(self.panel);dialog.setWindowTitle("Preview Ethogram import");dialog.resize(850,500)
        layout=QVBoxLayout(dialog);layout.addWidget(QLabel("Only checked valid rows will be imported. No observations transferred."))
        table=QTableWidget(len(records),5);table.setHorizontalHeaderLabels(["Include","Row","Code","Name","Validation / conflict"])
        for i,r in enumerate(records):
            chk=QTableWidgetItem();chk.setFlags(Qt.ItemIsEnabled|Qt.ItemIsUserCheckable if r.spec else Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked if r.spec else Qt.Unchecked);table.setItem(i,0,chk)
            values=(str(r.number),r.spec.code if r.spec else "",r.spec.name if r.spec else "",r.error or ("Existing code" if r.spec.code in versions else "Ready"))
            for j,v in enumerate(values,1):
                cell=QTableWidgetItem(v);cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable);table.setItem(i,j,cell)
        table.resizeColumnsToContents();layout.addWidget(table)
        policy=QComboBox()
        for label,value in (("Reject existing codes (default)","reject"),("Skip existing codes","skip"),("Explicitly update existing codes","update")):policy.addItem(label,value)
        layout.addWidget(policy)
        from src.annotation.ethogram_templates import preview_import
        current=self.specs()
        summary=QLabel();summary.setWordWrap(True);layout.addWidget(summary)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        def selection():
            return [r.spec for i,r in enumerate(records) if r.spec and table.item(i,0).checkState()==Qt.Checked]
        def preview(*_):
            try:
                selected=selection()
                if not selected:raise ValueError("Check at least one valid row")
                ordered,skipped=preview_import(current,selected,policy.currentData())
                self.check_shortcuts(ordered)
                summary.setText(f"Ready: {len(ordered)} writes; {skipped} skipped. Final hierarchy and shortcut conflicts checked.")
                buttons.button(QDialogButtonBox.Ok).setEnabled(True);return True
            except ValueError as exc:
                summary.setText(str(exc));buttons.button(QDialogButtonBox.Ok).setEnabled(False);return False
        table.itemChanged.connect(preview);policy.currentIndexChanged.connect(preview)
        buttons.accepted.connect(lambda:dialog.accept() if preview() else None);preview()
        if not dialog.exec():return
        selected=selection()
        reason,ok=QInputDialog.getText(self.panel,"Confirm selected definitions","Reason for import")
        if not ok:return
        if pid!=self.project():raise ValueError("Project changed")
        try:
            self.check_shortcuts(preview_import(current,selected,policy.currentData())[0])
            with self.window.db().begin() as s:
                count,skip=EthogramExchangeService(s).import_selected(pid,selected,versions,policy=policy.currentData(),actor=self.window.scope_panel.actor(),reason=reason)
        except ValueError as exc:self.panel.status.setText(str(exc));return
        self.reload();self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()
        if hasattr(self.window,"annotations"):self.window.annotations.load_palette()
        self.panel.status.setText(f"Committed {count}; skipped {skip}.")
    def bulk_active(self):
        from dataclasses import replace
        from PySide6.QtWidgets import QListWidget,QListWidgetItem
        pid=self.project()
        with self.window.db()() as s:versions=EthogramExchangeService(s).versions(pid)
        specs=self.specs();d=QDialog(self.panel);d.setWindowTitle("Bulk status change");layout=QVBoxLayout(d)
        items=QListWidget();layout.addWidget(items)
        for spec in specs:
            item=QListWidgetItem(f"{spec.code} — {spec.name} ({'active' if spec.is_active else 'archived'})")
            item.setCheckState(Qt.Unchecked);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);items.addItem(item)
        action=QComboBox();action.addItem("Archive",False);action.addItem("Reactivate",True);layout.addWidget(action)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        selected=[replace(spec,is_active=bool(action.currentData())) for i,spec in enumerate(specs) if items.item(i).checkState()==Qt.Checked]
        if not selected:return
        reason,ok=QInputDialog.getText(self.panel,"Confirm status change",f"Change {len(selected)} definitions; retain historical annotations. Reason")
        if not ok:return
        if self.project()!=pid:raise ValueError("Scope changed")
        self.check_shortcuts(selected)
        with self.window.db().begin() as s:EthogramExchangeService(s).import_selected(pid,selected,versions,policy="update",actor=self.window.scope_panel.actor(),reason=reason)
        self.reload();self.window.research_changed.emit();self.window.annotations.load_palette()
    def delete_definition(self):
        row=self.panel.picker.currentData();pid=self.project()
        if row is None:raise ValueError("Select definition")
        with self.window.db()() as s:preview=EthogramExchangeService(s).deletion_preview(pid,row.category.category_id)
        code,active,deps=preview[2:]
        detail="\n".join(f"{name}: {n}" for name,n in deps)
        if active or any(n for _,n in deps):
            QMessageBox.information(self.panel,"Deletion blocked","Archive first; referenced definitions cannot be deleted.\n"+detail);return
        text,ok=QInputDialog.getText(self.panel,"Permanent definition deletion",detail+f"\nType DELETE {code}. History will be copied to the deletion receipt.")
        if not ok:return
        reason,ok=QInputDialog.getText(self.panel,"Deletion receipt","Scientific reason")
        if not ok:return
        if self.project()!=pid:raise ValueError("Scope changed")
        with self.window.db().begin() as s:EthogramExchangeService(s).delete_unreferenced(pid,preview,actor=self.window.scope_panel.actor(),reason=reason,confirmation=text)
        self.reload();self.window.research_changed.emit();self.window.annotations.load_palette()
    def bulk_delete(self):
        from PySide6.QtWidgets import QListWidget,QListWidgetItem
        pid=self.project()
        with self.window.db()() as s:
            svc=EthogramExchangeService(s)
            previews=tuple(svc.deletion_preview(pid,cid) for cid,version in svc.versions(pid).values())
        eligible=[p for p in previews if not p[3] and not any(n for _,n in p[4])]
        if not eligible:raise ValueError("No unused, archived definitions")
        d=QDialog(self.panel);d.setWindowTitle("Select archived unused definitions");layout=QVBoxLayout(d)
        items=QListWidget();layout.addWidget(items)
        for p in eligible:
            item=QListWidgetItem(f"{p[2]} · #{p[0]} · revision {p[1]} · zero dependencies");item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked);items.addItem(item)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);layout.addWidget(buttons);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject)
        if not d.exec():return
        selected=[p for i,p in enumerate(eligible) if items.item(i).checkState()==Qt.Checked]
        if not selected:return
        text,ok=QInputDialog.getText(self.panel,"Confirm permanent deletion",f"Type DELETE {len(selected)} DEFINITIONS. Data and history dependency checks run again before commit.")
        if not ok:return
        reason,ok=QInputDialog.getText(self.panel,"Deletion receipt","Scientific reason")
        if not ok:return
        if self.project()!=pid:raise ValueError("Project changed")
        with self.window.db().begin() as s:EthogramExchangeService(s).delete_many_unreferenced(pid,selected,actor=self.window.scope_panel.actor(),reason=reason,confirmation=text)
        self.reload();self.window.research_changed.emit();self.window.annotations.load_palette()
    def history(self):
        row=self.panel.picker.currentData()
        if row is None:raise ValueError("Choose definition")
        with self.window.db()() as s:
            records=EthogramExchangeService(s).history(self.project(),row.category.category_id)
            changes=[]
            for r in records:
                before=r.before or {};after=r.after or {}
                for key in sorted(set(before)|set(after)):
                    if before.get(key)!=after.get(key):
                        changes.append((str(r.definition_version),str(r.created_at),r.reviewer_id,r.reason,key,json.dumps(before.get(key),ensure_ascii=False),json.dumps(after.get(key),ensure_ascii=False)))
        d=QDialog(self.panel);d.setWindowTitle("Definition revision comparison");d.resize(1100,570)
        layout=QVBoxLayout(d)
        table=QTableWidget(len(changes),7);table.setHorizontalHeaderLabels(["Version","Time","Researcher","Reason","Field","Before","After"])
        for i,record in enumerate(changes):
            for j,value in enumerate(record):
                cell=QTableWidgetItem(value);cell.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable);cell.setToolTip(value);table.setItem(i,j,cell)
        table.resizeColumnsToContents();layout.addWidget(table)
        if not changes:layout.addWidget(QLabel("No desktop changes recorded; historical event snapshots are retained."))
        b=QDialogButtonBox(QDialogButtonBox.Close);b.rejected.connect(d.reject);layout.addWidget(b);d.exec()

    def defaults(self):
        p=self.window.workspace.state.project_id
        if p is None:raise ValueError("Open a project")
        self.window.scope_panel.actor()
        with self.window.db().begin() as s:EthogramService(s).install_social_group(p)
        self.reload();self.window.workspace.invalidate_research_snapshot();self.window.research_changed.emit()

def install(window):
    binding=EthogramBinding(window);window.ethogram=binding
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(binding.panel)
    window.add_panel("Ethogram","Behaviour definitions",scroll)
    window.add_action(window.research_menu,"Install SOCIAL and GROUP definitions",binding.defaults)
