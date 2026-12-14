import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Leer la pantalla de un producto y contestar tres preguntas: cuánto se va a vender, hasta cuándo alcanza el stock y qué pedir.",
    "Calcular a mano el error ponderado (WAPE) y el sesgo, y explicar por qué el ganador se elige por costo.",
    "Decidir cuánto confiar en un pronóstico usando el rango, la confianza, las referencias y la comparación con las ventas reales.",
    "Elegir la herramienta correcta para corregirlo: ajuste a mano, evento, periodo excluido, compromiso de cliente o analogía.",
    "Usar Escenarios, la prueba histórica, el Historial, el Plan de demanda, el Consenso e Impacto sabiendo qué cambia tus compras y qué no.",
  ],
  sections: [
    {
      title: "Qué ves al abrir un producto",
      body: [
        "En **Pronósticos**, la **Vista comprador** contesta tres preguntas en tres tarjetas. **Qué se espera vender** suma los próximos 4 periodos del pronóstico (un periodo es un día, una semana o un mes). **Hasta cuándo alcanza tu stock** da la fecha en que se acaba y cuántos días quedarías sin producto si el proveedor tarda más que eso. **Qué pedir** repite la cantidad sugerida y dice cuánto ya viene en camino.",
        "El gráfico muestra las **Ventas reales**, la línea **Hoy**, la línea **Probable** (lo que se espera vender) y el rango de **Bajo** a **Alto**. También marca el día en que se agota el stock y el plazo del proveedor. Los botones **D**, **W**, **M**, **Q** y **Y** (día, semana, mes, trimestre y año) cambian solo cómo se ve el gráfico. La unidad con la que se calculan tus compras la decide un administrador en **Mi cuenta**, en **Cada cuánto se calculan tus compras**.",
        "Debajo del gráfico hay una línea de confianza: **Confianza alta** si el error medido es de 25 % o menos, **Confianza media** hasta 50 % y **Confianza baja** por encima. Si la calidad de la historia es peor que el error, manda la peor de las dos. Al lado lees **Suele acertar ±N unidades** por día, semana o mes, y el error promedio.",
      ],
      tip: "Ordena la lista por **Impacto** cuando tengas poco tiempo: pone primero los productos donde la cantidad a pedir por su costo mueve más dinero. **Precisión** ordena por cuánto acierta el modelo.",
    },
    {
      title: "Cómo se mide el acierto",
      body: [
        "Para medir un modelo, StockAI lo entrena con la historia hasta una fecha y lo compara con lo que se vendió después, que el modelo no vio. Lo repite en varios cortes seguidos. El error que muestra es el **WAPE** (error ponderado): se suman todas las diferencias entre lo pronosticado y lo vendido, sin importar hacia qué lado, y se dividen entre el total vendido. La precisión es 100 % menos ese error. Si un producto dice **Acierta 88%**, su error fue de 12 %.",
        "El **sesgo** dice hacia qué lado se equivoca. Es el total pronosticado menos el total vendido, dividido entre el total vendido. Positivo: el pronóstico se pasó y arriesgas sobrestock. Negativo: se quedó corto y arriesgas quedarte sin producto. Un pronóstico puede tener poco error y mucho sesgo, y entonces el problema se repite siempre para el mismo lado.",
        "**Confiabilidad** (Alta, Media o Baja) es otra cosa: mide qué tan sólida es la historia. Un producto con poca historia, huecos o muchos ceros puede tener buena precisión por suerte.",
      ],
      tip: "El WAPE pesa más a los productos que más venden. El **Error promedio (MAPE)** pesa igual a un producto de 5 unidades que a uno de 5.000, por eso puede verse mucho peor sin que a tu dinero le pase nada.",
    },
    {
      title: "Qué modelo se usó y contra qué compite",
      body: [
        "Un modelo es una forma de calcular el pronóstico. StockAI hace competir varios por producto y elige el de menor **Costo**: cada unidad que faltó cuenta como tres, cada unidad que sobró cuenta como una. Si dos modelos quedan a menos de 10 % de distancia, esa ventaja se considera ruido y decide cuál lo hizo mejor en el resto de tu catálogo. En la **Vista técnica**, la pestaña **Métricas** lista todos con su error, su sesgo y su costo.",
        "Ahí también están las referencias: **Referencia (último valor)**, **Referencia (temporada)** y **Referencia (promedio)**. Son lo que pasaría sin pronosticar, por ejemplo repetir lo último que se vendió. Sirven de vara y nunca ganan. El **Modelo combinado** mezcla a los demás y se muestra para comparar; ninguna compra sale de él.",
        "Si el aviso **Productos donde ningún modelo le ganó a \"repetir lo último\"** nombra un producto, su historia todavía no tiene un patrón aprovechable. Igual recibe una sugerencia, pero revísala con tu criterio. Un producto con menos de 20 periodos de historia no entra a la competencia y queda fuera del pronóstico.",
      ],
      warn: "Las referencias se calculan con la misma historia. Que un modelo le gane a una referencia no significa que sea exacto: significa que es mejor que no pronosticar.",
    },
    {
      title: "El rango: cuánta duda hay",
      body: [
        "El rango sale de los errores que el pronóstico cometió al probarlo sobre tu propia historia. En la **Vista técnica** se dibuja en tres anillos: el **Rango amplio** cubre del percentil 5 al 95, el **Rango probable** del 10 al 90 y la **Zona central** del 25 al 75. Un percentil es un punto de corte: el percentil 90 es el valor que la venta no supera en 90 de cada 100 casos.",
        "Un rango ancho no es un error de la pantalla. Es un producto difícil de anticipar, y por eso necesita más colchón. El mismo cálculo de errores alimenta el stock de seguridad, así que un rango que se angosta con más historia también termina pidiendo menos colchón.",
      ],
      tip: "Si dos productos venden lo mismo pero uno tiene el rango el doble de ancho, no los trates igual: el segundo necesita más stock para dar la misma seguridad.",
    },
    {
      title: "Comparar con lo que de verdad se vendió",
      body: [
        "**Pronóstico vs. realidad** toma una corrida (un cálculo terminado) y busca, entre tus archivos, ventas reales de las fechas que pronosticó. El veredicto sale del WAPE: hasta 20 % **están acertando**; entre 20 % y 40 % **sirven, pero con margen**; por encima de 40 % **no están acertando**. Con menos de 5 puntos comparados no emite juicio. Si el sesgo pasa de 10 % hacia un lado, lo dice: **Tienden a pasarse** o **Tienden a quedarse cortos**.",
        "La tarjeta **Seguimiento automático** compara el error real con el que tuvo al entrenar. Avisa que el pronóstico rinde peor cuando se cumplen tres cosas: el error creció 25 % o más (de 20 % a 25 %, por ejemplo), la diferencia es de al menos 5 puntos porcentuales y se pudieron comparar al menos 10 fechas de producto. Es un aviso: nada se reentrena solo.",
        "Si todavía no tienes ventas posteriores, haz una **prueba histórica**. Oculta los últimos periodos de tus datos, pronostica con lo anterior y compara. La prueba nunca se usa para planificar compras. Cuenta como un pronóstico guardado en el límite de tu plan, pero no como entrenamiento del día.",
      ],
      steps: [
        "Abre **Pronóstico vs. realidad** y elige la **Corrida**.",
        "Baja hasta **Prueba histórica: comparar sin esperar al futuro**.",
        "En **Ocultar los últimos** deja el valor que viene (28 días, 4 semanas o 3 meses, según la corrida) o escribe otro número entero.",
        "Pulsa **Hacer la prueba**. Solo analistas y administradores ven ese botón.",
        "Sigue el avance en **Historial**. Cuando termine, elígela en **Corrida** y lee el veredicto.",
      ],
      tip: "La pestaña **Decisiones de compra** mira otra cosa: por cada orden que llegó completa, si el stock aguantó hasta la llegada, con cuántas semanas de cobertura aterrizó y si el proveedor llegó en el plazo planificado, con 2 días de gracia.",
    },
    {
      title: "Ajustar el pronóstico a mano",
      body: [
        "Cuando sabes algo que la historia no sabe, ajusta el producto. Se hace en **Inventario**, al abrir una fila (**Ver el cálculo**), en **Ajustes al pronóstico**. Puedes cambiar un porcentaje o sumar unidades en un periodo. Lo hacen analistas y administradores, con motivo obligatorio. El cambio no puede bajar de -100 % ni pasar de +1.000 %, y un ajuste cubre como mucho 400 días.",
        "El ajuste llega al pedido solo en los días que cubre, dentro de todo el periodo que el pedido tiene que cubrir (tiempo de entrega más frecuencia de pedido). Un +30 % durante 6 días suma 30 % de lo que se vende en esos 6 días, no 30 % de todo el periodo. El desglose nombra quién ajustó, cuánto y por qué. Un ajuste nuevo sobre las mismas fechas reemplaza al anterior, y un 0 borra el efecto sin borrar el registro.",
        "Cuando llegan las ventas, la tarjeta **Valor de tus ajustes al pronóstico** compara el pronóstico ajustado con el que el modelo hizo solo, sobre las mismas ventas. Una mejora de más de 2 % dice que tus ajustes ayudaron; un empeoramiento de más de 2 %, que estorbaron. Con menos de 5 puntos no opina.",
      ],
      steps: [
        "En **Inventario**, abre la fila del producto y baja hasta **Ajustes al pronóstico**.",
        "Pulsa **Ajustar pronóstico** y elige **Porcentaje** o **Unidades en el periodo**.",
        "Escribe el cambio, **Desde**, **Hasta** y el **Motivo**. Si eliges Otro, el detalle es obligatorio.",
        "Pulsa **Guardar ajuste** y mira cómo cambia la cantidad a pedir.",
      ],
      warn: "El ajuste por unidades necesita que el pronóstico tenga venta en esas fechas, porque las unidades se convierten en un porcentaje de ella. Si no la tiene, usa un porcentaje.",
    },
    {
      title: "Eventos, periodos atípicos, pedidos anunciados y productos nuevos",
      body: [
        "Un **evento** (Semana Santa, Black Friday) sube la demanda de todos los productos, o de una categoría, familia o producto con **Ajustar por producto**. Se registra en **Inventario**, en **Eventos y temporadas**, con un multiplicador de ×1.2 a ×3.0. También cuenta solo en los días que cubre dentro del periodo que el pedido tiene que cubrir (tiempo de entrega más frecuencia de pedido), aunque caiga después de que llegue el pedido. La pestaña **Calendario LatAm** trae fechas conocidas por país, y sus multiplicadores son una estimación de partida.",
        "Un **periodo atípico** es lo contrario: algo que pasó y no se va a repetir, como un pedido único enorme. Se excluye en **Pronósticos**, debajo del gráfico, y se reemplaza por el valor típico de sus vecinos en el próximo entrenamiento. Un **compromiso** es un pedido futuro que un cliente ya anunció: en **Análisis**, **Demanda comprometida**, cuenta la cantidad por su probabilidad si la entrega cae dentro de lo que tu pedido tiene que cubrir.",
        "Un producto **nuevo** no tiene historia. Con **Pronóstico por analogía** dices a qué productos se parecerá (hasta 5) y con qué factor (de 0,1 a 10). Su rango es 1,5 veces más ancho que el de esos productos, y el modelo propio lo reemplaza en cuanto hay uno. Un producto de venta **intermitente** (40 % o más de los periodos en cero) tiene modelos propios para ese caso. Si el **Panel de compras** advierte que su colchón no puede garantizar el nivel elegido, revisa la cantidad antes de aprobar.",
      ],
      tip: "Pregunta de control: si lo que sabes es del futuro, usa ajuste, evento o compromiso. Si es del pasado y no se repetirá, excluye el periodo. Si no hay pasado, usa analogía.",
    },
    {
      title: "Escenarios, Historial, Plan de demanda, Consenso e Impacto",
      body: [
        "**Escenarios** simula reglas (cambio de demanda, promoción, atraso de proveedor, inventario de seguridad) y compara el plan actual con el simulado en dinero y unidades. No cambia nada. **Historial** guarda todas las corridas: archivar las saca de la planificación y restaurarlas las devuelve. Una corrida con sus vistas diaria, semanal y mensual cuenta como un solo pronóstico guardado, y una archivada tiene que restaurarse antes de volver a entrenarla.",
        "**Plan de demanda** congela una versión (pronóstico más ajustes más compromisos) para que alguien la apruebe. Es un registro y una medición: no cambia las compras. Aparece en el menú cuando ya hay una versión guardada; antes se abre con el buscador (Ctrl+K). El **Consenso** sí llega a las compras: cada área (Ventas, Finanzas, Operaciones) propone su ajuste, una regla los une y un aprobador publica el resultado. En las fechas que cubre, reemplaza al ajuste manual.",
        "**Impacto** cuenta lo que hiciste: órdenes generadas, líneas urgentes pedidas, valor de compras y **tasa de adopción** (de las recomendaciones que decidiste, cuántas seguiste). La tarjeta **¿Y si hubieras comprado con StockAI?** repite tu historia con la regla de compra de StockAI y con una regla simple (pedir cada mes lo del mes anterior). Es una simulación y lo dice.",
      ],
      warn: "**Actualizar con las ventas nuevas** crea un pronóstico nuevo con los mismos modelos y deja el anterior intacto. Ese pronóstico nuevo también ocupa un lugar en el límite de pronósticos guardados.",
    },
  ],
  examples: [
    {
      title: "WAPE y sesgo de cinco semanas",
      situation: "Un producto tuvo cinco semanas pronosticadas y ya se conocen las ventas. ¿Qué veredicto muestra Pronóstico vs. realidad?",
      table: {
        head: ["Semana", "Pronosticado", "Vendido", "Diferencia (sin signo)"],
        rows: [
          ["1", "120", "110", "10"],
          ["2", "130", "100", "30"],
          ["3", "100", "100", "0"],
          ["4", "130", "120", "10"],
          ["5", "90", "70", "20"],
          ["Total", "570", "500", "70"],
        ],
      },
      steps: [
        "WAPE: 70 ÷ 500 = 0,14, es decir 14 %.",
        "Precisión: 100 % - 14 % = 86 %.",
        "Sesgo: (570 - 500) ÷ 500 = +0,14, es decir +14 %.",
        "Hay 5 puntos comparados, justo los que hacen falta para emitir un veredicto.",
      ],
      result: "El veredicto es que los pronósticos están acertando (14 % es menos que 20 %), pero la dirección dice que tienden a pasarse (14 % es más que 10 %). Acierta en tamaño y se equivoca siempre para arriba: ojo con el sobrestock.",
    },
    {
      title: "Por qué gana el modelo con más error",
      situation: "En cuatro días se vendieron 50 unidades cada día. El modelo A dijo 45 todos los días y el modelo B dijo 57. El costo cuenta 3 por cada unidad que faltó y 1 por cada una que sobró.",
      table: {
        head: ["Modelo", "Diferencia por día", "Error (WAPE)", "Costo por día"],
        rows: [
          ["A (45)", "5 de menos", "5 ÷ 50 = 10 %", "3 × 5 = 15"],
          ["B (57)", "7 de más", "7 ÷ 50 = 14 %", "1 × 7 = 7"],
        ],
      },
      steps: [
        "Por error, A es mejor: 10 % contra 14 %.",
        "Por costo, B es mejor: 7 contra 15.",
        "La distancia es mucho mayor que 10 %, así que no es un empate técnico.",
      ],
      result: "Gana B. Con A te faltan 5 unidades cada día, que son ventas perdidas. Con B te sobran 7, que se venden después.",
    },
    {
      title: "Cuánto mueve un ajuste de +30 % por seis días",
      situation: "Un producto vende 40 por día según el pronóstico. El proveedor tarda 15 días, no hay frecuencia de pedido declarada (la app supone 7 días, así que se cubren 22) y el stock de seguridad es 90. Tienes 500 y no viene nada en camino. Ajustas +30 % para los próximos 6 días por una promoción.",
      steps: [
        "Los 6 días de promoción caen dentro de los 22 que cubre el pedido (15 de entrega y 7 de frecuencia).",
        "Unidades de más en esos días: 40 × 0,30 × 6 = 72.",
        "Demanda sobre los 22 días: 40 × 22 + 72 = 952.",
        "Punto de reorden antes: 40 × 22 + 90 = 970. Pedido sugerido antes: 970 - 500 = 470.",
        "Punto de reorden con ajuste: 952 + 90 = 1.042. Pedido sugerido con ajuste: 1.042 - 500 = 542.",
        "Comprobación: 542 - 470 = 72.",
      ],
      result: "El ajuste agrega 72 unidades al pedido, exactamente lo que se vende de más en esos 6 días. El ajuste cuenta solo en los días que cubre: los otros 16 días del periodo siguen vendiendo 40.",
    },
    {
      title: "Un producto nuevo por analogía",
      situation: "Lanzas un champú nuevo. Dices que se parecerá a otros dos con factor 0,8. Sus pronósticos semanales son estos:",
      table: {
        head: ["Semana", "Referencia 1", "Referencia 2", "Cálculo", "Producto nuevo"],
        rows: [
          ["1", "40", "60", "(40 × 0,8 + 60 × 0,8) ÷ 2", "40"],
          ["2", "45", "55", "(45 × 0,8 + 55 × 0,8) ÷ 2", "40"],
          ["3", "50", "70", "(50 × 0,8 + 70 × 0,8) ÷ 2", "48"],
        ],
      },
      steps: [
        "Cada referencia se multiplica por el factor y se promedian entre sí.",
        "Semana 1: (32 + 48) ÷ 2 = 40.",
        "El rango es 1,5 veces el de las referencias y nunca baja de un piso: para la semana 1, alrededor de 15 unidades hacia cada lado.",
        "Para que tenga señal y cantidad a pedir, además hace falta su stock registrado.",
      ],
      result: "El producto nuevo se planifica con 40, 40 y 48. Su fila lleva la marca **Por analogía** y confianza baja hasta que tenga un modelo propio.",
    },
  ],
  cases: [
    {
      title: "El pedido de catering que no se repite",
      business: "Panadería con reparto a cafeterías",
      situation: "Un producto vendió 200, 210, 190, 900 y 200 unidades en cinco semanas. Las 900 fueron un pedido único para un evento. El promedio de las cinco es 340, y el pronóstico siguiente salió alto.",
      steps: [
        "Abren **Pronósticos**, eligen el producto y bajan hasta **Periodos atípicos excluidos**.",
        "Pulsan **Excluir un periodo**, ponen las fechas de esa semana y el motivo **Pedido único**.",
        "Pulsan **Excluir del cálculo base**. La línea queda con el nombre de quien lo hizo y dice que se aplica en el próximo entrenamiento.",
        "Vuelven a entrenar desde **Mis ventas** con el archivo del mes.",
      ],
      outcome: "Las semanas normales promedian (200 + 210 + 190 + 200) ÷ 4 = 200. El pronóstico deja de apoyarse en la semana de 900 y la exclusión se puede deshacer si hiciera falta.",
    },
    {
      title: "La temporada escolar ya tiene fecha",
      business: "Papelería, una sola bodega",
      situation: "Los cuadernos venden 30 por día. El proveedor tarda 20 días y la temporada ocupa 8 de esos días, con ventas 2,5 veces más altas.",
      steps: [
        "En **Inventario** abren **Eventos y temporadas** y pulsan **Agregar evento o temporada**.",
        "Escriben el nombre, las fechas y eligen ×2.5 (muy alto) en **Multiplicador de demanda**. Guardan con **Guardar evento**.",
        "Pulsan **Simular** en ese evento para ver qué productos no llegarían y antes de qué fecha pedir.",
        "Abren la fila de los cuadernos y leen que un evento activo afecta el cálculo.",
      ],
      outcome: "Los 8 días de temporada caen dentro de los 27 que cubre el pedido (20 de entrega y 7 de frecuencia, que la app supone). En esos días se vende 30 × 1,5 = 45 más por día: 360 unidades de más, y la demanda sube de 810 a 1.170. La sugerencia sube en 360 unidades sin tocar el pronóstico guardado.",
    },
    {
      title: "Un lanzamiento sin historia",
      business: "Distribuidora de cosmética",
      situation: "Llega una crema nueva. Se parece a dos cremas que venden 12 y 20 por día, pero esperan un 25 % menos. Sin historia, el producto aparece como **Sin datos**.",
      steps: [
        "Cargan el stock de la crema nueva en **Inventario**.",
        "En **Análisis**, **Demanda comprometida**, buscan **Pronóstico por analogía (productos nuevos)** y pulsan **Definir analogía**.",
        "Escriben el código nuevo, los dos códigos de referencia, factor 0,75 y la fecha de lanzamiento. Guardan con **Guardar analogía**.",
        "Abren la fila y leen de dónde sale el número.",
      ],
      outcome: "La demanda queda en (12 × 0,75 + 20 × 0,75) ÷ 2 = 12 por día. El producto pasa a tener señal y cantidad, con la marca **Por analogía**. Cuando tenga modelo propio, la analogía se retira sola y queda en el registro.",
    },
    {
      title: "La flota que compró por adelantado",
      business: "Repuestos para vehículos pesados",
      situation: "Un filtro vende 6 unidades en los 15 días que tarda el proveedor, muchos días en cero. Una empresa de transporte anuncia 40 unidades para dentro de 10 días y la probabilidad de que compre es 75 %. Hay 10 en stock, el colchón es 5, no viene nada en camino y la app supone 7 días de frecuencia de pedido (se cubren 22).",
      steps: [
        "En **Inventario**, **Análisis**, **Demanda comprometida**, pulsan **Agregar compromiso**: producto, fecha, 40 unidades, cliente y 75 %.",
        "Abren la fila del filtro y ven el compromiso nombrado en el desglose.",
        "Si el **Panel de compras** advierte que el producto es intermitente, revisan la cantidad con el vendedor de la cuenta antes de aprobar.",
        "Cuando el cliente recoge, pulsan **Marcar cumplido** en el compromiso.",
      ],
      outcome: "El compromiso suma 40 × 0,75 = 30 unidades. La venta normal en los 22 días es 6 ÷ 15 × 22 = 8,8. La necesidad pasa de 8,8 + 5 - 10 = 3,8 (se piden 4) a 8,8 + 30 + 5 - 10 = 33,8 (se piden 34), y la señal pasa de Pedir pronto a Pedir YA. Sin el compromiso, el pronóstico no tenía cómo saberlo.",
    },
    {
      title: "¿Le creemos o no le creemos?",
      business: "Mayorista de abarrotes, dos compradores",
      situation: "Un comprador desconfía del pronóstico semanal y sigue usando su hoja de cálculo. Todavía no hay ventas posteriores para comparar.",
      steps: [
        "Abren **Pronóstico vs. realidad**, eligen la corrida y pulsan **Hacer la prueba** con 4 semanas ocultas.",
        "Cuando termina, eligen la prueba en **Corrida** y leen el veredicto: 4.400 unidades pronosticadas contra 5.000 vendidas, con 900 de diferencia sumada.",
        "Hacen clic en las primeras filas de **Por producto (los que más fallaron, primero)** y ven que fallan los productos de una línea que creció.",
        "Suben las ventas más recientes, vuelven a entrenar y repiten la prueba.",
      ],
      outcome: "El WAPE es 900 ÷ 5.000 = 18 %: están acertando. El sesgo es (4.400 - 5.000) ÷ 5.000 = -12 %: tienden a quedarse cortos. La conversación pasa de «no le creo» a «revisemos esta línea».",
    },
  ],
  mistakes: [
    {
      wrong: "Leer la línea Probable como si fuera lo que se va a vender exactamente.",
      instead: "Lee la línea junto con el rango. La línea es la venta esperada; el rango dice cuánto se puede apartar.",
    },
    {
      wrong: "Subir +50 % el pronóstico de un producto todo el mes porque hay una promoción de tres días.",
      instead: "Pon en el ajuste solo los tres días. StockAI reparte el efecto por los días que de verdad cubre.",
    },
    {
      wrong: "Registrar el mismo evento y además un ajuste a mano por la misma causa.",
      instead: "Elige uno. Los dos se multiplican entre sí y terminarías contando la promoción dos veces.",
    },
    {
      wrong: "Excluir un pico que se repite todos los años, como diciembre.",
      instead: "Los picos que se repiten son temporada y el modelo los tiene que ver. Excluye solo lo que no volverá a pasar.",
    },
    {
      wrong: "Juzgar el pronóstico con dos semanas de ventas.",
      instead: "Espera a tener más puntos comparados o haz una prueba histórica. Con menos de 5 puntos StockAI tampoco emite juicio.",
    },
    {
      wrong: "Aprobar un Plan de demanda y esperar que cambien las sugerencias de compra.",
      instead: "El Plan de demanda es un registro. Para mover las compras usa ajustes, eventos, compromisos o un Consenso publicado.",
    },
  ],
  tryIt: [
    {
      task: "Con los datos de ejemplo (botón **▶ Probar con datos de ejemplo** en **Mis ventas**), abre **Pronósticos** y elige SKU-001, Aceite de Oliva 1L. Lee las tres tarjetas.",
      check: "La tarjeta **Hasta cuándo alcanza tu stock** habla de un proveedor que tarda 10 días y **Qué pedir** trae una cantidad mayor que cero.",
    },
    {
      task: "Cambia a **Vista técnica**, abre la pestaña **Métricas** y busca las filas que empiezan con «Referencia».",
      check: "Ninguna referencia lleva la etiqueta **MEJOR**, aunque alguna tenga poco error. Los modelos están ordenados por **Costo**.",
    },
    {
      task: "En **Inventario**, abre la fila de SKU-001, anota la cantidad a pedir y guarda un ajuste de +20 % por Promoción, desde hoy y por dos semanas.",
      check: "En **Ajustes al pronóstico** aparece «Ajustado por» con tu nombre, +20% y Promoción, y la cantidad a pedir subió. Guarda otro ajuste con 0 en las mismas fechas y vuelve a la cifra anterior.",
    },
    {
      task: "En **Escenarios**, sin simular nada antes, pulsa el ejemplo **Proveedor 7 días tarde** y luego **Servicio al 99%**.",
      check: "El resultado compara **Plan actual** y **Escenario**. Al volver a **Inventario**, las cantidades siguen iguales que antes: simular no cambió nada.",
    },
    {
      task: "Abre **Pronóstico vs. realidad** con la corrida de ejemplo y pulsa **Hacer la prueba** con el valor que viene puesto. (En una cuenta de prueba hay lugar para ella.)",
      check: "En **Historial** aparece una corrida con la marca **Prueba histórica**. Cuando termina y la eliges en **Corrida**, ves un veredicto con su porcentaje de error.",
    },
  ],
  faq: [
    {
      q: "¿Puedo elegir qué modelo usa un producto para comprar?",
      a: "No. En la **Vista técnica** puedes mirar la curva de otro modelo en el gráfico, pero la compra sale del modelo elegido por costo. Si un número no te convence, corrígelo con un ajuste, que queda registrado y se mide.",
    },
    {
      q: "¿Por qué el punto de reorden de la pestaña Inventario de Pronósticos no coincide con el de Inventario?",
      a: "El de Pronósticos se calculó al entrenar. El de **Inventario** se recalcula con el tiempo de entrega, la frecuencia de pedido, los eventos y los ajustes de hoy. Para comprar, manda Inventario.",
    },
    {
      q: "¿Un ajuste a mano reentrena el modelo?",
      a: "No. El pronóstico guardado queda como está. El ajuste se aplica encima, en la cantidad sugerida, y el desglose lo nombra.",
    },
    {
      q: "Subí ventas nuevas. ¿El pronóstico se actualiza solo?",
      a: "No. Aparece **Actualizar con las ventas nuevas**, que crea un pronóstico nuevo con los mismos modelos, o puedes entrenar otra vez desde **Mis ventas**. El pronóstico anterior no se modifica.",
    },
    {
      q: "¿Qué hago con un producto que quedó fuera del pronóstico?",
      a: "Mira el motivo en el aviso de **Inventario**. Si dice que tiene pocos registros (se necesitan al menos 20), espera a tener más historia y usa una analogía mientras tanto.",
    },
    {
      q: "¿Quién puede ver y quién puede cambiar?",
      a: "Todos los roles ven pronósticos, comparaciones, escenarios e Impacto. Ajustar, excluir periodos, hacer pruebas históricas, guardar escenarios, archivar y restaurar es para analistas y administradores. El **Consenso** lo publica un administrador o un aprobador designado.",
    },
  ],
  questions: [
    {
      q: "Tu proveedor tarda 13 días y pides cada 7, así que el pedido cubre 20 días. Ajustas +20 % el pronóstico de un producto solo para 5 de esos días. ¿Cuánto sube la demanda con la que se calcula el pedido?",
      options: ["5 %", "20 %", "4 %", "25 %"],
      why: "El ajuste cuenta solo en los días que cubre, dentro de los 20 que cubre el pedido: 5 ÷ 20 × 20 % = 5 %. Los otros 15 días son normales.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Pronóstico vs. realidad muestra WAPE de 16 % y sesgo de +18 %, con 30 puntos comparados. ¿Cómo lo lees?",
      options: [
        "Acierta bastante, pero se pasa de forma sistemática: hay riesgo de sobrestock",
        "No acierta: hay que borrar la corrida y empezar de cero con otros datos",
        "Se queda corto: hay riesgo de quedarte sin producto en los próximos pedidos",
        "Todavía no se puede juzgar porque faltan puntos por comparar",
      ],
      why: "Hasta 20 % de WAPE es «están acertando». El sesgo mayor que +10 % dice que tiende a pasarse. Las dos cosas pueden ser verdad a la vez.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "Terminó una prueba histórica y un compañero teme que las compras de mañana salgan de ella, porque se calculó con datos incompletos. ¿Qué le dices?",
      options: [
        "Que una prueba histórica nunca se usa para planificar ni para el semáforo",
        "Que hay que archivarla enseguida para que el semáforo no la tome",
        "Que se usará solo si ninguna otra corrida fue entrenada esta semana",
        "Que se usará únicamente en los productos de la clase C",
      ],
      why: "La prueba histórica existe para medir. Queda marcada y la planificación la ignora siempre, esté activa o archivada.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "La semana próxima llega un producto sin ninguna venta anterior, parecido a otros dos que ya vendes. ¿Qué haces para que tenga una cantidad sugerida?",
      options: [
        "Defines una analogía con esos dos productos y cargas su stock",
        "Subes un archivo con ventas inventadas de los últimos tres meses",
        "Esperas 20 periodos sin hacer nada, porque no hay otra forma",
        "Copias la ficha de uno de los productos parecidos y le cambias el código",
      ],
      why: "La analogía usa el pronóstico de los productos parecidos, con un factor. Sin el stock registrado, el semáforo no puede dar señal aunque la analogía exista.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Un comprador ajustó +10 % un producto del 1 al 30. Después se publicó un Consenso de -5 % para ese producto del 10 al 20. ¿Qué se aplica?",
      options: [
        "El Consenso del 10 al 20 y el ajuste del comprador en los demás días",
        "Los dos a la vez durante todo el mes, uno encima del otro",
        "Solo el ajuste del comprador, porque se hizo primero",
        "Ninguno de los dos, hasta que alguien resuelva la diferencia",
      ],
      why: "El Consenso publicado reemplaza al ajuste manual solo en las fechas que cubre. Aplicar los dos contaría la misma opinión dos veces.",
      more: "/docs/tutorial-datos-y-analisis/consenso",
    },
    {
      q: "En Semana Santa toda tu tienda vende más y quieres que los pedidos de esta semana ya lo tengan en cuenta. ¿Qué usas?",
      options: [
        "Un evento en Eventos y temporadas, con sus fechas y su multiplicador",
        "Una regla de Promoción en Escenarios, guardada con el nombre del feriado",
        "Una exclusión de periodo atípico con las fechas de la Semana Santa",
        "Una versión del Plan de demanda aprobada antes del feriado",
      ],
      why: "El evento entra en la cantidad sugerida cuando cae dentro del periodo que cubre el pedido (tiempo de entrega más frecuencia de pedido). Escenarios solo simula, excluir es para algo que ya pasó y el Plan de demanda es un registro.",
      more: "/docs/tutorial-datos-y-analisis/escenarios",
    },
  ],
}
