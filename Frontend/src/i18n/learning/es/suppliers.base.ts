import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: 'Proveedores',
  summary: 'La ficha, el tiempo de entrega, los mínimos, las escalas de precio y el Scorecard.',
  lesson: [
    'En **Proveedores** registras a quién le compras. Solo el **Nombre** es obligatorio, y es la llave: escríbelo igual en tus productos, porque la comparación ignora mayúsculas pero no abreviaturas.',
    'El tiempo de entrega que se usa es el primero que exista: el aprendido de 3 o más entregas completas, el de la ficha del producto, el de la ficha del proveedor, o 15 días marcados como **estimado**.',
    '**Variabilidad (días)** agranda el colchón de seguridad y **Frecuencia de pedido (días)** hace que la cantidad alcance hasta tu próxima compra.',
    '**Mínimo por pedido** (MOQ) es un piso por producto. El **Pedido mínimo (monto)** del proveedor es por el pedido entero y lo usa el **Plan con restricciones**. Las **Escalas de precio** avisan cuándo conviene pedir más.',
    'El **Scorecard** mide lo que cada proveedor cumple: **% A tiempo**, **% Fill rate**, **Promesas cumplidas** y **Tendencia**. «(provisional)» quiere decir que sale de una sola entrega.',
    'Eliminar un proveedor lo da de baja: sus órdenes se conservan, su nombre queda reservado y se puede **Reactivar**.',
  ],
  guides: [
    { label: 'Proveedores', href: '/docs/tutorial-compras/proveedores' },
    { label: 'Scorecard', href: '/docs/tutorial-compras/scorecard' },
    { label: 'Tiempo de entrega aprendido', href: '/docs/conceptos/tiempo-de-entrega-aprendido' },
    { label: 'Portal del proveedor', href: '/docs/tutorial-acceso-y-portales/portal-del-proveedor' },
  ],
  questions: [
    {
      q: 'Vas a registrar un proveedor nuevo y solo sabes cómo se llama. ¿Puedes guardarlo?',
      options: ['Sí: el nombre es lo único obligatorio', 'No: hace falta también el correo', 'No: hace falta el tiempo de entrega', 'Sí, pero queda desactivado hasta completarlo'],
      why: 'Con el nombre alcanza. Sin correo ni WhatsApp el envío de órdenes lo omite, y la fila te lo recuerda con «Falta email o WhatsApp».',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Dejaste vacío el tiempo de entrega en la ficha, los productos tampoco lo tienen y aún no hay entregas. ¿Con cuántos días se planifica?',
      options: ['Con 15 días, marcados como estimado', 'Con 0 días', 'Con 30 días, marcados como declarado', 'Con ninguno: el producto queda sin señal'],
      why: 'StockAI supone 15 y lo dice. Como nadie lo escribió, el Scorecard no lo trata como una promesa del proveedor.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'La ficha del proveedor dice 7 días, la del producto dice 10 y el promedio de cuatro entregas completas es 12. ¿Cuál se usa?',
      options: ['12', '10', '7', 'El promedio de los tres'],
      why: 'Lo aprendido de tres o más entregas gana sobre lo escrito, en la ficha del producto y en la del proveedor.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'Subes la variabilidad de un proveedor de 1 a 5 días. ¿Qué cambia en sus productos, si todavía no hay entregas para aprender?',
      options: ['Crece el stock de seguridad, y con él el punto de reorden', 'Baja la cantidad mínima de pedido', 'El pronóstico de ventas sube', 'Nada: es solo una nota'],
      why: 'Si la entrega puede moverse más días, hace falta más colchón. Con tres entregas completas, StockAI usa la variación real en lugar de la escrita.',
      more: '/docs/conceptos/stock-de-seguridad',
    },
    {
      q: 'Un proveedor tarda 4 días y le compras cada 10. ¿Para cuántos días de venta se calcula el pedido, además del colchón?',
      options: ['14', '10', '4', '6'],
      why: 'El pedido tiene que durar hasta que llegue el siguiente: los días de entrega más los días hasta tu próxima compra. 4 + 10 = 14.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Tu proveedor no despacha pedidos de menos de 2.000. ¿Dónde lo registras para que StockAI lo tenga en cuenta?',
      options: ['En su ficha, en «Pedido mínimo (monto)»; lo usa el Plan con restricciones', 'En «Mínimo por pedido» de cada producto', 'En una escala de precio de 2.000', 'En «Notas»'],
      why: 'El mínimo por pedido del producto es en unidades de ese producto. El del proveedor es sobre el pedido entero y ajusta el Plan con restricciones del Panel.',
      more: '/docs/tutorial-compras/panel-de-compras',
    },
    {
      q: 'Hay una escala con 8 % de descuento y el Panel dice que te dejaría en sobrestock. ¿Por qué no la propone?',
      options: ['Porque con esa cantidad tendrías más días de cobertura que el límite', 'Porque el descuento es menor al 10 %', 'Porque el proveedor no tiene correo', 'Porque ya hay otra orden en camino'],
      why: 'El límite es el menor entre 90 días y tres veces el tiempo de entrega. Un precio mejor no compensa mercadería que tardarías demasiado en vender.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Eliminaste un proveedor por error y al crearlo otra vez te dice que está dado de baja. ¿Qué haces?',
      options: ['Tocas «Reactivar» en ese mismo aviso', 'Lo creas con otro nombre y pierdes su historia', 'Escribes a soporte: no se puede recuperar', 'Esperas 24 horas a que se libere el nombre'],
      why: 'Eliminar es dar de baja. El nombre queda reservado justo para poder recuperarlo, con sus órdenes y lo que StockAI aprendió de él.',
      more: '/docs/tutorial-compras/proveedores',
    },
  ],
}
