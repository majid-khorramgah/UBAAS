"""Run an isolated manual event editor preview, or explicitly enable live DB writes."""
import argparse
import sys
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
                               QPushButton,QComboBox,QSplitter,QScrollArea)
from PySide6.QtCore import Qt
from src.annotation import SelectionContext,EventCategoryChoice
from src.gui.annotation_selection import AnnotationSelectionPanel
from src.gui.event_editor import EventEditorPanel
from scripts.demo_annotation_selection import synthetic_catalog


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=int);parser.add_argument("--video",type=int)
    args=parser.parse_args(argv)
    if (args.project is None)!=(args.video is None):parser.error("Provide both --project and --video for live writes")
    live=args.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services import ManualEventService
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=QWidget();window.setWindowTitle("UBAAS — Manual event editor")
    layout=QVBoxLayout(window)
    layout.addWidget(QLabel("LIVE DATABASE — Save creates a pending revision" if live else "Synthetic preview — no data is saved"))
    row=QHBoxLayout();layout.addLayout(row)
    row.addWidget(QLabel("Playhead (s)"));cursor=QLineEdit("5");row.addWidget(cursor)
    reload_button=QPushButton("Load / discard draft");row.addWidget(reload_button)
    events=QComboBox();row.addWidget(events,1)
    edit=QPushButton("Load event / discard draft");row.addWidget(edit)
    edit.setEnabled(live)
    splitter=QSplitter(Qt.Orientation.Horizontal);layout.addWidget(splitter,1)
    selection=AnnotationSelectionPanel();splitter.addWidget(selection)
    editor=EventEditorPanel();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(editor);splitter.addWidget(scroll)
    splitter.setSizes([350,550])

    def populate_events(service):
        events.clear();events.addItem("Choose existing event",None)
        if live:
            for entry in service.events(args.project,args.video):
                s=entry.after;code=(s["ethogram_snapshot"] or {}).get("code","?")
                events.addItem(f"#{entry.event_id} {code} · {s['start_time']:g}–{s['end_time']:g}s · {s['validation_status']}",entry)

    def reload(*_,entry=None):
        selection.set_catalog(None);editor.set_context(None,(),())
        try:
            t=float(cursor.text())
            if live:
                context=SelectionContext(args.project,args.video,t)
                with SessionLocal() as session:
                    service=ManualEventService(session)
                    catalog=service.selection.catalog(context)
                    cats=service.categories(context);segments=service.segments(context)
                    populate_events(service)
            else:
                catalog=synthetic_catalog(t);context=catalog.context
                cats=(EventCategoryChoice(1,1,"WALK","Walking","Visible walking movement"),
                      EventCategoryChoice(2,1,"PHONE","Phone use","Visible phone interaction"),
                      EventCategoryChoice(3,1,"SOCIAL","Social interaction","Directed observable exchange","SOCIAL_V1"),
                      EventCategoryChoice(4,1,"GROUP","Group activity","Observed coordination","GROUP_V1"))
                segments=()
                populate_events(None)
            selection.set_catalog(catalog);editor.set_context(context,cats,segments)
            if entry is not None:editor.load_event(entry)
        except Exception as exc:
            editor.save_failed(f"Load failed ({type(exc).__name__}): {exc}")

    def load_existing():
        entry=events.currentData()
        if entry is not None:
            cursor.setText(str(entry.after["start_time"]))
            reload(entry=entry)

    def save(request):
        if not live:
            editor.save_failed("Preview validated locally; no database write was performed.")
            return
        try:
            with SessionLocal() as session,session.begin():
                entry=ManualEventService(session).save(request)
        except Exception as exc:
            editor.save_failed(f"Save failed ({type(exc).__name__}): {exc}");return
        selection.clear_selection()
        editor.saved(entry)
        try:
            with SessionLocal() as session:populate_events(ManualEventService(session))
        except Exception:
            editor.status.setText(editor.status.text()+" Event list refresh failed; reload manually.")

    selection.selection_changed.connect(editor.set_selection)
    selection.refresh_requested.connect(reload)
    cursor.textChanged.connect(lambda _: selection.set_catalog(None))
    reload_button.clicked.connect(reload);edit.clicked.connect(load_existing)
    editor.new_requested.connect(reload);editor.save_requested.connect(save)
    reload();window.resize(1080,740);window.show()
    return app.exec()


if __name__=="__main__":
    raise SystemExit(main())
