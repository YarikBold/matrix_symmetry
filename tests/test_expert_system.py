import json
import tempfile
import unittest
from pathlib import Path

from src.expert_system import add_rule, analyze, load_rules


class ExpertSystemTests(unittest.TestCase):
    def setUp(self):
        self.rules = [rule for rule in load_rules() if "-" not in rule["id"]]

    def test_incorrect_inputs(self):
        cases = (
            ([], "R1"),
            ([[1, 2]], "R2"),
            ([[True]], "R3"),
            ([[float("inf")]], "R3"),
        )
        for matrix, expected in cases:
            with self.subTest(matrix=matrix):
                self.assertEqual(analyze(matrix, self.rules)["id"], expected)

    def test_scalar(self):
        self.assertEqual(analyze([[0]], self.rules)["id"], "R4")

    def test_zero_and_diagonal(self):
        self.assertEqual(analyze([[0, 0], [0, 0]], self.rules)["id"], "R5")
        self.assertEqual(analyze([[1, 0], [0, 2]], self.rules)["id"], "R6")
        self.assertEqual(analyze([[0] * 3 for _ in range(3)], self.rules)["id"], "R5")

    def test_general_symmetry(self):
        symmetric = analyze([[2, -1], [-1, 4]], self.rules)
        asymmetric = analyze([[1, 7], [3, 4]], self.rules)
        self.assertEqual(symmetric["id"], "R7")
        self.assertEqual(asymmetric["id"], "R8")
        self.assertTrue(symmetric["reason"])

    def test_added_rule_is_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rules.json"
            path.write_text(json.dumps(self.rules), encoding="utf-8")
            rule_id = add_rule("R7", 3, "Специальная рекомендация.", path)
            result = analyze([[1, 2, 3], [2, 4, 5], [3, 5, 6]], load_rules(path))
            self.assertEqual(result["id"], rule_id)
            self.assertEqual(result["advice"], "Специальная рекомендация.")
            with self.assertRaises(ValueError):
                add_rule("R7", 3, "Повтор.", path)


if __name__ == "__main__":
    unittest.main()
