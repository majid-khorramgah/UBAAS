"""Standalone selection preview. Synthetic by default; optional live catalogue is read-only."""
import argparse
import sys
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QDoubleSpinBox,QPushButton
from src.annotation import SelectionContext, SelectionCatalog, SubjectChoice, TrackChoice
from src.gui.annotation_selection import AnnotationSelectionPanel


def synthetic_catalog(timestamp):
    subjects=(SubjectChoice(1,1,"S001"),SubjectChoice(2,1,"S002"),SubjectChoice(3,1,"S003"))
    tracks=(TrackChoice(101,1,"T101",0,20,subjects[0]),
            TrackChoice(102,1,"T102",10,40,subjects[1]),
            TrackChoice(103,1,"T103",0,60))
    return SelectionCatalog(SelectionContext(1,1,timestamp),subjects,
                            tuple(t for t in tracks if t.start_time<=timestamp<=t.end_time))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=int)
    parser.add_argument("--video",type=int)
    args=parser.parse_args(argv)
    if (args.project is None)!=(args.video is None):
        parser.error("Provide both --project and --video for a read-only database preview.")
    live=args.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services import AnnotationSelectionService
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=QWidget()
    window.setWindowTitle("UBAAS — Annotation identity selection")
    layout=QVBoxLayout(window)
    layout.addWidget(QLabel("Read-only database catalogue" if live else "Synthetic selection demo — no database"))
    row=QHBoxLayout(); layout.addLayout(row)
    row.addWidget(QLabel("Video time (s)"))
    cursor=QDoubleSpinBox(); cursor.setDecimals(3);cursor.setRange(0,1e9 if live else 60)
    row.addWidget(cursor,1)
    load=QPushButton("Load catalogue");row.addWidget(load)
    panel=AnnotationSelectionPanel();layout.addWidget(panel,1)
    status=QLabel("No selection");status.setWordWrap(True);layout.addWidget(status)

    def reload(*_):
        panel.set_catalog(None)
        try:
            if live:
                with SessionLocal() as session:
                    cat=AnnotationSelectionService(session).catalog(SelectionContext(args.project,args.video,cursor.value()))
            else:
                cat=synthetic_catalog(cursor.value())
            panel.set_catalog(cat)
            status.setText("Catalogue loaded. Select an annotation target.")
        except Exception as exc:
            status.setText(f"Catalogue unavailable ({type(exc).__name__}). Check database, scope and timestamp.")

    def changed(token):
        if token is None:
            status.setText("No selection")
            return
        try:
            if live:
                with SessionLocal() as session:
                    AnnotationSelectionService(session).resolve(token)
        except Exception:
            panel.set_catalog(None)
            status.setText("Selection no longer valid. Reload the catalogue.")
            return
        status.setText(f"Selected: subject={token.subject_id}, track={token.track_id}, participants={token.participant_ids}")

    def time_changed(*_):
        panel.set_catalog(None)
        status.setText("Time changed. Load catalogue for the new playhead.")
    cursor.valueChanged.connect(time_changed)
    load.clicked.connect(reload)
    panel.refresh_requested.connect(reload)
    panel.selection_changed.connect(changed)
    reload()
    window.resize(620,380);window.show()
    return app.exec()


if __name__=="__main__":
    raise SystemExit(main())
