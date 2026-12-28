"""Portable acceptance tests for the cumulative correction package."""
import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
from src.annotation import EthogramDefinition
from src.annotation.selection import SelectionContext, SelectionMode, SubjectChoice, TrackChoice, SelectionToken
from src.annotation.event_editing import EventCategoryChoice
from src.annotation.duration_draft import DurationDraft
from src.annotation.ethogram_extensions import ordered_definitions, validate_hierarchy, validate_kind
from src.annotation.ethogram_exchange import read_file, write_file
from src.analysis.observed_presence import summarize_presence

class DraftTests(unittest.TestCase):
    def setUp(self):
        self.subject=SubjectChoice(10,1,"P01")
        self.category=EventCategoryChoice(20,1,"WALK","Walk")
        self.token=SelectionToken(SelectionContext(1,2,1.0),SelectionMode.SUBJECT,(self.subject,))
        self.d=DurationDraft(self.token,self.category,1.0,"researcher")
    def test_roundtrip(self):
        self.assertEqual(DurationDraft.decode(self.d.encode()),self.d)
    def test_track_roundtrip(self):
        t=replace(self.token,mode=SelectionMode.TRACK,track=TrackChoice(2,1,"T",0,10,self.subject))
        d=replace(self.d,selection=t);self.assertEqual(DurationDraft.decode(d.encode()),d)
    def test_participant_roundtrip(self):
        t=replace(self.token,mode=SelectionMode.PARTICIPANTS,subjects=(SubjectChoice(11,1,"P02"),self.subject))
        d=replace(self.d,selection=t);self.assertEqual(DurationDraft.decode(d.encode()),d)
    def test_same_identity_later_frame(self):
        t=replace(self.token,context=SelectionContext(1,2,3))
        self.assertEqual(self.d.finish(t,self.category,3,"researcher"),(1,3))
    def test_refuse_different_video(self):
        t=replace(self.token,context=SelectionContext(1,3,3))
        with self.assertRaises(ValueError):self.d.finish(t,self.category,3,"researcher")
    def test_refuse_stale_definition(self):
        with self.assertRaises(ValueError):self.d.finish(self.token,replace(self.category,definition_version=2),3,"researcher")
    def test_refuse_stale_subject(self):
        with self.assertRaises(ValueError):self.d.finish(replace(self.token,subjects=(replace(self.subject,revision=2),)),self.category,3,"researcher")
    def test_refuse_other_researcher(self):
        with self.assertRaises(ValueError):self.d.finish(self.token,self.category,3,"other")
    def test_refuse_equal_end(self):
        with self.assertRaises(ValueError):self.d.finish(self.token,self.category,1,"researcher")
    def test_draft_identity_independent_of_timestamp(self):
        d=replace(self.d,start=2,selection=replace(self.token,context=SelectionContext(1,2,2)))
        self.assertEqual(d.draft_id,self.d.draft_id)
        self.assertNotEqual(replace(d,actor="another").draft_id,d.draft_id)

class DefinitionTests(unittest.TestCase):
    def test_parent_first(self):
        a=EthogramDefinition("A","A","A","ACT")
        b=EthogramDefinition("B","B","B","ACT",parent_code="A")
        self.assertEqual(ordered_definitions((b,a),{}),[a,b])
    def test_cycle(self):
        with self.assertRaises(ValueError):validate_hierarchy({"A":"B","B":"A"})
    def test_missing_parent(self):
        with self.assertRaises(ValueError):validate_hierarchy({"A":"B"})
    def test_wrong_kind(self):
        with self.assertRaises(ValueError):validate_kind("point",0,1)
        with self.assertRaises(ValueError):validate_kind("state",1,1)
        validate_kind("any",1,1);validate_kind("state",1,2);validate_kind("point",1,1)
    def test_duplicate_shortcut(self):
        with self.assertRaises(ValueError):EthogramDefinition("A","A","A","ACT",shortcut="A",alternate_shortcuts=["a"])
    def test_typed_fields(self):
        with self.assertRaises(ValueError):EthogramDefinition("A","A","A","ACT",custom_fields={"x":{"type":"number","value":True}})
        with self.assertRaises(ValueError):EthogramDefinition("A","A","A","ACT",custom_fields={"x":{"type":"number","value":float("inf")}})
    def test_rich_roundtrip(self):
        root=EthogramDefinition("ROOT","Movement","Observed movements","ACT",event_kind="any")
        children=tuple(EthogramDefinition(f"B{i}",f"Behaviour {i}","Observed event","ACT",parent_code="ROOT",
            event_kind="point" if i%2 else "state",alternate_shortcuts=["X","Y"] if i==0 else [],
            custom_fields={"value":{"type":"integer","value":i},"note":{"type":"text","value":"research"},"visible":{"type":"boolean","value":True}})
            for i in range(10))
        specs=(root,*children)
        with TemporaryDirectory() as d:
            for ext in (".csv",".xlsx",".json"):
                with self.subTest(ext=ext):
                    p=Path(d)/("ethogram"+ext);write_file(p,specs)
                    self.assertEqual(tuple(r.spec for r in read_file(p)),specs)

class PresenceTests(unittest.TestCase):
    def test_union_subject_frames_and_no_fill_gaps(self):
        r=summarize_presence([(1,10),(2,10),(3,None),(4,11)],[(1,0),(1,100),(2,100),(2,200),(3,20),(3,21)],10)
        self.assertEqual((r.unique_subjects,r.tracks,r.unassigned_tracks,r.identities_with_observations),(2,4,1,2))
        self.assertAlmostEqual(r.observed_subject_seconds,.3)
        self.assertAlmostEqual(r.unassigned_track_seconds,.2)
    def test_empty(self):
        self.assertEqual(summarize_presence([],[],25).observed_subject_seconds,0)
    def test_invalid_fps(self):
        for fps in (0,-1,float("nan"),True):
            with self.assertRaises(ValueError):summarize_presence([],[],fps)
    def test_invalid_observation(self):
        with self.assertRaises(ValueError):summarize_presence([(1,1)],[(2,0)],10)

if __name__=="__main__":unittest.main()
