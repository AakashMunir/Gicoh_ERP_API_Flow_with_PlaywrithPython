import json
from pathlib import Path

INPUT_FILE = Path(__file__).with_name("Rahbar_EME_Combined_Payload.json")

OUTPUT_DIR = Path(__file__).with_name("Separate_Orders")


def split_orders():

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        original_data = json.load(file)

    orders = original_data.get("orders", [])

    if not orders:
        raise ValueError("No orders found in JSON.")

    OUTPUT_DIR.mkdir(exist_ok=True)

    print(f"Total Orders: {len(orders)}")

    for index, order in enumerate(orders, start=1):

        separate_payload = {
            "request_from": original_data.get("request_from", "RMS"),
            "orders": [order]
        }

        order_id = order.get("order_id", f"Order_{index}")

        output_file = OUTPUT_DIR / f"Order_{index}_{order_id}.json"

        with output_file.open("w", encoding="utf-8") as file:
            json.dump(
                separate_payload,
                file,
                indent=4,
                ensure_ascii=False
            )

        print(f"Created: {output_file.name}")

    print("\nAll orders separated successfully!")


if __name__ == "__main__":
    split_orders()