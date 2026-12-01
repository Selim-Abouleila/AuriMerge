# Customer group review

Review date: 2026-12-01. Policy version: 2.

We checked all 56 possible duplicate groups. Each group has two customer rows.
We compared the identity evidence in the blind review cards. Model scores and
the earlier labels were not used to approve these groups.

| Decision | Groups | Action |
| --- | ---: | --- |
| `merge` | 53 | Join the two rows in the demo master. |
| `unsure` | 3 | Keep both rows separate. Ask a human to check later. |
| `keep_separate` | 0 | No group received a final different-person decision. |

The three unsure groups are P037, P084, and P088. Names and email usernames
agree, but birth-date evidence, contact details, and locations disagree.
There is not enough evidence to merge them or call them different people.

For approved groups, several identity fields agree. A name or an email
username alone is not enough. Five approved groups have phone conflicts:
P009, P033, P040, P053, and P063. Their names, birth dates, addresses, and
email usernames agree. The phone survival rule must handle these conflicts.
P015 and P029 have compatible but ambiguous birth dates. A merge does not
make those dates certain. P043 has no clean country value on either row.

## Approval status

These are **AI-assisted demo decisions**, made under the request to finish
this synthetic university project. The reviewer is `Codex AI steward` and
the approver is `Codex AI demo approver`. They are AI roles, not two human
reviewers. Human validation is still pending for every group.

The approval for an `unsure` group approves keeping it on hold; it does not
approve a merge. The earlier 100 reference labels were not changed or
confirmed by this review. Their quality metrics remain provisional.

## Decision file

`data/review/merge_decisions.csv` has one row per group. It saves the member
IDs, decision, reason, reviewer, approver, dates, and policy version.
Every row has `approval_type=ai_demo` and `human_confirmed=false`.

The group ID is based on the sorted customer IDs. The source fingerprint is
a SHA-256 checksum of all 13 original fields for the group, read as text
from `customers_prepared.csv`. Records are sorted by customer ID and saved
as compact JSON with sorted field names before hashing. If those source
values change, the old decision must not be used without a new review.
