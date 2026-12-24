
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent
RESPONSE_DIR = BASE_DIR / "responses"
OUTPUT_FILE = BASE_DIR / "SalesInvoivePayload/updated_sales_invoice_payload.json"

# ---------------- CONFIG ----------------
SHOP = "CUST-SIR-0027"
COMPANY = "Unit 6 Retail"
SALES_POSTING_TIME = "08:15:00"
DUE_DAYS = 5                     # due_date = posting_date + DUE_DAYS
SALE_QTY_PERCENT = 100           # purchase qty ka kitna % bechna hai (100 = poora)
RATE_MARKUP_PERCENT = 0          # purchase rate par markup (0 = same rate)
FIXED_SALE_RATES = {             # kisi item ka fixed sale rate (optional)
    # "FK005-F01": 150,
}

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


def get_response_file():
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        if not path.exists():
            raise FileNotFoundError(f"Response file not found: {path}")
        return path

    files = sorted(
        RESPONSE_DIR.glob("*purchase_invoice_response_success_*.json"),
        key=lambda p: p.stat().st_mtime,
    )
    if not files:
        raise FileNotFoundError(f"No success response file found in {RESPONSE_DIR}")
    return files[-1]


def load_purchase_receipt(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not data.get("success"):
        raise ValueError(f"Response file is not a success response: {path}")

    try:
        return data["response"]["message"]["data"]["purchase_receipt"]
    except (KeyError, TypeError):
        raise ValueError("purchase_receipt not found in response JSON")


def build_items(receipt):
    items = []
    for row in receipt.get("items", []):
        qty = round(row["qty"] * SALE_QTY_PERCENT / 100)
        if qty <= 0:
            continue

        code = row["item_code"]
        rate = FIXED_SALE_RATES.get(
            code, round(row["rate"] * (1 + RATE_MARKUP_PERCENT / 100), 2)
        )

        if not row.get("batch_no"):
            print(f"WARNING: {code} ka batch_no missing hai")

        items.append({
            "item_code": code,
            "qty": qty,
            "rate": rate,
            "rms_other_tax": 0,
            "rms_tax": 0,
            "batch_no": row.get("batch_no"),
        })
    return items


def build_payload(receipt):
    posting_date = datetime.strptime(receipt["posting_date"], "%Y-%m-%d")
    due_date = posting_date + timedelta(days=DUE_DAYS)
    date_str = posting_date.strftime("%Y-%m-%d")
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")

    return {
        "shop": SHOP,
        # unique number har run par, taa ke duplicate reject na ho
        "rms_sales_invoice_number": f"RMS-SI-{stamp}",
        "posting_date": date_str,
        "posting_time": SALES_POSTING_TIME,
        "remarks": f"RMS sale sync {date_str} (against {receipt['name']})",
        "due_date": due_date.strftime("%Y-%m-%d"),
        "company": receipt.get("company", COMPANY),
        "taxes": TAXES,
        "rms_discount_item": RMS_DISCOUNT_ITEMS,
        "items": build_items(receipt),
    }


def main():
    response_file = get_response_file()
    receipt = load_purchase_receipt(response_file)
    payload = build_payload(receipt)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    total = sum(i["qty"] * i["rate"] for i in payload["items"])
    print("=" * 60)
    print("SALES INVOICE PAYLOAD GENERATED")
    print("=" * 60)
    print(f"Source response : {response_file.name}")
    print(f"Purchase Receipt: {receipt['name']}")
    print(f"Posting date    : {payload['posting_date']} {payload['posting_time']}")
    print(f"Items           : {len(payload['items'])}")
    for i in payload["items"]:
        print(f"  - {i['item_code']} | qty {i['qty']} | rate {i['rate']} | batch {i['batch_no']}")
    print(f"Items total     : {total}")
    print(f"Saved to        : {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
