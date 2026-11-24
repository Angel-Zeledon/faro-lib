/**
 * Copy for the training site, learning.stockai.es (routes under /capacitacion,
 * components/learning/): the lessons with a practice test each, and the
 * site's own strings (`site`). The long form of each lesson (examples, use
 * cases, exercises, scenario questions) is in ./learning/. Owner's request, 2026-11-22. The CERTIFICATION
 * exam is not here: its questions live on the server (backend/learning/exam/),
 * because everything in this file ships to the browser, answers included.
 *
 * Every right answer is what the app does today, checked against the code on
 * 2026-11-22 (screens under Frontend/src/app, rules in backend/inventory,
 * backend/entitlements/plans.py). When a screen, a label or a rule changes,
 * the question that names it changes too.
 *
 * THE FIRST OPTION OF EVERY QUESTION IS THE RIGHT ONE. The runner shuffles the
 * options for display (QuizRunner shownOrder) and the server scores a practice
 * attempt as "option 0 picked"; a translation keeps the right answer first.
 *
 * QUIZ_ORDER must match backend/learning/catalog.py MODULES
 * (test_learning_api.py checks it). Typed per language: a missing translation
 * is a compile error. `more`/`href` are Spanish public paths of the help
 * center (helpHref maps them to the reader's language).
 */
import type { Lang } from './translations'
import { en } from './learningQuiz.en'
import { pt } from './learningQuiz.pt'
import { base as warehouses } from './learning/es/warehouses.base'
import { base as suppliers } from './learning/es/suppliers.base'
import { base as control } from './learning/es/control.base'
import { base as assistant } from './learning/es/assistant.base'

export type QuizKey = 'start' | 'today' | 'inventory' | 'warehouses' | 'suppliers' | 'orders' | 'control'
  | 'forecast' | 'assistant' | 'team' | 'concepts'

/** The order of the tests on the page: the order someone meets things in the app. */
export const QUIZ_ORDER: QuizKey[] = ['start', 'today', 'inventory', 'warehouses', 'suppliers', 'orders', 'control', 'forecast', 'assistant', 'team', 'concepts']

export interface QuizQuestion {
  q: string
  /** Three or four answers; the FIRST is the right one (see the header). */
  options: string[]
  /** Why the right answer is right, shown once the reader has answered. */
  why: string
  /** Where to read more: a Spanish public path (/docs/…, /aprende/…). */
  more?: string
}

export interface QuizModule {
  label: string
  /** One line for the card. */
  summary: string
  /** The lesson before the test: the points the test asks about, in a few lines. */
  lesson: string[]
  /** The help pages that cover the module in full (Spanish public paths). */
  guides: { label: string; href: string }[]
  questions: QuizQuestion[]
}

export interface SiteCopy {
  /** Header name of the training site. */
  brand: string
  navLessons: string
  navExam: string
  navVerify: string
  navTeam: string
  signIn: string
  signOut: string
  /** `{name}`. */
  signedInAs: string
  footer: string
  loading: string
  metaTitle: string
  metaDesc: string
  heroTitle: string
  heroLead: string
  heroStudy: string
  heroExam: string
  lessonsTitle: string
  lessonsLead: string
  lessonWord: string
  forYourRole: string
  passedBadge: string
  openLesson: string
  backToLessons: string
  lessonPointsTitle: string
  guidesTitle: string
  startPractice: string
  savedAccount: string
  savedBrowser: string
  certTitleHome: string
  /** List. */
  certPoints: string[]
  companiesTitle: string
  companiesLead: string
  examTitle: string
  examLead: string
  nameLabel: string
  emailLabel: string
  sendCode: string
  sending: string
  /** `{email}`, `{minutes}`. */
  codeSent: string
  codeLabel: string
  verify: string
  changeEmail: string
  privacy: string
  returnHint: string
  rulesTitle: string
  /** List. */
  rules: string[]
  begin: string
  resume: string
  /** `{time}`. */
  timeLeft: string
  prev: string
  next: string
  submit: string
  /** `{n}`. */
  unanswered: string
  unansweredOne: string
  submitAnyway: string
  keepGoing: string
  submitting: string
  timeUp: string
  passedTitle: string
  failedTitle: string
  /** `{score}`, `{total}`, `{needed}`. */
  scoreLine: string
  byModuleTitle: string
  byModuleNote: string
  /** `{date}`. */
  retakeAt: string
  viewCertificate: string
  studyAgain: string
  waitTitle: string
  /** `{score}`, `{total}`. */
  lastResult: string
  alreadyCertified: string
  erase: string
  eraseConfirm: string
  eraseYes: string
  eraseNo: string
  eraseDone: string
  certHeading: string
  certIntro: string
  certBody: string
  /** `{score}`, `{total}`. */
  certScore: string
  /** `{date}`. */
  certIssued: string
  /** `{code}`. */
  certCode: string
  /** `{url}`. */
  certVerifyAt: string
  certNote: string
  certPrint: string
  certCopy: string
  certCopied: string
  certValid: string
  certNotFound: string
  lookupTitle: string
  lookupLead: string
  lookupLabel: string
  lookupGo: string
  teamTitle: string
  teamLead: string
  teamNeedLogin: string
  teamAdminOnly: string
  colPerson: string
  colRole: string
  colPractice: string
  colCert: string
  colDone: string
  notCertified: string
  inactive: string
  downloadCsv: string
  teamEmpty: string
  saveFailed: string
  lookupError: string
  retry: string
  timeLow: string
  questionsNav: string
  dotLabel: string
  answeredWord: string
  blankWord: string
  offlineNote: string
  closedLate: string
  colStatus: string
  active: string
}

export interface QuizCopy {
  site: SiteCopy
  ui: {
    testWord: string
    questionsWord: string
    /** `{n}` and `{total}`. */
    questionOf: string
    chooseHint: string
    correct: string
    wrong: string
    correctWas: string
    readMore: string
    next: string
    finish: string
    scoreTitle: string
    /** `{n}` and `{total}`. */
    score: string
    passed: string
    /** `{need}`: right answers needed to pass. */
    review: string
    missedTitle: string
    retry: string
    nextTest: string
    allTests: string
    /** `{n}` and `{total}`. */
    best: string
    helpCenter: string
    helpCenterDesc: string
    srRight: string
    srWrong: string
  }
  modules: Record<QuizKey, QuizModule>
}

