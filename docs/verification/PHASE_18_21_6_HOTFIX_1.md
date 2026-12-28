# Phase 18.21.6 Hotfix 1 — Native workspace ergonomics

## Baseline acceptance reported by the researcher

- Phase 18.21.6: 15 dedicated tests passed; full suite 4512 passed,
  1 skipped (Windows symlink unavailable), 92 subtests passed.
- Native timeline acceptance: all 29 reported checks passed. Project and
  video metadata were also reported satisfactory.
- This increment is a targeted UX change, not completion of the remaining
  FIX-001–148 backlog. The previous correction matrix still applies.

## Changes

- Timeline filters, sliders, selected-event controls and action buttons use
  compact wrapping rows. On a wide dock, Operation, Target time, Segment,
  Researcher and Reason occupy one horizontal row. At smaller widths groups
  wrap, rather than clipping or requiring five full-width lines. Existing
  draft state, commands and confirmation checks are unchanged.
- Proposal action toolbar has a dedicated **Drag** handle. Move it away
  from the proposed rectangle. It stays at the chosen viewport position
  during box edits, zoom and pan; double-click the handle to restore
  automatic least-overlap placement. The buttons still act on the current
  frame-bound proposal, not on the toolbar's position.
- In draw/edit mode, drag the rectangle body, any of four edges, or a corner
  to adjust the actual draft in original source pixels. The cursor indicates
  the action. Size/position are constrained to the image; no click jump.
- Accept and Accept & next immediately save the verified geometry (and
  optional derived centre). An automatic factual audit reason records
  whether the researcher accepted the unchanged or adjusted proposal.
  Point-only acceptance still requires explicit coordinate confirmation;
  checked batch acceptance still requires explicit selection and acceptance.
  Neither asks for an additional free-text reason. Reviewer, frame,
  revisions, atomicity and domain/service checks remain enforced.
- Destructive operations and explicit revision operations retain their
  original reason/confirmation rules, as do event validation workflows.
- No migration, dependency or model changes.

## Checks in the build environment

- 102 portable tests passed (95 existing plus 7 new).
- Compilation and installer hash checks passed.
- Qt/PostgreSQL are not installed in the build environment. The five new
  native integration tests are provided, not claimed executed here.

## Windows isolated test commands

```powershell
Remove-Item Env:UBAAS_TEST_MODE -ErrorAction SilentlyContinue
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest tests/test_phase18_21_6_hotfix1_pure.py tests/test_phase18_21_6_hotfix1_integration.py tests/test_phase18_21_6_integration.py -q -rs -W error::FutureWarning
python -m pytest tests/ -q -rs -W error::FutureWarning
```

Use the already configured dedicated test DB/storage/model variables.
No Alembic upgrade is required for this hotfix.

## Native manual acceptance

1. Maximize the window, select a saved event. Verify the five fields appear
   on one row and the timeline has more vertical canvas space.
2. Narrow and widen the dock. Verify fields wrap, remain visible, keep their
   values, and all Apply/Undo/Redo actions still work.
3. Preview an interior geometry gap. Drag the toolbar by Drag away from the
   person. Move the rectangle, resize each edge and corner, zoom and pan;
   confirm the toolbar stays in place. Double-click Drag to reset placement.
4. Accept directly, then accept the next frame with Accept & next. No
   reason dialog should appear. Verify the exact adjusted box and optional
   centre have persisted and history records acceptance by the researcher.
5. Reject a proposal; verify no geometry is written. Verify point-only
   coordinate confirmation and checked batch review; ensure no reason
   dialog appears after explicit acceptance.
6. Confirm deletion and other explicit revision actions retain their
   existing protections.
