import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Aprobaciones, presupuestos y control",
  summary: "Quién autoriza una compra, cuánto se puede gastar y dónde queda registrado.",
  lesson: [
    "Sin reglas, las órdenes se envían como siempre. Un administrador enciende el control en **Aprobación de órdenes**: marca **Quién puede aprobar** y agrega una regla, por ejemplo «órdenes de 5.000 o más».",
    "Una orden que cumple una regla no sale hacia el proveedor hasta que alguien autorizado la aprueba. Quien la pidió pulsa **Pedir aprobación**; quien aprueba la decide en **Pedidos**, recuadro **Órdenes por aprobar**.",
    "Quien pide una orden no la aprueba, salvo por debajo del **Límite de autoaprobación** de la regla. Rechazar exige escribir el motivo.",
    "Una línea sin precio se valora con el costo guardado del producto. Si tampoco hay costo, el valor es desconocido y la orden necesita aprobación si hay alguna regla que le corresponda, sin importar el monto.",
    "El **Presupuesto de compras** pone un tope a lo que se pide en un periodo. Si es simple, el exceso se avisa y se registra. Si tiene **Tope duro**, el pedido se rechaza salvo que un administrador lo autorice con un motivo.",
    "Pedir aprobación, aprobar, rechazar, pasarse de un presupuesto y autorizar un exceso quedan en **Qué ha pasado** con nombre, fecha y motivo.",
  ],
  guides: [
    { label: "Aprobaciones de órdenes", href: "/docs/tutorial-compras/aprobaciones" },
    { label: "Aprobar por enlace", href: "/docs/tutorial-acceso-y-portales/aprobar-por-enlace" },
    { label: "Panel de compras", href: "/docs/tutorial-compras/panel-de-compras" },
    { label: "Qué ha pasado", href: "/docs/tutorial-administracion/actividad" },
  ],
  questions: [
    {
      q: "Tu empresa no ha creado ninguna regla de aprobación. ¿Qué pasa con una orden de 80.000?",
      options: ["Se envía como siempre: ninguna orden necesita aprobación", "Espera a que la apruebe el dueño", "Se rechaza por ser muy grande", "Se divide en varias órdenes"],
      why: "El control es opcional. Mientras no haya reglas ni cadenas activas, todo funciona como antes de existir.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "¿Quién puede crear una regla de aprobación?",
      options: ["Un administrador con acceso a todas las bodegas", "Cualquier analista", "El proveedor, desde su portal", "Quien pidió la orden"],
      why: "Las reglas gobiernan las órdenes de toda la empresa. Un administrador limitado a algunas bodegas no puede cambiarlas.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "¿A quién puedes marcar en «Quién puede aprobar»?",
      options: ["A administradores y analistas activos", "A cualquier usuario, incluido Solo lectura", "Solo al dueño de la cuenta", "A los proveedores de confianza"],
      why: "Aprobar una compra es una acción, y Solo lectura no puede actuar. Si alguien deja de estar activo o pasa a Solo lectura, deja de contar como aprobador.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "La regla dice «Órdenes de 5.000 o más». Generas una de exactamente 5.000. ¿Necesita aprobación?",
      options: ["Sí: la regla incluye ese valor", "No: tiene que superarlo", "Solo si el proveedor es nuevo", "Solo si tiene más de 10 productos"],
      why: "«O más» incluye el monto exacto. Si quieres que 5.000 pase, pon la regla un poco más arriba.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Un aprobador quiere rechazar una orden. ¿Qué tiene que hacer además de pulsar Rechazar?",
      options: ["Escribir el motivo", "Llamar al proveedor", "Borrar la orden", "Pedir permiso a otro aprobador"],
      why: "El motivo es obligatorio (al menos 3 letras) y le llega por correo a quien pidió la orden, para que sepa qué corregir.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Eres aprobador y te llegó un correo de una orden pendiente. ¿En qué pantalla la decides?",
      options: ["En Pedidos, recuadro Órdenes por aprobar", "En Aprobación de órdenes, dentro de Configuración", "En Mi cuenta", "En Proveedores"],
      why: "La pantalla de Configuración es para poner las reglas. Las decisiones se toman en Pedidos, junto a la orden.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Tu pedido supera por 300 un presupuesto sin tope duro. ¿Qué pasa?",
      options: ["Puedes pedirlo igual y el exceso queda registrado", "Se rechaza siempre", "Se recorta hasta que quepa", "Se envía a aprobación del proveedor"],
      why: "Un presupuesto simple avisa. El carrito lo dice antes de generar, y el exceso queda en la actividad con quién lo hizo.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "El presupuesto del mes tiene Tope duro y tu pedido lo supera. Eres analista. ¿Qué haces?",
      options: ["Recortas el pedido o le pides a un administrador que lo autorice con un motivo", "Escribes tú el motivo y lo envías", "Lo generas dos veces", "Esperas: el tope se levanta solo en una hora"],
      why: "Solo un administrador puede superar un tope duro, y tiene que escribir por qué. Queda registrado como una autorización.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
