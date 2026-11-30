# Análisis competitivo StockAI — noviembre 2026

Fecha: 2026-11-30. Rama `docs/competitive-2026-11`. Solo documentación; no se tocó código.

**Cómo leer este documento.** Cada afirmación sobre un competidor lleva su URL. Cuando una fuente se contradice con otra se dice. "No público" significa que el proveedor no publica precio; no se inventó ninguno. Las páginas de G2 y Capterra devolvieron 403 al abrirlas directamente, así que las debilidades citadas vienen de resúmenes de búsqueda de esas mismas páginas (con su URL), no de lectura completa de las reseñas. Al final hay una lista de lo que no se pudo verificar.

Regla del repositorio (CLAUDE.md, "stability over scope"): nada de la lista de brechas se construye sin que el dueño lo elija. Este documento es una lista para elegir, no un plan aprobado.

---

## 1. Resumen ejecutivo

- StockAI compite en un hueco real: **pronóstico ML por SKU + compras + proveedor + asistente de IA, en español/portugués, desde $0 y con un techo de $199 al mes**. Los enterprise (o9, Kinaxis, SAP IBP, Blue Yonder, RELEX, Oracle) no publican precio y sus propias reseñas hablan de implementaciones largas y costosas. Los SMB occidentales (StockTrim, Inventory Planner, Prediko, Cin7) están pensados alrededor de Shopify/QuickBooks/Xero y de ventas en inglés.
- El único competidor que apunta directo al mismo cliente en LatAm, con idioma y ERPs locales, es **Datup** (Colombia, es/en/pt, clientes en Colombia, México, Perú, Honduras, Ecuador). No publica precio.
- Las brechas más claras de StockAI frente a la competencia no están en el motor de pronóstico (tiene más modelos que casi todos) sino en **conectores listos para tiendas en línea, promociones planeadas, productos nuevos automáticos, vencimientos y piloto automático por excepción**.
- Posicionamiento recomendado: "el planificador de compras que un distribuidor LatAm puede usar hoy, en su idioma, sin consultores, por menos de lo que cuesta un mes de Netstock" (sección 7).

---

## 2. Competidores: perfil

Segmentos: **E** = enterprise, **M** = mid-market, **S** = SMB. Precios en USD salvo que se indique.

