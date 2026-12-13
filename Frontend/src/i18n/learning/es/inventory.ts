import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    'Elegir la forma correcta de cargar el stock: una fila, el editor rápido, un archivo, un conteo físico o una sincronización.',
    'Saber qué hace StockAI cuando a un producto le falta el stock, el costo o los días de entrega.',
    'Preparar un archivo de existencias y revisar su vista previa sin llevarte sorpresas.',
    'Reconocer de dónde salió cada valor (tuyo, de tu archivo, de una regla, aprendido o estimado) y qué cuenta como en camino.',
    'Contar la bodega, registrar salidas, deshacer una carga equivocada y entender el freno de seguridad de una sincronización.',
  ],
  sections: [
    {
      title: 'Los tres datos que mueven la sugerencia',
      body: [
        'El pronóstico dice cuánto vas a vender. Para decirte qué pedir, StockAI necesita tres datos más de cada producto: el stock (las unidades que tienes hoy, sin lo que viene en camino), los días de entrega (cuánto tarda el proveedor desde que le pides hasta que la mercadería está en tu bodega) y el costo (lo que tú pagas por unidad, no tu precio de venta).',
        'Sin stock registrado, el producto queda en **Sin datos**: no hay señal ni cantidad. Sin días de entrega sí hay señal, pero calculada sobre 15 días supuestos y marcada como estimada. Sin costo, la señal y la cantidad se calculan igual, pero el producto queda fuera de todo lo que se mide en dinero, como **Valor inventario**.',
        'Cero y "sin registro" no son lo mismo. Cero significa "lo conté y no hay": si el producto se vende, StockAI lo pide de urgencia. Sin registro significa "nadie me lo ha dicho".',
      ],
      warn: 'No cargues ceros para rellenar. Un cero inventado pone el producto en **Pedir YA** aunque tengas el estante lleno.',
    },
    {
      title: 'Cargar a mano: una fila o muchas',
      body: [
        'Para un producto, abre **Inventario**, pestaña **Todos los productos**, y pulsa el lápiz (**Editar**). Ahí cambias nombre, categoría, unidad, código de barras, stock, proveedor, días de entrega, mínimo por pedido, precios y el nivel de servicio (la "Seguridad de no quedarte sin producto": qué tan protegido quieres estar contra un faltante).',
        'Para muchas filas usa **Actualizar stock**. Es una tabla con tres campos por producto: **Stock actual**, **Días de entrega** y **Proveedor**.',
      ],
      steps: [
        'En **Inventario**, pulsa **Actualizar stock** (lo ven el analista y el administrador).',
        'Escribe los valores. Un punto ámbar marca cada fila con cambios sin guardar.',
        'Pulsa Enter para guardar esa fila y bajar a la siguiente, o Esc para descartarla.',
        'Para guardar todo junto, pulsa **Guardar N cambios**. Si hay varias páginas, también se guarda lo que cambiaste en las otras.',
        'Vuelve a **Todos los productos** y confirma que la señal y la cobertura cambiaron como esperabas.',
      ],
      tip: 'El formulario de una fila viene lleno con los valores que se están usando, incluso los aprendidos o supuestos. Lo que no toques no se guarda como tuyo.',
      warn: 'La papelera (**Eliminar**) borra el registro de stock del producto en todas las bodegas y no se puede deshacer. El producto sigue en el pronóstico, pero vuelve a **Sin datos**.',
    },
    {
      title: 'Cargar con un archivo CSV o Excel',
      body: [
        'En **Más acciones → Importar stock (CSV)**, o en **Configurar inventario**, subes el archivo tal como lo exporta tu sistema (.csv, .txt, .xlsx, .xlsm o .xls). Solo el código del producto es obligatorio. StockAI reconoce nombres como Código, Existencia, Costo Unitario o Días de entrega, con o sin acentos, y separadores de coma o punto y coma. A esos nombres equivalentes los llamamos alias.',
        'Antes de escribir nada ves la vista previa: qué columna se leyó como qué dato, cuántas filas están listas, cuántas tienen problemas y las primeras filas tal como quedarían. Un importador solo agrega y actualiza: un producto que no viene en el archivo se queda como estaba.',
        'Si el mismo producto aparece dos veces para la misma bodega, se juntan las dos filas en una y, si traen el mismo dato, queda el valor de la última.',
      ],
      steps: [
        'Pulsa **Elegir archivo**.',
        'Revisa **Así entendimos tus columnas**. Corrige la que esté mal o elige **No importar**.',
        'Si el archivo escribe números como 1.250, responde qué significa el punto. Sin respuesta no se puede importar.',
        'Decide si marcas **No sobrescribir lo que corregí a mano**.',
        'Mira **Filas listas para importar** y **Filas con problemas que quedan fuera**, y pulsa **Importar (N)**.',
      ],
      tip: '**No sobrescribir lo que corregí a mano** protege los días de entrega, el costo, la compra mínima y el nivel de servicio que tú escribiste, y en textos como proveedor o categoría solo llena lo vacío. El stock se actualiza siempre: para eso es la carga.',
      warn: 'Un producto nuevo que entra con un archivo sin columna de existencia se crea con stock 0. Si se vende, aparecerá en **Pedir YA**.',
    },
    {
      title: 'Configurar inventario: empieza por el dinero',
      body: [
        '**Configurar inventario** (en **Más acciones**) ordena los productos a los que les falta algo por lo que te va a costar reponer su venta de los próximos 30 días. La barra mide dinero, no filas: con completar los primeros sueles cubrir la mayor parte de tu compra del mes.',
        'Si a un producto le falta el costo, StockAI ordena con tu precio de venta, y si tampoco está, con un costo estimado a partir de los demás. Cada fila dice cuál usó.',
        'En la misma pantalla están las **Reglas del semáforo** (desde cuándo se enciende Pedir YA y desde cuándo sobra) y el **Nivel de servicio por clase ABC**. La clase A son los productos que suman el 80 % del valor de tu demanda, la B llega al 95 % y la C es el resto. Lo sugerido es 98 % para A, 95 % para B y 90 % para C.',
      ],
      steps: [
        'En **Empieza por estos**, escribe lo que falte en Stock, Costo o Días de entrega de la primera fila.',
        'Pulsa **Guardar** en esa fila.',
        'Sigue hacia abajo hasta que **Acumulado** llegue cerca del 80 %.',
        'Si quieres, pulsa **Aplicar** en una clase del nivel de servicio. Solo cambian los productos que usan el valor de fábrica; los que tienen un nivel definido por alguien no se tocan.',
      ],
    },
    {
      title: 'De dónde salió cada número',
      body: [
        'Para los días de entrega, StockAI toma el primero que exista de esta lista: el aprendido de las entregas reales de ese proveedor (desde 3 recepciones completas), el que tú escribiste en el producto o trajo tu archivo, el de la ficha del proveedor y, si no hay ninguno, 15 días.',
        'Abre ▶ (**Ver cómo se calculó**) en una fila y mira **Valores detrás de este pedido**. Cada valor lleva su origen: tú lo configuraste, de tu archivo, regla, aprendido de tus entregas o estimado. "Estimado" quiere decir que el número lo pusimos nosotros porque todavía no nos diste el tuyo.',
        'La compra mínima (**MOQ**) es un piso: si hace falta pedir 60 y el mínimo es 100, la sugerencia es 100. No es un múltiplo: si hace falta 150 con mínimo 100, la sugerencia es 150.',
      ],
      tip: 'Si un proveedor surte 200 productos, escribe sus días de entrega una sola vez en su ficha de **Proveedores**. Se aplica a todos los que no tengan un valor propio.',
    },
    {
      title: 'En camino: lo que ya pediste',
      body: [
        'La cantidad sugerida es el punto de pedido (lo que vendes mientras llega el pedido, más el colchón de seguridad) menos tu stock y menos lo que ya viene en camino. Sin esa última resta te pediría lo mismo todos los días hasta que llegara el camión.',
        'En camino cuenta cada línea de una orden abierta, menos lo que ya se recibió. No importa si la enviaste desde StockAI o la descargaste y la mandaste tú. Una orden marcada **No llegó** sigue contando: significa "todavía no", no "nunca". Solo cancelarla la saca de la cuenta. Con varias bodegas, los traslados en tránsito cuentan para la bodega de destino.',
      ],
      tip: 'Si un producto te parece que pide poco, abre **Pedidos** y busca una orden vieja que nadie recibió ni canceló. Está restando unidades que quizá no vengan.',
    },
    {
      title: 'Contar, registrar salidas y los vencimientos',
      body: [
        'El **Conteo físico** recorre una bodega con el celular, un lector de códigos o escribiendo el código. Guarda cuánto contaste y cuánto decía el sistema en el primer escaneo. Al aplicar escribe la diferencia sobre el stock de ese momento, nunca por debajo de cero. Los productos que nadie contó no se tocan.',
        'Para unidades que salieron sin venderse usa **Más acciones → Registrar salida**, con su motivo: **Rotura / daño**, **Vencimiento**, **Consumo propio** u **Obsequio / muestra**. El stock baja de inmediato, y no puedes sacar más de lo que hay registrado.',
        'StockAI guarda una sola cantidad por producto y bodega. No lleva lotes ni fechas de vencimiento: si tu sistema los tiene por separado, la sincronización puede sumar esas filas en una sola existencia.',
      ],
      steps: [
        'Pulsa **Empezar conteo** (puedes escribir una categoría en **Solo esta categoría (opcional)**).',
        'Escanea o escribe cada código y la cantidad, y pulsa **Siguiente**.',
        'Pulsa **Terminar** y revisa **Sobrante**, **Faltante** y **Efecto neto**.',
        'Desmarca lo que no cuadre y pulsa **Aplicar todas las diferencias** o **Aplicar las N seleccionadas**.',
      ],
      warn: 'Un conteo se aplica una sola vez. Lo que dejes sin marcar ya no se puede aplicar después: haría falta otro conteo.',
    },
    {
      title: 'Sincronizar, vaciar y deshacer',
      body: [
        'En **Sincronización de inventario** el stock se actualiza solo. Hay tres fuentes: una base de datos que StockAI lee (solo lectura), tu sistema que envía los datos, o una carpeta SFTP o S3 donde tu ERP deja un archivo. Una sincronización nueva queda apagada hasta que revises su **Vista previa (sin escribir)** y pulses **Encender**; con una carpeta, el primer archivo espera a que lo confirmes.',
        'Para los datos que una sincronización trae, manda la fuente: si corriges uno a mano, la pantalla te avisa y la próxima sincronización lo reemplaza. En **Inventario**, la etiqueta **Datos al …** dice qué tan actual está el stock y **Actualizar ahora** pide una corrida.',
        'El freno de seguridad detiene una corrida sin cambiar nada si la fuente viene vacía o si algo cambió demasiado de golpe. De fábrica: más del 20 % de los productos conocidos desaparecen, llegan menos de la mitad de las filas de la última vez, más del 50 % de las filas se rechazan o más del 20 % de las cantidades cambian más de 10 veces (esta última regla necesita al menos 20 productos para comparar).',
        'Si subiste el archivo equivocado, un administrador con el correo verificado puede usar **Vaciar inventario**, dentro de **Actualizar stock**. Borra las existencias y datos de producto de todas las bodegas, no toca ventas, pronósticos, órdenes ni proveedores, y se puede **Deshacer** una vez.',
      ],
      warn: 'Al deshacer, lo que subiste después gana: solo vuelven las filas que ya no existían.',
    },
  ],
  examples: [
    {
      title: 'Un cero de más cambia la decisión',
      situation:
        'Café molido: se venden 12 por día, el proveedor tarda 10 días y le pides cada 7. Tu stock mínimo es 30 y la venta casi no varía, así que el colchón de seguridad es ese mínimo. Vienen 40 en camino y la compra mínima es 48. En bodega hay 50, pero alguien escribió 500.',
      table: {
        head: ['', 'Con 50 (real)', 'Con 500 (mal escrito)'],
        rows: [
          ['Punto de pedido (12 × 17 + 30)', '234', '234'],
          ['Cobertura ((stock + en camino) ÷ 12)', '7,5 días', '45 días'],
          ['Señal', 'Pedir pronto (menos de 19,5 días)', 'Sobra mercadería (39 días o más)'],
          ['Cantidad sugerida', '144', '0'],
        ],
      },
      steps: [
        'El punto de pedido cubre la entrega y el pedido siguiente: 12 × (10 + 7) = 204 unidades, más el colchón de 30, son 234, o 19,5 días de venta.',
        'La cobertura cuenta lo que hay y lo que viene en camino: (50 + 40) ÷ 12 = 7,5 días. Pedir YA se enciende con menos de la mitad del tiempo de entrega (10 × 0,5 = 5 días): no. Está por debajo de 19,5: Pedir pronto.',
        'La cantidad es 234 − 50 − 40 = 144. Como 144 es mayor que la compra mínima de 48, queda en 144.',
        'Sobra mercadería empieza en lo mayor entre 3 veces la entrega (30 días) y el doble del punto de pedido (2 × 19,5 = 39 días): 39 días. Con 500 hay (500 + 40) ÷ 12 = 45.',
      ],
      result: 'Un dígito de más convirtió un pedido de 144 unidades en "no pidas nada". Corregir esa celda en **Actualizar stock** devuelve la señal correcta.',
    },
    {
      title: '15 días supuestos contra 45 reales',
      situation:
        'Un importador vende 8 por día de un repuesto y tiene 200. La venta varía 3 unidades por día y el nivel de servicio es 95 % (factor 1,645). El proveedor tarda 45 días, pero nadie lo cargó. El proveedor no tiene variabilidad ni frecuencia de pedido configuradas, así que StockAI supone que le pides cada 7 días.',
      table: {
        head: ['', 'Con 15 días (estimado)', 'Con 45 días (real)'],
        rows: [
          ['Días a cubrir (entrega + 7)', '15 + 7 = 22', '45 + 7 = 52'],
          ['Venta en esos días', '8 × 22 = 176', '8 × 52 = 416'],
          ['Colchón (1,645 × 3 × √días)', '23,15', '35,59'],
          ['Punto de pedido', '199,15', '451,59'],
          ['Cobertura', '25 días', '25 días'],
          ['Señal', 'OK', 'Pedir pronto'],
          ['Cantidad sugerida', '0', '252'],
        ],
      },
      steps: [
        'Con 15 días: 199,15 ÷ 8 = 24,9 días. La cobertura de 25 queda apenas por encima, y sobra recién desde 49,8 (el doble del punto de pedido, que pasa los 45 de tres entregas). La señal es OK.',
        'Con 45 días: Pedir YA sería con menos de 22,5 días. Hay 25, así que no. Pero el punto de pedido equivale a 451,59 ÷ 8 = 56,4 días, y 25 está por debajo: Pedir pronto.',
        'Cantidad: 451,59 − 200 = 251,59. Se redondea hacia arriba a 252 unidades.',
      ],
      result: 'Con el dato supuesto, la pantalla decía que no hacía falta pedir. Con el dato real faltan 252 unidades.',
    },
    {
      title: 'Un conteo con una recepción en medio',
      situation:
        'Cuentas cuatro productos. Mientras terminas, se registra una recepción de 60 unidades del producto A.',
      table: {
        head: ['Producto', 'Sistema al escanear', 'Contado', 'Diferencia', 'Costo', 'Valor'],
        rows: [
          ['A', '95', '88', '−7', '$4,50', '−$31,50'],
          ['B', '36', '40', '+4', '$2,00', '+$8,00'],
          ['C', '12', '12', '0', '$1,00', '$0,00'],
          ['D', '9', '5', '−4', 'Sin costo', 'No entra'],
        ],
      },
      steps: [
        'Sobrante: 4 unidades, $8,00. Faltante: 7 + 4 = 11 unidades, $31,50 (D no suma dinero porque no tiene costo).',
        'Efecto neto: 8,00 − 31,50 = −$23,50.',
        'A tenía 95 y entraron 60: ahora hay 155. Al aplicar se escribe la diferencia: 155 − 7 = 148.',
      ],
      result: 'A queda en 148 y la recepción se respeta. Si el conteo reemplazara el número, A quedaría en 88 y las 60 unidades recibidas desaparecerían.',
    },
    {
      title: 'Qué significa el punto en 1.250',
      situation:
        'Tu archivo trae existencias escritas "1.250" y "2.400" con costo de 3 por unidad. El importador pregunta qué significa el punto antes de escribir nada.',
      table: {
        head: ['Celda', 'Si el punto es decimal', 'Si separa miles'],
        rows: [
          ['1.250', '1,25 unidades', '1250 unidades'],
          ['2.400', '2,4 unidades', '2400 unidades'],
          ['Valor a costo 3', '3,75 + 7,20 = 10,95', '3750 + 7200 = 10950'],
        ],
      },
      steps: [
        'Mira un producto que conozcas: ¿tienes 1250 unidades o una y cuarto?',
        'Elige la lectura correcta: cada opción muestra el número que daría.',
        'Confirma y pulsa **Importar (N)**.',
      ],
      result: 'La diferencia es de mil veces. Con la lectura equivocada casi todo tu catálogo quedaría con unas pocas unidades y pasaría a **Pedir YA**.',
    },
  ],
  cases: [
    {
      title: 'La primera carga de una ferretería',
      business: 'Ferretería con 1 bodega y 820 productos (plan Pro)',
      situation:
        'Ya subieron sus ventas y tienen pronóstico, pero el semáforo dice **Sin datos** en casi todo. Su sistema exporta un CSV separado por punto y coma con Código, Descripción, Existencia y Ultimo Costo.',
      steps: [
        'Abren **Más acciones → Importar stock (CSV)** y eligen el archivo sin cambiarlo.',
        'En **Así entendimos tus columnas** ven que Existencia se leyó como **Stock actual** y Ultimo Costo como **Costo**. Está bien.',
        'La vista previa dice 808 filas listas y 12 con problemas: traen texto donde va un número. Importan las 808.',
        'Corrigen las 12 en su sistema y vuelven a subir solo esas.',
        'Van a **Configurar inventario** y, de arriba hacia abajo, llenan los días de entrega de los productos que más dinero mueven.',
      ],
      outcome:
        'Los 820 productos tienen stock y costo. Los días de entrega que aún faltan aparecen como estimados, y el equipo sabe cuáles son porque la pantalla los marca.',
    },
    {
      title: 'Los vencidos de una farmacia',
      business: 'Farmacia de barrio, 1 bodega, 2 usuarios (plan gratis)',
      situation:
        'Cada mes sacan productos vencidos. Los borraban del estante pero no del sistema, así que el semáforo creía que seguían ahí.',
      steps: [
        'Encuentran 14 cremas vencidas con costo de $6,50.',
        'En **Inventario**, **Más acciones → Registrar salida**, eligen el producto, cantidad 14 y motivo **Vencimiento**. La pantalla muestra el costo estimado: $91,00.',
        'Para revisar el resto de la categoría hacen un **Conteo físico** con **Solo esta categoría (opcional)**: Dermatología.',
        'Aplican las diferencias que entienden y dejan sin marcar dos que quieren volver a mirar.',
      ],
      outcome:
        'El stock baja 14 unidades con su motivo y $91,00 de costo registrado. Para las dos líneas que no aplicaron hacen otro conteo al día siguiente. Las fechas de vencimiento las siguen llevando en su sistema, porque StockAI no las guarda.',
    },
    {
      title: 'El freno que evitó un desastre',
      business: 'Mayorista de abarrotes con su ERP conectado por base de datos',
      situation:
        'Una mañana la sincronización aparece **Detenida por el freno**. Alguien de sistemas cambió la vista que StockAI lee y ahora solo trae productos con movimiento en el mes.',
      steps: [
        'Abren **Sincronización de inventario** y leen el motivo: de 2000 productos conocidos, 620 desaparecieron.',
        'Calculan: 620 ÷ 2000 = 31 %, por encima del máximo de 20 %. Nada cambió en su inventario.',
        'Corrigen la vista en su base de datos.',
        'Pulsan **Vista previa (sin escribir)** y confirman que vuelven a estar los 2000.',
        'Pulsan **Sincronizar ahora**.',
      ],
      outcome:
        'El stock nunca estuvo mal. No usaron **Aplicar de todos modos, una vez**, porque el cambio no era real: era un error de la fuente.',
    },
    {
      title: 'Los días de entrega de un importador de repuestos',
      business: 'Repuestos automotrices, 300 productos de un mismo proveedor en el exterior',
      situation:
        'Todos salían con 15 días estimados. El proveedor tarda 45. En 12 productos el comprador ya había escrito 60 a mano porque vienen por otra ruta.',
      steps: [
        'En **Proveedores** escriben 45 en el tiempo de entrega de la ficha.',
        'En **Inventario** abren ▶ en varios productos y revisan **Valores detrás de este pedido**.',
        'Ven 45 días con origen "regla" en los 288 que no tenían valor propio.',
        'Ven 60 días con "tú lo configuraste" en los 12 especiales.',
      ],
      outcome:
        'Con un solo dato corrigieron 288 productos sin tocar los 12 especiales. Cuando registren 3 recepciones completas de ese proveedor, el promedio real reemplazará a los dos números.',
    },
    {
      title: 'El archivo del año pasado',
      business: 'Panadería con insumos y productos de reventa',
      situation:
        'Importaron por error una lista vieja de 140 productos. Ocho ya no se venden, y las cantidades eran del año anterior.',
      steps: [
        'El administrador entra a **Actualizar stock** y pulsa **Vaciar inventario**.',
        'Lee qué se borra y qué no, escribe el nombre de la empresa y confirma. La pantalla dice que se quitaron 140 filas.',
        'Suben el archivo correcto, con 132 productos.',
        'Alguien propone pulsar **Deshacer** "por si acaso". El administrador explica qué pasaría: volverían los 8 descontinuados y las 132 nuevas se quedarían como están.',
      ],
      outcome:
        'No deshicieron. El inventario quedó con los 132 correctos y sin los 8 viejos. Ventas, pronósticos, órdenes y proveedores nunca se tocaron.',
    },
  ],
  mistakes: [
    { wrong: 'Escribir cero en los productos que todavía no contaste.', instead: 'Déjalos sin registro o cuéntalos. Cero significa que no hay, y pide de urgencia.' },
    { wrong: 'Cargar como stock lo que está por llegar.', instead: 'Carga solo lo que hay físicamente. Lo pedido se descuenta solo como en camino mientras la orden siga abierta.' },
    { wrong: 'Poner el precio de venta en la columna del costo.', instead: 'El costo es lo que tú pagas. Con el precio de venta, el valor de la bodega y el orden de prioridades salen inflados.' },
    { wrong: 'Corregir a mano cada día un dato que trae una sincronización.', instead: 'Corrígelo en la fuente. La próxima sincronización reemplaza tu cambio.' },
    { wrong: 'Pulsar Aplicar de todos modos, una vez cada vez que aparece el freno.', instead: 'Lee el motivo y revisa la fuente. Úsalo solo cuando el cambio es real, por ejemplo si depuraste el catálogo.' },
    { wrong: 'Usar la papelera para "limpiar" un producto y volver a cargarlo.', instead: 'Edita el valor que está mal. Eliminar borra el registro en todas las bodegas y no se deshace.' },
  ],
  tryIt: [
    {
      task: 'Con los datos de ejemplo, en **Todos los productos** anota la cobertura de SKU-001 (Aceite de Oliva 1L). En **Actualizar stock** cambia su stock de 100 a 600 y guarda.',
      check: 'La cobertura se multiplica por seis y deja de estar en **Pedir YA**. Vuelve a poner 100 al terminar.',
    },
    {
      task: 'Elige un producto en **Pedir pronto**, abre ▶ (**Ver cómo se calculó**) y rehaz la cuenta con lápiz: punto de pedido menos stock menos en camino.',
      check: 'Llegas al mismo número antes del mínimo. Si la cantidad final es mayor, es porque la compra mínima la subió.',
    },
    {
      task: 'Cambia los días de entrega de SKU-003 (Leche Entera 1L) de 5 a 30.',
      check: 'Pasa a **Pedir YA**, y en **Valores detrás de este pedido** los días dicen "tú lo configuraste". Devuélvelo a 5.',
    },
    {
      task: 'Haz un **Conteo físico** de dos productos escribiendo su código. En el primero pon una unidad menos que el sistema. Antes de aplicar, sal y mira **Inventario**.',
      check: 'El stock no cambió. Vuelve al conteo, pulsa **Terminar** y aplica: solo el primero baja una unidad, y los demás productos no se tocan.',
    },
    {
      task: 'Crea un CSV con las columnas Código y Existencia y tres productos de ejemplo. Impórtalo con **Más acciones → Importar stock (CSV)**.',
      check: 'Las columnas se reconocen solas, la vista previa dice 3 filas listas y al final ves "Productos importados: 3.". Los días de entrega de esos productos siguen igual.',
    },
  ],
  faq: [
    {
      q: '¿StockAI maneja lotes y fechas de vencimiento?',
      a: 'Sí, y es opcional. Anota la **vida útil** del producto y, al recibir, el **lote** con su fecha de vencimiento. StockAI avisa lo que está por vencer y recorta la compra a lo que alcanza a venderse antes de que venza. Si no lo usas, guarda una cantidad por producto y bodega, y lo vencido se descuenta con **Registrar salida**, motivo **Vencimiento**.',
    },
    {
      q: '¿Importar un archivo borra los productos que no vienen en él?',
      a: 'No. El importador agrega y actualiza. Para empezar de cero está **Vaciar inventario**, que es solo del administrador y se puede deshacer una vez.',
    },
    {
      q: '¿Para qué sirve el stock mínimo?',
      a: 'Es un piso para el colchón de seguridad. Si el colchón que calcula StockAI es 23,15 y tu mínimo es 40, se usa 40 y el punto de pedido sube: 8 × 22 + 40 = 216, en lugar de 199,15. La señal y la cantidad se mueven con él. Si el colchón calculado ya es mayor que tu mínimo, el mínimo no cambia nada.',
    },
    {
      q: 'Corregí una cantidad y una hora después volvió la anterior. ¿Por qué?',
      a: 'Una sincronización es dueña de ese dato y la fuente manda. Corrige el número en tu sistema. La pantalla te lo avisa antes de guardar.',
    },
    {
      q: '¿El stock puede quedar negativo?',
      a: 'No. Los formularios no aceptan negativos, una salida no puede superar lo que hay, un conteo nunca baja de cero y, de fábrica, una sincronización rechaza las filas con existencia negativa.',
    },
    {
      q: '¿Mi archivo de ventas también puede traer el stock?',
      a: 'Sí. Si tu archivo de ventas tiene columnas de existencia, días de entrega, costo o precio y las asignas, se cargan durante el entrenamiento. Para el día a día es más claro usar el archivo de existencias.',
    },
  ],
  questions: [
    {
      q: 'Subes un archivo con 40 productos nuevos. Trae código y costo, pero no tiene columna de existencia. ¿Cómo quedan esos productos?',
      options: [
        'Se crean con stock 0, así que los que se venden aparecerán en Pedir YA',
        'Quedan en Sin datos hasta que los cuentes',
        'Se crean con el stock promedio de los demás',
        'El archivo se rechaza completo por falta de una columna',
      ],
      why: 'Solo el código es obligatorio, y una fila nueva sin existencia nace en cero. Cero se lee como "no hay". Agrega la columna de existencia antes de importar productos nuevos.',
      more: '/docs/tutorial-inventario/configurar-inventario',
    },
    {
      q: 'Escribiste 12 días de entrega en un producto. Importas un archivo que trae stock 80 y 20 días para ese producto, con la casilla de no sobrescribir lo corregido a mano marcada. ¿Qué queda?',
      options: ['Stock 80 y 12 días', 'Stock 80 y 20 días', 'El stock anterior y 12 días', 'El stock anterior y 20 días'],
      why: 'La casilla protege los días que tú escribiste, pero el stock siempre se actualiza: es para lo que se importa.',
      more: '/docs/tutorial-inventario/configurar-inventario',
    },
    {
      q: 'Una sincronización trae el stock de tu ERP cada hora. Ves 30 unidades, cuentas 42 y lo corriges en StockAI. ¿Qué va a pasar?',
      options: [
        'Se guarda 42, y la próxima sincronización vuelve a poner lo que diga el ERP',
        'StockAI no deja guardar el cambio',
        'El 42 se envía al ERP',
        'La sincronización se apaga sola para respetar tu conteo',
      ],
      why: 'Para los campos que trae la sincronización manda la fuente. La corrección duradera se hace en el ERP.',
      more: '/docs/tutorial-inventario/sincronizacion',
    },
    {
      q: 'El freno detuvo una sincronización: de 500 productos conocidos, 150 ya no están en la fuente. ¿Qué haces primero?',
      options: [
        'Revisar la fuente: el stock no cambió, y solo si el cambio es real usar Aplicar de todos modos, una vez',
        'Aplicar de todos modos, porque el stock ya quedó a medias',
        'Vaciar el inventario y volver a empezar',
        'Borrar los 150 productos a mano en Inventario',
      ],
      why: '150 de 500 es 30 %, más que el 20 % permitido de fábrica. El freno para sin cambiar nada, así que hay tiempo para mirar si la fuente se rompió o si de verdad depuraste el catálogo.',
      more: '/docs/tutorial-inventario/sincronizacion',
    },
    {
      q: 'En la ficha del proveedor pones 45 días. Un producto suyo sigue mostrando 20 con la etiqueta "tú lo configuraste". ¿Por qué?',
      options: [
        'Porque el valor escrito en el producto gana sobre el de la ficha del proveedor',
        'Porque hay que volver a entrenar el pronóstico',
        'Porque la ficha solo se aplica a órdenes nuevas',
        'Porque el proveedor todavía no tiene 3 entregas',
      ],
      why: 'El orden es: aprendido de entregas reales, valor del producto, ficha del proveedor y, al final, 15 días. Si los 20 ya no valen, cámbialos en el producto.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'Un administrador vació el inventario (200 filas). Luego subieron 180 productos, todos de los que ya estaban. Alguien pulsa Deshacer. ¿Qué queda?',
      options: [
        'Las 180 filas nuevas como están, más las 20 que faltaban',
        'Las 200 filas viejas, y las 180 nuevas se pierden',
        'Un inventario con 380 filas',
        'Nada: después de subir datos ya no se puede deshacer',
      ],
      why: 'Deshacer nunca pisa lo que subiste después. Vuelven solo las filas que ya no existían, y se puede usar una vez.',
      more: '/docs/tutorial-inventario/inventario',
    },
  ],
}
