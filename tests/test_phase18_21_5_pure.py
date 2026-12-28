"""Portable acceptance tests for new contracts; no DB, Qt or model runtime."""
import copy,json,tempfile,unittest
from dataclasses import replace
from pathlib import Path
from src.annotation import EthogramDefinition,EventEditTarget,TimelineEvent,ValidationStatus
from src.annotation.ethogram_templates import make_template,verify_template,preview_import,bulk_patch
from src.annotation.ethogram_exchange import read_file
from src.annotation.shortcut_conflicts import conflicts,check_bindings
from src.annotation.creation_lanes import LaneSpec,decode_lanes,encode_lanes
from src.annotation.event_partition import merge_interval
from src.annotation.time_display import frame_time,nearest_observed_frame
from src.annotation.point_placement import proposed_point

def definition(code,**kwargs):return EthogramDefinition(code,code,"Observed "+code,"ACTIVITY",**kwargs)
def event(eid,a,b,**kwargs):return TimelineEvent(EventEditTarget(1,2,eid,1),a,b,"WALK",ValidationStatus.PENDING,subject_id=3,**kwargs)

class Templates(unittest.TestCase):
    def test_roundtrip(self):
        rows=[definition("PARENT"),definition("CHILD",parent_code="PARENT",shortcut="C")]
        obj=make_template("Study",1,rows)
        self.assertEqual(verify_template(obj),tuple(sorted(rows,key=lambda x:x.code)))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"template.json";p.write_text(json.dumps(obj))
            self.assertEqual(tuple(r.spec for r in read_file(p)),verify_template(obj))
    def test_version_lineage(self):
        first=make_template("Study",1,[definition("A")])
        second=make_template("Study",2,[definition("A",color="#112233")],previous_sha256=first["sha256"])
        self.assertEqual(second["previous_sha256"],first["sha256"]);self.assertNotEqual(first["sha256"],second["sha256"])
        with self.assertRaises(ValueError):make_template("Study",2,[])
    def test_checksum(self):
        obj=make_template("Study",1,[definition("A")]);bad=copy.deepcopy(obj);bad["definitions"][0]["name"]="Altered"
        with self.assertRaisesRegex(ValueError,"checksum"):verify_template(bad)
    def test_parent_missing(self):
        with self.assertRaises(ValueError):make_template("Study",1,[definition("A",parent_code="B")])
    def test_cross_row_conflict(self):
        with self.assertRaisesRegex(ValueError,"shortcut conflict"):preview_import([], [definition("A",shortcut="K"),definition("B",alternate_shortcuts=["K"])],"reject")
    def test_current_conflict(self):
        with self.assertRaises(ValueError):preview_import([definition("A",shortcut="K")],[definition("B",shortcut="K")],"update")
    def test_parent_order(self):
        root=definition("ROOT");leaf=definition("LEAF",parent_code="ROOT")
        self.assertEqual(preview_import([], [leaf,root],"reject"),((root,leaf),0))
    def test_policy(self):
        a=definition("A");b=definition("B")
        self.assertEqual(preview_import([a],[a,b],"skip"),((b,),1))
        with self.assertRaises(ValueError):preview_import([a],[a,b],"reject")
    def test_key_swap_rejected(self):
        a,b=definition("A",shortcut="A"),definition("B",shortcut="B")
        with self.assertRaisesRegex(ValueError,"staged key"):preview_import([a,b],[replace(a,shortcut="B"),replace(b,shortcut="A")],"update")
    def test_bulk_metadata(self):
        a=definition("A",shortcut="A")
        b,=bulk_patch([a],{"color":"#113355","event_kind":"point"})
        self.assertEqual((b.code,b.shortcut,b.color,b.event_kind),("A","A","#113355","point"))
        with self.assertRaises(ValueError):bulk_patch([a],{"code":"B"})

class Keyboard(unittest.TestCase):
    def test_prefix(self):
        self.assertTrue(conflicts((1,),(1,2)));self.assertFalse(conflicts((1,2),(1,3)))
    def test_conflict(self):
        with self.assertRaisesRegex(ValueError,"prefix"):check_bindings([("First",(1,2)),("Second",(1,))])
        check_bindings([("First",(1,2)),("Second",(1,3)),("Third",(4,))])

class LanePreferences(unittest.TestCase):
    def test_roundtrip(self):
        lane=LaneSpec(9,None,3,7,2,"duration")
        self.assertEqual(decode_lanes(json.loads(json.dumps(encode_lanes([lane])))),(lane,))
    def test_reject(self):
        with self.assertRaises(ValueError):LaneSpec(1,2,None,3,1,"duration")
        with self.assertRaises(ValueError):LaneSpec(None,True,None,3,1,"duration")
        with self.assertRaises(ValueError):LaneSpec(None,1,3,3,1,"duration")
        d=encode_lanes([LaneSpec(None,1,None,3,1,"instantaneous")])
        with self.assertRaises(ValueError):decode_lanes(d+d)

class TimelineAndGeometry(unittest.TestCase):
    def test_touching(self):
        self.assertEqual(merge_interval(event(1,1,2),event(2,2,4)),(1,4))
    def test_overlap(self):
        self.assertEqual(merge_interval(event(1,2,4),event(2,1,3)),(1,4))
    def test_merge_rejects(self):
        a=event(1,1,2)
        for b in (event(2,3,4),event(2,2,2),replace(event(2,1,4),subject_id=5),replace(event(2,1,4),status=ValidationStatus.APPROVED),a):
            with self.subTest(b=b):
                with self.assertRaises(ValueError):merge_interval(a,b)
    def test_frame(self):
        self.assertEqual(frame_time(1,29.97,10),1/29.97)
        for f in (-1,10,True,1.2):
            with self.assertRaises(ValueError):frame_time(f,30,10)
    def test_observed_ranges(self):
        self.assertEqual(nearest_observed_frame(15,[(5,10),(20,24)]),10)
        self.assertEqual(nearest_observed_frame(17,[(5,10),(20,24)]),20)
        self.assertEqual(nearest_observed_frame(6,[(5,10)]),6)
        with self.assertRaises(ValueError):nearest_observed_frame(6,[])
    def test_point_placement(self):
        self.assertEqual(proposed_point((1,3,5,9),"centre"),(3,6))
        self.assertEqual(proposed_point((1,3,5,9),"bottom"),(3,9))
        with self.assertRaises(ValueError):proposed_point((1,3,1,9),"centre")

if __name__=="__main__":unittest.main()
