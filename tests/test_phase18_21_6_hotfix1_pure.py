"""Portable regression checks for original-pixel box movement/edge resizing."""
import unittest
from src.gui.box_draft import box_edit_mode, edit_box

class BoxDragTests(unittest.TestCase):
    def setUp(self):
        self.box=(10.,20.,50.,70.)

    def test_move_keeps_size_and_grab_offset(self):
        self.assertEqual(edit_box(self.box,"move",(30,40),(35,50),100,100),(15,30,55,80))

    def test_move_clamps_without_changing_size(self):
        self.assertEqual(edit_box(self.box,"move",(30,40),(300,-300),100,100),(60,0,100,50))

    def test_each_edge(self):
        for mode,expected in (("l",(15,20,50,70)),("r",(10,20,55,70)),
            ("t",(10,30,50,70)),("b",(10,20,50,80))):
            with self.subTest(mode=mode):
                self.assertEqual(edit_box(self.box,mode,(20,30),(25,40),100,100),expected)

    def test_corner_and_no_click_jump(self):
        self.assertEqual(edit_box(self.box,"br",(48,68),(48,68),100,100),self.box)
        self.assertEqual(edit_box(self.box,"br",(48,68),(58,80),100,100),(10,20,60,82))

    def test_resize_bounded_and_nonempty(self):
        self.assertEqual(edit_box(self.box,"tl",(10,20),(-200,-200),100,100),(0,0,50,70))
        self.assertEqual(edit_box(self.box,"tl",(10,20),(200,200),100,100),(49,69,50,70))

    def test_hit_modes(self):
        cases=[((10,20),"tl"),((50,20),"tr"),((10,70),"bl"),((50,70),"br"),
            ((10,45),"l"),((50,45),"r"),((30,20),"t"),((30,70),"b"),
            ((30,45),"move"),((2,2),"draw")]
        for point,mode in cases:
            with self.subTest(point=point):
                self.assertEqual(box_edit_mode(self.box,point,8),mode)
        self.assertEqual(box_edit_mode((10,10,14,14),(12,12),8),"move")

    def test_invalid_nonfinite_drag(self):
        with self.assertRaises(ValueError):
            edit_box(self.box,"move",(20,30),(float("nan"),40),100,100)

if __name__=="__main__":
    unittest.main()
