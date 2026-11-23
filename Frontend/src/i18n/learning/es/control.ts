import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Encender las aprobaciones: elegir quién aprueba y escribir una regla que no frene el trabajo diario.",
    "Saber cuánto vale una orden para StockAI, también cuando le faltan precios.",
    "Pedir, aprobar, rechazar y delegar sin que una orden se quede detenida.",
    "Poner un presupuesto simple o con tope duro y leer cuánto queda de verdad.",
    "Usar el panel de caja antes de comprar y encontrar después quién autorizó qué.",
  ],
  sections: [
    {
      title: "Qué controla StockAI y qué no",
      body: [
        "Hay dos controles distintos. La **aprobación** decide si una orden ya creada puede salir hacia el proveedor. El **presupuesto** mira, en el momento de crear la orden, si lo pedido cabe en lo que la empresa quiere gastar.",
        "Una orden que espera aprobación existe y se ve en **Pedidos**, pero no se puede enviar ni sacar su PDF. Nadie puede saltarse el control por no pedir la aprobación: la orden queda sujeta a la regla desde que su valor la cumple.",
        "StockAI no mueve dinero ni conoce tu cuenta bancaria. El presupuesto mide lo que se pide; el panel de caja calcula vencimientos con lo que tú registraste.",
      ],
    },
    {
      title: "Encender las aprobaciones",
      body: [
        "Lo hace un administrador con acceso a todas las bodegas, en **Configuración**, sección Equipo, **Aprobación de órdenes**. Primero se marcan las personas: StockAI no deja crear una regla si no hay quien apruebe, porque congelaría todas las órdenes.",
        "Una regla puede valer para todas las órdenes o solo para una bodega o un proveedor. Se puede **Pausar** y **Reactivar** sin perderla. Al eliminarla, las órdenes que dependían de ella dejan de necesitar aprobación.",
      ],
      steps: [
        "En **Quién puede aprobar**, marca por lo menos a dos personas.",
        "En **Agregar una regla**, escribe el **Valor desde el que se pide aprobación**.",
        "Si quieres, pon el **Límite de autoaprobación (opcional)**. Tiene que ser mayor que el valor de la regla.",
        "Si quieres, elige **Solo para la bodega** o **Solo para el proveedor**.",
        "Pulsa **Agregar regla** y confirma que diga **Las aprobaciones están activas.**",
      ],
      warn: "Con reglas activas no puedes quitar al último aprobador. Marca primero a otra persona o pausa las reglas.",
    },
    {
      title: "Cuánto vale una orden",
      body: [
        "El valor es la suma de las líneas: cantidad por precio, en la moneda de tu empresa. Las líneas en otra moneda se convierten con la tasa que tenía la orden.",
        "Si una línea no tiene precio, o el precio es cero, se valora con el costo guardado del producto: el más alto entre tus bodegas. Así, dejar el precio en blanco no sirve para pasar por debajo de una regla. El precio de la orden no cambia; es solo la valoración.",
        "Si tampoco hay costo guardado, o falta la tasa de cambio, el valor es desconocido y aparece **Valor desconocido: faltan costos**. Desconocido no es pequeño: la orden necesita aprobación si hay cualquier regla que coincida con su bodega y su proveedor, y nadie puede aprobar la suya.",
      ],
      tip: "Carga los costos en Inventario. Una orden con todos sus costos se aprueba más rápido que una con huecos.",
    },
    {
      title: "Pedir, decidir y autoaprobarse",
      body: [
        "Quien pide la aprobación es un analista o un administrador. Los aprobadores reciben un correo, y en la campana aparece que hay órdenes esperando su decisión. Al decidir, le llega un correo a quien la pidió.",
        "Una aprobación vale por el monto que se vio. Si después la orden vale más, por ejemplo porque subió el costo guardado de una línea sin precio, vuelve a **Necesita aprobación** y hay que pedirla de nuevo. Si vale menos, la aprobación sigue valiendo.",
        "Con varias reglas que coinciden manda la más estricta: la que no permite autoaprobarse gana a la que sí, y entre iguales, la de mayor valor. Por debajo del límite de autoaprobación, quien pidió la orden puede aprobarla si además es aprobador.",
      ],
      steps: [
        "Quien compra genera la orden y pulsa **Pedir aprobación**. El botón pasa a **Esperando aprobación**.",
        "Quien aprueba abre **Pedidos**, recuadro **Órdenes por aprobar**, y lee el monto, quién la pidió, los proveedores y la bodega.",
        "Pulsa **Aprobar**, o **Rechazar**, escribe el **Motivo del rechazo (obligatorio)** y pulsa **Rechazar la orden**.",
        "Si se aprobó, quien la pidió ya puede enviarla. Si se rechazó, corrige lo que faltaba y la pide otra vez, o la cancela y hace otra.",
      ],
    },
    {
      title: "Cuando quien aprueba no está",
      body: [
        "**Delegar mis aprobaciones**, en Pedidos, nombra a un sustituto entre dos fechas, de un año como máximo. Termina sola el último día y se puede anular antes. El sustituto decide solo lo que su delegante podría decidir: sus bodegas y su límite de autoaprobación. La decisión queda a nombre de los dos.",
        "Si tu instalación tiene activados los enlaces de decisión, el correo de aviso trae un botón que abre una página para aprobar o rechazar sin iniciar sesión. Cada enlace es de una sola persona, sirve una vez y vence a las 72 horas. Abrir la página no decide nada; hay que pulsar el botón.",
        "También puede llegar por WhatsApp, si el plan incluye WhatsApp y la persona tiene su número verificado.",
      ],
      steps: [
        "En **Pedidos**, pulsa **Delegar aprobaciones**.",
        "Elige **Quién te sustituye**, **Desde** y **Hasta (incluido)**. Escribe una nota si quieres.",
        "Pulsa **Guardar delegación**. Verás quién te sustituye y hasta cuándo.",
        "Para cortarla antes, pulsa **Anular**.",
      ],
      warn: "La delegación cubre las aprobaciones por regla. En una cadena, cada nivel lo decide alguien que cumple ese nivel por sí mismo.",
    },
    {
      title: "Centros de costo y cadenas de aprobación",
      body: [
        "Un **centro de costo** es un lugar desde el que se gasta, como una sucursal o un departamento. La orden se carga a uno al crearla. Los centros pueden estar dentro de otros y nunca se borran: se pausan, porque las órdenes viejas siguen apuntando a ellos.",
        "Una **cadena** pide varios niveles de firma según el monto. Cada tramo empieza en un valor y tiene uno o más niveles, en orden; cada nivel es un rol o personas con nombre. Quien pidió la orden nunca aprueba un nivel y nadie aprueba dos niveles de la misma orden. Un rechazo en cualquier nivel rechaza la orden.",
        "Una cadena por defecto cubre las órdenes sin centro. Sin ella, esas órdenes quedan con **Falta centro o cadena** y no se pueden enviar hasta asignarles un centro. Una orden que se pasó de un presupuesto al crearla, o que tiene alguna línea sin valor conocido, va al tramo más alto de su cadena.",
      ],
      tip: "Si la pantalla dice que los centros y las cadenas no están disponibles en esta instalación, las reglas de arriba siguen funcionando.",
    },
    {
      title: "Presupuestos de compras",
      body: [
        "Se crean en el **Panel de compras**, recuadro **Presupuesto de compras**, con **Nuevo presupuesto**. Los definen analistas y administradores. El periodo puede ser un mes, un trimestre o un rango propio, y se aplica a toda la empresa, una bodega, un proveedor, una categoría o un centro de costo. No puede haber dos activos del mismo alcance que se crucen en fechas.",
        "Cuenta las órdenes creadas dentro del periodo y que no se cancelaron. **Recibido** es lo que ya llegó, **En camino** lo que falta. Lo que queda es el monto menos las dos cosas. Un presupuesto dentro de otro nunca puede usar más de lo que le queda al de arriba.",
        "El plan de qué financiar primero solo marca las líneas: dentro del presupuesto, parcial o aplazado. No crea pedidos ni cambia cantidades. Con **Tope duro**, un pedido que no cabe, o que no se puede medir porque le falta costo o tasa de cambio, se rechaza salvo que un administrador lo autorice con un motivo. Una llave de API no puede autorizarlo.",
      ],
    },
    {
      title: "Caja, pagos y registro",
      body: [
        "El panel **Caja — cuentas por pagar** aparece en el Panel de compras junto al carrito cuando hay algo que pagar. Toma las órdenes enviadas y no pagadas, y les suma los días de crédito de cada proveedor. Escribe tu **Caja disponible:** y te dice si la compra cabe en los próximos 30 días.",
        "Entiende plazos como «30 días», «contado», «quincenal» o «2 meses». Uno como «30/60/90» o «a convenir» no lo adivina: lo ya enviado se lista aparte y, en la compra nueva, se cuenta como de contado. Al pagar una factura, pulsa **Marcar como pagada** en Pedidos; **Desmarcar pago** la devuelve.",
        "Todo queda en **Qué ha pasado**: reglas cambiadas, aprobaciones pedidas, niveles firmados, rechazos con su motivo, presupuestos superados y topes autorizados. En la pestaña **Auditoría** un administrador lo filtra y lo exporta.",
      ],
    },
  ],
  examples: [
    {
      title: "Dos reglas a la vez",
      situation: "Regla A: órdenes de 5.000 o más, con autoaprobación por debajo de 8.000. Regla B: órdenes de 20.000 o más, sin autoaprobación. La compradora, que también es aprobadora, genera cuatro órdenes.",
      table: {
        head: ["Orden", "Reglas que cumple", "¿Necesita aprobación?", "¿Puede aprobarla ella?"],
        rows: [
          ["3.900", "Ninguna", "No", "No hace falta"],
          ["6.200", "A", "Sí", "Sí: 6.200 es menor que 8.000"],
          ["9.500", "A", "Sí", "No: 9.500 no es menor que 8.000"],
          ["24.000", "A y B", "Sí", "No: B no lo permite"],
        ],
      },
      steps: [
        "3.900 es menor que 5.000: no cumple ninguna regla y se envía como siempre.",
        "6.200 cumple A y está por debajo de su límite de autoaprobación (8.000): pide y aprueba ella misma.",
        "9.500 cumple A pero ya no está por debajo de 8.000: decide otra persona.",
        "24.000 cumple A y B. Manda la más estricta, B, que no permite autoaprobarse.",
      ],
      result: "El límite de autoaprobación deja fluir las compras medianas y reserva a otra persona las grandes.",
    },
    {
      title: "Una orden con una línea sin precio",
      situation: "Regla: órdenes de 700 o más. La orden lleva 40 cajas a 12 cada una y 30 bolsas sin precio. El costo guardado de la bolsa es 9,20 en Norte y 9,50 en Centro.",
      table: {
        head: ["Línea", "Cantidad", "Precio en la orden", "Se valora a", "Valor"],
        rows: [
          ["Cajas", "40", "12,00", "12,00", "480"],
          ["Bolsas", "30", "Sin precio", "9,50 (el costo más alto)", "285"],
          ["Total", "", "", "", "765"],
        ],
      },
      steps: [
        "Cajas: 40 × 12 = 480.",
        "Bolsas: sin precio, se usa el costo más alto guardado: 30 × 9,50 = 285.",
        "Total: 480 + 285 = 765. Como 765 es 700 o más, necesita aprobación.",
        "Si la bolsa no tuviera ningún costo guardado, el total sería desconocido: también necesitaría aprobación, aunque la regla fuera de 50.000, y nadie podría aprobar su propia orden.",
      ],
      result: "Dejar un precio en blanco no baja el valor que ve el control. Cargar el costo sí quita la duda.",
    },
    {
      title: "Cuánto queda del presupuesto del mes",
      situation: "Presupuesto de junio para toda la empresa: 12.000. Recibido: 4.500. En camino: 3.300. Hoy es 15 de junio (30 días). Llega un pedido de 5.000.",
      table: {
        head: ["Concepto", "Cuenta", "Resultado"],
        rows: [
          ["Pedido hasta hoy", "4.500 + 3.300", "7.800"],
          ["Queda", "12.000 − 7.800", "4.200"],
          ["Parte usada", "7.800 ÷ 12.000", "65 %"],
          ["Parte del mes", "15 ÷ 30", "50 %"],
          ["Cierre al ritmo actual", "7.800 × 30 ÷ 15", "15.600"],
          ["Exceso proyectado", "15.600 − 12.000", "3.600"],
          ["El pedido de 5.000 se pasa por", "5.000 − 4.200", "800"],
        ],
      },
      steps: [
        "Se suma lo recibido y lo que viene en camino: 7.800. Quedan 4.200.",
        "Se gastó el 65 % con el 50 % del mes: el panel avisa que al ritmo actual se cierra en 15.600, 3.600 por encima.",
        "El pedido de 5.000 supera lo que queda por 800.",
        "Sin tope duro: se puede pedir y el exceso de 800 queda registrado. Con tope duro: se rechaza, salvo que un administrador escriba el motivo.",
      ],
      result: "Mirar solo lo recibido (4.500) haría creer que quedan 7.500. Lo que viene en camino ya está comprometido.",
    },
    {
      title: "¿Cabe la compra en la caja?",
      situation: "Hay 600 ya vencidos y 2.400 que vencen en los próximos 30 días. El carrito lleva: A, 1.500 de contado; B, 2.000 a 45 días; C, 800 con plazo «30/60/90». La caja disponible es 5.000.",
      table: {
        head: ["Parte", "Monto", "¿Entra en los 30 días?"],
        rows: [
          ["Ya comprometido", "600 + 2.400 = 3.000", "Sí"],
          ["Proveedor A, contado", "1.500", "Sí, vence hoy"],
          ["Proveedor B, 45 días", "2.000", "No, vence después de los 30 días"],
          ["Proveedor C, 30/60/90", "800", "Sí: plazo no legible, se toma de contado"],
        ],
      },
      steps: [
        "Esta compra dentro de los 30 días: 1.500 + 800 = 2.300.",
        "Total necesario: 3.000 + 2.300 = 5.300.",
        "La caja es 5.000, así que no cabe: faltan 5.300 − 5.000 = 300.",
        "Los 2.000 de B quedan fuera de la ventana por el crédito del proveedor.",
      ],
      result: "Si la dueña confirma con C que el plazo es de 45 días y lo escribe en su ficha, la compra baja a 1.500 en la ventana: 3.000 + 1.500 = 4.500, y cabe en 5.000.",
    },
  ],
  cases: [
    {
      title: "Órdenes partidas para no pedir permiso",
      business: "Mayorista de abarrotes, 2 bodegas",
      situation: "La regla pide aprobación desde 5.000. Al gerente le llaman la atención dos órdenes del mismo día al mismo proveedor, de 2.600 cada una. Juntas son 5.200.",
      steps: [
        "Abre **Qué ha pasado**, pestaña **Auditoría**, y filtra las órdenes creadas ese día por esa persona.",
        "Comprueba que la regla mira cada orden por separado, así que ninguna la cumplía.",
        "En el **Panel de compras** crea un **Nuevo presupuesto** para ese proveedor, por mes, con **Tope duro**.",
        "Desde entonces, la segunda orden se mide contra lo que queda del mes, aunque sea pequeña.",
      ],
      outcome: "La regla cuida cada orden grande y el presupuesto cuida la suma. Las dos cosas juntas cierran el hueco.",
    },
    {
      title: "Un pedido urgente por encima del tope",
      business: "Distribuidora de bebidas, temporada de calor",
      situation: "Presupuesto del mes con tope duro: 30.000. Recibido 14.000 y en camino 9.500. Hay que pedir 8.000 de agua embotellada.",
      steps: [
        "El analista arma el pedido en el **Panel de compras**. Quedan 30.000 − 14.000 − 9.500 = 6.500, y el carrito avisa que se pasa por 1.500.",
        "Lee **Solo un administrador puede autorizar este pedido.** y llama a la gerente.",
        "La gerente abre el mismo pedido y escribe el **Motivo para superar el tope (obligatorio)**: ola de calor, pedido de los supermercados.",
        "Genera la orden. En la actividad queda **Tope duro superado con autorización**, con su nombre y el motivo.",
      ],
      outcome: "La compra sale el mismo día y el cierre de mes no tiene sorpresas: el exceso de 1.500 tiene dueño y explicación.",
    },
    {
      title: "Mercadería nueva sin costos",
      business: "Ropa importada, 3 tiendas",
      situation: "Cargan 60 modelos nuevos sin costo y generan la orden. La aprobadora ve **Valor desconocido: faltan costos** y no sabe qué está aprobando.",
      steps: [
        "La aprobadora pulsa **Rechazar** y escribe el motivo: faltan los costos de la colección nueva.",
        "El comprador carga los costos de los modelos en **Inventario**.",
        "Vuelve a **Pedidos** y pulsa **Pedir aprobación**. Ahora la orden muestra su monto.",
        "La aprobadora la revisa y pulsa **Aprobar**.",
      ],
      outcome: "Se aprueba un número, no una intención. La tienda agrega el costo a su lista de pasos para dar de alta productos.",
    },
    {
      title: "Sucursales con firma en dos niveles",
      business: "Repuestos automotores, 4 sucursales",
      situation: "Las compras de cada sucursal las revisa su jefe. Desde 15.000 también debe firmar gerencia.",
      steps: [
        "El administrador crea cuatro **Centros de costo**, uno por sucursal, dentro de uno llamado Sucursales.",
        "Crea una cadena por sucursal: un tramo desde 2.000 con Nivel 1 **Personas con nombre** (el jefe de esa sucursal), y otro desde 15.000 con ese mismo Nivel 1 y Nivel 2 **Rol administrador**.",
        "Agrega una cadena por defecto para lo que no tenga centro.",
        "Al comprar, quien genera la orden elige su **Centro de costo**.",
        "Una orden de 16.400 espera primero al jefe y luego a gerencia; una de 1.800 no entra en la cadena.",
      ],
      outcome: "Cada jefe decide lo de todos los días y gerencia solo ve lo grande. Nadie firma dos veces la misma orden.",
    },
    {
      title: "Vacaciones sin frenar las compras",
      business: "Papelería, temporada escolar",
      situation: "La única aprobadora sale dos semanas justo cuando entran los pedidos de cuadernos.",
      steps: [
        "Antes de salir abre **Pedidos** y pulsa **Delegar aprobaciones**.",
        "Elige a la jefa de ventas en **Quién te sustituye**, pone las fechas y pulsa **Guardar delegación**.",
        "La jefa de ventas ve en Pedidos el recuadro **Órdenes por aprobar** con un aviso de que está sustituyendo a una aprobadora.",
        "Aprueba seis órdenes. La delegación termina sola el último día.",
      ],
      outcome: "Los cuadernos llegaron a tiempo. En el registro, cada decisión muestra quién la tomó y a nombre de quién.",
    },
  ],
  mistakes: [
    { wrong: "Poner la regla tan baja que todo espera aprobación.", instead: "Empieza con un monto que alcance al 10 o 20 por ciento de tus órdenes y ajústalo después de un mes." },
    { wrong: "Marcar a un solo aprobador.", instead: "Dos o más. Si hay uno y pide él la orden, nadie más puede decidirla, salvo por debajo del límite de autoaprobación." },
    { wrong: "Creer que aprobar una orden la envía.", instead: "Aprobar solo la libera. Alguien tiene que enviarla después desde Pedidos." },
    { wrong: "Leer lo que queda del presupuesto mirando solo lo recibido.", instead: "Suma también lo que está en camino: ya está comprometido." },
    { wrong: "Dejar a los proveedores sin plazo de pago y confiar en el panel de caja.", instead: "Escribe el plazo en la ficha. Sin plazo, la compra nueva se cuenta como de contado." },
    { wrong: "Usar un presupuesto simple cuando la empresa no puede pasarse por nada.", instead: "Activa **Tope duro**. El simple avisa y registra, pero deja pasar." },
  ],
  tryIt: [
    { task: "Con datos de ejemplo, abre **Aprobación de órdenes**, márcate en **Quién puede aprobar** y agrega una regla de 1 con límite de autoaprobación de 1.000.000.", check: "La pantalla dice **Las aprobaciones están activas.** y la regla aparece con los dos montos." },
    { task: "Aprueba un producto en el **Panel de compras** y genera la orden. Ábrela en **Pedidos**.", check: "La orden muestra **Necesita aprobación** y en lugar de enviar aparece **Pedir aprobación**." },
    { task: "Pulsa **Pedir aprobación** y luego **Aprobar** en **Órdenes por aprobar**.", check: "La marca de aprobación desaparece: está por debajo de tu límite de autoaprobación, así que pudiste decidirla tú." },
    { task: "Crea un **Nuevo presupuesto** del mes por 1, sin tope duro, y vuelve a aprobar un producto en el carrito. Luego edítalo y marca **Tope duro**.", check: "Primero lees que puedes pedirlo igual y quedará registrado. Con tope duro, el carrito te pide el **Motivo para superar el tope (obligatorio)** por ser administrador." },
    { task: "Deja todo como estaba: pausa la regla, desmarca **Presupuesto activo** y mira **Qué ha pasado**.", check: "La pantalla de aprobaciones dice que ninguna orden necesita aprobación, y en la actividad están los presupuestos y la orden." },
  ],
  faq: [
    { q: "¿La aprobación frena la creación de la orden?", a: "No. La orden se crea y se ve en Pedidos, y sus unidades cuentan como en camino. Lo que se frena es que salga: no se envía ni se genera su PDF." },
    { q: "¿Qué pasa si elimino una regla con órdenes esperando?", a: "Las órdenes que dependían solo de ella dejan de necesitar aprobación. Si prefieres no soltarlas, pausa la regla después de decidirlas." },
    { q: "¿Un administrador puede aprobar sin estar marcado?", a: "No para las reglas: aprobar exige estar marcado en Quién puede aprobar o sustituir a alguien que lo esté. En una cadena decide quien cumple el nivel." },
    { q: "¿Cuándo empieza a proyectar el cierre un presupuesto?", a: "Desde el tercer día del periodo. Antes dice que aún es pronto, porque con uno o dos días la proyección sería ruido." },
    { q: "Cancelé una orden. ¿Devuelve dinero al presupuesto?", a: "Sí: las órdenes canceladas no cuentan. Si la reabres, vuelve a contar." },
    { q: "¿Los presupuestos convierten monedas?", a: "Una línea en otra moneda cuenta por el valor que se registró al crear la orden. Si no había tasa de cambio, no se suma y el panel dice cuántas líneas quedaron fuera." },
  ],
  questions: [
    {
      q: "Te aprobaron una orden que valía 8.000, con una línea sin precio. Antes de enviarla, alguien sube el costo guardado de ese producto y la orden pasa a valer 9.200. ¿Qué pasa?",
      options: ["Vuelve a necesitar aprobación: lo aprobado fue 8.000", "Se envía: ya estaba aprobada", "Se envían solo 8.000", "Se aprueba sola por ser la misma orden"],
      why: "La aprobación vale por el monto que se vio. Si la orden pasa a valer más, hay que pedirla de nuevo; si vale menos, sigue valiendo.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Una línea de 30 unidades no tiene precio y el producto tiene un costo guardado de 9,50. ¿Cuánto suma a la orden para la regla?",
      options: ["285: se valora con el costo guardado", "0: sin precio no vale nada", "30: una unidad monetaria por pieza", "Nada: la línea se ignora"],
      why: "30 × 9,50 = 285. Dejar el precio en blanco no sirve para pasar por debajo de una regla.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Luis, que solo ve la bodega Norte, delega sus aprobaciones en Marta. Llega una orden para la bodega Sur. ¿Puede decidirla Marta por esa delegación?",
      options: ["No: solo decide lo que Luis podría decidir", "Sí: la delegación le da todas las bodegas", "Sí, si Luis le avisa por correo", "Solo si la orden es pequeña"],
      why: "Quien sustituye nunca puede más que quien delega: mismas bodegas y mismo límite de autoaprobación.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Presupuesto del mes: 12.000. Recibido 4.500, en camino 3.300. ¿Cuánto queda?",
      options: ["4.200", "7.500", "8.700", "12.000"],
      why: "12.000 − 4.500 − 3.300 = 4.200. Lo que viene en camino ya está comprometido aunque no haya llegado.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "En el panel de caja, un proveedor te da 45 días de crédito. ¿Cómo cuenta su parte del carrito en los próximos 30 días?",
      options: ["No cuenta: vence después de la ventana", "Cuenta completa, porque se pide hoy", "Cuenta la mitad", "Cuenta como de contado"],
      why: "Cada línea se fecha con el crédito de su proveedor. La pantalla dice cuánto de la compra cae fuera de la ventana.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Una cadena tiene dos niveles y el mismo administrador cumple los dos. Ya aprobó el primero. ¿Qué pasa con el segundo?",
      options: ["Tiene que firmarlo otra persona: nadie aprueba dos niveles de la misma orden", "Lo aprueba él mismo con otro clic", "Se aprueba solo", "Se salta, porque ya hay una firma"],
      why: "Dos niveles quieren decir dos miradas. Al pedir la aprobación, StockAI comprueba que haya gente distinta para cada nivel.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
  ],
}
