// Help center — the plan limits page. The section's screen pages (users, my
// account, automation, installation) were merged into tutorial-admin.ts on
// 2026-10-31, so each screen is explained once. Verified against
// components/limits/ and backend/entitlements/plans.py.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const ADMIN: DocSectionContent<DocPageIdOf<'administracion'>> = {
  es: {

    'administracion/limites-del-plan': {
      title: 'Planes y límites',
      nav: 'Planes y límites',
      description:
        'Qué incluye cada plan (Gratis, Pro, Max y Corporativo), qué pasa al llegar a un tope, cómo ver cuánto te queda y cómo pasar a un plan más grande.',
      blocks: [
        { t: 'p', text: 'Todos los planes tienen el mismo producto: las pantallas, el pronóstico, el semáforo, las órdenes de compra y el asistente son iguales. Lo que cambia de un plan a otro es cuánto cabe, y tres funciones que empiezan en Pro: la API (llaves `sk_live_`), el acceso por MCP y las alertas por WhatsApp.' },

        { t: 'h2', id: 'plans', text: 'Los planes' },
        { t: 'table', head: ['', 'Gratis', 'Pro', 'Max', 'Corporativo'], rows: [
          ['Precio', '$0', '$59 al mes', '$199 al mes', 'Desde $890 al mes, contrato anual'],
          ['Productos (SKUs)', '100', '1.000', '10.000', 'Según cotización'],
          ['Usuarios', '2', '5', '20', 'Según cotización'],
          ['Bodegas', '1', '3', '10', 'Según cotización'],
          ['Pronósticos guardados', '3', '20', '100', 'Según cotización'],
          ['Entrenamientos al día', '1', '10', '40', 'Según cotización'],
          ['API: llaves', 'No incluida', '3', '10', 'Según cotización'],
          ['API: llamadas al día por llave', 'No incluida', '2.000', '20.000', 'Sin tope diario'],
          ['Servidor MCP y alertas por WhatsApp', 'No incluidos', 'Incluidos', 'Incluidos', 'Incluidos'],
          ['Tamaño de archivo', '25 MB', '100 MB', '500 MB', '2.000 MB'],
          ['Modo de voz: respuestas con IA al día', '50', '300', '1.000', 'Sin tope diario'],
          ['Modo de voz: audio transcrito en el servidor al día', '15 min', '60 min', '180 min', 'Sin tope diario'],
        ] },
        { t: 'p', text: 'Pro y Max se contratan desde [Mi cuenta → Plan y pago](/docs/tutorial-administracion/mi-cuenta#plan-and-payment) cuando la instalación tiene pagos en línea; si no, escríbenos y lo activamos. El corporativo siempre se cotiza hablando.' },

        { t: 'h2', id: 'see-usage', text: 'Ver cuánto te queda' },
        { t: 'p', text: 'En [Mi cuenta](app:/mi-cuenta), la tarjeta «Uso y límites» muestra una barra por Productos (SKUs), Usuarios, Bodegas, Pronósticos guardados y Llaves de API. Se pone ámbar desde el 80 % y roja al llegar al tope. El tamaño de archivo y las llamadas de API por día no tienen barra: se comprueban al subir el archivo y en cada llamada.' },

        { t: 'h2', id: 'at-the-limit', text: 'Qué pasa al llegar a un techo' },
        { t: 'p', text: 'La acción que lo pasaría no se hace — por ejemplo, crear un usuario o una bodega de más — y se abre el cuadro «Llegaste al límite de tu plan», que dice cuánto llevas de cuánto. Lo que ya tienes no se toca: nada se borra ni se apaga por estar en el techo.' },
        { t: 'p', text: 'Si el aviso llega como mensaje, dice cuánto llevas de cuánto y te pide escribirnos para ampliarlo.' },
        { t: 'p', text: 'Usar la API o el MCP cuando tu cuenta no los tiene habilitados tampoco se hace, y las alertas por WhatsApp no salen: la API responde con un error, y en la pantalla aparece una tarjeta de función no disponible con el botón «Escríbenos para activarlo».' },

        { t: 'h2', id: 'more-room', text: 'Pedir más espacio' },
        { t: 'p', text: 'Si tu instalación tiene pagos en línea, un administrador pasa a Pro o a Max desde [Mi cuenta → Plan y pago](/docs/tutorial-administracion/mi-cuenta#plan-and-payment) en un par de minutos. Si no, o si necesitas algo a tu medida, hablas con nosotros:' },
        { t: 'steps', items: [
          'Pulsa «Necesito más espacio» en Mi cuenta, o espera a que el cuadro se abra solo al llegar a un techo.',
          'Escríbenos por WhatsApp o por correo, o deja tu solicitud en el formulario del mismo cuadro («Enviar solicitud»).',
          'Cuéntanos cuántos productos, bodegas y personas manejas: con eso te ampliamos los límites.',
        ] },
        { t: 'p', text: 'Los botones de WhatsApp y correo solo aparecen si la instalación tiene configurado su contacto comercial; el formulario está siempre.' },

        { t: 'h2', id: 'trial', text: 'Cuentas de prueba' },
        { t: 'note', tone: 'info', title: 'Una cuenta de prueba tiene sus propios techos', text: 'La cuenta de prueba de 24 horas que se crea desde la página principal trae el producto con muy poco espacio: 30 productos, 5 usuarios, 2 bodegas (para que puedas probar traslados), 2 pronósticos guardados, archivos de hasta 100 MB, un entrenamiento al día y hasta dos trabajos a la vez. Incluye la API y el MCP con poco margen (1 llave y 200 llamadas al día), pero no las alertas por WhatsApp. Ver [Crear tu cuenta](/docs/primeros-pasos/crear-tu-cuenta).' },
      ],
    },
  },

  en: {

    'administracion/limites-del-plan': {
      title: 'Plans and limits',
      nav: 'Plans and limits',
      description:
        'What each plan includes (Free, Pro, Max and Corporate), what happens at a ceiling, how to see how much room is left and how to move to a bigger plan.',
      blocks: [
        { t: 'p', text: 'Every plan has the same product: the screens, the forecasting, the signal, purchase orders and the assistant are identical. What changes from one plan to the next is how much fits, plus three features that start on Pro: the API (`sk_live_` keys), MCP access and WhatsApp alerts.' },

        { t: 'h2', id: 'plans', text: 'The plans' },
        { t: 'table', head: ['', 'Free', 'Pro', 'Max', 'Corporate'], rows: [
          ['Price', '$0', '$59 a month', '$199 a month', 'From $890 a month, annual contract'],
          ['Products (SKUs)', '100', '1,000', '10,000', 'Agreed in the quote'],
          ['Users', '2', '5', '20', 'Agreed in the quote'],
          ['Warehouses', '1', '3', '10', 'Agreed in the quote'],
          ['Saved forecasts', '3', '20', '100', 'Agreed in the quote'],
          ['Trainings a day', '1', '10', '40', 'Agreed in the quote'],
          ['API: keys', 'Not included', '3', '10', 'Agreed in the quote'],
          ['API: calls a day per key', 'Not included', '2,000', '20,000', 'No daily ceiling'],
          ['MCP server and WhatsApp alerts', 'Not included', 'Included', 'Included', 'Included'],
          ['File size', '25 MB', '100 MB', '500 MB', '2,000 MB'],
          ['Voice mode: AI answers per day', '50', '300', '1,000', 'No daily cap'],
          ['Voice mode: audio transcribed on the server per day', '15 min', '60 min', '180 min', 'No daily cap'],
        ] },
        { t: 'p', text: 'Pro and Max are bought from [My account → Plan and payment](/docs/tutorial-administracion/mi-cuenta#plan-and-payment) when the installation has online payments; otherwise write to us and we turn it on. Corporate is always quoted in a conversation.' },

        { t: 'h2', id: 'see-usage', text: 'See how much room is left' },
        { t: 'p', text: 'In [My account](app:/mi-cuenta), the "Usage and limits" card shows one bar each for Products (SKUs), Users, Warehouses, Saved forecasts and API keys. A bar turns amber from 80% and red at the ceiling. File size and daily API calls have no bar: they are checked when you upload a file and on every call.' },

        { t: 'h2', id: 'at-the-limit', text: 'What happens at a ceiling' },
        { t: 'p', text: 'The action that would cross it does not happen — creating one user or warehouse too many, for example — and the "You reached your plan limit" dialog opens, saying how much you have used of how much. What you already have is untouched: nothing is deleted or switched off for being at the ceiling.' },
        { t: 'p', text: 'When the notice arrives as a message, it says how much you have used of how much and asks you to write to us to raise it.' },
        { t: 'p', text: 'Using the API or MCP when your account does not have them enabled does not work either, and WhatsApp alerts do not go out: the API answers with an error, and on screen you see a feature-unavailable card with the "Write to us to turn it on" button.' },

        { t: 'h2', id: 'more-room', text: 'Ask for more room' },
        { t: 'p', text: 'If your installation has online payments, an administrator moves to Pro or Max from [My account → Plan and payment](/docs/tutorial-administracion/mi-cuenta#plan-and-payment) in a couple of minutes. If not, or if you need something tailored, you talk to us:' },
        { t: 'steps', items: [
          'Press "I need more room" in My account, or wait for the dialog to open by itself at a ceiling.',
          'Message us on WhatsApp or by email, or leave your request in the form in the same dialog ("Send request").',
          'Tell us how many products, warehouses and people you handle: that is what we need to raise your limits.',
        ] },
        { t: 'p', text: 'The WhatsApp and email buttons only appear if the installation has its commercial contact configured; the form is always there.' },

        { t: 'h2', id: 'trial', text: 'Trial accounts' },
        { t: 'note', tone: 'info', title: 'A trial account has its own ceilings', text: 'The 24-hour trial account created from the home page has the product with very little room: 30 products, 5 users, 2 warehouses (so you can try transfers), 2 saved forecasts, files up to 100 MB, one training a day and up to two jobs at a time. It includes the API and MCP with little room (1 key and 200 calls a day), but not WhatsApp alerts. See [Create your account](/docs/primeros-pasos/crear-tu-cuenta).' },
      ],
    },
  },
}
