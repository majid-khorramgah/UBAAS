# Phase 18.8 — Advanced Video Playback and Navigation

## Implemented

Registered-video viewer uses existing OpenCV engine, verified content hash when available, metadata comparison and explicit CFR assumption. Playback, speed, frame seeking, stepping, loop and frame/time status all share the workspace controller. Native VFR timing and background decode are not implemented.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_playback.py tests/test_phase18_desktop.py -q
```

Result:

```text
4 passed, including real generated AVI import, frame decoding, seeking and clearing on scope change.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
