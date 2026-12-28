"""Portable acceptance of revision-bound multi-gesture drafts."""
import unittest
from dataclasses import replace
from src.annotation.timeline import TimelineEvent, TimelineSnapshot, TimelineOperation as Op, TimelineSegmentPolicy
from src.annotation.domain import ValidationStatus
from src.annotation.event_editing import EventEditTarget
from src.annotation.timeline_drafts import DraftLedger, FinalIntervalEdit, validate_final


def event(eid=1, start=10, end=20, track=3, operational=False):
    return TimelineEvent(EventEditTarget(1,2,eid,1),start,end,"WALK",ValidationStatus.PENDING,
                         track_id=track,operational=operational)


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.e=event()
        self.ledger=DraftLedger()
        self.bounds={3:(0,100)}
    def gesture(self,op,t,e=None):
        return self.ledger.gesture(e or self.e,op,t,100,bounds=(0,100),fps=10)
    def requests(self,events,ids,**kw):
        return self.ledger.requests(TimelineSnapshot(1,2,100,tuple(events)),ids,"R","Reviewed",
                                    TimelineSegmentPolicy.KEEP,kw.get("evidence",False),self.bounds,kw.get("locked",()))
    def test_exact_requested_sequence(self):
        for op,t in ((Op.RESIZE_START,12),(Op.RESIZE_END,25),(Op.MOVE,15),(Op.RESIZE_START,14)):
            self.gesture(op,t)
        self.assertEqual((self.ledger.items[1].start,self.ledger.items[1].end),(14,28))
        r,=self.requests([self.e],[1])
        self.assertIsInstance(r,FinalIntervalEdit)
        self.assertEqual((r.final_start,r.final_end,r.target.expected_revision),(14,28,1))
        self.assertEqual((self.e.start,self.e.end),(10,20))
    def test_fifty_gestures_and_three_events(self):
        phone=event(2,30,40);talk=event(3,60,70)
        for i in range(50):
            self.gesture(Op.MOVE,11+i/10)
            self.gesture(Op.RESIZE_END,41+i/10,phone)
            self.gesture(Op.RESIZE_START,59-i/10,talk)
        results=self.requests([self.e,phone,talk],[1,2,3])
        self.assertEqual(len(results),3)
        for result,expected in zip(results,[(15.9,25.9),(30,45.9),(54.1,70)]):
            self.assertAlmostEqual(result.final_start,expected[0])
            self.assertAlmostEqual(result.final_end,expected[1])
    def test_invalid_leaves_previous_draft(self):
        self.gesture(Op.RESIZE_START,12)
        with self.assertRaises(ValueError):self.gesture(Op.RESIZE_END,11)
        self.assertEqual(self.ledger.items[1].start,12)
        self.assertEqual(self.ledger.items[1].end,20)
    def test_undo_redo_and_return_to_original(self):
        self.gesture(Op.RESIZE_START,12);self.gesture(Op.RESIZE_END,25)
        self.assertTrue(self.ledger.undo());self.assertEqual(self.ledger.items[1].end,20)
        self.assertTrue(self.ledger.redo());self.assertEqual(self.ledger.items[1].end,25)
        self.ledger.stage(self.e,10,20,100);self.assertFalse(self.ledger.items)
        self.ledger.undo();self.assertEqual(self.ledger.items[1].end,25)
    def test_selected_commit_does_not_clear_other(self):
        other=event(2,30,40)
        self.gesture(Op.MOVE,11);self.gesture(Op.MOVE,31,other)
        self.ledger.committed([1]);self.assertEqual(set(self.ledger.items),{2})
        self.ledger.undo();self.assertFalse(self.ledger.items)
        self.ledger.undo();self.assertFalse(self.ledger.items)
    def test_stale_and_locked(self):
        self.gesture(Op.MOVE,12)
        stale=replace(self.e,target=EventEditTarget(1,2,1,2))
        with self.assertRaisesRegex(ValueError,"changed"):self.requests([stale],[1])
        with self.assertRaisesRegex(ValueError,"locked"):self.requests([self.e],[1],locked=(1,))
        self.assertEqual(self.ledger.effective(stale),stale)
    def test_evidence_and_kind(self):
        e=event(1,10,20,operational=True)
        self.gesture(Op.MOVE,12,e)
        with self.assertRaisesRegex(ValueError,"Reconfirm"):self.requests([e],[1])
        self.assertTrue(self.requests([e],[1],evidence=True)[0].evidence_reconfirmed)
        with self.assertRaises(ValueError):validate_final(e,3,3,100)
        point=event(2,5,5)
        with self.assertRaises(ValueError):validate_final(point,5,6,100)
        self.assertEqual(validate_final(point,6,6,100),(6,6))
    def test_scope_and_no_change(self):
        with self.assertRaises(ValueError):validate_final(self.e,10,20,100)
        with self.assertRaises(ValueError):validate_final(self.e,5,110,100)
        with self.assertRaises(ValueError):validate_final(self.e,5,25,100,(10,30))
        self.gesture(Op.MOVE,12)
        with self.assertRaises(ValueError):self.requests([replace(self.e,target=EventEditTarget(1,3,1,1))],[1])


if __name__=="__main__":unittest.main()