const es: QuizCopy = {
  site: {
    brand: "Capacitación StockAI",
    navLessons: "Lecciones",
    navExam: "Certificación",
    navVerify: "Verificar un certificado",
    navTeam: "Mi equipo",
    signIn: "Entrar con mi cuenta de StockAI",
    signOut: "Salir",
    signedInAs: "Conectado como {name}",
    footer: "La capacitación oficial para usar StockAI. Las respuestas describen lo que hace la app hoy.",
    loading: "Cargando…",
    metaTitle: "Capacitación y certificación de StockAI",
    metaDesc: "Aprende a usar StockAI con lecciones, ejemplos resueltos, casos de uso y tests de práctica, y obtén la certificación de usuario de StockAI.",
    heroTitle: "Aprende a usar StockAI y certifícate.",
    heroLead: "Once módulos sobre el trabajo de todos los días, de subir tus ventas a recibir un pedido: capturas de la app que puedes tocar, guías interactivas, simuladores, ejemplos resueltos, casos de uso y una prueba explicada. Cuando estés listo, rinde el examen y obtén tu certificado, verificable por cualquiera.",
    heroStudy: "Empezar a estudiar",
    heroExam: "Rendir el examen",
    lessonsTitle: "Las lecciones",
    lessonsLead: "En el orden en que las usas en la app. Lee la lección y haz su test de práctica: tiene explicación en cada respuesta y puedes repetirlo las veces que quieras.",
    lessonWord: "Lección",
    forYourRole: "Para tu rol",
    passedBadge: "Aprobado",
    openLesson: "Abrir la lección",
    backToLessons: "Todas las lecciones",
    lessonPointsTitle: "Lo que tienes que saber",
    guidesTitle: "Para leer el detalle",
    startPractice: "Hacer el test de práctica",
    savedAccount: "Tu avance se guarda en tu cuenta de StockAI y lo ve el administrador de tu empresa.",
    savedBrowser: "Tu mejor resultado se guarda solo en este navegador. Si tu empresa usa StockAI, entra con tu cuenta para que quede registrado.",
    certTitleHome: "La certificación de usuario de StockAI",
    certPoints: ["Un examen de {size} preguntas tomadas al azar de todas las lecciones, distintas de las de práctica.", "Tienes {minutes} minutos y apruebas con {needed} respuestas correctas.", "Si no apruebas, puedes volver a intentarlo a las {hours} horas.", "Al aprobar recibes un certificado a tu nombre con un código que cualquiera puede verificar en este sitio.", "Es gratis y no necesitas cuenta de StockAI: solo tu nombre y tu correo."],
    companiesTitle: "Para empresas",
    companiesLead: "Usa esta capacitación con tu equipo. Cada empleado entra con su cuenta de StockAI para que su práctica quede registrada, y se certifica con el mismo correo de su cuenta. Como administrador, en Mi equipo ves quién estudió, quién aprobó y quién está certificado, y lo descargas en CSV.",
    examTitle: "Examen de certificación de usuario de StockAI",
    examLead: "Primero confirmamos tu correo con un código. Así tu certificado queda a tu nombre y nadie puede sacarlo por ti.",
    nameLabel: "Tu nombre completo (así sale en el certificado)",
    emailLabel: "Tu correo",
    sendCode: "Enviarme el código",
    sending: "Enviando…",
    codeSent: "Te enviamos un código de 6 dígitos a {email}. Vence en {minutes} minutos.",
    codeLabel: "Código de 6 dígitos",
    verify: "Continuar",
    changeEmail: "Usar otro correo",
    privacy: "Usamos tu correo solo para enviarte el código y vincular tu certificado. Puedes borrar tus datos cuando quieras.",
    returnHint: "¿Ya rendiste el examen? Entra con el mismo correo para ver tu resultado o tu certificado.",
    rulesTitle: "Antes de empezar",
    rules: ["Son {size} preguntas y tienes {minutes} minutos. El reloj empieza al tocar Empezar.", "Apruebas con {needed} respuestas correctas.", "Al empezar usas tu intento: si sales sin entregar, cuenta igual. El siguiente intento es a las {hours} horas.", "Puedes ir y volver entre preguntas antes de entregar."],
    begin: "Empezar el examen",
    resume: "Seguir con el examen",
    timeLeft: "Tiempo restante: {time}",
    prev: "Anterior",
    next: "Siguiente",
    submit: "Entregar el examen",
    unanswered: "Te quedan {n} preguntas sin responder. Si entregas así, cuentan como incorrectas.",
    unansweredOne: "Te queda 1 pregunta sin responder. Si entregas así, cuenta como incorrecta.",
    submitAnyway: "Entregar igual",
    keepGoing: "Seguir respondiendo",
    submitting: "Entregando…",
    timeUp: "Se acabó el tiempo. Entregamos lo que tenías respondido.",
    passedTitle: "¡Aprobaste! Ya tienes tu certificado.",
    failedTitle: "Esta vez no alcanzó.",
    scoreLine: "{score} de {total} respuestas correctas (hacían falta {needed}).",
    byModuleTitle: "Por tema",
    byModuleNote: "Para cuidar el examen no mostramos qué preguntas fallaste; repasa las lecciones donde te fue peor.",
    retakeAt: "Puedes volver a intentarlo desde el {date}.",
    viewCertificate: "Ver mi certificado",
    studyAgain: "Repasar las lecciones",
    waitTitle: "Ya usaste tu intento de hoy.",
    lastResult: "Tu último resultado: {score} de {total}.",
    alreadyCertified: "Ya tienes tu certificado de usuario de StockAI.",
    erase: "Borrar mis datos",
    eraseConfirm: "Esto borra tu correo, tus exámenes y tu certificado, que dejará de poder verificarse. No se puede deshacer.",
    eraseYes: "Sí, borrar todo",
    eraseNo: "Cancelar",
    eraseDone: "Listo: borramos tus datos.",
    certHeading: "Certificado de usuario de StockAI",
    certIntro: "Se certifica que",
    certBody: "aprobó el examen de certificación de usuario de StockAI, que evalúa el uso de la plataforma para planificar compras e inventario.",
    certScore: "Resultado: {score} de {total}",
    certIssued: "Emitido el {date}",
    certCode: "Código {code}",
    certVerifyAt: "Verifícalo en {url}",
    certNote: "Examen en línea, no supervisado.",
    certPrint: "Descargar certificado (PDF)",
    certCopy: "Copiar el enlace",
    certCopied: "Enlace copiado",
    certValid: "Certificado válido",
    certNotFound: "No encontramos un certificado con ese código. Revisa que esté bien escrito.",
    lookupTitle: "Verificar un certificado",
    lookupLead: "Escribe el código que aparece en el certificado (por ejemplo, SAI-AB12-CD34).",
    lookupLabel: "Código del certificado",
    lookupGo: "Verificar",
    teamTitle: "El avance de tu equipo",
    teamLead: "La práctica que cada persona hizo con su cuenta, contra las lecciones que pide su rol, y su certificación si la sacó con el correo de su cuenta.",
    teamNeedLogin: "Entra con tu cuenta de StockAI para ver el avance de tu equipo.",
    teamAdminOnly: "Solo un administrador de la empresa ve el avance del equipo. Tu propio avance está en las lecciones.",
    colPerson: "Persona",
    colRole: "Rol",
    colPractice: "Lecciones aprobadas",
    colCert: "Certificación",
    colDone: "Completó su rol",
    notCertified: "Sin certificado con este correo",
    inactive: "Inactivo",
    downloadCsv: "Descargar CSV",
    teamEmpty: "Todavía no hay personas en tu empresa.",
    saveFailed: "No pudimos guardar este resultado en tu cuenta. Tu mejor resultado quedó en este navegador; vuelve a entrar con tu cuenta para que se registre.",
    lookupError: "No pudimos verificar el certificado en este momento. Inténtalo de nuevo.",
    retry: "Reintentar",
    timeLow: "Quedan {minutes} minutos.",
    questionsNav: "Preguntas del examen",
    dotLabel: "Pregunta {n}: {state}",
    answeredWord: "respondida",
    blankWord: "sin responder",
    offlineNote: "Sin conexión por ahora: tus respuestas se guardan en este dispositivo y se envían al volver la conexión.",
    closedLate: "Tu examen se cerró al terminar el tiempo, con las respuestas que alcanzaste a guardar.",
    colStatus: "Estado",
    active: "Activo",
  },
  ui: {
    testWord: 'Test',
    questionsWord: 'preguntas',
    questionOf: 'Pregunta {n} de {total}',
    chooseHint: 'Elige una respuesta.',
    correct: '¡Correcto!',
    wrong: 'No es esa. La correcta está marcada con ✓.',
    correctWas: 'La respuesta correcta:',
    readMore: 'Leer más en la ayuda',
    next: 'Siguiente pregunta',
    finish: 'Ver mi resultado',
    scoreTitle: 'Tu resultado',
    score: '{n} de {total}',
    passed: 'Dominas este tema. Sigue con el próximo test.',
    review: 'Necesitas {need} aciertos para dominar el tema. Repasa las que fallaste y vuelve a intentarlo.',
    missedTitle: 'Las que fallaste',
    retry: 'Repetir el test',
    nextTest: 'Siguiente test',
    allTests: 'Volver a la lección',
    best: 'Tu mejor resultado: {n}/{total}',
    helpCenter: 'Centro de ayuda',
    helpCenterDesc: 'Cada pantalla de StockAI explicada paso a paso.',
    srRight: "(respuesta correcta)",
    srWrong: "(tu respuesta, incorrecta)",
  },
  modules: {
    warehouses, suppliers, control, assistant,
    // ── 1. First steps ───────────────────────────────────────────────────────
    start: {
      label: 'Primeros pasos: tus ventas',
      summary: 'Subir el historial de ventas, confirmar las columnas y entrenar el primer pronóstico.',
      lesson: [
        'El historial de ventas se sube en **Mis ventas** (dentro de Configuración). Acepta archivos CSV y Excel (.xlsx y el antiguo .xls).',
        'Lo mínimo que necesita cada fila: la **fecha**, el **producto** (código o SKU) y la **cantidad vendida**. Precios, costos y stock no hacen falta para pronosticar.',
        'Al confirmar las columnas, revisa la de producto: es obligatoria, y si eliges una columna equivocada el pronóstico saldrá de algo que no es un producto.',
        'Mientras entrena verás "Aprendiendo de tu historial": puede tardar unos minutos. El entrenamiento sigue en el servidor, así que puedes usar otras pantallas o cerrar la pestaña. Si te quedas ahí, al terminar te abre Pronósticos.',
        'Para practicar sin tus datos, **Probar con datos de ejemplo** carga ventas ficticias de ejemplo. Subir y entrenar es para analistas y administradores.',
      ],
      guides: [
        { label: 'Subir tus ventas', href: '/docs/primeros-pasos/subir-tus-ventas' },
        { label: 'Mis ventas', href: '/docs/tutorial-datos-y-analisis/mis-ventas' },
        { label: 'Mi archivo fue rechazado', href: '/docs/solucion-de-problemas/archivo-rechazado' },
      ],
      questions: [
        {
          q: '¿En qué pantalla se sube el historial de ventas para entrenar un pronóstico?',
          options: ['Mis ventas, dentro de Configuración', 'Inventario → Importar stock (CSV)', 'Pedidos → Nueva orden', 'Proveedores'],
          why: 'Mis ventas es el asistente de tres pasos: sube tus ventas, confirma columnas y el sistema aprende. "Importar stock" carga existencias, no ventas.',
          more: '/docs/tutorial-datos-y-analisis/mis-ventas',
        },
        {
          q: '¿Qué columnas necesita, como mínimo, tu archivo de ventas?',
          options: ['Fecha, producto (SKU) y cantidad vendida', 'Producto, precio de venta y costo', 'Producto, stock actual y proveedor', 'Solo la cantidad vendida por mes'],
          why: 'Con fecha, producto y cantidad StockAI arma una serie de tiempo por producto. Los precios, el stock y los proveedores se usan para comprar, no para pronosticar.',
          more: '/docs/primeros-pasos/subir-tus-ventas',
        },
        {
          q: '¿Qué tipos de archivo acepta Mis ventas?',
          options: ['CSV y Excel (.xlsx y .xls)', 'Solo PDF', 'Solo un enlace de Google Sheets', 'Solo archivos .txt'],
          why: 'El cargador acepta .csv, .xlsx y el .xls de las versiones antiguas de Excel. Si tu sistema exporta otro formato, ábrelo en Excel y guárdalo como uno de esos.',
          more: '/docs/solucion-de-problemas/archivo-rechazado',
        },
        {
          q: 'Tu archivo tiene una columna con el código de cada producto. Al confirmar columnas, ¿cuál eliges como columna de producto?',
          options: ['La columna con el código del producto', 'La de la descripción larga, aunque cambie de una fila a otra', 'Cualquiera: StockAI lo detecta solo después', 'La columna de la fecha'],
          why: 'StockAI arma una serie de ventas por cada valor de esa columna. El código es el mismo en todas las filas de un producto; una descripción escrita de dos formas lo partiría en dos.',
          more: '/docs/primeros-pasos/subir-tus-ventas',
        },
        {
          q: 'Ya confirmaste las columnas y el sistema está "Aprendiendo de tu historial". ¿Qué debes hacer?',
          options: ['Puedes esperar ahí o seguir usando la app: el entrenamiento sigue en el servidor y la barra de arriba avisa cuando termina', 'Dejar la pestaña abierta y quieta: si la cierras se pierde todo', 'Volver a subir el archivo para acelerar', 'Llamar a soporte: es un error'],
          why: 'La pantalla lo dice: puedes seguir usando la app. El entrenamiento revisa tus datos, aprende y mide su precisión en el servidor; si esperas ahí, al final te abre Pronósticos.',
        },
        {
          q: 'Quieres que un empleado nuevo practique sin usar los datos de la empresa. ¿Qué tiene en Mis ventas?',
          options: ['"Probar con datos de ejemplo", que carga ventas ficticias de ejemplo', 'Nada: hay que subir un archivo real', 'Un botón que copia los datos de otra empresa', 'Un modo que borra los datos al salir'],
          why: 'Los datos de ejemplo son ventas inventadas, listas para entrenar. También existe "Probar sin registrarme" en la página principal, una cuenta de prueba que dura 24 horas.',
          more: '/docs/tutorial-acceso-y-portales/probar-sin-registrarte',
        },
        {
          q: 'Un compañero con el rol "Solo lectura" no puede subir ventas. ¿Por qué?',
          options: ['Cargar ventas es para analistas y administradores', 'Su plan no incluye la carga de archivos', 'El archivo es muy grande', 'Debe subirlo desde el celular'],
          why: 'Subir datos y entrenar cambian lo que toda la empresa ve, así que piden rol de analista o administrador. Solo lectura consulta sin modificar.',
          more: '/docs/tutorial-administracion/usuarios',
        },
        {
          q: 'En "¿Hasta cuándo quieres planificar?" eliges cuánto hacia adelante pronosticar. ¿Qué significa elegir 8 semanas?',
          options: ['El pronóstico cubre las próximas 8 semanas', 'StockAI solo usa las últimas 8 semanas de tu historial', 'El pronóstico se recalcula cada 8 semanas', 'Las compras se agrupan en un pedido cada 8 semanas'],
          why: 'Es el horizonte: hasta dónde mira el pronóstico. Tu historial se usa completo para aprender.',
        },
      ],
    },

    // ── 2. The purchasing panel ──────────────────────────────────────────────
    today: {
      label: 'El Panel de compras y el semáforo',
      summary: 'Qué significa cada color, qué hacer con cada tarjeta y cómo sale una orden del panel.',
      lesson: [
        'El **Panel de compras** es la primera pantalla del menú: dice qué comprar hoy. Cada producto tiene una señal del semáforo.',
        '**Pedir YA**: el stock alcanza para menos de la mitad del tiempo de entrega del proveedor. Aunque pidas hoy, puede faltar antes de que llegue.',
        '**Pedir pronto**: el stock ya está en el punto de reorden o por debajo. Hay que pedir esta semana. **OK**: no hace falta comprar. **Sobra mercadería**: hay más stock del que se va a vender en mucho tiempo.',
        '**Sin datos** significa que no sabemos: falta el stock o el pronóstico de ese producto. No es lo mismo que "sin riesgo".',
        'Para hacer una orden: **Aprobar** en cada tarjeta y luego **Descargar orden de compra**. Puedes cambiar la cantidad tocando el número de "Pedir:" y el proveedor en "Proveedor:". **Ver por qué** muestra la cuenta.',
      ],
      guides: [
        { label: 'Panel de compras', href: '/docs/tutorial-compras/panel-de-compras' },
        { label: 'El semáforo', href: '/docs/conceptos/semaforo' },
        { label: 'Producto sin datos', href: '/docs/solucion-de-problemas/sin-datos' },
        { label: 'Tu primera orden', href: '/docs/primeros-pasos/tu-primera-orden' },
      ],
      questions: [
        {
          q: 'Un producto aparece en "Pedir YA". ¿Qué quiere decir?',
          options: ['El stock alcanza para menos de la mitad del tiempo de entrega: pide hoy', 'Que el producto se vende mucho, aunque haya stock de sobra', 'Que el proveedor tiene una oferta hoy', 'Que el producto ya se agotó y no se puede pedir'],
          why: 'Pedir YA se enciende cuando la cobertura (días que dura tu stock) es menor que la mitad del tiempo de entrega. Esperar más aumenta el riesgo de quedarte sin producto antes de que llegue el pedido.',
          more: '/docs/conceptos/semaforo',
        },
        {
          q: '¿Qué significa "Pedir pronto"?',
          options: ['El stock ya llegó al punto de reorden: hay que pedir esta semana', 'Que es opcional y se puede ignorar', 'Que el pedido ya va en camino', 'Que el producto tiene demasiado stock'],
          why: 'Pedir pronto es el punto de reorden: el momento en que pedir todavía alcanza a tiempo. No es opcional; es la anticipación que evita llegar a Pedir YA.',
          more: '/docs/conceptos/punto-de-reorden',
        },
        {
          q: 'Un producto muestra "Sin datos". ¿Cómo lo tratas?',
          options: ['Como desconocido: falta su stock o su pronóstico, y hay que cargarlo para saber si comprar', 'Como seguro: si no hay alerta, no hay riesgo', 'Como agotado: hay que pedir ya', 'Como producto descontinuado'],
          why: 'Sin datos no es "sin riesgo". StockAI necesita el stock y el pronóstico para dar una señal; sin uno de los dos, no sabe. Carga el stock en Inventario.',
          more: '/docs/solucion-de-problemas/sin-datos',
        },
        {
          q: '"Sobra mercadería" en un producto quiere decir…',
          options: ['Que el stock dura mucho más de lo necesario: tienes dinero quieto y no conviene comprar', 'Que hay que comprar más porque se vende mucho', 'Que el proveedor mandó de más', 'Que el producto no tiene pronóstico'],
          why: 'Se marca cuando el stock alcanza para al menos el triple del tiempo de entrega (y el doble del punto de reorden). Es dinero inmovilizado y riesgo de vencimiento o de que el producto pase de moda.',
          more: '/docs/conceptos/semaforo',
        },
        {
          q: '¿Cómo creas una orden de compra desde el Panel de compras?',
          options: ['Tocas "Aprobar" en cada tarjeta que quieres pedir y luego "Descargar orden de compra"', 'Copias las cantidades a Excel y la subes en Pedidos', 'Escribes al proveedor desde el chat del asistente', 'Las órdenes se crean solas cada mañana'],
          why: 'Al aprobar, cada producto entra al carrito. "Descargar orden de compra" guarda la orden en Pedidos y descarga el archivo. Después puedes enviarla al proveedor.',
          more: '/docs/primeros-pasos/tu-primera-orden',
        },
        {
          q: 'La cantidad sugerida no te convence y el proveedor sugerido no es el que usas. ¿Qué haces?',
          options: ['Tocas el número de "Pedir:" para cambiar la cantidad y eliges otro en "Proveedor:"', 'Rechazas la tarjeta y haces la orden a mano en papel', 'Cambias el pronóstico en Pronósticos', 'No se puede: la sugerencia es fija'],
          why: 'La sugerencia es un punto de partida. Tú tienes la última palabra: la cantidad y el proveedor se editan en la misma tarjeta antes de aprobar.',
          more: '/docs/tutorial-compras/panel-de-compras',
        },
        {
          q: 'Quieres entender por qué StockAI sugiere pedir 120 unidades. ¿Dónde lo ves?',
          options: ['En "Ver por qué" de la tarjeta: cobertura, demanda diaria, tiempo de entrega, nivel de seguridad y stock', 'En ningún lado: es una caja negra', 'En la pantalla de Usuarios', 'Hay que pedírselo a soporte'],
          why: '"Ver por qué" abre el desglose con los números que entran en la cuenta. Si uno está mal (por ejemplo, el tiempo de entrega), corrígelo y la sugerencia cambia.',
          more: '/docs/tutorial-compras/panel-de-compras',
        },
        {
          q: 'Una tarjeta dice "Cubierto por lo que ya viene en camino". ¿Qué significa?',
          options: ['Que una orden abierta que todavía no llega ya cubre lo que harías falta', 'Que el producto no se vende', 'Que el proveedor confirmó una entrega gratis', 'Que el stock está mal cargado'],
          why: 'Las unidades pedidas y no recibidas ("en camino") se restan de la sugerencia. Por eso es importante registrar las llegadas y cancelar las órdenes que nunca van a llegar.',
          more: '/docs/conceptos/en-camino',
        },
      ],
    },

    // ── 3. Inventory ─────────────────────────────────────────────────────────
    inventory: {
      label: 'Inventario y conteo físico',
      summary: 'Mantener el stock al día, contar la bodega y configurar los datos de cada producto.',
      lesson: [
        'En **Inventario** está el stock de cada producto. Se actualiza con **Actualizar stock**, o en **Más acciones → Importar stock (CSV)** para cargar muchos de una vez.',
        'El **Conteo físico** sirve para contar la bodega con calma: el stock no cambia hasta que **aplicas** el conteo, y cada conteo se aplica una sola vez.',
        'Si un producto no tiene tiempo de entrega cargado, StockAI asume **15 días** y lo marca como estimado. Corrígelo con el dato real del proveedor.',
        '"**Seguridad de no quedarte sin producto**" es el nivel de servicio: 90 %, 95 % (normal, el predeterminado), 97 % o 99 %. Más alto = más stock de seguridad = más dinero en bodega.',
        'Con varias bodegas, elige una antes de editar: con "Todas" las cifras son sumas y no se pueden tocar. En **Configurar inventario → Reglas del semáforo** se ajustan los cortes de Pedir YA y Sobra mercadería.',
      ],
      guides: [
        { label: 'Inventario', href: '/docs/tutorial-inventario/inventario' },
        { label: 'Conteo físico', href: '/docs/tutorial-inventario/conteo-fisico' },
        { label: 'Configurar inventario', href: '/docs/tutorial-inventario/configurar-inventario' },
        { label: 'Sincronización', href: '/docs/tutorial-inventario/sincronizacion' },
      ],
      questions: [
        {
          q: 'Recibiste el reporte de existencias de 300 productos. ¿Cuál es la forma práctica de cargarlo?',
          options: ['Inventario → Más acciones → Importar stock (CSV)', 'Editar los 300 uno por uno en Pedidos', 'Subirlo en Mis ventas como si fueran ventas', 'Mandarlo por el chat del asistente'],
          why: 'El importador carga muchos productos de una vez. "Actualizar stock" queda para cambios puntuales. Mis ventas es solo para el historial de ventas.',
          more: '/docs/tutorial-inventario/inventario',
        },
        {
          q: 'Empezaste un conteo físico y vas por la mitad. ¿Qué pasó con el stock del sistema?',
          options: ['Nada todavía: el stock cambia solo cuando aplicas el conteo', 'Se va actualizando con cada producto que cuentas', 'Se puso en cero hasta terminar', 'Se borró el historial de ventas'],
          why: 'El conteo guarda lo contado aparte. Al aplicarlo, StockAI escribe la diferencia sobre el stock (sin borrar las recepciones que entraron mientras contabas). Un conteo se aplica una sola vez.',
          more: '/docs/tutorial-inventario/conteo-fisico',
        },
        {
          q: 'Un producto nuevo no tiene tiempo de entrega cargado en ningún lado. ¿Qué hace StockAI?',
          options: ['Asume 15 días y lo marca como estimado, no como dato tuyo', 'No calcula nada para ese producto', 'Usa 1 día', 'Copia el tiempo de entrega del producto más vendido'],
          why: '15 días es un supuesto para no dejarte sin sugerencia. Como es un supuesto, aparece marcado. Carga el dato real en el producto o en el proveedor.',
          more: '/docs/conceptos/tiempo-de-entrega-aprendido',
        },
        {
          q: 'Subes "Seguridad de no quedarte sin producto" de 95 % a 99 % en un producto. ¿Qué esperas?',
          options: ['Más stock de seguridad: menos riesgo de faltante y más dinero en bodega', 'Menos stock, porque el pronóstico se vuelve más exacto', 'Que el proveedor entregue más rápido', 'Nada: es solo un dato informativo'],
          why: 'Es el nivel de servicio. Cada punto extra cuesta más: pasar de 95 % a 99 % pide bastante más colchón. Úsalo en los productos donde un faltante sale muy caro.',
          more: '/docs/conceptos/stock-de-seguridad',
        },
        {
          q: 'Tu empresa tiene dos bodegas y quieres corregir el stock de un producto, pero los campos no se dejan editar. ¿Por qué?',
          options: ['Está seleccionada "Todas": las cifras son sumas. Elige una bodega y edita', 'Tu plan no permite editar stock', 'El producto está en Sobra mercadería', 'Hay que hacerlo desde el celular'],
          why: 'Con "Todas" ves el total de las bodegas, y un total no se puede repartir solo. Elige la bodega donde está la mercadería y corrige ahí.',
          more: '/docs/tutorial-inventario/inventario',
        },
        {
          q: '¿Dónde se cambia a partir de cuándo un producto pasa a "Pedir YA" o a "Sobra mercadería"?',
          options: ['En Configurar inventario → Reglas del semáforo, para toda la empresa o para un proveedor', 'En Mi cuenta → Contraseña', 'En el pronóstico de cada producto', 'No se puede cambiar'],
          why: 'Las reglas del semáforo tienen dos cortes: Pedir YA (de fábrica, la mitad del tiempo de entrega) y Sobra mercadería (de fábrica, el triple). Configurar inventario se abre desde Más acciones en Inventario.',
          more: '/docs/tutorial-inventario/configurar-inventario',
        },
        {
          q: 'Un compañero con rol "Solo lectura" no ve los botones para editar el stock. ¿Es un error?',
          options: ['No: solo analistas y administradores editan el stock', 'Sí: hay que reinstalar la app', 'Sí: el inventario está bloqueado por el plan', 'No: el stock solo se edita los lunes'],
          why: 'Solo lectura consulta todo pero no cambia nada. Si esa persona debe actualizar el stock, un administrador le cambia el rol en Usuarios.',
          more: '/docs/tutorial-administracion/usuarios',
        },
        {
          q: 'El stock que muestra StockAI no coincide con lo que hay en la bodega. ¿Qué afecta más?',
          options: ['Las sugerencias de compra: se calculan con ese stock, así que un stock viejo da pedidos equivocados', 'Nada: el stock solo se muestra', 'Solo el pronóstico de ventas', 'Solo los reportes del mes'],
          why: 'La cantidad sugerida es el punto de reorden menos el stock y lo que viene en camino. Si el stock está mal, la sugerencia también. Mantenerlo al día (o sincronizarlo) es la base de todo.',
          more: '/docs/tutorial-inventario/sincronizacion',
        },
      ],
    },

    // ── 4. Purchase orders and suppliers ─────────────────────────────────────
    orders: {
      label: 'Pedidos, envíos y recepciones',
      summary: 'Enviar la orden al proveedor, registrar lo que llega y lo que no, y aprobar.',
      lesson: [
        'En **Pedidos** están todas las órdenes. Estados de recepción: **En camino**, **Parcial**, **Recibida** y **No llegó**.',
        '**Enviar pedido** manda la orden por correo (con el PDF) o WhatsApp (con un enlace al PDF). Un proveedor sin correo ni WhatsApp se omite. Con "Pedir confirmación al proveedor", el proveedor recibe un enlace para confirmar fechas y cantidades.',
        'Cuando llega mercadería, usa **Registrar llegada**: "Llegó todo completo" o las cantidades que llegaron. El stock sube en la bodega de destino.',
        'Cada orden **recibida completa** le enseña a StockAI cuánto tarda ese proveedor. Desde la **tercera** entrega completa, el tiempo aprendido reemplaza al que cargaste.',
        '"No llegó" no cancela: la orden sigue contando como en camino. Si nunca va a llegar, **Cancelar orden** (eso no avisa al proveedor). Si tu empresa usa aprobaciones, verás **Pedir aprobación** en lugar de Enviar.',
      ],
      guides: [
        { label: 'Pedidos', href: '/docs/tutorial-compras/pedidos' },
        { label: 'Aprobaciones', href: '/docs/tutorial-compras/aprobaciones' },
        { label: 'Proveedores', href: '/docs/tutorial-compras/proveedores' },
        { label: 'Tiempo de entrega aprendido', href: '/docs/conceptos/tiempo-de-entrega-aprendido' },
        { label: 'Portal del proveedor', href: '/docs/tutorial-acceso-y-portales/portal-del-proveedor' },
      ],
      questions: [
        {
          q: 'Llegó solo una parte de un pedido. ¿Cómo lo registras?',
          options: ['Registrar llegada → escribes lo que llegó en "Llega ahora" → Guardar cantidades; queda "Parcial"', 'Marcas la orden como Recibida igual', 'Esperas a que llegue todo para registrar algo', 'Creas una orden nueva con lo que falta'],
          why: 'Las recepciones parciales se acumulan. El stock sube con lo que llegó, y lo que falta sigue contando como en camino hasta que llegue. Una orden con recepciones ya no se puede cancelar: si el resto no va a llegar, queda en Parcial y lo que falta sigue contando como en camino.',
          more: '/docs/tutorial-compras/pedidos',
        },
        {
          q: 'Marcaste un pedido como "No llegó". ¿Qué pasa con esa orden?',
          options: ['Sigue abierta y contando como en camino; si nunca va a llegar, hay que cancelarla', 'Se cancela sola', 'Se borra del historial', 'Se reenvía al proveedor automáticamente'],
          why: '"No llegó" registra una recepción en cero, no una cancelación. Mientras siga abierta, sus unidades se restan de las sugerencias y pueden frenar una compra que sí necesitas.',
          more: '/docs/conceptos/en-camino',
        },
        {
          q: '¿Por qué importa registrar la llegada de cada pedido completo, además de sumar el stock?',
          options: ['Porque StockAI aprende el tiempo de entrega real del proveedor; desde la tercera entrega completa lo usa en vez del que cargaste', 'Porque si no, el proveedor no cobra', 'Porque desbloquea más productos en el plan', 'No importa: el stock se actualiza solo'],
          why: 'El tiempo aprendido se mide desde que se creó la orden hasta la recepción que la completa. Una recepción parcial no enseña nada. Con 3 o más entregas completas, el promedio reemplaza al dato cargado.',
          more: '/docs/conceptos/tiempo-de-entrega-aprendido',
        },
        {
          q: 'Tienes una orden de hace cuatro meses que nunca recibiste ni cancelaste. ¿Qué problema causa?',
          options: ['Sus unidades siguen "en camino" y se restan de la sugerencia: puede impedir que compres algo que te falta', 'Ninguno: las órdenes viejas se ignoran', 'Bloquea la cuenta hasta cerrarla', 'Hace que el pronóstico baje'],
          why: 'StockAI no adivina que esa mercadería no va a llegar. Revisa Pedidos de vez en cuando: registra lo que llegó y cancela lo que no va a llegar.',
          more: '/docs/conceptos/en-camino',
        },
        {
          q: 'Al enviar una orden, un proveedor aparece en "Se omitirá por falta de email/WhatsApp". ¿Qué significa?',
          options: ['Que ese proveedor no tiene correo ni WhatsApp cargado y no le llegará nada', 'Que el proveedor rechazó la orden', 'Que la orden se canceló', 'Que se enviará por correo postal'],
          why: 'StockAI envía por correo con el PDF o por WhatsApp con un enlace al PDF. Sin ninguno de los dos, ese proveedor queda fuera. Completa sus datos en Proveedores y vuelve a enviar.',
          more: '/docs/tutorial-compras/proveedores',
        },
        {
          q: 'Cancelaste una orden en StockAI. ¿El proveedor se entera?',
          options: ['No: cancelar no le manda ningún mensaje, hay que avisarle tú', 'Sí: le llega un correo automático', 'Sí: le llega un WhatsApp', 'Solo si la orden estaba pagada'],
          why: 'Cancelar corrige tu registro y deja de contar esas unidades como en camino. La conversación con el proveedor sigue siendo tuya. Lo mismo pasa con "Deshacer envío": no recupera el correo ya enviado.',
          more: '/docs/tutorial-compras/pedidos',
        },
        {
          q: 'En tu empresa las órdenes necesitan aprobación. Creaste una orden: ¿qué botón ves?',
          options: ['"Pedir aprobación"; después de aprobada, ya se puede enviar', '"Enviar pedido", y se aprueba después', 'Ninguno: el administrador la envía', '"Cancelar orden"'],
          why: 'Con una regla de aprobación activa, el sistema no deja enviar una orden sin aprobar. Quien la pidió no puede aprobarla salvo que esté por debajo del "Límite de autoaprobación". Las reglas las configura un administrador en "Aprobación de órdenes".',
          more: '/docs/tutorial-compras/aprobaciones',
        },
        {
          q: 'Un proveedor respondió por el enlace de confirmación con una fecha de entrega distinta. ¿Qué cambia en tu orden?',
          options: ['Nada hasta que tú aceptes el cambio con "Aceptar cambio"', 'Se actualiza sola con la fecha del proveedor', 'La orden se cancela', 'Se crea una orden nueva'],
          why: 'El portal del proveedor no muestra precios ni stock, y lo que el proveedor responde es una propuesta: decides tú.',
          more: '/docs/tutorial-acceso-y-portales/portal-del-proveedor',
        },
      ],
    },

    // ── 5. Reading the forecast ──────────────────────────────────────────────
    forecast: {
      label: 'Leer un pronóstico',
      summary: 'El gráfico, la banda, qué modelo ganó y qué tan bien está acertando.',
      lesson: [
        'En **Pronósticos** ves, por producto, la venta real, la línea **Probable** y el **rango** de Bajo a Alto. Un rango ancho significa más incertidumbre.',
        'StockAI prueba varios modelos con tu propia historia y elige el de menor **costo**: quedarse corto cuenta el triple que pasarse, porque un faltante cuesta una venta.',
        'Si un producto dice que **ningún modelo le ganó a "repetir lo último"**, confía menos en su sugerencia. Pasa con productos nuevos o de venta esporádica, y suele mejorar con más meses de datos.',
        '**Pronóstico vs. realidad** compara lo pronosticado con lo que se vendió de verdad. **Escenarios** simula cambios sin tocar stock, pedidos ni pronóstico.',
        'En **Historial**, archivar una corrida no la borra: se recupera con **Restaurar**. El **Asistente IA** responde con tus datos y solo con lo que tu rol puede ver.',
      ],
      guides: [
        { label: 'Pronósticos', href: '/docs/tutorial-datos-y-analisis/pronosticos' },
        { label: 'Precisión', href: '/docs/tutorial-datos-y-analisis/precision' },
        { label: 'Escenarios', href: '/docs/tutorial-datos-y-analisis/escenarios' },
        { label: 'Cómo compiten los modelos', href: '/docs/conceptos/como-compiten-los-modelos' },
        { label: 'El rango del pronóstico', href: '/aprende/el-rango-del-pronostico' },
      ],
      questions: [
        {
          q: 'En el gráfico de un producto, el rango entre "Bajo" y "Alto" es muy ancho. ¿Qué te dice?',
          options: ['Que la venta de ese producto es difícil de anticipar: hay más incertidumbre', 'Que el pronóstico está roto', 'Que vas a vender exactamente el valor Alto', 'Que hay que subir más historial para borrar el rango'],
          why: 'El rango sale de los errores reales del pronóstico sobre tu propia historia. Un producto irregular tiene un rango ancho, y por eso necesita más stock de seguridad.',
          more: '/aprende/el-rango-del-pronostico',
        },
        {
          q: '¿Cómo elige StockAI el modelo ganador de cada producto?',
          options: ['Por menor costo, donde quedarse corto cuenta el triple que pasarse', 'Por el modelo más nuevo', 'Por el que tiene el menor error, sin importar hacia qué lado', 'Lo elige el usuario al azar'],
          why: 'Un faltante cuesta una venta y un cliente; un sobrante, dinero quieto. Por eso el ganador ("MEJOR") puede no ser el de menor error: es el que menos te cuesta equivocarse.',
          more: '/docs/conceptos/como-compiten-los-modelos',
        },
        {
          q: 'Un producto aparece en "Productos donde ningún modelo le ganó a repetir lo último". ¿Qué haces?',
          options: ['Confías menos en su sugerencia y la revisas con tu criterio; suele mejorar con más meses de datos', 'Lo borras del sistema', 'Dejas de comprarlo', 'Nada: significa que el pronóstico es perfecto'],
          why: 'Es común en productos nuevos, esporádicos o irregulares. Igual recibe una sugerencia, pero con una advertencia honesta de que es difícil de pronosticar.',
          more: '/docs/tutorial-datos-y-analisis/pronosticos',
        },
        {
          q: 'En el detalle de un producto, la "Precisión" es alta y la "Confiabilidad" es baja. ¿Cómo puede ser?',
          options: ['Son cosas distintas: la confiabilidad baja por tener poca historia, aunque el error medido sea bajo', 'Es un error de la pantalla', 'Significa que el producto no se vende', 'La precisión siempre es igual a la confiabilidad'],
          why: 'La precisión mide el acierto sobre datos que el modelo no vio. La confiabilidad mira qué tan sólida es la historia: con pocos datos, un buen resultado puede ser suerte.',
          more: '/docs/tutorial-datos-y-analisis/precision',
        },
        {
          q: 'Simulas en Escenarios una promoción que sube la venta 30 %. ¿Qué cambia en tus pedidos y tu stock?',
          options: ['Nada: un escenario es una simulación y no toca stock, pedidos ni el pronóstico guardado', 'Se crea una orden de compra automática', 'El pronóstico de todos los productos sube 30 %', 'El stock baja 30 %'],
          why: 'Escenarios sirve para ver el efecto antes de decidir. Cualquier rol puede simular; guardar o borrar escenarios es para analistas y administradores.',
          more: '/docs/tutorial-datos-y-analisis/escenarios',
        },
        {
          q: 'Quieres saber si los pronósticos de los últimos meses acertaron. ¿Dónde lo miras?',
          options: ['En "Pronóstico vs. realidad", que compara lo pronosticado con lo vendido', 'En Usuarios', 'En Configurar inventario', 'En el Panel de compras, sumando a mano'],
          why: 'Esa pantalla da un veredicto simple (si están acertando, si sirven con margen o si no) e indica si tienden a pasarse o a quedarse cortos. Con muy pocos periodos, dice que todavía no se puede juzgar.',
          more: '/docs/tutorial-datos-y-analisis/precision',
        },
        {
          q: 'En Historial archivaste una actualización vieja por error. ¿Se perdió?',
          options: ['No: archivar no borra; la encuentras en "Archivadas" y vuelve con "Restaurar"', 'Sí: archivar es borrar para siempre', 'Sí, salvo que tengas plan pagado', 'Solo soporte puede recuperarla'],
          why: 'En StockAI las corridas de pronóstico son permanentes. Archivar las saca de la vista y de la planificación, pero se pueden restaurar.',
          more: '/docs/tutorial-datos-y-analisis/historial',
        },
        {
          q: '¿Con qué información responde el Asistente IA?',
          options: ['Con los datos de tu empresa en StockAI, y solo con lo que tu rol puede ver', 'Con lo que encuentra en internet', 'Con los datos de todas las empresas que usan StockAI', 'Con lo que le dicte el administrador'],
          why: 'El asistente respeta los mismos permisos que las pantallas, y cada respuesta indica de dónde salen los datos para que puedas revisar las cifras. Si la instalación no tiene un modelo de IA configurado, la pantalla avisa que no está disponible y el resto de StockAI sigue funcionando.',
          more: '/docs/tutorial-datos-y-analisis/asistente',
        },
      ],
    },

    // ── 6. Team, roles and the account ───────────────────────────────────────
    team: {
      label: 'Tu equipo, roles y alertas',
      summary: 'Quién puede hacer qué, cómo dar de baja a alguien y qué llega cada mañana.',
      lesson: [
        'Hay tres roles: **Administrador** (todo, incluidos los usuarios), **Analista** (carga datos, hace y recibe pedidos) y **Solo lectura** (consulta sin cambiar nada).',
        'Solo un administrador entra a **Usuarios**. Cuando alguien deja la empresa, ponlo en **Inactivo**: corta el acceso y se puede revertir. Borrar un usuario no se puede deshacer.',
        'Si llegas a un límite de tu plan, la acción se detiene y aparece "**Llegaste al límite de tu plan**": no se borra nada y puedes escribirnos para ampliarlo.',
        'Cada mañana StockAI revisa el inventario y manda una **alerta por correo** a administradores y analistas cuando hay productos en Pedir YA o Pedir pronto. Por WhatsApp, en los planes que lo incluyen y con el número cargado en Mi cuenta.',
        '"**Qué ha pasado**" muestra la actividad de la cuenta; la pestaña Auditoría es solo para administradores. En **Capacitación → Equipo** el administrador ve quién completó la capacitación.',
      ],
      guides: [
        { label: 'Usuarios', href: '/docs/tutorial-administracion/usuarios' },
        { label: 'Límites del plan', href: '/docs/administracion/limites-del-plan' },
        { label: 'Alertas diarias', href: '/docs/tutorial-administracion/alertas-diarias' },
        { label: 'Actividad', href: '/docs/tutorial-administracion/actividad' },
      ],
      questions: [
        {
          q: 'Un vendedor solo necesita consultar el stock y el semáforo, sin cambiar nada. ¿Qué rol le das?',
          options: ['Solo lectura', 'Administrador', 'Analista', 'Ninguno: que use la cuenta de otro'],
          why: 'Solo lectura ve las pantallas sin poder modificar datos ni generar órdenes. Compartir cuentas impide saber quién hizo qué.',
          more: '/docs/tutorial-administracion/usuarios',
        },
        {
          q: 'Tu comprador necesita subir ventas, cargar stock y hacer pedidos, pero no administrar usuarios. ¿Qué rol le das?',
          options: ['Analista', 'Solo lectura', 'Administrador', 'Cualquiera: todos pueden todo'],
          why: 'El analista hace el trabajo diario de compras. La gestión de usuarios y de la configuración de la empresa queda para el administrador.',
          more: '/docs/tutorial-administracion/usuarios',
        },
        {
          q: 'Un empleado deja la empresa. ¿Qué es lo recomendable?',
          options: ['Ponerlo en "Inactivo" en Usuarios: corta el acceso y se puede revertir', 'Borrarlo de inmediato: es lo único que corta el acceso', 'Cambiarle la contraseña y compartirla', 'No hacer nada: la cuenta se cierra sola'],
          why: 'Inactivo corta el acceso al instante y conserva su historial. Borrar un usuario no se puede deshacer.',
          more: '/docs/tutorial-administracion/usuarios',
        },
        {
          q: 'Al agregar un producto aparece "Llegaste al límite de tu plan". ¿Qué pasó con tus datos?',
          options: ['Nada: solo se detuvo esa acción; lo que ya tenías sigue igual y puedes pedir ampliar el límite', 'Se borraron los productos más viejos', 'La cuenta quedó bloqueada', 'Se cobró automáticamente un plan mayor'],
          why: 'Un límite es un número, no un candado: StockAI no borra nada para hacer espacio ni cobra nada solo. El mismo cuadro tiene los botones para escribirnos.',
          more: '/docs/administracion/limites-del-plan',
        },
        {
          q: 'Una mañana no te llegó la alerta de inventario por correo. ¿Qué es lo más probable?',
          options: ['Que ese día no había productos en Pedir YA ni Pedir pronto', 'Que la cuenta se borró', 'Que el pronóstico falló', 'Que solo se envía los lunes'],
          why: 'La alerta de faltantes solo sale cuando hay algo urgente que pedir. Va por correo a administradores y analistas; el rol Solo lectura no la recibe.',
          more: '/docs/tutorial-administracion/alertas-diarias',
        },
        {
          q: 'Quieres recibir la alerta diaria también por WhatsApp. ¿Qué necesitas?',
          options: ['Un plan que incluya WhatsApp y tu número cargado en Mi cuenta', 'Nada: llega a todos por WhatsApp', 'Pedírselo al proveedor', 'Instalar otra app'],
          why: 'El canal de WhatsApp está en los planes de pago. El número se carga en Mi cuenta, en "WhatsApp (alertas de inventario)".',
          more: '/docs/tutorial-administracion/alertas-diarias',
        },
        {
          q: 'Alguien cambió el tiempo de entrega de un proveedor y nadie sabe quién. ¿Dónde lo averigua un administrador?',
          options: ['En "Qué ha pasado", pestaña Auditoría', 'En el Panel de compras', 'En Mis ventas', 'No queda registro'],
          why: 'La actividad la ve cualquier rol; la auditoría nombra a las personas y por eso solo la ve un administrador.',
          more: '/docs/tutorial-administracion/actividad',
        },
        {
          q: 'Como administrador, ¿dónde ves qué empleados completaron esta capacitación?',
          options: ['En Capacitación, pestaña Equipo', 'En Pedidos', 'Hay que preguntarle a cada uno', 'En el Asistente IA'],
          why: 'Cada empleado hace los tests con su propia cuenta. La pestaña Equipo muestra el avance de cada uno, qué aprobó y cuándo, y se puede descargar.',
        },
      ],
    },

    // ── 7. The inventory ideas behind the app ────────────────────────────────
    concepts: {
      label: 'Conceptos de compras e inventario',
      summary: 'Tiempo de entrega, punto de reorden, stock de seguridad, nivel de servicio y MOQ, como los usa StockAI.',
      lesson: [
        '**Tiempo de entrega** (lead time): los días entre que haces el pedido y que la mercadería llega. Cuanto más largo, antes hay que pedir.',
        '**Cobertura**: cuántos días dura tu stock al ritmo de venta pronosticado. El semáforo compara la cobertura con el tiempo de entrega.',
        '**Punto de reorden**: lo que vas a vender mientras llega el pedido (más el tiempo hasta tu próxima revisión) más el stock de seguridad. Al llegar ahí, toca pedir.',
        '**Stock de seguridad**: el colchón para cuando vendes más de lo esperado o el proveedor se atrasa. Crece con el **nivel de servicio** que elijas (95 % por defecto).',
        '**MOQ** (cantidad mínima de pedido): si la sugerencia es menor, StockAI la sube al mínimo. **En camino**: lo pedido que todavía no llega; se resta de la sugerencia.',
      ],
      guides: [
        { label: 'Punto de reorden', href: '/docs/conceptos/punto-de-reorden' },
        { label: 'Stock de seguridad', href: '/docs/conceptos/stock-de-seguridad' },
        { label: 'Tiempo de entrega aprendido', href: '/docs/conceptos/tiempo-de-entrega-aprendido' },
        { label: 'Granularidad', href: '/docs/conceptos/granularidad' },
        { label: 'Del pronóstico a la compra', href: '/aprende/del-pronostico-a-la-compra' },
      ],
      questions: [
        {
          q: '¿Qué es el tiempo de entrega (lead time) de un proveedor?',
          options: ['Los días entre que haces el pedido y que la mercadería llega a tu bodega', 'Los días que tardas en pagarle', 'Cada cuánto visita tu negocio', 'El tiempo que un producto pasa en la estantería'],
          why: 'Es el número que más mueve el momento de pedir: con un proveedor que tarda 30 días, necesitas stock para 30 días de venta mientras esperas.',
          more: '/docs/conceptos/tiempo-de-entrega-aprendido',
        },
        {
          q: 'Tienes 200 unidades y vendes, en promedio, 20 por día. ¿Cuál es tu cobertura?',
          options: ['10 días', '20 días', '200 días', '4.000 días'],
          why: 'Cobertura = stock ÷ venta diaria = 200 ÷ 20 = 10 días. Si el proveedor tarda 15 días, ya vas tarde.',
          more: '/aprende/del-pronostico-a-la-compra',
        },
        {
          q: 'Con esa cobertura de 10 días, el proveedor tarda 30 días en entregar. ¿Qué señal esperas?',
          options: ['Pedir YA: la cobertura es menor que la mitad del tiempo de entrega', 'OK', 'Sobra mercadería', 'Sin datos'],
          why: 'Con las reglas de fábrica, Pedir YA se enciende cuando la cobertura es menor que la mitad del tiempo de entrega: 10 días es menos que 15.',
          more: '/docs/conceptos/semaforo',
        },
        {
          q: '¿De qué está hecho el punto de reorden?',
          options: ['De la venta esperada mientras llega el pedido (y hasta tu próxima revisión) más el stock de seguridad', 'Del stock más alto que tuviste en el año', 'De la mitad de lo que vendiste el mes pasado', 'Del mínimo que pide el proveedor'],
          why: 'Si pides justo al llegar a ese nivel, la mercadería llega antes de que se acabe, con un colchón por si vendes más o el proveedor se atrasa.',
          more: '/docs/conceptos/punto-de-reorden',
        },
        {
          q: '¿Para qué sirve el stock de seguridad?',
          options: ['Para cubrir ventas mayores a lo esperado y atrasos del proveedor', 'Para guardar los productos dañados', 'Para tener siempre el doble de lo que vendes', 'Es el stock que no se puede vender'],
          why: 'El pronóstico nunca es exacto y los proveedores a veces se atrasan. El colchón crece con la variabilidad de la venta, la del tiempo de entrega y el nivel de servicio que elijas.',
          more: '/docs/conceptos/stock-de-seguridad',
        },
        {
          q: 'Un nivel de servicio de 95 % quiere decir, en la práctica…',
          options: ['Que se busca no quedarse sin producto en aproximadamente 95 de cada 100 ciclos de reposición', 'Que el pronóstico acierta el 95 % de las veces', 'Que el proveedor entrega el 95 % de lo pedido', 'Que el 95 % del stock se vende'],
          why: 'Es la meta de disponibilidad que fija cuánto colchón tener. Llegar al 99 % cuesta bastante más stock que el 95 %; por eso se elige producto por producto.',
          more: '/docs/conceptos/stock-de-seguridad',
        },
        {
          q: 'StockAI sugiere pedir 40 unidades, pero el MOQ del proveedor es 100. ¿Qué cantidad sugiere?',
          options: ['100: la sugerencia se sube a la cantidad mínima de pedido', '40, y el proveedor lo rechazará', '140', '0, porque no llega al mínimo'],
          why: 'El MOQ es un piso, no un múltiplo: si hace falta pedir algo y la cuenta da menos que el mínimo, se pide el mínimo.',
          more: '/aprende/del-pronostico-a-la-compra',
        },
        {
          q: 'Necesitas 300 unidades para llegar al punto de reorden y ya hay 120 "en camino". ¿Cuánto sugiere pedir StockAI, sin MOQ?',
          options: ['180', '300', '420', '120'],
          why: 'Lo que ya viene en camino se descuenta: 300 − 120 = 180. Por eso una orden vieja sin recibir ni cancelar distorsiona las sugerencias.',
          more: '/docs/conceptos/en-camino',
        },
      ],
    },
  },
}

export const QUIZ: Record<Lang, QuizCopy> = { es, en, pt }
