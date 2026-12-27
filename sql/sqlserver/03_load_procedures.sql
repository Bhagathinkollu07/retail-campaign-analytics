/* Stored procedures that validate staging data and load the star schema.
   Run order: EXEC dw.usp_run_load;  (it calls the others in a transaction) */
USE RetailCampaignDW;
GO

/* Validation: move bad order rows to stg.rejected_orders, keep the good ones */
CREATE OR ALTER PROCEDURE stg.usp_validate_orders
AS
BEGIN
    SET NOCOUNT ON;
    TRUNCATE TABLE stg.rejected_orders;

    -- 1. duplicate order_id: keep the first row, reject the rest
    WITH d AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY (SELECT NULL)) AS rn
        FROM stg.orders
    )
    DELETE FROM d
    OUTPUT deleted.order_id, deleted.customer_id, deleted.product_id, deleted.quantity, 'duplicate order_id', SYSDATETIME()
    INTO stg.rejected_orders (order_id, customer_id, product_id, quantity, reject_reason, rejected_at)
    WHERE rn > 1;

    -- 2. missing customer
    DELETE FROM stg.orders
    OUTPUT deleted.order_id, deleted.customer_id, deleted.product_id, deleted.quantity, 'missing customer_id', SYSDATETIME()
    INTO stg.rejected_orders (order_id, customer_id, product_id, quantity, reject_reason, rejected_at)
    WHERE NULLIF(LTRIM(RTRIM(customer_id)), '') IS NULL;

    -- 3. quantity must be a positive number
    DELETE FROM stg.orders
    OUTPUT deleted.order_id, deleted.customer_id, deleted.product_id, deleted.quantity, 'quantity <= 0', SYSDATETIME()
    INTO stg.rejected_orders (order_id, customer_id, product_id, quantity, reject_reason, rejected_at)
    WHERE ISNULL(TRY_CAST(quantity AS INT), 0) <= 0;

    -- 4. unknown customer or product
    DELETE o
    OUTPUT deleted.order_id, deleted.customer_id, deleted.product_id, deleted.quantity, 'unknown customer or product', SYSDATETIME()
    INTO stg.rejected_orders (order_id, customer_id, product_id, quantity, reject_reason, rejected_at)
    FROM stg.orders o
    WHERE NOT EXISTS (SELECT 1 FROM stg.customers c WHERE c.customer_id = o.customer_id)
       OR NOT EXISTS (SELECT 1 FROM stg.products  p WHERE p.product_id  = o.product_id);

    SELECT reject_reason, COUNT(*) AS rejected FROM stg.rejected_orders GROUP BY reject_reason;
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_load_dim_date
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @d DATE = (SELECT MIN(TRY_CAST(order_date AS DATE)) FROM stg.orders),
            @e DATE = (SELECT MAX(TRY_CAST(order_date AS DATE)) FROM stg.orders);
    WHILE @d <= @e
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM dw.dim_date WHERE full_date = @d)
            INSERT dw.dim_date VALUES (
                CONVERT(INT, FORMAT(@d, 'yyyyMMdd')), @d, YEAR(@d), DATEPART(QUARTER, @d), MONTH(@d),
                LEFT(DATENAME(MONTH, @d), 3), DATENAME(WEEKDAY, @d),
                CASE WHEN DATENAME(WEEKDAY, @d) IN ('Saturday', 'Sunday') THEN 1 ELSE 0 END);
        SET @d = DATEADD(DAY, 1, @d);
    END
END;
GO

