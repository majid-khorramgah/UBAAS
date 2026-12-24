# Phase 18.5 — Video Import and Media Management

## Implemented

Real OpenCV media import, scoped video catalogue, byte SHA256 identity, non-destructive archive/restore and managed-storage relink of identical content. Existing missing legacy videos without verifiable bytes cannot be relinked automatically. Migration 1850a1e00001.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_media.py tests/test_phase18_projects.py -q
```

Result:

```text
6 passed, including generated AVI decoding/metadata, SHA256, scoped PostgreSQL writes and project GUI.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
