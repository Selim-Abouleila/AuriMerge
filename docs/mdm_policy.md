# MDM policy

Status: policy version 2. Matching, group review, and the demo master are ready.
The build applies 53 recorded AI-assisted demo merge decisions. Human checking
is still pending. `rules.yaml` holds the matching and field survival rules.

## Exact-copy rule

Compare every column, including `customer_id`. When all values match, keep
the first row in the raw file and remove the later copy from the working data.
Keep every field value as it is. Rows with any different value stay separate.

This rule is applied in `src/standardise.py`. The raw file stays unchanged.
See [Customer preparation](customer_preparation.md) for the result.

## Ownership and approval

Team: **ASA Tech**.

| Role | Job | Team member |
| --- | --- | --- |
| Owner & Lead | Approve each customer group before a merge | Selim ABOULEILA |
| Steward | Review possible matches and explain the decision | Adam HAMDI and Selim ABOULEILA |
| Custodian | Run the code and apply approved decisions | Ayoub TIR |
| Quality & Privacy | Check accuracy and keep customer values out of logs | Khalil HAOUARI |

Save each decision in
`data/review/merge_decisions.csv`, with the customer IDs, reason, reviewer,
approver, dates, and policy version. The choices are `merge`, `keep_separate`,
or `unsure`. Keep unsure cases separate until they are resolved.

For this synthetic project, the request to finish the demo allows `ai_demo`
approvals. These name the AI reviewer and AI demo approver and always keep
`human_confirmed=false`. They are not human sign-off. A `human` approval needs
a named human approver and `human_confirmed=true`.

The decision file also records the approval type, group ID, and a checksum of
the source records. Reject stale decisions, unknown IDs, and overlapping
groups. See the [group review](group_review.md) for all 56 decisions.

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
the team must confirm the labels before treating it as verified accuracy. See the
[quality report](quality_report.md). Do not tune on evaluation labels.

## Survivorship

Every one of the 19 master fields has a rule in `rules.yaml`. The
[survivorship guide](survivorship.md) explains blanks, conflicts, and ties.
Use the most complete cleaned row as the main source. Keep an address together
from one row. Reject conflicting known birth dates. A false marketing consent
wins; an unknown consent never becomes true.

`field_provenance.csv` records the rule, sources, and reason for every value,
including blanks and generated fields. IDs are repeatable for the same groups.
Adding a smaller source ID to a group can change its master ID.

## Crosswalk and orders

Map every original customer ID to exactly one existing master ID. Retain the
original customer ID on orders and add the master ID through the crosswalk.
Keep every order row, including repeated order IDs. When no customer exists,
leave `master_id` blank and list the row in `unmatched_orders.csv`.
See [Master records and orders](master_and_orders.md) and
[final checks](final_checks.md).

## Privacy

The ShopFast data is synthetic and approved for public sharing. Source,
review, and output CSVs are tracked in Git. Model and JSON helper files remain
local. Use synthetic fixtures in tests. Logs and reports contain only aggregate
counts and metrics, with no customer values or row dumps.
