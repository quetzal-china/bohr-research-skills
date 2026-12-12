import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / "skill"
CASE = SKILL / "examples" / "annulus"
sys.path.insert(0, str(SKILL / "scripts"))
from build import validate_checks


class ChecksTests(unittest.TestCase):
    def test_reject_empty_and_invalid_assertions(self):
        for checks in ({}, {"pdf_text": "bad"}, {"pdf_text": [" "]},
                       {"labels": {"eq": True}}, {"pdf_text": ["record"], "pages": False}):
            with self.subTest(checks=checks), self.assertRaises(ValueError):
                validate_checks(checks)


@unittest.skipUnless(all(shutil.which(tool) for tool in ("pdflatex", "pdftotext", "pdfinfo")),
                     "TeX Live and Poppler integration dependencies required")
class BuildTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.case = self.root / "source"
        shutil.copytree(CASE, self.case)

    def execute(self):
        out = self.root / "generated"
        proc = subprocess.run([sys.executable, str(SKILL / "scripts" / "build.py"),
                               str(self.case / "main.tex"), str(out), "--check",
                               str(self.case / "checks.json")], capture_output=True,
                              timeout=45, check=False)
        report = json.loads((out / "build-report.json").read_text(encoding="utf-8"))
        return proc, report, out

    def test_actual_passes_readback_and_provenance(self):
        proc, report, out = self.execute()
        self.assertEqual(proc.returncode, 0, report)
        self.assertEqual(report["status"], "verified")
        self.assertTrue(report["runs"][-1]["aux_stable"])
        self.assertEqual(report["labels"]["eq:area"], {"number": "1", "page": "1"})
        self.assertIn("calculation.tex", report["project_input_sha256"])
        self.assertTrue((out / "main.pdf").read_bytes().startswith(b"%PDF-"))

    def test_missing_source_records_compiler_error(self):
        (self.case / "calculation.tex").unlink()
        proc, report, _ = self.execute()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(report["status"], "compile_failed")
        self.assertRegex(" ".join(report["diagnostics"]), "calculation")

    def test_wrong_value_is_detected_in_actual_pdf(self):
        source = self.case / "calculation.tex"
        source.write_text(source.read_text(encoding="utf-8").replace("& 16 ", "& 17 "),
                          encoding="utf-8")
        proc, report, _ = self.execute()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(report["status"], "verification_failed")
        self.assertFalse(report["checks"]["pdf_text"]["A 5 3 16"])


if __name__ == "__main__":
    unittest.main()
