"""Portable regression tests: all use temporary files, never database or media."""
import csv
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from src.annotation import EthogramDefinition,EventEditTarget,ValidationStatus
from src.annotation.ethogram_exchange import read_file,write_file,file_headers,validate_mapping
from src.annotation.ethogram_browse import browse_definitions
from src.annotation.subject_attributes import patch_attributes
from src.analysis.quality_filters import filter_findings,export_findings,adjacent_review_id
from src.annotation.timeline import TimelineEvent
from src.annotation.event_partition import split_interval
from src.annotation.time_display import format_time

class TestExchange(unittest.TestCase):
    def test_external_csv_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.csv"
            p.write_text("ID,Label,Meaning,Domain,Ignore me\nWALK,Walking,Observed steps,ACTIVITY,not imported\nBAD,,missing,ACTIVITY,x\n",encoding="utf-8")
            headers=file_headers(p)
            mapping=dict(zip(headers,("code","name","definition","dimension",None)))
            rows=read_file(p,mapping=mapping)
            self.assertEqual(rows[0].spec.code,"WALK");self.assertIsNotNone(rows[1].error)
            self.assertEqual(rows[1].number,3)
            with self.assertRaises(ValueError):read_file(p)
    def test_excel_mapping_preserves_rows_and_blocks_formulas(self):
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.xlsx"
            w=Workbook();s=w.active;s.append(["ID","Label","Meaning","Domain"])
            s.append(["WALK","Walking","Observed steps","ACTIVITY"]);s.append([None]*4)
            s.append(["RUN","Running","=1+1","ACTIVITY"]);w.save(p);w.close()
            rows=read_file(p,mapping=dict(zip(file_headers(p),("code","name","definition","dimension"))))
            self.assertEqual(rows[0].spec.code,"WALK");self.assertIsNotNone(rows[1].error);self.assertEqual(rows[2].number,4);self.assertIsNotNone(rows[2].error)
    def test_mapping_refuses_missing_duplicate_or_unknown_targets(self):
        hs=("a","b","c","d","e")
        for vals in (("code","name","dimension",None,None),("code","name","definition","dimension","code"),("code","name","definition","dimension","event_id")):
            with self.subTest(vals=vals),self.assertRaises(ValueError):validate_mapping(hs,dict(zip(hs,vals)))
        with self.assertRaises(ValueError):validate_mapping(("a","a"),{"a":"code"})
    def test_110_roundtrip_all_formats(self):
        specs=tuple(EthogramDefinition(f"C{i}",f"Name {i}","Description","ACTIVITY",event_kind="state") for i in range(110))
        with tempfile.TemporaryDirectory() as tmp:
            for ext in ("json","csv","xlsx"):
                p=Path(tmp)/f"out.{ext}";write_file(p,specs)
                self.assertEqual(tuple(r.spec for r in read_file(p)),specs)
    def test_browse_filters_and_sort(self):
        a=EthogramDefinition("WALK","Walking","Steps","ACTIVITY",shortcut="W",alternate_shortcuts=["G"],event_kind="state")
        b=EthogramDefinition("SIT","Sitting","Rest","ACTIVITY",is_active=False,event_kind="state")
        c=EthogramDefinition("LOOK","Look","Probe","ATTENTION",event_kind="point")
        self.assertEqual(browse_definitions((a,b,c),query="G",active=True,dimension="ACTIVITY",event_kind="state"),(a,))
        self.assertEqual(browse_definitions((a,b,c),sort="name",descending=True),(a,b,c))
        self.assertEqual(browse_definitions((a,b,c),active=False),(b,))

class TestAttributes(unittest.TestCase):
    def test_patch_preserves_unrelated_and_distinguishes_null(self):
        original={"a":1,"b":2,"c":"old"}
        self.assertEqual(patch_attributes(original,{"b":None},["c"]),{"a":1,"b":None})
        self.assertEqual(original,{"a":1,"b":2,"c":"old"})
    def test_patch_rejects_conflict_and_invalid_field(self):
        for changes,remove in (({"a":1},["a"]),({},["!"]),({},["a","a"])):
            with self.subTest(changes=changes,remove=remove),self.assertRaises(ValueError):patch_attributes({},changes,remove)
    def test_patch_checks_combined_limit(self):
        with self.assertRaises(ValueError):patch_attributes({f"a{i}":1 for i in range(50)},{"extra":1})

class TestReviewAndTime(unittest.TestCase):
    def test_quality_combined_filter_and_export(self):
        rows=(("error","track",1,"missing"),("warning","event",2,"=formula"),("warning","track",3,"check"))
        self.assertEqual(filter_findings(rows,severity="warning",domain="track",query="check"),(rows[2],))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"quality.csv";export_findings(p,rows)
            with p.open(encoding="utf-8-sig",newline="") as s:self.assertEqual(list(csv.reader(s))[2][-1],"'=formula")
    def test_navigation(self):
        self.assertEqual(adjacent_review_id([3,5,7],5,1),7)
        self.assertIsNone(adjacent_review_id([3,5,7],7,1))
        self.assertEqual(adjacent_review_id([3,5,7],None,-1),7)
    def test_display_rounding_only(self):
        self.assertEqual(format_time(59.9999,3,clock=True),"00:01:00.000")
        self.assertEqual(format_time(3601.25,2,clock=True),"01:00:01.25")
        self.assertEqual(format_time(0.125,3),"0.125 s")
        with self.assertRaises(ValueError):format_time(float("inf"))
    def test_split_guards(self):
        e=TimelineEvent(EventEditTarget(1,2,3,1),1,5,"WALK",ValidationStatus.APPROVED,subject_id=8)
        self.assertEqual(split_interval(e,3),((1,3),(3,5)))
        for invalid in (1,5,0,float("nan"),True):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):split_interval(e,invalid)
        for event in (replace(e,status=ValidationStatus.REJECTED),replace(e,operational=True),replace(e,end=1),replace(e,subject_id=None,participants=(1,2))):
            with self.subTest(event=event),self.assertRaises(ValueError):split_interval(event,3)

class TestActiveLabels(unittest.TestCase):
    def test_explicit_scope_and_rejected_exclusion(self):
        from src.annotation.active_labels import labels_for_boxes
        labels=labels_for_boxes([(1,10),(2,10),(3,20),(4,None)],[
            (1,1,10,(),"WALK","pending"),(2,None,10,(),"SIT","approved"),
            (3,None,None,(10,20),"GROUP","pending"),(4,4,None,(),"OLD","rejected"),
        ])
        self.assertEqual(labels[1],("WALK [pending]","SIT [approved]","GROUP [pending]"))
        self.assertEqual(labels[2],("SIT [approved]","GROUP [pending]"))
        self.assertEqual(labels[3],("GROUP [pending]",));self.assertNotIn(4,labels)

if __name__=="__main__":unittest.main()
