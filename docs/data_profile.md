# Customer data profile

We checked the **1,233 rows** and **13 columns** in
`data/output/customers_prepared.csv`. All input values are kept as text.

## Main results

| Column | Blank values | Spaces at the start or end | Format flags |
| --- | ---: | ---: | ---: |
| `customer_id` | 0 | 0 | Not checked |
| `first_name` | 0 | 26 | 0 |
| `last_name` | 0 | 0 | 0 |
| `email` | 48 | 9 | 19 |
| `phone` | 30 | 0 | 887 |
| `birth_date` | 0 | 0 | 172 |
| `address` | 0 | 58 | Not checked |
| `city` | 0 | 0 | Not checked |
| `postal_code` | 0 | 0 | Not checked |
| `country` | 36 | 41 | 296 |
| `signup_date` | 0 | 0 | 302 |
| `marketing_consent` | 0 | 0 | 0 |
| `loyalty_tier` | 0 | 1 | 13 |

A blank is an empty value or a value containing only spaces.
The checks can overlap, so do not add the columns together.

## What the flags mean

- Names: digits or repeated spaces inside the name.
- Email: a basic `name@domain.suffix` shape is missing after trimming spaces.
  This check does not prove that an email address works.
- Phone: the value is not already `+` followed by 7 to 15 digits, starting
  with a nonzero digit. These are format flags, not 887 invalid phone numbers.
- Dates: the value is not a valid `YYYY-MM-DD` date.
- Country: the value is not exactly `FR`, `ES`, `DE`, or `BE`.
  The other nonblank labels are country names, aliases, or case differences.
- Consent: the value is not exactly `true` or `false`.
- Loyalty tier: the value is not exactly `bronze`, `silver`, `gold`, or
  `platinum`. The flags include case differences and the spelling `Platinium`.

**51 birth dates and 96 signup dates are ambiguous:** both the day-first and
month-first readings are valid and give different dates. We should not guess.
Every nonblank date has at least one valid calendar reading.

## Run it

From the project folder:

```powershell
.\.venv\Scripts\python.exe src/profile_customers.py
```

The script saves counts in `data/review/customer_profile.csv`. It leaves the
input files unchanged and prints no customer values. The CSV is ignored by Git.

See the completed [standardisation guide](standardisation.md) for the cleaning
rules and results. The original values are kept.
