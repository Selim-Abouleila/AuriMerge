"""Check repeated customer IDs without changing the raw data."""

import csv
from collections import defaultdict
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "data/raw/customers.csv"
    output = root / "data/review/customer_id_review.csv"

    with source.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        columns = reader.fieldnames or []
        rows = list(reader)

    if "customer_id" not in columns:
        raise ValueError("The customer_id column is missing.")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("A CSV row has the wrong number of values.")

    groups = defaultdict(list)
    # Record 1 is the first data record after the header.
    for record_number, row in enumerate(rows, start=1):
        groups[row["customer_id"]].append((record_number, row))

    review = []
    for customer_id, group in sorted(groups.items()):
        if len(group) < 2:
            continue
        different_columns = [
            column for column in columns
            if len({row[column] for _, row in group}) > 1
        ]
        review.append({
            "customer_id": customer_id,
            "row_count": len(group),
            "source_records": ";".join(str(number) for number, _ in group),
            "status": "conflicting" if different_columns else "identical",
            "different_columns": ";".join(different_columns),
        })

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "customer_id", "row_count", "source_records", "status",
            "different_columns",
        ])
        writer.writeheader()
        writer.writerows(review)

    print(f"Customer rows: {len(rows)}")
    print(f"Different customer IDs: {len(groups)}")
    print(f"Repeated customer IDs: {len(review)}")
    print(f"Rows in repeated groups: {sum(item['row_count'] for item in review)}")
    print(f"Extra rows: {sum(item['row_count'] - 1 for item in review)}")
    print(f"Groups with identical rows: {sum(item['status'] == 'identical' for item in review)}")
    print(f"Groups with different values: {sum(item['status'] == 'conflicting' for item in review)}")
    print("Saved private review: data/review/customer_id_review.csv")


if __name__ == "__main__":
    main()
