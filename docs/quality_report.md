# Matching quality report

**Status: provisional agreement with AI labels. Human checking is still needed.**
These results do not prove the true precision or recall of the whole dataset.

## Method

Splink scored 759,528 pairs from 1,233 customer records. The starting rules
selected 56 candidate pairs. This matching step did not merge people.

We reviewed 100 pairs: all 56 candidates and 44 random outside pairs.
Candidate-connected customers stayed together. Tuning and evaluation share
no customer IDs. See the [sampling and labelling guide](labelling.md).

Two AI reviewers used blind comparison cards, without model scores. They
labelled 53 pairs as the same person, 44 as different people, and 3 as unsure.
**None of the labels has been confirmed by a human.**

## Tuning

The tuning split has 50 pairs: 49 decided and 1 unsure. We chose the threshold
that gives the highest weighted F1 on those 49 decided pairs. Ties prefer
higher precision, then the higher threshold. Evaluation labels were not used.

The suggested probability threshold is **0.9999999999981044**.
Keep its full value when reproducing this run. This is a provisional score
cutoff, not permission to merge. Automatic person merges remain off.

## Evaluation results

The evaluation split has 50 pairs: **48 decided and 2 unsure**.
The two unsure pairs are excluded from the table below.

| Check on the 48 decided pairs | Result |
| --- | ---: |
| True positives: predicted match, AI label says match | 26 |
| False positives: predicted match, AI label says different | 0 |
| False negatives: predicted different, AI label says match | 0 |
| True negatives: predicted different, AI label says different | 22 |
| Precision: TP / (TP + FP) | 100% |
| Recall: TP / (TP + FN) | 100% |
| F1: balance of precision and recall | 100% |

These percentages measure agreement with provisional AI labels. They are
not independently verified accuracy. Weighted rates are the same in this run.

The two unsure evaluation pairs are predicted as different. If both turn out
to be matches, sample recall becomes **26/28 = 92.9%**. If neither is a match,
it stays 100%. This range assumes the other labels are correct; it is not a
confidence interval.

## Limits

- The three hard, unsure cases still need a decision. Excluding them can make
  performance look better.
- All decided candidate pairs in evaluation were labelled as matches. There
  are no decided negative candidates to test false alarms within that group.
- Only 22 outside pairs were checked in evaluation. Missing a rare duplicate
  there would be easy. We cannot claim that the rules find every duplicate.
- Sampling weights cover within-split pair groups. The 380,072 pairs crossing
  splits were not sampled. Weights do not remove uncertainty from small samples.
- AI reference labels may be wrong. Candidate groups are not verified real
  identities, and pair accuracy does not prove that whole merged groups are right.

## Reproduce and finish

Keep the model, scores, and sample fixed, then run:

```powershell
.\.venv\Scripts\python.exe src/evaluate.py
```

Full aggregate results and input fingerprints are saved in
`data/output/evaluation_metrics.json`. The evaluator checks split overlap,
duplicate pairs, label types, and missing scores. It does not invent metrics
when labels are missing. Undefined metrics are saved as `null`.

Next, follow the [human-check steps](labelling.md), resolve the unsure cases,
and rerun evaluation. Update this report before presenting final accuracy.
Original data is unchanged. The synthetic review CSVs are included in the
repository; the generated JSON report remains local.

## Demo master checks

The later [group review](group_review.md) approved 53 demo merges and kept
3 uncertain groups separate. These decisions did not change the 100 reference
labels or make them human-confirmed. The metrics above remain provisional.

The master contains 1,180 records. All 1,233 old customer IDs have one master
link. All 5,207 order rows remain; 14 have missing customer references and are
listed separately. All 22,420 master field values have a source and rule.
See the [final checks](final_checks.md). These are data integrity checks;
they do not prove that the AI identity decisions are correct.
