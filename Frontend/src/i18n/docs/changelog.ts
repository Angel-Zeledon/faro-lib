// Help center — "Novedades" / "What's new". User-facing release notes built
// from CHANGELOG.md ("Unreleased") and the commit log; one release block per
// commit date, newest first. Dates are the commit dates, not guesses.
import type { DocSectionContent } from '@/i18n/docs/types'

export const CHANGELOG: DocSectionContent<'novedades'> = {
  es: {
    novedades: {
      title: 'Novedades',
      description:
        'Lo que cambió en StockAI, de lo más reciente a lo más antiguo, contado desde lo que ves en pantalla.',
      blocks: [
        { t: 'p', text: 'Aquí anotamos los cambios que notas al usar StockAI: pantallas nuevas, reglas que cambiaron y errores corregidos que movían tus números. Cada bloque lleva la fecha en que el cambio entró al producto.' },
        { t: 'release', date: '2026-11-15', title: 'Cada cosa en un solo lugar', items: [
          '**La orden de compra se arma en el carrito del [Panel de compras](/docs/tutorial-compras/panel-de-compras).** Inventario ya no tiene «Exportar OC» ni «Exportar OC (editada)», y su columna de cantidad a pedir es solo de lectura; donde estaban, el menú ofrece «Ir al Panel de Compras». El botón «Crear pedido» de cada producto sigue igual.',
          '**Un solo importador de stock:** «Importar stock (CSV)» e «Importar CSV →» en Inventario abren el asistente de importación de [Configurar inventario](/docs/tutorial-inventario/configurar-inventario), con mapeo de columnas, Excel y el aviso de sincronización.',
          '**«¿Y si…?» vive en [Escenarios](/docs/tutorial-datos-y-analisis/escenarios).** El ícono «Simular escenarios» de cada producto (y su botón en la hoja del producto en el celular) lleva allí, en lugar de abrir unos deslizadores que solo aproximaban la cantidad.',
          '**Tu plan y su pago están en [Mi cuenta](/docs/tutorial-administracion/mi-cuenta#plan-and-payment)**, tarjeta «Plan y pago». La pantalla Facturación ya no aparece en Configuración; solo queda como la página a la que vuelves después de pagar.',
        ] },
        { t: 'release', date: '2026-11-11', title: 'StockAI dentro de Claude y ChatGPT', items: [
          '**Agrega StockAI como conector** en claude.ai, Claude Desktop o ChatGPT con su dirección, inicia sesión y aprueba el acceso en la página de autorización: consultar, o consultar y modificar. Ver [Claude y ChatGPT](/docs/integraciones/claude-y-chatgpt).',
          '**El asistente conectado alcanza toda la API**, con candados: con acceso de consulta no cambia nada, y lo que no se deshace (enviar una orden, sobrescribir stock, eliminar) solo ocurre después de que confirmas.',
          '**«Aplicaciones conectadas»** en Automatización → API Keys muestra cada asistente conectado y permite desconectarlo.',
          '**Modo de voz sin palabra de activación:** el micrófono enciende la escucha y todo lo que dices es una orden; nunca se apaga solo por silencio.',
        ] },
        { t: 'release', date: '2026-11-10', title: 'Modo de voz', items: [
          '**Usa StockAI hablando:** abre pantallas, pulsa botones, llena campos, cambia tema o idioma y pregunta por tus datos; las respuestas se leen en voz alta con un enlace para ir ahí. Lo que cambia datos espera tu «sí», y lo que no se deshace nunca se confirma por voz. En español, inglés y portugués. Ver [Modo de voz](/docs/asistente/modo-de-voz).',
          'Si tu empresa usa su propia cuenta de OpenAI, la voz se transcribe con esa llave y entiende mejor los nombres de tus productos. Cada plan tiene un tope diario de uso de voz con IA.',
          '**El menú cambia de orden:** Panel de compras, Asistente IA, Pronósticos, Pedidos, Inventario y Proveedores. Mensajes y «Qué ha pasado» se ocultan en una empresa de una sola persona.',
          'Inicio de sesión y registro ofrecen **ES | EN | PT**, y solo muestran los accesos con Google, Microsoft o Apple que la instalación tiene activos.',
        ] },
        { t: 'release', date: '2026-11-09', title: 'Ventas al día solas, plan con restricciones y consejos', items: [
          '**Ventas conectadas a tu base de datos:** en [Fuentes de datos](/docs/tutorial-datos-y-analisis/archivos#sales-sync), «Mantener las ventas al día» relee los últimos días cada 1 a 24 horas y puede actualizar el pronóstico solo. Entran ventas nuevas, correcciones y anulaciones sin subir archivos.',
          '**[Plan con restricciones](/docs/tutorial-compras/panel-de-compras#constrained-plan)** en el Panel de compras: ajusta todas las recomendaciones juntas a tu presupuesto, mínimos, cajas, escalas de precio, pedido mínimo del proveedor, contenedores y envíos compartidos. Los datos nuevos del proveedor (pedido mínimo, capacidad y costo por envío) y del producto (unidades por caja, volumen, peso) se cargan en sus fichas.',
          '**[Consejos para hoy](/docs/tutorial-compras/panel-de-compras#advice)** en el Panel y en la alerta de la mañana: lo que tus datos dicen además de qué pedir, con las cifras verificadas.',
          '**Decisiones de compra calificadas** en [Precisión](/docs/tutorial-datos-y-analisis/precision#decisions): si el stock aguantó hasta que llegó cada orden, con cuánta cobertura llegó y si el proveedor cumplió.',
          '**[¿Y si hubieras comprado con StockAI?](/docs/tutorial-datos-y-analisis/impacto#what-if)** en Impacto: una simulación con tus propias ventas de los últimos meses, rotulada como tal.',
        ] },
        { t: 'release', date: '2026-11-03', title: 'Mis ventas y Fuentes de datos, y la app en portugués', items: [
          '**Mis ventas y Fuentes de datos son dos pantallas**, cada una con su lugar en el menú. Mis ventas pone primero la zona para soltar el archivo, ofrece **velocidad del entrenamiento** (Rápido, Equilibrado, Más preciso) y deja seguir usando la app mientras entrena, con la opción de subir tu inventario en ese rato.',
          '**Agregar ventas a un archivo** en lugar de reemplazarlo: las líneas repetidas de un día y producto se suman y los días que el archivo cubre reemplazan lo guardado de ese producto en ese rango (lo de fuera del rango no se toca).',
          '**Programaciones más libres:** cualquier día y hora, modo rápido para cada día y una rutina que primero actualiza el stock y trae las ventas nuevas. Una carpeta de archivos también puede ser un enlace (Google Drive, OneDrive, Dropbox).',
          '**Vaciar el inventario o desactivar todos los proveedores** después de una carga equivocada, con una sola posibilidad de deshacer.',
          '**La app en portugués (Brasil)**, elegible en Mi cuenta y en el inicio de sesión.',
          '**Escenarios** muestra la demanda periodo a periodo y explica en una frase por qué el pedido cambia; producto, categoría y proveedor se eligen de una lista. **Impacto** pasa a ser una pestaña junto a Pedidos. El buscador de **Configuración** encuentra cualquier pantalla por palabras.',
        ] },
        { t: 'release', date: '2026-11-02', title: 'Planes Gratis, Pro y Max, y pago con ONVO', items: [
          '**Tres planes públicos** — Gratis, Pro y Max — más el corporativo cotizado. La API, el MCP y las alertas por WhatsApp empiezan en Pro. Ver [Planes y límites](/docs/administracion/limites-del-plan).',
          'Donde la instalación tiene pagos en línea, Pro y Max se contratan con tarjeta (Stripe), Link, PayPal o **tarjeta (ONVO)**, cuyo recuadro de pago se abre dentro de StockAI. Ver [Plan y pago](/docs/tutorial-administracion/mi-cuenta#plan-and-payment).',
        ] },
        { t: 'release', date: '2026-10-22', title: 'Stock desde una carpeta y órdenes hacia tu ERP', items: [
          '**Stock por carpeta:** el archivo que tu ERP deja en una carpeta SFTP o S3 se convierte en stock con vista previa y freno de seguridad. Ver [Sincronización](/docs/tutorial-inventario/sincronizacion).',
          '**Exportar al ERP** en [Pedidos](/docs/tutorial-compras/pedidos#erp): las órdenes aprobadas salen como archivo o como feed para tu sistema, y guardan la referencia que les dé el ERP.',
          '**Sandbox para desarrolladores**, clientes generados para la API y plantillas para automatizaciones sin código. Ver [API paso a paso](/docs/api-paso-a-paso/empezar).',
        ] },
        { t: 'release', date: '2026-10-13', title: 'Tu propio modelo de IA', items: [
          'Una empresa puede usar su propia cuenta de OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek o un servidor compatible para el asistente y las demás funciones de IA, con el costo estimado de su uso. Ver [Modelo de IA](/docs/tutorial-administracion/modelo-ia).',
        ] },
        { t: 'release', date: '2026-10-12', title: 'Existencias al día desde tu base de datos', items: [
          '**[Sincronización de inventario](/docs/tutorial-inventario/sincronizacion):** StockAI lee el stock de tu base de datos (incluida MongoDB) o lo recibe de tu sistema, con vista previa, freno de seguridad, recetas para ERP conocidos y un indicador de frescura en Inventario.',
        ] },
        { t: 'release', date: '2026-10-06', title: 'Funciones para empresas con varias áreas', items: [
          'Centros de costo y cadenas de aprobación ([Aprobaciones](/docs/tutorial-compras/aprobaciones)), aprobar o rechazar desde un enlace ([Aprobar por enlace](/docs/tutorial-acceso-y-portales/aprobar-por-enlace)), filiales con vistas consolidadas ([Organización](/docs/tutorial-administracion/organizacion)), [Consenso](/docs/tutorial-datos-y-analisis/consenso) de la demanda entre áreas, [Reportes programados](/docs/tutorial-administracion/reportes-programados) por correo y el [Portal del cliente](/docs/tutorial-acceso-y-portales/portal-del-cliente).',
          'Seguridad de la cuenta: verificación en dos pasos, roles a medida, políticas de sesión y contraseña, y tasas de cambio para órdenes en otra moneda. Ver [Usuarios](/docs/tutorial-administracion/usuarios) y [Mi cuenta](/docs/tutorial-administracion/mi-cuenta).',
        ] },
        { t: 'release', date: '2026-10-02', title: 'Ingreso con Google, Apple y Facebook, y documentos legales', items: [
          '**Ingreso con Google, Apple o Facebook**, opcional: aparece solo en las instalaciones que lo activan. Si ya tienes cuenta con el mismo correo, se vincula a ella. Ver [Crear tu cuenta](/docs/primeros-pasos/crear-tu-cuenta#screen).',
          '**Términos del servicio, Política de privacidad, Cookies y Aviso legal**, publicados y enlazados desde la página principal y la app. Al crear una cuenta ahora hay que aceptar los términos y la privacidad.',
          '**Un estante vacío sin demanda ya no es Sobrestock.** Un producto sin stock y sin ventas previstas ahora sale como OK.',
          '**Referencia de la API** rediseñada: cada endpoint con su barra de petición y ejemplos en cURL, JavaScript y Python, en [Desarrolladores](/desarrolladores).',
          'Abrir Mi cuenta ya no devuelve el tema y el idioma a los que tenías antes; el registro de actividad de Mi cuenta se muestra traducido.',
        ] },
        { t: 'release', date: '2026-10-01', title: 'StockAI en el celular, cuenta de prueba y reglas del semáforo', items: [
          '**StockAI funciona como app en el celular.** Barra de pestañas abajo (Panel, Pedidos, Inventario, Asistente y Más) y todas las pantallas rehechas para el teléfono: compras, pedidos, inventario, proveedores, ventas, fuentes de datos, análisis y cuenta. Ver [Instalar la app](/docs/primeros-pasos/instalar-la-app).',
          '**Se instala desde el navegador** con el botón «Instalar app» (en iPhone, desde Compartir → «Agregar a inicio»), y se abre directo en el Panel de compras.',
          '**Cuenta de prueba de 24 horas sin registro** desde la página principal, con datos de ejemplo ya analizados. Ver [Cuenta de prueba](/docs/primeros-pasos/crear-tu-cuenta#trial-account).',
          '**Los cortes del semáforo se pueden cambiar** en Configurar inventario, «Reglas del semáforo»: cuándo un producto pasa a Pedir YA y desde cuándo es Sobrestock, para toda la empresa, una categoría o un proveedor, con una vista previa de cuántos productos cambian. Ver [El semáforo](/docs/conceptos/semaforo).',
          '**Las órdenes de compra se pueden marcar como pagadas** y **cancelar** (y reabrir). Una orden cancelada deja de contar como en camino. Ver [Pedidos](/docs/tutorial-compras/pedidos).',
          '**Un pedido es una sola orden.** Si guardas dos veces el mismo pedido (por ejemplo, porque falló la conexión), StockAI te devuelve la orden ya guardada en vez de crear otra. Y toda orden abierta cuenta como en camino, la hayas enviado desde StockAI o no.',
          '**Un asistente en la aplicación.** El Asistente IA responde con los datos de tu cuenta — qué pedir, qué está atrasado, cómo vienen tus proveedores — y solo lee: no crea ni cambia nada. Ver [Asistente IA](/docs/tutorial-datos-y-analisis/asistente).',
          '**Todo lo que haces en la app se puede hacer por la API** con una llave, con su consumo medido. Ver [API](/docs/integraciones/api).',
          'Correcciones en los cálculos: el plan cubre hasta que llega el pedido siguiente; un traslado entre bodegas mueve lo que falta y no un múltiplo de la compra mínima; un producto que no vendió ya no deja en cero la precisión de toda la actualización; el panel «Ver por qué», el desglose y el simulador muestran cifras que suman; el resumen mensual avisa cuando el total de compras solo cubre las líneas con costo.',
        ] },
        { t: 'release', date: '2026-09-30', title: 'Ahora somos StockAI, y pronósticos más exactos', items: [
          '**El producto se llama StockAI** en todas las pantallas, correos, mensajes de WhatsApp y manuales.',
          '**Servidor MCP de solo lectura**: un asistente de IA compatible (por ejemplo Claude) puede consultar tu cuenta con una llave de API y preguntar qué comprar hoy. Ver [MCP](/docs/api-paso-a-paso/mcp).',
          '**Deshacer en Pedidos:** «Deshacer recepción» devuelve las unidades y quita lo que esa recepción enseñó sobre el proveedor; «Deshacer envío» marca la orden como no enviada.',
          '**Vista comprador y vista técnica** en Pronósticos: la vista comprador muestra solo lo que hace falta para decidir; la técnica suma los modelos, sus métricas y la calidad de los datos. Ver [Pronósticos](/docs/tutorial-datos-y-analisis/pronosticos).',
          '**Nuevas vistas en Inventario:** Dinero parado, Pronóstico en dinero, Costos al alza, Margen que se achica y Costo de ignorar.',
          '**La variabilidad del tiempo de entrega de cada proveedor ahora cuenta** en el stock de seguridad. Antes se pedía en la ficha del proveedor y no se usaba. Con proveedores irregulares, el colchón y la cantidad sugerida suben. Ver [Stock de seguridad](/docs/conceptos/stock-de-seguridad).',
          '**Pronósticos más exactos:** el modelo que pronostica ahora aprende de todo tu historial (antes algunos se quedaban con el 80 %); los productos de venta intermitente ya no se pronostican de más; y el modelo de temporadas ya no inventa un ciclo anual cuando tienes menos de un año de historia.',
          'Cuando un producto de venta intermitente no puede sostener el nivel de servicio pedido, el panel lo dice junto al porcentaje.',
          'El país de feriados viene ahora en Costa Rica por defecto al subir ventas.',
          '**Se retiraron las integraciones con Alegra y Siigo** y la pantalla Integraciones: nunca se habían probado con una cuenta real. Tus datos siguen entrando como archivo, por una fuente SQL o por la API.',
        ] },
        { t: 'release', date: '2026-09-16', title: '«Qué ha pasado» y una importación que pregunta', items: [
          '**Nueva pantalla «Qué ha pasado»** con todo lo que StockAI hizo en tu cuenta y por qué: entrenamientos, órdenes generadas, enviadas o no enviadas, stock importado, mermas, traslados, topes del plan, usuarios y llaves de API. Lo crítico y lo que pide atención llega también a la campana. Ver [Qué ha pasado](/docs/tutorial-administracion/actividad).',
          '**La importación de inventario pregunta** si `1.250` es mil doscientos cincuenta o uno coma veinticinco, en vez de adivinar; muestra las filas leídas antes de guardar, y ofrece «No sobrescribir lo que corregí a mano».',
        ] },
      ],
    },
  },
  en: {
    novedades: {
      title: "What's new",
      description:
        'What changed in StockAI, newest first, described from what you see on screen.',
      blocks: [
        { t: 'p', text: 'Here we note the changes you notice when using StockAI: new screens, rules that changed and fixed defects that moved your numbers. Each block carries the date the change reached the product.' },
        { t: 'release', date: '2026-11-15', title: 'Each thing in one place', items: [
          '**The purchase order is made in the [Purchasing Panel](/docs/tutorial-compras/panel-de-compras) cart.** Inventory no longer has "Export PO" or "Export PO (edited)", and its quantity-to-order column is read-only; in their place the menu offers "Go to the Purchasing Panel". Each product\'s "Create order" button stays.',
          '**One stock importer:** "Import stock (CSV)" and "Import CSV →" in Inventory open the import wizard of [Set up inventory](/docs/tutorial-inventario/configurar-inventario), with column mapping, Excel and the sync notice.',
          '**"What if" lives in [Scenarios](/docs/tutorial-datos-y-analisis/escenarios).** Each product\'s "Simulate scenarios" icon (and its button in the phone\'s product sheet) goes there, instead of opening sliders that only approximated the quantity.',
          '**Your plan and its payment are in [My account](/docs/tutorial-administracion/mi-cuenta#plan-and-payment)**, "Plan and payment" card. The Billing screen no longer shows in Settings; it remains only as the page you come back to after paying.',
        ] },
        { t: 'release', date: '2026-11-11', title: 'StockAI inside Claude and ChatGPT', items: [
          '**Add StockAI as a connector** in claude.ai, Claude Desktop or ChatGPT with its address, sign in and approve the access on the authorization page: read only, or read and change. See [Claude and ChatGPT](/docs/integraciones/claude-y-chatgpt).',
          '**The connected assistant reaches the whole API**, with locks: with read access it changes nothing, and what cannot be undone (sending an order, overwriting stock, deleting) only happens after you confirm.',
          '**"Connected apps"** in Automation → API Keys shows each connected assistant and lets you disconnect it.',
          '**Voice mode without a wake word:** the microphone starts listening and everything you say is a command; it never turns itself off for silence.',
        ] },
        { t: 'release', date: '2026-11-10', title: 'Voice mode', items: [
          '**Use StockAI by talking:** open screens, press buttons, fill in fields, change theme or language and ask about your data; answers are read out loud with a link to go there. What changes data waits for your "yes", and what cannot be undone is never confirmed by voice. In Spanish, English and Portuguese. See [Voice mode](/docs/asistente/modo-de-voz).',
          'If your company uses its own OpenAI account, voice is transcribed with that key and understands your product names better. Each plan has a daily ceiling for voice use with AI.',
          '**The menu changes order:** Purchasing Panel, AI assistant, Forecasts, Orders, Inventory and Suppliers. Messages and "What happened" are hidden in a one-person company.',
          'Sign-in and sign-up offer **ES | EN | PT**, and show only the Google, Microsoft or Apple sign-ins the installation has turned on.',
        ] },
        { t: 'release', date: '2026-11-09', title: 'Sales up to date on their own, a constrained plan and advice', items: [
          '**Sales connected to your database:** in [Data sources](/docs/tutorial-datos-y-analisis/archivos#sales-sync), "Keep sales up to date" re-reads the last days every 1 to 24 hours and can update the forecast by itself. New sales, corrections and cancellations come in without uploading files.',
          '**[Constrained plan](/docs/tutorial-compras/panel-de-compras#constrained-plan)** on the Purchasing Panel: fits all the recommendations together to your budget, minimums, cases, price breaks, supplier minimum order, containers and shared shipments. The new supplier data (minimum order, capacity and cost per shipment) and product data (units per case, volume, weight) are entered on their records.',
          '**[Advice for today](/docs/tutorial-compras/panel-de-compras#advice)** on the Panel and in the morning alert: what your data says besides what to order, with the figures checked.',
          '**Purchase decisions graded** in [Accuracy](/docs/tutorial-datos-y-analisis/precision#decisions): whether stock lasted until each order arrived, how much cover it landed with and whether the supplier was on time.',
          '**[What if you had bought with StockAI?](/docs/tutorial-datos-y-analisis/impacto#what-if)** in Impact: a simulation with your own sales of the last months, labelled as such.',
        ] },
        { t: 'release', date: '2026-11-03', title: 'My sales and Data sources, and the app in Portuguese', items: [
          '**My sales and Data sources are two screens**, each with its own place in the menu. My sales puts the drop zone first, offers a **training speed** (Fast, Balanced, More accurate) and lets you keep using the app while it trains, with the option to upload your inventory meanwhile.',
          '**Add sales to a file** instead of replacing it: repeated lines of a day and product are added up and the days the file covers replace what was stored for that product in that range (anything outside the range is untouched).',
          '**Freer schedules:** any day and time, a fast daily mode and a routine that first updates stock and brings in new sales. A file drop can also be a link (Google Drive, OneDrive, Dropbox).',
          '**Clear the stock or deactivate all suppliers** after a wrong upload, with one chance to undo.',
          '**The app in Portuguese (Brazil)**, chosen in My account and on the sign-in page.',
          '**Scenarios** shows demand period by period and explains in one sentence why the order changes; product, category and supplier are picked from a list. **Impact** becomes a tab next to Orders. The **Settings** search finds any screen by words.',
        ] },
        { t: 'release', date: '2026-11-02', title: 'Free, Pro and Max plans, and paying with ONVO', items: [
          '**Three public plans** — Free, Pro and Max — plus quoted Corporate. The API, MCP and WhatsApp alerts start on Pro. See [Plans and limits](/docs/administracion/limites-del-plan).',
          'Where the installation has online payments, Pro and Max are bought by card (Stripe), Link, PayPal or **card (ONVO)**, whose payment frame opens inside StockAI. See [Plan and payment](/docs/tutorial-administracion/mi-cuenta#plan-and-payment).',
        ] },
        { t: 'release', date: '2026-10-22', title: 'Stock from a folder and orders out to your ERP', items: [
          '**Stock by file drop:** the file your ERP leaves in an SFTP or S3 folder becomes stock, with a preview and a safety brake. See [Stock sync](/docs/tutorial-inventario/sincronizacion).',
          '**Export to ERP** in [Orders](/docs/tutorial-compras/pedidos#erp): approved orders go out as a file or a feed for your system, and keep the reference your ERP gives them.',
          '**Developer sandbox**, generated API clients and templates for no-code automations. See [API step by step](/docs/api-paso-a-paso/empezar).',
        ] },
        { t: 'release', date: '2026-10-13', title: 'Your own AI model', items: [
          'A company can use its own OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek account or a compatible server for the assistant and the other AI features, with the estimated cost of its use. See [AI model](/docs/tutorial-administracion/modelo-ia).',
        ] },
        { t: 'release', date: '2026-10-12', title: 'Stock kept up to date from your database', items: [
          '**[Stock sync](/docs/tutorial-inventario/sincronizacion):** StockAI reads stock from your database (MongoDB included) or receives it from your system, with a preview, a safety brake, recipes for known ERPs and a freshness indicator in Inventory.',
        ] },
        { t: 'release', date: '2026-10-06', title: 'Features for companies with several areas', items: [
          'Cost centers and approval chains ([Approvals](/docs/tutorial-compras/aprobaciones)), approving or rejecting from a link ([Approve by link](/docs/tutorial-acceso-y-portales/aprobar-por-enlace)), subsidiaries with consolidated views ([Organization](/docs/tutorial-administracion/organizacion)), demand [Consensus](/docs/tutorial-datos-y-analisis/consenso) across areas, [Scheduled reports](/docs/tutorial-administracion/reportes-programados) by email and the [Customer portal](/docs/tutorial-acceso-y-portales/portal-del-cliente).',
          'Account security: two-step verification, custom roles, session and password policies, and exchange rates for orders in another currency. See [Users](/docs/tutorial-administracion/usuarios) and [My account](/docs/tutorial-administracion/mi-cuenta).',
        ] },
        { t: 'release', date: '2026-10-02', title: 'Sign-in with Google, Apple and Facebook, and legal documents', items: [
          '**Sign-in with Google, Apple or Facebook**, optional: it only appears on installations that switch it on. If you already have an account with the same email, it is linked to it. See [Create your account](/docs/primeros-pasos/crear-tu-cuenta#screen).',
          '**Terms of Service, Privacy Policy, Cookies and Legal notice**, published and linked from the home page and the app. Creating an account now requires accepting the terms and the privacy policy.',
          '**An empty shelf with no demand is no longer Overstock.** A product with no stock and no forecast sales now shows as OK.',
          '**API reference** redesigned: every endpoint with its request bar and examples in cURL, JavaScript and Python, under [Developers](/desarrolladores).',
          'Opening My account no longer reverts your theme and language; the activity log on My account is shown translated.',
        ] },
        { t: 'release', date: '2026-10-01', title: 'StockAI on your phone, trial accounts and stock signal rules', items: [
          '**StockAI works as an app on your phone.** A tab bar at the bottom (Panel, Orders, Inventory, Assistant and More), and every screen rebuilt for the phone: purchasing, orders, inventory, suppliers, sales, data sources, analysis and account. See [Install the app](/docs/primeros-pasos/instalar-la-app).',
          '**It installs from the browser** with the "Install app" button (on iPhone, via Share → "Add to Home Screen"), and opens straight on the Purchasing Panel.',
          '**24-hour trial account with no sign-up** from the home page, with sample data already analysed. See [Trial account](/docs/primeros-pasos/crear-tu-cuenta#trial-account).',
          '**The stock signal cut-offs can be changed** under Set up inventory, "Stock signal rules": when a product turns Order NOW and from when it is Overstock, for the whole company, a category or a supplier, with a preview of how many products change. See [The stock signal](/docs/conceptos/semaforo).',
          '**Purchase orders can be marked as paid** and **cancelled** (and reopened). A cancelled order no longer counts as on its way. See [Orders](/docs/tutorial-compras/pedidos).',
          '**One cart is one order.** If you save the same cart twice (for example because the connection dropped), StockAI returns the order already saved instead of creating another. And every open order counts as on its way, whether or not you sent it from StockAI.',
          '**An assistant in the app.** The AI assistant answers from your account\'s data — what to order, what is late, how your suppliers are doing — and only reads: it creates and changes nothing. See [AI assistant](/docs/tutorial-datos-y-analisis/asistente).',
          '**Everything you do in the app can be done through the API** with a key, with its usage metered. See [API](/docs/integraciones/api).',
          'Calculation fixes: the plan covers until the next order arrives; a transfer between warehouses moves what is missing, not a multiple of the minimum order; a product that did not sell no longer zeroes the accuracy of the whole update; the "Why?" panel, the breakdown and the simulator show figures that add up; the monthly recap warns when the purchase total only covers the lines with a cost.',
        ] },
        { t: 'release', date: '2026-09-30', title: 'We are now StockAI, and more accurate forecasts', items: [
          '**The product is called StockAI** on every screen, email, WhatsApp message and manual.',
          '**Read-only MCP server**: a compatible AI assistant (Claude, for example) can query your account with an API key and ask what to buy today. See [MCP](/docs/api-paso-a-paso/mcp).',
          '**Undo under Orders:** "Undo reception" takes the units back out and removes what that reception taught about the supplier; "Undo send" marks the order as not sent.',
          '**Buyer view and technical view** on Forecasts: the buyer view shows only what you need to decide; the technical one adds the models, their metrics and the data quality. See [Forecasts](/docs/tutorial-datos-y-analisis/pronosticos).',
          '**New Inventory views:** dead capital, forecast in money, rising costs, shrinking margin and the cost of ignoring a recommendation.',
          '**Each supplier\'s lead-time variability now counts** in the safety stock. It used to be asked for on the supplier card and never used. With irregular suppliers, the cushion and the suggested quantity go up. See [Safety stock](/docs/conceptos/stock-de-seguridad).',
          '**More accurate forecasts:** the forecasting model now learns from your whole history (some used to stop at 80% of it); slow, intermittent products are no longer over-forecast; and the seasonal model no longer invents a yearly cycle when you have less than a year of history.',
          'When an intermittent product cannot hold the requested service level, the panel says so next to the percentage.',
          'The holiday country now starts on Costa Rica when you upload sales.',
          '**The Alegra and Siigo integrations were retired**, along with the Integrations screen: they had never been tested against a real account. Your data still comes in as a file, through an SQL source or through the API.',
        ] },
        { t: 'release', date: '2026-09-16', title: '"What happened" and an import that asks', items: [
          '**New "What happened" screen** with everything StockAI did on your account and why: trainings, orders generated, sent or not sent, stock imported, shrinkage, transfers, plan ceilings, users and API keys. Anything critical or needing attention also reaches the bell. See [What happened](/docs/tutorial-administracion/actividad).',
          '**The inventory import asks** whether `1.250` is one thousand two hundred fifty or one point twenty-five instead of guessing; it shows the rows it read before saving, and offers "Do not overwrite what I corrected by hand".',
        ] },
      ],
    },
  },
}
