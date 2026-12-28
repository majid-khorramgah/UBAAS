# Phase 18.21.6 Hotfix 2 — Adaptive docked research workspace

Base: user-supplied Git archive b08c4b250a30d3a0295a05b77f31a163c748a9a0
(Phase 18.21.6 Hotfix 1). Existing research features and data contracts remain
unchanged. No migration, model download, database cleanup or dependency change.
The Alembic head remains 18216a1e0001.

## Root cause and changes

The previous dock contents exposed their combined widget minimum size to
QMainWindow. The long single-row playback strip also constrained central
width. This made dock separators effectively immovable in a dense workspace.

- Every registered dock uses a common resizable scroll host, including future
  panels. Existing scroll hosts are reused. The small viewport minimum
  (126 × 74 logical pixels) is independent of content; Qt may require a larger
  native title/tab minimum. Oversize controls remain accessible by scrolling.
- Native left/right/bottom/top separators are visible and highlight on hover.
  Docks can move, float, split, tabify, hide and reopen via View. The bottom
  and top areas span the window. An alternative is **View > Resize dock
  panel…**, selecting a visible dock, width/height and desired logical pixels.
  Qt allocates space within all minimums; the number is a request, not a
  guarantee or independent fixed width for each member of a tab group.
- Default sizing is applied once at first show or explicit layout reset.
  Persisted state and workspace profiles retain their existing schema.
  Reset restores original docking topology and adaptive default sizes,
  without resizing the outer window or touching research data.
- The video canvas uses aspect-preserving fit when the dock area or window
  size changes. Manual zoom retains its scale and scene center as far as
  scrollbar extents permit. **View > Fit video (Ctrl+0)** returns to automatic
  fitting. The linked/frozen frame view follows the same contract; crop
  display is proportionally scaled.
- Playback buttons, common catalogue/editor button groups and the annotation
  quick palette wrap on narrow widths. Form labels wrap and combo boxes
  no longer expand for unusually long data labels. Scroll horizontally or
  vertically where needed rather than clipping controls.
- No dock layout operation seeks, reloads, changes scope, commits drafts,
  stops playback or reconstructs the feature widgets. Mouse coordinates
  remain source-image coordinates. Hotfix 1 geometry review is preserved.

## Automated acceptance

Run in the existing isolated test environment (no production DB use):

```powershell
Remove-Item Env:UBAAS_TEST_MODE -ErrorAction SilentlyContinue
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest tests/test_phase18_21_6_hotfix2_pure.py tests/test_phase18_21_6_hotfix2_integration.py -q -rs -W error::FutureWarning
python -m pytest tests/ -q -rs -W error::FutureWarning
```

Actual local verification: 105 portable unittest cases (all cumulative
phase 18.21 pure suites plus the new tests), compileall and a Qt5 compatibility
smoke of the actual new dock/image/compact primitives passed. The smoke used
PyQt5 on Linux through a temporary import adapter; it verified native
mouse splitter drags in all three orientations/positions, automatic fitting,
manual zoom and center retention, scrolling, hiding/reopening, floating and
state restore. It is not proof of PySide6 or Windows behavior. See
`phase_18_21_6_hotfix_2_portable_test_log.txt`.
The eight new native PySide6 integration tests and full regression were not
executed here because the necessary PySide6/pytest/SQLAlchemy/OpenCV runtime is
unavailable in this execution environment. Run them on the workstation.

## Windows graphical acceptance checklist

Use a real imported test video in the dedicated test database, not production
data. Set the Qt platform to windows in the GUI session; start desktop normally.

1. Launch the normal desktop; title, menus and toolbar are intact.
2. Hover the left separator; cursor indicates horizontal resizing.
3. Drag left separator toward center; left dock grows and video gets smaller.
4. Drag back; left dock shrinks and video grows.
5. Repeat for right dock in both directions.
6. Hover bottom timeline separator; cursor indicates vertical resizing.
7. Drag up and down; timeline height and video height respond.
8. With both sides and bottom resized, source image aspect ratio remains true.
9. Switch from fit to wheel zoom; drag to pan; resize a dock and verify scale
   and view center persist within scrollbar limits.
10. Ctrl+0 restores dynamic fit; maximize/restore window and check proportional
    fitting.
11. Shrink the timeline and check its controls remain reachable by scrolling;
    open it wide and confirm controls occupy compact rows.
12. Shrink Projects/Videos/Subjects/Tracks, keyframes, Ethogram and annotation
    docks; use scrollbars and check all fields and buttons remain reachable.
13. Enlarge docks again; text and controls reflow without losing input.
14. Move a dock to another allowed area; split and tabify it using native Qt.
15. Float a dock, resize its separate window, and redock it.
16. Close a dock; reopen from View.
17. Use View > Resize dock panel… as a numeric alternative to dragging.
18. Start video playback, resize docks, and verify playback continues.
19. Pause video, draw an unsaved box; resize docks and verify original geometry
    and draft remain intact. Check a geometry proposal toolbar is repositioned
    and remains usable.
20. Stage several timeline edits without Apply; resize/float/redock and confirm
    the staged final intervals survive. Apply only when intended.
21. Save workspace profile, close/reopen application, load profile and verify
    panel positions and sizes are restored within available screen geometry.
22. Reset workspace layout and verify default positions/sizes return without
    changing the frame, timeline drafts, or saved observations.

Actual Windows acceptance remains pending. Keep the prior Hotfix 1 commit
as the rollback point. Existing scientific validation, backlog and Phase
18.22–18.39 work are outside this hotfix.
