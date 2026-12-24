
import json
from pathlib import Path

INPUT_JSON = "purchase_invoice.json"
OUTPUT_JSON = "updated_purchase_invoice_payload.json"

HIGHEST_DN_NUMBER = 34276
PREFIX = "MAT-DN-2026-"


def main():
    folder = Path(__file__).resolve().parent

    input_path = folder / INPUT_JSON
    output_path = folder / OUTPUT_JSON

    with open(input_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    items = payload["items"]

    # Unique Delivery Notes in first-appearance order
    old_dns = list(dict.fromkeys(
        item["rms_delivery_no"]
        for item in items
        if item.get("rms_delivery_no")
    ))

    # Create descending Delivery Note numbers
    mapping = {
        old_dn: f"{PREFIX}{HIGHEST_DN_NUMBER - i}"
        for i, old_dn in enumerate(old_dns)
    }

    # Update all items while preserving their grouping
    for item in items:
        old_dn = item.get("rms_delivery_no")
        if old_dn in mapping:
            item["rms_delivery_no"] = mapping[old_dn]

    # Create a NEW JSON file; original remains unchanged
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4, ensure_ascii=False)

    print("Delivery Note Mapping:")
    for old_dn, new_dn in mapping.items():
        print(f"{old_dn} -> {new_dn}")

    print(f"\nNew JSON created: {output_path}")


if __name__ == "__main__":
    main()
