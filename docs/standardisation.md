# Customer standardisation

We keep all 13 original fields and add 12 fields ending in `_clean`.
The customer IDs and the 1,233 records stay the same.

## Cleaning rules

| Field | Rule for the cleaned value |
| --- | --- |
| Names, address, city | Lowercase; remove outside spaces; use single spaces inside. Keep accents and punctuation. |
| Email | Trim outside spaces, lowercase, and check the basic email shape. |
| Country | Map known names and codes to `FR`, `ES`, `DE`, or `BE`. |
| Phone | Use international format with `+` and country code. Use the country field for local numbers. |
| Dates | Use `YYYY-MM-DD`. Year-first dates mean year/month/day. For other dates, keep a result only when there is one valid reading. |
| Postal code | Keep zeros. Require 4 digits for Belgium and 5 for France, Germany, or Spain. |
| Marketing consent | Use `true` or `false`. Never fill in missing consent. |
| Loyalty tier | Lowercase. Correct the known spelling `Platinium` to `platinum`. |

Phone checks use the [phonenumbers library](https://pypi.org/project/phonenumbers/).
Email and phone checks do not prove that the contact works or belongs to one person.
We do not guess a missing country or the order of an ambiguous date.

Missing or uncertain values are blank in the cleaned fields. The original
values stay available. Blank fields must not count as matches later.

## Result

Saved: `data/output/customers_standardised.csv` with **1,233 rows and 25 columns**.
The 13-column `customers_prepared.csv` is also kept unchanged.

| Field issue | Count |
| --- | ---: |
| Email fails the basic format check | 19 |
| Phone fails the library check | 235 |
| Local phone has no country | 8 |
| Birth date has two possible readings | 51 |
| Signup date has two possible readings | 96 |
| Postal code does not fit the country format | 205 |
| Postal code has no country for checking | 36 |

These are **650 field issues across 418 records**. One record can have several
issues. They are saved in `data/review/standardisation_review.csv`, with the
customer ID, field name, and reason. Missing source values are counted in the
[data profile](data_profile.md); they are not added as issues on their own.

## Run and check

After the setup steps in the [README](../README.md):

```powershell
.\.venv\Scripts\python.exe src/standardise.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Running the script again replaces the generated files. Checks cover uncertain
dates, phone countries, original values, IDs, and repeatable output. The raw
files stay unchanged. Logs show only summary counts. The synthetic CSV files
are included in the repository.

The next step is covered in the [Splink matching guide](matching.md).
