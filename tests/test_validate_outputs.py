"""Detect lost orders, unsafe links, and missing audit data with fake customers."""

import csv
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
import validate_outputs as validator


def write_rows(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fixture(root):
    """Write a small expected result by hand, without calling the builder."""
    policy_text = (REPO / "rules.yaml").read_text(encoding="utf-8")
    (root / "rules.yaml").write_text(policy_text, encoding="utf-8")
    policy = yaml.safe_load(policy_text)
    source = []
    for customer_id in "ABCD":
        source.append(dict(zip(validator.CUSTOMER_FIELDS, [
            customer_id, "Example", "Person", "example@example.test", "+33123456789",
            "1990-01-01", "1 Example Road", "Example Town", "12345", "FR",
            "2021-01-02", "true", "gold",
        ])))
    source[1].update(email="", phone="", signup_date="2020-01-01", marketing_consent="false")
    write_rows(root / "data/raw/customers.csv", validator.CUSTOMER_FIELDS, [source[0], *source])
    write_rows(root / "data/output/customers_prepared.csv", validator.CUSTOMER_FIELDS, source)
    clean_fields = [field + "_clean" for field in validator.CUSTOMER_FIELDS[1:]]
    cleaned = [{**row, **{field + "_clean": row[field] for field in validator.CUSTOMER_FIELDS[1:]}}
               for row in source]
    write_rows(root / "data/output/customers_standardised.csv", validator.CUSTOMER_FIELDS + clean_fields, cleaned)

    decisions = []
    for ids, action in [(["A", "B"], "merge"), (["C", "D"], "unsure")]:
        encoded_ids = json.dumps(ids, separators=(",", ":"))
        original_rows = [row for row in source if row["customer_id"] in ids]
        fingerprint = hashlib.sha256(json.dumps(original_rows, ensure_ascii=False, sort_keys=True,
                                               separators=(",", ":")).encode()).hexdigest()
        decisions.append({"group_id": "G_" + hashlib.sha256(encoded_ids.encode()).hexdigest()[:16],
                          "customer_ids": encoded_ids, "decision": action, "reason": "Synthetic example",
                          "reviewer": "Test AI", "reviewed_at": "2026-01-01", "approver": "Test AI" if action == "merge" else "",
                          "approved_at": "2026-01-01" if action == "merge" else "", "approval_type": "ai_demo" if action == "merge" else "",
                          "human_confirmed": "false", "policy_version": "2", "source_fingerprint": fingerprint})
    write_rows(root / "data/review/merge_decisions.csv", list(decisions[0]), decisions)

    masters, crosswalk, provenance = [], [], []
    for ids, original in [(["A", "B"], source[0]), (["C"], source[2]), (["D"], source[3])]:
        master_id = "M_" + hashlib.sha256(ids[0].encode()).hexdigest()[:20]
        record = {**original, "master_id": master_id, "anchor_customer_id": ids[0],
                  "source_customer_ids": json.dumps(ids), "record_count": str(len(ids)),
                  "review_status": "merged" if len(ids) == 2 else "held_separate",
                  "approval_type": "ai_demo" if len(ids) == 2 else "not_required"}
        if len(ids) == 2:
            record.update(marketing_consent="false", signup_date="2020-01-01")
        masters.append(record)
        crosswalk.extend({"old_id": old_id, "master_id": master_id} for old_id in ids)
        provenance.extend({"master_id": master_id, "field": field, "value": record[field],
                           "source_customer_ids": json.dumps(ids), "rule": rule, "reason": "Synthetic expected value"}
                          for field, rule in policy["survivorship"]["fields"].items())
    write_rows(root / "data/output/customer_master.csv", validator.MASTER_FIELDS, masters)
    write_rows(root / "data/output/crosswalk.csv", ["old_id", "master_id"], crosswalk)
    write_rows(root / "data/output/field_provenance.csv", list(provenance[0]), provenance)

    orders = [{"order_id": "O1", "customer_id": "A", "amount": "10.00"},
              {"order_id": "O1", "customer_id": "B", "amount": "12.00"},
              {"order_id": "O2", "customer_id": "MISSING", "amount": "7.00"}]
    mapping = {row["old_id"]: row["master_id"] for row in crosswalk}
    resolved = [{**row, "source_record": str(index), "master_id": mapping.get(row["customer_id"], ""),
                 "link_status": "matched" if row["customer_id"] in mapping else "unmatched"}
                for index, row in enumerate(orders, 1)]
    write_rows(root / "data/raw/orders.csv", list(orders[0]), orders)
    write_rows(root / "data/output/orders_resolved.csv", list(resolved[0]), resolved)
    write_rows(root / "data/output/unmatched_orders.csv", list(resolved[0]), resolved[-1:])


class ValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        fixture(self.root)

    def change_file(self, name, change):
        path = self.root / name
        fields, rows = validator.read_csv(path)
        change(rows)
        write_rows(path, fields, rows)

    def assert_failed_check(self, name):
        report = validator.validate_outputs(self.root)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(next(row["status"] for row in report["checks"] if row["check"] == name), "fail")

    def test_valid_fixture_preserves_duplicate_order_ids_and_unmatched_rows(self):
        hashes = {path: validator.file_hash(path) for path in (self.root / "data/raw").glob("*.csv")}
        report = validator.validate_outputs(self.root, hashes)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(all(row["status"] == "pass" for row in report["checks"]))
        self.assertEqual(report["counts"]["order_rows"], 3)
        self.assertEqual(report["counts"]["unmatched_order_rows"], 1)
        self.assertEqual(report["counts"]["held_separate_records"], 2)

    def test_crosswalk_fanout_is_rejected(self):
        def duplicate(rows):
            rows.append({"old_id": "A", "master_id": rows[-1]["master_id"]})
        self.change_file("data/output/crosswalk.csv", duplicate)
        self.assert_failed_check("crosswalk_coverage")

    def test_deduplicating_order_ids_loses_an_order(self):
        self.change_file("data/output/orders_resolved.csv", lambda rows: rows.pop(1))
        self.assert_failed_check("every_order_preserved")

    def test_missing_provenance_is_rejected(self):
        self.change_file("data/output/field_provenance.csv", lambda rows: rows.pop())
        self.assert_failed_check("provenance_coverage")

    def test_changing_consent_fails_even_with_consistent_provenance(self):
        self.change_file("data/output/customer_master.csv", lambda rows: rows[0].update(marketing_consent="true"))
        self.change_file("data/output/field_provenance.csv", lambda rows: [row.update(value="true") for row in rows
                         if row["field"] == "marketing_consent"])
        self.assert_failed_check("survivorship_values")

    def test_removed_approval_does_not_allow_the_old_merged_output(self):
        self.change_file("data/review/merge_decisions.csv", lambda rows: rows[0].update(decision="unsure"))
        self.assert_failed_check("approved_groups_only")

    def test_missing_customer_cannot_receive_an_invented_link(self):
        self.change_file("data/output/orders_resolved.csv", lambda rows: rows[-1].update(master_id=rows[0]["master_id"], link_status="matched"))
        self.assert_failed_check("order_links")

    def test_raw_file_byte_changes_are_detected(self):
        path = self.root / "data/raw/orders.csv"
        before = validator.file_hash(path)
        with path.open("a", encoding="utf-8") as handle:
            handle.write("\n")
        report = validator.validate_outputs(self.root, {path: before})
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"][-1]["status"], "fail")

    def test_frozen_label_changes_are_detected(self):
        path = self.root / "data/review/labelled_pairs.csv"
        path.write_text("label\n1\n", encoding="utf-8")
        before = validator.file_hash(path)
        path.write_text("label\n0\n", encoding="utf-8")
        report = validator.validate_outputs(self.root, expected_frozen_hashes={path: before})
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"][-1]["check"], "frozen_evaluation_inputs_unchanged")
        self.assertEqual(report["checks"][-1]["status"], "fail")


if __name__ == "__main__":
    unittest.main()
