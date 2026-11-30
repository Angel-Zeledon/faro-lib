-- The same invented ERP as erp.sql, for MySQL 8. Run as root; @ropw is the
-- read-only user's password, set by the caller (SET @ropw = '...').
CREATE DATABASE IF NOT EXISTS erp CHARACTER SET utf8mb4;
USE erp;
CREATE TABLE productos (codigo VARCHAR(40) PRIMARY KEY, descripcion VARCHAR(200), proveedor VARCHAR(10), costo DECIMAL(12,2));
CREATE TABLE ventas (id BIGINT AUTO_INCREMENT PRIMARY KEY, fecha DATE, codigo VARCHAR(40), bodega VARCHAR(40), cantidad DECIMAL(12,2));
CREATE TABLE inventario (codigo VARCHAR(40), bodega VARCHAR(40), existencia DECIMAL(12,2), PRIMARY KEY (codigo, bodega));

SET SESSION cte_max_recursion_depth = 5000;
INSERT INTO productos (codigo, descripcion, proveedor, costo)
WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n WHERE i < 40)
SELECT CONCAT('M-', LPAD(i, 3, '0')), CONCAT('Producto MySQL ', i), CONCAT('P0', 1 + i % 4), ROUND(1 + RAND() * 20, 2) FROM n;

INSERT INTO ventas (fecha, codigo, bodega, cantidad)
WITH RECURSIVE d AS (SELECT DATE('2025-06-01') AS f UNION ALL SELECT f + INTERVAL 1 DAY FROM d WHERE f < CURDATE() - INTERVAL 1 DAY)
SELECT d.f, p.codigo, 'Central',
       GREATEST(0, ROUND((4 + CAST(SUBSTRING(p.codigo, 3) AS UNSIGNED) % 7) * (CASE WHEN DAYOFWEEK(d.f) IN (6, 7) THEN 1.4 ELSE 1 END) * (0.6 + RAND() * 0.8)))
FROM d CROSS JOIN productos p;

INSERT INTO inventario SELECT codigo, 'Central', ROUND(RAND() * 300) FROM productos;

CREATE USER 'stockai_ro'@'%' IDENTIFIED BY 'CHANGE_ME' REQUIRE SSL;
GRANT SELECT ON erp.* TO 'stockai_ro'@'%';
