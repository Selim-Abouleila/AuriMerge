"""Score customer pairs with Splink. This script does not merge people."""

import hashlib
import json
import logging
from pathlib import Path

import duckdb
import pandas as pd
import splink
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on
import yaml


SEED = 42
FUZZY_LEVELS = [0.85]
ID_COLUMNS = ["customer_id_l", "customer_id_r"]
EVIDENCE_FIELDS = [
    "first_name_clean", "last_name_clean", "email_clean", "phone_clean",
    "birth_date_clean", "address_clean", "city_clean", "postal_code_clean",
    "country_clean",
]


def pair_id(left, right):
    """Use a stable pair ID, including when the two records are reversed."""
    encoded = json.dumps(sorted((str(left), str(right))), ensure_ascii=False).encode("utf-8")
    return "p_" + hashlib.sha256(encoded).hexdigest()[:20]


def load_customers(path):
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    columns = ["customer_id", *EVIDENCE_FIELDS]
    if not set(columns) <= set(frame.columns):
        raise ValueError("The matching input is missing required columns.")
    if frame.customer_id.str.strip().eq("").any() or not frame.customer_id.is_unique:
        raise ValueError("Matching needs a unique, nonblank customer ID on each row.")
    frame = frame[columns].sort_values("customer_id").reset_index(drop=True)
    # Missing values must not produce evidence of agreement.
    frame[EVIDENCE_FIELDS] = frame[EVIDENCE_FIELDS].replace("", None)
    return frame


def add_evidence(pairs, customers, candidate_rules):
    """Record equality flags without copying personal values into the queue."""
    result = pairs.copy()
    lookup = customers.set_index("customer_id").replace("", None)
    agreement = {}
    for field in EVIDENCE_FIELDS:
        left = result.customer_id_l.map(lookup[field])
        right = result.customer_id_r.map(lookup[field])
        both_present = left.notna() & right.notna()
        agreement[field] = both_present & left.eq(right)
        result["same_" + field.removesuffix("_clean")] = agreement[field]
        if field == "birth_date_clean":
            result["birth_date_conflict"] = both_present & left.ne(right)
    rule_count = pd.Series(0, index=result.index, dtype="int64")
    for rule in candidate_rules:
        fields = rule["exact_fields"]
        if not fields or not set(fields) <= set(EVIDENCE_FIELDS):
            raise ValueError("A candidate rule uses an unsupported field.")
        matches = pd.Series(True, index=result.index)
        for field in fields:
            matches &= agreement[field]
        rule_count += matches.astype(int)
    result["matched_rule_count"] = rule_count
    result["is_candidate"] = rule_count.gt(0)
    result.insert(0, "pair_id", [pair_id(left, right) for left, right in
                                 zip(result.customer_id_l, result.customer_id_r)])
    if not result.pair_id.is_unique:
        raise ValueError("The scored pairs contain a repeated pair identifier.")
    return result


def lookup_pair_scores(requested_pairs, score_file):
    """Look up any saved pair, including pairs outside the candidate rules."""
    requested = requested_pairs[ID_COLUMNS].copy().astype(str)
    requested["pair_id"] = [pair_id(left, right) for left, right in
                            zip(requested.customer_id_l, requested.customer_id_r)]
    scores = pd.read_csv(score_file, dtype={"customer_id_l": str, "customer_id_r": str})
    result = requested[["pair_id"]].merge(scores, on="pair_id", how="left", validate="many_to_one")
    if result.match_probability.isna().any():
        raise ValueError("A requested pair is not in this saved matching run.")
    return result


