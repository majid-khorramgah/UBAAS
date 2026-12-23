# Batch annotation and editable keyboard shortcuts — Phase 13.4

## Batch research workflow

1. Load a project/video and playhead catalogue. Select an identity explicitly
   (subject, track, or multiple identified subjects) using the existing panel.
2. Select a current behaviour by combo box or a configured shortcut. Fill
   instantaneous/duration timing, segment, researcher, reason, optional notes,
   confidence and required SOCIAL/GROUP evidence.
3. Choose **Add draft to batch**. This changes only the in-memory draft queue.
   An identity, reason, notes, confidence and operational evidence must not
   silently carry to another observation; after enqueue these are cleared.
   The researcher name, selected behaviour and interval are retained for
   efficient entry, with a new explicit identity selection.
4. Select any queued item and **Edit selected** to load its fields. Re-select
   identity in the current playhead catalogue and reselect a current category
   if its definition changed. Replace the draft, or use New event to cancel
   the replacement without deleting the original draft. Remove selected or
   clear unsaved batch explicitly if needed. Reloading the catalogue preserves
   the queue for the same project/video but discards the open form edit.
5. The queue holds at most 100 new observations for one project/video. It
   permits distinct sequential, overlapping, and shared events; exact duplicate
   identity/category/time combinations within the queue are rejected as a
   safeguard. Different observations must have distinguishable event targets
   or intervals. Existing persisted duplicates are handled by review logic.
6. **Save all as pending** creates the batch in one transaction. If any row
   fails, all writes in this batch are rolled back and the row index is shown;
   the draft is retained for correction. After confirmed commit, clear the
   queue. No auto-approval or automatic retry; no durable batch queue or
   idempotency key is provided. If commit outcome is uncertain, check existing
   events before resubmitting. For corrections of already saved events use
   the full event/timeline editor, not this new-observation queue.

## Keyboard shortcuts

Each project's active ethogram specifies an optional configurable single ASCII
letter or digit, case-insensitive. Blank removes a binding, and inactive
categories do not reserve active keys. Duplicate active keys are refused in the
managed ethogram service. Imported conflicting bindings fail closed: the demo
disables shortcut use but permits repairing the editable ethogram.

Click the dedicated shortcut pad to focus it. Letter/digit selects the mapped
versioned behaviour; Enter queues a valid explicitly selected draft. Auto-repeat
is ignored. Text entry elsewhere does not trigger shortcut capture. No shortcut
commits, approves, deletes, or bypasses required metadata/evidence. Global
player shortcuts, key combinations, shortcut preferences beyond the existing
single-key category mapping and accessibility refinements belong to Phase 18.

## Editable ethogram

The **Editable ethogram** tab exposes new behaviour, editable display name,
operational definition, dimension, exclusivity group, colour and shortcut.
Uncheck Active to archive a category (remove from future annotation choice
and shortcut catalogue); check it to reactivate. Historical event snapshots
and IDs remain unchanged. The stable code of an existing definition cannot
be renamed or reused; create a new code and archive the previous category
when changing the actual identity. An activated SOCIAL/GROUP operational
profile cannot be removed or exchanged in place. Such invariants protect
research semantics. Changing versioned category metadata can make an already
queued draft stale: reload and explicitly replace that draft before submitting.

## API and implementation

`BatchDraft` is immutable with `add`, `change`, `remove`, and `clear`
returning new values. `BatchAnnotationService.save(batch)` uses the caller's
transaction with an outer savepoint, the managed video advisory lock and
prelocks tracks, subjects and category rows in sorted ID order, then delegates
every event to the established managed revision writer. No direct writes
bypass annotation rules. The batch limit bounds lock and write work. The
editable ethogram facade provides detached rows, shortcut map and versioned
save command using the existing project-locking service. Ethogram lists
refresh current ORM rows before checking uniqueness.

`BatchEditorPanel` and `EthogramEditorPanel` expose signals and host-controlled
commit/failure updates; the widgets do not persist data. The demo commits only
after explicitly selecting live mode. Saved forms are not a substitute for
researcher identity authentication.

## Run

```powershell
python -m scripts.demo_batch_annotation
```

The synthetic preview allows in-memory ethogram experimentation but never
persists database entries. To use actual data, explicitly provide a valid
existing project and video (example IDs, substitute your own test records):

```powershell
python -m scripts.demo_batch_annotation --project 1 --video 1
```

Live Save definition and Save all as pending commit to configured PostgreSQL.
Use a disposable project for testing. The standalone widget is not the final
full desktop or connected video player. No new dependencies or migrations.
