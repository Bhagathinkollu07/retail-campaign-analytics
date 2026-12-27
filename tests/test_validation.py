import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etl"))
from validation import validate_orders  # noqa: E402

customers = pd.DataFrame({"customer_id": ["C1", "C2"]})
products = pd.DataFrame({"product_id": ["P1"]})


def orders(rows):
    return pd.DataFrame(rows, columns=["order_id", "customer_id", "product_id", "quantity"])


def test_duplicate_order_is_rejected_once():
    clean, rej = validate_orders(orders([["O1", "C1", "P1", 1], ["O1", "C1", "P1", 1]]), customers, products)
    assert len(clean) == 1
    assert list(rej.reject_reason) == ["duplicate order_id"]


def test_missing_customer_is_rejected():
    clean, rej = validate_orders(orders([["O1", "", "P1", 1]]), customers, products)
    assert clean.empty and rej.reject_reason[0] == "missing customer_id"


def test_zero_quantity_is_rejected():
    clean, rej = validate_orders(orders([["O1", "C1", "P1", 0]]), customers, products)
    assert clean.empty and rej.reject_reason[0] == "quantity <= 0"


def test_unknown_product_is_rejected():
    clean, rej = validate_orders(orders([["O1", "C2", "P9", 1]]), customers, products)
    assert clean.empty and rej.reject_reason[0] == "unknown customer or product"


def test_good_row_passes():
    clean, rej = validate_orders(orders([["O1", "C2", "P1", 2]]), customers, products)
    assert len(clean) == 1 and rej.empty
