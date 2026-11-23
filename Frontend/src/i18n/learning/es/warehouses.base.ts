import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: 'Varias bodegas',
  summary: 'Crear bodegas, repartir la demanda, trasladar mercadería y limitar qué bodegas ve cada persona.',
  lesson: [
    'Con dos o más bodegas, **Inventario** muestra un selector: **Todas** (la suma, solo para leer) y una pestaña por bodega, donde se edita el stock. Se crean con **Agregar bodega**.',
    '**Reparto de demanda** dice qué parte de la venta sale de cada bodega. Sin reparto, toda la demanda va a la bodega principal; una bodega en blanco recibe cero y sale de la planificación.',
    'Antes de comprar, StockAI mira si otra bodega puede prestar sin quedarse corta: la que presta debe conservar su punto de pedido y al menos 30 días de cobertura.',
    'Una transferencia saca las unidades del origen al enviarla. Mientras viaja no cuenta en ninguna bodega, pero sí como en camino para el destino. La llegada se registra en **Pedidos → Transferencias**.',
    'Entre bodegas de entidades legales distintas, la transferencia queda **Por aprobar** y el stock no se mueve hasta que un administrador la aprueba.',
    'En **Usuarios** un administrador puede limitar a una persona a ciertas bodegas. El plan decide cuántas bodegas caben: 1 en Gratis, 3 en Pro, 10 en Max.',
  ],
  guides: [
    { label: 'Inventario: bodegas y traslados', href: '/docs/tutorial-inventario/inventario' },
    { label: 'Pedidos: la pestaña Transferencias', href: '/docs/tutorial-compras/pedidos' },
    { label: 'Usuarios: limitar bodegas', href: '/docs/tutorial-administracion/usuarios' },
    { label: 'Planes y límites', href: '/docs/administracion/limites-del-plan' },
  ],
  questions: [
    {
      q: 'Creaste una segunda bodega y no configuraste el reparto de demanda. ¿A qué bodega le asigna StockAI la venta?',
      options: ['Toda a la bodega principal', 'Mitad y mitad', 'A la que tenga más stock', 'A ninguna, hasta que entrenes de nuevo'],
      why: 'Sin porcentajes, toda la demanda va a la principal. La pantalla lo avisa y el reparto se define en el menú Configurar bodegas.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Tu empresa abre una segunda bodega. ¿Dónde la creas?',
      options: ['En Inventario, con Agregar bodega', 'En Proveedores, como un proveedor más', 'En Mi cuenta', 'Escribiendo a soporte'],
      why: 'Con una sola bodega verás el enlace Agregar bodega en Inventario. Desde la segunda aparece el selector y el menú Configurar bodegas.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Estás en el plan Gratis con una bodega e intentas crear otra. ¿Qué pasa?',
      options: [
        'La bodega no se crea y se abre el aviso de límite del plan; lo que ya tienes sigue igual',
        'Se crea, pero sin poder cargarle stock',
        'Se crea y se borra la anterior',
        'La cuenta se bloquea hasta pagar',
      ],
      why: 'El plan Gratis admite 1 bodega, Pro 3 y Max 10. Al llegar al tope se detiene la acción y nada se borra.',
      more: '/docs/administracion/limites-del-plan',
    },
    {
      q: 'En la pestaña Norte un producto dice Sin datos, con la nota de que nunca se registró su stock ahí. ¿Qué significa?',
      options: [
        'No se sabe cuánto hay en Norte: falta cargarlo, y no se toma como cero',
        'Que en Norte hay cero unidades',
        'Que el producto está descontinuado',
        'Que Norte no tiene proveedor',
      ],
      why: 'Cuando todo el stock está registrado en una sola bodega, un producto sin registro en las otras no se supone en cero. Carga su stock en esa bodega y tendrá señal.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Enviaste 50 unidades de Central a Norte y todavía no llegan. ¿Dónde cuentan?',
      options: [
        'En ninguna bodega como stock; cuentan como en camino para Norte',
        'En las dos a la vez',
        'Siguen en Central hasta que lleguen',
        'Ya están en el stock de Norte',
      ],
      why: 'El origen las pierde al enviar y el destino las gana al registrar la llegada. Mientras tanto se descuentan de lo que Norte pediría.',
      more: '/docs/conceptos/en-camino',
    },
    {
      q: 'De un traslado de 40 llegaron 33 y las otras 7 se perdieron en el viaje. ¿Cómo lo registras?',
      options: [
        'Registrar cantidades con 33 y luego Cerrar con faltante',
        'Llegó todo, y después editar el stock a mano',
        'Cancelar la transferencia y crear otra de 33',
        'Dejarla Parcial para siempre',
      ],
      why: 'Las llegadas parciales se suman. Cerrar con faltante registra las 7 como merma (pérdida en transferencia) sin cambiar el stock, porque ya habían salido del origen.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Dos bodegas pertenecen a razones sociales distintas y las configuraste así. Un analista crea un traslado entre ellas. ¿Qué pasa con el stock?',
      options: [
        'No se mueve: la transferencia queda Por aprobar hasta que un administrador decida',
        'Sale del origen de inmediato',
        'Entra al destino sin pasar por el origen',
        'Se reparte por mitades entre las dos',
      ],
      why: 'Solo cuando las dos bodegas tienen entidad legal y son distintas hace falta aprobación. Al aprobar se vuelve a comprobar que el stock alcance.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Una persona está limitada a la bodega Norte. ¿Qué puede hacer con una transferencia que va de Norte a Sur?',
      options: [
        'Verla y enviarla, pero no registrar su llegada en Sur',
        'Registrar la llegada en Sur, pero no enviarla',
        'Todo, porque la transferencia toca su bodega',
        'Nada: ni siquiera la ve',
      ],
      why: 'Una transferencia se ve desde cualquiera de sus extremos. Enviar afecta al origen y recibir al destino, y cada acción pide tener esa bodega.',
      more: '/docs/tutorial-administracion/usuarios',
    },
  ],
}
