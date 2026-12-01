"""Apply recorded group decisions, choose surviving values, and link orders."""

import csv
from datetime import date
import hashlib
import json
from pathlib import Path

import yaml


SOURCE_FIELDS = [
    "customer_id", "first_name", "last_name", "email", "phone", "birth_date",
    "address", "city", "postal_code", "country", "signup_date",
    "marketing_consent", "loyalty_tier",
]
ADDRESS_FIELDS = ["address", "city", "postal_code", "country"]
METADATA_FIELDS = ["master_id", "anchor_customer_id", "source_customer_ids",
                   "record_count", "review_status", "approval_type"]
PROVENANCE_FIELDS = ["master_id", "field", "value", "source_customer_ids", "rule", "reason"]
STRATEGIES = {
    "master_id": "minimum_id_hash", "customer_id": "minimum_customer_id",
    "first_name": "anchor_clean", "last_name": "anchor_clean",
    "email": "first_nonempty_clean_by_anchor_rank",
    "phone": "first_nonempty_clean_by_anchor_rank",
    "birth_date": "unique_valid_birth_date",
    **dict.fromkeys(ADDRESS_FIELDS, "address_bundle_clean"),
    "signup_date": "earliest_known_valid_date",
    "marketing_consent": "false_wins_true_only_if_all_true",
    "loyalty_tier": "first_nonempty_clean_by_anchor_rank",
    "anchor_customer_id": "anchor_customer_id",
    "source_customer_ids": "sorted_source_ids_json",
    "record_count": "distinct_source_id_count",
    "review_status": "group_review_status", "approval_type": "group_approval_type",
}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        columns = reader.fieldnames or []
        rows = list(reader)
    if not columns or len(set(columns)) != len(columns):
        raise ValueError("A source file has missing or repeated headers.")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("A source CSV row has the wrong number of values.")
    return columns, rows


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def json_ids(ids):
    return json.dumps(sorted(ids), ensure_ascii=False, separators=(",", ":"))


