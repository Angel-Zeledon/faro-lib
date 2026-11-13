/**
 * Voice mode — the command vocabulary, per language.
 *
 * These are not UI copy: they are the words people SAY to the app, matched
 * against what the browser's speech recognition hears — the same category as
 * the CSV header aliases ("fecha", "ventas") the upload detectors read. They
 * live here, in one module keyed by language, so the resolver's code stays in
 * English and a missing phrase is a one-line addition.
 *
 * Phrases may be written naturally (accents, apostrophes): every one is
 * folded through the same tokenizer as the utterance before comparing.
 */
import type { UiKind, VoiceLang } from './contract'

export interface LangVocab {
  /** Whole utterance: leave voice mode. */
  stop: string[]
  /** Whole utterance: stop SPEAKING only; voice mode stays on. Never shares a
   *  phrase with `stop` (a test checks it): "silencio" must not switch the
   *  microphone off. */
  hush: string[]
  /** Openers that make an utterance a request for INFORMATION ("¿cuánto…",
   *  "dime…", "how many…"). Matched at the start of the utterance, before or
   *  after the preambles are dropped, or right after a `navigate` verb
   *  ("muéstrame cuánto…"). A leading "¿" or a "?" counts too. */
  questionOpeners: string[]
  /** "How/where do I <task>?" is an ACTION, not a question (owner,
   *  2026-11-11: "¿cómo conecto mi base de datos?" opens Fuentes de datos and
   *  starts the connection). Such an utterance is never answered here as a
   *  question: the model plans it with the app map. `howTo` openers count
   *  on their own ("cómo puedo", "how do i"); `howToSelf` openers only when
   *  the next word is a first-person verb ("cómo conecto", "dónde subo"). */
  howTo: string[]
  howToSelf: string[]
  /** "Quiero ver cuánto ahorramos", "ver qué ha pasado en la cuenta", "let me
   *  see what…": wanting to SEE something, followed by a question word, is a
   *  request to OPEN the screen that shows it (owner, 2026-11-13), never
   *  answered here as a question — the model picks the screen. Matched at the
   *  start, as said or without the preambles ("quiero" is one, so "ver" covers
   *  "quiero ver"). Deliberately NOT here: "muéstrame", "enséñame", "show
   *  me", "me mostra" — "muéstrame cuánto vendí" asks for the figure, out loud,
   *  like "dime cuánto vendí". */
  seeVerbs: string[]
  /** Whole utterance: answers to "Voy a: … ¿lo hago?". */
  yes: string[]
  no: string[]
  /** Dropped from the start of a command ("por favor", "can you"). */
  preambles: string[]
  /** Dropped from the end ("por favor", "thanks"). Politeness only: "ya",
   *  "now", "agora" end real labels ("Pedir ya", "Order now"). */
  trailers: string[]
  /** Whole utterance: browser back. */
  back: string[]
  /** Verb phrases before a screen or a target to open. */
  navigate: string[]
  /** Verb phrases before a control to press. */
  click: string[]
  /** "baja hasta X" / "ve a la sección X": scroll a heading into view. */
  scrollTo: string[]
  /** "escribe X en Y": text first, field after an `into` word. */
  fill: string[]
  into: string[]
  /** "llena Y con X": field first, text after a `with` word. */
  fillReverse: string[]
  with: string[]
  /** "busca X": the search box on screen. */
  search: string[]
  /** "selecciona X en Y": an option, then (optionally) the list after `from`. */
  select: string[]
  from: string[]
  /** "cambia Y a X": the list or field first, the value after a `to` word. */
  setReverse: string[]
  to: string[]
  /** Scroll words. A command made only of these is a scroll. */
  scroll: {
    verbs: string[]
    fillers: string[]
    up: string[]
    down: string[]
    top: string[]
    bottom: string[]
    /** "hasta", "all", "até": turns up/down into top/bottom. */
    extreme: string[]
    /** Verbs that carry their direction ("baja" = down). */
    impliedUp: string[]
    impliedDown: string[]
  }
  /** Words that only say what kind of control is meant ("el botón X"). */
  kindHints: Partial<Record<UiKind, string[]>>
  /** "el primero", "the last one": picks among equally good matches. */
  ordinals: Record<string, number>
  /** Articles and prepositions ignored when matching a target. */
  stopwords: string[]
  /** Small number words → digits. */
  numbers: Record<string, number>
  /** Words that join two commands ("y luego"). The sentence is cut there only
   *  when what follows STARTS with an action verb (any verb list above, a
   *  `back` phrase, a setting verb or `chainStarters`), so "Granos y
   *  Cereales" and "aceite y arroz" are never split. */
  chainConnectors: string[]
  /** Verbs that may start a chained command beyond the lists above: scroll
   *  verbs, the app's own actions ("aprueba", "exporta") and the imperative
   *  question openers ("dime"). */
  chainStarters: string[]
  /** App settings by voice ("ponme el modo oscuro", "switch to Spanish").
   *  Matched word by word: every word of the command must be one of these, a
   *  stopword or a language name (LANGUAGE_NAMES) — "busca dark chocolate"
   *  has words that are not, so it stays a search. */
  settings: {
    /** Openers that mean "take me to where it is set" ("ve a cambiar el
     *  tema"). Phrases, matched at the start only. */
    go: string[]
    /** Verbs that may come with a value ("pon", "activa", "set", "coloca"). */
    verbs: string[]
    /** Verbs that alone mean "change it": with no value they flip the theme
     *  or move to the next language ("cambia el tema", "switch language"). */
    change: string[]
    /** "la app", "la pantalla": words about the app itself. */
    fillers: string[]
    /** "tema", "theme": names the setting by itself. */
    themeNouns: string[]
    /** "modo", "mode": names the theme only next to a value ("modo claro"). */
    modeWords: string[]
    /** Values that are a theme on their own ("oscuro", "dark"). */
    dark: string[]
    light: string[]
    /** Values that are a theme only with a theme noun or mode word: "claro"
     *  alone is a yes, "noche"/"día" alone mean nothing. */
    darkPaired: string[]
    lightPaired: string[]
    languageNouns: string[]
  }
  /** Conversational follow-ups that point at what was just said or shown
   *  (owner, 2026-11-10: "ok, vamos ahí a verlo" must be enough). Matched
   *  word by word over the WHOLE utterance, like `settings`: every word left
   *  after the leads must be one of these, so "vamos a pedidos" or "muéstrame
   *  el stock" (a word that names something) stay ordinary commands. */
  followUp: {
    /** Openers dropped from the start ("ok", "dale", "bueno"). */
    leads: string[]
    /** Leads that are a yes on their own: "dale, vamos" answers a pending
     *  "Voy a: …" with yes, and is a follow-up only when nothing is pending. */
    yesLeads: string[]
    /** Words that ask to be taken there by themselves ("vamos", "llévame",
     *  "muéstramelo"). */
    verbs: string[]
    /** Verbs that need a pointer next to them: "ve AHÍ", "abre ESO",
     *  "open IT" — "abre" alone is no follow-up. */
    weakVerbs: string[]
    /** What points at the last answer ("ahí", "eso", "there", "it", "lá"). */
    pointers: string[]
    /** Words allowed around them ("a", "para", "me", "por favor"). */
    fillers: string[]
    /** Whole phrases (after the leads) that are a follow-up as said ("a
     *  ver", "show me", "me mostra"). */
    phrases: string[]
  }
}

