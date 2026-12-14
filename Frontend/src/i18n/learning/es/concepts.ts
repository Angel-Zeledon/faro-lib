import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 30,
  goals: [
    "Calcular a mano el punto de reorden, el colchón y la cantidad a pedir igual que StockAI, y comprobarlo en la pantalla.",
    "Explicar de dónde salió el tiempo de entrega de un producto y cuándo lo reemplaza el aprendido.",
    "Elegir un nivel de servicio por producto o por clase ABC sabiendo cuánto dinero agrega al colchón.",
    "Decidir si conviene subir una cantidad por un descuento, contando lo que cuesta mantener la mercadería.",
    "Reconocer un faltante escondido en la historia y evitar que el pronóstico lo aprenda como falta de interés.",
  ],
  sections: [
    {
      title: "Tiempo de entrega y su variabilidad",
      body: [
        "El **tiempo de entrega** son los días entre que haces el pedido y que la mercadería está en tu bodega. StockAI usa el primero que encuentre de esta lista: el aprendido de las recepciones de ese proveedor; el que escribiste en el producto; el **Tiempo de entrega (días)** de la ficha del proveedor; y si no hay ninguno, 15 días, marcado como un supuesto.",
        "Se aprende con 3 recepciones completas o más. Se calcula el promedio de los días entre la orden y la llegada de las últimas unidades, dándole más peso a las entregas recientes: cada tres recepciones hacia atrás, el peso se reduce a la mitad. Así un proveedor que empezó a tardar más se nota pronto, y una sola entrega rara no reescribe todo. Se redondea a días enteros. La evidencia manda sobre lo declarado: si el proveedor promete 7 y llega en 12, se planifica con 12.",
        "La **variabilidad** es cuánto cambia ese tiempo de una entrega a otra. Sale de las mismas recepciones. Con menos de 3, se usa **Variabilidad (días)** de la ficha del proveedor. Si no hay ninguna, no se supone variabilidad y el colchón solo cubre los cambios de la venta.",
      ],
      tip: "En **Proveedores**, la columna de aprendizaje dice en qué punto va cada uno: cuántas entregas lleva registradas y cuántas le faltan para que el tiempo se ajuste solo.",
    },
    {
      title: "Cobertura y punto de reorden",
      body: [
        "La **cobertura** se calcula sobre tu posición, que es el stock actual más lo que viene en camino y llega dentro del tiempo de entrega y la frecuencia de pedido, dividida entre la venta esperada por periodo. La venta esperada es el promedio del pronóstico durante el tiempo de entrega, con los eventos y ajustes que caigan ahí.",
        "El **punto de reorden** es el nivel en el que toca pedir: venta por día × (tiempo de entrega + frecuencia de pedido) + stock de seguridad. La **frecuencia de pedido** es cada cuánto le pides a ese proveedor y se escribe en su ficha, en **Frecuencia de pedido (días)**. Entra en la cuenta porque el pedido de hoy tiene que durar hasta que llegue el siguiente. Si la dejas vacía, StockAI usa la que aprendió de tus órdenes con ese proveedor (con 3 o más) y, si no hay, supone 7 días, el ciclo semanal, y lo marca como supuesto.",
        "Si tu cuenta calcula por semana o por mes, StockAI convierte los días a esa unidad antes de multiplicar: 14 días son 2 semanas. Por eso, cuando hagas la cuenta a mano, usa la misma unidad en todo.",
      ],
      warn: "Si a un proveedor le pides cada 15 días y no escribes la frecuencia, StockAI supone 7 y la cantidad sugerida queda corta en 8 días de venta.",
    },
    {
      title: "Stock de seguridad y nivel de servicio",
      body: [
        "El **stock de seguridad** (o colchón) es lo que tienes de más para dos sorpresas: vender más de lo esperado y que el proveedor se atrase. La fórmula es z × √(T × σd² + d² × σT²). T es tiempo de entrega más frecuencia de pedido, σd (sigma) es cuánto varía la venta por día, d es la venta por día, σT es la variabilidad del tiempo de entrega y z es un número que depende del nivel de servicio.",
        "El **nivel de servicio** es la seguridad de no quedarte sin producto mientras esperas el pedido. De fábrica es 95 %. El z vale 1,282 para 90 %, 1,645 para 95 %, 1,881 para 97 % y 2,326 para 99 %. Cada punto adicional cuesta más que el anterior. De fábrica el porcentaje es por ciclo de pedido: 95 % es quedarte sin stock en 1 ciclo de cada 20. La empresa puede medirlo en **unidades servidas (fill rate)**, o sea despachar 95 de cada 100 unidades que te piden, y entonces suele hacer falta un colchón más chico; se elige en **Inventario**, en «Qué significa tu nivel de servicio».",
        "Cuando el motor pudo medir los errores reales del pronóstico a lo largo del tiempo de entrega, ese colchón medido reemplaza a la parte de la venta en la fórmula. La parte del proveedor se sigue sumando. La pantalla lo aclara: el colchón sale de los errores reales y no de la fórmula estándar.",
      ],
      tip: "Las dos partes se combinan con cuadrados, no se suman. Por eso, si una es mucho más grande, la otra casi no pesa: reducir la variabilidad del proveedor puede bajar más el colchón que afinar el pronóstico.",
    },
    {
      title: "Las cinco señales, con su regla exacta",
      body: [
        "**Pedir YA**: la cobertura es menor que 0,5 veces el tiempo de entrega. **Pedir pronto**: la cobertura no supera el punto de reorden expresado en días. **Sobra mercadería**: la cobertura llega al mayor de 3 veces el tiempo de entrega o 2 veces el punto de reorden en días. **OK**: todo lo que queda en medio. **Sin datos**: falta el stock o el pronóstico.",
        "Los números 0,5 y 3 se cambian en **Configurar inventario**, en **Reglas del semáforo**, para toda la empresa o para un proveedor. El primero admite de 0,1 a 0,95 y el segundo de 1,5 a 12. Antes de guardar ves cuántos productos cambiarían de señal. **Pedir pronto** no es configurable: para que avise antes se sube el nivel de servicio.",
        "Dos casos especiales: un producto con stock y sin venta pronosticada queda en **Sobra mercadería**, y uno sin stock y sin venta queda en **OK**, porque no hay nada que pedir ni nada detenido.",
      ],
      warn: "La señal mira tu posición: lo que tienes más lo que viene en camino y llega dentro del tiempo de entrega y la frecuencia de pedido. Un pedido que llega más tarde no cuenta todavía, y uno que ya viene a tiempo evita que pidas dos veces lo mismo. Registra la llegada cuando ocurra.",
    },
    {
      title: "Cuánto pedir: mínimo, cajas y lo que viene en camino",
      body: [
        "Cantidad = punto de reorden - stock actual - en camino, nunca menos de cero, redondeada hacia arriba a unidades enteras. **En camino** es lo pedido en órdenes abiertas menos lo ya recibido, más los traslados entre bodegas que van hacia ahí. Solo **Pedir YA** y **Pedir pronto** llevan cantidad.",
        "La **compra mínima** (MOQ) es un piso. Si hacen falta 520 y el mínimo es 500, se sugieren 520, no 1.000. Si hacen falta 13 y el mínimo es 60, se sugieren 60. Un proveedor que solo vende cajas cerradas es otra cosa: se anota en **Unidades por caja** del producto y la cantidad se sube a cajas completas, después de aplicar el mínimo. Si hacen falta 37 y la caja trae 24, se sugieren 48: dos cajas. El **Plan con restricciones** del **Panel de compras** las respeta también cuando ajusta todo junto.",
        "StockAI no calcula el lote económico (EOQ), una fórmula de los libros que busca la cantidad que equilibra el costo de hacer pedidos con el de guardar. Pide lo necesario para volver al punto de reorden y, si hay descuentos por cantidad, evalúa aparte si conviene subir.",
      ],
      tip: "Para rehacer la cuenta, abre la fila del producto en **Inventario** y lee **Cómo se calculó esta recomendación**: los pasos están en el mismo orden que esta lección.",
    },
    {
      title: "ABC y XYZ: no todos los productos merecen lo mismo",
      body: [
        "La clase **ABC** ordena los productos por el dinero que mueven: venta por día × costo. Se suman de mayor a menor. Son A mientras lo acumulado antes de ellos es menos de 80 %, B mientras es menos de 95 % y C el resto. Un producto sin costo registrado entra como si costara 1, así que puede quedar en una clase que no le toca.",
        "La clase **XYZ** mide qué tan predecible es la venta con el coeficiente de variación: la desviación típica (cuánto se aparta la venta de su promedio) dividida entre ese promedio. X es menos de 0,5, Y hasta menos de 1,0 y Z desde 1,0. Un AZ mueve mucho dinero y es difícil de prever: es el que más atención merece.",
        "En **Configurar inventario**, **Nivel de servicio por clase ABC**, StockAI sugiere 98 % para A, 95 % para B y 90 % para C. No cambia nada hasta que pulsas **Aplicar**, y solo toca los productos que usan el valor de fábrica.",
      ],
      warn: "Un producto que después cambia de clase conserva el nivel que le aplicaste. Revisa las clases cada tanto: un producto que pasó de A a C se queda con su colchón grande.",
    },
    {
      title: "Sobrestock, dinero detenido y descuentos por cantidad",
      body: [
        "Guardar mercadería cuesta: el dinero queda inmovilizado, ocupa espacio y puede vencerse. StockAI usa 20 % del valor al año como costo de mantener si la empresa no configuró otro. Con ese número evalúa los descuentos: en el **Panel de compras** aparece **Te conviene subir la cantidad** cuando el ahorro supera lo que cuesta mantener las unidades extra.",
        "El ahorro es cantidad nueva × (precio actual - precio con descuento). El costo de mantener las unidades extra es unidades extra × (2 × stock al llegar + cantidad nueva) ÷ (2 × venta por día) × precio con descuento × 20 % ÷ 365. No lo recomienda si la cobertura pasaría del menor de 3 veces el tiempo de entrega o 90 días, ni si el ahorro neto es menos de 1 % del pedido.",
        "**Dinero parado**, en **Análisis** de **Inventario**, mira otra cosa: productos cuyo stock no ha bajado en 90 días o más, según el registro real. Puede incluir productos en **OK**. Los que no tienen costo quedan fuera del total.",
      ],
      tip: "Las escalas de precio se cargan en **Proveedores**, en **Escalas de precio**. Sin escalas cargadas, no hay nada que evaluar.",
    },
    {
      title: "Ventas perdidas y faltantes escondidos en la historia",
      body: [
        "Un archivo de ventas registra lo que se vendió, no lo que la gente quería comprar. Si el producto estuvo agotado, ese día aparece con cero. El pronóstico lo lee como falta de interés, sugiere menos, el producto se agota de nuevo y el error se alimenta solo.",
        "Si tu archivo trae el inventario y lo indicas al confirmar columnas, StockAI encuentra los días con stock en cero y sube esas ventas hasta lo que la serie venía vendiendo, según el nivel reciente y el día de la semana. Nunca baja una venta y no la sube a más de 3 veces el nivel. Necesita al menos 14 periodos sin faltante por producto. Lo cuenta en los avisos de la corrida, en **Corregimos automáticamente**. Sin esa columna no puede distinguir un día sin ventas de uno sin producto, y lo avisa al revisar el archivo.",
        "**Costo de ignorar** (en **Análisis**) mira los productos que el semáforo marcó para pedir y que no pediste dentro del margen (14 días de fábrica). Solo habla de quiebre si de verdad se vio el stock en cero, y estima: venta por día × días sin stock, por el precio de venta de hoy. Cinco días sin un producto que vende 12 por día a 7 son 60 unidades y 420.",
      ],
      warn: "Una venta perdida no deja registro en tu sistema. Si alguien pregunta por un producto agotado, anótalo: es información que ninguna pantalla puede reconstruir.",
    },
  ],
  examples: [
    {
      title: "Punto de reorden y cantidad, paso a paso",
      situation: "Un producto vende 20 por día y esa venta varía 6 por día. El proveedor tarda 12 días, con variabilidad de 2. Le pides cada 7 días. Nivel de servicio 95 %. Hay 250 en stock y 60 en camino que llegan dentro de ese plazo. La compra mínima es 1.",
      table: {
        head: ["Pieza", "Cuenta", "Resultado"],
        rows: [
          ["Días a cubrir", "12 + 7", "19"],
          ["Venta en esos días", "20 × 19", "380"],
          ["Parte de la venta", "19 × 6²", "684"],
          ["Parte del proveedor", "20² × 2²", "1.600"],
          ["Colchón", "1,645 × √2.284", "78,62"],
          ["Punto de reorden", "380 + 78,62", "458,62"],
        ],
      },
      steps: [
        "Raíz de 2.284: 47,79. Por 1,645: 78,62.",
        "Cantidad: 458,62 - 250 - 60 = 148,62.",
        "Se redondea hacia arriba: 149.",
        "Posición: 250 + 60 = 310 unidades. Cobertura: 310 ÷ 20 = 15,5 días. El punto de reorden en días es 458,62 ÷ 20 = 22,9 y la mitad del tiempo de entrega es 6.",
        "15,5 no es menor que 6 y sí es menor que 22,9.",
      ],
      result: "Señal **Pedir pronto**, cantidad 149. El colchón lo manda el proveedor: su parte (1.600) pesa más del doble que la de la venta (684).",
    },
    {
      title: "Cuánto cuesta subir el nivel de servicio",
      situation: "El mismo producto, con una variación combinada de 47,79 unidades y un costo de 5 por unidad. ¿Cuánto dinero ocupa el colchón según el nivel?",
      table: {
        head: ["Nivel", "z", "Colchón (unidades)", "Dinero en el colchón"],
        rows: [
          ["90 %", "1,282", "61,27", "306,35"],
          ["95 %", "1,645", "78,62", "393,10"],
          ["97 %", "1,881", "89,90", "449,50"],
          ["99 %", "2,326", "111,16", "555,80"],
        ],
      },
      steps: [
        "Colchón = z × 47,79.",
        "Dinero = colchón × 5.",
        "De 90 % a 95 %: 393,10 - 306,35 = 86,75 por 5 puntos.",
        "De 97 % a 99 %: 555,80 - 449,50 = 106,30 por solo 2 puntos.",
      ],
      result: "Los últimos puntos son los más caros. Por eso conviene reservar 98 % o 99 % para los productos que de verdad no pueden faltar.",
    },
    {
      title: "Clases ABC de una ferretería pequeña",
      situation: "Seis productos, con su venta por día y su costo. Se ordenan por valor y se mira lo acumulado antes de cada uno.",
      table: {
        head: ["Producto", "Venta × costo", "Parte", "Acumulado antes", "Clase"],
        rows: [
          ["Cemento", "30 × 8 = 240", "48 %", "0 %", "A"],
          ["Pintura", "10 × 12 = 120", "24 %", "48 %", "A"],
          ["Varilla", "12 × 5 = 60", "12 %", "72 %", "A"],
          ["Cable", "5 × 10 = 50", "10 %", "84 %", "B"],
          ["Brocha", "10 × 2 = 20", "4 %", "94 %", "B"],
          ["Tornillos", "4 × 2,50 = 10", "2 %", "98 %", "C"],
        ],
      },
      steps: [
        "Total: 240 + 120 + 60 + 50 + 20 + 10 = 500.",
        "La varilla empieza con 72 % acumulado, menos de 80 %: es A, aunque con ella se llegue a 84 %.",
        "La brocha empieza en 94 %, menos de 95 %: es B.",
        "Los tornillos empiezan en 98 %: son C.",
      ],
      result: "Tres productos concentran el 84 % del valor. Ahí va el nivel de servicio alto y ahí se cuenta el inventario primero.",
    },
    {
      title: "El descuento que conviene y el que no",
      situation: "Pides 100 unidades a 10. El proveedor ofrece 9,50 desde 150 y 9,20 desde 300. Vendes 10 por día, tienes 60 en stock y el proveedor tarda 10 días.",
      table: {
        head: ["Escala", "Ahorro", "Cobertura", "Límite", "Decisión"],
        rows: [
          ["150 a 9,50", "150 × 0,50 = 75", "(60 + 150) ÷ 10 = 21 días", "30 días", "Conviene"],
          ["300 a 9,20", "300 × 0,80 = 240", "(60 + 300) ÷ 10 = 36 días", "30 días", "No: sobraría"],
        ],
      },
      steps: [
        "Límite: el menor de 3 × 10 = 30 días y 90 días, o sea 30.",
        "Stock cuando llegue: 60 - 10 × 10 es negativo, así que cuenta como 0.",
        "Costo de mantener las 50 extra: 50 × (0 + 150) ÷ (2 × 10) = 375 unidades-día; × 9,50 × 20 % ÷ 365 = 1,95.",
        "Ahorro neto: 75 - 1,95 = 73,05, más que 1 % de 1.425 (14,25).",
        "Desembolso adicional hoy: 150 × 9,50 - 100 × 10 = 425.",
      ],
      result: "Conviene subir a 150 si puedes pagar 425 más hoy. La escala de 300 ahorra más sobre el papel, pero dejaría 36 días de mercadería y el semáforo la llamaría sobrante.",
    },
  ],
  cases: [
    {
      title: "Los medicamentos que no pueden faltar",
      business: "Farmacia con dos sucursales",
      situation: "Todo está en el 95 % de fábrica. Quieren más seguridad solo en lo que mueve el negocio. En uno de esos productos, la variación combinada es de 30 unidades.",
      steps: [
        "Abren **Configurar inventario** y leen **Nivel de servicio por clase ABC**: productos y valor de cada clase.",
        "En la clase A pulsan **Aplicar** y confirman «Aplicar 98 % a la clase A».",
        "En **Inventario** filtran por **Clase A** y abren una fila para ver el colchón nuevo.",
        "Dejan B en 95 % y no tocan C todavía.",
      ],
      outcome: "Para 98 % el z es 2,054. El colchón de ese producto pasa de 1,645 × 30 = 49,35 a 2,054 × 30 = 61,62, unas 12 unidades más. Los que ya tenían un nivel puesto a mano no cambiaron.",
    },
    {
      title: "El proveedor que dice siete y tarda doce",
      business: "Distribuidora de bebidas",
      situation: "Un refresco vende 40 por día y esa venta varía 10. La ficha del proveedor dice 7 días, sin variabilidad. Registran tres llegadas completas, en este orden: 9, 14 y 13 días. Hay 500 en stock y no le han escrito frecuencia de pedido, así que StockAI supone 7 días.",
      steps: [
        "Cada vez que llega mercadería, en **Pedidos** usan **Registrar llegada** con la orden completa.",
        "En **Proveedores** ven que el aprendizaje llegó a tres entregas.",
        "En **Inventario** abren el refresco: el tiempo de entrega dice que fue aprendido.",
        "Conversan con el proveedor con los tres datos delante.",
      ],
      outcome: "Promedio pesado hacia lo reciente (13, 14 y 9, la más nueva primero): 12,3 días, que se redondean a 12; variabilidad 2,46. El punto de reorden pasa de 40 × 14 + 61,55 = 621,55 a 40 × 19 + 177,33 = 937,33. Con 500 en stock, la señal sigue en **Pedir pronto**, pero la cantidad pasa de 122 a 438 unidades. Antes el pedido habría salido corto.",
    },
    {
      title: "La temporada que no se vendió",
      business: "Tienda de ropa, tres locales",
      situation: "Quedaron 400 chaquetas de 12 cada una. El semáforo las tiene en **Sobra mercadería** en un local y en **OK** en otro.",
      steps: [
        "En **Inventario** abren **Análisis** y eligen **Dinero parado**, con 90 días mínimos sin moverse.",
        "Leen el valor detenido y la columna de días quieto, ordenada de más a menos dinero.",
        "Revisan en **Pedidos** si hay órdenes abiertas de ese producto y cancelan la que no hace falta.",
        "Abren la vista de cada local en **Inventario** para ver si StockAI propone transferir unidades a otro, y planean la rebaja.",
      ],
      outcome: "Hay 400 × 12 = 4.800 inmovilizados. Al 20 % anual que StockAI usa como costo de mantener, son 960 al año u 80 al mes mientras no se vendan. Con ese número se decide cuánto descuento vale la pena dar.",
    },
    {
      title: "Cuarenta y una necesarias y sesenta de mínimo",
      business: "Veterinaria con venta de alimento",
      situation: "Un alimento vende 4 por día, el proveedor tarda 15 días, le pides cada 7, el colchón es 15 y hay 62 bolsas. El mínimo del proveedor es 60.",
      steps: [
        "En **Inventario** abren la fila: punto de reorden 4 × (15 + 7) + 15 = 103.",
        "Leen «Antes de redondear»: 103 - 62 = 41, y debajo el redondeo al mínimo del proveedor: 60.",
        "Calculan qué pasa después: (62 + 60) ÷ 4 = 30,5 días.",
        "Anotan en **Proveedores** preguntar por un mínimo menor o por una escala de precio.",
      ],
      outcome: "El límite de sobrante es el mayor de 3 × 15 = 45 días y 2 × 25,75 = 51,5 días, o sea 51,5. Con 30,5 días, el producto queda en **OK**: aceptar el mínimo es razonable. La compra es de 60 porque el mínimo es un piso.",
    },
    {
      title: "Cuatro días sin arroz",
      business: "Supermercado pequeño de barrio",
      situation: "El arroz vende 50 por día, parejo todos los días. Durante 4 de los últimos 28 días no hubo producto y el archivo dice cero. El proveedor tarda 10 días. El sistema de la tienda también exporta el inventario de cada día.",
      steps: [
        "En **Mis ventas** suben el archivo y, en el paso de columnas, indican cuál es la columna de inventario.",
        "Entrenan y abren **Pronósticos**.",
        "Leen en los avisos de la corrida, en **Corregimos automáticamente**, los días agotados que se corrigieron.",
        "Comparan la sugerencia nueva con la anterior.",
      ],
      outcome: "Sin corregir, el promedio sería 24 × 50 ÷ 28 = 42,86 por día y la venta en 10 días, 428,6. Con los 4 días corregidos vuelve a 50 y a 500. Son unas 71 unidades que el pedido habría olvidado.",
    },
  ],
  mistakes: [
    {
      wrong: "Poner el nivel de servicio en 99 % a todos los productos por las dudas.",
      instead: "Usa las clases. El último punto es el más caro y el dinero del colchón de los C puede hacer falta en los A.",
    },
    {
      wrong: "Cambiar el tiempo de entrega del producto porque una vez el proveedor tardó mucho.",
      instead: "Registra las llegadas y deja que aprenda. Con 3 entregas, el promedio y la variabilidad entran solos.",
    },
    {
      wrong: "Dejar vacía la frecuencia de pedido cuando se compra cada quincena.",
      instead: "Escríbela en la ficha del proveedor. Sin ella, StockAI supone 7 días y la cantidad alcanza hasta una semana después de la entrega, no hasta el siguiente pedido.",
    },
    {
      wrong: "Tratar el mínimo del proveedor como si fuera un múltiplo y pedir 1.000 cuando hacían falta 520.",
      instead: "El mínimo es un piso. Si el proveedor vende solo cajas cerradas, anota **Unidades por caja** y la cantidad sugerida sube sola a cajas completas.",
    },
    {
      wrong: "Comprar más solo porque el precio por unidad baja.",
      instead: "Mira el ahorro neto y la cobertura. Un descuento que deja meses de mercadería se paga con espacio y dinero inmovilizado.",
    },
    {
      wrong: "Confirmar columnas sin indicar la de inventario cuando el archivo la tiene.",
      instead: "Indícala. Es lo único que le permite a StockAI distinguir un día sin ventas de un día sin producto.",
    },
  ],
  tryIt: [
    {
      task: "Con los datos de ejemplo, en **Inventario**, pestaña **Todos los productos**, abre la fila de SKU-009 (Atún en Lata 160g) y rehaz la cuenta del desglose con una calculadora.",
      check: "Venta diaria × días + colchón - stock actual da lo que dice **Antes de redondear**, con diferencias pequeñas por decimales. Si da menos de 48, la sugerencia es 48, el mínimo del proveedor.",
    },
    {
      task: "Pulsa **Editar** en SKU-009, cambia **Seguridad de no quedarte sin producto** a 99 % y guarda. Anota el colchón antes y después.",
      check: "El colchón creció y la cantidad a pedir también. Vuelve a 95 % y la cifra regresa a la de antes.",
    },
    {
      task: "En **Configurar inventario**, **Reglas del semáforo**, cambia 0,5 por 0,9 en **Pedir YA cuando el stock alcance para menos de** y espera la vista previa. No guardes.",
      check: "La pantalla dice cuántos de los 14 productos cambiarían de señal. Sal sin guardar: en **Inventario** todo sigue igual.",
    },
    {
      task: "En la misma pantalla, lee **Nivel de servicio por clase ABC** con los datos de ejemplo.",
      check: "Los productos de las tres clases suman 14 y los niveles sugeridos son 98 %, 95 % y 90 %. La suma de los valores de la demanda es 100 %.",
    },
    {
      task: "Calcula si SKU-004 (Azúcar 2kg: 7.000 en stock, 15 días de entrega) debería estar en **Sobra mercadería**. Busca su venta diaria en el desglose.",
      check: "7.000 dividido entre su venta diaria da muchos más días que 3 × 15 = 45. La señal en pantalla es **Sobra mercadería**.",
    },
  ],
  faq: [
    {
      q: "¿Por qué mi producto sigue en Pedir YA si ya hice el pedido?",
      a: "La señal mira tu posición: el stock más lo que viene en camino y llega dentro del tiempo de entrega más la frecuencia de pedido. Si el pedido llega después de esa ventana, o es demasiado chico para subir la posición sobre la mitad del tiempo de entrega, la tarjeta sigue en **Pedir YA**. Cuando cuenta, la tarjeta baja a Pedir pronto u OK.",
    },
    {
      q: "¿El 95 % quiere decir que el pronóstico acierta el 95 % de las veces?",
      a: "No. Es la meta de disponibilidad mientras esperas un pedido. Cuánto acierta el pronóstico se mide aparte, en **Pronóstico vs. realidad**.",
    },
    {
      q: "¿Por qué el tiempo de entrega dice que es estimado?",
      a: "Porque nadie lo cargó y todavía no hay 3 entregas completas de ese proveedor: se usan 15 días. Se elige largo a propósito, porque suponer de menos se descubre con un faltante.",
    },
    {
      q: "¿Puedo hacer que Pedir pronto avise antes?",
      a: "Sí, subiendo el nivel de servicio del producto o anotando la frecuencia de pedido real del proveedor. Las dos cosas suben el punto de reorden.",
    },
    {
      q: "Un producto intermitente tiene un aviso junto a su nivel de servicio. ¿Qué significa?",
      a: "Que su colchón no pudo medirse con seguridad y, en productos con muchos días en cero, puede no alcanzar lo que pides. Revisa la cantidad antes de aprobar. El aviso desaparece cuando el motor sí pudo calibrarlo con tu historia.",
    },
    {
      q: "¿Quién puede cambiar estos valores?",
      a: "Analistas y administradores editan productos, proveedores, reglas del semáforo y niveles por clase. Solo un administrador cambia si las compras se calculan por día, semana o mes. Solo lectura mira todo y no cambia nada.",
    },
  ],
  questions: [
    {
      q: "Un producto vende 8 por día, el proveedor tarda 10 días, el punto de reorden es 240 y hay 450 unidades. Con las reglas de fábrica, ¿qué señal tiene?",
      options: ["OK", "Sobra mercadería", "Pedir pronto", "Sin datos"],
      why: "La cobertura es 450 ÷ 8 = 56 días. El límite de sobrante es el mayor de 3 × 10 = 30 y 2 × (240 ÷ 8) = 60 días. Como 56 es menos que 60 y más que 30 (el punto de reorden en días), está en OK.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Registraste dos entregas de un proveedor: 20 y 22 días. Su ficha dice 12. ¿Con qué tiempo se calculan hoy sus productos?",
      options: [
        "Con 12, porque todavía falta una entrega para usar lo aprendido",
        "Con 21, porque es el promedio de las dos entregas registradas",
        "Con 15, porque es el valor de fábrica cuando hay diferencias",
        "Con 22, porque siempre manda la entrega más reciente",
      ],
      why: "El tiempo aprendido necesita 3 recepciones completas. Con menos, una sola entrega rara cambiaría todas las sugerencias de ese proveedor.",
      more: "/docs/conceptos/tiempo-de-entrega-aprendido",
    },
    {
      q: "Quieres que un producto crítico pase antes a Pedir pronto. ¿Qué cambias?",
      options: [
        "Su nivel de servicio, que agranda el colchón y el punto de reorden",
        "El múltiplo de Pedir pronto en las Reglas del semáforo",
        "Su compra mínima, para que cada pedido sea más grande",
        "Su clase ABC, pasándolo a mano de la B a la A",
      ],
      why: "Pedir pronto no es un múltiplo: se enciende en el punto de reorden. La clase ABC se calcula sola y la compra mínima solo cambia la cantidad, no el momento.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Vendes 10 por día, el proveedor tarda 8 días y le pides cada 7. El colchón es 20. ¿Cuál es el punto de reorden?",
      options: ["170", "100", "150", "90"],
      why: "10 × (8 + 7) + 20 = 170. Sin sumar los 7 días, el pedido alcanzaría hasta que llegue, pero no hasta que llegue el siguiente.",
      more: "/docs/conceptos/punto-de-reorden",
    },
    {
      q: "Aplicaste 98 % a la clase A. Un mes después, un producto que era A pasó a ser C. ¿Con qué nivel queda?",
      options: [
        "Con 98 %, hasta que alguien lo cambie en el producto",
        "Con 90 %, porque es el sugerido para la clase C",
        "Con 95 %, porque vuelve solo al valor de fábrica",
        "Con un promedio de los niveles de las dos clases",
      ],
      why: "El nivel aplicado pasa a ser un valor tuyo. StockAI no lo cambia cuando el producto cambia de clase, por eso conviene revisar las clases cada tanto.",
      more: "/docs/tutorial-inventario/configurar-inventario",
    },
    {
      q: "Un producto estuvo agotado una semana y tu archivo no trae inventario. ¿Qué aprende el pronóstico de esa semana?",
      options: [
        "Que no hubo interés: la venta queda baja y sugiere pedir menos",
        "Que hubo un faltante: lo detecta solo por los ceros seguidos",
        "Nada: los periodos en cero se descartan antes de entrenar",
        "Que la venta fue igual al promedio de las semanas vecinas",
      ],
      why: "Sin la columna de inventario no hay forma de distinguir un día sin ventas de un día sin producto. Con ella, StockAI sube esas ventas hasta lo que la serie venía vendiendo.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
