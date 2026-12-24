"""Dependency-free workspace tests; safe before database isolation."""
from dataclasses import FrozenInstanceError, replace
import unittest

from src.annotation import (
    BehaviourEventDraft, BehaviourEventSnapshot, ValidationStatus, EventKind,
    EthogramDefinition, overlaps, overlap_conflict,
)
from src.annotation.selection import (
    SelectionCatalog, SelectionContext, SubjectChoice, TrackChoice,
)
from src.gui.workspace import (
    VideoScope, WorkingMode, WorkspaceController, WorkspaceError,
    StaleWorkspaceContext,
)


def scope(project_id=1, video_id=2):
    return VideoScope(project_id, video_id, 1920, 1080, 25.0, 100)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.controller = WorkspaceController()

    def opened(self):
        c = self.controller
        c.select_project(1)
        c.complete_video(c.request_video(2), scope())
        return c

    def displayed(self, frame=10):
        c = self.opened()
        c.complete_frame(c.request_frame(frame), frame)
        return c

    def token(self, context):
        subject = SubjectChoice(8, 1, "S08")
        track = TrackChoice(9, 2, "T09", 0, 3, subject)
        return SelectionCatalog(context, (subject,), (track,)).select_track(9)

    def test_initial_state_has_no_implicit_scope_or_selection(self):
        c = self.controller
        self.assertIsNone(c.state.project_id)
        self.assertIsNone(c.state.selection)
        self.assertEqual(c.state.mode, WorkingMode.MANUAL)
        self.assertFalse(c.state.frame_ready)

    def test_invalid_project_does_not_change_state(self):
        for value in (True, 0, -1, 1.5, "1"):
            with self.subTest(value=value):
                before = self.controller.state
                with self.assertRaises(WorkspaceError):
                    self.controller.select_project(value)
                self.assertIs(self.controller.state, before)

    def test_video_requires_project(self):
        with self.assertRaises(WorkspaceError):
            self.controller.request_video(2)

    def test_open_does_not_imply_decoded_frame(self):
        c = self.opened()
        self.assertFalse(c.state.frame_ready)
        with self.assertRaises(WorkspaceError):
            c.capture_context()

    def test_frame_requires_opened_video(self):
        with self.assertRaises(WorkspaceError):
            self.controller.request_frame(0)

    def test_cross_project_video_response_rejected(self):
        c = self.controller
        c.select_project(1)
        ticket = c.request_video(2)
        before = c.state
        with self.assertRaises(WorkspaceError):
            c.complete_video(ticket, scope(3, 2))
        self.assertIs(c.state, before)

    def test_wrong_video_response_rejected(self):
        c = self.controller
        c.select_project(1)
        ticket = c.request_video(2)
        with self.assertRaises(WorkspaceError):
            c.complete_video(ticket, scope(1, 3))

    def test_latest_video_request_wins(self):
        c = self.controller
        c.select_project(1)
        old = c.request_video(2)
        current = c.request_video(3)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_video(old, scope())
        c.complete_video(current, scope(1, 3))
        self.assertEqual(c.state.scope.video_id, 3)

    def test_reopening_same_video_rejects_old_request(self):
        c = self.controller
        c.select_project(1)
        old = c.request_video(2)
        current = c.request_video(2)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_video(old, scope())
        c.complete_video(current, scope())

    def test_close_cancels_pending_video(self):
        c = self.controller
        c.select_project(1)
        old = c.request_video(2)
        c.close_video()
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_video(old, scope())

    def test_failed_open_leaves_project_without_video(self):
        c = self.controller
        c.select_project(1)
        c.fail_video(c.request_video(2))
        self.assertEqual(c.state.project_id, 1)
        self.assertIsNone(c.state.scope)
        self.assertIsNone(c.state.pending_video)

    def test_invalid_scope_metadata(self):
        for fields in (
            {"width": 0}, {"height": True}, {"frame_count": -1},
            {"fps": float("nan")}, {"fps": float("inf")}, {"fps": 0},
            {"fps": 1e-320}, {"fps": True}, {"video_id": "2"},
        ):
            with self.subTest(fields=fields), self.assertRaises(WorkspaceError):
                replace(scope(), **fields)

    def test_zero_based_cfr_bounds(self):
        video = scope()
        self.assertEqual(video.timestamp(0), 0)
        self.assertEqual(video.timestamp(99), 3.96)
        self.assertEqual(video.duration, 4)
        for bad in (-1, 100, True, 1.5, "1"):
            with self.subTest(bad=bad), self.assertRaises(WorkspaceError):
                video.timestamp(bad)

    def test_displayed_frame_has_correct_context(self):
        c = self.displayed()
        self.assertEqual(c.capture_context().annotation_context,
                         SelectionContext(1, 2, 0.4))

    def test_pending_seek_has_no_annotation_context(self):
        c = self.displayed()
        c.request_frame(20)
        self.assertFalse(c.state.frame_ready)
        with self.assertRaises(WorkspaceError):
            c.capture_context()

    def test_latest_frame_wins(self):
        c = self.opened()
        old = c.request_frame(10)
        current = c.request_frame(20)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_frame(old, 10)
        c.complete_frame(current, 20)
        self.assertEqual(c.state.frame_index, 20)

    def test_mismatched_decoded_frame_is_rejected(self):
        c = self.opened()
        ticket = c.request_frame(10)
        with self.assertRaises(WorkspaceError):
            c.complete_frame(ticket, 11)
        self.assertFalse(c.state.frame_ready)

    def test_failed_decode_blocks_selection_until_retry(self):
        c = self.displayed()
        c.fail_frame(c.request_frame(30))
        self.assertFalse(c.state.frame_ready)
        c.complete_frame(c.request_frame(30), 30)
        self.assertTrue(c.state.frame_ready)

    def test_project_change_rejects_old_frame_and_context(self):
        c = self.displayed()
        context = c.capture_context()
        old = c.request_frame(50)
        c.select_project(3)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_frame(old, 50)
        with self.assertRaises(StaleWorkspaceContext):
            c.require_current(context)

    def test_explicit_track_selection_keeps_existing_identity(self):
        c = self.displayed()
        context = c.capture_context()
        token = self.token(context.annotation_context)
        c.apply_selection(context, token)
        self.assertEqual(c.state.selection.track_id, 9)
        self.assertEqual(c.state.selection.subject_id, 8)

    def test_unassigned_track_is_not_an_implicit_subject(self):
        c = self.displayed()
        context = c.capture_context()
        track = TrackChoice(9, 2, "T09", 0, 3)
        token = SelectionCatalog(context.annotation_context, (), (track,)).select_track(9)
        c.apply_selection(context, token)
        self.assertIsNone(c.state.selection.subject_id)

    def test_multi_subject_selection_uses_existing_contract(self):
        c = self.displayed()
        context = c.capture_context()
        subjects = (SubjectChoice(1, 1, "S1"), SubjectChoice(2, 1, "S2"))
        token = SelectionCatalog(context.annotation_context, subjects, ()).select_participants([2, 1])
        c.apply_selection(context, token)
        self.assertEqual(c.state.selection.participant_ids, (1, 2))

    def test_wrong_scope_selection_rejected(self):
        c = self.displayed()
        context = c.capture_context()
        with self.assertRaises(WorkspaceError):
            c.apply_selection(context, self.token(SelectionContext(1, 3, 0.4)))

    def test_wrong_time_selection_rejected(self):
        c = self.displayed()
        context = c.capture_context()
        with self.assertRaises(WorkspaceError):
            c.apply_selection(context, self.token(SelectionContext(1, 2, 0.8)))

    def test_seeking_same_frame_invalidates_old_context(self):
        c = self.displayed()
        old = c.capture_context()
        c.complete_frame(c.request_frame(10), 10)
        with self.assertRaises(StaleWorkspaceContext):
            c.require_current(old)

    def test_mode_change_clears_selection_and_invalidates_dialog(self):
        c = self.displayed()
        context = c.capture_context()
        c.apply_selection(context, self.token(context.annotation_context))
        current = c.capture_context()
        c.set_mode(WorkingMode.SEMI_AUTOMATIC)
        self.assertIsNone(c.state.selection)
        self.assertTrue(c.state.frame_ready)
        with self.assertRaises(StaleWorkspaceContext):
            c.require_current(current)

    def test_mode_change_during_decode_preserves_video_request(self):
        c = self.opened()
        ticket = c.request_frame(10)
        c.set_mode(WorkingMode.AUTOMATIC)
        c.complete_frame(ticket, 10)
        self.assertIs(c.capture_context().mode, WorkingMode.AUTOMATIC)

    def test_mode_is_explicit_and_no_op_on_same_mode(self):
        c = self.displayed()
        before = c.state
        with self.assertRaises(WorkspaceError):
            c.set_mode("automatic")
        self.assertIs(c.set_mode(WorkingMode.MANUAL), before)

    def test_research_refresh_invalidates_old_dialog(self):
        c = self.displayed()
        old = c.capture_context()
        c.invalidate_research_snapshot()
        with self.assertRaises(StaleWorkspaceContext):
            c.require_current(old)

    def test_foreign_controller_context_rejected(self):
        c = self.displayed()
        other = WorkspaceController()
        other.select_project(1)
        other.complete_video(other.request_video(2), scope())
        other.complete_frame(other.request_frame(10), 10)
        with self.assertRaises(StaleWorkspaceContext):
            c.require_current(other.capture_context())

    def test_copied_ticket_is_not_pending_ticket(self):
        c = self.opened()
        ticket = c.request_frame(10)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_frame(replace(ticket), 10)

    def test_replayed_callback_rejected(self):
        c = self.opened()
        ticket = c.request_frame(10)
        c.complete_frame(ticket, 10)
        with self.assertRaises(StaleWorkspaceContext):
            c.complete_frame(ticket, 10)

    def test_old_failure_cannot_cancel_latest_request(self):
        c = self.opened()
        old = c.request_frame(10)
        latest = c.request_frame(15)
        with self.assertRaises(StaleWorkspaceContext):
            c.fail_frame(old)
        self.assertIs(c.state.pending_frame, latest)

    def test_snapshots_immutable(self):
        c = self.displayed()
        with self.assertRaises(FrozenInstanceError):
            c.state.frame_index = 99
        with self.assertRaises(FrozenInstanceError):
            c.state.scope.fps = 60

    def test_close_project_resets_scope_and_selection(self):
        c = self.displayed()
        ctx = c.capture_context()
        c.apply_selection(ctx, self.token(ctx.annotation_context))
        c.select_project(None)
        self.assertIsNone(c.state.project_id)
        self.assertIsNone(c.state.scope)
        self.assertIsNone(c.state.selection)
        self.assertFalse(c.state.frame_ready)

    def test_multiple_behaviours_on_one_track_have_independent_intervals(self):
        c = self.displayed()
        ctx = c.capture_context()
        token = self.token(ctx.annotation_context)
        c.apply_selection(ctx, token)
        fields = dict(subject_id=token.subject_id, track_id=token.track_id)
        sit = BehaviourEventDraft.interval(1, 2, 1, 0, 1, **fields)
        walk = BehaviourEventDraft.interval(1, 2, 2, 1, 3, **fields)
        phone = BehaviourEventDraft.interval(1, 2, 3, 0.5, 2.5, **fields)
        self.assertFalse(overlaps(sit, walk))
        self.assertTrue(overlaps(phone, walk))
        self.assertEqual({e.track_id for e in (sit, walk, phone)}, {9})

    def test_ethogram_conflicts_not_global(self):
        sit = EthogramDefinition("SIT", "Sitting", "Seated", "POSTURE", "POSTURE")
        walk = EthogramDefinition("WALK", "Walking", "Walking", "POSTURE", "POSTURE")
        phone = EthogramDefinition("PHONE", "Phone", "Phone use", "OBJECT_USE")
        self.assertTrue(overlap_conflict(sit, walk))
        self.assertFalse(overlap_conflict(walk, phone))

    def test_point_behaviour_and_duration_can_overlap(self):
        point = BehaviourEventDraft.instantaneous(1, 2, 1, 1, track_id=9)
        duration = BehaviourEventDraft.interval(1, 2, 2, 0, 2, track_id=9)
        self.assertIs(point.kind, EventKind.INSTANTANEOUS)
        self.assertIs(duration.kind, EventKind.DURATION)
        self.assertTrue(overlaps(point, duration))

    def test_mode_never_approves_an_event(self):
        c = self.displayed()
        c.set_mode(WorkingMode.AUTOMATIC)
        draft = BehaviourEventDraft.interval(1, 2, 1, 0, 1, track_id=9)
        pending = BehaviourEventSnapshot(1, draft, ValidationStatus.PENDING)
        self.assertFalse(pending.eligible_for_training)


if __name__ == "__main__":
    unittest.main()
