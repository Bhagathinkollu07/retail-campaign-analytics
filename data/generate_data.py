"""Generate synthetic raw data for the retail campaign project.

The data is fake (made with a fixed random seed) so the project can be shared
publicly. A few problems are added on purpose (duplicate orders, missing
customer ids, bad amounts) so the ETL validation step has something to catch.

Usage:
    python data/generate_data.py            # writes CSVs to data/raw/
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
RAW_DIR = Path(__file__).resolve().parent / "raw"
START, END = "2023-01-01", "2025-12-31"

REGIONS = ["Northeast", "Southeast", "Midwest", "Southwest", "West"]
SEGMENTS = ["New", "Regular", "Loyal"]
CATEGORIES = {
    "Apparel": (15, 80),
    "Footwear": (40, 150),
    "Home": (10, 120),
    "Electronics": (50, 600),
    "Beauty": (8, 60),
}
CHANNELS = ["Email", "Social", "Search", "Display"]


def make_customers(rng, n=4000):
    signup = pd.to_datetime(START) + pd.to_timedelta(rng.integers(0, 900, n), unit="D")
    return pd.DataFrame({
        "customer_id": [f"C{i:05d}" for i in range(1, n + 1)],
        "region": rng.choice(REGIONS, n),
        "segment": rng.choice(SEGMENTS, n, p=[0.4, 0.4, 0.2]),
        "signup_date": signup.date,
    })


def make_products(rng):
    rows, pid = [], 1
    for cat, (lo, hi) in CATEGORIES.items():
        for _ in range(30):
            rows.append({
                "product_id": f"P{pid:04d}",
                "product_name": f"{cat} item {pid}",
                "category": cat,
                "unit_price": round(float(rng.uniform(lo, hi)), 2),
            })
            pid += 1
    return pd.DataFrame(rows)


def make_campaigns(rng):
    rows = []
    starts = pd.date_range(START, END, freq="MS")
    for i, s in enumerate(starts, start=1):
        channel = CHANNELS[i % len(CHANNELS)]
        rows.append({
            "campaign_id": f"K{i:03d}",
            "campaign_name": f"{s:%b %Y} {channel} campaign",
            "channel": channel,
            "start_date": s.date(),
            "end_date": (s + pd.Timedelta(days=20)).date(),
            "budget": round(float(rng.uniform(5000, 25000)), 2),
        })
    return pd.DataFrame(rows)


def make_orders(rng, customers, products, campaigns):
    days = pd.date_range(START, END, freq="D")
    rows, oid = [], 1
    camp = campaigns.assign(start_date=pd.to_datetime(campaigns.start_date),
                            end_date=pd.to_datetime(campaigns.end_date))
    for d in days:
        # trend + yearly seasonality (Nov/Dec peak) + weekend lift
        base = 25 + 0.012 * (d - days[0]).days
        season = 1 + 0.35 * np.exp(-((d.month - 11.5) ** 2) / 1.5)
        weekend = 1.15 if d.dayofweek >= 5 else 1.0
        active = camp[(camp.start_date <= d) & (camp.end_date >= d)]
        lift = 1.2 if len(active) else 1.0
        n = rng.poisson(base * season * weekend * lift)
        for _ in range(n):
            p = products.iloc[rng.integers(len(products))]
            qty = int(rng.choice([1, 1, 1, 2, 2, 3]))
            disc = float(rng.choice([0, 0, 0.05, 0.10, 0.15]))
            cid = active.campaign_id.iloc[0] if len(active) and rng.random() < 0.45 else ""
            rows.append({
                "order_id": f"O{oid:07d}",
                "order_date": d.date(),
                "customer_id": customers.customer_id.iloc[rng.integers(len(customers))],
                "product_id": p.product_id,
                "campaign_id": cid,
                "quantity": qty,
                "unit_price": p.unit_price,
                "discount_pct": disc,
            })
            oid += 1
    orders = pd.DataFrame(rows)

    # data quality problems on purpose
    dup = orders.sample(frac=0.01, random_state=SEED)
    missing = orders.sample(frac=0.005, random_state=SEED + 1).index
    orders.loc[missing, "customer_id"] = ""
    bad = orders.sample(frac=0.003, random_state=SEED + 2).index
    orders.loc[bad, "quantity"] = 0
    orders = pd.concat([orders, dup]).sample(frac=1, random_state=SEED).reset_index(drop=True)
    return orders


def make_web(rng, campaigns):
    days = pd.date_range(START, END, freq="D")
    rows = []
    for d in days:
        for ch in CHANNELS:
            sessions = int(rng.poisson(300 if ch in ("Search", "Email") else 180))
            rows.append({
                "session_date": d.date(),
                "channel": ch,
                "sessions": sessions,
                "conversions": int(rng.binomial(sessions, 0.025)),
            })
    return pd.DataFrame(rows)


def main():
    rng = np.random.default_rng(SEED)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    customers = make_customers(rng)
    products = make_products(rng)
    campaigns = make_campaigns(rng)
    orders = make_orders(rng, customers, products, campaigns)
    web = make_web(rng, campaigns)
    for name, df in [("customers", customers), ("products", products),
                     ("campaigns", campaigns), ("orders", orders), ("web_sessions", web)]:
        df.to_csv(RAW_DIR / f"{name}.csv", index=False)
        print(f"wrote {name}.csv  ({len(df):,} rows)")


if __name__ == "__main__":
    main()
