"""Presentation-only track colours, scoped to project/video/track."""
from PySide6.QtGui import QColor,QIcon,QPixmap

PALETTE=("#6be3a7","#64c8f2","#e9bc6a","#dc8bfa","#f684aa","#9de0df")

def _color_key(window,tid):
    scope=window.workspace.state.scope
    if scope is None:raise ValueError("Open video")
    records=getattr(getattr(window,"tracks",None),"records",{})
    r=records.get(tid)
    shared=str(window.settings.value("share_subject_colors","false")).lower() in ("true","1")
    if shared and r is not None and r.track.subject_id is not None:
        return f"subject_colors/{scope.project_id}/{r.track.subject_id}",r.track.subject_id
    return f"track_colors/{scope.project_id}/{scope.video_id}/{tid}",tid

def track_color(window,tid):
    scope=window.workspace.state.scope
    default=PALETTE[tid%len(PALETTE)]
    if scope is None:return QColor(default)
    key,seed=_color_key(window,tid)
    default=PALETTE[seed%len(PALETTE)]
    value=window.settings.value(key,default)
    color=QColor(str(value))
    return color if color.isValid() else QColor(default)

def set_track_color(window,tid,color):
    scope=window.workspace.state.scope
    if scope is None:raise ValueError("Open video")
    key,_=_color_key(window,tid)
    if color is None:window.settings.remove(key)
    elif color.isValid():window.settings.setValue(key,color.name())
    else:raise ValueError("Invalid colour")
    window.settings.sync()

def swatch(color):
    pix=QPixmap(18,18);pix.fill(color)
    return QIcon(pix)
