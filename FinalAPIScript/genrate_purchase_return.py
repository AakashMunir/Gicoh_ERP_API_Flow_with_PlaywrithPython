import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent
RESPONSE_DIR = BASE_DIR / "responses"
OUTPUT_FILE = BASE_DIR / "PurchaseReturnPayload" / "updated_purchase_return_payload.json"

# ---------------- CONFIG ----------------
SHOP = "CUST-SIR-0027"
SUPPLIER = "SUP-IU-00002"
COMPANY = "Unit 6 Retail"
RETURN_POSTING_DATE = "2026-10-02"   # purchase date se pehle hui to purchase date use hogi
RETURN_POSTING_TIME = "07:45:00"
DUE_DAYS = 5                         # due_date = posting_date + DUE_DAYS
RETURN_QTY_PERCENT = 100             # purchase qty ka kitna % wapas karna hai (100 = poora)
FIXED_RETURN_QTY = {                 # kisi item ki fixed return qty (optional)
    # "FK005-F01": 1,
}

TAXES = {
    "Withholding": 0,
}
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
        code = row["item_code"]
        purchased_qty = row["qty"]

        qty = FIXED_RETURN_QTY.get(code, round(purchased_qty * RETURN_QTY_PERCENT / 100))
        if qty <= 0:
            continue
        if qty > purchased_qty:
            print(f"WARNING: {code} return qty {qty} > purchased qty {purchased_qty}, capped")
            qty = purchased_qty

        if not row.get("batch_no"):
            print(f"WARNING: {code} ka batch_no missing hai")

        items.append({
            "item_code": code,
            "qty": qty,
            "rate": row["rate"],
            "batch_no": row.get("batch_no"),
            "manufacturing_date": None,
            "expiry_date": None,
            "rms_delivery_no": None,
            "rms_tax": 0,
        })
    return items


def resolve_posting_date(receipt):
    purchase_date = datetime.strptime(receipt["posting_date"], "%Y-%m-%d")
    return_date = datetime.strptime(RETURN_POSTING_DATE, "%Y-%m-%d")

    if return_date < purchase_date:
        print(
            f"WARNING: return date {RETURN_POSTING_DATE} purchase date "
            f"{receipt['posting_date']} se pehle thi, purchase date use ho rahi hai"
        )
        return purchase_date
    return return_date


def build_payload(receipt):
    posting_date = resolve_posting_date(receipt)
    due_date = posting_date + timedelta(days=DUE_DAYS)
    date_str = posting_date.strftime("%Y-%m-%d")

    return {
        "shop": SHOP,
        "supplier": receipt.get("supplier", SUPPLIER),
        "posting_date": date_str,
        "posting_time": RETURN_POSTING_TIME,
        "remarks": f"RMS purchase return {date_str} (against {receipt['name']})",
        "due_date": due_date.strftime("%Y-%m-%d"),
        "buying_price_list": None,
        "company": receipt.get("company", COMPANY),
        "rms_sales_invoice_number": None,
        "chart_of_account": None,
        "taxes": TAXES,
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
    print("PURCHASE RETURN PAYLOAD GENERATED")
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