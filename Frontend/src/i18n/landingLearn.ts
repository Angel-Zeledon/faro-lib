/**
 * Copy for "Aprende" (/aprende, /en/learn, /pt/aprenda): a guide for people who
 * are not technical to the statistics behind StockAI's forecast. Owner's
 * request, 2026-11-21.
 *
 * Every rule quoted here is the one the code applies, with the numbers it
 * uses (checked against ForecastingCore and backend/inventory on 2026-11-21):
 *   - classification: share of zeros >= 40% = intermittent; CV >= 1.5 =
 *     volatile; STL seasonal strength > 0.3 on a weekly cycle = seasonal;
 *     fewer than 20 points = short (FC/data/quality.py);
 *   - routing narrows the user's own selection, never adds (FC/training/router.py);
 *   - validation: 8 expanding walk-forward folds (FC/training/trainer.py);
 *   - selection: cost = over-forecast x1 + under-forecast x3, ties within 10%
 *     broken by the model's record across the run (FC/evaluation/*);
 *   - naive baselines are measured, never required to be beaten: a SKU a
 *     baseline beats is flagged (FC/pipelines/pipeline.py);
 *   - the band: empirical quantiles of the backtest errors per step ahead,
 *     5% to 95% (FC/evaluation/conformal.py);
 *   - intermittent: Croston with the SBA correction, alpha 0.1; TSB decays
 *     when a product stops selling (FC/models/croston.py, intermittent.py);
 *   - buying: SS = sqrt((z·σ·√L)² + (z·d·σL)²), z from the service level
 *     (default 95%), with L the lead time plus the review period (7 days when
 *     the supplier has no cadence), reorder point = d·(L+R) + SS, learned lead
 *     time = average of the receptions from the third one on, weighted toward
 *     the recent ones (backend/inventory/service.py, lead_time_stats.py).
 *     The invented example is pinned by backend/tests/fixtures/learning_examples.json.
 * NOTHING here may promise an accuracy figure or a result. Numbers in examples
 * are invented and said to be so.
 *
 * Typed per language: a missing translation is a compile error. Spanish here,
 * English in landingLearn.en.ts, Portuguese in landingLearn.pt.ts.
 * Inline links: `[text](/path)` with a Spanish public path (SiteLink maps it).
 */
import type { Lang } from './translations'
import { en } from './landingLearn.en'
import { pt } from './landingLearn.pt'

export type LearnKey = 'series' | 'accuracy' | 'models' | 'intermittent' | 'uncertainty' | 'buying'
export type LearnSimKey = 'series' | 'intermittent' | 'uncertainty' | 'buying'

export interface LearnSection { h: string; p: string[]; list?: string[] }

/** A boxed formula, worked example or idea to keep, placed after paragraph `after` of section `section`. */
export interface LearnCallout { kind: 'formula' | 'example' | 'takeaway'; section: number; after: number; label: string; lines: string[] }

export interface LearnChapter {
  /** Name in the index, breadcrumbs and the footer. */
  label: string
  /** The H1 and its intro. */
  title: string
  intro: string
  /** Search result (rendered by the server wrapper). */
  metaTitle: string
  metaDesc: string
  /** One line for the index card. */
  summary: string
  minutes: number
  sections: LearnSection[]
  callouts: LearnCallout[]
  /** The simulator, if the chapter has one, and where it goes. */
  sim: { key: LearnSimKey; section: number; after: number } | null
  /** "What to take away": three or four lines. */
  takeaways: string[]
  /** Where this shows up in StockAI. */
  inApp: string
}

export interface LearnSimCopy {
  title: string
  lead: string
  chartLabel: string
  note: string
  /** Slider labels, legend entries and read-outs, by name. */
  labels: Record<string, string>
}

export interface LearnCopy {
  footerHead: string
  hub: {
    label: string
    title: string
    intro: string
    metaTitle: string
    metaDesc: string
    howTitle: string
    how: string[]
    chaptersTitle: string
    chapterWord: string
    minutesWord: string
    honestyTitle: string
    honesty: string[]
  }
  ui: {
    takeawaysTitle: string
    inAppTitle: string
    prev: string
    next: string
    backToHub: string
    simBadge: string
    formulaLabel: string
    ctaLead: string
    ctaTrial: string
    ctaMethod: string
  }
  chapters: Record<LearnKey, LearnChapter>
  sims: Record<LearnSimKey, LearnSimCopy>
}

