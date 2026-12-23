"""Batch annotation and editable ethogram preview; live writes only with explicit IDs."""
import argparse
import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
                               QPushButton,QTabWidget,QSplitter)
from src.annotation import (SelectionContext,EventCategoryChoice,EthogramRow,ShortcutBinding,ShortcutMap,
                            EthogramDefinition,social_group_definitions)
from src.gui.annotation_selection import AnnotationSelectionPanel
from src.gui.batch_editor import BatchEditorPanel
from src.gui.ethogram_editor import EthogramEditorPanel
from scripts.demo_annotation_selection import synthetic_catalog


def synthetic_rows():
    specs=(EthogramDefinition("WALK","Walking","Visible walking movement","MOVEMENT",shortcut="W"),
           EthogramDefinition("PHONE","Phone use","Visible phone interaction","ACTIVITY",shortcut="P"),
           *social_group_definitions())
    return tuple(_synthetic_row(i,1,s) for i,s in enumerate(specs,1))


def _synthetic_row(cid,version,s):
    return EthogramRow(1,EventCategoryChoice(cid,version,s.code,s.name,s.definition,s.operational_profile),
        s.dimension,s.exclusive_group,s.color,s.shortcut,s.is_active)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=int);parser.add_argument("--video",type=int)
    args=parser.parse_args(argv)
    if (args.project is None)!=(args.video is None):parser.error("Provide both IDs for live writes")
    live=args.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services import BatchAnnotationService,EditableEthogramService,ManualEventService
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=QWidget();window.setWindowTitle("UBAAS — Batch annotation & ethogram")
    layout=QVBoxLayout(window)
    layout.addWidget(QLabel("LIVE DATABASE — explicit saves commit changes" if live else "Synthetic preview — no database writes"))
    toolbar=QHBoxLayout();layout.addLayout(toolbar)
    toolbar.addWidget(QLabel("Playhead (s)"));cursor=QLineEdit("5");toolbar.addWidget(cursor)
    reload_button=QPushButton("Load catalogue");toolbar.addWidget(reload_button)
    tabs=QTabWidget();layout.addWidget(tabs)
    splitter=QSplitter(Qt.Orientation.Horizontal);tabs.addTab(splitter,"Batch annotation")
    selection=AnnotationSelectionPanel();splitter.addWidget(selection)
    batch=BatchEditorPanel();splitter.addWidget(batch);splitter.setSizes([280,900])
    eth=EthogramEditorPanel();tabs.addTab(eth,"Editable ethogram")
    fake=list(synthetic_rows())

    def reload(*_):
        try:
            t=float(cursor.text())
            if live:
                context=SelectionContext(args.project,args.video,t)
                with SessionLocal() as s:
                    manual=ManualEventService(s);svc=EditableEthogramService(s)
                    catalog=manual.selection.catalog(context);categories=manual.categories(context)
                    segments=manual.segments(context);rows=svc.rows(args.project)
            else:
                catalog=synthetic_catalog(t);context=catalog.context;rows=tuple(fake)
                categories=tuple(r.category for r in rows if r.is_active);segments=()
                # Invalid legacy bindings must not block opening the ethogram editor.
            warning=None
            try:
                keys=ShortcutMap(context.project_id,tuple(ShortcutBinding(r.category,r.shortcut) for r in rows
                    if r.is_active and r.shortcut is not None))
            except ValueError as exc:
                keys=ShortcutMap(context.project_id);warning=f"Shortcuts disabled: {exc}. Repair assignments in Editable ethogram."
            selection.set_catalog(catalog);batch.set_context(context,categories,segments,keys)
            eth.set_rows(context.project_id,rows)
            if warning:batch.status.setText(warning)
        except Exception as exc:
            selection.set_catalog(None);batch.set_context(None)
            batch.save_failed(f"Load failed: {exc}")

    def save_batch(request):
        if not live:
            batch.save_failed("Preview only — drafts retained; no database write.")
            return
        try:
            with SessionLocal() as s,s.begin():entries=BatchAnnotationService(s).save(request)
        except Exception as exc:
            batch.save_failed(str(exc));return
        batch.saved(entries)

    def save_definition(change):
        if not live:
            # Preview remains nonpersistent; validate conflicts and simulate only this session.
            try:
                current=next((r for r in fake if r.category.category_id==change.category_id),None)
                if change.category_id is not None and (current is None or current.category.definition_version!=change.expected_version):
                    raise ValueError("Stale definition")
                if current and (current.category.code!=change.spec.code or
                    current.category.operational_profile and current.category.operational_profile!=change.spec.operational_profile):
                    raise ValueError("Stable code/profile cannot be changed")
                for r in fake:
                    if r is current:continue
                    if r.category.code==change.spec.code or (r.is_active and change.spec.is_active and r.shortcut and r.shortcut==change.spec.shortcut):
                        raise ValueError("Duplicate code or active shortcut")
                new=_synthetic_row(current.category.category_id if current else max(r.category.category_id for r in fake)+1,
                    current.category.definition_version+1 if current else 1,change.spec)
                if current:fake[fake.index(current)]=new
                else:fake.append(new)
            except ValueError as exc:eth.save_failed(str(exc));return
        else:
            try:
                with SessionLocal() as s,s.begin():EditableEthogramService(s).save(change)
            except Exception as exc:eth.save_failed(str(exc));return
        reload()
        eth.status.setText("Definition saved" if live else "Definition changed in preview memory only")

    selection.selection_changed.connect(batch.set_selection)
    batch.identity_reset_requested.connect(selection.clear_selection)
    selection.refresh_requested.connect(reload);reload_button.clicked.connect(reload)
    cursor.textChanged.connect(lambda _: (selection.set_catalog(None),batch.set_context(None)))
    batch.save_requested.connect(save_batch);eth.reload_requested.connect(reload);eth.save_requested.connect(save_definition)
    reload();window.resize(1250,800);window.show()
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
