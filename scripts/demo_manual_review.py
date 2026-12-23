"""Synthetic review preview; explicit project/video IDs enable live commits."""
import argparse
from PySide6.QtWidgets import QApplication
from src.gui.manual_review_panel import ManualReviewPanel
from scripts.demo_event_metadata import synthetic_metadata

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--project',type=int);p.add_argument('--video',type=int);a=p.parse_args()
    if (a.project is None)!=(a.video is None):p.error('Provide both IDs')
    app=QApplication([]);panel=ManualReviewPanel();panel.setWindowTitle('UBAAS — Review and approval')
    live=a.project is not None
    if live:
        from src.database.connection import SessionLocal
        from src.services.manual_review_service import ManualReviewService
    def reload():
        try:
            if live:
                with SessionLocal() as s: events=ManualReviewService(s).queue(a.project,a.video,status=None)
            else:events=synthetic_metadata()
            panel.set_events(events)
        except Exception as exc:panel.set_events(());panel.failed(str(exc))
    def inspect(target):
        if live:
            try:
                with SessionLocal() as s:panel.show_findings(ManualReviewService(s).inspect(target))
            except Exception as exc:panel.details.appendPlainText(str(exc))
    def save(request):
        if not live:panel.failed('Synthetic preview: no write');return
        try:
            with SessionLocal() as s,s.begin():ManualReviewService(s).decide(request)
        except Exception as exc:panel.failed(str(exc));return
        reload();panel.feedback.setText('Decision committed')
    panel.reload_requested.connect(reload);panel.inspect_requested.connect(inspect);panel.review_requested.connect(save)
    reload();panel.resize(720,760);panel.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())
