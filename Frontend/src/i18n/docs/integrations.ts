// Help center — Integraciones: API, MCP, SQL sources, WhatsApp and email.
// Every figure was read from the code on 2026-10-02:
//   backend/auth/api_key_auth.py        120 calls/min per key, daily window per key
//   backend/entitlements/plans.py       API/MCP/WhatsApp alerts paid-only; Full: 3 keys, 2000 calls/day/key; corporate unlimited
//   backend/api/public_surface.py       which routes a key can and cannot reach
//   backend/api/openapi_public.py       envelope (`data`) and error shape (`error_code`)
//   backend/mcp/                        the MCP tools (the API's actions; full list in src/data/mcp-tools.json)
//   backend/api/v1/mcp.py               POST /mcp, GET /mcp answers 405
//   backend/datasources/service.py      engines, 30 s statement timeout, snapshot
//   backend/config.py                   sql_materialize_max_rows = 500_000
//   backend/notifications/email.py      Resend first, SMTP fallback; platform mail
//   backend/api/v1/messages.py          DM heads-up: WhatsApp, then SMS
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

const PLANNING_CURL = `curl https://<tu-dominio>/api/v1/planning \\
  -H "Authorization: Bearer sk_live_..."`

const PLANNING_CURL_EN = `curl https://<your-domain>/api/v1/planning \\
  -H "Authorization: Bearer sk_live_..."`

