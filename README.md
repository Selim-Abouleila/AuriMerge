# AuriMerge

**Golden Record · One Customer, One Truth**

A small university project that finds duplicate customers, chooses one set of
values for each customer, and links their orders to the final record.

[Quick start](#quick-start) · [Architecture](#architecture) · [Outputs](#outputs) · [Documentation](#documentation)

| Master customers | Old IDs mapped | Order rows kept | Tests passed |
| :---: | :---: | :---: | :---: |
| **1,180** | **1,233** | **5,207** | **42** |

> **Demo ready.** Merges use AI-assisted demo approvals. Human checks are still
> pending, and matching accuracy is provisional.

## Architecture

The source is the ShopFast kit running PostgreSQL in Docker. Its saved CSVs
are included, so Docker is not needed to rebuild this demo.

```mermaid
flowchart LR
    A["Raw customers"] --> B["Clean + profile<br/>pandas"]
    B --> C["Match + review"]
    C -->|Saved decisions| D["Master + crosswalk"]
    R["Field rules"] --> D
    D --> E["Link every order"]
    O["Raw orders"] --> E
    C -->|Scores + labels| Q["Quality checks"]
    E --> Q

    classDef default fill:#f8fafc,stroke:#cbd5e1,color:#0f172a;
    classDef output fill:#eff6ff,stroke:#60a5fa,color:#1e3a8a;
    class D,E,Q output;
```

Matching uses Splink with DuckDB. Reviewers save labels and merge decisions.
The rebuild command uses these **saved scores, labels, and decisions**;
it does not rerun matching or create a new sample.

## Quick start

Install **Python 3.11**, **Git**, and **Git LFS**. Then run in PowerShell:

```powershell
git lfs install
git clone https://github.com/Selim-Abouleila/AuriMerge.git
cd AuriMerge
git lfs pull

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/pipeline.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Already cloned? Start with `git lfs pull` from the project folder.
Git LFS downloads the large `pair_scores.csv` file needed for evaluation.

The pipeline cleans and profiles customers, builds the master, links orders,
measures quality, and checks the outputs. Raw files, scores, and labels stay
unchanged. Package versions are fixed in [requirements.txt](requirements.txt).

## Outputs

A **golden record** is the chosen customer record. The **crosswalk** connects
each old customer ID to its master ID. **Provenance** explains where a value
came from and why it was chosen.

| File in `data/output/` | Rows | Purpose |
| --- | ---: | --- |
| [customer_master.csv](data/output/customer_master.csv) | 1,180 | One record per current customer group. |
| [crosswalk.csv](data/output/crosswalk.csv) | 1,233 | Map each `old_id` to one `master_id`. |
| [orders_resolved.csv](data/output/orders_resolved.csv) | 5,207 | Keep every order and add its master link. |
| [unmatched_orders.csv](data/output/unmatched_orders.csv) | 14 | List orders whose customer ID is absent. |
| [field_provenance.csv](data/output/field_provenance.csv) | 22,420 | Explain all 19 fields for every master. |
| [final_checks.csv](data/output/final_checks.csv) | 21 | Show the final data checks. |

All **5,193 matched orders** and **14 unmatched orders** remain in the output,
including repeated order IDs. No replacement customer is invented.

## Rules and review

The 1,241 raw customer rows contain 8 exact copies. Removing those copies
leaves 1,233 customer IDs. Matching found 56 candidate pairs. Review approved
**53 demo merges** and kept **3 uncertain groups separate**, giving 1,180 masters.

- A match score alone never approves a merge. Each merged group needs a saved decision.
- The most complete cleaned row is the main source; ties use the smallest old ID.
- Address fields stay together from one source row.
- Conflicting known birth dates block a merge. Ambiguous dates are not guessed.
- A `false` marketing consent wins. Use `true` only when every source says `true`.
- Every master field has a rule, source IDs, and a reason, including blank values.

The exact rules are in [rules.yaml](rules.yaml). Read the
[MDM policy](docs/mdm_policy.md), [group review](docs/group_review.md), and
[field survival rules](docs/survivorship.md) for details.

## Quality and remaining work

**21 data checks and 42 tests passed.** They check links, field rules, approvals,
unchanged raw data, and order preservation.

The reference sample has 100 pairs: 50 for tuning and 50 for evaluation.
Precision and recall are both **100% on 48 decided evaluation pairs**, measured
against AI labels. Two uncertain evaluation pairs are excluded. This is
provisional agreement, not verified accuracy; no labels are human-confirmed.

Human work still needed:

1. Check the 100 reference labels and rerun evaluation.
2. Confirm the 53 demo merge decisions and review the 3 uncertain groups.
3. Check the 14 missing order references against the source system.

See the [quality report](docs/quality_report.md) for the limits and the
[final checks](docs/final_checks.md) for the full results. Keep the saved scores
and sample fixed during review; follow the [labelling guide](docs/labelling.md).

## Project layout

```text
AuriMerge/
├── data/
│   ├── raw/          # Original customer and order CSVs
│   ├── review/       # Review queue, labels, and merge decisions
│   └── output/       # Prepared data, scores, master, links, and checks
├── src/              # Python scripts; start with pipeline.py
├── tests/            # Small synthetic examples and failure checks
├── docs/             # Guides, policy, and reports
├── rules.yaml        # Matching, approval, and field survival rules
├── requirements.txt  # Fixed Python package versions
└── README.md
```

The ShopFast data is synthetic and approved for public sharing. All project
CSVs are tracked; the large score file uses Git LFS. Model and JSON helper
files stay local. Logs show counts and status messages without customer values.

## Documentation

| Topic | Guides |
| --- | --- |
| Source and preparation | [Raw data](docs/raw_data.md) · [Exact copies](docs/customer_preparation.md) |
| Data quality | [Profile](docs/data_profile.md) · [Cleaning](docs/standardisation.md) |
| Matching and labels | [Splink matching](docs/matching.md) · [100-pair review](docs/labelling.md) |
| Policy and decisions | [MDM policy](docs/mdm_policy.md) · [Group review](docs/group_review.md) · [Surviving values](docs/survivorship.md) |
| Final outputs | [Master and orders](docs/master_and_orders.md) |
| Results and limits | [Quality report](docs/quality_report.md) · [Final checks](docs/final_checks.md) |

## Team

**ASA Tech** · T5 — Golden Record: One Customer, One Truth

| Member | Role | Contact |
| --- | --- | --- |
| Adam HAMDI | Steward | [adam.hamdi@efrei.net](mailto:adam.hamdi@efrei.net) |
| Selim ABOULEILA | Owner & Lead + Steward | [selim.abou-leila@efrei.net](mailto:selim.abou-leila@efrei.net) |
| Ayoub TIR | Custodian | [ayoub.tir@efrei.net](mailto:ayoub.tir@efrei.net) |
| Khalil HAOUARI | Quality & Privacy | [khalil.haouari@efrei.net](mailto:khalil.haouari@efrei.net) |

See the [MDM policy](docs/mdm_policy.md) for each role's duties and merge approval rules.
