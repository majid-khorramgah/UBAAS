from PySide6.QtWidgets import QInputDialog,QMessageBox
from src.services.catalogue_deletion_service import CatalogueDeletionService

def delete_empty(window,kind,pid,eid):
    svc=CatalogueDeletionService(window.db());preview=svc.preview(kind,pid,eid)
    deps="\n".join(f"{name}: {count}" for name,count in preview.dependencies if count) or "No direct FK dependencies"
    if not preview.allowed:
        QMessageBox.information(window,"Deletion blocked",f"Only archived entries without dependencies may be deleted. Archive first.\n{deps}")
        return False
    label=f"DELETE {kind.upper()} {eid}"
    typed,ok=QInputDialog.getText(window,"Permanent record deletion",f"Record only; physical video files remain untouched. No in-app restore. Backup first.\n{deps}\nType {label}")
    if not ok:return False
    if typed!=label:raise ValueError("Confirmation did not match")
    reason,ok=QInputDialog.getText(window,"Deletion receipt","Researcher reason")
    if not ok:return False
    svc.delete(preview,actor=window.scope_panel.actor(),reason=reason,confirmation=typed)
    return True


def receipts(window):
    """Project-scoped read-only audit receipts. Deleted projects can be browsed by
    their explicit ID without claiming a record or media can be restored.
    """
    from sqlalchemy import select
    from src.database.models import CatalogueDeletion
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QTableWidget,QTableWidgetItem,QDialogButtonBox
    from PySide6.QtCore import Qt
    import json
    pid=window.workspace.state.project_id
    if pid is None:
        pid,ok=QInputDialog.getInt(window,"Deletion history","Project ID",1,1,2147483647)
        if not ok:return
    with window.db()() as s:
        rows=[(r.entity_kind,r.entity_id,r.created_at,r.reviewer_id,r.reason,json.dumps(r.snapshot,ensure_ascii=False))
              for r in s.scalars(select(CatalogueDeletion).where(CatalogueDeletion.project_id==pid).order_by(CatalogueDeletion.id.desc()))]
    d=QDialog(window);d.setWindowTitle(f"Deletion receipts · Project #{pid}");d.resize(950,520)
    layout=QVBoxLayout(d);table=QTableWidget(len(rows),6);table.setHorizontalHeaderLabels(["Kind","ID","Time","Researcher","Reason","Metadata"])
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            cell=QTableWidgetItem(str(value));cell.setFlags(Qt.ItemIsSelectable|Qt.ItemIsEnabled);cell.setToolTip(str(value));table.setItem(i,j,cell)
    layout.addWidget(table);button=QDialogButtonBox(QDialogButtonBox.Close);button.rejected.connect(d.reject);layout.addWidget(button);d.exec()
