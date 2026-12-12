import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "examples"))
from demo import make_spec, solve


class SearchTests(unittest.TestCase):
    def test_actual_error_and_budget_tradeoff(self):
        spec = make_spec()
        result = solve(spec)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["recommendation"]["id"], "midpoint-32")
        self.assertAlmostEqual(result["recommendation"]["loss"]["absolute_error"],
                               1 / (6 * 32**2) - 7 / (240 * 32**4), places=15)
        self.assertEqual(set(result["pareto_ids"]), {"midpoint-16", "midpoint-32"})
        spec["resources"]["function_evaluations"]["max"] = 16
        self.assertEqual(solve(spec)["recommendation"]["id"], "midpoint-16")
        self.assertEqual(result["resources"]["function_evaluations"]["max"], 33)

    def test_missing_vs_known_impossible(self):
        spec = make_spec()
        winner = next(row for row in spec["candidates"] if row["id"] == "midpoint-32")
        winner["responses"].clear()
        result = solve(spec)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["counts"]["missing"], 1)
        spec["resources"]["function_evaluations"]["max"] = 4
        result = solve(spec)
        self.assertEqual(result["status"], "no_feasible")
        self.assertIsNone(result["recommendation"])

    def test_missing_row_and_forbidden_match(self):
        spec = make_spec()
        spec["candidates"] = [row for row in spec["candidates"] if row["id"] != "midpoint-32"]
        self.assertEqual(solve(spec)["status"], "partial")
        spec["forbidden"] = [{"match": {"method_id": 0, "panels": 32},
                             "reason": "reserved setting", "source": "test fixture"}]
        result = solve(spec)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["counts"]["forbidden"], 1)

    def test_minimization_uses_high_endpoint(self):
        spec = make_spec()
        row = next(row for row in spec["candidates"] if row["id"] == "midpoint-32")
        row["responses"]["absolute_error"]["interval"][1] = 0.002
        result = solve(spec)
        self.assertEqual(result["recommendation"]["id"], "trapezoid-32")
        self.assertEqual(next(row for row in result["audit"] if row["id"] == "midpoint-32")
                         ["state"], "rejected")

    def test_maximization_uses_low_endpoint(self):
        spec = make_spec()
        spec["metrics"]["absolute_error"].update(direction="max", threshold=-1)
        for row in spec["candidates"]:
            datum = row["responses"]["absolute_error"]
            datum["estimate"] *= -1
            datum["interval"] = [datum["estimate"], datum["estimate"]]
        datum = next(row for row in spec["candidates"]
                     if row["id"] == "midpoint-32")["responses"]["absolute_error"]
        datum["interval"][0] = -2
        self.assertEqual(solve(spec)["recommendation"]["id"], "trapezoid-32")

    def test_duplicate_rows_are_invalid(self):
        spec = make_spec()
        spec["candidates"].append(spec["candidates"][0])
        with self.assertRaisesRegex(ValueError, "duplicate candidate setting"):
            solve(spec)

    def test_scope_and_cli(self):
        spec = make_spec()
        self.assertEqual(solve({"case_id": "test", "scope": "unrecognized"})["status"],
                         "out_of_scope")
        with tempfile.TemporaryDirectory() as directory:
            source, output = (Path(directory) / name for name in ("in.json", "out.json"))
            source.write_text(json.dumps(spec), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(ROOT / "skill/scripts/optimize.py"), source, output],
                capture_output=True, check=False
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), solve(spec))


if __name__ == "__main__":
    unittest.main()
