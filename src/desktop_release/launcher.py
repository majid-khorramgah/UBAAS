"""Native packaged entry point. Production setup and isolated acceptance are separate."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from .version import VERSION, DB_HEAD
from .paths import app_home, resource_root


def build_info():
    path=resource_root()/"build-info.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"version":VERSION,"profile":"source","source":"development"}


def smoke(report, *, database=False):
    """Exercise exact frozen imports, Qt, OpenCV, migration resources and CPU torch."""
    import numpy as np
    import cv2
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from .database import migration_config,check_database
    from .profile import ConnectionProfile
    info=build_info()
    with tempfile.TemporaryDirectory(prefix="ubaas-smoke-") as work:
        root=Path(work)
        if database:
            from src.config.database_isolation import validate_test_environment
            if os.environ.get("UBAAS_TEST_MODE")!="1":
                raise RuntimeError("Database smoke requires explicit test mode")
            url,storage=validate_test_environment(os.environ.get("DATABASE_URL",""),
                os.environ.get("UBAAS_TEST_DATABASE_URL",""),os.environ.get("STORAGE_ROOT",str(root/"live")),
                os.environ.get("UBAAS_TEST_STORAGE_ROOT",""))
            profile=ConnectionProfile(url,storage)
            state=check_database(profile)
            if state!="empty":
                raise RuntimeError("Database smoke requires a fresh empty dedicated test database")
            # settings must still receive the production and isolated environment;
            # never set production DATABASE_URL to the test target.
            assert check_database(profile,initialize=True)=="ready"
        else:
            os.environ["DATABASE_URL"]="postgresql+psycopg://ubaas@127.0.0.1:1/unused"
            os.environ["STORAGE_ROOT"]=str(root/"data")
            os.environ.pop("UBAAS_TEST_MODE",None)
        assert migration_config()
        app=QApplication.instance() or QApplication([])
        from src.gui.desktop import MainWindow
        w=MainWindow(settings=QSettings(str(root/"prefs.ini"),QSettings.IniFormat))
        w.resize(1024,720);w.show();app.processEvents()
        assert len(w.docks)>=13 and w.viewer is not None
        if database:
            from src.database.connection import SessionLocal
            from src.services.project_catalogue_service import ProjectCatalogue
            from src.services.video_catalogue_service import VideoCatalogue
            p=ProjectCatalogue(SessionLocal).create("Isolated packaged release smoke")
            path=root/"smoke.avi"
            writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,48))
            assert writer.isOpened()
            for i in range(5):writer.write(np.full((48,64,3),i*20,np.uint8))
            writer.release()
            rec=VideoCatalogue(SessionLocal).import_video(p.id,path)
            assert rec.width==64 and rec.height==48
            w.select_project(p.id);w.viewer.open_video(rec,cfr_confirmed=True);w.viewer.seek(3)
            assert w.workspace.state.frame_index==3
        else:
            w.viewer.surface.display(np.zeros((48,64,3),np.uint8))
        assert w.viewer.surface.original.width()==64
        w.viewer.surface.zoom(1.2);w.viewer.surface.fit_image()
        w.reset_layout();app.processEvents();w.close();app.processEvents()
        # Real XLSX round trip guards optional dynamic spreadsheet imports.
        from openpyxl import Workbook,load_workbook
        book=Workbook();book.active["A1"]="UBAAS";book.save(root/"probe.xlsx")
        assert load_workbook(root/"probe.xlsx").active["A1"].value=="UBAAS"
        torch_state="not exercised (source smoke)"
        if info["profile"]=="cpu":
            import torch
            from src.reid.osnet import OSNetConfig, OSNetExtractor
            from hashlib import sha256
            # The shipped adapter consumes trusted external exports; exporting
            # (Dynamo) is a source-side task, not part of this desktop runtime.
            model_file=resource_root()/"smoke-model.pt2"
            digest=sha256(model_file.read_bytes()).hexdigest()
            with OSNetExtractor(OSNetConfig(model_file,digest,"synthetic")):
                pass
            torch_state=f"synthetic exported-program load and OSNet adapter OK ({torch.__version__})"
        result={"status":"passed","version":VERSION,"database":database,"schema_head":DB_HEAD,
            "qt":True,"video_canvas":True,"xlsx":True,"torch":torch_state,"build":info}
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0


def main():
    parser=argparse.ArgumentParser(description=f"UBAAS desktop {VERSION}")
    parser.add_argument("--version",action="store_true")
    parser.add_argument("--smoke-report",type=Path)
    parser.add_argument("--database-smoke",action="store_true")
    args=parser.parse_args()
    if args.version:
        print(VERSION);return 0
    if args.smoke_report:
        try:return smoke(args.smoke_report.resolve(),database=args.database_smoke)
        except Exception as exc:
            # No URLs, SQL parameters, research data or credentials in logs.
            args.smoke_report.parent.mkdir(parents=True,exist_ok=True)
            result={"status":"failed","error":type(exc).__name__}
            if not args.database_smoke:
                import traceback
                result["synthetic_traceback"]=traceback.format_exc()
            args.smoke_report.write_text(json.dumps(result,indent=2),encoding="utf-8")
            if not getattr(sys,"frozen",False):raise
            return 1
    if args.database_smoke:parser.error("--database-smoke requires --smoke-report")
    from PySide6.QtWidgets import QApplication,QMessageBox,QDialog
    app=QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("UBAAS");app.setApplicationVersion(VERSION)
    try:
        if os.environ.get("UBAAS_TEST_MODE")=="1":
            raise ValueError("Use the source launcher for test mode; frozen normal startup does not select a test database.")
        from .setup_dialog import SetupDialog
        dialog=SetupDialog()
        if dialog.exec()!=QDialog.Accepted:return 0
        dialog.profile.apply()
        from src.config.settings import create_storage_directories
        create_storage_directories()
        from src.gui.desktop import MainWindow
        window=MainWindow();window.show()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(None,"UBAAS startup",f"Startup failed ({type(exc).__name__}). Review connection and storage settings. No research data has been deleted.")
        return 1
