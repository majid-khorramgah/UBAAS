"""Static checks for desktop feature entry points, runnable without Qt."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def function_names(statements):
    return {node.name for node in statements if isinstance(node, ast.FunctionDef)}


class TestDesktopFeatureRegistration(unittest.TestCase):
    def test_registered_features_have_install_entry_point(self):
        tree = ast.parse((ROOT / "src/gui/desktop.py").read_text(encoding="utf-8-sig"))
        features = next(
            ast.literal_eval(node.value)
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "FEATURES" for target in node.targets)
        )
        self.assertTrue(features)
        for feature in features:
            with self.subTest(feature=feature):
                source = ROOT / (feature.replace(".", "/") + ".py")
                module = ast.parse(source.read_text(encoding="utf-8-sig"))
                self.assertIn("install", function_names(module.body))

    def test_ethogram_defaults_handler_preserved(self):
        module = ast.parse((ROOT / "src/gui/features/ethogram.py").read_text(encoding="utf-8-sig"))
        binding = next(node for node in module.body if isinstance(node, ast.ClassDef)
                       and node.name == "EthogramBinding")
        self.assertIn("defaults", function_names(binding.body))
        self.assertIn("install", function_names(module.body))


if __name__ == "__main__":
    unittest.main()
