# AuriMerge

University project: **Golden Record - One Customer, One Truth**.
Resolve duplicate customer rows into one golden record per person and link
orders to the resulting master records through an old-ID-to-master-ID crosswalk.

The raw export and repeated-ID check are complete. See the
[raw data guide](docs/raw_data.md) for the source tables and first checks.
The [customer preparation step](docs/customer_preparation.md) uses pandas to
remove 8 exact copies, leaving 1,233 working records.

The CSV files stay local in `data/` and are excluded from Git. Field cleaning,
Splink matching, golden records, and precision/recall evaluation are still to do.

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
|   `-- output/              # Prepared customers and later final outputs
|-- src/
|   |-- check_customer_ids.py # Check repeated IDs in the raw customer file
|   |-- standardise.py       # Load text and remove exact row copies
|   |-- match.py
|   |-- build_master.py
|   |-- evaluate.py
|   `-- pipeline.py
|-- tests/
|   `-- test_pipeline.py
`-- docs/
    |-- customer_preparation.md
    |-- mdm_policy.md
    |-- raw_data.md
    `-- quality_report.md
```

Empty data folders contain `.gitkeep` files so Git preserves the structure.
Other contents of `data/` are ignored; store and share them through approved
private storage.

## Planned workflow

1. Place source files in `data/raw/` and keep those originals unchanged.
2. Remove exact row copies, standardise values, and score candidate pairs.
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

Use Python 3.11. From the project folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/check_customer_ids.py
.\.venv\Scripts\python.exe src/standardise.py
```

The two scripts above work. The other pipeline stages and the test suite are
still placeholders.

Use synthetic customer data in committed tests. Logs and committed reports
must contain aggregate counts and metrics without customer names, email
addresses, phone numbers, addresses, or row dumps.
