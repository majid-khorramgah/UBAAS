"""Standalone visual prototype, not the production application."""
from src.gui.design_system import Theme, WORKSPACES, apply_theme

def main():
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QFrame
    app=QApplication([])
    root=QWidget(); root.setWindowTitle('UBAAS | Design system preview'); root.resize(1000,650)
    layout=QVBoxLayout(root); header=QHBoxLayout(); layout.addLayout(header)
    header.addWidget(QLabel('UBAAS  |  Research workspace')); header.addStretch()
    theme=QComboBox(); theme.addItems([t.value for t in Theme]); header.addWidget(theme)
    nav=QHBoxLayout(); layout.addLayout(nav)
    for name in WORKSPACES:
        button=QPushButton(name); button.setEnabled(False); nav.addWidget(button)
    body=QHBoxLayout(); layout.addLayout(body,1)
    for name,weight in [('Subjects / Tracks',1),('Video viewer',3),('Behaviour / Properties',1)]:
        panel=QFrame(); panel.setProperty('role','panel'); box=QVBoxLayout(panel); box.addWidget(QLabel(name)); box.addStretch(); body.addWidget(panel,weight)
    layout.addWidget(QLabel('Timeline — preview only'))
    note=QLabel('Design prototype: research tools are not connected.'); note.setProperty('role','muted'); layout.addWidget(note)
    theme.currentTextChanged.connect(lambda value: apply_theme(root,Theme(value)))
    app.styleHints().colorSchemeChanged.connect(lambda *_: apply_theme(root,Theme(theme.currentText())))
    apply_theme(root,Theme.LIGHT); root.show(); return app.exec()

if __name__=='__main__':
    raise SystemExit(main())
