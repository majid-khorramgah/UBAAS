"""Portable acceptance tests for Phase 18.21.3."""
import unittest
from dataclasses import asdict,replace
from src.annotation.lane_preferences import LanePreference,lane_key,decode_preferences,presentation_groups
from src.annotation.recovery_batch import RecoveryCommand,validate_batch
from src.annotation.timeline_batch import preview_batch
from src.annotation.timeline import TimelineSnapshot,TimelineEvent,TimelineOperation
from src.annotation import EventEditTarget,ValidationStatus
from src.analysis.coverage_samples import sample_ranges
from src.annotation.interpolation_gap import max_gap_frames
from src.annotation.subject_attributes import validate_attributes
from src.annotation.overlay_preferences import validate_overlay,FLAGS,BOUNDS
class LayoutTests(unittest.TestCase):
    def test_roundtrip(self):
        p=LanePreference(lane_key("subject",2,"WALK","duration"),True,True)
        self.assertEqual(decode_preferences([asdict(p)]),(p,))
    def test_reorder_hide_and_new_lane(self):
        rows=[("a",1),("b",2),("a",3),("c",4)]
        out=presentation_groups(rows,lambda r:r[0],(LanePreference("b",hidden=True),LanePreference("a",locked=True)))
        self.assertEqual([x[0] for x in out],["a","c"]);self.assertTrue(out[0][2].locked);self.assertEqual(out[0][1],(("a",1),("a",3)));self.assertEqual(len(rows),4)
    def test_invalid_layout(self):
        for value in (None,[{}],[{"key":"a","hidden":1}],[{"key":"a"},{"key":"a"}]):
            with self.subTest(value=value),self.assertRaises(ValueError):decode_preferences(value)
    def test_distinct_keys(self):self.assertNotEqual(lane_key("track",1,"A","point"),lane_key("subject",1,"A","point"))
class BatchTests(unittest.TestCase):
    def setUp(self):
        self.a=TimelineEvent(EventEditTarget(1,2,3,1),2,3,"WALK",ValidationStatus.PENDING,track_id=8)
        self.b=TimelineEvent(EventEditTarget(1,2,4,1),5,7,"WALK",ValidationStatus.PENDING,track_id=9)
        self.snap=TimelineSnapshot(1,2,10,(self.a,self.b))
    def plan(self,ids=(3,4),op=TimelineOperation.MOVE,dt=1,**kwargs):
        return preview_batch(self.snap,ids,op,dt,{8:(0,10),9:(1,9)},actor="tester",reason="reviewed",**kwargs)
    def test_move(self):self.assertEqual([x.new for x in self.plan()],[(3,4),(6,8)])
    def test_resize_end(self):self.assertEqual([x.new for x in self.plan(op=TimelineOperation.RESIZE_END)],[(2,4),(5,8)])
    def test_snap(self):self.assertEqual(self.plan(ids=(3,),dt=.19,fps=10)[0].new,(2.2,3.2))
    def test_invalid_batch_refused(self):
        for kw in (dict(ids=()),dict(ids=(3,3)),dict(dt=3),dict(dt=float("nan")),dict(dt=0)):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.plan(**kw)
    def test_operational_requires_review(self):
        self.snap=replace(self.snap,events=(replace(self.a,operational=True),self.b))
        with self.assertRaises(ValueError):self.plan()
class RecoveryTests(unittest.TestCase):
    def test_distinct_domains(self):
        a=RecoveryCommand("box","undo",4,2,track_id=5);b=RecoveryCommand("behaviour","restore",4,3,target_revision=1)
        self.assertEqual(validate_batch([a,b]),(a,b))
        with self.assertRaises(ValueError):validate_batch([a,a])
    def test_invalid_recovery(self):
        for args in (("bad","undo",1,2),("box","undo",1,2),("trajectory","undo",1,2,1),("behaviour","restore",1,2,None,None,2)):
            with self.subTest(args=args),self.assertRaises(ValueError):RecoveryCommand(*args)
    def test_topology_requires_revision_mapping(self):
        with self.assertRaises(ValueError):RecoveryCommand("topology","undo",1,None)
        self.assertEqual(RecoveryCommand("topology","redo",1,None,topology_revisions=((4,2),(5,3))).entity_id,1)
class EvidenceAndAppearanceTests(unittest.TestCase):
    def test_gaps_preserved(self):
        self.assertEqual(sample_ranges([300,0,100,101,103,103]),((0,0),(100,101),(103,103),(300,300)))
        with self.assertRaises(ValueError):sample_ranges([-1])
    def test_gap_units(self):
        self.assertEqual(max_gap_frames("seconds",20,10,30),300);self.assertEqual(max_gap_frames("frames",30,10,30),30);self.assertIsNone(max_gap_frames("frames",30,10,30,True))
        with self.assertRaises(ValueError):max_gap_frames("seconds",20,.01,10)
    def test_subject_attrs(self):
        self.assertEqual(validate_attributes({"cohort":"A","included":True,"score":1.5,"unknown":None})["score"],1.5)
        for v in ({"nested":{}},{"bad key":0},{"x":float("inf")},{"x":2**54}):
            with self.subTest(v=v),self.assertRaises(ValueError):validate_attributes(v)
    def test_overlay_strict(self):
        data={**{k:True for k in FLAGS},**{k:a for k,(a,b) in BOUNDS.items()},"range":-1,"point_color":"#abcdef"}
        self.assertEqual(validate_overlay(data),data)
        for key,value in (("font",2),("lines","true"),("point_color","red"),("range",False)):
            with self.subTest(key=key),self.assertRaises(ValueError):validate_overlay(dict(data,**{key:value}))
