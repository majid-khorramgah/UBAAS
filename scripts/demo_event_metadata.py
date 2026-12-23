"""Preview independent notes and confidence; explicit live IDs enable database writes."""
import argparse
import sys
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
from src.annotation import EventMetadataSnapshot,EventEditTarget,ValidationStatus
from src.gui.event_metadata_editor import EventMetadataEditorPanel


def synthetic_metadata():
    return (
        EventMetadataSnapshot(EventEditTarget(1,1,1,1),"WALK",2,18,ValidationStatus.APPROVED,
                              "Visible continuous steps.",.95),
        EventMetadataSnapshot(EventEditTarget(1,1,2,2),"PHONE",7,13,ValidationStatus.PENDING,
                              "Handheld object is partially obscured.",.35),
        EventMetadataSnapshot(EventEditTarget(1,1,3,1),"LOOK",14,14,ValidationStatus.PENDING,None,None),
        EventMetadataSnapshot(EventEditTarget(1,1,4,1),"SOCIAL",17,29,ValidationStatus.REJECTED,
                              "Insufficient observable evidence.",0.0),
    )


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=int);parser.add_argument("--video",type=int)
    args=parser.parse_args(argv)
    if (args.project is None)!=(args.video is None):parser.error("Provide both IDs for live writes")
    live=args.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services import EventMetadataService
    scope=(args.project,args.video) if live else (1,1)
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=QWidget();window.setWindowTitle("UBAAS — Notes and confidence")
    layout=QVBoxLayout(window)
    layout.addWidget(QLabel("LIVE DATABASE — explicit save commits pending correction" if live else "Synthetic preview — no data is saved"))
    panel=EventMetadataEditorPanel();layout.addWidget(panel)
    def reload():
        try:
            if live:
                with SessionLocal() as s:events=EventMetadataService(s).list(*scope)
            else:events=synthetic_metadata()
            panel.set_snapshots(scope,events)
        except Exception as exc:
            panel.set_snapshots(None,());panel.save_failed(f"Load failed: {exc}")
    def save(request):
        if not live:
            panel.save_failed("Preview validated; no database write.");return
        try:
            with SessionLocal() as s,s.begin():
                svc=EventMetadataService(s);svc.save(request);events=svc.list(*scope)
        except Exception as exc:panel.save_failed(f"Save failed: {exc}");return
        panel.saved(events)
    panel.reload_requested.connect(reload);panel.save_requested.connect(save)
    reload();window.resize(780,680);window.show()
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
