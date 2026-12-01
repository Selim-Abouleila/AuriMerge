"""Check pair safety rules with small synthetic examples."""

from pathlib import Path
import sys
import tempfile
import unittest

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import match


class MatchingTests(unittest.TestCase):
    def customers(self):
        first = {field: "" for field in match.EVIDENCE_FIELDS}
        first.update(customer_id="0001", last_name_clean="example", postal_code_clean="00123",
                     birth_date_clean="2000-01-01")
        second = {**first, "customer_id": "0002", "birth_date_clean": "2001-01-01"}
        return pd.DataFrame([first, second])

    def test_blanks_and_missing_country_do_not_create_candidates(self):
        pairs = pd.DataFrame([dict(customer_id_l="0001", customer_id_r="0002",
                                   match_weight=0.0, match_probability=0.5)])
        rules = [{"exact_fields": ["email_clean"]},
                 {"exact_fields": ["last_name_clean", "postal_code_clean", "country_clean"]}]
        result = match.add_evidence(pairs, self.customers(), rules).iloc[0]
        self.assertFalse(result.is_candidate)
        self.assertFalse(result.same_email)
        self.assertTrue(result.birth_date_conflict)
        self.assertEqual(result.matched_rule_count, 0)

    def test_ingestion_keeps_id_zeros_and_rejects_repeated_ids(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "customers.csv"
            self.customers().to_csv(path, index=False)
            loaded = match.load_customers(path)
            self.assertEqual(loaded.customer_id.tolist(), ["0001", "0002"])
            self.assertTrue(loaded.email_clean.isna().all())
            repeated = pd.concat([self.customers(), self.customers().iloc[[0]]])
            repeated.to_csv(path, index=False)
            with self.assertRaises(ValueError):
                match.load_customers(path)

    def test_saved_scores_support_reversed_and_outside_rule_pairs(self):
        scores = pd.DataFrame([dict(pair_id=match.pair_id("0001", "0002"),
                                   customer_id_l="0001", customer_id_r="0002",
                                   match_weight=-2.0, match_probability=0.2, is_candidate=False)])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "scores.csv"
            scores.to_csv(path, index=False)
            request = pd.DataFrame([dict(customer_id_l="0002", customer_id_r="0001")])
            result = match.lookup_pair_scores(request, path).iloc[0]
            self.assertAlmostEqual(result.match_probability, 0.2)
            self.assertFalse(result.is_candidate)
            request.loc[0, "customer_id_l"] = "0003"
            with self.assertRaises(ValueError):
                match.lookup_pair_scores(request, path)


if __name__ == "__main__":
    unittest.main()
