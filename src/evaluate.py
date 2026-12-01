"""Tune on one labelled group, then check a separate evaluation group."""

from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path


class MissingLabelsError(ValueError):
    """The review is not yet sufficient for a tuning and evaluation run."""


def pair_key(left, right):
    if not left or not right or left == right:
        raise ValueError("Pairs must contain two different, nonempty customer IDs.")
    return tuple(sorted((left, right)))


def read_pairs(labels_path, scores_path):
    """Join reference labels to frozen scores without printing customer values."""
    required = {"customer_id_l", "customer_id_r", "label", "split",
                "label_source", "reviewer", "reason"}
    pairs = {}
    ids_by_split = {"tune": set(), "evaluate": set()}
    with labels_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if not required <= set(reader.fieldnames or []):
            raise ValueError("The label file is missing required columns.")
        weighted = "sample_weight" in reader.fieldnames
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("A label row has the wrong number of values.")
            key = pair_key(row["customer_id_l"], row["customer_id_r"])
            if key in pairs:
                raise ValueError("The label file repeats an unordered pair, possibly across splits.")
            label = row["label"].strip().lower()
            if label not in {"0", "1", "", "unsure"}:
                raise ValueError("Labels must be 0, 1, blank, or unsure.")
            split = row["split"].strip()
            if split not in {"tune", "evaluate"}:
                raise ValueError("Each label row needs the split tune or evaluate.")
            ids_by_split[split].update(key)
            if label in {"0", "1"} and any(not row[name].strip() for name in
                                           ("label_source", "reviewer", "reason")):
                raise ValueError("Confirmed labels need their source, reviewer, and reason.")
            try:
                weight = float(row["sample_weight"]) if weighted else 1.0
            except ValueError:
                raise ValueError("Sample weights must be positive finite numbers.") from None
            if not math.isfinite(weight) or weight <= 0:
                raise ValueError("Sample weights must be positive finite numbers.")
            human = row.get("human_confirmed", "false").strip().lower()
            if human not in {"", "0", "1", "true", "false"}:
                raise ValueError("Human confirmation must be true/false or 0/1.")
            pairs[key] = {"label": int(label) if label in {"0", "1"} else None,
                          "split": split, "label_source": row["label_source"].strip(),
                          "human_confirmed": human in {"1", "true"}, "weight": weight}
    if ids_by_split["tune"] & ids_by_split["evaluate"]:
        raise ValueError("A customer ID appears in both tuning and evaluation groups.")

    score_columns = {"customer_id_l", "customer_id_r", "match_probability", "is_candidate"}
    found = set()
    with scores_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if not score_columns <= set(reader.fieldnames or []):
            raise ValueError("The score file is missing required columns.")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("A score row has the wrong number of values.")
            key = pair_key(row["customer_id_l"], row["customer_id_r"])
            if key not in pairs:
                continue
            if key in found:
                raise ValueError("The score file repeats a labelled unordered pair.")
            try:
                probability = float(row["match_probability"])
            except ValueError:
                raise ValueError("Match probabilities must be finite numbers from 0 to 1.") from None
            if not math.isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError("Match probabilities must be finite numbers from 0 to 1.")
            candidate = row["is_candidate"].strip().lower()
            if candidate not in {"0", "1", "true", "false"}:
                raise ValueError("Candidate flags must be 0/1 or true/false.")
            pairs[key].update(probability=probability, is_candidate=candidate in {"1", "true"})
            found.add(key)
    if found != set(pairs):
        raise ValueError("Some labelled pairs have no model score.")
    return list(pairs.values()), weighted


def metrics(pairs, threshold, weighted=False):
    """A blocked-out pair is always predicted as a nonmatch."""
    counts = dict.fromkeys(("tp", "fp", "fn", "tn"), 0)
    for pair in pairs:
        predicted = threshold is not None and pair["is_candidate"] and pair["probability"] >= threshold
        outcome = ("tp" if predicted else "fn") if pair["label"] else ("fp" if predicted else "tn")
        counts[outcome] += pair["weight"] if weighted else 1
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    return {**counts,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None}


def choose_threshold(tuning_pairs, weighted=False):
    # None means reject every pair. Include it so weak evidence never forces a match.
    thresholds = [None] + sorted({pair["probability"] for pair in tuning_pairs if pair["is_candidate"]})
    def rank(threshold):
        result = metrics(tuning_pairs, threshold, weighted)
        return (result["f1"] or 0, result["precision"] or 0,
                math.inf if threshold is None else threshold)
    return max(thresholds, key=rank)


def sensitivity_bounds(decided, unresolved, threshold, weighted=False):
    """Vary only unresolved labels, keeping the model and threshold fixed."""
    counts = metrics(decided, threshold, weighted)
    unknown_match = unknown_nonmatch = 0
    for pair in unresolved:
        weight = pair["weight"] if weighted else 1
        predicted = threshold is not None and pair["is_candidate"] and pair["probability"] >= threshold
        if predicted:
            unknown_match += weight
        else:
            unknown_nonmatch += weight
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    predicted_positive = tp + fp + unknown_match
    precision = {
        "min": tp / predicted_positive if predicted_positive else None,
        "max": (tp + unknown_match) / predicted_positive if predicted_positive else None,
    }
    worst_denominator = tp + fn + unknown_nonmatch
    best_denominator = tp + fn + unknown_match
    # If there are no known positives, some label assignments have undefined recall.
    # The bounds below cover the assignments where recall can be calculated.
    recall = {
        "min": tp / worst_denominator if worst_denominator else (1.0 if unknown_match else None),
        "max": (tp + unknown_match) / best_denominator if best_denominator else (0.0 if unknown_nonmatch else None),
    }
    return {"unresolved_predicted_match": unknown_match,
            "unresolved_predicted_nonmatch": unknown_nonmatch,
            "precision": precision, "recall": recall,
            "recall_can_be_undefined": tp + fn == 0}


