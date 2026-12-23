# Phase 14.1 — Software verification

Date: 2026-12-23. Local Linux, Python 3.12, real isolated PostgreSQL,
offscreen PySide6. Existing genuine YOLO checkpoint enabled. Existing trusted
pretrained OSNet opt-in not configured in this environment.

| Suite | Passed | Skipped |
| --- | ---: | ---: |
| Phase 13 standalone acceptance | 287 | 0 |
| Phase 14.1 focused contracts | 73 | 0 |
| Full regression | 3747 | 1 |

Complete final regression collected 3748 cases in 112.44 s.
No failures/errors. One existing anyio pytest plugin deprecation warning.
Alembic head 1270a1e00001; no new upgrade operations detected before/after.
The previous local regression before final catalogue refinements passed 3742
with one skip. The final regression above includes the added five cases.
Synthetic example output checked for two suggestions, three retained candidates,
and no training eligibility. No actual behavioural model inference was tested.

Windows baseline supplied by researcher: 3675 passed. Expected collection
with phase 14.1: 3748; target Windows acceptance pending.

Commands:

```powershell
python -m pytest tests/test_behaviour_recognition.py -q
python -m scripts.demo_behaviour_recognition
python -m pytest tests/ -q -rs
python -m alembic check
```

Local software acceptance passed; research validation not assessed.
See phase_13_8_acceptance_local_report.json for the separate phase 13 check.
