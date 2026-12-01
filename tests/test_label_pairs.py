"""Check review sampling with small, synthetic datasets only."""

from itertools import combinations
from math import comb
from pathlib import Path
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import label_pairs


def small_dataset():
    customers = []
    for number in range(28):
        customers.append({
            "customer_id": f"synthetic-{number:03d}",
            "first_name": f"SyntheticFirst{number}",
            "last_name": "ExampleFamily",
            "email": f"synthetic{number}@example.com",
            "phone": "", "phone_clean": "",
            "birth_date": "01/02/2000",
            "address": "Example test address", "city": "Example test city",
            "postal_code": "00123", "postal_code_clean": "00123",
            "country": "France", "country_clean": "FR",
        })
    pairs = []
    for first, second in combinations(range(len(customers)), 2):
        candidate = first // 2 == second // 2
        pairs.append({
            "customer_id_l": customers[first]["customer_id"],
            "customer_id_r": customers[second]["customer_id"],
            "match_weight": 10.0 + first if candidate else -10.0,
            "match_probability": 0.9 if candidate else 0.01,
            "is_candidate": candidate,
        })
    return pd.DataFrame(pairs), pd.DataFrame(customers)


def small_review_files():
    labels = pd.DataFrame([
        {"pair_id": f"P{number:03d}", "customer_id_l": f"{number * 2 - 1:05d}",
         "customer_id_r": f"{number * 2:05d}", "split": "evaluate" if number == 2 else "tune",
         "sample_weight": "3.125", "population_count": "25", "stratum": "noncandidate",
         "label": "0", "label_source": "ai_assisted", "reviewer": "Codex AI",
         "reason": "Provisional synthetic review", "human_confirmed": "false"}
        for number in range(1, 4)
    ])
    return labels, labels[["pair_id", *label_pairs.LABEL_FIELDS]].copy()


