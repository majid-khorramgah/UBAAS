# Phase 10.5 — Research bounding boxes

`BoundingBoxService(session_factory)` provides create, change (correct/delete/restore), list_boxes and history. Every write requires confirmed=True, reviewer_id and reason. Change requires expected_revision. Track rows are locked first and their revision advances on every geometry write. Coordinates are original-image XYXY, with right/bottom edges allowed at width/height. Frame indices are zero-based; timestamp is frame/fps, assuming constant frame rate. Variable frame rate is not supported by this interface. The source video is not decoded to verify frame existence. No raw detector or tracker records are changed. One box per Track/frame, including logically deleted records. History records each resulting geometry and state. Reviewer IDs are pseudonyms, not authenticated accounts.

Track interval edits cannot exclude any saved box. Split/merge is conservatively blocked for Tracks with any research box, including deleted boxes; geometry transfer is not implemented. Existing Track archive retains geometry. GUI, source proposal linkage and general undo/redo are deferred. Direct database writes bypass service-level scope and geometry checks.

Upgrade to 1050a1e00001 after backup. Downgrade destroys research geometry and history. No new dependencies.