/* Dimensions: MERGE so the load can be re-run safely (insert new, update changed) */
CREATE OR ALTER PROCEDURE dw.usp_load_dimensions
AS
BEGIN
    SET NOCOUNT ON;
    MERGE dw.dim_customer AS t
    USING (SELECT customer_id, region, segment, TRY_CAST(signup_date AS DATE) AS signup_date FROM stg.customers) AS s
       ON t.customer_id = s.customer_id
    WHEN MATCHED AND (t.region <> s.region OR t.segment <> s.segment)
        THEN UPDATE SET region = s.region, segment = s.segment
    WHEN NOT MATCHED THEN INSERT (customer_id, region, segment, signup_date)
        VALUES (s.customer_id, s.region, s.segment, s.signup_date);

    MERGE dw.dim_product AS t
    USING (SELECT product_id, product_name, category, TRY_CAST(unit_price AS DECIMAL(10,2)) AS unit_price FROM stg.products) AS s
       ON t.product_id = s.product_id
    WHEN MATCHED AND t.unit_price <> s.unit_price THEN UPDATE SET unit_price = s.unit_price
    WHEN NOT MATCHED THEN INSERT (product_id, product_name, category, unit_price)
        VALUES (s.product_id, s.product_name, s.category, s.unit_price);

    MERGE dw.dim_campaign AS t
    USING (SELECT campaign_id, campaign_name, channel, TRY_CAST(start_date AS DATE) AS start_date,
                  TRY_CAST(end_date AS DATE) AS end_date, TRY_CAST(budget AS DECIMAL(12,2)) AS budget
           FROM stg.campaigns) AS s
       ON t.campaign_id = s.campaign_id
    WHEN MATCHED AND t.budget <> s.budget THEN UPDATE SET budget = s.budget
    WHEN NOT MATCHED THEN INSERT (campaign_id, campaign_name, channel, start_date, end_date, budget)
        VALUES (s.campaign_id, s.campaign_name, s.channel, s.start_date, s.end_date, s.budget);
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_load_facts
AS
BEGIN
    SET NOCOUNT ON;
    INSERT dw.fact_sales (order_id, date_key, customer_key, product_key, campaign_key,
                          quantity, unit_price, gross_amount, discount_amount, net_amount)
    SELECT o.order_id,
           CONVERT(INT, FORMAT(TRY_CAST(o.order_date AS DATE), 'yyyyMMdd')),
           c.customer_key, p.product_key, ISNULL(k.campaign_key, 0),
           x.qty, x.price,
           ROUND(x.qty * x.price, 2),
           ROUND(x.qty * x.price * x.disc, 2),
           ROUND(x.qty * x.price, 2) - ROUND(x.qty * x.price * x.disc, 2)
    FROM stg.orders o
    CROSS APPLY (SELECT TRY_CAST(o.quantity AS INT) AS qty,
                        TRY_CAST(o.unit_price AS DECIMAL(10,2)) AS price,
                        TRY_CAST(o.discount_pct AS DECIMAL(5,2)) AS disc) x
    JOIN dw.dim_customer c ON c.customer_id = o.customer_id
    JOIN dw.dim_product  p ON p.product_id  = o.product_id
    LEFT JOIN dw.dim_campaign k ON k.campaign_id = NULLIF(o.campaign_id, '')
    WHERE NOT EXISTS (SELECT 1 FROM dw.fact_sales f WHERE f.order_id = o.order_id);   -- incremental

    MERGE dw.fact_web_sessions AS t
    USING (SELECT CONVERT(INT, FORMAT(TRY_CAST(session_date AS DATE), 'yyyyMMdd')) AS date_key, channel,
                  TRY_CAST(sessions AS INT) AS sessions, TRY_CAST(conversions AS INT) AS conversions
           FROM stg.web_sessions) AS s
       ON t.date_key = s.date_key AND t.channel = s.channel
    WHEN MATCHED THEN UPDATE SET sessions = s.sessions, conversions = s.conversions
    WHEN NOT MATCHED THEN INSERT VALUES (s.date_key, s.channel, s.sessions, s.conversions);
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_run_load
AS
BEGIN
    SET NOCOUNT ON; SET XACT_ABORT ON;
    BEGIN TRAN;
        EXEC stg.usp_validate_orders;
        EXEC dw.usp_load_dim_date;
        EXEC dw.usp_load_dimensions;
        EXEC dw.usp_load_facts;
    COMMIT;
    SELECT (SELECT COUNT(*) FROM dw.fact_sales) AS fact_sales_rows,
           (SELECT COUNT(*) FROM stg.rejected_orders) AS rejected_rows;
END;
GO
