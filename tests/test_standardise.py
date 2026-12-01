"""Check risky cases with synthetic data only."""

import contextlib
import csv
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
import phonenumbers

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import profile_customers
import standardise


class StandardiseTests(unittest.TestCase):
    def test_dates_do_not_guess_or_accept_impossible_days(self):
        cases = [
            ("ambiguous", "01/02/2024", ("", "ambiguous_date")),
            ("short ambiguous", "1/2/2024", ("", "ambiguous_date")),
            ("same day and month", "02/02/2024", ("2024-02-02", "")),
            ("unambiguous day first", "29/02/2024", ("2024-02-29", "")),
            ("leap year", "2024-2-29", ("2024-02-29", "")),
            ("non-leap year", "2023-02-29", ("", "invalid_date")),
            ("impossible day", "31/04/2024", ("", "invalid_date")),
            ("mixed separators", "2024-02/29", ("", "invalid_format")),
            ("empty", " ", ("", "")),
        ]
        for label, value, expected in cases:
            with self.subTest(case=label):
                self.assertTrue(standardise.clean_date(value) == expected, label)

    def test_profile_and_standardisation_agree_on_date_risks(self):
        for value in ("1/2/2024", "2024-2-29", "2024-02/29", "29/02/2023", ""):
            cleaned, issue = standardise.clean_date(value)
            expected = "ambiguous" if issue == "ambiguous_date" else (
                "invalid" if issue else "valid" if cleaned else "blank"
            )
            self.assertTrue(profile_customers.date_status(value) == expected,
                            "Date classification differs between the two scripts.")

    def test_phone_formats_agree_without_guessing_a_missing_country(self):
        example = phonenumbers.example_number_for_type("FR", phonenumbers.PhoneNumberType.MOBILE)
        national = phonenumbers.format_number(example, phonenumbers.PhoneNumberFormat.NATIONAL)
        international = phonenumbers.format_number(example, phonenumbers.PhoneNumberFormat.E164)
        for value, country in ((national, "FR"), (international, "FR"),
                               (international, ""), ("00" + international[1:], "FR")):
            self.assertTrue(standardise.clean_phone(value, country) == (international, ""),
                            "Equivalent phone formats did not produce the same result.")
        self.assertTrue(standardise.clean_phone(national, "") == ("", "missing_country"))
        self.assertTrue(standardise.clean_phone("123", "FR") == ("", "invalid_number"))

    def test_email_blanks_and_bad_formats_are_not_matching_values(self):
        self.assertTrue(standardise.clean_email(" ") == ("", ""))
        self.assertTrue(standardise.clean_email(" Person@Example.com ") == ("person@example.com", ""))
        for value in ("person.example.com", "person@@example.com", "person name@example.com"):
            self.assertTrue(standardise.clean_email(value) == ("", "invalid_format"))

    def test_text_cleaning_keeps_accents_and_postal_code_zeros(self):
        self.assertTrue(standardise.clean_text("  E\u0301lodie   Test  ") == "\u00e9lodie test")
        self.assertTrue(standardise.clean_postal_code("00123", "FR") == ("00123", ""))
        self.assertTrue(standardise.clean_postal_code("00123", "") == ("", "missing_country"))

    def test_file_round_trip_preserves_original_fields_and_ids(self):
        row = dict(customer_id="00001", first_name="  Test  ", last_name="PERSON",
                   email="person@example.com", phone="", birth_date="", address="NULL",
                   city="NA", postal_code="00123", country="FR", signup_date="2024-02-29",
                   marketing_consent="false", loyalty_tier="bronze")
        other_id = {**row, "customer_id": "00002"}
        different_spacing = {**row, "first_name": "Test"}
        rows = [row, row.copy(), other_id, different_spacing]
        expected = pd.DataFrame([row, other_id, different_spacing])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "data/raw/customers.csv"
            source.parent.mkdir(parents=True)
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerows(rows)
            original_bytes = source.read_bytes()
            captured = io.StringIO()
            with patch.object(standardise, "__file__", str(root / "src/standardise.py")):
                with contextlib.redirect_stdout(captured):
                    standardise.main()
            result = pd.read_csv(root / "data/output/customers_standardised.csv",
                                 dtype=str, keep_default_na=False)
            self.assertTrue(result[list(row)].equals(expected), "Original fields or row order changed.")
            self.assertTrue(source.read_bytes() == original_bytes, "Raw input was changed.")
            self.assertFalse(any(value in captured.getvalue() for value in
                                 ("person@example.com", "00001", "00002")),
                             "A customer value appeared in output.")


if __name__ == "__main__":
    unittest.main()
