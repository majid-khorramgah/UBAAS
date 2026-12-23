"""Live scoped history viewer; commits only explicit confirmed recovery."""
import argparse
from PySide6.QtWidgets import QApplication
from src.annotation import EventEditTarget
from src.database.connection import SessionLocal
from src.services.manual_history_service import ManualHistoryService
from src.gui.manual_history_panel import ManualHistoryPanel

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('project','video','event'):p.add_argument('--'+key,type=int,required=True)
    a=p.parse_args();app=QApplication([]);panel=ManualHistoryPanel();panel.setWindowTitle('UBAAS — Revision history')
    def reload():
        try:
            with SessionLocal() as s:
                svc=ManualHistoryService(s);rows=svc.revisions.history(a.project,a.video,a.event)
                if not rows:raise ValueError('No managed history')
                panel.set_history(EventEditTarget(a.project,a.video,a.event,rows[-1].revision),rows)
        except Exception as exc:panel.set_history(None,());panel.failed(str(exc))
    def save(request,mode):
        try:
            with SessionLocal() as s,s.begin():
                svc=ManualHistoryService(s)
                if mode=='restore':svc.restore(request)
                else:getattr(svc,mode)(request.target,actor=request.actor,reason=request.reason,confirmed=request.confirmed)
        except Exception as exc:panel.failed(str(exc));return
        reload();panel.feedback.setText('Recovery committed as pending')
    for mode in ('restore','undo','redo'):getattr(panel,mode+'_requested').connect(lambda r,m=mode:save(r,m))
    panel.reload_requested.connect(reload);reload();panel.resize(760,680);panel.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
