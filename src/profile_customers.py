"""Count missing values and format issues without printing customer data."""

import csv
import re
from datetime import datetime
from pathlib import Path


def date_status(value):
    """Leave dates with two possible day/month readings marked as ambiguous."""
    text = value.strip()
    if not text:
        return "blank"
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
        formats = ["%Y-%m-%d"]
    elif re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", text):
        formats = ["%Y/%m/%d"]
    elif re.fullmatch(r"\d{1,2}-\d{1,2}-\d{4}", text):
        formats = ["%d-%m-%Y", "%m-%d-%Y"]
    elif re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", text):
        formats = ["%d/%m/%Y", "%m/%d/%Y"]
    else:
        return "invalid"
    dates = set()
    for form in formats:
        try:
            dates.add(datetime.strptime(text, form).date())
        except ValueError:
            pass
    return "ambiguous" if len(dates) > 1 else "valid" if dates else "invalid"


def format_flag(column, value):
    """These small checks flag values for review; they do not prove identity."""
    text = value.strip()
    if not text:
        return False
    if column in {"first_name", "last_name"}:
        return bool(re.search(r"\d|\s{2,}", text))
    if column == "email":
        return not bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text))
    if column == "phone":
        return not bool(re.fullmatch(r"\+[1-9][0-9]{6,14}", text))
    if column in {"birth_date", "signup_date"}:
        return not bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", text)) or date_status(text) == "invalid"
    if column == "country":
        return value not in {"FR", "ES", "DE", "BE"}
    if column == "marketing_consent":
        return value not in {"true", "false"}
    if column == "loyalty_tier":
        return value not in {"bronze", "silver", "gold", "platinum"}
    return False


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "data/output/customers_prepared.csv"
    output = root / "data/review/customer_profile.csv"
    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        columns = reader.fieldnames or []
        rows = list(reader)
    if not columns or any(None in row or None in row.values() for row in rows):
        raise ValueError("The customer CSV has missing headers or an invalid row.")

    checked = {"first_name", "last_name", "email", "phone", "birth_date",
               "signup_date", "country", "marketing_consent", "loyalty_tier"}
    profile = []
    for column in columns:
        values = [row[column] for row in rows]
        profile.append({
            "column": column,
            "blank_values": sum(not value.strip() for value in values),
            "outer_spaces": sum(value != value.strip() for value in values),
            "format_flags": sum(format_flag(column, value) for value in values)
            if column in checked else "",
            "ambiguous_dates": sum(date_status(value) == "ambiguous" for value in values)
            if column in {"birth_date", "signup_date"} else "",
            "invalid_dates": sum(date_status(value) == "invalid" for value in values)
            if column in {"birth_date", "signup_date"} else "",
        })

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(profile[0]))
        writer.writeheader()
        writer.writerows(profile)
    print(f"Profiled {len(rows)} customer rows and {len(columns)} columns.")
    for item in profile:
        print(f"{item['column']}: blank={item['blank_values']}, "
              f"outer spaces={item['outer_spaces']}, format flags={item['format_flags']}")
    for column in ("birth_date", "signup_date"):
        values = [row[column] for row in rows]
        print(f"{column}: ambiguous={sum(date_status(value) == 'ambiguous' for value in values)}, "
              f"invalid={sum(date_status(value) == 'invalid' for value in values)}")
    print("Saved aggregate profile: data/review/customer_profile.csv")


if __name__ == "__main__":
    main()
