import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent
RESPONSE_DIR = BASE_DIR / "responses"
OUTPUT_FILE = BASE_DIR / "ShopReturnPayload" / "updated_shop_return_payload.json"

# ---------------- CONFIG ----------------
CUSTOMER = "CUST-SIR-0027"
SHOP = "CUST-SIR-0027"
COMPANY = "Unit 6"
VEHICLE_NO = "9141"
RETURN_TYPE = "Shop Return"
RETURN_REFERENCE = "26100056817"     # har return ka alag hona chahiye
CUSTOMER_TYPE = "Employee"

BATCH_PREFIX = "R"                   # return batch prefix ("" = same batch)
RETURN_QTY_PERCENT = 100             # purchase qty ka kitna % wapas karna hai (100 = poora)
FIXED_RETURN_QTY = {                 # kisi item ki fixed return qty (optional)
    # "FK005-F01": 1,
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


def make_return_batch(batch_no):
    if not batch_no:
        return None
    if BATCH_PREFIX and batch_no.startswith(BATCH_PREFIX):
        return batch_no
    return f"{BATCH_PREFIX}{batch_no}"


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
            "batch_no": make_return_batch(row.get("batch_no")),
        })
    return items


def build_payload(receipt):
    return {
        "customer": CUSTOMER,
        "company": COMPANY,
        "shop": SHOP,
        "vehicle_no": VEHICLE_NO,
        "return_type": RETURN_TYPE,
        "return_refrence": RETURN_REFERENCE,
        "customer_type": CUSTOMER_TYPE,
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
    print("SHOP RETURN PAYLOAD GENERATED")
    print("=" * 60)
    print(f"Source response : {response_file.name}")
    print(f"Purchase Receipt: {receipt['name']}")
    print(f"Return reference: {payload['return_refrence']}")
    print(f"Items           : {len(payload['items'])}")
    for i in payload["items"]:
        print(f"  - {i['item_code']} | qty {i['qty']} | rate {i['rate']} | batch {i['batch_no']}")
    print(f"Items total     : {total}")
    print(f"Saved to        : {OUTPUT_FILE}")


if __name__ == "__main__":
    main()