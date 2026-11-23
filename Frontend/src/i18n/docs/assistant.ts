// Help center — AI assistant section: voice mode and the assistant's privacy.
// Verified against backend/assistant/ (core.py, context.py, channels.py,
// grounding), backend/api/v1/chats.py, backend/voice/ (quota.py,
// transcribe.py), Frontend/src/components/voice/ (VoiceProvider, executor,
// VoiceToggle), Frontend/src/lib/voice/, docs/data-that-leaves.md and
// Frontend/src/app/asistente/. Production runs no WhatsApp assistant (owner's
// decision 2026-11-11), so there is no page for it.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const ASSISTANT: DocSectionContent<DocPageIdOf<'asistente'>> = {
  es: {

    'asistente/modo-de-voz': {
      title: 'Modo de voz: usar StockAI hablando',
      nav: 'Modo de voz',
      description:
        'Abre pantallas, pulsa botones, llena campos y pregunta por tus datos con la voz. Qué hace al instante, qué te pide confirmar, qué nunca hace por voz y cuánto puedes usarlo al día.',
      blocks: [
        { t: 'p', text: 'El modo de voz es el asistente manejando la app contigo: dices «ve a pedidos», «¿qué tengo que pedir hoy?» o «ve a configuración y ponme el modo oscuro», y StockAI lo hace sobre la pantalla que estás viendo, como lo harías tú con el mouse. Está en todas las pantallas de la app (no en la página pública ni en el inicio de sesión) y viene apagado: mientras está apagado, el micrófono no se usa.' },
        { t: 'note', tone: 'info', title: 'Quién puede usarlo', text: 'Todos los roles. Por voz haces lo mismo que tu rol ya puede hacer en pantalla, ni más ni menos: un botón que tu rol no ve tampoco se puede pulsar hablando.' },

        { t: 'h2', id: 'turn-on', text: 'Encenderlo y apagarlo' },
        { t: 'ul', items: [
          '**Encender:** el botón del micrófono en la barra de arriba (en el celular, en la cabecera), el atajo **Ctrl+Shift+Espacio**, o «Modo de voz» en la paleta de comandos (**Ctrl+K**). Suena un tono suave y aparece el panel del modo de voz. La primera vez, el navegador te pide permiso para usar el micrófono.',
          '**Hablar:** desde ahí, todo lo que dices es una orden. No hay palabra de activación.',
          '**Apagar:** el mismo botón, el botón de apagado del panel, o decir «para», «apaga la voz» o «stop». Nunca se apaga solo por silencio. Sí se apaga al cerrar sesión, y si dejas la pestaña en segundo plano más de dos minutos («Apagué el modo de voz porque la pestaña quedó en segundo plano»).',
          '**Navegadores:** Chrome, Edge y Safari reconocen la voz por sí mismos. En otros (como Firefox) funciona solo si tu empresa tiene la transcripción precisa (ver [Quién escucha](#who-listens)); si no, el botón muestra el micrófono tachado y, al pulsarlo, explica «Este navegador no reconoce la voz. El modo de voz funciona en Chrome, Edge y Safari.»',
        ] },

        { t: 'h2', id: 'panel', text: 'El panel' },
        { t: 'p', text: 'Mientras el modo de voz está encendido, un panel pequeño dice en qué está: **Escuchando…**, **Pensando…**, **Haciéndolo…**, **Esperando tu confirmación** o **Respondiendo…**. Debajo de **«Dijiste:»** ves lo que entendió, y en cada paso qué hizo («Abro Pedidos», «Pulso «Nuevo proveedor»»). También dice quién está escuchando: **«Transcripción precisa (OpenAI)»** o **«Reconocimiento del navegador»**.' },

        { t: 'h2', id: 'what-you-can-say', text: 'Qué puedes pedirle' },
        { t: 'dl', items: [
          ['Abrir una pantalla', '«Ve a pedidos», «abre escenarios», «llévame a mi cuenta». Abre cualquier pantalla que tu rol puede abrir, también las que el menú aún no muestra porque todavía están vacías (por ejemplo Plan de demanda antes de guardar la primera versión).'],
          ['Moverte', '«Baja», «sube», «al inicio», «al final», «atrás».'],
          ['Pulsar, escribir y elegir', '«Pulsa nuevo proveedor», «escribe harina en el buscador», «elige semanal». Si en la pantalla hay varios botones iguales (uno por fila), di de cuál: «pulsa editar en Aceite de oliva».'],
          ['Varias cosas seguidas', '«Ve a configuración y ponme el modo oscuro». La orden se corta en «y», «luego» o «después», y cada parte se hace sobre la pantalla que dejó la anterior. El panel muestra el avance («1/2 Abro Configuración · 2/2 Activo el modo oscuro»); el primer error o un «no» detiene el resto, y el panel dice qué quedó sin hacer.'],
          ['Tema e idioma', '«Ponme el modo oscuro», «pon la app en inglés». Se cambian al instante (con el contrario se deshacen). Al cambiar el idioma, el modo de voz pasa a escuchar en el idioma nuevo.'],
          ['Preguntar', '«¿Qué tengo que pedir hoy?», «¿cuánto vendí de aceite el mes pasado?», «¿qué órdenes están atrasadas?», «¿cómo creo un proveedor?». Responde en voz alta con los datos de tu cuenta, igual que el [Asistente IA](/docs/tutorial-datos-y-analisis/asistente). Sabe qué pantalla estás mirando y recuerda las últimas preguntas, así que puedes seguir con «¿y el de Granos del Valle?».'],
        ] },

        { t: 'h2', id: 'answers', text: 'Las respuestas' },
        { t: 'ul', items: [
          'Solo las **respuestas a preguntas** se leen en voz alta; las acciones se hacen en silencio y el panel muestra qué se hizo. El botón **«No leer las respuestas en voz alta»** del panel las deja solo por escrito.',
          'Para que deje de hablar: **Esc**, una orden nueva, o decir «cállate» o «silencio».',
          'Cada respuesta dice de dónde salen sus cifras: **«Cifras verificadas con tus datos»**, **«Respuesta de la IA · cifras sin verificar»** o **«Respondido con tus datos, sin IA»**.',
          'Cuando la respuesta vive en una pantalla, el panel muestra **«Ver en {pantalla}»** y te sugiere «O di «vamos ahí»». Decir «vamos ahí», «muéstramelo» o «llévame ahí» abre esa pantalla y te lleva a la fila del producto, el proveedor o la orden de los que hablaban.',
        ] },

        { t: 'h2', id: 'safety', text: 'Lo que hace solo, lo que te pide confirmar y lo que nunca hace' },
        { t: 'table', head: ['', 'Qué pasa'], rows: [
          ['Abrir pantallas, moverte, volver, abrir una pestaña, un menú o un formulario, seguir un enlace, escribir en un buscador o un filtro, cambiar tema o idioma', 'Lo hace al instante: nada de eso cambia tus datos.'],
          ['Pulsar un botón que guarda, envía o cambia algo; escribir en un campo; elegir una opción', 'Primero muestra **«Voy a: …»** y espera. Di **«sí»** (o pulsa **Confirmar**) para hacerlo y **«no»** para cancelar. Si dices otra cosa, o pasan 30 segundos sin respuesta, se cancela y no hace nada.'],
          ['Un aviso de confirmación de la app (por ejemplo «¿Enviar la orden?»)', 'Puedes contestarlo diciendo «sí» o «no».'],
          ['Un aviso de algo que **no se puede deshacer** (eliminar, por ejemplo)', 'Nunca lo confirma por voz: te muestra el botón y dice «… hace algo que no se puede deshacer. Por seguridad, púlsalo tú a mano.»'],
          ['Contraseñas, el recuadro de pago u otro servicio externo dentro de la página', 'Nunca: «No escribo contraseñas por voz. Escríbela tú.» y «Esa parte de la pantalla es de un servicio externo… Hazlo tú a mano.»'],
        ] },

        { t: 'h2', id: 'who-listens', text: 'Quién escucha' },
        { t: 'ul', items: [
          '**Transcripción precisa (OpenAI):** si en [Modelo de IA](/docs/tutorial-administracion/modelo-ia) tu empresa usa su propia cuenta de **OpenAI**, el modo de voz transcribe con esa llave. Le pasa como pista los nombres que hay en tu pantalla, por eso entiende mejor los nombres de tus productos y proveedores. Solo se envían los tramos en que hablas, nunca el silencio entre ellos, y el audio no se guarda ni se registra en ningún lado.',
          '**Reconocimiento del navegador:** en cualquier otro caso, el que trae tu navegador, sin costo.',
          'Si la llave de OpenAI deja de funcionar («la clave de OpenAI de tu empresa no es válida», «se quedó sin crédito»), el panel lo dice y sigue con el reconocimiento del navegador.',
        ] },

        { t: 'h2', id: 'limits', text: 'Sin IA y topes diarios' },
        { t: 'p', text: 'Las órdenes simples («ve a pedidos», «baja», «atrás», «modo oscuro») se entienden en el mismo navegador, sin IA y sin costo. Las demás, y todas las preguntas, pasan por el modelo de IA de tu cuenta.' },
        { t: 'ul', items: [
          'Si el asistente de IA no está disponible, el panel lo dice: «El asistente de IA no está disponible ahora: solo entiendo órdenes simples, como «ve a Pedidos», «baja» o «atrás».»',
          'Cada plan tiene un tope diario por empresa de respuestas de voz con IA y de minutos de audio transcrito en el servidor (ver [Planes y límites](/docs/administracion/limites-del-plan)). Al llegar, el panel dice «Llegaste al límite diario de consultas de voz con IA» o «… de transcripciones de voz»: hasta el día siguiente entiende solo órdenes simples o usa el reconocimiento del navegador.',
        ] },

        { t: 'h2', id: 'languages', text: 'Idiomas' },
        { t: 'p', text: 'Escucha y responde en el idioma de la app: español, inglés o portugués. Qué datos salen hacia el proveedor de IA está en [Privacidad del asistente](/docs/asistente/privacidad-del-asistente#voice).' },
      ],
    },

    'asistente/privacidad-del-asistente': {
      title: 'Privacidad del asistente',
      nav: 'Privacidad',
      description:
        'Qué datos salen hacia el proveedor de IA cuando preguntas o usas el modo de voz, qué no sale nunca, y qué pasa si no hay un modelo de IA configurado.',
      blocks: [
        { t: 'p', text: 'StockAI corre en su servidor: tus ventas, tu stock, tus proveedores y tus órdenes de compra viven en esa base de datos y en ese disco. Las funciones de IA son de las pocas cosas que abren una conexión hacia afuera, y solo si hay un modelo configurado.' },

        { t: 'h2', id: 'one-provider', text: 'Un solo proveedor a la vez' },
        { t: 'p', text: 'Todas las funciones de IA de StockAI — el asistente web, el modo de voz, los consejos, los resúmenes escritos y el diagnóstico de datos — usan un único proveedor, por HTTPS: el modelo predeterminado de StockAI (**DeepSeek**), o la cuenta propia que tu empresa eligió en [Modelo de IA](/docs/tutorial-administracion/modelo-ia) (OpenAI, Claude, Gemini y otros). No hay una cadena de respaldo: si la llave falta o no funciona, la función se apaga y lo dice; tus datos nunca terminan en otro proveedor por accidente.' },

        { t: 'h2', id: 'what-is-sent', text: 'Qué se envía con cada pregunta' },
        { t: 'ul', items: [
          'La pregunta que escribiste o dijiste y los últimos mensajes de esa conversación.',
          'El contexto de tu cuenta necesario para responderla: códigos y nombres de productos, cantidades, costos y nombres de proveedores de los productos que tienen que ver con la pregunta.',
          'Tu nombre de pila, tu rol y el nombre de tu empresa, para que la respuesta te hable a ti.',
          'Lo que devuelven las herramientas de lectura cuando el asistente consulta un producto, un proveedor o una orden.',
        ] },
        { t: 'p', text: 'El resumen de la cuenta tiene un tope de unos 7.000 caracteres por pregunta: es una selección de lo relevante, no tu base de datos completa.' },

        { t: 'h2', id: 'voice', text: 'Con el modo de voz' },
        { t: 'ul', items: [
          'Una orden que el navegador entiende solo («ve a pedidos», «baja») no sale de tu computadora hacia el proveedor de IA.',
          'Una orden que necesita IA envía lo que dijiste y una lista corta de los controles de la pantalla (sus nombres, no tus datos completos). Una pregunta envía además el texto de la pantalla que estás mirando, para responder sobre ella.',
          'El audio: con la transcripción precisa va a **OpenAI** con la llave de tu empresa, solo los tramos en que hablas, y StockAI no lo guarda ni lo registra (tampoco el texto transcrito). Con el reconocimiento del navegador, el audio lo procesa tu navegador según sus propias reglas, no StockAI.',
        ] },

        { t: 'h2', id: 'what-is-not-sent', text: 'Qué no se envía' },
        { t: 'ul', items: [
          'Tus archivos de ventas originales ni tu historial completo.',
          'Contraseñas, llaves de API ni credenciales.',
          'Nada cuando no estás preguntando: no hay telemetría ni envíos en segundo plano hacia el proveedor de IA.',
        ] },
        { t: 'p', text: 'El pronóstico, el semáforo, las recomendaciones de compra y las alertas se calculan en el servidor de StockAI y nunca pasan por el modelo de lenguaje.' },

        { t: 'h2', id: 'without-key', text: 'Si no hay un modelo de IA configurado' },
        { t: 'p', text: 'Sin modelo no sale nada hacia un proveedor de IA. El asistente no da error: la pantalla avisa que no está disponible y, si preguntas, contesta con un resumen escrito por reglas a partir de tus datos, que empieza diciendo «El asistente con IA no está activado en esta instalación, así que te respondo directo con tus datos:». El modo de voz entiende solo órdenes simples. Lo que pierdes es la conversación; el resto de StockAI funciona igual.' },
        { t: 'p', text: 'El modelo predeterminado lo activa quien administra el servidor, en [Instalación](/docs/tutorial-administracion/instalacion), tarjeta «Asistente (DeepSeek)»; un modelo propio lo elige un administrador de tu empresa en [Modelo de IA](/docs/tutorial-administracion/modelo-ia).' },

        { t: 'h2', id: 'mcp', text: 'Tu propio cliente de IA (MCP)' },
        { t: 'p', text: 'Es la dirección contraria (y viene con los planes Pro, Max y Corporativo): si conectas Claude, ChatGPT u otro cliente de IA a StockAI ([Claude y ChatGPT](/docs/integraciones/claude-y-chatgpt), [MCP](/docs/api-paso-a-paso/mcp)), StockAI no abre ninguna conexión; tu cliente llama con tu llave de API o con el acceso que aprobaste al iniciar sesión, y se va. Ese cliente puede leer tu stock, tus costos y los nombres de tus proveedores, y con acceso de escritura también hacer cambios, así que trata ese acceso como cualquier otra credencial y desconéctalo si deja de usarse.' },

        { t: 'p', text: 'El tratamiento de datos completo está en la [Política de privacidad](/privacidad).' },
      ],
    },
  },

  en: {

    'asistente/modo-de-voz': {
      title: 'Voice mode: using StockAI by talking',
      nav: 'Voice mode',
      description:
        'Open screens, press buttons, fill in fields and ask about your data by voice. What it does at once, what it asks you to confirm, what it never does by voice and how much you can use it a day.',
      blocks: [
        { t: 'p', text: 'Voice mode is the assistant driving the app with you: you say "go to orders", "what do I need to order today?" or "go to settings and turn on dark mode", and StockAI does it on the screen you are looking at, as you would with the mouse. It is on every screen of the app (not on the public site or the sign-in page) and it starts off: while it is off, the microphone is not used.' },
        { t: 'note', tone: 'info', title: 'Who can use it', text: 'Every role. By voice you do the same as your role can already do on screen, no more and no less: a button your role does not see cannot be pressed by talking either.' },

        { t: 'h2', id: 'turn-on', text: 'Turning it on and off' },
        { t: 'ul', items: [
          '**On:** the microphone button in the top bar (on the phone, in the header), the shortcut **Ctrl+Shift+Space**, or "Voice mode" in the command palette (**Ctrl+K**). A soft tone plays and the voice mode panel appears. The first time, the browser asks permission to use the microphone.',
          '**Talk:** from then on, everything you say is a command. There is no wake word.',
          '**Off:** the same button, the panel\'s power button, or saying "stop" or "turn voice off". It never turns itself off for silence. It does turn off when you sign out, and when the tab stays in the background for more than two minutes ("I turned voice mode off because the tab stayed in the background.").',
          '**Browsers:** Chrome, Edge and Safari recognise speech on their own. In others (such as Firefox) it works only if your company has accurate transcription (see [Who listens](#who-listens)); otherwise the button shows a crossed-out microphone and, pressed, explains "This browser cannot recognise speech. Voice mode works in Chrome, Edge and Safari."',
        ] },

        { t: 'h2', id: 'panel', text: 'The panel' },
        { t: 'p', text: 'While voice mode is on, a small panel says what it is doing: **Listening…**, **Thinking…**, **On it…**, **Waiting for your confirmation** or **Answering…**. Under **"You said:"** you see what it understood, and at each step what it did ("Opening Orders", "Pressing "New supplier""). It also says who is listening: **"Accurate transcription (OpenAI)"** or **"Browser speech recognition"**.' },

        { t: 'h2', id: 'what-you-can-say', text: 'What you can ask it' },
        { t: 'dl', items: [
          ['Open a screen', '"Go to orders", "open scenarios", "take me to my account". It opens any screen your role can open, including the ones the menu does not show yet because they are still empty (for example Demand plan before the first version is saved).'],
          ['Move around', '"Scroll down", "scroll up", "to the top", "to the bottom", "back".'],
          ['Press, type and choose', '"Press new supplier", "type flour in the search box", "choose weekly". When a screen has several identical buttons (one per row), say which: "press edit on Olive oil".'],
          ['Several things in a row', '"Go to settings and turn on dark mode". The command is cut at "and", "then" or "and then", and each part runs on the screen the previous one left. The panel shows the progress ("1/2 Opening Settings · 2/2 Turning on dark mode"); the first error or a "no" stops the rest, and the panel says what was left undone.'],
          ['Theme and language', '"Turn on dark mode", "switch the app to Spanish". They change at once (saying the opposite undoes them). After a language change, voice mode listens in the new language.'],
          ['Ask', '"What do I need to order today?", "how much olive oil did I sell last month?", "which orders are late?", "how do I create a supplier?". It answers out loud with your account\'s data, like the [AI assistant](/docs/tutorial-datos-y-analisis/asistente). It knows which screen you are looking at and remembers the last few questions, so you can follow up with "and the one from Granos del Valle?".'],
        ] },

        { t: 'h2', id: 'answers', text: 'The answers' },
        { t: 'ul', items: [
          'Only **answers to questions** are read out loud; actions are done silently and the panel shows what was done. The panel\'s **"Do not read answers out loud"** button leaves them in writing only.',
          'To make it stop talking: **Esc**, a new command, or saying "be quiet" or "silence".',
          'Each answer says where its figures come from: **"Figures checked against your data"**, **"AI answer · figures not checked"** or **"Answered from your data, without AI"**.',
          'When the answer lives on a screen, the panel shows **"See it in {screen}"** and suggests «Or say «take me there».». Saying "take me there", "show me" or "let\'s go there" opens that screen and brings the row of the product, supplier or order you were talking about into view.',
        ] },

        { t: 'h2', id: 'safety', text: 'What it does alone, what it asks you to confirm and what it never does' },
        { t: 'table', head: ['', 'What happens'], rows: [
          ['Opening screens, moving around, going back, opening a tab, a menu or a form, following a link, typing in a search or filter box, changing theme or language', 'Done at once: none of that changes your data.'],
          ['Pressing a button that saves, sends or changes something; typing in a field; choosing an option', 'It first shows **"I will: …"** and waits. Say **"yes"** (or press **Confirm**) to do it and **"no"** to cancel. If you say anything else, or 30 seconds pass with no answer, it is cancelled and nothing is done.'],
          ['A confirmation prompt from the app (for example "Send the order?")', 'You can answer it by saying "yes" or "no".'],
          ['A prompt for something that **cannot be undone** (deleting, for example)', 'Never confirmed by voice: it shows you the button and says ""{name}" does something that cannot be undone. For safety, press it yourself."'],
          ['Passwords, the payment frame or another external service inside the page', 'Never: "I never type passwords by voice. Please type it yourself." and "That part of the screen belongs to an outside service (such as the payment form). Please do it by hand."'],
        ] },

        { t: 'h2', id: 'who-listens', text: 'Who listens' },
        { t: 'ul', items: [
          '**Accurate transcription (OpenAI):** if your company uses its own **OpenAI** account in [AI model](/docs/tutorial-administracion/modelo-ia), voice mode transcribes with that key. It passes the names on your screen as hints, which is why it understands your product and supplier names better. Only the stretches where you speak are sent, never the silence between them, and the audio is not stored or logged anywhere.',
          '**Browser speech recognition:** in every other case, the one your browser comes with, at no cost.',
          'If the OpenAI key stops working ("your company\'s OpenAI key is not valid", "has run out of credit"), the panel says so and carries on with the browser\'s recognition.',
        ] },

        { t: 'h2', id: 'limits', text: 'Without AI, and daily ceilings' },
        { t: 'p', text: 'Simple commands ("go to orders", "scroll down", "back", "dark mode") are understood in the browser itself, without AI and at no cost. Everything else, and every question, goes through your account\'s AI model.' },
        { t: 'ul', items: [
          'If the AI assistant is unavailable, the panel says so: "The AI assistant is not available right now: I only understand simple commands, such as "go to Orders", "scroll down" or "back"."',
          'Each plan has a daily ceiling per company for voice answers with AI and for minutes of audio transcribed on the server (see [Plans and limits](/docs/administracion/limites-del-plan)). Once reached, the panel says "You\'ve reached today\'s limit of AI voice requests" (or "… of voice transcriptions"): until the next day it understands only simple commands or uses the browser\'s recognition.',
        ] },

        { t: 'h2', id: 'languages', text: 'Languages' },
        { t: 'p', text: 'It listens and answers in the app\'s language: Spanish, English or Portuguese. Which data goes to the AI provider is in [Assistant privacy](/docs/asistente/privacidad-del-asistente#voice).' },
      ],
    },

    'asistente/privacidad-del-asistente': {
      title: 'Assistant privacy',
      nav: 'Privacy',
      description:
        'Which data goes to the AI provider when you ask a question or use voice mode, what never leaves, and what happens when no AI model is configured.',
      blocks: [
        { t: 'p', text: 'StockAI runs on its server: your sales, stock, suppliers and purchase orders live in that database and on that disk. The AI features are among the few things that open a connection to the outside, and only if a model is configured.' },

        { t: 'h2', id: 'one-provider', text: 'One provider at a time' },
        { t: 'p', text: "Every AI feature in StockAI — the web assistant, voice mode, the advice, the written summaries and the data diagnosis — uses a single provider, over HTTPS: StockAI's default model (**DeepSeek**), or your company's own account chosen in [AI model](/docs/tutorial-administracion/modelo-ia) (OpenAI, Claude, Gemini and others). There is no fallback chain: if the key is missing or does not work, the feature turns off and says so; your data never ends up at another provider by accident." },

        { t: 'h2', id: 'what-is-sent', text: 'What is sent with each question' },
        { t: 'ul', items: [
          'The question you typed or said and the latest messages of that conversation.',
          'The account context needed to answer it: product codes and names, quantities, costs and supplier names for the products the question is about.',
          'Your first name, your role and your company name, so the answer speaks to you.',
          'What the read-only tools return when the assistant looks up a product, a supplier or an order.',
        ] },
        { t: 'p', text: 'The account brief is capped at about 7,000 characters per question: it is a selection of what is relevant, not your whole database.' },

        { t: 'h2', id: 'voice', text: 'With voice mode' },
        { t: 'ul', items: [
          'A command the browser understands on its own ("go to orders", "scroll down") does not leave your computer for the AI provider.',
          'A command that needs AI sends what you said and a short list of the controls on the screen (their names, not your full data). A question also sends the text of the screen you are looking at, to answer about it.',
          'The audio: with accurate transcription it goes to **OpenAI** with your company\'s key, only the stretches where you speak, and StockAI neither stores nor logs it (nor the transcribed text). With browser recognition, the audio is handled by your browser under its own rules, not by StockAI.',
        ] },

        { t: 'h2', id: 'what-is-not-sent', text: 'What is not sent' },
        { t: 'ul', items: [
          'Your original sales files or your full history.',
          'Passwords, API keys or credentials.',
          'Anything while you are not asking: there is no telemetry and no background traffic to the AI provider.',
        ] },
        { t: 'p', text: 'The forecast, the stock signal, purchase recommendations and alerts are computed on the StockAI server and never go through the language model.' },

        { t: 'h2', id: 'without-key', text: 'If no AI model is configured' },
        { t: 'p', text: 'Without a model, nothing goes to an AI provider. The assistant does not error out: the screen says it is unavailable and, if you ask anyway, it answers with a rule-based summary of your data that opens with "The AI assistant is not enabled on this installation, so here is what your data says directly:". Voice mode understands only simple commands. What you lose is the conversation; the rest of StockAI works the same.' },
        { t: 'p', text: 'The default model is turned on by whoever administers the server, under [Installation](/docs/tutorial-administracion/instalacion), card "Assistant (DeepSeek)"; your own model is chosen by an administrator of your company in [AI model](/docs/tutorial-administracion/modelo-ia).' },

        { t: 'h2', id: 'mcp', text: 'Your own AI client (MCP)' },
        { t: 'p', text: 'This is the opposite direction (and it comes with the Pro, Max and Corporate plans): if you connect Claude, ChatGPT or another AI client to StockAI ([Claude and ChatGPT](/docs/integraciones/claude-y-chatgpt), [MCP](/docs/api-paso-a-paso/mcp)), StockAI opens no connection; your client calls in with your API key or with the access you approved when signing in, and leaves. That client can read your stock, your costs and your supplier names, and with write access make changes too, so treat that access like any other credential and disconnect it once it is no longer used.' },

        { t: 'p', text: 'The full data-processing terms are in the [Privacy policy](/privacidad).' },
      ],
    },
  },
}
