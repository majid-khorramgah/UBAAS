"""Shared visual tokens and optional Qt adapter; no application side effects."""
from dataclasses import dataclass
from enum import Enum
import re

class Theme(str, Enum):
    LIGHT = 'light'
    DARK = 'dark'
    SYSTEM = 'system'

@dataclass(frozen=True, slots=True)
class Palette:
    background: str
    panel: str
    text: str
    muted: str
    border: str
    accent: str
    accent_text: str
    focus: str
    danger: str
    def __post_init__(self):
        for name in self.__dataclass_fields__:
            if not isinstance(getattr(self,name),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',getattr(self,name)):
                raise ValueError('Invalid colour token')

LIGHT = Palette('#f4f6fa','#ffffff','#172033','#475569','#8794a6','#1854a5','#ffffff','#1854a5','#a51d2d')
DARK = Palette('#141a24','#202938','#f1f5f9','#b8c5d6','#77869b','#90baff','#101827','#90baff','#ff9aa5')

def palette_for(theme: Theme, *, system_dark: bool=False) -> Palette:
    if not isinstance(theme,Theme) or type(system_dark) is not bool:
        raise ValueError('Invalid theme selection')
    return DARK if theme is Theme.DARK or (theme is Theme.SYSTEM and system_dark) else LIGHT

def contrast(a: str,b: str) -> float:
    def lum(c):
        if not isinstance(c,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',c):
            raise ValueError('Invalid colour')
        v=[int(c[i:i+2],16)/255 for i in (1,3,5)]
        return sum(w*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for w,x in zip((.2126,.7152,.0722),v))
    x,y=sorted((lum(a),lum(b)))
    return (y+.05)/(x+.05)

WORKSPACES = ('Projects','Video Review','Tracking','Annotation','Research','Data & Export')

def stylesheet(p: Palette, *, scale: int=100) -> str:
    if not isinstance(p,Palette) or type(scale) is not int or not 85<=scale<=150:
        raise ValueError('Invalid style configuration')
    pad=round(6*scale/100)
    return f'''
QWidget#ubaasWorkspace {{ background: {p.background}; color: {p.text}; }}
QWidget#ubaasWorkspace QLabel {{ color: {p.text}; }}
QWidget#ubaasWorkspace QLabel[role="muted"] {{ color: {p.muted}; }}
QWidget#ubaasWorkspace QFrame[role="panel"] {{ background: {p.panel}; border: 1px solid {p.border}; border-radius: 6px; }}
QWidget#ubaasWorkspace QPushButton {{ background: {p.panel}; color: {p.text}; border: 1px solid {p.border}; border-radius: 4px; padding: {pad}px; }}
QWidget#ubaasWorkspace QPushButton[role="primary"] {{ background: {p.accent}; color: {p.accent_text}; }}
QWidget#ubaasWorkspace QPushButton:focus {{ border: 2px solid {p.focus}; }}
QWidget#ubaasWorkspace QPushButton:disabled {{ color: {p.muted}; background: {p.background}; }}
'''

def apply_theme(root, theme: Theme, *, scale: int=100):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QWidget
    from PySide6.QtGui import QFont
    app=QApplication.instance()
    if app is None or not isinstance(root,QWidget):
        raise ValueError('A live Qt widget is required')
    p=palette_for(theme,system_dark=app.styleHints().colorScheme()==Qt.ColorScheme.Dark)
    qss=stylesheet(p,scale=scale)
    root.setObjectName('ubaasWorkspace')
    font=QFont(app.font())
    font.setPointSizeF(max(9.0,app.font().pointSizeF())*scale/100)
    root.setFont(font)
    root.setStyleSheet(qss)
    return p
