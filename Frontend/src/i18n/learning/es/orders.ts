import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 35,
  goals: [
    'Seguir una orden de compra desde que la creas hasta que llega la última unidad, y saber qué significa cada marca de la tabla.',
    'Crear una orden a mano, importar varias desde un archivo y enviarlas por correo o WhatsApp.',
    'Registrar llegadas completas y por partes sin dañar el stock ni lo que StockAI aprende del proveedor.',
    'Corregir una recepción, un envío, un pago o una cancelación, y saber en qué orden se deshace cada cosa.',
    'Decidir qué hacer con una orden atrasada, con una respuesta del proveedor y con una entrega que nunca se completa.',
  ],
  sections: [
    {
      title: 'La vida de una orden',
      body: [
        'Una orden de compra es el registro de lo que le pediste a un proveedor. En StockAI nace de tres formas: al tocar **Descargar orden de compra** en el Panel de compras, a mano con **Nueva orden**, o desde un archivo con **Importar órdenes**. Al guardarse recibe un número corrido, por ejemplo OC-000123, que no se repite ni se borra.',
        'Desde ese momento sus unidades cuentan como en camino: mercadería pedida que todavía no llegó. StockAI las descuenta de lo que sugiere comprar. Eso pasa aunque no la envíes desde StockAI, por ejemplo si descargaste el archivo y lo mandaste tú desde tu teléfono.',
        'El estado de recepción dice qué llegó: **En camino** (nada todavía), **Parcial** (una parte), **Recibida** (todo) y **No llegó** (guardaste la llegada con todas las cantidades en 0). Aparte hay dos marcas que no dependen de la llegada: **Pagada** y **Cancelada**.',
      ],
      tip: 'En camino no es lo mismo que enviada. Una orden guardada ya descuenta de las sugerencias, pero solo una orden enviada desde StockAI entra al calendario de pagos.',
    },
    {
      title: 'Leer la tabla de Pedidos',
      body: [
        'Cada fila es una orden. **Orden** es su número; si vino de un archivo, debajo dice «Ref. ERP» con el número de tu sistema (un ERP es el programa contable o de gestión de la empresa). **Urgentes** y **Próximos** cuentan cuántas líneas estaban en Pedir YA y en Pedir pronto cuando se pidieron. Una línea es un producto dentro de la orden.',
        '**Valor total** suma solo las líneas que tienen costo. Si falta alguno, la cifra lleva «≥» adelante, que se lee «por lo menos», y debajo aparece «Líneas sin costo unitario». Si hay líneas en otra moneda sin tasa de cambio, también lo dice. Una raya significa que ninguna línea se pudo valorar, no que la orden valga cero.',
        'Arriba, el contador «por recibir» cuenta todas las órdenes abiertas de la empresa, aunque filtres la tabla. Los botones de **Pago** (**Todas**, **Sin pagar**, **Pagadas**, **Canceladas**) filtran la lista. **Sin pagar** muestra las órdenes enviadas que debes: un borrador sin enviar no aparece ahí.',
        'Un usuario de solo lectura ve las órdenes y sus marcas, pero no los botones para recibir, enviar, pagar o cancelar.',
      ],
    },
    {
      title: 'Crear una orden a mano',
      body: [
        'Sirve para comprar algo que no salió del pronóstico: un producto nuevo, un repuesto suelto, una oferta. La crea un analista o un administrador, y necesita al menos un proveedor registrado.',
        'El costo unitario es opcional. Si lo dejas vacío, el documento del proveedor dirá «a convenir» en esa línea. Para las aprobaciones y los presupuestos, una línea sin precio se valora con el costo de la ficha del producto, así que dejarla en blanco no evita un control.',
      ],
      steps: [
        'En **Pedidos** toca **Nueva orden**.',
        'Elige el **Proveedor**. Si tienes dos o más bodegas, elige también la **Bodega de destino**.',
        'En cada línea escribe el código en **Producto**, la **Cantidad** y, si lo sabes, el **Costo unit.**. Usa **Moneda** cuando el proveedor cobra en otra.',
        'Con **Agregar producto** sumas otra línea; la papelera la quita.',
        'Toca **Crear orden**. La orden aparece en la tabla con el siguiente número.',
      ],
      warn: 'La orden manual no revisa que el código exista en tu inventario. Si lo escribes mal, se crea igual, y al registrar la llegada el stock entra en un producto nuevo con ese código equivocado.',
    },
    {
      title: 'Enviar por correo y WhatsApp',
      body: [
        'Una orden puede tener líneas de varios proveedores. Al enviarla, StockAI arma un documento PDF por proveedor, solo con sus líneas, y lo manda a los datos de su ficha: por correo va adjunto, por WhatsApp va un texto con un enlace al PDF. Si el proveedor tiene los dos, salen los dos. El PDF lleva cantidades y costos, y está en español.',
        'Antes de salir, el aviso te dice a quién se enviará y a quién se omitirá por no tener correo ni WhatsApp. Después, la fila dice por cuál canal salió a cada uno y por qué no salió a los demás: sin datos de contacto, o con datos pero el mensaje no salió.',
        'Para enviar a un proveedor tu correo tiene que estar verificado. Por eso en una cuenta de prueba el envío se rechaza. En **Más acciones** tienes otras tres formas que no dependen de eso: **Enviarme por WhatsApp**, **Abrir en WhatsApp** y **Copiar mensaje**, para reenviar tú el texto. Esas no marcan la orden como enviada.',
      ],
      steps: [
        'En la fila toca **Enviar pedido**.',
        'Lee a quién se enviará y a quién se omitirá.',
        'Deja o quita la casilla **Pedir confirmación al proveedor**. StockAI recuerda tu elección.',
        'Toca **Enviar** y lee el resultado en la fila.',
      ],
      tip: 'Si la orden necesita aprobación verás **Pedir aprobación** en lugar de **Enviar pedido**. Mientras no se apruebe, tampoco se puede reenviar el texto por WhatsApp. Una orden con algún valor desconocido pide aprobación si hay una regla que la alcanza.',
    },
    {
      title: 'Registrar lo que llegó',
      body: [
        'La recepción hace dos cosas a la vez: sube el stock en la bodega de destino y, cuando la orden se completa, le enseña a StockAI cuántos días tardó ese proveedor. La fecha que se guarda es el momento en que registras; no hay un campo para poner otra. Si registras tres días tarde, StockAI aprende tres días de más.',
        'Las llegadas parciales se suman. Puedes registrar hoy una parte y la semana que viene otra. Lo que falta sigue en camino. No se puede registrar más de lo que falta en la línea: si llegaron unidades de más, la orden acepta solo lo pendiente y el excedente se ajusta en Inventario.',
        'El tiempo de entrega se mide desde que se creó la orden hasta la llegada que la completa. Si la orden es de varios proveedores, todos quedan con esa misma fecha final, incluso el que entregó antes.',
      ],
      steps: [
        'Toca **Registrar llegada** en la fila (o **Confirmar llegada** si la orden está atrasada).',
        'Compara **Pedido** y **Recibido antes** con lo que tienes en la mano. **Llega ahora** viene lleno con lo que falta.',
        'Si llegó todo, toca **Llegó todo completo**.',
        'Si llegó una parte, corrige **Llega ahora** en cada línea y toca **Guardar cantidades**. Pon 0 en lo que no vino.',
      ],
      tip: 'Cuando un proveedor entrega siempre mucho después que otro, haz una orden por proveedor. Así cada uno aprende su propio tiempo.',
    },
    {
      title: 'Corregir: recepción, envío, cancelación',
      body: [
        '**Deshacer recepción** aparece en órdenes **Recibida** y **Parcial**. Quita del stock todas las unidades que esa orden sumó, no solo las de la última llegada, deja la orden **En camino** y borra lo que enseñó sobre el tiempo de entrega. Si parte de esas unidades ya no está en la bodega porque se vendió o se trasladó, StockAI no lo permite y dice qué producto y qué bodega no alcanzan.',
        '**Deshacer envío** aparece en órdenes enviadas, **En camino** y sin pagar. Saca la orden del calendario de pagos. No recupera el mensaje que ya le llegó al proveedor, y la orden sigue contando como en camino.',
        '**Cancelar orden** aparece en **En camino** y **No llegó**, si no está pagada. La orden deja de contar como en camino, sale de las atrasadas y del calendario de pagos, y el enlace del proveedor deja de funcionar. StockAI no le avisa a nadie. **Reabrir orden** la devuelve exactamente como estaba.',
        'Las acciones se deshacen en orden inverso. Una orden pagada no se cancela ni se marca como no enviada hasta **Desmarcar pago**. Una orden con mercadería recibida no se cancela ni se marca como no enviada hasta **Deshacer recepción**.',
      ],
      warn: 'Una orden **Parcial** cuyo resto nunca va a llegar no se cierra sola: guardar menos cantidad la deja **Parcial** y lo que falta sigue restando de las sugerencias. Para sacarla del medio: **Deshacer recepción**, luego **Cancelar orden**, y por último escribe en Inventario las unidades que sí llegaron.',
    },
    {
      title: 'Órdenes atrasadas y respuesta del proveedor',
      body: [
        'StockAI espera cada orden en la fecha en que se creó más el tiempo de entrega de ese proveedor. Pasada esa fecha, la fila muestra **Llegada por confirmar** y **Atrasado N d**, y el botón cambia a **Confirmar llegada**. La fecha sale del tiempo aprendido si hay tres entregas o más, si no del que escribiste en la ficha del proveedor, y si no hay ninguno, de 15 días.',
        'Si enviaste con **Pedir confirmación al proveedor**, la fila muestra la respuesta: **Esperando al proveedor**, **Confirmado**, **Cambio propuesto** o **Rechazado**. **Enlace no entregado** quiere decir que el mensaje no salió: revisa el contacto y vuelve a enviar. El enlace va por correo en todos los planes y por WhatsApp solo en Pro, Max y Corporativo.',
        'Toca la marca para ver **Confirmación del proveedor** línea por línea. Lo que responde no cambia nada por sí solo. Con **Aceptar cambio**, la fecha prometida reemplaza la fecha estimada de esa línea. La cantidad propuesta es solo un aviso: la orden sigue por la cantidad que pediste.',
      ],
      tip: '**Aceptar cambio** no se puede deshacer. Si el proveedor se equivocó, usa **Permitir que responda de nuevo**. Si el enlace cayó en manos equivocadas, usa **Revocar enlace**.',
    },
    {
      title: 'Pagos y archivos',
      body: [
        'Cuando una orden enviada ya se pagó, toca **Marcar como pagada**: sale del calendario de pagos del Panel de compras. Es un registro tuyo, StockAI no mueve dinero ni ve tu banco. Marca la orden completa, con todos sus proveedores. **Desmarcar pago** la devuelve con su vencimiento original.',
        '**Importar órdenes** crea órdenes desde un CSV o un Excel. Proveedor, producto y cantidad son obligatorios y deben existir en StockAI. Las filas con la misma referencia, proveedor y bodega forman una orden; sin referencia se arma una por proveedor. Si un producto se repite, se suman las cantidades. Si la fila no trae costo, se usa el de la ficha del producto. Importar dos veces el mismo archivo no duplica nada.',
        '**Exportar al ERP** hace lo contrario: descarga órdenes aprobadas en el formato que importa tu sistema. Hay un CSV y un Excel genéricos, y formatos de algunos sistemas marcados «sin verificar», que conviene probar con una sola orden. Cuando tu sistema le ponga número, escríbelo en **N.º en el ERP** y toca **Guardar**.',
      ],
      steps: [
        'Toca **Importar órdenes** y baja la **Plantilla CSV** o la **Plantilla Excel** si no tienes archivo propio.',
        'Toca **Elegir archivo** y revisa **Cómo leímos tus columnas**. Lo que no quieras, ponlo en **No importar**.',
        'Lee la vista previa: cuántas órdenes se crearían y qué filas no se pudieron resolver y por qué. Hasta aquí no se guardó nada.',
        'Toca el botón **Crear órdenes** con la cantidad.',
      ],
    },
  ],
  examples: [
    {
      title: 'Una orden que llega en tres viajes',
      situation: 'Pediste 120 cajas de A, 60 de B y 40 de C. El proveedor entrega en tres días distintos.',
      table: {
        head: ['Llegada', 'A (pedido 120)', 'B (pedido 60)', 'C (pedido 40)', 'En camino después'],
        rows: [
          ['Primera', '120', '36', '0', '0 + 24 + 40 = 64'],
          ['Segunda', '0', '24', '30', '0 + 0 + 10 = 10'],
          ['Tercera', '0', '0', '10', '0'],
        ],
      },
      steps: [
        'Primera llegada: escribes 120, 36 y 0 en **Llega ahora** y tocas **Guardar cantidades**. La orden queda **Parcial**. El stock sube 156 unidades.',
        'Segunda llegada: el formulario ya muestra lo pendiente (0, 24 y 40). Cambias C a 30. Sigue **Parcial**, con 10 en camino.',
        'Tercera llegada: quedan solo 10 de C. Tocas **Llegó todo completo** y entran 10, no 40 otra vez.',
        'La orden pasa a **Recibida**. El tiempo de entrega aprendido va de la creación de la orden hasta la tercera llegada. Las dos primeras no enseñaron nada.',
      ],
      result: 'Entraron 120 + 60 + 40 = 220 unidades en total, exactamente lo pedido, y el proveedor suma una sola entrega a su historial.',
    },
    {
      title: 'Qué debes y cuándo, según los términos de pago',
      situation: 'Hoy es 15 de marzo. Cuatro órdenes enviadas, todas de proveedores con términos distintos en su ficha. Ninguna está pagada.',
      table: {
        head: ['Orden', 'Enviada', 'Términos de pago', 'Valor', 'Vence'],
        rows: [
          ['OC-000041', '10 de marzo', 'Contado (0 días)', '1.200', '10 de marzo'],
          ['OC-000042', '4 de marzo', '30 días', '3.600', '3 de abril'],
          ['OC-000043', '12 de marzo', '60 días', '2.400', '11 de mayo'],
          ['OC-000044', '13 de marzo', 'Otro', '900', 'No se sabe'],
        ],
      },
      steps: [
        'El vencimiento es la fecha de envío más los días de crédito. 4 de marzo más 30 días es 3 de abril, porque marzo tiene 31.',
        'OC-000041 venció el 10 de marzo: aparece como ya vencido, 1.200.',
        'En los próximos 30 días (hasta el 14 de abril) vence OC-000042: 3.600. OC-000043 queda fuera.',
        'OC-000044 no tiene un plazo que se pueda leer. StockAI no inventa una fecha: la muestra aparte como sin plazo registrado, 900.',
        'Si ya pagaste OC-000041, tocas **Marcar como pagada** y lo vencido pasa a 0.',
      ],
      result: 'Vencido 1.200, por vencer en 30 días 3.600 y 900 sin plazo. Si no marcas los pagos, lo vencido solo crece y deja de servir.',
    },
    {
      title: 'Un archivo con seis filas que se vuelve tres órdenes',
      situation: 'Importas un Excel. Los proveedores Tornillos del Norte y Pinturas Sol existen en StockAI; Herrajes Uno no. Todos los productos existen.',
      table: {
        head: ['Fila', 'Referencia', 'Proveedor', 'Producto', 'Cantidad', 'Costo'],
        rows: [
          ['1', 'PO-1', 'Tornillos del Norte', 'T-10', '100', '0,20'],
          ['2', 'PO-1', 'Tornillos del Norte', 'T-12', '50', '0,30'],
          ['3', 'PO-1', 'Tornillos del Norte', 'T-10', '40', '0,20'],
          ['4', 'PO-1', 'Pinturas Sol', 'P-01', '12', '8,00'],
          ['5', '(vacía)', 'Pinturas Sol', 'P-02', '6', '9,50'],
          ['6', 'PO-2', 'Herrajes Uno', 'H-9', '5', '3,00'],
        ],
      },
      steps: [
        'Filas 1 a 3: misma referencia y proveedor, una orden. T-10 aparece dos veces, se suma: 100 + 40 = 140. Valor: 140 × 0,20 + 50 × 0,30 = 28 + 15 = 43.',
        'Fila 4: misma referencia pero otro proveedor, así que es otra orden. Valor: 12 × 8 = 96.',
        'Fila 5: sin referencia, una orden más para Pinturas Sol. Valor: 6 × 9,50 = 57.',
        'Fila 6: se rechaza, porque el proveedor no está registrado. Las demás se importan igual.',
        'Creas a Herrajes Uno en Proveedores e importas el mismo archivo. Las tres órdenes salen como «ya importada» y solo se crea la de PO-2.',
      ],
      result: 'Tres órdenes por 43 + 96 + 57 = 196, una fila sumada a otra y una rechazada con su motivo.',
    },
    {
      title: 'Cuánto vale una orden con precios incompletos',
      situation: 'Orden manual de tres líneas. A: 100 unidades a 12. B: 50 unidades sin precio, pero su ficha dice que cuesta 8. C: 20 unidades sin precio y sin costo en la ficha. Tu empresa tiene una regla que pide aprobación desde 2.000.',
      steps: [
        'En la tabla, **Valor total** suma solo lo que tiene precio en la orden: 100 × 12 = 1.200. Se ve «≥ 1.200» y «Líneas sin costo unitario: 2».',
        'Para la aprobación, B se valora con su ficha: 50 × 8 = 400. A y B suman 1.600.',
        'C no tiene costo en ninguna parte: su valor es desconocido, y por lo tanto el de la orden también.',
        'Una orden de valor desconocido pide aprobación si hay una regla que la alcanza, aunque lo conocido (1.600) esté por debajo de 2.000.',
        'Escribes el costo de C en su ficha, por ejemplo 5: 20 × 5 = 100. La orden vale 1.700, menos de 2.000, y ya no necesita aprobación.',
      ],
      result: 'Completar el costo de los productos evita pedir aprobaciones innecesarias. Dejarlo vacío no es un atajo.',
    },
  ],
  cases: [
    {
      title: 'El camión llegó con la mitad',
      business: 'Ferretería, 2 bodegas',
      situation: 'Piden 80 rollos de cable y 40 cajas de tomacorrientes para la bodega Norte. Llegan 80 rollos y 10 cajas. El proveedor dice que el resto llega la próxima semana.',
      steps: [
        'En **Pedidos**, la persona de bodega abre la orden en el celular y toca **Registrar llegada**.',
        'Deja 80 en el cable y cambia los tomacorrientes a 10 en **Llega ahora**. Toca **Guardar cantidades**.',
        'La orden queda **Parcial**. El stock de la bodega Norte sube 80 y 10. Las 30 cajas que faltan siguen en camino.',
        'En el Panel de compras, la sugerencia de tomacorrientes descuenta esas 30, así que nadie las vuelve a pedir.',
        'La semana siguiente, al llegar las 30, toca **Registrar llegada** y **Llegó todo completo**.',
      ],
      outcome: 'La orden quedó **Recibida** con 80 + 40 = 120 unidades. El tiempo de entrega se midió hasta la segunda llegada, que es cuando de verdad tuvieron todo.',
    },
    {
      title: 'Se registró la llegada en la orden equivocada',
      business: 'Farmacia de barrio',
      situation: 'Había dos órdenes abiertas del mismo laboratorio. Registraron como recibida la OC-000018 (60 frascos de jarabe), pero lo que llegó fue la OC-000019 (60 frascos de suspensión).',
      steps: [
        'En la OC-000018 abren **Más acciones** y tocan **Deshacer recepción**. Leen el aviso y confirman.',
        'StockAI quita los 60 frascos de jarabe, la orden vuelve a **En camino** y se borra el tiempo de entrega que había aprendido.',
        'En la OC-000019 tocan **Registrar llegada** y **Llegó todo completo**.',
        'En Inventario comprueban que el jarabe volvió a su stock anterior y que la suspensión subió 60.',
      ],
      outcome: 'Quedó bien porque lo corrigieron el mismo día. Si ya hubieran vendido jarabe por debajo de 60 unidades, StockAI no habría dejado deshacer y habría dicho en qué bodega faltan.',
    },
    {
      title: 'Limpieza de órdenes viejas',
      business: 'Mayorista de abarrotes',
      situation: 'El Panel deja de sugerir arroz aunque queda poco. Hay tres órdenes de meses atrás sin registrar: una que sí llegó, una que el proveedor nunca despachó y otra que quedó en **No llegó** y está pagada.',
      steps: [
        'En Pedidos buscan las filas con **Atrasado N d**.',
        'En la primera, tocan **Confirmar llegada**. Antes cuentan el arroz: como el stock ya lo había corregido un conteo, registrar la llegada lo sumaría dos veces, así que después ajustan el stock al conteo.',
        'En la segunda, **Más acciones** y **Cancelar orden**. Avisan al proveedor por teléfono, porque StockAI no le escribe.',
        'En la tercera, **Cancelar orden** no aparece: está pagada. Tocan **Desmarcar pago** y luego **Cancelar orden**, y anotan que hay que pedir la devolución.',
        'A los dos días el proveedor de la segunda avisa que sí la despachó. Filtran por **Canceladas** y tocan **Reabrir orden**.',
      ],
      outcome: 'El Panel volvió a sugerir arroz con las unidades que de verdad vienen en camino. La orden reabierta volvió a contar igual que antes, sin escribirla de nuevo.',
    },
    {
      title: 'Las órdenes se hacen en el sistema contable',
      business: 'Distribuidora de repuestos',
      situation: 'La jefa de compras emite órdenes en su sistema contable y no quiere escribirlas dos veces, pero necesita que StockAI sepa qué viene en camino.',
      steps: [
        'Exporta del sistema un Excel con referencia, proveedor, código, cantidad y costo.',
        'En **Pedidos** toca **Importar órdenes**, elige el archivo y corrige una columna en **Cómo leímos tus columnas**.',
        'La vista previa dice que 2 filas no se resuelven porque el proveedor está escrito distinto. Corrige los nombres en el Excel y vuelve a elegirlo.',
        'Toca **Crear órdenes**. Cada una queda con su número OC y, debajo, la referencia de su sistema.',
        'Las órdenes que sí nacen en el Panel las lleva al sistema con **Exportar al ERP** y anota el número en **N.º en el ERP**.',
      ],
      outcome: 'Las dos listas coinciden y nadie digita una orden dos veces. Por error importó el mismo archivo al día siguiente y las órdenes salieron como «ya importada».',
    },
    {
      title: 'El proveedor propone otra fecha y otra cantidad',
      business: 'Distribuidora de cosméticos',
      situation: 'Envían una orden de 100 cremas y 50 tónicos con **Pedir confirmación al proveedor**. El proveedor responde: cremas, 80 unidades y una semana después; tónicos, no los puede surtir.',
      steps: [
        'La fila muestra **Cambio propuesto** con una línea por decidir. La tocan y leen la nota del proveedor.',
        'Aceptan la fecha de las cremas con **Aceptar cambio** y confirman.',
        'Entienden que la orden sigue diciendo 100 cremas y 50 tónicos: lo aceptado es la fecha. Las 20 cremas y los 50 tónicos seguirán contando como en camino.',
        'Como no ha llegado nada, tocan **Cancelar orden** y hacen una **Nueva orden** por 80 cremas a ese proveedor, y otra por 50 tónicos a un segundo proveedor.',
        'Envían las dos con **Pedir confirmación al proveedor**.',
      ],
      outcome: 'En camino quedaron 80 cremas y 50 tónicos, que es lo que de verdad va a llegar. Si hubieran dejado la orden original, StockAI habría esperado 20 cremas y 50 tónicos que nadie iba a despachar.',
    },
  ],
  mistakes: [
    { wrong: 'Subir el stock a mano en Inventario cuando llega un pedido.', instead: 'Registra la llegada en Pedidos. Si corriges el stock a mano, la orden sigue en camino y StockAI no aprende cuánto tardó el proveedor.' },
    { wrong: 'Usar **No llegó** para dar por cerrada una compra que no va a venir.', instead: '**No llegó** deja la orden abierta y contando como en camino. Si no va a venir, usa **Cancelar orden**.' },
    { wrong: 'Cancelar una orden ya enviada y no avisar al proveedor.', instead: 'Cancelar no envía ningún mensaje. Llama o escribe tú, o la mercadería puede llegar igual.' },
    { wrong: 'Registrar todas las llegadas el viernes para hacerlo de una vez.', instead: 'Registra el día que llega. La fecha guardada es la del registro, y unos días de retraso repetidos vuelven más lento a un proveedor que cumple.' },
    { wrong: 'Tocar **Aceptar cambio** creyendo que también acepta la cantidad propuesta.', instead: 'Solo se acepta la fecha. Si la cantidad cambia de verdad, cancela la orden antes de recibir algo y crea otra con la cantidad nueva.' },
    { wrong: 'Pagar a los proveedores y no marcarlo en StockAI.', instead: 'Toca **Marcar como pagada**. Si no, el total vencido del Panel crece sin parar y ya no te dice si la compra de hoy cabe en tu caja.' },
  ],
  tryIt: [
    { task: 'Con los datos de ejemplo, crea en Proveedores a Distribuidora Andina (solo el nombre) y en Pedidos haz una **Nueva orden** por 40 unidades de SKU-001 a 8,50.', check: 'La orden aparece **En camino**, con 40 unidades y un valor total de 340. Si SKU-001 tenía una cantidad sugerida, su explicación en Inventario dice que ya se descuentan las 40 que vienen en camino.' },
    { task: 'En esa orden toca **Registrar llegada**, escribe 15 en **Llega ahora** y **Guardar cantidades**.', check: 'La orden queda **Parcial** y el stock de SKU-001 sube 15. Al volver a abrir el formulario, **Recibido antes** dice 15 y **Llega ahora** propone 25.' },
    { task: 'Intenta registrar 30 unidades más en la misma orden.', check: 'No se guarda nada: el aviso dice que la cantidad excede lo pendiente, que es 25.' },
    { task: 'Abre **Más acciones**, toca **Deshacer recepción** y confirma. Luego toca **Cancelar orden**.', check: 'El stock baja 15 y la orden pasa por **En camino** y después **Cancelada**. Con el filtro **Canceladas** la encuentras y tiene el botón **Reabrir orden**.' },
    { task: 'Toca **Importar órdenes**, baja la **Plantilla CSV**, ábrela y agrégale una fila con un proveedor que no exista. Elige el archivo y lee la vista previa sin confirmar.', check: 'La fila aparece entre las rechazadas con el motivo «no está registrado», y en la tabla de Pedidos no se creó ninguna orden.' },
  ],
  faq: [
    { q: '¿Puedo borrar una orden?', a: 'No. Una orden guardada no se borra, para que quede el registro de lo que pasó. Si fue un error, usa **Cancelar orden**: deja de contar como en camino y sigue en el filtro **Canceladas**.' },
    { q: '¿Puedo cambiar las cantidades de una orden ya creada?', a: 'No. Cancela la orden, mientras no haya recibido nada, y crea otra con las cantidades correctas.' },
    { q: 'Deshacer una recepción me da error porque ya vendí parte. ¿Qué hago?', a: 'Es a propósito: no se pueden sacar unidades que ya no están. Si la recepción estaba bien y lo que falta nunca va a llegar, la otra salida es registrar el resto con **Llegó todo completo** y corregir enseguida el stock con un conteo. Ten en cuenta que entonces el proveedor figurará como si hubiera entregado todo.' },
    { q: 'Descargué la orden y la mandé desde mi teléfono. ¿Por qué no veo Marcar como pagada?', a: 'Porque para StockAI la orden no fue enviada. Esa acción y el calendario de pagos solo usan órdenes enviadas con **Enviar pedido** (o con el envío del Panel). Sí cuenta como en camino.' },
    { q: '¿El proveedor puede cambiar mi orden desde su enlace?', a: 'No. Solo ve el producto, la cantidad y la fecha solicitada, y responde. No ve precios, stock ni otras órdenes. Nada cambia hasta que alguien de tu empresa toca **Aceptar cambio**.' },
    { q: '¿En qué formatos salen las órdenes?', a: 'El proveedor recibe un PDF. **Descargar orden de compra** en el Panel baja un CSV, que se abre en Excel. **Exportar al ERP** da un CSV o un Excel genéricos y los formatos de algunos sistemas.' },
  ],
  questions: [
    {
      q: 'De una orden de 200 llegaron 150 y el proveedor confirma que las otras 50 no van a venir nunca. Las 150 siguen en tu bodega. ¿Cómo dejas de contar las 50 como en camino?',
      options: [
        'Deshacer recepción, Cancelar orden y después escribir en Inventario las 150 que sí llegaron',
        'Registrar la llegada otra vez con 0 en la línea: eso cierra la orden',
        'Cancelar orden directamente: las 150 ya recibidas se conservan',
        'Esperar: a los 30 días la orden parcial se cierra sola',
      ],
      why: 'Una orden con mercadería recibida no se puede cancelar, y guardar cantidades menores la deja Parcial. Primero hay que deshacer la recepción, luego cancelar y por último corregir el stock.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Recibiste 60 unidades, vendiste 15 y quieres deshacer esa recepción. En la bodega quedan 55 de ese producto. ¿Qué pasa?',
      options: [
        'Se rechaza: hacen falta 60 y hay 55, y el aviso dice el producto y la bodega',
        'Se deshace y el stock queda en 0',
        'Se deshace y el stock queda en menos 5',
        'Se deshace solo por 55 unidades',
      ],
      why: 'Deshacer devuelve todas las unidades que la orden sumó, o nada. Como no hay suficientes, StockAI no toca el stock ni lo aprendido, y te dice qué falta.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'En una orden manual escribiste el código T-1O, con la letra O, en vez de T-10. ¿Qué ocurre?',
      options: [
        'La orden se crea con ese código; al recibirla, el stock entraría en un producto nuevo llamado T-1O',
        'StockAI corrige el código porque se parece a T-10',
        'El botón Crear orden queda desactivado hasta que el código exista',
        'La orden se crea, pero esa línea se descarta',
      ],
      why: 'La orden manual acepta cualquier código. La importación desde archivo sí rechaza los productos que no existen. Revisa los códigos antes de crear la orden.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Descargaste la orden desde el Panel y se la mandaste al proveedor desde tu propio WhatsApp. ¿Qué sabe StockAI de ella?',
      options: [
        'Que sus unidades vienen en camino, pero no que fue enviada: no entra al calendario de pagos',
        'Nada, hasta que registres la llegada',
        'Que fue enviada, porque el archivo se descargó',
        'Que está pagada, porque salió del sistema',
      ],
      why: 'Toda orden guardada cuenta como en camino. El calendario de pagos y Marcar como pagada usan solo las órdenes enviadas desde StockAI.',
      more: '/docs/conceptos/en-camino',
    },
    {
      q: 'Una orden tiene dos líneas del mismo proveedor y la fecha estimada ya pasó. El proveedor propone otra fecha para las dos, y tú aceptas solo la de la primera línea. ¿Sigue atrasada?',
      options: [
        'Sí: la línea que no aceptaste conserva la fecha que ya pasó',
        'No: basta aceptar una línea para mover toda la orden',
        'No: con la respuesta del proveedor ya se mueve la fecha',
        'Sí, y quedará atrasada para siempre',
      ],
      why: 'Cada línea conserva la fecha estimada hasta que aceptas su cambio, y la orden se espera en la más cercana. Así aceptar un retraso en una línea no esconde otra que ya debería estar.',
      more: '/docs/tutorial-acceso-y-portales/portal-del-proveedor',
    },
    {
      q: 'Tu proveedor entregó el lunes, pero lo registraste el jueves. ¿Qué efecto tiene?',
      options: [
        'StockAI aprende tres días de más: usa el momento en que registraste',
        'Ninguno: StockAI usa la fecha que confirmó el proveedor',
        'Ninguno: puedes escribir la fecha real en el formulario',
        'La entrega no cuenta para el aprendizaje por estar atrasada',
      ],
      why: 'El formulario de llegada no pide fecha: guarda el momento del registro. Registrar el mismo día es lo que mantiene honesto el tiempo de entrega.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
  ],
}
