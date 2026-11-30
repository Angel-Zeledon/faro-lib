-- The same invented ERP as erp.sql, for SQL Server 2022 (T-SQL). Run as sa.
CREATE DATABASE erp;
GO
USE erp;
GO
CREATE TABLE dbo.productos (codigo NVARCHAR(40) PRIMARY KEY, descripcion NVARCHAR(200), costo DECIMAL(12,2));
CREATE TABLE dbo.ventas (id BIGINT IDENTITY PRIMARY KEY, fecha DATE, codigo NVARCHAR(40), bodega NVARCHAR(40), cantidad DECIMAL(12,2));
CREATE TABLE dbo.inventario (codigo NVARCHAR(40), bodega NVARCHAR(40), existencia DECIMAL(12,2), PRIMARY KEY (codigo, bodega));
GO
WITH n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n WHERE i < 40)
INSERT INTO dbo.productos SELECT CONCAT('S-', RIGHT('000' + CAST(i AS VARCHAR), 3)), CONCAT(N'Producto SQL Server ', i), ROUND(1 + RAND(CHECKSUM(NEWID())) * 20, 2) FROM n;
GO
WITH d AS (SELECT CAST('2025-06-01' AS DATE) AS f UNION ALL SELECT DATEADD(day, 1, f) FROM d WHERE f < DATEADD(day, -2, CAST(GETDATE() AS DATE)))
INSERT INTO dbo.ventas (fecha, codigo, bodega, cantidad)
SELECT d.f, p.codigo, 'Central',
       ROUND((4 + CAST(RIGHT(p.codigo, 3) AS INT) % 7) * (CASE WHEN DATEPART(weekday, d.f) IN (6, 7) THEN 1.4 ELSE 1 END) * (0.6 + RAND(CHECKSUM(NEWID())) * 0.8), 0)
FROM d CROSS JOIN dbo.productos p
OPTION (MAXRECURSION 2000);
GO
INSERT INTO dbo.inventario SELECT codigo, 'Central', ROUND(RAND(CHECKSUM(NEWID())) * 300, 0) FROM dbo.productos;
GO
CREATE LOGIN stockai_ro WITH PASSWORD = '$(ROPW)', CHECK_POLICY = OFF;
CREATE USER stockai_ro FOR LOGIN stockai_ro;
ALTER ROLE db_datareader ADD MEMBER stockai_ro;
GO