def run_matching(root):
    rules_path = root / "rules.yaml"
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    matching = rules["matching"]
    if matching["unique_id_column"] != "customer_id":
        raise ValueError("This project uses customer_id as its record key.")
    exact_fields = matching["comparisons"]["exact_fields"]
    fuzzy_fields = matching["comparisons"]["exact_or_fuzzy_fields"]
    compared_fields = [*exact_fields, *fuzzy_fields]
    if (not compared_fields or not set(compared_fields) <= set(EVIDENCE_FIELDS)
            or len(set(compared_fields)) != len(compared_fields)):
        raise ValueError("Comparison fields must be supported and must not repeat.")
    source = root / matching["input_file"]
    customers = load_customers(source)
    total_pairs = len(customers) * (len(customers) - 1) // 2
    if not 1 <= total_pairs <= 2_000_000:
        raise ValueError("This small-project matcher needs 2 to 2,000,000 possible pairs.")

    output_dir = root / "data/output"
    review_dir = root / "data/review"
    output_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(config={"threads": 1})
    db_api = DuckDBAPI(connection)
    registered = db_api.register(customers, dataset_display_name="customers")
    fuzzy_levels = matching["comparisons"].get("fuzzy_thresholds") or FUZZY_LEVELS
    comparisons = [
        cl.ExactMatch(field).configure(term_frequency_adjustments=True)
        for field in exact_fields
    ] + [
        cl.JaroWinklerAtThresholds(field, fuzzy_levels)
        for field in fuzzy_fields
    ]
    settings = SettingsCreator(
        link_type="dedupe_only", unique_id_column_name="customer_id",
        comparisons=comparisons,
        # All pairs are cheap here. This lets evaluation check missed candidates.
        blocking_rules_to_generate_predictions=["1 = 1"],
        retain_matching_columns=False,
        retain_intermediate_calculation_columns=False,
        max_iterations=100,
        em_convergence=0.0001,
        linker_uid="aurimerge",
    )
    # Never print matching rows or Splink's SQL/error details in routine logs.
    linker = Linker(registered, settings, log_level=logging.ERROR)
    prior_rules = [block_on("email_clean", "birth_date_clean"),
                   block_on("first_name_clean", "last_name_clean", "birth_date_clean")]
    linker.training.estimate_probability_two_random_records_match(prior_rules, recall=0.7)
    linker.training.estimate_u_using_random_sampling(
        max_pairs=total_pairs, seed=SEED, min_count_per_level=None, num_chunks=1,
    )
    for field in ("first_name_clean", "last_name_clean"):
        linker.training.estimate_parameters_using_expectation_maximisation(block_on(field))
    model_path = output_dir / "splink_model.json"
    model = linker.misc.save_model_to_json(str(model_path), overwrite=True)
    predictions = linker.inference.predict().as_pandas_dataframe()
    pairs = predictions[[*ID_COLUMNS, "match_weight", "match_probability"]].copy()
    del predictions
    if len(pairs) != total_pairs:
        raise ValueError("The matcher did not score every unordered pair.")
    pairs = pairs.sort_values(ID_COLUMNS).reset_index(drop=True)
    pairs = add_evidence(pairs, customers, matching["candidate_rules"])
    if not pairs.match_probability.between(0, 1).all():
        raise ValueError("The matcher produced an invalid probability.")
    pairs.to_csv(output_dir / "pair_scores.csv", index=False, lineterminator="\n")
    queue = pairs[pairs.is_candidate].sort_values(
        ["match_probability", *ID_COLUMNS], ascending=[False, True, True],
    )
    queue.to_csv(review_dir / "review_queue.csv", index=False, lineterminator="\n")
    missing_parameters = sum(
        not isinstance(level.get(parameter), (int, float))
        for comparison in model["comparisons"]
        for level in comparison["comparison_levels"]
        if not level.get("is_null_level", False)
        for parameter in ("m_probability", "u_probability")
    )
    summary = {
        "records": len(customers), "all_pairs": total_pairs,
        "candidate_pairs": len(queue), "outside_candidate_rules": total_pairs - len(queue),
        "seed": SEED, "splink_version": splink.__version__, "duckdb_version": duckdb.__version__,
        "fuzzy_comparison_levels": fuzzy_levels,
        "prior_rule_recall_assumption": 0.7,
        "training_blocks": ["first_name_clean", "last_name_clean"],
        "fuzzy_level_choice": "One starting fuzzy level avoids sparse training levels; no labels used.",
        "missing_or_unobserved_parameter_values": missing_parameters,
        "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "rules_sha256": hashlib.sha256(rules_path.read_bytes()).hexdigest(),
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "person_merges_performed": 0,
        "labels_used_for_training": 0,
    }
    (output_dir / "matching_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    connection.close()
    return summary


def main():
    root = Path(__file__).resolve().parents[1]
    try:
        summary = run_matching(root)
    except Exception as error:
        # Library errors can include SQL or data values; keep routine logs private.
        raise SystemExit(f"Matching failed ({type(error).__name__}). Check inputs, rules, and dependencies.") from None
    print(f"Customer records: {summary['records']}")
    print(f"All pairs scored: {summary['all_pairs']}")
    print(f"Candidate pairs for review: {summary['candidate_pairs']}")
    print(f"Unobserved or missing parameter values: {summary['missing_or_unobserved_parameter_values']}")
    print("Saved the private review queue, pair scores, and model. No person merges performed.")


if __name__ == "__main__":
    main()