| Competidor | Seg. | Posicionamiento / cliente | Precio público | LatAm / idioma | Fuente |
|---|---|---|---|---|---|
| o9 Solutions | E | Plataforma de planificación de extremo a extremo; demanda con IA, modelos para introducción de productos nuevos, sensing, escenarios | No público | Sin dato en la página consultada | [o9 demanda](https://o9solutions.com/solutions/demand-planning/) |
| Kinaxis (Maestro/RapidResponse) | E | Planificación concurrente, escenarios, sensing con clima y redes sociales, consenso con interesados | No público (tarifa por tamaño de organización y funciones, implementación aparte, según Gartner Peer Insights citado en reseñas) | Página solo en inglés y japonés | [Kinaxis demanda](https://www.kinaxis.com/en/solutions/demand-planning) |
| Blue Yonder | E | Suite de planificación y ejecución (demanda cognitiva, reposición avanzada, WMS, categorías) | No público | Presencia directa en LatAm "más de 25 años"; clientes Unicomer, Econoparts, Vidrí, Olímpica, Coca-Cola FEMSA | [BY LatAm](https://media.blueyonder.com/unicomer-group-increases-planning-and-fulfillment-efficiency-with-blue-yonder/), [Vidrí](https://www.businesswire.com/news/home/20250708478986/en/Vidr-Selects-Blue-Yonder-To-Optimize-Inventory-Management-and-Increase-Supply-Chain-Resilience) |
| SAP IBP | E | Demanda, inventario, S&OP, suministro sobre ecosistema SAP | No público; G2 muestra 7 meses promedio de implementación y 19 meses de retorno | Sin dato (la página oficial devolvió 403) | [G2 pricing](https://g2.com/products/sap-integrated-business-planning/pricing) |
| RELEX | E/M | Retail y distribución: pronóstico producto-ubicación-día, reposición, promociones, productos nuevos por referencia | No público | Sin dato de LatAm | [RELEX F&R](https://www.relexsolutions.com/relex-forecasting-and-replenishment-rfp/) |
| Oracle Fusion SCP / Demantra | E | Gestión de demanda con IA (mezcla bayesiana), reposición multi-escalón | No público | Sin dato | [Oracle](https://www.oracle.com/scm/supply-chain-planning/demand-management/) |
| ToolsGroup (SO99+/Decion) | M/E | Pronóstico probabilístico, MEIO, precio/promoción/markdown, S&OP; distribución mayorista entre sus 5 verticales; 400+ clientes, 45+ países | No público (un listado de terceros indica desde US$5,000 por función, sin confirmar) | Sitio en español; caso McDonald's Mesoamérica | [ToolsGroup](https://www.toolsgroup.com/), [precio terceros](https://www.getapp.com/operations-management-software/a/toolsgroup) |
| Slimstock (Slim4) | M | Pronóstico, reposición automática, MEIO | No público (Software Advice: a pedido) | Sin dato; 4.7/5 en 26 reseñas Capterra | [Capterra Slim4](https://www.capterra.com/p/242247/Slim4/reviews/) |
| EazyStock (Syncron) | M | Capa de optimización sobre un ERP existente (punto de reorden, EOQ, multi-ubicación, estacionalidad) | No público; lista estándar según ROI; mensual cuesta 10% más; terceros dicen desde $750 (no confiable) | Sin dato | [EazyStock precios](https://www.eazystock.com/pricing/) |
| Netstock | M | Optimización de inventario, pronóstico, S&OP, desempeño de proveedores; conectores a 60+ ERP | "Desde $900/mes", suscripción anual, cotización con formulario | Sin dato de LatAm; ISO 27001 | [Netstock precios](https://www.netstock.com/pricing/) |
| GMDH Streamline | M | Pronóstico de demanda, reposición, S&OP; distribuidores, mayoristas, e-commerce | No público | Sitio en 20 idiomas incl. español (el idioma del producto no se confirma) | [GMDH](https://gmdhsoftware.com/streamline), [precios](https://g2.com/products/gmdh-streamline/pricing) |
| Intuendi | M | Pronóstico con IA, inventario, órdenes, escenarios what-if | No público; terceros: desde €999, o ~€1,500/mes estimado | Sin dato | [Software Advice](https://www.softwareadvice.com/scm/intuendi-profile/), [SoftwareConnect](https://softwareconnect.com/reviews/intuendi) |
| Lokad | M | Pronóstico probabilístico completo (incluye plazos de entrega) + optimización con lenguaje propio (Envision) y "supply chain scientist" | No público; fuentes de terceros se contradicen ($150, $2,500, $3,500/mes) | Página en es/en/fr/de/it/ja/ru | [Lokad prob.](https://www.lokad.com/probabilistic-forecasting-in-supply-chain/) |
| LEAFIO AI | M | Retail: pronóstico, reposición, planogramas, promociones, surtido | No público | Sin dato | [G2 LEAFIO](https://www.g2.com/products/leafio-ai-retail-platform/reviews) |
| **Datup** | M | **LatAm**: demanda con deep learning (incluye productos nuevos, inflación, promociones), S&OP, compras con órdenes sugeridas "listas para el ERP", distribución, asistente conversacional AlaIA, alertas por correo y WhatsApp | No público (se revisa en una demo) | **es/en/pt; Colombia, México, Perú, Honduras, España, Ecuador; ERPs SAP HANA/B1, Siesa, Odoo, NetSuite, IFS, Dynamics 365, Infor, Epicor; ISO 27001; clientes Bimbo, Juan Valdez, Colsubsidio, Colgate** | [datup.ai](https://datup.ai) |
| StockTrim | S | Pronóstico ML, planificación de pedidos, productos nuevos sin historia, BOM multinivel (add-on), asistente de IA y MCP | **Público**: por ingresos anuales, de $49/mes (<$100K) a $2,248/mes ($30-50M), anual; más caros mensual; BOM suma; usuarios y SKUs ilimitados | Sin dato de LatAm; REST API para ERP/e-commerce/contabilidad | [StockTrim precios](https://www.stocktrim.com/pricing) |
| Inventory Planner (Sage) | S | Pronóstico y compras para e-commerce (Shopify, Brightpearl) | Solo Essentials es público: $119.99/mes; demás por cotización (G2 muestra desde $249.99) | Sin dato | [Shopify App Store](https://apps.shopify.com/inventory-planner-essentials), [G2](https://g2.com/products/inventory-planner-by-sage/pricing) |
| Prediko | S | Planificación para Shopify: pronóstico IA, órdenes de compra, alertas, agente IA "Pia", BOM add-on | **Público** por GMV anual: $49/mes (<$100K) a $3,999/mes ($45-50M); SKUs, usuarios y OC ilimitados | Facturación vía Shopify | [Prediko](https://www.prediko.io/pricing) |
| Cin7 (Core/Omni) | S/M | ERP de inventario + pedidos + ecommerce; pronóstico "ForesightAI" como add-on | **Público Core**: $349 / $599 / $1,199 al mes; Omni a cotización; precio de ForesightAI no público | 700+ integraciones, QuickBooks Online y Xero incluidos; reseñas reportan aumentos de precio | [Cin7 precios](https://www.cin7.com/pricing/), [ForesightAI](https://www.cin7.com/foresightai/) |
| Fishbowl | S | Inventario/manufactura sobre QuickBooks | **Público**: $229 / $429 / $729 al mes anual; Advanced desde $595 y $675; pronóstico solo en Scale ($729) o como add-on | Sin dato | [Fishbowl](https://fishbowlinventory.com/pricing) |
| Zoho Inventory | S | Inventario general con puntos de reorden y multi-almacén | Plan gratis + pagos; Standard $39/mes según Capterra (junio 2025), precios regionales varían | Sin dato específico | [Capterra Zoho](https://www.capterra.com/p/146241/Zoho-Inventory/pricing/) |
| Odoo Inventory | S/M | ERP; reglas min-max y MTO, lotes, valoración FIFO/promedio | Primera app gratis con usuarios ilimitados (otros módulos de pago) | Odoo tiene documentación en español | [Odoo inventario](https://www.odoo.com/app/inventory) |
| Stockagile | S | Reposición y compras, España | Desde unos 79 al mes (moneda no aclarada) según GetApp | Barcelona, España | [GetApp](https://www.getapp.com.au/software/153651/stockagile) |
| Flieber | S/M | Planificación multicanal, pronóstico basado en TimeGPT (Nixtla), simulador de reposición | No encontrado | Sin dato de LatAm | [Nixtla caso](https://www.nixtla.io/success-stories/flieber) |
| Flowspace | — | **No investigado** (se asume operador logístico/fulfillment, no planificador; sin verificar) | — | — | — |

### Debilidades documentadas (de reseñas, con fuente)

| Competidor | Debilidad citada | Fuente |
|---|---|---|
| Netstock | Sincronización con el ERP: configuración inicial pesada, datos con un día de retraso, sin datos "en vivo" de backorders, cambios en el ERP exigen ayuda del proveedor | [resumen de reseñas](https://www.softwareadvice.com/inventory-management/netstock-profile/reviews/?page=2) |
| Inventory Planner | Sin crecimiento mes a mes en el pronóstico; fallas de sincronización con Shopify; configuración inicial compleja | [reseñas Capterra](https://www.capterra.com/p/151776/Inventory-Planner/reviews/) |
| StockTrim | Curva de aprendizaje, navegación poco familiar, no sincroniza órdenes de trabajo/transferencias, necesita SKUs consistentes (muestra pequeña, ~14 reseñas) | [Capterra StockTrim](https://www.capterra.com.au/software/183451/stocktrim) |
| o9 | Implementación compleja y costosa, curva de aprendizaje | [Gartner Peer Insights](https://external.pi.gpi.aws.gartner.com/reviews/product/o9-digital-brain-platform) |
| Kinaxis | Curva de aprendizaje alta, capacitación costosa, implementación pesada | [Capterra](https://www.capterra.com/p/36429/RapidResponse/reviews/) |
| SAP IBP | Complejo, costoso para pequeñas empresas; TrustRadius lo lista como mal ajuste para pymes con poco presupuesto | [G2](https://www.g2.com/products/sap-integrated-business-planning/reviews), [SelectHub](https://www.selecthub.com/p/supply-chain-planning-software/sap-ibp/) |
| Slim4 | Integración completa con el ERP necesaria (una reseña) | [Capterra](https://www.capterra.com/p/242247/Slim4/reviews/) |
| Oracle Demantra | Complejidad y curva empinada (una reseña G2) | [G2 Demantra](https://www.g2.com/products/oracle-demantra/pricing) |
| Cin7 | Aumentos de precio y contratos poco flexibles | [Capterra Cin7](https://www.capterra.com/p/133133/Cin7/pricing/) |
| Odoo | El pronóstico nativo se basa en órdenes confirmadas y reglas manuales, no en estadística; la demanda estadística requiere módulos de terceros | [Odoo docs](https://www.odoo.com/documentation/18.0/applications/inventory_and_mrp/inventory/warehouses_storage/replenishment/report.html) |

---

## 3. Qué hace hoy StockAI (verificado en el repositorio)

Verificado leyendo el árbol y con grep en la rama `docs/competitive-2026-11` (parte de `feat/live-db-sales`, commit `f8f51ba7`).

| Capacidad | Evidencia en el repo |
|---|---|
| Pronóstico por SKU con 7 familias de modelos | `ForecastingCore/forecasting_core/models/` (arima, ets, croston, intermittent, lstm, prophet, sarimax) más LightGBM/XGBoost globales en `training/global_trainer.py` |
| Semáforo, punto de reorden, nivel de servicio | `ForecastingCore/forecasting_core/business/inventory.py` (z-score), `backend/inventory/service.py` (incluye `lead_time_std` del proveedor, línea ~1519), `backend/inventory/service_level_classes.py`, `backend/inventory/abc_xyz.py` |
| Órdenes de compra, recepciones, plazos aprendidos, aprobaciones, presupuestos | `backend/inventory/po_*`, `reception_service.py`, `po_approval_service.py`, `purchase_budget_service.py`, `supplier_health_service.py` |
| Restricciones de compra: MOQ, cajas, volumen, contenedor, escalas de precio | `backend/inventory/purchase_constraint_migrations.py`, `price_break_service.py`, `purchase_plan_service.py` |
| Portal de proveedor, confirmaciones, portal de cliente | `Frontend/src/app/proveedor/[token]`, `Frontend/src/app/cliente/[token]`, `backend/inventory/po_confirmation_service.py` |
| Transferencias, asignación de stock, multi-bodega, multi-moneda | `transfer_service.py`, `transfer_lane_service.py`, `stock_allocation_migrations.py`, `warehouse_service.py`, `backend/fx/` |
| S&OP/consenso, planes de demanda, escenarios y what-if, demanda comprometida, BOM | `consensus_migrations.py`, `demand_plan_service.py`, `scenarios/`, `what_if_service.py`, `committed_demand_service.py`, `bom_service.py` |
| Productos nuevos: pronóstico por analogía **manual** | `ForecastingCore/forecasting_core/inference/analogy.py`, `backend/inventory/analogy_service.py` |
| Calendario LatAm (feriados, quincenas, Día de la Madre...) con multiplicadores | `backend/inventory/calendar_catalog.py` (la mayoría en x1.0 neutro por decisión explícita) |
| Capital parado (inventario sin movimiento) | `backend/inventory/dead_capital.py` |
| Conteo físico con escáner, PWA instalable | `Frontend/src/app/conteo-fisico/CountScan.tsx`, `Frontend/src/app/manifest.ts` |
| Sincronización de ventas y stock desde bases de clientes | `backend/sales_sync/`, `backend/inventory_sync/presets.py` (SAP ECC y S/4, Oracle EBS, Dynamics, Business Central, JDE, Infor M3, Odoo, Magento, WooCommerce, genérico), `backend/datasources/` |
| Entrega de archivos SFTP/S3/URL, Google Sheets y OneDrive | `backend/file_drop/` |
| API pública, MCP, OAuth para conectores de Claude/ChatGPT | `backend/api/public_surface.py`, `backend/mcp/`, `backend/oauth/` |
| Asistente de IA, voz, bot de WhatsApp, reportes programados | `backend/assistant/`, `backend/voice/`, `backend/whatsapp/`, `backend/scheduled_reports/` |
| SSO/SAML/SCIM, auditoría, formación y certificación | `backend/auth/social/`, `backend/scim/`, `backend/audit/`, `backend/learning/` |
| Módulos opcionales (calidad, compras estratégicas, precios) | `backend/modules/registry.py`: **solo el interruptor** por empresa; no hay pantallas ni lógica de los tres módulos todavía (no existe ninguna ruta `/calidad-y-merma`, `/compras-estrategicas`, `/precios-y-margenes` en `Frontend/src/app`) |

**Confirmado como ausente** (grep sin resultados en código no de pruebas): vencimientos/lotes en el stock (solo aparecen en `contract_renewal*.py`, que son contratos), aceptación automática de propuestas (`auto_approve` solo aparece en `cost_center_chain_core.py`), conector de Shopify/Tiendanube/MercadoLibre (solo hay un preset SQL de WooCommerce y la palabra "shopify" como nota de "push" en `presets.py`), importación de factura electrónica (CFDI/NF-e/DTE), preset de SAP Business One (los presets SAP son ECC y S/4HANA). La carga de promociones: el perfilador reconoce una columna `promo` (`data/profiler.py:187`) y `sarimax.py` acepta regresores exógenos, pero no hay una pantalla ni un API para **planear promociones futuras con alza aprendida**; los multiplicadores del calendario son manuales.

---

## 4. Matriz de capacidades

Leyenda: SI = confirmado en fuente oficial o repo; parcial = existe con límites; no = no se encontró; ? = sin evidencia en lo consultado. Entre paréntesis, quiénes lo muestran según las fuentes de la sección 2.

| Capacidad | StockAI | Enterprise (o9, Kinaxis, BY, SAP, RELEX, Oracle) | Mid-market | SMB |
|---|---|---|---|---|
| Pronóstico ML por SKU | SI (7 familias + globales) | SI (todos; RELEX a nivel producto-tienda-día) | SI (ToolsGroup, Lokad, Datup, Intuendi, Netstock) | SI (StockTrim, Prediko, Inventory Planner, Cin7 ForesightAI add-on) |
| Pronóstico probabilístico (distribución completa) | parcial (intervalos y z-score) | SI (Oracle bayesiano) | SI (ToolsGroup, Lokad) | no |
| Punto de reorden / stock de seguridad / nivel de servicio | SI (con variabilidad del plazo del proveedor) | SI | SI (EazyStock, Slim4, ToolsGroup) | parcial (Fishbowl reorder points; Zoho; Odoo reglas) |
| MEIO (multi-escalón) | parcial (transferencias y asignación, no stock de seguridad por escalón) | SI (RELEX, Oracle) | SI (ToolsGroup, Slim4) | no |
| Promociones en el pronóstico | parcial (columna `promo` y calendario manual) | SI (RELEX, o9 TPM) | SI (LEAFIO, ToolsGroup PPMO, Datup) | ? |
| Productos nuevos sin historia | parcial (analogía manual) | SI (RELEX referencia, o9 NPI) | SI (Datup) | SI (StockTrim) |
| S&OP / consenso | SI | SI | SI (Netstock, ToolsGroup, Datup, GMDH) | no |
| Escenarios / what-if | SI | SI (Kinaxis, o9) | SI (Intuendi) | no |
| Órdenes de compra y recepciones | SI | parcial (suministro) | SI | SI (Prediko, StockTrim, Fishbowl) |
| Colaboración con proveedores (portal, confirmaciones) | SI | SI (RELEX, ToolsGroup) | parcial (Netstock desempeño de proveedores) | no |
| Aceptación automática de propuestas por excepción | no | SI (RELEX: "muchos equipos aceptan la mayoría automáticamente") | ? | ? |
| Aprendizaje de plazos de entrega | SI (a la 3.ª recepción) | ? | SI (Lokad modela incertidumbre del plazo) | ? |
| Vencimientos / lotes | no | SI (RELEX fresco, ToolsGroup comida) | ? | SI (Fishbowl Scale lotes, Odoo lotes) |
| Multi-bodega y transferencias | SI | SI | SI | SI (Prediko, StockTrim, Fishbowl) |
| Conectores ERP | parcial (presets SQL, push API) | SI (nativo en su ecosistema) | SI (Netstock 60+, EazyStock, Datup) | SI (Cin7 700+, StockTrim REST) |
| Conectores e-commerce (Shopify, etc.) | no (solo WooCommerce SQL) | n/a | ? | SI (Prediko, Inventory Planner, Cin7, StockTrim vía API) |
| Asistente de IA en lenguaje natural | SI (chat, voz, WhatsApp) | parcial (ToolsGroup "Decy") | SI (Datup AlaIA) | SI (StockTrim, Prediko "Pia") |
| MCP / conectores para Claude y ChatGPT | SI (con OAuth) | no encontrado | no encontrado | SI (StockTrim declara MCP) |
| Móvil | parcial (PWA + escaneo de conteo) | ? | Datup afirma acceso desde celular | no (Intuendi: sin app) |
| Idioma es/en/pt | SI | Kinaxis solo en/ja | ToolsGroup web es; Datup es/en/pt | no encontrado |
| Precio público | SI ($0 / $59 / $199 / desde $890) | no | no (salvo Netstock "desde $900") | SI (StockTrim, Prediko, Cin7, Fishbowl) |
| Markdown / precio dinámico | no (módulo opcional sin construir) | SI (ToolsGroup PPMO, Lokad) | parcial | no |

---

## 5. Dónde StockAI ya gana (con evidencia)

1. **Precio y acceso.** Free permanente (100 SKUs), Pro $59, Max $199 (`Frontend/src/components/landing/pricingModel.ts`). Netstock empieza en $900/mes con contrato anual; Cin7 Core $349; Inventory Planner Essentials $119.99; Fishbowl $229. Los seis enterprise no publican precio.
2. **Idioma y mercado.** Solo Datup (y el sitio de ToolsGroup en español) tocan español; ningún SMB occidental de la lista ofrece es/pt de producto. StockAI ya trae calendario LatAm (quincenas, feriados por país) en `calendar_catalog.py`.
3. **Cadena completa de compra en un producto.** Pronóstico → semáforo → OC → portal del proveedor → recepción → plazo aprendido → aprobaciones y presupuesto. Netstock/EazyStock/Slim4 se montan sobre un ERP y dependen de su sincronización (la queja principal en reseñas de Netstock); los SMB de Shopify no tienen aprobaciones ni portal.
4. **IA operable desde donde el cliente ya está.** MCP + OAuth para Claude/ChatGPT, WhatsApp bot, voz, asistente. Solo StockTrim anuncia MCP; Prediko tiene un agente propio.
5. **Sin consultoría.** Los enterprise exigen implementaciones de meses (SAP IBP: 7 meses promedio según G2). StockAI: archivo o base de datos, sincronización, entrenamiento.
6. **Sincronización con bases de clientes.** Presets SQL para SAP ECC/S4, Oracle EBS, Dynamics, Business Central, JDE, Infor M3, Odoo, Magento, WooCommerce (`backend/inventory_sync/presets.py`), más Google Sheets/OneDrive/SFTP/S3 (`backend/file_drop/`). El Excel de siempre del distribuidor entra sin ETL.
7. **Capital parado y transparencia.** `dead_capital.py`, accuracy con baselines, sistema de precisión visible; Datup solo cita métricas propias no verificadas.

---

## 6. LISTA DE BRECHAS (ordenada por impacto × factibilidad)

Impacto = cuánto mueve el resultado de un distribuidor LatAm pyme que compra y almacena. Factibilidad = qué tan cerca está de módulos existentes. Tamaño: S (días), M (1-3 semanas), L (más de 3 semanas). **Las 8 primeras son las que se recomienda implementar primero.**

### TOP 8

**1. Conector nativo de tiendas en línea (Shopify primero; luego Tiendanube/Nuvemshop y MercadoLibre) — M por conector**
- Competidores: Prediko ([Shopify App Store](https://apps.shopify.com/prediko), sincroniza recepciones de OC con inventario de Shopify), Inventory Planner ([Shopify](https://apps.shopify.com/inventory-planner-essentials)), Cin7 ([700+ integraciones](https://www.cin7.com/pricing/)), StockTrim (REST API a e-commerce). Prediko lo sitúa en 150+ integraciones ([precios](https://www.prediko.io/pricing)).
- Hoy en StockAI: nada nativo. `inventory_sync/presets.py` marca Shopify como "push" (el cliente empuja datos) y hay un preset SQL de WooCommerce. La API pública permite empujar, pero el cliente debe programar.
- Mínimo que los supera: Shopify OAuth de solo lectura (pedidos → ventas, niveles de inventario → stock) con sincronización programada, sin escribir de vuelta. Una sola tienda, una ubicación por bodega.
- Extiende: `backend/sales_sync/`, `backend/inventory_sync/`, `backend/datasources/`.
- Riesgo: CLAUDE.md prohíbe reintroducir conectores sin una cuenta real para probarlos (caso Alegra/Siigo, 2026-09-20). Se necesita una tienda de prueba antes de empezar. No se verificó cuántos clientes objetivo de StockAI usan Shopify frente a Tiendanube/MercadoLibre.

**2. Promociones planeadas con alza aprendida — M**
- Competidores: RELEX trata las promociones como entradas del modelo y marca como excepción las líneas con promoción activa ([RELEX](https://www.relexsolutions.com/relex-forecasting-and-replenishment-rfp/)); o9 y ToolsGroup (PPMO) y Datup las citan ([o9](https://o9solutions.com/solutions/demand-planning/), [ToolsGroup](https://www.toolsgroup.com/), [Datup](https://datup.ai)).
- Hoy: columna `promo` reconocida (`ForecastingCore/forecasting_core/data/profiler.py:187`), regresores exógenos solo en SARIMAX (`models/sarimax.py`), calendario manual con x1.0 neutro (`backend/inventory/calendar_catalog.py`). No hay forma de decir "el 15 al 20 hay 20% de descuento en estos SKUs" ni de medir cuánto subió la demanda la vez pasada.
- Mínimo: tabla de promociones planeadas (SKU o categoría, fechas, descuento) + alza medida del historial con la columna `promo` + aplicarla como ajuste visible sobre el pronóstico (como un ajuste de plan de demanda, auditado) y avisar en el semáforo.
- Extiende: `demand_plan_service.py`, `forecast_adjustment_service.py`, `calendar_catalog.py`, `ForecastingCore/.../features/calendar.py`.

**3. Productos nuevos: análogos sugeridos automáticamente — S/M**
- Competidores: RELEX sugiere productos de referencia y hereda la demanda base ([RELEX](https://www.relexsolutions.com/relex-forecasting-and-replenishment-rfp/)); StockTrim "forecasting for new products without sales history" ([StockTrim](https://www.stocktrim.com/pricing)); Datup y o9 lo anuncian.
- Hoy: existe pronóstico por analogía pero la persona elige los productos de referencia a mano (`inference/analogy.py`, `backend/inventory/analogy_service.py`).
- Mínimo: sugerir 3 referencias por categoría, rango de precio/costo y proveedor (similitud simple, sin ML nuevo) y proponer "así se vendieron esos en sus primeras 8 semanas". La persona confirma con un clic.
- Extiende: `analogy_service.py` y la pantalla de productos nuevos en `/inventario`.

**4. Vencimiento y vida útil por producto — M**
- Competidores: RELEX (planificación de frescos y merma por caducidad, [CORDIS](https://cordis.europa.eu/article/id/241036-efficient-food-supplychain-management-software)), Fishbowl Scale (lotes y trazabilidad, [Fishbowl](https://fishbowlinventory.com/pricing)), Odoo (lotes y series, [Odoo](https://www.odoo.com/app/inventory)), ToolsGroup (alimentos con vida útil).
- Hoy: ningún campo de vencimiento en el stock; solo vencimiento de contratos (`contract_renewal.py`).
- Mínimo: fecha de vencimiento por producto-bodega (campo opcional, importable), semáforo "por vencer" y un tope en la sugerencia de compra por vida útil (no pedir más de lo que se vende antes de vencer). Sin lotes completos todavía.
- Extiende: `inventory_stock` (migración aditiva), `purchase_plan_service.py`, `dead_capital.py`, importador `bulk_import.py`.
- Impacto alto en alimentos, farmacia y cosméticos, que son verticales de Datup. No se verificó qué fracción de los clientes de StockAI maneja perecederos.

**5. Piloto automático por excepción (aceptar propuestas dentro de reglas) — S/M**
- Competidor: RELEX, "many teams accept most proposals automatically and review only exceptions" ([RELEX](https://www.relexsolutions.com/relex-forecasting-and-replenishment-rfp/)). Prediko y StockTrim venden automatización de compras ([StockTrim](https://www.stocktrim.com/pricing)).
- Hoy: aprobaciones y presupuestos por OC (`po_approval_service.py`, `purchase_budget_service.py`); `auto_approve` solo existe en `cost_center_chain_core.py`. Todo pasa por una persona.
- Mínimo: una regla por proveedor ("aprobar solo si total menor a X, SKU con historial de 3 recepciones, dentro del presupuesto, sin alerta de calidad de datos") que genere y envíe la OC; lo demás queda en la bandeja. Registrado en auditoría y reversible (cancelación existente).
- Extiende: `po_approval_service.py`, `purchase_budget_service.py`, `backend/audit/`. Es una funcionalidad de riesgo operativo (envía pedidos), por eso conviene un modo "solo borrador" primero.

**6. Liquidación sugerida para capital parado — S**
- Competidores: ToolsGroup "price, promotion, and markdown optimization" ([ToolsGroup](https://www.toolsgroup.com/)); Lokad cubre pricing y promoción ([Lokad](https://www.lokad.com/inventory-optimization-as-a-service/)).
- Hoy: `dead_capital.py` dice cuánto dinero está parado y qué SKUs, no qué hacer.
- Mínimo: para cada SKU parado, calcular cuánto descuento libera el capital en X semanas (con margen mínimo = costo) y mostrarlo; sin elasticidad todavía. Es el primer bloque útil del módulo de precios.
- Extiende: `dead_capital.py`, `backend/modules/` (pricing).

**7. Preset de SAP Business One (y verificar Siesa) — S**
- Competidores: Datup lista SAP HANA/Business One, Siesa, Odoo, NetSuite, Dynamics ([datup.ai](https://datup.ai)); Netstock lista SAP Business One entre sus 60+ ERP ([Netstock](https://www.netstock.com/pricing/)).
- Hoy: presets para SAP ECC y S/4HANA, no para Business One (tablas OITW/OITM/OINM), y no hay preset Siesa (`backend/inventory_sync/presets.py`).
- Mínimo: un preset de lectura para Business One sobre SQL Server/HANA con el mismo mecanismo y "gotchas" que los demás. Siesa solo si hay un esquema documentado y una cuenta para probar (regla del repositorio).
- Extiende: `backend/inventory_sync/presets.py` (y `sales_sync` para ventas).

**8. Stock de seguridad empírico para demanda intermitente — M**
- Competidores: ToolsGroup (SO99+ convierte el pronóstico probabilístico en niveles de stock, [ToolsGroup](https://www.toolsgroup.com/)); Lokad (distribuciones completas, incluye plazos, [Lokad](https://www.lokad.com/probabilistic-forecasting-in-supply-chain/)); Oracle (demanda intermitente con mezcla bayesiana, [Oracle](https://www.oracle.com/scm/supply-chain-planning/demand-management/)).
- Hoy: stock de seguridad = z × desviación × √plazo (`ForecastingCore/forecasting_core/business/inventory.py:141`), más la desviación del plazo del proveedor en `backend/inventory/service.py:1519`. La normal subestima el riesgo en colas largas e intermitentes.
- Mínimo: para SKUs clasificados como intermitentes/irregulares (ya hay `abc_xyz.py` y Croston), calcular el cuantil objetivo de la demanda durante el plazo con remuestreo de los residuos del backtest; mostrar la diferencia contra la normal para que el usuario decida.
- Extiende: `business/inventory.py`, `business/policy_backtest.py`, `backend/inventory/service.py`. Se puede validar con `policy_backtest` antes de activarlo (el repo ya tiene la infraestructura).

### Resto de la lista (9-16)

| # | Brecha | Quién la tiene | Hoy en StockAI | Tamaño | Extiende |
|---|---|---|---|---|---|
| 9 | Señales externas como regresores (inflación, tipo de cambio, clima) | Datup considera inflación y promociones ([datup.ai](https://datup.ai)); Kinaxis usa clima ([Kinaxis](https://www.kinaxis.com/en/solutions/demand-planning)) | Calendario de feriados; sin series macro | M | `features/calendar.py`, `backend/fx/` |
| 10 | Importar factura electrónica del proveedor (CFDI, NF-e, DTE) como recepción | Ninguno de los investigados; **diferenciador LatAm** | No hay (grep sin resultados) | M/L por país | `reception_service.py`, `po_erp/` |
| 11 | MEIO real (stock de seguridad por escalón) | ToolsGroup, Slim4, RELEX, Oracle | Transferencias y asignación, no óptimo conjunto | L | `optimizer_service.py`, `transfer_lane_service.py` |
| 12 | Lotes y trazabilidad completa | Fishbowl Scale, Odoo | No | L | stock, recepciones |
| 13 | Conector de contabilidad (QuickBooks Online, Xero) | Fishbowl, Cin7 los incluyen ([Cin7](https://www.cin7.com/pricing/)) | No; CLAUDE.md prohíbe conectores sin cuenta de prueba | M | `backend/po_erp/` |
| 14 | Valor agregado del pronóstico (FVA) visible | o9 ([o9](https://o9solutions.com/solutions/demand-planning/)) | `evaluation/realized.py` ya evalúa los ajustes del planificador; falta una vista | S | `/precision`, `forecast_adjustment_service.py` |
| 15 | Canibalización y sustitución | RELEX (canibalización en promociones, [CORDIS](https://cordis.europa.eu/article/id/241036-efficient-food-supplychain-management-software)) | No | L | engine |
| 16 | App móvil nativa | Datup afirma acceso móvil; la mayoría de los SMB no tiene | PWA instalable | L | no recomendado ahora |

Precio por ingreso/GMV (StockTrim, Prediko) no es una brecha de funciones; se discute en la sección 7.

---

## 7. Benchmark de precios y posicionamiento

| Producto | Entrada pública | Techo público | Base del precio | Fuente |
|---|---|---|---|---|
| **StockAI** | **$0 (100 SKUs, 2 usuarios, 1 bodega)** | **Max $199; Corporate desde $890 (cotizado)** | Tope de uso, sin funciones bloqueadas | `pricingModel.ts` |
| StockTrim | $49/mes (anual, <$100K de ventas) | $2,248/mes ($30-50M), custom arriba | Ingresos anuales | [StockTrim](https://www.stocktrim.com/pricing) |
| Prediko | $49/mes (<$100K GMV) | $3,999/mes ($45-50M) | GMV anual | [Prediko](https://www.prediko.io/pricing) |
| Inventory Planner | $119.99/mes (Essentials) | no público | GMV y SKUs (según un tercero) | [Shopify](https://apps.shopify.com/inventory-planner-essentials) |
| Cin7 Core | $349/mes | $1,199/mes (Omni a cotización) | Plan, usuarios, pedidos | [Cin7](https://www.cin7.com/pricing/) |
| Fishbowl | $229/mes (2 usuarios) | $729/mes (Scale); Advanced desde $675 | Usuarios | [Fishbowl](https://fishbowlinventory.com/pricing) |
| Netstock | desde $900/mes | no público | Paquete e inventario | [Netstock](https://www.netstock.com/pricing/) |
| Zoho Inventory | gratis / ~$39 | no verificado | Plan | [Capterra](https://www.capterra.com/p/146241/Zoho-Inventory/pricing/) |
| EazyStock, Slim4, GMDH, ToolsGroup, Datup, o9, Kinaxis, BY, SAP, RELEX, Oracle, Lokad, LEAFIO | no público | no público | — | secciones 2 |

**Lectura.**
- StockAI Pro ($59) queda en el mismo escalón de entrada que StockTrim/Prediko para tiendas pequeñas, pero no cobra por ingresos y trae aprobaciones, portal de proveedor y multimoneda.
- A mayor facturación StockTrim y Prediko suben fuerte (a $10-15M de ingresos, StockTrim cobra $598-$997 al mes; Prediko $999 a $10-20M de GMV). Max a $199 es una ventaja clara para un distribuidor de ese tamaño, **siempre que los topes de SKUs de Max le alcancen**.
- Corporate desde $890 se sitúa donde empieza Netstock; ahí StockAI debe competir por profundidad (MEIO, conectores de ERP), que es justo donde tiene brechas (sección 6, ítems 7, 11, 12).

**Recomendación de posicionamiento.**
1. Mensaje: "Qué comprar hoy, cuánto y a quién, en tu idioma, sin consultores". Ataca a Netstock/EazyStock (ERP + sincronización pesada, desde $900), a los enterprise (meses de implementación) y a los SMB de Shopify (sin aprobaciones, sin proveedor).
2. Frente directo: **Datup** en LatAm. Su ventaja es la lista de ERPs locales y clientes de marca; la de StockAI es precio público y autoservicio. Cerrar conectores (ítems 1, 7) y piloto automático (5) es lo que más cambia esa comparación.
3. No competir en: S&OP corporativo multiplanta, TPM, optimización de red. Mantener la regla del repositorio: un límite es un número, nunca una puerta cerrada.

---

## 8. Módulos opcionales: qué hace cada referente y alcance mínimo competitivo

Estado hoy: solo existe el interruptor por empresa (`backend/modules/registry.py`, commit `f8f51ba7`); las tres pantallas no existen. Lo siguiente es el alcance mínimo para no parecer de juguete frente a cada referente.

### 8.1 Calidad y merma de producción (referentes: Sight Machine, Augury, Falkonry)

- **Sight Machine:** modelos de máquinas y procesos con la configuración de cada lote; analítica descriptiva, predictiva (calidad y rendimiento esperados del lote en producción) y prescriptiva (parámetros recomendados); reduce desperdicio y mejora el rendimiento de primera pasada; integra máquinas, ERP e historiadores ([Automation World](https://www.automationworld.com/process/oee/article/21109770/sight-machine-launches-datapowered-continuous-improvement-for-vertical-segments), [Counterpoint](https://www.counterpointresearch.com/sight-machine-using-ai-redefine-manufacturing-analytics/)). Fuentes de 2018-2019; no se encontró información reciente.
- **Augury:** sensores propios de vibración, campo magnético y temperatura, salud de máquinas, línea de tiempo de fallas por severidad, analistas humanos que acompañan el diagnóstico ([Augury](https://www.augury.com/lp/predictive-maintenance/)). Depende de hardware; fuera de alcance para StockAI.
- **Falkonry:** detección de anomalías en series de tiempo autosupervisada, puntaje de error de reconstrucción normalizado, reglas de alerta, sin código ([BusinessWire](https://www.businesswire.com/news/home/20220922005406/en/Falkonry-Unveils-GPU-Based-High-Speed-Time-Series-Anomaly-Detection-Application)).
- **Alcance mínimo para StockAI:** no competir en sensores en vivo. Subir un CSV de lotes de producción (variables de proceso + merma/scrap), entrenar un modelo con el mismo motor, mostrar qué variables explican la merma y marcar lotes fuera de patrón, con alerta por correo/WhatsApp. Es el equivalente "pyme con Excel" de Sight Machine; el punto fuerte es que reutiliza `forecasting_core` y el asistente.

### 8.2 Inteligencia de compras estratégicas (referentes: Sievo, Suplari, Keelvar)

- **Sievo:** analítica de gasto, seguimiento del ciclo de vida de ahorros, gestión de iniciativas, benchmarking y contratos; apunta a grandes empresas, sin precio público ([Sievo](https://sievo.com/products/procurement-analytics), [Gartner/GetApp](https://www.getapp.com/operations-management-software/a/sievo/)).
- **Suplari:** "inteligencia de compras" sobre el ERP: deduplicación continua de proveedores, agentes de IA que marcan ahorros, riesgo y cumplimiento, consulta en lenguaje natural ([Suplari](https://suplari.com/), [supplier intelligence](https://suplari.com/spend-intelligence/supplier-intelligence)).
- **Keelvar:** abastecimiento por licitación (RFQ/RFI/RFB), subastas, escenarios de adjudicación optimizados con restricciones, trazabilidad completa ([Keelvar](https://www.keelvar.com/keelvar-sourcing-optimization)).
- **Alcance mínimo para StockAI:** (a) comparar cotizaciones de varios proveedores por producto y marcar la brecha de precio (StockAI ya tiene escalas de precio en `price_break_service.py` y scorecard de proveedores); (b) variación de precio de compra entre sucursales/proveedores desde las OC históricas; (c) pronóstico de precios de insumos con el mismo motor; (d) borrador de negociación con IA (ya existe infraestructura de narrativa). No incluir subastas ni adjudicación combinatoria.

### 8.3 Precios dinámicos y márgenes (referentes: Pricefx, Competera, Prisync)

- **Pricefx:** cuadrículas de precios que se recalculan con cambios de costo o de competencia, optimización con IA, simulación, promociones, CPQ, copiloto; precio no público, un tercero estima desde $100,000 al año ([Pricefx](https://www.pricefx.com/learning-center/dynamic-pricing), [SelectHub](https://www.selecthub.com/p/pricing-software/pricefx/)).
- **Prisync:** monitoreo de precios de la competencia y reglas de repricing; Profesional ~$99/mes (100 / 1,000 / 5,000 SKUs según plan) ([Capterra](https://www.capterra.com/p/153451/Prisync/pricing/)).
- **Competera:** plataforma de precios con IA para retail; precio no público consistente (GetApp muestra desde $114, sin confirmar) ([GetApp](https://www.getapp.com/marketing-software/a/prisync/)).
- **Alcance mínimo para StockAI:** margen por SKU y por cliente, alerta de margen bajo cuando sube el costo de compra, y recomendación de precio que respete stock y costo ("subir 3% en estos 12 SKUs con poca existencia, rebajar en capital parado" — conecta con la brecha 6). Precios de la competencia solo por carga manual o archivo; no hacer scraping propio.

Nota: los tres módulos son alcance nuevo según CLAUDE.md ("Nothing else" tras estabilidad); se listan para elegir, no para construir.

---

## 9. Lo que no se pudo verificar

- **Flowspace:** no se investigó (sin evidencia, no se afirma nada).
- **Reseñas de G2 y Capterra:** el acceso directo dio 403; las debilidades vienen de resúmenes de búsqueda de esas páginas, no de lectura completa. Muestras pequeñas (StockTrim ~14 reseñas).
- **Precios no públicos** (o9, Kinaxis, BY, SAP IBP, RELEX, Oracle, ToolsGroup, Slim4, EazyStock, GMDH, Lokad, LEAFIO, Datup, Intuendi, Pricefx, Competera): se citan estimaciones de terceros solo como tales; varias se contradicen (Lokad, EazyStock, Intuendi).
- **SAP IBP:** la página oficial dio 403; solo hay datos de G2/SelectHub. **Presencia en LatAm** de o9, Kinaxis, RELEX, SAP IBP y Oracle: no hallada en las páginas consultadas (no significa que no exista).
- **Zoho Inventory y Odoo:** precios por usuario/plan y funciones por plan no confirmados en la página oficial del plan vigente; Odoo se confirmó solo con su página de inventario y la documentación de reposición.
- **Stockagile:** solo ficha de GetApp (moneda del precio no aclarada). **Flieber:** sin precio; la asociación con "Fabric" no se confirmó.
- **Sight Machine:** fuentes de 2018-2019; **Falkonry:** sitio oficial no apareció en la búsqueda.
- **Estado de funciones de StockAI:** verificado por lectura y grep del código, **no por uso en navegador**. En particular no se probó si la columna `promo` realmente alimenta algún modelo entrenado más allá de SARIMAX, ni el tamaño real de los conectores propuestos.
- **Tamaño S/M/L:** estimaciones de este análisis sin prototipo.
