"""Generate synthetic failed syncs for the fictional Northwind Labs."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(42)  # same data every run, so the demo never changes

ENTITIES = ["Northwind US", "Northwind UK", "Northwind Canada"]
VENDORS = ["AWS", "Figma", "WeWork", "Delta", "Uline", "Gusto", "Notion", "Zoom"]
TYPES = ["card transaction", "bill", "reimbursement", "bill payment"]

# Fixed column order. DictWriter raises if a template forces a key not listed here,
# so a typo in TEMPLATES fails loudly instead of silently adding a column.
FIELDNAMES = ["object_id", "object_type", "amount", "vendor", "ramp_entity", "date", "raw_error"]

# (how many, raw error text, values forced for this error)
# A forced list alternates row by row: the 1st row gets item 1, the 2nd row item 2, and so on.
# Error text is quoted from the Ramp help article linked in each row of data/catalog.csv.
TEMPLATES = [
    (25, "Could not determine the correct NetSuite Subsidiary for this bill. "
         "Ensure this entity is associated with a NetSuite subsidiary within "
         "your Ramp Accounting Settings.", {"ramp_entity": "Northwind UK"}),
    (12, "This accounting period is closed in NetSuite. Update the dates or "
         "open this accounting period and try syncing again.",
         # Ramp shows this NetSuite message for card transactions and reimbursements.
         {"date": "2026-10-30", "object_type": ["card transaction", "reimbursement"]}),
    (8, "Please enter value(s) for: Location", {}),
    # 1482 is Gusto's NetSuite internal ID, the same one pre-flight flags as inactive.
    (6, "We weren't able to sync across the following transaction, as it appears "
        "the account (1482) you chose is not a valid selection in NetSuite.",
        {"vendor": "Gusto"}),
    (5, "Unauthorized user", {}),
    (2, "Invalid Reference Id | Invalid Reference Id : Accounts element id [6120].", {}),
    (2, "we weren't able to process your sync due to this error. there is already a "
        "vendor using that entity name. all vendors must have a unique entity name.",
        {"vendor": "Uline"}),
]

rows, n = [], 1
for count, template, forced in TEMPLATES:
    for i in range(count):
        row = {
            "object_id": f"RMP-{n:04d}",
            "object_type": random.choice(TYPES),
            "amount": round(random.uniform(40, 9000), 2),
            "vendor": random.choice(VENDORS),
            "ramp_entity": random.choice(ENTITIES),
            "date": (date(2026, 11, 1) + timedelta(days=random.randint(0, 19))).isoformat(),
        }
        # Forced values go on after every random draw above, so the random sequence,
        # and with it every other column and row, stays the same.
        row.update({k: v[i % len(v)] if isinstance(v, list) else v for k, v in forced.items()})
        row["raw_error"] = template.format(**row)
        rows.append(row)
        n += 1

random.shuffle(rows)  # real failure logs are not sorted by cause
out = Path("data/sample_failures.csv")
with out.open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
    writer.writeheader()
    writer.writerows(rows)
print(f"Wrote {len(rows)} rows to {out}")
