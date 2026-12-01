# Matching with Splink

We use Splink with DuckDB to compare customer records. This step scores pairs;
it does not merge people.

## Input and rules

Input: `data/output/customers_standardised.csv` with 1,233 records.
Only the customer ID and cleaned matching fields enter the model.
Empty fields become `NULL`, so two missing values do not count as a match.

The six candidate rules are in `rules.yaml` and the [MDM policy](mdm_policy.md).
They select pairs for review. A shared email or phone alone does not approve
a merge.

## Model

- Email, phone, and birth date use exact comparison.
- Names, address, and city allow spelling differences.
- The starting spelling-similarity cutoff is 0.85. It is not a merge threshold.
- Training uses no reference labels. We use seed 42 and one DuckDB thread.
- The starting model assumes that strong exact-match rules find 70% of true
  matches. This is a training assumption, not measured recall.

A narrower 0.95 spelling band had no training cases in several fields. We
removed that band before labelling. The final model has no missing parameter
estimates. Scores are estimates, not proof that two records are one person.

## Outputs

| File | Contents |
| --- | --- |
| `data/output/pair_scores.csv` | All 759,528 possible pairs, scores, and candidate flags |
| `data/review/review_queue.csv` | 56 candidate pairs, sorted by score |
| `data/output/splink_model.json` | Saved model settings |
| `data/output/matching_summary.json` | Counts, versions, and input fingerprints |

The dataset is small enough to score every pair. This lets us also review
pairs that the candidate rules missed. The score file contains IDs and
comparison flags, not copies of names or contact values. The CSV files are
included in the repository. `pair_scores.csv` uses Git LFS; see the
[download steps](../README.md). The model and JSON summary remain local.

## Run

After installing the requirements:

```powershell
.\.venv\Scripts\python.exe src/match.py
```

The command replaces the scores and model. Keep the saved model and scores
fixed while labelling and evaluating. A new matching run needs a fresh review
of its evaluation results.

Next: the [100-pair review](labelling.md).
