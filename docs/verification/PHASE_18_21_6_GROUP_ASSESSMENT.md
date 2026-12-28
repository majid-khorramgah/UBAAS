# All 20 requested correction groups — implementation and remaining acceptance

| Group | Changes in this package | Remaining limits |
|---|---|---|
| 01 Projects | Search details, sort, metadata-bearing deletion receipts | No destructive dependency cascade or hard-delete recovery |
| 02 Videos | Dedicated metadata, description persistence, multi-file import, search/sort, duplicate hash guard | No replacement with different bytes under same research ID; no physical media purge or deleted-record restoration |
| 03 Global recovery | Independent draft undo/redo; configurable commands; retain persisted atomic explicit recovery | No automatic global chronological committed undo/redo |
| 04 Canvas | Explicit direct click-to-load observed box, edits use existing validated source-pixel draft | No generalized one-click destructive edits or automatic saving |
| 05 Multi-view | Same-video linked/frozen independent zoom/pan view | No multi-video time-map or independent decoder per viewport |
| 06 Subjects | Canvas-origin identity-only creation, existing scoped membership and identity history | No hard delete/restore, general annotated merge or split |
| 07 Tracks | Track metadata/capture details and prior safe edits | No arbitrary shrinking recorded capture boundaries, general geometry transfer in split/merge |
| 08 Keyframes | Explicit direct edit and visual before/after geometry comparison, existing interpolation/batch | No dense per-keyframe timeline editor or arbitrary boundary removal |
| 09 Trajectory | Accept point alone as manual verified evidence, no overwrite, existing paired acceptance/drag/path | No automatic rederivation of stored points or inferred entry/exit claims |
| 10 Visualisation | Pending correction labels distinguish drafts from reviewed events | No unified calibrated/predicted-path overlay or all AI states |
| 11 Calibration | Read-only metric report from separately verified calibration and reviewed ground-contact JSON | No graphical calibration point builder or stored metric overlay |
| 12 Ethogram | Atomic bulk deletion of checked, archived, unused definitions | No event-instance custom-field storage/schema workflow; reference guards remain |
| 13 Behaviour | Explicit saved-event interval form-to-timeline handoff; old manual/quick/creation workflows retained | No generalized event delete/restore or fully shared new-event live draft |
| 14 Timeline | Revision-bound cumulative edits, distinct event drafts, Apply selected/all, local undo/redo and discard, solid bars, exact final intervals | Native gestures and DB atomicity still require acceptance; up to 100 events per Apply all; common batch reason/policy |
| 15 Synchronization | Per-video session draft retention, same-scope refresh, explicit two-way time-field handoff, frame scrub and draft label | No automatic full-form field sync, no restart persistence of correction drafts; close warns |
| 16 Validation | Final interval and stale/locked checks; authoritative existing domain validation at Apply | No live exclusivity/observation-gap preflight; invalid operations fail safely |
| 17 History | Actual source-frame visual box revision comparison, catalogue receipt view, existing event/Ethogram history | No universal synchronized multi-revision viewer |
| 18 Quality | Refreshable findings and track/event navigation | Not continuously monitored background dashboard or comprehensive calibrated scientific audit |
| 19 Re-ID | Opt-in real local OSNet adapter for two existing reviewed box crops, model/digest/device checks, cancellable comparison and separate reviewed evidence JSON | No full-gallery ranking, persisted score journal, automatic candidate-to-Subject mapping or real checkpoint certification |
| 20 Performance | Visible-row timeline painting, bounded appearance worker, no automatic model download | No full large-data profiling/virtualization, background video import or native Windows certification |

All groups assessed; **not all requirements are complete**. See the FIX-001–148
matrix for item-level evidence; previous implementation-candidate rows remain
uncertified until validated in the real environment. The original user
requirements text is included for traceability.