/** Language names in any of the three languages, folded (no accents, lower
 *  case), to the language they name: "pon la app en inglés", "switch to
 *  Spanish", "mude para inglês". Shared by every language on purpose — the
 *  name of a language is often said in that language. */
export const LANGUAGE_NAMES: Readonly<Record<string, VoiceLang>> = {
  espanol: 'es', castellano: 'es', spanish: 'es', espanhol: 'es',
  ingles: 'en', english: 'en',
  portugues: 'pt', portuguese: 'pt', brasileno: 'pt', brasileiro: 'pt',
}

const ES: LangVocab = {
  stop: [
    'para', 'detente', 'alto', 'para ya', 'apaga la voz', 'apagar la voz', 'desactiva la voz',
    'desactivar la voz', 'sal del modo voz', 'salir del modo voz', 'termina el modo voz', 'deja de escuchar',
    'para de escuchar', 'apaga el micrófono', 'cierra la voz',
  ],
  hush: [
    'cállate', 'cállese', 'calla', 'cállate ya', 'ya cállate', 'silencio', 'silencio por favor', 'basta',
    'basta ya', 'ya basta', 'ya', 'ya está', 'ya está bien', 'suficiente', 'deja de hablar', 'para de hablar',
    'no hables', 'no hables más', 'shh', 'shhh', 'chitón',
  ],
  questionOpeners: [
    'qué', 'cuánto', 'cuánta', 'cuántos', 'cuántas', 'cuál', 'cuáles', 'cuándo', 'dónde', 'adónde',
    'por qué', 'cómo', 'quién', 'quiénes', 'hay', 'tengo', 'tenemos', 'me queda', 'nos queda', 'queda',
    'quedan', 'debo', 'debería', 'deberíamos', 'conviene', 'vamos a quedarnos', 'se va a', 'se me va a',
    'dime', 'dime qué', 'cuéntame', 'explícame', 'explica', 'me explicas', 'me cuentas', 'me dices',
    'me puedes decir', 'puedes decirme', 'podrías decirme', 'me podrías decir', 'quiero saber',
    'quisiera saber', 'necesito saber', 'me gustaría saber', 'sabes', 'infórmame', 'resúmeme',
    'dame un resumen',
  ],
  howTo: [
    'cómo puedo', 'cómo podría', 'cómo hago para', 'cómo le hago para', 'cómo se hace para', 'cómo se puede',
    'dónde puedo', 'dónde podría', 'dónde se puede', 'en dónde puedo',
  ],
  howToSelf: ['cómo', 'dónde', 'adónde', 'en dónde'],
  seeVerbs: [
    'ver', 'quiero ver', 'quisiera ver', 'necesito ver', 'me gustaría ver', 'déjame ver', 'vamos a ver',
    'veamos', 've a ver', 'llévame a ver', 'abre', 'abrir', 'ábreme',
  ],
  yes: [
    'sí', 'si', 'sí por favor', 'sí claro', 'claro', 'claro que sí', 'dale', 'sí dale', 'confirma', 'confirmo',
    'confirmar', 'hazlo', 'sí hazlo', 'adelante', 'de acuerdo', 'ok', 'okay', 'okey', 'vale', 'correcto',
    'afirmativo', 'perfecto', 'listo', 'sale', 'va', 'eso', 'exacto',
    'sí confirmar', 'sí confirma', 'sí confirmo', 'acepto', 'aceptar', 'sí acepto',
  ],
  no: [
    'no', 'no gracias', 'cancela', 'cancelar', 'cancélalo', 'mejor no', 'nada', 'olvídalo', 'déjalo',
    'negativo', 'no lo hagas', 'todavía no', 'aún no',
  ],
  preambles: [
    'por favor', 'porfa', 'oye', 'hey', 'ey', 'me puedes', 'me podrías', 'puedes', 'podrías', 'quiero',
    'quisiera', 'necesito', 'me gustaría', 'ahora', 'luego', 'después', 'y', 'ok', 'okay', 'bueno',
  ],
  trailers: ['por favor', 'porfa', 'gracias'],
  back: [
    'atrás', 've atrás', 'vuelve', 'volver', 'vuelve atrás', 'regresa', 'regresar', 'regresa atrás',
    'página anterior', 'la página anterior', 'a la página anterior', 've a la página anterior',
    'vuelve a la página anterior', 'regresa a la página anterior', 'anterior', 'pantalla anterior',
  ],
  navigate: [
    // How Chrome's Spanish recogniser writes "ve a": "vea", "vea a", "valla a"
    // (owner, 2026-11-10: "stock, vea fuentes de datos" scored 0.73 and went to
    // the model instead of navigating).
    'vea', 'vea a', 'vea al', 'vaya a', 'vaya al', 'valla a', 'valla al', 'bea a',
    've a', 've al', 'vete a', 'ir a', 'ir al', 'vamos a', 'vamos al', 'llévame a', 'llévame al', 'abre',
    'abrir', 'ábreme', 'muéstrame', 'muestra', 'mostrar', 'enséñame', 'navega a', 'navegar a', 'pasa a',
    'cambia a', 'entra a', 'entra en', 'entrar a', 'regresa a', 'vuelve a', 'quiero ver', 'ver', 've',
    'abre la pantalla de', 've a la pantalla de',
    // Navigation asked as a question stays an action: "¿me llevas a Pedidos?"
    'me llevas a', 'me llevas al', 'llévame', 'llevar a', 'llevar al', 'llevarme a', 'llevarme al',
    'me abres', 'abres', 'me muestras', 'me enseñas',
  ],
  click: [
    'haz clic en', 'haz click en', 'haz clic', 'haz click', 'hacer clic en', 'da clic en', 'da click en',
    'dale clic a', 'dale clic en', 'dale click a', 'dale click en', 'dale a', 'clic en', 'click en', 'clic',
    'click', 'pulsa', 'pulsar', 'presiona', 'presionar', 'oprime', 'aprieta', 'toca', 'tocar', 'pincha',
    'pincha en',
  ],
  scrollTo: [
    'baja hasta', 'bajar hasta', 'sube hasta', 'subir hasta', 'desplázate hasta', 'desplaza hasta',
    've a la sección', 've a la sección de', 've a la parte de', 'ir a la sección', 'llévame a la sección',
    'muéstrame la sección', 'busca la sección', 'scroll hasta', 've hasta', 'baja a la sección',
  ],
  fill: [
    'escribe', 'escribir', 'escriba', 'pon', 'poner', 'coloca', 'teclea', 'ingresa', 'introduce', 'anota',
    'mete', 'agrega', 'llena con',
  ],
  into: ['en', 'dentro de'],
  fillReverse: ['llena', 'rellena', 'completa', 'llenar', 'rellenar'],
  with: ['con'],
  search: [
    'busca', 'buscar', 'busque', 'búscame', 'encuentra', 'filtra por', 'filtrar por', 'filtra', 'filtrar',
  ],
  select: ['selecciona', 'seleccionar', 'elige', 'elegir', 'escoge', 'escoger', 'marca', 'marcar'],
  from: ['en', 'de', 'del'],
  setReverse: ['cambia', 'cambiar', 'ajusta', 'establece', 'pasa'],
  to: ['a', 'al', 'en', 'por'],
  scroll: {
    verbs: ['baja', 'bajar', 'sube', 'subir', 'desplaza', 'desplázate', 'scroll', 've', 'ir', 'vete',
      'llévame', 'muévete', 'mueve', 'haz', 'sigue', 'bajando', 'subiendo', 'regresa', 'vuelve'],
    fillers: ['a', 'al', 'la', 'el', 'de', 'del', 'más', 'hacia', 'para', 'un', 'poco', 'página', 'lo',
      'todo', 'hasta', 'por', 'pantalla', 'parte'],
    up: ['arriba'],
    down: ['abajo'],
    top: ['inicio', 'principio', 'comienzo'],
    bottom: ['final', 'fondo', 'fin'],
    extreme: ['hasta', 'todo'],
    impliedUp: ['sube', 'subir', 'subiendo'],
    impliedDown: ['baja', 'bajar', 'bajando', 'sigue'],
  },
  kindHints: {
    button: ['botón', 'boton'],
    tab: ['pestaña', 'pestana', 'pestañas', 'tab'],
    link: ['enlace', 'link', 'vínculo'],
    checkbox: ['casilla', 'checkbox'],
    switch: ['interruptor', 'switch'],
    input: ['campo', 'cuadro', 'caja'],
    search: ['buscador', 'búsqueda'],
    select: ['lista', 'desplegable', 'selector'],
    heading: ['sección', 'apartado', 'parte'],
  },
  ordinals: {
    primero: 1, primera: 1, primer: 1, segundo: 2, segunda: 2, tercero: 3, tercera: 3, tercer: 3,
    cuarto: 4, cuarta: 4, quinto: 5, quinta: 5, último: -1, última: -1,
  },
  stopwords: ['el', 'la', 'los', 'las', 'un', 'una', 'unos', 'unas', 'de', 'del', 'al', 'a', 'en', 'y', 'o',
    'por', 'para', 'con', 'que', 'mi', 'mis', 'lo', 'le', 'se', 'me', 'este', 'esta', 'ese', 'esa', 'eso',
    'esto', 'favor', 'producto', 'del'],
  numbers: {
    cero: 0, uno: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10,
    once: 11, doce: 12, trece: 13, catorce: 14, quince: 15, dieciséis: 16, diecisiete: 17, dieciocho: 18,
    diecinueve: 19, veinte: 20, treinta: 30, cuarenta: 40, cincuenta: 50, sesenta: 60, setenta: 70,
    ochenta: 80, noventa: 90, cien: 100, mil: 1000,
  },
  chainConnectors: ['y', 'y luego', 'luego', 'después', 'y después', 'y también', 'entonces', 'y entonces'],
  chainStarters: [
    'baja', 'bajar', 'sube', 'subir', 'desplázate', 'desplaza', 'scroll', 'haz scroll',
    'aprueba', 'aprobar', 'rechaza', 'rechazar', 'guarda', 'guardar', 'exporta', 'exportar', 'descarga',
    'descargar', 'genera', 'generar', 'crea', 'crear', 'edita', 'editar', 'borra', 'borrar', 'elimina',
    'eliminar', 'envía', 'enviar', 'calcula', 'calcular', 'actualiza', 'actualizar', 'sincroniza', 'recibe',
    'recibir', 'cierra', 'cerrar', 'imprime', 'simula', 'entrena', 'pide', 'confirma', 'cancela',
    'dime', 'cuéntame', 'explícame',
  ],
  settings: {
    go: [
      've a', 've al', 'vete a', 'ir a', 'ir al', 'vamos a', 'llévame a', 'llévame al', 'llévame',
      'me llevas a', 'llevarme a', 'navega a', 'abre', 'ábreme', 'muéstrame', 'enséñame', 'entra a',
      'quiero ir a', 've donde', 've adonde', 'llévame donde', 'llévame adonde', 've a donde',
    ],
    verbs: [
      'pon', 'ponme', 'poner', 'ponla', 'ponlo', 'pones', 'activa', 'activar', 'actívame', 'activas', 'usa',
      'usar', 'pasa',
      'pasar', 'pásame', 'pásala', 'deja', 'déjame', 'déjala', 'dame', 'configura', 'configurar', 'establece',
      'elige', 'selecciona', 'habla', 'hablar', 'háblame', 'mete', 'quiero', 'prefiero',
    ],
    change: ['cambia', 'cambiar', 'cámbiame', 'cámbialo', 'cámbiala', 'cambias', 'alterna', 'alternar', 'invierte'],
    fillers: ['app', 'aplicación', 'sistema', 'pantalla', 'interfaz', 'programa', 'plataforma', 'todo',
      'stockai', 'donde', 'adonde'],
    themeNouns: ['tema', 'theme', 'apariencia', 'aspecto'],
    modeWords: ['modo', 'mode'],
    dark: ['oscuro', 'oscura', 'dark', 'nocturno', 'nocturna'],
    light: ['light', 'diurno', 'diurna'],
    darkPaired: ['noche', 'night'],
    lightPaired: ['claro', 'clara', 'día', 'day'],
    languageNouns: ['idioma', 'lenguaje', 'lengua', 'language'],
  },
  followUp: {
    leads: ['ok', 'okay', 'okey', 'vale', 'dale', 'sí', 'si', 'bueno', 'venga', 'perfecto', 'listo', 'genial',
      'pues', 'entonces', 'y', 'oye', 'órale', 'ándale', 'bien', 'muy bien', 'claro', 'va', 'sale'],
    yesLeads: ['ok', 'okay', 'okey', 'vale', 'dale', 'sí', 'si', 'perfecto', 'listo', 'claro', 'va', 'sale'],
    verbs: ['vamos', 'vámonos', 'llévame', 'llévanos', 'muéstramelo', 'muéstramela', 'muéstramelos',
      'muéstramelas', 'muéstrame', 'muéstralo', 'muéstrala', 'enséñamelo', 'enséñamela', 'enséñame',
      'enséñalo', 'ábrelo', 'ábrela', 'ábremelo', 'ábremela', 'verlo', 'verla', 'verlos', 'verlas', 'míralo',
      'llévalo', 'ábrelos'],
    weakVerbs: ['ve', 'vete', 'ir', 'abre', 'abrir', 'ver', 'mira', 'muestra', 'enseña', 'muestras', 'enseñas',
      'llevas', 'lleva', 'llevar', 'abres', 'pasa', 'déjame'],
    pointers: ['ahí', 'allí', 'allá', 'eso', 'esa', 'ese', 'esto', 'lo', 'la', 'verlo', 'verla', 'mismo',
      'misma'],
    fillers: ['a', 'al', 'para', 'pa', 'hacia', 'me', 'nos', 'por', 'favor', 'porfa', 'quiero', 'ya', 'el',
      'de', 'nuevo', 'entonces'],
    phrases: ['a ver', 'a verlo', 'vamos a ver', 'quiero ver', 'déjame ver', 'me lo muestras', 'me lo enseñas',
      'me llevas'],
  },
}

