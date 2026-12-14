"""Technical manual — how a forecast becomes a purchase decision.

Written against the code on 2026-09-14 and re-checked on 2026-12-13 (default review
period, case packs, minimum stock, weighted lead time, fill-rate service level,
position-based signal). Several entries here are warnings
rather than descriptions: this layer carries approximations the code itself
documents as wrong-but-useful, and an engineer who inherits it without being
told will read a number as a measurement.
"""

CHAPTER = {
    "id": "inventory",
    "es": {
        "title": "4. Inventario: del pronóstico a la orden de compra",
        "intro": (
            "Acá vive el producto. El pronóstico es un insumo; lo que el cliente "
            "compra es «pide 78 unidades de esto hoy». Todo este capítulo son cuatro "
            "números encadenados — cobertura, señal, punto de reorden y cantidad — y "
            "la parte más importante es dónde cada uno deja de ser una medición y "
            "pasa a ser un supuesto."
        ),
        "topics": [
            {
                "name": "Días de cobertura",
                "where": "backend/inventory/service.py:3160 · position_coverage",
                "what": (
                    "Cuánto dura tu posición de inventario al ritmo de venta pronosticado. "
                    "Es el número del que cuelga todo lo demás."
                ),
                "formulas": [
                    ("Cobertura", "position_coverage = (stock_utilizable + en_camino_dentro_de_L+R) / avg_daily   si avg_daily > 0, si no 9999.0; coverage_days = stock_utilizable / avg_daily (solo el estante, para mostrar)",
                     "`avg_daily` es la media de los primeros `steps` puntos del pronóstico del MEJOR modelo del SKU, con steps = ceil(lead_time_días / días_por_período)."),
                ],
                "caveats": [
                    "NO ESTÁ EN DÍAS, pese al nombre. Está en períodos del grano de planificación activo: en una sesión semanal, «3» son 3 semanas. El campo autoritativo es `coverage_unit`, que viaja al lado.",
                    "El numerador es la POSICIÓN: stock en mano más lo que viene en camino y se espera dentro de lead_time + período de revisión. Lo que llega después de esa ventana no cambia la señal de hoy. Así un SKU con el camión llegando a tiempo no se pinta PEDIR_YA solo porque el estante esté vacío.",
                    "Demanda cero da el centinela 9999, que clasifica como SOBRESTOCK y se anula antes de salir: el cliente ve `coverage_days: null, signal: SOBRESTOCK`.",
                    "Si el mejor modelo no guardó puntos, cae silenciosamente a promediar TODOS los modelos entrenados.",
                ],
            },
            {
                "name": "El semáforo",
                "where": "backend/inventory/service.py:1717 · _calc_signal",
                "what": "Toda la regla son cuatro comparaciones; dos de sus multiplicadores son configurables.",
                "formulas": [
                    ("Señal",
                     "cobertura < lead_time·a                       → PEDIR_YA\ncobertura ≤ punto de reorden (en días)         → PEDIR_PRONTO\ncobertura < max(lead_time·b, 2·punto reorden)  → OK\nsi no                                          → SOBRESTOCK",
                     "a = order_now_factor (0.5 de fábrica), b = overstock_factor (3 de fábrica). Los resuelve signal_thresholds.resolve_signal_thresholds: proveedor > categoría > empresa > fábrica."),
                ],
                "caveats": [
                    "Los umbrales se configuran por empresa, proveedor o categoría (tabla stock_defaults, columnas order_now_factor / overstock_factor; GET/PUT/DELETE /inventory/signal-thresholds). No por SKU. PEDIR_PRONTO no es un múltiplo: es el punto de reorden, y su perilla es el nivel de servicio.",
                    "SIN_DATOS no sale de esta función: es la rama cuando falta el pronóstico o falta la fila de stock. En la vista por bodega también aparece cuando la participación de demanda de esa bodega es 0.",
                    "La importación fuerza lead_time_days >= 1: un 0 colapsa los tres umbrales y pinta todo SOBRESTOCK.",
                    "`min_stock` es un PISO bajo el stock de seguridad (`_min_stock_floor`): si el colchón calculado es menor, se usa el mínimo, y el punto de reorden, la señal y la cantidad suben juntos. Si el colchón calculado ya es mayor, el mínimo no cambia nada.",
                ],
            },
            {
                "name": "Cantidad recomendada",
                "where": "backend/inventory/service.py:1929 · _calc_recommended",
                "what": (
                    "Demanda del intervalo de protección (lead time + período de revisión) "
                    "más stock de seguridad, menos lo que ya tienes y lo que viene en "
                    "camino. Con un piso de MOQ, cajas completas y una compuerta por señal."
                ),
                "formulas": [
                    ("Cantidad",
                     "P = lead_time + review_period\nraw = max(0, avg_daily·P + safety_stock − current_stock − incoming)\nsi moq > 0 y raw > 0:  raw = max(ceil(raw), moq)\nsi case_pack > 0 y raw > 0:  raw = ceil(raw / case_pack) · case_pack",
                     "Después se fuerza a 0 salvo que la señal sea PEDIR_YA o PEDIR_PRONTO."),
                    ("Punto de reorden", "reorder_point = avg_daily·(lead_time + review_period) + max(safety_stock, min_stock)",
                     "Es la frontera de PEDIR_PRONTO: `_calc_signal` compara la cobertura contra este número expresado en días."),
                    ("Stock de seguridad — medido (preferido)",
                     "offsets acumulados del backtest de origen rodante, horizonte ceil(lead_time + review_period), cuantil más cercano al nivel de servicio",
                     "Solo se usa si el modelo que produjo el riesgo es el mismo campeón del SKU; si no, se descarta."),
                    ("Stock de seguridad — respaldo clásico", "safety = sqrt( (z · σ · sqrt(P))² + (z · avg_daily · σ_lead_time)² )",
                     "σ se extrae del intervalo: sigma = (q90 − valor) / 1.2816. σ_lead_time sale de las recepciones del proveedor o de su ficha. Con el nivel de servicio como unidades servidas (fill rate), z se resuelve de la función de pérdida normal: σ_P · G(z) = (1 − fill_rate) · Q, y la rama medida sigue por ciclo."),
                ],
                "caveats": [
                    "El propio código dice que z·σ·√L está mal (aquí con L = P): supone errores normales e independientes por período, y «ninguna de las dos cosas se cumple — la demanda es no negativa y sesgada, y un pronóstico que va alto hoy va alto mañana, así que los errores se acumulan más rápido que √L». La rama medida existe justamente para no usarla.",
                    "El MOQ es un MÍNIMO, no un múltiplo: una necesidad de 520 con MOQ 500 pide 520, no 1000. Antes pedía 1000.",
                    "El período de revisión R es la frecuencia con la que se le pide a ese proveedor: la declarada en su ficha, o la aprendida de las órdenes (3 o más días de pedido en 180 días), o 7 días (`DEFAULT_REVIEW_PERIOD_DAYS`) etiquetados como supuesto. Entra en la demanda Y en el colchón. Antes un campo vacío valía 0 y el cálculo era de revisión continua.",
                    "El nivel de servicio significa, de fábrica, probabilidad de no quedarse sin stock por ciclo (P1). La empresa puede elegir unidades servidas (fill rate, P2) en `service_target`; el desglose dice cuál se aplicó.",
                    "Los cuatro niveles de servicio históricos (0.90, 0.95, 0.97, 0.99) devuelven z fijado a 3 decimales; cualquier otro nivel se calcula con la aproximación de Acklam. Es una discontinuidad deliberada de ~4e-4 — los cuatro valores se dejan clavados para que las cifras de un tenant existente no se muevan por debajo de él. No es un error de la aproximación: es el precio de no reescribir el pasado.",
                    "Ojo con leer el archivo: _Z[0.90] = 1.282 y _Q90_Z = 1.2816 son la MISMA constante redondeada distinto, en el mismo módulo. La primera arma el colchón; la segunda despeja σ del intervalo del pronóstico. No son intercambiables por casualidad, son iguales a propósito.",
                    "El punto de reorden y la señal ya no pueden contradecirse: desde 17c la frontera de PEDIR_PRONTO ES el punto de reorden. PEDIR_YA (0,5 × lead time) siempre queda dentro de esa banda.",
                ],
            },
            {
                "name": "Lead time aprendido",
                "where": "backend/inventory/service.py:2207 · get_learned_lead_times",
                "what": (
                    "Cada recepción completa de una orden deja una observación del "
                    "plazo real del proveedor. Con tres observaciones, el promedio "
                    "aprendido (ponderado hacia lo reciente) reemplaza a lo configurado."
                ),
                "formulas": [
                    ("Aprendizaje", "media ponderada con w_i = 0.5^(i / 3), i = 0 la recepción más reciente;  solo si n >= 3",
                     "HALF_LIFE_RECEPTIONS = 3 (lead_time_stats.weighted_stats); MIN_LEAD_TIME_OBSERVATIONS = 3. Por debajo, el proveedor ni aparece en el mapa. La desviación usa el tamaño efectivo de muestra (Kish). Al usarse, la media se redondea a días enteros."),
                ],
                "caveats": [
                    "Lo aprendido GANA incondicionalmente sobre todo lo configurado, y aplica a TODOS los SKUs de ese proveedor, incluso los configurados a mano uno por uno.",
                    "Pesa lo reciente: el peso se reduce a la mitad cada 3 recepciones hacia atrás. Un proveedor que pasó de 20 a 35 días se planifica cerca de 29 tras cuatro entregas lentas, no en 22, y una entrega atípica mueve la estimación como una quinta parte de su desvío. No hay rechazo de atípicos ni techo. El scorecard del proveedor conserva el promedio simple de todo el historial: es un registro, no un plan.",
                    "Solo escribe observación una recepción COMPLETA. Una parcial no aporta nada. Y en una orden multi-proveedor, TODOS los proveedores quedan fechados por la finalización de la orden entera.",
                ],
            },
            {
                "name": "Multi-bodega y traslados",
                "where": "backend/inventory/service.py:3633 · get_inventory_status_by_warehouse",
                "what": (
                    "La demanda se reparte entre bodegas de dos formas, y cuando una "
                    "bodega necesita lo que a otra le sobra, se propone un traslado en "
                    "vez de una compra."
                ),
                "how": [
                    "Modo «store»: la sesión se entrenó con columna de tienda, así que cada bodega tiene su propio pronóstico real. Participación 1.0.",
                    "Modo «share»: el pronóstico global del SKU se multiplica por la participación configurada de cada bodega. Si ninguna tiene participación, el 100% va a la bodega por defecto.",
                    "Un donante debe quedar con al menos 30 días de cobertura propia y poder cubrir al menos el 80% de la necesidad.",
                    "El carril se acepta si es estrictamente más rápido que comprar Y estrictamente más barato; sin costo unitario conocido se acepta solo por tiempo, y se dice.",
                ],
                "caveats": [
                    "El estado agregado («Todas») NO es la suma de las señales por bodega: es un cálculo independiente sobre stock sumado contra el pronóstico sin repartir. Las dos vistas pueden discrepar legítimamente en un SKU.",
                    "Un carril sin configurar vale 1 día, costo 0 y fijo 0 — el propio módulo lo llama «deliberadamente optimista». Le gana a casi cualquier compra. La bandera `lane_is_default` viaja para que la pantalla lo diga.",
                ],
            },
            {
                "name": "El optimizador",
                "where": "ForecastingCore/forecasting_core/business/optimizer.py:2 · MILP inventory optimizer",
                "what": (
                    "Un MILP resuelto con HiGHS (scipy.optimize.milp) que reparte "
                    "compras y traslados en el horizonte, minimizando costo total."
                ),
                "formulas": [
                    ("Objetivo",
                     "min Σ holding·inv + stockout·short + stockout·below + order_cost·order + transfer_cost·transfer + fixed·ship",
                     "Variables por bucket: order, transfer, inv, short (enteras ≥ 0), ship (binaria, solo en carriles con costo fijo) y below (unidades bajo el stock de seguridad)."),
                    ("Piso de stock de seguridad", "inv + below ≥ ceil(SS)  para t > lead time ;  short ≤ demanda",
                     "SS es el del semáforo por bodega (no se recalcula). Blando: nunca infactible. Antes del lead time no aplica, para no racionar clientes."),
                    ("Costos", "holding = unit_cost · 0.20 / 365 · días_por_bucket ;  stockout = order_cost · 3.0",
                     "0.20 es el porcentaje anual de bodegaje por defecto; 3.0 el multiplicador de quiebre."),
                ],
                "caveats": [
                    "Límite de 10 segundos de solver, y TODO solve corre en un único hilo dedicado: entrar a HiGHS desde hilos distintos produce un bloqueo que un mutex no arregla.",
                    "Ante excepción, timeout o más de 5000 variables, degrada a un respaldo ingenuo que IGNORA los traslados por completo, y lo reporta como status «fallback».",
                    "Solo un solve concurrente: el segundo recibe 503 y reintenta. Con dos, dos compradores recibían dos planes distintos del mismo catálogo.",
                    "Un costo unitario de 0 o negativo se trata como ausente y se usa 1.0, marcando la línea como `assumed_unit_cost`. El `total_cost` puede ser un número sobre nada.",
                    "El MOQ se aplica DESPUÉS del solve, repartiendo el faltante a la línea más grande. El MILP no tiene variable de pedido mínimo.",
                ],
            },
            {
                "name": "Lo que las cifras de negocio no dicen",
                "where": "backend/inventory/roi_service.py:516",
                "what": (
                    "La pantalla de impacto es deliberadamente más pobre de lo que "
                    "podría ser, y eso es una decisión, no una carencia."
                ),
                "caveats": [
                    "`capital_freed` es la diferencia entre dos fotos mensuales de sobrestock. El sobrestock también baja por vender, por merma, por borrar productos y por reentrenar: la cifra NO es atribuible a StockAI y el código lo dice.",
                    "No se calcula ningún titular de «StockAI te ahorró $X» ni un conteo de «quiebres evitados», porque ambos necesitan supuestos que no están fundados en los datos del cliente.",
                    "El dinero parado (`dead_capital.py`) no usa pronóstico: cuenta los días desde la última baja real del stock en `inventory_snapshots`, y con historial corto el número es un piso («al menos N días»), no una medición. Un SKU sin costo vale `null`, se cuenta aparte y queda fuera del total. La vista anterior basada en consumo esperado (`/dead-stock`) se retiró el 2026-09-30 porque valoraba en 0 un costo desconocido.",
                    "El ABC usa demanda diaria × costo unitario como aproximación de ingreso. Un SKU sin costo se valora al costo mediano del catálogo y se marca como estimado; si ningún SKU tiene costo, se ordena por unidades y la base lo dice (`abc_xyz.demand_values`). Los cortes XYZ son CV 0.5 y 1.0, fijos en el código.",
                ],
            },
        ],
    },
    "en": {
        "title": "4. Inventory: from a forecast to a purchase order",
        "intro": (
            "This is where the product lives. The forecast is an input; what the "
            "customer buys is \"order 78 of these today\". This whole chapter is four "
            "chained numbers — coverage, signal, reorder point, quantity — and the "
            "most important part is where each one stops being a measurement and "
            "becomes an assumption."
        ),
        "topics": [
            {
                "name": "Coverage days",
                "where": "backend/inventory/service.py:3160 · position_coverage",
                "what": (
                    "How long your inventory position lasts at the forecast sales rate. "
                    "Every other number hangs off this one."
                ),
                "formulas": [
                    ("Coverage", "position_coverage = (usable_stock + incoming_within_L+R) / avg_daily   if avg_daily > 0, else 9999.0; coverage_days = usable_stock / avg_daily (the shelf alone, for display)",
                     "`avg_daily` is the mean of the first `steps` forecast points of the SKU's BEST model, with steps = ceil(lead_time_days / days_per_period)."),
                ],
                "caveats": [
                    "IT IS NOT IN DAYS, despite the name. It is in periods of the active planning grain: on a weekly session, \"3\" means 3 weeks. The authoritative field is `coverage_unit`, shipped alongside.",
                    "The numerator is the POSITION: on-hand stock plus what is on its way and expected within lead_time + review period. What arrives after that window does not change today's signal. So a SKU whose truck lands in time is not painted PEDIR_YA just because the shelf is empty.",
                    "Zero demand yields the 9999 sentinel, which classifies as SOBRESTOCK and is nulled before leaving: the customer sees `coverage_days: null, signal: SOBRESTOCK`.",
                    "If the best model stored no points, it silently falls back to averaging EVERY trained model.",
                ],
            },
            {
                "name": "The stock signal",
                "where": "backend/inventory/service.py:1717 · _calc_signal",
                "what": "The whole rule is four comparisons; two of its multipliers are configurable.",
                "formulas": [
                    ("Signal",
                     "coverage < lead_time·a                        → PEDIR_YA\ncoverage ≤ reorder point (in days)            → PEDIR_PRONTO\ncoverage < max(lead_time·b, 2·reorder point)  → OK\notherwise                                     → SOBRESTOCK",
                     "a = order_now_factor (0.5 by default), b = overstock_factor (3 by default). Resolved by signal_thresholds.resolve_signal_thresholds: supplier > category > company > factory."),
                ],
                "caveats": [
                    "Thresholds are configurable per company, supplier or category (stock_defaults table, order_now_factor / overstock_factor columns; GET/PUT/DELETE /inventory/signal-thresholds). Not per SKU. PEDIR_PRONTO is not a multiple: it is the reorder point, and its knob is the service level.",
                    "SIN_DATOS does not come out of this function: it is the branch taken when the forecast is missing or the stock row is. In the per-warehouse view it also fires when that warehouse's demand share is 0.",
                    "Import forces lead_time_days >= 1: a stray 0 collapses all three thresholds and paints everything SOBRESTOCK.",
                    "`min_stock` is a FLOOR under the safety stock (`_min_stock_floor`): if the calculated cushion is smaller the minimum is used, and the reorder point, the signal and the quantity rise together. If the calculated cushion is already larger, the minimum changes nothing.",
                ],
            },
            {
                "name": "Recommended quantity",
                "where": "backend/inventory/service.py:1929 · _calc_recommended",
                "what": (
                    "Protection-interval demand (lead time + review period) plus safety "
                    "stock, minus what you have and what is already coming. With an MOQ "
                    "floor, whole cases and a gate on the signal."
                ),
                "formulas": [
                    ("Quantity",
                     "P = lead_time + review_period\nraw = max(0, avg_daily·P + safety_stock − current_stock − incoming)\nif moq > 0 and raw > 0:  raw = max(ceil(raw), moq)\nif case_pack > 0 and raw > 0:  raw = ceil(raw / case_pack) · case_pack",
                     "It is then forced to 0 unless the signal is PEDIR_YA or PEDIR_PRONTO."),
                    ("Reorder point", "reorder_point = avg_daily·(lead_time + review_period) + max(safety_stock, min_stock)",
                     "It is the boundary of PEDIR_PRONTO: `_calc_signal` compares coverage against this number expressed in days."),
                    ("Safety stock — measured (preferred)",
                     "cumulative offsets from the rolling-origin backtest, horizon ceil(lead_time + review_period), quantile nearest the service level",
                     "Used only when the model that produced the risk is the SKU's champion; otherwise discarded."),
                    ("Safety stock — classical fallback", "safety = sqrt( (z · σ · sqrt(P))² + (z · avg_daily · σ_lead_time)² )",
                     "σ is extracted from the interval: sigma = (q90 − value) / 1.2816. σ_lead_time comes from the supplier's receptions or its card. With the service level read as units served (fill rate), z is solved from the normal loss function: σ_P · G(z) = (1 − fill_rate) · Q, and the measured branch stays per cycle."),
                ],
                "caveats": [
                    "The code itself says z·σ·√L is wrong (here with L = P): it assumes per-bucket errors are normal and independent, and \"neither holds: demand is non-negative and skewed, and a forecast that runs high today runs high tomorrow, so the errors compound faster than √L\". The measured branch exists precisely to avoid it.",
                    "MOQ is a MINIMUM, not a multiple: a need of 520 with MOQ 500 orders 520, not 1000. It used to order 1000.",
                    "The review period R is how often that supplier is ordered from: the one declared on its card, or the one learned from the orders (3 or more order days in 180 days), or 7 days (`DEFAULT_REVIEW_PERIOD_DAYS`) labelled as an assumption. It enters the demand AND the cushion. An empty field used to count as 0 and the model was continuous-review.",
                    "By default the service level means the probability of not running out per cycle (P1). The company can choose units served (fill rate, P2) in `service_target`; the breakdown says which one was applied.",
                    "The four historical service levels (0.90, 0.95, 0.97, 0.99) return a z pinned to 3 decimals; every other level is computed with the Acklam approximation. That is a deliberate ~4e-4 discontinuity — the four values are held fixed so an existing tenant's numbers do not shift underneath them. It is not approximation error: it is the price of not rewriting the past.",
                    "Careful reading the file: _Z[0.90] = 1.282 and _Q90_Z = 1.2816 are the SAME constant rounded differently, in the same module. The first builds the cushion; the second backs σ out of the forecast interval. They are not interchangeable by accident, they are equal on purpose.",
                    "The reorder point and the signal can no longer contradict each other: since 17c the PEDIR_PRONTO boundary IS the reorder point. PEDIR_YA (0.5 × lead time) always sits inside that band.",
                ],
            },
            {
                "name": "Learned lead time",
                "where": "backend/inventory/service.py:2207 · get_learned_lead_times",
                "what": (
                    "Every completed reception leaves an observation of the supplier's "
                    "real lead time. At three observations, the learned average "
                    "(weighted toward the recent ones) replaces what was configured."
                ),
                "formulas": [
                    ("Learning", "weighted mean with w_i = 0.5^(i / 3), i = 0 the most recent reception;  only if n >= 3",
                     "HALF_LIFE_RECEPTIONS = 3 (lead_time_stats.weighted_stats); MIN_LEAD_TIME_OBSERVATIONS = 3. Below it the supplier is absent from the map entirely. The deviation uses the effective sample size (Kish). When used, the mean is rounded to whole days."),
                ],
                "caveats": [
                    "The learned value WINS unconditionally over everything configured, and applies to EVERY SKU of that supplier — including ones configured by hand, one at a time.",
                    "It weights the recent: the weight halves every 3 receptions back. A supplier that went from 20 to 35 days is planned at about 29 after four slow deliveries, not at 22, and one odd delivery moves the estimate by about a fifth of its deviation. There is no outlier rejection and no cap. The supplier scorecard keeps the plain average of the whole history: it is a record, not a plan.",
                    "Only a COMPLETE reception writes an observation. A partial one contributes nothing. And on a multi-supplier order, EVERY supplier is dated by the completion of the whole order.",
                ],
            },
            {
                "name": "Multi-warehouse and transfers",
                "where": "backend/inventory/service.py:3633 · get_inventory_status_by_warehouse",
                "what": (
                    "Demand is split across warehouses in one of two ways, and when one "
                    "warehouse needs what another has spare, a transfer is proposed "
                    "instead of a purchase."
                ),
                "how": [
                    "\"store\" mode: the session was trained with a store column, so each warehouse has its own real forecast. Share 1.0.",
                    "\"share\" mode: the SKU-global forecast is multiplied by each warehouse's configured share. If none has one, 100% of demand goes to the default warehouse.",
                    "A donor must keep at least 30 days of its own coverage and be able to cover at least 80% of the need.",
                    "A lane is accepted if it is strictly faster than purchasing AND strictly cheaper; with no known unit cost it is accepted on time alone, and says so.",
                ],
                "caveats": [
                    "The aggregate status (\"All\") is NOT a rollup of the per-warehouse signals: it is an independent computation on summed stock against the un-split forecast. The two views can legitimately disagree on a SKU.",
                    "An unconfigured lane is worth 1 day, cost 0 and fixed 0 — the module calls it \"deliberately optimistic\" itself. It beats almost any purchase. The `lane_is_default` flag rides along so the screen can say so.",
                ],
            },
            {
                "name": "The optimizer",
                "where": "ForecastingCore/forecasting_core/business/optimizer.py:2 · MILP inventory optimizer",
                "what": (
                    "A MILP solved with HiGHS (scipy.optimize.milp) that spreads "
                    "purchases and transfers across the horizon, minimising total cost."
                ),
                "formulas": [
                    ("Objective",
                     "min Σ holding·inv + stockout·short + stockout·below + order_cost·order + transfer_cost·transfer + fixed·ship",
                     "Variables per bucket: order, transfer, inv, short (integer ≥ 0), ship (binary, only on lanes with a fixed cost) and below (units under the safety stock)."),
                    ("Safety-stock floor", "inv + below ≥ ceil(SS)  for t > lead time ;  short ≤ demand",
                     "SS is the per-warehouse semáforo's own (not re-derived). Soft: never infeasible. Not applied before the lead time, so customers are not rationed."),
                    ("Costs", "holding = unit_cost · 0.20 / 365 · days_per_bucket ;  stockout = order_cost · 3.0",
                     "0.20 is the default annual holding rate; 3.0 the stockout multiplier."),
                ],
                "caveats": [
                    "A 10-second solver limit, and EVERY solve runs on one dedicated thread: entering HiGHS from different OS threads deadlocks, and a mutex does not fix it.",
                    "On exception, timeout, or more than 5000 variables, it degrades to a naive fallback that IGNORES transfers entirely, reported as status \"fallback\".",
                    "One concurrent solve only: a second caller gets a 503 and retries. At two, two buyers received two different plans for the same catalogue.",
                    "A unit cost of 0 or negative is treated as missing and 1.0 is used, flagging the line as `assumed_unit_cost`. The `total_cost` can be a number about nothing.",
                    "MOQ is applied AFTER the solve, adding the shortfall to the largest line. The MILP has no minimum-order variable.",
                ],
            },
            {
                "name": "What the business figures do not say",
                "where": "backend/inventory/roi_service.py:516",
                "what": (
                    "The impact screen is deliberately poorer than it could be, and "
                    "that is a decision rather than a gap."
                ),
                "caveats": [
                    "`capital_freed` is the difference between two monthly overstock snapshots. Overstock also falls on sales, shrinkage, SKU deletion and retraining: the figure is NOT attributable to StockAI, and the code says so.",
                    "No \"StockAI saved you $X\" headline and no \"stockouts avoided\" count are computed, because both need assumptions not grounded in the tenant's own data.",
                    "Money not moving (`dead_capital.py`) uses no forecast: it counts the days since the stock level last actually fell in `inventory_snapshots`, and with short history the number is a floor (\"at least N days\"), not a measurement. An unpriced SKU is valued `null`, counted apart and kept out of the total. The earlier depletion-versus-forecast view (`/dead-stock`) was retired on 2026-09-30 because it priced an unknown cost at 0.",
                    "ABC uses daily demand × unit cost as a revenue proxy. A SKU with no cost is valued at the catalogue's median cost and flagged as an estimate; if no SKU has a cost, the ranking is by units and the basis says so (`abc_xyz.demand_values`). The XYZ cutoffs are CV 0.5 and 1.0, hard-coded.",
                ],
            },
        ],
    },
}
