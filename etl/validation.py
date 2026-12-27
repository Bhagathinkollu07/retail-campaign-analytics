"""Data validation checks that run inside the ETL before anything is loaded.

Each check returns (good_rows, rejected_rows). Rejected rows keep a
`reject_reason` column so problems can be reviewed instead of silently dropped.
"""
import pandas as pd


def _reject(df: pd.DataFrame, mask: pd.Series, reason: str):
    bad = df[mask].copy()
    bad["reject_reason"] = reason
    return df[~mask], bad


def drop_duplicate_orders(orders: pd.DataFrame):
    """Exact duplicate order_id rows: keep the first, reject the rest."""
    return _reject(orders, orders.duplicated(subset="order_id", keep="first"), "duplicate order_id")


def require_customer(orders: pd.DataFrame):
    missing = orders["customer_id"].isna() | (orders["customer_id"].astype(str).str.strip() == "")
    return _reject(orders, missing, "missing customer_id")


def require_positive_quantity(orders: pd.DataFrame):
    return _reject(orders, orders["quantity"].fillna(0) <= 0, "quantity <= 0")


def require_known_keys(orders: pd.DataFrame, customers: pd.DataFrame, products: pd.DataFrame):
    unknown = ~orders["customer_id"].isin(customers["customer_id"]) | \
              ~orders["product_id"].isin(products["product_id"])
    return _reject(orders, unknown, "unknown customer or product")


def validate_orders(orders, customers, products):
    """Run every check in order. Returns clean orders and one rejects table."""
    rejects = []
    for check in (drop_duplicate_orders, require_customer, require_positive_quantity):
        orders, bad = check(orders)
        rejects.append(bad)
    orders, bad = require_known_keys(orders, customers, products)
    rejects.append(bad)
    return orders.reset_index(drop=True), pd.concat(rejects, ignore_index=True)