const EN: LangVocab = {
  stop: [
    'stop', 'stop listening', 'turn off voice', 'turn voice off', 'voice off', 'exit voice mode',
    'stop voice mode', 'quit voice',
  ],
  hush: [
    'shut up', 'be quiet', 'quiet', 'quiet please', 'silence', 'stop talking', 'stop speaking', 'enough',
    "that's enough", 'hush', 'shh', 'shhh', 'shush', 'okay stop talking',
  ],
  questionOpeners: [
    'what', 'how', 'which', 'when', 'where', 'why', 'who', 'whose', 'is', 'are', 'do', 'does', 'did',
    'have i', 'have we', 'has', 'should', 'will', 'can i', 'can we', 'tell me', 'explain', 'i want to know',
    'i would like to know', "i'd like to know", 'do you know', 'give me a summary',
  ],
  howTo: [
    'how do i', 'how can i', 'how could i', 'how should i', 'how do we', 'how can we', 'how to',
    'where do i', 'where can i', 'where should i', 'where do we', 'where can we',
  ],
  howToSelf: [],
  seeVerbs: [
    'see', 'view', 'i want to see', "i'd like to see", 'i would like to see', 'let me see', "let's see",
    'go see', 'take me to see', 'open',
  ],
  yes: [
    'yes', 'yeah', 'yep', 'yup', 'sure', 'ok', 'okay', 'confirm', 'confirmed', 'do it', 'go ahead', 'yes please',
    'yes do it', 'correct', 'right', 'affirmative', 'sounds good', 'please do', 'go for it',
    'yes confirm', 'accept', 'i accept',
  ],
  no: [
    'no', 'nope', 'nah', 'cancel', 'no thanks', 'no thank you', "don't", 'do not', 'never mind', 'nevermind',
    'negative', 'abort', 'not now',
  ],
  preambles: [
    'please', 'hey', 'can you', 'could you', 'would you', 'i want to', 'i would like to', "i'd like to",
    'now', 'then', 'and', "let's", 'lets', 'ok', 'okay', 'will you',
  ],
  trailers: ['please', 'thanks', 'thank you'],
  back: [
    'back', 'go back', 'previous page', 'go to the previous page', 'the previous page', 'previous screen',
    'return', 'back please',
  ],
  navigate: [
    'go to', 'go to the', 'open', 'open the', 'show', 'show me', 'take me to', 'navigate to', 'switch to',
    'bring up', 'return to', 'go back to', 'view', 'see', 'open the screen', 'go to the screen',
    'take me', 'bring me to',
  ],
  click: ['click on', 'click', 'press', 'tap', 'tap on', 'hit', 'push', 'click the', 'press the'],
  scrollTo: [
    'scroll to', 'scroll down to', 'scroll up to', 'jump to', 'go to section', 'go to the section',
    'scroll to the section', 'show me the section',
  ],
  fill: ['type', 'write', 'enter', 'put', 'input', 'fill in'],
  into: ['in', 'into', 'on'],
  fillReverse: ['fill', 'fill out', 'complete'],
  with: ['with'],
  search: ['search', 'search for', 'find', 'look for', 'look up', 'filter by', 'filter', 'filter for'],
  select: ['select', 'choose', 'pick', 'check', 'tick'],
  from: ['in', 'from', 'on'],
  setReverse: ['set', 'change', 'switch'],
  to: ['to'],
  scroll: {
    verbs: ['scroll', 'go', 'move', 'page', 'jump', 'take', 'me', 'keep', 'scrolling'],
    fillers: ['a', 'bit', 'little', 'more', 'the', 'to', 'of', 'page', 'further', 'way', 'all', 'some', 'screen'],
    up: ['up'],
    down: ['down'],
    top: ['top', 'beginning', 'start'],
    bottom: ['bottom', 'end'],
    extreme: ['all'],
    impliedUp: [],
    impliedDown: ['keep', 'scrolling'],
  },
  kindHints: {
    button: ['button'],
    tab: ['tab'],
    link: ['link'],
    checkbox: ['checkbox', 'box'],
    switch: ['switch', 'toggle'],
    input: ['field'],
    search: ['searchbox'],
    select: ['dropdown', 'list', 'selector'],
    heading: ['section', 'part'],
  },
  ordinals: { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, last: -1 },
  stopwords: ['the', 'a', 'an', 'of', 'to', 'in', 'on', 'and', 'or', 'for', 'with', 'my', 'this', 'that', 'it',
    'please', 'one', 'product'],
  numbers: {
    zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
    eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17,
    eighteen: 18, nineteen: 19, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70,
    eighty: 80, ninety: 90, hundred: 100, thousand: 1000,
  },
  chainConnectors: ['and', 'and then', 'then', 'after that', 'and after that'],
  chainStarters: [
    'scroll', 'approve', 'reject', 'save', 'export', 'download', 'generate', 'create', 'add', 'edit',
    'delete', 'remove', 'send', 'calculate', 'update', 'sync', 'receive', 'close', 'print', 'simulate',
    'refresh', 'tell me', 'explain',
  ],
  settings: {
    go: ['go to', 'go to the', 'take me to', 'take me', 'navigate to', 'bring me to', 'open', 'show me'],
    verbs: [
      'put', 'set', 'turn', 'on', 'use', 'make', 'enable', 'activate', 'select', 'choose', 'speak', 'talk',
      'want', 'i', 'give', 'me',
    ],
    change: ['change', 'switch', 'toggle', 'flip'],
    fillers: ['app', 'application', 'system', 'screen', 'interface', 'everything', 'stockai', 'where'],
    themeNouns: ['theme', 'appearance'],
    modeWords: ['mode'],
    dark: ['dark'],
    light: ['light'],
    darkPaired: ['night'],
    lightPaired: ['day'],
    languageNouns: ['language'],
  },
  followUp: {
    leads: ['ok', 'okay', 'alright', 'all right', 'yes', 'yeah', 'yep', 'sure', 'so', 'then', 'great', 'cool',
      'well', 'and', 'right', 'perfect', 'good', 'fine'],
    yesLeads: ['ok', 'okay', 'alright', 'all right', 'yes', 'yeah', 'yep', 'sure', 'right', 'perfect', 'fine'],
    verbs: [],
    weakVerbs: ['go', 'take', 'show', 'open', 'see', 'bring', 'view', 'head', 'jump', 'get', 'look'],
    pointers: ['there', 'it', 'that', 'this', 'them', 'those'],
    fillers: ['me', 'us', 'to', 'over', 'the', 'please', 'now', 'let', 's', 'lets', 'at', 'same', 'on'],
    phrases: ['show me', 'take me', "let's go", 'lets go', "let's see", 'lets see', 'show me please',
      'take me please'],
  },
}

