import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Asistente, avisos y conexiones",
  summary: "Preguntar con tus datos, hablarle a la app, recibir avisos y conectar otros sistemas sin perder el control.",
  lesson: [
    "El **Asistente IA** responde con los datos de tu cuenta y solo con lo que tu rol puede ver. Lee, nunca cambia nada: para hacer algo te manda a la pantalla donde se hace.",
    "Cada respuesta dice de dónde salió. **Tus datos** son cifras comprobadas; **Revisa las cifras** avisa que alguna no se pudo comprobar; **Resumen de tus datos** es una respuesta sin IA.",
    "El **modo de voz** abre pantallas y responde preguntas. Lo que cambia algo lo muestra primero («Voy a: …») y espera tu «sí». Lo que no se puede deshacer lo pulsas tú a mano.",
    "La **campana** trae lo que necesita una decisión; **Qué ha pasado** guarda todo. El aviso diario sale a las 8:00 UTC por correo, y por WhatsApp si el plan lo incluye y vinculaste tu número.",
    "Los **Reportes programados** mandan un resumen por correo cada semana o cada mes. Los **webhooks** avisan a otro sistema cuando ocurre algo en tu cuenta.",
    "Por **MCP**, Claude o ChatGPT trabajan con tu cuenta con los permisos de quien los conectó. Con acceso de lectura solo consultan; lo que no se deshace exige una confirmación.",
  ],
  guides: [
    { label: "Asistente IA", href: "/docs/tutorial-datos-y-analisis/asistente" },
    { label: "Privacidad del asistente", href: "/docs/asistente/privacidad-del-asistente" },
    { label: "Reportes programados", href: "/docs/tutorial-administracion/reportes-programados" },
    { label: "El servidor MCP", href: "/docs/api-paso-a-paso/mcp" },
  ],
  questions: [
    {
      q: "Le escribes al asistente: «envía la orden OC-000012 al proveedor». ¿Qué hace?",
      options: ["No la envía: te dice en qué pantalla se hace", "La envía y te avisa", "La envía si eres administrador", "La deja programada para mañana"],
      why: "El asistente solo lee. Un chat no puede mostrarte una confirmación ni darte un botón de deshacer, así que las acciones se hacen en su pantalla, en este caso Pedidos.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "Una respuesta del asistente trae la etiqueta «Revisa las cifras». ¿Qué significa?",
      options: ["Que alguna cifra no se pudo comprobar contra tus datos", "Que tus datos están dañados", "Que la respuesta es falsa", "Que debes pagar para ver el detalle"],
      why: "StockAI compara cada número con tus datos después de que el modelo responde. Si alguno queda sin respaldo, lo dice y lo lista; compáralo en la pantalla antes de decidir.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "En modo de voz dices «guarda el producto» y el panel muestra «Voy a: pulsar «Guardar»». ¿Qué falta?",
      options: ["Que digas «sí» para hacerlo o «no» para cancelar", "Nada: ya se guardó", "Escribir tu contraseña", "Esperar a que lo apruebe un administrador"],
      why: "Abrir pantallas y buscar se hace al instante. Lo que cambia datos se muestra y espera un sí explícito.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "¿Qué diferencia hay entre la campana y «Qué ha pasado»?",
      options: ["La campana trae lo que necesita una decisión; Qué ha pasado guarda la historia completa", "Son lo mismo con otro nombre", "La campana es solo para administradores", "Qué ha pasado solo guarda errores"],
      why: "Si la campana sonara por cada importación correcta, nadie la leería. La historia completa, también lo informativo, está en Qué ha pasado.",
      more: "/docs/tutorial-administracion/actividad",
    },
    {
      q: "¿Cada cuánto puede salir un reporte programado?",
      options: ["Cada semana o cada mes", "Cada hora", "Solo una vez al año", "Cuando el proveedor lo pida"],
      why: "Eliges el día y la hora, en la zona horaria de la empresa. En los mensuales el día llega hasta el 28, para que exista todos los meses.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "¿Qué es un webhook (aviso automático)?",
      options: ["Un mensaje que StockAI manda a una dirección de tu sistema cuando ocurre algo", "Un virus que hay que borrar", "Un reporte que se imprime", "Una copia de seguridad de tus ventas"],
      why: "Sirve para que otro programa se entere sin preguntar todo el tiempo: por ejemplo, cuando se aprueba una orden o un producto entra en Pedir YA.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "Conectaste Claude con una llave de solo lectura y le pides crear una orden. ¿Qué pasa?",
      options: ["No puede: con acceso de lectura solo consulta", "La crea igual", "La crea, pero como borrador oculto", "Le pide permiso al proveedor"],
      why: "Con una llave de solo lectura no se le muestran herramientas que escriban. Para crear o cambiar algo necesita acceso de escritura.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "Le preguntas al asistente por un producto. ¿Qué sale de StockAI hacia el proveedor de IA?",
      options: ["Tu pregunta y los datos necesarios para responderla, nunca tus archivos completos", "Toda la base de datos de la empresa", "Las contraseñas de tu equipo", "Nada: el modelo corre en tu teléfono"],
      why: "Se envía la pregunta, los últimos mensajes y una selección de datos relacionados. El pronóstico y el semáforo se calculan en StockAI y no pasan por el modelo de lenguaje.",
      more: "/docs/asistente/privacidad-del-asistente",
    },
  ],
}
