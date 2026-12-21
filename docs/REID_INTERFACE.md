# Re-ID interface

`ReIDExtractor` is a single-worker abstract adapter. Supply `ModelIdentity` (name, version, fingerprint, dimension) and implement `_extract(crop)` returning one numeric vector. Input is a copied uint8 BGR crop with XYXY bounds and matching original frame metadata. `ObservationKey` scopes tracker IDs to video and session; callers must ensure the actual image belongs to the stated video. Embeddings are normalized immutable tuples. Cosine similarity ranges from -1 to 1, not a calibrated probability. Different model identities cannot be compared.

The interface has no identity assignment, database access, cross-camera matching, or real model. Fingerprint is adapter-supplied and not verified here. Only use authorized research data; avoid retaining unnecessary appearance evidence. Later adapters and review services must validate provenance and require researcher approval before linking subjects.

Run `python -m pytest tests/test_reid_interface.py -q`.
