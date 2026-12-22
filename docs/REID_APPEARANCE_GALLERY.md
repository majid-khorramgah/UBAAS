# Track Appearance Gallery

`AppearanceGallery(model, capacity=20, max_tracks=10000)` accepts immutable appearance evidence from phase 9.3. `add_frame(result)` consumes only embeddings, not skipped observations. Track keys scope tracker IDs by video and tracking session. Each gallery accepts exactly one model identity including fingerprint and dimension.

Latest N samples are retained in chronological order. Identical retained observations are idempotent; conflicting frames, nonmonotonic timestamps, and replays of evicted older frames are rejected. Batch insertion is atomic. The track limit rejects new tracks rather than silently deleting evidence. `samples(key)` returns an immutable tuple; `remove(key)` and `clear()` explicitly release stored evidence.

Defaults are engineering choices, not validated research thresholds. This is an in-memory, single-threaded component; it does not persist data, select diverse views, match identities, or modify subject IDs. Removing a track resets its history. Future matching must remain researcher-reviewed.
