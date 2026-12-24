# Phase 18.9 — Interactive Video Canvas Pan and Zoom

## Implemented

QGraphicsView original-pixel canvas with cursor-anchored zoom, drag pan, fit/reset and fullscreen. Transforms persist across same-sized decoded frames and remain separate from research coordinates.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_canvas.py tests/test_phase18_playback.py -q
```

Result:

```text
3 passed with offscreen Qt and real video playback.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
