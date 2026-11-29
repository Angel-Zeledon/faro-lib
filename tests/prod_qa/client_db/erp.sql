CREATE SCHEMA erp;
CREATE TABLE erp.proveedores (id serial primary key, codigo text unique, nombre text, correo text, dias_entrega int, condiciones text);
INSERT INTO erp.proveedores (codigo,nombre,correo,dias_entrega,condiciones) VALUES
 ('P01','Distribuidora Andina S.A.','ventas@andina.example',7,'30 días'),('P02','Molinos del Valle','pedidos@molinos.example',12,'contado'),
 ('P03','Químicos del Norte','compras@qnorte.example',21,'quincenal'),('P04','Importadora Pacífico',NULL,30,'60 días');
CREATE TABLE erp.productos (codigo text primary key, descripcion text, categoria text, proveedor text references erp.proveedores(codigo), costo numeric(12,2), precio numeric(12,2), activo boolean default true);
INSERT INTO erp.productos SELECT 'SKU-'||lpad(i::text,3,'0'),
  (ARRAY['Arroz','Frijol','Aceite','Azúcar','Café','Harina','Atún','Detergente','Jabón','Leche'])[1+(i%10)]||' '||(ARRAY['1kg','2kg','500g','900ml','5L'])[1+(i%5)]||' #'||i,
  (ARRAY['Granos','Abarrotes','Limpieza','Lácteos'])[1+(i%4)], 'P0'||(1+(i%4)), round((1+random()*20)::numeric,2), 0, i<>57
  FROM generate_series(1,60) i;
UPDATE erp.productos SET precio = round(costo*1.35,2);
INSERT INTO erp.productos VALUES ('SKU-ÑANDÚ ''x''','Producto con nombre raro "comillas" <b>html</b> =1+1','Rara','P01',3.5,5,true);
CREATE TABLE erp.ventas (id bigserial primary key, fecha date, codigo text, bodega text, cantidad numeric(12,2), precio numeric(12,2));
INSERT INTO erp.ventas (fecha,codigo,bodega,cantidad,precio)
SELECT d::date, p.codigo, b, greatest(0, round((5 + (substr(p.codigo,5,3)::int % 9)*2) * (1+0.3*sin(extract(doy from d)/58.0)) * (CASE WHEN extract(dow from d) IN (5,6) THEN 1.4 ELSE 1 END) * (0.6+random()*0.8)))::numeric, p.precio
FROM generate_series(date '2025-05-01', current_date - 1, interval '1 day') d
CROSS JOIN erp.productos p CROSS JOIN (VALUES ('Central'),('Norte')) w(b)
WHERE p.codigo LIKE 'SKU-0%' AND (substr(p.codigo,5,3)::int % 7 <> 0 OR random() < 0.15);
-- intermittent SKUs (every 7th) sell rarely; one SKU with only 3 sales; returns as negatives
INSERT INTO erp.ventas (fecha,codigo,bodega,cantidad,precio) VALUES (current_date-40,'SKU-ÑANDÚ ''x''','Central',2,5),(current_date-20,'SKU-ÑANDÚ ''x''','Central',1,5),(current_date-3,'SKU-ÑANDÚ ''x''','Central',4,5),(current_date-10,'SKU-001','Central',-3,5);
CREATE TABLE erp.inventario (codigo text, bodega text, existencia numeric(12,2), actualizado timestamptz default now(), primary key(codigo,bodega));
INSERT INTO erp.inventario SELECT codigo, b, round((random()*300)::numeric) FROM erp.productos CROSS JOIN (VALUES ('Central'),('Norte')) w(b);
UPDATE erp.inventario SET existencia = 0 WHERE codigo IN ('SKU-002','SKU-003');
UPDATE erp.inventario SET existencia = -5 WHERE codigo = 'SKU-004' AND bodega='Norte';
CREATE VIEW erp.v_ventas_diarias AS SELECT fecha, codigo AS sku, sum(cantidad) AS unidades FROM erp.ventas GROUP BY 1,2;
CREATE SCHEMA tienda_b;
CREATE TABLE tienda_b.sales ("Date" timestamp, "Item Code" text, "Qty Sold" text, store text);
INSERT INTO tienda_b.sales SELECT d + time '10:00', 'B-'||i, (2+i%5)::text, 'Main' FROM generate_series(date '2025-11-01', current_date-1, '1 day') d, generate_series(1,8) i;
INSERT INTO tienda_b.sales VALUES (now()-interval '2 day','B-1','n/a','Main'),(now()-interval '2 day','B-2','1,5','Main'),(NULL,'B-3','4','Main'),(now(),NULL,'2','Main');
CREATE ROLE stockai_ro LOGIN PASSWORD :'ropw';
GRANT USAGE ON SCHEMA erp, tienda_b TO stockai_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA erp, tienda_b TO stockai_ro;
ALTER ROLE stockai_ro SET default_transaction_read_only = on;
