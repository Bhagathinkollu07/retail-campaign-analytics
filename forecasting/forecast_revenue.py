"""Forecast monthly revenue and check accuracy on a holdout period.

Reads vw_monthly_revenue from the warehouse, holds out the last 6 months,
fits Holt-Winters (additive trend, multiplicative yearly seasonality) on the
rest, and reports MAPE against a seasonal-naive baseline. Then refits on all
months and forecasts the next 6.

Usage:
    python forecasting/forecast_revenue.py
"""
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from statsmodels.tsa.holtwinters import ExponentialSmoothing  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "output" / "warehouse.db"
HOLDOUT = 6
HORIZON = 6


def load_series():
    with sqlite3.connect(DB) as con:
        df = pd.read_sql("SELECT year, month, revenue FROM vw_monthly_revenue ORDER BY year, month", con)
    idx = pd.to_datetime(dict(year=df.year, month=df.month, day=1))
    return pd.Series(df.revenue.values, index=pd.DatetimeIndex(idx, freq="MS"), name="revenue")


def mape(actual, pred):
    actual, pred = np.asarray(actual), np.asarray(pred)
    return float(np.mean(np.abs((actual - pred) / actual)) * 100)


def fit(series):
    return ExponentialSmoothing(series, trend="add", seasonal="mul", seasonal_periods=12).fit()


def main():
    s = load_series()
    train, test = s[:-HOLDOUT], s[-HOLDOUT:]

    hw_pred = fit(train).forecast(HOLDOUT)
    naive_pred = train[-12:][:HOLDOUT].values  # same months last year
    results = pd.DataFrame({"actual": test, "holt_winters": hw_pred.values, "seasonal_naive": naive_pred})
    print("Holdout (last 6 months):")
    print(results.round(0).to_string())
    print(f"\nMAPE Holt-Winters:   {mape(test, hw_pred):.1f}%")
    print(f"MAPE seasonal naive: {mape(test, naive_pred):.1f}%")

    future = fit(s).forecast(HORIZON)
    out = ROOT / "output"
    future.rename("forecast").to_csv(out / "revenue_forecast.csv", index_label="month")

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(s.index, s.values, label="Actual revenue", color="#1f4e79")
    ax.plot(future.index, future.values, "--", label="Forecast (next 6 months)", color="#c55a11")
    ax.set_title("Monthly revenue and 6-month forecast (synthetic data)")
    ax.set_ylabel("Revenue ($)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "revenue_forecast.png", dpi=120)
    print(f"\nforecast written to output/revenue_forecast.csv and docs/revenue_forecast.png")


if __name__ == "__main__":
    main()