export const INTEGRATIONS: DocSectionContent<DocPageIdOf<'integraciones'>> = {
  es: {
    'integraciones/api': {
      title: 'La API de StockAI',
      nav: 'API',
      description:
        'Conecta tu ERP, tu punto de venta o tu propio sistema a StockAI con una API key: el mismo trabajo que haces en la app, ' +
        'sin que nadie la abra.',
      blocks: [
        { t: 'note', tone: 'info', text: 'La API viene en los planes Pro, Max y Corporativo y en las cuentas de prueba (una llave y 200 llamadas al día). En el plan gratuito no hay llaves: la pantalla [API](app:/api) muestra la función bloqueada y cómo escribirnos. El recorrido completo está en [API paso a paso](/docs/api-paso-a-paso/empezar).' },
        { t: 'p', text: 'La API sirve para que otro sistema haga lo que tú harías a mano: subir el export de ventas, pedir un recálculo, leer el semáforo y registrar la orden de compra. Esta página explica cómo funciona sin entrar en código; la referencia completa, endpoint por endpoint y con ejemplos, está en [la documentación para desarrolladores](/desarrolladores).' },
        { t: 'h2', id: 'keys', text: 'Las llaves de API' },
        { t: 'p', text: 'Una llave se crea en [Automatización](app:/automatizacion), pestaña «API Keys», con «Generar key». Le pones un nombre para reconocerla (por ejemplo «Integración ERP») y eliges qué puede hacer:' },
        { t: 'dl', items: [
          ['Solo leer', 'Actúa como un usuario de **solo lectura**: consulta el semáforo, los pronósticos, tus fuentes de datos y el estado de un entrenamiento, pero no cambia nada.'],
          ['Leer y escribir', 'Actúa como un **analista**: además sube archivos, encola entrenamientos y registra órdenes de compra.'],
        ] },
        { t: 'p', text: 'La llave completa empieza por `sk_live_` y **se muestra una sola vez**, al crearla. StockAI no la guarda en ningún lado donde se pueda volver a leer: si la pierdes, crea otra y revoca la anterior. Revocar es inmediato; lo que estuviera usando esa llave deja de funcionar en la siguiente llamada.' },
        { t: 'note', tone: 'info', text: 'La cuenta puede tener un tope de llaves. Ver [Planes y límites](/docs/administracion/limites-del-plan).' },
        { t: 'h2', id: 'calling', text: 'Cómo se hace una llamada' },
        { t: 'p', text: 'Todas las rutas cuelgan de `/api/v1` en el dominio de tu instalación, y la llave va en la cabecera `Authorization`:' },
        { t: 'code', text: PLANNING_CURL },
        { t: 'p', text: 'Esa llamada devuelve `active_session_id`, la actualización con la que se calcula hoy el semáforo. Pídela cada vez en lugar de guardarla: cambia cada vez que se entrena una actualización nueva.' },
        { t: 'p', text: 'Las respuestas correctas traen tu contenido dentro de `data`. Los errores traen un `error_code` estable y un texto en inglés en `detail`. Si tu sistema necesita decidir qué hacer ante un error, que lo decida por `error_code`: el texto puede cambiar de redacción, el código no.' },
        { t: 'h2', id: 'limits', text: 'Límites y consumo' },
        { t: 'ul', items: [
          '**120 llamadas por minuto por llave**.',
          'Al pasarte recibes un `429` con la cabecera `Retry-After`, que dice cuántos segundos esperar antes de reintentar.',
          'Cada llamada que pasa todos los controles suma uno al consumo del día de esa llave. Las llamadas rechazadas no cuentan. Un administrador ve el consumo por clave y por día en la pantalla [API](app:/api).',
        ] },
        { t: 'h2', id: 'reach', text: 'Qué se puede hacer con una llave, y qué no' },
        { t: 'p', text: 'Con una llave puedes hacer casi todo lo que haces en la app: inventario, proveedores, pronósticos, fuentes de datos, entrenamientos, escenarios, órdenes de compra y recepciones. Hay cosas que **nunca** se alcanzan con una llave, a propósito, porque son de una persona y no de un sistema:' },
        { t: 'ul', items: [
          'Iniciar sesión, usuarios y roles, y las propias llaves de API.',
          'Preferencias personales, mensajes del equipo y conversaciones con el asistente.',
          'Exportar o borrar la cuenta, y la configuración de la instalación.',
          'Las reglas del semáforo, marcar una orden como pagada y cancelar o reabrir una orden.',
        ] },
        { t: 'p', text: 'Si lo intentas, la respuesta es `api_key_route_not_exposed`: «Esto no se puede hacer con una API key (usuarios, claves, configuración o borrado de la cuenta). Hazlo desde la app.» Si una llave de solo lectura intenta escribir, recibes `api_key_scope_insufficient`.' },
        { t: 'note', tone: 'warn', title: 'Antes de que una llave pueda mandar algo fuera', text: 'Mientras ningún administrador de la cuenta tenga el correo verificado, una llave no puede enviar nada fuera de StockAI (por ejemplo, una orden a un proveedor). Verifica el correo de un administrador primero.' },
        { t: 'h2', id: 'console', text: 'Probarla sin escribir código' },
        { t: 'p', text: 'La pantalla [API](app:/api) de la app es a la vez una guía y una consola: muestra «La URL base» de tu instalación, tiene un campo «Tu API key» donde pegas la llave (vive solo en esa pestaña) y, en cada llamada, un botón «Ejecutar» que la corre de verdad contra tu cuenta y te muestra la respuesta, y un «Ejemplo» con el mismo llamado escrito como `curl`.' },
        { t: 'shot', key: 'api', alt: 'La pantalla API de StockAI con la URL base, el campo para la llave y la lista de llamadas' },
        { t: 'note', tone: 'warn', text: '«Ejecutar» actúa sobre la cuenta de la llave que usas; con una llave real, sobre tus datos reales (para probar sin riesgo crea un [sandbox](/docs/api-paso-a-paso/sandbox-y-versiones) en Automatización → API Keys): subir un archivo reemplaza el de esa fuente y registrar una orden la hace aparecer en Pedidos. Antes de cada escritura la consola te pide confirmación y nombra la consecuencia.' },
        { t: 'h2', id: 'typical-loop', text: 'El ciclo típico de una integración' },
        { t: 'steps', items: [
          'Crea una llave «Leer y escribir».',
          'Pide `GET /planning` para saber qué actualización está activa.',
          'Sube el export de ventas más reciente sobre la fuente que ya usas.',
          'Encola el recálculo (o deja que lo haga una [programación](/docs/tutorial-administracion/automatizacion)) y consulta su estado hasta que diga `COMPLETED`.',
          'Lee el semáforo y arma la orden con la señal y la cantidad recomendada.',
          'Cuando la orden salga de verdad, regístrala en StockAI. Sin ese registro la orden no existe para StockAI y nunca se aprende el [tiempo de entrega real](/docs/conceptos/tiempo-de-entrega-aprendido) de tus proveedores.',
        ] },
        { t: 'p', text: 'Si lo que quieres no es que un sistema corra solo sino conversar con un asistente de IA (Claude, ChatGPT u otro) que consulte y haga cambios por ti, mira [MCP](/docs/api-paso-a-paso/mcp).' },
      ],
    },

    'integraciones/claude-y-chatgpt': {
      title: 'Conectar Claude o ChatGPT a StockAI',
      nav: 'Claude y ChatGPT',
      description:
        'Agrega StockAI como conector en claude.ai, Claude Desktop o ChatGPT, inicia sesión y aprueba el acceso: el asistente consulta tu cuenta y, si lo permites, hace cambios, siempre preguntándote antes de lo que no se deshace.',
      blocks: [
        { t: 'p', text: 'Con StockAI conectado, Claude o ChatGPT conversan con tu cuenta: «¿qué tengo que pedir hoy, y por qué?», «arma la orden para Distribuidora Andina», «¿qué tan preciso fue el pronóstico del mes pasado?». La conexión usa MCP, el estándar con el que estos asistentes hablan con otras aplicaciones, y entras con tu propia cuenta de StockAI: no hace falta crear una llave de API.' },
        { t: 'note', tone: 'info', title: 'Quién puede conectarlo', text: 'Cualquier persona de tu empresa, con su propia cuenta, en los planes **Pro**, **Max** y **Corporativo** (el MCP no viene en el plan gratis, ver [Planes y límites](/docs/administracion/limites-del-plan)). El asistente actúa en tu nombre: ve lo que tú ves y nunca puede más que tú.' },

        { t: 'h2', id: 'connect', text: 'Conectarlo' },
        { t: 'steps', items: [
          'En tu asistente agrega un conector personalizado (en claude.ai, «Add custom connector»; en ChatGPT, un servidor MCP propio) con esta dirección: `https://app.stockai.es/api/v1/mcp` (en una instalación propia, la dirección de tu servidor seguida de `/api/v1/mcp`).',
          'El asistente te lleva a StockAI. Si no tienes la sesión abierta, primero inicias sesión y vuelves solo a la página de autorización.',
          'Revisa la página **«{aplicación} quiere acceder a StockAI»** (ver abajo), elige el nivel de acceso y pulsa **«Permitir»**. Vuelves al asistente, ya conectado.',
        ] },
        { t: 'p', text: 'Los menús exactos de cada asistente (y de Claude Code, Cursor o VS Code, que se conectan con una llave de API) están en la guía para desarrolladores: [Desarrolladores → MCP](/desarrolladores). El detalle técnico del servidor, en [MCP paso a paso](/docs/api-paso-a-paso/mcp).' },

        { t: 'h2', id: 'consent', text: 'La página de autorización' },
        { t: 'p', text: 'En [/autorizar](app:/autorizar) StockAI te muestra quién pide entrar antes de dejarlo pasar. Dice: «Actuará en tu nombre, con tus permisos y nunca más que ellos. Permite solo aplicaciones en las que confíes.»' },
        { t: 'dl', items: [
          ['Empresa y Tu cuenta', 'A qué empresa y con qué usuario quedará conectada la aplicación.'],
          ['Responde a', 'La dirección a la que vuelve la respuesta: debe ser la del asistente que estás conectando.'],
          ['Nivel de acceso: Consultar', 'Lee tu inventario, pronósticos, pedidos y datos. No cambia nada.'],
          ['Nivel de acceso: Consultar y modificar', 'Además puede cambiar datos como lo haría un analista: registrar pedidos, ajustar inventario o lanzar entrenamientos. Solo lo ofrece si eres analista o administrador; con otro rol verás «Tu rol solo permite dar acceso de consulta».'],
          ['Permitir / Rechazar', 'Permitir conecta la aplicación; Rechazar la devuelve sin acceso.'],
        ] },
        { t: 'p', text: 'Si la solicitud venció (dura 10 minutos) o ya se respondió, la página lo dice y te pide empezar de nuevo desde el asistente. Si la aplicación pide responder a una dirección que no registró, StockAI no continúa.' },

        { t: 'h2', id: 'what-it-can-do', text: 'Qué puede hacer el asistente' },
        { t: 'ul', items: [
          'Todo lo que hace la API pública de StockAI: tiene herramientas listas para el trabajo diario (qué pedir hoy, estado del inventario, órdenes, proveedores, precisión del pronóstico) y puede buscar y usar cualquier otra operación de la API.',
          'Con **Consultar**, solo lee. Con **Consultar y modificar**, puede crear y cambiar como un analista, y solo mientras tú sigas siendo analista o administrador. Solo ve las bodegas que tú ves.',
          'Lo que no se deshace — enviar o registrar una orden, sobrescribir el stock, eliminar — no se hace sin una confirmación explícita: el asistente primero te dice qué pasaría y lo hace solo si le contestas que sí.',
          'Nunca administra usuarios, llaves, la configuración de la cuenta ni la de la instalación.',
          'Cada llamada cuenta en el consumo de la API de tu empresa y cada cambio queda en el registro de actividad, a tu nombre.',
        ] },

        { t: 'h2', id: 'disconnect', text: 'Ver y desconectar' },
        { t: 'p', text: 'En [Automatización](/docs/tutorial-administracion/automatizacion#connected-apps), pestaña **API Keys**, la tarjeta **«Aplicaciones conectadas»** lista cada asistente conectado, quién lo aprobó, con qué acceso y cuándo se usó por última vez. **«Desconectar»** le quita el acceso en el acto; cada persona desconecta las suyas y un administrador, las de cualquiera. También deja de funcionar si tu usuario se desactiva.' },
        { t: 'note', tone: 'info', text: 'Qué datos lee el asistente y adónde van está en [Privacidad del asistente](/docs/asistente/privacidad-del-asistente#mcp): una vez conectado, el asistente lee tus datos en su propio servicio (Anthropic u OpenAI), según las condiciones de tu cuenta con ellos.' },
      ],
    },

    'integraciones/fuentes-sql': {
      title: 'Fuentes de datos SQL',
      nav: 'Fuentes SQL',
      description:
        'Si tus ventas viven en una base de datos, StockAI puede consultarla directamente desde Fuentes de datos y guardar el resultado como un archivo de ventas.',
      blocks: [
        { t: 'p', text: 'Además de subir un CSV o un Excel, puedes conectar StockAI a la base de datos de tu sistema, escribir la consulta que trae tus ventas y usar el resultado para entrenar. Se hace en **Fuentes de datos** ([/archivos](app:/archivos)), la pantalla de tus archivos y conexiones (ver [Fuentes de datos](/docs/tutorial-datos-y-analisis/archivos)).' },
        { t: 'h2', id: 'engines', text: 'Bases de datos compatibles' },
        { t: 'table', head: ['Motor', 'Puerto por defecto'], rows: [
          ['PostgreSQL', '5432'],
          ['MySQL', '3306'],
          ['SQL Server', '1433'],
          ['Oracle', '1521'],
        ] },
        { t: 'p', text: 'También puedes conectar **MongoDB**, pero solo para [sincronizar el stock](/docs/tutorial-inventario/sincronizacion): una conexión MongoDB no tiene editor de consultas ni sirve para traer ventas.' },
        { t: 'h2', id: 'connect', text: 'Crear la conexión' },
        { t: 'steps', items: [
          'En Fuentes de datos, pulsa «Nueva fuente de datos» y elige «Base de datos SQL».',
          'Escribe un nombre, elige el «Motor» y llena servidor, puerto, base de datos, usuario y contraseña.',
          'Pulsa «Crear conexión» y luego «Probar conexión»: debe decir «Conexión exitosa». Mientras no la pruebes, la fuente no se puede consultar.',
        ] },
        { t: 'note', tone: 'info', text: 'Usa un usuario de base de datos que solo pueda leer. StockAI ejecuta únicamente las consultas que tú escribes y no crea, cambia ni borra nada por su cuenta, pero un usuario de solo lectura garantiza que una consulta mal escrita no pueda tocar tu base.' },
        { t: 'h2', id: 'query', text: 'Escribir y probar la consulta' },
        { t: 'p', text: '¿No sabes en qué tabla están tus ventas? El **«Asistente de ventas»** de la conexión, con **«Buscar mis ventas»**, lee las tablas y sus columnas (sin modificar nada) y te propone la consulta que da fecha, producto y unidades vendidas por día: de una tabla de ventas, de facturas con sus líneas o de un kardex. **«Usar esta consulta»** la pone en el editor y la ejecuta para que veas las filas; si está bien, la guardas tú.' },
        { t: 'p', text: 'En la pestaña «Editor de consultas» escribes el `SELECT` que trae tus ventas. Las columnas que traiga son las que tendrá la fuente: como mínimo una fecha, un producto y la cantidad vendida, igual que un archivo. «Ejecutar» muestra una vista previa de hasta 500 filas; «Guardar consulta» la deja guardada en la fuente. Cada consulta tiene 30 segundos para responder.' },
        { t: 'p', text: '«Descargar Excel» baja el resultado completo como `.xlsx`, por si quieres revisarlo antes de usarlo.' },
        { t: 'h2', id: 'materialize', text: 'Usar el resultado para entrenar' },
        { t: 'p', text: '«Usar como dataset» ejecuta la consulta completa y guarda el resultado como un **archivo nuevo**, que aparece en Mis ventas listo para entrenar, igual que uno que hubieras subido. Desde ahí sigues el mismo camino de [subir tus ventas](/docs/primeros-pasos/subir-tus-ventas): confirmar columnas y dejar que el sistema aprenda.' },
        { t: 'ul', items: [
          'El resultado puede tener hasta **500.000 filas**. Si la consulta devuelve más, StockAI no la corta: la rechaza con «La consulta devolvió más de 500000 filas, el límite para guardarla. Acótala con WHERE o LIMIT.»',
          'Si la consulta no devuelve nada: «La consulta no devolvió filas — no hay nada que guardar.»',
          'Si la base rechaza la consulta, el mensaje empieza con «La consulta falló:» seguido del error tal como lo dio tu base de datos.',
        ] },
        { t: 'h2', id: 'no-sync', text: 'Mantener las ventas al día' },
        { t: 'p', text: '«Usar como dataset» guarda una **foto** del resultado. Para que las ventas nuevas entren solas, hay dos caminos:' },
        { t: 'ul', items: [
          '**«Mantener las ventas al día»** (en la conexión, con la consulta ya guardada): StockAI lee la consulta completa una vez y después, cada 1 a 24 horas, vuelve a leer solo los últimos días (de 3 a 90): entran las ventas nuevas, las correcciones y las anulaciones, sin que nadie suba archivos. Puede actualizar el pronóstico solo cuando llegan ventas nuevas. Los detalles, en [Fuentes de datos](/docs/tutorial-datos-y-analisis/archivos).',
          '**Una [programación](/docs/tutorial-administracion/automatizacion)** sobre un pronóstico entrenado con datos de tu base vuelve a correr la consulta guardada en cada ejecución y entrena con lo nuevo. Si la base no responde, esa ejecución falla y lo dice, en lugar de reentrenar con datos viejos.',
        ] },
        { t: 'p', text: 'Cada pronóstico guarda los datos exactos con los que se entrenó, así que siempre se puede repetir.' },
      ],
    },

    'integraciones/whatsapp': {
      title: 'WhatsApp',
      description:
        'Qué te manda StockAI por WhatsApp, qué les manda a tus proveedores y qué hace falta configurar para que funcione.',
      blocks: [
        { t: 'p', text: 'StockAI usa WhatsApp para cuatro cosas. Todas salen por una cuenta de Twilio: la de tu instalación o, si la configuraste, la de tu propia empresa.' },
        { t: 'h2', id: 'what-is-sent', text: 'Qué se manda por WhatsApp' },
        { t: 'dl', items: [
          ['Órdenes a proveedores', '«Enviar pedido» en [Pedidos](/docs/tutorial-compras/pedidos) manda la orden a cada proveedor que tenga WhatsApp (o email) en su ficha. Los que no tienen ninguno de los dos se omiten, y la confirmación te los nombra antes de enviar.'],
          ['La orden a tu propio WhatsApp', '«Enviarme por WhatsApp» te manda el texto de la orden a ti, para que se lo reenvíes al proveedor. «Abrir en WhatsApp» y «Copiar mensaje» hacen lo mismo sin pasar por StockAI.'],
          ['La alerta diaria', 'Cada mañana, si hay productos en Pedir YA o Pedir pronto, un resumen llega a quien tenga su número vinculado. Ver [Alertas diarias](/docs/tutorial-administracion/alertas-diarias).'],
          ['Avisos de mensajes del equipo', 'Si alguien te escribe en [Mensajes](/docs/tutorial-compras/mensajes) mientras no estás en StockAI, te llega un aviso por WhatsApp, o por SMS si WhatsApp no está disponible. Viene apagado.'],
        ] },
        { t: 'h2', id: 'link-number', text: 'Vincular tu número' },
        { t: 'steps', items: [
          'Abre [Mi cuenta](app:/mi-cuenta) y busca «Vincular WhatsApp».',
          'Escribe tu número con el código de país, por ejemplo `+506…`.',
          'Escribe el código de 6 dígitos que te llega por WhatsApp. Vence en 15 minutos.',
          'Si quieres el aviso de mensajes del equipo, enciende «Recibir aviso cuando te escriban» en «Mensajes del equipo».',
        ] },
        { t: 'p', text: 'Sin número vinculado no recibes alertas por WhatsApp. Las alertas por WhatsApp vienen con los planes Pro, Max y Corporativo: si tu cuenta no las tiene habilitadas, la tarjeta «Vincular WhatsApp» lo indica (las órdenes a proveedores salen igual). Dejar el campo vacío es la forma de no recibir alertas por ese canal.' },
        { t: 'h2', id: 'setup', text: 'Qué tiene que estar configurado' },
        { t: 'p', text: 'WhatsApp funciona solo si la instalación tiene una cuenta de Twilio configurada. Quien administra el servidor lo ve y lo configura en [Instalación](/docs/tutorial-administracion/instalacion), pestaña «Esta instalación». Sin Twilio, StockAI no manda nada por WhatsApp y te lo dice en lugar de fingir que lo envió.' },
        { t: 'p', text: 'Si tu empresa quiere que sus proveedores y su equipo reciban los mensajes desde un número propio, un administrador lo configura en Instalación → «Mis canales». Lo que dejes vacío ahí usa el de la instalación.' },
        { t: 'note', tone: 'info', text: 'Para mandar órdenes a tus proveedores tu correo tiene que estar verificado. Ver [Cuenta y acceso](/docs/solucion-de-problemas/cuenta-y-acceso).' },
      ],
    },

    'integraciones/correo': {
      title: 'Correo electrónico',
      nav: 'Correo',
      description:
        'Qué correos manda StockAI, desde qué remitente salen y cómo hacer que tus órdenes y alertas lleguen con el nombre de tu empresa.',
      blocks: [
        { t: 'h2', id: 'emails', text: 'Los correos que manda StockAI' },
        { t: 'table', head: ['Correo', 'A quién', 'Remitente'], rows: [
          ['Verificar tu correo, activar una cuenta invitada', 'La persona que se registra o a quien invitan', 'Instalación'],
          ['Código para recuperar o cambiar la contraseña', 'La persona que lo pide', 'Instalación'],
          ['Orden de compra', 'Cada proveedor con email en su ficha', 'Tu empresa, si lo configuraste'],
          ['Alerta diaria de productos en riesgo', 'Administradores y analistas', 'Tu empresa, si lo configuraste'],
          ['Proveedores tardando más de lo habitual', 'Administradores y analistas', 'Tu empresa, si lo configuraste'],
          ['Recordatorio de datos desactualizados', 'Administradores y analistas', 'Tu empresa, si lo configuraste'],
          ['Resumen del mes', 'Administradores y analistas, el día 1', 'Tu empresa, si lo configuraste'],
        ] },
        { t: 'p', text: 'Los correos de la cuenta — verificación, contraseña e invitaciones — **siempre** salen con el remitente de la instalación, aunque tu empresa tenga el suyo. Es a propósito: el mensaje que da acceso a una cuenta habla en nombre de la instalación, y una empresa no debe poder enviar el que restablece una contraseña.' },
        { t: 'h2', id: 'transport', text: 'Cómo sale el correo' },
        { t: 'p', text: 'StockAI manda el correo con **Resend** cuando hay una llave de Resend configurada, y si no con **SMTP** (servidor, puerto, usuario y contraseña). Basta con uno de los dos. Quien administra el servidor configura el de la instalación en [Instalación](/docs/tutorial-administracion/instalacion).' },
        { t: 'p', text: 'Si no hay ningún transporte configurado, el correo no sale y StockAI lo registra como no enviado: nunca dice que mandó algo que nadie recibió.' },
        { t: 'h2', id: 'own-sender', text: 'Mandar desde el dominio de tu empresa' },
        { t: 'steps', items: [
          'Como administrador de tu empresa, abre [Instalación](app:/instalacion) y entra a la pestaña «Mis canales».',
          'En la tarjeta de correo, pega tu llave de Resend, o llena los datos de tu servidor SMTP.',
          'Escribe el remitente que quieres que vean tus proveedores.',
          'Guarda y pulsa «Probar conexión». La prueba pregunta al proveedor si la credencial sirve; no manda ningún correo a nadie.',
        ] },
        { t: 'p', text: 'Desde ese momento tus órdenes de compra y tus alertas salen con tu identidad. Una credencial guardada no se vuelve a mostrar: el panel enseña como mucho sus últimos cuatro caracteres.' },
        { t: 'shot', key: 'instalacion', alt: 'La pantalla Instalación con las tarjetas de cada servicio y su estado' },
        { t: 'h2', id: 'delivery-log', text: 'Saber si un correo salió' },
        { t: 'p', text: 'Cada alerta enviada, y cada una que falló, queda registrada. Las ves en [Qué ha pasado](/docs/tutorial-administracion/actividad), junto con las órdenes enviadas y las que **no** se pudieron enviar. Al enviar una orden, la pantalla también te dice a qué proveedores llegó y a cuáles se omitió.' },
        { t: 'note', tone: 'info', text: 'Las cuentas de prueba usan una dirección inventada y nunca reciben correo.' },
      ],
    },
  },

  en: {
    'integraciones/api': {
      title: 'The StockAI API',
      nav: 'API',
      description:
        'Connect your ERP, your point of sale or your own system to StockAI with an API key: the same work you do in the app, ' +
        'without anyone opening it.',
      blocks: [
        { t: 'note', tone: 'info', text: 'The API comes with the Pro, Max and Corporate plans and with trial accounts (one key and 200 calls a day). The free plan has no keys: the [API](app:/api) screen shows the feature locked and how to write to us. The full walk-through is in [API step by step](/docs/api-paso-a-paso/empezar).' },
        { t: 'p', text: 'The API lets another system do what you would do by hand: upload the sales export, ask for a recalculation, read the stock signal and log the purchase order. This page explains how it works without code; the full reference, endpoint by endpoint with examples, is in [the developer documentation](/desarrolladores).' },
        { t: 'h2', id: 'keys', text: 'API keys' },
        { t: 'p', text: 'You create a key under [Automation](app:/automatizacion), on the "API Keys" tab, with "Generate key". Give it a name you will recognise (for example "ERP integration") and choose what it can do:' },
        { t: 'dl', items: [
          ['Read only', 'Acts as a **read-only** user: it reads the stock signal, the forecasts, your data sources and a training run\'s status, and changes nothing.'],
          ['Read and write', 'Acts as an **analyst**: it can also upload files, queue trainings and log purchase orders.'],
        ] },
        { t: 'p', text: 'The full key starts with `sk_live_` and **is shown only once**, when you create it. StockAI keeps it nowhere it can be read back: if you lose it, create another and revoke the old one. Revoking is immediate; whatever was using that key stops working on its next call.' },
        { t: 'note', tone: 'info', text: 'An account can have a ceiling on keys. See [Plans and limits](/docs/administracion/limites-del-plan).' },
        { t: 'h2', id: 'calling', text: 'Making a call' },
        { t: 'p', text: 'Every route hangs off `/api/v1` on your installation\'s domain, and the key goes in the `Authorization` header:' },
        { t: 'code', text: PLANNING_CURL_EN },
        { t: 'p', text: 'That call returns `active_session_id`, the run the stock signal is computed from today. Ask for it every time rather than storing it: it changes whenever a new run trains.' },
        { t: 'p', text: 'Successful responses carry your content inside `data`. Errors carry a stable `error_code` and an English sentence in `detail`. If your system has to decide what to do about an error, let it decide on `error_code`: the wording can change, the code does not.' },
        { t: 'h2', id: 'limits', text: 'Limits and usage' },
        { t: 'ul', items: [
          '**120 calls per minute per key**, on every plan that includes the API.',
          'Past a limit you get a `429` with a `Retry-After` header saying how many seconds to wait before retrying.',
          'Every call that passes all checks adds one to that key\'s daily usage. Refused calls do not count. An administrator sees usage by key and by day on the [API](app:/api) screen.',
        ] },
        { t: 'h2', id: 'reach', text: 'What a key can and cannot do' },
        { t: 'p', text: 'A key can do almost everything you do in the app: inventory, suppliers, forecasts, data sources, trainings, scenarios, purchase orders and receptions. Some things are **never** reachable with a key, on purpose, because they belong to a person and not to a system:' },
        { t: 'ul', items: [
          'Signing in, users and roles, and the API keys themselves.',
          'Personal preferences, team messages and conversations with the assistant.',
          'Exporting or deleting the account, and the installation\'s configuration.',
          'The stock signal rules, marking an order as paid, and cancelling or reopening an order.',
        ] },
        { t: 'p', text: 'Try one and the answer is `api_key_route_not_exposed`: "This cannot be done with an API key (users, keys, configuration or account deletion). Do it in the app." A read-only key that tries to write gets `api_key_scope_insufficient`.' },
        { t: 'note', tone: 'warn', title: 'Before a key can send anything out', text: 'Until at least one administrator on the account has a verified email, a key cannot send anything outside StockAI (an order to a supplier, for example). Verify an administrator\'s email first.' },
        { t: 'h2', id: 'console', text: 'Trying it without writing code' },
        { t: 'p', text: 'The app\'s [API](app:/api) screen is both a guide and a console: it shows your installation\'s "The base URL", has a "Your API key" field where you paste the key (it lives only in that tab) and, on each call, a "Run" button that really runs it against your account and shows the response, plus an "Example" with the same call written as `curl`.' },
        { t: 'shot', key: 'api', alt: 'The StockAI API screen with the base URL, the key field and the list of calls' },
        { t: 'note', tone: 'warn', text: '"Run" acts on the account of the key you use; with a real key, on your real data (to try things safely, create a [sandbox](/docs/api-paso-a-paso/sandbox-y-versiones) in Automation → API Keys): uploading a file replaces that source\'s file, and logging an order makes it appear under Orders. Before every write the console asks you to confirm and names the consequence.' },
        { t: 'h2', id: 'typical-loop', text: 'An integration\'s typical loop' },
        { t: 'steps', items: [
          'Create a "Read and write" key.',
          'Call `GET /planning` to learn which run is active.',
          'Upload the latest sales export onto the source you already use.',
          'Queue the recalculation (or let a [schedule](/docs/tutorial-administracion/automatizacion) do it) and poll its status until it reads `COMPLETED`.',
          'Read the stock signal and build the order from the signal and the recommended quantity.',
          'When the order really goes out, log it in StockAI. Without that record the order does not exist for StockAI, and your suppliers\' [real lead time](/docs/conceptos/tiempo-de-entrega-aprendido) is never learned.',
        ] },
        { t: 'p', text: 'If what you want is not a system running on its own but a conversation with an AI assistant (Claude, ChatGPT or another) that looks things up and makes changes for you, see [MCP](/docs/api-paso-a-paso/mcp).' },
      ],
    },

    'integraciones/claude-y-chatgpt': {
      title: 'Connect Claude or ChatGPT to StockAI',
      nav: 'Claude and ChatGPT',
      description:
        'Add StockAI as a connector in claude.ai, Claude Desktop or ChatGPT, sign in and approve the access: the assistant reads your account and, if you allow it, makes changes, always asking you first before anything that cannot be undone.',
      blocks: [
        { t: 'p', text: 'With StockAI connected, Claude or ChatGPT talk to your account: "what do I need to order today, and why?", "draft the order for Distribuidora Andina", "how accurate was last month\'s forecast?". The connection uses MCP, the standard these assistants use to talk to other applications, and you sign in with your own StockAI account: no API key needed.' },
        { t: 'note', tone: 'info', title: 'Who can connect it', text: 'Anyone in your company, with their own account, on the **Pro**, **Max** and **Corporate** plans (MCP is not part of the free plan, see [Plans and limits](/docs/administracion/limites-del-plan)). The assistant acts on your behalf: it sees what you see and can never do more than you.' },

        { t: 'h2', id: 'connect', text: 'Connecting it' },
        { t: 'steps', items: [
          'In your assistant add a custom connector (in claude.ai, "Add custom connector"; in ChatGPT, a custom MCP server) with this address: `https://app.stockai.es/api/v1/mcp` (on your own installation, your server\'s address followed by `/api/v1/mcp`).',
          'The assistant takes you to StockAI. If you are not signed in, you sign in first and come straight back to the authorization page.',
          'Check the **"{app} wants to access StockAI"** page (see below), choose the access level and press **"Allow"**. You go back to the assistant, connected.',
        ] },
        { t: 'p', text: 'The exact menus of each assistant (and of Claude Code, Cursor or VS Code, which connect with an API key) are in the developer guide: [Developers → MCP](/desarrolladores). The server\'s technical detail is in [MCP step by step](/docs/api-paso-a-paso/mcp).' },

        { t: 'h2', id: 'consent', text: 'The authorization page' },
        { t: 'p', text: 'At [/autorizar](app:/autorizar) StockAI shows you who is asking to come in before letting it through. It says: "It will act on your behalf, with your permissions and never more. Only allow apps you trust."' },
        { t: 'dl', items: [
          ['Company and Your account', 'Which company and which user the app will be connected to.'],
          ['Answers go to', 'The address the answer goes back to: it must be the assistant you are connecting.'],
          ['Access level: Read only', 'Reads your inventory, forecasts, orders and data. Changes nothing.'],
          ['Access level: Read and change', 'Can also change data the way an analyst would: record orders, adjust inventory or start trainings. Offered only if you are an analyst or administrator; with another role you see "Your role can only grant read access."'],
          ['Allow / Deny', 'Allow connects the app; Deny sends it back with no access.'],
        ] },
        { t: 'p', text: 'If the request expired (it lasts 10 minutes) or was already answered, the page says so and asks you to start again from the assistant. If the app asks to answer to an address it did not register, StockAI does not continue.' },

        { t: 'h2', id: 'what-it-can-do', text: 'What the assistant can do' },
        { t: 'ul', items: [
          'Everything StockAI\'s public API does: it has tools ready for daily work (what to order today, inventory status, orders, suppliers, forecast accuracy) and can look up and use any other API operation.',
          'With **Read only**, it only reads. With **Read and change**, it can create and change things as an analyst, and only while you are still an analyst or administrator. It only sees the warehouses you see.',
          'What cannot be undone — sending or recording an order, overwriting stock, deleting — is not done without an explicit confirmation: the assistant first tells you what would happen and does it only if you answer yes.',
          'It never manages users, keys, the account\'s settings or the installation\'s.',
          'Every call counts toward your company\'s API usage and every change is in the activity log, under your name.',
        ] },

        { t: 'h2', id: 'disconnect', text: 'Seeing and disconnecting' },
        { t: 'p', text: 'In [Automation](/docs/tutorial-administracion/automatizacion#connected-apps), **API Keys** tab, the **"Connected apps"** card lists each connected assistant, who approved it, with which access and when it was last used. **"Disconnect"** removes its access at once; each person disconnects their own and an administrator anyone\'s. It also stops working if your user is deactivated.' },
        { t: 'note', tone: 'info', text: 'Which data the assistant reads and where it goes is in [Assistant privacy](/docs/asistente/privacidad-del-asistente#mcp): once connected, the assistant reads your data in its own service (Anthropic or OpenAI), under your account\'s terms with them.' },
      ],
    },

    'integraciones/fuentes-sql': {
      title: 'SQL data sources',
      nav: 'SQL sources',
      description:
        'If your sales live in a database, StockAI can query it directly from Data sources and save the result as a sales file.',
      blocks: [
        { t: 'p', text: 'Besides uploading a CSV or an Excel file, you can connect StockAI to your system\'s database, write the query that brings your sales, and train on the result. You do it under **Data sources** ([/archivos](app:/archivos)), the screen of your files and connections (see [Data sources](/docs/tutorial-datos-y-analisis/archivos)).' },
        { t: 'h2', id: 'engines', text: 'Supported databases' },
        { t: 'table', head: ['Engine', 'Default port'], rows: [
          ['PostgreSQL', '5432'],
          ['MySQL', '3306'],
          ['SQL Server', '1433'],
          ['Oracle', '1521'],
        ] },
        { t: 'p', text: 'You can also connect **MongoDB**, but only to [sync stock](/docs/tutorial-inventario/sincronizacion): a MongoDB connection has no query editor and cannot bring in sales.' },
        { t: 'h2', id: 'connect', text: 'Creating the connection' },
        { t: 'steps', items: [
          'In Data sources, press "New Data Source" and choose "SQL Database".',
          'Type a name, pick the "Engine" and fill in host, port, database, username and password.',
          'Press "Create Connection" and then "Test Connection": it should say "Connection successful". Until you test it, the source cannot be queried.',
        ] },
        { t: 'note', tone: 'info', text: 'Use a database user that can only read. StockAI runs only the queries you write and creates, changes or deletes nothing on its own, but a read-only user guarantees that a badly written query cannot touch your database.' },
        { t: 'h2', id: 'query', text: 'Writing and testing the query' },
        { t: 'p', text: 'Not sure which table holds your sales? The connection\'s **"Sales assistant"**, with **"Find my sales"**, reads the tables and their columns (changing nothing) and proposes the query that gives date, product and units sold per day: from a sales table, from invoices with their lines or from an inventory ledger. **"Use this query"** puts it in the editor and runs it so you see the rows; if it looks right, you save it.' },
        { t: 'p', text: 'On the "Query Editor" tab you write the `SELECT` that brings your sales. The columns it returns are the columns the source will have: at least a date, a product and the quantity sold, just like a file. "Run" shows a preview of up to 500 rows; "Save Query" keeps it on the source. Each query has 30 seconds to answer.' },
        { t: 'p', text: '"Download Excel" downloads the full result as `.xlsx`, in case you want to check it before using it.' },
        { t: 'h2', id: 'materialize', text: 'Training on the result' },
        { t: 'p', text: '"Use as dataset" runs the full query and saves the result as a **new file**, which appears under My sales ready to train, just like one you uploaded. From there you follow the same path as [uploading your sales](/docs/primeros-pasos/subir-tus-ventas): confirm the columns and let the system learn.' },
        { t: 'ul', items: [
          'The result can have up to **500,000 rows**. If the query returns more, StockAI does not cut it: it refuses with "The query returned more than 500000 rows, the save limit. Narrow it with WHERE or LIMIT."',
          'If the query returns nothing: "The query returned no rows — there is nothing to save."',
          'If the database rejects the query, the message starts with "The query failed:" followed by the error exactly as your database gave it.',
        ] },
        { t: 'h2', id: 'no-sync', text: 'Keeping sales up to date' },
        { t: 'p', text: '"Use as dataset" saves a **snapshot** of the result. For new sales to come in on their own, there are two ways:' },
        { t: 'ul', items: [
          '**"Keep sales up to date"** (on the connection, once the query is saved): StockAI reads the full query once and then, every 1 to 24 hours, re-reads only the last days (3 to 90): new sales, corrections and cancellations come in with nobody uploading files. It can update the forecast by itself when new sales arrive. The details are in [Data sources](/docs/tutorial-datos-y-analisis/archivos).',
          '**A [schedule](/docs/tutorial-administracion/automatizacion)** on a forecast trained on data from your database re-runs the saved query on every run and trains on what is new. If the database does not answer, that run fails and says so, instead of retraining on old data.',
        ] },
        { t: 'p', text: 'Each forecast keeps the exact data it was trained on, so it can always be reproduced.' },
      ],
    },

    'integraciones/whatsapp': {
      title: 'WhatsApp',
      description:
        'What StockAI sends you over WhatsApp, what it sends your suppliers, and what has to be set up for it to work.',
      blocks: [
        { t: 'p', text: 'StockAI uses WhatsApp for four things. All of them go out through a Twilio account: your installation\'s or, if you set one up, your own company\'s.' },
        { t: 'h2', id: 'what-is-sent', text: 'What goes out over WhatsApp' },
        { t: 'dl', items: [
          ['Orders to suppliers', '"Send order" under [Orders](/docs/tutorial-compras/pedidos) sends the order to every supplier with WhatsApp (or email) on their card. Those with neither are skipped, and the confirmation names them before sending.'],
          ['The order to your own WhatsApp', '"Send to my WhatsApp" sends you the order text so you can forward it to the supplier. "Open in WhatsApp" and "Copy message" do the same without going through StockAI.'],
          ['The daily alert', 'Every morning, if any products are in Order NOW or Order soon, a summary reaches whoever has a linked number. See [Daily alerts](/docs/tutorial-administracion/alertas-diarias).'],
          ['Team message heads-ups', 'If someone writes to you under [Messages](/docs/tutorial-compras/mensajes) while you are not in StockAI, you get a WhatsApp heads-up, or an SMS if WhatsApp is not available. Off by default.'],
        ] },
        { t: 'h2', id: 'link-number', text: 'Linking your number' },
        { t: 'steps', items: [
          'Open [My account](app:/mi-cuenta) and find "Link WhatsApp".',
          'Type your number with the country code, for example `+506…`.',
          'Enter the 6-digit code that arrives on WhatsApp. It expires in 15 minutes.',
          'If you want team-message heads-ups, switch on "Get a heads-up when someone writes to you" under "Team messages".',
        ] },
        { t: 'p', text: 'Without a linked number you get no WhatsApp alerts. WhatsApp alerts come with the Pro, Max and Corporate plans: if your account does not have them enabled, the "Link WhatsApp" card says so (orders to suppliers go out regardless). Leaving the field empty is how you opt out of alerts on that channel.' },
        { t: 'h2', id: 'setup', text: 'What has to be configured' },
        { t: 'p', text: 'WhatsApp only works if the installation has a Twilio account configured. Whoever administers the server sees and sets it under [Installation](/docs/tutorial-administracion/instalacion), on the "This installation" tab. Without Twilio, StockAI sends nothing over WhatsApp and says so instead of pretending it sent.' },
        { t: 'p', text: 'If your company wants its suppliers and team to receive messages from its own number, an administrator sets it under Installation → "My channels". Anything left empty there uses the installation\'s.' },
        { t: 'note', tone: 'info', text: 'Sending orders to your suppliers requires a verified email. See [Account and access](/docs/solucion-de-problemas/cuenta-y-acceso).' },
      ],
    },

    'integraciones/correo': {
      title: 'Email',
      nav: 'Email',
      description:
        'Which emails StockAI sends, which sender they come from, and how to make your orders and alerts arrive under your company\'s name.',
      blocks: [
        { t: 'h2', id: 'emails', text: 'The emails StockAI sends' },
        { t: 'table', head: ['Email', 'To whom', 'Sender'], rows: [
          ['Verify your email, activate an invited account', 'The person signing up or being invited', 'Installation'],
          ['Code to recover or change the password', 'The person asking for it', 'Installation'],
          ['Purchase order', 'Every supplier with an email on their card', 'Your company, if configured'],
          ['Daily alert of products at risk', 'Administrators and analysts', 'Your company, if configured'],
          ['Suppliers taking longer than usual', 'Administrators and analysts', 'Your company, if configured'],
          ['Stale data reminder', 'Administrators and analysts', 'Your company, if configured'],
          ['Monthly recap', 'Administrators and analysts, on the 1st', 'Your company, if configured'],
        ] },
        { t: 'p', text: 'Account emails — verification, password and invitations — **always** go out with the installation\'s sender, even when your company has its own. That is deliberate: the message that grants access to an account speaks for the installation, and a company must not be able to send the one that resets a password.' },
        { t: 'h2', id: 'transport', text: 'How email goes out' },
        { t: 'p', text: 'StockAI sends through **Resend** when a Resend key is configured, and otherwise through **SMTP** (host, port, username and password). Either one is enough. Whoever administers the server sets the installation\'s under [Installation](/docs/tutorial-administracion/instalacion).' },
        { t: 'p', text: 'With no transport configured, the email does not go out and StockAI records it as not sent: it never claims to have sent something nobody received.' },
        { t: 'h2', id: 'own-sender', text: 'Sending from your company\'s domain' },
        { t: 'steps', items: [
          'As your company\'s administrator, open [Installation](app:/instalacion) and go to the "My channels" tab.',
          'On the email card, paste your Resend key, or fill in your SMTP server\'s details.',
          'Type the sender you want your suppliers to see.',
          'Save and press "Test connection". The test asks the provider whether the credential works; it emails nobody.',
        ] },
        { t: 'p', text: 'From then on your purchase orders and alerts go out under your identity. A saved credential is never shown again: the panel shows at most its last four characters.' },
        { t: 'shot', key: 'instalacion', alt: 'The Installation screen with a card per service and its state' },
        { t: 'h2', id: 'delivery-log', text: 'Knowing whether an email went out' },
        { t: 'p', text: 'Every alert sent, and every one that failed, is recorded. You see them under [What happened](/docs/tutorial-administracion/actividad), alongside orders sent and orders that could **not** be sent. When you send an order, the screen also tells you which suppliers it reached and which were skipped.' },
        { t: 'note', tone: 'info', text: 'Trial accounts use a made-up address and never receive email.' },
      ],
    },
  },
}
