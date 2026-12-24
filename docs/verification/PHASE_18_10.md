# Phase 18.10 — Interactive Selection and Bounding Box Editor

## Implemented

Frame-bound rectangle drafts in original image coordinates; mouse drawing, drag/move, corner resize, preview and Delete/Escape, with clipped bounds and stale-context rejection. Drafts are deliberately not persisted until the track lifecycle stage.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_boxdraft.py tests/test_phase18_canvas.py tests/test_phase18_playback.py -q
```

Result:

```text
6 passed, including Qt mouse gesture and real decoded-video scope.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
