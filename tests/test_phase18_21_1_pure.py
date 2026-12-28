"""Portable acceptance subset; also runnable via unittest without Qt/DB."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from src.annotation import (EthogramDefinition,TimelineEvent,TimelineOperation as Op,
    EventEditTarget,ValidationStatus)
from src.annotation.live_timeline import live_interval
from src.annotation.ethogram_exchange import read_file,write_file,parse_records

class LiveTimelineTests(unittest.TestCase):
    def setUp(self):
        self.e=TimelineEvent(EventEditTarget(1,1,1,1),2,8,"WALK",ValidationStatus.PENDING,track_id=3)
    def test_move_preserves_span_and_grab(self):
        r=live_interval(self.e,Op.MOVE,3.04,20,fps=10,bounds=(0,12),grabbed_offset=2)
        self.assertEqual((r.start,r.end,r.scrub),(3,9,5));self.assertTrue(r.valid)
    def test_resize_start(self):
        r=live_interval(self.e,Op.RESIZE_START,1.04,20,fps=10,bounds=(0,12))
        self.assertEqual((r.start,r.end,r.scrub),(1,8,1))
    def test_resize_end(self):
        r=live_interval(self.e,Op.RESIZE_END,9.96,20,fps=10,bounds=(0,12))
        self.assertEqual((r.start,r.end,r.scrub),(2,10,10))
    def test_invalid_span(self):
        r=live_interval(self.e,Op.MOVE,8,20,bounds=(0,12))
        self.assertFalse(r.valid);self.assertIn("0–12s",r.message)
    def test_clamp_move(self):
        r=live_interval(self.e,Op.MOVE,10,20,fps=10,bounds=(0,12),clamp=True)
        self.assertEqual((r.start,r.end),(6,12));self.assertTrue(r.valid)
    def test_clamp_start(self):
        r=live_interval(self.e,Op.RESIZE_START,-1,20,fps=10,bounds=(1,12),clamp=True)
        self.assertEqual((r.start,r.end),(1,8))
    def test_clamp_end(self):
        r=live_interval(self.e,Op.RESIZE_END,14,20,fps=10,bounds=(0,12),clamp=True)
        self.assertEqual((r.start,r.end),(2,12))
    def test_invalid_kind_change(self):
        self.assertFalse(live_interval(self.e,Op.RESIZE_START,9,20).valid)
    def test_point_move(self):
        point=replace(self.e,end=2)
        self.assertTrue(live_interval(point,Op.MOVE,4,20).valid)
        self.assertFalse(live_interval(point,Op.RESIZE_END,5,20).valid)
    def test_nonfinite(self):
        with self.assertRaises(ValueError):live_interval(self.e,Op.MOVE,float("nan"),20)

class ExchangeTests(unittest.TestCase):
    def test_roundtrip(self):
        specs=tuple(EthogramDefinition(f"CODE_{i}",f"Name {i}","=note\nMore","ACTIVITY",
            color="#ff0011",is_active=(i%2==0)) for i in range(110))
        with TemporaryDirectory() as root:
            for ext in (".csv",".json",".xlsx"):
                with self.subTest(ext=ext):
                    path=Path(root)/("ethogram"+ext);write_file(path,specs)
                    self.assertEqual(tuple(x.spec for x in read_file(path)),specs)
    def test_empty_template(self):
        with TemporaryDirectory() as root:
            for ext in (".csv",".json",".xlsx"):
                with self.subTest(ext=ext):
                    path=Path(root)/("empty"+ext);write_file(path,())
                    self.assertEqual(read_file(path),())
    def test_duplicate_and_invalid(self):
        row=dict(code="WALK",name="Walk",definition="Observed motion",dimension="ACTIVITY")
        result=parse_records([row,row,dict(row,color="red"),dict(row,code="RUN",is_active="false")])
        self.assertIsNone(result[0].error);self.assertIn("Duplicate",result[1].error)
        self.assertIsNotNone(result[2].error);self.assertFalse(result[3].spec.is_active)
    def test_no_unknown_research_fields(self):
        rows=parse_records([dict(code="A",name="A",definition="A",dimension="ACT",event_id=1)])
        self.assertIsNotNone(rows[0].error)
    def test_xlsx_formula_rejected(self):
        from openpyxl import Workbook
        with TemporaryDirectory() as root:
            path=Path(root)/"formula.xlsx";w=Workbook();s=w.active
            s.append(["code","name","definition","dimension"]);s.append(["A","A","=1+1","ACT"]);w.save(path)
            self.assertIsNotNone(read_file(path)[0].error)

if __name__=="__main__":unittest.main()
