"""
Kai Purchase Invoice responses (3, 4, 5, 6 ... jitni bhi) mila kar
EK Sales Invoice payload banata hai.

- Har purchase batch ki apni row banti hai, is liye same item_code
  multiple batches ke saath repeat hota hai (jaise RMS sale mein hota hai)
- Rows item_code ke hisaab se sort hoti hain, taake ek item ke saare
  batches saath saath aayein
- Same batch do baar aaye (same file do dafa di) to sirf ek baar count hota hai
- Failed responses aur alag shop wali files skip hoti hain (warning ke saath)
- posting_date kabhi kisi bhi purchase ki posting_date se pehle nahi hoti
- rms_sales_invoice_number har run par unique

Usage:
    # sale_inputs/ folder ki saari response files
    python generate_combined_sales_invoice.py

    # khud files ya folders do (jitni marzi)
    python generate_combined_sales_invoice.py file1.json file2.json file3.json
    python generate_combined_sales_invoice.py responses/

Output:
    SalesInvoicePayload/combined_sales_invoice_payload_<time>.json
"""

import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent
DEFAULT_INPUT_DIR = BASE_DIR / "responses"
OUTPUT_DIR = BASE_DIR / "SalesInvoicePayload"
FILE_PATTERN = "*purchase_invoice_response_success_*.json"

RUN_STAMP = datetime.now().strftime("%Y%m%d%H%M%S")

# ---------------- CONFIG ----------------
SHOP = "CUST-SIR-0027"               # sirf isi shop ki purchase files use hongi
COMPANY = "Unit 6 Retail"
POSTING_DATE = "2026-09-20"          # sab purchases se pehle hui to latest purchase date
POSTING_TIME = "08:15:00"
DUE_DAYS = 5

QTY_PERCENT = 100                    # har batch ki kitni % qty bechni hai
FIXED_QTY = {                        # {item_code: qty} har batch par fixed qty (optional)
    # "FW003": 2,
}
ONLY_ITEMS = None                    # e.g. ["FB002-F01-L", "FW003"]  (None = saare)
EXCLUDE_ITEMS = []                   # e.g. ["FM058"]
RATE_MARKUP_PERCENT = 0              # purchase rate par markup
FIXED_SALE_RATES = {                 # {item_code: rate} (optional)
    # "FB002-F01-L": 210,
}
INTEGER_UOMS = {"Nos", "Pcs", "Unit", "Box", "Pack"}
QTY_DECIMALS = 3

TAXES = {
    "POS Fee": 744,
    "Sales Promotions": -5362,
    "Loyalty Expense": -1077,
    "Home Delivery Income": 750,
    "Home Delivery Expenses": -800,
    "Entertainment Expenses": 0,
    "Sales Tax": 0,
    "Other Income": 0,
}

RMS_DISCOUNT_ITEMS = [
    {"item_code": "NG356", "item_name": "Non Woven Bag general 15 x 18 Fabric", "discount": 28},
    {"item_code": "NG357", "item_name": "Non Woven Bag general 18 x 22 Fabric", "discount": 5334},
]
# ----------------------------------------


def collect_input_files():
    """Args mein files/folders, warna sale_inputs/ folder."""
    targets = [Path(a) for a in sys.argv[1:]] or [DEFAULT_INPUT_DIR]
    files = []

    for target in targets:
        if target.is_dir():
            files.extend(sorted(target.glob(FILE_PATTERN)))
        elif target.is_file():
            files.append(target)
        else:
            print(f"WARNING: not found, skipped: {target}")

    # same file do dafa na aaye
    unique, seen = [], set()
    for f in files:
        key = f.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(f)

    if not unique:
        raise FileNotFoundError(
            f"Koi response file nahi mili. Files ko {DEFAULT_INPUT_DIR} mein rakhein "
            f"ya path argument mein dein."
        )
    return unique


