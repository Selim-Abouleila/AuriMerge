"""Check evaluation risks using synthetic pairs only."""

import copy
import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import evaluate


def pair(label, probability, split="tune", candidate=True, weight=1):
    return {"label": label, "probability": probability, "split": split,
            "is_candidate": candidate, "weight": weight,
            "label_source": "ai_review", "human_confirmed": False}


def write_inputs(folder, label_rows, score_rows, weighted=False):
    labels = Path(folder) / "labels.csv"
    scores = Path(folder) / "scores.csv"
    label_fields = ["customer_id_l", "customer_id_r", "label", "split",
                    "label_source", "reviewer", "reason", "human_confirmed"]
    if weighted:
        label_fields.append("sample_weight")
    with labels.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=label_fields)
        writer.writeheader()
        for row in label_rows:
            writer.writerow({"label_source": "ai_review", "reviewer": "test_reviewer",
                             "reason": "synthetic test", "human_confirmed": "false", **row})
    with scores.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["customer_id_l", "customer_id_r",
                                                     "match_probability", "is_candidate"])
        writer.writeheader()
        writer.writerows(score_rows)
    return labels, scores


class EvaluateTests(unittest.TestCase):
    def test_tuning_does_not_use_held_out_labels(self):
        pairs = [pair(1, .8), pair(0, .6),
                 pair(1, .7, "evaluate"), pair(0, .9, "evaluate")]
        first = evaluate.evaluate_pairs(pairs)
        changed = copy.deepcopy(pairs)
        changed[2]["label"], changed[3]["label"] = 0, 1
        second = evaluate.evaluate_pairs(changed)
        self.assertEqual(first["threshold"], .8)
        self.assertEqual(first["threshold"], second["threshold"])
        self.assertEqual(first["evaluation"]["metrics"]["recall"], 0)
        self.assertEqual(second["evaluation"]["metrics"]["recall"], 1)
        self.assertTrue(first["provisional"])
        self.assertEqual(first["human_confirmed_pairs"], 0)
        self.assertEqual(first["ai_labelled_pairs"], 4)

    def test_noncandidate_matches_are_false_negatives(self):
        result = evaluate.metrics([pair(1, .99, candidate=False), pair(0, .99, candidate=False)], .5)
        self.assertEqual((result["tp"], result["fp"], result["fn"], result["tn"]), (0, 0, 1, 1))
        self.assertIsNone(result["precision"])
        self.assertEqual(result["recall"], 0)
        empty = evaluate.metrics([], .5)
        self.assertTrue(all(empty[name] is None for name in ("precision", "recall", "f1")))

    def test_sample_weights_affect_tuning_and_metrics(self):
        tuning = [pair(1, .9), pair(0, .8, weight=100), pair(1, .7)]
        self.assertEqual(evaluate.choose_threshold(tuning), .7)
        self.assertEqual(evaluate.choose_threshold(tuning, weighted=True), .9)
        result = evaluate.metrics([pair(1, .9, weight=3), pair(0, .8),
                                   pair(1, .1, weight=2), pair(0, .1, weight=5)], .5, weighted=True)
        self.assertEqual((result["tp"], result["fp"], result["fn"], result["tn"]), (3, 1, 2, 5))
        self.assertAlmostEqual(result["precision"], .75)
        self.assertAlmostEqual(result["recall"], .6)

    def test_unknown_labels_are_excluded_and_missing_classes_stop_metrics(self):
        pairs = [pair(1, .8), pair(0, .6), pair(None, .99),
                 pair(1, .8, "evaluate"), pair(0, .6, "evaluate")]
        report = evaluate.evaluate_pairs(pairs)
        self.assertEqual(report["excluded_unsure_or_blank"], 1)
        self.assertEqual(report["confirmed_pairs"], 4)
        with self.assertRaises(evaluate.MissingLabelsError):
            evaluate.evaluate_pairs([pair(1, .9), pair(0, .1)])
        self.assertIsNone(evaluate.choose_threshold([pair(1, .99, candidate=False), pair(0, .99)]))

    def test_unresolved_evaluation_bounds_do_not_change_tuning(self):
        tuning = [pair(1, .9), pair(0, .1)]
        decided = [pair(1, .9, "evaluate") for _ in range(26)] + [
            pair(0, .1, "evaluate", candidate=False) for _ in range(22)]
        baseline = evaluate.evaluate_pairs(tuning + decided, weighted=True)
        unresolved = [pair(None, .2, "evaluate", weight=2), pair(None, .3, "evaluate", weight=3)]
        report = evaluate.evaluate_pairs(tuning + decided + unresolved, weighted=True)
        self.assertEqual(report["threshold"], baseline["threshold"])
        self.assertEqual(report["tuning"], baseline["tuning"])
        result = report["evaluation_sensitivity"]
        self.assertEqual(result["unresolved_pairs"], 2)
        self.assertEqual(result["bounds"]["unresolved_predicted_nonmatch"], 2)
        self.assertAlmostEqual(result["bounds"]["recall"]["min"], 26 / 28)
        self.assertEqual(result["bounds"]["recall"]["max"], 1)
        self.assertEqual(result["bounds"]["precision"], {"min": 1, "max": 1})
        self.assertAlmostEqual(result["weighted_bounds"]["recall"]["min"], 26 / 31)
        self.assertEqual(report["candidate_only_evaluation"]["negative_labels"], 0)
        self.assertTrue(all(item["label"] is None for item in unresolved))

    def test_sensitivity_handles_both_predictions_and_zero_denominators(self):
        decided = [pair(1, .9), pair(0, .8), pair(1, .1), pair(0, .1)]
        unresolved = [pair(None, .9, weight=2), pair(None, .1, weight=3)]
        result = evaluate.sensitivity_bounds(decided, unresolved, .5)
        self.assertAlmostEqual(result["precision"]["min"], 1 / 3)
        self.assertAlmostEqual(result["precision"]["max"], 2 / 3)
        self.assertAlmostEqual(result["recall"]["min"], 1 / 3)
        self.assertAlmostEqual(result["recall"]["max"], 2 / 3)
        weighted = evaluate.sensitivity_bounds(decided, unresolved, .5, weighted=True)
        self.assertEqual(weighted["precision"], {"min": .25, "max": .75})
        self.assertEqual(weighted["recall"], {"min": .2, "max": .75})
        empty = evaluate.sensitivity_bounds([], [], .5)
        self.assertEqual(empty["precision"], {"min": None, "max": None})
        self.assertEqual(empty["recall"], {"min": None, "max": None})
        positive_only = evaluate.sensitivity_bounds([], [pair(None, .9)], .5)
        self.assertEqual(positive_only["recall"], {"min": 1, "max": 1})
        self.assertTrue(positive_only["recall_can_be_undefined"])
        negative_only = evaluate.sensitivity_bounds([], [pair(None, .1)], .5)
        self.assertEqual(negative_only["recall"], {"min": 0, "max": 0})

    def test_reversed_pairs_and_customer_overlap_cannot_leak_across_splits(self):
        first = dict(customer_id_l="test_a", customer_id_r="test_b", label="1", split="tune")
        for second in (
            dict(customer_id_l="test_b", customer_id_r="test_a", label="1", split="evaluate"),
            dict(customer_id_l="test_a", customer_id_r="test_c", label="0", split="evaluate"),
        ):
            with tempfile.TemporaryDirectory() as folder:
                paths = write_inputs(folder, [first, second], [])
                with self.assertRaises(ValueError):
                    evaluate.read_pairs(*paths)
        with self.assertRaises(ValueError):
            evaluate.pair_key("test_a", "test_a")

    def test_score_join_checks_missing_duplicates_and_invalid_values(self):
        labels = [dict(customer_id_l="test_a", customer_id_r="test_b", label="1", split="tune")]
        valid = dict(customer_id_l="test_b", customer_id_r="test_a", match_probability="0.8", is_candidate="True")
        with tempfile.TemporaryDirectory() as folder:
            pairs, weighted = evaluate.read_pairs(*write_inputs(folder, labels, [valid]))
            self.assertEqual(pairs[0]["probability"], .8)
            self.assertTrue(pairs[0]["is_candidate"])
            self.assertFalse(weighted)
            for bad_scores in ([], [valid, valid], [{**valid, "match_probability": "nan"}],
                               [{**valid, "match_probability": "1.1"}], [{**valid, "is_candidate": "maybe"}]):
                with self.assertRaises(ValueError):
                    evaluate.read_pairs(*write_inputs(folder, labels, bad_scores))
            for bad_label in ({**labels[0], "label": "2"}, {**labels[0], "reason": ""},
                              {**labels[0], "sample_weight": "0"}):
                with self.assertRaises(ValueError):
                    evaluate.read_pairs(*write_inputs(folder, [bad_label], [valid], "sample_weight" in bad_label))


if __name__ == "__main__":
    unittest.main()