def evaluate_pairs(pairs, weighted=False):
    confirmed = [pair for pair in pairs if pair["label"] is not None]
    splits = {name: [pair for pair in confirmed if pair["split"] == name]
              for name in ("tune", "evaluate")}
    for name, group in splits.items():
        if {pair["label"] for pair in group} != {0, 1}:
            raise MissingLabelsError(f"The {name} group needs decided examples of both label classes before metrics can be computed.")
    threshold = choose_threshold(splits["tune"], weighted)
    unresolved_evaluation = [pair for pair in pairs if pair["split"] == "evaluate" and pair["label"] is None]
    sensitivity = {
        "unresolved_pairs": len(unresolved_evaluation),
        "bounds": sensitivity_bounds(splits["evaluate"], unresolved_evaluation, threshold),
        "meaning": "Keep the decided reference labels and threshold fixed, then allow each unresolved label to be either 0 or 1. These are sensitivity bounds, not confidence intervals.",
    }
    if weighted:
        sensitivity["weighted_bounds"] = sensitivity_bounds(
            splits["evaluate"], unresolved_evaluation, threshold, weighted=True)

    def describe(group):
        result = {"pairs": len(group), "positive_labels": sum(pair["label"] for pair in group),
                  "negative_labels": sum(pair["label"] == 0 for pair in group),
                  "noncandidate_pairs": sum(not pair["is_candidate"] for pair in group),
                  "metrics": metrics(group, threshold)}
        if weighted:
            result["weighted_metrics"] = metrics(group, threshold, weighted=True)
        return result

    human_count = sum(pair.get("human_confirmed", False) for pair in confirmed)
    ai_count = sum(pair["label_source"] == "ai_review" for pair in confirmed)
    provisional = human_count != len(confirmed)
    return {
        "status": "provisional_reference_agreement" if provisional else "evaluated_against_human_confirmed_labels",
        "reference_status": "AI-assisted labels; human checking is pending." if ai_count and provisional else
                            "These metrics use the supplied reference labels; source truth is not established by this script.",
        "provisional": provisional,
        "threshold": threshold,
        "threshold_action": "reject_all" if threshold is None else "compare_probability",
        "selection_rule": "Maximise tuning F1, then precision, then the higher threshold; never use evaluation labels for tuning.",
        "selection_uses_weights": weighted,
        "labelled_sample_pairs": len(pairs),
        "confirmed_pairs": len(confirmed),
        "human_confirmed_pairs": human_count,
        "ai_labelled_pairs": ai_count,
        "excluded_unsure_or_blank": len(pairs) - len(confirmed),
        "label_sources": dict(Counter(pair["label_source"] for pair in confirmed)),
        "tuning": describe(splits["tune"]),
        "evaluation": describe(splits["evaluate"]),
        "candidate_only_evaluation": describe([pair for pair in splits["evaluate"] if pair["is_candidate"]]),
        "evaluation_sensitivity": sensitivity,
        "scope": "These metrics describe the supplied labelled sample. They are not whole-dataset precision or recall.",
        "limits": [
            "The accuracy of the reference labels has not been independently established by this script.",
            "An enriched or nonrandom sample can bias precision and recall. Supplied weights require a documented sampling design.",
            "A small labelled sample and large sampling weights can make precision and recall unstable.",
            "Excluding hard uncertain cases can overstate performance.",
            "Candidate-only metrics with no negative reference labels cannot test false-positive behavior.",
            "Noncandidate pairs count as predicted nonmatches in the main metrics.",
            "Null metrics mean the relevant denominator is zero.",
            "Pair-level metrics do not measure the quality of merged customer groups.",
        ],
    }


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    labels = root / "data/review/labelled_pairs.csv"
    scores = root / "data/output/pair_scores.csv"
    output = root / "data/output/evaluation_metrics.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not labels.is_file() or not scores.is_file():
            raise ValueError("The label file and model scores must exist before evaluation.")
        pairs, weighted = read_pairs(labels, scores)
        report = evaluate_pairs(pairs, weighted)
        report["input_hashes"] = {"labels_sha256": file_hash(labels), "scores_sha256": file_hash(scores)}
    except MissingLabelsError as error:
        report = {"status": "awaiting_labels", "reason": str(error),
                  "labelled_sample_pairs": len(pairs),
                  "excluded_unsure_or_blank": sum(pair["label"] is None for pair in pairs)}
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("Evaluation is waiting for enough decided labels in both groups. No metrics were computed.")
        return
    except (ValueError, csv.Error) as error:
        report = {"status": "not_evaluated", "reason": str(error)}
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        raise SystemExit("Evaluation not run: " + str(error)) from None
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Decided labelled pairs: {report['confirmed_pairs']}")
    print(f"Human-confirmed pairs: {report['human_confirmed_pairs']}")
    print(f"Excluded unsure or blank labels: {report['excluded_unsure_or_blank']}")
    print(f"Threshold from tuning labels: {report['threshold']}")
    result = report["evaluation"]["metrics"]
    prefix = "Provisional reference agreement" if report["provisional"] else "Held-out reference agreement"
    print(f"{prefix} precision: {result['precision']}")
    print(f"{prefix} recall: {result['recall']}")
    sensitivity = report["evaluation_sensitivity"]
    print(f"Unresolved evaluation pairs: {sensitivity['unresolved_pairs']}")
    print(f"Reference recall sensitivity: {sensitivity['bounds']['recall']['min']} to {sensitivity['bounds']['recall']['max']}")
    print("Saved aggregate report: data/output/evaluation_metrics.json")


if __name__ == "__main__":
    main()
