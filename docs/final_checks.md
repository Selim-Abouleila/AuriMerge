# Final checks

The demo is built. All **21 final data checks** and **42 tests** passed.
Run all stages and checks with:

```powershell
.\.venv\Scripts\python.exe src/pipeline.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

`data/output/final_checks.csv` contains the check results without customer
values. The full pipeline compares raw file checksums before and after the
run. It also checks that the saved matching scores and reference labels stay
unchanged. Running `src/validate_outputs.py` alone checks the output relationships
but marks that before/after raw-byte check as `not_checked`.

## Results

| Check | Result |
| --- | --- |
| Raw customers | 1,241 rows; source values preserved. |
| Prepared customers | 1,233 IDs after removing 8 exact copies. |
| Review decisions | 53 AI demo merges; 3 uncertain groups kept separate. |
| Master customers | 1,180 unique master IDs. |
| Crosswalk | All 1,233 old IDs map once to an existing master. |
| Field rules | All 19 fields checked; 22,420 provenance entries. |
| Orders | All 5,207 rows and original values kept in the same order. |
| Order links | 5,193 matched; 14 unmatched and reported. |
| Precision and recall | Both 100% on 48 decided evaluation pairs, using provisional AI labels. |
| Human reference checks | 0 of 100 labels confirmed. |

The checks compare master values with the field rules, verify group approvals,
keep uncertain records separate, and check every order against the crosswalk.
Synthetic tests cover bad approvals, conflicting dates, consent, address
selection, stable IDs, missing links, and damaged output files.

## Accuracy and privacy

The 100% metrics measure agreement with AI labels. They are **not verified
real-world accuracy**. The 2 uncertain evaluation pairs are excluded; if both
are matches, sample recall would be 92.9%. Read the
[quality report](quality_report.md) for the full limits.

Source, review, and output CSVs are public because the ShopFast data is
synthetic and the project owner approved sharing it. Logs and reports use
counts and metrics, without customer values. JSON helper files remain local.

## Human work still needed

- Confirm the 100 reference labels and rerun evaluation.
- Check the 53 demo merge decisions and the 3 groups still on hold.
- Check the 14 missing order references against the source system.

Until then, present this as a working demo with AI-assisted decisions.
Policy version 2 adds merge approval and field survival rules. The matching
rules, saved scores, and reference sample stay fixed from the earlier run.
