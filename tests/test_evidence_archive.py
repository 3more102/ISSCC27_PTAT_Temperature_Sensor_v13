"""Run the retained-evidence CLI against independent temporary copies."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PROJECT = Path("ISSCC27/submitted_notebooks/ptat_temp_sensor")
ARCHIVE = Path("evidence/sky130_evidence_run221.tar.gz")
CSV = PROJECT / "results/sky130_ci/ptat_ideal_tt.csv"
MANIFEST = PROJECT / "results/sky130_ci_manifest.json"


class RetainedEvidenceTests(unittest.TestCase):
    def setUp(self):
        destination = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(destination)
        shutil.copytree(
            REPO / PROJECT, self.root / PROJECT,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (self.root / ARCHIVE.parent).mkdir()
        shutil.copy2(REPO / ARCHIVE, self.root / ARCHIVE)

    def audit(self):
        return subprocess.run(
            [sys.executable, "evidence_audit.py"],
            cwd=self.root / PROJECT,
            text=True, capture_output=True, check=False,
        )

    def rejects(self, diagnostic):
        result = self.audit()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("EVIDENCE AUDIT: FAIL", result.stdout)
        self.assertIn(diagnostic, result.stdout)

    def edit_manifest(self, edit):
        target = self.root / MANIFEST
        manifest = json.loads(target.read_text(encoding="utf-8"))
        edit(manifest)
        target.write_text(json.dumps(manifest), encoding="utf-8")

    def test_retained_copy_passes(self):
        result = self.audit()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("EVIDENCE AUDIT: PASS", result.stdout)

    def test_manifest_formatting_does_not_change_provenance(self):
        self.edit_manifest(lambda manifest: None)
        self.assertEqual(self.audit().returncode, 0)

    def test_reexported_sweep_is_not_the_archived_sweep(self):
        target = self.root / CSV
        rows = target.read_text(encoding="utf-8").splitlines()
        cells = rows[1].split(",")
        # Change only the retained VGS-large measurement. Existing slope,
        # power and headroom stats don't use this separate column.
        cells[2] = " 0.527000"
        rows[1] = ",".join(cells)
        target.write_text("\n".join(rows) + "\n", encoding="utf-8")
        self.rejects("ptat_ideal_tt.csv: does not match archived run-221")

    def test_model_provenance_drift_fails(self):
        self.edit_manifest(lambda manifest: manifest.update(model_sha256="0" * 64))
        self.rejects("model_sha256: does not match archived run-221")

    def test_archive_missing_fails(self):
        (self.root / ARCHIVE).unlink()
        self.rejects("retained run-221 archive")

    def test_archive_changed_fails(self):
        target = self.root / ARCHIVE
        target.write_bytes(target.read_bytes()[:-1])
        self.rejects("retained run-221 archive SHA-256 mismatch")


if __name__ == "__main__":
    unittest.main()
