# Raw data guide

## Purpose

This is the first step of Topic 5: Golden Record.
We saved a copy of the customer and order tables before cleaning or matching.
These original files let us repeat our work and check the results later.

## Source and files

The data comes from the running ShopFast kit:

- Docker container: `shopfast-db`
- Database system: PostgreSQL 16
- Database name: `shopfast`
- Schema: `raw` (a group of tables inside the database)

| Source table | Local file | Data rows | Columns |
| --- | --- | ---: | ---: |
| `raw.customers` | `data/raw/customers.csv` | 1,241 | 13 |
| `raw.orders` | `data/raw/orders.csv` | 5,207 | 7 |

Both files use UTF-8 text and commas to separate values. The first row contains
the column names. The row counts above do not include this header.

All source columns are stored as text in PostgreSQL, including dates and
amounts. Keep fields as text when first loading the files. This helps preserve
leading zeros in values such as phone numbers and postal codes.

## Customer columns

| Column | Meaning |
| --- | --- |
| `customer_id` | Original customer ID used to link orders |
| `first_name` | Customer's first name |
| `last_name` | Customer's last name |
| `email` | Email address |
| `phone` | Phone number |
| `birth_date` | Date of birth |
| `address` | Street address |
| `city` | City name |
| `postal_code` | Postal code |
| `country` | Country value from the source |
| `signup_date` | Date the customer registered |
| `marketing_consent` | Recorded choice about receiving marketing messages |
| `loyalty_tier` | Customer's loyalty programme level |

## Order columns

| Column | Meaning |
| --- | --- |
| `order_id` | Original order ID |
| `customer_id` | Customer ID recorded on the order |
| `order_date` | Date of the order |
| `status` | Order status |
| `channel` | Channel used to place the order |
| `shipping_country` | Country where the order is sent |
| `total_amount_eur` | Order total in euros, currently stored as text |

## How the export was done

1. Connect to PostgreSQL inside the Docker container.
2. Start one read-only transaction with `REPEATABLE READ`. This gives both
   exports the same view of the database while the export runs.
3. Use PostgreSQL's `\copy` command to export both complete tables as CSV files
   in a temporary container folder.
4. Copy the files into `data/raw/` and check them against the source.
5. Remove the temporary files from the container.

Every row and original value was kept. The export did not clean values,
remove duplicates, or change the database. Row order is not guaranteed.

## First checks

| Check | Customers | Orders |
| --- | ---: | ---: |
| Data rows | 1,241 | 5,207 |
| Different IDs (`customer_id` / `order_id`) | 1,233 | 5,200 |
| Extra rows when each ID is counted only once | 8 | 7 |
| Missing or blank IDs | 0 | 0 |

There are also **14 order rows** whose `customer_id` does not match any value
in the customer table. No order has a missing or blank `customer_id`.
These checks use the original IDs, before cleaning.

The tables have no primary key, unique key, or foreign key rules declared in
the database. This means the database does not enforce unique IDs or valid
customer links for these tables.

The 8 extra customer rows do not tell us how many duplicate people exist.
One person may also appear under different IDs.

The exported row counts, column names, and different-ID counts match the
database checks. File checksums also matched before and after the Docker copy,
which confirms that the transfer did not change the files.

## Repeated customer ID check

We compared all 13 fields as saved in the CSV, without cleaning them.

- 8 customer IDs appear twice.
- All 8 pairs have the same values in every field.
- 0 pairs have different values.

The private review is saved in `data/review/customer_id_review.csv`.
It lists each repeated ID, its row count, its source records, and the result.
`source_records` counts data records from 1, after the header. `identical`
means all fields match. `conflicting` means at least one field differs.

To run this check again from the project folder:

```powershell
python src/check_customer_ids.py
```

The script replaces the review file. It leaves the raw file unchanged and
prints only counts. This check does not find people who have different IDs.

## Link to the golden record

Orders refer to customers through `customer_id`. Later, the crosswalk will map
each original customer ID to one `master_id`. We will use that crosswalk to add
the correct master ID to orders while keeping their original customer ID.

The repeated IDs above have no conflicting values. The 14 orders with no
matching customer are a separate issue to track.

## Storage and privacy

Keep these two files unchanged in `data/raw/`. Save cleaned data and final
results separately. The next step is to profile the customer fields: check
missing values, formats, and possible duplicate records.

The CSV files contain personal data. `.gitignore` excludes them from Git.
Only the documentation and the `.gitkeep` folder placeholder are committed.
A new clone of the repository will not include the CSV files. Team members
must get them through approved private storage or export their own ShopFast kit.

Use only totals and column names in logs and public reports. Do not include
customer records, names, email addresses, phone numbers, or addresses.
