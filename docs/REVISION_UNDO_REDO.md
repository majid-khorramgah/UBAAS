# Phase 10.7 — Bounding box revision undo/redo (partial scope)
RevisionService.apply accepts undo or redo, expected box revision and explicit researcher approval. Each action appends a compensating journal entry and advances the Track revision in the same transaction. Undo creation logically deactivates the box; redo restores it. A new ordinary edit clears the redo branch. History is replayed per box, not globally. Raw observations are untouched. Downgrade refuses to discard undo/redo records.

Track state, subject assignment, lifecycle and split/merge undo are not implemented. Existing CFR and split/merge limitations remain. No new dependencies.
