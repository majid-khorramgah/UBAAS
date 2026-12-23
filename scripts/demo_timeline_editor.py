"""Synthetic preview by default; live PostgreSQL only with explicit project/video IDs."""
import argparse
import sys
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
from src.annotation import TimelineSnapshot,TimelineEvent,EventEditTarget,ValidationStatus
from src.gui.timeline_editor import TimelineEditorPanel


def synthetic_timeline():
    def e(i,a,b,code,sid=None,participants=(),color="#427caa",status=ValidationStatus.PENDING,operational=False):
        return TimelineEvent(EventEditTarget(1,1,i,1),a,b,code,status,sid,None,participants,color,operational)
    return TimelineSnapshot(1,1,60,(
        e(1,2,18,"WALK",1,color="#407eb3",status=ValidationStatus.APPROVED),
        e(2,7,13,"PHONE",1,color="#9b75c7"),
        e(3,14,14,"LOOK",1,color="#d59b49"),
        e(4,17,29,"SOCIAL",participants=(1,2),color="#278d80",operational=True),
        e(5,3,14,"WALK",2,color="#407eb3"),
        e(6,33,48,"WAIT",2,color="#8d8a56"),
        e(7,40,52,"WALK",1,color="#407eb3")))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=int);parser.add_argument("--video",type=int)
    args=parser.parse_args(argv)
    if (args.project is None)!=(args.video is None):parser.error("Provide both IDs for live writes")
    live=args.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services import TimelineService
    app=QApplication.instance() or QApplication(sys.argv[:1])
    window=QWidget();window.setWindowTitle("UBAAS — Timeline event operations")
    layout=QVBoxLayout(window)
    layout.addWidget(QLabel("LIVE DATABASE — Save creates a pending revision" if live else "Synthetic timeline — no changes are saved"))
    playhead=QLabel("Playhead: 0 s");layout.addWidget(playhead)
    panel=TimelineEditorPanel();layout.addWidget(panel)
    def reload():
        try:
            if live:
                with SessionLocal() as s:snapshot=TimelineService(s).snapshot(args.project,args.video)
            else:snapshot=synthetic_timeline()
            panel.set_snapshot(snapshot);playhead.setText("Playhead: 0 s")
        except Exception as exc:
            panel.set_snapshot(None);panel.save_failed(f"Load failed: {exc}")
    def save(request):
        if not live:
            panel.save_failed("Preview only — no database write.");return
        try:
            with SessionLocal() as session,session.begin():
                service=TimelineService(session);service.apply(request)
                snapshot=service.snapshot(args.project,args.video)
        except Exception as exc:
            panel.save_failed(f"Save failed: {exc}");return
        panel.saved(snapshot)
    panel.reload_requested.connect(reload);panel.save_requested.connect(save)
    panel.seek_requested.connect(lambda t:playhead.setText(f"Playhead: {t:.6g} s"))
    reload();window.resize(1080,760);window.show()
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
