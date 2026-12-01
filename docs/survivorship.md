# Which values survive?

Each approved customer group becomes one master row. A customer kept separate
also gets one master row. The original source files stay unchanged.

## Choosing a source row

The **anchor** is the row with the most nonblank cleaned fields. If rows tie,
choose the smallest customer ID in text order. We have no trusted update time,
so we do not claim that a value is the latest one.

The address is a bundle: address, city, postal code, and country come from
one source row. Choose the row with the most complete cleaned address bundle;
break ties using the anchor ranking. Never build a new address from different rows.

## Rules for every field

| Master field | Rule |
| --- | --- |
| `master_id` | `M_` plus the first 20 SHA-256 characters of the smallest old customer ID. |
| `customer_id` | Keep that smallest old customer ID as the group's main source ID. |
| `first_name`, `last_name` | Use both cleaned names from the anchor row. |
| `email`, `phone` | Use the first nonblank cleaned value in anchor ranking order. |
| `birth_date` | Use the one known cleaned date. Reject a merge with conflicting known dates. |
| `address`, `city`, `postal_code`, `country` | Use the cleaned address bundle from one source row. |
| `signup_date` | Use the earliest known valid date. Record all sources that have that date. |
| `marketing_consent` | Any `false` wins. Use `true` only when every source says `true`; otherwise leave blank. |
| `loyalty_tier` | Use the first nonblank cleaned tier in anchor ranking order. Do not automatically choose the highest tier. |
| `anchor_customer_id` | Record the source ID of the anchor row. |
| `source_customer_ids` | Store all source IDs as a sorted JSON list. |
| `record_count` | Count the different source IDs in the group. |
| `review_status` | `merged`, `held_separate`, or `single`, based on the saved group decision. |
| `approval_type` | `ai_demo` or `human` for a merged group; `not_required` for a separate row. |

Cleaned names and addresses use lowercase. Accents and punctuation are kept.
If no usable source value exists, leave the master value blank and explain why.
An incomplete address bundle stays incomplete; another row does not fill its gaps.

An ambiguous signup date may be earlier than the chosen known date. The value
therefore means **earliest known valid date**, not a proven first signup.

## Trace every value

`rules.yaml` contains the exact strategy for all 19 master columns. The build
writes a provenance entry for every field, including blank and generated values.
Each entry records the master ID, field, value, source IDs, rule, and reason.
This makes it possible to explain every surviving value.

## Stable IDs and approval

Master IDs stay the same when the same groups are rebuilt or input rows are
reordered. Adding a lower customer ID to a group can change its master ID.
A future system that needs permanent IDs should keep a separate ID registry.

`ai_demo` means an AI-assisted approval for this synthetic project, as requested
in the current task. It is not human confirmation of the review labels.
Uncertain groups stay separate.
