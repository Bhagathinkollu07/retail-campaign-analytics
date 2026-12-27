# Retail Campaign Intelligence & Revenue Forecasting

An end-to-end analytics project: raw retail data goes through an ETL pipeline with data validation, into a star-schema data warehouse, then into reporting views, a revenue forecast and a Power BI report.

> All data is **synthetic**. It is made by `data/generate_data.py` with a fixed seed, so the results below can be reproduced exactly. No real company or customer data is used.

![Revenue forecast](docs/revenue_forecast.png)

## What it does

| Step | What happens | Where |
|---|---|---|
| 1. Generate | Creates customers, products, monthly campaigns, ~44K orders and daily web sessions. Adds duplicates, missing customer ids and zero quantities on purpose. | `data/generate_data.py` |
| 2. Validate | Rejects duplicate orders, missing customers, bad quantities and unknown keys, and keeps them in a rejects file with the reason. | `etl/validation.py` |
| 3. Transform & load | Builds the star schema (4 dimensions, 2 facts) and reporting views. | `etl/run_pipeline.py` (SQLite), `sql/sqlserver/` (SQL Server) |
| 4. Forecast | Forecasts monthly revenue with Holt-Winters and tests it on a 6-month holdout against a seasonal-naive baseline. | `forecasting/forecast_revenue.py` |
| 5. Report | DAX measures for revenue, YoY, campaign share, revenue per budget dollar, conversion rate. | `powerbi/measures.dax` |

## Data model

```
                 dim_date
                    |
dim_customer --- fact_sales --- dim_product
                    |
               dim_campaign          fact_web_sessions --- dim_date
```

- **fact_sales**: one row per order line (quantity, gross, discount, net amount)
- **fact_web_sessions**: sessions and conversions per day and channel
- **dim_campaign** has a key 0 row, "No campaign", so every sale joins to a campaign

## Results on the synthetic data

From `python etl/run_pipeline.py`:

- 43,768 raw orders, of which **777 were rejected** (433 duplicate order ids, 216 missing customer ids, 128 zero quantities) and 42,991 loaded

From `python forecasting/forecast_revenue.py`, on a holdout of the last 6 months:

| Model | MAPE |
|---|---|
| Holt-Winters (additive trend, multiplicative seasonality) | **3.3%** |
| Seasonal naive (same month last year) | 9.8% |

## How to run

```bash
pip install -r requirements.txt
python data/generate_data.py          # 1. make raw CSVs in data/raw/
python etl/run_pipeline.py            # 2-3. validate and load output/warehouse.db
python forecasting/forecast_revenue.py  # 4. forecast + chart
pytest -q                             # validation tests
```

### On SQL Server

Run the scripts in `sql/sqlserver/` in order in SSMS:

1. `01_create_warehouse.sql` creates the `RetailCampaignDW` database with `stg` (staging) and `dw` (star schema) schemas
2. `02_load_staging.sql` bulk loads the CSVs into staging (set `@path` first)
3. `03_load_procedures.sql` creates the validation and load procedures, then run `EXEC dw.usp_run_load;`
4. `04_reporting_views.sql` creates the views Power BI connects to

The loads use `MERGE` and an "insert only new order ids" rule, so they can be re-run without creating duplicates.

## Tools

SQL Server (T-SQL, stored procedures, views, MERGE), Python (pandas, statsmodels, matplotlib), SQLite, Power BI (DAX), pytest.
