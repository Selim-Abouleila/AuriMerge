"""Check merge approval, surviving values, and order links using synthetic rows."""

import copy
import csv
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_master


RULES = yaml.safe_load((ROOT / "rules.yaml").read_text(encoding="utf-8"))
REVIEW_DATE = "2026-12-01"
DECISION_FIELDS = [
    "group_id", "customer_ids", "decision", "reason", "reviewer", "reviewed_at",
    "approver", "approved_at", "policy_version", "approval_type", "human_confirmed",
    "source_fingerprint",
]
MASTER_FIELDS = set(build_master.SOURCE_FIELDS) | {
    "master_id", "anchor_customer_id", "source_customer_ids", "record_count",
    "review_status", "approval_type",
}


def customer(customer_id, **values):
    row = dict.fromkeys(build_master.SOURCE_FIELDS, "")
    row["customer_id"] = customer_id
    row.update(values)
    row.update({field + "_clean": row[field]
                for field in build_master.SOURCE_FIELDS if field != "customer_id"})
    return row


def decision(members, action="merge"):
    ids = sorted(row["customer_id"] for row in members)
    return {
        "group_id": build_master.group_id(ids),
        "customer_ids": json.dumps(ids, separators=(",", ":")),
        "decision": action, "reason": "Synthetic fixture review.",
        "reviewer": "Codex AI steward", "reviewed_at": REVIEW_DATE,
        "approver": "Codex AI demo approver", "approved_at": REVIEW_DATE,
        "policy_version": str(RULES["policy_version"]), "approval_type": "ai_demo",
        "human_confirmed": "false",
        "source_fingerprint": build_master.source_fingerprint(members),
    }


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_output(root, name):
    with (root / "data/output" / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class BuildMasterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fixture_number = 0

    def fixture(self, records, decisions, orders=None, rules=None):
        self.fixture_number += 1
        root = self.root / str(self.fixture_number)
        root.mkdir()
        policy = copy.deepcopy(RULES if rules is None else rules)
        (root / "rules.yaml").write_text(yaml.safe_dump(policy), encoding="utf-8")
        prepared = [{field: row[field] for field in build_master.SOURCE_FIELDS}
                    for row in records]
        write_csv(root / "data/output/customers_prepared.csv",
                  build_master.SOURCE_FIELDS, prepared)
        write_csv(root / "data/output/customers_standardised.csv",
                  list(records[0]), records)
        write_csv(root / policy["review"]["decision_file"], DECISION_FIELDS, decisions)
        write_csv(root / "data/raw/orders.csv", ["order_id", "customer_id", "amount"],
                  [] if orders is None else orders)
        return root

    def test_invalid_or_missing_approval_and_stale_membership_are_rejected(self):
        records = [customer("test-a"), customer("test-b"), customer("test-c")]
        valid = decision(records[:2])
        cases = []
        for field, value in (("approver", ""), ("approval_type", ""),
                             ("approval_type", "unknown"), ("human_confirmed", "true"),
                             ("approved_at", ""), ("source_fingerprint", "")):
            changed = {**valid, field: value}
            cases.append((f"invalid {field}: {value}", records, [changed], RULES))
        stale = copy.deepcopy(records)
        stale[0]["loyalty_tier"] = stale[0]["loyalty_tier_clean"] = "gold"
        cases.append(("stale source", stale, [valid], RULES))
        cases.append(("overlapping groups", records,
                      [valid, decision(records[1:])], RULES))
        cases.append(("unknown member", records,
                      [decision([records[0], customer("test-absent")])], RULES))
        no_authorization = copy.deepcopy(RULES)
        no_authorization["review"]["ai_demo_authorization"] = ""
        cases.append(("AI approval not authorised", records, [valid], no_authorization))
        for label, inputs, approvals, rules in cases:
            with self.subTest(case=label):
                root = self.fixture(inputs, approvals, rules=rules)
                with self.assertRaises(ValueError):
                    build_master.build(root)
                self.assertFalse((root / "data/output/customer_master.csv").exists())
        root = self.fixture(records, [valid])
        (root / RULES["review"]["decision_file"]).unlink()
        with self.assertRaises(FileNotFoundError):
            build_master.build(root)

    def test_conflicting_known_birth_dates_block_even_approved_merge(self):
        records = [customer("test-a", birth_date="1990-01-02"),
                   customer("test-b", birth_date="1991-01-02")]
        root = self.fixture(records, [decision(records)])
        with self.assertRaisesRegex(ValueError, "conflicting known birth dates"):
            build_master.build(root)

    def test_consent_false_wins_and_true_requires_every_source(self):
        for first, second, expected in (("true", "false", "false"),
                                        ("true", "", ""),
                                        ("false", "", "false"),
                                        ("true", "true", "true")):
            with self.subTest(first=first, second=second):
                records = [customer("test-a", marketing_consent=first),
                           customer("test-b", marketing_consent=second)]
                root = self.fixture(records, [decision(records)])
                build_master.build(root)
                self.assertEqual(read_output(root, "customer_master.csv")[0]
                                 ["marketing_consent"], expected)

    def test_address_bundle_stays_on_one_row_even_when_a_field_is_blank(self):
        records = [customer("test-a", address="Synthetic street", city="Alpha"),
                   customer("test-b", city="Beta", postal_code="22222", country="ZZ")]
        root = self.fixture(records, [decision(records)])
        build_master.build(root)
        master = read_output(root, "customer_master.csv")[0]
        self.assertEqual([master[field] for field in ("address", "city", "postal_code", "country")],
                         ["", "Beta", "22222", "ZZ"])

    def test_all_blank_business_values_have_complete_field_provenance(self):
        root = self.fixture([customer("test-a")], [])
        summary = build_master.build(root)
        master = read_output(root, "customer_master.csv")[0]
        audit = read_output(root, "field_provenance.csv")
        self.assertEqual(set(master), MASTER_FIELDS)
        self.assertEqual({row["field"] for row in audit}, MASTER_FIELDS)
        self.assertEqual(len(audit), len(MASTER_FIELDS))
        self.assertEqual(summary["provenance_rows"], len(MASTER_FIELDS))
        for field in set(build_master.SOURCE_FIELDS) - {"customer_id"}:
            self.assertEqual(master[field], "")
        for row in audit:
            self.assertEqual(row["value"], master[row["field"]])
            self.assertEqual(row["master_id"], master["master_id"])
            self.assertEqual(json.loads(row["source_customer_ids"]), ["test-a"])
            self.assertTrue(row["rule"] and row["reason"])
            if row["value"] == "":
                self.assertIn("left blank", row["reason"])

    def test_master_ids_and_values_are_deterministic_after_input_reorder(self):
        records = [customer("test-b", email="b@example.invalid"),
                   customer("test-a", email="a@example.invalid"),
                   customer("test-d"), customer("test-c")]
        approvals = [decision(records[:2]), decision(records[2:])]
        first = self.fixture(records, approvals)
        reordered_approvals = copy.deepcopy(list(reversed(approvals)))
        for approval in reordered_approvals:
            approval["customer_ids"] = json.dumps(list(reversed(json.loads(approval["customer_ids"]))))
        second = self.fixture(list(reversed(records)), reordered_approvals)
        build_master.build(first)
        build_master.build(second)
        for name in ("customer_master.csv", "crosswalk.csv", "field_provenance.csv"):
            self.assertEqual(read_output(first, name), read_output(second, name))
        mapping = {row["old_id"]: row["master_id"] for row in read_output(first, "crosswalk.csv")}
        expected_a = "M_" + hashlib.sha256(b"test-a").hexdigest()[:20]
        expected_c = "M_" + hashlib.sha256(b"test-c").hexdigest()[:20]
        self.assertEqual(mapping, {"test-a": expected_a, "test-b": expected_a,
                                   "test-c": expected_c, "test-d": expected_c})
        self.assertTrue(all(row["approval_type"] == "ai_demo"
                            for row in read_output(first, "customer_master.csv")))

    def test_duplicate_order_ids_are_retained_and_unknown_links_stay_blank(self):
        records = [customer("test-a"), customer("test-b")]
        orders = [{"order_id": "repeat", "customer_id": "test-a", "amount": "10"},
                  {"order_id": "repeat", "customer_id": "test-b", "amount": "20"},
                  {"order_id": "repeat", "customer_id": "test-absent", "amount": "30"},
                  {"order_id": "empty-link", "customer_id": "", "amount": "40"}]
        root = self.fixture(records, [decision(records)], orders)
        summary = build_master.build(root)
        resolved = read_output(root, "orders_resolved.csv")
        self.assertEqual(summary["orders"], len(orders))
        self.assertEqual(summary["unmatched_orders"], 2)
        self.assertEqual([{field: row[field] for field in orders[0]} for row in resolved], orders)
        self.assertEqual([row["source_record"] for row in resolved], ["1", "2", "3", "4"])
        self.assertEqual(resolved[0]["master_id"], resolved[1]["master_id"])
        self.assertTrue(resolved[0]["master_id"])
        self.assertEqual([row["link_status"] for row in resolved],
                         ["matched", "matched", "unmatched", "unmatched"])
        self.assertTrue(all(row["master_id"] == "" for row in resolved[2:]))
        self.assertEqual(read_output(root, "unmatched_orders.csv"), resolved[2:])

    def test_unsure_and_keep_separate_decisions_never_merge_customers(self):
        records = [customer("test-a"), customer("test-b")]
        for action in ("unsure", "keep_separate"):
            with self.subTest(action=action):
                root = self.fixture(records, [decision(records, action)])
                summary = build_master.build(root)
                masters = read_output(root, "customer_master.csv")
                self.assertEqual(summary["master_customers"], 2)
                self.assertEqual(summary["merged_groups"], 0)
                self.assertEqual(summary["held_separate_customers"], 2)
                self.assertEqual(len({row["master_id"] for row in masters}), 2)
                self.assertTrue(all(row["review_status"] == "held_separate"
                                    and row["record_count"] == "1" for row in masters))


if __name__ == "__main__":
    unittest.main()
