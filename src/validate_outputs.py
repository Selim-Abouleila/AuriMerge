"""Check the final files without printing customer values."""

from collections import defaultdict
import csv
from datetime import date
import hashlib
import json
from pathlib import Path

import yaml


CUSTOMER_FIELDS = [
    "customer_id", "first_name", "last_name", "email", "phone", "birth_date",
    "address", "city", "postal_code", "country", "signup_date",
    "marketing_consent", "loyalty_tier",
]
META_FIELDS = ["master_id", "anchor_customer_id", "source_customer_ids",
               "record_count", "review_status", "approval_type"]
MASTER_FIELDS = CUSTOMER_FIELDS + META_FIELDS
ORDER_META = ["source_record", "master_id", "link_status"]


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        columns = reader.fieldnames or []
        rows = list(reader)
    if not columns or len(columns) != len(set(columns)) or any(
        None in row or None in row.values() for row in rows
    ):
        raise ValueError("An input CSV has an invalid header or row.")
    return columns, rows


def id_list(value):
    result = json.loads(value)
    if not isinstance(result, list) or any(not isinstance(item, str) or not item for item in result):
        raise ValueError("A source-ID list is invalid.")
    if len(result) != len(set(result)):
        raise ValueError("A source-ID list contains repeats.")
    return result


def source_fingerprint(members, original):
    rows = [{field: original[customer_id][field] for field in CUSTOMER_FIELDS}
            for customer_id in sorted(members)]
    encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def expected_values(members, source, policy, decision, held_ids):
    """Independently apply the documented rules to one known group."""
    rules = policy["survivorship"]
    rows = [source[customer_id] for customer_id in sorted(members)]
    score_fields = rules["anchor"]["score_fields"]
    ranked = sorted(rows, key=lambda row: (
        -sum(bool(row[field]) for field in score_fields), row["customer_id"]
    ))
    anchor = ranked[0]
    address_fields = rules["address_bundle"]["score_fields"]
    address = max(ranked, key=lambda row: sum(bool(row[field]) for field in address_fields))
    minimum_id = min(members)
    id_rule = rules["master_id"]
    master_id = id_rule["prefix"] + hashlib.sha256(minimum_id.encode("utf-8")).hexdigest()[:id_rule["hex_characters"]]
    result = {
        "master_id": master_id,
        "customer_id": minimum_id,
        "anchor_customer_id": anchor["customer_id"],
        "source_customer_ids": json.dumps(sorted(members), ensure_ascii=False, separators=(",", ":")),
        "record_count": str(len(members)),
        "review_status": "merged" if len(members) > 1 else "held_separate" if minimum_id in held_ids else "single",
        "approval_type": decision["approval_type"] if len(members) > 1 else "not_required",
    }
    for field in ("first_name", "last_name"):
        result[field] = anchor[field + "_clean"]
    for field in ("email", "phone", "loyalty_tier"):
        result[field] = next((row[field + "_clean"] for row in ranked if row[field + "_clean"]), "")
    for field in ("address", "city", "postal_code", "country"):
        result[field] = address[field + "_clean"]
    birth_dates = {row["birth_date_clean"] for row in rows if row["birth_date_clean"]}
    if len(birth_dates) > 1:
        raise ValueError("A merged group contains different known birth dates.")
    result["birth_date"] = next(iter(birth_dates), "")
    signup_dates = [row["signup_date_clean"] for row in rows if row["signup_date_clean"]]
    result["signup_date"] = min(signup_dates, default="")
    consent = [row["marketing_consent_clean"] for row in rows]
    result["marketing_consent"] = "false" if "false" in consent else "true" if all(value == "true" for value in consent) else ""
    return result


