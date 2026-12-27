/* Reporting views: clean, aggregated tables that Power BI reads directly. */
USE RetailCampaignDW;
GO

CREATE OR ALTER VIEW dw.vw_monthly_revenue AS
SELECT d.[year], d.[month],
       SUM(f.net_amount)                                  AS revenue,
       COUNT(*)                                           AS orders,
       CAST(SUM(f.net_amount) / COUNT(*) AS DECIMAL(10,2)) AS avg_order_value
FROM dw.fact_sales f
JOIN dw.dim_date d ON d.date_key = f.date_key
GROUP BY d.[year], d.[month];
GO

CREATE OR ALTER VIEW dw.vw_campaign_performance AS
SELECT c.campaign_id, c.campaign_name, c.channel, c.budget,
       COUNT(f.order_id)                                      AS orders,
       ISNULL(SUM(f.net_amount), 0)                           AS revenue,
       CAST(ISNULL(SUM(f.net_amount), 0) / NULLIF(c.budget, 0) AS DECIMAL(10,2)) AS revenue_per_budget_dollar
FROM dw.dim_campaign c
LEFT JOIN dw.fact_sales f ON f.campaign_key = c.campaign_key
WHERE c.campaign_key > 0
GROUP BY c.campaign_id, c.campaign_name, c.channel, c.budget;
GO

CREATE OR ALTER VIEW dw.vw_customer_segment_sales AS
SELECT cu.region, cu.segment,
       COUNT(DISTINCT cu.customer_key) AS customers,
       SUM(f.net_amount)               AS revenue
FROM dw.fact_sales f
JOIN dw.dim_customer cu ON cu.customer_key = f.customer_key
GROUP BY cu.region, cu.segment;
GO

CREATE OR ALTER VIEW dw.vw_channel_conversion AS
SELECT d.[year], d.[month], w.channel,
       SUM(w.sessions) AS sessions, SUM(w.conversions) AS conversions,
       CAST(100.0 * SUM(w.conversions) / NULLIF(SUM(w.sessions), 0) AS DECIMAL(5,2)) AS conversion_rate_pct
FROM dw.fact_web_sessions w
JOIN dw.dim_date d ON d.date_key = w.date_key
GROUP BY d.[year], d.[month], w.channel;
GO
