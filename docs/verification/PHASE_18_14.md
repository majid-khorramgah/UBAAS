# Phase 18.14 — Dynamic Track Lifecycle

## Implemented

Atomic Start Track creates the research Track, first observed box and optional approved Subject assignment in one outer transaction using existing services. Persistent capture journal separates open/closed state, observed final box, lost and video-end reasons. Save keyframe advances interval; final exit requires visible geometry. Split/merge and advanced topology UI remain unconnected. Migration 18140a1e0001.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_capture.py tests/test_phase18_playback.py -q
```

Result:

```text
5 passed on isolated PostgreSQL with transaction rollback on invalid geometry or identity, observed exit and lost state.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
