# Review 100 pairs

The ShopFast kit says its data is simulated. It provides no verified map from
customer rows to real identities. Cleaned CSVs are not reference labels.

## The sample

We selected **100 pairs**: all 56 candidate pairs and 44 random pairs outside
the candidate rules. There are 50 tuning pairs and 50 evaluation pairs.

Customers connected by a candidate pair stay in the same split. Customer IDs
do not overlap between splits. Unknown duplicates outside these rules could
still belong to the same person across splits.

Each split has 28 candidates and 22 random outside pairs. Sampling uses seed
20261201. The saved weights describe the within-split pair groups only;
380,072 pairs crossing the two splits are excluded.

## Initial AI review

Two AI reviewers inspected separate blind comparison cards. They could see
field agreement and spelling differences, but not model scores or split names.
They recorded a reason for each judgment. No rule copied predictions into labels.

| Label | Meaning | Pairs |
| --- | --- | ---: |
| `1` | Probably the same person | 53 |
| `0` | Probably different people | 44 |
| `unsure` | More checking is needed | 3 |

All 100 are **AI-assisted labels awaiting human confirmation**. They are not
verified identity truth. The three unsure pairs have conflicting identity
details. Keep them unsure until a person checks the original values.

## Human check

1. Open `data/review/human_review.csv`. It shows both original
   records and the initial labels, without model scores or split information.
2. Start with the three `unsure` rows, then read both records for every pair.
   Confirm or change `label` and explain it in `reason`.
3. Replace `reviewer` with your name and set `human_confirmed` to `true` for
   each pair you checked. Use `unsure` when the evidence is not enough.
4. Import the checks and run evaluation again:

```powershell
.\.venv\Scripts\python.exe src/label_pairs.py --apply-human-review
.\.venv\Scripts\python.exe src/evaluate.py
```

Importing changes only label fields in `data/review/labelled_pairs.csv`.
It keeps the sampled pairs, tuning/evaluation splits, and weights unchanged.
Labelling a pair is not approval to merge a customer group.
The later [group review](group_review.md) records separate AI demo approvals.
It does not confirm or overwrite these reference labels.

## Files and reruns

- `labelled_pairs.csv`: labels, reasons, provenance, splits, and sample weights.
- `human_review.csv`: original records for the human check.
- `blind_pair_cards.json`: comparison-only cards used by the AI reviewers.
- `sampling_summary.json`: sampling counts, seed, and score-file fingerprint.

The CSV files are included in the repository. The JSON helper files remain
local. Keep the included labels when continuing the review.
`src/label_pairs.py` creates a new blank sample only when review files do not
exist. `--reset` discards existing review files and labels; do not use it to
continue a review.

The [quality report](quality_report.md) explains the provisional metrics.
