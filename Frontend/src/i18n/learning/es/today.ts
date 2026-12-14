import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Decir de memoria desde dónde hasta dónde va cada señal del semáforo.",
    "Rehacer con una calculadora la cantidad que sugiere una tarjeta.",
    "Distinguir el mínimo de compra de las cajas completas y usar cada uno donde corresponde.",
    "Decidir qué pedir primero cuando el dinero no alcanza para todo.",
    "Llevar una rutina semanal que termine en órdenes registradas y no en listas sueltas.",
  ],
  sections: [
    {
      title: "Qué hay en el Panel y en qué orden",
      body: [
        "Arriba están cuatro cifras: **Productos vigilados**, **Riesgo hoy** (los que están en Pedir YA), **Esta semana** (los que están en Pedir pronto) y **Valor en bodega**. Debajo, las tarjetas: primero las urgentes y después las de esta semana. Dentro de cada grupo van de mayor a menor dinero en riesgo, y cada grupo muestra como máximo 10 tarjetas. Si **Riesgo hoy** dice 23, hay 13 más que no ves aquí.",
        "El Panel no tiene filtros. Para ver todos los productos de una señal, entra a **Inventario** y pulsa el recuadro de esa señal; ahí también puedes buscar por código, nombre o proveedor y filtrar por clase.",
        "Las cuentas usan el stock que cargaste y las ventas con que entrenaste. Si el stock lleva 21 días o más sin actualizarse, o las ventas tienen 45 días o más, verás **El semáforo está desactualizado**. Con datos así, que no haya alertas no significa que todo esté bien.",
      ],
      tip: "Con los datos de ejemplo ese aviso es normal: sus ventas terminan el 31 de marzo de 2025.",
    },
    {
      title: "Las cinco señales y sus límites exactos",
      body: [
        "Todo parte de tres números. La cobertura es para cuántos días alcanza tu stock: tu posición (stock más lo que viene en camino y llega a tiempo) dividida entre la venta diaria pronosticada. El tiempo de entrega es cuántos días tarda el proveedor desde que pides. El punto de reorden (la tarjeta lo llama **Cuándo pedir**) son las unidades con las que ya hay que pedir: lo que se vende mientras llega el pedido y hasta que llegue el siguiente, más un colchón de seguridad.",
        "**Pedir YA**: la cobertura es menor que la mitad del tiempo de entrega. **Pedir pronto**: no es urgente, pero el stock está en el punto de reorden o por debajo. **OK**: por encima del punto de reorden y por debajo del límite de sobra. **Sobra mercadería**: la cobertura llega a 3 veces el tiempo de entrega o al doble del punto de reorden medido en días, lo que sea mayor. **Sin datos**: falta el stock o el pronóstico.",
        "Dos casos especiales: un producto sin demanda pronosticada y con stock es **Sobra mercadería**; sin demanda y sin stock es **OK**, porque no hay nada que pedir.",
      ],
      tip: "Los números 0,5 y 3 son los de fábrica. Un analista o administrador puede cambiarlos para toda la empresa, para un proveedor o para una categoría en **Reglas del semáforo**, dentro de **Configurar inventario**. El límite de Pedir pronto no se cambia ahí: es siempre el punto de reorden.",
    },
    {
      title: "La cuenta de la cantidad, paso a paso",
      body: [
        "La cantidad sugerida es lo que falta para volver al punto de reorden. Solo aparece en Pedir YA y Pedir pronto; en las demás señales es 0. El colchón de seguridad sale de cuánto se ha equivocado el pronóstico y del nivel de seguridad que pediste (95 % si no elegiste otro). Si el proveedor es irregular en sus entregas, el colchón crece.",
        "Los días a cubrir son el tiempo de entrega más la frecuencia de pedido: el pedido debe durar hasta que llegue el siguiente. La frecuencia es la que registraste en **Frecuencia de pedido (días)**, o la que la app aprendió de tus órdenes, o 7 días si no hay ninguna de las dos (la tarjeta lo marca como supuesto). El límite de Pedir YA sigue mirando solo el tiempo de entrega.",
        "Las unidades en camino (pedidos y traslados que aún no llegan) se restan de la cantidad y también cuentan en la señal, siempre que lleguen dentro del tiempo de entrega más la frecuencia de pedido: la señal mira tu posición, no solo el estante. Lo que llega después de esa ventana no la cambia. Por eso un producto con el camión llegando a tiempo no se pinta urgente solo porque el estante esté vacío.",
      ],
      steps: [
        "Venta diaria por los días a cubrir: lo que se va a vender.",
        "Más el colchón de seguridad: el resultado es el punto de reorden.",
        "Menos el stock actual y menos lo que ya viene en camino.",
        "Si el resultado es 0 o menos, no hay nada que pedir. Si es positivo, se redondea hacia arriba a unidades enteras.",
        "Si el mínimo de compra es mayor, se sube hasta el mínimo.",
      ],
      tip: "En **Inventario**, abre un producto para ver **Cómo se calculó esta recomendación**: son estos mismos pasos con tus números.",
      warn: "Si no configuraste el tiempo de entrega, la app asume 15 días y marca el valor como estimado. Es lo primero que conviene corregir: mueve la señal y la cantidad.",
    },
    {
      title: "Mínimo de compra y cajas completas no son lo mismo",
      body: [
        "El mínimo de compra (**Mínimo por pedido**, también llamado MOQ) es un piso: nunca se sugiere menos que eso, y por encima se sugiere justo lo que hace falta. Si necesitas 520 y el mínimo es 500, la sugerencia es 520, no 1.000.",
        "Las cajas completas (**Unidades por caja**) son un múltiplo: si el proveedor solo vende cajas de 24, no puedes pedir 28. La tarjeta del Panel ya sube la cantidad a cajas completas, después de aplicar el mínimo. Lo que no mira es el pedido entero: eso lo hace **Plan con restricciones**, que ajusta todas las cantidades juntas a cajas, mínimos, escalas de precio, pedido mínimo del proveedor, contenedores y presupuesto.",
        "El plan es una propuesta. No cambia nada hasta que pulsas **Usar estas cantidades en el carrito**; en ese momento los productos que ya tienen tarjeta toman la cantidad del plan y entran al carrito.",
      ],
      steps: [
        "Pulsa **Calcular plan**.",
        "Compara la columna Panel con la columna Plan y lee la columna Por qué.",
        "Si te convence, pulsa **Usar estas cantidades en el carrito**.",
        "Revisa el carrito antes de generar la orden.",
      ],
    },
    {
      title: "Cuando el dinero no alcanza: riesgo y presupuesto",
      body: [
        "**En riesgo si esperas** es el valor de lo que podrías dejar de vender: venta diaria por los días del tiempo de entrega que tu stock no cubre, por el precio de venta. Si no hay precio, usa el costo. Si no hay ninguno, dice **Valor desconocido: sin precio ni costo registrado**; eso no es cero. Con el estante vacío cuenta el tiempo de entrega completo. La tarjeta con el monto más alto lleva **Pedir primero**.",
        "En **Presupuesto de compras** un analista o administrador define un monto para un mes, un trimestre o un rango propio, y para toda la empresa, una bodega, un proveedor, una categoría o un centro de costo. Cuentan lo recibido y lo que viene en camino. Con un presupuesto activo, cada tarjeta muestra **Dentro del presupuesto**, **Parcial por presupuesto**, **Aplazado: presupuesto** o **Sin costo**. Es solo una guía: no cambia cantidades.",
        "El orden es fijo: primero los Pedir YA y después los Pedir pronto. Dentro de cada grupo, primero los que protegen más dinero en riesgo por cada unidad de dinero gastada. Si una línea no cabe entera, se financia una parte solo si alcanza el mínimo de compra y al menos la cuarta parte de lo sugerido.",
      ],
      warn: "Un presupuesto normal avisa y deja pasar. Uno con **Tope duro** rechaza el pedido, salvo que un administrador lo autorice escribiendo el motivo. También lo frena si una línea no tiene costo registrado, porque no se puede medir.",
    },
    {
      title: "Trabajar una tarjeta",
      body: [
        "Toca el número de **Pedir:** para cambiar la cantidad; acepta decimales para productos que se venden por kilo. En **Proveedor:** eliges otro proveedor. Al cambiar cualquiera de los dos, el producto entra al carrito aunque no hayas pulsado **Aprobar**.",
        "Cambiar el proveedor en la tarjeta no recalcula la cantidad ni el tiempo de entrega: solo cambia a quién va la línea. Si el cambio es para siempre, hazlo en la ficha del producto en **Inventario**.",
        "**Deshacer** saca la línea del carrito sin opinar sobre la sugerencia. **Rechazar** dice que no la seguiste. No son lo mismo: usa Deshacer cuando te equivocaste de botón. **Restaurar** trae de vuelta una rechazada y la deja aprobada.",
      ],
      tip: "Lee las notas pequeñas de la tarjeta: **Falta email o WhatsApp** quiere decir que la orden no se podrá enviar sola a ese proveedor, y la del reloj avisa que está tardando más de lo habitual.",
    },
    {
      title: "El carrito, la orden y el envío",
      body: [
        "Al aprobar aparece la barra del carrito con los productos, el total y, si tienes precios, cuánto protege el pedido en ventas y en margen. El total usa el costo: los productos sin costo quedan fuera y la barra dice cuántos son. El carrito vive en la pantalla: si sales del Panel o recargas la página antes de generar la orden, se pierde.",
        "Antes de generar, revisa los paneles que aparecen encima: el aviso del presupuesto, **Te conviene subir la cantidad** (cuando pedir más baja el precio y de verdad conviene, con **Subir cantidad**) y, si tienes cuentas por pagar, **Caja disponible:**, donde escribes cuánto dinero tienes y la app dice si la compra cabe con lo que ya te vence. Con dos o más bodegas, elige en **Entregar en** a cuál llega.",
        "**Descargar orden de compra** guarda una sola orden con todas las líneas, aunque sean de varios proveedores, y descarga el archivo. Cada tarjeta pasa a decir en qué orden quedó y esas unidades cuentan como en camino. Después, **Enviar a proveedores ahora** manda a cada proveedor solo sus líneas.",
      ],
      steps: [
        "Aprueba las tarjetas y revisa el total.",
        "Atiende el aviso de presupuesto, la escala de precio y la caja.",
        "Pulsa **Descargar orden de compra**.",
        "Si la orden necesita aprobación, pulsa **Pedir aprobación**. Si no, pulsa **Enviar a proveedores ahora** o déjalo para después en **Pedidos**.",
      ],
      warn: "Una línea sin precio se valora con el costo registrado. Si tampoco hay costo, el valor de la orden es desconocido y se pide aprobación si existe alguna regla que le aplique por bodega y proveedor.",
    },
    {
      title: "Una rutina semanal que funciona",
      body: [
        "Las señales se recalculan con el stock de cada momento, así que el Panel sirve si lo miras seguido y si el stock está al día. Quince minutos tres veces por semana rinden más que una mañana entera una vez al mes.",
        "Lo que está en **Más análisis** (compras sugeridas, picos de demanda, cambios de demanda, recomendaciones y dinero parado) se abre cuando tienes tiempo. Las compras sugeridas de ahí responden otra pregunta, cubrir todo el plazo del plan, y por eso sus cantidades pueden ser distintas de las tarjetas. No pidas el mismo producto por los dos lados.",
      ],
      steps: [
        "Lunes: confirma las entregas que llegaron (**Confirmar**, arriba) y actualiza el stock. Sin eso, las cuentas usan números viejos.",
        "Lunes: resuelve todas las urgentes. Cada una termina aprobada, editada o rechazada.",
        "Miércoles: revisa **Esta semana** y junta las líneas del mismo proveedor en una orden.",
        "Viernes: abre **Más análisis**, mira los picos de demanda y lo que sobra, y frena esos pedidos.",
        "Una vez al mes: carga las ventas nuevas, actualiza el pronóstico y corrige los valores estimados con **Qué configurar primero**.",
      ],
      tip: "Si otra bodega tiene de sobra, el Panel sugiere moverlo antes que comprarlo: **Crear transferencia** no cuesta dinero.",
    },
  ],
  examples: [
    {
      title: "Una tarjeta completa, de la cobertura al dinero en riesgo",
      situation: "Un producto vende 12 unidades al día, el proveedor tarda 10 días, no hay frecuencia de pedido registrada (la app supone 7), el colchón de seguridad es 30, quedan 45 unidades, no hay nada en camino, el mínimo de compra es 1 y se vende a $9.",
      steps: [
        "Cobertura: 45 entre 12 son 3,75 días.",
        "Límite de Pedir YA: la mitad de 10 son 5 días. 3,75 es menos que 5, la señal es **Pedir YA**.",
        "Días a cubrir: 10 de entrega más 7 supuestos son 17. Venta en esos días: 12 por 17 son 204. Punto de reorden: 204 + 30 = 234.",
        "Cantidad: 234 menos 45 son 189. Es entero y pasa del mínimo, se sugieren 189.",
        "Dinero en riesgo: los días sin cubrir son 10 menos 3,75, es decir 6,25. 12 por 6,25 por $9 son $675.",
      ],
      result: "La tarjeta dice Pedir YA, 189 unidades, y $675 en riesgo a precio de venta.",
    },
    {
      title: "El mismo producto con seis niveles de stock",
      situation: "Vende 10 al día, el proveedor tarda 10 días y el colchón es 40. Le pides cada 7 días. Punto de reorden: 10 por 17 (10 de entrega y 7 de frecuencia de pedido) más 40 son 210 unidades, que son 21 días. Límite de sobra: el mayor entre 30 días (3 por 10) y 42 días (2 por 21), o sea 42.",
      table: {
        head: ["Stock", "Cobertura (días)", "Señal", "Cantidad"],
        rows: [
          ["49", "4,9", "Pedir YA", "161"],
          ["50", "5,0", "Pedir pronto", "160"],
          ["209", "20,9", "Pedir pronto", "1"],
          ["211", "21,1", "OK", "0"],
          ["419", "41,9", "OK", "0"],
          ["420", "42,0", "Sobra mercadería", "0"],
        ],
      },
      steps: [
        "49: 4,9 es menor que 5, la mitad de 10. Cantidad: 210 menos 49 son 161.",
        "50: 5,0 ya no es menor que 5. Está bajo el punto de reorden: Pedir pronto, 160.",
        "209: todavía bajo 210. Falta 1 unidad.",
        "211: por encima de 210. No se sugiere nada.",
        "419 y 420: el límite de sobra es 42 días, y con 42,0 ya es sobra.",
      ],
      result: "Pasar de 50 a 49 unidades cambia la urgencia pero apenas la cantidad. La señal dice cuándo, la cantidad dice cuánto.",
    },
    {
      title: "Mínimo, unidades enteras y lo que ya viene",
      situation: "Vende 8,5 al día, el proveedor tarda 12 días, la frecuencia de pedido es la supuesta de 7, el colchón es 25,4 y hay 40 en bodega. Lo que viene en camino llega dentro de la ventana de 19 días y cuenta como parte de la posición.",
      table: {
        head: ["En camino", "Mínimo", "Antes de redondear", "Cantidad sugerida"],
        rows: [
          ["60", "1", "86,9", "87"],
          ["60", "24", "86,9", "87"],
          ["60", "100", "86,9", "100"],
          ["150", "100", "0", "0"],
        ],
      },
      steps: [
        "Días a cubrir: 12 más 7 son 19. Venta en esos días: 8,5 por 19 son 161,5. Punto de reorden: 161,5 + 25,4 = 186,9.",
        "Con 60 en camino: 186,9 menos 40 menos 60 son 86,9. Se redondea a 87. La posición es 100, que son 11,8 días: está bajo el punto de reorden (22 días), así que es **Pedir pronto**.",
        "Con mínimo 24: 87 ya pasa de 24. No sube a 96, porque el mínimo no es un múltiplo.",
        "Con mínimo 100: 87 no llega, sube a 100.",
        "Con 150 en camino: la posición es 190, 22,4 días. 186,9 menos 190 es negativo: no hay nada que pedir y la señal es **OK**.",
      ],
      result: "87, 87, 100 y 0. En el último caso lo que ya viene en camino cubre el punto de reorden y la tarjeta ni siquiera aparece como pendiente.",
    },
    {
      title: "Quedan $2.000 de presupuesto y hacen falta $2.600",
      situation: "Tres líneas. A y B están en Pedir YA, C en Pedir pronto. El orden lo da el dinero en riesgo dividido entre el costo de la línea.",
      table: {
        head: ["Línea", "Señal", "Unidades y costo", "Costo total", "En riesgo", "Riesgo entre costo"],
        rows: [
          ["A", "Pedir YA", "120 a $10", "$1.200", "$1.800", "1,5"],
          ["B", "Pedir YA", "90 a $10", "$900", "$1.800", "2,0"],
          ["C", "Pedir pronto", "100 a $5", "$500", "$1.000", "2,0"],
        ],
      },
      steps: [
        "Primero los Pedir YA. B tiene 2,0 y A 1,5: va B, $900. Quedan $1.100.",
        "A cuesta $1.200 y no cabe entera. Con $1.100 alcanzan 110 unidades.",
        "El mínimo de A es 50 y la cuarta parte de 120 es 30. 110 pasa de los dos: se financia parcial, $1.100. Quedan $0.",
        "C queda aplazada porque el presupuesto se agotó, aunque también tiene 2,0: es Pedir pronto.",
      ],
      result: "B **Dentro del presupuesto**, A **Parcial por presupuesto** con 110 de 120, C **Aplazado: presupuesto**. Total $2.000.",
    },
  ],
  cases: [
    {
      title: "La ferretería que compraba por costumbre",
      business: "Ferretería, 1 bodega, 600 productos",
      situation: "El dueño pedía cada lunes lo mismo. El Panel muestra 14 productos en riesgo hoy y tiene dinero para unos pocos.",
      steps: [
        "Lee las tarjetas urgentes de arriba hacia abajo: ya vienen ordenadas por dinero en riesgo.",
        "Abre **Ver por qué** en las primeras y encuentra dos con stock para 6 días y un tiempo de entrega estimado en 15. El límite de urgencia es 7,5, pero el proveedor en realidad tarda 4.",
        "Corrige esos días en la ficha del proveedor y vuelve a entrar al Panel. Con 4 días el límite es 2, y 6 ya no es urgente.",
        "Pulsa **Inventario** y el recuadro **Pedir YA** para ver las que no cabían en las 10 tarjetas.",
        "Aprueba lo urgente y genera la orden.",
      ],
      outcome: "Los dos productos con el plazo corregido dejan de estar entre los urgentes y el dinero va a los que sí corren riesgo. La lista de los lunes ya no manda.",
    },
    {
      title: "La farmacia con cajas cerradas",
      business: "Farmacia de barrio con 3 distribuidoras",
      situation: "Una distribuidora solo vende cajas de 12 y exige un pedido mínimo en dinero. Las cantidades del Panel (por ejemplo 28) no se pueden pedir porque en StockAI todavía no está cargada la caja.",
      steps: [
        "En **Inventario** registra 12 en **Unidades por caja** de esos productos y el pedido mínimo en la ficha del proveedor.",
        "En el Panel abre **Plan con restricciones** y pulsa **Calcular plan**.",
        "Lee la columna Por qué: **Pedido mínimo del proveedor** y lo que ajustó.",
        "Vuelve a las tarjetas: el producto que estaba en 28 ya dice 36, tres cajas, porque dos cajas son 24 y no alcanzan. Eso lo hizo la caja registrada en el paso 1.",
        "Pulsa **Usar estas cantidades en el carrito** y genera la orden.",
      ],
      outcome: "La orden sale en cajas enteras y llega al mínimo, sin hacer la cuenta en una hoja aparte.",
    },
    {
      title: "La veterinaria que pide cada dos semanas",
      business: "Distribuidora veterinaria",
      situation: "Su proveedor de vacunas tarda 10 días, pero ella solo le pide cada 14. Entre pedido y pedido se quedaba sin producto aunque seguía la sugerencia.",
      steps: [
        "Registra 14 en **Frecuencia de pedido (días)** del proveedor. La app ahora cubre 24 días en lugar de los 17 que suponía.",
        "Una vacuna vende 6 al día, con un colchón de 20: el punto de reorden es 6 por 24 más 20, 164 unidades.",
        "Con 90 en bodega son 15 días, más que 5: no es Pedir YA, pero está bajo 164 y sale en **Esta semana**.",
        "La cantidad es 164 menos 90, 74 unidades. La aprueba y la envía.",
      ],
      outcome: "Sin registrar la frecuencia, la app suponía 7 días: punto de reorden 6 por 17 más 20, 122 unidades, y sugería 32. Con los 14 días reales pide 74, lo que de verdad hace falta para llegar al siguiente ciclo.",
    },
    {
      title: "Cosmética con presupuesto de tope duro",
      business: "Tienda de cosmética, 2 compradoras y una administradora",
      situation: "La administradora fijó un presupuesto mensual con **Tope duro**. A mitad de mes quedan $800 y el carrito suma $1.050.",
      steps: [
        "La compradora ve sobre el carrito que el pedido supera en $250 lo que queda y que solo un administrador puede autorizarlo.",
        "Mira las etiquetas de las tarjetas: una línea de $300 dice **Aplazado: presupuesto**. La saca con **Deshacer**.",
        "El carrito baja a $750 y cabe. Pulsa **Descargar orden de compra**.",
        "Para la línea aplazada, la administradora decide si vale la pena: si la aprueba, escribe el motivo antes de generar el pedido.",
      ],
      outcome: "La compra urgente sale el mismo día y la excepción queda decidida por quien corresponde, con su motivo registrado.",
    },
    {
      title: "Distribuidora de bebidas antes de un feriado",
      business: "Distribuidora de bebidas, 2 bodegas",
      situation: "Viene un feriado largo. El semáforo muestra OK en agua y gaseosas, pero el comprador sabe que se vende más.",
      steps: [
        "Abre **Más análisis** y lee los picos de demanda: el agua tiene un pico en 12 días y el proveedor tarda 9, así que la pantalla da una fecha límite para pedir.",
        "Ve una sugerencia de mover cajas desde la otra bodega y pulsa **Crear transferencia**.",
        "Para el resto, crea la orden a mano en **Pedidos** antes de la fecha límite.",
        "En el Panel revisa que lo pedido aparezca como en camino para no pedirlo dos veces.",
      ],
      outcome: "Parte de la necesidad se resuelve sin comprar y el pedido sale antes de que el semáforo cambie de color.",
    },
  ],
  mistakes: [
    { wrong: "Tratar el mínimo de compra como si fuera el tamaño de la caja y subir a mano de 520 a 1.000.", instead: "El mínimo es un piso. Para cajas, registra **Unidades por caja**: la tarjeta ya sube a cajas completas." },
    { wrong: "Pedir otra vez una tarjeta urgente con cantidad 0.", instead: "Mira lo que viene en camino: ya está pedido. Si ese pedido no va a llegar, cancélalo o registra lo que llegó." },
    { wrong: "Creer que Valor desconocido significa que no hay dinero en riesgo.", instead: "Carga el precio de venta o el costo. Sin ninguno, la línea queda al final aunque sea la más importante." },
    { wrong: "Cambiar el proveedor en la tarjeta y esperar que cambie la cantidad.", instead: "La tarjeta solo cambia a quién va la línea. El tiempo de entrega se corrige en la ficha del producto o del proveedor." },
    { wrong: "Armar el carrito por la mañana y salir del Panel para generarlo por la tarde.", instead: "Genera la orden en la misma visita. Queda guardada en **Pedidos** y la puedes enviar después." },
    { wrong: "Pedir lo mismo desde una tarjeta y desde **Convertir en OC** en **Más análisis**.", instead: "Elige un solo camino por producto. El botón de Más análisis crea la orden al instante." },
  ],
  tryIt: [
    {
      task: "Con los datos de ejemplo, abre el Panel y cuenta las tarjetas. Luego compara con **Productos vigilados**, **Riesgo hoy** y **Esta semana**.",
      check: "**Productos vigilados** dice 14 y Aceite de Oliva 1L está entre las urgentes. La cantidad de tarjetas de cada grupo coincide con **Riesgo hoy** y **Esta semana**.",
    },
    {
      task: "Abre **Ver por qué** en Aceite de Oliva 1L y divide **Stock actual** entre **Demanda diaria pronosticada**.",
      check: "El resultado es, salvo redondeo, la **Cobertura actual** (hay 100 unidades). Y es menor que la mitad de los 10 días de entrega: por eso es Pedir YA.",
    },
    {
      task: "Cambia la cantidad de una tarjeta tocando el número de **Pedir:**, sin pulsar **Aprobar**. Después pulsa **Limpiar**.",
      check: "Al cambiar el número aparece la barra del carrito. Con **Limpiar** la barra desaparece y la tarjeta vuelve a ofrecer **Aprobar**.",
    },
    {
      task: "En **Inventario**, abre Arroz 5kg y rehaz con una calculadora **Cómo se calculó esta recomendación**.",
      check: "Venta diaria por días, más colchón, menos stock, menos lo que viene en camino, da la línea **Antes de redondear** (puede haber una diferencia pequeña por el redondeo).",
    },
    {
      task: "En **Presupuesto de compras** pulsa **Nuevo presupuesto**, para toda la empresa y el mes actual, con un monto de 500 y sin tope duro. Guarda.",
      check: "Al menos una tarjeta muestra **Aplazado: presupuesto** o **Parcial por presupuesto**. Ninguna cantidad sugerida cambió.",
    },
  ],
  faq: [
    { q: "¿Por qué una tarjeta urgente sugiere 0 unidades?", a: "Porque hay un pedido o un traslado en camino que ya cubre lo que falta. La señal mira tu posición (lo que hay más lo que llega dentro del tiempo de entrega más la frecuencia de pedido) y la cantidad descuenta lo mismo. Si lo que viene cubre el punto de reorden, la tarjeta sale en OK con 0." },
    { q: "¿Por qué la cobertura dice semanas y no días?", a: "Porque tus compras se calculan por semana, por ejemplo si tu archivo es semanal. El tiempo de entrega siempre se muestra en días." },
    { q: "¿La app envía pedidos sola?", a: "No. Guarda la orden cuando tú la generas y la envía cuando tú lo pides. Con aprobaciones configuradas, además espera a que alguien apruebe." },
    { q: "¿Qué hace el porcentaje de seguridad de no quedarme sin producto?", a: "Cuanto más alto, mayor el colchón y más pronto pide. Subirlo en los productos que no pueden faltar es mejor que subir la cantidad a mano cada semana." },
    { q: "¿Un usuario de solo lectura puede usar el Panel?", a: "Puede leer las tarjetas y **Ver por qué**, pero no cambiar cantidades, aprobar ni generar órdenes." },
    { q: "¿Qué significa el aviso de venta intermitente?", a: "Que ese producto pasa muchos días sin ventas y la app no puede prometer el porcentaje de seguridad elegido. Revisa la cantidad con tu criterio antes de aprobar." },
  ],
  questions: [
    {
      q: "Un producto necesita 27,4 unidades y el proveedor tiene un mínimo de 24. ¿Cuánto sugiere la tarjeta?",
      options: ["28", "48", "24", "27,4"],
      why: "Se redondea a unidades enteras, 28, y como ya pasa del mínimo se queda ahí. El mínimo no es un múltiplo: 48 sería el resultado si fueran cajas de 24.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "En una tarjeta cambias el proveedor por otro que tarda el doble. ¿Qué pasa con la cantidad sugerida?",
      options: [
        "No cambia: la línea solo queda dirigida al otro proveedor y entra al carrito",
        "Se duplica porque el tiempo de entrega es el doble",
        "Se vuelve 0 hasta que entrenes otra vez",
        "La tarjeta se rechaza sola",
      ],
      why: "La tarjeta cambia el destino de la línea, no la cuenta. Si el cambio es definitivo, corrige el proveedor y los días en la ficha del producto, y la señal y la cantidad se recalculan.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "El Panel no muestra nada urgente, pero dice que el semáforo está desactualizado porque el stock lleva 25 días sin cambios. ¿Qué haces?",
      options: [
        "Actualizas el stock antes de confiar en el Panel",
        "Nada: sin alertas no hay riesgo",
        "Entrenas de nuevo con las mismas ventas",
        "Subes el nivel de seguridad de todos los productos",
      ],
      why: "Con el stock de hace 25 días la cuenta se hace sobre cantidades que ya cambiaron. La falta de alertas no es una buena noticia, es falta de información.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Eres analista y tu carrito supera un presupuesto con Tope duro. ¿Cuál es el camino?",
      options: [
        "Sacar líneas hasta que quepa, o pedirle a un administrador que lo autorice con un motivo",
        "Generar la orden dos veces, porque la segunda pasa",
        "Borrar el costo de los productos para que no sumen",
        "Cambiar el proveedor de las líneas para que el tope no se entere",
      ],
      why: "El tope duro rechaza el pedido y solo un administrador puede autorizarlo. Quitar costos no sirve: una línea sin costo tampoco pasa un tope duro, porque no se puede medir.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Dos productos están en Pedir YA. Uno muestra $675 en riesgo y el otro, Valor desconocido. ¿Cómo lo lees?",
      options: [
        "El segundo puede ser más o menos importante: hay que cargar su precio o su costo para saberlo",
        "El segundo no arriesga nada y puede esperar",
        "El segundo vale más, por eso no se muestra",
        "El segundo está mal cargado y hay que rechazarlo",
      ],
      why: "Sin precio ni costo, la app no inventa un valor. Queda al final de la lista por falta de dato, no por ser menos importante.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Tocaste la cantidad de una tarjeta solo para probar y la cambiaste de 60 a 80. No pulsaste Aprobar. ¿Dónde está esa línea?",
      options: [
        "En el carrito con 80 unidades, hasta que pulses Deshacer o Limpiar",
        "En ningún lado: sin Aprobar no cuenta",
        "En Pedidos, como borrador",
        "En el carrito, pero con las 60 originales",
      ],
      why: "Editar la cantidad o el proveedor cuenta como una decisión y mete la línea al carrito. Deshacer la saca; Limpiar vacía el carrito entero.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
