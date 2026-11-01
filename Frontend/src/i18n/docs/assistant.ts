// Help center — AI assistant section. Verified against backend/assistant/
// (core.py, context.py, channels.py, grounding), backend/api/v1/chats.py,
// backend/api/v1/whatsapp.py, backend/whatsapp/identity.py and agent.py,
// docs/data-that-leaves.md and Frontend/src/app/asistente/.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const ASSISTANT: DocSectionContent<DocPageIdOf<'asistente'>> = {
  es: {

    'asistente/asistente-por-whatsapp': {
      title: 'El asistente por WhatsApp',
      nav: 'Por WhatsApp',
      description:
        'El mismo asistente, desde tu WhatsApp: le escribes desde tu número verificado y te contesta con los datos de tu cuenta, en mensajes cortos.',
      blocks: [
        { t: 'p', text: 'El bot de WhatsApp usa el mismo núcleo que el chat web: el mismo resumen de tu cuenta, las mismas herramientas de solo lectura y la misma comprobación de cifras. Una misma pregunta tiene la misma respuesta en los dos lados; solo cambia el formato.' },

        { t: 'h2', id: 'requirements', text: 'Qué necesitas' },
        { t: 'ul', items: [
          'El bot de WhatsApp habilitado en tu cuenta: las cuentas de prueba no lo tienen. Ahí, quien escribe recibe un aviso de que su cuenta no lo incluye.',
          'Que la instalación tenga WhatsApp conectado (Twilio). Si no, no se manda ni se recibe ningún WhatsApp. Lo configura quien administra el servidor en [Instalación](/docs/tutorial-administracion/instalacion).',
          'Que la instalación tenga el modelo de lenguaje configurado. Sin él, el bot contesta con el resumen por reglas, igual que el chat web.',
          'Tu número vinculado y verificado en [Mi cuenta](app:/mi-cuenta). El número verificado es tu credencial: es lo único que le dice al bot quién eres y de qué empresa.',
        ] },

        { t: 'h2', id: 'link-number', text: 'Vincular tu número' },
        { t: 'steps', items: [
          'Abre [Mi cuenta](app:/mi-cuenta) y busca la tarjeta «Vincular WhatsApp».',
          'Escribe tu número con el código de país, por ejemplo `+50688887777`.',
          'Pulsa «Enviar código». Te llega un código de 6 dígitos por WhatsApp.',
          'Escríbelo en la misma tarjeta y confírmalo. El código vence a los 15 minutos y admite 5 intentos; si se te pasa, pide otro.',
          'Cuando la tarjeta muestra tu número como verificado, ya puedes escribirle al bot.',
        ] },
        { t: 'p', text: 'Ese mismo número es al que te llegan las alertas de inventario por WhatsApp. Si escribes al bot desde un número que no está vinculado, te contesta «Hola 👋 No reconozco este número. Vincula tu WhatsApp desde tu perfil en StockAI para poder ayudarte por aquí.» y no lee nada de ninguna cuenta.' },

        { t: 'h2', id: 'what-to-ask', text: 'Qué preguntarle' },
        { t: 'p', text: 'Lo mismo que en el chat web: qué tienes que pedir hoy, qué pedido viene atrasado, cuánto tarda de verdad un proveedor, cómo va un producto. Las respuestas están pensadas para leerse en el celular:' },
        { t: 'ul', items: [
          'Texto plano, en pocas líneas cortas, sin tablas.',
          'Hasta unos 1.200 caracteres por respuesta.',
          'Cuando te manda a una pantalla, la nombra con su ruta (por ejemplo `/compras`) para que la abras en StockAI.',
          'Solo en español, aunque tu cuenta esté en inglés.',
        ] },

        { t: 'h2', id: 'read-only', text: 'Solo lee' },
        { t: 'p', text: 'Por WhatsApp tampoco se aprueba, envía ni recibe nada. Si le pides registrar una llegada o aprobar una orden, te dice dónde hacerlo en la app. Así una respuesta mal entendida nunca mueve tu stock ni tus órdenes de compra.' },

        { t: 'h2', id: 'limits', text: 'Límites' },
        { t: 'dl', items: [
          ['Mensajes por minuto', 'Hasta 20 mensajes por minuto por número. Si te pasas, el bot te pide esperar.'],
          ['Tiempo por respuesta', 'Unos 25 segundos. Si el modelo no llega a tiempo, te contesta con el resumen por reglas y te dice por qué.'],
        ] },
        { t: 'note', tone: 'info', text: 'Una instalación puede dejar el bot en un modo genérico que no usa el modelo de lenguaje y contesta con un mensaje fijo. Si el bot te responde siempre lo mismo, pregúntale a quien administra el servidor.' },
      ],
    },

    'asistente/privacidad-del-asistente': {
      title: 'Privacidad del asistente',
      nav: 'Privacidad',
      description:
        'Qué datos salen hacia el proveedor de IA cuando preguntas, qué no sale nunca, y qué pasa si la instalación no tiene el asistente activado.',
      blocks: [
        { t: 'p', text: 'StockAI corre en su servidor: tus ventas, tu stock, tus proveedores y tus órdenes de compra viven en esa base de datos y en ese disco. El asistente es una de las pocas cosas que abre una conexión hacia afuera, y solo si la instalación lo configuró.' },

        { t: 'h2', id: 'one-provider', text: 'Un solo proveedor: DeepSeek' },
        { t: 'p', text: 'Todas las funciones de IA de StockAI — el asistente web, el bot de WhatsApp, los resúmenes escritos y el diagnóstico de datos — usan un único proveedor: **DeepSeek**, por HTTPS. No hay un segundo proveedor ni una cadena de respaldo: si la llave falta o está mal escrita, la función se apaga; tus datos nunca terminan en otro proveedor por accidente.' },

        { t: 'h2', id: 'what-is-sent', text: 'Qué se envía con cada pregunta' },
        { t: 'ul', items: [
          'La pregunta que escribiste y los últimos mensajes de esa conversación.',
          'El contexto de tu cuenta necesario para responderla: códigos y nombres de productos, cantidades, costos y nombres de proveedores de los productos que tienen que ver con la pregunta.',
          'Tu nombre de pila, tu rol y el nombre de tu empresa, para que la respuesta te hable a ti.',
          'Lo que devuelven las herramientas de lectura cuando el asistente consulta un producto, un proveedor o una orden.',
        ] },
        { t: 'p', text: 'El resumen de la cuenta tiene un tope de unos 7.000 caracteres por pregunta: es una selección de lo relevante, no tu base de datos completa.' },

        { t: 'h2', id: 'what-is-not-sent', text: 'Qué no se envía' },
        { t: 'ul', items: [
          'Tus archivos de ventas originales ni tu historial completo.',
          'Contraseñas, llaves de API ni credenciales.',
          'Nada cuando no estás preguntando: no hay telemetría ni envíos en segundo plano hacia el proveedor de IA.',
        ] },
        { t: 'p', text: 'El pronóstico, el semáforo, las recomendaciones de compra y las alertas se calculan en el servidor de StockAI y nunca pasan por el modelo de lenguaje.' },

        { t: 'h2', id: 'without-key', text: 'Si la instalación no lo activa' },
        { t: 'p', text: 'Sin la llave de DeepSeek no sale nada hacia el proveedor de IA. El asistente no da error: la pantalla avisa que no está disponible y, si preguntas, contesta con un resumen escrito por reglas a partir de tus datos, que empieza diciendo «El asistente con IA no está activado en esta instalación, así que te respondo directo con tus datos:». Lo que pierdes es la conversación; el resto de StockAI funciona igual.' },
        { t: 'p', text: 'La activación la hace quien administra el servidor, en [Instalación](/docs/tutorial-administracion/instalacion), tarjeta «Asistente (DeepSeek)».' },

        { t: 'h2', id: 'mcp', text: 'Tu propio cliente de IA (MCP)' },
        { t: 'p', text: 'Es la dirección contraria (y viene con los planes Pro, Max y Corporativo): si conectas tu propio cliente de IA a StockAI por [MCP](/docs/api-paso-a-paso/mcp), StockAI no abre ninguna conexión; tu cliente llama, lee con tu llave de API y se va. Ese cliente puede leer tu stock, tus costos y los nombres de tus proveedores, así que trata esa llave como cualquier otra credencial y revócala si deja de usarse.' },

        { t: 'p', text: 'El tratamiento de datos completo está en la [Política de privacidad](/privacidad).' },
      ],
    },
  },

  en: {

    'asistente/asistente-por-whatsapp': {
      title: 'The assistant on WhatsApp',
      nav: 'On WhatsApp',
      description:
        'The same assistant, from your WhatsApp: message it from your verified number and it answers from your account data, in short messages.',
      blocks: [
        { t: 'p', text: 'The WhatsApp bot runs on the same core as the web chat: the same account brief, the same read-only tools and the same figure check. The same question gets the same answer on both; only the format changes.' },

        { t: 'h2', id: 'requirements', text: 'What you need' },
        { t: 'ul', items: [
          'The WhatsApp bot enabled on your account: trial accounts do not have it. There, whoever writes gets a notice that their account does not include it.',
          'WhatsApp connected on the installation (Twilio). Without it no WhatsApp is sent or received. Whoever administers the server sets it up under [Installation](/docs/tutorial-administracion/instalacion).',
          'A language model configured on the installation. Without it the bot answers with the rule-based summary, like the web chat.',
          'Your number linked and verified in [My account](app:/mi-cuenta). The verified number is your credential: it is the only thing that tells the bot who you are and which company you belong to.',
        ] },

        { t: 'h2', id: 'link-number', text: 'Link your number' },
        { t: 'steps', items: [
          'Open [My account](app:/mi-cuenta) and find the "Link WhatsApp" card.',
          'Type your number with the country code, for example `+50688887777`.',
          'Press "Send code". A 6-digit code arrives on WhatsApp.',
          'Type it in the same card and confirm. The code expires after 15 minutes and allows 5 attempts; if you miss it, ask for another.',
          'Once the card shows your number as verified, you can message the bot.',
        ] },
        { t: 'p', text: 'That same number is where your WhatsApp inventory alerts arrive. If you message the bot from a number that is not linked, it replies (in Spanish) that it does not recognise the number and asks you to link it from your StockAI profile — and it reads nothing from any account.' },

        { t: 'h2', id: 'what-to-ask', text: 'What to ask it' },
        { t: 'p', text: 'The same as the web chat: what to order today, which order is late, how long a supplier really takes, how a product is doing. Answers are written to be read on a phone:' },
        { t: 'ul', items: [
          'Plain text, a few short lines, no tables.',
          'Up to about 1,200 characters per answer.',
          'When it points you to a screen, it names its path (for example `/compras`) so you can open it in StockAI.',
          'Spanish only, even if your account is set to English.',
        ] },

        { t: 'h2', id: 'read-only', text: 'It only reads' },
        { t: 'p', text: 'Nothing is approved, sent or received over WhatsApp either. If you ask it to record an arrival or approve an order, it tells you where to do it in the app. That way a misunderstood answer can never move your stock or your purchase orders.' },

        { t: 'h2', id: 'limits', text: 'Limits' },
        { t: 'dl', items: [
          ['Messages per minute', 'Up to 20 messages per minute per number. Past that, the bot asks you to wait.'],
          ['Time per answer', 'About 25 seconds. If the model is not done in time, it replies with the rule-based summary and says why.'],
        ] },
        { t: 'note', tone: 'info', text: 'An installation can put the bot in a generic mode that skips the language model and replies with a fixed message. If the bot always answers the same thing, ask whoever administers the server.' },
      ],
    },

    'asistente/privacidad-del-asistente': {
      title: 'Assistant privacy',
      nav: 'Privacy',
      description:
        'Which data goes to the AI provider when you ask a question, what never leaves, and what happens if the installation has not turned the assistant on.',
      blocks: [
        { t: 'p', text: 'StockAI runs on its server: your sales, stock, suppliers and purchase orders live in that database and on that disk. The assistant is one of the few things that opens a connection to the outside, and only if the installation configured it.' },

        { t: 'h2', id: 'one-provider', text: 'One provider: DeepSeek' },
        { t: 'p', text: "Every AI feature in StockAI — the web assistant, the WhatsApp bot, the written summaries and the data diagnosis — uses a single provider: **DeepSeek**, over HTTPS. There is no second provider and no fallback chain: if the key is missing or mistyped, the feature turns off; your data never ends up at another provider by accident." },

        { t: 'h2', id: 'what-is-sent', text: 'What is sent with each question' },
        { t: 'ul', items: [
          'The question you typed and the latest messages of that conversation.',
          'The account context needed to answer it: product codes and names, quantities, costs and supplier names for the products the question is about.',
          'Your first name, your role and your company name, so the answer speaks to you.',
          'What the read-only tools return when the assistant looks up a product, a supplier or an order.',
        ] },
        { t: 'p', text: 'The account brief is capped at about 7,000 characters per question: it is a selection of what is relevant, not your whole database.' },

        { t: 'h2', id: 'what-is-not-sent', text: 'What is not sent' },
        { t: 'ul', items: [
          'Your original sales files or your full history.',
          'Passwords, API keys or credentials.',
          'Anything while you are not asking: there is no telemetry and no background traffic to the AI provider.',
        ] },
        { t: 'p', text: 'The forecast, the stock signal, purchase recommendations and alerts are computed on the StockAI server and never go through the language model.' },

        { t: 'h2', id: 'without-key', text: 'If the installation does not turn it on' },
        { t: 'p', text: 'Without the DeepSeek key, nothing goes to the AI provider. The assistant does not error out: the screen says it is unavailable and, if you ask anyway, it answers with a rule-based summary of your data that opens with "The AI assistant is not enabled on this installation, so here is what your data says directly:". What you lose is the conversation; the rest of StockAI works the same.' },
        { t: 'p', text: 'Turning it on is done by whoever administers the server, under [Installation](/docs/tutorial-administracion/instalacion), card "Assistant (DeepSeek)".' },

        { t: 'h2', id: 'mcp', text: 'Your own AI client (MCP)' },
        { t: 'p', text: 'This is the opposite direction (and it comes with the Pro, Max and Corporate plans): if you connect your own AI client to StockAI over [MCP](/docs/api-paso-a-paso/mcp), StockAI opens no connection; your client calls in, reads with your API key and leaves. That client can read your stock, your costs and your supplier names, so treat the key like any other credential and revoke it once it is no longer used.' },

        { t: 'p', text: 'The full data-processing terms are in the [Privacy policy](/privacidad).' },
      ],
    },
  },
}
