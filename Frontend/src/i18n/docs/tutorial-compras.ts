// Help center — tutorial-compras: the purchasing screens, one page each, every
// option, step by step. Captures are taken by Frontend/scripts/docs-shots/
// tutorial-compras.mjs against the seeded demo tenant; SIZES below is the pixel
// size each run printed, so a lazy image reserves its box.
import type { DocBlock, DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'
import type { ContentLang as Lang } from '@/i18n/lang'

const SIZES: Record<string, [number, number]> = {
  'es/panel-de-compras-07-solo-lectura': [1996, 366],
  'es/pedidos-08-solo-lectura': [1040, 760],
  'en/panel-de-compras-07-solo-lectura': [1996, 366],
  'en/pedidos-08-solo-lectura': [1040, 760],
  'en/aprobaciones-01-pantalla': [2880, 1246],
  'en/aprobaciones-02-regla': [1440, 656],
  'en/aprobaciones-03-cadena': [1372, 1122],
  'en/condiciones-comerciales-01-pagina': [2880, 1800],
  'en/condiciones-comerciales-02-secciones': [2880, 1800],
  'en/mensajes-01-pantalla': [2880, 1800],
  'en/mensajes-02-buscar': [690, 600],
  'en/panel-de-compras-01-pantalla': [2880, 1800],
  'en/panel-de-compras-02-por-que': [1996, 850],
  'en/panel-de-compras-03-carrito': [2880, 1800],
  'en/panel-de-compras-04-mas-analisis': [2880, 1800],
  'en/panel-de-compras-05-presupuesto': [2000, 756],
  'en/panel-de-compras-06-orden-generada': [2000, 678],
  'en/pedidos-01-lista': [2880, 1800],
  'en/pedidos-02-mas-acciones': [2352, 218],
  'en/pedidos-03-recibir': [2880, 1800],
  'en/pedidos-04-enviar': [2880, 1800],
  'en/pedidos-05-nueva-orden': [2880, 1800],
  'en/pedidos-06-erp': [2880, 1800],
  'en/pedidos-07-importar': [2880, 1800],
  'en/proveedores-01-lista': [2880, 1800],
  'en/proveedores-02-formulario': [2880, 1800],
  'en/proveedores-03-escalas': [2352, 482],
  'en/scorecard-01-tabla': [2880, 1800],
  'es/aprobaciones-01-pantalla': [2880, 1246],
  'es/aprobaciones-02-regla': [1440, 656],
  'es/aprobaciones-03-cadena': [1372, 1156],
  'es/condiciones-comerciales-01-pagina': [2880, 1800],
  'es/condiciones-comerciales-02-secciones': [2880, 1800],
  'es/mensajes-01-pantalla': [2880, 1800],
  'es/mensajes-02-buscar': [690, 600],
  'es/panel-de-compras-01-pantalla': [2880, 1800],
  'es/panel-de-compras-02-por-que': [1996, 850],
  'es/panel-de-compras-03-carrito': [2880, 1800],
  'es/panel-de-compras-04-mas-analisis': [2880, 1800],
  'es/panel-de-compras-05-presupuesto': [2000, 756],
  'es/panel-de-compras-06-orden-generada': [2000, 598],
  'es/pedidos-01-lista': [2880, 1800],
  'es/pedidos-02-mas-acciones': [2352, 218],
  'es/pedidos-03-recibir': [2880, 1800],
  'es/pedidos-04-enviar': [2880, 1800],
  'es/pedidos-05-nueva-orden': [2880, 1800],
  'es/pedidos-06-erp': [2880, 1800],
  'es/pedidos-07-importar': [2880, 1800],
  'es/proveedores-01-lista': [2880, 1800],
  'es/proveedores-02-formulario': [2880, 1800],
  'es/proveedores-03-escalas': [2352, 504],
  'es/scorecard-01-tabla': [2880, 1800],
}

/** A tutorial capture of `lang`'s screen. */
function img(lang: Lang, src: string, alt: string, caption?: string): DocBlock {
  return { t: 'img', src, size: SIZES[`${lang}/${src}`] ?? [2880, 1800], alt, ...(caption ? { caption } : {}) }
}

export const TUTORIAL_COMPRAS: DocSectionContent<DocPageIdOf<'tutorial-compras'>> = {
  es: {
    // ── Panel de compras ───────────────────────────────────────────────────
    'tutorial-compras/panel-de-compras': {
      title: 'Panel de compras, paso a paso',
      nav: 'Panel de compras',
      description:
        'La pantalla donde decides qué comprar hoy: revisas cada recomendación, la apruebas o la rechazas, ajustas cantidad y proveedor, y guardas la orden de compra en un clic.',
      blocks: [
        { t: 'p', text: 'El [Panel de compras](app:/compras) es la primera opción del menú lateral y la pantalla con la que abre la app. Junta el pronóstico de demanda de la **actualización en uso** con el stock que tienes registrado y te deja una lista corta de decisiones: qué pedir hoy, qué puede esperar a esta semana, cuánto y a quién.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: '**Administrador** y **analista** aprueban, rechazan, cambian cantidades y proveedores, guardan órdenes, crean transferencias y registran llegadas. Un usuario **de solo lectura** ve todo, pero en lugar de los botones lee «Tu rol no puede generar órdenes», el proveedor es texto fijo, la cantidad no se puede editar y el carrito nunca aparece. Tampoco ve **«Crear transferencia»**, ni el recuadro de presupuesto mientras no haya uno vigente.' },
        img('es', 'panel-de-compras-07-solo-lectura', 'Tarjeta de un producto vista por un usuario de solo lectura: sin botones Aprobar y Rechazar, con el texto «Tu rol no puede generar órdenes»', 'La misma tarjeta, vista con el rol de solo lectura.'),
        img('es', 'panel-de-compras-01-pantalla', 'Panel de compras con el saludo, la fecha, la actualización en uso, los cuatro indicadores y la lista «Urgente — actúa hoy»', 'La parte de arriba del Panel: saludo, indicadores y la primera lista de decisiones.'),

        { t: 'h2', id: 'empty-states', text: 'Antes de tener datos' },
        { t: 'p', text: 'Si tu empresa aún no tiene ninguna actualización entrenada, el Panel no muestra cifras: muestra **«Aún no tienes datos»** con dos salidas.' },
        { t: 'dl', items: [
          ['Subir mi historial de ventas', 'Te lleva a [Mis ventas](app:/ventas) para cargar tu archivo de ventas.'],
          ['Probar con datos demo', 'Carga ventas de ejemplo de 5 productos sin tocar tus datos.'],
          ['Todavía no hay stock cargado', 'Aparece cuando ya hay pronóstico pero ningún producto tiene stock. El botón **«Ir a Inventario»** te lleva a registrarlo: sin stock no hay semáforo.'],
        ] },

        { t: 'h2', id: 'header', text: 'La cabecera' },
        { t: 'dl', items: [
          ['Buenos días, {nombre}.', 'El saludo. A su lado, **«Tienes N acción(es) pendiente(s) hoy.»** cuenta las líneas que aún no decidiste.'],
          ['Hoy es … · Actualización en uso', 'La fecha y el nombre de la carga de ventas con la que se calculó toda la pantalla.'],
          ['N entregas por confirmar · Confirmar', 'Aparece si hay órdenes cuya fecha esperada de llegada ya pasó. **«Confirmar»** abre el formulario de llegada de la primera (el mismo de [Pedidos](/docs/tutorial-compras/pedidos#receive)).'],
          ['N pedidos en camino — ¿ya llegaron?', 'Si no hay atrasadas pero sí órdenes abiertas, este enlace te lleva a Pedidos.'],
          ['Frescura de los datos', 'A la derecha, la etiqueta que dice cuándo se actualizaron tu stock y tus ventas.'],
        ] },
        { t: 'p', text: 'Si tu stock o tus ventas llevan demasiado tiempo sin actualizarse aparece la línea **«El semáforo está desactualizado»**, con los días y los enlaces **«Actualizar mi stock»** y **«Subir las ventas de este mes»**. La **X** la oculta solo en esta pestaña del navegador; bajo los indicadores queda la nota «Estos números se calculan sobre datos desactualizados».' },

        { t: 'h2', id: 'indicators', text: 'Los cuatro indicadores' },
        { t: 'dl', items: [
          ['Productos vigilados', 'Cuántos productos cubre la actualización en uso.'],
          ['Riesgo hoy', 'Productos en **Pedir YA** (con punto rojo cuando hay alguno).'],
          ['Esta semana', 'Productos en **Pedir pronto**.'],
          ['Valor en bodega', 'Stock por costo unitario. Muestra «—» si ningún producto tiene costo: el valor es desconocido, no cero.'],
        ] },
        { t: 'p', text: 'Si hay productos sin stock registrado, debajo se lee cuántos quedan fuera («{n} de {total} no están contados») y el enlace **«Registrar el stock de estos productos →»**. Si no hay ninguno contado, Riesgo hoy y Esta semana muestran «—» en vez de 0.' },

        { t: 'h2', id: 'summary', text: 'Resumen ejecutivo del día' },
        { t: 'p', text: 'Un párrafo que cuenta la situación en palabras. Lo escribe el asistente de IA de tu empresa; si no responde a tiempo (11 segundos) o no hay asistente configurado, ves una versión armada con reglas a partir de las mismas cifras. El botón de actualizar del recuadro lo vuelve a pedir y el enlace lleva al [Asistente IA](app:/asistente).' },

        { t: 'h2', id: 'advice', text: 'Consejos para hoy' },
        { t: 'p', text: 'Debajo del resumen, **«Consejos para hoy»** reúne hasta siete avisos sobre lo que tus datos dicen además de los productos por pedir: una sincronización de ventas o de stock que está fallando, un pronóstico atrasado respecto a tu base, ventas o stock que no se actualizan, productos sin contar, una orden atrasada que lleva un producto en riesgo, un proveedor que se volvió más lento, dónde está el dinero en sobrestock, la demanda que sube o baja en varios productos, un pico que se acerca, la precisión que empeora o compromisos con clientes en riesgo. Cada uno lleva a la pantalla donde se resuelve.' },
        { t: 'p', text: 'Las reglas deciden qué se dice; el modelo de IA, si lo hay, solo lo redacta, y cada cifra se comprueba contra tus datos. La etiqueta lo dice: **«Redactado por IA, cifras verificadas»** o **«Versión basada en reglas»** (sin IA, o cuando la IA citó una cifra que no se pudo verificar). Lo que el Panel ya muestra más arriba no se repite: «Lo importante de hoy ya está más arriba en esta pantalla.» Los mismos consejos llegan en la [alerta de las 8:00](/docs/tutorial-administracion/alertas-diarias).' },
        { t: 'h2', id: 'transfers', text: 'Traslados antes que compras' },
        { t: 'p', text: 'Si tienes dos o más bodegas y otra bodega tiene excedente de un producto, antes de las compras aparece **«N se resuelven moviendo stock, sin comprar»**. Cada línea dice cuánto mover, de dónde a dónde y con cuánta cobertura queda la bodega de origen. Se muestran tres y **«Ver N más»** despliega el resto.' },
        { t: 'steps', items: [
          'Lee la línea: «Mover 40 desde Bodega Norte a Bodega Central — Bodega Norte queda con 12 días de cobertura».',
          'Pulsa **«Crear transferencia»**.',
          'La línea cambia a **«En tránsito»**: el stock ya salió de la bodega de origen y cuenta como en camino para la de destino.',
          'Cuando llegue, regístralo en [Pedidos](/docs/tutorial-compras/pedidos#transfers), pestaña **«Transferencias»**.',
        ] },

        { t: 'h2', id: 'budget', text: 'Presupuesto de compras' },
        { t: 'p', text: 'El recuadro **«Presupuesto de compras»** fija un tope a lo que se pide en un periodo y te dice qué pedir primero cuando las recomendaciones cuestan más de lo que queda. Sin presupuesto vigente dice «No hay un presupuesto vigente…» (un usuario de solo lectura no ve el recuadro en ese caso). Es solo una guía: **no crea pedidos ni cambia las cantidades recomendadas**.' },
        img('es', 'panel-de-compras-05-presupuesto', 'Formulario «Nuevo presupuesto» con periodo, monto, alcance, presupuesto superior, nota, tope duro y presupuesto activo', 'El formulario de un presupuesto nuevo, abierto con «Nuevo presupuesto».'),
        { t: 'dl', items: [
          ['Nuevo presupuesto / Editar', 'Abren el formulario. Editar crea una revisión nueva del mismo presupuesto.'],
          ['Presupuesto', 'Selector para elegir cuál ver cuando hay varios.'],
          ['Periodo', '**Mes**, **Trimestre** o **Rango propio**. Con mes o trimestre basta con **«Cualquier día del periodo»**; con rango propio eliges **Desde** y **Hasta**.'],
          ['Monto', 'El tope, en la moneda de tu empresa.'],
          ['Aplica a', '**Toda la empresa**, una **Bodega**, un **Proveedor**, una **Categoría** (texto) o un **Centro de costo** (incluye los que cuelgan de él). Un usuario limitado a ciertas bodegas solo puede crear presupuestos de bodega.'],
          ['Dentro de otro presupuesto', 'Aparece cuando ya existe otro presupuesto. Lo anida bajo ese: el de arriba puede limitarlo («El presupuesto superior lo limita a …»).'],
          ['Nota', 'Texto libre.'],
          ['Tope duro', 'Un pedido que supere lo que queda **se rechaza**, salvo que un administrador lo autorice con un motivo. Sin marcarlo, el pedido pasa y queda anotado.'],
          ['Presupuesto activo', 'Solo al editar: desmárcalo para dejarlo en pausa sin borrarlo.'],
        ] },
        { t: 'p', text: 'Con un presupuesto vigente verás «Quedan X de Y», los días para cerrar el periodo, una barra de uso, **Recibido** y **En camino**, la proyección de cierre y la frase del plan: «Todo lo recomendado cabe…» o «Con lo que queda se financian N líneas completas y M parciales…; K se aplazan». **«Ver N líneas»** lista cada producto con su estado. En cada tarjeta aparece la misma marca: **Dentro del presupuesto**, **Parcial por presupuesto**, **Aplazado: presupuesto** o **Sin costo**.' },

        { t: 'h2', id: 'constrained-plan', text: 'Plan con restricciones' },
        { t: 'p', text: 'Las tarjetas recomiendan una cantidad por producto y solo conocen su mínimo por pedido. **«Plan con restricciones»** ajusta todas las recomendaciones juntas a lo demás que tienes que cumplir: tu presupuesto, los mínimos y las cajas completas, las [escalas de precio](/docs/tutorial-compras/proveedores#price-breaks), el pedido mínimo de cada proveedor, sus contenedores y los envíos que puedes compartir (adelantar productos del mismo proveedor que pronto habría que pedir). No cambia el Panel ni crea pedidos.' },
        { t: 'steps', items: [
          'Pulsa **«Calcular plan»** (luego **«Recalcular»**).',
          'Lee la tabla: **Producto**, **Proveedor**, **Panel** (lo que dicen las tarjetas), **Plan** (lo ajustado), **Monto** y **Por qué** (Mínimo por pedido, Cajas completas, Escala de precio, Pedido mínimo del proveedor, Espacio ya pagado del contenedor, Envío compartido, Presupuesto…). Un producto adelantado dice «Adelantado: lo ibas a pedir en N días».',
          'Arriba, qué restricción mandó y cuánto costó cada una (por ejemplo «Presupuesto: N productos quedaron en PEDIR_YA…» o «Escalas de precio: ahorras …») y el **Total del plan**. Los avisos dicen lo que no se pudo aplicar, como productos sin costo que no se pueden medir contra el presupuesto.',
          'Si te sirve, **«Usar estas cantidades en el carrito»** pone las cantidades del plan en las líneas que ya están en el carrito (analista o administrador).',
        ] },
        { t: 'p', text: 'Los datos que usa se cargan donde ya viven: el pedido mínimo en monto o unidades, la capacidad y el costo del contenedor en la ficha del [proveedor](/docs/tutorial-compras/proveedores); las unidades por caja, el volumen y el peso en el producto, en [Inventario](/docs/tutorial-inventario/inventario). Si hoy no hay nada que pedir, dice «Hoy no hay nada que pedir.»; si no se puede saber porque faltan existencias, lo dice y cuántos productos no tienen stock registrado.' },
        { t: 'h2', id: 'cards', text: 'Las tarjetas: «Urgente — actúa hoy» y «Esta semana»' },
        { t: 'p', text: '**«Urgente — actúa hoy»** lista los productos en Pedir YA y **«Esta semana»** los de Pedir pronto; el número junto al título cuenta los que no rechazaste. Cada tarjeta es una decisión.' },
        img('es', 'panel-de-compras-02-por-que', 'Tarjeta de un producto con el desglose «Ver por qué» abierto: cobertura, demanda diaria, tiempo de entrega, seguridad, costo, compra mínima, stock y cuándo pedir', 'Una tarjeta con «Ver por qué» abierto.'),
        { t: 'dl', items: [
          ['Nombre, punto de color y código', 'El producto y su señal del semáforo.'],
          ['Motivo', '«Te quedan 3 días de stock — proveedor tarda 10 días», o la cobertura y «pide esta semana».'],
          ['Pedir primero / En riesgo si esperas', 'La línea con más dinero en riesgo lleva **«Pedir primero»**; el monto se calcula a precio de venta o, si no hay, a costo. Sin precio ni costo dice «Valor desconocido».'],
          ['Lo que ya viene en camino', 'Si hay órdenes o traslados abiertos del producto, la tarjeta los resta y lo dice.'],
          ['Proveedor:', 'Desplegable para mandar la línea a otro proveedor (o **«Sin proveedor»**). Cambiarlo marca la línea como modificada.'],
          ['Falta email o WhatsApp · Completar', 'El proveedor no tiene cómo recibir la orden. **«Completar»** abre su ficha en [Proveedores](/docs/tutorial-compras/proveedores).'],
          ['Está tardando X d (suele ser Y)', 'El proveedor viene entregando más lento que su propia historia.'],
          ['Ver por qué / Ocultar detalles', 'Abre el desglose: la frase que explica la recomendación, **Cobertura actual**, **Demanda diaria pronosticada**, **Tiempo de entrega del proveedor**, **Seguridad de no quedarte sin producto**, **Costo unitario**, **MOQ** (compra mínima), **Stock actual** y **Cuándo pedir** (punto de reorden). Los valores que nadie configuró llevan la etiqueta **«estimado»**, y abajo se lee en qué va el aprendizaje del tiempo de entrega de ese proveedor.'],
          ['Pedir: N unidades ≈ monto', 'La cantidad sugerida. Haz clic sobre el número subrayado, escribe otra y pulsa Enter: la línea queda modificada y entra al carrito.'],
          ['Aprobar', 'Mete la línea al carrito; la tarjeta muestra **«Aprobado»** y **«Deshacer»** (que la saca del carrito sin contar como rechazo).'],
          ['Rechazar', 'La saca de la lista (queda atenuada) y, al guardar la orden, queda registrado que no seguiste la recomendación. **«Restaurar»** la recupera.'],
          ['Cubierto por lo que ya viene en camino / Stock suficiente por ahora', 'En vez de los botones, cuando la cantidad sugerida es 0.'],
          ['Pedido en OC-000123', 'La línea ya está en una orden: no se puede volver a pedir desde aquí y cuenta como en camino hasta que registres la llegada.'],
        ] },
        { t: 'p', text: 'Si algún producto usa valores que estimamos nosotros, bajo las tarjetas se lee «N productos usan valores estimados por nosotros» con el enlace **«Qué configurar primero»**. Si rechazas todo, o no hay nada que pedir, ves «No hay acciones pendientes» (o, con datos viejos o sin conteo, una frase que dice que no lo podemos confirmar).' },

        { t: 'h2', id: 'cart', text: 'El carrito y la orden de compra' },
        { t: 'p', text: 'Al aprobar la primera línea aparece abajo una barra fija: el carrito.' },
        img('es', 'panel-de-compras-03-carrito', 'Barra del carrito con dos productos aprobados, el total, el margen protegido, Limpiar, Entregar en y Descargar orden de compra', 'El carrito con dos productos aprobados, fijo al pie de la pantalla.'),
        { t: 'dl', items: [
          ['N producto(s) aprobado(s)', 'Y debajo cada producto con su cantidad y el **Total**. Las líneas sin costo quedan fuera del total y se cuentan aparte («N sin costo registrado, fuera del total»).'],
          ['Este pedido protege … en ventas con … en margen', 'Solo con las líneas que tienen precio de venta y costo; si faltan precios lo dice.'],
          ['Limpiar', 'Devuelve todas las líneas aprobadas a pendientes.'],
          ['Entregar en', 'Solo con dos o más bodegas: la bodega que recibe la orden.'],
          ['Centro de costo', 'Solo si tu empresa tiene centros de costo activos: a cuál se carga el gasto.'],
          ['Descargar orden de compra', 'Guarda la orden y descarga el archivo CSV (SKU, Producto, Cantidad, Proveedor, Valor Estimado).'],
        ] },
        { t: 'h3', id: 'cart-panels', text: 'Los paneles sobre el carrito' },
        { t: 'dl', items: [
          ['Aviso de presupuesto', 'Si la orden supera lo que queda de un presupuesto. Con presupuesto normal puedes pedir igual y escribir un **Motivo (opcional)**. Con **tope duro** solo un administrador puede pasarlo, y el **Motivo para superar el tope (obligatorio)** queda en el registro; los demás leen «Solo un administrador puede autorizar este pedido».'],
          ['Te conviene subir la cantidad', 'Cuando un proveedor tiene [escalas de precio](/docs/tutorial-compras/proveedores#price-breaks) y pedir más compensa lo que cuesta mantener el extra: muestra el ahorro neto, el costo de mantener, el desembolso adicional y los días extra de cobertura. **«Subir cantidad»** cambia la cantidad **y** el precio unitario de la línea. Si una escala no conviene, una nota dice por qué (te dejaría en sobrestock, el ahorro es muy pequeño…).'],
          ['Caja — cuentas por pagar', 'Lo que te vence esta semana, lo ya vencido y lo de los próximos 30 días según los términos de pago de tus proveedores. Escribe tu **Caja disponible:** y pulsa Enter: verás **«La compra recomendada cabe»** o **«NO cabe»**, con lo ya comprometido, esta compra y lo que te faltaría. StockAI no guarda tu saldo: lo escribes cada vez.'],
        ] },
        { t: 'h3', id: 'save-order', text: 'Guardar y enviar la orden' },
        { t: 'steps', items: [
          'Revisa las tarjetas; ajusta cantidad o proveedor donde haga falta.',
          'Pulsa **«Aprobar»** en lo que vas a pedir y **«Rechazar»** en lo que no.',
          'Si aparecen, elige **«Entregar en»** y **«Centro de costo»**.',
          'Pulsa **«Descargar orden de compra»**. El botón dice «Guardando la orden…» y no acepta un segundo clic.',
          'Verás el aviso **«Orden OC-000123 guardada»** con el enlace **«Ver pedidos»**. Las líneas pedidas muestran «Pedido en OC-000123».',
          'Debajo aparece el recuadro **«Orden de compra generada»** con qué productos van a cada proveedor.',
          'Deja marcado **«Pedir confirmación al proveedor»** si quieres que cada proveedor reciba un enlace para confirmar cantidades y fechas (la casilla recuerda tu elección).',
          'Pulsa **«Enviar a proveedores ahora»**, o **«Ir a Pedidos»** para hacerlo después. Al terminar se lista a quién salió (email, WhatsApp) y a quién no y por qué.',
        ] },
        img('es', 'panel-de-compras-06-orden-generada', 'Recuadro «Orden de compra generada» con el resumen por proveedor, la casilla «Pedir confirmación al proveedor» y el botón «Enviar a proveedores ahora»', 'Recién guardada: la orden se puede enviar sin salir del Panel.'),
        { t: 'p', text: 'En el mismo recuadro, **«Enviarme por WhatsApp»**, **«Abrir en WhatsApp»** y **«Copiar mensaje»** te dan el texto de la orden para reenviárselo tú al proveedor. Si la orden necesita [aprobación](/docs/tutorial-compras/aprobaciones), en lugar de enviar verás «Esta orden necesita aprobación antes de enviarse al proveedor» y el botón **«Pedir aprobación»**.' },
        { t: 'note', tone: 'info', title: 'Un carrito, una orden', text: 'Si la conexión falla y vuelves a pulsar con el mismo carrito, no se crea una segunda orden: verás «Esta orden ya estaba guardada; no se creó otra.». Si el archivo bajó pero la orden no se guardó, el aviso **«El archivo bajó, la orden no quedó guardada»** te pide generarla de nuevo.' },

        { t: 'h2', id: 'more-analysis', text: 'Más análisis' },
        { t: 'p', text: 'Bajo el carrito, el recuadro plegado **«Más análisis»** dice cuántas secciones guarda y cuáles. Haz clic para abrirlo (queda abierto en esta pestaña).' },
        img('es', 'panel-de-compras-04-mas-analisis', 'Sección «Más análisis» abierta con «Compras y transferencias sugeridas» y las órdenes sugeridas por bodega con «Convertir en OC»', 'Más análisis, abierto.'),
        { t: 'dl', items: [
          ['Compras y transferencias sugeridas', 'El plan del optimizador: qué comprar y qué mover al menor costo total en tu horizonte de planificación. Sus cantidades pueden diferir de las tarjetas (las tarjetas responden «pídelo hoy»; el plan cubre desde que llega cada pedido hasta el final). Las líneas «igual que el Panel» usan la misma cantidad. **«Convertir en OC»** guarda esa línea como orden de compra al instante. Si el optimizador no terminó, un aviso dice que el plan es aproximado y no considera traslados.'],
          ['Anticípate — picos de demanda próximos', 'Picos que el pronóstico ve antes de que el semáforo se ponga rojo, con la fecha y «Pide antes del …».'],
          ['Cambios en demanda', 'Productos cuya venta real corre por encima o por debajo del pronóstico, en porcentaje.'],
          ['Recomendaciones del sistema', 'Hasta 8 frases con una **Acción sugerida** (pausar el próximo pedido, revisar el colchón de seguridad…), sin repetir las tarjetas.'],
          ['Oportunidades de capital', 'Cuánto tienes en productos con cobertura excesiva y los tres principales.'],
        ] },
        { t: 'p', text: 'Si el optimizador dejó productos fuera porque no tienen stock registrado, aparece **«Faltan N producto(s) por contar»** con la lista. Al pie, **«Última actualización»** dice hace cuánto se cargó la pantalla y **«Actualizar datos»** la vuelve a calcular.' },

        { t: 'h2', id: 'phone', text: 'En el celular' },
        { t: 'p', text: 'En pantallas angostas el Panel se convierte en una lista de tarjetas con las mismas decisiones, el mismo carrito (en una hoja inferior) y los mismos paneles; los datos y lo que guardas son idénticos.' },
        { t: 'p', text: 'Sigue con [Pedidos](/docs/tutorial-compras/pedidos) para enviar, recibir y pagar las órdenes. La regla de colores está en [El semáforo](/docs/conceptos/semaforo).' },
      ],
    },

    // ── Pedidos ────────────────────────────────────────────────────────────
    'tutorial-compras/pedidos': {
      title: 'Pedidos, paso a paso',
      nav: 'Pedidos',
      description:
        'Todas tus órdenes de compra en una tabla: envíalas, registra lo que llegó, márcalas pagadas, cancélalas, expórtalas a tu ERP o crea una a mano.',
      blocks: [
        { t: 'p', text: '[Pedidos](app:/pedidos), en el menú lateral, guarda cada orden que generaste en el Panel de compras, las que creaste a mano y las que importaste. Es donde registras la llegada de la mercadería: eso actualiza el stock y enseña a StockAI el tiempo de entrega real de cada proveedor.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: '**Administrador** y **analista** hacen todo. Un usuario **de solo lectura** ve las órdenes y puede abrir **«Exportar al ERP»** para consultar (sin el campo del número del ERP). No ve **«Nueva orden»** ni **«Importar órdenes»**, y en «Más acciones» no aparecen deshacer, pagar ni cancelar. Sí ve **«Registrar llegada»**, **«Enviar pedido»** y los botones de WhatsApp, pero al usarlos el servidor los rechaza con «Tu rol no puede hacer esto…» y no cambia nada.' },
        img('es', 'pedidos-08-solo-lectura', 'Diálogo «Registrar llegada del pedido» con el aviso rojo «Tu rol no puede hacer esto. Pídele a un administrador de tu empresa que lo haga, o que te cambie el rol.»', 'Lo que ve un usuario de solo lectura si intenta registrar una llegada: no se guarda nada.'),
        img('es', 'pedidos-01-lista', 'Pantalla Pedidos con los botones Importar órdenes, Exportar al ERP y Nueva orden, el filtro de pago y la tabla de órdenes', 'Pedidos con la tabla de órdenes.'),

        { t: 'h2', id: 'top', text: 'La parte de arriba' },
        { t: 'dl', items: [
          ['N por recibir', 'Cuántas órdenes siguen esperando mercadería (En camino, Parcial o No llegó).'],
          ['Importar órdenes', 'Crea órdenes desde un archivo CSV o Excel. Ver [Importar órdenes](#import).'],
          ['Exportar al ERP', 'Descarga órdenes en el formato de tu ERP y anota su número. Ver [Exportar al ERP](#erp).'],
          ['Nueva orden', 'Crea una orden a mano. Ver [Nueva orden manual](#manual).'],
          ['Órdenes de compra / Transferencias', 'Pestañas que solo aparecen si tienes dos o más bodegas.'],
          ['Pago: Todas · Sin pagar · Pagadas · Canceladas', 'Filtra la tabla. Si ninguna coincide: «Ninguna orden coincide con este filtro.».'],
        ] },
        { t: 'p', text: 'Sin ninguna orden ves **«Aún no has generado pedidos»** y el botón **«Ir al Panel de Compras»**. Abajo, «Mostrando N de M» y **«Mostrar más»** cargan las órdenes de 50 en 50.' },

        { t: 'h2', id: 'table', text: 'Las columnas' },
        { t: 'dl', items: [
          ['Orden', 'El número OC-000123.'],
          ['Fecha y hora', 'Cuándo se guardó.'],
          ['Productos en la orden', 'Cuántas líneas lleva.'],
          ['Urgentes / Próximos', 'Cuántas líneas estaban en Pedir YA y en Pedir pronto al pedirlas.'],
          ['Unidades totales / Valor total', 'Suma de unidades y de valor. «—» si ninguna línea tiene costo; si hay líneas en otra moneda sin tasa, lo avisa.'],
          ['Recepción', 'El estado y todas las acciones de la orden.'],
        ] },
        { t: 'h3', id: 'states', text: 'Los estados de una orden' },
        { t: 'dl', items: [
          ['En camino', 'Nada ha llegado todavía. Las unidades cuentan como en camino en el semáforo.'],
          ['Parcial', 'Llegó una parte; el resto sigue en camino.'],
          ['Recibida', 'Llegó todo.'],
          ['No llegó', 'Guardaste la recepción con todas las cantidades en 0.'],
          ['Cancelada', 'La cancelaste: deja de contar como en camino, sale de las recepciones atrasadas y del calendario de pagos.'],
          ['Llegada por confirmar · Atrasado N d', 'Marcas extra cuando la fecha esperada de llegada (según el tiempo de entrega del proveedor) ya pasó; el botón cambia a **«Confirmar llegada»**.'],
          ['Necesita aprobación / Pendiente de aprobación / Aprobación rechazada / Falta centro o cadena', 'Solo si tu empresa usa [aprobaciones](/docs/tutorial-compras/aprobaciones).'],
          ['Pagada', 'La marcaste como pagada.'],
          ['Esperando al proveedor / Confirmado / Cambio propuesto / Rechazado', 'La respuesta del proveedor al enlace de confirmación. Haz clic en la marca para verla.'],
        ] },

        { t: 'h2', id: 'send', text: 'Enviar una orden al proveedor' },
        { t: 'steps', items: [
          'En la fila, pulsa **«Enviar pedido»**.',
          'El diálogo **«¿Enviar esta orden a tus proveedores?»** dice a quién se enviará y a quién se omitirá por no tener email ni WhatsApp.',
          'Deja o quita **«Pedir confirmación al proveedor»**: cada proveedor recibe un enlace seguro para confirmar cantidades y fechas, sin crear cuenta.',
          'Pulsa **«Enviar»**. En la fila verás «Pedido enviado», «Enviado parcialmente — revisa los proveedores omitidos» o «No se pudo enviar — ningún proveedor tiene datos de contacto», y a quién salió el enlace de confirmación.',
        ] },
        img('es', 'pedidos-04-enviar', 'Diálogo «¿Enviar esta orden a tus proveedores?» con la lista de proveedores y la casilla «Pedir confirmación al proveedor»', 'La confirmación antes de enviar.'),
        { t: 'p', text: 'Si la orden necesita aprobación, en lugar de «Enviar pedido» aparece **«Pedir aprobación»** (y luego «Esperando aprobación»). Con la cadena sin resolver, eliges el **Centro de costo** y pulsas **«Asignar»**.' },

        { t: 'h2', id: 'receive', text: 'Registrar la llegada' },
        { t: 'steps', items: [
          'Pulsa **«Registrar llegada»** (o **«Confirmar llegada»** si está atrasada).',
          'El diálogo **«Registrar llegada del pedido»** lista cada producto con **Proveedor**, **Pedido**, **Recibido antes** y **Llega ahora**, ya prellenado con lo que falta.',
          'Si llegó todo, pulsa **«Llegó todo completo»**.',
          'Si llegó una parte, corrige **Llega ahora** en cada línea y pulsa **«Guardar cantidades»**. La orden queda **Parcial** y puedes volver a registrar el resto después: las llegadas se suman.',
        ] },
        img('es', 'pedidos-03-recibir', 'Diálogo «Registrar llegada del pedido» con la tabla de productos y los botones «Guardar cantidades» y «Llegó todo completo»', 'El formulario de llegada.'),
        { t: 'p', text: 'El stock sube en la bodega de destino de la orden. Cuando la orden queda **Recibida**, StockAI anota cuánto tardó el proveedor; con suficientes entregas ese tiempo aprendido reemplaza al configurado (ver [Tiempo de entrega aprendido](/docs/conceptos/tiempo-de-entrega-aprendido)).' },

        { t: 'h2', id: 'more-actions', text: 'Más acciones' },
        { t: 'p', text: 'Junto a las acciones de todos los días, **«Más acciones»** despliega el resto. Solo aparecen las que tienen sentido para el estado de esa orden.' },
        img('es', 'pedidos-02-mas-acciones', 'Fila de una orden con «Más acciones» desplegado: Enviarme por WhatsApp, Abrir en WhatsApp, Copiar mensaje, Marcar como pagada y Cancelar orden', '«Más acciones» abierto en una orden.'),
        { t: 'dl', items: [
          ['Enviarme por WhatsApp', 'Te manda la orden a tu propio WhatsApp para reenviarla. Sin número vinculado: «Sin número registrado — usa copiar o abrir WhatsApp».'],
          ['Abrir en WhatsApp', 'Abre WhatsApp con el texto de la orden listo.'],
          ['Copiar mensaje', 'Copia el texto al portapapeles («Copiado»).'],
          ['Deshacer recepción', 'En órdenes Recibidas o Parciales. Las unidades vuelven a salir de tu bodega y se borra lo que esa llegada enseñó del tiempo de entrega. Si ya vendiste parte, se rechaza y te dice qué producto y bodega falta.'],
          ['Deshacer envío', 'En órdenes enviadas que siguen En camino y no están pagadas. Solo corrige lo anotado: el correo o WhatsApp que ya salió no se recupera. La orden sale del calendario de pagos.'],
          ['Marcar como pagada / Desmarcar pago', 'Solo en órdenes enviadas. Pagada, sale del calendario de caja del Panel; desmarcar la devuelve con su fecha original.'],
          ['Cancelar orden', 'En órdenes En camino o No llegó, sin pagar. Pide confirmación. StockAI **no le escribe al proveedor**: si ya se la enviaste, avísale tú.'],
          ['Reabrir orden', 'En una orden cancelada: vuelve a contar como en camino, igual que antes.'],
        ] },
        { t: 'note', tone: 'warn', title: 'Qué no se puede deshacer', text: 'Un mensaje ya enviado al proveedor no se recupera. Una orden pagada no se puede marcar como no enviada ni cancelar hasta que desmarques el pago.' },

        { t: 'note', tone: 'warn', title: 'Una orden guardada no se borra', text: 'No existe «eliminar orden». Si la generaste por error, cancélala: así deja de contar como en camino y queda el registro de lo que pasó.' },
        { t: 'h2', id: 'confirmations', text: 'La respuesta del proveedor' },
        { t: 'p', text: 'Si enviaste con **«Pedir confirmación al proveedor»**, la fila muestra una marca con su respuesta. Al pulsarla se abre **«Confirmación del proveedor»**, línea por línea: fecha prometida, cantidad propuesta, nota del proveedor o «El proveedor no puede surtir esta línea».' },
        { t: 'dl', items: [
          ['Aceptar cambio', 'La fecha prometida reemplaza la llegada que estimaba StockAI para esa línea. Queda a tu nombre y no se puede deshacer.'],
          ['Permitir que responda de nuevo', 'Reabre el enlace de un proveedor que ya respondió.'],
          ['Revocar enlace', 'El proveedor ya no puede abrirlo; sus respuestas se conservan. Para darle uno nuevo, envía la orden otra vez.'],
        ] },
        { t: 'p', text: 'Lo que ve el proveedor está en [Portal del proveedor](/docs/tutorial-acceso-y-portales/portal-del-proveedor).' },

        { t: 'h2', id: 'manual', text: 'Nueva orden manual' },
        { t: 'p', text: 'Para pedir algo que no salió del pronóstico. Necesitas al menos un proveedor registrado; si no hay ninguno, el diálogo te lo dice.' },
        img('es', 'pedidos-05-nueva-orden', 'Diálogo «Nueva orden de compra» con proveedor, productos, cantidad y costo unitario', 'Una orden manual a medio llenar.'),
        { t: 'steps', items: [
          'Pulsa **«Nueva orden»**.',
          'Elige el **Proveedor** (si solo tienes uno, ya viene elegido).',
          'Si tienes varias bodegas, elige la **Bodega de destino**.',
          'En cada línea escribe el **Producto** (código), la **Cantidad** (mayor que 0) y, si quieres, el **Costo unit.** y la **Moneda** (cuando tu empresa maneja otras).',
          'Pulsa **«Agregar producto»** para otra línea; el icono de papelera quita una.',
          'Pulsa **«Crear orden»**. La orden aparece en la tabla con el siguiente número OC.',
        ] },
        { t: 'p', text: 'Si una cantidad es 0 o negativa, o un costo es negativo, lees «Revisa las cantidades y los costos…» y el botón queda desactivado.' },

        { t: 'h2', id: 'import', text: 'Importar órdenes' },
        { t: 'p', text: '**«Importar órdenes»** abre **«Importar órdenes de compra desde un archivo»**. Proveedor, producto y cantidad son obligatorios, y ambos deben existir ya en StockAI.' },
        img('es', 'pedidos-07-importar', 'Diálogo «Importar órdenes de compra desde un archivo» con las plantillas, la tabla de columnas y el botón para elegir archivo', 'El diálogo de importación antes de elegir archivo.'),
        { t: 'steps', items: [
          'Descarga la **Plantilla CSV** o la **Plantilla Excel** si no tienes un archivo propio. La tabla **«Qué columnas lleva el archivo»** explica cada una (`order_ref`, `supplier`, `sku`, `qty`, `unit_cost`, `warehouse`), cuáles son obligatorias, y trae un ejemplo. Si tu archivo usa otros encabezados, en el paso siguiente los asignas.',
          'Pulsa **«Elegir archivo»**.',
          'Revisa **«Cómo leímos tus columnas»** y corrige la que esté mal (o márcala **«No importar»**).',
          'Lee la vista previa: «Órdenes que se crearían», filas sumadas, filas rechazadas y su motivo. No se guarda nada todavía.',
          'Pulsa **«Crear órdenes (N)»**.',
        ] },
        { t: 'p', text: 'Las filas con la misma referencia, proveedor y bodega forman una orden; sin referencia se crea una por proveedor. La referencia de tu archivo (el número que le dio tu ERP, por ejemplo «OC-2026-118») se guarda con la orden: aparece debajo del número de StockAI en la lista y se puede buscar. Importar el mismo archivo dos veces no duplica órdenes.' },

        { t: 'h2', id: 'erp', text: 'Exportar al ERP' },
        img('es', 'pedidos-06-erp', 'Diálogo «Exportar órdenes al ERP» con el formato del archivo, las órdenes a elegir y el campo «N.º en el ERP»', 'El diálogo del ERP.'),
        { t: 'steps', items: [
          'Pulsa **«Exportar al ERP»**.',
          'Elige el **Formato del archivo**. Los marcados «sin verificar» se escribieron con la documentación del fabricante: prueba con una sola orden primero.',
          'Marca las órdenes que quieres llevar. Cada una muestra sus proveedores, líneas y fecha de llegada, y avisa **«Proveedor sin código de ERP»** o **«Monedas mezcladas»**.',
          'Pulsa **«Descargar (N)»** e importa el archivo en tu ERP.',
          'Cuando el ERP le asigne un número, escríbelo en **«N.º en el ERP»** y pulsa **«Guardar»**: la orden sale de esta lista y nadie la vuelve a digitar.',
        ] },
        { t: 'p', text: 'El código de ERP de cada proveedor se configura en su ficha ([Proveedores](/docs/tutorial-compras/proveedores#form)). Con la lista vacía: «No hay órdenes aprobadas pendientes de confirmar por tu ERP.».' },

        { t: 'h2', id: 'approvals-inbox', text: 'Órdenes por aprobar y delegación' },
        { t: 'p', text: 'Si eres aprobador y hay órdenes esperándote, arriba de todo aparece **«Órdenes por aprobar»** con **«Aprobar»** y **«Rechazar»** (que pide un motivo). Debajo, **«Delegar mis aprobaciones»** deja a otra persona aprobar por ti unos días. Todo esto se explica en [Aprobaciones](/docs/tutorial-compras/aprobaciones#inbox).' },

        { t: 'h2', id: 'transfers', text: 'La pestaña Transferencias' },
        { t: 'p', text: 'Con dos o más bodegas, la pestaña **«Transferencias»** lista los traslados entre bodegas con su estado y sus acciones:' },
        { t: 'dl', items: [
          ['Por aprobar', 'Va entre entidades legales distintas: espera a un administrador, que la **Aprueba** (el stock sale del origen) o la **Rechaza** (no se mueve nada). Aún se puede cancelar.'],
          ['En tránsito', 'Salió del origen. **«Llegó todo»** o **«Registrar cantidades»** registran la llegada; **«Cancelar transferencia»** devuelve el stock al origen.'],
          ['Parcial', 'Llegó una parte; las llegadas se suman. **«Cerrar con faltante»** registra lo que no llegó como merma.'],
          ['Recibida', 'Llegó todo. Un administrador puede **«Revertir»** una recibida o parcial con un **Motivo (obligatorio)**: todo vuelve al origen, salvo que parte ya haya salido del destino.'],
          ['Cancelada / Rechazada / Revertida / Cerrada con faltante', 'Estados finales.'],
        ] },
        { t: 'p', text: 'Ver [Bodegas y traslados](/docs/tutorial-inventario/inventario#warehouses).' },
        { t: 'p', text: 'En el celular, Pedidos es una lista de tarjetas: tocas una orden y sus acciones salen en una hoja inferior.' },
      ],
    },

    // ── Aprobaciones ───────────────────────────────────────────────────────
    'tutorial-compras/aprobaciones': {
      title: 'Aprobaciones de órdenes, paso a paso',
      nav: 'Aprobaciones',
      description:
        'Define qué órdenes de compra necesitan aprobación antes de salir hacia el proveedor, quién puede aprobarlas y, si hace falta, cadenas de varios niveles por centro de costo.',
      blocks: [
        { t: 'p', text: 'La pantalla [Aprobaciones](app:/aprobaciones) se abre desde [Configuración](app:/configuracion). Mientras no tenga reglas ni cadenas, ninguna orden necesita aprobación y todo funciona como siempre.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Solo un **administrador** configura las aprobaciones; cualquier otro rol lee «Solo los administradores configuran las aprobaciones.». Aprobar o rechazar órdenes lo hacen las personas que el administrador elija, en la pantalla Pedidos.' },
        img('es', 'aprobaciones-01-pantalla', 'Pantalla Aprobaciones con «Quién puede aprobar», «Reglas», «Centros de costo» y «Cadenas de aprobación»', 'Aprobaciones, de arriba abajo.'),

        { t: 'h2', id: 'approvers', text: 'Quién puede aprobar' },
        { t: 'p', text: 'La lista muestra a los administradores y analistas activos de tu empresa. Marca la casilla de cada persona que puede aprobar; se guarda al instante. Quien pide una orden no la aprueba, salvo por debajo del límite de autoaprobación de la regla.' },

        { t: 'h2', id: 'rules', text: 'Reglas' },
        { t: 'p', text: 'Una regla dice: «las órdenes de este valor o más necesitan aprobación». El texto bajo el título dice si las aprobaciones están activas o si ninguna orden la necesita.' },
        img('es', 'aprobaciones-02-regla', 'Formulario «Agregar una regla» con el valor, el límite de autoaprobación, la bodega y el proveedor', 'Una regla nueva a punto de agregarse.'),
        { t: 'steps', items: [
          'En **«Valor desde el que se pide aprobación»** escribe el monto (mayor que 0).',
          'Opcional: **«Límite de autoaprobación»**. Por debajo de ese valor, quien pide la orden puede aprobarla él mismo. Debe ser mayor que el valor de la regla; si no, lo dice en rojo.',
          'Opcional: **«Solo para la bodega»** (si tienes más de una) y **«Solo para el proveedor»**. «Todas» significa sin límite.',
          'Pulsa **«Agregar regla»**.',
        ] },
        { t: 'dl', items: [
          ['Órdenes de X o más', 'Cada regla, con su alcance (bodega, proveedor o «Todas») y su límite de autoaprobación.'],
          ['Pausar / Reactivar', 'Deja la regla sin efecto un tiempo, sin perderla. Una regla pausada se ve atenuada.'],
          ['Eliminar regla', 'Pide confirmación. Las órdenes que dependían de ella dejan de necesitar aprobación.'],
        ] },

        { t: 'h2', id: 'cost-centers', text: 'Centros de costo' },
        { t: 'p', text: 'Los lugares desde los que se gasta (una sucursal, un departamento). Una orden se carga a uno al crearla (en el carrito del Panel aparece **«Centro de costo»**) y un presupuesto puede fijarse sobre uno.' },
        { t: 'steps', items: [
          'En **«Agregar un centro de costo»** escribe el **Código** y el **Nombre**.',
          'En **«Dentro de»** elige su centro padre, o «Ninguno (de primer nivel)».',
          'Pulsa **«Agregar centro»**. Aparece en el árbol, sangrado bajo su padre.',
        ] },
        { t: 'p', text: 'Un centro nunca se borra: **«Pausar»** lo saca de los selectores y **«Reactivar»** lo devuelve, porque las órdenes viejas siguen apuntando a él.' },

        { t: 'h2', id: 'chains', text: 'Cadenas de aprobación' },
        { t: 'p', text: 'Para empresas que necesitan más de un nivel: a partir de un monto, una orden necesita uno o más niveles de aprobación, en orden. Quien pidió la orden nunca aprueba un nivel y nadie aprueba dos niveles de la misma orden.' },
        img('es', 'aprobaciones-03-cadena', 'Formulario «Agregar una cadena» con nombre, centro de costo, un tramo con su monto y dos niveles', 'Una cadena de dos niveles en edición.'),
        { t: 'steps', items: [
          'Pulsa **«Agregar una cadena»** y escribe el **Nombre de la cadena**.',
          'En **«Centro de costo»** elige el centro que cubre (y los que cuelgan de él), o déjalo en «Por defecto (todas las demás órdenes)». No se puede cambiar después.',
          'En **«Tramo 1»**, escribe **«Desde este monto»**.',
          'En cada **Nivel**, elige **Quién aprueba**: «Rol analista (o superior)», «Rol administrador» o «Personas con nombre» (marca las personas).',
          'Usa **«Agregar nivel»** / **«Quitar nivel»** y **«Agregar tramo»** / **«Quitar tramo»** para montos mayores con más niveles.',
          'Pulsa **«Guardar cadena»**.',
        ] },
        { t: 'p', text: 'Cada cadena guardada muestra su alcance, sus tramos («Desde X») y sus niveles; **«Editar cadena»** la modifica y **«Pausar»** la deja sin efecto.' },
        { t: 'note', tone: 'warn', title: 'Sin cadena por defecto', text: 'Si hay cadenas activas pero ninguna por defecto, las órdenes sin centro de costo (o con un centro que ninguna cadena cubre) no se pueden enviar hasta que agregues una cadena por defecto o les asignes un centro. La pantalla lo avisa en rojo.' },

        { t: 'h2', id: 'inbox', text: 'Aprobar y rechazar órdenes' },
        { t: 'p', text: 'Las decisiones no se toman aquí sino en [Pedidos](app:/pedidos), en el recuadro **«Órdenes por aprobar»**, que solo ve un aprobador cuando hay algo pendiente. Las campanas de aviso y los correos llevan directo a él.' },
        { t: 'steps', items: [
          'Lee la orden: número, monto, «Pedida por …», proveedores, bodega, cantidad de productos y, en cadenas, «Nivel N de M».',
          'Pulsa **«Aprobar»**. Si era el último nivel, la orden ya se puede enviar.',
          'O pulsa **«Rechazar»**, escribe el **Motivo del rechazo (obligatorio)** (al menos 3 letras) y pulsa **«Rechazar la orden»**.',
        ] },
        { t: 'p', text: 'Si es tu propia solicitud y supera lo que puedes aprobarte, lees que debe decidirla otra persona. Quien pidió la orden la ve en Pedidos con la marca «Pendiente de aprobación» y el botón **«Pedir aprobación»** cambia a «Esperando aprobación». Los aprobadores también pueden decidir desde un enlace: ver [Aprobar por enlace](/docs/tutorial-acceso-y-portales/aprobar-por-enlace).' },

        { t: 'h2', id: 'delegation', text: 'Delegar mis aprobaciones' },
        { t: 'p', text: 'En Pedidos, bajo la bandeja, **«Delegar mis aprobaciones»** deja a otra persona aprobar o rechazar lo que tú podrías mientras estás fuera.' },
        { t: 'steps', items: [
          'Pulsa **«Delegar aprobaciones»**.',
          'Elige **«Quién te sustituye»**, **«Desde»** y **«Hasta (incluido)»**, y si quieres una **Nota (opcional)**.',
          'Pulsa **«Guardar delegación»**. Verás «{persona} te sustituye del … al …» y termina sola el último día.',
          'Para cortarla antes, pulsa **«Anular»** y confirma.',
        ] },
        { t: 'p', text: 'Quien te sustituye solo decide en tus bodegas y con tus mismos límites; las decisiones quedan a nombre de las dos personas.' },
      ],
    },

    // ── Proveedores ────────────────────────────────────────────────────────
    'tutorial-compras/proveedores': {
      title: 'Proveedores, paso a paso',
      nav: 'Proveedores',
      description:
        'Registra a quién le compras: contacto para enviarle órdenes, tiempo de entrega, términos de pago y escalas de precio. StockAI aprende su tiempo de entrega real de tus recepciones.',
      blocks: [
        { t: 'p', text: '[Proveedores](app:/proveedores), en el menú lateral, es la lista de quienes te venden. Registrar a un proveedor convierte una alerta de stock en una orden que se puede enviar, y es lo que permite medirlo en el [Scorecard](/docs/tutorial-compras/scorecard).' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: '**Administrador** y **analista** crean, editan y eliminan proveedores y escalas de precio. Un usuario **de solo lectura** consulta la lista y el Scorecard: no ve **«Importar proveedores»**, **«Agregar proveedor»**, el lápiz ni la papelera.' },
        img('es', 'proveedores-01-lista', 'Pantalla Proveedores con Importar proveedores, Scorecard, Agregar proveedor, el buscador y la tabla', 'La lista de proveedores.'),

        { t: 'h2', id: 'top', text: 'La parte de arriba' },
        { t: 'dl', items: [
          ['Importar proveedores', 'Carga tu lista desde CSV o Excel. Ver [Importar proveedores](#import).'],
          ['Scorecard', 'Abre el [Scorecard de proveedores](/docs/tutorial-compras/scorecard).'],
          ['Agregar proveedor', 'Abre el formulario vacío.'],
          ['Buscar por nombre, teléfono o correo', 'Filtra la lista mientras escribes; la **X** borra la búsqueda. A la derecha, cuántos proveedores coinciden.'],
        ] },
        { t: 'p', text: 'Sin proveedores ves **«Aún no tienes proveedores registrados»** y **«Agregar primer proveedor»**. Si la búsqueda no encuentra nada: «Ningún proveedor coincide» y **«Borrar búsqueda»**. La lista se pagina de 50 en 50.' },

        { t: 'h2', id: 'table', text: 'Las columnas' },
        { t: 'dl', items: [
          ['Nombre', 'Con marcas cuando hace falta: **«Falta email o WhatsApp»** (haz clic para completar la ficha) o **«Tarda N d (suele ser M)»** si viene entregando más lento que su historia.'],
          ['Tiempo de entrega', 'Días desde el pedido hasta la llegada.'],
          ['Cuánto se atrasa', 'La variabilidad, ±días.'],
          ['Aprendizaje', 'En qué va StockAI: «Todavía no tengo entregas…», «Llevo N de M entregas registradas…», «Aprendí de N entregas: tardan X días en promedio…» (con cuántas llegan en cuántos días), o que todas llegaron el mismo día y no dicen nada.'],
          ['Términos de pago', 'Los de su ficha.'],
          ['Contacto', 'Email (enlace para escribir), teléfono y WhatsApp.'],
          ['Acciones', 'El icono de etiqueta despliega las **Escalas de precio**; el lápiz **edita**; la papelera **elimina**.'],
        ] },

        { t: 'h2', id: 'form', text: 'Crear o editar un proveedor' },
        img('es', 'proveedores-02-formulario', 'Formulario «Nuevo proveedor» con nombre, email, teléfono, WhatsApp, términos de pago, código en el ERP, tiempo de entrega, variabilidad, frecuencia de pedido y notas', 'El formulario de un proveedor nuevo.'),
        { t: 'steps', items: [
          'Pulsa **«Agregar proveedor»** (o el lápiz de una fila para editar).',
          'Escribe el **Nombre**, el único campo obligatorio. Escríbelo como aparece en tus productos: se compara sin distinguir mayúsculas.',
          'Llena los demás campos que conozcas (abajo, qué hace cada uno).',
          'Pulsa **«Crear proveedor»** (o **«Actualizar»**). **«Cancelar»** cierra sin guardar.',
        ] },
        { t: 'dl', items: [
          ['Email (para enviar OC)', 'A dónde salen las órdenes de compra y el enlace de confirmación.'],
          ['Teléfono / WhatsApp', 'Con WhatsApp las órdenes también pueden salir por ahí. Sin email ni WhatsApp, el envío omite a este proveedor.'],
          ['Términos de pago', 'Contado, 15 días, 30 días, 60 días, 90 días u Otro. Alimentan el panel de caja del Panel de compras.'],
          ['Código en el ERP', 'El número con que tu ERP conoce al proveedor; va en los archivos de [Exportar al ERP](/docs/tutorial-compras/pedidos#erp).'],
          ['Tiempo de entrega (días)', 'Se aplica a todos sus productos que no tengan uno propio. Si lo dejas vacío asumimos 15 días, pero no queda como «declarado» por el proveedor.'],
          ['Variabilidad (días)', 'Cuánto puede variar: si dice 15 pero a veces llega en 18, pon 3. Viene en 3. A más variabilidad, más [stock de seguridad](/docs/conceptos/stock-de-seguridad).'],
          ['Frecuencia de pedido (días)', 'Cada cuánto le pides. Si pides cada semana, pon 7. Hace que la cantidad sugerida alcance hasta tu siguiente pedido. Vacío: sin frecuencia fija.'],
          ['Notas', 'Condiciones especiales, contacto, observaciones.'],
          ['Pedido mínimo y envío', 'Opcionales: **Pedido mínimo (monto)**, **Pedido mínimo (unidades)**, **Capacidad por envío (m³)** y **(kg)** y **Costo por envío** (lo que cuesta cada contenedor o camión). Los usa el [plan con restricciones](/docs/tutorial-compras/panel-de-compras#constrained-plan) del Panel de compras; déjalos vacíos si no aplican.'],
        ] },
        { t: 'note', tone: 'info', title: '¿Importaste una lista equivocada?', text: '**«Desactivar todos los proveedores»** (solo administradores, escribiendo el nombre de tu empresa para confirmar) los saca de la lista y de los pedidos nuevos sin borrarlos: tus órdenes y su historial siguen intactos. Se puede **Deshacer** una vez desde esta pantalla.' },
        { t: 'note', tone: 'warn', title: 'Eliminar un proveedor', text: 'La papelera pide confirmación («Esta acción es irreversible.»). El proveedor desaparece de la lista y de los selectores, y su nombre queda reservado: crear otro con el mismo nombre se rechaza.' },

        { t: 'h3', id: 'payment-terms', text: 'Cómo se leen los términos de pago' },
        { t: 'p', text: 'El calendario de caja interpreta el texto: «contado», «contra entrega», «anticipo», «prepago» y «COD» son 0 días; «N meses» son N × 30; «quincenal» son 15; y en textos como «30 días» o «net 30» se toma el primer número. Lo que no se entiende —cuotas como «2x30» o «30/60/90», rangos como «30-45 días», «a convenir»— queda como término desconocido y se reporta así, en vez de inventar un número.' },
        { t: 'h2', id: 'price-breaks', text: 'Escalas de precio' },
        { t: 'p', text: 'A partir de cierta cantidad, cada unidad cuesta menos. Con escalas registradas, el Panel de compras te avisa cuándo [conviene subir la cantidad](/docs/tutorial-compras/panel-de-compras#cart-panels).' },
        img('es', 'proveedores-03-escalas', 'Fila de un proveedor con «Escalas de precio» desplegado: tabla de escalas y formulario para agregar una', 'Las escalas de precio de un proveedor.'),
        { t: 'steps', items: [
          'Pulsa el icono de etiqueta de la fila.',
          'En el formulario escribe el **Producto** (código), la **Cantidad mínima** y el **Precio unitario** desde esa cantidad (ambos mayores que 0), y una **Nota** opcional.',
          'Pulsa **«Agregar escala»**. Repite por cada peldaño.',
          'Para quitar una, pulsa su papelera; el aviso **«Escala de precio eliminada»** trae **Deshacer** por unos segundos.',
        ] },

        { t: 'h2', id: 'import', text: 'Importar proveedores' },
        { t: 'p', text: '**«Importar proveedores»** abre el mismo asistente que la importación de órdenes: plantilla, columnas reconocidas (Nombre, Correo, Teléfono, WhatsApp, Días de entrega, Variación de entrega, Días entre pedidos, Condición de pago, Días de crédito, Notas, Estado), vista previa y confirmación. Solo el nombre es obligatorio.' },
        { t: 'dl', items: [
          ['Dejarlos como están', 'Los proveedores que ya existen (mismo nombre, sin importar mayúsculas) no se tocan: solo se agregan los nuevos. Es lo más seguro.'],
          ['Actualizarlos con los datos del archivo', 'Se escriben las celdas que traen valor; una celda vacía nunca borra lo que ya tienes.'],
        ] },
        { t: 'p', text: 'Al terminar: «Listo: N proveedores creados y M actualizados.». En el celular la lista es de tarjetas; al tocar una se abre su ficha con contacto, aprendizaje, escalas, editar y eliminar.' },
      ],
    },

    // ── Scorecard ──────────────────────────────────────────────────────────
    'tutorial-compras/scorecard': {
      title: 'Scorecard de proveedores, paso a paso',
      nav: 'Scorecard',
      description:
        'Compara lo que cada proveedor promete con lo que cumple: tiempo de entrega real, entregas a tiempo, promesas cumplidas, fill rate y valor comprado, todo a partir de las llegadas que registras.',
      blocks: [
        { t: 'p', text: 'Ábrelo con el botón **«Scorecard»** de [Proveedores](app:/proveedores), o en [/proveedores/scorecard](app:/proveedores/scorecard). Es de solo lectura y lo ven todos los roles. **«Volver a Proveedores»** te regresa.' },
        img('es', 'scorecard-01-tabla', 'Scorecard de proveedores con recepciones, tiempo de entrega real, declarado, tendencia, porcentaje a tiempo, promesas cumplidas, fill rate, valor comprado y última recepción', 'El scorecard, una fila por proveedor.'),
        { t: 'p', text: 'Cada número sale de las órdenes y las recepciones que registraste en [Pedidos](/docs/tutorial-compras/pedidos#receive). Un proveedor aparece en cuanto tiene órdenes; mientras no registres llegadas suyas, sus cifras quedan en «—» o «Aún no».' },

        { t: 'h2', id: 'columns', text: 'Las columnas' },
        { t: 'dl', items: [
          ['Proveedor', 'El nombre.'],
          ['Recepciones', 'Cuántas llegadas suyas llevas registradas: el tamaño de la muestra.'],
          ['Tiempo de entrega real', 'El rango observado, del mínimo al máximo (por ejemplo 8–14d), y debajo «8 de 10 en X d, 19 de 20 en Y d». **«No concluyente»** si todas llegaron el mismo día del pedido.'],
          ['Declarado', 'El tiempo de entrega de su ficha. «—» si nadie lo llenó: los 15 días que suponemos no son una promesa del proveedor.'],
          ['Tendencia', '**+N d** si su tiempo reciente se salió de su propio rango normal (pasa el ratón para ver el detalle), **Estable**, o **Aún no** con una sola recepción.'],
          ['% A tiempo', 'Entregas cuyo tiempo real fue menor o igual al declarado. Verde desde 70 %, ámbar desde 40 %, rojo por debajo. Con pocas entregas lleva «(provisional)».'],
          ['Promesas cumplidas', 'De las fechas prometidas por el proveedor que [aceptaste](/docs/tutorial-compras/pedidos#confirmations), cuántas se cumplieron, y entre paréntesis cuántas se midieron. «—» si nunca aceptaste una.'],
          ['% Fill rate', 'Qué parte de lo pedido llegó. «N en camino» si sus entregas siguen dentro del plazo prometido; «(provisional)» con pocas entregas.'],
          ['Valor comprado', 'Suma de lo recibido a costo. «≥» si algunas líneas no tienen costo; «—» si ninguna lo tiene (no es cero).'],
          ['Última recepción', 'La fecha de la última llegada.'],
        ] },
        { t: 'p', text: 'Si algún proveedor se desvió, arriba de la tabla se lee «N proveedores se han desviado de su tiempo de entrega histórico», detectado con una regla de control estadístico de 3 sigma sobre el historial de cada proveedor.' },
        { t: 'note', tone: 'info', title: 'Más estricto para acusar que para ajustar', text: 'Bastan 3 recepciones para aprender un tiempo de entrega, pero la columna «Tendencia» exige al menos 6 (2 recientes y 4 de base) antes de señalar a un proveedor por venir tarde. Cuando alguno se desvía, el Panel y Pedidos muestran «Proveedores tardando más de lo habitual».' },
        { t: 'h2', id: 'empty', text: 'Cuando está vacío' },
        { t: 'dl', items: [
          ['Aún no hay recepciones registradas', 'Todavía no registraste ninguna llegada. Hazlo desde [Pedidos](/docs/tutorial-compras/pedidos#receive).'],
          ['Registraste llegadas, pero sin proveedor asignado', 'Las llegadas se guardaron, pero los productos no tienen proveedor: asígnalo en la ficha de cada producto y el scorecard se llena con las próximas llegadas.'],
        ] },
        { t: 'p', text: 'En el celular cada proveedor es una tarjeta con las mismas cifras y las notas que explican cada una.' },
      ],
    },

    // ── Condiciones comerciales ────────────────────────────────────────────
    'tutorial-compras/condiciones-comerciales': {
      title: 'Condiciones comerciales',
      description:
        'La página pública que explica cómo se compra StockAI: qué se vende, cómo se cierra la compra y cómo funciona la cuenta de prueba.',
      blocks: [
        { t: 'p', text: '[Condiciones comerciales](/condiciones-comerciales) es una página del sitio, no de la app: no hace falta iniciar sesión y no cambia nada de tu cuenta. Se llega desde el pie de página del sitio, en el grupo de documentos legales, y desde [Legal](/legal).' },
        img('es', 'condiciones-comerciales-01-pagina', 'Página «Compra del código fuente» con la ruta de navegación, el título, la introducción y la fecha de actualización', 'La cabecera de la página.'),
        { t: 'h2', id: 'parts', text: 'Las partes de la página' },
        { t: 'dl', items: [
          ['Ruta de navegación', 'Inicio / el documento. «Inicio» te lleva a la portada.'],
          ['Título, introducción y fecha', 'Qué es el documento y cuándo se actualizó por última vez.'],
          ['Resumen', 'El recuadro de color con lo esencial en tres puntos.'],
          ['Índice', 'A la izquierda (o plegado arriba en el celular): cada sección numerada; al hacer clic saltas a ella.'],
          ['Secciones', '**Qué se vende y a qué precio**, **Cómo se cierra la compra** (con el correo de contacto y el enlace a la [licencia de código fuente](/licencia)) y **La cuenta de prueba**.'],
          ['Otros documentos', 'Al final, enlaces al resto de documentos legales.'],
        ] },
        img('es', 'condiciones-comerciales-02-secciones', 'Resumen e índice de la página con las secciones numeradas', 'El resumen y las secciones.'),
        { t: 'p', text: 'Para probar la app sin registrarte, ver [Probar sin registrarte](/docs/tutorial-acceso-y-portales/probar-sin-registrarte). Lo que trae cada plan dentro de la app está en [Límites del plan](/docs/administracion/limites-del-plan).' },
      ],
    },

    // ── Mensajes ───────────────────────────────────────────────────────────
    'tutorial-compras/mensajes': {
      title: 'Mensajes, paso a paso',
      nav: 'Mensajes',
      description:
        'Conversaciones uno a uno con las personas de tu equipo, dentro de StockAI, con aviso opcional por WhatsApp cuando no estás conectado.',
      blocks: [
        { t: 'p', text: '[Mensajes](app:/mensajes) está en el menú lateral y en el icono de globo de la barra superior, que muestra cuántos mensajes tienes sin leer. Sirve para coordinar una compra con un compañero sin salir de la app.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Todos los roles, incluido solo lectura: escribir a un compañero no cambia datos del negocio. Solo puedes escribir a usuarios activos de tu misma empresa.' },
        img('es', 'mensajes-01-pantalla', 'Pantalla Mensajes con la lista de conversaciones a la izquierda y una conversación abierta a la derecha', 'Mensajes con una conversación abierta.'),

        { t: 'h2', id: 'list', text: 'La lista de conversaciones' },
        { t: 'dl', items: [
          ['N en tu equipo', 'Cuántas personas puedes contactar.'],
          ['Buscar persona…', 'Filtra tus conversaciones por nombre o correo. Mientras buscas, debajo aparece **«Escribirle por primera vez»** con compañeros con los que aún no hablaste.'],
          ['Cada conversación', 'La inicial, el nombre, la hora del último mensaje (o la fecha si no es de hoy), el último mensaje («Tú:» si es tuyo) y un círculo con los no leídos.'],
        ] },
        { t: 'p', text: 'Sin conversaciones ves «Aún no tienes conversaciones — Busca a alguien de tu equipo arriba para escribirle». Si nadie coincide con la búsqueda: «Nadie coincide con “…”».' },

        { t: 'h2', id: 'write', text: 'Escribirle a alguien' },
        img('es', 'mensajes-02-buscar', 'Buscador de Mensajes con unas letras escritas y la conversación que coincide', 'La búsqueda filtra tus conversaciones; las personas con las que aún no hablaste salen debajo, bajo «Escribirle por primera vez».'),
        { t: 'steps', items: [
          'Escribe su nombre o correo en **«Buscar persona…»**.',
          'Haz clic en la persona (en la conversación existente o bajo «Escribirle por primera vez»).',
          'A la derecha se abre la conversación; si es nueva dice «Este es el inicio de la conversación».',
          'Escribe en **«Escribe un mensaje…»** (hasta 4.000 caracteres) y pulsa **Enter** o el botón de enviar.',
        ] },
        { t: 'p', text: 'Tus mensajes van a la derecha en color; los de la otra persona, a la izquierda. La conversación se actualiza sola cada pocos segundos y la lista cada 15 segundos. Al abrir una conversación, sus mensajes quedan como leídos.' },

        { t: 'p', text: 'Al abrir una conversación, lo que te habían enviado queda marcado como leído y el contador desaparece, también el del sobre.' },
        { t: 'h2', id: 'heads-up', text: 'Aviso cuando no estás' },
        { t: 'p', text: 'En [Mi cuenta](app:/mi-cuenta), **«Mensajes del equipo»** tiene el interruptor **«Recibir aviso cuando te escriban»**. Con él encendido y tu WhatsApp vinculado, si alguien te escribe y no estás en StockAI, te avisamos por WhatsApp (o por SMS si WhatsApp no está disponible). No se repite mientras ya tengas mensajes de esa persona sin leer o leídos hace menos de 10 minutos.' },
        { t: 'note', tone: 'info', title: 'Lo que no hace', text: 'No hay mensajes de grupo, adjuntos ni borrado de mensajes. Para hablar con un proveedor, usa el envío de órdenes en [Pedidos](/docs/tutorial-compras/pedidos#send).' },
        { t: 'note', tone: 'info', title: 'Detalles que conviene saber', text: 'La lista se actualiza sola cada 15 segundos y el hilo abierto cada 5, así que un mensaje nuevo puede tardar unos segundos en aparecer. No hay «escribiendo…» ni confirmación de lectura. Los usuarios de solo lectura también pueden escribir y recibir mensajes: el límite es la empresa, no el rol.' },
        { t: 'p', text: 'En el celular, la lista y la conversación ocupan la pantalla por turnos; la flecha vuelve a la lista.' },
      ],
    },
  },

  en: {
    // ── Purchasing panel ───────────────────────────────────────────────────
    'tutorial-compras/panel-de-compras': {
      title: 'Purchasing panel, step by step',
      nav: 'Purchasing panel',
      description:
        'The screen where you decide what to buy today: review each recommendation, approve or reject it, adjust quantity and supplier, and save the purchase order in one click.',
      blocks: [
        { t: 'p', text: 'The [Purchasing Panel](app:/compras) is the first item in the sidebar and the screen the app opens on. It combines the demand forecast of the **update in use** with the stock you have on file and leaves you a short list of decisions: what to order today, what can wait until this week, how much and from whom.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: '**Admin** and **analyst** approve, reject, change quantities and suppliers, save orders, create transfers and log arrivals. A **viewer** sees everything, but instead of the buttons reads "Your role cannot generate orders", the supplier is plain text, the quantity cannot be edited and the cart never appears. They do not see **"Create transfer"** either, nor the budget box while no budget is in force.' },
        img('en', 'panel-de-compras-07-solo-lectura', 'Product card seen by a viewer: no Approve or Reject buttons, with the text "Your role cannot generate orders"', 'The same card, seen with the viewer role.'),
        img('en', 'panel-de-compras-01-pantalla', 'Purchasing panel with the greeting, the date, the update in use, the four indicators and the "Urgent — act today" list', 'The top of the panel: greeting, indicators and the first list of decisions.'),

        { t: 'h2', id: 'empty-states', text: 'Before you have data' },
        { t: 'p', text: 'If your company has no trained update yet, the panel shows no figures: it shows **"You don’t have data yet"** with two ways forward.' },
        { t: 'dl', items: [
          ['Upload my sales history', 'Takes you to [My sales](app:/ventas) to load your sales file.'],
          ['Try it with demo data', 'Loads sample sales for 5 products without touching your data.'],
          ['No stock loaded yet', 'Shown when there is a forecast but no product has stock. **"Go to Inventory"** takes you to record it: no stock, no traffic light.'],
        ] },

        { t: 'h2', id: 'header', text: 'The header' },
        { t: 'dl', items: [
          ['Good morning, {name}.', 'The greeting. Next to it, **"You have N pending action(s) today."** counts the lines you have not decided yet.'],
          ['Today is … · Update in use', 'The date and the name of the sales upload the whole screen was computed from.'],
          ['N deliveries to confirm · Confirm', 'Shown when orders are past their expected arrival date. **"Confirm"** opens the arrival form of the first one (the same one as in [Orders](/docs/tutorial-compras/pedidos#receive)).'],
          ['N orders on the way — have they arrived?', 'When none is late but some are open, this link takes you to Orders.'],
          ['Data freshness', 'On the right, the label saying when your stock and sales were last updated.'],
        ] },
        { t: 'p', text: 'If your stock or sales have gone too long without an update, the line **"The signal is out of date"** appears with the days and the **"Update my stock"** and **"Upload this month\'s sales"** links. The **X** hides it in this browser tab only; under the indicators the note "These figures are computed on out-of-date data" stays.' },

        { t: 'h2', id: 'indicators', text: 'The four indicators' },
        { t: 'dl', items: [
          ['Products watched', 'How many products the update in use covers.'],
          ['Risk today', 'Products in **Order now** (with a red dot when there is any).'],
          ['This week', 'Products in **Order soon**.'],
          ['Warehouse value', 'Stock times unit cost. Shows "—" when no product has a cost: the value is unknown, not zero.'],
        ] },
        { t: 'p', text: 'If some products have no stock on file, a line below says how many are left out ("{n} of {total} are not counted") with the **"Record the stock for these products →"** link. If none is counted, Risk today and This week show "—" instead of 0.' },

        { t: 'h2', id: 'summary', text: 'Executive summary of the day' },
        { t: 'p', text: 'A paragraph that tells the situation in words. Your company’s AI assistant writes it; if it does not answer in time (11 seconds) or no assistant is configured, you see a rule-based version built from the same figures. The refresh button in the box asks again and the link opens the [AI assistant](app:/asistente).' },

        { t: 'h2', id: 'advice', text: 'Advice for today' },
        { t: 'p', text: 'Below the summary, **“Advice for today”** gathers up to seven notes on what your data says besides the products to order: a sales or stock sync that is failing, a forecast behind your database, sales or stock that are not being updated, uncounted products, a late order carrying a product at risk, a supplier that got slower, where the overstock money sits, demand rising or falling across several products, an upcoming peak, accuracy getting worse or customer commitments at risk. Each one leads to the screen where it is fixed.' },
        { t: 'p', text: 'Rules decide what is said; the AI model, if there is one, only words it, and every figure is checked against your data. The tag says which: **“Written by AI, figures checked”** or **“Rule-based version”** (without AI, or when the AI quoted a figure that could not be checked). What the Panel already shows above is not repeated: “What matters today is already above on this screen.” The same advice reaches you in the [8:00 alert](/docs/tutorial-administracion/alertas-diarias).' },
        { t: 'h2', id: 'transfers', text: 'Transfers before purchases' },
        { t: 'p', text: 'If you have two or more warehouses and another warehouse holds surplus of a product, **"N can be solved by moving stock, no purchase needed"** appears before the purchases. Each line says how much to move, from where to where, and how much coverage the source warehouse keeps. Three are shown and **"Show N more"** opens the rest.' },
        { t: 'steps', items: [
          'Read the line: "Move 40 from North Warehouse to Central Warehouse — North Warehouse keeps 12 days of coverage".',
          'Click **"Create transfer"**.',
          'The line changes to **"In transit"**: the stock has left the source warehouse and counts as on the way for the destination.',
          'When it arrives, log it in [Orders](/docs/tutorial-compras/pedidos#transfers), **"Transfers"** tab.',
        ] },

        { t: 'h2', id: 'budget', text: 'Purchase budget' },
        { t: 'p', text: 'The **"Purchase budget"** box caps what gets ordered in a period and tells you what to order first when the recommendations cost more than what is left. With no budget in force it says "No budget is in force…" (a viewer does not see the box in that case). It is a guide only: **it creates no orders and changes no recommended quantity**.' },
        img('en', 'panel-de-compras-05-presupuesto', '"New budget" form with period, amount, scope, parent budget, note, hard cap and budget active', 'The form of a new budget, opened with "New budget".'),
        { t: 'dl', items: [
          ['New budget / Edit', 'Open the form. Edit creates a new revision of the same budget.'],
          ['Budget', 'Picker to choose which one to look at when there are several.'],
          ['Period', '**Month**, **Quarter** or **Custom range**. With month or quarter, **"Any day in the period"** is enough; with a custom range you pick **From** and **To**.'],
          ['Amount', 'The cap, in your company’s currency.'],
          ['Applies to', '**Whole company**, a **Warehouse**, a **Supplier**, a **Category** (text) or a **Cost center** (including the ones below it). A user limited to some warehouses can only create warehouse budgets.'],
          ['Inside another budget', 'Shown when another budget already exists. Nests this one under it: the one above can limit it ("The budget above it limits this one to …").'],
          ['Note', 'Free text.'],
          ['Hard cap', 'An order that exceeds what is left **is refused** unless an administrator overrides it with a reason. Unticked, the order goes through and is recorded.'],
          ['Budget active', 'Only when editing: untick it to pause the budget without deleting it.'],
        ] },
        { t: 'p', text: 'With a budget in force you see "X left of Y", the days left in the period, a usage bar, **Received** and **On its way**, the projected close and the plan sentence: "Everything recommended fits…" or "What is left funds N lines in full and M in part…; K are deferred". **"Show N lines"** lists every product with its status. Each card carries the same mark: **Funded within budget**, **Partly funded: budget**, **Deferred: budget** or **Cost unknown**.' },

        { t: 'h2', id: 'constrained-plan', text: 'Constrained plan' },
        { t: 'p', text: 'The cards recommend one quantity per product and only know its minimum per order. **“Constrained plan”** fits all the recommendations together to everything else you have to meet: your budget, minimums and whole cases, [price breaks](/docs/tutorial-compras/proveedores#price-breaks), each supplier\'s minimum order, their containers and the shipments you can share (bringing forward products of the same supplier that would need ordering soon). It does not change the Panel or create orders.' },
        { t: 'steps', items: [
          'Press **“Compute plan”** (then **“Recompute”**).',
          'Read the table: **Product**, **Supplier**, **Panel** (what the cards say), **Plan** (the fitted quantity), **Amount** and **Why** (Minimum per order, Whole cases, Price break, Supplier\'s minimum order, Container space already paid for, Shared shipment, Budget…). A product brought forward says “Brought forward: you would have ordered it in N days”.',
          'At the top, which constraint bound and what each cost (for example “Budget: N products stayed PEDIR_YA…” or “Price breaks: you save …”) and the **Plan total**. The notes say what could not be applied, such as products with no cost that cannot be measured against the budget.',
          'If it works for you, **“Use these quantities in the cart”** puts the plan\'s quantities on the lines already in the cart (analyst or administrator).',
        ] },
        { t: 'p', text: 'The data it uses is entered where it already lives: the minimum order in amount or units and the container capacity and cost on the [supplier](/docs/tutorial-compras/proveedores) record; units per case, volume and weight on the product, in [Inventory](/docs/tutorial-inventario/inventario). If there is nothing to order today it says “Nothing to order today.”; if it cannot tell because stock is missing, it says so and how many products have no stock on record.' },
        { t: 'h2', id: 'cards', text: 'The cards: "Urgent — act today" and "This week"' },
        { t: 'p', text: '**"Urgent — act today"** lists the products in Order now and **"This week"** those in Order soon; the number next to the title counts the ones you did not reject. Each card is one decision.' },
        img('en', 'panel-de-compras-02-por-que', 'Product card with the "Why?" breakdown open: coverage, daily demand, lead time, safety, cost, minimum order, stock and when to order', 'A card with "Why?" open.'),
        { t: 'dl', items: [
          ['Name, coloured dot and code', 'The product and its traffic-light signal.'],
          ['Reason', '"You have 3 days of stock left — supplier takes 10 days", or the coverage and "order this week".'],
          ['Order first / At risk if you wait', 'The line with the most money at risk carries **"Order first"**; the amount is at sale price or, when there is none, at cost. With neither it says "Value unknown".'],
          ['What is already on the way', 'If the product has open orders or transfers, the card subtracts them and says so.'],
          ['Supplier:', 'Drop-down to send the line to another supplier (or **"No supplier"**). Changing it marks the line as modified.'],
          ['Email or WhatsApp missing · Complete', 'The supplier has no way to receive the order. **"Complete"** opens its record in [Suppliers](/docs/tutorial-compras/proveedores).'],
          ['Taking X d (usually Y)', 'The supplier has been delivering slower than its own history.'],
          ['Why? / Hide details', 'Opens the breakdown: the sentence that explains the recommendation, **Current coverage**, **Forecasted daily demand**, **Supplier lead time**, **Safety against running out**, **Unit cost**, **MOQ** (minimum order), **Current stock** and **When to order** (reorder point). Values nobody configured carry the **"estimated"** tag, and below you read how far the lead-time learning for that supplier has got.'],
          ['Order: N units ≈ amount', 'The suggested quantity. Click the underlined number, type another and press Enter: the line becomes modified and goes into the cart.'],
          ['Approve', 'Puts the line in the cart; the card shows **"Approved"** and **"Undo"** (which takes it out of the cart without counting as a rejection).'],
          ['Reject', 'Takes it off the list (it fades) and, when you save the order, records that you did not follow the recommendation. **"Restore"** brings it back.'],
          ['Covered by what is already on the way / Enough stock for now', 'Shown instead of the buttons when the suggested quantity is 0.'],
          ['Ordered on OC-000123', 'The line is already on an order: it cannot be ordered again from here and counts as on the way until you log the arrival.'],
        ] },
        { t: 'p', text: 'If some product uses values we estimated, under the cards you read "N products use values we estimated" with the **"What to configure first"** link. If you reject everything, or there is nothing to order, you see "No pending actions" (or, with old data or nothing counted, a sentence saying we cannot confirm it).' },

        { t: 'h2', id: 'cart', text: 'The cart and the purchase order' },
        { t: 'p', text: 'Once you approve the first line, a fixed bar appears at the bottom: the cart.' },
        img('en', 'panel-de-compras-03-carrito', 'Cart bar with two approved products, the total, the protected margin, Clear, Deliver to and Download purchase order', 'The cart with two approved products, fixed at the bottom of the screen.'),
        { t: 'dl', items: [
          ['N product(s) approved', 'With each product and its quantity below, and the **Total**. Lines with no cost are left out of the total and counted separately ("N with no cost on file, left out of the total").'],
          ['This order protects … in sales with … in margin', 'Only from the lines with a sale price and a cost; it says so when prices are missing.'],
          ['Clear', 'Turns every approved line back into pending.'],
          ['Deliver to', 'Only with two or more warehouses: the warehouse that receives the order.'],
          ['Cost center', 'Only if your company has active cost centers: which one the spend is charged to.'],
          ['Download purchase order', 'Saves the order and downloads the CSV file (SKU, Product, Quantity, Supplier, Estimated Value).'],
        ] },
        { t: 'h3', id: 'cart-panels', text: 'The panels above the cart' },
        { t: 'dl', items: [
          ['Budget warning', 'When the order goes over what is left of a budget. With a normal budget you can still order and type a **Reason (optional)**. With a **hard cap** only an administrator can pass it, and the **Reason for going over the cap (required)** is recorded; everyone else reads "Only an administrator can approve this order".'],
          ['Worth increasing the quantity', 'When a supplier has [price breaks](/docs/tutorial-compras/proveedores#price-breaks) and ordering more pays for the cost of holding the extra: it shows the net saving, the holding cost, the extra cash out and the extra days of coverage. **"Increase quantity"** changes the line’s quantity **and** unit price. When a break is not worth it, a note says why (it would leave you overstocked, the saving is too small…).'],
          ['Cash — accounts payable', 'What falls due this week, what is overdue and what is due over the next 30 days, from your suppliers’ payment terms. Type your **Cash available:** and press Enter: you see **"The recommended purchase fits"** or **"does NOT fit"**, with what is already committed, this purchase and how much you would be short. StockAI does not store your balance: you type it each time.'],
        ] },
        { t: 'h3', id: 'save-order', text: 'Save and send the order' },
        { t: 'steps', items: [
          'Review the cards; adjust quantity or supplier where needed.',
          'Click **"Approve"** on what you will order and **"Reject"** on what you will not.',
          'If they appear, choose **"Deliver to"** and **"Cost center"**.',
          'Click **"Download purchase order"**. The button reads "Saving the order…" and ignores a second click.',
          'You see the notice **"Order OC-000123 saved"** with the **"View orders"** link. The ordered lines show "Ordered on OC-000123".',
          'Below, the **"Purchase order generated"** box shows which products go to each supplier.',
          'Keep **"Ask the supplier to confirm"** ticked if you want each supplier to get a link to confirm quantities and dates (the box remembers your choice).',
          'Click **"Send to suppliers now"**, or **"Go to Orders"** to do it later. When it finishes it lists who it went to (email, WhatsApp) and who it did not, and why.',
        ] },
        img('en', 'panel-de-compras-06-orden-generada', '"Purchase order generated" box with the per-supplier summary, the "Ask the supplier to confirm" box and the "Send to suppliers now" button', 'Just saved: the order can be sent without leaving the panel.'),
        { t: 'p', text: 'In the same box, **"Send to my WhatsApp"**, **"Open in WhatsApp"** and **"Copy message"** give you the order text to forward to the supplier yourself. If the order needs [approval](/docs/tutorial-compras/aprobaciones), instead of sending you see "This order needs approval before it is sent to the supplier" and the **"Request approval"** button.' },
        { t: 'note', tone: 'info', title: 'One cart, one order', text: 'If the connection drops and you click again with the same cart, no second order is created: you see "This order was already saved; no second one was created.". If the file downloaded but the order was not saved, the notice **"File downloaded, order not saved"** asks you to generate it again.' },

        { t: 'h2', id: 'more-analysis', text: 'More analysis' },
        { t: 'p', text: 'Below the cart, the folded **"More analysis"** box says how many sections it holds and which. Click it to open it (it stays open in this tab).' },
        img('en', 'panel-de-compras-04-mas-analisis', '"More analysis" open with "Suggested purchases and transfers" and the suggested orders by warehouse with "Convert to PO"', 'More analysis, open.'),
        { t: 'dl', items: [
          ['Suggested purchases and transfers', 'The optimizer’s plan: what to buy and what to move at the lowest total cost over your planning horizon. Its quantities can differ from the cards (the cards answer "order it today"; the plan covers from when each order arrives until the end). Lines marked "same as the Panel" use the same quantity. **"Convert to PO"** saves that line as a purchase order at once. If the optimizer did not finish, a notice says the plan is approximate and ignores transfers.'],
          ['Get ahead — upcoming demand peaks', 'Peaks the forecast sees before the signal turns red, with the date and "Order before …".'],
          ['Demand changes', 'Products whose actual sales run above or below the forecast, as a percentage.'],
          ['System recommendations', 'Up to 8 sentences with a **Suggested action** (pause the next order, review the safety buffer…), without repeating the cards.'],
          ['Capital opportunities', 'How much you hold in products with excessive coverage, and the top three.'],
        ] },
        { t: 'p', text: 'If the optimizer left products out because they have no stock on file, **"N product(s) still need counting"** appears with the list. At the bottom, **"Last updated"** says how long ago the screen was loaded and **"Refresh data"** recomputes it.' },

        { t: 'h2', id: 'phone', text: 'On a phone' },
        { t: 'p', text: 'On narrow screens the panel becomes a list of cards with the same decisions, the same cart (in a bottom sheet) and the same panels; the data and what you save are identical.' },
        { t: 'p', text: 'Go on to [Orders](/docs/tutorial-compras/pedidos) to send, receive and pay the orders. The colour rule is in [The traffic light](/docs/conceptos/semaforo).' },
      ],
    },

    // ── Orders ─────────────────────────────────────────────────────────────
    'tutorial-compras/pedidos': {
      title: 'Orders, step by step',
      nav: 'Orders',
      description:
        'All your purchase orders in one table: send them, log what arrived, mark them paid, cancel them, export them to your ERP or create one by hand.',
      blocks: [
        { t: 'p', text: '[Orders](app:/pedidos), in the sidebar, keeps every order you generated in the purchasing panel, created by hand or imported. It is where you log the arrival of goods: that updates stock and teaches StockAI each supplier’s real lead time.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: '**Admin** and **analyst** do everything. A **viewer** sees the orders and can open **"Export to ERP"** to look (without the ERP number field). They do not see **"New order"** or **"Import orders"**, and "More actions" shows no undo, pay or cancel. They do see **"Log arrival"**, **"Send order"** and the WhatsApp buttons, but using them the server refuses with "Your role cannot do this…" and nothing changes.' },
        img('en', 'pedidos-08-solo-lectura', '"Log order arrival" dialog with the red notice "Your role cannot do this. Ask an administrator at your company to do it, or to change your role."', 'What a viewer sees when trying to log an arrival: nothing is saved.'),
        img('en', 'pedidos-01-lista', 'Orders screen with the Import orders, Export to ERP and New order buttons, the payment filter and the orders table', 'Orders with the orders table.'),

        { t: 'h2', id: 'top', text: 'The top of the screen' },
        { t: 'dl', items: [
          ['N awaiting reception', 'How many orders are still waiting for goods (On the way, Partial or Did not arrive).'],
          ['Import orders', 'Creates orders from a CSV or Excel file. See [Import orders](#import).'],
          ['Export to ERP', 'Downloads orders in your ERP’s layout and records their number. See [Export to ERP](#erp).'],
          ['New order', 'Creates an order by hand. See [New manual order](#manual).'],
          ['Purchase orders / Transfers', 'Tabs that only appear with two or more warehouses.'],
          ['Payment: All · Unpaid · Paid · Cancelled', 'Filters the table. If none matches: "No order matches this filter.".'],
        ] },
        { t: 'p', text: 'With no orders you see **"No orders generated yet"** and the **"Go to the Purchasing Panel"** button. At the bottom, "Showing N of M" and **"Show more"** load orders 50 at a time.' },

        { t: 'h2', id: 'table', text: 'The columns' },
        { t: 'dl', items: [
          ['Order', 'The number, OC-000123.'],
          ['Date & time', 'When it was saved.'],
          ['Products in order', 'How many lines it carries.'],
          ['Urgent / Upcoming', 'How many lines were in Order now and in Order soon when ordered.'],
          ['Total units / Total value', 'Sum of units and value. "—" when no line has a cost; it warns when lines in another currency have no rate.'],
          ['Reception', 'The status and every action for the order.'],
        ] },
        { t: 'h3', id: 'states', text: 'The states of an order' },
        { t: 'dl', items: [
          ['On the way', 'Nothing has arrived yet. The units count as on the way in the traffic light.'],
          ['Partial', 'Part arrived; the rest is still on the way.'],
          ['Received', 'Everything arrived.'],
          ['Did not arrive', 'You saved the reception with every quantity at 0.'],
          ['Cancelled', 'You cancelled it: it stops counting as on the way and leaves the overdue receptions and the payments calendar.'],
          ['Arrival to confirm · Late N d', 'Extra marks when the expected arrival date (from the supplier’s lead time) has passed; the button changes to **"Confirm arrival"**.'],
          ['Needs approval / Pending approval / Approval rejected / Center or chain missing', 'Only if your company uses [approvals](/docs/tutorial-compras/aprobaciones).'],
          ['Paid', 'You marked it as paid.'],
          ['Waiting for supplier / Confirmed / Change proposed / Declined', 'The supplier’s answer to the confirmation link. Click the mark to see it.'],
        ] },

        { t: 'h2', id: 'send', text: 'Send an order to the supplier' },
        { t: 'steps', items: [
          'In the row, click **"Send order"**.',
          'The **"Send this order to your suppliers?"** dialog says who it will go to and who will be skipped for having no email or WhatsApp.',
          'Keep or untick **"Ask the supplier to confirm"**: each supplier gets a secure link to confirm quantities and dates, with no account needed.',
          'Click **"Send"**. The row then reads "Order sent", "Partially sent — check skipped suppliers" or "Could not send — no supplier has contact info on file", and who got the confirmation link.',
        ] },
        img('en', 'pedidos-04-enviar', '"Send this order to your suppliers?" dialog with the list of suppliers and the "Ask the supplier to confirm" box', 'The confirmation before sending.'),
        { t: 'p', text: 'If the order needs approval, **"Request approval"** appears instead of "Send order" (and then "Waiting for approval"). When the chain is unresolved, you pick the **Cost center** and click **"Assign"**.' },

        { t: 'h2', id: 'receive', text: 'Log the arrival' },
        { t: 'steps', items: [
          'Click **"Log arrival"** (or **"Confirm arrival"** if it is late).',
          'The **"Log order arrival"** dialog lists each product with **Supplier**, **Ordered**, **Received before** and **Arriving now**, prefilled with what is still missing.',
          'If everything arrived, click **"Everything arrived"**.',
          'If part arrived, correct **Arriving now** on each line and click **"Save quantities"**. The order becomes **Partial** and you can log the rest later: arrivals add up.',
        ] },
        img('en', 'pedidos-03-recibir', '"Log order arrival" dialog with the products table and the "Save quantities" and "Everything arrived" buttons', 'The arrival form.'),
        { t: 'p', text: 'Stock goes up in the order’s destination warehouse. When the order becomes **Received**, StockAI records how long the supplier took; with enough deliveries that learned time replaces the configured one (see [Learned lead time](/docs/conceptos/tiempo-de-entrega-aprendido)).' },

        { t: 'h2', id: 'more-actions', text: 'More actions' },
        { t: 'p', text: 'Next to the everyday actions, **"More actions"** opens the rest. Only those that make sense for that order’s state appear.' },
        img('en', 'pedidos-02-mas-acciones', 'Order row with "More actions" open: Send to my WhatsApp, Open in WhatsApp, Copy message, Mark as paid and Cancel order', '"More actions" open on an order.'),
        { t: 'dl', items: [
          ['Send to my WhatsApp', 'Sends the order to your own WhatsApp so you can forward it. With no linked number: "No number on file — use copy or open WhatsApp".'],
          ['Open in WhatsApp', 'Opens WhatsApp with the order text ready.'],
          ['Copy message', 'Copies the text to the clipboard ("Copied").'],
          ['Undo reception', 'On Received or Partial orders. The units come back out of your warehouse and what that arrival taught about the lead time is removed. If some were already sold, it is refused and tells you which product and warehouse is short.'],
          ['Undo send', 'On sent orders still On the way and unpaid. It only corrects the record: the email or WhatsApp that went out cannot be recalled. The order leaves the payments calendar.'],
          ['Mark as paid / Unmark paid', 'Only on sent orders. Paid, it leaves the panel’s cash calendar; unmarking puts it back on its original due date.'],
          ['Cancel order', 'On orders On the way or Did not arrive, unpaid. Asks for confirmation. StockAI **does not write to the supplier**: if you already sent it, tell them yourself.'],
          ['Reopen order', 'On a cancelled order: it counts as on the way again, exactly as before.'],
        ] },
        { t: 'note', tone: 'warn', title: 'What cannot be undone', text: 'A message already sent to the supplier cannot be recalled. A paid order cannot be marked as not sent or cancelled until you unmark the payment.' },

        { t: 'note', tone: 'warn', title: 'A saved order is not deleted', text: 'There is no "delete order". If you created one by mistake, cancel it: it stops counting as on the way and the record of what happened stays.' },
        { t: 'h2', id: 'confirmations', text: 'The supplier’s answer' },
        { t: 'p', text: 'If you sent with **"Ask the supplier to confirm"**, the row shows a mark with their answer. Clicking it opens **"Supplier confirmation"**, line by line: promised date, proposed quantity, the supplier’s note, or "The supplier cannot supply this line".' },
        { t: 'dl', items: [
          ['Accept change', 'The promised date replaces the arrival StockAI estimated for that line. It is recorded under your name and cannot be undone.'],
          ['Let them answer again', 'Reopens the link of a supplier who already answered.'],
          ['Revoke link', 'The supplier can no longer open it; their answers are kept. To give them a new one, send the order again.'],
        ] },
        { t: 'p', text: 'What the supplier sees is in [Supplier portal](/docs/tutorial-acceso-y-portales/portal-del-proveedor).' },

        { t: 'h2', id: 'manual', text: 'New manual order' },
        { t: 'p', text: 'To order something that did not come from the forecast. You need at least one registered supplier; if there is none, the dialog says so.' },
        img('en', 'pedidos-05-nueva-orden', '"New purchase order" dialog with supplier, products, quantity and unit cost', 'A manual order half filled in.'),
        { t: 'steps', items: [
          'Click **"New order"**.',
          'Pick the **Supplier** (if you only have one, it is already picked).',
          'With several warehouses, pick the **Destination warehouse**.',
          'On each line type the **Product** (code), the **Quantity** (above 0) and, optionally, the **Unit cost** and the **Currency** (when your company handles others).',
          'Click **"Add product"** for another line; the bin icon removes one.',
          'Click **"Create order"**. The order appears in the table with the next OC number.',
        ] },
        { t: 'p', text: 'If a quantity is 0 or negative, or a cost is negative, you read "Check the quantities and costs…" and the button stays disabled.' },

        { t: 'h2', id: 'import', text: 'Import orders' },
        { t: 'p', text: '**"Import orders"** opens **"Import purchase orders from a file"**. Supplier, product and quantity are required, and both must already exist in StockAI.' },
        img('en', 'pedidos-07-importar', '"Import purchase orders from a file" dialog with the templates, the columns table and the button to choose a file', 'The import dialog before choosing a file.'),
        { t: 'steps', items: [
          'Download the **CSV template** or the **Excel template** if you have no file of your own. The **"Which columns the file carries"** table explains each one (`order_ref`, `supplier`, `sku`, `qty`, `unit_cost`, `warehouse`), which are required, and shows an example. If your file uses other headers, you map them in the next step.',
          'Click **"Choose file"**.',
          'Check **"How we read your columns"** and fix any that is wrong (or set it to **"Do not import"**).',
          'Read the preview: "Orders that would be created", rows added together, rejected rows and why. Nothing is saved yet.',
          'Click **"Create orders (N)"**.',
        ] },
        { t: 'p', text: 'Rows with the same reference, supplier and warehouse form one order; with no reference, one order per supplier. Your file\'s reference (the number your ERP gave it, for example "OC-2026-118") is kept with the order: it shows under StockAI\'s number in the list and can be searched. Importing the same file twice does not duplicate orders.' },

        { t: 'h2', id: 'erp', text: 'Export to ERP' },
        img('en', 'pedidos-06-erp', '"Export orders to your ERP" dialog with the file format, the orders to pick and the "ERP number" field', 'The ERP dialog.'),
        { t: 'steps', items: [
          'Click **"Export to ERP"**.',
          'Pick the **File format**. Those marked "unverified" were written from the vendor documentation: try a single order first.',
          'Tick the orders to take. Each shows its suppliers, lines and arrival date, and warns **"Supplier has no ERP code"** or **"Mixed currencies"**.',
          'Click **"Download (N)"** and import the file into your ERP.',
          'When the ERP gives it a number, type it in **"ERP number"** and click **"Save"**: the order leaves this list and nobody keys it in twice.',
        ] },
        { t: 'p', text: 'Each supplier’s ERP code is set on its record ([Suppliers](/docs/tutorial-compras/proveedores#form)). With the list empty: "No approved orders are waiting for your ERP to confirm them.".' },

        { t: 'h2', id: 'approvals-inbox', text: 'Orders to approve and delegation' },
        { t: 'p', text: 'If you are an approver and orders are waiting for you, **"Orders to approve"** appears at the very top with **"Approve"** and **"Reject"** (which asks for a reason). Below it, **"Delegate my approvals"** lets someone else approve for you for a few days. All of it is explained in [Approvals](/docs/tutorial-compras/aprobaciones#inbox).' },

        { t: 'h2', id: 'transfers', text: 'The Transfers tab' },
        { t: 'p', text: 'With two or more warehouses, the **"Transfers"** tab lists moves between warehouses with their status and actions:' },
        { t: 'dl', items: [
          ['Awaiting approval', 'It crosses two legal entities: it waits for an administrator, who **Approves** it (stock leaves the source) or **Rejects** it (nothing moves). It can still be cancelled.'],
          ['In transit', 'It left the source. **"Everything arrived"** or **"Record quantities"** log the arrival; **"Cancel transfer"** puts the stock back in the source.'],
          ['Partial', 'Part arrived; arrivals add up. **"Close with loss"** records what did not arrive as shrinkage.'],
          ['Received', 'Everything arrived. An administrator can **"Reverse"** a received or partial one with a **Reason (required)**: everything goes back to the source, unless part has already left the destination.'],
          ['Cancelled / Rejected / Reversed / Closed with loss', 'Final states.'],
        ] },
        { t: 'p', text: 'See [Warehouses and transfers](/docs/tutorial-inventario/inventario#warehouses).' },
        { t: 'p', text: 'On a phone, Orders is a list of cards: tap an order and its actions open in a bottom sheet.' },
      ],
    },

    // ── Approvals ──────────────────────────────────────────────────────────
    'tutorial-compras/aprobaciones': {
      title: 'Order approvals, step by step',
      nav: 'Approvals',
      description:
        'Decide which purchase orders need approval before they go to the supplier, who can approve them and, when needed, multi-level chains by cost center.',
      blocks: [
        { t: 'p', text: 'The [Approvals](app:/aprobaciones) screen opens from [Settings](app:/configuracion). Until it has rules or chains, no order needs approval and everything works as usual.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Only an **admin** sets up approvals; any other role reads "Only administrators set up approvals.". Approving or rejecting orders is done by the people the admin picks, on the Orders screen.' },
        img('en', 'aprobaciones-01-pantalla', 'Approvals screen with "Who can approve", "Rules", "Cost centers" and "Approval chains"', 'Approvals, top to bottom.'),

        { t: 'h2', id: 'approvers', text: 'Who can approve' },
        { t: 'p', text: 'The list shows your company’s active admins and analysts. Tick each person who may approve; it saves at once. Whoever requests an order does not approve it, except below the rule’s self-approval limit.' },

        { t: 'h2', id: 'rules', text: 'Rules' },
        { t: 'p', text: 'A rule says: "orders of this value or more need approval". The line under the title says whether approvals are on or no order needs one.' },
        img('en', 'aprobaciones-02-regla', '"Add a rule" form with the value, the self-approval limit, the warehouse and the supplier', 'A new rule about to be added.'),
        { t: 'steps', items: [
          'In **"Value from which approval is needed"** type the amount (above 0).',
          'Optional: **"Self-approval limit"**. Below that value, whoever requests the order may approve it themselves. It must be above the rule’s value; otherwise it says so in red.',
          'Optional: **"Only for warehouse"** (if you have more than one) and **"Only for supplier"**. "Any" means no limit.',
          'Click **"Add rule"**.',
        ] },
        { t: 'dl', items: [
          ['Orders of X or more', 'Each rule, with its scope (warehouse, supplier or "Any") and its self-approval limit.'],
          ['Pause / Resume', 'Switches the rule off for a while without losing it. A paused rule is greyed out.'],
          ['Delete rule', 'Asks for confirmation. Orders that depended on it stop needing approval.'],
        ] },

        { t: 'h2', id: 'cost-centers', text: 'Cost centers' },
        { t: 'p', text: 'The places money is spent from (a branch, a department). An order is charged to one when it is created (the panel’s cart shows **"Cost center"**) and a budget can be set on one.' },
        { t: 'steps', items: [
          'Under **"Add a cost center"** type the **Code** and the **Name**.',
          'In **"Inside"** pick its parent center, or "None (top level)".',
          'Click **"Add center"**. It appears in the tree, indented under its parent.',
        ] },
        { t: 'p', text: 'A center is never deleted: **"Pause"** takes it out of the pickers and **"Resume"** brings it back, because old orders keep pointing at it.' },

        { t: 'h2', id: 'chains', text: 'Approval chains' },
        { t: 'p', text: 'For companies that need more than one level: from an amount up, an order needs one or more levels of approval, in order. Whoever asked for the order never approves a level, and nobody approves two levels of the same order.' },
        img('en', 'aprobaciones-03-cadena', '"Add a chain" form with name, cost center, a band with its amount and two levels', 'A two-level chain being edited.'),
        { t: 'steps', items: [
          'Click **"Add a chain"** and type the **Chain name**.',
          'In **"Cost center"** pick the center it covers (and the ones below it), or leave "Default (every other order)". It cannot be changed later.',
          'In **"Band 1"**, type **"From this amount"**.',
          'On each **Level**, pick **Who approves**: "Analyst role (or above)", "Admin role" or "Named people" (tick the people).',
          'Use **"Add level"** / **"Remove level"** and **"Add band"** / **"Remove band"** for larger amounts with more levels.',
          'Click **"Save chain"**.',
        ] },
        { t: 'p', text: 'Each saved chain shows its scope, its bands ("From X") and its levels; **"Edit chain"** changes it and **"Pause"** switches it off.' },
        { t: 'note', tone: 'warn', title: 'No default chain', text: 'If there are active chains but no default one, orders with no cost center (or with a center no chain covers) cannot be sent until you add a default chain or give them a center. The screen warns about it in red.' },

        { t: 'h2', id: 'inbox', text: 'Approve and reject orders' },
        { t: 'p', text: 'Decisions are not made here but in [Orders](app:/pedidos), in the **"Orders to approve"** box, which only an approver sees when something is pending. Notifications and emails take you straight to it.' },
        { t: 'steps', items: [
          'Read the order: number, amount, "Requested by …", suppliers, warehouse, number of products and, with chains, "Level N of M".',
          'Click **"Approve"**. If it was the last level, the order can now be sent.',
          'Or click **"Reject"**, type the **Reason for rejecting (required)** (at least 3 characters) and click **"Reject the order"**.',
        ] },
        { t: 'p', text: 'If it is your own request above what you can approve yourself, you read that somebody else has to decide it. Whoever asked for the order sees it in Orders with the "Pending approval" mark, and the **"Request approval"** button becomes "Waiting for approval". Approvers can also decide from a link: see [Approve by link](/docs/tutorial-acceso-y-portales/aprobar-por-enlace).' },

        { t: 'h2', id: 'delegation', text: 'Delegate my approvals' },
        { t: 'p', text: 'In Orders, under the inbox, **"Delegate my approvals"** lets someone else approve or reject what you could while you are away.' },
        { t: 'steps', items: [
          'Click **"Delegate approvals"**.',
          'Pick **"Who stands in for you"**, **"From"** and **"Until (included)"**, and optionally a **Note (optional)**.',
          'Click **"Save delegation"**. You see "{person} covers for you from … to …" and it ends by itself on the last day.',
          'To end it sooner, click **"Revoke"** and confirm.',
        ] },
        { t: 'p', text: 'Your substitute decides only in your warehouses and within your limits; decisions are recorded in both names.' },
      ],
    },

    // ── Suppliers ──────────────────────────────────────────────────────────
    'tutorial-compras/proveedores': {
      title: 'Suppliers, step by step',
      nav: 'Suppliers',
      description:
        'Register who you buy from: contact details to send them orders, lead time, payment terms and price breaks. StockAI learns their real lead time from your receptions.',
      blocks: [
        { t: 'p', text: '[Suppliers](app:/proveedores), in the sidebar, is the list of who sells to you. Registering a supplier turns a stock alert into an order that can be sent, and is what lets you measure them in the [Scorecard](/docs/tutorial-compras/scorecard).' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: '**Admin** and **analyst** create, edit and delete suppliers and price breaks. A **viewer** browses the list and the Scorecard: they see neither **"Import suppliers"**, **"Add supplier"**, the pencil nor the bin.' },
        img('en', 'proveedores-01-lista', 'Suppliers screen with Import suppliers, Scorecard, Add supplier, the search box and the table', 'The supplier list.'),

        { t: 'h2', id: 'top', text: 'The top of the screen' },
        { t: 'dl', items: [
          ['Import suppliers', 'Loads your list from CSV or Excel. See [Import suppliers](#import).'],
          ['Scorecard', 'Opens the [Supplier scorecard](/docs/tutorial-compras/scorecard).'],
          ['Add supplier', 'Opens the empty form.'],
          ['Search by name, phone or email', 'Filters the list as you type; the **X** clears the search. On the right, how many suppliers match.'],
        ] },
        { t: 'p', text: 'With no suppliers you see **"You have no suppliers registered yet"** and **"Add first supplier"**. If the search finds nothing: "No supplier matches" and **"Clear search"**. The list is paged 50 at a time.' },

        { t: 'h2', id: 'table', text: 'The columns' },
        { t: 'dl', items: [
          ['Name', 'With marks when needed: **"Email or WhatsApp missing"** (click to complete the record) or **"Takes N d (usually M)"** when it has been delivering slower than its history.'],
          ['Lead time', 'Days from the order to the arrival.'],
          ['How much it slips', 'The variability, ±days.'],
          ['Learning', 'How far StockAI has got: "No deliveries from this supplier recorded yet…", "N of M deliveries recorded…", "Learned from N deliveries: X days on average…" (with how many arrive within how many days), or that every delivery arrived the same day and says nothing.'],
          ['Payment terms', 'Those on its record.'],
          ['Contact', 'Email (a link to write), phone and WhatsApp.'],
          ['Actions', 'The tag icon opens the **Price breaks**; the pencil **edits**; the bin **deletes**.'],
        ] },

        { t: 'h2', id: 'form', text: 'Create or edit a supplier' },
        img('en', 'proveedores-02-formulario', '"New supplier" form with name, email, phone, WhatsApp, payment terms, ERP code, lead time, variability, order frequency and notes', 'The form of a new supplier.'),
        { t: 'steps', items: [
          'Click **"Add supplier"** (or a row’s pencil to edit).',
          'Type the **Name**, the only required field. Write it as it appears on your products: it is compared ignoring case.',
          'Fill in the other fields you know (below, what each one does).',
          'Click **"Create supplier"** (or **"Update"**). **"Cancel"** closes without saving.',
        ] },
        { t: 'dl', items: [
          ['Email (to send PO)', 'Where purchase orders and the confirmation link go.'],
          ['Phone / WhatsApp', 'With WhatsApp, orders can go out that way too. With neither email nor WhatsApp, sending skips this supplier.'],
          ['Payment terms', 'Contado, 15 días, 30 días, 60 días, 90 días or Otro (cash, 15, 30, 60, 90 days or other). They feed the cash panel of the purchasing panel.'],
          ['ERP code', 'The number your ERP knows the supplier by; it goes into the [Export to ERP](/docs/tutorial-compras/pedidos#erp) files.'],
          ['Lead time (days)', 'Applies to every product of theirs that has no lead time of its own. Left empty we assume 15 days, but it is not recorded as "declared" by the supplier.'],
          ['Variability (days)', 'How much it can vary: if it says 15 but sometimes arrives in 18, put 3. It starts at 3. More variability, more [safety stock](/docs/conceptos/stock-de-seguridad).'],
          ['Order frequency (days)', 'How often you order from them. Weekly, put 7. It makes the suggested quantity last until your next order. Empty: no fixed cadence.'],
          ['Notes', 'Special conditions, contact, remarks.'],
          ['Minimum order and shipping', 'Optional: **Minimum order (amount)**, **Minimum order (units)**, **Capacity per shipment (m³)** and **(kg)** and **Cost per shipment** (what each container or truck costs). Used by the Purchasing Panel\'s [constrained plan](/docs/tutorial-compras/panel-de-compras#constrained-plan); leave them empty if they do not apply.'],
        ] },
        { t: 'note', tone: 'info', title: 'Imported the wrong list?', text: '**"Deactivate all suppliers"** (administrators only, typing your company\'s name to confirm) takes them out of the list and of new orders without deleting them: your orders and their history stay intact. It can be **Undone** once from this screen.' },
        { t: 'note', tone: 'warn', title: 'Deleting a supplier', text: 'The bin asks for confirmation ("This action is irreversible."). The supplier disappears from the list and the pickers, and its name stays reserved: creating another one with the same name is refused.' },

        { t: 'h3', id: 'payment-terms', text: 'How payment terms are read' },
        { t: 'p', text: 'The cash calendar interprets the text: "contado", "contra entrega", "anticipo", "prepago" and "COD" mean 0 days; "N meses" means N × 30; "quincenal" means 15; and in text like "30 días" or "net 30" the first number is taken. What is not understood — instalments like "2x30" or "30/60/90", ranges like "30-45 días", "a convenir" — stays as an unknown term and is reported as such, rather than filled with an invented number.' },
        { t: 'h2', id: 'price-breaks', text: 'Price breaks' },
        { t: 'p', text: 'From a certain quantity on, each unit costs less. With breaks on file, the purchasing panel tells you when it is [worth increasing the quantity](/docs/tutorial-compras/panel-de-compras#cart-panels).' },
        img('en', 'proveedores-03-escalas', 'Supplier row with "Price breaks" open: the table of breaks and the form to add one', 'A supplier’s price breaks.'),
        { t: 'steps', items: [
          'Click the row’s tag icon.',
          'In the form type the **Product** (code), the **Min. quantity** and the **Unit price** from that quantity (both above 0), and an optional **Note**.',
          'Click **"Add tier"**. Repeat for each step.',
          'To remove one, click its bin; the **"Price break deleted"** notice offers **Undo** for a few seconds.',
        ] },

        { t: 'h2', id: 'import', text: 'Import suppliers' },
        { t: 'p', text: '**"Import suppliers"** opens the same wizard as the order import: template, recognised columns (Name, Email, Phone, WhatsApp, Delivery days, Delivery variation, Days between orders, Payment terms, Credit days, Notes, Status), preview and confirmation. Only the name is required.' },
        { t: 'dl', items: [
          ['Leave them as they are', 'Suppliers that already exist (same name, ignoring case) are left untouched: only new ones are added. The safest choice.'],
          ['Update them with the data in the file', 'Cells that carry a value are written; an empty cell never erases what you already have.'],
        ] },
        { t: 'p', text: 'When it finishes: "Done: N suppliers created and M updated.". On a phone the list is made of cards; tapping one opens its record with contact, learning, price breaks, edit and delete.' },
      ],
    },

    // ── Scorecard ──────────────────────────────────────────────────────────
    'tutorial-compras/scorecard': {
      title: 'Supplier scorecard, step by step',
      nav: 'Scorecard',
      description:
        'Compare what each supplier promises with what it delivers: real lead time, on-time deliveries, promises kept, fill rate and purchased value, all from the arrivals you record.',
      blocks: [
        { t: 'p', text: 'Open it with the **"Scorecard"** button in [Suppliers](app:/proveedores), or at [/proveedores/scorecard](app:/proveedores/scorecard). It is read-only and every role sees it. **"Back to Suppliers"** takes you back.' },
        img('en', 'scorecard-01-tabla', 'Supplier scorecard with receptions, real lead time, declared, trend, on-time rate, promises kept, fill rate, purchased value and last reception', 'The scorecard, one row per supplier.'),
        { t: 'p', text: 'Every figure comes from the orders and receptions you logged in [Orders](/docs/tutorial-compras/pedidos#receive). A supplier appears as soon as it has orders; until you log arrivals from them, their figures stay at "—" or "Not yet".' },

        { t: 'h2', id: 'columns', text: 'The columns' },
        { t: 'dl', items: [
          ['Supplier', 'The name.'],
          ['Receptions', 'How many of their arrivals you have logged: the sample size.'],
          ['Real lead time', 'The observed range, from minimum to maximum (for example 8–14d), and below "8 in 10 within X d, 19 in 20 within Y d". **"Inconclusive"** if every delivery arrived the same day it was ordered.'],
          ['Declared', 'The lead time on its record. "—" if nobody filled it in: the 15 days we assume are not a promise from the supplier.'],
          ['Trend', '**+N d** if its recent time left its own normal range (hover for the detail), **Stable**, or **Not yet** with a single reception.'],
          ['% On time', 'Deliveries whose real time was at or below the declared one. Green from 70 %, amber from 40 %, red below. With few deliveries it carries "(provisional)".'],
          ['Promises kept', 'Of the dates promised by the supplier that you [accepted](/docs/tutorial-compras/pedidos#confirmations), how many were kept, and in brackets how many were measured. "—" if you never accepted one.'],
          ['% Fill rate', 'What share of what you ordered arrived. "N on the way" while their deliveries are still inside the promised window; "(provisional)" with few deliveries.'],
          ['Purchased value', 'What was received, at cost. "≥" if some lines have no cost; "—" if none has (it is not zero).'],
          ['Last reception', 'The date of the latest arrival.'],
        ] },
        { t: 'p', text: 'If any supplier drifted, above the table you read "N suppliers have drifted from their historical lead time", detected with a 3-sigma statistical control rule over each supplier’s own history.' },
        { t: 'note', tone: 'info', title: 'Stricter about accusing than adjusting', text: '3 receptions are enough to learn a lead time, but the "Trend" column needs at least 6 (2 recent and 4 baseline) before it flags a supplier for running late. When one drifts, the Panel and Orders show "Suppliers taking longer than usual".' },
        { t: 'h2', id: 'empty', text: 'When it is empty' },
        { t: 'dl', items: [
          ['No receptions recorded yet', 'You have not logged any arrival yet. Do it from [Orders](/docs/tutorial-compras/pedidos#receive).'],
          ['You recorded arrivals, but with no supplier assigned', 'The arrivals were saved, but the products have no supplier: set it on each product and the scorecard fills up with the next arrivals.'],
        ] },
        { t: 'p', text: 'On a phone each supplier is a card with the same figures and the notes that explain each one.' },
      ],
    },

    // ── Commercial terms ───────────────────────────────────────────────────
    'tutorial-compras/condiciones-comerciales': {
      title: 'Commercial terms',
      description:
        'The public page that explains how StockAI is bought: what is sold, how the purchase is closed and how the trial account works.',
      blocks: [
        { t: 'p', text: '[Commercial terms](/condiciones-comerciales) is a page of the website, not of the app: no sign-in is needed and it changes nothing in your account. You reach it from the site footer, in the legal documents group, and from [Legal](/legal).' },
        img('en', 'condiciones-comerciales-01-pagina', '"Source code purchase" page with the breadcrumb, the title, the introduction and the update date', 'The top of the page.'),
        { t: 'h2', id: 'parts', text: 'The parts of the page' },
        { t: 'dl', items: [
          ['Breadcrumb', 'Home / the document. "Home" takes you to the home page.'],
          ['Title, introduction and date', 'What the document is and when it was last updated.'],
          ['Summary', 'The coloured box with the essentials in three points.'],
          ['Contents', 'On the left (or folded at the top on a phone): each numbered section; click to jump to it.'],
          ['Sections', '**What is sold and at what price**, **How the purchase is closed** (with the contact email and the link to the [source-code licence](/licencia)) and **The trial account**.'],
          ['Other documents', 'At the end, links to the rest of the legal documents.'],
        ] },
        img('en', 'condiciones-comerciales-02-secciones', 'Summary and contents of the page with the numbered sections', 'The summary and the sections.'),
        { t: 'p', text: 'To try the app without signing up, see [Try without signing up](/docs/tutorial-acceso-y-portales/probar-sin-registrarte). What each plan includes inside the app is in [Plan limits](/docs/administracion/limites-del-plan).' },
      ],
    },

    // ── Messages ───────────────────────────────────────────────────────────
    'tutorial-compras/mensajes': {
      title: 'Messages, step by step',
      nav: 'Messages',
      description:
        'One-to-one conversations with the people on your team, inside StockAI, with an optional WhatsApp heads-up when you are away.',
      blocks: [
        { t: 'p', text: '[Messages](app:/mensajes) is in the sidebar and behind the speech-bubble icon in the top bar, which shows how many messages you have unread. Use it to coordinate a purchase with a teammate without leaving the app.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Every role, viewers included: writing to a teammate changes no business data. You can only write to active users of your own company.' },
        img('en', 'mensajes-01-pantalla', 'Messages screen with the conversation list on the left and an open conversation on the right', 'Messages with a conversation open.'),

        { t: 'h2', id: 'list', text: 'The conversation list' },
        { t: 'dl', items: [
          ['N on your team', 'How many people you can contact.'],
          ['Search for a person…', 'Filters your conversations by name or email. While you search, **"Write to them for the first time"** lists teammates you have not talked to yet.'],
          ['Each conversation', 'The initial, the name, the time of the last message (or the date if it is not today), the last message ("You:" if it is yours) and a circle with the unread count.'],
        ] },
        { t: 'p', text: 'With no conversations you see "No conversations yet — Search for a teammate above to write to them". If nobody matches the search: "Nobody matches “…”".' },

        { t: 'h2', id: 'write', text: 'Write to someone' },
        img('en', 'mensajes-02-buscar', 'Messages search box with a few letters typed and the matching conversation', 'The search filters your conversations; people you have not talked to yet appear below, under "Write to them for the first time".'),
        { t: 'steps', items: [
          'Type their name or email in **"Search for a person…"**.',
          'Click the person (in an existing conversation or under "Write to them for the first time").',
          'The conversation opens on the right; a new one says "This is the start of the conversation".',
          'Type in **"Write a message…"** (up to 4,000 characters) and press **Enter** or the send button.',
        ] },
        { t: 'p', text: 'Your messages sit on the right, in colour; the other person’s on the left. The conversation refreshes by itself every few seconds and the list every 15 seconds. Opening a conversation marks its messages as read.' },

        { t: 'p', text: 'When you open a conversation, what they sent you is marked as read and the counter disappears, the envelope’s too.' },
        { t: 'h2', id: 'heads-up', text: 'A heads-up when you are away' },
        { t: 'p', text: 'In [My account](app:/mi-cuenta), **"Team messages"** has the **"Get a heads-up when someone writes to you"** switch. With it on and your WhatsApp linked, if someone writes while you are away from StockAI, we notify you on WhatsApp (or by SMS if WhatsApp is unavailable). It is not repeated while you already have messages from that person unread or read less than 10 minutes ago.' },
        { t: 'note', tone: 'info', title: 'What it does not do', text: 'There are no group messages, attachments or message deletion. To talk to a supplier, use order sending in [Orders](/docs/tutorial-compras/pedidos#send).' },
        { t: 'note', tone: 'info', title: 'Details worth knowing', text: 'The list refreshes by itself every 15 seconds and the open thread every 5, so a new message can take a few seconds to show. There is no "typing…" and no read receipt. Read-only users can also send and receive messages: the boundary is the company, not the role.' },
        { t: 'p', text: 'On a phone, the list and the conversation take the screen in turns; the arrow goes back to the list.' },
      ],
    },
  },
}