def source_fingerprint(records):
    originals = [{field: row[field] for field in SOURCE_FIELDS} for row in records]
    originals.sort(key=lambda row: row["customer_id"])
    text = json.dumps(originals, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def group_id(ids):
    return "G_" + hashlib.sha256(json_ids(ids).encode("utf-8")).hexdigest()[:16]


def reviewed_groups(records, decisions, rules):
    lookup = {row["customer_id"]: row for row in records}
    if len(lookup) != len(records) or any(not key.strip() for key in lookup):
        raise ValueError("Prepared customer IDs must be unique and nonblank.")
    seen = set()
    groups = []
    for decision in decisions:
        try:
            ids = json.loads(decision["customer_ids"])
        except (json.JSONDecodeError, KeyError):
            raise ValueError("A decision needs a JSON list of customer IDs.") from None
        if (not isinstance(ids, list) or not all(isinstance(value, str) for value in ids)
                or len(ids) < 2 or len(set(ids)) != len(ids)):
            raise ValueError("A decision must name at least two different customer IDs.")
        if not set(ids) <= set(lookup) or seen.intersection(ids):
            raise ValueError("Review groups overlap or contain an unknown customer ID.")
        seen.update(ids)
        members = [lookup[key] for key in sorted(ids)]
        if decision.get("group_id") != group_id(ids):
            raise ValueError("A review group identifier does not match its members.")
        if decision.get("source_fingerprint") != source_fingerprint(members):
            raise ValueError("A reviewed source record changed; review its group again.")
        if decision.get("policy_version") != str(rules["policy_version"]):
            raise ValueError("A review decision uses a different policy version.")
        action = decision.get("decision")
        if action not in rules["review"]["decisions"]:
            raise ValueError("A review decision is not supported by the policy.")
        if not decision.get("reason", "").strip() or not decision.get("reviewer", "").strip():
            raise ValueError("Every group needs a reviewer and a reason.")
        if action == "merge":
            approval = decision.get("approval_type")
            if approval not in rules["review"]["allowed_approval_types"]:
                raise ValueError("A merge has no permitted approval type.")
            if not decision.get("approver", "").strip():
                raise ValueError("A merge needs a recorded approver.")
            for field in ("reviewed_at", "approved_at"):
                try:
                    date.fromisoformat(decision.get(field, ""))
                except ValueError:
                    raise ValueError("A merge needs valid review and approval dates.") from None
            human = decision.get("human_confirmed", "").lower()
            if approval == "ai_demo":
                if not rules["review"].get("ai_demo_authorization") or human != "false":
                    raise ValueError("AI demo approval must be authorised and must not claim human confirmation.")
            elif human != "true" or decision["approver"].casefold().startswith("codex ai"):
                raise ValueError("Human approval needs a human approver and confirmation.")
            known_dates = {row["birth_date_clean"] for row in members if row["birth_date_clean"]}
            if len(known_dates) > 1:
                raise ValueError("A merge contains conflicting known birth dates.")
            groups.append((members, "merged", approval))
        else:
            # Unsure and keep-separate decisions never join records.
            groups.extend(([member], "held_separate", "not_required") for member in members)
    groups.extend(([row], "single", "not_required") for key, row in sorted(lookup.items()) if key not in seen)
    return groups


def survive(members, status, approval, policy):
    ids = sorted(row["customer_id"] for row in members)
    suffix = policy["clean_suffix"]
    rank = sorted(members, key=lambda row: (
        -sum(bool(row[field]) for field in policy["anchor"]["score_fields"]), row["customer_id"],
    ))
    anchor = rank[0]
    # Stable sorting keeps anchor rank as the address tie-breaker.
    address = sorted(rank, key=lambda row: -sum(
        bool(row[field]) for field in policy["address_bundle"]["score_fields"]
    ))[0]
    master_id = policy["master_id"]["prefix"] + hashlib.sha256(ids[0].encode("utf-8")).hexdigest()[:policy["master_id"]["hex_characters"]]
    master = {}
    provenance = []
    for field, rule in policy["fields"].items():
        sources = ids
        reason = "Computed from the recorded group membership."
        if rule == "minimum_id_hash":
            value, sources = master_id, [ids[0]]
        elif rule == "minimum_customer_id":
            value, sources = ids[0], [ids[0]]
        elif rule == "anchor_customer_id":
            value, sources = anchor["customer_id"], [anchor["customer_id"]]
            reason = "Most complete clean row; a tie uses the smallest customer ID."
        elif rule == "sorted_source_ids_json":
            value = json_ids(ids)
        elif rule == "distinct_source_id_count":
            value = str(len(ids))
        elif rule == "group_review_status":
            value = status
            reason = "Recorded decision applied; unresolved groups stay separate."
        elif rule == "group_approval_type":
            value = approval
            reason = "Approval provenance for the merge; no merge approval needed for a single record."
        elif rule in {"anchor_clean", "address_bundle_clean"}:
            chosen = anchor if rule == "anchor_clean" else address
            value, sources = chosen[field + suffix], [chosen["customer_id"]]
            reason = "Chosen from the name anchor." if rule == "anchor_clean" else "Chosen with the whole address bundle from one source row."
        elif rule == "first_nonempty_clean_by_anchor_rank":
            chosen = next((row for row in rank if row[field + suffix]), None)
            value = chosen[field + suffix] if chosen else ""
            sources = [chosen["customer_id"]] if chosen else ids
            reason = "First nonempty value in anchor rank; no reliable update date is available."
            if len({row[field + suffix] for row in members if row[field + suffix]}) > 1:
                reason += " Conflicting source values were resolved by this rule."
        elif rule == "unique_valid_birth_date":
            values = {row[field + suffix] for row in members if row[field + suffix]}
            if len(values) > 1:
                raise ValueError("Conflicting birth dates cannot survive a merge.")
            value = next(iter(values), "")
            sources = [row["customer_id"] for row in members if row[field + suffix] == value] if value else ids
            reason = "The only known unambiguous date; no date is inferred from ambiguous values."
        elif rule == "earliest_known_valid_date":
            values = [row[field + suffix] for row in members if row[field + suffix]]
            value = min(values, default="")
            sources = [row["customer_id"] for row in members if row[field + suffix] == value] if value else ids
            reason = "Earliest known valid date; blank or ambiguous dates cannot prove the true earliest date."
        elif rule == "false_wins_true_only_if_all_true":
            values = [row[field + suffix] for row in members]
            value = "false" if "false" in values else "true" if all(item == "true" for item in values) else ""
            sources = [row["customer_id"] for row in members if row[field + suffix] == "false"] if value == "false" else ids
            reason = "Any false wins; true needs true on every source; otherwise consent stays unknown."
        else:
            raise ValueError("The policy contains an unsupported field rule.")
        if value == "":
            sources = ids
            reason += " Value left blank; no eligible known value was selected."
        master[field] = value
        provenance.append({"master_id": master_id, "field": field, "value": value,
                           "source_customer_ids": json_ids(sources), "rule": rule, "reason": reason})
    return master, provenance


def build(root):
    rules = yaml.safe_load((root / "rules.yaml").read_text(encoding="utf-8"))
    policy = rules["survivorship"]
    if policy["fields"] != STRATEGIES:
        raise ValueError("Every master field needs a supported survivorship rule.")
    if (policy["clean_suffix"] != "_clean" or policy["empty_result"] != "blank_with_reason"
            or policy["conflicting_known_birth_dates"] != "reject_merge"
            or policy["anchor"]["strategy"] != "most_complete_clean_row"
            or policy["anchor"]["tie_break"] != "customer_id_ascending"
            or policy["address_bundle"]["strategy"] != "most_complete_clean_bundle"
            or policy["address_bundle"]["tie_break"] != "anchor_rank"
            or policy["master_id"]["key"] != "minimum_customer_id"
            or policy["master_id"]["hash"] != "sha256"):
        raise ValueError("The policy requests an unsupported selection method.")
    if not isinstance(policy["master_id"]["hex_characters"], int) or not 12 <= policy["master_id"]["hex_characters"] <= 64:
        raise ValueError("The master ID hash length must be between 12 and 64.")
    prepared_fields, prepared = read_csv(root / "data/output/customers_prepared.csv")
    clean_fields, records = read_csv(root / "data/output/customers_standardised.csv")
    if prepared_fields != SOURCE_FIELDS or not set(SOURCE_FIELDS) <= set(clean_fields):
        raise ValueError("The source customer columns do not match the project schema.")
    if [{field: row[field] for field in SOURCE_FIELDS} for row in records] != prepared:
        raise ValueError("Original fields in prepared and standardised data differ.")
    for field in (*policy["anchor"]["score_fields"], *policy["address_bundle"]["score_fields"]):
        if field not in clean_fields or not field.endswith("_clean"):
            raise ValueError("A completeness rule uses an unknown clean field.")
    for row in records:
        for field in ("birth_date_clean", "signup_date_clean"):
            if row[field]:
                try:
                    if date.fromisoformat(row[field]).isoformat() != row[field]:
                        raise ValueError
                except ValueError:
                    raise ValueError("A cleaned date is not a valid ISO date.") from None
    _, decisions = read_csv(root / rules["review"]["decision_file"])
    groups = reviewed_groups(records, decisions, rules)
    masters, crosswalk, provenance = [], [], []
    for members, status, approval in groups:
        master, audit = survive(members, status, approval, policy)
        masters.append(master)
        provenance.extend(audit)
        crosswalk.extend({"old_id": row["customer_id"], "master_id": master["master_id"]} for row in members)
    if len({row["master_id"] for row in masters}) != len(masters):
        raise ValueError("Two customer groups produced the same master ID.")
    mapping = {row["old_id"]: row["master_id"] for row in crosswalk}
    if len(mapping) != len(records):
        raise ValueError("The crosswalk must cover each source customer exactly once.")
    order_fields, orders = read_csv(root / "data/raw/orders.csv")
    extra_fields = ["source_record", "master_id", "link_status"]
    if set(order_fields).intersection(extra_fields):
        raise ValueError("The order source already contains generated column names.")
    resolved = []
    for number, order in enumerate(orders, 1):
        master_id = mapping.get(order["customer_id"], "")
        resolved.append({**order, "source_record": str(number), "master_id": master_id,
                         "link_status": "matched" if master_id else "unmatched"})
    unmatched = [row for row in resolved if row["link_status"] == "unmatched"]
    output = root / "data/output"
    write_csv(output / "customer_master.csv", list(policy["fields"]), sorted(masters, key=lambda row: row["master_id"]))
    write_csv(output / "crosswalk.csv", ["old_id", "master_id"], sorted(crosswalk, key=lambda row: row["old_id"]))
    write_csv(output / "orders_resolved.csv", order_fields + extra_fields, resolved)
    write_csv(output / "unmatched_orders.csv", order_fields + extra_fields, unmatched)
    write_csv(output / "field_provenance.csv", PROVENANCE_FIELDS, sorted(provenance, key=lambda row: (row["master_id"], row["field"])))
    summary = {"source_customers": len(records), "master_customers": len(masters),
               "merged_groups": sum(row["review_status"] == "merged" for row in masters),
               "held_separate_customers": sum(row["review_status"] == "held_separate" for row in masters),
               "crosswalk_rows": len(crosswalk), "orders": len(orders), "unmatched_orders": len(unmatched),
               "provenance_rows": len(provenance), "approval_basis": "recorded_group_decisions"}
    (output / "master_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    summary = build(Path(__file__).resolve().parents[1])
    print(f"Customer records: {summary['source_customers']} -> {summary['master_customers']} masters")
    print(f"Approved merge groups applied: {summary['merged_groups']}")
    print(f"Customers held separate: {summary['held_separate_customers']}")
    print(f"Orders preserved: {summary['orders']}; unmatched: {summary['unmatched_orders']}")
    print(f"Surviving field values with provenance: {summary['provenance_rows']}")


if __name__ == "__main__":
    main()
