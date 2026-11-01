// Help center — the plan limits page. The section's screen pages (users, my
// account, automation, installation) were merged into tutorial-admin.ts on
// 2026-10-31, so each screen is explained once. Verified against
// components/limits/ and backend/entitlements/plans.py.
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

export const ADMIN: DocSectionContent<DocPageIdOf<'administracion'>> = {
  es: {

    'administracion/limites-del-plan': {
      title: 'Límites de uso',
      nav: 'Límites de uso',
      description:
        'Qué pasa cuando una cuenta llega a un tope de uso, cómo ver cuánto te queda y cómo pedir más espacio.',
      blocks: [
        { t: 'p', text: 'Una cuenta puede tener topes de uso: productos (SKUs), usuarios, bodegas, pronósticos guardados, llaves de API y tamaño de archivo. Las pantallas, el pronóstico y el asistente son los mismos; los topes solo cambian cuánto cabe. La API (llaves `sk_live_`), el acceso por MCP y el bot de WhatsApp vienen con el código fuente.' },

        { t: 'h2', id: 'see-usage', text: 'Ver cuánto te queda' },
        { t: 'p', text: 'En [Mi cuenta](app:/mi-cuenta), la tarjeta «Uso y límites» muestra una barra por Productos (SKUs), Usuarios, Bodegas, Pronósticos guardados y Llaves de API. Se pone ámbar desde el 80 % y roja al llegar al tope. El tamaño de archivo y las llamadas de API por día no tienen barra: se comprueban al subir el archivo y en cada llamada.' },

        { t: 'h2', id: 'at-the-limit', text: 'Qué pasa al llegar a un techo' },
        { t: 'p', text: 'La acción que lo pasaría no se hace — por ejemplo, crear un usuario o una bodega de más — y se abre el cuadro «Llegaste al límite de tu plan», que dice cuánto llevas de cuánto. Lo que ya tienes no se toca: nada se borra ni se apaga por estar en el techo.' },
        { t: 'p', text: 'Si el aviso llega como mensaje, dice cuánto llevas de cuánto y te pide escribirnos para ampliarlo.' },
        { t: 'p', text: 'Usar la API, el MCP o el bot de WhatsApp cuando tu cuenta no los tiene habilitados tampoco se hace: la API responde con un error, y en la pantalla aparece una tarjeta de función no disponible con el botón «Escríbenos para activarlo».' },

        { t: 'h2', id: 'more-room', text: 'Pedir más espacio' },
        { t: 'p', text: 'Para ampliar los límites, hablas con nosotros:' },
        { t: 'steps', items: [
          'Pulsa «Necesito más espacio» en Mi cuenta, o espera a que el cuadro se abra solo al llegar a un techo.',
          'Escríbenos por WhatsApp o por correo, o deja tu solicitud en el formulario del mismo cuadro («Enviar solicitud»).',
          'Cuéntanos cuántos productos, bodegas y personas manejas: con eso te ampliamos los límites.',
        ] },
        { t: 'p', text: 'Los botones de WhatsApp y correo solo aparecen si la instalación tiene configurado su contacto comercial; el formulario está siempre.' },

        { t: 'h2', id: 'trial', text: 'Cuentas de prueba' },
        { t: 'note', tone: 'info', title: 'Una cuenta de prueba tiene sus propios techos', text: 'La cuenta de prueba de 24 horas que se crea desde la página principal trae el producto con muy poco espacio: 30 productos, 1 usuario, 2 bodegas (para que puedas probar traslados), 2 pronósticos guardados, archivos de hasta 5 MB y un entrenamiento a la vez. No incluye la API, el MCP ni el bot de WhatsApp. Ver [Crear tu cuenta](/docs/primeros-pasos/crear-tu-cuenta).' },
      ],
    },
  },

  en: {

    'administracion/limites-del-plan': {
      title: 'Usage limits',
      nav: 'Usage limits',
      description:
        'What happens when an account reaches a usage ceiling, how to see how much room is left and how to ask for more.',
      blocks: [
        { t: 'p', text: 'An account can have usage ceilings: products (SKUs), users, warehouses, saved forecasts, API keys and file size. The screens, the forecasting and the assistant are the same; the ceilings only change how much fits. The API (`sk_live_` keys), MCP access and the WhatsApp bot ship with the source code.' },

        { t: 'h2', id: 'see-usage', text: 'See how much room is left' },
        { t: 'p', text: 'In [My account](app:/mi-cuenta), the "Usage and limits" card shows one bar each for Products (SKUs), Users, Warehouses, Saved forecasts and API keys. A bar turns amber from 80% and red at the ceiling. File size and daily API calls have no bar: they are checked when you upload a file and on every call.' },

        { t: 'h2', id: 'at-the-limit', text: 'What happens at a ceiling' },
        { t: 'p', text: 'The action that would cross it does not happen — creating one user or warehouse too many, for example — and the "You reached your plan limit" dialog opens, saying how much you have used of how much. What you already have is untouched: nothing is deleted or switched off for being at the ceiling.' },
        { t: 'p', text: 'When the notice arrives as a message, it says how much you have used of how much and asks you to write to us to raise it.' },
        { t: 'p', text: 'Using the API, MCP or the WhatsApp bot when your account does not have them enabled does not work either: the API answers with an error, and on screen you see a feature-unavailable card with the "Write to us to turn it on" button.' },

        { t: 'h2', id: 'more-room', text: 'Ask for more room' },
        { t: 'p', text: 'To raise the limits, you talk to us:' },
        { t: 'steps', items: [
          'Press "I need more room" in My account, or wait for the dialog to open by itself at a ceiling.',
          'Message us on WhatsApp or by email, or leave your request in the form in the same dialog ("Send request").',
          'Tell us how many products, warehouses and people you handle: that is what we need to raise your limits.',
        ] },
        { t: 'p', text: 'The WhatsApp and email buttons only appear if the installation has its commercial contact configured; the form is always there.' },

        { t: 'h2', id: 'trial', text: 'Trial accounts' },
        { t: 'note', tone: 'info', title: 'A trial account has its own ceilings', text: 'The 24-hour trial account created from the home page has the product with very little room: 30 products, 1 user, 2 warehouses (so you can try transfers), 2 saved forecasts, files up to 5 MB and one training at a time. It does not include the API, MCP or the WhatsApp bot. See [Create your account](/docs/primeros-pasos/crear-tu-cuenta).' },
      ],
    },
  },
}
