# Phase 14.2 — Software verification

Date: 2026-12-23. Local Linux, Python 3.12, isolated PostgreSQL,
offscreen PySide6. Genuine YOLO detection checkpoint enabled.
Existing trusted pretrained OSNet opt-in not configured in this environment.

| Suite | Passed | Skipped |
| --- | ---: | ---: |
| Phase 14.2 new cases (included in combined run) | 44 | 0 |
| Phase 14.1 and 14.2 combined | 117 | 0 |
| Full regression | 3791 | 1 |

Full suite collected 3792 cases in 102.10 s. No failures or errors.
One existing anyio pytest plugin deprecation warning. The combined focused
suite completed in 1.83 s. Alembic head 1270a1e00001, no new upgrade operations
detected before/after. No new dependencies or migrations.

Synthetic demonstration decoded a temporary 6-frame AVI, extracted 11 RGB
target crops, 5 union-context crops and scripted pose observations; one
explicit missing-box gap. Retained RGB: 36,768 bytes. A separate smoke check
passed the extracted RecognitionWindow through a scripted Phase 14.1
multi-target recognizer requiring RGB, pose and context, with five jointly
observed frames. No automatic training eligibility. These are software
checks using synthetic evidence; real pose weights and classification
accuracy have not been evaluated.

Researcher-reported Windows Phase 14.1 regression: 3748 passed in 394.90 s.
Expected Windows collection after Phase 14.2: 3792.
Windows acceptance pending. Use the existing trusted checkpoint environment
variables to run opted-in integration tests.

```powershell
python -m pytest tests/test_behaviour_clip_extraction.py -q
python -m pytest tests/test_behaviour_clip_extraction.py tests/test_behaviour_recognition.py -q
python -m scripts.demo_behaviour_clip
python -m pytest tests/ -q -rs
python -m alembic check
```

Local software acceptance passed; research validation not assessed.
