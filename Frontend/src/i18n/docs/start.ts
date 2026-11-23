// Help center — "Primeros pasos" / "Getting started".
// Every label is quoted from Frontend/src/i18n/translations.ts or
// stockSetup.ts in its own language; every number was read from the code
// (backend/auth/password.py, backend/trial/service.py,
// backend/entitlements/plans.py, backend/datasets/service.py,
// ForecastingCore config min_history = 20, app/ventas/page.tsx, lib/pwa.ts).
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

// 'crear-tu-cuenta' is written in tutorial-acceso.ts, with the other doors in.
export const START: DocSectionContent<Exclude<DocPageIdOf<'primeros-pasos'>, 'primeros-pasos/crear-tu-cuenta'>> = {
  es: {
    // ── Qué es StockAI ──────────────────────────────────────────────────────
    'primeros-pasos/que-es-stockai': {
      title: 'Qué es StockAI',
      description:
        'StockAI aprende de tu historial de ventas, lo compara con lo que tienes en bodega y te dice cada mañana qué pedir, cuánto y a qué proveedor.',
      blocks: [
        { t: 'p', text: 'StockAI es una herramienta de compras para distribuidores y mayoristas. No adivina nada de tu negocio: pronostica la demanda de cada producto a partir de **tus propias ventas**, la compara con el stock, el costo y el tiempo de entrega que tú registras, y convierte esa comparación en una lista corta de decisiones de compra.' },
        { t: 'h2', id: 'how-it-works', text: 'Cómo funciona, en cuatro pasos' },
        { t: 'steps', items: [
          '**Subes tus ventas.** Un CSV o un Excel con fecha, producto y cantidad vendida, en [Mis ventas](app:/ventas). Ver [Subir tus ventas](/docs/primeros-pasos/subir-tus-ventas).',
          '**StockAI entrena un pronóstico por producto.** Varios modelos compiten sobre tu historial y se queda, para cada producto, el que menos te cuesta equivocarse. Ver [Cómo compiten los modelos](/docs/conceptos/como-compiten-los-modelos).',
          '**Completas tu inventario.** Stock de hoy, costo por unidad y días de entrega, en [Configurar inventario](app:/configurar-inventario). Ver [Configurar inventario](/docs/tutorial-inventario/configurar-inventario).',
          '**Lees el semáforo y compras.** El [Panel de compras](app:/compras) te muestra qué pedir hoy y qué esta semana; apruebas, guardas la orden, se la envías al proveedor y registras la llegada. Ver [Tu primera orden de compra](/docs/primeros-pasos/tu-primera-orden).',
        ] },
        { t: 'shot', key: 'panel', alt: 'Panel de compras de StockAI con las secciones «Urgente — actúa hoy» y «Esta semana»' },
        { t: 'h2', id: 'the-signal', text: 'El semáforo' },
        { t: 'p', text: 'Cada producto recibe una señal que compara para cuánto tiempo te alcanza el stock con lo que tarda tu proveedor en entregar:' },
        { t: 'signals', items: [
          { signal: 'now', label: 'Pedir YA', text: 'El stock alcanza para menos de la mitad de lo que tarda en llegar un pedido nuevo (valor de fábrica, configurable).' },
          { signal: 'soon', label: 'Pedir pronto', text: 'El stock bajó de tu punto de reorden: toca pedir esta semana.' },
          { signal: 'ok', label: 'OK', text: 'Tienes stock suficiente; no hay nada que pedir todavía.' },
          { signal: 'over', label: 'Sobrestock', text: 'Tienes mucho más de lo que vas a vender en varios tiempos de entrega: dinero parado.' },
          { signal: 'none', label: 'Sin datos', text: 'Falta el stock o el pronóstico de ese producto, así que no hay con qué calcular.' },
        ] },
        { t: 'p', text: 'La regla exacta, y cómo cambiar los cortes, está en [El semáforo](/docs/conceptos/semaforo).' },
        { t: 'h2', id: 'what-it-does-not-do', text: 'Lo que StockAI no hace' },
        { t: 'ul', items: [
          '**No inventa datos.** Si un producto no tiene stock o costo registrado, aparece como «Sin datos» en vez de suponer un cero. Si falta el tiempo de entrega, usa 15 días y lo marca como estimado.',
          '**No compra por ti.** Las cantidades son sugerencias: las apruebas, las cambias o las rechazas línea por línea.',
          '**No se conecta solo a tu contabilidad.** Tus datos entran como archivo (CSV o Excel), por una consulta a tu base de datos o por la [API](/docs/integraciones/api).',
        ] },
        { t: 'h2', id: 'who-it-is-for', text: 'Para quién es' },
        { t: 'p', text: 'Para quien decide compras con un catálogo de decenas o miles de productos y varios proveedores, y hoy lo hace con una hoja de cálculo. Funciona en la computadora y en el celular, donde se puede [instalar como app](/docs/primeros-pasos/instalar-la-app).' },
        { t: 'h2', id: 'plans', text: 'Planes y límites' },
        { t: 'p', text: 'Todas las cuentas traen las mismas pantallas y el mismo pronóstico. Lo que cambia entre los planes (Gratis, Pro, Max y Corporativo) es cuánto cabe: productos, usuarios, bodegas, pronósticos guardados, llaves de API y tamaño de archivo. La API, el MCP y las alertas por WhatsApp empiezan en Pro. Ver [Planes y límites](/docs/administracion/limites-del-plan).' },
        { t: 'note', tone: 'info', title: '¿Quieres verlo sin registrarte?', text: 'Desde la página principal puedes abrir una cuenta de prueba de 24 horas con datos de ejemplo. Ver [Crear tu cuenta](/docs/primeros-pasos/crear-tu-cuenta#trial-account).' },
      ],
    },

    // ── Subir tus ventas ────────────────────────────────────────────────────
    'primeros-pasos/subir-tus-ventas': {
      title: 'Subir tus ventas',
      description:
        'Qué archivo necesitas, cómo se confirman las columnas, qué preguntas te puede hacer el control de datos y cuánto historial hace falta para que un producto tenga pronóstico.',
      blocks: [
        { t: 'p', text: 'Todo en StockAI sale de tu historial de ventas. Se sube en [Mis ventas](app:/ventas), en tres pasos que ves arriba de la pantalla: «Sube tus ventas», «Confirma columnas» y «El sistema aprende».' },
        { t: 'shot', key: 'ventas', alt: 'Pantalla Mis ventas, paso «Sube tus ventas», con la caja para arrastrar el archivo' },
        { t: 'h2', id: 'the-file', text: 'El archivo' },
        { t: 'p', text: 'Aceptamos **CSV** y **Excel** (`.xlsx`, `.xls`). Como mínimo necesita tres columnas: **fecha**, **producto** y **cantidad vendida**, con una fila por producto y fecha (o por venta: StockAI te preguntará cómo juntarlas).' },
        { t: 'ul', items: [
          'La cantidad vendida va en **unidades**, no en dinero.',
          'Las fechas mejor en formato año-mes-día (`2024-01-15`). Si tu archivo usa `15/01/2024` o `01/15/2024`, te preguntaremos cómo leerlas cuando no se pueda saber.',
          'Columnas opcionales que ayudan: inventario del día, tienda o bodega, costo y precio. Con la columna de inventario, un día sin ventas se distingue de un día sin producto en bodega.',
          'El tamaño máximo de cada archivo depende de los topes de tu cuenta. Ver [Planes y límites](/docs/administracion/limites-del-plan).',
        ] },
        { t: 'p', text: 'Si no sabes cómo armarlo, descarga la [plantilla CSV](/plantilla_stockai.csv). Trae las columnas que StockAI reconoce solo — `sku`, `fecha`, `demanda`, `tienda`, `inventario`, `costo`, `precio` — con filas de ejemplo. También está en la pantalla, en **⬇ Descargar plantilla CSV de ejemplo**.' },
        { t: 'h2', id: 'step-1', text: 'Paso 1: el plan y el archivo' },
        { t: 'p', text: 'La zona para soltar el archivo va primero. Debajo del título, **Opciones** (plegadas) tiene estos campos; los valores de partida sirven para empezar:' },
        { t: 'dl', items: [
          ['Ponle un nombre (opcional)', 'Para reconocer esta actualización después en el Historial.'],
          ['¿Hasta cuándo quieres planificar?', '4 semanas, 8 semanas o 6 meses.'],
          ['Nivel de detalle del plan', 'Auto (recomendado), Diario, Semanal o Mensual. En Auto, StockAI elige según la forma de tu archivo. Ver [Granularidad](/docs/conceptos/granularidad).'],
          ['¿En qué país vendes?', 'De qué calendario de feriados aprende el modelo: Costa Rica (el valor de partida), Colombia, México, Perú, Chile, Argentina, Ecuador, Guatemala, Panamá, República Dominicana, España o Estados Unidos. Cámbialo antes de subir si no vendes en Costa Rica.'],
          ['Velocidad del entrenamiento', 'Rápido, Equilibrado (el de partida) o Más preciso: cuántos modelos compiten. Ver [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas#step-1).'],
        ] },
        { t: 'p', text: 'Arrastra el archivo a la caja punteada o haz clic para buscarlo. Si es un CSV, StockAI lo revisa en tu propia computadora antes de subirlo y te lista los problemas con su número de fila.' },
        { t: 'p', text: 'Si ya subiste archivos antes, aparecen dos pestañas más: **Usar un archivo ya subido** (sin volver a subirlo) y **Repetir una carga anterior**, que reutiliza el mismo archivo y las mismas columnas; solo cambias el horizonte o el nivel de detalle.' },
        { t: 'h2', id: 'step-2', text: 'Paso 2: confirmar las columnas' },
        { t: 'p', text: 'StockAI propone qué columna es cuál y te pide confirmarlo: «¿Cuál columna es la fecha?», «¿Cuál columna es la cantidad vendida?» y «¿Tienes una columna de producto / SKU?». Debajo ves una «Vista previa de tus datos» para comprobar que leímos lo que creías.' },
        { t: 'note', tone: 'warn', title: 'Elige siempre la columna de producto', text: 'Aunque tu archivo tenga un solo producto. Si eliges «No, es un solo producto», todo se mezcla en una sola serie y pierdes el detalle por producto, y el pronóstico no se puede cruzar con tu inventario.' },
        { t: 'h3', id: 'data-check', text: 'Las preguntas del control de datos' },
        { t: 'p', text: 'Si el archivo tiene algo que cambiaría el pronóstico sin avisar, aparece el bloque «Tienes que decidir algo antes de seguir», con una pregunta por hallazgo. Cada opción dice qué hace y qué te cuesta si te equivocas, y el botón de continuar queda apagado hasta que respondas todas. Algunos ejemplos reales:' },
        { t: 'ul', items: [
          '«No sabemos si tus fechas están en día/mes o mes/día»',
          '«No sabemos si la coma separa miles o decimales»',
          '«Hay varias filas del mismo producto en el mismo día» — sumarlas o quedarte con la última.',
          '«Hay cantidades negativas» — restarlas como devoluciones, leerlas como 0 o eliminarlas.',
          '«Tus cantidades parecen un acumulado, no lo vendido en cada período»',
          '«La columna de cantidad parece dinero, no unidades»',
        ] },
        { t: 'p', text: 'La opción marcada «recomendado» es solo una sugerencia: solo tú sabes cómo exporta tu sistema. Hay también un bloque «Puedes ajustar esto si quieres», que no impide continuar.' },
        { t: 'p', text: 'Si el archivo tiene un problema sin arreglo posible (por ejemplo, ninguna columna se puede leer como fecha), no hay forma de continuar de todos modos: corrige el mapeo de columnas o sube otro archivo. Ver [Archivo rechazado](/docs/solucion-de-problemas/archivo-rechazado).' },
        { t: 'h2', id: 'step-3', text: 'Paso 3: el sistema aprende' },
        { t: 'p', text: 'Al pulsar **Esto se ve bien, continuar →** empieza el entrenamiento. Una barra avanza por etapas («Revisando la calidad de tus datos…», «Aprendiendo de tu historial…», «Midiendo qué tan preciso quedó…») y puede tardar varios minutos según el tamaño del archivo. No hace falta esperar en la pantalla: el entrenamiento sigue en el servidor y la barra de arriba te avisa cuando termina. Mientras tanto puedes subir tu inventario desde la misma pantalla. En cuanto la vista diaria está lista te llevamos al semáforo; el resto se sigue calculando en segundo plano.' },
        { t: 'h2', id: 'minimum-history', text: 'Cuánto historial hace falta' },
        { t: 'p', text: 'Un producto necesita **al menos 20 períodos** con historial para entrar al pronóstico. Los que no llegan no aparecen con un pronóstico malo: simplemente quedan fuera del cálculo y no reciben semáforo. Con unos 6 meses de historia la sugerencia de compra se vuelve bastante más confiable.' },
        { t: 'h2', id: 'demo-data', text: '¿Aún no tienes tu archivo?' },
        { t: 'p', text: 'Pulsa **▶ Probar con datos de ejemplo** en Mis ventas (o **Probar con datos demo** en el Panel de compras vacío). Cargamos ventas ficticias de 14 productos, con stock y proveedores, y te llevamos directo al semáforo. No toca tus datos: cuando tengas tu archivo real, súbelo aquí mismo.' },
        { t: 'p', text: 'Siguiente paso: [Configurar inventario](/docs/tutorial-inventario/configurar-inventario).' },
      ],
    },

    // ── Tu primera orden ────────────────────────────────────────────────────
    'primeros-pasos/tu-primera-orden': {
      title: 'Tu primera orden de compra',
      description:
        'Del semáforo a la mercadería en bodega: aprobar líneas, guardar la orden, enviarla al proveedor y registrar la llegada.',
      blocks: [
        { t: 'p', text: 'Una orden de compra en StockAI pasa por cuatro momentos. Los dos últimos son los que más se olvidan, y son los que hacen que StockAI aprenda.' },
        { t: 'h2', id: 'approve', text: '1. Aprobar en el Panel de compras' },
        { t: 'p', text: 'Abre el [Panel de compras](app:/compras). «Urgente — actúa hoy» lista los productos en **Pedir YA** y «Esta semana» los que están en **Pedir pronto**. Cada tarjeta trae la cantidad sugerida y el proveedor.' },
        { t: 'ul', items: [
          '**Ver por qué** abre el desglose: cobertura, demanda, tiempo de entrega, nivel de servicio, stock y punto de reorden. Los valores con la etiqueta «estimado» son supuestos de StockAI, no datos tuyos.',
          'Haz clic sobre la cantidad para cambiarla, o cambia el proveedor en la lista: la línea queda marcada como modificada.',
          'Pulsa **Aprobar** en lo que vas a pedir y **Rechazar** en lo que no.',
        ] },
        { t: 'p', text: 'Al aprobar la primera línea aparece abajo la barra del pedido con los productos aprobados y el total. Si tienes dos o más bodegas, elige el destino en **Entregar en**. En el celular el botón de cada tarjeta es **Agregar al pedido**, y el pedido se revisa con **Revisar el pedido** y se guarda con **Generar**.' },
        { t: 'shot', key: 'panel', alt: 'Tarjetas del Panel de compras con los botones Aprobar y Rechazar' },
        { t: 'h2', id: 'save', text: '2. Guardar la orden' },
        { t: 'p', text: 'Pulsa **Descargar orden de compra**. Mientras se guarda, el botón dice «Guardando la orden…» y no acepta un segundo toque. Al terminar ves «Orden … guardada» con un enlace a **Ver pedidos**: la orden queda registrada en Pedidos, sus productos ya cuentan como [en camino](/docs/conceptos/en-camino) y se descarga el archivo por si quieres mandarlo tú.' },
        { t: 'note', tone: 'info', title: 'Un pedido es una orden', text: 'Si la conexión falla y vuelves a pulsar con el mismo pedido, StockAI no crea una segunda orden: te devuelve la que ya estaba guardada y te avisa «Esta orden ya estaba guardada; no se creó otra.».' },
        { t: 'p', text: 'Con el rol **Solo lectura** ves las recomendaciones pero no puedes aprobarlas: en su lugar aparece «Tu rol no puede generar órdenes».' },
        { t: 'h2', id: 'send', text: '3. Enviarla al proveedor' },
        { t: 'p', text: 'Justo después de guardar aparece «Orden de compra generada» con el botón **Enviar a proveedores ahora**: StockAI manda la orden por correo o WhatsApp a cada proveedor que tenga esos datos en su ficha. Los que no los tienen se omiten y te los nombra; también puedes enviarla más tarde desde [Pedidos](app:/pedidos) o reenviarla tú mismo con **Copiar mensaje**.' },
        { t: 'p', text: 'Para enviar desde StockAI necesitas tener tu correo verificado.' },
        { t: 'h2', id: 'receive', text: '4. Registrar la llegada' },
        { t: 'p', text: 'Cuando llegue la mercadería, abre [Pedidos](app:/pedidos) y pulsa **Registrar llegada** en la orden:' },
        { t: 'ul', items: [
          '**Llegó todo completo** si llegó la orden entera.',
          '**Guardar cantidades** si llegó una parte: escribe lo que llegó de cada producto y la orden queda «Parcial» hasta que registres el resto.',
        ] },
        { t: 'p', text: 'Registrar la llegada sube tu stock y le enseña a StockAI cuánto tarda de verdad cada proveedor: desde la tercera recepción completa de un proveedor, ese tiempo real reemplaza al que configuraste. Ver [Tiempo de entrega aprendido](/docs/conceptos/tiempo-de-entrega-aprendido).' },
        { t: 'note', tone: 'warn', title: 'Sin este paso la orden nunca termina', text: 'Una orden sin llegada registrada sigue «En camino» para siempre: sigue restando de lo que el Panel te sugiere pedir y no enseña nada sobre el proveedor.' },
        { t: 'p', text: 'Pagarla, cancelarla o deshacer una recepción también se hace en Pedidos. Todo el detalle en [Pedidos](/docs/tutorial-compras/pedidos).' },
      ],
    },

    // ── Instalar la app ─────────────────────────────────────────────────────
    'primeros-pasos/instalar-la-app': {
      title: 'Instalar StockAI en el celular',
      nav: 'Instalar la app',
      description:
        'StockAI se instala como una app desde el navegador, sin tienda de aplicaciones, y se abre directo en el Panel de compras.',
      blocks: [
        { t: 'p', text: 'StockAI funciona en el navegador del celular, y además se puede **instalar** como una app: queda un ícono en tu pantalla de inicio, se abre en su propia ventana sin barra del navegador y arranca directo en el Panel de compras. No hay que pasar por ninguna tienda de aplicaciones.' },
        { t: 'h2', id: 'android', text: 'En Android, Chrome o Edge' },
        { t: 'steps', items: [
          'Inicia sesión en StockAI desde el navegador.',
          'Pulsa **Instalar app**: en la computadora está en la barra lateral; en el celular, en la pestaña **Más**.',
          'Confirma en el aviso del navegador.',
        ] },
        { t: 'p', text: 'El botón solo aparece cuando el navegador puede instalar la app. Si ya la instalaste, o tu navegador no lo permite, no lo verás.' },
        { t: 'h2', id: 'iphone', text: 'En iPhone' },
        { t: 'p', text: 'Safari no ofrece un botón de instalación, así que en el iPhone **Instalar app** te muestra los pasos («Instálala en tu iPhone»):' },
        { t: 'steps', items: [
          'Toca Compartir.',
          'Elige «Agregar a inicio».',
        ] },
        { t: 'h2', id: 'on-the-phone', text: 'Cómo se ve en el celular' },
        { t: 'p', text: 'En el celular StockAI usa una barra de pestañas abajo, como una app nativa:' },
        { t: 'dl', items: [
          ['Panel', 'El Panel de compras: qué pedir hoy, con el pedido armándose abajo.'],
          ['Pedidos', 'Lo que está por recibir y lo ya registrado.'],
          ['Inventario', 'Tus productos como tarjetas, con su señal.'],
          ['Asistente', 'El [Asistente IA](/docs/tutorial-datos-y-analisis/asistente).'],
          ['Más', '«Todas las pantallas»: el resto del menú, las preferencias de idioma y tema, **Instalar app**, la sesión y los documentos legales.'],
        ] },
        { t: 'p', text: 'En la cabecera de cada pantalla está el micrófono del [modo de voz](/docs/asistente/modo-de-voz): con él abres pantallas y preguntas sin escribir.' },
        { t: 'p', text: 'La app instalada trae además accesos directos a Panel de compras, Pedidos e Inventario (mantén pulsado el ícono en Android).' },
        { t: 'h2', id: 'offline', text: 'Sin conexión' },
        { t: 'p', text: 'StockAI necesita internet para mostrarte tu inventario: tus cifras no se guardan en el teléfono, así nunca decides con datos viejos. Si abres la app sin conexión verás «Sin conexión» con el botón **Reintentar**.' },
      ],
    },
  },

  en: {
    'primeros-pasos/que-es-stockai': {
      title: 'What StockAI is',
      description:
        'StockAI learns from your sales history, compares it with what you have on the shelf, and tells you every morning what to order, how much and from which supplier.',
      blocks: [
        { t: 'p', text: 'StockAI is a purchasing tool for distributors and wholesalers. It guesses nothing about your business: it forecasts each product\'s demand from **your own sales**, compares it with the stock, cost and lead time you record, and turns that comparison into a short list of buying decisions.' },
        { t: 'h2', id: 'how-it-works', text: 'How it works, in four steps' },
        { t: 'steps', items: [
          '**You upload your sales.** A CSV or Excel file with date, product and quantity sold, under [My sales](app:/ventas). See [Upload your sales](/docs/primeros-pasos/subir-tus-ventas).',
          '**StockAI trains a forecast per product.** Several models compete on your history and, for each product, the one whose mistakes cost you least is kept. See [How the models compete](/docs/conceptos/como-compiten-los-modelos).',
          '**You complete your inventory.** Today\'s stock, unit cost and lead time, under [Set up inventory](app:/configurar-inventario). See [Set up your inventory](/docs/tutorial-inventario/configurar-inventario).',
          '**You read the stock signal and buy.** The [Purchasing Panel](app:/compras) shows what to order today and what this week; you approve, save the order, send it to the supplier and log the arrival. See [Your first purchase order](/docs/primeros-pasos/tu-primera-orden).',
        ] },
        { t: 'shot', key: 'panel', alt: 'StockAI Purchasing Panel with the "Urgent — act today" and "This week" sections' },
        { t: 'h2', id: 'the-signal', text: 'The stock signal' },
        { t: 'p', text: 'Every product gets a signal that compares how long your stock will last with how long your supplier takes to deliver:' },
        { t: 'signals', items: [
          { signal: 'now', label: 'Order NOW', text: 'Stock covers less than half the time a new order takes to arrive (factory value, configurable).' },
          { signal: 'soon', label: 'Order soon', text: 'Stock has dropped below your reorder point: order this week.' },
          { signal: 'ok', label: 'OK', text: 'You have enough stock; nothing to order yet.' },
          { signal: 'over', label: 'Overstock', text: 'You hold far more than you will sell over several lead times: money sitting still.' },
          { signal: 'none', label: 'No data', text: 'The product\'s stock or forecast is missing, so there is nothing to compute with.' },
        ] },
        { t: 'p', text: 'The exact rule, and how to change the cut-offs, is in [The stock signal](/docs/conceptos/semaforo).' },
        { t: 'h2', id: 'what-it-does-not-do', text: 'What StockAI does not do' },
        { t: 'ul', items: [
          '**It does not invent data.** A product with no stock or cost recorded shows as "No data" instead of an assumed zero. With no lead time it uses 15 days and marks it as estimated.',
          '**It does not buy for you.** Quantities are suggestions: you approve, change or reject them line by line.',
          '**It does not plug itself into your accounting.** Your data comes in as a file (CSV or Excel), as a query to your database, or through the [API](/docs/integraciones/api).',
        ] },
        { t: 'h2', id: 'who-it-is-for', text: 'Who it is for' },
        { t: 'p', text: 'For whoever makes purchasing decisions over a catalogue of tens or thousands of products and several suppliers, and does it in a spreadsheet today. It works on a computer and on a phone, where it can be [installed as an app](/docs/primeros-pasos/instalar-la-app).' },
        { t: 'h2', id: 'plans', text: 'Plans and limits' },
        { t: 'p', text: 'Every account carries the same screens and the same forecasting. What changes between the plans (Free, Pro, Max and Corporate) is how much fits: products, users, warehouses, saved forecasts, API keys and file size. The API, MCP and WhatsApp alerts start on Pro. See [Plans and limits](/docs/administracion/limites-del-plan).' },
        { t: 'note', tone: 'info', title: 'Want to look without signing up?', text: 'From the home page you can open a 24-hour trial account with sample data. See [Create your account](/docs/primeros-pasos/crear-tu-cuenta#trial-account).' },
      ],
    },

    'primeros-pasos/subir-tus-ventas': {
      title: 'Upload your sales',
      description:
        'Which file you need, how the columns are confirmed, which questions the data check may ask, and how much history a product needs to get a forecast.',
      blocks: [
        { t: 'p', text: 'Everything in StockAI comes from your sales history. You upload it under [My sales](app:/ventas), in three steps shown at the top of the screen: "Upload your sales", "Confirm columns" and "The system learns".' },
        { t: 'shot', key: 'ventas', alt: 'My sales screen, step "Upload your sales", with the box to drop the file' },
        { t: 'h2', id: 'the-file', text: 'The file' },
        { t: 'p', text: 'We accept **CSV** and **Excel** (`.xlsx`, `.xls`). At minimum it needs three columns: **date**, **product** and **quantity sold**, one row per product and date (or per sale: StockAI will ask how to combine them).' },
        { t: 'ul', items: [
          'Quantity sold is in **units**, not money.',
          'Dates are best as year-month-day (`2024-01-15`). If your file uses `15/01/2024` or `01/15/2024`, we ask how to read them whenever it cannot be told.',
          'Optional columns that help: the day\'s inventory, store or warehouse, cost and price. With an inventory column, a day with no sales can be told apart from a day with nothing on the shelf.',
          'The maximum size of each file depends on your account\'s ceilings. See [Plans and limits](/docs/administracion/limites-del-plan).',
        ] },
        { t: 'p', text: 'If you are not sure how to build it, download the [CSV template](/plantilla_stockai.csv). It carries the columns StockAI recognises on its own — `sku`, `fecha`, `demanda`, `tienda`, `inventario`, `costo`, `precio` (Spanish headers: date, demand, store, inventory, cost, price) — with sample rows. It is also on the screen, under **⬇ Download sample CSV template**.' },
        { t: 'h2', id: 'step-1', text: 'Step 1: the plan and the file' },
        { t: 'p', text: 'The drop zone comes first. Under the title, **Options** (folded) holds these fields; the starting values are fine to begin with:' },
        { t: 'dl', items: [
          ['Give it a name (optional)', 'So you can recognise this update later in History.'],
          ['How far ahead do you want to plan?', '4 weeks, 8 weeks or 6 months.'],
          ['Plan detail level', 'Auto (recommended), Daily, Weekly or Monthly. On Auto, StockAI picks from the shape of your file. See [Granularity](/docs/conceptos/granularidad).'],
          ['Which country do you sell in?', 'Whose public holiday calendar the model learns from: Costa Rica (the starting value), Colombia, Mexico, Peru, Chile, Argentina, Ecuador, Guatemala, Panama, Dominican Republic, Spain or the United States. Change it before uploading if you do not sell in Costa Rica.'],
          ['Training speed', 'Fast, Balanced (the starting value) or More accurate: how many models compete. See [My sales](/docs/tutorial-datos-y-analisis/mis-ventas#step-1).'],
        ] },
        { t: 'p', text: 'Drag the file onto the dashed box or click to browse. For a CSV, StockAI checks it on your own computer before uploading and lists the problems with their row number.' },
        { t: 'p', text: 'If you have uploaded before, two more tabs appear: **Use a file you already uploaded** (no need to upload it again) and **Repeat a previous upload**, which reuses the same file and the same columns; you only change the horizon or the detail level.' },
        { t: 'h2', id: 'step-2', text: 'Step 2: confirm the columns' },
        { t: 'p', text: 'StockAI proposes which column is which and asks you to confirm: the date column, the quantity-sold column, and whether you have a product / SKU column. Below, a "Preview of your data:" lets you check we read what you thought.' },
        { t: 'note', tone: 'warn', title: 'Always pick the product column', text: 'Even if your file holds a single product. If you choose the single-product option, everything is merged into one series, you lose the per-product detail, and the forecast cannot be matched with your inventory.' },
        { t: 'h3', id: 'data-check', text: 'The data-check questions' },
        { t: 'p', text: 'If the file holds something that would change the forecast without saying so, the block "There is something you have to decide first" appears, with one question per finding. Each option states what it does and what it costs you if you are wrong, and the continue button stays off until you answer them all. Some real examples:' },
        { t: 'ul', items: [
          '"We cannot tell whether your dates are day/month or month/day"',
          '"We cannot tell whether the comma separates thousands or decimals"',
          'Several rows for the same product on the same day — add them up or keep the last one.',
          '"There are negative quantities" — net them as returns, read them as 0, or drop them.',
          'Quantities that look cumulative rather than sold per period.',
          'A quantity column that looks like money rather than units.',
        ] },
        { t: 'p', text: 'The option marked "recommended" is only a suggestion: only you know how your system exports. There is also a "You can adjust this if you want" block, which does not stop you from continuing.' },
        { t: 'p', text: 'If the file has a problem with no possible fix (for example, no column can be read as a date), there is no way to continue anyway: fix the column mapping or upload a different file. See [File rejected](/docs/solucion-de-problemas/archivo-rechazado).' },
        { t: 'h2', id: 'step-3', text: 'Step 3: the system learns' },
        { t: 'p', text: 'Pressing **This looks good, continue →** starts training. A bar moves through stages (checking your data quality, learning from your history, measuring how accurate it turned out) and it can take several minutes depending on the file size. There is no need to wait on the screen: training continues on the server and the bar at the top tells you when it finishes. Meanwhile you can upload your inventory from the same screen. As soon as the daily view is ready we take you to the stock signal; the rest keeps computing in the background.' },
        { t: 'h2', id: 'minimum-history', text: 'How much history you need' },
        { t: 'p', text: 'A product needs **at least 20 periods** of history to enter the forecast. Those that fall short do not show up with a bad forecast: they are simply left out of the run and get no signal. With about 6 months of history the purchase suggestion becomes noticeably more reliable.' },
        { t: 'h2', id: 'demo-data', text: 'No file at hand yet?' },
        { t: 'p', text: 'Press **▶ Try with sample data** on My sales (or **Try it with demo data** on the empty Purchasing Panel). We load made-up sales for 14 products, with stock and suppliers, and take you straight to the stock signal. It does not touch your data: when you have your real file, upload it right here.' },
        { t: 'p', text: 'Next step: [Set up your inventory](/docs/tutorial-inventario/configurar-inventario).' },
      ],
    },

    'primeros-pasos/tu-primera-orden': {
      title: 'Your first purchase order',
      description:
        'From the stock signal to goods on the shelf: approve lines, save the order, send it to the supplier and log the arrival.',
      blocks: [
        { t: 'p', text: 'A purchase order in StockAI goes through four moments. The last two are the ones people forget, and they are the ones that make StockAI learn.' },
        { t: 'h2', id: 'approve', text: '1. Approve on the Purchasing Panel' },
        { t: 'p', text: 'Open the [Purchasing Panel](app:/compras). "Urgent — act today" lists the products on **Order NOW** and "This week" those on **Order soon**. Each card carries the suggested quantity and the supplier.' },
        { t: 'ul', items: [
          '**Why?** opens the breakdown: cover, demand, lead time, service level, stock and reorder point. Values tagged "estimated" are StockAI\'s assumptions, not your data.',
          'Click the quantity to change it, or change the supplier in the list: the line is marked as modified.',
          'Press **Approve** on what you will order and **Reject** on what you will not.',
        ] },
        { t: 'p', text: 'When you approve the first line, the order bar appears at the bottom with the approved products and the total. With two or more warehouses, pick the destination under **Deliver to**. On a phone each card\'s button is **Add to the order**, the order is checked with **Review the order** and saved with **Generate**.' },
        { t: 'shot', key: 'panel', alt: 'Purchasing Panel cards with the Approve and Reject buttons' },
        { t: 'h2', id: 'save', text: '2. Save the order' },
        { t: 'p', text: 'Press **Download purchase order**. While it saves, the button reads "Saving the order…" and does not accept a second tap. When it is done you see "Order … saved" with a **View orders** link: the order is recorded under Orders, its products already count as [on their way](/docs/conceptos/en-camino), and the file downloads in case you want to send it yourself.' },
        { t: 'note', tone: 'info', title: 'One cart, one order', text: 'If the connection drops and you press again with the same cart, StockAI does not create a second order: it returns the one already saved and tells you "This order was already saved; no second one was created.".' },
        { t: 'p', text: 'With the **Read-only** role you see the recommendations but cannot approve them: "Your role cannot generate orders" appears instead.' },
        { t: 'h2', id: 'send', text: '3. Send it to the supplier' },
        { t: 'p', text: 'Right after saving, "Purchase order generated" appears with a **Send to suppliers now** button: StockAI sends the order by email or WhatsApp to every supplier with those details on their card. Those without them are skipped and named; you can also send it later from [Orders](app:/pedidos), or forward it yourself with the copy-message button.' },
        { t: 'p', text: 'Sending from StockAI requires a verified email.' },
        { t: 'h2', id: 'receive', text: '4. Log the arrival' },
        { t: 'p', text: 'When the goods arrive, open [Orders](app:/pedidos) and press **Log arrival** on the order:' },
        { t: 'ul', items: [
          '**Everything arrived** if the whole order came in.',
          '**Save quantities** if part of it came: type what arrived of each product, and the order stays "Partial" until you log the rest.',
        ] },
        { t: 'p', text: 'Logging the arrival raises your stock and teaches StockAI how long each supplier really takes: from a supplier\'s third complete reception, that real time replaces the one you configured. See [Learned lead time](/docs/conceptos/tiempo-de-entrega-aprendido).' },
        { t: 'note', tone: 'warn', title: 'Without this step the order never ends', text: 'An order with no arrival logged stays "On the way" forever: it keeps reducing what the Panel suggests you order and teaches nothing about the supplier.' },
        { t: 'p', text: 'Paying it, cancelling it or undoing a reception also happens under Orders. Full detail in [Orders](/docs/tutorial-compras/pedidos).' },
      ],
    },

    'primeros-pasos/instalar-la-app': {
      title: 'Install StockAI on your phone',
      nav: 'Install the app',
      description:
        'StockAI installs as an app straight from the browser, with no app store, and opens on the Purchasing Panel.',
      blocks: [
        { t: 'p', text: 'StockAI works in your phone\'s browser, and it can also be **installed** as an app: an icon lands on your home screen, it opens in its own window with no browser bar, and it starts on the Purchasing Panel. No app store involved.' },
        { t: 'h2', id: 'android', text: 'On Android, Chrome or Edge' },
        { t: 'steps', items: [
          'Sign in to StockAI from the browser.',
          'Press **Install app**: on a computer it is in the sidebar; on a phone, under the **More** tab.',
          'Confirm in the browser\'s prompt.',
        ] },
        { t: 'p', text: 'The button only appears when the browser can install the app. If you already installed it, or your browser does not allow it, you will not see it.' },
        { t: 'h2', id: 'iphone', text: 'On iPhone' },
        { t: 'p', text: 'Safari offers no install button, so on an iPhone **Install app** shows you the steps ("Install it on your iPhone"):' },
        { t: 'steps', items: [
          'Tap Share.',
          'Choose "Add to Home Screen".',
        ] },
        { t: 'h2', id: 'on-the-phone', text: 'What it looks like on a phone' },
        { t: 'p', text: 'On a phone StockAI uses a tab bar at the bottom, like a native app:' },
        { t: 'dl', items: [
          ['Panel', 'The Purchasing Panel: what to order today, with the order building up at the bottom.'],
          ['Orders', 'What is still to receive, and what is already logged.'],
          ['Inventory', 'Your products as cards, with their signal.'],
          ['Assistant', 'The [AI assistant](/docs/tutorial-datos-y-analisis/asistente).'],
          ['More', '"All screens": the rest of the menu, the language and theme preferences, **Install app**, your session and the legal documents.'],
        ] },
        { t: 'p', text: 'Each screen\'s header carries the [voice mode](/docs/asistente/modo-de-voz) microphone: with it you open screens and ask questions without typing.' },
        { t: 'p', text: 'The installed app also carries shortcuts to the Purchasing Panel, Orders and Inventory (long-press the icon on Android).' },
        { t: 'h2', id: 'offline', text: 'Offline' },
        { t: 'p', text: 'StockAI needs the internet to show your inventory: your figures are not stored on the phone, so you never decide on stale data. If you open the app with no connection you will see a "No connection" page with a **Retry** button.' },
      ],
    },
  },
}
