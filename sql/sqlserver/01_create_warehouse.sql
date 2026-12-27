/* Retail Campaign Warehouse - SQL Server star schema
   Run in SSMS or Azure Data Studio. Creates the database, a staging schema
   for raw CSV loads, and a dw schema for the star schema. */

IF DB_ID('RetailCampaignDW') IS NULL CREATE DATABASE RetailCampaignDW;
GO
USE RetailCampaignDW;
GO
IF SCHEMA_ID('stg') IS NULL EXEC('CREATE SCHEMA stg');
IF SCHEMA_ID('dw')  IS NULL EXEC('CREATE SCHEMA dw');
GO

/* ---------- staging: raw text, loaded as-is from CSV ---------- */
DROP TABLE IF EXISTS stg.customers, stg.products, stg.campaigns, stg.orders, stg.web_sessions, stg.rejected_orders;

CREATE TABLE stg.customers   (customer_id VARCHAR(10), region VARCHAR(20), segment VARCHAR(20), signup_date VARCHAR(20));
CREATE TABLE stg.products    (product_id VARCHAR(10), product_name VARCHAR(100), category VARCHAR(30), unit_price VARCHAR(20));
CREATE TABLE stg.campaigns   (campaign_id VARCHAR(10), campaign_name VARCHAR(100), channel VARCHAR(20),
                              start_date VARCHAR(20), end_date VARCHAR(20), budget VARCHAR(20));
CREATE TABLE stg.orders      (order_id VARCHAR(12), order_date VARCHAR(20), customer_id VARCHAR(10), product_id VARCHAR(10),
                              campaign_id VARCHAR(10), quantity VARCHAR(10), unit_price VARCHAR(20), discount_pct VARCHAR(10));
CREATE TABLE stg.web_sessions(session_date VARCHAR(20), channel VARCHAR(20), sessions VARCHAR(10), conversions VARCHAR(10));
CREATE TABLE stg.rejected_orders (order_id VARCHAR(12), customer_id VARCHAR(10), product_id VARCHAR(10),
                              quantity VARCHAR(10), reject_reason VARCHAR(50), rejected_at DATETIME2 DEFAULT SYSDATETIME());
GO

/* ---------- dimensional model ---------- */
DROP TABLE IF EXISTS dw.fact_sales, dw.fact_web_sessions, dw.dim_date, dw.dim_customer, dw.dim_product, dw.dim_campaign;

CREATE TABLE dw.dim_date (
    date_key     INT         NOT NULL PRIMARY KEY,   -- yyyymmdd
    full_date    DATE        NOT NULL,
    [year]       SMALLINT    NOT NULL,
    [quarter]    TINYINT     NOT NULL,
    [month]      TINYINT     NOT NULL,
    month_name   CHAR(3)     NOT NULL,
    day_of_week  VARCHAR(10) NOT NULL,
    is_weekend   BIT         NOT NULL
);

CREATE TABLE dw.dim_customer (
    customer_key INT IDENTITY(1,1) PRIMARY KEY,
    customer_id  VARCHAR(10) NOT NULL UNIQUE,
    region       VARCHAR(20) NOT NULL,
    segment      VARCHAR(20) NOT NULL,
    signup_date  DATE        NOT NULL
);

CREATE TABLE dw.dim_product (
    product_key  INT IDENTITY(1,1) PRIMARY KEY,
    product_id   VARCHAR(10)   NOT NULL UNIQUE,
    product_name VARCHAR(100)  NOT NULL,
    category     VARCHAR(30)   NOT NULL,
    unit_price   DECIMAL(10,2) NOT NULL
);

CREATE TABLE dw.dim_campaign (
    campaign_key  INT IDENTITY(0,1) PRIMARY KEY,     -- 0 = "No campaign"
    campaign_id   VARCHAR(10)   NOT NULL UNIQUE,
    campaign_name VARCHAR(100)  NOT NULL,
    channel       VARCHAR(20)   NOT NULL,
    start_date    DATE          NULL,
    end_date      DATE          NULL,
    budget        DECIMAL(12,2) NOT NULL
);
INSERT INTO dw.dim_campaign (campaign_id, campaign_name, channel, budget) VALUES ('', 'No campaign', 'None', 0);

CREATE TABLE dw.fact_sales (
    order_id        VARCHAR(12)   NOT NULL PRIMARY KEY,
    date_key        INT           NOT NULL REFERENCES dw.dim_date(date_key),
    customer_key    INT           NOT NULL REFERENCES dw.dim_customer(customer_key),
    product_key     INT           NOT NULL REFERENCES dw.dim_product(product_key),
    campaign_key    INT           NOT NULL REFERENCES dw.dim_campaign(campaign_key),
    quantity        INT           NOT NULL,
    unit_price      DECIMAL(10,2) NOT NULL,
    gross_amount    DECIMAL(12,2) NOT NULL,
    discount_amount DECIMAL(12,2) NOT NULL,
    net_amount      DECIMAL(12,2) NOT NULL
);
CREATE INDEX ix_fact_sales_date     ON dw.fact_sales(date_key) INCLUDE (net_amount);
CREATE INDEX ix_fact_sales_campaign ON dw.fact_sales(campaign_key) INCLUDE (net_amount);

CREATE TABLE dw.fact_web_sessions (
    date_key    INT         NOT NULL REFERENCES dw.dim_date(date_key),
    channel     VARCHAR(20) NOT NULL,
    sessions    INT         NOT NULL,
    conversions INT         NOT NULL,
    CONSTRAINT pk_fact_web PRIMARY KEY (date_key, channel)
);
GO
