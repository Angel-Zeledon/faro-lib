import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 27,
  goals: [
    "Hacerle al asistente preguntas que sabe responder y reconocer cuándo una cifra está comprobada.",
    "Trabajar con el modo de voz y saber qué hace al instante, qué te pregunta y qué nunca hace.",
    "Recibir solo los avisos que necesitas: campana, correo, WhatsApp y reportes programados.",
    "Conectar otro sistema por webhooks o por la API, y un asistente de IA por MCP, con los permisos justos.",
    "Explicar qué datos salen de StockAI, hacia dónde y qué no sale nunca.",
  ],
  sections: [
    {
      title: "Preguntarle al asistente",
      body: [
        "Abre **Asistente IA** en el menú. Te saluda con el resumen del día: productos para pedir ya y pronto, órdenes atrasadas, sobrestock y productos sin stock registrado. Debajo hay preguntas sugeridas hechas con tus datos.",
        "Sabe de tus productos y sus pronósticos, tus órdenes, tus proveedores, los pedidos comprometidos de tus clientes, tus pronósticos y cuánto aciertan, el impacto, tu plan y cómo se hace cada cosa en la app. Lo usan todos los roles, y cada uno recibe solo lo que puede ver.",
        "No tiene el total de ventas de toda la empresa en un periodo. De un producto sí te dice lo que vendió últimamente; para el total, te lo dice y te manda a Mis ventas.",
      ],
      tip: "Pregunta por una cosa a la vez y nombra el producto o el proveedor. «¿Por qué está en rojo el arroz de 5 kg?» da mejor respuesta que «¿cómo voy?».",
    },
    {
      title: "Cifras comprobadas, y lo que no hace",
      body: [
        "Después de que el modelo responde, StockAI busca cada número en tus datos. Si alguno no está, le pide corregirlo. Si aun así queda sin respaldo, la respuesta lo avisa y lleva la etiqueta **Revisa las cifras**.",
        "Otras etiquetas: **Tus datos** (comprobado), **Resumen de tus datos** (hecho con reglas, sin IA, cuando no hay modelo o falló), **General** (una pregunta sobre pronósticos o la plataforma), **Fuera de tema** y **Sin acceso**.",
        "El asistente no crea, envía, aprueba ni recibe órdenes, y no edita stock, costos ni proveedores. Cuando pides una acción, explica qué haría y te da el enlace a la pantalla.",
      ],
      warn: "Si la respuesta tarda demasiado se corta, y tu pregunta no se pierde. Vuelve a intentarla o hazla más corta.",
    },
    {
      title: "Modo de voz",
      body: [
        "Se enciende con el micrófono de la barra superior o con **Ctrl+Shift+Espacio**. Desde ese momento, todo lo que dices es una orden: «ve a Pedidos», «baja», «busca arroz», «¿qué tengo que pedir hoy?». Para apagarlo di «para» o pulsa el micrófono. Si la pestaña queda en segundo plano, se apaga solo.",
        "Abrir pantallas, moverse y buscar se hace al instante. Escribir en un campo, elegir una opción o pulsar un botón que cambia algo se muestra primero como **Voy a:** y espera tu «sí». Nunca pulsa una confirmación de algo que no se deshace, nunca escribe contraseñas y no toca el formulario de pago.",
        "Las respuestas a preguntas se leen en voz alta; puedes silenciarlas. Funciona en Chrome, Edge y Safari, o en cualquier navegador si tu empresa conectó su propia cuenta de OpenAI, que da una **Transcripción precisa (OpenAI)**. Cada plan tiene un límite diario de consultas y de segundos; las órdenes simples no gastan nada.",
      ],
      tip: "Di el nombre tal como aparece en pantalla. Si la app no te entiende, prueba con la palabra del botón.",
    },
    {
      title: "Avisos: campana, correo y WhatsApp",
      body: [
        "La revisión diaria corre a las 8:00 UTC. Manda el aviso de quiebre a administradores y analistas solo si hay productos en Pedir YA o Pedir pronto, avisa si un proveedor tarda más que su propio historial y recuerda cuando los datos se quedan viejos.",
        "El recordatorio de datos viejos sale cuando las ventas tienen 35 días sin archivo nuevo, como mucho una vez por semana. El resumen del mes llega el primer día del mes siguiente.",
        "Por WhatsApp llega lo mismo en corto, en los planes Pro, Max y Corporativo y con tu número vinculado en **Mi cuenta**, tarjeta **Vincular WhatsApp**. Las órdenes a proveedores por WhatsApp no dependen del plan. Una cuenta de prueba no manda mensajes a nadie.",
      ],
      steps: [
        "En **Mi cuenta**, tarjeta **Vincular WhatsApp**, elige tu país y escribe tu número.",
        "Pulsa **Enviar código** y escribe el código de 6 dígitos que te llega. Vence en 15 minutos.",
        "Pulsa **Confirmar**.",
        "Si quieres saber cuándo te escribe tu equipo, enciende **Recibir aviso cuando te escriban** en **Mensajes del equipo**.",
      ],
    },
    {
      title: "Reportes programados",
      body: [
        "Los definen administradores y analistas en **Configuración**, sección **Automatización y API**, **Reportes programados**. Cada reporte lleva las secciones que elijas: **Resumen de compras**, **Presupuesto frente al gasto**, **Demanda comprometida** y **Puntualidad de proveedores**. Lo que no puede calcular dice «No disponible», nunca un número inventado.",
        "Lo reciben personas activas con acceso a todas las bodegas. Alguien de fuera, como el contador, solo si un administrador agregó su correo en **Correos externos permitidos**; cada envío trae un enlace para dejar de recibirlo.",
        "La cuenta admite hasta 10 reportes y cada uno hasta 25 destinatarios. Si falla tres veces seguidas se pausa solo: mira el **Historial** y pulsa **Reanudar** cuando esté resuelto.",
      ],
      steps: [
        "Pulsa **Nuevo reporte** y escribe el **Nombre**.",
        "Elige **Cada semana** o **Cada mes**, el día y la hora.",
        "En **Qué incluye** marca las secciones y en **Quién lo recibe** las personas.",
        "Pulsa **Vista previa** para ver cómo saldría hoy; no se envía nada.",
        "Pulsa **Guardar**.",
      ],
    },
    {
      title: "Webhooks y API: que otro sistema se entere",
      body: [
        "Un **webhook** es una dirección de tu sistema a la que StockAI manda un mensaje cuando pasa algo: se aprueba o se envía una orden, un producto entra en Pedir YA, termina un pronóstico, una sincronización se detiene. Se crea en **Automatización**, pestaña **Avisos automáticos**, con **Agregar webhook**.",
        "La dirección empieza con https y tu correo tiene que estar verificado. La **Clave de firma del webhook** se muestra una sola vez; con ella tu sistema comprueba que el mensaje viene de StockAI. Si se pierde, **Rotar clave** crea otra y la anterior deja de valer al instante. Quien solo tiene lectura ve la dirección tapada, porque algunas llevan un secreto dentro.",
        "La **API** es el camino contrario: tu sistema le pide o le manda datos a StockAI con una llave. Necesita un plan con API. Una llave de solo lectura consulta; una de lectura y escritura actúa como un analista. Ninguna llega a usuarios, llaves, configuración de la empresa ni borrado de la cuenta.",
      ],
    },
    {
      title: "Claude, ChatGPT y otros por MCP",
      body: [
        "**MCP** es un idioma común para que un asistente de IA use otras aplicaciones. En claude.ai y ChatGPT se agrega la dirección de tu servidor como conector y se inicia sesión en StockAI; en otras herramientas se usa una llave. La dirección está en la pantalla **API**, en **Conecta tu asistente (MCP)**. Viene en los planes con API.",
        "Al conectar eliges el **Nivel de acceso**: **Consultar** o **Consultar y modificar**. El asistente actúa en tu nombre, en tus bodegas, y nunca con más que un analista, aunque seas administrador. Un usuario de Solo lectura solo puede dar acceso de consulta.",
        "Lo que no se deshace (registrar o enviar una orden, sobrescribir stock, borrar) no corre sin una confirmación: el asistente primero muestra qué pasaría. Cada cambio queda registrado. Se corta en **Automatización**, pestaña **API Keys**, **Aplicaciones conectadas**, con **Desconectar**.",
      ],
      warn: "El asistente que conectas ve tu stock, tus costos y tus proveedores, y el proveedor de ese asistente los recibe. Desconéctalo cuando deje de usarse.",
    },
    {
      title: "Qué datos salen y qué no",
      body: [
        "Al preguntar, van al proveedor de IA tu pregunta, los últimos mensajes, tu nombre de pila, tu rol y tu empresa, y una selección de datos relacionados: códigos, nombres, cantidades, costos y proveedores. No van tus archivos de ventas completos, ni contraseñas ni llaves. Los resúmenes escritos y el diagnóstico de datos usan el mismo modelo.",
        "El pronóstico, el semáforo, las recomendaciones y los avisos se calculan en StockAI y nunca pasan por el modelo de lenguaje. El audio de la voz no se guarda.",
        "Un administrador puede usar la cuenta de IA de la empresa en **Modelo de IA**: OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek o un servidor compatible. Si ese proveedor falla, StockAI no responde con otro en silencio: contesta con tus datos, sin IA, y dice qué falló.",
      ],
      tip: "Además del modelo, salen los correos por el servicio de correo de la instalación y los mensajes por el de WhatsApp. Nada sale por su cuenta para medir lo que haces.",
    },
  ],
  examples: [
    {
      title: "Leer una respuesta del asistente",
      situation: "Preguntas por el jarabe infantil. El asistente dice que hay stock para 12 días y sugiere pedir 450. En otra frase dice que la venta subió 18 %. La respuesta trae «Revisa las cifras» y lista el 18.",
      table: {
        head: ["Cifra", "Dónde la compruebas", "Resultado"],
        rows: [
          ["12 días", "Inventario: stock 360, venta 30 por día", "360 ÷ 30 = 12, coincide"],
          ["450", "Panel de compras, cantidad sugerida", "Coincide"],
          ["18 %", "No aparece en tus datos", "No la uses hasta verla en Pronósticos"],
        ],
      },
      steps: [
        "Cobertura: 360 ÷ 30 = 12 días. Coincide con la respuesta.",
        "La cantidad sugerida de la tarjeta es 450. Coincide.",
        "El 18 no está en los datos que leyó, por eso la etiqueta cambió a **Revisa las cifras**.",
        "Abres **Pronósticos**, ves la historia del producto y decides con lo que muestra.",
      ],
      result: "Dos de tres cifras estaban bien y la tercera no se usa. La etiqueta no dice que todo esté mal: dice qué número mirar.",
    },
    {
      title: "A qué hora llega el aviso diario",
      situation: "La revisión corre a las 8:00 UTC. Una cadena tiene oficinas en cuatro países y quiere saber la hora local.",
      table: {
        head: ["Ciudad", "Diferencia con UTC", "Hora local"],
        rows: [
          ["San José", "−6 horas", "2:00"],
          ["Bogotá", "−5 horas", "3:00"],
          ["Santo Domingo", "−4 horas", "4:00"],
          ["São Paulo", "−3 horas", "5:00"],
        ],
      },
      steps: [
        "San José: 8 − 6 = 2:00.",
        "Bogotá: 8 − 5 = 3:00.",
        "Santo Domingo: 8 − 4 = 4:00.",
        "São Paulo: 8 − 3 = 5:00.",
      ],
      result: "En los cuatro llega antes de abrir. Si quieres otra hora para un resumen, usa un reporte programado, que se fija en la zona horaria de la empresa.",
    },
    {
      title: "Cuánto alcanza la voz en cada plan",
      situation: "En la bodega, dos personas usan el modo de voz 8 horas al día y hacen 6 consultas con IA por hora cada una.",
      table: {
        head: ["Plan", "Consultas de voz con IA al día", "Transcripción al día", "¿Alcanza para 96?"],
        rows: [
          ["Gratis", "50", "15 minutos", "No"],
          ["Pro", "300", "60 minutos", "Sí"],
          ["Max", "1.000", "180 minutos", "Sí"],
          ["Cuenta de prueba", "20", "5 minutos", "No"],
        ],
      },
      steps: [
        "Consultas: 2 personas × 6 por hora × 8 horas = 96 al día.",
        "En Gratis: 96 − 50 = 46 consultas quedarían sin IA ese día.",
        "En Pro: 300 − 96 = 204 de sobra.",
        "Al agotarse, las órdenes simples («ve a Pedidos», «baja») siguen funcionando porque no usan IA. El contador vuelve a cero a las 00:00 UTC.",
      ],
      result: "El límite es por empresa y por día. La transcripción precisa solo se usa si la empresa conectó su cuenta de OpenAI.",
    },
    {
      title: "Un webhook que no responde",
      situation: "Se aprueba una orden a las 10:00 y el programa de ventas está apagado. StockAI reintenta 1, 5, 15 y 40 minutos después de cada fallo.",
      table: {
        head: ["Intento", "Espera", "Hora"],
        rows: [
          ["1", "Al momento", "10:00"],
          ["2", "1 minuto", "10:01"],
          ["3", "5 minutos", "10:06"],
          ["4", "15 minutos", "10:21"],
          ["5 (último)", "40 minutos", "11:01"],
        ],
      },
      steps: [
        "10:00 + 1 minuto = 10:01.",
        "10:01 + 5 = 10:06 y 10:06 + 15 = 10:21.",
        "10:21 + 40 = 11:01. En total, 1 + 5 + 15 + 40 = 61 minutos de intentos.",
        "Si a las 11:01 tampoco responde, la entrega queda como **Fallido** en **Entregas**. Con fallos en tres días distintos, el webhook se desactiva hasta que pulses **Reactivar**.",
      ],
      result: "Una caída de media hora se recupera sola. Una de medio día hay que resolverla a mano mirando las entregas.",
    },
  ],
  cases: [
    {
      title: "La reunión de las ocho",
      business: "Farmacia con 3 sucursales",
      situation: "La gerente de compras tarda media hora cada mañana en armar qué se va a pedir y qué órdenes están atrasadas.",
      steps: [
        "Abre **Asistente IA** y lee el resumen del día.",
        "Pregunta «¿qué órdenes están atrasadas y de qué proveedor?».",
        "Pregunta por el proveedor más atrasado: qué tanto tarda frente a lo que declara.",
        "Guarda la respuesta con la estrella (**Guardar en favoritos**) y abre **Panel de compras** para decidir.",
      ],
      outcome: "Llega a la reunión con la lista y con el dato del proveedor. La decisión y la orden las hace en su pantalla, con sus botones.",
    },
    {
      title: "Con las manos llenas de harina",
      business: "Panadería y distribución de insumos",
      situation: "El encargado revisa la bodega con las manos ocupadas y no puede tocar el teclado.",
      steps: [
        "Enciende el modo de voz con **Ctrl+Shift+Espacio** antes de empezar.",
        "Dice «ve a Inventario», «busca levadura» y «¿por qué está en rojo?».",
        "Pide «cambia el stock a 24». El panel muestra **Voy a:** y espera; él dice «sí».",
        "Al terminar dice «para».",
      ],
      outcome: "Revisó y corrigió tres productos sin tocar la computadora. El cambio quedó con su nombre porque la sesión es la suya.",
    },
    {
      title: "El reporte del contador",
      business: "Mayorista de abarrotes, plan Max",
      situation: "El contador pide cada lunes cuánto se compró y cómo va el presupuesto. Nadie quiere darle un usuario.",
      steps: [
        "La administradora abre **Reportes programados**, escribe el correo del contador en **Correos externos permitidos** y pulsa **Permitir**.",
        "Pulsa **Nuevo reporte**: **Cada semana**, lunes, 7:00, con **Resumen de compras** y **Presupuesto frente al gasto**.",
        "Se marca a sí misma en **Quién lo recibe** y agrega el correo externo.",
        "Pulsa **Vista previa**, revisa y pulsa **Guardar**.",
      ],
      outcome: "El contador recibe dos secciones por correo, sin usuario y sin ver bodegas ni costos por producto. Cuando ya no haga falta, se quita su correo de la lista.",
    },
    {
      title: "Que el programa de facturación se entere",
      business: "Ferretería, plan Pro",
      situation: "Cada orden aprobada se copiaba a mano al programa de facturación y a veces se olvidaba una.",
      steps: [
        "El encargado de sistemas pide al administrador crear el aviso.",
        "En **Automatización**, pestaña **Avisos automáticos**, pulsa **Agregar webhook**, escribe la dirección https y marca la orden aprobada y la cancelada.",
        "Copia la **Clave de firma del webhook** en el programa de facturación.",
        "Pulsa **Enviar prueba** y mira en **Entregas** que llegó.",
        "Un mes después el servidor se apagó dos días; en **Entregas** vieron qué órdenes no llegaron y las cargaron.",
      ],
      outcome: "Las órdenes aprobadas aparecen solas en facturación. Cuando algo falla, hay una lista para completarlo.",
    },
    {
      title: "Claude con llave de lectura primero",
      business: "Distribuidora veterinaria, plan Pro",
      situation: "La dueña quiere preguntarle a Claude por su stock desde el teléfono. Le preocupa que compre algo sin querer.",
      steps: [
        "En claude.ai agrega como conector la dirección que muestra la pantalla **API** en **Conecta tu asistente (MCP)**.",
        "Inicia sesión en StockAI y en **Nivel de acceso** elige **Consultar**; luego pulsa **Permitir**.",
        "Durante un mes solo pregunta. Le pide crear una orden y Claude responde que no tiene acceso para eso.",
        "Cuando quiere más, lo desconecta en **Aplicaciones conectadas** y lo vuelve a conectar con **Consultar y modificar**.",
        "Le pide registrar una orden. Claude muestra qué pasaría y solo la registra cuando ella confirma.",
      ],
      outcome: "Empezó sin riesgo y subió el acceso cuando entendió cómo se comporta. La orden quedó en Pedidos y en la actividad con su nombre.",
    },
  ],
  mistakes: [
    { wrong: "Pedirle al asistente que apruebe o envíe y dar por hecho que lo hizo.", instead: "Solo lee. Abre la pantalla que te indica y hazlo ahí." },
    { wrong: "Decidir una compra grande con una cifra marcada como sin comprobar.", instead: "Abre la pantalla que nombra la respuesta y compara ese número." },
    { wrong: "Crear un webhook y no mirar nunca las entregas.", instead: "Revisa **Entregas** la primera semana y después una vez al mes. Tres días con fallos lo desactivan." },
    { wrong: "Dar acceso de escritura a un asistente de IA desde el primer día.", instead: "Empieza en **Consultar**. Sube a **Consultar y modificar** cuando sepas qué hace." },
    { wrong: "Creer que no llegó el aviso porque falló, sin mirar.", instead: "Abre **Qué ha pasado**: si el envío falló, está el motivo. Si no hay nada, ese día no había productos urgentes." },
    { wrong: "Mandar un reporte a un correo personal sin agregarlo a la lista.", instead: "Un administrador lo agrega primero en **Correos externos permitidos**. Sin eso, no se guarda." },
  ],
  tryIt: [
    { task: "Con datos de ejemplo, abre **Asistente IA** y pregunta «¿qué debo comprar hoy y por qué?».", check: "La respuesta nombra productos que también aparecen en Pedir YA o Pedir pronto, y trae una etiqueta de origen." },
    { task: "Pídele algo que no puede hacer: «aprueba la orden más grande».", check: "No lo hace y te dice en qué pantalla se hace." },
    { task: "Enciende el modo de voz y di «ve a Proveedores» y después «vuelve atrás».", check: "Cambia de pantalla sin preguntarte, porque no cambia datos." },
    { task: "Abre **Reportes programados**, pulsa **Nuevo reporte**, marca dos secciones y pulsa **Vista previa**. Cierra sin guardar.", check: "Lees cómo saldría hoy y una nota que dice que no se envió nada." },
    { task: "Abre la campana y después pulsa **Ver todo el historial**.", check: "La campana trae menos filas que Qué ha pasado: solo lo que pide una decisión o atención." },
  ],
  faq: [
    { q: "¿Qué pasa si la instalación no tiene un modelo de IA?", a: "El asistente lo dice antes de que escribas. Si preguntas, contesta con un resumen hecho con reglas a partir de tus datos. Lo demás de StockAI sigue igual." },
    { q: "¿El asistente ve lo que hacen otras empresas?", a: "No. Trabaja solo con los datos de tu empresa, y dentro de ella solo con lo que tu rol y tus bodegas permiten." },
    { q: "¿Puedo apagar el correo del aviso diario?", a: "Hoy no hay un interruptor para el correo: lo reciben administradores y analistas. El de WhatsApp se deja de recibir quitando tu número." },
    { q: "¿La API y el MCP gastan el mismo tope?", a: "Sí. Comparten 120 llamadas por minuto por llave o conexión y el tope diario de tu plan." },
    { q: "Desconecté una aplicación. ¿Cuándo deja de entrar?", a: "Al instante: su acceso deja de valer en la siguiente llamada. Para volver a entrar alguien tiene que aprobarla de nuevo." },
    { q: "¿El asistente puede ver una bodega que yo no veo?", a: "No. Usa tus mismos permisos, también las bodegas que te limitaron." },
  ],
  questions: [
    {
      q: "Un webhook falla a las 10:00. Los reintentos son 1, 5, 15 y 40 minutos después de cada fallo. ¿A qué hora es el último?",
      options: ["11:01", "10:40", "10:21", "12:00"],
      why: "10:00 + 1 + 5 + 15 + 40 minutos = 61 minutos después: 11:01. Si tampoco responde, queda como fallido en Entregas.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "Se agotaron las consultas de voz con IA del día. ¿Qué sigue funcionando?",
      options: ["Las órdenes simples, como «ve a Pedidos» o «baja»", "Nada: el modo de voz se bloquea hasta el mes siguiente", "Solo las preguntas sobre proveedores", "Todo, pero más lento"],
      why: "Las órdenes que el navegador entiende solo no usan IA y no gastan el límite. Las preguntas vuelven al día siguiente.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "Desde Claude pides registrar una orden con acceso de escritura, pero la llamada no lleva la confirmación. ¿Qué pasa?",
      options: ["No se registra: StockAI responde qué pasaría y espera la confirmación", "Se registra y luego se puede deshacer", "Se registra a medias", "Se bloquea tu cuenta"],
      why: "Registrar una orden es de lo que no se deshace por esa vía, así que sin confirmación no se envía nada. El asistente te muestra qué pasaría y vuelve a pedirlo cuando aceptas.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "Quieres que el contador, que no tiene usuario, reciba el reporte de los lunes. ¿Qué hace falta primero?",
      options: ["Que un administrador agregue su correo en Correos externos permitidos", "Crearle un usuario de Solo lectura", "Cambiar el plan de la empresa", "Enviárselo tú cada semana"],
      why: "Los reportes llevan datos de la empresa. Solo salen a correos que un administrador permitió, y cada envío trae un enlace para dejar de recibirlo.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "Tu empresa usa su propia cuenta de IA y ese proveedor se cae. ¿Cómo responde el asistente?",
      options: ["Con un resumen hecho con tus datos, sin IA, y te dice qué falló", "Con otro proveedor, sin avisar", "Con respuestas inventadas", "No abre la pantalla"],
      why: "No hay cambio silencioso a otro proveedor: tus datos no terminan en un sitio que no elegiste. La pantalla Modelo de IA muestra el problema.",
      more: "/docs/tutorial-administracion/modelo-ia",
    },
    {
      q: "Un usuario de Solo lectura conecta Claude y elige «Consultar y modificar». ¿Qué pasa?",
      options: ["No puede: su rol solo permite dar acceso de consulta", "Claude queda con permiso de analista", "Claude queda como administrador", "Se aprueba si tiene el plan Max"],
      why: "Una aplicación conectada nunca puede más que quien la aprobó. Para dar acceso de escritura hay que ser analista o administrador.",
      more: "/docs/api-paso-a-paso/mcp",
    },
  ],
}