class LabelPairsTests(unittest.TestCase):
    def test_selection_is_repeatable_and_customer_disjoint(self):
        scores, customers = small_dataset()
        first, _, _, _ = label_pairs.prepare_review(scores, customers, seed=17)
        second, _, _, _ = label_pairs.prepare_review(
            scores.sample(frac=1, random_state=4),
            customers.sample(frac=1, random_state=5), seed=17,
        )
        pd.testing.assert_frame_equal(first, second)
        self.assertEqual(len(first), 100)
        self.assertEqual(first.pair_id.nunique(), 100)
        self.assertFalse(first.duplicated(["customer_id_l", "customer_id_r"]).any())
        self.assertTrue(first[list(label_pairs.LABEL_FIELDS)].eq("").all().all())
        ids = {}
        for split in label_pairs.SPLITS:
            rows = first.loc[first.split.eq(split)]
            self.assertEqual(len(rows), 50)
            ids[split] = set(rows.customer_id_l) | set(rows.customer_id_r)
        self.assertFalse(ids["tune"] & ids["evaluate"])

    def test_components_and_sampling_weights_preserve_the_population(self):
        scores, customers = small_dataset()
        populations, details = label_pairs.split_customers(scores, seed=17)
        self.assertEqual(details["method"], "candidate_connected_components")
        owners = {}
        for split, population in populations.items():
            ids = set(population.customer_id_l) | set(population.customer_id_r)
            self.assertEqual(len(population), comb(len(ids), 2))
            owners.update({customer_id: split for customer_id in ids})
        candidates = scores.loc[scores.is_candidate]
        for first, second in candidates[["customer_id_l", "customer_id_r"]].itertuples(index=False, name=None):
            self.assertEqual(owners[first], owners[second])

        selected, _, _, _ = label_pairs.prepare_review(scores, customers, seed=17)
        self.assertEqual(int(selected.is_candidate.sum()), len(candidates))
        self.assertTrue(selected.loc[selected.is_candidate, "sample_weight"].eq(1).all())
        for split, population in populations.items():
            sample = selected.loc[selected.split.eq(split)]
            self.assertAlmostEqual(float(sample.sample_weight.sum()), len(population))
            for stratum, rows in sample.groupby("stratum"):
                total = int(rows.population_count.iloc[0])
                if stratum == "noncandidate":
                    self.assertEqual(total, int((~population.is_candidate).sum()))
                for row in rows.itertuples():
                    self.assertAlmostEqual(row.sample_weight, total / len(rows))
                    self.assertAlmostEqual(row.inclusion_probability, len(rows) / total)

    def test_blind_cards_do_not_reveal_scores_or_customer_values(self):
        scores, customers = small_dataset()
        selected, _, cards, human = label_pairs.prepare_review(scores, customers, seed=17)
        forbidden = {"customer_id", "customer_id_l", "customer_id_r", "split", "stratum",
                     "match_weight", "match_probability", "sample_weight", "label"}

        def masked_values(value):
            if isinstance(value, dict):
                self.assertFalse(set(value) & forbidden)
                for child in value.values():
                    masked_values(child)
            else:
                self.assertTrue(value is None or isinstance(value, (bool, int, float)))

        self.assertEqual({card["pair_id"] for card in cards}, set(selected.pair_id))
        for card in cards:
            self.assertEqual(set(card), {"pair_id", "comparisons"})
            masked_values(card["comparisons"])
            phone = card["comparisons"]["phone_clean"]
            self.assertTrue(phone["missing_l"] and phone["missing_r"])
            self.assertIsNone(phone["equal"])
            self.assertIsNone(phone["edit_similarity"])
        self.assertEqual(len(human), 100)
        self.assertFalse(set(human) & (forbidden - {"label"}))
        self.assertTrue(human[list(label_pairs.LABEL_FIELDS)].eq("").all().all())

    def test_human_import_changes_only_explicitly_checked_labels(self):
        labels, human = small_review_files()
        human.loc[0, ["label", "reviewer", "reason", "human_confirmed"]] = [
            " 1 ", " Student Reviewer ", " Checked the synthetic source fields ", " TRUE ",
        ]
        # An unchecked change must not replace the saved label.
        human.loc[1, ["label", "reviewer", "reason"]] = ["1", "Another Reviewer", "Unchecked edit"]
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            labels.to_csv(directory / "labelled_pairs.csv", index=False)
            human.iloc[::-1].to_csv(directory / "human_review.csv", index=False)
            count = label_pairs.apply_human_review(directory)
            result = pd.read_csv(directory / "labelled_pairs.csv", dtype=str, keep_default_na=False)
        self.assertEqual(count, 1)
        protected = [column for column in labels if column not in label_pairs.LABEL_FIELDS]
        pd.testing.assert_frame_equal(result[protected], labels[protected])
        pd.testing.assert_frame_equal(result.iloc[1:].reset_index(drop=True),
                                      labels.iloc[1:].reset_index(drop=True))
        self.assertEqual(result.loc[0, "label"], "1")
        self.assertEqual(result.loc[0, "label_source"], "human_review")
        self.assertEqual(result.loc[0, "reviewer"], "Student Reviewer")
        self.assertEqual(result.loc[0, "reason"], "Checked the synthetic source fields")
        self.assertEqual(result.loc[0, "human_confirmed"], "true")

    def test_invalid_human_imports_leave_saved_labels_unchanged(self):
        for case in ("unknown pair", "duplicate pair", "AI reviewer retained"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                labels, human = small_review_files()
                directory = Path(temporary)
                destination = directory / "labelled_pairs.csv"
                labels.to_csv(destination, index=False)
                before = destination.read_bytes()
                if case == "unknown pair":
                    human.loc[0, "pair_id"] = "P999"
                elif case == "duplicate pair":
                    human.loc[0, "pair_id"] = human.loc[1, "pair_id"]
                else:
                    human.loc[0, "human_confirmed"] = "true"
                human.to_csv(directory / "human_review.csv", index=False)
                with self.assertRaises(ValueError):
                    label_pairs.apply_human_review(directory)
                self.assertEqual(destination.read_bytes(), before)
                self.assertFalse(destination.with_suffix(".csv.tmp").exists())


if __name__ == "__main__":
    unittest.main()
