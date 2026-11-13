// Help center — AI assistant section. Verified against backend/assistant/
// (core.py, context.py, channels.py, grounding), backend/api/v1/chats.py,
// docs/data-that-leaves.md and Frontend/src/app/asistente/. Production runs no
// WhatsApp assistant (owner's decision 2026-11-11), so there is no page for it.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const ASSISTANT: DocSectionContent<DocPageIdOf<'asistente'>> = {
  es: {

    'asistente/privacidad-del-asistente': {
      title: 'Privacidad del asistente',
      nav: 'Privacidad',
      description:
        'Qué datos salen hacia el proveedor de IA cuando preguntas, qué no sale nunca, y qué pasa si la instalación no tiene el asistente activado.',
      blocks: [
        { t: 'p', text: 'StockAI corre en su servidor: tus ventas, tu stock, tus proveedores y tus órdenes de compra viven en esa base de datos y en ese disco. El asistente es una de las pocas cosas que abre una conexión hacia afuera, y solo si la instalación lo configuró.' },

        { t: 'h2', id: 'one-provider', text: 'Un solo proveedor: DeepSeek' },
        { t: 'p', text: 'Todas las funciones de IA de StockAI — el asistente web, los resúmenes escritos y el diagnóstico de datos — usan un único proveedor: **DeepSeek**, por HTTPS. No hay un segundo proveedor ni una cadena de respaldo: si la llave falta o está mal escrita, la función se apaga; tus datos nunca terminan en otro proveedor por accidente.' },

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
        { t: 'p', text: 'Es la dirección contraria (y viene con los planes Pro, Max y Corporativo): si conectas tu propio cliente de IA a StockAI por [MCP](/docs/api-paso-a-paso/mcp), StockAI no abre ninguna conexión; tu cliente llama con tu llave de API o con el acceso que aprobaste al iniciar sesión, y se va. Ese cliente puede leer tu stock, tus costos y los nombres de tus proveedores, y con acceso de escritura también hacer cambios, así que trata ese acceso como cualquier otra credencial y revócalo si deja de usarse.' },

        { t: 'p', text: 'El tratamiento de datos completo está en la [Política de privacidad](/privacidad).' },
      ],
    },
  },

  en: {

    'asistente/privacidad-del-asistente': {
      title: 'Assistant privacy',
      nav: 'Privacy',
      description:
        'Which data goes to the AI provider when you ask a question, what never leaves, and what happens if the installation has not turned the assistant on.',
      blocks: [
        { t: 'p', text: 'StockAI runs on its server: your sales, stock, suppliers and purchase orders live in that database and on that disk. The assistant is one of the few things that opens a connection to the outside, and only if the installation configured it.' },

        { t: 'h2', id: 'one-provider', text: 'One provider: DeepSeek' },
        { t: 'p', text: "Every AI feature in StockAI — the web assistant, the written summaries and the data diagnosis — uses a single provider: **DeepSeek**, over HTTPS. There is no second provider and no fallback chain: if the key is missing or mistyped, the feature turns off; your data never ends up at another provider by accident." },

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
        { t: 'p', text: 'This is the opposite direction (and it comes with the Pro, Max and Corporate plans): if you connect your own AI client to StockAI over [MCP](/docs/api-paso-a-paso/mcp), StockAI opens no connection; your client calls in with your API key or with the access you approved when signing in, and leaves. That client can read your stock, your costs and your supplier names, and with write access make changes too, so treat that access like any other credential and revoke it once it is no longer used.' },

        { t: 'p', text: 'The full data-processing terms are in the [Privacy policy](/privacidad).' },
      ],
    },
  },
}