const es: LearnCopy = {
  footerHead: 'Aprende',
  hub: {
    label: 'Aprende',
    title: 'La estadística detrás de StockAI, explicada sin fórmulas.',
    intro: 'Seis capítulos cortos para entender qué pasa entre el archivo de ventas que subes y la cantidad que StockAI te sugiere comprar. Sin jerga, con ejemplos inventados y simuladores que puedes mover. No hace falta saber matemática: si llevas un inventario, ya sabes lo importante.',
    metaTitle: 'Aprende: la estadística del pronóstico de ventas, sin fórmulas',
    metaDesc: 'Guía para no técnicos: qué es una serie de tiempo, cómo se mide un pronóstico, qué hace cada modelo, la demanda intermitente, el rango del pronóstico y cómo se convierte en una compra.',
    howTitle: 'Cómo leer esta guía',
    how: [
      'Los capítulos van en orden: cada uno usa una idea del anterior. Si solo tienes cinco minutos, lee el primero y el último.',
      'Los números de los ejemplos y de los simuladores son inventados para ilustrar. No son de un cliente ni un resultado medido.',
      'Cada regla que se cuenta aquí es la que el programa aplica de verdad, con los mismos umbrales. Si algo es una simplificación, lo decimos.',
    ],
    chaptersTitle: 'Los capítulos',
    chapterWord: 'Capítulo',
    minutesWord: 'min de lectura',
    honestyTitle: 'Lo que esta guía no hace',
    honesty: [
      'No promete un porcentaje de acierto: depende de tus datos, y el que importa es el que ves en tu cuenta, producto por producto.',
      'No reemplaza tu criterio. Un pronóstico aprende del pasado; si sabes algo que el pasado no muestra (un cliente nuevo, una promoción, un proveedor que cierra), tú tienes la última palabra.',
    ],
  },
  ui: {
    takeawaysTitle: 'Lo que te llevas',
    inAppTitle: 'Dónde lo ves en StockAI',
    prev: 'Capítulo anterior',
    next: 'Siguiente capítulo',
    backToHub: 'Volver al índice',
    simBadge: 'Simulador',
    formulaLabel: 'La cuenta',
    ctaLead: 'La mejor manera de entenderlo es verlo con tus propios productos.',
    ctaTrial: 'Probar sin registrarme',
    ctaMethod: 'Cómo se calcula, en resumen',
  },
  chapters: {
    // ── 1. Time series ─────────────────────────────────────────────────────
    series: {
      label: 'Qué es una serie de tiempo',
      title: 'Tus ventas son una serie de tiempo: nivel, tendencia, temporada y ruido.',
      intro: 'Antes de pronosticar hay que mirar. Este capítulo explica cómo se ve la venta de un producto a lo largo del tiempo y en qué partes se puede descomponer.',
      metaTitle: 'Qué es una serie de tiempo: nivel, tendencia, temporada y ruido',
      metaDesc: 'Explicación sencilla de una serie de tiempo de ventas y sus cuatro partes, y cómo StockAI clasifica cada producto como estable, estacional, intermitente o volátil.',
      summary: 'Las cuatro piezas de tu historial de ventas, y cómo StockAI clasifica cada producto.',
      minutes: 5,
      sections: [
        {
          h: 'Una fila por día, en orden',
          p: [
            'Una serie de tiempo es simplemente una lista de números ordenada por fecha: cuánto vendiste de un producto cada día, cada semana o cada mes. Tu archivo de ventas contiene una serie por producto (y por bodega, si vendes desde varias).',
            'Lo que la distingue de una tabla cualquiera es que el orden importa. Lo que vendiste ayer dice algo de lo que venderás mañana; lo que vendiste el mismo mes del año pasado, también. Todo pronóstico se apoya en eso.',
          ],
        },
        {
          h: 'Las cuatro piezas',
          p: [
            'Casi cualquier historial de ventas se puede leer como la suma de cuatro piezas:',
          ],
          list: [
            '**Nivel**: cuánto vendes normalmente. La altura de la línea.',
            '**Tendencia**: si ese nivel va subiendo o bajando con el tiempo.',
            '**Temporada**: un patrón que se repite. En ventas diarias, el más común es el semanal (más los viernes y sábados); en mensuales, el anual (diciembre, regreso a clases).',
            '**Ruido**: lo que queda y nadie puede predecir. Un cliente que se adelantó, un día de lluvia.',
          ],
        },
        {
          h: 'Lo que se puede aprender y lo que no',
          p: [
            'Un modelo de pronóstico intenta aprender las tres primeras piezas y proyectarlas hacia adelante. El ruido, por definición, no se puede aprender: solo se puede medir cuánto hay, y eso sirve para saber cuánto confiar en el pronóstico (el capítulo 5 trata de eso).',
            'Mueve el simulador: con poco ruido, la temporada se ve a simple vista. Sube el ruido y el mismo patrón se pierde entre los saltos. Eso es exactamente lo que le pasa a un modelo con un producto muy irregular.',
          ],
        },
        {
          h: 'Cómo StockAI clasifica cada producto',
          p: [
            'Antes de entrenar, StockAI mira la serie de cada producto y le pone una o varias etiquetas según cómo se vende. Las reglas son simples y fijas:',
          ],
          list: [
            '**Corto**: tiene menos de 20 puntos de historial. Con tan poco, no se entrenan modelos complejos.',
            '**Intermitente**: el 40% o más de los periodos tienen venta cero (capítulo 4).',
            '**Volátil**: la variación es muy grande comparada con el promedio (el coeficiente de variación llega a 1,5).',
            '**Estacional**: el patrón semanal explica una parte clara de la variación (una "fuerza estacional" mayor a 0,3).',
            '**Estable**: ninguna de las anteriores.',
          ],
        },
        {
          h: 'Para qué sirve la etiqueta',
          p: [
            'La etiqueta decide qué modelos compiten para ese producto. No tiene sentido usar un modelo de temporadas con un producto que se vende dos veces al mes, ni uno para ventas esporádicas con uno que se vende todos los días. El capítulo 3 cuenta qué modelo va con qué etiqueta.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'La idea, en una línea', lines: ['venta = nivel + tendencia + temporada + ruido'] },
      ],
      sim: { key: 'series', section: 2, after: 2 },
      takeaways: [
        'Tu historial de cada producto es una serie de tiempo: el orden de las fechas importa.',
        'Se lee como nivel, tendencia, temporada y ruido. El modelo aprende las tres primeras; el ruido solo se mide.',
        'StockAI etiqueta cada producto (corto, intermitente, volátil, estacional o estable) antes de elegir modelos.',
      ],
      inApp: 'En la pantalla de cada producto, el gráfico del historial y la etiqueta de su patrón de venta. Al subir un archivo, la revisión previa te avisa de los productos con poco historial.',
    },

    // ── 2. Measuring a forecast ────────────────────────────────────────────
    accuracy: {
      label: 'Cómo se mide un pronóstico',
      title: 'Cómo se sabe si un pronóstico es bueno: se le esconde el final.',
      intro: 'Un pronóstico no se juzga por lo bien que explica el pasado, sino por lo bien que adivina lo que no vio. Este capítulo cuenta cómo se pone a prueba cada modelo y por qué quedarse sin producto pesa más que sobrar.',
      metaTitle: 'Cómo se mide un pronóstico de ventas: validación y error',
      metaDesc: 'Cómo StockAI pone a prueba cada modelo con tramos escondidos de tu historial, qué error mide, por qué quedarse sin stock cuesta el triple y qué son los pronósticos ingenuos.',
      summary: 'Validar con fechas escondidas, medir el error y por qué faltar cuesta más que sobrar.',
      minutes: 6,
      sections: [
        {
          h: 'El examen con las respuestas tapadas',
          p: [
            'Si le preguntas a un modelo por fechas que ya vio, siempre parece bueno: es como evaluar a un estudiante con las mismas preguntas que estudió. Lo honesto es taparle el final del historial, pedirle que lo pronostique y comparar con lo que de verdad se vendió.',
            'StockAI no lo hace una vez sino ocho. Corta tu historial en ocho puntos distintos; en cada uno, el modelo entrena con todo lo anterior y pronostica lo que sigue. Así un modelo no gana por suerte en un solo tramo.',
          ],
        },
        {
          h: 'Qué es el error',
          p: [
            'En cada fecha tapada, el error es la diferencia entre lo pronosticado y lo vendido. Hay varias formas de resumirlo; StockAI muestra dos que se entienden sin fórmulas:',
          ],
          list: [
            '**Error promedio en unidades**: en promedio, por cuántas unidades se equivoca por periodo.',
            '**Error porcentual sobre lo vendido** (WAPE): todo lo que se equivocó, sumado, dividido entre todo lo que se vendió. Un 20% quiere decir que, en total, el error fue la quinta parte de la venta.',
          ],
        },
        {
          h: 'Faltar no cuesta lo mismo que sobrar',
          p: [
            'Equivocarse por arriba y por abajo no duele igual. Si pronosticas de más, te sobra mercadería un tiempo. Si pronosticas de menos, pierdes la venta y a veces el cliente.',
            'Por eso el modelo ganador no se elige por el error a secas sino por un costo en el que quedarse corto pesa tres veces más que pasarse. Entre dos modelos que se equivocan lo mismo, gana el que se equivoca hacia el lado que menos te cuesta.',
          ],
        },
        {
          h: 'Los pronósticos ingenuos, como regla para medir',
          p: [
            'Junto a los modelos se calculan tres pronósticos tontos a propósito: repetir el último valor, repetir la semana anterior y repetir el promedio de todo el historial. No compiten para ser elegidos: sirven de vara.',
            'Si en un producto uno de esos ingenuos se equivoca menos que todos los modelos, StockAI lo marca. Es una señal útil: ese producto quizá no tiene un patrón que aprender, o su historial no es representativo.',
          ],
        },
        {
          h: 'Empates',
          p: [
            'Cuando dos modelos quedan a menos de un 10% de diferencia, se consideran empatados. El empate lo gana el que mejor se ha portado en el resto de tu catálogo en esa misma corrida, para que el ganador no cambie por una diferencia mínima.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'El costo con el que se elige', lines: ['costo = unidades de más × 1 + unidades de menos × 3', 'gana el modelo con el costo más bajo en las fechas tapadas'] },
        { kind: 'example', section: 2, after: 2, label: 'Ejemplo (números inventados)', lines: ['Modelo A: se pasa 10 unidades y se queda corto 10 → costo 10 + 30 = 40', 'Modelo B: se pasa 25 unidades y se queda corto 2 → costo 25 + 6 = 31', 'Gana B, aunque en total se equivocó por 27 y A por 20.'] },
      ],
      sim: null,
      takeaways: [
        'Un modelo se juzga con fechas que no vio, en ocho cortes distintos.',
        'StockAI muestra el error en unidades y como porcentaje de lo vendido.',
        'El ganador es el que menos cuesta: quedarse corto pesa tres veces más que pasarse.',
        'Si un pronóstico ingenuo le gana a todos los modelos, el producto queda marcado para que lo mires.',
      ],
      inApp: 'En Pronósticos, cada producto muestra su modelo ganador y su error medido en las fechas tapadas. En Precisión puedes comparar lo pronosticado con lo que de verdad se vendió después.',
    },

    // ── 3. The models ──────────────────────────────────────────────────────
    models: {
      label: 'Los modelos, explicados',
      title: 'Qué hace cada modelo, sin fórmulas.',
      intro: 'StockAI no usa un modelo: usa varios y deja que compitan producto por producto. Este capítulo explica la idea detrás de cada uno y con qué tipo de producto se usa.',
      metaTitle: 'Modelos de pronóstico explicados: ETS, ARIMA, Prophet, LightGBM y más',
      metaDesc: 'Explicación sin fórmulas de los modelos de pronóstico de StockAI (ETS, ARIMA, SARIMAX, Prophet, LightGBM, XGBoost, LSTM, Croston y el modelo global) y cuál compite con cada producto.',
      summary: 'La idea detrás de cada modelo y por qué compiten distintos según el producto.',
      minutes: 7,
      sections: [
        {
          h: 'Por qué varios modelos',
          p: [
            'Ningún modelo es el mejor para todo. Uno que entiende temporadas sobra con un producto que se vende parejo; uno que aprende de muchos datos se confunde con un producto nuevo. En vez de elegir uno a ciegas, se prueban varios con la regla del capítulo 2 y se queda el que menos cuesta en cada producto.',
          ],
        },
        {
          h: 'Los clásicos: miran solo el pasado del producto',
          p: [],
          list: [
            '**ETS (suavizado exponencial)**: un promedio que le da más peso a lo reciente y va "olvidando" lo viejo. Puede seguir una tendencia y una temporada. Sencillo y difícil de engañar.',
            '**ARIMA**: describe cada valor como una mezcla de los anteriores y de los errores anteriores. Bueno para series que se mueven con inercia.',
            '**SARIMAX**: ARIMA con temporada.',
            '**Prophet**: separa la serie en tendencia, temporadas y días especiales, y las suma. Pensado para ventas con estacionalidad marcada y feriados.',
          ],
        },
        {
          h: 'Los de aprendizaje automático: aprenden reglas de los datos',
          p: [],
          list: [
            '**LightGBM y XGBoost**: construyen cientos de árboles de decisión pequeños ("si ayer se vendió más de 30 y es viernes, entonces…"), cada uno corrigiendo los errores del anterior. Se alimentan de lo que se vendió hace 1, 7 y 14 días, de promedios de las últimas 1, 2 y 4 semanas y del calendario: día de la semana, mes, feriados del país, Semana Santa, Navidad.',
            '**LSTM**: una red neuronal pequeña que lee las últimas dos semanas de venta y aprende la forma de la curva. Necesita al menos 30 puntos de historial.',
            '**Modelo global**: un único LightGBM entrenado con todos tus productos a la vez. Cada producto se escala a su propio tamaño, así que aprende patrones compartidos (el efecto de la quincena, por ejemplo) y le sirve sobre todo a productos con poco historial, que se apoyan en el resto del catálogo.',
          ],
        },
        {
          h: 'Los de venta esporádica',
          p: [
            '**Croston** (con la corrección SBA) y **TSB** están hechos para productos que muchos días no venden nada. El capítulo 4 los explica con un simulador.',
          ],
        },
        {
          h: 'Qué modelo compite con qué producto',
          p: [
            'La etiqueta del capítulo 1 decide quién compite. Un producto puede tener varias etiquetas y entonces compiten los modelos de todas:',
          ],
          list: [
            '**Corto**: solo pronósticos simples (repetir el último valor o la última semana). Con tan poco historial, algo más complejo inventaría patrones.',
            '**Intermitente**: Croston y ETS.',
            '**Estacional**: Prophet, ETS, LightGBM, SARIMAX y LSTM.',
            '**Estable**: LightGBM, XGBoost, ARIMA, SARIMAX y LSTM.',
            '**Volátil**: LightGBM, XGBoost, Prophet, ARIMA, ETS y SARIMAX.',
          ],
        },
        {
          h: 'Tú eliges el menú',
          p: [
            'La clasificación solo achica la lista de modelos que tú activaste: nunca entrena uno que no elegiste. Si para un producto no queda ninguno, compiten todos los que activaste. Y el modelo global, si lo activas, corre siempre.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 0, after: 1, label: 'La regla', lines: ['No hay un modelo favorito: en cada producto gana el que menos cuesta en las fechas tapadas.'] },
      ],
      sim: null,
      takeaways: [
        'Los clásicos (ETS, ARIMA, Prophet) miran solo el pasado de cada producto.',
        'LightGBM, XGBoost y LSTM aprenden reglas usando ventas recientes y el calendario.',
        'El modelo global aprende de todo tu catálogo y ayuda a los productos con poco historial.',
        'La etiqueta de cada producto decide qué modelos compiten, dentro de los que tú activaste.',
      ],
      inApp: 'Al configurar un entrenamiento eliges qué modelos activar. En los resultados, cada producto muestra cuál ganó y su error, y puedes ver la comparación entre los que compitieron. De fábrica la aplicación entrena LightGBM, XGBoost, Prophet, Croston y el modelo global (y ETS en el modo «Más preciso»); ARIMA, SARIMAX, LSTM y TSB están disponibles solo por la API.',
    },

    // ── 4. Intermittent demand ─────────────────────────────────────────────
    intermittent: {
      label: 'Demanda intermitente',
      title: 'Cuando un producto casi nunca se vende: la demanda intermitente.',
      intro: 'Un repuesto que sale tres veces al mes, un medicamento de nicho, un tornillo especial. Muchos días en cero y de pronto una venta grande. Este capítulo explica por qué el promedio engaña y cómo se pronostican estos productos.',
      metaTitle: 'Demanda intermitente: cómo pronosticar productos de baja rotación',
      metaDesc: 'Qué es la demanda intermitente, por qué el promedio simple falla y cómo funcionan los métodos Croston (SBA) y TSB que usa StockAI para productos que se venden de vez en cuando.',
      summary: 'Productos con muchos días en cero: por qué el promedio engaña y cómo se pronostican.',
      minutes: 5,
      sections: [
        {
          h: 'Muchos ceros',
          p: [
            'StockAI llama intermitente a un producto cuando el 40% o más de sus periodos tienen venta cero. Es más común de lo que parece: en un catálogo de ferretería o autopartes puede ser la mitad de los códigos.',
            'El problema es que la mayoría de los modelos esperan una línea que sube y baja, no una fila de ceros con saltos. Intentan seguir cada salto y terminan pronosticando ventas en días que no las habrá, o ceros justo antes de un pedido grande.',
          ],
        },
        {
          h: 'La idea de Croston: dos preguntas en vez de una',
          p: [
            'En lugar de preguntar "¿cuánto se vende por día?", el método de Croston separa dos preguntas: cuando se vende, ¿cuánto se lleva el cliente? Y ¿cada cuántos días pasa?',
            'Cada respuesta se va actualizando con un promedio que le da algo más de peso a lo reciente (un 10% al dato nuevo). El pronóstico es el cociente: tamaño típico dividido entre el intervalo típico, con una pequeña corrección (la de SBA) porque el Croston original tiende a pasarse.',
          ],
        },
        {
          h: 'El pronóstico es una tasa, no un calendario',
          p: [
            'El resultado es una línea plana: "en promedio, 0,4 unidades por día". No dice qué día va a venir el cliente, porque eso no se puede saber. Para comprar no hace falta: lo que importa es cuánto se va a vender durante el plazo del proveedor, y una tasa responde eso bien.',
            'Mueve el simulador. Con pocas ventas, el promedio simple se mueve con cada venta; Croston se mueve mucho menos, porque separa el tamaño del intervalo.',
          ],
        },
        {
          h: 'Cuando un producto deja de venderse',
          p: [
            'Croston tiene un punto débil: si un producto deja de venderse, sigue pronosticando la misma tasa, porque solo se actualiza cuando hay una venta. **TSB** corrige eso: en cada periodo actualiza la probabilidad de que haya venta, y si pasan semanas en cero el pronóstico va bajando solo.',
            'Hoy, con un producto intermitente compiten Croston y ETS de forma automática. TSB está disponible en la lista de modelos: si lo activas y en tu selección no están ni Croston ni ETS, compite junto a los demás modelos que elegiste.',
          ],
        },
        {
          h: 'Un aviso honesto',
          p: [
            'Con demanda intermitente, el nivel de servicio que pides (capítulo 6) es menos confiable: las cuentas del colchón suponen ventas más parejas. Por eso StockAI marca estos productos con un aviso, para que los mires con criterio propio.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'La cuenta de Croston', lines: ['tasa por periodo = tamaño típico de una venta ÷ periodos típicos entre ventas', 'con la corrección SBA: × (1 − 0,05)'] },
        { kind: 'example', section: 2, after: 0, label: 'Ejemplo (números inventados)', lines: ['Cuando se vende, se llevan 6 unidades; pasa cada 15 días.', 'Tasa ≈ 6 ÷ 15 × 0,95 ≈ 0,38 por día', 'En un plazo de 20 días: unas 7,6 unidades.'] },
      ],
      sim: { key: 'intermittent', section: 2, after: 2 },
      takeaways: [
        'Un producto es intermitente si el 40% o más de sus periodos tienen venta cero.',
        'Croston separa cuánto se lleva el cliente de cada cuánto pasa, y pronostica una tasa.',
        'TSB, disponible como opción, baja el pronóstico cuando un producto deja de venderse.',
        'En estos productos el nivel de servicio es menos confiable, y StockAI lo avisa.',
      ],
      inApp: 'Los productos intermitentes llevan su etiqueta en el pronóstico y un aviso en Inventario. Si un producto dejó de venderse, revisa también su señal: probablemente esté en SOBRESTOCK.',
    },

    // ── 5. Uncertainty ─────────────────────────────────────────────────────
    uncertainty: {
      label: 'El rango del pronóstico',
      title: 'Ningún pronóstico es un número: es un rango.',
      intro: 'El pronóstico de StockAI viene con una franja alrededor. Este capítulo explica de dónde sale, qué quiere decir y por qué se ensancha cuanto más lejos miras.',
      metaTitle: 'El rango del pronóstico: incertidumbre explicada sin fórmulas',
      metaDesc: 'Qué es la franja alrededor del pronóstico de ventas, cómo StockAI la calcula a partir de sus propios errores pasados y por qué se ensancha con la distancia.',
      summary: 'De dónde sale la franja alrededor del pronóstico y por qué se ensancha.',
      minutes: 5,
      sections: [
        {
          h: 'El número del medio y la franja',
          p: [
            'La línea del pronóstico es el valor más probable. Pero ya vimos que siempre hay ruido: la venta real casi nunca cae exacto en la línea. La franja muestra entre qué valores es razonable que caiga.',
            'En StockAI la franja va del 5% al 95%: si el pasado se repite, la venta real debería quedar dentro de ella unas nueve de cada diez veces, y por encima del borde de arriba más o menos una de cada veinte.',
          ],
        },
        {
          h: 'Sale de los errores reales, no de una fórmula',
          p: [
            'Hay dos maneras de dibujar esa franja. Una es suponer que los errores siguen una curva de campana y calcular. La otra, la que usa StockAI, es mirar los errores que el modelo cometió de verdad en las fechas tapadas (capítulo 2) y ver cuán grandes fueron.',
            'Si en esas pruebas el 90% de los errores a una semana estuvieron entre −12 y +15 unidades, la franja a una semana es esa. No supone nada sobre la forma de los errores: si tu producto se equivoca más hacia arriba que hacia abajo, la franja lo muestra.',
          ],
        },
        {
          h: 'Por qué se ensancha',
          p: [
            'Pronosticar mañana es más fácil que pronosticar en un mes. Por eso los errores se miden por separado para cada distancia: uno, dos, tres periodos adelante. Y casi siempre los de más lejos son más grandes, así que la franja se abre a medida que avanza.',
            'Mueve el simulador: con un producto más irregular, toda la franja se ensancha. Esa es la información que un solo número esconde.',
          ],
        },
        {
          h: 'Para qué sirve',
          p: [
            'La franja no es un adorno. Es lo que dice cuánto confiar en cada producto. Dos productos con el mismo pronóstico de 100 unidades no son iguales si uno tiene una franja de 90 a 110 y el otro de 40 a 170. El segundo necesita más colchón, y el capítulo 6 cuenta cómo se calcula.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 1, after: 2, label: 'Una limitación, dicha de frente', lines: ['La franja supone que el futuro se parece al pasado. Si algo cambia (un cliente nuevo, un competidor que cierra), la venta puede salirse de ella.'] },
      ],
      sim: { key: 'uncertainty', section: 2, after: 2 },
      takeaways: [
        'El pronóstico es un valor más probable y una franja del 5% al 95% alrededor.',
        'La franja sale de los errores reales del modelo en las fechas tapadas, no de una curva supuesta.',
        'Se ensancha cuanto más lejos se pronostica.',
        'Una franja ancha significa más incertidumbre y, por lo tanto, más colchón.',
      ],
      inApp: 'En el gráfico de cada producto en Pronósticos, la zona sombreada alrededor de la línea es esta franja.',
    },

    // ── 6. From forecast to purchase ───────────────────────────────────────
    buying: {
      label: 'Del pronóstico a la compra',
      title: 'Del pronóstico a la compra: colchón, punto de reorden y plazo.',
      intro: 'Un pronóstico no le dice a nadie qué comprar. Este capítulo cuenta cómo StockAI convierte la venta esperada, su incertidumbre y el plazo de tu proveedor en una señal y una cantidad.',
      metaTitle: 'Del pronóstico a la compra: stock de seguridad y punto de reorden',
      metaDesc: 'Cómo StockAI convierte el pronóstico en una compra: nivel de servicio, stock de seguridad con la variabilidad de la venta y del proveedor, punto de reorden, plazo aprendido y la señal PEDIR YA.',
      summary: 'Nivel de servicio, colchón, punto de reorden y el plazo que se aprende de tus recepciones.',
      minutes: 7,
      sections: [
        {
          h: 'La pregunta real',
          p: [
            'Para decidir si comprar hoy, la pregunta no es cuánto voy a vender mañana, sino: ¿me alcanza lo que tengo hasta que llegue lo que pida hoy? Eso depende de tres cosas: la venta esperada, cuánto puede variar y cuánto tarda el proveedor.',
          ],
        },
        {
          h: 'El nivel de servicio',
          p: [
            'Nadie puede garantizar no quedarse nunca sin producto: costaría tener bodegas llenas. Lo que sí se puede elegir es con qué frecuencia aceptas el riesgo. El nivel de servicio es esa elección: un 95% significa que el colchón cubre la variación en 95 de cada 100 ciclos de compra.',
            'StockAI usa 95% por defecto, y lo puedes cambiar por producto, proveedor o categoría. Subirlo de 95% a 99% no cuesta 4% más: el colchón crece bastante más, porque cubrir los casos raros es caro. El simulador lo muestra.',
          ],
        },
        {
          h: 'El colchón (stock de seguridad)',
          p: [
            'El colchón cubre dos sorpresas a la vez: que se venda más de lo esperado mientras esperas, y que el proveedor tarde más de lo prometido. Las dos se combinan como los lados de un triángulo, no se suman: es raro que pasen las dos al mismo tiempo.',
            'Cuando StockAI ya midió los errores de tu pronóstico en las fechas tapadas, usa esos errores reales a la distancia de tu plazo en lugar de la fórmula de la campana. Es la misma idea del capítulo 5, aplicada a la compra.',
          ],
        },
        {
          h: 'El punto de reorden y la señal',
          p: [
            'El punto de reorden es lo que se va a vender durante el plazo y hasta que pueda llegar el pedido siguiente, más el colchón. Cuando tus existencias (más lo que viene en camino) bajan de ahí, es momento de pedir.',
            'La señal lo traduce a días de cobertura: **PEDIR YA** si lo que tienes no alcanza ni para la mitad del plazo; **PEDIR PRONTO** si ya cruzaste el punto de reorden; **OK** si estás bien; **SOBRESTOCK** si tienes más de lo que necesitas por un buen tiempo. Los umbrales se pueden ajustar.',
          ],
        },
        {
          h: 'El plazo que se aprende',
          p: [
            'Al principio StockAI usa el plazo que escribes para cada proveedor (o 15 días si no hay ninguno). Cada vez que registras una recepción, guarda cuántos días tardó de verdad. Desde la tercera recepción usa el promedio real, que da más peso a las entregas recientes (cada tres recepciones hacia atrás, el peso se reduce a la mitad), de modo que un proveedor que empezó a tardar más se nota pronto; y la variación entre entregas alimenta la parte del colchón que cubre al proveedor.',
          ],
        },
        {
          h: 'La cantidad sugerida',
          p: [
            'Si la señal es PEDIR YA o PEDIR PRONTO, la cantidad es lo que se venderá durante el plazo y hasta el pedido siguiente, más el colchón, menos lo que tienes y lo que ya viene en camino. Si el proveedor tiene un mínimo de compra, la cantidad nunca queda por debajo, y si el producto viene en cajas, se sube a cajas completas. En cualquier otra señal, la sugerencia es cero.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'La cuenta del colchón', lines: ['parte de la venta = z × variación diaria × √(plazo + frecuencia de pedido)', 'parte del proveedor = z × venta diaria × variación del plazo', 'colchón = √(parte de la venta² + parte del proveedor²)', 'z sale del nivel de servicio: 90% → 1,28 · 95% → 1,64 · 99% → 2,33'] },
        { kind: 'formula', section: 3, after: 0, label: 'El punto de reorden', lines: ['punto de reorden = venta diaria × (plazo + frecuencia de pedido) + colchón', 'frecuencia de pedido = cada cuánto le pides a ese proveedor; si no lo sabes, StockAI supone 7 días'] },
        { kind: 'example', section: 3, after: 1, label: 'Ejemplo (números inventados)', lines: ['Vendes 10 por día, el proveedor tarda 12 días, le pides cada 7 y el colchón da 25.', 'Punto de reorden = 10 × (12 + 7) + 25 = 215 unidades.', 'Con 250 en bodega estás bien; con 200, toca pedir.'] },
      ],
      sim: { key: 'buying', section: 1, after: 2 },
      takeaways: [
        'El nivel de servicio es cuánto riesgo aceptas; 95% por defecto.',
        'El colchón combina la variación de la venta y la del proveedor, y crece rápido cerca del 100%.',
        'Punto de reorden = venta durante el plazo y el pedido siguiente + colchón.',
        'El plazo de cada proveedor se aprende de tus recepciones desde la tercera.',
      ],
      inApp: 'En Inventario, cada producto muestra su señal, su punto de reorden, su colchón y de dónde salió el plazo (el tuyo o el aprendido). La cantidad sugerida llega lista al carrito de Compras.',
    },
  },

  sims: {
    series: {
      title: 'Arma una serie de ventas',
      lead: 'Ocho semanas de venta diaria inventada. Mueve las perillas y mira cómo cambia la línea y cómo la clasificaría StockAI.',
      chartLabel: 'Ventas diarias simuladas durante ocho semanas',
      note: 'Simulación con números inventados. La etiqueta usa las mismas reglas que StockAI (fuerza estacional mayor a 0,3, variación de 1,5), aplicadas a esta serie.',
      labels: {
        level: 'Venta típica por día', trend: 'Tendencia por semana', season: 'Peso del fin de semana', noise: 'Ruido',
        sales: 'Venta del día', signal: 'Lo que se puede aprender', strength: 'Fuerza estacional', cv: 'Variación (CV)',
        label: 'StockAI la etiquetaría', seasonal: 'Estacional', volatile: 'Volátil', stable: 'Estable', units: 'u.',
      },
    },
    intermittent: {
      title: 'Un producto que casi no se vende',
      lead: 'Sesenta días de un producto esporádico. Compara el promedio simple con la tasa de Croston.',
      chartLabel: 'Ventas diarias esporádicas y dos estimaciones de la tasa de venta',
      note: 'Simulación con números inventados. Croston con corrección SBA y el mismo peso que usa StockAI (10% al dato nuevo).',
      labels: {
        prob: 'Probabilidad de venta en un día', size: 'Unidades por venta', sales: 'Venta del día',
        avg: 'Promedio móvil de 14 días', croston: 'Tasa de Croston', zeros: 'Días en cero',
        intermittent: 'Intermitente (≥ 40% en cero)', yes: 'Sí', no: 'No', lead: 'Venta esperada en 15 días',
        resample: 'Otra muestra',
      },
    },
    uncertainty: {
      title: 'La franja se arma con los errores',
      lead: 'Un historial inventado de ocho semanas y un pronóstico de dos. La franja sale de probar el pronóstico en el pasado y medir cuánto se equivocó a cada distancia.',
      chartLabel: 'Historial, pronóstico y franja del 5% al 95%',
      note: 'Simulación con números inventados. Aquí el "modelo" es un promedio simple, para que el ejemplo sea claro; StockAI hace lo mismo con el modelo ganador de cada producto.',
      labels: {
        noise: 'Irregularidad del producto', history: 'Venta real', forecast: 'Pronóstico', band: 'Franja 5%–95%',
        width1: 'Ancho a 1 día', width14: 'Ancho a 14 días', units: 'u.',
      },
    },
    buying: {
      title: 'Calcula un colchón',
      lead: 'Mueve el nivel de servicio y la variación, y mira cómo cambian el colchón y el punto de reorden.',
      chartLabel: 'Existencias bajando día a día, con el punto de reorden y el colchón marcados',
      note: 'Simulación con números inventados y la misma fórmula que usa StockAI cuando todavía no midió los errores de tu pronóstico. Supone que le pides al proveedor cada 7 días, que es lo que StockAI supone si no se lo dices.',
      labels: {
        demand: 'Venta promedio por día', sd: 'Variación diaria de la venta', lead: 'Plazo del proveedor (días)',
        leadSd: 'Variación del plazo (días)', service: 'Nivel de servicio', stock: 'Existencias',
        rop: 'Punto de reorden', ss: 'Colchón', z: 'z', units: 'u.', days: 'días',
      },
    },
  },
}

export const LEARN: Record<Lang, LearnCopy> = { es, en, pt }
