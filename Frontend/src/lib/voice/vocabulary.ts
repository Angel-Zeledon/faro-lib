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
}

const ES: LangVocab = {
  stop: [
    'para', 'detente', 'alto', 'basta', 'para ya', 'apaga la voz', 'apagar la voz', 'desactiva la voz',
    'desactivar la voz', 'sal del modo voz', 'salir del modo voz', 'termina el modo voz', 'deja de escuchar',
    'para de escuchar', 'apaga el micrófono', 'cierra la voz', 'silencio',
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
    've a', 've al', 'vete a', 'ir a', 'ir al', 'vamos a', 'vamos al', 'llévame a', 'llévame al', 'abre',
    'abrir', 'ábreme', 'muéstrame', 'muestra', 'mostrar', 'enséñame', 'navega a', 'navegar a', 'pasa a',
    'cambia a', 'entra a', 'entra en', 'entrar a', 'regresa a', 'vuelve a', 'quiero ver', 'ver', 've',
    'abre la pantalla de', 've a la pantalla de',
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
}

const EN: LangVocab = {
  stop: [
    'stop', 'stop listening', 'turn off voice', 'turn voice off', 'voice off', 'exit voice mode',
    'stop voice mode', 'quit voice', 'be quiet', 'silence',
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
    'now', 'then', 'and', "let's", 'lets', 'ok', 'okay',
  ],
  trailers: ['please', 'thanks', 'thank you'],
  back: [
    'back', 'go back', 'previous page', 'go to the previous page', 'the previous page', 'previous screen',
    'return', 'back please',
  ],
  navigate: [
    'go to', 'go to the', 'open', 'open the', 'show', 'show me', 'take me to', 'navigate to', 'switch to',
    'bring up', 'return to', 'go back to', 'view', 'see', 'open the screen', 'go to the screen',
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
}

const PT: LangVocab = {
  stop: [
    'pare', 'parar', 'para', 'para de ouvir', 'desliga a voz', 'desligar a voz', 'desative a voz',
    'sair do modo voz', 'saia do modo voz', 'chega', 'silêncio',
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
}

export const VOCABULARY: Readonly<Record<VoiceLang, LangVocab>> = { es: ES, en: EN, pt: PT }
