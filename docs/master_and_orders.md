# Master records and orders

Run the saved decisions through the field rules:

```powershell
.\.venv\Scripts\python.exe src/pipeline.py
```

This cleans the raw data, builds the master, links orders, runs evaluation
with the saved scores and labels, and checks the outputs. It does not create
new matches or replace review labels. Download the score file with `git lfs pull`
first. See the [README](../README.md) for setup.

## Customer master

The 1,241 raw rows contain 8 exact copies. After removing those copies,
1,233 customer IDs remain. The 53 approved two-record groups become 53
master rows. The result is **1,180 master customers**.

The 3 uncertain groups remain as 6 separate masters. All approvals are
AI-assisted demo decisions. Human review is still needed.

| File in `data/output/` | Rows | Purpose |
| --- | ---: | --- |
| `customer_master.csv` | 1,180 | One row per current customer group. |
| `crosswalk.csv` | 1,233 | Map `old_id` to `master_id`. |
| `field_provenance.csv` | 22,420 | Explain every one of the 19 master fields. |
| `orders_resolved.csv` | 5,207 | Keep every order and add its master link. |
| `unmatched_orders.csv` | 14 | List orders whose customer ID is absent. |

The master keeps the 13 customer fields and adds `master_id`,
`anchor_customer_id`, `source_customer_ids`, `record_count`, `review_status`,
and `approval_type`. Customer values follow the
[survivorship rules](survivorship.md). `customer_id` is the smallest source ID;
the anchor is the most complete source row and may have a different ID.

`master_id` is `M_` plus 20 SHA-256 characters from the smallest source ID.
Reordering or rerunning the same data does not change it. Adding a smaller
ID to a group can change it. The build rejects a repeated master ID.

Every old customer ID appears once in the crosswalk, including IDs whose raw
rows were repeated. Every crosswalk target exists in the master.

## Order links

Keep all original order columns and values in their original row order.
Add these columns:

- `source_record`: the record number in the raw CSV, starting at 1.
- `master_id`: the crosswalk result, or blank when no customer exists.
- `link_status`: `matched` or `unmatched`.

There are **5,193 matched orders and 14 unmatched orders**. The raw file has
5,200 distinct order IDs across 5,207 rows. We keep the 7 extra rows too;
this project does not deduplicate orders. No replacement customer is invented.

## Checks and reruns

The build rejects missing merge approvals, stale source checksums, overlapping
groups, and conflicting known birth dates. Unknown cases remain separate.
The pipeline uses the saved decisions; model scores alone never trigger merges.

Raw CSVs stay unchanged. Public CSVs contain the synthetic project data.
Logs show only counts and status messages. The generated JSON summaries stay
local. Read [final checks](final_checks.md) for the result and remaining work.
