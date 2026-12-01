"""Keep original fields and add cleaned values for later matching."""

from datetime import datetime
from pathlib import Path
import re
import unicodedata

import pandas as pd
import phonenumbers


COUNTRIES = {
    "fr": "FR", "fra": "FR", "france": "FR",
    "es": "ES", "esp": "ES", "espagne": "ES", "spain": "ES",
    "de": "DE", "deu": "DE", "allemagne": "DE", "germany": "DE",
    "be": "BE", "bel": "BE", "belgique": "BE", "belgium": "BE",
}


def clean_text(value):
    """Use lowercase and single spaces; keep accents and punctuation."""
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def clean_country(value):
    text = clean_text(value)
    if not text:
        return "", ""
    country = COUNTRIES.get(text, "")
    return country, "" if country else "unknown_country"


def clean_email(value):
    text = unicodedata.normalize("NFC", value).strip().lower()
    if not text:
        return "", ""
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        return "", "invalid_format"
    return text, ""


def clean_date(value):
    """Use ISO dates only when the input has one valid interpretation."""
    text = value.strip()
    if not text:
        return "", ""
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
        formats = ["%Y-%m-%d"]
    elif re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", text):
        formats = ["%Y/%m/%d"]
    elif re.fullmatch(r"\d{1,2}-\d{1,2}-\d{4}", text):
        formats = ["%d-%m-%Y", "%m-%d-%Y"]
    elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        formats = ["%d/%m/%Y", "%m/%d/%Y"]
    else:
        return "", "invalid_format"
    dates = set()
    for date_format in formats:
        try:
            dates.add(datetime.strptime(text, date_format).date().isoformat())
        except ValueError:
            pass
    if len(dates) == 1:
        return dates.pop(), ""
    return "", "ambiguous_date" if dates else "invalid_date"


def clean_phone(value, country):
    text = value.strip()
    if not text:
        return "", ""
    if not re.fullmatch(r"[+0-9()\s.\-]+", text):
        return "", "invalid_format"
    text = re.sub(r"[()\s.\-]", "", text)
    if text.startswith("00"):
        text = "+" + text[2:]
    if not text.startswith("+") and not country:
        return "", "missing_country"
    try:
        number = phonenumbers.parse(text, country or None)
    except phonenumbers.NumberParseException:
        return "", "invalid_number"
    if not phonenumbers.is_valid_number(number):
        return "", "invalid_number"
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164), ""


def clean_postal_code(value, country):
    text = value.strip()
    if not text:
        return "", ""
    if not country:
        return "", "missing_country"
    digits = 4 if country == "BE" else 5
    if not re.fullmatch(rf"[0-9]{{{digits}}}", text):
        return "", "invalid_format"
    return text, ""


def clean_label(value, allowed, aliases=None):
    text = clean_text(value)
    if not text:
        return "", ""
    text = (aliases or {}).get(text, text)
    return (text, "") if text in allowed else ("", "unknown_value")


def prepare_customers(customers):
    """Keep the first row when every column has the same value."""
    return customers.drop_duplicates(keep="first").reset_index(drop=True)


def standardise_customers(prepared):
    cleaned_rows = []
    issues = []
    for row in prepared.to_dict("records"):
        country, country_issue = clean_country(row["country"])
        cleaned = {
            field: (clean_text(row[field]), "")
            for field in ("first_name", "last_name", "address", "city")
        }
        cleaned.update({
            "country": (country, country_issue),
            "email": clean_email(row["email"]),
            "phone": clean_phone(row["phone"], country),
            "birth_date": clean_date(row["birth_date"]),
            "signup_date": clean_date(row["signup_date"]),
            "postal_code": clean_postal_code(row["postal_code"], country),
            "marketing_consent": clean_label(row["marketing_consent"], {"true", "false"}),
            "loyalty_tier": clean_label(
                row["loyalty_tier"], {"bronze", "silver", "gold", "platinum"},
                {"platinium": "platinum"},
            ),
        })
        cleaned_rows.append({field + "_clean": value for field, (value, _) in cleaned.items()})
        for field, (_, issue) in cleaned.items():
            if issue:
                issues.append({"customer_id": row["customer_id"], "field": field, "issue": issue})
    result = pd.concat([prepared.copy(), pd.DataFrame(cleaned_rows, index=prepared.index)], axis=1)
    review = pd.DataFrame(issues, columns=["customer_id", "field", "issue"])
    return result, review


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "data/raw/customers.csv"
    output_dir = root / "data/output"
    review_dir = root / "data/review"

    # Keep leading zeros, blank values, and text such as "NA" unchanged.
    customers = pd.read_csv(
        source, dtype=str, keep_default_na=False, skip_blank_lines=False,
        encoding="utf-8",
    )
    prepared = prepare_customers(customers)
    standardised, review = standardise_customers(prepared)

    output_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in (("customers_prepared", prepared), ("customers_standardised", standardised)):
        frame.to_csv(output_dir / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    review.to_csv(review_dir / "standardisation_review.csv", index=False, encoding="utf-8", lineterminator="\n")

    # Print counts only. Customer values stay in the private CSV files.
    print(f"Input customer rows: {len(customers)}")
    print(f"Exact copies removed: {len(customers) - len(prepared)}")
    print(f"Output customer rows: {len(prepared)}")
    print(f"Field issues to review: {len(review)}")
    if not review.empty:
        print(review.groupby(["field", "issue"]).size().to_string())
    print("Saved prepared data, standardised data, and the private field review.")


if __name__ == "__main__":
    main()
