# Phase 18.3 — Main Window and Dockable Workspace

## Implemented

One PySide6 main window, named movable dock panels, menus and toolbar, persistent layout, reset, theme choices and a single workspace controller. Launch python -m src.gui.desktop. Fixed Qt enum conversion discovered by the mode-switch test.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_desktop.py tests/test_phase18_design.py -q
```

Result:

```text
8 passed offscreen.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
