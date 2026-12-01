# MDM policy

Status: starting rules are defined and pair matching has run. No person merges
have run. `src/match.py` reads `rules.yaml`. See [Matching](matching.md).

## Exact-copy rule

Compare every column, including `customer_id`. When all values match, keep
the first row in the raw file and remove the later copy from the working data.
Keep every field value as it is. Rows with any different value stay separate.

This rule is applied in `src/standardise.py`. The raw file stays unchanged.
See [Customer preparation](customer_preparation.md) for the result.

## Ownership and approval

| Role | Job | Team member |
| --- | --- | --- |
| Owner & Lead | Approve each customer group before a merge | To assign |
| Steward | Review possible matches and explain the decision | To assign |
| Custodian | Run the code and apply approved decisions | To assign |
| Quality & Privacy | Check accuracy and keep customer values out of logs | To assign |

Assign names before approving person merges. Save each decision in
`data/review/merge_decisions.csv`, with the customer IDs, reason, reviewer,
approver, dates, and policy version. The choices are `merge`, `keep_separate`,
or `unsure`. Keep unsure cases separate until they are resolved.

## Matching rules

Use Splink with DuckDB to compare the cleaned fields. Convert empty strings
to missing values (`NULL`) first. Missing values never count as a match.

A pair becomes a candidate when it shares at least one of these:

- An email address.
- A phone number.
- A last name and birth date.
- A first name and birth date.
- A last name, postal code, and country.
- A first name and last name.

Every field in the chosen rule must be present. A candidate is only a pair
to check, not an approved merge. These starting rules may miss some pairs.
Later, check pairs outside these rules when measuring recall.

Compare names and addresses for small spelling differences. Email, phone,
and birth date give other evidence. Postal code and country support the check.
A shared contact detail or address alone is not enough to merge people.
Different known birth dates need review; do not silently choose one date.

The Steward checks the evidence. The Owner & Lead approves the whole customer
group, including possible conflicts between its members, before a merge.

Automatic person merges are off. The 100-pair review separates tuning and
evaluation. A threshold suggested from AI-assisted labels is provisional;
the team must confirm the labels before approving its use. See the
[quality report](quality_report.md). Do not tune on evaluation labels.

## Survivorship

To do in microstep 13: define which value survives for every master field,
including empty values, conflicts, and ties. Define stable master IDs and keep
a link to the source records. These rules must exist before building the master.

## Crosswalk and orders

Map every original customer ID to exactly one existing master ID. Retain the
original customer ID on orders and add the master ID through the crosswalk.

## Privacy

The ShopFast data is synthetic and approved for public sharing. Source,
review, and output CSVs are tracked in Git. Model and JSON helper files remain
local. Use synthetic fixtures in tests. Logs and reports contain only aggregate
counts and metrics, with no customer values or row dumps.
