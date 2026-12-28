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