def validate_outputs(root, expected_raw_hashes=None, expected_frozen_hashes=None):
    root = Path(root)
    out = root / "data/output"
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    counts = {}

    def check(name, passed, count, note):
        checks.append({"check": name, "status": "pass" if passed else "fail", "count": count, "note": note})

    try:
        policy = yaml.safe_load((root / "rules.yaml").read_text(encoding="utf-8"))
        raw_columns, raw = read_csv(root / "data/raw/customers.csv")
        prepared_columns, prepared = read_csv(out / "customers_prepared.csv")
        _, standardised = read_csv(out / "customers_standardised.csv")
        order_columns, orders = read_csv(root / "data/raw/orders.csv")
        master_columns, master = read_csv(out / "customer_master.csv")
        cross_columns, crosswalk = read_csv(out / "crosswalk.csv")
        resolved_columns, resolved = read_csv(out / "orders_resolved.csv")
        unmatched_columns, unmatched = read_csv(out / "unmatched_orders.csv")
        _, provenance = read_csv(out / "field_provenance.csv")
        _, decisions = read_csv(root / policy["review"]["decision_file"])

        original_ids = {row["customer_id"] for row in raw}
        original = {row["customer_id"]: row for row in prepared}
        source = {row["customer_id"]: row for row in standardised}
        master_by_id = {row["master_id"]: row for row in master}
        mapping = {row["old_id"]: row["master_id"] for row in crosswalk}
        check("source_schema", raw_columns == prepared_columns == CUSTOMER_FIELDS, len(raw_columns), "Raw and prepared customer columns agree.")
        raw_tuples = [tuple(row[field] for field in CUSTOMER_FIELDS) for row in raw]
        prepared_tuples = [tuple(row[field] for field in CUSTOMER_FIELDS) for row in prepared]
        check("exact_copies_only_removed", prepared_tuples == list(dict.fromkeys(raw_tuples)), len(prepared), "Prepared data keeps first copies and original values.")
        check("prepared_ids_unique", len(original) == len(prepared) and all(original_ids), len(original), "Prepared customer IDs are unique and nonblank.")
        check("cleaned_originals_preserved", len(source) == len(standardised) == len(prepared) and
              [{field: row[field] for field in CUSTOMER_FIELDS} for row in standardised] == prepared,
              len(standardised), "Cleaned data retains the original fields and row order.")
        check("master_schema", set(master_columns) == set(MASTER_FIELDS), len(master_columns), "All 19 master fields are present.")
        check("master_ids_unique", len(master_by_id) == len(master) and all(master_by_id), len(master), "Master IDs are unique and nonblank.")
        check("crosswalk_coverage", cross_columns == ["old_id", "master_id"] and len(mapping) == len(crosswalk)
              and set(mapping) == original_ids == set(original), len(crosswalk), "Each original customer ID maps exactly once.")
        check("crosswalk_targets", set(mapping.values()) == set(master_by_id), len(master), "All targets exist and every master is used.")

        approved = {}
        held_ids = set()
        decision_ids = []
        decisions_ok = True
        for decision in decisions:
            members = id_list(decision["customer_ids"])
            decision_ids.extend(members)
            valid = len(members) >= 2 and set(members) <= set(original)
            group_json = json.dumps(sorted(members), ensure_ascii=False, separators=(",", ":"))
            expected_group_id = "G_" + hashlib.sha256(group_json.encode("utf-8")).hexdigest()[:16]
            valid = valid and decision["group_id"] == expected_group_id
            valid = valid and decision["decision"] in {"merge", "keep_separate", "unsure"}
            valid = valid and decision["policy_version"] == str(policy["policy_version"])
            valid = valid and bool(decision["reason"].strip()) and bool(decision["reviewer"].strip()) and bool(decision["reviewed_at"].strip())
            if valid:
                valid = decision["source_fingerprint"] == source_fingerprint(members, original)
            if decision["decision"] == "merge":
                valid = valid and bool(decision["approver"].strip()) and bool(decision["approved_at"].strip())
                valid = valid and decision["approval_type"] in policy["review"]["allowed_approval_types"]
                valid = valid and decision["human_confirmed"].lower() == ("true" if decision["approval_type"] == "human" else "false")
                for field in ("reviewed_at", "approved_at"):
                    valid = valid and date.fromisoformat(decision[field]).isoformat() == decision[field]
                if decision["approval_type"] == "ai_demo":
                    valid = valid and bool(policy["review"].get("ai_demo_authorization"))
                else:
                    valid = valid and not decision["approver"].casefold().startswith("codex ai")
                if valid:
                    approved[frozenset(members)] = decision
            else:
                held_ids.update(members)
            decisions_ok = decisions_ok and valid
        decisions_ok = decisions_ok and len(decision_ids) == len(set(decision_ids))
        check("decision_records_valid", decisions_ok, len(decisions), "Review records are current, disjoint, and have explicit approval provenance.")

        members_by_master = defaultdict(list)
        for old_id, master_id in mapping.items():
            members_by_master[master_id].append(old_id)
        memberships_ok = True
        rules_ok = True
        actual_merges = set()
        for master_id, row in master_by_id.items():
            members = sorted(members_by_master[master_id])
            declared = id_list(row["source_customer_ids"])
            memberships_ok = memberships_ok and declared == members and row["record_count"] == str(len(members))
            if not members or not set(members) <= set(source):
                rules_ok = False
                continue
            group = frozenset(members)
            decision = approved.get(group)
            if len(members) > 1:
                actual_merges.add(group)
                if decision is None:
                    rules_ok = False
                    continue
            expected = expected_values(members, source, policy, decision, held_ids)
            # Compare JSON as lists so whitespace in JSON serialization is harmless.
            rules_ok = rules_ok and all(row[field] == value for field, value in expected.items() if field != "source_customer_ids")
        check("master_memberships", memberships_ok, len(master), "Declared source members agree with the crosswalk.")
        check("approved_groups_only", actual_merges == set(approved), len(actual_merges), "Every approved group is applied and every merged group is approved.")
        check("held_records_separate", all(len(members_by_master[mapping[old_id]]) == 1 for old_id in held_ids), len(held_ids), "Unsure and keep-separate records are not merged.")
        check("survivorship_values", rules_ok, len(master) * len(MASTER_FIELDS), "Values follow every field rule, including address bundles and consent.")

        expected_pairs = {(master_id, field) for master_id in master_by_id for field in MASTER_FIELDS}
        provenance_pairs = [(row["master_id"], row["field"]) for row in provenance]
        coverage = len(provenance_pairs) == len(set(provenance_pairs)) and set(provenance_pairs) == expected_pairs
        check("provenance_coverage", coverage, len(provenance), "Every master field has exactly one provenance row.")
        provenance_ok = True
        for row in provenance:
            master_id, field = row["master_id"], row["field"]
            valid = master_id in master_by_id and field in policy["survivorship"]["fields"]
            if valid:
                valid = row["value"] == master_by_id[master_id][field]
                valid = valid and row["rule"] == policy["survivorship"]["fields"][field]
                valid = valid and bool(row["reason"].strip())
                selected = id_list(row["source_customer_ids"])
                valid = valid and set(selected) <= set(members_by_master[master_id])
                valid = valid and (not row["value"] or bool(selected))
            provenance_ok = provenance_ok and valid
        check("provenance_values", provenance_ok, len(provenance), "Provenance values, source IDs, reasons, and rule names agree.")

        order_schema = resolved_columns == order_columns + ORDER_META and unmatched_columns == resolved_columns
        check("order_schema", order_schema, len(resolved_columns), "Orders retain original columns and add link fields.")
        check("every_order_preserved", len(resolved) == len(orders) and
              [{field: row[field] for field in order_columns} for row in resolved] == orders,
              len(resolved), "All order rows, repeated IDs, values, and row order are retained.")
        links_ok = len(resolved) == len(orders)
        for index, row in enumerate(resolved, 1):
            expected_id = mapping.get(row["customer_id"], "")
            links_ok = links_ok and row["source_record"] == str(index) and row["master_id"] == expected_id
            links_ok = links_ok and row["link_status"] == ("matched" if expected_id else "unmatched")
        check("order_links", links_ok, len(resolved), "Each order links through the crosswalk or is explicitly unmatched.")
        expected_unmatched = [row for row in resolved if row["link_status"] == "unmatched"]
        check("unmatched_orders_reported", unmatched == expected_unmatched, len(unmatched), "The exception file is exactly the unmatched subset; no master IDs are invented.")
        counts = {
            "raw_customer_rows": len(raw), "source_customer_ids": len(original_ids),
            "master_records": len(master), "merged_groups": len(actual_merges),
            "held_separate_records": len(held_ids), "crosswalk_rows": len(crosswalk),
            "order_rows": len(orders), "matched_order_rows": len(resolved) - len(unmatched),
            "unmatched_order_rows": len(unmatched), "provenance_rows": len(provenance),
            "ai_demo_approved_groups": sum(row["approval_type"] == "ai_demo" for row in approved.values()),
            "human_approved_groups": sum(row["approval_type"] == "human" for row in approved.values()),
        }
    except (OSError, ValueError, KeyError, TypeError, csv.Error, yaml.YAMLError):
        check("valid_input_files", False, 0, "A required file, column, JSON list, or policy value is missing or invalid.")

    if expected_raw_hashes is not None:
        intact = all(Path(path).is_file() and file_hash(Path(path)) == digest for path, digest in expected_raw_hashes.items())
        check("raw_files_unchanged", intact, len(expected_raw_hashes), "Raw file bytes match the start of this pipeline run.")
    else:
        checks.append({"check": "raw_files_unchanged", "status": "not_checked", "count": 0,
                       "note": "Use pipeline.py to compare raw bytes before and after the full run."})
    if expected_frozen_hashes is not None:
        intact = all(Path(path).is_file() and file_hash(Path(path)) == digest for path, digest in expected_frozen_hashes.items())
        check("frozen_evaluation_inputs_unchanged", intact, len(expected_frozen_hashes),
              "Saved pair scores and labels match the start of this pipeline run.")
    report = {"status": "failed" if any(row["status"] == "fail" for row in checks) else "passed",
              "counts": counts, "checks": checks}
    with (out / "final_checks.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["check", "status", "count", "note"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(checks)
    (out / "final_checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    root = Path(__file__).resolve().parents[1]
    report = validate_outputs(root)
    print(f"Final checks: {report['status']}.")
    print("Saved aggregate checks in data/output/final_checks.csv and final_checks.json.")
    if report["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
