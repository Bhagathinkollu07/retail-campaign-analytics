/* Load the raw CSVs into staging.
   Change @path to the folder that holds data/raw on the SQL Server machine.
   (In an SSIS package, each BULK INSERT below is one Flat File Source ->
   OLE DB Destination data flow into the same staging table.) */
USE RetailCampaignDW;
GO
DECLARE @path NVARCHAR(400) = N'C:\projects\retail-campaign-analytics\data\raw\';
DECLARE @sql  NVARCHAR(MAX) = N'';

SELECT @sql = @sql + N'TRUNCATE TABLE stg.' + t + N'; BULK INSERT stg.' + t +
       N' FROM ''' + @path + t + N'.csv'' WITH (FIRSTROW = 2, FIELDTERMINATOR = '','', ROWTERMINATOR = ''0x0a'', TABLOCK);'
FROM (VALUES ('customers'), ('products'), ('campaigns'), ('orders'), ('web_sessions')) v(t);

EXEC sp_executesql @sql;

SELECT 'customers' AS tbl, COUNT(*) AS rows_loaded FROM stg.customers UNION ALL
SELECT 'products', COUNT(*) FROM stg.products UNION ALL
SELECT 'campaigns', COUNT(*) FROM stg.campaigns UNION ALL
SELECT 'orders', COUNT(*) FROM stg.orders UNION ALL
SELECT 'web_sessions', COUNT(*) FROM stg.web_sessions;
GO
