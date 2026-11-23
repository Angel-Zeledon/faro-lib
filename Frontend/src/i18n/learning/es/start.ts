import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Preparar un archivo de ventas que la app pueda leer sin preguntas innecesarias.",
    "Decidir bien qué hacer con devoluciones, filas repetidas, fechas dudosas y varias tiendas.",
    "Elegir el detalle (diario, semanal o mensual), el plazo y la velocidad del entrenamiento según tu historial.",
    "Saber qué pasa mientras la app entrena y qué puedes adelantar en ese rato.",
    "Mantener el pronóstico al día con ventas nuevas sin llenar el cupo de pronósticos guardados.",
  ],
  sections: [
    {
      title: "Preparar el archivo",
      body: [
        "Un historial de ventas es una lista que dice qué producto se vendió, qué día y cuántas unidades. La primera fila lleva los nombres de las columnas y cada fila de abajo es un solo producto en una sola fecha. Las tres columnas obligatorias son la fecha, el código del producto (también llamado SKU, el código con el que tú lo identificas) y la cantidad vendida en unidades, no en dinero. El archivo necesita como mínimo esas tres columnas.",
        "Las demás columnas son opcionales: tienda, inventario, tiempo de entrega, precio, costo y promociones. Puedes dejarlas o borrarlas. Si tu archivo trae la columna de inventario, también se actualiza tu stock.",
        "El tamaño máximo del archivo depende del plan: 25 MB en Free, 100 MB en Pro y 500 MB en Max. En una cuenta de prueba de 24 horas son 100 MB.",
      ],
      steps: [
        "Entra a **Mis ventas** y abre la guía que está debajo de la zona de carga. Ahí están las columnas **Obligatorias** y **Opcionales**.",
        "Pulsa **Descargar plantilla CSV** o **Descargar plantilla Excel (.xlsx)** y compárala con lo que exporta tu sistema.",
        "Exporta tus ventas con todo el historial que tengas. Con 20 fechas de un mismo producto ya se puede entrenar; con unos 6 meses la sugerencia de compra se vuelve confiable.",
        "Arrastra el archivo a la zona de carga o haz clic para elegirlo.",
      ],
      tip: "Usa en las ventas el mismo código de producto que usas en el inventario. Si en un lado dice 00123 y en el otro 123, la app no puede unir la demanda con el stock.",
      warn: "Un archivo de existencias (cuánto hay hoy) no es un historial de ventas. Si lo subes aquí, la app te lo dice y te ofrece **Ir a importar inventario**.",
    },
    {
      title: "Fechas y códigos: lo que la app arregla y lo que te pregunta",
      body: [
        "La app lee tu archivo y te muestra **Así leímos tu archivo**. Muchas cosas las corrige sola y las anota en **Esto hicimos por ti**: ignora filas de títulos y de totales, convierte las fechas que venían como número de Excel, conserva los ceros al inicio de los códigos, quita espacios sobrantes y, si tu archivo trae un mes por columna, lo pasa a filas. Tu archivo original no se toca. Con **Usar mi archivo tal como está** deshaces esos arreglos.",
        "Cuando hay dos lecturas posibles, pregunta. El caso más delicado es la fecha: 03/04/2026 puede ser 3 de abril o 4 de marzo. Si algún día pasa de 12 en tu archivo, la app ya sabe el orden y no pregunta. Si todas las fechas sirven de las dos formas, te pide elegir entre **Día/mes/año (31/12/2025)** y **Mes/día/año (12/31/2025)**. Elegir mal no da error: mueve las ventas de mes y el pronóstico sale torcido sin aviso.",
        "También pregunta si el mismo código aparece escrito de varias formas, por ejemplo SKU-1 y sku-1. Si es el mismo producto, únelos: si no, su historia queda partida en pedazos y ninguno tiene datos suficientes.",
      ],
      tip: "Si puedes elegir el formato en tu sistema, exporta las fechas como 2026-01-31. Esa forma no tiene dos lecturas.",
    },
    {
      title: "Problemas del archivo: tres clases",
      body: [
        "Primera clase, los que no tienen arreglo: el archivo está vacío, no hay columna de fecha, no hay números, todas las filas tienen la misma fecha, la columna de producto cambia en cada fila (es un número de factura), todas las ventas son cero o ningún producto llega a 20 períodos. Verás **Este archivo no puede generar un pronóstico**, con el motivo. No existe un botón para continuar de todos modos: se corrige la columna elegida o se sube otro archivo con **Subir otro archivo**.",
        "Segunda clase, los que tú decides: aparecen en **Tienes que decidir algo antes de seguir**, cada uno con sus opciones y lo que pasa con cada una. Son, entre otros, cantidades negativas, varias filas del mismo producto en el mismo día, fechas anteriores al año 2000 o a más de 365 días en el futuro, 30 días o más en que ningún producto vendió nada, cantidades que parecen un acumulado, cantidades que parecen dinero y un 10 % o más de cantidades vacías. La opción marcada como **recomendado** es la más común, pero solo tú sabes qué pasó. Mientras falte una respuesta, el botón para continuar queda apagado.",
        "Tercera clase, los avisos: no impiden entrenar. Por ejemplo, ventas muy fuera de lo normal, productos con menos de 20 períodos (tendrán un pronóstico más simple) o la falta de una columna de inventario, porque sin ella un día sin ventas no se distingue de un día sin producto.",
      ],
      tip: "Antes de subir un CSV, el navegador lo revisa y nombra las filas malas por su número. Si más del 20 % de las fechas o de las cantidades están mal, o más del 10 % de las filas tiene otro número de columnas, el archivo se rechaza sin subirse. Con menos, te avisa y sigue.",
    },
    {
      title: "Devoluciones, filas repetidas y varias tiendas",
      body: [
        "Una devolución suele venir como cantidad negativa. Tienes tres opciones: restarla de las ventas del mismo día y producto (la recomendada; si un día tiene más devoluciones que ventas queda en 0), leerla como 0, o eliminar esas filas. Restar es lo correcto cuando la devolución corresponde a ese mismo día.",
        "Varias filas del mismo producto en el mismo día pueden significar dos cosas. Si tu sistema exporta una fila por cada venta, hay que sumarlas. Si cada fila nueva corrige a la anterior, hay que quedarse con la última. Equivocarse aquí duplica la demanda o la reduce a una parte.",
        "Si vendes en varias tiendas, marca la columna de la sucursal en **Tienda**. Así dos filas del mismo día en dos sucursales no cuentan como repetidas. La app suma todas las tiendas y hace un solo pronóstico por producto con el total.",
      ],
      steps: [
        "En el paso **Confirma columnas**, pulsa **Ver todas las columnas (avanzado)**.",
        "Busca **Tienda** y elige la columna de la sucursal. Si no tienes esa columna, déjala en **No está en mi archivo**.",
        "Revisa la lista de puntos por decidir: al elegir la tienda, el archivo se vuelve a revisar.",
        "Pulsa **Esto se ve bien, continuar →**.",
      ],
      warn: "La app no hace un pronóstico distinto por sucursal: pronostica el total de cada producto.",
    },
    {
      title: "Detalle: diario, semanal o mensual",
      body: [
        "El detalle es cada cuánto se resume la venta. La app mira la distancia entre las fechas distintas de tu archivo: si normalmente hay un día, es diario; hasta 8 días, semanal; hasta 35 días, mensual. Con **Auto (recomendado)** entrena el detalle más fino que tengan tus datos y, además, los más gruesos que alcancen al menos 20 períodos: 20 semanas con ventas para el semanal y 20 meses para el mensual.",
        "Un archivo mensual no se puede convertir en diario. Si pides un detalle que tus datos no dan, la app no falla: entrena lo que sí se puede, igual que en Auto.",
        "Las vistas diaria, semanal y mensual de un mismo entrenamiento cuentan como un solo pronóstico guardado. La app calcula tus compras con la más fina disponible. Un administrador puede cambiarlo en **Mi cuenta**, en **Cada cuánto se calculan tus compras**; ese cambio afecta las cantidades sugeridas y las alertas de toda la empresa.",
      ],
      tip: "Si unos productos se reportan por día y otros por mes, separa el archivo o usa el detalle más grueso para todos. Mezclados, el producto mensual se lee como si vendiera todos los días y su compra sale muy baja.",
    },
    {
      title: "Plazo, país y velocidad",
      body: [
        "En **Opciones** eliges el plazo, es decir, hasta dónde mira el pronóstico (también se llama horizonte): **4 semanas**, **8 semanas**, **6 meses** u **Otro plazo**, hasta 365 días. Cada detalle tiene su alcance: el diario llega a 90 días, el semanal a 26 semanas y el mensual a 12 meses. Si pides más, la pantalla te dice hasta dónde llegará.",
        "Como guía, planifica hasta un tercio de tu historial. Si pasas de ahí, la app no salta el paso de columnas y te muestra un aviso; puedes seguir. Por otro lado, si configuraste el tiempo de entrega o la frecuencia de pedido de un proveedor, la app alarga el plazo cuando hace falta: suma los dos, agrega un 15 % de margen y lo dice en pantalla. Nunca lo acorta.",
        "El país sirve para los feriados. La velocidad decide cuántos modelos compiten: un modelo es una forma de calcular el pronóstico, y en cada producto gana el que más acierta en pruebas con tus ventas pasadas. **Rápido** usa 3, **Equilibrado** 5 y **Más preciso** 6. El colchón de seguridad se mide igual en las tres.",
      ],
      tip: "Con un catálogo grande, empieza con **Rápido** para revisar que los datos estén bien. Cuando confíes en el archivo, repite con **Equilibrado**.",
    },
    {
      title: "Mientras entrena",
      body: [
        "La pantalla **El sistema está aprendiendo** muestra el avance en tres etapas: **Leer y revisar tus ventas**, **Entrenar los modelos de pronóstico** y **Calcular qué y cuánto pedir**. Puede tomar algunos minutos. No tienes que quedarte mirando: el entrenamiento sigue en el servidor, y arriba verás **Entrenando** con el porcentaje mientras usas otras pantallas.",
        "Si tu empresa todavía no tiene stock, la misma pantalla ofrece **Mientras entrena: sube tu inventario**. Sin stock el pronóstico sale, pero la app no puede decirte cuánto pedir.",
        "Si te quedas en la pantalla, al terminar se abre **Pronósticos** con el resultado. Ese pronóstico pasa a ser el que usa toda la app. Si el cálculo falla, la pantalla dice por qué y **Intentar de nuevo** reutiliza el archivo que ya subiste. Si la app saltó el paso de columnas porque las reconoció, **Cambiar columnas** te permite volver.",
      ],
      warn: "Cada entrenamiento gasta uno del día: 1 en Free, 10 en Pro y 40 en Max; en una cuenta de prueba, 1. Los datos de ejemplo también gastan uno.",
    },
    {
      title: "Mantenerlo al día y cuidar el cupo",
      body: [
        "Cuando tengas ventas nuevas, entra a **Fuentes de datos**, abre tu archivo y usa **Actualizar archivo**. **Agregar ventas** suma los días nuevos, actualiza un día que ya estaba y no borra nada. **Reemplazar todo** es para un archivo corregido con todo el historial; el archivo anterior se guarda aparte.",
        "Después, en **Pronósticos** aparece **Actualizar con las ventas nuevas**: hace un pronóstico nuevo con los modelos que ya aprendieron, sin reentrenar y sin gastar un entrenamiento del día. Si las ventas nuevas llegan demasiado lejos de donde terminó el entrenamiento, o si cambió el ritmo de las fechas, hará falta entrenar de nuevo. También puedes programarlo: **Configuración**, **Automatización**, **Tareas programadas** (solo administradores). Si no hay ventas nuevas, la corrida no entrena y queda anotado.",
        "Los pronósticos guardados tienen un tope por plan: 3 en Free, 20 en Pro, 100 en Max y 2 en una cuenta de prueba. Cuentan los activos, también los que quedaron a medio configurar, y un pronóstico hecho con **Actualizar con las ventas nuevas** cuenta aparte. Para liberar cupo, abre **Historial** y usa **Archivar**: no se borra nada y puedes **Restaurar** cuando quieras. Un pronóstico archivado hay que restaurarlo antes de volver a entrenarlo. Las tareas programadas archivan solas sus corridas anteriores.",
      ],
      tip: "Si una corrida tiene vista diaria y semanal, archiva las dos: el cupo se libera cuando ninguna de sus vistas queda activa.",
    },
  ],
  examples: [
    {
      title: "Qué vistas salen de cada archivo",
      situation: "Cuatro empresas suben archivos distintos con **Auto (recomendado)**. La regla: el detalle propio del archivo siempre sale; uno más grueso sale si el historial tiene al menos 20 de sus períodos.",
      table: {
        head: ["Archivo", "Semanas aprox.", "Meses", "Vistas que salen"],
        rows: [
          ["Diario, 90 días (ene a mar)", "13", "3", "Diaria"],
          ["Diario, 15 meses (datos de ejemplo)", "65", "15", "Diaria y semanal"],
          ["Semanal, 120 semanas", "120", "28", "Semanal y mensual"],
          ["Mensual, 24 meses", "no aplica", "24", "Mensual"],
        ],
      },
      steps: [
        "90 días son unas 13 semanas: menos de 20, así que no hay vista semanal. Tampoco mensual.",
        "15 meses son unas 65 semanas: pasa de 20, hay vista semanal. 15 meses es menos de 20, no hay mensual.",
        "El archivo semanal no puede dar vista diaria. 120 semanas son unos 28 meses: pasa de 20, hay mensual.",
        "El archivo mensual solo puede dar mensual.",
      ],
      result: "Cada empresa gasta un solo pronóstico guardado, aunque a la segunda y a la tercera les salgan dos vistas.",
    },
    {
      title: "El plazo en pasos de cada detalle",
      situation: "El plazo se elige en días y la app lo convierte a pasos: días entre 1, 7 o 30, redondeado hacia arriba. Mínimo 2 pasos; máximo 90 días, 26 semanas o 12 meses.",
      table: {
        head: ["Eliges", "Días", "Diario", "Semanal", "Mensual"],
        rows: [
          ["4 semanas", "28", "28", "4", "2"],
          ["8 semanas", "56", "56", "8", "2"],
          ["6 meses", "180", "90", "26", "6"],
        ],
      },
      steps: [
        "4 semanas en mensual: 28 entre 30 es menos de 1, se redondea a 1 y el mínimo lo sube a 2.",
        "8 semanas en mensual: 56 entre 30 es 1,87, se redondea a 2.",
        "6 meses en diario: 180 pasa del máximo, se queda en 90 días.",
        "6 meses en semanal: 180 entre 7 es 25,7, se redondea a 26, justo el máximo.",
      ],
      result: "Si necesitas mirar 6 meses, el detalle diario no llega: usa semanal o mensual. La pantalla te lo avisa al elegir.",
    },
    {
      title: "Tres formas de tratar una devolución",
      situation: "Un producto tiene estas filas: lunes vendió 12 y le devolvieron 2; martes solo hubo una devolución de 4; miércoles vendió 9. Las filas del mismo día se suman.",
      table: {
        head: ["Opción", "Lunes", "Martes", "Miércoles", "Total"],
        rows: [
          ["Restar del mismo día (recomendado)", "10", "0", "9", "19"],
          ["Leer los negativos como 0", "12", "0", "9", "21"],
          ["Eliminar las filas negativas", "12", "sin fila", "9", "21"],
        ],
      },
      steps: [
        "Restar: lunes 12 menos 2 son 10. Martes 0 menos 4 daría un negativo, queda en 0. Total 10 + 0 + 9 = 19.",
        "Leer como 0: la devolución del lunes no cuenta, quedan 12. Total 12 + 0 + 9 = 21.",
        "Eliminar: lunes 12, el martes desaparece del historial, miércoles 9. Total 21 y una fecha menos.",
      ],
      result: "Restar es lo más cercano a lo que de verdad se consumió. Las otras dos dejan la demanda 2 unidades por encima en solo tres días.",
    },
    {
      title: "Tres sucursales el mismo día",
      situation: "El 5 de junio un producto vendió 10 en Centro, 4 en Norte y 2 en Sur. El archivo trae una fila por sucursal.",
      steps: [
        "Con la columna elegida en **Tienda**: la app entiende tres sucursales y suma 10 + 4 + 2 = 16.",
        "Sin **Tienda**, eligiendo sumar las filas del mismo día: también 16.",
        "Sin **Tienda**, eligiendo quedarse con la última fila: solo queda la de Sur, 2.",
        "La diferencia: 16 menos 2 son 14 unidades que desaparecen ese día.",
      ],
      result: "Con varias sucursales, marca **Tienda**. Quedarse con la última fila borraría 14 de las 16 unidades vendidas.",
    },
  ],
  cases: [
    {
      title: "La panadería que anota las devoluciones",
      business: "Panadería con reparto a 30 tiendas de barrio, 45 productos, plan Free",
      situation: "Su sistema exporta ventas por día y, al día siguiente, las devoluciones de pan como cantidades negativas. Tiene 8 meses de historia y compra harina cada semana.",
      steps: [
        "En **Mis ventas** arrastra el archivo. La app muestra que hay cantidades negativas en **Tienes que decidir algo antes de seguir**.",
        "Como su sistema anota la devolución con la fecha del día siguiente, cambia el reporte para que salga con la fecha de la venta y lo exporta otra vez.",
        "Con el archivo corregido elige restar las devoluciones de las ventas del mismo día.",
        "En **Opciones** deja **4 semanas** y **Auto (recomendado)**, y elige su país para los feriados.",
        "Pulsa **Esto se ve bien, continuar →** y, mientras entrena, sube su stock.",
      ],
      outcome: "La demanda que ve la app es el pan que de verdad se consumió. Con 8 meses diarios le salen las vistas diaria y semanal, y gasta uno de sus 3 pronósticos guardados.",
    },
    {
      title: "Repuestos que llegan por barco",
      business: "Importadora de repuestos, 900 productos, plan Pro",
      situation: "Su proveedor principal tarda 75 días y le piden una vez al mes. El comprador había elegido 8 semanas y no entendía por qué la app hablaba de más días.",
      steps: [
        "En la ficha del proveedor tiene **Tiempo de entrega (días)** en 75 y **Frecuencia de pedido (días)** en 30.",
        "En **Opciones** deja 8 semanas, que son 56 días. La pantalla avisa que ampliará el horizonte: 75 + 30 son 105 días y, con el margen, 121.",
        "Elige **Semanal** porque tiene 3 años de historia y le interesa la tendencia más que el día a día.",
        "La app entrena 18 semanas, que cubren los 121 días.",
      ],
      outcome: "El pedido de hoy se calcula con un pronóstico que llega hasta que pueda llegar el siguiente barco, y no con 56 días que se quedaban cortos a mitad de camino.",
    },
    {
      title: "Cuatro tiendas de ropa, un solo archivo",
      business: "Cadena de ropa con 4 tiendas y compras centralizadas, 700 productos, plan Pro",
      situation: "El archivo trae una fila por tienda, producto y día. En la primera carga la app preguntó por filas repetidas y alguien eligió quedarse con la última.",
      steps: [
        "El comprador ve en **Pronósticos** que una camiseta que vende unas 16 al día aparece con 3.",
        "En **Mis ventas** abre **Usar un archivo ya subido**, elige el archivo y pulsa **Usar**.",
        "Pulsa **Ver todas las columnas (avanzado)** y elige la columna de sucursal en **Tienda**. La pregunta de filas repetidas desaparece.",
        "Vuelve a entrenar y archiva en **Historial** el pronóstico equivocado.",
      ],
      outcome: "Cada producto tiene el total de las cuatro tiendas y el pronóstico malo deja de ocupar cupo, sin borrarse.",
    },
    {
      title: "La papelería con meses en columnas",
      business: "Papelería mayorista, 80 productos, plan Free",
      situation: "Su sistema solo entrega un cuadro mensual: los productos en filas y los meses en columnas, sin el año. Tiene 34 meses.",
      steps: [
        "Sube el Excel tal cual. La app reconoce que cada columna es un mes y pregunta de qué año son.",
        "Responde la pregunta y revisa en **Esto hicimos por ti** que las columnas pasaron a filas.",
        "Deja **Auto (recomendado)**: sus datos son mensuales, así que sale la vista mensual.",
        "En **Otro plazo** elige 6 meses, menos de un tercio de los 34 que tiene.",
      ],
      outcome: "Obtiene un pronóstico mensual sin rehacer el cuadro a mano. Para temporada escolar le alcanza; si algún día quiere ver semanas, necesita exportar ventas por fecha.",
    },
    {
      title: "El mayorista que corre solo cada mañana",
      business: "Mayorista de abarrotes, 640 productos, plan Pro",
      situation: "Su sistema exporta el acumulado del mes y en febrero se perdieron 34 días de datos por un cambio de servidor. Además, nadie se acuerda de actualizar el pronóstico.",
      steps: [
        "Al cargar, la app dice que las cantidades parecen un acumulado. Elige convertir a venta por período.",
        "También avisa del tramo sin ninguna venta. Como la empresa sí vendió y los datos se perdieron, deja el hueco tal como está en vez de rellenar con 0.",
        "Con el pronóstico terminado, el administrador abre **Configuración**, **Automatización**, **Tareas programadas**, elige la frecuencia y marca **Modo rápido para cada día**.",
        "Pulsa **Guardar programación**. Cada mañana su archivo se toma de la carpeta conectada y, si hay ventas nuevas, el pronóstico avanza.",
      ],
      outcome: "El modelo no aprende una caída que nunca ocurrió y el pronóstico se mueve solo. Los días sin datos nuevos quedan en **Últimas corridas programadas** con su motivo.",
    },
  ],
  mistakes: [
    { wrong: "Elegir el número de factura como producto. Cada producto tendría una sola venta y no hay nada que aprender.", instead: "Elige la columna que se repite en muchas filas: el código o el nombre del artículo." },
    { wrong: "Usar la columna de ventas en dinero como cantidad. La app pediría miles de unidades.", instead: "Elige la columna de unidades. Si el archivo solo trae dinero, vuelve a exportarlo con unidades." },
    { wrong: "Rellenar con 0 un mes que faltó exportar. El modelo aprende que el catálogo entero se desplomó.", instead: "Consigue los datos que faltan. Si no existen, deja el hueco tal como está." },
    { wrong: "Subir solo el último mes con **Reemplazar todo**. El historial queda reducido a ese mes.", instead: "Para días nuevos usa **Agregar ventas**. **Reemplazar todo** es solo para el historial completo." },
    { wrong: "Planificar 6 meses con 5 meses de historia. Los números se ven exactos, pero no son confiables.", instead: "Planifica hasta un tercio de lo que tienes: con 5 meses, unas 7 semanas." },
    { wrong: "Elegir una opción al azar para quitar la pregunta de fechas o de filas repetidas.", instead: "Abre el archivo y mira tres filas reales. Cada opción dice qué pasa si te equivocas." },
  ],
  tryIt: [
    {
      task: "En **Mis ventas**, pulsa **Descargar plantilla CSV**. Abre el archivo, cambia las dos primeras cantidades por N/D, guárdalo y súbelo.",
      check: "Aparece **No pudimos usar este archivo** con el grupo **Cantidades no numéricas**, que nombra las filas 2 y 3. El archivo no se subió.",
    },
    {
      task: "En **Mis ventas**, abre **Opciones**, elige **Diario** y luego **6 meses**. Después cambia a **Semanal**.",
      check: "Con Diario aparece el aviso de que ese detalle llega hasta 3 meses. Con Semanal el aviso desaparece.",
    },
    {
      task: "Con los datos de ejemplo ya cargados, abre **Usar un archivo ya subido**, deja **6 meses** en Opciones y pulsa **Usar** en demo_ventas.csv. No continúes.",
      check: "La app se queda en **Confirma columnas** y avisa que con 456 días de historial recomienda planificar hasta 152 días (456 entre 3).",
    },
    {
      task: "Abre **Historial**. Busca la carga sin terminar del ejercicio anterior, pulsa **Archivar** y luego, en **Mostrar**, elige **Archivadas**.",
      check: "La carga aparece en la lista de archivadas con el botón **Restaurar**. No se borró y ya no ocupa cupo.",
    },
    {
      task: "Con un usuario administrador, abre **Automatización**, **Tareas programadas**, y marca y desmarca **Modo rápido para cada día** sin guardar.",
      check: "En **Qué pasa en cada ejecución, en este orden** cambia el tercer paso: entrenar un pronóstico nuevo o avanzar con los modelos ya entrenados.",
    },
  ],
  faq: [
    { q: "¿Puedo cerrar la pestaña mientras entrena?", a: "Sí. El entrenamiento corre en el servidor. Si vuelves a **Mis ventas** mientras sigue, verás el avance real. Lo único que no conviene cerrar es la pestaña mientras el archivo todavía se está subiendo." },
    { q: "¿Necesito cargar precios y stock para pronosticar?", a: "No. Con fecha, producto y cantidad alcanza. Para que la app sugiera cuánto comprar sí hace falta el stock, y para ver dinero hacen falta el costo o el precio." },
    { q: "¿Los datos de ejemplo cambian mi inventario?", a: "Cargan ventas ficticias de 14 productos y stock de esos 14, pero solo para los códigos que todavía no tienes. No pisan tu stock. Sí gastan un entrenamiento del día y ocupan un pronóstico guardado." },
    { q: "¿Por qué en Historial aparecen dos filas del mismo entrenamiento?", a: "Son sus vistas, por ejemplo la diaria y la semanal. Para el tope del plan cuentan como un solo pronóstico guardado." },
    { q: "¿Qué pasa con un producto nuevo con pocas ventas?", a: "Si tiene menos de 20 períodos recibe un pronóstico más simple y la pantalla lo dice. Mejora solo a medida que acumula ventas." },
    { q: "¿Archivar un pronóstico borra sus resultados?", a: "No. Sale de la lista de activos y deja de contar para el tope, pero sus resultados quedan guardados. Para entrenarlo de nuevo, primero se restaura." },
  ],
  questions: [
    {
      q: "Tu archivo trae devoluciones como cantidades negativas, con la misma fecha de la venta. ¿Qué eliges cuando la app pregunta?",
      options: [
        "Restarlas de las ventas del mismo día y producto",
        "Leer toda cantidad negativa como 0",
        "Eliminar las filas con cantidad negativa",
        "Cambiar el signo para que sumen a las ventas",
      ],
      why: "Restarlas deja la demanda neta de cada día. Leerlas como 0 o eliminarlas deja la demanda por encima de lo que de verdad se consumió, y entonces compras de más.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "La app dice que hay varias filas del mismo producto en el mismo día. Revisas y cada fila es una venta distinta de una sola tienda. ¿Qué eliges?",
      options: [
        "Sumar las filas del mismo día y producto",
        "Quedarse solo con la última fila del día",
        "Borrar el producto del archivo",
        "Marcar la cantidad como si fuera dinero",
      ],
      why: "Si cada fila es una venta, el día vale la suma: 4 + 3 + 3 son 10. Con la última fila quedarían 3 y pedirías menos de un tercio de lo necesario.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "Tu archivo es semanal y en Opciones pediste detalle Diario. ¿Qué pasa al entrenar?",
      options: [
        "Entrena el semanal, y el mensual si alcanza el historial, porque el diario no existe en los datos",
        "Divide cada semana entre 7 y entrena diario",
        "El entrenamiento falla y pierdes uno del día",
        "La app pide que subas el archivo en otro formato",
      ],
      why: "Un detalle más fino que el de tus datos no se puede inventar. La app no falla: vuelve a lo que sí se puede entrenar, igual que en Auto.",
      more: "/docs/conceptos/granularidad",
    },
    {
      q: "Estás en Free y la app dice que llegaste al máximo de 3 pronósticos activos. ¿Cómo sigues sin perder nada?",
      options: [
        "Archivas en Historial uno que ya no uses, con todas sus vistas, y vuelves a intentar",
        "Borras el archivo de ventas más viejo en Fuentes de datos",
        "Esperas a mañana, porque el tope se reinicia cada día",
        "Creas otro usuario, porque cada uno tiene su propio tope",
      ],
      why: "El tope cuenta los pronósticos activos de la empresa. Archivar libera el cupo y conserva los resultados. El tope que se reinicia cada día es el de entrenamientos, no este.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "Es 1 de julio y tu sistema exporta un archivo con las ventas de junio solamente. ¿Cómo las incorporas?",
      options: [
        "Actualizar archivo con Agregar ventas, y luego Actualizar con las ventas nuevas",
        "Actualizar archivo con Reemplazar todo, y luego entrenar",
        "Subirlo como archivo nuevo y entrenar con un solo mes",
        "Repetir una carga anterior, que busca junio por su cuenta",
      ],
      why: "Agregar ventas suma los días nuevos sin borrar lo anterior. Reemplazar todo dejaría solo junio. Después, el pronóstico avanza con los modelos ya entrenados.",
      more: "/docs/tutorial-datos-y-analisis/archivos",
    },
    {
      q: "Elegiste 8 semanas y la pantalla avisa que ampliará el horizonte por un proveedor que tarda 60 días y al que le pides cada 30. ¿Por qué?",
      options: [
        "Porque 60 + 30 son 90 días y, con un 15 % de margen, 8 semanas no alcanzan",
        "Porque 8 semanas es menos del mínimo que permite tu plan",
        "Porque el detalle diario siempre llega a 90 días",
        "Porque el historial es muy corto para 8 semanas",
      ],
      why: "El pedido de hoy debe durar hasta que llegue el siguiente: 90 días más el margen, 104 días. La app alarga el plazo cuando hace falta y nunca lo acorta.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
