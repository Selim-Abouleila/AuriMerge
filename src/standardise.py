"""Load customer fields as text and remove exact row copies."""

from pathlib import Path

import pandas as pd


def prepare_customers(customers):
    """Keep the first row when every column has the same value."""
    return customers.drop_duplicates(keep="first").reset_index(drop=True)


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "data/raw/customers.csv"
    output = root / "data/output/customers_prepared.csv"

    # Keep leading zeros, blank values, and text such as "NA" unchanged.
    customers = pd.read_csv(
        source, dtype=str, keep_default_na=False, skip_blank_lines=False,
        encoding="utf-8",
    )
    prepared = prepare_customers(customers)

    output.parent.mkdir(parents=True, exist_ok=True)
    prepared.to_csv(output, index=False, encoding="utf-8", lineterminator="\n")

    # Print counts only. Customer values stay in the private CSV files.
    print(f"Input customer rows: {len(customers)}")
    print(f"Exact copies removed: {len(customers) - len(prepared)}")
    print(f"Output customer rows: {len(prepared)}")
    print("Saved: data/output/customers_prepared.csv")


if __name__ == "__main__":
    main()
