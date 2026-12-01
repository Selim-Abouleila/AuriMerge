# MDM policy

Status: the exact-copy rule below is defined. Complete the remaining policy
before merging different customer records.

## Exact-copy rule

Compare every column, including `customer_id`. When all values match, keep
the first row in the raw file and remove the later copy from the working data.
Keep every field value as it is. Rows with any different value stay separate.

This rule is applied in `src/standardise.py`. The raw file stays unchanged.
See [Customer preparation](customer_preparation.md) for the result.

## Ownership and approval

| Responsibility | Assigned team member |
| --- | --- |
| Owner & Lead / merge approver | TBD |
| Steward | TBD |
| Custodian | TBD |
| Quality & Privacy | TBD |

Record the decision and approver for every reviewed merge in `data/review/`.
Define any permitted automatic merges explicitly before enabling them.

## Matching rules

TODO: Define standardisation, candidate generation, comparisons, thresholds,
conflicting evidence, and which pairs require human review. Keep executable
settings in `rules.yaml` consistent with this policy.

## Survivorship

TODO: Define a rule for every master field, including source priority, missing
values, conflicting values, and deterministic tie-breaking. Document master-ID
assignment and how to trace surviving values to their source records.

## Crosswalk and orders

Map every original customer ID to exactly one existing master ID. Retain the
original customer ID on orders and add the master ID through the crosswalk.

## Privacy

Keep source data, review files, and outputs in private storage. Use synthetic
fixtures in tests. Logs and committed reports contain only aggregate counts
and metrics, with no customer PII or row dumps.