def load_receipt(path):
    """Valid hone par purchase_receipt return, warna None (warning ke saath)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"WARNING: {path.name} valid JSON nahi ({e}), skipped")
        return None

    if not data.get("success"):
        print(f"WARNING: {path.name} success response nahi, skipped")
        return None

    try:
        receipt = data["response"]["message"]["data"]["purchase_receipt"]
    except (KeyError, TypeError):
        print(f"WARNING: {path.name} mein purchase_receipt nahi mila, skipped")
        return None

    file_shop = data.get("shop")
    if file_shop and file_shop != SHOP:
        print(f"WARNING: {path.name} shop {file_shop} ki hai ({SHOP} nahi), skipped")
        return None

    return receipt


def clean_qty(qty, uom):
    if uom in INTEGER_UOMS:
        return int(math.floor(qty + 1e-9))
    factor = 10 ** QTY_DECIMALS
    value = math.floor(qty * factor + 1e-9) / factor
    return int(value) if float(value).is_integer() else value


def item_allowed(code):
    if ONLY_ITEMS is not None and code not in ONLY_ITEMS:
        return False
    return code not in EXCLUDE_ITEMS


def build_rows(receipts):
    rows, seen_batches = [], set()
    duplicates = skipped_zero = 0

    for receipt in receipts:
        for row in receipt.get("items", []):
            code = row["item_code"]
            batch = row.get("batch_no")

            if not batch:
                print(f"WARNING: {receipt['name']} / {code} ka batch_no missing, skipped")
                continue
            if not item_allowed(code):
                continue

            key = (code, batch)
            if key in seen_batches:
                duplicates += 1
                continue
            seen_batches.add(key)

            wanted = FIXED_QTY.get(code, row["qty"] * QTY_PERCENT / 100)
            qty = clean_qty(min(wanted, row["qty"]), row.get("uom"))
            if qty <= 0:
                skipped_zero += 1
                continue

            rate = FIXED_SALE_RATES.get(
                code, round(row["rate"] * (1 + RATE_MARKUP_PERCENT / 100), 2)
            )

            rows.append({
                "item_code": code,
                "qty": qty,
                "rate": rate,
                "rms_other_tax": 0,
                "rms_tax": 0,
                "batch_no": batch,
            })

    if duplicates:
        print(f"INFO: {duplicates} duplicate batch rows ignore kiye")
    if skipped_zero:
        print(f"INFO: {skipped_zero} rows ki qty 0 bani, skip kiye")

    # ek item ke saare batches saath saath
    rows.sort(key=lambda r: (r["item_code"], r["batch_no"]))
    return rows


def resolve_posting_date(receipts):
    latest = max(datetime.strptime(r["posting_date"], "%Y-%m-%d") for r in receipts)
    wanted = datetime.strptime(POSTING_DATE, "%Y-%m-%d")
    if wanted < latest:
        print(
            f"INFO: posting date {POSTING_DATE} purchases se pehle thi -> "
            f"{latest.strftime('%Y-%m-%d')}"
        )
        return latest
    return wanted


def main():
    files = collect_input_files()

    receipts, used_files = [], []
    for f in files:
        receipt = load_receipt(f)
        if receipt:
            receipts.append(receipt)
            used_files.append(f.name)

    if not receipts:
        raise ValueError("Koi valid purchase response nahi mila")

    rows = build_rows(receipts)
    if not rows:
        raise ValueError("Koi item nahi bana (filters ya qty check karein)")

    posting = resolve_posting_date(receipts)
    date_str = posting.strftime("%Y-%m-%d")

    payload = {
        "shop": SHOP,
        "rms_sales_invoice_number": f"RMS-SI-{RUN_STAMP}",
        "posting_date": date_str,
        "posting_time": POSTING_TIME,
        "remarks": f"RMS sale sync {date_str}",
        "due_date": (posting + timedelta(days=DUE_DAYS)).strftime("%Y-%m-%d"),
        "company": receipts[0].get("company", COMPANY),
        "taxes": TAXES,
        "rms_discount_item": RMS_DISCOUNT_ITEMS,
        "items": rows,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUTPUT_DIR / f"combined_sales_invoice_payload_{RUN_STAMP}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    item_codes = {r["item_code"] for r in rows}
    multi = sum(1 for c in item_codes if sum(r["item_code"] == c for r in rows) > 1)
    total = round(sum(r["qty"] * r["rate"] for r in rows), 2)

    print("=" * 60)
    print("COMBINED SALES INVOICE PAYLOAD")
    print("=" * 60)
    print(f"Files used      : {len(used_files)}")
    for name, rec in zip(used_files, receipts):
        print(f"  - {rec['name']}  ({len(rec.get('items', []))} items)  {name}")
    print(f"Invoice number  : {payload['rms_sales_invoice_number']}")
    print(f"Posting date    : {payload['posting_date']} {payload['posting_time']}")
    print(f"Rows (batches)  : {len(rows)}")
    print(f"Unique items    : {len(item_codes)}  ({multi} items multiple batches mein)")
    print(f"Total qty       : {round(sum(r['qty'] for r in rows), QTY_DECIMALS)}")
    print(f"Items total     : {total}")
    print(f"Saved to        : {out_file}")


if __name__ == "__main__":
    main()