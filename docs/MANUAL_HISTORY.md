# Manual behaviour history (13.7)

The history panel displays recorded decisions and field differences. Recovery is an explicit new pending revision using the existing 12.7 restore contract and current catalogue validation. Historical snapshots remain unchanged; the preview is a historical comparison, not a guarantee of identical restored catalogue metadata. No approval is restored. The caller owns commit/rollback. Undo is limited to the latest content correction; redo reverses the immediately preceding recovery, not a global undo stack. Any intervening edit or review invalidates redo. Creation is not undone by deletion. Legacy unmanaged events must be adopted separately. The live demo requires project/video/event IDs. No schema or dependency changes.

Run `python -m pytest tests/test_manual_history.py tests/test_manual_review.py -q` and the existing behaviour revision integration suite. Qt runtime and PostgreSQL integration remain to be verified on the target machine.
