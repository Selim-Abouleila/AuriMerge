# AuriMerge

University project: **Golden Record - One Customer, One Truth**.
Resolve duplicate customer rows into one golden record per person and link
orders to the resulting master records through an old-ID-to-master-ID crosswalk.

The raw export and repeated-ID check are complete. See the
[raw data guide](docs/raw_data.md) for the source tables and first checks.
The [customer preparation step](docs/customer_preparation.md) uses pandas to
remove 8 exact copies, leaving 1,233 working records.

The [data profile](docs/data_profile.md) and
[field cleaning](docs/standardisation.md) are complete. Starting matching and
approval rules are in the [MDM policy](docs/mdm_policy.md) and `rules.yaml`.
The [Splink matcher](docs/matching.md) now produces 56 candidate pairs.
The [100-pair AI-assisted review](docs/labelling.md) and
[provisional quality report](docs/quality_report.md) are ready. Human label
checks, approved person merges, and golden records are still to do.
The ShopFast data is synthetic and approved for public sharing. The CSV files
in `data/`, including the review labels, are included in this repository.

## Structure

```text
aurimerge/
|-- README.md
|-- requirements.txt
|-- .gitignore
|-- .gitattributes           # Git LFS settings for the large score file
|-- rules.yaml
|-- data/
|   |-- raw/                 # Original customers.csv and orders.csv
|   |-- review/              # Review queue, labelled pairs, merge decisions
|   `-- output/              # Prepared customers and later final outputs
|-- src/
|   |-- check_customer_ids.py # Check repeated IDs in the raw customer file
|   |-- profile_customers.py # Count missing values and format issues
|   |-- standardise.py       # Remove exact copies and add cleaned fields
|   |-- match.py             # Splink scores and the review queue
|   |-- label_pairs.py       # Sample pairs and import human checks
|   |-- build_master.py
|   |-- evaluate.py
|   `-- pipeline.py
|-- tests/
|   |-- test_evaluate.py
|   |-- test_label_pairs.py
|   |-- test_match.py
|   |-- test_standardise.py
|   `-- test_pipeline.py
`-- docs/
    |-- customer_preparation.md
    |-- data_profile.md
    |-- labelling.md
    |-- matching.md
    |-- mdm_policy.md
    |-- raw_data.md
    |-- standardisation.md
    `-- quality_report.md
```

Empty data folders contain `.gitkeep` files so Git preserves the structure.
CSV files are tracked. Model files and JSON helper files remain local and are
ignored by Git. The scripts create these helper files during a new run.

The large `data/output/pair_scores.csv` uses Git LFS. With Git LFS installed,
run these commands after cloning to download the full file:

```powershell
git lfs install
git lfs pull
```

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
.\.venv\Scripts\python.exe src/profile_customers.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

The saved CSVs and labels are already included. You can evaluate them without
creating a new sample. Follow the [labelling guide](docs/labelling.md) to check
the initial AI labels, then run:

```powershell
.\.venv\Scripts\python.exe src/evaluate.py
```

For a new matching run, follow the [matching guide](docs/matching.md).
`label_pairs.py` creates a blank sample only when review files do not exist.
It does not choose labels and refuses to replace the included review files.

Keep scores and samples fixed during review. A clone with the Git LFS file
downloaded includes the source data, scores, and labels needed for evaluation.
Master-building and the full pipeline entry point remain placeholders.

Use synthetic customer data in committed tests. Logs and committed reports
must contain aggregate counts and metrics without customer names, email
addresses, phone numbers, addresses, or row dumps.
