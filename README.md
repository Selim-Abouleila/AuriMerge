# AuriMerge

University project: **Golden Record - One Customer, One Truth**.
Resolve duplicate customer rows into one golden record per person and link
orders to the resulting master records through an old-ID-to-master-ID crosswalk.

The demo is ready: **1,180 master customers**, a crosswalk for all **1,233 old
customer IDs**, and **5,207 order rows kept**. Of these orders, 14 have missing
customer references and are listed separately.

The [group review](docs/group_review.md) records 53 AI-assisted demo merges.
Three uncertain groups stay separate. All 100 reference labels still need
human confirmation, so the precision and recall results remain provisional.
See the [quality report](docs/quality_report.md) and
[final checks](docs/final_checks.md).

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
|   `-- output/              # Prepared data, master, crosswalk, orders, checks
|-- src/
|   |-- check_customer_ids.py # Check repeated IDs in the raw customer file
|   |-- profile_customers.py # Count missing values and format issues
|   |-- standardise.py       # Remove exact copies and add cleaned fields
|   |-- match.py             # Splink scores and the review queue
|   |-- label_pairs.py       # Sample pairs and import human checks
|   |-- build_master.py      # Apply decisions and field rules; link orders
|   |-- evaluate.py          # Tune and measure agreement with reference labels
|   |-- validate_outputs.py  # Check coverage, rules, approvals, and links
|   `-- pipeline.py          # Rebuild using saved reviews and scores
|-- tests/                   # Small synthetic examples and failure checks
`-- docs/                    # Simple guides, policy, and results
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

## Workflow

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

Assign team members in [the policy](docs/mdm_policy.md) before human sign-off.
The [survivorship guide](docs/survivorship.md) explains the rule for every field.

## Development

Use Python 3.11. From the project folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/pipeline.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

The pipeline uses the included review decisions, scores, and labels. It does
not retrain matching or create a new sample. It rebuilds the final CSVs and
checks that the raw files stay unchanged. See
[Master records and orders](docs/master_and_orders.md) for output details.

Follow the [labelling guide](docs/labelling.md) to check the initial AI labels.
To run evaluation alone:

```powershell
.\.venv\Scripts\python.exe src/evaluate.py
```

For a new matching run, follow the [matching guide](docs/matching.md).
`label_pairs.py` creates a blank sample only when review files do not exist.
It does not choose labels and refuses to replace the included review files.

Keep scores and samples fixed during review. A clone with the Git LFS file
downloaded includes the inputs needed to rebuild this demo.

For the earlier steps, read the [raw data guide](docs/raw_data.md),
[customer preparation](docs/customer_preparation.md),
[data profile](docs/data_profile.md), and [field cleaning](docs/standardisation.md).

Use synthetic customer data in committed tests. Logs and committed reports
must contain aggregate counts and metrics without customer names, email
addresses, phone numbers, addresses, or row dumps.
