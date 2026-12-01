# AuriMerge

University project: **Golden Record - One Customer, One Truth**.
Resolve duplicate customer rows into one golden record per person and link
orders to the resulting master records through an old-ID-to-master-ID crosswalk.

The first raw data export is complete. See the [raw data guide](docs/raw_data.md)
for the source tables, column meanings, and first checks. The CSV files stay
local in `data/raw/` and are excluded from Git.

Pipeline logic, dependencies, matching thresholds, field rules, and evaluation
results remain to be implemented.

## Structure

```text
aurimerge/
|-- README.md
|-- requirements.txt
|-- .gitignore
|-- rules.yaml
|-- data/
|   |-- raw/                 # Original customers.csv and orders.csv
|   |-- review/              # Review queue, labelled pairs, merge decisions
|   `-- output/              # Master records, crosswalk, resolved orders
|-- src/
|   |-- standardise.py
|   |-- match.py
|   |-- build_master.py
|   |-- evaluate.py
|   `-- pipeline.py
|-- tests/
|   `-- test_pipeline.py
`-- docs/
    |-- mdm_policy.md
    |-- raw_data.md
    `-- quality_report.md
```

Empty data folders contain `.gitkeep` files so Git preserves the structure.
Other contents of `data/` are ignored; store and share them through approved
private storage.

## Planned workflow

1. Place source files in `data/raw/` and keep those originals unchanged.
2. Standardise customer values and score candidate duplicate pairs.
3. Export the review queue to `data/review/`. Keep the 100 labelled evaluation
   pairs separate from operational merge decisions and record each approver.
4. Apply approved decisions and field survivorship rules to produce
   `customer_master.csv` and `crosswalk.csv` in `data/output/`.
5. Add `master_id` to orders through the crosswalk, retain the original
   customer ID, and write `orders_resolved.csv` in `data/output/`.
6. Measure precision and recall and document aggregate results in
   `docs/quality_report.md`.

## Responsibilities

| Role | Deliverable |
| --- | --- |
| Owner & Lead | MDM policy, matching rules, survivorship policy, merge approval |
| Steward | Review queue, 100 labelled pairs, recorded review decisions |
| Custodian | Pipeline, customer master, crosswalk, resolved orders |
| Quality & Privacy | Standardisation, evaluation, privacy checks |

Assign team members in `docs/mdm_policy.md`. Define a survivorship rule for
every master field in `rules.yaml` and explain the rationale in the policy.

## Development

Use a local Python virtual environment and add selected dependencies to
`requirements.txt` as implementation begins. There is no runnable pipeline or
test suite yet; the Python files identify each stage's intended responsibility.

Use synthetic customer data in committed tests. Logs and committed reports
must contain aggregate counts and metrics without customer names, email
addresses, phone numbers, addresses, or row dumps.
