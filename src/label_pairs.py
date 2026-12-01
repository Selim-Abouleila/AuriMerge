"""Prepare 100 blind review pairs. This script never chooses a label."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import random
import re
import unicodedata

import pandas as pd


SPLITS = ("tune", "evaluate")
STRATA = ("higher_candidate", "lower_candidate", "noncandidate")
SOURCE_FIELDS = (
    "first_name", "last_name", "email", "phone", "birth_date", "address",
    "city", "postal_code", "country",
)
LABEL_FIELDS = ("label", "label_source", "reviewer", "reason", "human_confirmed")


def split_customers(scores, seed):
    """Keep candidate-connected customers together when both splits can work."""
    left, right = "customer_id_l", "customer_id_r"
    ids = sorted(set(scores[left]) | set(scores[right]))
    parent = {customer_id: customer_id for customer_id in ids}

    def find(customer_id):
        while parent[customer_id] != customer_id:
            parent[customer_id] = parent[parent[customer_id]]
            customer_id = parent[customer_id]
        return customer_id

    candidates = scores.loc[scores.is_candidate, [left, right]]
    for first, second in candidates.itertuples(index=False, name=None):
        parent[find(first)] = find(second)
    groups = defaultdict(list)
    for customer_id in ids:
        groups[find(customer_id)].append(customer_id)
    edge_counts = Counter(find(value) for value in candidates[left])
    components = list(groups.items())
    random.Random(seed).shuffle(components)
    components.sort(key=lambda item: (-edge_counts[item[0]], -len(item[1])))
    assignments = {}
    sizes = dict.fromkeys(SPLITS, 0)
    edges = dict.fromkeys(SPLITS, 0)
    for component, members in components:
        if edge_counts[component]:
            split = min(SPLITS, key=lambda value: (edges[value], sizes[value]))
        else:
            split = min(SPLITS, key=lambda value: sizes[value])
        for customer_id in members:
            assignments[customer_id] = split
        sizes[split] += len(members)
        edges[split] += edge_counts[component]

    def populations(mapping):
        first = scores[left].map(mapping)
        second = scores[right].map(mapping)
        return {
            split: scores.loc[first.eq(split) & second.eq(split)].copy()
            for split in SPLITS
        }

    def usable(parts):
        enough_pairs = all(len(parts[split]) >= 50 for split in SPLITS)
        enough_candidates = len(candidates) < 2 or all(
            parts[split].is_candidate.any() for split in SPLITS
        )
        return enough_pairs and enough_candidates

    parts = populations(assignments)
    method = "candidate_connected_components"
    if not usable(parts):
        method = "customer_id_fallback"
        for attempt in range(20):
            shuffled = ids.copy()
            random.Random(seed + attempt).shuffle(shuffled)
            assignments = {
                customer_id: SPLITS[index >= len(ids) // 2]
                for index, customer_id in enumerate(shuffled)
            }
            parts = populations(assignments)
            if usable(parts):
                break
        else:
            raise ValueError("Cannot make two useful 50-pair review splits.")
    metadata = {
        "method": method,
        "customer_counts": dict(Counter(assignments.values())),
        "candidate_components": len(components),
        "largest_component_customers": max(map(len, groups.values())),
        "excluded_cross_split_pairs": len(scores) - sum(map(len, parts.values())),
        "customer_ids_disjoint": True,
        "limitation": (
            "Splits share no customer IDs. Candidate components are not known true identities. "
            "An ID fallback may separate records belonging to the same person. "
            "Weights describe the within-split scored pair populations, not all original pairs."
        ),
    }
    return parts, metadata


def sample_split(population, split, seed):
    candidate_weights = population.loc[population.is_candidate, "match_weight"]
    median = float(candidate_weights.median()) if len(candidate_weights) else None
    pools = {
        "higher_candidate": population.loc[
            population.is_candidate & population.match_weight.ge(median if median is not None else 0)
        ],
        "lower_candidate": population.loc[
            population.is_candidate & population.match_weight.lt(median if median is not None else 0)
        ],
        "noncandidate": population.loc[~population.is_candidate],
    }
    counts = {name: len(pool) for name, pool in pools.items()}
    candidate_count = counts[STRATA[0]] + counts[STRATA[1]]
    if candidate_count < 50 and counts["noncandidate"] >= 50 - candidate_count:
        # With few candidates, review all of them and fill the remaining slots.
        requested = {
            "higher_candidate": counts["higher_candidate"],
            "lower_candidate": counts["lower_candidate"],
            "noncandidate": 50 - candidate_count,
        }
    else:
        requested = dict(zip(STRATA, (15, 15, 20)))
    selected = {name: min(counts[name], requested[name]) for name in STRATA}
    while sum(selected.values()) < 50:
        available = [name for name in STRATA if selected[name] < counts[name]]
        if not available:
            raise ValueError("Too few eligible pairs to complete a split.")
        for name in available:
            if sum(selected.values()) == 50:
                break
            selected[name] += 1

    samples = []
    summary = {}
    for index, name in enumerate(STRATA):
        total, number = counts[name], selected[name]
        summary[name] = {"population_count": total, "sample_count": number}
        if not number:
            continue
        pool = pools[name].sort_values(["customer_id_l", "customer_id_r"])
        positions = random.Random(seed + index).sample(range(total), number)
        sample = pool.iloc[positions].copy()
        sample["split"] = split
        sample["stratum"] = name
        sample["population_count"] = total
        sample["inclusion_probability"] = number / total
        sample["sample_weight"] = total / number
        samples.append(sample)
    summary["candidate_weight_median"] = median
    summary["sample_count"] = sum(selected.values())
    return pd.concat(samples, ignore_index=True), summary


def normal_text(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def edit_similarity(first, second):
    """One minus edit distance divided by the longer text length."""
    previous = list(range(len(second) + 1))
    for row, character in enumerate(first, 1):
        current = [row]
        for column, other in enumerate(second, 1):
            current.append(min(current[-1] + 1, previous[column] + 1,
                               previous[column - 1] + (character != other)))
        previous = current
    return round(1 - previous[-1] / max(len(first), len(second)), 4)


def comparison(first, second, similarity=True):
    present = bool(first and second)
    result = {"missing_l": not bool(first), "missing_r": not bool(second),
              "equal": first == second if present else None}
    if similarity:
        result["edit_similarity"] = edit_similarity(first, second) if present else None
    return result


def possible_dates(value):
    text = value.strip()
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
        formats = ("%Y-%m-%d",)
    elif re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", text):
        formats = ("%Y/%m/%d",)
    elif re.fullmatch(r"\d{1,2}-\d{1,2}-\d{4}", text):
        formats = ("%d-%m-%Y", "%m-%d-%Y")
    elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        formats = ("%d/%m/%Y", "%m/%d/%Y")
    else:
        return set()
    result = set()
    for form in formats:
        try:
            result.add(datetime.strptime(text, form).date())
        except ValueError:
            pass
    return result


def blind_card(pair_id, left, right):
    fields = {}
    for name in ("first_name", "last_name", "address", "city"):
        fields[name] = comparison(normal_text(left[name]), normal_text(right[name]))
    # Original fields still help when a cleaned value was left blank.
    username = lambda value: normal_text(value).partition("@")[0]
    fields["email_username_original"] = comparison(username(left["email"]), username(right["email"]))
    fields["phone_clean"] = comparison(left["phone_clean"], right["phone_clean"])
    digits = lambda value: re.sub(r"\D", "", value)
    fields["phone_original"] = comparison(digits(left["phone"]), digits(right["phone"]))
    for name in ("postal_code", "country"):
        fields[name + "_clean"] = comparison(left[name + "_clean"], right[name + "_clean"], False)
        fields[name + "_original"] = comparison(normal_text(left[name]), normal_text(right[name]), False)
    first_dates, second_dates = possible_dates(left["birth_date"]), possible_dates(right["birth_date"])
    fields["birth_date"] = {
        "missing_l": not bool(left["birth_date"].strip()),
        "missing_r": not bool(right["birth_date"].strip()),
        "valid_interpretations_l": len(first_dates),
        "valid_interpretations_r": len(second_dates),
        "any_interpretation_agrees": bool(first_dates & second_dates)
        if first_dates and second_dates else None,
        "known_date_conflict": len(first_dates) == len(second_dates) == 1
        and not bool(first_dates & second_dates),
    }
    return {"pair_id": pair_id, "comparisons": fields}


def prepare_review(scores, customers, seed):
    columns = ["customer_id_l", "customer_id_r", "match_weight", "match_probability", "is_candidate"]
    if not set(columns) <= set(scores):
        raise ValueError("The score file is missing required columns.")
    scores = scores[columns].copy()
    truth_values = {"true": True, "false": False, "1": True, "0": False}
    flags = scores.is_candidate.astype(str).str.lower().map(truth_values)
    if flags.isna().any():
        raise ValueError("Candidate flags must be true or false.")
    scores["is_candidate"] = flags.astype(bool)
    for column in ("match_weight", "match_probability"):
        scores[column] = pd.to_numeric(scores[column], errors="raise")
    if scores[["match_weight", "match_probability"]].isna().any().any():
        raise ValueError("A pair score is missing.")
    swap = scores.customer_id_l.gt(scores.customer_id_r)
    scores.loc[swap, ["customer_id_l", "customer_id_r"]] = scores.loc[
        swap, ["customer_id_r", "customer_id_l"]
    ].to_numpy()
    if scores.customer_id_l.eq(scores.customer_id_r).any() or scores.duplicated(
        ["customer_id_l", "customer_id_r"]
    ).any():
        raise ValueError("Score pairs must be unique and must not compare a row with itself.")
    if not customers.customer_id.is_unique:
        raise ValueError("The customer IDs must be unique before sampling.")
    lookup = customers.set_index("customer_id").to_dict("index")
    if not (set(scores.customer_id_l) | set(scores.customer_id_r)) <= set(lookup):
        raise ValueError("A scored pair refers to a missing customer.")

    populations, split_summary = split_customers(scores, seed)
    samples, summary = [], {}
    for index, split in enumerate(SPLITS):
        sample, details = sample_split(populations[split], split, seed + 100 * index)
        samples.append(sample)
        summary[split] = details
    labelled = pd.concat(samples, ignore_index=True)
    # Random pair IDs prevent the blind card order from revealing score strata.
    order = list(range(len(labelled)))
    random.Random(seed + 500).shuffle(order)
    labelled = labelled.iloc[order].reset_index(drop=True)
    labelled.insert(0, "pair_id", [f"P{number:03d}" for number in range(1, len(labelled) + 1)])
    for field in LABEL_FIELDS:
        labelled[field] = ""
    cards, human_rows = [], []
    for row in labelled.itertuples(index=False):
        left, right = lookup[row.customer_id_l], lookup[row.customer_id_r]
        cards.append(blind_card(row.pair_id, left, right))
        human = {"pair_id": row.pair_id, **dict.fromkeys(LABEL_FIELDS, "")}
        for side, values in (("l", left), ("r", right)):
            human.update({field + "_" + side: values[field] for field in SOURCE_FIELDS})
        human_rows.append(human)
    split_ids = {
        split: set(labelled.loc[labelled.split.eq(split), "customer_id_l"])
        | set(labelled.loc[labelled.split.eq(split), "customer_id_r"])
        for split in SPLITS
    }
    if split_ids["tune"] & split_ids["evaluate"]:
        raise ValueError("The review splits share customer IDs.")
    metadata = {
        "seed": seed, "score_rows": len(scores), "sample_rows": len(labelled),
        "splitting": split_summary, "strata": summary,
        "sampling_note": "Candidates use the within-split candidate median. With fewer than 50 candidates, all are included when the split has enough noncandidates. Remaining places are random noncandidates. Otherwise start with 15 higher, 15 lower, 20 noncandidate pairs and fill shortages reproducibly.",
        "weight_note": "Within each split/stratum, inclusion_probability=n/N and sample_weight=N/n. Cross-split pairs are excluded; random outside pairs may contain no real matches. Do not claim strong global recall from this small sample.",
        "label_note": "All labels are blank. Human or explicitly disclosed assistant review must supply labels independently of model scores. Unknown cases should stay unsure.",
    }
    return labelled, metadata, cards, pd.DataFrame(human_rows)


def apply_human_review(review_dir):
    """Copy checked labels back without changing pairs, splits, or weights."""
    labels_path = review_dir / "labelled_pairs.csv"
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    human = pd.read_csv(review_dir / "human_review.csv", dtype=str, keep_default_na=False)
    required = {"pair_id", *LABEL_FIELDS}
    if not required <= set(labels) or not required <= set(human):
        raise ValueError("The review files are missing label columns.")
    if not labels.pair_id.is_unique or not human.pair_id.is_unique:
        raise ValueError("Review pair IDs must be unique.")
    if set(labels.pair_id) != set(human.pair_id):
        raise ValueError("The human review must contain the same pair IDs as the saved sample.")
    flags = human.human_confirmed.str.strip().str.lower()
    if not flags.isin(["", "false", "true", "0", "1"]).all():
        raise ValueError("Human confirmation must be true or false.")
    checked = human.loc[flags.isin(["true", "1"])].copy()
    for row in checked.itertuples(index=False):
        if row.label.strip() not in {"0", "1", "unsure"}:
            raise ValueError("Checked labels must be 0, 1, or unsure.")
        if not row.reason.strip() or not row.reviewer.strip():
            raise ValueError("A human check needs a reviewer name and a reason.")
        if row.reviewer.strip().casefold().startswith("codex ai"):
            raise ValueError("Replace the AI reviewer name with the human reviewer name.")
    if checked.empty:
        return 0
    labels = labels.set_index("pair_id")
    for row in checked.itertuples(index=False):
        labels.loc[row.pair_id, list(LABEL_FIELDS)] = [
            row.label.strip(), "human_review", row.reviewer.strip(),
            row.reason.strip(), "true",
        ]
    temporary = labels_path.with_suffix(".csv.tmp")
    labels.reset_index().to_csv(temporary, index=False, lineterminator="\n")
    temporary.replace(labels_path)
    return len(checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261201)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--reset", action="store_true", help="Replace existing review files and annotations.")
    actions.add_argument("--apply-human-review", action="store_true", help="Import checked labels from human_review.csv.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    review_dir = root / "data/review"
    if args.apply_human_review:
        count = apply_human_review(review_dir)
        print(f"Applied human checks: {count}. Pairs, splits, and weights kept unchanged.")
        return
    destinations = [review_dir / name for name in (
        "labelled_pairs.csv", "sampling_summary.json", "blind_pair_cards.json", "human_review.csv",
    )]
    if any(path.exists() for path in destinations) and not args.reset:
        raise SystemExit("Review files already exist. Keep their labels; use --reset only to replace them.")
    source = root / "data/output/pair_scores.csv"
    scores = pd.read_csv(source, dtype={"customer_id_l": str, "customer_id_r": str}, keep_default_na=False)
    customers = pd.read_csv(root / "data/output/customers_standardised.csv", dtype=str, keep_default_na=False)
    labelled, summary, cards, human = prepare_review(scores, customers, args.seed)
    summary["scores_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    review_dir.mkdir(parents=True, exist_ok=True)
    labelled.to_csv(destinations[0], index=False, lineterminator="\n")
    destinations[1].write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    destinations[2].write_text(json.dumps(cards, indent=2) + "\n", encoding="utf-8")
    human.to_csv(destinations[3], index=False, lineterminator="\n")
    print(f"Prepared {len(labelled)} pairs: 50 tuning and 50 evaluation.")
    print("Customer IDs do not overlap between splits. Labels are blank.")
    print("Saved private review files and blind comparison cards in data/review/.")


if __name__ == "__main__":
    main()