const PT: LangVocab = {
  stop: [
    'pare', 'parar', 'para', 'para de ouvir', 'desliga a voz', 'desligar a voz', 'desative a voz',
    'sair do modo voz', 'saia do modo voz',
  ],
  hush: [
    'cala a boca', 'cala boca', 'cale se', 'cale a boca', 'cala', 'silêncio', 'chega', 'já chega',
    'chega de falar', 'para de falar', 'pare de falar', 'fica quieto', 'fique quieto', 'quieto', 'basta',
    'shh', 'shhh',
  ],
  questionOpeners: [
    'o que', 'que', 'quê', 'quanto', 'quanta', 'quantos', 'quantas', 'qual', 'quais', 'quando', 'onde',
    'aonde', 'por que', 'porque', 'como', 'quem', 'tem', 'tenho', 'temos', 'há', 'existe', 'existem',
    'devo', 'deveria', 'vou ficar', 'me diga', 'me diz', 'diga', 'diz', 'me conta', 'conte', 'me conte',
    'explique', 'explica', 'me explica', 'me explique', 'quero saber', 'eu quero saber', 'gostaria de saber',
    'preciso saber', 'você sabe', 'sabe', 'me dá um resumo',
  ],
  howTo: [
    'como eu', 'onde eu', 'como posso', 'como poderia', 'como faço para', 'como faço pra', 'como se faz para',
    'onde posso', 'onde poderia', 'onde se pode',
  ],
  howToSelf: ['como', 'onde', 'aonde'],
  seeVerbs: [
    'ver', 'quero ver', 'eu quero ver', 'gostaria de ver', 'preciso ver', 'deixa eu ver', 'me deixa ver',
    'vamos ver', 'abra', 'abre', 'abrir',
  ],
  yes: [
    'sim', 'sim por favor', 'claro', 'pode', 'pode sim', 'confirma', 'confirmo', 'confirmar', 'faça', 'faz',
    'faz isso', 'faça isso', 'ok', 'okay', 'beleza', 'isso', 'certo', 'manda', 'vai', 'pode fazer', 'com certeza',
    'sim confirmar', 'sim confirma', 'aceito', 'aceitar',
  ],
  no: [
    'não', 'nao', 'não obrigado', 'não obrigada', 'cancela', 'cancelar', 'cancele', 'melhor não', 'deixa',
    'deixa pra lá', 'esquece', 'negativo', 'ainda não', 'não faça',
  ],
  preambles: [
    'por favor', 'ei', 'oi', 'você pode', 'voce pode', 'pode', 'poderia', 'quero', 'eu quero', 'gostaria de',
    'agora', 'e', 'ok', 'okay',
  ],
  trailers: ['por favor', 'obrigado', 'obrigada'],
  back: [
    'voltar', 'volta', 'volte', 'volta pra trás', 'volte pra trás', 'página anterior', 'tela anterior',
    'vá para a página anterior', 'voltar para a página anterior', 'anterior',
  ],
  navigate: [
    'vá para', 'vai para', 'vá pra', 'vai pra', 'ir para', 'ir pra', 'abra', 'abre', 'abrir', 'mostre',
    'mostra', 'me mostra', 'me mostre', 'navegue para', 'leve me para', 'me leve para', 'volte para',
    'volta para', 'entre em', 'entrar em', 'ver', 'abra a tela de', 'vá para a tela de',
    // Navigation asked as a question stays an action: "me leva para Pedidos?"
    'me leva para', 'me leva pra', 'me levar para', 'me levar pra', 'me leve pra', 'levar para',
  ],
  click: [
    'clique em', 'clique no', 'clique na', 'clica em', 'clica no', 'clica na', 'clicar em', 'clique',
    'clica', 'aperte', 'aperta', 'apertar', 'pressione', 'pressiona', 'toque em', 'toque no', 'toque na',
    'toca em', 'toca no', 'toca na', 'toque',
  ],
  scrollTo: [
    'role até', 'rola até', 'desce até', 'descer até', 'sobe até', 'vá para a seção', 'vai para a seção',
    'ir para a seção', 'mostre a seção', 'vá até a seção',
  ],
  fill: ['digite', 'digita', 'digitar', 'escreva', 'escreve', 'escrever', 'coloque', 'coloca', 'ponha', 'põe',
    'insira'],
  into: ['em', 'no', 'na', 'nos', 'nas'],
  fillReverse: ['preencha', 'preenche', 'preencher', 'complete'],
  with: ['com'],
  search: ['pesquise', 'pesquisa', 'pesquisar', 'procure', 'procura', 'procurar', 'busque', 'busca', 'buscar',
    'filtre por', 'filtrar por', 'filtre', 'filtra'],
  select: ['selecione', 'seleciona', 'selecionar', 'escolha', 'escolhe', 'escolher', 'marque', 'marca'],
  from: ['em', 'no', 'na', 'de', 'do', 'da'],
  setReverse: ['mude', 'muda', 'mudar', 'altere', 'altera', 'alterar', 'ajuste', 'troque', 'troca'],
  to: ['para', 'pra'],
  scroll: {
    verbs: ['rola', 'role', 'rolar', 'desce', 'descer', 'desça', 'sobe', 'subir', 'suba', 'vá', 'vai', 'ir',
      'continua', 'continue', 'descendo', 'subindo', 'volta', 'volte'],
    fillers: ['para', 'pra', 'mais', 'um', 'pouco', 'a', 'o', 'ao', 'da', 'de', 'do', 'página', 'até', 'lá',
      'tela', 'tudo', 'parte'],
    up: ['cima'],
    down: ['baixo', 'embaixo'],
    top: ['topo', 'início', 'começo'],
    bottom: ['final', 'fim', 'fundo'],
    extreme: ['até', 'tudo', 'lá'],
    impliedUp: ['sobe', 'subir', 'suba', 'subindo'],
    impliedDown: ['desce', 'descer', 'desça', 'descendo', 'continua', 'continue'],
  },
  kindHints: {
    button: ['botão', 'botao'],
    tab: ['aba', 'guia', 'tab'],
    link: ['link', 'vínculo'],
    checkbox: ['caixa', 'checkbox'],
    switch: ['interruptor', 'chave'],
    input: ['campo'],
    search: ['busca', 'pesquisa'],
    select: ['lista', 'seletor'],
    heading: ['seção', 'secao', 'parte'],
  },
  ordinals: {
    primeiro: 1, primeira: 1, segundo: 2, segunda: 2, terceiro: 3, terceira: 3, quarto: 4, quarta: 4,
    quinto: 5, quinta: 5, último: -1, última: -1,
  },
  stopwords: ['o', 'a', 'os', 'as', 'um', 'uma', 'de', 'do', 'da', 'dos', 'das', 'no', 'na', 'nos', 'nas', 'em',
    'e', 'ou', 'para', 'pra', 'por', 'com', 'meu', 'minha', 'este', 'esta', 'esse', 'essa', 'isso', 'favor',
    'produto'],
  numbers: {
    zero: 0, dois: 2, duas: 2, três: 3, quatro: 4, cinco: 5, seis: 6, sete: 7, oito: 8, nove: 9, dez: 10,
    onze: 11, doze: 12, treze: 13, catorze: 14, quatorze: 14, quinze: 15, dezesseis: 16, dezessete: 17,
    dezoito: 18, dezenove: 19, vinte: 20, trinta: 30, quarenta: 40, cinquenta: 50, sessenta: 60,
    setenta: 70, oitenta: 80, noventa: 90, cem: 100, mil: 1000,
  },
  chainConnectors: ['e', 'e depois', 'depois', 'então', 'e então', 'e também'],
  chainStarters: [
    'rola', 'role', 'rolar', 'desce', 'descer', 'desça', 'sobe', 'suba', 'subir',
    'aprove', 'aprova', 'aprovar', 'rejeite', 'rejeita', 'rejeitar', 'salve', 'salva', 'salvar', 'exporte',
    'exporta', 'exportar', 'baixe', 'baixa', 'baixar', 'gere', 'gera', 'gerar', 'crie', 'cria', 'criar',
    'adicione', 'adiciona', 'edite', 'edita', 'editar', 'exclua', 'exclui', 'excluir', 'apague', 'apaga',
    'envie', 'envia', 'enviar', 'calcule', 'calcula', 'atualize', 'atualiza', 'sincronize', 'receba',
    'recebe', 'feche', 'fecha', 'imprima', 'simule', 'treine',
    'me diga', 'me diz', 'diga', 'me conta', 'me conte', 'explique', 'me explica',
  ],
  settings: {
    go: [
      'vá para', 'vai para', 'vá pra', 'vai pra', 'ir para', 'ir pra', 'me leve para', 'me leva para',
      'me leva pra', 'leve me para', 'navegue para', 'abra', 'abre', 'mostre', 'me mostra', 'me mostre',
    ],
    verbs: [
      'coloca', 'coloque', 'põe', 'ponha', 'bota', 'ativa', 'ative', 'ativar', 'usa', 'use', 'usar', 'deixa',
      'deixe', 'passa', 'passe', 'configura', 'configure', 'escolha', 'selecione', 'fala', 'fale', 'quero',
      'prefiro', 'me',
    ],
    change: ['muda', 'mude', 'mudar', 'troca', 'troque', 'trocar', 'alterna', 'alterne', 'alternar', 'altera',
      'altere'],
    fillers: ['app', 'aplicativo', 'aplicação', 'sistema', 'tela', 'interface', 'tudo', 'stockai', 'onde'],
    themeNouns: ['tema', 'theme', 'aparência'],
    modeWords: ['modo', 'mode'],
    dark: ['escuro', 'escura', 'dark', 'noturno', 'noturna'],
    light: ['light', 'diurno'],
    darkPaired: ['noite', 'night'],
    lightPaired: ['claro', 'clara', 'dia', 'day'],
    languageNouns: ['idioma', 'língua', 'linguagem', 'language'],
  },
  followUp: {
    leads: ['ok', 'okay', 'beleza', 'certo', 'sim', 'então', 'bom', 'legal', 'perfeito', 'tá', 'pois', 'e', 'show',
      'claro', 'tá bom', 'tudo bem'],
    yesLeads: ['ok', 'okay', 'beleza', 'certo', 'sim', 'perfeito', 'tá', 'claro', 'tá bom'],
    verbs: ['vamos', 'bora', 'vamo'],
    weakVerbs: ['vai', 'vá', 'ir', 'abre', 'abra', 'abrir', 'mostra', 'mostre', 'mostrar', 'leva', 'leve', 'levar',
      'ver', 'veja', 'olha', 'olhe'],
    pointers: ['lá', 'aí', 'ali', 'isso', 'isto', 'esse', 'essa', 'este', 'esta', 'ele', 'ela', 'mesmo', 'mesma'],
    // "eu": spoken Brazilian says "leva eu lá" as often as "me leva lá".
    fillers: ['me', 'nos', 'eu', 'pra', 'para', 'por', 'favor', 'quero', 'até', 'o', 'a', 'de', 'novo', 'então'],
    phrases: ['me mostra', 'me mostre', 'mostre me', 'mostra me', 'me leva', 'me leve', 'leve me', 'quero ver',
      'deixa eu ver', 'deixe me ver', 'vamos ver'],
  },
}

export const VOCABULARY: Readonly<Record<VoiceLang, LangVocab>> = { es: ES, en: EN, pt: PT }
