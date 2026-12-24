"""Native Qt smoke check; run with a local video path."""
import argparse
from PySide6.QtWidgets import QApplication
from src.gui.main_window import MainWindow
from src.gui.design_system import Theme

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('video'); args=parser.parse_args()
    app=QApplication([]); window=MainWindow(); window.show(); app.processEvents()
    try:
        assert window.open_video(args.video)
        assert window.session.frame is not None
        window.set_theme(Theme.DARK); window.set_theme(Theme.LIGHT)
        window.seek(0); assert window.slider.value()==0
        window.step(1); assert window.slider.value()==min(1,window.session.engine.frame_count-1)
        window.close_video(); assert not window.slider.isEnabled()
        app.processEvents(); print('Workspace smoke checks passed')
    finally: window.close()

if __name__=='__main__': main()
