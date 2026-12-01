# Customer preparation

## What this step does

We use Python and pandas to read `data/raw/customers.csv` as text.
This keeps leading zeros, blank values, and spaces as they are.

We compare all 13 columns, including `customer_id`. If every value is the
same, we keep the first row and remove the later copy from the working data.
Rows with different IDs or any other different value stay separate.

## Result

| Check | Rows |
| --- | ---: |
| Input | 1,241 |
| Exact copies removed | 8 |
| Output | 1,233 |

The output is `data/output/customers_prepared.csv`, with the same 13 columns.
This is a working file. We have not yet found all duplicate people.
The script now also creates a separate file with cleaned fields. See
[Customer standardisation](standardisation.md).

## Run it

After the setup steps in the [README](../README.md), run this from the project
folder:

```powershell
.\.venv\Scripts\python.exe src/standardise.py
```

Running it again replaces the working file. It leaves the raw customer file
and the orders file unchanged.

## Checks and privacy

We checked that the output keeps the first copy of each full row, in the same
order. All field values and original customer IDs are preserved.
The raw files stayed unchanged. The number of orders with no matching customer
is still 14.

The CSV files stay private and are ignored by Git. The script prints only
counts and the output path. Code and documentation can be committed.

The [data profile](data_profile.md) and [standardisation](standardisation.md)
steps are complete. Matching with Splink comes next.
