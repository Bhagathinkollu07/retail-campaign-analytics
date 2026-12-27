"""Extract -> validate -> transform -> load into a star schema.

Runs end to end with no setup: it loads into a local SQLite file
(output/warehouse.db) so anyone can try it. The same model is written for
SQL Server in sql/sqlserver/ (tables, load procedures and views).

Usage:
    python etl/run_pipeline.py
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "etl"))
from validation import validate_orders  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "output"
DB = OUT / "warehouse.db"


def extract():
    read = lambda n, **kw: pd.read_csv(RAW / f"{n}.csv", **kw)  # noqa: E731
    return {
        "customers": read("customers", parse_dates=["signup_date"]),
        "products": read("products"),
        "campaigns": read("campaigns", parse_dates=["start_date", "end_date"]),
        "orders": read("orders", parse_dates=["order_date"], dtype={"customer_id": str, "campaign_id": str}),
        "web": read("web_sessions", parse_dates=["session_date"]),
    }


def build_dim_date(start, end):
    d = pd.DataFrame({"full_date": pd.date_range(start, end, freq="D")})
    d["date_key"] = d.full_date.dt.strftime("%Y%m%d").astype(int)
    d["year"] = d.full_date.dt.year
    d["quarter"] = d.full_date.dt.quarter
    d["month"] = d.full_date.dt.month
    d["month_name"] = d.full_date.dt.strftime("%b")
    d["day_of_week"] = d.full_date.dt.day_name()
    d["is_weekend"] = (d.full_date.dt.dayofweek >= 5).astype(int)
    return d


def transform(src, clean_orders):
    dim_customer = src["customers"].reset_index().rename(columns={"index": "customer_key"})
    dim_customer["customer_key"] += 1
    dim_product = src["products"].reset_index().rename(columns={"index": "product_key"})
    dim_product["product_key"] += 1
    dim_campaign = src["campaigns"].reset_index().rename(columns={"index": "campaign_key"})
    dim_campaign["campaign_key"] += 1
    # key 0 = "No campaign", so every sale has a campaign key
    none_row = pd.DataFrame([{"campaign_key": 0, "campaign_id": "", "campaign_name": "No campaign",
                              "channel": "None", "start_date": pd.NaT, "end_date": pd.NaT, "budget": 0.0}])
    dim_campaign = pd.concat([none_row, dim_campaign], ignore_index=True)

    o = clean_orders.copy()
    o["campaign_id"] = o["campaign_id"].fillna("")
    o = (o.merge(dim_customer[["customer_id", "customer_key"]], on="customer_id")
          .merge(dim_product[["product_id", "product_key"]], on="product_id")
          .merge(dim_campaign[["campaign_id", "campaign_key"]], on="campaign_id", how="left"))
    o["campaign_key"] = o["campaign_key"].fillna(0).astype(int)
    o["date_key"] = o.order_date.dt.strftime("%Y%m%d").astype(int)
    o["gross_amount"] = (o.quantity * o.unit_price).round(2)
    o["discount_amount"] = (o.gross_amount * o.discount_pct).round(2)
    o["net_amount"] = (o.gross_amount - o.discount_amount).round(2)
    fact_sales = o[["order_id", "date_key", "customer_key", "product_key", "campaign_key",
                    "quantity", "unit_price", "gross_amount", "discount_amount", "net_amount"]]

    w = src["web"].copy()
    w["date_key"] = w.session_date.dt.strftime("%Y%m%d").astype(int)
    fact_web = w[["date_key", "channel", "sessions", "conversions"]]

    dim_date = build_dim_date(src["orders"].order_date.min(), src["orders"].order_date.max())
    return {"dim_date": dim_date, "dim_customer": dim_customer, "dim_product": dim_product,
            "dim_campaign": dim_campaign, "fact_sales": fact_sales, "fact_web_sessions": fact_web}


VIEWS = {
    "vw_monthly_revenue": """
        SELECT d.year, d.month, SUM(f.net_amount) AS revenue, COUNT(*) AS orders,
               ROUND(SUM(f.net_amount) * 1.0 / COUNT(*), 2) AS avg_order_value
        FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
        GROUP BY d.year, d.month""",
    "vw_campaign_performance": """
        SELECT c.campaign_id, c.campaign_name, c.channel, c.budget,
               COUNT(f.order_id) AS orders, ROUND(SUM(f.net_amount), 2) AS revenue,
               ROUND(SUM(f.net_amount) / NULLIF(c.budget, 0), 2) AS revenue_per_budget_dollar
        FROM dim_campaign c LEFT JOIN fact_sales f ON f.campaign_key = c.campaign_key
        WHERE c.campaign_key > 0
        GROUP BY c.campaign_id, c.campaign_name, c.channel, c.budget""",
    "vw_customer_segment_sales": """
        SELECT cu.region, cu.segment, COUNT(DISTINCT cu.customer_key) AS customers,
               ROUND(SUM(f.net_amount), 2) AS revenue
        FROM fact_sales f JOIN dim_customer cu ON cu.customer_key = f.customer_key
        GROUP BY cu.region, cu.segment""",
}


def load(tables, rejects):
    OUT.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    with sqlite3.connect(DB) as con:
        for name, df in tables.items():
            df.to_sql(name, con, index=False)
        for name, sql in VIEWS.items():
            con.execute(f"CREATE VIEW {name} AS {sql}")
    rejects.to_csv(OUT / "rejected_orders.csv", index=False)


def main():
    src = extract()
    clean, rejects = validate_orders(src["orders"], src["customers"], src["products"])
    tables = transform(src, clean)
    load(tables, rejects)
    print(f"raw orders:      {len(src['orders']):,}")
    print(f"loaded orders:   {len(tables['fact_sales']):,}")
    print(f"rejected orders: {len(rejects):,}")
    print(rejects["reject_reason"].value_counts().to_string())
    print(f"warehouse written to {DB.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
