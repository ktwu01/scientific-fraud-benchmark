import json
import unittest
from copy import deepcopy

from src.audit_benchmark10 import DATA, audit


def read_rows(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


class TrackSAuditTest(unittest.TestCase):
    def setUp(self):
        self.cases = read_rows("cases.jsonl")
        self.inputs = read_rows("inputs.jsonl")
        self.manifest = json.loads((DATA / "source_manifest.json").read_text(encoding="utf-8"))

    def run_audit(self):
        return audit(self.cases, self.inputs, self.manifest)

    def test_frozen_snapshot_and_controls(self):
        before = deepcopy(self.inputs)
        result = self.run_audit()
        self.assertEqual(result["n"], 10)
        self.assertEqual(result["order_replay"]["correct"], 10)
        self.assertEqual(result["order_replay"]["correct_after_sort_by_id"], 4)
        self.assertEqual(result["journal_istitle"]["correct"], 9)
        self.assertEqual(result["journal_istitle"]["correct_after_casefold"], 5)
        self.assertEqual(self.inputs, before)

    def test_rejects_extra_fields_anywhere(self):
        for i, key in ((0, "title"), (4, "unexpected"), (9, "label")):
            with self.subTest(i=i, key=key):
                self.inputs[i][key] = "leak"
                with self.assertRaisesRegex(ValueError, f"input {i + 1}:"):
                    self.run_audit()
                del self.inputs[i][key]

    def test_rejects_drift_in_allowed_field(self):
        self.inputs[-1]["abstract"] += " positive_screened"
        with self.assertRaisesRegex(ValueError, "input 10:"):
            self.run_audit()

    def test_rejects_duplicate_ids_even_if_both_files_agree(self):
        for rows in (self.cases, self.inputs):
            rows[-1]["case_id"] = rows[0]["case_id"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_audit()

    def test_rejects_missing_seed(self):
        del self.manifest["input_order_seed"]
        with self.assertRaisesRegex(ValueError, "input_order_seed"):
            self.run_audit()

    def test_rejects_blank_abstract_even_if_both_files_agree(self):
        for rows in (self.cases, self.inputs):
            rows[-1]["abstract"] = " "
        with self.assertRaisesRegex(ValueError, "abstract"):
            self.run_audit()

    def test_rejects_misaligned_files(self):
        self.inputs.reverse()
        with self.assertRaisesRegex(ValueError, "order"):
            self.run_audit()

    def test_order_probe_depends_on_position(self):
        for rows in (self.cases, self.inputs):
            rows[0], rows[1] = rows[1], rows[0]
        result = self.run_audit()
        self.assertEqual(result["order_replay"]["correct"], 8)
        self.assertEqual(result["journal_istitle"]["correct"], 9)

    def test_order_probe_uses_manifest_seed(self):
        self.manifest["input_order_seed"] = 42
        result = self.run_audit()
        self.assertEqual(result["order_replay"]["seed"], 42)
        self.assertLess(result["order_replay"]["correct"], 10)

    def test_journal_probe_depends_on_casing(self):
        for rows in (self.cases, self.inputs):
            for row in rows:
                row["journal"] = row["journal"].casefold()
        result = self.run_audit()
        self.assertEqual(result["journal_istitle"]["correct"], 5)
        self.assertEqual(result["order_replay"]["correct"], 10)
