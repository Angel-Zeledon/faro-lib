// Help center — tutorial-datos-y-analisis: screen-by-screen tutorial of the data
// and analysis screens. Captures: Frontend/scripts/docs-shots/tutorial-analisis.mjs.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const TUTORIAL_ANALISIS: DocSectionContent<DocPageIdOf<'tutorial-datos-y-analisis'>> = {
  es: {
    'tutorial-datos-y-analisis/mis-ventas': {
      title: 'Cargar ventas y calcular el pronóstico',
      nav: 'Mis ventas',
      description: 'El asistente de tres pasos que convierte tu historial de ventas en pronósticos: subes el archivo (o reutilizas uno), confirmas qué columna es cada cosa y StockAI entrena los modelos y te lleva al resultado.',
      blocks: [
        { t: 'p', text: '[Cargar ventas](app:/ventas) es donde nace cada pronóstico (en el menú, **Mis ventas**). Tus archivos y conexiones viven en otra pantalla, [Fuentes de datos](/docs/tutorial-datos-y-analisis/archivos): el enlace **«Ver mis archivos y conexiones →»** lleva allí. Arriba, la barra de pasos: **1. Sube tus ventas**, **2. Confirma columnas** y **3. El sistema aprende**. Al terminar, la app abre [Pronósticos](/docs/tutorial-datos-y-analisis/pronosticos) con la corrida nueva, que pasa a ser la que usa la app para planificar.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Subir ventas y entrenar es para **analistas** y **administradores**; un usuario de solo lectura recibe un aviso de que su rol no puede hacerlo. Tu plan fija cuántos entrenamientos puedes hacer por día: la pantalla lo dice junto al botón («Te quedan N de M entrenamientos de hoy.»).' },
        { t: 'img', src: 'mis-ventas-01-subir', size: [2880, 1800], alt: 'Paso 1 Sube tus ventas con las pestañas Subir archivo nuevo, Usar un archivo ya subido y Repetir una carga anterior, la guía del archivo y la zona para soltarlo', caption: 'Paso 1: elige de dónde salen las ventas.' },

        { t: 'h2', id: 'file', text: 'Qué archivo necesitas' },
        { t: 'p', text: 'Un CSV o Excel (.xlsx, .xls) con al menos **fecha, producto y cantidad vendida**, una fila por producto y fecha. La zona para soltar el archivo va primero; debajo, una guía plegable muestra las columnas **Obligatorias** y **Opcionales**, «Así se ve un archivo correcto», unos consejos («Para que salga bien a la primera») y los botones **Descargar plantilla CSV** y **Descargar plantilla Excel (.xlsx)**.' },
        { t: 'p', text: 'Antes de subirlo, el navegador revisa el CSV y te dice fila por fila lo que encuentre («fila 214: fecha inválida…»), con la plantilla a mano para corregirlo.' },

        { t: 'h2', id: 'step-1', text: 'Paso 1: Sube tus ventas' },
        { t: 'p', text: 'Si ya tienes datos, arriba aparecen hasta tres pestañas:' },
        { t: 'dl', items: [
          ['Subir archivo nuevo', 'Arrastra el archivo a la zona o haz clic para elegirlo. Verás «Archivo seleccionado: …».'],
          ['Usar un archivo ya subido', 'Elige uno de tus archivos (con sus filas y la fecha en que lo subiste) y pulsa **Usar**: no hace falta volver a subirlo.'],
          ['Repetir una carga anterior', 'Vuelve a calcular con el mismo archivo y las mismas columnas de una corrida terminada; pulsa **Repetir**. Solo cambias el horizonte o el detalle en Opciones.'],
        ] },
        { t: 'img', src: 'mis-ventas-02-opciones', size: [2880, 1800], alt: 'Opciones desplegadas con el nombre, hasta cuándo planificar, resumir las ventas por y el país', caption: 'Opciones: el resumen junto al título muestra lo elegido.' },
        { t: 'p', text: 'Despliega **Opciones** (junto al título ves lo elegido, por ejemplo «8 semanas · Auto (recomendado) · Costa Rica») para ajustar:' },
        { t: 'dl', items: [
          ['Ponle un nombre (opcional)', 'El nombre de la corrida, por ejemplo «Ventas de julio».'],
          ['¿Hasta cuándo quieres planificar?', '**4 semanas**, **8 semanas**, **6 meses** u **Otro plazo** (un número en días, semanas o meses; máximo 365 días). Como guía, planifica hasta un tercio del historial que tengas. Cada detalle tiene un alcance: el diario llega a 90 días, el semanal a 26 semanas y el mensual a 12 meses; si pides más, la pantalla dice hasta dónde llegará. Si el tiempo de entrega de un proveedor o producto lo exige, StockAI amplía el horizonte y lo avisa; nunca lo acorta.'],
          ['Resumir tus ventas por', '**Auto (recomendado)**, **Diario**, **Semanal** o **Mensual**.'],
          ['¿En qué país vendes?', 'Costa Rica, Colombia, México, Perú, Chile, Argentina, Ecuador, Guatemala, Panamá, República Dominicana, España o Estados Unidos. Se usa para los feriados, que son de los días que más mueven las ventas.'],
          ['Velocidad del entrenamiento', '**Rápido** (3 modelos en vez de 5, sin Prophet, el que más tarda en catálogos grandes: tarda una fracción del tiempo y puede ser algo menos exacto en productos con temporadas marcadas), **Equilibrado** (lo de siempre: 5 modelos compiten por cada producto) o **Más preciso** (suma ETS, 6 modelos; puede tardar algo más). Las tres prueban el pronóstico contra tus ventas pasadas y calculan el colchón de seguridad igual.'],
        ] },
        { t: 'p', text: 'Al subir el archivo (o elegir uno), StockAI lo lee. Si reconoce con certeza las tres columnas obligatorias, salta directo al paso 3 y te dice cuáles usó («Reconocimos las columnas de tu archivo: producto…, fecha… y cantidad vendida…») con el enlace **«Cambiar columnas»** para volver atrás. Si no, te lleva al paso 2.' },
        { t: 'note', tone: 'warn', title: 'El botón de datos de ejemplo', text: '**«▶ Probar con datos de ejemplo»** carga ventas ficticias de 5 productos y entrena con ellas para mostrarte el semáforo. Usa uno de tus entrenamientos del día y la corrida queda en tu cuenta. Úsalo solo para conocer la app.' },

        { t: 'h2', id: 'step-2', text: 'Paso 2: Confirma columnas' },
        { t: 'img', src: 'mis-ventas-03-columnas', size: [2880, 1800], alt: 'Paso 2 con la lectura guiada del archivo, el resumen de productos y periodos y la vista previa de las primeras filas', caption: 'Paso 2: StockAI dice cómo leyó tu archivo y pregunta lo que no sabe.' },
        { t: 'p', text: 'StockAI muestra cómo leyó el archivo: «Leímos N productos, N días, del … al …», «Revisamos N de M cosas», las primeras filas tal como las lee el sistema, y una pregunta por cada duda (por ejemplo qué columna son las unidades, o qué hoja de un Excel usar). Lo que corrigió solo aparece en **«Esto hicimos por ti»**: filas de título o de totales ignoradas, fechas de Excel convertidas, comas decimales, ceros iniciales de los códigos, columnas de periodos pasadas a filas, entre otras. **«Usar mi archivo tal como está»** deshace esas correcciones.' },
        { t: 'p', text: '**«Ver todas las columnas (avanzado)»** abre la lista completa para elegir tú mismo qué columna es cada cosa:' },
        { t: 'dl', items: [
          ['★ Código del producto, ★ Fecha, ★ Cantidad vendida', 'Obligatorias (marcadas con estrella y en rojo mientras falten).'],
          ['Tienda, Región', 'Si no están: tienda única, sin región.'],
          ['Inventario', 'El stock del archivo; si no está, 0.'],
          ['Tiempo de entrega (días)', 'Si no está, 15 días.'],
          ['Precio, Costo, Precio regular', 'Si no están: desconocido.'],
          ['Precio promocional, Promoción, Tipo de promoción, Descuento', 'Si no están: igual al precio regular, sin promoción, 0 %.'],
        ] },
        { t: 'p', text: 'Cada columna opcional puede quedar en **«No está en mi archivo»**. Si es tu carga mensual de siempre, StockAI reutiliza las columnas de la corrida anterior y lo dice; si el archivo cambió de formato, nombra las columnas que ya no trae.' },
        { t: 'img', src: 'mis-ventas-04-columnas-avanzado', size: [2880, 1800], alt: 'Lista avanzada de columnas con un desplegable por campo y las obligatorias marcadas con estrella', caption: 'La lista avanzada: un desplegable por campo.' },
        { t: 'h3', id: 'data-questions', text: 'Problemas en los datos' },
        { t: 'p', text: 'Debajo aparecen los problemas que el sistema encontró. Los que solo informan se muestran como avisos; los que cambian el pronóstico van en **«Tienes que decidir algo antes de seguir»**, con opciones y la **recomendada** marcada (por ejemplo, qué hacer con fechas repetidas con cantidades distintas o con devoluciones negativas). Mientras falte responder, el botón dice por qué está apagado: «Te falta responder N punto(s) de arriba.».' },
        { t: 'steps', items: [
          'Revisa la lectura y responde las preguntas.',
          'Si una columna está mal, corrígela en la lista avanzada: el archivo se vuelve a revisar.',
          'Responde los puntos de «Tienes que decidir algo antes de seguir».',
          'Pulsa **«Esto se ve bien, continuar →»**.',
        ] },
        { t: 'note', tone: 'warn', title: 'Cuando el archivo no sirve', text: 'Si al archivo le falta algo que no se puede corregir, verás «Todavía no podemos usar este archivo» y el botón **«Subir otro archivo»**, con la pista «¿Leímos mal una columna? Corrígela arriba y volvemos a revisar el archivo.». No hay un «continuar de todos modos»: entrenar con columnas mal leídas aprendería una historia que no pasó. Si pides un horizonte mayor a un tercio de tu historial, un aviso lo dice, pero puedes seguir.' },

        { t: 'h2', id: 'step-3', text: 'Paso 3: El sistema aprende' },
        { t: 'p', text: 'StockAI configura solo el resto del cálculo y entrena. La barra de avance va nombrando cada etapa: cargar el archivo, completar días sin registro, revisar ventas atípicas y la calidad de los datos, elegir el mejor método por producto, entrenar, medir la precisión, calcular la demanda de los próximos días y cuánto conviene pedir, y guardar. Si el archivo trae inventario, también actualiza tu stock. Arriba, una sola barra con el porcentaje y tres etapas: **Leer y revisar tus ventas**, **Entrenar los modelos de pronóstico** y **Calcular qué y cuánto pedir**.' },
        { t: 'p', text: 'No hace falta esperar en la pantalla: «Puedes seguir usando la app: el entrenamiento sigue en el servidor y la barra de arriba te avisa cuando termine.» Mientras entrena, si tu empresa todavía no tiene stock cargado, aparece **«Mientras entrena: sube tu inventario»** (sin stock el pronóstico sale, pero no se puede decir qué ni cuánto pedir); si ya tienes, **«¿Cambió tu inventario? Actualízalo aquí»**. Ambos abren el mismo asistente de importación de stock de [Configurar inventario](/docs/tutorial-inventario/configurar-inventario).' },
        { t: 'p', text: 'Lo que se configura automáticamente:' },
        { t: 'table', head: ['Parte', 'Qué se usa'], rows: [
          ['Columnas', 'Las que confirmaste en el paso 2.'],
          ['Variables', 'Ventas de 1, 7, 14 y 28 periodos atrás, promedios móviles de 7, 14 y 28, promedios exponenciales de 7 y 14, el cambio respecto al periodo anterior, calendario y los feriados del país elegido.'],
          ['Modelos', 'Según la velocidad elegida: un modelo global que aprende de todos tus productos, LightGBM, Prophet, Croston (para venta intermitente) y XGBoost en **Equilibrado**; sin Prophet ni XGBoost en **Rápido**; más ETS en **Más preciso**. El sistema elige por producto los que convienen.'],
          ['Validación', 'Prueba en el tiempo (walk-forward) con 8 cortes en las tres velocidades, 80 % para entrenar y al menos 20 registros de historia.'],
          ['Pronóstico', 'El horizonte y el detalle de Opciones. Se calculan las vistas por periodo (por ejemplo diaria y semanal); te llevamos al resultado en cuanto la primera está lista y el resto sigue en segundo plano.'],
          ['Negocio', 'Nivel de servicio 95 %, tiempo de entrega 15 días, costo de mantener inventario 20 % y quedarse sin stock cuesta 3 veces más que sobrar. Ajusta luego los valores reales por producto y proveedor en Inventario y Proveedores.'],
        ] },
        { t: 'p', text: 'Si el cálculo falla verás «El cálculo falló:» con el motivo y el botón **«Intentar de nuevo»**, que reutiliza el archivo ya subido.' },

        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[Subir tus ventas](/docs/primeros-pasos/subir-tus-ventas): la versión corta para empezar.',
          '[Granularidad](/docs/conceptos/granularidad) y [Cómo compiten los modelos](/docs/conceptos/como-compiten-los-modelos).',
          '[Archivo rechazado](/docs/solucion-de-problemas/archivo-rechazado): qué hacer cuando un archivo no pasa.',
          '[Historial](/docs/tutorial-datos-y-analisis/historial): todas las corridas que calculaste.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/archivos': {
      title: 'Fuentes de datos',
      nav: 'Archivos',
      description: 'Todos tus archivos y conexiones a bases de datos en un lugar: súbelos, revisa sus filas, analiza cada producto, edita columnas y filas en una copia, reemplaza un archivo o consulta tu base con SQL de solo lectura.',
      blocks: [
        { t: 'p', text: '[Fuentes de datos](app:/archivos) es la biblioteca de tus datos, con su propia entrada en el menú. Para entrenar un pronóstico nuevo, el botón **«Ir a Mis ventas →»** te lleva a [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas); aquí guardas, revisas y preparas los datos. A la izquierda está la lista de fuentes; a la derecha, la fuente abierta.' },
        { t: 'img', src: 'archivos-01-pantalla', size: [2880, 1800], alt: 'Fuentes de datos con la lista de fuentes a la izquierda y la vista previa de un archivo a la derecha', caption: 'La lista de fuentes y un archivo abierto en Vista previa.' },
        { t: 'note', tone: 'info', title: 'Quién puede hacer qué', text: 'Todos los roles ven las fuentes, su vista previa y su análisis. Subir, renombrar, reemplazar, editar, eliminar, probar conexiones y escribir consultas SQL es para analistas y administradores; un usuario de solo lectura que abre el editor SQL ve «Escribir y ejecutar consultas sobre la base de datos de la empresa es para analistas y administradores…».' },

        { t: 'h2', id: 'list', text: 'La lista de fuentes' },
        { t: 'dl', items: [
          ['N fuentes', 'Cuántas fuentes tienes. El botón de flechas (**Actualizar**) recarga la lista.'],
          ['Buscar fuentes…', 'Filtra por nombre o descripción.'],
          ['Nueva fuente de datos', 'Abre el formulario para subir un archivo o conectar una base de datos.'],
          ['Cada fuente', 'Icono de tipo (archivo o base de datos), nombre, estado (**Conectada**, **Pendiente** o **Error**), la descripción, y el tamaño o el motor y servidor, con las filas.'],
        ] },
        { t: 'p', text: 'Sin fuentes verás «Aún no hay fuentes de datos»; sin fuente elegida, a la derecha «Ninguna fuente seleccionada».' },

        { t: 'h2', id: 'upload', text: 'Subir un archivo' },
        { t: 'img', src: 'archivos-02-nueva-fuente', size: [2880, 1800], alt: 'Panel Nueva fuente de datos con las opciones Subir archivo y Base de datos y la zona para arrastrar el archivo', caption: 'Nueva fuente de datos: un archivo o una base de datos.' },
        { t: 'steps', items: [
          'Pulsa **«Nueva fuente de datos»** y deja elegido **«Subir archivo»**.',
          'Arrastra el archivo a la zona o haz clic para buscarlo. Formatos: CSV, Excel (.xlsx/.xls), Parquet y JSON.',
          'Si quieres, escribe **Nombre (opcional)** (por defecto, el del archivo) y **Descripción (opcional)**. La X junto al archivo lo quita.',
          'Pulsa **«Subir archivo»**. La fuente nueva aparece primera en la lista y se abre.',
        ] },

        { t: 'h2', id: 'database', text: 'Conectar una base de datos' },
        { t: 'p', text: 'Con **«Base de datos»** el formulario pide **Nombre de la fuente**, **Descripción**, **Motor** (PostgreSQL, MySQL / MariaDB, SQL Server, Oracle o MongoDB), **Host**, **Puerto**, **Base de datos**, **Usuario** y **Contraseña**. Pulsa **«Crear conexión»**: StockAI la prueba al momento, así que la fuente abre diciendo si funciona y, si no, en qué paso falló. La guía completa está en [Fuentes SQL](/docs/integraciones/fuentes-sql).' },

        { t: 'h2', id: 'file-source', text: 'Un archivo abierto' },
        { t: 'p', text: 'Arriba: el nombre (el lápiz lo **renombra**; Enter guarda, Escape cancela), el estado y el nombre original del archivo, y la papelera para **eliminar**. Debajo, **Tamaño**, **Filas**, **Columnas** y **Tipo**. Un archivo tiene cuatro pestañas:' },
        { t: 'dl', items: [
          ['Vista previa', 'Las primeras 100 filas («Mostrando N filas (primeras 100)»). En un Excel con varias hojas, un botón por hoja. **Actualizar** vuelve a leerlo.'],
          ['Editar columnas y filas', 'Una tabla editable (ver abajo).'],
          ['Análisis', 'Un análisis estadístico por producto (ver abajo).'],
          ['Reemplazar archivo', 'Sube un archivo nuevo en lugar del actual: «El nombre y el ID se mantienen.».'],
        ] },

        { t: 'h3', id: 'edit', text: 'Editar columnas y filas' },
        { t: 'img', src: 'archivos-03-editar', size: [2880, 1800], alt: 'Pestaña Editar columnas y filas con la tabla editable y el botón Guardar como nuevo', caption: 'Lo que edites se guarda como un archivo nuevo; el original no cambia.' },
        { t: 'steps', items: [
          'Abre **«Editar columnas y filas»**. Escribe sobre cualquier celda para cambiarla.',
          'Usa **Añadir fila**, **Eliminar fila**, **Renombrar columna**, **Eliminar columna** o **Columna nueva** según necesites.',
          'Escribe el **Nombre del nuevo archivo** (por defecto «{nombre} (editado)»).',
          'Pulsa **«Guardar como nuevo»**. Verás «Guardado como un archivo nuevo» y la copia se abre en la lista.',
        ] },
        { t: 'note', tone: 'info', title: 'El original no se toca', text: 'Editar nunca cambia el archivo de origen: siempre crea uno nuevo. Si el archivo es demasiado grande para editar en el navegador, la pestaña lo dice: edítalo fuera de línea y vuelve a subirlo.' },

        { t: 'h3', id: 'analysis', text: 'Análisis' },
        { t: 'img', src: 'archivos-04-analisis', size: [2880, 1800], alt: 'Pestaña Análisis con el mapeo de columnas y la tabla resumen por producto con tendencia, estacionalidad y tipo de demanda', caption: 'Un resumen por producto; haz clic en una fila para el detalle.' },
        { t: 'steps', items: [
          'En **Mapeo de columnas** elige la **Columna de fecha**, la **Columna objetivo** (lo vendido) y la **Columna de grupo / SKU** («Ninguna (serie única)» si el archivo es un solo producto). StockAI propone las que reconoce.',
          'Si quieres, limita las fechas con **Desde (opcional)** y **Hasta (opcional)**.',
          'Pulsa **«Analizar»**. En archivos grandes tarda un momento.',
          'Lee la tabla por producto (observaciones, media, variabilidad, tendencia y dirección, estacionalidad, estacionariedad y tipo de demanda) y haz clic en una fila.',
        ] },
        { t: 'p', text: 'El detalle de un producto trae la **Serie temporal** con sus valores atípicos (se pueden mostrar u ocultar, con fecha, valor, z-score y motivo), los paneles **Distribución**, **Estacionalidad**, **Tendencia** y **Estacionariedad**, la **Descomposición STL** (tendencia, estacionalidad y residuo), la **Autocorrelación** y la **Clasificación de demanda** (por ejemplo intermitente o errática, con su ADI y CV²). **Atrás** vuelve a la tabla. Es diagnóstico: no cambia nada del archivo.' },

        { t: 'h3', id: 'replace-delete', text: 'Reemplazar y eliminar' },
        { t: 'steps', items: [
          'Abre **«Reemplazar archivo»**, elige en **«Cómo usar el archivo nuevo»** y suelta el archivo. **Agregar ventas** (la opción de siempre) es para un archivo con los días nuevos o un producto nuevo: los días nuevos se suman, un día que ya estaba se actualiza y nada se borra; al terminar dice cuántas filas entraron, cuántas se actualizaron y cuántos productos son nuevos. **Reemplazar todo** es para un archivo corregido con todo el historial: reemplaza los datos actuales.',
          'Para eliminar, pulsa la **papelera** y confirma «Eliminar "…"? Esto no se puede deshacer.».',
        ] },
        { t: 'note', tone: 'warn', title: 'Un archivo usado por un pronóstico no se borra', text: 'Si alguna corrida (aunque esté archivada) se entrenó con esa fuente, eliminarla se rechaza con «No se puede eliminar: esta fuente de datos la usan N sesiones…»: las corridas se guardan para siempre con sus datos. Al reemplazar un archivo, el anterior no se borra: se guarda aparte.' },

        { t: 'h2', id: 'sql-source', text: 'Una base de datos abierta' },
        { t: 'p', text: 'Arriba está **«Probar conexión»**: muestra el resultado por etapas, así un fallo siempre dice dónde ocurrió, y actualiza el estado de la fuente. Tiene dos pestañas (una fuente MongoDB solo tiene **Conexión**: la lee la sincronización de inventario):' },
        { t: 'dl', items: [
          ['Editor de consultas', 'Escribe un `SELECT` y pulsa **Ejecutar**: ves las filas por páginas, el tiempo que tardó y si hay más. **Guardar consulta** la deja como la consulta de la fuente. **Descargar Excel** y **Exportar CSV** bajan el resultado completo. **Usar como dataset** guarda el resultado completo como un archivo para entrenar, que aparece en Mis ventas. El botón del esquema muestra u oculta tablas y columnas. Mientras la conexión no esté establecida, la pestaña pide probarla primero.'],
          ['Conexión', 'Cambia los datos de conexión (deja la contraseña en blanco para conservarla) y pulsa **Guardar cambios**: se prueba de inmediato. Desde aquí también se enlaza la sincronización de inventario.'],
        ] },
        { t: 'h3', id: 'sales-sync', text: 'Mantener las ventas al día' },
        { t: 'p', text: 'En una base SQL con la consulta de ventas ya guardada (**«Guardar consulta»**), la tarjeta **«Mantener las ventas al día»** conecta esas ventas para siempre: StockAI lee la consulta completa una vez y después, cada cierto tiempo, vuelve a leer solo los últimos días. Entran las ventas nuevas, las correcciones y las anulaciones, sin que nadie suba archivos. ¿No sabes qué consulta escribir? El **«Asistente de ventas»** (**«Buscar mis ventas»**) revisa tus tablas sin modificar nada y te propone una (ver [Fuentes SQL](/docs/integraciones/fuentes-sql#query)).' },
        { t: 'dl', items: [
          ['Columna de fecha', 'La que dice de qué día es cada venta; **«Detectarla sola»** la busca por ti.'],
          ['Revisar la base', 'Cada cuánto vuelve a leer: de cada hora a una vez al día.'],
          ['Volver a leer', 'Cuántos días hacia atrás relee cada vez (de 3 a 90): cubren las correcciones y las ventas registradas tarde. Lo anterior a esa ventana no se toca.'],
          ['Actualizar el pronóstico cuando lleguen ventas nuevas', 'Recalcula con los modelos ya entrenados (minutos, no horas). Si todavía no entrenaste con estos datos, empieza con el primer entrenamiento.'],
        ] },
        { t: 'p', text: '**«Conectar y cargar ventas»** hace la primera carga (con millones de filas puede tardar unos minutos) y crea el archivo **«{nombre} (en vivo)»**, que entrenas en [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas) como cualquier otro. Desde ahí la tarjeta muestra el estado («Al día: ventas hasta el …», «La última lectura falló», «Detenida: necesita que alguien la revise»), la última lectura correcta, el último cambio recibido, la próxima lectura y las filas guardadas, con **«Sincronizar ahora»**, **«Pausar»** / **«Reanudar»** y **«Dejar de sincronizar»** (los datos ya cargados y los pronósticos hechos con ellos se quedan; solo dejan de actualizarse). Si una lectura trae de pronto muchas menos filas, se rechaza y se conserva el historial.' },
        { t: 'p', text: 'Activarla es para analistas y administradores; un usuario de solo lectura ve la tarjeta con ese aviso.' },
        { t: 'note', tone: 'info', title: 'Solo lectura', text: 'StockAI se conecta a tu base solo para leer: nunca crea, cambia ni borra nada en ella. Las columnas de la fuente son las que pongas en el `SELECT`; para editar a mano, hazlo sobre un archivo cargado.' },

        { t: 'p', text: 'Cuando la fuente está lista, entrénala desde [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas). Si un archivo se rechaza, revisa [Archivo rechazado](/docs/solucion-de-problemas/archivo-rechazado).' },
      ],
    },
    'tutorial-datos-y-analisis/pronosticos': {
      title: 'Pronósticos',
      description: 'El pronóstico de cada producto: cuánto se espera vender, hasta cuándo alcanza tu stock y qué pedir, en la vista comprador; y los modelos, sus errores, la calidad de los datos y la comparación entre corridas, en la vista técnica.',
      blocks: [
        { t: 'p', text: '[Pronósticos](app:/pronosticos) muestra el resultado de una corrida producto por producto: a la izquierda la lista, a la derecha el producto elegido con su gráfico y sus pestañas. Al abrirla se elige la corrida que usa la app para planificar (o la del enlace, si llegas desde el [Historial](/docs/tutorial-datos-y-analisis/historial)) y el producto más urgente.' },
        { t: 'img', src: 'pronosticos-01-comprador', size: [2880, 1800], alt: 'Pronósticos en vista comprador: lista de productos a la izquierda y, a la derecha, las tres respuestas y el gráfico de ventas y pronóstico', caption: 'Vista comprador: la lista, las tres respuestas y el gráfico.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Todos los roles ven los pronósticos y exportan. Excluir periodos atípicos y **«Actualizar con las ventas nuevas»** es para analistas y administradores.' },

        { t: 'h2', id: 'toolbar', text: 'La barra de arriba' },
        { t: 'dl', items: [
          ['Vista comprador / Vista técnica', 'El interruptor principal. La vista comprador muestra lo que sirve para comprar; la técnica agrega modelos, métricas, calidad y comparación. La pantalla recuerda tu elección, y `?view=tech` en el enlace abre la técnica.'],
          ['Pronóstico vs. realidad', 'Enlace a [Pronóstico vs. realidad](/docs/tutorial-datos-y-analisis/precision) (vista técnica).'],
          ['Exportar todos los productos', 'Vista técnica: un Excel con una hoja por producto (fecha, histórico, pronóstico y rango). Muestra el avance «N / M Productos…» y, si alguno falla, cuántos.'],
          ['Comparar', 'Vista técnica, con al menos dos corridas terminadas: compara corridas sobre el mismo gráfico (ver abajo).'],
          ['Actualización:', 'El selector de corrida. Las pruebas históricas llevan su marca; nunca se eligen solas.'],
          ['Actualizar', 'Vuelve a cargar los datos de la corrida abierta.'],
        ] },
        { t: 'p', text: 'Debajo pueden aparecer dos avisos: **«Actualizar con las ventas nuevas»** cuando ya subiste ventas más recientes que el pronóstico (crea un pronóstico nuevo con los mismos modelos, sin reentrenarlos, y deja este intacto), y el panel plegado con los **avisos de la corrida** (problemas que el motor encontró en tus datos al entrenar).' },

        { t: 'h2', id: 'list', text: 'La lista de productos' },
        { t: 'dl', items: [
          ['Buscar productos…', 'Por código o nombre. Arriba dice «N de M productos».'],
          ['Ordenar productos por', '**Urgencia** (primero lo que hay que pedir), **Impacto** (cantidad a pedir por costo) o **Precisión**.'],
          ['Cada fila', 'Código y nombre, el semáforo, la cantidad «a pedir» (o «Nada que pedir»), cuánto acierta el modelo («Acierta N%») y una mini curva del stock reciente.'],
        ] },

        { t: 'h2', id: 'buyer-view', text: 'Vista comprador' },
        { t: 'p', text: 'Arriba del producto: su código y nombre, el tipo de serie (por ejemplo intermitente o estable) y el semáforo. Si el motor encontró problemas en sus datos (poca historia, fechas faltantes, valores atípicos), aparecen aquí mismo. Debajo, tres respuestas:' },
        { t: 'dl', items: [
          ['Qué se espera vender', 'Las unidades totales de los próximos periodos.'],
          ['Hasta cuándo alcanza tu stock', 'La fecha en que se acaba, y si te quedarías días sin stock porque el proveedor tarda más en entregar. Sin stock cargado: «Sin datos de stock. Cárgalo en Inventario para ver cuándo se acaba.».'],
          ['Qué pedir', '«Pide N unidades» o «No hace falta pedir ahora», cuánto ya viene en camino, y el enlace **«Hacer el pedido»** a [Inventario](/docs/tutorial-inventario/inventario).'],
        ] },
        { t: 'p', text: 'El gráfico muestra las **ventas reales**, la línea **Hoy**, el pronóstico **Probable** con su rango **Bajo**–**Alto**, el día en que **se agota** el stock y el **plazo del proveedor**. Pasa el cursor para ver cada valor. Debajo, la confianza (alta, media o baja), «Suele acertar ±N unidades por periodo» y el error promedio.' },
        { t: 'p', text: 'Arriba del gráfico: **Granularidad** (los botones **D**, **W**, **M**, **Q** y **Y**: ver por día, semana, mes, trimestre o año), **Exportar** (ver abajo) y **Pantalla completa**.' },

        { t: 'h2', id: 'tabs', text: 'Las pestañas del producto' },
        { t: 'p', text: 'La vista comprador tiene **Pronóstico**, **Cómo se vende** e **Inventario**; la técnica agrega **Métricas** y **Calidad**.' },
        { t: 'img', src: 'pronosticos-02-como-se-vende', size: [2880, 1800], alt: 'Pestaña Cómo se vende con la tendencia, el promedio por día de la semana y la distribución de ventas', caption: 'Cómo se vende: tendencia, patrón semanal o mensual y reparto de ventas.' },
        { t: 'dl', items: [
          ['Cómo se vende', '**¿Está creciendo de verdad?** (la venta sin el sube y baja habitual: si sube, creces), **Promedio por día de la semana** o **Promedio por mes** (botones Por día / Por mes; sirve para decidir qué día recibir mercadería, no es una predicción) y **Cuánto vendes por período** (el reparto de tus ventas; la cola derecha son los picos que tu stock debe aguantar).'],
          ['Inventario', 'El mensaje de acción (pedir, pedir pronto, sobrestock, todo bien o sin datos), Stock actual, Cobertura, Punto de reorden, Stock de seguridad, Riesgo de quiebre y Costo de almacenamiento. Si la corrida lo calculó: **«Comprando así, este producto habría…»** (demanda atendida, periodos sin stock e inventario promedio contra pedir como siempre) y de dónde sale el colchón de seguridad.'],
          ['Métricas', 'Vista técnica. Cada modelo evaluado con Tipo, MAE, RMSE, Error promedio, Sesgo, Folds y **Costo** (lo que costaría equivocarse, contando que quedarse sin producto cuesta más que sobrar: es la columna que elige al ganador, marcado **MEJOR**). Se ve como **Tabla** o **Mapa de calor** y se exporta a CSV o Excel.'],
          ['Calidad', 'Vista técnica. Puntuación de calidad, Registros, Valores atípicos, Datos faltantes y los avisos de la serie; **Ver** despliega el análisis estadístico detallado.'],
        ] },
        { t: 'img', src: 'pronosticos-03-inventario', size: [2880, 1800], alt: 'Pestaña Inventario con el mensaje de acción y los indicadores de stock, cobertura, punto de reorden y stock de seguridad', caption: 'Inventario: la recomendación y sus números.' },

        { t: 'h2', id: 'spikes', text: 'Excluir un periodo atípico' },
        { t: 'p', text: 'Debajo del gráfico está **«Periodos atípicos excluidos»**. Sirve para que un pedido único o una promoción que no se repetirá no infle el pronóstico.' },
        { t: 'steps', items: [
          'Pulsa **«Excluir un periodo»** (o «Excluir {fecha}» junto a un valor atípico detectado).',
          'Elige **Desde**, **Hasta** y el **Motivo**: Pedido único, Promoción que no se repetirá, Recuperación tras faltante, Error en los datos, Evento externo u Otro (con **Detalle** obligatorio).',
          'Pulsa **«Excluir del cálculo base»**. La línea queda registrada con quién y por qué; **Deshacer** la quita.',
        ] },
        { t: 'note', tone: 'info', title: 'No se reentrena solo', text: 'El periodo se reemplaza por el valor típico de sus vecinos la próxima vez que entrenes o actualices el pronóstico; hasta entonces la línea dice «se aplica en el próximo entrenamiento». El archivo original no cambia.' },

        { t: 'h2', id: 'band', text: 'El rango probable' },
        { t: 'p', text: 'El botón «Rango probable» enciende y apaga la nube de incertidumbre alrededor del pronóstico. Se dibuja como tres anillos, uno dentro del otro:' },
        { t: 'table', head: ['Anillo', 'Qué cubre'], rows: [
          ['Rango amplio', 'Del percentil 5 al 95 de lo que podría venderse.'],
          ['Rango probable', 'Del percentil 10 al 90. Es el que aparece en la leyenda.'],
          ['Zona central', 'Del percentil 25 al 75.'],
        ] },
        { t: 'p', text: 'El rango no es una fórmula de libro: sale de los errores reales que cometió el pronóstico cuando lo probamos sobre tu propio historial. Es el mismo rango con el que se calcula el [stock de seguridad](/docs/conceptos/stock-de-seguridad).' },
        { t: 'note', tone: 'info', text: 'Si un modelo no guardó rango, el botón queda apagado y al lado dice «(sin rango)».' },
        { t: 'h2', id: 'accuracy-vs-reliability', text: 'Precisión y Confiabilidad no son lo mismo' },
        { t: 'dl', items: [
          ['Precisión', 'Qué tan cerca estuvo el modelo elegido de acertar cuando lo probamos sobre datos que no vio al entrenar. Es uno menos su error (WAPE), en porcentaje.'],
          ['Confiabilidad', 'Alta, Media o Baja: qué tan sólidos son los datos sobre los que se calculó el pronóstico. Un historial corto o irregular baja la confiabilidad aunque la precisión de las pruebas sea buena.'],
          ['Rango de ventas', 'El mínimo y el máximo que de verdad vendiste. No es una predicción: es tu historial.'],
        ] },
        { t: 'p', text: 'Mira las dos juntas. Una precisión alta con confiabilidad baja significa que el modelo acertó en pocas pruebas sobre poca historia.' },
        { t: 'h2', id: 'how-it-sells', text: 'Cómo se vende' },
        { t: 'shot', key: 'pattern', alt: 'Pestaña Cómo se vende con la tendencia descontada de temporada y los promedios por día de la semana' },
        { t: 'p', text: 'Esta pestaña mira solo tu historial; ningún modelo interviene. Responde tres preguntas:' },
        { t: 'ul', items: [
          '**«¿Está creciendo de verdad?»**: dos líneas, la venta tal cual y la misma venta con el sube y baja de siempre descontado. Si la gruesa sube, el crecimiento es real.',
          '**Por día de la semana o por mes**: el promedio de lo vendido cada lunes, cada martes… o cada mes. Necesita al menos 8 semanas de historial para los días y 12 meses para los meses.',
          '**Cuánto vendes por período**: cuántas veces caíste en cada rango de venta. La cola derecha son los picos que tu stock tiene que aguantar.',
        ] },
        { t: 'h2', id: 'inventory-tab', text: 'La pestaña Inventario' },
        { t: 'p', text: 'Muestra el estado de stock del producto y, al pie, «Qué habría pasado comprando así»: repite tu forma de comprar sobre las ventas que ya ocurrieron y la compara con pedir lo mismo que la vez anterior.' },
        { t: 'h2', id: 'technical-view', text: 'Vista técnica' },
        { t: 'img', src: 'pronosticos-04-tecnica', size: [2880, 1800], alt: 'Pronósticos en vista técnica con los selectores de modelo, el gráfico, las estadísticas y las pestañas Métricas y Calidad', caption: 'La vista técnica agrega modelos, estadísticas y pestañas de análisis.' },
        { t: 'ul', items: [
          'En el encabezado, la **Precisión** del modelo con el que se dibuja el gráfico, y en la línea del tipo de serie, registros y puntuación de calidad.',
          '**Detalles de la corrida**: un desplegable con cómo se produjo el pronóstico y qué habría hecho la política de compra.',
          'Sobre el gráfico: **Gráfico** (Línea o Barra), **Modelo** (ver la curva de otro modelo) y **Rango probable** (mostrar u ocultar la banda).',
          'Dos filas de cifras: Promedio de ventas, Rango de ventas y Confiabilidad; Variabilidad, Puntos históricos, Pasos de forecast, Error promedio del elegido y Mejor modelo.',
          'Al pie: frecuencia original, vista aplicada, puntos de historia y pronóstico, modelo, y cuántos huecos y valores atípicos se detectaron.',
        ] },

        { t: 'h2', id: 'metrics', text: 'La pestaña Métricas (vista técnica)' },
        { t: 'p', text: 'Lista todos los modelos que corrieron sobre ese producto, ordenados por **Costo**: lo que costaría equivocarse con cada uno, contando un faltante como tres veces más caro que un sobrante. El primero lleva la etiqueta «MEJOR». Por eso el ganador puede no ser el de menor WAPE. Ver [Cómo compiten los modelos](/docs/conceptos/como-compiten-los-modelos).' },
        { t: 'p', text: 'Los modelos aparecen como «Modelo 1», «Modelo 2»… y la numeración es la misma en toda la app. Las referencias —«Referencia (último valor)», «Referencia (temporada)» y «Referencia (promedio)»— son la vara a superar y nunca ganan.' },
        { t: 'h2', id: 'export', text: 'Exportar' },
        { t: 'img', src: 'pronosticos-05-exportar', size: [2880, 1800], alt: 'Menú Exportar abierto con CSV, PNG, PDF y Excel', caption: 'Exporta el producto abierto en cuatro formatos.' },
        { t: 'dl', items: [
          ['CSV — datos del gráfico', 'Las fechas con ventas y pronóstico.'],
          ['PNG — imagen del gráfico', 'La imagen tal como se ve.'],
          ['PDF — informe completo', 'Gráfico, estadísticas y desempeño de los modelos.'],
          ['Excel (.xlsx)', 'Hojas de resumen, pronóstico y métricas.'],
        ] },

        { t: 'h2', id: 'compare', text: 'Comparar corridas' },
        { t: 'img', src: 'pronosticos-06-comparar', size: [2880, 1800], alt: 'Comparación de varias actualizaciones sobre un mismo gráfico con su tabla de modelo, horizonte y precisión', caption: 'Hasta seis corridas sobre el mismo eje de tiempo.' },
        { t: 'steps', items: [
          'Pasa a la **Vista técnica** y pulsa **«Comparar»**.',
          'En **«Agregar una actualización»** elige otra corrida (hasta 6 a la vez, incluida «la que estás viendo»).',
          'Elige el **Producto** o «Todos los productos (total)» y el **Periodo**.',
          'Lee el gráfico (con las **Ventas reales**) y la tabla con Actualización, Modelo, Horizonte y Precisión. **Solo** deja una serie, **Mostrar todas** las vuelve a mostrar; **Ver todo el historial** / **Enfocar el pronóstico** cambian el rango.',
          'Vuelve a pulsar **«Comparar»** para salir.',
        ] },

        { t: 'h2', id: 'empty', text: 'Si no hay pronósticos' },
        { t: 'p', text: 'Sin corridas, la lista dice «Todavía no hay productos que analizar» con **«Cargar historial de ventas»**, que lleva a [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas). Si una parte de los resultados no carga, un aviso nombra qué falta y ofrece reintentar.' },
        { t: 'p', text: 'Más contexto: [Cómo compiten los modelos](/docs/conceptos/como-compiten-los-modelos), [Granularidad](/docs/conceptos/granularidad) y [El semáforo](/docs/conceptos/semaforo).' },
      ],
    },
    'tutorial-datos-y-analisis/precision': {
      title: 'Pronóstico vs. realidad',
      nav: 'Pronóstico vs. realidad',
      description: 'Compara lo que predijo una corrida terminada con lo que de verdad se vendió después, con un veredicto en palabras, el error por producto y una prueba histórica para medir sin esperar al futuro.',
      blocks: [
        { t: 'p', text: 'La pantalla [Pronóstico vs. realidad](app:/precision) responde una sola pregunta: **¿le puedo creer a este pronóstico?** Toma una corrida terminada, busca entre tus archivos de ventas los que tienen ventas reales de las fechas que esa corrida pronosticó y mide la diferencia. Todo el cálculo lo hace el motor de pronósticos; la pantalla lo muestra y lo dice en palabras.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Todos los roles ven la comparación. Solo **analista** y **administrador** pueden iniciar una prueba histórica; un usuario de solo lectura ve en su lugar «Una persona con rol de analista o administrador puede iniciar una prueba histórica.».' },
        { t: 'img', src: 'precision-01-pantalla', size: [2880, 1800], alt: 'Pantalla Pronóstico vs. realidad con los selectores Corrida y Comparar con, el resumen de la corrida y el aviso Todavía no hay ventas posteriores', caption: 'Recién entrenada, una corrida todavía no tiene ventas reales con qué compararse: la pantalla lo explica y ofrece la prueba histórica.' },

        { t: 'h2', id: 'selectors', text: 'Elegir qué comparar' },
        { t: 'dl', items: [
          ['Corrida:', 'Todas tus corridas terminadas, también las archivadas (marcadas «(Archivada)») y las pruebas históricas (marcadas «(Prueba histórica)»), de la más nueva a la más vieja. Al abrir la pantalla se elige la corrida del enlace (`?session=`), si no la que usa la app para planificar, y si no la más reciente.'],
          ['Comparar con:', 'El archivo de ventas reales. Por defecto **«Automático (el archivo que más coincide)»**: StockAI escoge el archivo cuyas fechas cubren mejor el periodo pronosticado. Puedes forzar cualquier otro, nuevo o antiguo; cada opción muestra su nombre y el rango de fechas que contiene.'],
        ] },
        { t: 'p', text: 'Debajo de los selectores, una tarjeta resume la corrida: **«Esta corrida pronosticó del … al … (N días/semanas/meses)»** y **«Se entrenó con "archivo", con datos del … al …»**. Si la corrida es una prueba histórica lo dice: «Es una prueba histórica: se entrenó sin los últimos N periodos y se compara con el archivo completo.».' },

        { t: 'h2', id: 'tracking-cards', text: 'Las dos tarjetas automáticas' },
        { t: 'p', text: 'Aparecen solo cuando tienen algo que decir; si no, no se muestran.' },
        { t: 'dl', items: [
          ['Seguimiento automático', 'Compara el error de la corrida contra las ventas reales con el error que tuvo al entrenar. Dice «El pronóstico está rindiendo N% peor que cuando se entrenó.», «El pronóstico se mantiene en línea con su precisión de entrenamiento.», que aún hay muy pocas ventas para juzgar, o que la corrida no guardó una precisión de entrenamiento. Se actualiza sola cuando subes ventas nuevas. **Es un aviso: nada se reentrena automáticamente.**'],
          ['Valor de tus ajustes al pronóstico', 'Solo si alguien ajustó a mano el pronóstico de esta corrida (en [Consenso](/docs/tutorial-datos-y-analisis/consenso) o en Pronósticos). Compara cada ajuste con el pronóstico del modelo sin tocar sobre las mismas ventas reales: «Tus ajustes mejoraron/empeoraron el error del pronóstico en N%», en cuántos puntos quedó más cerca o más lejos, y la dirección del error (modelo → ajuste). Con más de una persona o más de un motivo de ajuste, lo desglosa por persona y por motivo. Si todavía no llegan ventas de esos periodos, dice cuántos ajustes esperan medición.'],
        ] },

        { t: 'h2', id: 'verdict', text: 'El veredicto y los indicadores' },
        { t: 'p', text: 'Cuando hay ventas reales que comparar, una tarjeta dice con qué archivo se comparó («Comparado con "…" (cargado el …), con ventas hasta el …»), cuántos de los periodos pronosticados se pudieron comparar, y el veredicto:' },
        { t: 'table', head: ['Veredicto', 'Cuándo'], rows: [
          ['«Tus pronósticos están acertando»', 'Error ponderado (WAPE) de 20 % o menos.'],
          ['«Tus pronósticos sirven, pero con margen» — úsalos con un colchón de seguridad', 'WAPE entre 20 % y 40 %.'],
          ['«Tus pronósticos no están acertando» — revisa tus datos o vuelve a entrenar', 'WAPE por encima de 40 %.'],
          ['«Todavía hay muy pocos periodos para juzgar»', 'Menos de 5 puntos comparados: no se emite juicio.'],
        ] },
        { t: 'p', text: 'Debajo, la dirección del error: **«Tienden a pasarse»** (riesgo de sobrestock), **«Tienden a quedarse cortos»** (riesgo de quedarte sin stock) o **«Sin sesgo importante»**. Se considera sesgo cuando el pronóstico se aparta más de 10 % hacia un lado.' },
        { t: 'dl', items: [
          ['Error ponderado (WAPE)', 'Cuánto se equivocó el pronóstico, medido sobre las unidades vendidas. Menor es mejor. Es la cifra del veredicto.'],
          ['Error promedio (MAPE)', 'El error porcentual promedio de cada periodo; pesa igual a los productos grandes y a los chicos.'],
          ['Sesgo', 'Positivo: el pronóstico se pasó. Negativo: se quedó corto.'],
          ['Periodos comparados', 'Cuántos pares fecha-producto con pronóstico y venta real se compararon.'],
          ['Productos', 'Cuántos productos entraron en la comparación.'],
        ] },
        { t: 'p', text: 'Pasa el cursor sobre el nombre de un indicador para ver su explicación.' },

        { t: 'h2', id: 'chart-table', text: 'El gráfico y la tabla por producto' },
        { t: 'p', text: 'El gráfico **«Pronosticado vs. real»** dibuja la línea punteada del pronóstico y la línea continua de lo vendido. Pasa el cursor sobre un punto para ver la fecha y el valor. Al principio muestra **todos los productos** sumados.' },
        { t: 'p', text: 'La tabla **«Por producto (los que más fallaron, primero)»** trae, por producto: lo pronosticado, lo real, el error ponderado, el sesgo en número y en palabras («Pronóstico por encima de lo vendido», «Pronóstico por debajo de lo vendido», «Sin sesgo») y los periodos comparados. Si hay más productos de los que caben, al pie dice «Mostrando N de M productos.».' },
        { t: 'steps', items: [
          'Haz clic en la fila de un producto: queda resaltada y el gráfico pasa a «producto {código}», con su error y su sesgo encima.',
          'Pulsa **«Ver todos»** (arriba a la derecha del gráfico) para volver al total.',
        ] },
        { t: 'note', tone: 'info', title: 'Un dato que falta no es un cero', text: 'Si un producto no tiene venta registrada en una fecha, ese periodo no se compara y no cuenta como venta cero. La nota «N periodos no se compararon porque no hay venta registrada de ese producto en esa fecha.» te dice cuántos quedaron fuera.' },

        { t: 'h2', id: 'files', text: 'Tus archivos frente a este pronóstico' },
        { t: 'img', src: 'precision-03-archivos', size: [2880, 1800], alt: 'Lista desplegada de archivos con sus fechas, su coincidencia con el pronóstico y el botón Comparar', caption: 'Cada archivo dice si sus fechas cubren el periodo pronosticado.' },
        { t: 'p', text: 'Pulsa **«Tus N archivos frente a este pronóstico»** para desplegar todos tus archivos de ventas. Por cada uno: nombre (el que sirvió para entrenar lleva «con el que se entrenó»), **Fechas con datos** y **Coincidencia**:' },
        { t: 'dl', items: [
          ['Cubre todo', 'Sus fechas cubren todo el periodo pronosticado.'],
          ['Cubre una parte', 'Solo una parte de las fechas pronosticadas.'],
          ['Termina antes / Empieza después', 'No tiene ventas de las fechas pronosticadas.'],
          ['Sin fechas', 'No se pudieron leer las fechas del archivo.'],
          ['Otras columnas / Sin filas / No se pudo leer / Sin revisar aún', 'El archivo no tiene las columnas que usó la corrida, está vacío, no se pudo abrir o todavía no se revisó.'],
        ] },
        { t: 'p', text: 'El botón **«Comparar»** de cada fila hace lo mismo que elegir ese archivo en «Comparar con:».' },

        { t: 'h2', id: 'nothing-to-compare', text: 'Cuando no hay nada que comparar' },
        { t: 'p', text: 'La pantalla nunca queda en blanco: explica por qué no puede medir y qué hacer. Los casos son:' },
        { t: 'dl', items: [
          ['Todavía no hay ventas posteriores', 'Solo tienes el archivo con el que se entrenó y el pronóstico empieza después. Es lo normal justo después de entrenar.'],
          ['Las ventas nuevas no cubren el periodo pronosticado', 'El archivo elegido (o ninguno) tiene ventas de esas fechas. La lista de archivos muestra hasta dónde llega cada uno.'],
          ['Las fechas coinciden, pero no los productos', 'Revisa que los códigos de producto se escriban igual en los dos archivos.'],
          ['Ese archivo ya no está disponible', 'Elige otro de la lista.'],
          ['Esta corrida no tiene un pronóstico guardado', 'Elige otra corrida terminada.'],
          ['No pudimos leer las ventas posteriores', 'El archivo no tiene las mismas columnas que usó la corrida, o no se pudo abrir.'],
        ] },
        { t: 'p', text: 'Cada aviso trae dos botones: **«Subir ventas»** (te lleva a [Archivos](/docs/tutorial-datos-y-analisis/archivos)) y **«Hacer una prueba histórica»** (baja hasta la tarjeta de la prueba).' },

        { t: 'h2', id: 'backtest', text: 'Prueba histórica: medir sin esperar al futuro' },
        { t: 'img', src: 'precision-04-prueba-historica', size: [2356, 282], alt: 'Tarjeta Prueba histórica con el campo Ocultar los últimos y el botón Hacer la prueba', caption: 'La prueba histórica crea una corrida nueva; no toca tus archivos ni la corrida elegida.' },
        { t: 'p', text: 'Si no quieres esperar a que lleguen ventas nuevas, la prueba histórica oculta los últimos periodos de tus datos, pronostica con lo anterior y compara con lo que de verdad se vendió en esos periodos.' },
        { t: 'steps', items: [
          'Elige arriba la **Corrida** que quieres probar.',
          'En **«Ocultar los últimos»** escribe cuántos periodos ocultar (en la unidad de la corrida: días, semanas o meses; por defecto 4).',
          'Pulsa **«Hacer la prueba»**. El botón muestra «Iniciando…».',
          'Verás «Listo: empezó el cálculo con datos hasta el …». Tarda unos minutos; el enlace **«Ver el historial»** te lleva a [Historial](/docs/tutorial-datos-y-analisis/historial) para seguirla.',
          'Cuando termine, elígela en **«Corrida»** (aparece como «Prueba histórica: … (últimos N ocultos)») y verás la comparación.',
        ] },
        { t: 'note', tone: 'warn', title: 'Lo que se rechaza', text: 'La prueba se rechaza si el archivo con el que se entrenó la corrida ya no existe, si a la corrida le falta configuración, si pides ocultar más periodos de los que el pronóstico de esa granularidad alcanza, o si al ocultarlos quedaría muy poco historial. Cuenta como una corrida más en el límite de tu plan: si ya estás en el tope, se rechaza (nunca se borra nada para hacer espacio). Además guarda una copia recortada del archivo como un archivo más, con el nombre «… (until fecha)».' },
        { t: 'note', tone: 'info', title: 'No afecta tus compras', text: 'Las corridas de prueba histórica nunca se usan para planificar ni para el semáforo.' },

        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[Pronósticos](/docs/tutorial-datos-y-analisis/pronosticos): el pronóstico que aquí se evalúa, con un enlace directo a esta pantalla.',
          '[Historial](/docs/tutorial-datos-y-analisis/historial): todas las corridas, incluidas las pruebas históricas.',
          '[Cómo compiten los modelos](/docs/conceptos/como-compiten-los-modelos): la precisión que se mide al entrenar.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/plan-de-demanda': {
      title: 'Plan de demanda',
      description: 'Congela el plan de demanda (pronóstico + ajustes + demanda comprometida) como una versión, pásalo a aprobación, compara versiones y mide si el plan aprobado acertó más que el modelo.',
      blocks: [
        { t: 'p', text: 'La pantalla [Plan de demanda](app:/plan-de-demanda) es un registro formal del plan, al estilo de una reunión de S&OP: guardas una foto del plan actual, alguien con autoridad la aprueba o la rechaza, y cuando los periodos cierran se mide si el plan consensuado acertó más que el pronóstico estadístico.' },
        { t: 'note', tone: 'info', title: 'No cambia tus compras', text: 'La pantalla lo dice arriba: «Una versión es un registro y una medición: no cambia las recomendaciones de compra.». El semáforo y el Panel de compras siguen leyendo el pronóstico, los ajustes y los compromisos vigentes, no la versión aprobada.' },
        { t: 'img', src: 'plan-de-demanda-01-pantalla', size: [2880, 1800], alt: 'Pantalla Plan de demanda con el formulario Guardar el plan actual como versión y la lista de versiones', caption: 'Arriba el formulario para congelar el plan; debajo, las versiones guardadas con su estado.' },

        { t: 'h2', id: 'roles', text: 'Quién puede hacer qué' },
        { t: 'table', head: ['Acción', 'Quién'], rows: [
          ['Ver versiones, su detalle, su precisión y comparar', 'Todos los roles'],
          ['Guardar una versión, comentar y pasarla a aprobación', 'Analista y administrador'],
          ['Aprobar o rechazar', 'Administradores y analistas marcados como aprobadores (la misma marca que aprueba órdenes de compra, ver [Aprobaciones](/docs/tutorial-compras/aprobaciones))'],
        ] },
        { t: 'p', text: 'Un usuario de solo lectura ve el aviso «Puedes ver las versiones; guardarlas y pasarlas a aprobación es para analistas y administradores.» en lugar del formulario.' },

        { t: 'h2', id: 'what-is-frozen', text: 'Qué se congela en una versión' },
        { t: 'p', text: 'Por cada producto y periodo futuro, la versión guarda cuatro números:' },
        { t: 'dl', items: [
          ['Pronóstico', 'El pronóstico estadístico del modelo ganador de la corrida que usa la app para planificar.'],
          ['Ajustes', 'Los ajustes manuales vigentes sobre ese pronóstico (los que se hacen en [Consenso](/docs/tutorial-datos-y-analisis/consenso) o en Pronósticos).'],
          ['Comprometido', 'La demanda comprometida: pedidos de clientes que ya sabes que vienen.'],
          ['Plan', 'Pronóstico + ajustes + comprometido, nunca por debajo de cero. Es la cifra principal de la versión.'],
        ] },
        { t: 'p', text: 'Un producto que solo tiene compromisos (sin pronóstico) entra igual, con la marca **«solo compromisos»**.' },

        { t: 'h2', id: 'save', text: 'Guardar el plan actual como versión' },
        { t: 'dl', items: [
          ['Nombre', 'Hasta 120 caracteres. Si lo dejas vacío se usa el que aparece de ejemplo, «Plan {mes año}».'],
          ['Periodos a congelar (vacío = todos los futuros)', 'Cuántos periodos hacia adelante guardar, de 1 a 520, en la granularidad de la corrida. Vacío guarda todos los que tiene el pronóstico.'],
          ['Nota (opcional)', 'Hasta 1.000 caracteres; aparece debajo del título de la versión.'],
        ] },
        { t: 'steps', items: [
          'Escribe un nombre (o deja el sugerido), y si quieres el número de periodos y una nota.',
          'Pulsa **«Guardar versión»**.',
          'Verás «Versión «…» guardada como borrador.»: la versión aparece primera en la lista, en estado **Borrador**, y se abre su detalle.',
        ] },
        { t: 'note', tone: 'warn', title: 'Cuándo se rechaza', text: 'Hace falta una corrida terminada y activa: si no hay ninguna, o la corrida que usa la app está archivada o es una prueba histórica, no se guarda. También se rechaza si el plan es demasiado grande para guardarse como una sola versión (elige menos periodos) o si la empresa ya guarda el máximo de 1.000 versiones.' },

        { t: 'h2', id: 'versions', text: 'La lista de versiones' },
        { t: 'p', text: 'Cada versión muestra su nombre, su estado, «N periodos · primer – último · N productos», «Guardado por … el …» y el total del **Plan**. Si hay aprobadores, encima de la lista se lee cuántos son. El botón **«Ver detalle»** abre la versión debajo de la lista; **«Cerrar»** la cierra.' },
        { t: 'dl', items: [
          ['Borrador', 'Recién guardada. Se puede pasar a aprobación.'],
          ['En aprobación', 'Espera la decisión de un aprobador.'],
          ['Aprobado', 'Es el plan aprobado de la empresa. Solo hay uno a la vez.'],
          ['Rechazado', 'Rechazada con un motivo. Es definitivo para esa versión.'],
          ['Reemplazado', 'Estaba aprobada y otra versión se aprobó después.'],
        ] },

        { t: 'h2', id: 'detail', text: 'El detalle de una versión' },
        { t: 'img', src: 'plan-de-demanda-02-detalle', size: [2880, 1800], alt: 'Detalle de una versión con los totales Pronóstico, Ajustes, Comprometido y Plan, el plan por periodo y los productos', caption: 'El detalle: totales, plan por periodo, productos, historial y la zona de aprobación.' },
        { t: 'ul', items: [
          'Los cuatro totales: **Pronóstico**, **Ajustes**, **Comprometido** y **Plan**.',
          '**Plan por periodo**: una tabla con los mismos cuatro números por periodo.',
          '**Productos**: los productos de la versión, ordenados de mayor a menor plan, 20 a la vez («Mostrando 20 de N productos.»). El buscador **«Buscar SKU»** filtra por código.',
          '**Precisión del plan aprobado**: solo en versiones aprobadas o reemplazadas (ver abajo).',
          '**Historial**: quién la guardó, la pasó a aprobación, la aprobó, la rechazó o comentó, con la fecha y el comentario. Una aprobación de la única persona con autoridad queda marcada «Autoaprobada: era la única persona con autoridad para aprobar.».',
        ] },

        { t: 'h2', id: 'sign-off', text: 'Pasar a aprobación, aprobar o rechazar' },
        { t: 'p', text: 'Al pie del detalle (solo analistas y administradores) está el campo **Comentario** con los botones que corresponden al estado de la versión.' },
        { t: 'steps', items: [
          'En una versión **Borrador**, pulsa **«Pasar a aprobación»** y confirma. El aviso recuerda: «Los números de la versión ya están congelados; para cambiarlos guarda una versión nueva.».',
          'Un aprobador abre la versión **En aprobación**, escribe si quiere un comentario y pulsa **«Aprobar»** o **«Rechazar»**.',
          'Al aprobar, confirma «¿Aprobar «…»?»: pasa a ser el plan aprobado y la versión aprobada anterior queda **Reemplazado**.',
          'Para rechazar, escribe primero el motivo en **Comentario** (al menos 3 caracteres; si no, la pantalla pide «Escribe en el comentario por qué rechazas el plan.») y confirma. El rechazo es definitivo para esa versión.',
        ] },
        { t: 'img', src: 'plan-de-demanda-03-aprobacion', size: [2880, 1800], alt: 'Zona de aprobación con el campo Comentario y los botones Comentar y Pasar a aprobación', caption: 'Los botones cambian según el estado de la versión.' },
        { t: 'p', text: 'El botón **«Comentar»** agrega el texto al historial sin cambiar el estado; sirve en cualquier estado.' },
        { t: 'note', tone: 'warn', title: 'Nadie aprueba lo suyo', text: 'Quien pasó la versión a aprobación no puede aprobarla si existe otro aprobador: el botón queda desactivado y aparece «Tú pasaste esta versión a aprobación: debe aprobarla otra persona con autoridad.». Si es la única persona con autoridad, puede aprobarla y el historial lo marca como autoaprobada. Quien no es aprobador ve «No tienes autoridad para aprobar planes…».' },

        { t: 'h2', id: 'accuracy', text: 'Precisión del plan aprobado' },
        { t: 'p', text: 'En una versión aprobada o reemplazada, StockAI compara el plan y el pronóstico estadístico con lo que se vendió, en los mismos productos y periodos ya cerrados. Muestra **Error del plan (WAPE)**, **Error del modelo (WAPE)**, **Sesgo del plan** y **Sesgo del modelo**, el veredicto («El plan consensuado acertó más que el modelo: N% menos error.», «…acertó menos que el modelo.», «…acertaron prácticamente igual.» o «muy pocos datos») y los **Productos con más error del plan**.' },
        { t: 'p', text: 'Mientras no se pueda medir lo dice: ningún periodo ha cerrado todavía (y cuándo cierra el primero), cerraron periodos pero no hay ventas cargadas para ellos, o aún no hay un archivo de ventas que los cubra. Los puntos sin venta registrada no cuentan como cero, y los productos planificados solo con compromisos no se comparan porque no tienen pronóstico estadístico.' },

        { t: 'h2', id: 'compare', text: 'Comparar dos versiones' },
        { t: 'img', src: 'plan-de-demanda-04-comparar', size: [2880, 1800], alt: 'Tarjeta Comparar dos versiones con los selectores Versión A y Versión B', caption: 'Compara qué productos cambiaron entre dos versiones.' },
        { t: 'steps', items: [
          'En **«Versión A (antes)»** y **«Versión B (después)»** elige dos versiones distintas (por defecto, la penúltima y la última).',
          'Pulsa **«Comparar»**.',
          'Lee el resumen: «N productos cambiaron en los N periodos que ambas cubren. Total: A → B.», y debajo cada producto con **Plan A**, **Plan B** y el cambio en unidades y en %. Los productos que están en una sola versión llevan «solo en A» o «solo en B».',
        ] },
        { t: 'p', text: 'Con menos de dos versiones la tarjeta dice «Guarda al menos dos versiones para compararlas.». Si no comparten ningún periodo: «Estas versiones no cubren ningún periodo en común.».' },

        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[Consenso](/docs/tutorial-datos-y-analisis/consenso): donde se proponen y aprueban los ajustes que entran en el plan.',
          '[Pronóstico vs. realidad](/docs/tutorial-datos-y-analisis/precision): la precisión del pronóstico estadístico por corrida.',
          '[Pronósticos](/docs/tutorial-datos-y-analisis/pronosticos): el pronóstico del que sale la columna Pronóstico.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/consenso': {
      title: 'Consenso de pronóstico',
      nav: 'Consenso',
      description: 'Ventas, finanzas y operaciones proponen ajustes al pronóstico estadístico con su motivo; la regla de tu empresa los convierte en un consenso, un aprobador lo publica y, cuando llegan las ventas reales, se mide quién acertó.',
      blocks: [
        { t: 'p', text: 'La pantalla [Consenso](app:/consenso) es el proceso de S&OP para el pronóstico: cada función (Ventas, Finanzas, Operaciones) dice cuánto subiría o bajaría la demanda de un producto en un periodo y por qué. Cada versión queda guardada con quién, cuándo y por qué. La **regla** de tu empresa convierte esos ajustes en un consenso; un aprobador lo publica, y solo entonces la planificación lo lee.' },
        { t: 'note', tone: 'info', title: 'Nada cambia hasta que se publica', text: 'Arriba lo dice la pantalla: nada de esto cambia una recomendación de compra hasta que un aprobador publica un consenso. Sin nada publicado, StockAI calcula exactamente como antes. El motor de pronósticos no se reentrena: el consenso se aplica encima.' },
        { t: 'p', text: 'Arriba eliges el **Pronóstico** (la corrida terminada sobre la que se trabaja; por defecto la que usa la app para planificar). Si no hay ninguna, la pantalla dice «Aún no hay un pronóstico completado sobre el cual armar un consenso.». Debajo están las cuatro pestañas: **Ajustes**, **Consenso**, **Precisión** y **Regla**.' },

        { t: 'h2', id: 'roles', text: 'Quién puede hacer qué' },
        { t: 'table', head: ['Acción', 'Quién'], rows: [
          ['Ver todas las pestañas', 'Todos los roles'],
          ['Enviar ajustes', 'Analistas asignados a esa función en la pestaña Regla; un administrador puede hablar por cualquiera'],
          ['Proponer un consenso, actualizar la evidencia', 'Analista y administrador'],
          ['Aprobar y publicar, rechazar, retirar', 'Administradores y aprobadores designados'],
          ['Cambiar la regla y quién habla por cada función', 'Solo administrador'],
        ] },

        { t: 'h2', id: 'adjustments', text: 'Pestaña Ajustes' },
        { t: 'dl', items: [
          ['Producto (código)', 'El código del producto tal como está en tus ventas.'],
          ['Hablas por', 'La función en cuyo nombre envías el ajuste. Solo aparecen las funciones a las que estás asignado.'],
          ['Desde / Hasta', 'El periodo que cubre el ajuste. Por defecto, hoy.'],
          ['Ajuste (%)', '+10 sube la demanda un 10 %, -5 la baja un 5 %; hasta 2 decimales (acepta coma o punto).'],
          ['Motivo', 'Promoción, Cambio de precio, Cliente nuevo, Cliente perdido, Estacionalidad, Problema de abastecimiento, Noticias del mercado, Error en los datos, Meta de presupuesto, Restricción de capacidad u Otro.'],
          ['Nota (obligatoria si el motivo es «Otro»)', 'Hasta 300 caracteres.'],
        ] },
        { t: 'steps', items: [
          'Escribe el código del producto.',
          'Elige por qué función hablas, el periodo, el porcentaje y el motivo.',
          'Pulsa **«Enviar ajuste»** (se activa cuando hay un código).',
          'Verás «Ajuste de {función} guardado para {código}.» y el ajuste aparece en **Ajustes vigentes**.',
        ] },
        { t: 'note', tone: 'info', title: 'Corregir es enviar de nuevo', text: 'Un ajuste de la misma función para el mismo periodo exacto reemplaza al anterior; el anterior no se borra, queda en el historial. Marca **«Mostrar todas las versiones»** para verlos todos: los reemplazados salen atenuados con «reemplazado».' },
        { t: 'p', text: 'La tabla **Ajustes vigentes** muestra Producto, Función, Periodo, Ajuste, Motivo (con la nota), Quién y cuándo, y Versión (el número de revisión). Si no estás asignado a ninguna función, en lugar del formulario verás «No hablas por ninguna función. Pide a un administrador que te asigne en la pestaña Regla.».' },

        { t: 'h2', id: 'consensus', text: 'Pestaña Consenso' },
        { t: 'p', text: '**«Consenso con la regla actual»** es una vista previa: «N periodos en N productos, a partir de N ajustes vigentes», la regla en una frase y una tabla con Producto, Periodo, **Consenso** (el porcentaje acordado), **Cómo se decidió** («Decide Ventas» o «Promedio ponderado») y **Lo que dijo cada función** (con «limitado por el tope» si una cifra se recortó). **«Ver más»** carga más periodos.' },
        { t: 'steps', items: [
          'Revisa la vista previa.',
          'Escribe un **Nombre de la versión** (vacío usa «Consenso {mes año}») y, si quieres, una **Nota**.',
          'Pulsa **«Proponer este consenso»**. Verás «Versión «…» propuesta. Queda congelada hasta que un aprobador decida.».',
          'Un aprobador abre la versión con **«Abrir»**, escribe un **Comentario de la decisión** si quiere, y pulsa **«Aprobar y publicar»** o **«Rechazar»** (rechazar pide un comentario de al menos 3 caracteres).',
        ] },
        { t: 'p', text: 'El detalle de una versión muestra la regla con la que se congeló (prioridad y topes, o pesos y topes), sus líneas y el historial (quién la propuso, aprobó, rechazó o retiró). Cuando hay un consenso publicado, arriba se lee en verde «Consenso publicado: «…». La planificación lo lee en lugar de los ajustes manuales de las mismas fechas.».' },
        { t: 'dl', items: [
          ['Propuesta', 'Congelada, esperando decisión.'],
          ['Publicada', 'Aprobada: la planificación la lee. Solo hay una a la vez; publicar otra reemplaza a la anterior, que queda guardada.'],
          ['Rechazada', 'Rechazada con el comentario. No cambia ninguna compra.'],
          ['Retirada', 'Estaba publicada y se retiró con **«Retirar»** (pide un motivo): la planificación vuelve al pronóstico estadístico y a los ajustes manuales.'],
          ['Reemplazada', 'Se publicó una versión más nueva.'],
        ] },
        { t: 'note', tone: 'warn', title: 'Cuándo no se puede aprobar', text: 'Si una función revisó su ajuste después de la propuesta, la versión ya no refleja lo vigente: «No se puede aprobar: propón el consenso de nuevo.». Si todos sus periodos ya pasaron, la pantalla lo avisa. Quien propone no aprueba lo suyo si existe otro aprobador; si es el único, queda la nota «Aprobada por quien la propuso: era el único aprobador de la empresa.».' },

        { t: 'h2', id: 'accuracy', text: 'Pestaña Precisión' },
        { t: 'p', text: '**«Valor agregado de cada ajuste»** compara, cuando llegan las ventas reales, el pronóstico estadístico, el ajustado y lo vendido. **Mejora** positiva significa que el ajuste se acercó más a la realidad que el modelo solo.' },
        { t: 'steps', items: [
          'Sube las ventas recientes en [Archivos](/docs/tutorial-datos-y-analisis/archivos).',
          'Pulsa **«Actualizar con las ventas reales»** (analista o administrador). Verás «Evidencia actualizada: N productos-periodos con ventas reales.» o el motivo por el que no se pudo medir.',
          'Lee las tablas: **Consensos publicados**, **Por función**, **Por persona**, **Por motivo** y **Por ajuste**. Cada una trae Puntos, Error estadístico, Error ajustado, Mejora y Veredicto (Mejoró, Empeoró, Sin diferencia, Pocos datos, Sin datos).',
        ] },
        { t: 'p', text: 'Sin ajustes, la pestaña dice «Todavía no hay ajustes ni consensos que medir.»; con ajustes pero sin ventas comparadas, «Aún no hay ventas reales comparadas…».' },

        { t: 'h2', id: 'rule', text: 'Pestaña Regla' },
        { t: 'dl', items: [
          ['Prioridad: decide la primera función que haya enviado un ajuste', 'Ordenas las tres funciones en **Posición 1, 2 y 3**. Para cada periodo manda la primera de la lista que haya enviado algo.'],
          ['Promedio ponderado con topes', 'Un **Peso** de 0 a 1000 por función. Solo cuentan las funciones que enviaron un ajuste; un peso de 0 es no votar.'],
          ['Tope a la baja (%, de 0 a -100) / Tope al alza (%, de 0 a 1000)', 'Cada cifra enviada se limita primero a estos topes.'],
          ['Quién habla por cada función', 'Casillas por persona y función. Un analista solo puede enviar ajustes por las funciones en las que está asignado.'],
        ] },
        { t: 'steps', items: [
          'Elige la regla y completa el orden o los pesos.',
          'Ajusta los topes.',
          'Marca quién habla por Ventas, Finanzas y Operaciones.',
          'Pulsa **«Guardar la regla»**. Verás «Regla guardada.».',
        ] },
        { t: 'note', tone: 'warn', title: 'Mientras no haya regla', text: 'Si la regla nunca se guardó, la pestaña avisa «La regla aún no está elegida: nadie puede proponer un consenso hasta que un administrador la elija.». Cambiar la regla no cambia versiones ya propuestas ni publicadas.' },
        { t: 'p', text: 'Quien no es administrador ve la regla de solo lectura y la lista de quién habla por cada función.' },

        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[Plan de demanda](/docs/tutorial-datos-y-analisis/plan-de-demanda): congelar el plan con sus ajustes y aprobarlo como versión.',
          '[Pronóstico vs. realidad](/docs/tutorial-datos-y-analisis/precision): la tarjeta «Valor de tus ajustes al pronóstico».',
          '[Aprobaciones](/docs/tutorial-compras/aprobaciones): dónde se designa a los aprobadores.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/escenarios': {
      title: 'Simulación de escenarios',
      nav: 'Escenarios',
      description: '¿Qué pasa si vendes más, si un proveedor se atrasa o si subes el inventario de seguridad? Arma reglas, simula y compara contra tu plan actual en dinero, unidades y productos urgentes, sin tocar tu inventario.',
      blocks: [
        { t: 'p', text: '[Escenarios](app:/escenarios) recalcula tus compras con supuestos que tú defines y los pone al lado del plan actual. **Nada de lo que hagas aquí toca tu inventario ni tus pedidos**: es una simulación.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarla', text: 'Todos los roles pueden armar reglas, simular y cargar escenarios guardados. **Guardar** y **eliminar** escenarios es para analistas y administradores.' },
        { t: 'p', text: 'Arriba a la derecha, **«Sesión de pronóstico»** elige sobre qué corrida terminada se simula. Si no tienes ninguna, la pantalla dice «Necesitas una predicción terminada para simular escenarios.» con un botón para subir tus ventas. La pantalla tiene tres columnas: las reglas, el resultado y los escenarios guardados.' },
        { t: 'img', src: 'escenarios-01-pantalla', size: [2880, 1800], alt: 'Pantalla de escenarios con la columna Reglas del escenario, el panel Define tus supuestos y simula con tres ejemplos y Escenarios guardados', caption: 'Antes de simular: las reglas a la izquierda y tres ejemplos para empezar.' },

        { t: 'h2', id: 'rules', text: 'Reglas del escenario' },
        { t: 'p', text: 'Cada regla es una tarjeta con su **Tipo de regla**, una línea de ayuda y sus campos. Al abrir la pantalla ya hay una regla de **Cambio de demanda** con multiplicador 1,4. La **X** de la tarjeta (**Quitar regla**) la elimina; **«Agregar regla»** suma otra. Puedes combinar varias.' },
        { t: 'table', head: ['Tipo de regla', 'Qué hace', 'Campos'], rows: [
          ['Cambio de demanda', 'Multiplica la demanda pronosticada. 1,4 = vende 40 % más.', 'Multiplicador (0,01 a 10), Producto (opcional) o Categoría (opcional), Desde y Hasta.'],
          ['Promoción', 'Igual que un cambio de demanda, pero limitado a las fechas de la promoción.', 'Los mismos que Cambio de demanda; aquí las fechas importan. Empieza en 1,5.'],
          ['Atraso de proveedor', 'Suma días al tiempo de entrega. Más tiempo de entrega = más urgencia.', 'Días de atraso (0 a 365, empieza en 7) y Proveedor (opcional).'],
          ['Inventario de seguridad', 'Recalcula con otro nivel de servicio. Más nivel = más colchón.', 'Seguridad de no quedarte sin producto: 90 %, 95 %, 97 % o 99 % (empieza en 99 %).'],
        ] },
        { t: 'p', text: 'Producto y categoría se excluyen: escribir uno borra el otro. Déjalos vacíos para aplicar la regla a todo el portafolio («Todos los productos»).' },

        { t: 'h2', id: 'simulate', text: 'Simular' },
        { t: 'steps', items: [
          'Elige la **Sesión de pronóstico**.',
          'Ajusta la regla que viene puesta, o cámbiale el tipo, y agrega las que necesites.',
          'Pulsa **«Simular»**. Mientras calcula dice «Simulando…».',
          'Lee el resultado. Si cambias algo, pulsa **«Volver a simular»**.',
        ] },
        { t: 'p', text: 'Atajo: antes de la primera simulación, el panel central ofrece **«O prueba un ejemplo»** con tres botones que cargan la regla y simulan de una vez: **Demanda +40%**, **Proveedor 7 días tarde** y **Servicio al 99%**.' },
        { t: 'img', src: 'escenarios-02-resultado', size: [2880, 1800], alt: 'Resultado Plan actual vs escenario con los supuestos simulados, el recuadro Qué significa y cuatro indicadores con barras', caption: 'El resultado: supuestos, lectura en palabras y cuatro indicadores.' },

        { t: 'h2', id: 'result', text: 'Leer el resultado' },
        { t: 'dl', items: [
          ['Plan actual vs escenario', 'El encabezado dice cuántas series se ajustaron y con qué nivel de servicio se calculó.'],
          ['Supuestos simulados', 'Una ficha por regla: tipo, valor (×1,4, +7 días, 99 %) y a qué se aplicó.'],
          ['Qué significa', 'El resultado en frases: cuántas unidades y cuánto dinero más o menos pedirías, cuántos productos pasan a «pedir ya» o dejan de ser urgentes, y cuántos más o menos quedarían con sobrestock. Si nada cambia: «tu plan actual los aguanta». Si la sesión no tiene inventario cargado, lo dice: sin stock no hay compras que comparar.'],
          ['Valor de la compra, Unidades a pedir, Productos para pedir ya, Productos con sobrestock', 'Cuatro indicadores con la cifra del escenario, dos barras en la misma escala (gris el plan actual, color el escenario) y la diferencia, o «Sin cambio».'],
          ['Ver todas las cifras', 'Despliega la tabla completa con Plan actual, Escenario y Diferencia para cada métrica.'],
        ] },
        { t: 'img', src: 'escenarios-03-productos', size: [1408, 4254], alt: 'Tabla Productos más afectados con el semáforo, la cantidad a pedir, la diferencia, la demanda diaria y la entrega', caption: 'Qué productos cambian más con el escenario.' },
        { t: 'p', text: '**«Productos más afectados»** lista, por producto: **Semáforo** en el escenario, **Cantidad a pedir**, **Diferencia** contra el plan, **Demanda diaria** y **Entrega (días)**. Si el escenario no cambia ninguna compra: «Este escenario no cambia ninguna decisión de compra.».' },

        { t: 'h2', id: 'save-load', text: 'Guardar, cargar y eliminar escenarios' },
        { t: 'steps', items: [
          'En **«Guardar escenario»** escribe un nombre (por ejemplo «Black Friday +40%»). Sin nombre, la pantalla pide «Ponle un nombre al escenario para guardarlo.».',
          'Pulsa **«Guardar»**. Verás «Escenario guardado» y aparece en **«Escenarios guardados»** con su número de reglas.',
          'Más adelante, pulsa **«Cargar»**: se ponen sus reglas y su nombre y se simula de nuevo con el pronóstico actual.',
          'La papelera (**Eliminar**) lo quita de la lista; durante unos segundos puedes pulsar **Deshacer** en el aviso.',
        ] },
        { t: 'note', tone: 'info', title: 'Los guardados son por sesión', text: 'Cada escenario se guarda dentro de la sesión de pronóstico elegida. Si cambias de sesión, la lista muestra los de esa sesión, y el resultado anterior se borra para no mostrar cifras de otro pronóstico.' },

        { t: 'note', tone: 'warn', title: 'Simular no cambia nada', text: 'No mueve tu stock, no genera órdenes y no toca el pronóstico guardado. Si quieres que una temporada alta cambie de verdad lo que te sugerimos pedir, regístrala como evento en Inventario («Eventos y temporadas»).' },
        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[Stock de seguridad](/docs/conceptos/stock-de-seguridad) y [Punto de reorden](/docs/conceptos/punto-de-reorden): lo que cambia la regla de inventario de seguridad y la de atraso.',
          '[El semáforo](/docs/conceptos/semaforo): la columna Semáforo del resultado.',
          '[Panel de compras](/docs/tutorial-compras/panel-de-compras): donde se compra de verdad.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/impacto': {
      title: 'Impacto & ROI',
      nav: 'Impacto',
      description: 'El historial de lo que hiciste con StockAI: órdenes generadas, líneas urgentes pedidas, valor de compra gestionado, cuánto seguiste las recomendaciones y cómo cambió tu sobrestock mes a mes.',
      blocks: [
        { t: 'p', text: '[Impacto & ROI](app:/impacto) suma registros que la app ya escribió: las órdenes que generaste, las decisiones que tomaste sobre cada recomendación y las mediciones mensuales de tu inventario. Es una pantalla de solo lectura y la ven todos los roles.' },
        { t: 'note', tone: 'info', title: 'Registros, no promesas', text: 'StockAI no estima ahorros ni cuenta quiebres evitados: para eso habría que saber qué habría pasado si no hubieras comprado, y eso no está en tus datos. Cada cifra dice lo que quedó registrado, y cuando no hay datos lo escribe en vez de mostrar un cero.' },
        { t: 'img', src: 'impacto-01-pantalla', size: [2880, 1800], alt: 'Pantalla Impacto y ROI con el resumen del último mes cerrado y los contadores de tu historial con StockAI', caption: 'Arriba, el resumen del último mes cerrado; debajo, tu historial acumulado.' },

        { t: 'h2', id: 'monthly-recap', text: 'Resumen del mes' },
        { t: 'p', text: 'La primera tarjeta, **«Resumen de {mes}»**, cubre siempre el **último mes cerrado** y es el mismo resumen que te llega por correo el primer día de cada mes. El titular dice cuánto bajó tu inventario detenido, o «Esto es lo que hiciste con StockAI en {mes}.» si no hay una baja que mostrar.' },
        { t: 'dl', items: [
          ['órdenes de compra generadas', 'Órdenes que generaste desde StockAI durante el mes.'],
          ['de las recomendaciones que decidiste', 'El porcentaje de adopción: seguiste N de las N líneas sobre las que llegaste a decidir. Las que dejaste pasar sin tocar no cuentan en ningún lado. Solo aparece si hubo decisiones.'],
          ['líneas urgentes que pediste', 'Líneas marcadas «Pedir ya» que sí ordenaste en el mes. Cuenta líneas, no productos distintos, y no comprueba que hayan llegado.'],
          ['de baja en tu sobrestock', 'La diferencia entre el valor de tu inventario en sobrestock al inicio y al final del mes. El sobrestock también baja al vender, registrar merma, borrar productos o reentrenar, así que no es todo mérito de tus compras. Dice «No disponible» si faltan las dos mediciones seguidas, y explica aparte cuando el sobrestock **creció** (no es falta de datos).'],
          ['en compras gestionadas', 'Unidades ordenadas por costo unitario, hayan llegado o no. Con «≥» delante si solo algunas líneas tenían costo: el valor real es al menos ese. «No disponible» si ningún producto tiene costo.'],
        ] },
        { t: 'p', text: 'El recuadro **«De dónde sale cada número»** lo explica en la propia pantalla. Si en ese mes no registraste ninguna orden, la tarjeta dice «Aún no hay suficiente historial para calcular esto».' },

        { t: 'h2', id: 'history', text: 'Tu historial con StockAI' },
        { t: 'dl', items: [
          ['órdenes de compra generadas', 'El total desde la primera, con la fecha («desde …») y los días activo.'],
          ['líneas urgentes que pediste', 'Todas las líneas urgentes que ordenaste. Cuenta líneas: pedir los mismos 30 urgentes cada mes durante un año suma 360. Incluye órdenes que todavía no llegan.'],
          ['compras gestionadas con StockAI', 'El valor de las órdenes que aprobaste, hayan llegado o no. Si tus productos no tienen costo unitario, en su lugar ves **unidades totales ordenadas** y la sugerencia de agregar costos.'],
        ] },

        { t: 'h2', id: 'adoption', text: 'Confianza en las recomendaciones' },
        { t: 'img', src: 'impacto-02-adopcion', size: [2880, 1800], alt: 'Tarjeta Confianza en las recomendaciones con la tasa de adopción y la tabla Evolución mensual', caption: 'La tasa de adopción y la evolución mes a mes.' },
        { t: 'p', text: 'Aparece cuando ya hay decisiones registradas (aprobaste o rechazaste líneas en el Panel de compras). Muestra la **tasa de adopción** en porcentaje y una barra: verde desde 70 %, ámbar desde 40 %, roja por debajo. Debajo, «Seguiste N de M recomendaciones sobre las que llegaste a decidir» y cuántas descartaste — útil para afinar tiempos de entrega o niveles de servicio.' },

        { t: 'h2', id: 'monthly-evolution', text: 'Evolución mensual' },
        { t: 'dl', items: [
          ['Mes', 'Cada mes con actividad.'],
          ['Pedidos', 'Órdenes generadas ese mes.'],
          ['Líneas urgentes pedidas', 'En rojo cuando hay alguna.'],
          ['Valor gestionado', 'Valor de las órdenes del mes, o «—» sin costos.'],
          ['% Adopción', 'La tasa de adopción de ese mes, o «—» sin decisiones.'],
          ['Baja del sobrestock', 'Cuánto bajó el valor en sobrestock, «Tu sobrestock subió este mes» o «Aún no hay suficiente historial».'],
        ] },
        { t: 'p', text: 'En el celular cada mes es una tarjeta; al tocarla se abre una hoja con las cinco cifras.' },

        { t: 'h2', id: 'bottom', text: 'Al final de la pantalla' },
        { t: 'ul', items: [
          '**«Ver pedidos y registrar llegadas →»** te lleva a [Pedidos](/docs/tutorial-compras/pedidos).',
          '**«Por qué esto importa»** explica que estas cifras son registros de lo que hiciste, no una medición de lo que evitaste.',
          'Si todavía no hay órdenes, el bloque **«Aún no hay órdenes registradas»** con el botón **«Ir a Inventario»**.',
          'La fecha de la **última orden registrada**.',
        ] },
        { t: 'p', text: 'Para que la pantalla tenga cifras, genera órdenes desde el [Panel de compras](/docs/tutorial-compras/panel-de-compras) y registra el costo unitario de tus productos en [Inventario](/docs/tutorial-inventario/inventario).' },
      ],
    },
    'tutorial-datos-y-analisis/historial': {
      title: 'Historial de actualizaciones',
      nav: 'Historial',
      description: 'Cada vez que subiste tus ventas y se calculó un pronóstico queda aquí para siempre: búscala, filtra, ordénala por precisión, ábrela, renómbrala, archívala o restáurala.',
      blocks: [
        { t: 'p', text: 'El [Historial](app:/historial) es la biblioteca de todas tus corridas (cada «actualización» es una carga de ventas con su pronóstico). Nada caduca: una corrida se guarda mientras exista la cuenta. Archivar la quita de la lista de trabajo sin borrar nada, y se puede restaurar.' },
        { t: 'img', src: 'historial-01-lista', size: [2880, 1800], alt: 'Historial de actualizaciones con el buscador, los filtros y la tabla de corridas', caption: 'Buscador y filtros arriba; una fila por corrida.' },

        { t: 'h2', id: 'roles', text: 'Quién puede hacer qué' },
        { t: 'p', text: 'Todos los roles ven el historial, abren resultados y comparan con la realidad. **Renombrar**, **Archivar** y **Restaurar** son para analistas y administradores: un usuario de solo lectura no ve esos botones.' },

        { t: 'h2', id: 'toolbar', text: 'Buscar, filtrar y ordenar' },
        { t: 'dl', items: [
          ['Buscar por nombre o archivo…', 'Busca en el nombre de la corrida y en el nombre del archivo. Espera un instante después de escribir y vuelve a la primera página.'],
          ['Estado', '**Todos los estados**, **Completada**, **En curso** (en cola o calculando), **Fallidas o canceladas** y **Sin terminar de configurar** (corridas que se quedaron a mitad del asistente).'],
          ['Mostrar', '**Activas** (por defecto), **Archivadas** o **Todas (con archivadas)**.'],
          ['Ordenar por', '**Más recientes primero**, **Más antiguas primero**, **Nombre (A–Z)**, **Mayor precisión primero** y **Menor precisión primero**.'],
        ] },
        { t: 'p', text: 'La lista muestra 25 corridas por página. Con más, al pie aparecen «1–25 de N», «Página 1 de N» y las flechas de página anterior y siguiente. Si un filtro no deja nada, verás «Ninguna actualización coincide» con el botón **«Quitar filtros»**.' },

        { t: 'h2', id: 'columns', text: 'Las columnas' },
        { t: 'dl', items: [
          ['Nombre', 'El nombre de la corrida, con las marcas **Prueba histórica** (ver [Pronóstico vs. realidad](/docs/tutorial-datos-y-analisis/precision#backtest)) y **Archivada**. Las archivadas se ven algo atenuadas.'],
          ['Estado', 'Completada, Fallida, Cancelada, En cola, Calculando, o una etapa del asistente (Borrador, Datos cargados, Datos revisados, Columnas configuradas, Variables configuradas, Listo para calcular). Una corrida **Fallida** muestra debajo el **«Detalle técnico:»** del motor, en inglés: es para quien te ayude a revisarla.'],
          ['Archivo', 'El archivo de ventas con el que se calculó.'],
          ['Creada', 'La fecha de la corrida.'],
          ['Planifica hasta', 'El horizonte del pronóstico.'],
          ['Detalle', 'La granularidad: Diaria, Semanal o Mensual.'],
          ['Productos', 'Cuántos productos pronosticó.'],
          ['Precisión', '100 % menos el error porcentual del mejor modelo de cada producto en pruebas pasadas, promediado entre productos (pasa el cursor para leerlo).'],
          ['Modelos', 'Los modelos que se entrenaron; con más de dos, «+N» y la lista completa al pasar el cursor.'],
        ] },

        { t: 'h2', id: 'row-actions', text: 'Acciones de cada fila' },
        { t: 'img', src: 'historial-02-renombrar', size: [2352, 296], alt: 'Fila del historial con el campo para renombrar y los botones Guardar nombre y Cancelar edición', caption: 'Renombrar se hace en la misma fila.' },
        { t: 'dl', items: [
          ['Clic en la fila', 'Si la corrida está Completada, abre sus resultados en [Pronósticos](/docs/tutorial-datos-y-analisis/pronosticos).'],
          ['Diana · Comparar con lo que pasó', 'Abre [Pronóstico vs. realidad](/docs/tutorial-datos-y-analisis/precision) con esa corrida. Aparece en corridas completadas cuando tienes al menos dos.'],
          ['Lápiz · Renombrar', 'Convierte el nombre en un campo editable.'],
          ['Caja · Archivar', 'Saca la corrida de la lista activa. Desactivado mientras está en cola o calculando («No se puede archivar una actualización en curso»).'],
          ['Caja con flecha · Restaurar', 'En corridas archivadas: la devuelve a la lista activa.'],
        ] },
        { t: 'steps', items: [
          'Para renombrar, pulsa el **lápiz** de la fila.',
          'Escribe el nombre nuevo y pulsa **Enter** o el visto (**«Guardar nombre»**). **Escape** o la X (**«Cancelar edición»**) deja el nombre como estaba.',
        ] },

        { t: 'h2', id: 'archive', text: 'Archivar y restaurar' },
        { t: 'img', src: 'historial-03-archivar', size: [2880, 1800], alt: 'Diálogo ¿Archivar esta actualización? con los botones Cancelar y Archivar', caption: 'Archivar pide confirmación y explica que no se borra nada.' },
        { t: 'steps', items: [
          'Pulsa la **caja** de la fila.',
          'Lee el diálogo «¿Archivar esta actualización?»: la corrida sale de la lista activa, pero sus pronósticos y resultados quedan guardados.',
          'Pulsa **«Archivar»** para confirmar o **«Cancelar»**.',
          'Para recuperarla, elige **Mostrar → Archivadas** y pulsa **Restaurar** en su fila.',
        ] },
        { t: 'note', tone: 'info', title: 'Nada se borra', text: 'Ninguna acción de esta pantalla elimina una corrida ni sus resultados; archivar queda registrado en la [Actividad](/docs/tutorial-administracion/actividad). Una corrida archivada no se usa para planificar. Restaurar cuenta otra vez como corrida activa en el límite de tu plan: si ya estás en el tope, se rechaza y el mensaje lo dice.' },

        { t: 'h2', id: 'empty', text: 'Si todavía no hay corridas' },
        { t: 'p', text: 'Verás «Todavía no has subido tus ventas» con un botón que te lleva a [Mis ventas](/docs/tutorial-datos-y-analisis/mis-ventas). En el celular cada corrida es una tarjeta; al tocarla se abre una hoja con todos los datos y los botones Ver resultados, Comparar con lo que pasó, Renombrar y Archivar o Restaurar.' },
      ],
    },
    'tutorial-datos-y-analisis/asistente': {
      title: 'Asistente IA',
      nav: 'Asistente',
      description: 'Pregúntale en lenguaje normal por tus productos, pedidos y proveedores: responde con los datos de tu cuenta. Guarda conversaciones, marca respuestas como favoritas y dicta con el micrófono.',
      blocks: [
        { t: 'p', text: 'El [Asistente](app:/asistente) es un analista que conoce tu cuenta: qué está en «Pedir ya», qué órdenes están atrasadas, qué proveedor tarda más. Le escribes una pregunta y responde con tus cifras, no con generalidades. Lo pueden usar todos los roles; responde solo con lo que ese usuario puede ver.' },
        { t: 'img', src: 'asistente-01-pantalla', size: [2880, 1800], alt: 'Pantalla del asistente con la lista de conversaciones a la izquierda y el saludo con el resumen del día y las preguntas sugeridas', caption: 'A la izquierda tus conversaciones; a la derecha el saludo con el resumen de hoy y preguntas sobre tu cuenta.' },

        { t: 'h2', id: 'when-off', text: 'Cuando el asistente está apagado' },
        { t: 'p', text: 'El asistente necesita un modelo de lenguaje. Si no hay ninguno disponible, la pantalla lo dice **antes** de que escribas, en un aviso sobre la conversación, y el cuadro de texto muestra «El asistente no está disponible en esta instalación». Hay dos casos:' },
        { t: 'dl', items: [
          ['La instalación no tiene modelo', '«Esta instalación no tiene configurado un modelo de lenguaje, así que el asistente no puede responder. El resto de StockAI funciona igual…». Un administrador ve además «También puedes usar tu propia cuenta de OpenAI, Claude, Gemini u otro proveedor, incluso uno gratis.» con el enlace **«Elegir modelo de IA»**.'],
          ['El proveedor propio de tu empresa falla', '«Tu proveedor de IA (…) está fallando:» o «…quedó en pausa tras varias fallas:», con el problema concreto y cómo resolverlo. Mientras tanto el asistente responde con tus datos, sin IA (un resumen hecho con reglas). Un administrador ve el enlace **«Revisar el modelo de IA»**; los demás, «Avísale a un administrador para que lo revise.».'],
        ] },
        { t: 'img', src: 'asistente-02-modelo-ia', size: [2880, 1800], alt: 'Pantalla Modelo de IA con la lista de proveedores, el campo Llave de API y los botones Probar conexión y Guardar', caption: 'En Modelo de IA el administrador elige el proveedor de la empresa.' },
        { t: 'steps', items: [
          'Un **administrador** abre [Modelo de IA](app:/modelo-ia) (desde el enlace del aviso o desde Configuración).',
          'Elige un **Proveedor**: OpenAI, Claude (Anthropic), Google Gemini, Groq, OpenRouter, DeepSeek o un servidor compatible con OpenAI. Los que tienen plan gratis lo indican; **«Conseguir una llave»** abre la página del proveedor.',
          'Pega la **Llave de API** y elige el **Modelo**.',
          'Pulsa **«Probar conexión»**: verás «Conexión correcta: {modelo} respondió en N ms.» o «La prueba falló.».',
          'Pulsa **«Guardar»**. El asistente usa ese proveedor desde la siguiente pregunta.',
        ] },
        { t: 'note', tone: 'info', title: 'Tu llave y tus datos', text: 'La llave se guarda cifrada y nunca se vuelve a mostrar. Si eliges un proveedor propio, tus preguntas van a ese proveedor. Si falla, StockAI no responde en silencio desde otro proveedor: te dice qué falló. **«Volver al predeterminado de StockAI»** borra la llave guardada. Solo un administrador puede cambiar el proveedor. Más detalle en [Modelo de IA](/docs/tutorial-administracion/modelo-ia) y [Privacidad del asistente](/docs/asistente/privacidad-del-asistente).' },

        { t: 'h2', id: 'start', text: 'Empezar una conversación' },
        { t: 'p', text: 'Sin una conversación abierta, el asistente te saluda por tu nombre y resume tu día: cuántos productos hay para pedir ya y pronto, cuántas órdenes atrasadas, cuántos con sobrestock y cuántos sin stock registrado (o «Nada urgente por ahora.»). Debajo, **«Pregúntame por tu cuenta»** con preguntas armadas sobre tus datos.' },
        { t: 'steps', items: [
          'Pulsa una pregunta sugerida: se envía de inmediato y se crea una conversación. O pulsa **«Nueva conversación»** (o el **+** junto a «Conversaciones»).',
          'Escribe en el cuadro de abajo. **Enter** envía; **Shift+Enter** hace un salto de línea. También puedes pulsar el botón de enviar.',
          'Mientras piensa, verás los puntos de «escribiendo». La respuesta aparece con la hora y una etiqueta de origen.',
          'La conversación toma un título según tu primera pregunta.',
        ] },
        { t: 'img', src: 'asistente-03-conversacion', size: [2880, 1800], alt: 'Conversación con una pregunta y la respuesta del asistente con su etiqueta de origen y los botones copiar y guardar', caption: 'Cada respuesta dice de dónde salió.' },
        { t: 'dl', items: [
          ['Tus datos', 'Respuesta del modelo con cifras de tu cuenta, verificadas.'],
          ['Revisa las cifras', 'Respuesta del modelo con alguna cifra que no se pudo verificar: compárala antes de decidir.'],
          ['Resumen de tus datos', 'Respuesta armada con reglas, sin IA (cuando no hay modelo o el proveedor falló).'],
          ['General / Respuesta general', 'Una pregunta general sobre pronósticos o la plataforma.'],
          ['Fuera de tema / Sin acceso', 'La pregunta no es sobre tu negocio, o pide datos que tu rol no puede ver.'],
          ['Error', 'No se obtuvo respuesta. La última respuesta fallida trae **«Reintentar»**, que vuelve a enviar la misma pregunta.'],
        ] },
        { t: 'note', tone: 'warn', title: 'Si tarda demasiado', text: 'Si el modelo no responde a tiempo verás «El asistente tardó demasiado en responder y se cortó la consulta. Tu pregunta sigue aquí — vuelve a intentarla, o hazla más corta.». Tu pregunta no se pierde.' },

        { t: 'h2', id: 'what-it-knows', text: 'Qué sabe de tu cuenta' },
        { t: 'p', text: 'Con cada mensaje el asistente arma un resumen de tu cuenta en vivo, con las partes que más tienen que ver con tu pregunta primero:' },
        { t: 'ul', items: [
          'Quién eres (tu nombre, tu rol y tu empresa) y qué tan reciente es tu pronóstico.',
          'Los productos en rojo y en ámbar de hoy, con la cantidad sugerida, la cobertura, el proveedor y su tiempo de entrega.',
          'El sobrestock y el dinero parado en él.',
          'Tus órdenes de compra abiertas y las atrasadas.',
          'El tiempo de entrega real y la confiabilidad de tus proveedores.',
          'La tendencia de la demanda, los picos que vienen y lo que hiciste últimamente en StockAI.',
        ] },
        { t: 'p', text: 'Si necesita algo más específico — un producto, su pronóstico, un proveedor, una orden de compra, la lista de tus productos o tu actividad — lo consulta con herramientas de **solo lectura**, igual que las pantallas.' },
        { t: 'p', text: 'Los productos en rojo y ámbar del resumen salen del mismo semáforo que ves en [Panel de compras](app:/compras) y en [Inventario](app:/inventario): la actualización activa, al ritmo de cálculo de tu cuenta. Si quieres entender ese semáforo, lee [El semáforo](/docs/conceptos/semaforo).' },
        { t: 'h2', id: 'checked-numbers', text: 'Cifras comprobadas' },
        { t: 'p', text: 'Cada número de una respuesta tiene que aparecer en tus datos, en lo que devolvió una herramienta o en tu propio mensaje. StockAI lo comprueba después de que el modelo responde. Si alguna cifra no cuadra, le pide una corrección; si aun así queda alguna sin respaldo, no la esconde: la respuesta termina con un aviso del tipo «No pude verificar estas cifras contra tus datos» y la lista de esos números.' },
        { t: 'h2', id: 'read-only', text: 'Solo lee, nunca cambia nada' },
        { t: 'p', text: 'El asistente no puede crear, enviar, aprobar ni recibir órdenes de compra, ni editar stock, costos o proveedores. Es una decisión de diseño: un chat no puede mostrarte una confirmación ni darte un botón de deshacer. Cuando pides una acción, te dice qué haría y te manda a la pantalla donde se hace:' },
        { t: 'table', head: ['Para…', 'Pantalla'], rows: [
          ['Decidir qué pedir hoy y armar la orden de compra', '[Panel de compras](app:/compras)'],
          ['Enviar una orden, registrar la llegada, seguir lo que viene', '[Pedidos](app:/pedidos)'],
          ['Stock, costos, tiempos de entrega y compras mínimas', '[Inventario](app:/inventario)'],
          ['Proveedores y su scorecard', '[Proveedores](app:/proveedores)'],
          ['El gráfico del pronóstico de un producto', '[Pronósticos](app:/pronosticos)'],
          ['Subir ventas y volver a calcular', '[Mis ventas](app:/ventas)'],
          ['El impacto de seguir las recomendaciones', '[Impacto](app:/impacto)'],
        ] },
        { t: 'h2', id: 'message-actions', text: 'Copiar y guardar respuestas' },
        { t: 'p', text: 'Al pasar el cursor sobre un mensaje aparecen dos botones: **Copiar mensaje** (lo copia como texto simple; dice «Copiado») y la **estrella**, **Guardar en favoritos** (vuelve a pulsarla para **Quitar de favoritos**).' },

        { t: 'h2', id: 'sidebar', text: 'La lista de conversaciones' },
        { t: 'dl', items: [
          ['Buscar conversaciones…', 'Filtra la lista por título.'],
          ['Conversaciones / Favoritos', 'Las dos pestañas de la columna: tus conversaciones y tus mensajes favoritos.'],
          ['Favoritos y Recientes', 'Dentro de Conversaciones, las marcadas como favoritas van arriba y el resto debajo, de la más reciente a la más vieja, con la vista previa del último mensaje y hace cuánto fue.'],
          ['Estrella de la conversación', 'Al pasar el cursor: **Añadir a favoritos** / **Quitar de favoritos**.'],
          ['Papelera', '**Eliminar conversación**. Pide un segundo clic (**Confirmar eliminación**); la conversación desaparece y un aviso ofrece **Deshacer** durante unos segundos. Pasado ese tiempo se borra de verdad.'],
        ] },

        { t: 'h2', id: 'favorites', text: 'Mensajes favoritos' },
        { t: 'img', src: 'asistente-04-favoritos', size: [2880, 1800], alt: 'Pestaña Favoritos con los mensajes guardados, su pregunta y los botones Abrir en el chat y Quitar', caption: 'Los mensajes guardados, con la pregunta que los produjo.' },
        { t: 'p', text: 'La pestaña **Favoritos** lista cada respuesta guardada con la conversación de la que viene («En «…»»), la fecha, **Tu pregunta** y el texto (las largas empiezan recortadas: **Ver más** / **Ver menos**). Cada una trae **Abrir en el chat** (abre la conversación y resalta ese mensaje), **Copiar mensaje** y **Quitar**. Si no hay ninguna: «Aún no tienes mensajes favoritos. Toca la estrella de una respuesta para guardarla aquí.».' },

        { t: 'h2', id: 'dictation', text: 'Dictar con el micrófono' },
        { t: 'p', text: 'El botón del micrófono (**Dictar con el micrófono**) transcribe lo que dices en el cuadro de texto mientras hablas («Te escucho… habla y verás el texto aquí»). Púlsalo otra vez para **Detener el dictado**. Lo hace el navegador: si no lo permite, el botón lo dice («Prueba con Chrome, Edge o Safari»).' },
        { t: 'p', text: 'El dictado solo escribe en este cuadro. Para usar toda la app hablando — abrir pantallas, pulsar botones y escuchar la respuesta en voz alta con un enlace para ir ahí — usa el [modo de voz](/docs/asistente/modo-de-voz), el micrófono de la barra de arriba.' },

        { t: 'note', tone: 'info', text: 'El asistente responde siempre sobre la cuenta completa y la actualización activa. Ya no hay que elegir una sesión ni filtrar «fuentes de datos» para preguntar.' },
        { t: 'h2', id: 'limits', text: 'Límites' },
        { t: 'dl', items: [
          ['Largo de una pregunta', 'Hasta 4.000 caracteres.'],
          ['Mensajes por minuto', 'Hasta 20 mensajes por minuto para toda la empresa. Al pasarte verás «Demasiadas solicitudes — espera un momento antes de enviar otro mensaje.»'],
          ['Memoria de la conversación', 'Cada respuesta tiene en cuenta los últimos 8 mensajes del hilo. Lo que dijiste mucho más arriba ya no entra.'],
          ['Tiempo por respuesta', 'Cada respuesta tiene un presupuesto de tiempo de algo más de 20 segundos. Si se agota, la pantalla lo dice y tu pregunta se queda en el campo para que la reintentes, o la hagas más corta.'],
        ] },
        { t: 'h2', id: 'related', text: 'Relacionado' },
        { t: 'ul', items: [
          '[El asistente](/docs/tutorial-datos-y-analisis/asistente): qué puede responder y cómo verifica las cifras.',
          '[Privacidad del asistente](/docs/asistente/privacidad-del-asistente): qué datos salen hacia el proveedor de IA y cuáles no.',
          '[Modelo de IA](/docs/tutorial-administracion/modelo-ia): la pantalla completa del proveedor.',
        ] },
      ],
    },
  },
  en: {
    'tutorial-datos-y-analisis/mis-ventas': {
      title: 'Upload sales and calculate the forecast',
      nav: 'My sales',
      description: 'The three-step wizard that turns your sales history into forecasts: upload the file (or reuse one), confirm which column is which, and StockAI trains the models and takes you to the result.',
      blocks: [
        { t: 'p', text: '[Upload sales](app:/ventas) is where every forecast starts (**My sales** in the menu). Your files and connections live on another screen, [Data sources](/docs/tutorial-datos-y-analisis/archivos): the **"See my files and connections →"** link goes there. At the top, the step bar: **1. Upload your sales**, **2. Confirm columns** and **3. The system learns**. When it finishes, the app opens [Forecasts](/docs/tutorial-datos-y-analisis/pronosticos) on the new run, which becomes the one the app plans from.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Uploading sales and training are for **analysts** and **admins**; a read-only user is told their role cannot do it. Your plan sets how many trainings you can run per day: the screen says so next to the button (“You have N of M trainings left today.”).' },
        { t: 'img', src: 'mis-ventas-01-subir', size: [2880, 1800], alt: 'Step 1 Upload your sales with the Upload a new file, Use a file you already uploaded and Repeat a previous upload tabs, the file guide and the drop zone', caption: 'Step 1: choose where the sales come from.' },

        { t: 'h2', id: 'file', text: 'The file you need' },
        { t: 'p', text: 'A CSV or Excel file (.xlsx, .xls) with at least **date, product and quantity sold**, one row per product and date. The drop zone comes first; below it, a folding guide shows the **Required** and **Optional** columns, “What a correct file looks like”, a few tips (“To get it right the first time”) and the **Download CSV template** and **Download Excel template (.xlsx)** buttons.' },
        { t: 'p', text: 'Before uploading, the browser checks the CSV and tells you row by row what it finds (“row 214: invalid date…”), with the template at hand to fix it.' },

        { t: 'h2', id: 'step-1', text: 'Step 1: Upload your sales' },
        { t: 'p', text: 'If you already have data, up to three tabs appear at the top:' },
        { t: 'dl', items: [
          ['Upload a new file', 'Drag the file onto the zone or click to choose it. You will see “File selected: …”.'],
          ['Use a file you already uploaded', 'Pick one of your files (with its rows and upload date) and click **Use**: no need to upload it again.'],
          ['Repeat a previous upload', 'Runs the numbers again with the same file and columns as a finished run; click **Repeat**. You only change the horizon or detail in Options.'],
        ] },
        { t: 'img', src: 'mis-ventas-02-opciones', size: [2880, 1800], alt: 'Options expanded with the name, how far ahead to plan, sum up your sales by and the country', caption: 'Options: the summary next to the title shows what is chosen.' },
        { t: 'p', text: 'Expand **Options** (next to the title you see the current choice, for example “8 weeks · Auto (recommended) · Costa Rica”) to set:' },
        { t: 'dl', items: [
          ['Give it a name (optional)', 'The run’s name, for example “July sales”.'],
          ['How far ahead do you want to plan?', '**4 weeks**, **8 weeks**, **6 months** or **Another period** (a number of days, weeks or months; 365 days at most). As a guide, plan up to a third of the history you have. Each detail level has a reach: daily goes to 90 days, weekly to 26 weeks and monthly to 12 months; if you ask for more, the screen says how far it will go. If a supplier’s or product’s lead time requires it, StockAI extends the horizon and says so; it never shortens it.'],
          ['Sum up your sales by', '**Auto (recommended)**, **Daily**, **Weekly** or **Monthly**.'],
          ['Which country do you sell in?', 'Costa Rica, Colombia, Mexico, Peru, Chile, Argentina, Ecuador, Guatemala, Panama, Dominican Republic, Spain or United States. It is used for public holidays, which are among the days that move sales the most.'],
          ['Training speed', '**Fast** (3 models instead of 5, without Prophet, the slowest on large catalogues: it takes a fraction of the time and can be slightly less accurate on strongly seasonal products), **Balanced** (the usual: 5 models compete for each product) or **More accurate** (adds ETS, 6 models; it can take a little longer). All three test the forecast against your past sales and size the safety cushion the same way.'],
        ] },
        { t: 'p', text: 'When you upload (or pick) a file, StockAI reads it. If it recognises the three required columns with certainty, it jumps straight to step 3 and tells you which ones it used (“We recognised the columns of your file: product…, date… and quantity sold…”) with the **“Change columns”** link to go back. Otherwise it takes you to step 2.' },
        { t: 'note', tone: 'warn', title: 'The sample data button', text: '**“▶ Try with sample data”** loads fictional sales for 5 products and trains on them to show you the stock signals. It uses one of your daily trainings and the run stays in your account. Use it only to get to know the app.' },

        { t: 'h2', id: 'step-2', text: 'Step 2: Confirm columns' },
        { t: 'img', src: 'mis-ventas-03-columnas', size: [2880, 1800], alt: 'Step 2 with the guided reading of the file, the summary of products and periods, and a preview of the first rows', caption: 'Step 2: StockAI says how it read your file and asks what it does not know.' },
        { t: 'p', text: 'StockAI shows how it read the file: “We read N products, N days, from … to …”, “We checked N of M things”, the first rows as the system reads them, and one question per doubt (for example which column holds the units, or which sheet of an Excel file to use). What it fixed on its own appears under **“What we did for you”**: title or total rows ignored, Excel dates converted, decimal commas, leading zeros in codes, period columns turned into rows, among others. **“Use my file exactly as it is”** undoes those fixes.' },
        { t: 'p', text: '**“Show all columns (advanced)”** opens the full list so you choose which column is which yourself:' },
        { t: 'dl', items: [
          ['★ Product code, ★ Date, ★ Quantity sold', 'Required (starred, and outlined in red while missing).'],
          ['Store, Region', 'If missing: a single store, no region.'],
          ['Inventory', 'The stock in the file; if missing, 0.'],
          ['Lead time (days)', 'If missing, 15 days.'],
          ['Price, Cost, Regular price', 'If missing: unknown.'],
          ['Promo price, Promotion, Promotion type, Discount', 'If missing: same as the regular price, no promotion, 0%.'],
        ] },
        { t: 'p', text: 'Every optional column can stay on **“Not in my file”**. If it is your usual monthly upload, StockAI reuses the previous run’s columns and says so; if the file changed format, it names the columns it no longer has.' },
        { t: 'img', src: 'mis-ventas-04-columnas-avanzado', size: [2880, 1800], alt: 'Advanced column list with one dropdown per field and the required ones starred', caption: 'The advanced list: one dropdown per field.' },
        { t: 'h3', id: 'data-questions', text: 'Problems in the data' },
        { t: 'p', text: 'Below, the problems the system found. Those that only inform are shown as notices; those that change the forecast go under **“There is something you have to decide first”**, with options and the **recommended** one marked (for example, what to do with repeated dates with different quantities, or with negative returns). While answers are missing, the button says why it is off: “You still have N question(s) above to answer.”' },
        { t: 'steps', items: [
          'Review the reading and answer the questions.',
          'If a column is wrong, fix it in the advanced list: the file is checked again.',
          'Answer the points under “There is something you have to decide first”.',
          'Click **“This looks good, continue →”**.',
        ] },
        { t: 'note', tone: 'warn', title: 'When the file cannot be used', text: 'If the file lacks something that cannot be fixed, you see “We cannot use this file yet” and the **“Upload another file”** button, with the hint “Did we read a column wrong? Fix it above and we will check the file again.” There is no “continue anyway”: training on misread columns would learn a history that never happened. If you ask for a horizon longer than a third of your history, a notice says so, but you can carry on.' },

        { t: 'h2', id: 'step-3', text: 'Step 3: The system learns' },
        { t: 'p', text: 'StockAI sets up the rest of the calculation on its own and trains. The progress bar names each stage: loading the file, filling in days with no records, reviewing unusual sales and data quality, picking the best method per product, training, measuring accuracy, working out demand for the coming days and how much to order, and saving. If the file carries inventory, it also updates your stock. At the top, a single bar with the percentage and three stages: **Read and check your sales**, **Train the forecast models** and **Work out what and how much to order**.' },
        { t: 'p', text: 'There is no need to wait on the screen: “You can keep using the app: training continues on the server and the bar at the top tells you when it finishes.” While it trains, if your company has no stock loaded yet, **“While it trains: upload your inventory”** appears (without stock the forecast comes out, but nobody can tell you what or how much to order); if you already have some, **“Did your inventory change? Update it here”**. Both open the same stock import wizard as [Set up inventory](/docs/tutorial-inventario/configurar-inventario).' },
        { t: 'p', text: 'What is configured automatically:' },
        { t: 'table', head: ['Part', 'What is used'], rows: [
          ['Columns', 'The ones you confirmed in step 2.'],
          ['Features', 'Sales 1, 7, 14 and 28 periods back, moving averages over 7, 14 and 28, exponential averages over 7 and 14, the change from the previous period, calendar and the chosen country’s holidays.'],
          ['Models', 'Depending on the speed chosen: a global model that learns from all your products, LightGBM, Prophet, Croston (for intermittent sales) and XGBoost on **Balanced**; without Prophet or XGBoost on **Fast**; plus ETS on **More accurate**. The system picks the right ones per product.'],
          ['Validation', 'Testing over time (walk-forward) with 8 splits at all three speeds, 80% for training and at least 20 records of history.'],
          ['Forecast', 'The horizon and detail from Options. The period views are computed (for example daily and weekly); you are taken to the result as soon as the first one is ready and the rest continues in the background.'],
          ['Business', 'Service level 95%, lead time 15 days, holding cost 20%, and running out costs 3 times more than having spare. Later, set the real values per product and supplier in Inventory and Suppliers.'],
        ] },
        { t: 'p', text: 'If the calculation fails you see “The calculation failed:” with the reason and the **“Try again”** button, which reuses the file already uploaded.' },

        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[Upload your sales](/docs/primeros-pasos/subir-tus-ventas): the short version to get started.',
          '[Granularity](/docs/conceptos/granularidad) and [How the models compete](/docs/conceptos/como-compiten-los-modelos).',
          '[File rejected](/docs/solucion-de-problemas/archivo-rechazado): what to do when a file does not pass.',
          '[History](/docs/tutorial-datos-y-analisis/historial): every run you calculated.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/archivos': {
      title: 'Data sources',
      nav: 'Files',
      description: 'All your files and database connections in one place: upload them, review their rows, analyse each product, edit columns and rows in a copy, replace a file, or query your database with read-only SQL.',
      blocks: [
        { t: 'p', text: '[Data sources](app:/archivos) is the library of your data, with its own menu entry. To train a new forecast, the **"Go to My sales →"** button takes you to [My sales](/docs/tutorial-datos-y-analisis/mis-ventas); here you keep, review and prepare the data. The list of sources is on the left; the open source on the right.' },
        { t: 'img', src: 'archivos-01-pantalla', size: [2880, 1800], alt: 'Data sources with the list of sources on the left and a file’s preview on the right', caption: 'The list of sources and a file open on Data Preview.' },
        { t: 'note', tone: 'info', title: 'Who can do what', text: 'Every role sees the sources, their preview and their analysis. Uploading, renaming, replacing, editing, deleting, testing connections and writing SQL queries are for analysts and admins; a read-only user who opens the SQL editor sees “Writing and running queries on the company database is for analysts and administrators…”.' },

        { t: 'h2', id: 'list', text: 'The list of sources' },
        { t: 'dl', items: [
          ['N sources', 'How many sources you have. The arrows button (**Refresh**) reloads the list.'],
          ['Search sources…', 'Filters by name or description.'],
          ['New Data Source', 'Opens the form to upload a file or connect a database.'],
          ['Each source', 'Type icon (file or database), name, status (**Connected**, **Pending** or **Error**), the description, and the size or the engine and host, with the rows.'],
        ] },
        { t: 'p', text: 'With no sources you see “No data sources yet”; with none selected, the right side says “No source selected”.' },

        { t: 'h2', id: 'upload', text: 'Upload a file' },
        { t: 'img', src: 'archivos-02-nueva-fuente', size: [2880, 1800], alt: 'New Data Source panel with the File Upload and Database options and the drop zone', caption: 'New Data Source: a file or a database.' },
        { t: 'steps', items: [
          'Click **“New Data Source”** and keep **“File Upload”** selected.',
          'Drag the file onto the zone or click to browse. Formats: CSV, Excel (.xlsx/.xls), Parquet and JSON.',
          'Optionally type a **Name (optional)** (the file’s name by default) and a **Description (optional)**. The X next to the file removes it.',
          'Click **“Upload File”**. The new source appears first in the list and opens.',
        ] },

        { t: 'h2', id: 'database', text: 'Connect a database' },
        { t: 'p', text: 'With **“Database”** the form asks for **Source Name**, **Description**, **Engine** (PostgreSQL, MySQL / MariaDB, SQL Server, Oracle or MongoDB), **Host**, **Port**, **Database**, **Username** and **Password**. Click **“Create Connection”**: StockAI tests it right away, so the source opens saying whether it works and, if not, at which step it failed. The full guide is in [SQL sources](/docs/integraciones/fuentes-sql).' },

        { t: 'h2', id: 'file-source', text: 'An open file' },
        { t: 'p', text: 'At the top: the name (the pencil **renames** it; Enter saves, Escape cancels), the status and the original file name, and the trash can to **delete**. Below, **Size**, **Rows**, **Columns** and **Type**. A file has four tabs:' },
        { t: 'dl', items: [
          ['Data Preview', 'The first 100 rows (“Showing N rows (first 100)”). In an Excel file with several sheets, one button per sheet. **Refresh** reads it again.'],
          ['Edit columns and rows', 'An editable table (see below).'],
          ['Analysis', 'A statistical analysis per product (see below).'],
          ['Replace File', 'Upload a new file in place of the current one: “The name and ID stay the same.”'],
        ] },

        { t: 'h3', id: 'edit', text: 'Edit columns and rows' },
        { t: 'img', src: 'archivos-03-editar', size: [2880, 1800], alt: 'Edit columns and rows tab with the editable table and the Save as new button', caption: 'Whatever you edit is saved as a new file; the original does not change.' },
        { t: 'steps', items: [
          'Open **“Edit columns and rows”**. Type over any cell to change it.',
          'Use **Add row**, **Delete row**, **Rename column**, **Drop column** or **New column** as needed.',
          'Type the **New file name** (by default “{name} (edited)”).',
          'Click **“Save as new”**. You will see “Saved as a new file” and the copy opens in the list.',
        ] },
        { t: 'note', tone: 'info', title: 'The original is never touched', text: 'Editing never changes the source file: it always creates a new one. If the file is too large to edit in the browser, the tab says so: edit it offline and upload it again.' },

        { t: 'h3', id: 'analysis', text: 'Analysis' },
        { t: 'img', src: 'archivos-04-analisis', size: [2880, 1800], alt: 'Analysis tab with the column mapping and the per-product summary table with trend, seasonality and demand type', caption: 'A summary per product; click a row for the details.' },
        { t: 'steps', items: [
          'In **Column Mapping** pick the **Date Column**, the **Target Column** (what sold) and the **Group / SKU Column** (“None (single series)” if the file is one product). StockAI suggests the ones it recognises.',
          'Optionally narrow the dates with **Date From (optional)** and **Date To (optional)**.',
          'Click **“Analyze”**. Large files take a moment.',
          'Read the per-product table (observations, mean, variability, trend and direction, seasonality, stationarity and demand type) and click a row.',
        ] },
        { t: 'p', text: 'A product’s details include the **Time Series** with its outliers (show or hide them, with date, value, z-score and reason), the **Distribution**, **Seasonality**, **Trend** and **Stationarity** panels, the **STL Decomposition** (trend, seasonality and residual), the **Autocorrelation** and the **Demand Classification** (for example intermittent or erratic, with its ADI and CV²). **Back** returns to the table. It is a diagnosis: it changes nothing in the file.' },

        { t: 'h3', id: 'replace-delete', text: 'Replace and delete' },
        { t: 'steps', items: [
          'Open **“Replace File”**, choose under **“How to use the new file”** and drop the file. **Add sales** (the default) is for a file with the new days or a new product: new days are added, a day already loaded is updated and nothing is deleted; when it ends it says how many rows came in, how many were updated and how many products are new. **Replace everything** is for a corrected file with the whole history: it replaces the current data.',
          'To delete, click the **trash can** and confirm “Delete "…"? This cannot be undone.”',
        ] },
        { t: 'note', tone: 'warn', title: 'A file a forecast used is not deleted', text: 'If any run (even an archived one) was trained on that source, deleting it is refused with “Cannot delete: this data source is used by N session(s)…”: runs are kept permanently with their data. When you replace a file, the previous one is not erased: it is kept aside.' },

        { t: 'h2', id: 'sql-source', text: 'An open database' },
        { t: 'p', text: 'At the top is **“Test Connection”**: it shows the result stage by stage, so a failure always says where it happened, and it updates the source’s status. There are two tabs (a MongoDB source only has **Connection**: inventory sync reads it):' },
        { t: 'dl', items: [
          ['Query Editor', 'Write a `SELECT` and click **Run**: you see the rows page by page, how long it took and whether there are more. **Save Query** keeps it as the source’s query. **Download Excel** and **Export CSV** download the full result. **Use as dataset** stores the full result as a file to train on, which appears in My sales. The schema button shows or hides tables and columns. Until the connection is established, the tab asks you to test it first.'],
          ['Connection', 'Change the connection details (leave the password blank to keep it) and click **Save Changes**: it is tested immediately. Inventory sync is also linked from here.'],
        ] },
        { t: 'h3', id: 'sales-sync', text: 'Keeping sales up to date' },
        { t: 'p', text: 'On a SQL database whose sales query is saved (**“Save Query”**), the **“Keep sales up to date”** card connects those sales for good: StockAI reads the full query once and then, every so often, re-reads only the last days. New sales, corrections and cancellations come in with nobody uploading files. Not sure what query to write? The **“Sales assistant”** (**“Find my sales”**) looks through your tables without changing anything and proposes one (see [SQL sources](/docs/integraciones/fuentes-sql#query)).' },
        { t: 'dl', items: [
          ['Date column', 'The one that says which day each sale belongs to; **“Detect it”** looks for it.'],
          ['Check the database', 'How often it re-reads: from every hour to once a day.'],
          ['Re-read', 'How many days back it re-reads each time (3 to 90): they cover corrections and sales recorded late. Anything before that window is left alone.'],
          ['Update the forecast when new sales arrive', 'Recalculates with the models already trained (minutes, not hours). If you have not trained on this data yet, it starts with the first training.'],
        ] },
        { t: 'p', text: '**“Connect and load sales”** does the first load (with millions of rows it can take a few minutes) and creates the file **“{name} (live)”**, which you train in [My sales](/docs/tutorial-datos-y-analisis/mis-ventas) like any other. From then on the card shows the state (“Up to date: sales through …”, “The last read failed”, “Stopped: someone needs to look at it.”), the last successful read, the last change received, the next read and the rows stored, with **“Sync now”**, **“Pause”** / **“Resume”** and **“Stop syncing”** (the data already loaded and the forecasts made with it stay; they just stop updating). If a read suddenly brings far fewer rows, it is refused and the history is kept.' },
        { t: 'p', text: 'Turning it on is for analysts and administrators; a read-only user sees the card with that note.' },
        { t: 'note', tone: 'info', title: 'Read-only', text: 'StockAI connects to your database only to read: it never creates, changes or deletes anything in it. The source’s columns are the ones you put in the `SELECT`; to edit by hand, work on an uploaded file.' },

        { t: 'p', text: 'When the source is ready, train it from [My sales](/docs/tutorial-datos-y-analisis/mis-ventas). If a file is rejected, see [File rejected](/docs/solucion-de-problemas/archivo-rechazado).' },
      ],
    },
    'tutorial-datos-y-analisis/pronosticos': {
      title: 'Forecasts',
      description: 'Each product’s forecast: how much is expected to sell, how long your stock lasts and what to order, in the buyer view; and the models, their errors, data quality and the comparison between runs, in the technical view.',
      blocks: [
        { t: 'p', text: '[Forecasts](app:/pronosticos) shows a run’s result product by product: the list on the left, the chosen product with its chart and tabs on the right. On opening, it picks the run the app plans from (or the one in the link, if you come from [History](/docs/tutorial-datos-y-analisis/historial)) and the most urgent product.' },
        { t: 'img', src: 'pronosticos-01-comprador', size: [2880, 1800], alt: 'Forecasts in the buyer view: product list on the left and, on the right, the three answers and the sales and forecast chart', caption: 'Buyer view: the list, the three answers and the chart.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Every role sees forecasts and exports. Excluding one-off periods and **“Update with the new sales”** are for analysts and admins.' },

        { t: 'h2', id: 'toolbar', text: 'The top bar' },
        { t: 'dl', items: [
          ['Buyer view / Technical view', 'The main switch. The buyer view shows what helps you buy; the technical one adds models, metrics, quality and comparison. The screen remembers your choice, and `?view=tech` in the link opens the technical one.'],
          ['Forecast vs. reality', 'Link to [Forecast vs. reality](/docs/tutorial-datos-y-analisis/precision) (technical view).'],
          ['Export all products', 'Technical view: an Excel file with one sheet per product (date, history, forecast and range). It shows progress “N / M Products…” and, if any fail, how many.'],
          ['Compare', 'Technical view, with at least two finished runs: compares runs on the same chart (see below).'],
          ['Update:', 'The run picker. Back-tests carry their tag; they are never picked automatically.'],
          ['Refresh', 'Reloads the open run’s data.'],
        ] },
        { t: 'p', text: 'Two notices may appear below: **“Update with the new sales”** when you have uploaded sales newer than the forecast (it creates a new forecast with the same models, without retraining them, and leaves this one untouched), and the collapsed panel with the **run’s warnings** (problems the engine found in your data while training).' },

        { t: 'h2', id: 'list', text: 'The product list' },
        { t: 'dl', items: [
          ['Search products…', 'By code or name. The header says “N of M products”.'],
          ['Sort products by', '**Urgency** (what needs ordering first), **Impact** (quantity to order times cost) or **Accuracy**.'],
          ['Each row', 'Code and name, the signal, the quantity “to order” (or “Nothing to order”), how often the model is right (“Right N% of the time”) and a mini curve of recent stock.'],
        ] },

        { t: 'h2', id: 'buyer-view', text: 'Buyer view' },
        { t: 'p', text: 'At the top of the product: its code and name, the series type (for example intermittent or stable) and the signal. If the engine found problems in its data (short history, missing dates, outliers), they show right here. Below, three answers:' },
        { t: 'dl', items: [
          ['What is expected to sell', 'Total units for the coming periods.'],
          ['How long your stock lasts', 'The date it runs out, and whether you would be out of stock for some days because the supplier takes longer to deliver. With no stock loaded: “No stock data. Load it in Inventory to see when it runs out.”'],
          ['What to order', '“Order N units” or “No need to order now”, how much is already on the way, and the **“Place the order”** link to [Inventory](/docs/tutorial-inventario/inventario).'],
        ] },
        { t: 'p', text: 'The chart shows **Actual sales**, the **Today** line, the **Likely** forecast with its **Low**–**High** range, the day stock **runs out** and the **supplier lead time**. Hover to read each value. Below it, the confidence (high, medium or low), “Usually within ±N units per period” and the average error.' },
        { t: 'p', text: 'Above the chart: **Granularity** (the **D**, **W**, **M**, **Q** and **Y** buttons: view by day, week, month, quarter or year), **Export** (see below) and **Fullscreen**.' },

        { t: 'h2', id: 'tabs', text: 'The product’s tabs' },
        { t: 'p', text: 'The buyer view has **Forecast**, **How it sells** and **Inventory**; the technical one adds **Metrics** and **Quality**.' },
        { t: 'img', src: 'pronosticos-02-como-se-vende', size: [2880, 1800], alt: 'How it sells tab with the trend, the average by day of the week and the sales distribution', caption: 'How it sells: trend, weekly or monthly pattern and sales distribution.' },
        { t: 'dl', items: [
          ['How it sells', '**Is it really growing?** (sales without the usual ups and downs: if it rises, you are growing), **Average by day of the week** or **Average by month** (By day / By month buttons; useful to decide which day to receive goods, not a prediction) and **How much you sell per period** (how your sales break down; the right tail is the peaks your stock has to absorb).'],
          ['Inventory', 'The action message (order, order soon, overstock, all good or no data), Current stock, Coverage, Reorder point, Safety stock, Stockout risk and Holding cost. If the run computed it: **“Buying this way, this product would have…”** (demand served, periods out of stock and average inventory against ordering as usual) and where the safety cushion comes from.'],
          ['Metrics', 'Technical view. Every model evaluated, with Type, MAE, RMSE, Average error, Bias, Folds and **Cost** (what getting it wrong would cost, counting that running out costs more than having spare: the column that picks the winner, tagged **BEST**). Shown as **Table** or **Heatmap** and exported to CSV or Excel.'],
          ['Quality', 'Technical view. Quality score, Records, Outliers, Missing data and the series’ warnings; **View** expands the detailed statistical analysis.'],
        ] },
        { t: 'img', src: 'pronosticos-03-inventario', size: [2880, 1800], alt: 'Inventory tab with the action message and the stock, coverage, reorder point and safety stock indicators', caption: 'Inventory: the recommendation and its numbers.' },

        { t: 'h2', id: 'spikes', text: 'Exclude a one-off period' },
        { t: 'p', text: 'Under the chart is **“Excluded one-off periods”**. It keeps a one-off order or a promotion that will not repeat from inflating the forecast.' },
        { t: 'steps', items: [
          'Click **“Exclude a period”** (or “Exclude {date}” next to a detected outlier).',
          'Pick **From**, **To** and the **Reason**: One-off order, Promotion that will not repeat, Catch-up after a stockout, Data error, External event or Other (with a required **Detail**).',
          'Click **“Exclude from the baseline”**. The line is recorded with who and why; **Undo** removes it.',
        ] },
        { t: 'note', tone: 'info', title: 'Nothing retrains by itself', text: 'The period is replaced by the typical value of its neighbours the next time you train or update the forecast; until then the line says “applies at the next training”. The original file does not change.' },

        { t: 'h2', id: 'band', text: 'The likely range' },
        { t: 'p', text: 'The "Likely range" button turns the uncertainty cloud around the forecast on and off. It is drawn as three nested rings:' },
        { t: 'table', head: ['Ring', 'What it covers'], rows: [
          ['Wide range', 'The 5th to the 95th percentile of what could sell.'],
          ['Likely range', 'The 10th to the 90th percentile. This is the one in the legend.'],
          ['Middle zone', 'The 25th to the 75th percentile.'],
        ] },
        { t: 'p', text: 'The range is not a textbook formula: it comes from the real errors the forecast made when we tested it on your own history. It is the same range the [safety stock](/docs/conceptos/stock-de-seguridad) is computed from.' },
        { t: 'note', tone: 'info', text: 'If a model stored no range, the button stays off and reads "(no range)".' },
        { t: 'h2', id: 'accuracy-vs-reliability', text: 'Accuracy and Reliability are not the same' },
        { t: 'dl', items: [
          ['Accuracy', 'How close the chosen model came when we tested it on data it did not see in training: one minus its error (WAPE), as a percentage.'],
          ['Reliability', 'High, Medium or Low: how solid the data behind the forecast is. A short or irregular history lowers reliability even when test accuracy is good.'],
          ['Sales range', 'The minimum and maximum you actually sold. Not a prediction: your history.'],
        ] },
        { t: 'p', text: 'Read them together. High accuracy with low reliability means the model did well in a few tests on little history.' },
        { t: 'h2', id: 'how-it-sells', text: 'How it sells' },
        { t: 'shot', key: 'pattern', alt: 'How it sells tab with the trend net of seasonality and the averages by weekday' },
        { t: 'p', text: 'This tab looks at your history only; no model is involved. It answers three questions:' },
        { t: 'ul', items: [
          '**"Is it really growing?"**: two lines, sales as they are and the same sales with the usual ups and downs removed. If the thick one rises, the growth is real.',
          '**By weekday or by month**: the average sold each Monday, each Tuesday… or each month. It needs at least 8 weeks of history for weekdays and 12 months for months.',
          '**How much you sell per period**: how often you landed in each sales range. The right tail is the peaks your stock has to absorb.',
        ] },
        { t: 'h2', id: 'inventory-tab', text: 'The Inventory tab' },
        { t: 'p', text: 'It shows the product\'s stock position and, at the bottom, "What buying this way would have done": it replays your way of buying over sales that already happened and compares it with ordering the same as last time.' },
        { t: 'h2', id: 'technical-view', text: 'Technical view' },
        { t: 'img', src: 'pronosticos-04-tecnica', size: [2880, 1800], alt: 'Forecasts in the technical view with the model selectors, the chart, the statistics and the Metrics and Quality tabs', caption: 'The technical view adds models, statistics and analysis tabs.' },
        { t: 'ul', items: [
          'In the header, the **Accuracy** of the model the chart is drawn from, and next to the series type, its records and quality score.',
          '**Run details**: a disclosure with how the forecast was produced and what the ordering policy would have done.',
          'Above the chart: **Chart** (Line or Bar), **Model** (see another model’s curve) and **Likely range** (show or hide the band).',
          'Two rows of figures: Average sales, Sales range and Reliability; Variability, Historical points, Forecast steps, Chosen model’s average error and Best model.',
          'At the bottom: original frequency, applied view, history and forecast points, model, and how many gaps and outliers were detected.',
        ] },

        { t: 'h2', id: 'metrics', text: 'The Metrics tab (technical view)' },
        { t: 'p', text: 'It lists every model that ran on that product, sorted by **Cost**: what being wrong with each would cost, counting a shortage as three times as expensive as a surplus. The first one carries the "BEST" tag, which is why the winner may not be the one with the lowest WAPE. See [How the models compete](/docs/conceptos/como-compiten-los-modelos).' },
        { t: 'p', text: 'Models are shown as "Model 1", "Model 2"… and the numbering is the same across the app. The references — "Reference (last value)", "Reference (season)" and "Reference (average)" — are the bar to beat and never win.' },
        { t: 'h2', id: 'export', text: 'Export' },
        { t: 'img', src: 'pronosticos-05-exportar', size: [2880, 1800], alt: 'Export menu open with CSV, PNG, PDF and Excel', caption: 'Export the open product in four formats.' },
        { t: 'dl', items: [
          ['CSV — chart data', 'The dates with sales and forecast.'],
          ['PNG — chart image', 'The image as you see it.'],
          ['PDF — full report', 'Chart, statistics and model performance.'],
          ['Excel (.xlsx)', 'Summary, forecast and metrics sheets.'],
        ] },

        { t: 'h2', id: 'compare', text: 'Compare runs' },
        { t: 'img', src: 'pronosticos-06-comparar', size: [2880, 1800], alt: 'Several updates compared on one chart with their model, horizon and accuracy table', caption: 'Up to six runs on the same time axis.' },
        { t: 'steps', items: [
          'Switch to the **Technical view** and click **“Compare”**.',
          'In **“Add an update”** pick another run (up to 6 at a time, including “the one you are viewing”).',
          'Choose the **Product** or “All products (total)” and the **Period**.',
          'Read the chart (with **Actual sales**) and the table with Update, Model, Horizon and Accuracy. **Only** keeps one series, **Show all** brings them back; **Show full history** / **Focus on the forecast** change the range.',
          'Click **“Compare”** again to leave.',
        ] },

        { t: 'h2', id: 'empty', text: 'When there are no forecasts' },
        { t: 'p', text: 'With no runs, the list says “There are no products to analyse yet” with **“Upload sales history”**, which leads to [My sales](/docs/tutorial-datos-y-analisis/mis-ventas). If part of the results fails to load, a notice names what is missing and offers a retry.' },
        { t: 'p', text: 'More context: [How the models compete](/docs/conceptos/como-compiten-los-modelos), [Granularity](/docs/conceptos/granularidad) and [Stock signals](/docs/conceptos/semaforo).' },
      ],
    },
    'tutorial-datos-y-analisis/precision': {
      title: 'Forecast vs. reality',
      nav: 'Forecast vs. reality',
      description: 'Compare what a finished run predicted with what really sold afterwards: a verdict in plain words, the error per product, and a back-test to measure without waiting for the future.',
      blocks: [
        { t: 'p', text: 'The [Forecast vs. reality](app:/precision) screen answers one question: **can I trust this forecast?** It takes a finished run, looks among your sales files for the ones with real sales on the dates that run forecast, and measures the difference. The forecasting engine does all the maths; the screen shows it and says it in words.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Every role sees the comparison. Only an **analyst** or an **admin** can start a back-test; a read-only user sees “An analyst or admin can start a back-test.” instead.' },
        { t: 'img', src: 'precision-01-pantalla', size: [2880, 1800], alt: 'Forecast vs. reality screen with the Run and Compare with selectors, the run summary and the No later sales yet notice', caption: 'Right after training, a run has no real sales to compare with yet: the screen explains it and offers a back-test.' },

        { t: 'h2', id: 'selectors', text: 'Choosing what to compare' },
        { t: 'dl', items: [
          ['Run:', 'All your finished runs, archived ones included (marked “(Archived)”) and back-tests (marked “(Back-test)”), newest first. On opening, the screen picks the run in the link (`?session=`), else the one the app plans from, else the most recent.'],
          ['Compare with:', 'The file with the real sales. By default **“Automatic (the file that overlaps most)”**: StockAI picks the file whose dates best cover the forecast period. You can force any other, new or old; each option shows its name and date range.'],
        ] },
        { t: 'p', text: 'Under the selectors a card sums up the run: **“This run forecast from … to … (N days/weeks/months).”** and **“It was trained on "file", with data from … to ….”** A back-test says so: “This is a back-test: it was trained without the last N periods and is compared with the full file.”' },

        { t: 'h2', id: 'tracking-cards', text: 'The two automatic cards' },
        { t: 'p', text: 'They appear only when they have something to say.' },
        { t: 'dl', items: [
          ['Automatic tracking', 'Compares the run’s error against real sales with its error at training time. It says “The forecast is performing N% worse than when it was trained.”, “The forecast is holding in line with its training accuracy.”, that there are still too few sales to judge, or that the run kept no training accuracy. It updates itself when you upload new sales. **It is a notice: nothing retrains automatically.**'],
          ['Value of your forecast adjustments', 'Only if someone adjusted this run’s forecast by hand (in [Consensus](/docs/tutorial-datos-y-analisis/consenso) or in Forecasts). It compares each adjustment with the model’s untouched forecast on the same real sales: “Your adjustments improved/worsened the forecast error by N%”, on how many points it landed closer or farther, and the direction of the error (model → adjustment). With more than one person or reason it breaks it down per person and per reason. If sales for those periods have not arrived yet, it says how many adjustments are waiting to be measured.'],
        ] },

        { t: 'h2', id: 'verdict', text: 'The verdict and the indicators' },
        { t: 'p', text: 'When there are real sales to compare, a card says which file was used (“Compared with "…" (uploaded …), with sales up to ….”), how many forecast periods could be compared, and the verdict:' },
        { t: 'table', head: ['Verdict', 'When'], rows: [
          ['“Your forecasts are on target”', 'Weighted error (WAPE) of 20% or less.'],
          ['“Your forecasts are usable but loose” — keep a safety cushion', 'WAPE between 20% and 40%.'],
          ['“Your forecasts are not hitting the mark” — review your data or retrain', 'WAPE above 40%.'],
          ['“There are still too few periods to judge”', 'Fewer than 5 points compared: no judgement is made.'],
        ] },
        { t: 'p', text: 'Below it, the direction of the error: **“They tend to overshoot”** (overstock risk), **“They tend to fall short”** (stock-out risk) or **“No important bias”**. It counts as bias when the forecast leans more than 10% to one side.' },
        { t: 'dl', items: [
          ['Weighted error (WAPE)', 'How far off the forecast was, measured against the units sold. Lower is better. It is the verdict’s number.'],
          ['Average error (MAPE)', 'The average percentage error of each period; it weighs big and small products equally.'],
          ['Bias', 'Positive: the forecast ran high. Negative: it ran low.'],
          ['Periods compared', 'How many date-product pairs with both a forecast and a real sale were compared.'],
          ['Products', 'How many products entered the comparison.'],
        ] },
        { t: 'p', text: 'Hover an indicator’s name to read its explanation.' },

        { t: 'h2', id: 'chart-table', text: 'The chart and the per-product table' },
        { t: 'p', text: 'The **“Forecast vs. actual”** chart draws the forecast as a dashed line and what sold as a solid line. Hover a point to see its date and value. It starts with **all products** added up.' },
        { t: 'p', text: 'The **“By product (the ones that missed most first)”** table gives, per product: forecast, actual, weighted error, bias as a number and in words (“Over-forecast: ran above what sold”, “Under-forecast: ran below what sold”, “No bias”) and periods compared. If there are more products than fit, the footer says “Showing N of M products.”' },
        { t: 'steps', items: [
          'Click a product’s row: it is highlighted and the chart switches to “product {code}”, with its error and bias above it.',
          'Click **“Show all”** (top right of the chart) to go back to the total.',
        ] },
        { t: 'note', tone: 'info', title: 'A missing figure is not a zero', text: 'If a product has no recorded sale on a date, that period is not compared and does not count as zero sales. The note “N periods were not compared because there is no recorded sale of that product on that date.” tells you how many were left out.' },

        { t: 'h2', id: 'files', text: 'Your files against this forecast' },
        { t: 'img', src: 'precision-03-archivos', size: [2880, 1800], alt: 'Expanded list of files with their dates, their overlap with the forecast and the Compare button', caption: 'Each file says whether its dates cover the forecast period.' },
        { t: 'p', text: 'Click **“Your N files against this forecast”** to expand all your sales files. For each: name (the training file carries “the one it was trained on”), **Dates with data** and **Overlap**:' },
        { t: 'dl', items: [
          ['Covers all', 'Its dates cover the whole forecast period.'],
          ['Covers part', 'Only part of the forecast dates.'],
          ['Ends before / Starts after', 'It has no sales on the forecast dates.'],
          ['No dates', 'The file’s dates could not be read.'],
          ['Different columns / No rows / Could not be read / Not checked yet', 'The file lacks the run’s columns, is empty, could not be opened, or has not been checked yet.'],
        ] },
        { t: 'p', text: 'Each row’s **“Compare”** button does the same as picking that file in “Compare with:”.' },

        { t: 'h2', id: 'nothing-to-compare', text: 'When there is nothing to compare' },
        { t: 'p', text: 'The screen never goes blank: it explains why it cannot measure and what to do. The cases are:' },
        { t: 'dl', items: [
          ['No later sales yet', 'You only have the file the run was trained on and the forecast starts after it. That is normal right after training.'],
          ['The new sales do not cover the forecast period', 'The chosen file (or every file) has no sales on those dates. The file list shows how far each one reaches.'],
          ['The dates match, but the products do not', 'Check that product codes are written the same way in both files.'],
          ['That file is no longer available', 'Choose another one from the list.'],
          ['This run has no saved forecast', 'Choose another finished run.'],
          ['We could not read the later sales', 'The file does not have the columns the run used, or it could not be opened.'],
        ] },
        { t: 'p', text: 'Each notice carries two buttons: **“Upload sales”** (takes you to [Files](/docs/tutorial-datos-y-analisis/archivos)) and **“Run a back-test”** (scrolls down to the back-test card).' },

        { t: 'h2', id: 'backtest', text: 'Back-test: measure without waiting for the future' },
        { t: 'img', src: 'precision-04-prueba-historica', size: [2356, 282], alt: 'Back-test card with the Hold out the last field and the Run the back-test button', caption: 'A back-test creates a new run; it does not touch your files or the chosen run.' },
        { t: 'p', text: 'If you do not want to wait for new sales, a back-test hides the last periods of your data, forecasts from what came before, and compares it with what really sold in those periods.' },
        { t: 'steps', items: [
          'Pick the **Run** you want to test at the top.',
          'In **“Hold out the last”** type how many periods to hide (in the run’s unit: days, weeks or months; 4 by default).',
          'Click **“Run the back-test”**. The button shows “Starting…”.',
          'You will see “Done: the calculation started with data through …”. It takes a few minutes; the **“See the history”** link takes you to [History](/docs/tutorial-datos-y-analisis/historial) to follow it.',
          'When it finishes, pick it under **“Run”** (it is listed as “Back-test: … (last N held out)”) to see the comparison.',
        ] },
        { t: 'note', tone: 'warn', title: 'What is refused', text: 'A back-test is refused if the file the run was trained on no longer exists, if the run is missing configuration, if you ask to hide more periods than that granularity’s forecast reaches, or if hiding them would leave too little history. It counts as one more run against your plan’s ceiling: at the ceiling it is refused (nothing is ever deleted to make room). It also stores a trimmed copy of the file as one more file, named “… (until date)”.' },
        { t: 'note', tone: 'info', title: 'It does not affect your purchasing', text: 'Back-test runs are never used for planning or for the stock signals.' },

        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[Forecasts](/docs/tutorial-datos-y-analisis/pronosticos): the forecast evaluated here, with a direct link to this screen.',
          '[History](/docs/tutorial-datos-y-analisis/historial): every run, back-tests included.',
          '[How the models compete](/docs/conceptos/como-compiten-los-modelos): the accuracy measured at training time.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/plan-de-demanda': {
      title: 'Demand plan',
      description: 'Freeze the demand plan (forecast + adjustments + committed demand) as a version, send it for approval, compare versions, and measure whether the approved plan beat the model.',
      blocks: [
        { t: 'p', text: 'The [Demand plan](app:/plan-de-demanda) screen is a formal record of the plan, S&OP style: you save a snapshot of the current plan, someone with the authority approves or rejects it, and once the periods close StockAI measures whether the agreed plan was more accurate than the statistical forecast.' },
        { t: 'note', tone: 'info', title: 'It does not change your purchasing', text: 'The screen says so at the top: “A version is a record and a measurement: it does not change purchase recommendations.” The stock signals and the Purchasing panel keep reading the live forecast, adjustments and commitments, not the approved version.' },
        { t: 'img', src: 'plan-de-demanda-01-pantalla', size: [2880, 1800], alt: 'Demand plan screen with the Save current plan as version form and the list of versions', caption: 'At the top, the form that freezes the plan; below, the saved versions with their status.' },

        { t: 'h2', id: 'roles', text: 'Who can do what' },
        { t: 'table', head: ['Action', 'Who'], rows: [
          ['View versions, their details and accuracy, compare', 'Every role'],
          ['Save a version, comment and submit it', 'Analyst and admin'],
          ['Approve or reject', 'Admins and analysts flagged as approvers (the same flag that approves purchase orders, see [Approvals](/docs/tutorial-compras/aprobaciones))'],
        ] },
        { t: 'p', text: 'A read-only user sees “You can view the versions; saving and submitting them is for analysts and administrators.” instead of the form.' },

        { t: 'h2', id: 'what-is-frozen', text: 'What a version freezes' },
        { t: 'p', text: 'For each product and future period, the version stores four numbers:' },
        { t: 'dl', items: [
          ['Forecast', 'The statistical forecast of the winning model of the run the app plans from.'],
          ['Adjustments', 'The manual adjustments active on that forecast (made in [Consensus](/docs/tutorial-datos-y-analisis/consenso) or in Forecasts).'],
          ['Committed', 'Committed demand: customer orders you already know are coming.'],
          ['Plan', 'Forecast + adjustments + committed, never below zero. It is the version’s main figure.'],
        ] },
        { t: 'p', text: 'A product with commitments only (no forecast) is included too, tagged **“commitments only”**.' },

        { t: 'h2', id: 'save', text: 'Save the current plan as a version' },
        { t: 'dl', items: [
          ['Name', 'Up to 120 characters. Left empty, the placeholder is used: “Plan {month year}”.'],
          ['Periods to freeze (empty = every future one)', 'How many periods ahead to store, 1 to 520, in the run’s granularity. Empty stores every period the forecast has.'],
          ['Note (optional)', 'Up to 1,000 characters; shown under the version’s title.'],
        ] },
        { t: 'steps', items: [
          'Type a name (or keep the suggested one), and optionally the number of periods and a note.',
          'Click **“Save version”**.',
          'You will see “Version "…" saved as a draft.”: the version is listed first, as **Draft**, and its details open.',
        ] },
        { t: 'note', tone: 'warn', title: 'When it is refused', text: 'A finished, active run is needed: if there is none, or the run the app plans from is archived or a back-test, nothing is saved. It is also refused if the plan is too large to store as one version (choose fewer periods) or if the company already keeps the maximum of 1,000 versions.' },

        { t: 'h2', id: 'versions', text: 'The list of versions' },
        { t: 'p', text: 'Each version shows its name, its status, “N periods · first – last · N products”, “Saved by … on …” and the **Plan** total. If there are approvers, a line above the list says how many. **“View details”** opens the version under the list; **“Close”** closes it.' },
        { t: 'dl', items: [
          ['Draft', 'Just saved. It can be submitted for approval.'],
          ['Awaiting approval', 'Waiting for an approver’s decision.'],
          ['Approved', 'The company’s approved plan. There is only one at a time.'],
          ['Rejected', 'Rejected with a reason. Final for that version.'],
          ['Superseded', 'It was approved and another version was approved later.'],
        ] },

        { t: 'h2', id: 'detail', text: 'A version’s details' },
        { t: 'img', src: 'plan-de-demanda-02-detalle', size: [2880, 1800], alt: 'Version details with the Forecast, Adjustments, Committed and Plan totals, the plan by period and the products', caption: 'The details: totals, plan by period, products, history and the sign-off area.' },
        { t: 'ul', items: [
          'The four totals: **Forecast**, **Adjustments**, **Committed** and **Plan**.',
          '**Plan by period**: a table with the same four numbers per period.',
          '**Products**: the version’s products, largest plan first, 20 at a time (“Showing 20 of N products.”). The **“Search SKU”** box filters by code.',
          '**Accuracy of the approved plan**: only on approved or superseded versions (see below).',
          '**History**: who saved, submitted, approved, rejected or commented, with the date and the comment. An approval by the only person with authority is marked “Self-approved: they were the only person with approval authority.”',
        ] },

        { t: 'h2', id: 'sign-off', text: 'Submit, approve or reject' },
        { t: 'p', text: 'At the bottom of the details (analysts and admins only) there is the **Comment** box and the buttons that fit the version’s status.' },
        { t: 'steps', items: [
          'On a **Draft** version, click **“Submit for approval”** and confirm. The dialog reminds you: “The version’s numbers are already frozen; to change them, save a new version.”',
          'An approver opens the version **Awaiting approval**, optionally writes a comment, and clicks **“Approve”** or **“Reject”**.',
          'Approving asks “Approve "…"?”: it becomes the approved plan and the previously approved version becomes **Superseded**.',
          'To reject, first write the reason in **Comment** (at least 3 characters; otherwise the screen asks “Write in the comment why you are rejecting the plan.”) and confirm. Rejection is final for that version.',
        ] },
        { t: 'img', src: 'plan-de-demanda-03-aprobacion', size: [2880, 1800], alt: 'Sign-off area with the Comment box and the Comment and Submit for approval buttons', caption: 'The buttons change with the version’s status.' },
        { t: 'p', text: 'The **“Comment”** button adds the text to the history without changing the status; it works in any status.' },
        { t: 'note', tone: 'warn', title: 'Nobody approves their own', text: 'Whoever submitted the version cannot approve it when another approver exists: the button is disabled and “You submitted this version: another person with the authority must approve it.” is shown. If they are the only person with authority, they can approve it and the history marks it as self-approved. A non-approver sees “You do not have the authority to approve plans…”.' },

        { t: 'h2', id: 'accuracy', text: 'Accuracy of the approved plan' },
        { t: 'p', text: 'On an approved or superseded version, StockAI compares the plan and the statistical forecast with what sold, over the same products and closed periods. It shows **Plan error (WAPE)**, **Model error (WAPE)**, **Plan bias** and **Model bias**, the verdict (“The agreed plan beat the model: N% less error.”, “…did worse than the model.”, “…were about equally accurate.” or “too little data”) and the **Products with the largest plan error**.' },
        { t: 'p', text: 'While it cannot measure, it says why: no period has closed yet (and when the first one closes), periods closed but no sales are loaded for them, or no sales file covers them yet. Points with no recorded sale do not count as zero, and products planned from commitments only are not compared because they have no statistical forecast.' },

        { t: 'h2', id: 'compare', text: 'Compare two versions' },
        { t: 'img', src: 'plan-de-demanda-04-comparar', size: [2880, 1800], alt: 'Compare two versions card with the Version A and Version B selectors', caption: 'See which products changed between two versions.' },
        { t: 'steps', items: [
          'In **“Version A (before)”** and **“Version B (after)”** pick two different versions (by default, the second newest and the newest).',
          'Click **“Compare”**.',
          'Read the summary: “N products changed over the N periods both cover. Total: A → B.”, and below each product with **Plan A**, **Plan B** and the change in units and %. Products present in only one version are tagged “only in A” or “only in B”.',
        ] },
        { t: 'p', text: 'With fewer than two versions the card says “Save at least two versions to compare them.” If they share no period: “These versions do not cover any period in common.”' },

        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[Consensus](/docs/tutorial-datos-y-analisis/consenso): where the adjustments that enter the plan are proposed and approved.',
          '[Forecast vs. reality](/docs/tutorial-datos-y-analisis/precision): the statistical forecast’s accuracy per run.',
          '[Forecasts](/docs/tutorial-datos-y-analisis/pronosticos): where the Forecast column comes from.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/consenso': {
      title: 'Forecast consensus',
      nav: 'Consensus',
      description: 'Sales, finance and operations submit adjustments to the statistical forecast with a reason; your company’s rule turns them into one consensus, an approver publishes it and, once real sales arrive, StockAI measures who was right.',
      blocks: [
        { t: 'p', text: 'The [Consensus](app:/consenso) screen is the S&OP process for the forecast: each function (Sales, Finance, Operations) says how much it would raise or lower a product’s demand in a period, and why. Every version is kept with who, when and why. Your company’s **rule** turns those adjustments into a consensus; an approver publishes it, and only then does planning read it.' },
        { t: 'note', tone: 'info', title: 'Nothing changes until it is published', text: 'The screen says so at the top: none of this changes a purchase recommendation until an approver publishes a consensus. With nothing published, StockAI calculates exactly as before. The forecasting engine is never retrained: the consensus is layered on top.' },
        { t: 'p', text: 'At the top you pick the **Forecast** (the finished run you work on; by default the one the app plans from). If there is none, the screen says “There is no completed forecast yet to build a consensus on.” Below are the four tabs: **Adjustments**, **Consensus**, **Accuracy** and **Rule**.' },

        { t: 'h2', id: 'roles', text: 'Who can do what' },
        { t: 'table', head: ['Action', 'Who'], rows: [
          ['See every tab', 'Every role'],
          ['Submit adjustments', 'Analysts assigned to that function on the Rule tab; an admin can speak for any'],
          ['Propose a consensus, refresh the evidence', 'Analyst and admin'],
          ['Approve and publish, reject, withdraw', 'Admins and designated approvers'],
          ['Change the rule and who speaks for each function', 'Admin only'],
        ] },

        { t: 'h2', id: 'adjustments', text: 'Adjustments tab' },
        { t: 'dl', items: [
          ['Product (code)', 'The product code as it appears in your sales.'],
          ['You speak for', 'The function you submit for. Only the functions you are assigned to are listed.'],
          ['From / To', 'The period the adjustment covers. Today by default.'],
          ['Adjustment (%)', '+10 raises demand by 10%, -5 lowers it by 5%; up to 2 decimals (comma or point).'],
          ['Reason', 'Promotion, Price change, New customer, Lost customer, Seasonality, Supply issue, Market news, Data error, Budget target, Capacity constraint or Other.'],
          ['Note (required when the reason is "Other")', 'Up to 300 characters.'],
        ] },
        { t: 'steps', items: [
          'Type the product code.',
          'Pick the function you speak for, the period, the percentage and the reason.',
          'Click **“Submit adjustment”** (enabled once there is a code).',
          'You will see “{function} adjustment saved for {code}.” and it appears under **Current adjustments**.',
        ] },
        { t: 'note', tone: 'info', title: 'To correct, submit again', text: 'An adjustment from the same function for the exact same period replaces the previous one; the previous one is not deleted, it stays in the history. Tick **“Show every version”** to see them all: superseded ones are dimmed and tagged “superseded”.' },
        { t: 'p', text: 'The **Current adjustments** table shows Product, Function, Period, Adjustment, Reason (with the note), Who and when, and Revision. If you are not assigned to any function, instead of the form you see “You do not speak for any function. Ask an administrator to assign you on the Rule tab.”' },

        { t: 'h2', id: 'consensus', text: 'Consensus tab' },
        { t: 'p', text: '**“Consensus under the current rule”** is a preview: “N periods across N products, from N current adjustments”, the rule in one sentence, and a table with Product, Period, **Consensus** (the agreed percentage), **How it was decided** (“Sales decides” or “Weighted average”) and **What each function said** (with “limited by the cap” when a figure was trimmed). **“Show more”** loads more periods.' },
        { t: 'steps', items: [
          'Review the preview.',
          'Type a **Version name** (empty uses “Consensus {month year}”) and optionally a **Note**.',
          'Click **“Propose this consensus”**. You will see “Version "…" proposed. It stays frozen until an approver decides.”',
          'An approver opens the version with **“Open”**, optionally writes a **Decision comment**, and clicks **“Approve and publish”** or **“Reject”** (rejecting needs a comment of at least 3 characters).',
        ] },
        { t: 'p', text: 'A version’s details show the rule it was frozen with (priority and caps, or weights and caps), its lines, and the history (who proposed, approved, rejected or withdrew it). When a consensus is published, a green line at the top reads “Published consensus: "…". Planning reads it instead of the manual adjustments of the same dates.”' },
        { t: 'dl', items: [
          ['Proposed', 'Frozen, waiting for a decision.'],
          ['Published', 'Approved: planning reads it. Only one at a time; publishing another replaces it, and the old one stays on record.'],
          ['Rejected', 'Rejected with the comment. No purchase changes.'],
          ['Withdrawn', 'It was published and was withdrawn with **“Withdraw”** (asks for a reason): planning goes back to the statistical forecast and the manual adjustments.'],
          ['Superseded', 'A newer version was published.'],
        ] },
        { t: 'note', tone: 'warn', title: 'When it cannot be approved', text: 'If a function revised its adjustment after the proposal, the version no longer reflects what is current: “It cannot be approved: propose the consensus again.” If all its periods have passed, the screen warns you. Whoever proposes does not approve their own when another approver exists; if they are the only one, the note “Approved by the person who proposed it: they were the company’s only approver.” is kept.' },

        { t: 'h2', id: 'accuracy', text: 'Accuracy tab' },
        { t: 'p', text: '**“Value added by each adjustment”** compares, once real sales arrive, the statistical forecast, the adjusted one and what sold. A positive **Improvement** means the adjustment came closer to reality than the model alone.' },
        { t: 'steps', items: [
          'Upload recent sales in [Files](/docs/tutorial-datos-y-analisis/archivos).',
          'Click **“Refresh with real sales”** (analyst or admin). You will see “Evidence refreshed: N product-periods with real sales.” or why it could not be measured.',
          'Read the tables: **Published consensuses**, **By function**, **By person**, **By reason** and **By adjustment**. Each has Points, Statistical error, Adjusted error, Improvement and Verdict (Improved, Worsened, No difference, Too little data, No data).',
        ] },
        { t: 'p', text: 'With no adjustments, the tab says “There are no adjustments or consensuses to measure yet.”; with adjustments but no compared sales, “No real sales have been compared yet…”.' },

        { t: 'h2', id: 'rule', text: 'Rule tab' },
        { t: 'dl', items: [
          ['Priority: the first function that submitted an adjustment decides', 'You order the three functions in **Position 1, 2 and 3**. For each period, the first one in the list that submitted something wins.'],
          ['Weighted average with caps', 'A **Weight** of 0 to 1000 per function. Only the functions that submitted an adjustment count; a weight of 0 is no vote.'],
          ['Downward cap (%, from 0 to -100) / Upward cap (%, from 0 to 1000)', 'Every submitted figure is first limited to these caps.'],
          ['Who speaks for each function', 'Checkboxes per person and function. An analyst can only submit for the functions they are assigned to.'],
        ] },
        { t: 'steps', items: [
          'Pick the rule and fill in the order or the weights.',
          'Set the caps.',
          'Tick who speaks for Sales, Finance and Operations.',
          'Click **“Save the rule”**. You will see “Rule saved.”',
        ] },
        { t: 'note', tone: 'warn', title: 'Until there is a rule', text: 'If the rule was never saved, the tab warns “The rule has not been chosen yet: nobody can propose a consensus until an administrator chooses it.” Changing the rule does not change versions already proposed or published.' },
        { t: 'p', text: 'A non-admin sees the rule read-only and the list of who speaks for each function.' },

        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[Demand plan](/docs/tutorial-datos-y-analisis/plan-de-demanda): freeze the plan with its adjustments and approve it as a version.',
          '[Forecast vs. reality](/docs/tutorial-datos-y-analisis/precision): the “Value of your forecast adjustments” card.',
          '[Approvals](/docs/tutorial-compras/aprobaciones): where approvers are designated.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/escenarios': {
      title: 'Scenario simulation',
      nav: 'Scenarios',
      description: 'What if you sell more, a supplier is late, or you raise safety stock? Build rules, simulate, and compare against your current plan in money, units and urgent products, without touching your inventory.',
      blocks: [
        { t: 'p', text: '[Scenarios](app:/escenarios) recalculates your purchasing under assumptions you set and puts it next to the current plan. **Nothing you do here touches your inventory or your orders**: it is a simulation.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Every role can build rules, simulate and load saved scenarios. **Saving** and **deleting** scenarios is for analysts and admins.' },
        { t: 'p', text: 'At the top right, **“Forecast session”** picks the finished run to simulate on. With none, the screen says “You need a finished forecast before you can simulate scenarios.” with a button to upload your sales. The screen has three columns: the rules, the result and the saved scenarios.' },
        { t: 'img', src: 'escenarios-01-pantalla', size: [2880, 1800], alt: 'Scenarios screen with the Scenario rules column, the Set your assumptions and simulate panel with three examples, and Saved scenarios', caption: 'Before simulating: the rules on the left and three examples to start from.' },

        { t: 'h2', id: 'rules', text: 'Scenario rules' },
        { t: 'p', text: 'Each rule is a card with its **Rule type**, a help line and its fields. When the screen opens there is already a **Demand change** rule with multiplier 1.4. The card’s **X** (**Remove rule**) deletes it; **“Add rule”** adds another. You can combine several.' },
        { t: 'table', head: ['Rule type', 'What it does', 'Fields'], rows: [
          ['Demand change', 'Multiplies forecast demand. 1.4 = sells 40% more.', 'Multiplier (0.01 to 10), Product (optional) or Category (optional), From and To.'],
          ['Promotion', 'Same as a demand change, but limited to the promotion dates.', 'The same as Demand change; here the dates matter. Starts at 1.5.'],
          ['Supplier delay', 'Adds days to the lead time. Longer lead time = more urgency.', 'Extra days (0 to 365, starts at 7) and Supplier (optional).'],
          ['Safety stock', 'Recomputes at a different service level. Higher level = bigger cushion.', 'Safety against running out: 90%, 95%, 97% or 99% (starts at 99%).'],
        ] },
        { t: 'p', text: 'Product and category exclude each other: typing one clears the other. Leave both empty to apply the rule to the whole portfolio (“All products”).' },

        { t: 'h2', id: 'simulate', text: 'Simulate' },
        { t: 'steps', items: [
          'Pick the **Forecast session**.',
          'Adjust the rule that is already there, or change its type, and add the ones you need.',
          'Click **“Simulate”**. While it calculates it says “Simulating…”.',
          'Read the result. If you change something, click **“Simulate again”**.',
        ] },
        { t: 'p', text: 'Shortcut: before the first simulation, the middle panel offers **“Or try an example”** with three buttons that load the rule and simulate in one go: **Demand +40%**, **Supplier 7 days late** and **Service level 99%**.' },
        { t: 'img', src: 'escenarios-02-resultado', size: [2880, 1800], alt: 'Current plan vs scenario result with the simulated assumptions, the What this means box and four indicators with bars', caption: 'The result: assumptions, a reading in words and four indicators.' },

        { t: 'h2', id: 'result', text: 'Reading the result' },
        { t: 'dl', items: [
          ['Current plan vs scenario', 'The header says how many series were adjusted and at what service level it was calculated.'],
          ['Assumptions simulated', 'One chip per rule: type, value (×1.4, +7 days, 99%) and what it applied to.'],
          ['What this means', 'The result in sentences: how many units and how much money more or less you would order, how many products move to “order now” or stop being urgent, and how many more or fewer would be overstocked. If nothing changes: “your current plan holds up”. If the session has no inventory loaded it says so: without stock there are no purchases to compare.'],
          ['Purchase value, Units to order, Products to order now, Products with overstock', 'Four indicators with the scenario figure, two bars on the same scale (grey the current plan, colour the scenario) and the difference, or “No change”.'],
          ['Show every figure', 'Expands the full table with Current plan, Scenario and Difference for each metric.'],
        ] },
        { t: 'img', src: 'escenarios-03-productos', size: [1408, 4254], alt: 'Most affected products table with the signal, quantity to order, difference, daily demand and lead time', caption: 'Which products change most under the scenario.' },
        { t: 'p', text: '**“Most affected products”** lists, per product: the **Signal** under the scenario, **Quantity to order**, **Difference** against the plan, **Daily demand** and **Lead time (days)**. If the scenario changes no purchase: “This scenario changes no purchasing decision.”' },

        { t: 'h2', id: 'save-load', text: 'Save, load and delete scenarios' },
        { t: 'steps', items: [
          'In **“Save scenario”** type a name (for example “Black Friday +40%”). Without a name the screen asks “Give the scenario a name to save it.”',
          'Click **“Save”**. You will see “Scenario saved” and it appears under **“Saved scenarios”** with its number of rules.',
          'Later, click **“Load”**: its rules and name are put back and it is simulated again on the current forecast.',
          'The trash can (**Delete**) removes it from the list; for a few seconds you can click **Undo** on the notice.',
        ] },
        { t: 'note', tone: 'info', title: 'Saved scenarios belong to a session', text: 'Each scenario is saved inside the chosen forecast session. If you switch session, the list shows that session’s scenarios, and the previous result is cleared so it never shows figures from another forecast.' },

        { t: 'note', tone: 'warn', title: 'Simulating changes nothing', text: 'It does not move your stock, create orders or touch the stored forecast. If you want a high season to really change what we suggest you order, record it as an event in Inventory ("Events and seasons").' },
        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[Safety stock](/docs/conceptos/stock-de-seguridad) and [Reorder point](/docs/conceptos/punto-de-reorden): what the safety stock and delay rules change.',
          '[Stock signals](/docs/conceptos/semaforo): the result’s Signal column.',
          '[Purchasing panel](/docs/tutorial-compras/panel-de-compras): where you actually buy.',
        ] },
      ],
    },
    'tutorial-datos-y-analisis/impacto': {
      title: 'Impact & ROI',
      nav: 'Impact',
      description: 'The record of what you did with StockAI: orders generated, urgent lines ordered, purchase value managed, how often you followed the recommendations, and how your overstock changed month by month.',
      blocks: [
        { t: 'p', text: '[Impact & ROI](app:/impacto) adds up records the app already wrote: the orders you generated, the decisions you made on each recommendation, and the monthly measurements of your inventory. It is read-only and every role can see it.' },
        { t: 'note', tone: 'info', title: 'Records, not promises', text: 'StockAI does not estimate savings or count stockouts avoided: that would require knowing what would have happened had you not bought, and that is not in your data. Each figure says what was recorded, and when there is no data it says so instead of showing a zero.' },
        { t: 'img', src: 'impacto-01-pantalla', size: [2880, 1800], alt: 'Impact and ROI screen with the recap of the last closed month and the counters of your history with StockAI', caption: 'At the top, the recap of the last closed month; below, your cumulative history.' },

        { t: 'h2', id: 'monthly-recap', text: 'Monthly recap' },
        { t: 'p', text: 'The first card, **“Recap for {month}”**, always covers the **last closed month** and is the same recap you receive by email on the first day of each month. Its headline says how much your idle inventory dropped, or “This is what you did with StockAI in {month}.” when there is no drop to show.' },
        { t: 'dl', items: [
          ['purchase orders generated', 'Orders you generated from StockAI during the month.'],
          ['of the recommendations you decided on', 'The adoption percentage: you followed N of the N lines you actually decided on. The ones you let pass untouched are on neither side. Shown only if there were decisions.'],
          ['urgent lines you ordered', 'Lines flagged “Order now” that you did order this month. It counts lines, not distinct products, and does not check that they arrived.'],
          ['less overstock', 'The difference between the value of your overstocked inventory at the start and the end of the month. Overstock also falls when you sell, record shrinkage, delete products or retrain, so it is not all down to your purchasing. It says “Not available” without two consecutive measurements, and explains separately when overstock **grew** (that is not missing data).'],
          ['in managed purchases', 'Units ordered times unit cost, whether or not they arrived. Prefixed with “≥” when only some lines carried a cost: the real value is at least that. “Not available” if no product has a cost.'],
        ] },
        { t: 'p', text: 'The **“Where each number comes from”** box explains this on the screen itself. If no order was recorded that month, the card says “Not enough history to compute this yet”.' },

        { t: 'h2', id: 'history', text: 'Your history with StockAI' },
        { t: 'dl', items: [
          ['purchase orders generated', 'The total since the first one, with the date (“since …”) and the days active.'],
          ['urgent lines you ordered', 'Every urgent line you ordered. It counts lines: ordering the same 30 urgent items every month for a year adds up to 360. It includes orders that have not arrived.'],
          ['purchases managed with StockAI', 'The value of the orders you approved, whether or not they arrived. If your products have no unit cost, you see **total units ordered** instead, with a hint to add costs.'],
        ] },

        { t: 'h2', id: 'adoption', text: 'Confidence in recommendations' },
        { t: 'img', src: 'impacto-02-adopcion', size: [2880, 1800], alt: 'Confidence in recommendations card with the adoption rate and the Monthly evolution table', caption: 'The adoption rate and the month-by-month evolution.' },
        { t: 'p', text: 'It appears once decisions are recorded (you approved or rejected lines in the Purchasing panel). It shows the **adoption rate** as a percentage and a bar: green from 70%, amber from 40%, red below. Underneath, “You followed N of M recommendations you actually decided on” and how many you dismissed — useful for fine-tuning lead times or service levels.' },

        { t: 'h2', id: 'monthly-evolution', text: 'Monthly evolution' },
        { t: 'dl', items: [
          ['Month', 'Each month with activity.'],
          ['Orders', 'Orders generated that month.'],
          ['Urgent lines ordered', 'In red when there are any.'],
          ['Value managed', 'Value of the month’s orders, or “—” without costs.'],
          ['% Adoption', 'That month’s adoption rate, or “—” without decisions.'],
          ['Overstock reduction', 'How much the overstock value dropped, “Your overstock went up this month” or “Not enough history yet”.'],
        ] },
        { t: 'p', text: 'On a phone each month is a card; tapping it opens a sheet with the five figures.' },

        { t: 'h2', id: 'bottom', text: 'At the bottom of the screen' },
        { t: 'ul', items: [
          '**“View orders and record receptions →”** takes you to [Orders](/docs/tutorial-compras/pedidos).',
          '**“Why this matters”** explains that these figures are records of what you did, not a measurement of what you avoided.',
          'With no orders yet, the **“No orders registered yet”** block with the **“Go to Inventory”** button.',
          'The date of the **last order registered**.',
        ] },
        { t: 'p', text: 'For the screen to have figures, generate orders from the [Purchasing panel](/docs/tutorial-compras/panel-de-compras) and record your products’ unit cost in [Inventory](/docs/tutorial-inventario/inventario).' },
      ],
    },
    'tutorial-datos-y-analisis/historial': {
      title: 'Update history',
      nav: 'History',
      description: 'Every time you uploaded sales and a forecast was calculated, it is kept here permanently: search, filter, sort by accuracy, open, rename, archive or restore it.',
      blocks: [
        { t: 'p', text: '[History](app:/historial) is the library of all your runs (each “update” is a sales upload with its forecast). Nothing expires: a run is kept for as long as the account exists. Archiving takes it off the working list without deleting anything, and it can be restored.' },
        { t: 'img', src: 'historial-01-lista', size: [2880, 1800], alt: 'Update history with the search box, the filters and the table of runs', caption: 'Search and filters at the top; one row per run.' },

        { t: 'h2', id: 'roles', text: 'Who can do what' },
        { t: 'p', text: 'Every role sees the history, opens results and compares with reality. **Rename**, **Archive** and **Restore** are for analysts and admins: a read-only user does not see those buttons.' },

        { t: 'h2', id: 'toolbar', text: 'Search, filter and sort' },
        { t: 'dl', items: [
          ['Search by name or file…', 'Searches the run’s name and the file’s name. It waits a moment after you type and goes back to page one.'],
          ['Status', '**All statuses**, **Completed**, **In progress** (queued or calculating), **Failed or cancelled** and **Not finished setting up** (runs left halfway through the wizard).'],
          ['Show', '**Active** (default), **Archived** or **All (including archived)**.'],
          ['Sort by', '**Newest first**, **Oldest first**, **Name (A–Z)**, **Highest accuracy first** and **Lowest accuracy first**.'],
        ] },
        { t: 'p', text: 'The list shows 25 runs per page. With more, the footer shows “1–25 of N”, “Page 1 of N” and the previous and next arrows. If a filter leaves nothing, you see “No update matches” with a **“Clear filters”** button.' },

        { t: 'h2', id: 'columns', text: 'The columns' },
        { t: 'dl', items: [
          ['Name', 'The run’s name, with the tags **Back-test** (see [Forecast vs. reality](/docs/tutorial-datos-y-analisis/precision#backtest)) and **Archived**. Archived rows are slightly dimmed.'],
          ['Status', 'Completed, Failed, Cancelled, Queued, Calculating, or a wizard stage (Draft, Data loaded, Data inspected, Columns configured, Features configured, Ready to calculate). A **Failed** run shows the engine’s **“Technical detail:”** underneath, in English: it is for whoever helps you look into it.'],
          ['File', 'The sales file it was calculated from.'],
          ['Created', 'The run’s date.'],
          ['Plan through', 'The forecast horizon.'],
          ['Detail', 'The granularity: Daily, Weekly or Monthly.'],
          ['Products', 'How many products it forecast.'],
          ['Accuracy', '100% minus the percentage error of each product’s best model on past tests, averaged over products (hover to read it).'],
          ['Models', 'The models trained; with more than two, “+N” and the full list on hover.'],
        ] },

        { t: 'h2', id: 'row-actions', text: 'Row actions' },
        { t: 'img', src: 'historial-02-renombrar', size: [2352, 296], alt: 'History row with the rename field and the Save name and Cancel editing buttons', caption: 'Renaming happens in the row itself.' },
        { t: 'dl', items: [
          ['Click the row', 'If the run is Completed, it opens its results in [Forecasts](/docs/tutorial-datos-y-analisis/pronosticos).'],
          ['Target · Compare with what happened', 'Opens [Forecast vs. reality](/docs/tutorial-datos-y-analisis/precision) on that run. Shown on completed runs once you have at least two.'],
          ['Pencil · Rename', 'Turns the name into an editable field.'],
          ['Box · Archive', 'Takes the run off the active list. Disabled while it is queued or calculating (“An update in progress cannot be archived”).'],
          ['Box with arrow · Restore', 'On archived runs: puts it back on the active list.'],
        ] },
        { t: 'steps', items: [
          'To rename, click the row’s **pencil**.',
          'Type the new name and press **Enter** or the tick (**“Save name”**). **Escape** or the X (**“Cancel editing”**) keeps the old name.',
        ] },

        { t: 'h2', id: 'archive', text: 'Archive and restore' },
        { t: 'img', src: 'historial-03-archivar', size: [2880, 1800], alt: 'Archive this update? dialog with the Cancel and Archive buttons', caption: 'Archiving asks for confirmation and explains that nothing is deleted.' },
        { t: 'steps', items: [
          'Click the row’s **box** icon.',
          'Read the “Archive this update?” dialog: the run leaves the active list, but its forecasts and results stay saved.',
          'Click **“Archive”** to confirm, or **“Cancel”**.',
          'To bring it back, choose **Show → Archived** and click **Restore** on its row.',
        ] },
        { t: 'note', tone: 'info', title: 'Nothing is deleted', text: 'No action on this screen deletes a run or its results; archiving is recorded in the [Activity log](/docs/tutorial-administracion/actividad). An archived run is not used for planning. Restoring counts it again as an active run against your plan’s ceiling: at the ceiling it is refused and the message says so.' },

        { t: 'h2', id: 'empty', text: 'When there are no runs yet' },
        { t: 'p', text: 'You see “You have not uploaded your sales yet” with a button to [My sales](/docs/tutorial-datos-y-analisis/mis-ventas). On a phone each run is a card; tapping it opens a sheet with every detail and the View results, Compare with what happened, Rename and Archive or Restore buttons.' },
      ],
    },
    'tutorial-datos-y-analisis/asistente': {
      title: 'AI assistant',
      nav: 'Assistant',
      description: 'Ask in plain language about your products, orders and suppliers: it answers with your account’s data. Keep conversations, star answers as favorites, and dictate with the microphone.',
      blocks: [
        { t: 'p', text: 'The [Assistant](app:/asistente) is an analyst that knows your account: what is in “Order now”, which orders are late, which supplier is slowest. You type a question and it answers with your figures, not generalities. Every role can use it; it answers only with what that user is allowed to see.' },
        { t: 'img', src: 'asistente-01-pantalla', size: [2880, 1800], alt: 'Assistant screen with the list of conversations on the left and the greeting with today’s summary and suggested questions', caption: 'Your conversations on the left; on the right, the greeting with today’s summary and questions about your account.' },

        { t: 'h2', id: 'when-off', text: 'When the assistant is off' },
        { t: 'p', text: 'The assistant needs a language model. When none is available, the screen says so **before** you type, in a notice above the conversation, and the text box reads “The assistant is not available on this installation”. There are two cases:' },
        { t: 'dl', items: [
          ['The installation has no model', '“This installation has no language model configured, so the assistant cannot answer. The rest of StockAI is unaffected…”. An admin also sees “You can also use your own OpenAI, Claude, Gemini or other account, even a free one.” with the **“Choose AI model”** link.'],
          ['Your company’s own provider is failing', '“Your AI provider (…) is failing:” or “…is paused after several failures:”, with the exact problem and how to fix it. Meanwhile the assistant answers from your data, without AI (a rule-based summary). An admin sees the **“Check the AI model”** link; everyone else, “Ask an administrator to check it.”'],
        ] },
        { t: 'img', src: 'asistente-02-modelo-ia', size: [2880, 1800], alt: 'AI model screen with the list of providers, the API key field and the Test connection and Save buttons', caption: 'In AI model the admin chooses the company’s provider.' },
        { t: 'steps', items: [
          'An **admin** opens [AI model](app:/modelo-ia) (from the notice’s link or from Settings).',
          'Pick a **Provider**: OpenAI, Claude (Anthropic), Google Gemini, Groq, OpenRouter, DeepSeek or an OpenAI-compatible server. Those with a free tier say so; **“Get a key”** opens the provider’s page.',
          'Paste the **API key** and choose the **Model**.',
          'Click **“Test connection”**: you will see “Connection works: {model} answered in N ms.” or “The test failed.”',
          'Click **“Save”**. The assistant uses that provider from the next question on.',
        ] },
        { t: 'note', tone: 'info', title: 'Your key and your data', text: 'The key is stored encrypted and never shown again. With your own provider, your questions go to that provider. If it fails, StockAI does not silently answer from another one: it tells you what failed. **“Back to StockAI’s default”** deletes the saved key. Only an admin can change the provider. More in [AI model](/docs/tutorial-administracion/modelo-ia) and [Assistant privacy](/docs/asistente/privacidad-del-asistente).' },

        { t: 'h2', id: 'start', text: 'Start a conversation' },
        { t: 'p', text: 'With no conversation open, the assistant greets you by name and sums up your day: how many products to order now and soon, how many late orders, how many overstocked and how many with no stock on record (or “Nothing urgent for now.”). Below, **“Ask me about your account”** offers ready-made questions about your data.' },
        { t: 'steps', items: [
          'Click a suggested question: it is sent right away and a conversation is created. Or click **“New Chat”** (or the **+** next to “Conversations”).',
          'Type in the box at the bottom. **Enter** sends; **Shift+Enter** adds a line break. You can also click the send button.',
          'While it thinks you see typing dots. The answer appears with the time and a source label.',
          'The conversation takes a title from your first question.',
        ] },
        { t: 'img', src: 'asistente-03-conversacion', size: [2880, 1800], alt: 'Conversation with a question and the assistant’s answer with its source label and the copy and save buttons', caption: 'Each answer says where it came from.' },
        { t: 'dl', items: [
          ['Your data', 'A model answer with figures from your account, verified.'],
          ['Check the figures', 'A model answer with a figure that could not be verified: check it before you decide.'],
          ['Summary of your data', 'A rule-based answer, without AI (when there is no model or the provider failed).'],
          ['General / General answer', 'A general question about forecasting or the platform.'],
          ['Off topic / No access', 'The question is not about your business, or asks for data your role cannot see.'],
          ['Error', 'No answer was obtained. The latest failed answer carries **“Retry”**, which sends the same question again.'],
        ] },
        { t: 'note', tone: 'warn', title: 'If it takes too long', text: 'If the model does not answer in time you see “The assistant took too long to answer and the request was cut off. Your question is still here — try it again, or ask a shorter one.” Your question is not lost.' },

        { t: 'h2', id: 'what-it-knows', text: 'What it knows about your account' },
        { t: 'p', text: 'With every message the assistant builds a live brief of your account, with the parts closest to your question first:' },
        { t: 'ul', items: [
          'Who you are (your name, your role and your company) and how recent your forecast is.',
          "Today's red and amber products, with the suggested quantity, cover, supplier and lead time.",
          'Overstock and the money tied up in it.',
          'Your open purchase orders and the overdue ones.',
          "Your suppliers' real lead times and reliability.",
          'The demand trend, upcoming peaks, and what you did in StockAI lately.',
        ] },
        { t: 'p', text: 'When it needs something more specific — a product, its forecast, a supplier, a purchase order, your product list or your activity — it looks it up with **read-only** tools, just like the screens.' },
        { t: 'p', text: 'The red and amber products in the brief come from the same stock signal you see in [Purchasing panel](app:/compras) and [Inventory](app:/inventario): the active update, at your account\'s planning grain. To understand that signal, read [The stock signal](/docs/conceptos/semaforo).' },
        { t: 'h2', id: 'checked-numbers', text: 'Checked figures' },
        { t: 'p', text: "Every number in an answer has to appear in your data, in what a tool returned, or in your own message. StockAI checks this after the model answers. If a figure does not match, it asks for a correction; if one is still unsupported after that, it is not hidden: the answer ends with a warning like \"I could not verify these figures against your data\" and lists them." },
        { t: 'h2', id: 'read-only', text: 'It reads, never changes anything' },
        { t: 'p', text: 'The assistant cannot create, send, approve or receive purchase orders, nor edit stock, costs or suppliers. That is deliberate: a chat cannot show you a confirmation or give you an undo button. When you ask for an action, it says what it would do and points you to the screen where you do it:' },
        { t: 'table', head: ['To…', 'Screen'], rows: [
          ['Decide what to order today and build the purchase order', '[Purchasing panel](app:/compras)'],
          ['Send an order, record its arrival, track what is coming', '[Orders](app:/pedidos)'],
          ['Stock, costs, lead times and minimum orders', '[Inventory](app:/inventario)'],
          ['Suppliers and their scorecard', '[Suppliers](app:/proveedores)'],
          ["A product's forecast chart", '[Forecasts](app:/pronosticos)'],
          ['Upload sales and recalculate', '[My sales](app:/ventas)'],
          ['The impact of following the recommendations', '[Impact](app:/impacto)'],
        ] },
        { t: 'h2', id: 'message-actions', text: 'Copy and save answers' },
        { t: 'p', text: 'Hovering a message shows two buttons: **Copy message** (copies it as plain text; it says “Copied”) and the **star**, **Save to favorites** (click again to **Remove from favorites**).' },

        { t: 'h2', id: 'sidebar', text: 'The list of conversations' },
        { t: 'dl', items: [
          ['Search chats…', 'Filters the list by title.'],
          ['Conversations / Favorites', 'The column’s two tabs: your conversations and your favorite messages.'],
          ['Favorites and Recent', 'Inside Conversations, the starred ones go on top and the rest below, newest first, with a preview of the last message and how long ago it was.'],
          ['Conversation star', 'On hover: **Add to favorites** / **Remove from favorites**.'],
          ['Trash can', '**Delete chat**. It asks for a second click (**Confirm delete**); the conversation disappears and a notice offers **Undo** for a few seconds. After that it is really deleted.'],
        ] },

        { t: 'h2', id: 'favorites', text: 'Favorite messages' },
        { t: 'img', src: 'asistente-04-favoritos', size: [2880, 1800], alt: 'Favorites tab with the saved messages, their question and the Open in chat and Remove buttons', caption: 'Saved messages, with the question that produced them.' },
        { t: 'p', text: 'The **Favorites** tab lists each saved answer with the conversation it came from (“In "…"”), the date, **Your question** and the text (long ones start collapsed: **Show more** / **Show less**). Each has **Open in chat** (opens the conversation and highlights that message), **Copy message** and **Remove**. With none: “No favorite messages yet. Tap the star on a reply to save it here.”' },

        { t: 'h2', id: 'dictation', text: 'Dictate with the microphone' },
        { t: 'p', text: 'The microphone button (**Dictate with the microphone**) types what you say into the box as you speak (“Listening… speak and the text will appear here”). Click it again to **Stop dictation**. The browser does the transcription: if it cannot, the button says so (“Try Chrome, Edge or Safari”).' },
        { t: 'p', text: 'Dictation only types into this box. To use the whole app by talking — open screens, press buttons, and hear the answer read out loud with a "take me there" link — use [voice mode](/docs/asistente/modo-de-voz), the microphone in the top bar.' },

        { t: 'note', tone: 'info', text: 'The assistant always answers about the whole account and the active update. There is no longer a session to pick or a "data sources" filter to set before asking.' },
        { t: 'h2', id: 'limits', text: 'Limits' },
        { t: 'dl', items: [
          ['Question length', 'Up to 4,000 characters.'],
          ['Messages per minute', 'Up to 20 messages per minute for the whole company. Past that you see "Too many requests — please wait a moment before sending another message."'],
          ['Conversation memory', 'Each answer takes the last 8 messages of the thread into account. Anything said much further up is no longer included.'],
          ['Time per answer', 'Each answer has a time budget of a little over 20 seconds. If it runs out, the screen says so and your question stays in the box so you can retry it, or ask a shorter one.'],
        ] },
        { t: 'h2', id: 'related', text: 'Related' },
        { t: 'ul', items: [
          '[The assistant](/docs/tutorial-datos-y-analisis/asistente): what it can answer and how it checks figures.',
          '[Assistant privacy](/docs/asistente/privacidad-del-asistente): which data goes to the AI provider and which never does.',
          '[AI model](/docs/tutorial-administracion/modelo-ia): the provider screen in full.',
        ] },
      ],
    },
  },
}
