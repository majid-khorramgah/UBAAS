"""Portable layout policy and registration checks (not native Qt acceptance)."""
import ast
from pathlib import Path
import unittest
from src.gui.dock_sizing import recommended_dock_sizes

ROOT = Path(__file__).resolve().parents[1]


class DockPolicyTests(unittest.TestCase):
    def test_preferred_sizes_follow_available_space(self):
        self.assertEqual(recommended_dock_sizes(1200, 800), (240, 248))
        self.assertEqual(recommended_dock_sizes(1500, 900), (300, 279))

    def test_preferred_sizes_are_bounded(self):
        self.assertEqual(recommended_dock_sizes(400, 300), (180, 180))
        self.assertEqual(recommended_dock_sizes(3840, 2160), (340, 340))

    def test_registration_uses_shared_host(self):
        tree = ast.parse((ROOT / "src/gui/desktop.py").read_text(encoding="utf-8"))
        methods = {n.name:n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertTrue(any(isinstance(n, ast.Call) and
                            isinstance(n.func, ast.Name) and n.func.id == "dock_host"
                            for n in ast.walk(methods["add_panel"])))
        for method in ("reset_layout", "resize_panel", "_default_dock_sizes", "showEvent"):
            forbidden = {"seek", "reload", "clear_draft", "pause", "scope_changed", "research_changed"}
            self.assertFalse(forbidden & {n.attr for n in ast.walk(methods[method])
                                          if isinstance(n, ast.Attribute)}, method)
