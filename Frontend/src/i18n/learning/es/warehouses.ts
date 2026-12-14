import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    'Crear bodegas, cargarles stock y saber cuál es la principal.',
    'Repartir la demanda entre bodegas y reconocer cuándo una queda fuera de la planificación.',
    'Entender por qué StockAI propone trasladar, comprar, o mover una parte y comprar el resto.',
    'Llevar una transferencia de principio a fin: enviar, aprobar, recibir en partes, cerrar con faltante, cancelar o revertir.',
    'Limitar las bodegas de una persona y saber qué deja de ver.',
  ],
  sections: [
    {
      title: 'Qué es una bodega en StockAI',
      body: [
        'Una bodega es cualquier lugar donde guardas mercadería: un depósito, una tienda, un camión de reparto. StockAI guarda una cantidad por cada producto en cada bodega.',
        'Con una sola bodega no verás nada de esto: solo el enlace **Agregar bodega** en **Inventario**. Desde la segunda aparecen el selector (**Todas** y una pestaña por bodega), la pestaña **Transferencias** en **Pedidos** y la pregunta de a qué bodega llega cada orden.',
        '**Todas** muestra la suma de las bodegas. Sirve para mirar la empresa completa, pero el stock no se edita ahí, porque una suma no tiene un lugar a donde ir.',
        'El plan pone dos topes que importan aquí. Bodegas: 1 en Gratis, 3 en Pro, 10 en Max, sin tope en Corporativo y 2 en una cuenta de prueba. Productos: se cuenta cada producto en cada bodega. Un producto guardado en tres bodegas ocupa tres lugares.',
      ],
      tip: 'En **Mi cuenta**, la tarjeta **Uso y límites** muestra cuántos productos y bodegas llevas.',
    },
    {
      title: 'Crear bodegas y saber cuál es la principal',
      body: [
        'La primera bodega que tuvo tu cuenta queda como la principal. Si nunca creaste una, al cargar stock se crea sola con el nombre "principal". Ahí va todo lo que no dice bodega: un archivo sin esa columna o una orden sin destino.',
        'Los nombres no distinguen mayúsculas: "norte" y "Norte" son la misma. Importar un archivo con una columna de bodega también crea las que falten, y cuentan para el tope del plan.',
      ],
      steps: [
        'En **Inventario**, pulsa **Agregar bodega**. Si ya tienes dos o más, está dentro del ícono **Configurar bodegas**.',
        'Escribe el **Nombre de la bodega** y pulsa **Guardar**.',
        'Elige su pestaña en el selector.',
        'Carga su stock: el siguiente apartado explica cómo.',
      ],
      warn: 'Desde la pantalla no se puede borrar ni renombrar una bodega. Revisa el nombre antes de guardar, sobre todo si tu sistema ya usa uno.',
    },
    {
      title: 'Cargar el stock de cada bodega',
      body: [
        'Hay dos formas. Con la pestaña de la bodega abierta, escribe la cantidad en la columna **Stock** y pulsa Enter. O importa un archivo: las filas sin columna de bodega entran en la pestaña abierta, y si el archivo trae una columna de bodega, esa manda.',
        'Una bodega también recibe stock cuando llega una orden con ese destino o una transferencia. Si el producto nunca estuvo ahí, la transferencia crea su registro con el nombre y el proveedor. No copia el costo ni los días de entrega.',
        'En **Todos los productos**, el lápiz de un producto que está en varias bodegas no deja tocar el stock, pero lo demás que cambies (días de entrega, costo, proveedor, nivel de servicio) se escribe en todas sus bodegas.',
      ],
      tip: 'Cuando abras una bodega, importa de una vez código, existencia, días de entrega y costo. Así sus productos no arrancan con 15 días estimados.',
      warn: 'Mientras solo una bodega tenga stock registrado, un producto sin registro en otra muestra **Sin datos**: no se supone cero. En cuanto llevas stock en dos o más bodegas, un producto que tiene demanda en una y no tiene registro ahí se calcula como vacío y pide. Carga la bodega completa.',
    },
    {
      title: 'Reparto de demanda',
      body: [
        'Para decidir bodega por bodega, StockAI necesita saber cuánto se vende en cada una. Si tu archivo de ventas trae la tienda y su nombre coincide con el de la bodega, cada bodega usa su propio pronóstico.',
        'Si no, repartes tú: en **Configurar bodegas → Reparto de demanda** escribes qué porcentaje de la venta sale de cada una. Los números no tienen que sumar 100, porque se reparten en proporción. 60 y 30 equivalen a 66,7 % y 33,3 %. El reparto vale para todos los productos.',
        'Antes de guardar, la línea **Va a aplicar así:** muestra el resultado, y en rojo aparecen las bodegas que quedan sin porcentaje.',
      ],
      steps: [
        'Abre **Configurar bodegas** (el engranaje junto al selector) y elige **Reparto de demanda**.',
        'Escribe un porcentaje por bodega.',
        'Lee **Va a aplicar así:** y corrige si algo no cuadra.',
        'Pulsa **Guardar**.',
      ],
      warn: 'Dejar una bodega en blanco no es "dejarla como estaba": recibe cero demanda y sale de la planificación. Si ninguna tiene porcentaje, toda la demanda va a la principal.',
    },
    {
      title: 'Rutas de traslado',
      body: [
        'Una ruta dice cuánto tarda y cuánto cuesta mover mercadería de una bodega a otra: **Días**, **Costo por unidad** y **Costo fijo** por viaje. Se configura en **Configurar bodegas → Rutas de traslado**.',
        'Cada sentido es una ruta distinta: de Central a Norte y de Norte a Central se guardan aparte. Si un sentido no tiene ruta, StockAI supone 1 día y costo cero, y la sugerencia lo dice.',
        'La fecha de llegada de una transferencia se calcula con la ruta que había al enviarla. Cambiar la ruta después no mueve las que ya van en camino.',
      ],
      tip: 'Empieza por las rutas que de verdad cuestan dinero. El supuesto de 1 día y costo cero siempre favorece el traslado.',
    },
    {
      title: 'Mover o comprar: cómo decide',
      body: [
        'Cuando una bodega está en **Pedir YA** o **Pedir pronto**, StockAI mira si otra puede prestarle. La que presta tiene que cumplir todo esto: después de prestar conserva al menos su punto de pedido, conserva al menos 30 días de cobertura, y presta unidades enteras que cubran el 80 % o más de lo que falta.',
        'Si alguna cumple, compara con comprar: el traslado tiene que llegar antes que el proveedor (no el mismo día) y costar menos que comprar esas unidades. Si el producto no tiene costo registrado, solo compara el tiempo y te lo dice. Si varias cumplen, primero se prueba la que queda con más cobertura.',
        'En la pestaña de la bodega verás **Transferir N desde X**, **Pedir N al proveedor** con el motivo por el que el traslado perdió, o **Mover N desde X y comprar las otras M** cuando la otra bodega solo puede prestar una parte. En el **Panel de compras** salen primero, en "N se resuelven moviendo stock, sin comprar", con el botón **Crear transferencia**.',
        'En **Más análisis**, la sección **Compras y transferencias sugeridas** muestra el plan de menor costo de toda la empresa. Sus compras tienen **Convertir en OC**; sus traslados son una lista para leer. Una transferencia se crea desde una sugerencia de **Inventario** o del Panel, o desde un sistema conectado por la API: no hay un botón para crear una libre.',
      ],
    },
    {
      title: 'El viaje de una transferencia',
      body: [
        'Se sigue en **Pedidos → Transferencias**. Al crearla, el origen pierde las unidades y la transferencia queda **En tránsito**. Si las dos bodegas tienen entidad legal (la razón social dueña de la bodega, que define un administrador en **Configurar bodegas → Entidades legales**) y son distintas, queda **Por aprobar** y no se mueve nada.',
        'Quién hace qué: un analista o un administrador envía, recibe, cancela y cierra. Solo un administrador aprueba, rechaza y revierte.',
        '**Cancelar transferencia** sirve mientras no haya llegado nada, o mientras siga por aprobar: si ya estaba en tránsito, las unidades vuelven al origen. **Revertir** sirve cuando ya llegó todo o una parte: pide un motivo y devuelve todo al origen, salvo que parte de lo recibido ya haya salido del destino. En ese caso se rechaza y no cambia nada.',
      ],
      steps: [
        'Cuando llegue la mercadería, pulsa **Registrar llegada**.',
        'Si llegó todo, pulsa **Llegó todo**. Si no, escribe lo que llegó de cada producto y pulsa **Registrar cantidades**: queda **Parcial**.',
        'Cuando llegue el resto, repite. Las cantidades se suman.',
        'Si lo que falta se perdió, pulsa **Cerrar con faltante**: se registra como merma (**Pérdida en transferencia**) con el costo del origen.',
      ],
      warn: 'Al aprobar, StockAI vuelve a revisar el stock del origen. Si ya no alcanza porque se vendió, la aprobación se rechaza y la transferencia sigue por aprobar.',
    },
    {
      title: 'Personas limitadas, conteos y órdenes',
      body: [
        'En **Usuarios**, un administrador con acceso a todas las bodegas puede limitar a una persona con el control **Bodegas:**. Ninguna bodega marcada quiere decir ninguna, nunca todas. Siempre debe quedar al menos un administrador activo con acceso a todas.',
        'Una persona limitada ve y edita solo sus bodegas. Ve las transferencias que salen de una suya o llegan a una suya, pero solo envía desde las suyas y recibe en las suyas. No crea bodegas, ni cambia el reparto, las rutas o las entidades. Los totales de toda la empresa, como el resumen del **Panel de compras**, se le niegan con un mensaje, y no recibe la alerta diaria ni los reportes programados, que son de toda la empresa.',
        'Un **Conteo físico** es siempre de una sola bodega. Una orden manual pide **Bodega de destino** y el carrito del Panel pregunta **Entregar en**: al registrar la llegada, el stock sube ahí.',
      ],
      tip: 'Si una persona limitada importa un archivo con una sola fila de otra bodega, se rechaza el archivo completo. Así nunca queda cargado a medias sin que se note.',
    },
  ],
  examples: [
    {
      title: 'Qué hace un reparto de 60, 30 y en blanco',
      situation:
        'Una empresa vende 90 unidades por día de un producto y tiene tres bodegas: Central, Norte y Sur. Alguien escribe 60 en Central, 30 en Norte y deja Sur en blanco.',
      table: {
        head: ['Bodega', 'Escrito', 'Se aplica', 'Demanda por día'],
        rows: [
          ['Central', '60', '60 ÷ 90 = 66,7 %', '60'],
          ['Norte', '30', '30 ÷ 90 = 33,3 %', '30'],
          ['Sur', 'En blanco', '0 %', '0'],
        ],
      },
      steps: [
        'Se suman solo las que tienen valor: 60 + 30 = 90.',
        'Cada una recibe su parte: 60 ÷ 90 y 30 ÷ 90 de las 90 unidades diarias.',
        'Sur recibe cero. Si Sur vende de verdad 20 por día, sus productos no se planifican y esas 20 se le cargan a las otras dos.',
      ],
      result: 'La pantalla avisa en rojo que Sur queda fuera. Escribir, por ejemplo, 47, 23 y 20 (suma 90) le da a Sur el 22,2 %, que son 20 unidades por día.',
    },
    {
      title: 'El traslado que gana',
      situation:
        'Sur necesita aceite: vende 10 por día, el proveedor tarda 15 días, la frecuencia de pedido es la supuesta de 7, el colchón es 40 y quedan 40 unidades. La compra mínima es 100 y el costo es $8. Norte tiene 900, vende 12 por día y su punto de pedido es 228. La ruta de Norte a Sur tarda 2 días, cuesta $0,50 por unidad y $20 fijos.',
      table: {
        head: ['Revisión', 'Cuenta', 'Resultado'],
        rows: [
          ['Cuánto falta en Sur', '10 × (15 + 7) + 40 − 40', '220'],
          ['Norte conserva su punto de pedido', '900 − 228', 'Puede prestar 672'],
          ['Norte conserva 30 días', '900 − 12 × 30', 'Puede prestar 540'],
          ['Cubre el 80 % de lo que falta', '220 de 220', 'Sí'],
          ['Llega antes que el proveedor', '2 días contra 15', 'Sí'],
          ['Cuesta menos que comprar', '220 × 0,50 + 20 = $130 contra 220 × 8 = $1760', 'Sí'],
        ],
      },
      steps: [
        'Sur tiene 40 ÷ 10 = 4 días de cobertura, menos de 7,5 (la mitad de 15): Pedir YA.',
        'Norte presta el menor de los tres números: lo que falta (220), 672 y 540. Presta 220.',
        'Norte queda con 680 unidades: 680 ÷ 12 = 56,7 días de cobertura.',
      ],
      result: 'La pestaña de Sur dice **Transferir 220 desde Norte**. Mover cuesta $130 y evita una compra de $1760 que llegaría 13 días después.',
    },
    {
      title: 'Mover una parte y comprar el resto',
      situation:
        'Sur vende 9 por día, el proveedor tarda 20 días, la frecuencia de pedido es la supuesta de 7, el colchón es 34 y tiene 40 unidades. La compra mínima es 50. Norte tiene 400, vende 10 por día y su punto de pedido es 260.',
      table: {
        head: ['Paso', 'Cuenta', 'Resultado'],
        rows: [
          ['Falta en Sur', '9 × (20 + 7) + 34 − 40', '237'],
          ['Norte por punto de pedido', '400 − 260', '140'],
          ['Norte por 30 días', '400 − 10 × 30', '100'],
          ['80 % de lo que falta', '0,8 × 237', '189,6'],
        ],
      },
      steps: [
        'Norte puede prestar 100, el menor de 237, 140 y 100.',
        '100 es menos que 189,6: el traslado solo no resuelve el faltante, así que la recomendación sigue siendo comprar 237.',
        'Como la ruta conviene, aparece además **Mover 100 desde Norte y comprar las otras 137**.',
        'Al aceptarlo, las 100 cuentan como en camino: 277 − 40 − 100 = 137, que está sobre la compra mínima de 50.',
      ],
      result: 'Se mueven 100 y la compra baja sola de 237 a 137. Norte queda con 300 unidades, justo 30 días.',
    },
    {
      title: 'Una transferencia que llega en partes y pierde 12',
      situation:
        'Central tiene 500 y Norte 30 de un producto con costo de $3,20. Se envían 120 de Central a Norte.',
      table: {
        head: ['Momento', 'Central', 'En viaje', 'Norte', 'Estado'],
        rows: [
          ['Antes', '500', '0', '30', ''],
          ['Al enviar', '380', '120', '30', 'En tránsito'],
          ['Llegan 90', '380', '30', '120', 'Parcial'],
          ['Llegan 18', '380', '12', '138', 'Parcial'],
          ['Cerrar con faltante', '380', '0', '138', 'Cerrada con faltante'],
        ],
      },
      steps: [
        'Al enviar, Central baja a 500 − 120 = 380.',
        'Norte sube con cada llegada: 30 + 90 = 120, y 120 + 18 = 138.',
        'Faltan 120 − 90 − 18 = 12. Al cerrar se registran como merma: 12 × 3,20 = $38,40.',
      ],
      result: 'La empresa tenía 530 y ahora tiene 380 + 138 = 518. Las 12 que faltan quedaron explicadas, con su costo y su ruta.',
    },
  ],
  cases: [
    {
      title: 'Tres bodegas y un solo pronóstico',
      business: 'Mayorista de abarrotes, 3 bodegas, 310 productos (plan Pro)',
      situation:
        'Su sistema vende desde tres puntos, pero el archivo de ventas no trae la tienda. Al principio todo el faltante aparecía en la bodega principal y las otras dos salían sin señal.',
      steps: [
        'En **Inventario** abren cada pestaña e importan el stock de esa bodega.',
        'En **Configurar bodegas → Reparto de demanda** escriben 50, 30 y 20, según las facturas del último trimestre.',
        'Leen **Va a aplicar así:** y confirman que ninguna queda en blanco.',
        'En **Rutas de traslado** guardan las rutas entre ellas, en los dos sentidos.',
        'Revisan **Uso y límites**: 310 × 3 = 930 de 1000 productos.',
      ],
      outcome:
        'Las sugerencias ahora dicen qué falta en cada bodega. También ven que les quedan 70 lugares: con 24 productos más en las tres bodegas (72 lugares) pasarían el tope de Pro.',
    },
    {
      title: 'Dos empresas, un almacén cada una',
      business: 'Repuestos, con una empresa importadora y otra de venta al público',
      situation:
        'Las dos bodegas son de razones sociales distintas, y contabilidad quiere revisar cada movimiento entre ellas antes de que ocurra.',
      steps: [
        'Un administrador abre **Configurar bodegas → Entidades legales** y escribe la razón social de cada bodega.',
        'Un analista acepta **Transferir 24 desde Importadora**. En **Pedidos → Transferencias** queda **Por aprobar**.',
        'El administrador la aprueba el jueves. Ese día el stock sale de Importadora y empieza a contar la fecha de llegada.',
        'Otra transferencia, de 30 unidades, no se puede aprobar: entre tanto se vendieron y solo quedan 18. Sigue por aprobar.',
        'El administrador la rechaza y el analista crea una nueva cuando haya stock.',
      ],
      outcome:
        'Ningún movimiento entre empresas ocurre sin revisión. Los traslados entre bodegas de la misma entidad, o sin entidad, siguen saliendo de inmediato.',
    },
    {
      title: 'Una encargada por sucursal',
      business: 'Cadena de 2 farmacias con 4 usuarios (plan Pro)',
      situation:
        'La encargada de la sucursal Este corregía por error el stock de la otra sucursal, y los totales del Panel la confundían.',
      steps: [
        'Una administradora abre **Usuarios** y, bajo el correo de la encargada, pulsa **Bodegas:**.',
        'Desmarca **Todas las bodegas**, marca solo Este y pulsa **Guardar cambios**.',
        'La encargada entra: en **Inventario** ve solo Este, cuenta Este y registra las llegadas a Este.',
        'Cuando alguien le pasa un archivo con filas de las dos sucursales, el sistema rechaza todo el archivo y ella lo separa.',
        'La administradora le avisa que ya no recibirá la alerta diaria, que es de toda la empresa, y que mire **Qué pedir** en la mañana.',
      ],
      outcome:
        'La encargada trabaja con sus cifras y no puede tocar las de la otra sucursal. La administradora sigue viendo todo y recibe las alertas de la empresa.',
    },
    {
      title: 'Abrir una tienda de temporada',
      business: 'Ropa, catálogo de 40 productos, una bodega central y una tienda nueva',
      situation:
        'Crean la bodega Tienda y quieren llenarla con mercadería de Central sin inventar números.',
      steps: [
        'Crean Tienda con **Agregar bodega** y le ponen un reparto de 15, con 85 para Central.',
        'Los productos aparecen en Tienda como **Sin datos**, con la nota de que nunca se registró su stock ahí.',
        'Importan en esa pestaña un archivo con los 40 productos del catálogo, existencia 0, sus días de entrega y su costo.',
        'La pestaña de Tienda propone **Transferir N desde Central** en varias líneas. Aceptan las que tienen sentido para la apertura.',
        'Cuando llega el camión, en **Pedidos → Transferencias** pulsan **Registrar llegada** y **Llegó todo**.',
      ],
      outcome:
        'La tienda abre con stock real y cada movimiento registrado. Cargaron los días y el costo desde el primer día, así que ninguna línea usa los 15 días estimados.',
    },
    {
      title: 'Cuando mover sale más caro que comprar',
      business: 'Distribuidora de bebidas, dos ciudades a 300 km',
      situation:
        'StockAI proponía mover 200 cajas de agua entre ciudades porque no había ruta configurada y suponía 1 día y costo cero.',
      steps: [
        'Calculan el flete real: $1,10 por caja y $60 por viaje.',
        'En **Configurar bodegas → Rutas de traslado** guardan **Desde** Puerto, **Hacia** Capital, 1 día, 1,10 y 60.',
        'La caja de agua cuesta $0,90. Mover 200 cuesta 200 × 1,10 + 60 = $280. Comprarlas cuesta 200 × 0,90 = $180.',
        'La fila ahora dice **Pedir 200 al proveedor**, con la explicación de que trasladar cuesta más que comprar.',
        'Configuran también la ruta de regreso, que cuesta distinto.',
      ],
      outcome:
        'Dejan de mover agua entre ciudades. En los productos caros, donde el flete pesa poco, la sugerencia de trasladar sigue apareciendo.',
    },
  ],
  mistakes: [
    { wrong: 'Dejar en blanco el reparto de una bodega que sí vende.', instead: 'Ponle su porcentaje. En blanco recibe cero demanda y sale de la planificación.' },
    { wrong: 'Pasar unidades de una bodega a otra editando el stock en las dos.', instead: 'Usa una transferencia: deja registro, no cuenta las unidades dos veces y el destino las ve en camino.' },
    { wrong: 'Pulsar Llegó todo sin contar.', instead: 'Escribe lo que llegó con Registrar cantidades. Si falta algo, queda Parcial y puedes cerrarla con faltante.' },
    { wrong: 'Cargar solo unos productos en una bodega nueva y dejar los demás sin registro.', instead: 'Carga todos los que se venden ahí. Con stock en dos bodegas, un producto sin registro se calcula como vacío.' },
    { wrong: 'No configurar rutas y sorprenderse de que siempre proponga trasladar.', instead: 'Guarda los días y el costo reales, en cada sentido. Sin ruta se suponen 1 día y costo cero.' },
    { wrong: 'Limitar a una persona a ninguna bodega pensando que así ve todas.', instead: 'Ninguna significa ninguna. Para que vea todo, marca Todas las bodegas.' },
  ],
  tryIt: [
    {
      task: 'En una cuenta de prueba con los datos de ejemplo, crea la bodega Norte con **Agregar bodega**.',
      check: 'Aparece el selector con **Todas**, principal y Norte, y la pestaña **Transferencias** en **Pedidos**.',
    },
    {
      task: 'Con la pestaña Norte abierta, importa un CSV con Código, Existencia y Dias de entrega: SKU-004, 10, 15 y SKU-012, 5, 12.',
      check: 'En **Todas**, SKU-004 muestra 7010 y SKU-012 muestra 2105, con cuánto hay en cada bodega.',
    },
    {
      task: 'En **Configurar bodegas → Reparto de demanda** escribe 70 en principal y borra Norte. Lee el aviso sin guardar. Después escribe 30 en Norte y guarda.',
      check: 'Con Norte en blanco ves la advertencia en rojo. Con 70 y 30 la línea dice principal 70% y Norte 30%.',
    },
    {
      task: 'En la pestaña Norte busca SKU-004 (Azucar 2kg). Debe proponer **Transferir N desde principal**. Anota N y acéptalo.',
      check: 'En la pestaña principal SKU-004 baja a 7000 menos N, y en **Pedidos → Transferencias** aparece **En tránsito**, con llegada mañana porque no hay ruta.',
    },
    {
      task: 'Registra la llegada en dos partes: primero la mitad con **Registrar cantidades**, luego **Llegó todo**.',
      check: 'Pasa por **Parcial** y termina en **Recibida**. Norte queda con 10 más N de SKU-004, y la suma de las dos bodegas vuelve a ser 7010.',
    },
  ],
  faq: [
    {
      q: '¿Puedo cambiar cuál es la bodega principal?',
      a: 'No desde la pantalla: queda la primera que tuvo tu cuenta. Puedes elegir el destino en cada orden, en cada importación y en cada conteo.',
    },
    {
      q: '¿Por qué un producto sale OK en Todas y Pedir YA en una bodega?',
      a: 'Porque **Todas** suma. La empresa puede tener bastante y una bodega estar vacía. Ese es justo el caso que se resuelve con un traslado.',
    },
    {
      q: '¿Un producto puede tener costo o días distintos en cada bodega?',
      a: 'Sí, si los cargas por bodega con un archivo. El lápiz de **Todos los productos** escribe el mismo valor en todas. En la vista de toda la empresa se usan los de la bodega principal.',
    },
    {
      q: '¿Puedo trasladar sin que StockAI lo sugiera?',
      a: 'Desde las pantallas no hay un botón para una transferencia libre. Un sistema conectado con la API sí puede crearla.',
    },
    {
      q: 'Envié una transferencia por error y ya llegó una parte. ¿Qué hago?',
      a: 'Ya no se puede cancelar. Un administrador pulsa **Revertir** y escribe el motivo: lo recibido sale del destino y todo vuelve al origen. Si parte ya se vendió en el destino, la reversión se rechaza.',
    },
    {
      q: '¿El rol Solo lectura ve las transferencias?',
      a: 'Sí, ve la lista y las sugerencias, pero no los botones para crear, recibir, cancelar ni cerrar.',
    },
  ],
  questions: [
    {
      q: 'Tienes Central, Norte y Sur. Escribes 50 en Central y 25 en Norte, y dejas Sur en blanco aunque ahí se vende todos los días. ¿Qué pasa al guardar?',
      options: [
        'Sur recibe cero demanda y sale de la planificación; Central queda con 66,7 % y Norte con 33,3 %',
        'Sur recibe automáticamente el 25 % que falta para 100',
        'No deja guardar porque no suma 100',
        'Sur conserva el porcentaje que tenía antes',
      ],
      why: 'Se reparte solo entre las que tienen valor: 50 ÷ 75 y 25 ÷ 75. La pantalla advierte en rojo que Sur queda fuera.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Norte necesita 120. Sur tiene 300 unidades, vende 10 por día y su punto de pedido es 180. ¿Por qué StockAI propone comprar?',
      options: [
        'Porque Sur tiene exactamente 30 días de cobertura: prestar algo la dejaría por debajo del mínimo',
        'Porque Sur está por debajo de su punto de pedido',
        'Porque 120 supera la mitad del stock de Sur',
        'Porque siempre es mejor comprar cuando hay proveedor',
      ],
      why: '300 ÷ 10 = 30 días. La bodega que presta debe conservar 30 días después de prestar, así que no puede ceder ninguna unidad.',
      more: '/docs/tutorial-compras/panel-de-compras',
    },
    {
      q: 'La ruta entre dos bodegas tarda 6 días. El proveedor de ese producto entrega en 5. Hay stock de sobra en la otra bodega. ¿Qué recomienda StockAI?',
      options: [
        'Comprar: el traslado no llega antes que el proveedor',
        'Trasladar: siempre gana el stock propio',
        'Hacer las dos cosas por la misma cantidad',
        'Nada, hasta que escribas el costo del producto',
      ],
      why: 'El traslado tiene que llegar antes que el proveedor. Si tarda lo mismo o más, no resuelve el faltante, y la fila lo explica.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Una transferencia de 100 unidades se creó hacia la bodega equivocada. Ya se registró la llegada de 20. ¿Cuál es la salida correcta?',
      options: [
        'Un administrador la revierte con un motivo y las 100 vuelven al origen',
        'Un analista la cancela y las 100 vuelven al origen',
        'Cerrar con faltante: así las 80 pendientes vuelven al origen',
        'Editar a mano el stock de las dos bodegas',
      ],
      why: 'Cancelar solo sirve si no llegó nada, y cerrar con faltante registra una pérdida. Revertir devuelve lo recibido y lo que estaba en viaje, si en el destino todavía están las 20.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Con la pestaña Sur abierta importas un archivo que trae una columna de bodega con el valor "norte" en todas las filas. Existe una bodega Norte. ¿A dónde entra el stock?',
      options: [
        'A Norte: la columna del archivo manda, y "norte" es la misma que Norte',
        'A Sur, porque es la pestaña abierta',
        'A una bodega nueva llamada "norte"',
        'A la principal, porque los dos datos no coinciden',
      ],
      why: 'La pestaña abierta solo decide las filas sin bodega. Los nombres no distinguen mayúsculas, así que no se crea una bodega repetida.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Una empresa en el plan Pro (1000 productos) tiene 600 productos en su bodega Central y quiere cargarlos también en una segunda bodega. ¿Qué pasará?',
      options: [
        'La importación se detiene por el tope: se cuenta cada producto en cada bodega y serían 1200',
        'Entra sin problema: siguen siendo 600 productos',
        'Entran 400 y los demás quedan en Sin datos',
        'Se borran 200 productos de Central para hacer espacio',
      ],
      why: 'El tope cuenta filas de stock, una por producto y bodega. La importación se revisa completa antes de escribir, así que no queda cargada a medias.',
      more: '/docs/administracion/limites-del-plan',
    },
  ],
}
