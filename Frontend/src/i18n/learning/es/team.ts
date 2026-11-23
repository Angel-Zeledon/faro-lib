import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Elegir el rol correcto para cada persona y explicar qué puede y qué no puede hacer.",
    "Invitar a alguien, reenviarle la invitación y saber por qué sigue en Pendiente.",
    "Limitar a una persona a ciertas bodegas o a ciertos permisos sin darle la contraseña de otro.",
    "Dar de baja a quien deja la empresa sin dejar puertas abiertas: usuario, llaves y aplicaciones conectadas.",
    "Encontrar quién hizo un cambio, proteger las cuentas con verificación en dos pasos y saber cómo se piden los datos de la empresa.",
  ],
  sections: [
    {
      title: "Los tres roles, con exactitud",
      body: [
        "**Solo lectura** ve todas las pantallas, usa el asistente y escribe mensajes al equipo. No cambia nada: no aprueba compras, no recibe mercadería, no sube archivos.",
        "**Analista** hace el trabajo diario: sube ventas, entrena pronósticos, edita inventario, proveedores y reglas del semáforo, y genera, envía, recibe, marca como pagadas y cancela órdenes. No administra personas ni la configuración de la empresa.",
        "**Administrador** hace todo lo anterior y además maneja personas, la aprobación de órdenes, la moneda, la zona horaria y cada cuánto se calculan las compras, la automatización y el modelo de IA de la empresa.",
      ],
      tip: "Empieza por el rol más bajo que le permita trabajar. Subir un rol toma segundos; deshacer un cambio hecho por error en 200 productos, no.",
    },
    {
      title: "Invitar a una persona",
      body: [
        "Se invita desde **Configuración**, sección **Equipo**, pantalla **Usuarios**. Solo la ve un administrador, y su propio correo tiene que estar verificado porque StockAI va a escribirle a otra persona en nombre de tu empresa.",
        "La persona queda en **Pendiente** hasta que abre el enlace de su correo y activa su cuenta. El enlace sirve 30 horas. Si venció o no llegó, el sobre de su fila (**Reenviar correo de verificación**) manda uno nuevo.",
      ],
      steps: [
        "Pulsa **Crear usuario**.",
        "Escribe el **Nombre completo (opcional)** y el **Correo electrónico** de esa persona. No uses un correo compartido.",
        "Elige el **Rol**. Viene marcado Analista; cámbialo si corresponde.",
        "Pulsa **Crear usuario** y lee el aviso: dice si la invitación salió o si no se pudo enviar.",
        "Si dice que no se pudo enviar, la cuenta queda pendiente. Cuando el correo funcione, reenvía la invitación con el sobre.",
      ],
      warn: "Un correo solo puede pertenecer a una cuenta de StockAI. Si la persona ya creó una empresa de prueba con ese correo, la invitación se rechaza.",
    },
    {
      title: "Estados: quién puede entrar hoy",
      body: [
        "**Activo** entra. **Pendiente** todavía no confirmó su correo. **Inactivo** y **Suspendido** no entran: el corte es inmediato, incluso si tenía la app abierta. Los dos se revierten volviendo a **Activo** y conservan su nombre en todo lo que hizo.",
        "Nadie puede cambiar su propio estado ni eliminarse. Y StockAI no deja quitar, degradar, desactivar ni cambiarle el correo al último administrador activo con acceso a todas las bodegas, para que la empresa no se quede sin quien la administre.",
        "Cambiar el correo de alguien lo devuelve a **Pendiente**: tiene que verificar la dirección nueva antes de volver a entrar.",
      ],
    },
    {
      title: "Bodegas: limitar dónde, no qué",
      body: [
        "Si la empresa tiene dos o más bodegas, debajo del correo de cada persona aparece **Bodegas**. Ahí decides qué bodegas ve y cambia. El rol sigue igual: un analista limitado a la bodega Norte es analista en Norte y nada fuera de ella.",
        "Quien está limitado ve solo los números de sus bodegas. Lo que es de toda la empresa, como la auditoría, los reportes programados o el resumen mensual, no se le muestra ni se le envía. El aviso diario sí le llega, calculado solo con sus bodegas.",
        "Un administrador limitado a algunas bodegas no puede ampliar el acceso de nadie ni cambiar las reglas de aprobación, y quien él invite nace con sus mismas bodegas.",
      ],
      warn: "Ninguna bodega marcada significa ninguna, no todas. La persona entra y no ve stock.",
    },
    {
      title: "Roles personalizados",
      body: [
        "Un **rol personalizado** es una lista de permisos con nombre que se pone encima del rol de la persona. Sirve para que alguien pueda menos de lo que su rol permite: por ejemplo, un analista que trabaja con inventario pero no aprueba compras.",
        "Los permisos se marcan uno por uno: ver y gestionar inventario, aprobar compras, exportar datos, gestionar integraciones, ver la auditoría y otros. Si marcas solo algunos, la persona pierde los demás en su siguiente clic.",
        "Siempre debe quedar al menos un administrador activo sin rol personalizado, nadie cambia su propio rol personalizado, y un rol que alguien tiene asignado no se puede eliminar hasta reasignar a esas personas.",
      ],
      steps: [
        "Al pie de **Usuarios**, abre **Roles personalizados** y pulsa **Nuevo rol**.",
        "Escribe **Nombre** y **Descripción**, y marca los **Permisos** que sí va a tener.",
        "Pulsa **Guardar rol**.",
        "En la fila de la persona, elige el rol en el selector. **Sin rol personalizado** vuelve a dejarle solo su rol.",
      ],
      warn: "Un rol personalizado limita a la persona, no a las llaves de API. Una llave conserva su permiso de lectura o de lectura y escritura.",
    },
    {
      title: "Proteger las cuentas",
      body: [
        "La **Verificación en dos pasos** pide, además de la contraseña, un código de 6 dígitos que da una app del teléfono. Cada persona la activa en **Mi cuenta**, tarjeta Seguridad, y guarda sus códigos de recuperación: cada uno sirve una sola vez si pierde el teléfono.",
        "Un administrador puede **Exigirla a toda la organización**, pero primero tiene que tenerla activa él. Al exigirla, quien no la tenía cierra sesión y la configura al volver a entrar. Se aplica a quien entra con contraseña; quien entra con Google, Microsoft o el proveedor de la empresa sigue las reglas de ese proveedor.",
        "En **Sesiones y contraseñas** un administrador pone, si quiere, duración máxima de la sesión, cierre por inactividad, largo y vigencia de la contraseña, sesiones a la vez y bloqueo por intentos fallidos. Vacío significa sin límite. En **IP permitidas** se puede aceptar solo la dirección de red de la oficina.",
      ],
      tip: "Antes de activar IP permitidas, mira tu dirección actual en esa misma tarjeta. El servidor rechaza un cambio que te dejaría fuera a ti.",
    },
    {
      title: "Llaves de API y límites del plan",
      body: [
        "Una **llave de API** es una contraseña para otro sistema (tu programa de ventas, un script). Se crean en **Automatización**, pestaña **API Keys**, en los planes con API: Pro, Max y Corporativo. **Solo leer** actúa como un usuario de Solo lectura; **Leer y escribir**, como un analista. Ninguna llave puede ser administrador, y ninguna llega a usuarios, llaves ni borrado de la cuenta.",
        "La llave se ve una sola vez, al crearla. No pertenece a quien la creó: sigue funcionando aunque esa persona quede inactiva, hasta que alguien pulse **Revocar**.",
        "Los límites del plan están en **Mi cuenta**, tarjeta **Uso y límites**: usuarios, productos, bodegas, pronósticos guardados, entrenamientos y llaves. Al llegar a uno se detiene solo esa acción. Cuentan todos los usuarios creados, también los inactivos y los pendientes.",
      ],
    },
    {
      title: "Quién hizo qué, y los datos de la empresa",
      body: [
        "**Qué ha pasado** tiene dos pestañas. **Actividad** cuenta lo que ocurrió y la lee cualquier rol. **Auditoría** dice quién cambió qué, con el valor de antes y el de después, y solo la ve un administrador con acceso a todas las bodegas. Se filtra por tipo de objeto, acción, persona, resultado y fechas, y se baja con **Exportar CSV**.",
        "Descargar todos los datos de la empresa o borrar la empresa entera no tiene un botón en la app: lo hace un administrador de la cuenta por la API, o lo hacemos nosotros si nos escribes desde el correo de tu cuenta. Las contraseñas y las llaves nunca van en esa copia.",
        "Borrar la empresa pide escribir una confirmación, no se puede deshacer y se rechaza mientras haya una suscripción que se renueva: primero se cancela.",
      ],
      warn: "Eliminar un usuario y borrar la empresa son cosas distintas. La papelera de una fila solo quita a esa persona.",
    },
  ],
  examples: [
    {
      title: "¿Cabe una persona más?",
      situation: "Una cosmética tiene el plan Pro, que admite 5 usuarios. Quiere invitar a una compradora nueva.",
      table: {
        head: ["Persona", "Rol", "Estado", "¿Ocupa un puesto?"],
        rows: [
          ["Dueña", "Administrador", "Activo", "Sí"],
          ["Comprador", "Analista", "Activo", "Sí"],
          ["Bodeguera", "Analista", "Activo", "Sí"],
          ["Vendedor", "Solo lectura", "Pendiente", "Sí"],
          ["Asistente que se fue", "Analista", "Inactivo", "Sí"],
        ],
      },
      steps: [
        "Se cuentan todos los usuarios creados: 3 activos + 1 pendiente + 1 inactivo = 5.",
        "El tope del plan Pro es 5. Quedan 5 − 5 = 0 puestos.",
        "Al pulsar **Crear usuario** se abre **Llegaste al límite de tu plan** y no se crea nada.",
        "Salidas: eliminar a la asistente que ya no vuelve (5 − 1 = 4, queda 1 puesto) o pedir más espacio.",
      ],
      result: "Un usuario inactivo sigue ocupando un puesto. Si la persona no va a volver y necesitas el lugar, se elimina; si puede volver, conviene ampliar el plan.",
    },
    {
      title: "Qué ve cada uno con bodegas limitadas",
      situation: "Una farmacia tiene tres bodegas. Del jarabe infantil hay 300 unidades en Central, 120 en Norte y 80 en Sur.",
      table: {
        head: ["Persona", "Bodegas marcadas", "Unidades que ve"],
        rows: [
          ["Gerente de compras", "Todas", "500"],
          ["Encargada regional", "Norte y Sur", "200"],
          ["Regente de Norte", "Norte", "120"],
          ["Cuenta mal configurada", "Ninguna", "No ve ninguna bodega"],
        ],
      },
      steps: [
        "Todas: 300 + 120 + 80 = 500.",
        "Norte y Sur: 120 + 80 = 200.",
        "Solo Norte: 120.",
        "Sin ninguna marcada no hay bodegas que sumar: la pantalla no muestra stock.",
      ],
      result: "El mismo producto da números distintos y todos son correctos. Si alguien dice que le falta stock, mira primero qué bodegas tiene marcadas.",
    },
    {
      title: "Cuántas llamadas hace una integración",
      situation: "En el plan Pro cada llave puede hacer 120 llamadas por minuto y 2.000 por día. La ferretería quiere saber si le alcanza.",
      table: {
        head: ["Uso", "Cuenta", "Llamadas al día", "¿Entra en 2.000?"],
        rows: [
          ["Consultar cada minuto de 8:00 a 18:00", "10 horas × 60", "600", "Sí"],
          ["Envío nocturno del archivo, en partes", "400 llamadas", "400", "Sí"],
          ["Las dos cosas con la misma llave", "600 + 400", "1.000", "Sí"],
          ["Consultar cada 30 segundos todo el día", "2 × 60 × 24", "2.880", "No"],
        ],
      },
      steps: [
        "Consulta diurna: 10 × 60 = 600 llamadas.",
        "Con el envío nocturno: 600 + 400 = 1.000, la mitad del tope.",
        "Cada 30 segundos todo el día: 2 por minuto × 60 minutos × 24 horas = 2.880.",
        "2.880 − 2.000 = 880 llamadas se rechazarían cada día.",
      ],
      result: "Con consultar cada minuto en horario de trabajo sobra. Consultar más seguido no trae datos más nuevos si el archivo se carga de noche.",
    },
    {
      title: "Una política de sesiones, reloj en mano",
      situation: "El administrador fija en Sesiones y contraseñas: duración máxima 10 horas, cierre por inactividad 60 minutos, 5 intentos fallidos y 30 minutos de bloqueo. La compradora entra a las 7:30.",
      steps: [
        "Duración máxima: 7:30 + 10 horas = 17:30. A esa hora tiene que volver a entrar, aunque esté trabajando.",
        "Inactividad: su último clic fue a las 12:05, así que la sesión se cierra a las 13:05 (12:05 + 60 minutos).",
        "Al volver escribe mal la contraseña 5 veces seguidas y a las 13:20 la cuenta se bloquea hasta las 13:50.",
        "A las 13:30 escribe la correcta y tampoco entra. Puede esperar a las 13:50, restablecer su contraseña o pedirle a un administrador que pulse **Desbloquear**.",
      ],
      result: "Los tres relojes corren por separado. El bloqueo no se salta con la contraseña correcta: se espera, se restablece o lo levanta un administrador.",
    },
  ],
  cases: [
    {
      title: "Dejar de compartir una sola cuenta",
      business: "Ferretería, 1 bodega, plan gratis",
      situation: "El dueño y el comprador entran con el mismo correo. Alguien bajó el stock de 40 productos y nadie sabe quién fue. La bodeguera también quiere consultar.",
      steps: [
        "El dueño abre **Mi cuenta** y ve en **Uso y límites** que su plan gratis admite 2 usuarios y hay 1.",
        "En **Usuarios** pulsa **Crear usuario** y da de alta al comprador con su propio correo y rol **Analista**.",
        "Cambia la contraseña que compartían desde **Mi cuenta**, tarjeta Seguridad.",
        "Para sumar a la bodeguera, pulsa **Necesito más espacio** en **Uso y límites**.",
        "La próxima vez que aparece un cambio raro, abre **Qué ha pasado**, pestaña **Auditoría**, y filtra por **Persona**.",
      ],
      outcome: "Cada cambio queda con nombre. La bodeguera espera a ampliar el plan en vez de usar la cuenta de otro.",
    },
    {
      title: "Una cadena con un encargado por sucursal",
      business: "Farmacia, 3 sucursales, plan Max",
      situation: "Cada regente debe recibir y contar solo en su sucursal. Uno recibió por error la mercadería de otra.",
      steps: [
        "El administrador abre **Usuarios** y, bajo el correo de cada regente, pulsa **Bodegas: Todas**.",
        "Desmarca **Todas las bodegas**, marca la sucursal que le toca y pulsa **Guardar cambios**.",
        "La gerente de compras queda con todas.",
        "Un regente pregunta por qué no le llega el reporte semanal: es de toda la empresa y una persona con bodegas limitadas no lo recibe.",
      ],
      outcome: "Cada regente ve y mueve solo lo suyo, y su aviso diario trae solo su sucursal. El reporte semanal lo recibe la gerente.",
    },
    {
      title: "El comprador se va a la competencia",
      business: "Mayorista de abarrotes, plan Pro",
      situation: "El comprador renuncia el viernes. Armó la conexión con el programa de ventas, aprobaba órdenes y tenía StockAI conectado a Claude.",
      steps: [
        "En **Aprobación de órdenes**, el administrador marca a otra persona en **Quién puede aprobar** antes de quitarlo.",
        "En **Usuarios**, flecha **Cambiar estado**, lo pone en **Inactivo**.",
        "En **Automatización**, pestaña **API Keys**, crea una llave nueva para el programa de ventas, la cambia allá y pulsa **Revocar** en la vieja.",
        "En **Aplicaciones conectadas**, pulsa **Desconectar** en la que él aprobó.",
        "En la pestaña **Avisos automáticos**, pulsa **Rotar clave** en el webhook que él configuró y actualiza el sistema que lo recibe.",
        "Revisa la **Auditoría** de sus últimos días.",
      ],
      outcome: "No queda ninguna puerta abierta: ni su usuario, ni la llave que conocía, ni su aplicación. El programa de ventas siguió funcionando con la llave nueva.",
    },
    {
      title: "Un analista que no debe exportar",
      business: "Cosmética, distribuidora de 2 marcas",
      situation: "Una de las marcas pide que el personal temporal no pueda descargar reportes ni cambiar integraciones.",
      steps: [
        "El administrador abre **Roles personalizados** y pulsa **Nuevo rol**: nombre Temporal.",
        "Marca ver pronósticos, ver inventario y gestionar inventario. Deja sin marcar exportar datos, aprobar compras y gestionar integraciones.",
        "Pulsa **Guardar rol** y elige Temporal en la fila de las tres personas temporales, que son analistas.",
        "Una de ellas intenta descargar el reporte en PDF y la app le dice que su rol personalizado no incluye ese permiso.",
      ],
      outcome: "Siguen recibiendo y contando mercadería, pero no se llevan archivos ni tocan conexiones. Cuando termina la temporada, pasan a Inactivo.",
    },
    {
      title: "Teléfono perdido un lunes a las siete",
      business: "Veterinaria con distribución, 6 personas, plan Max",
      situation: "La empresa exige la verificación en dos pasos. El jefe de bodega perdió el teléfono y no puede entrar a recibir un camión.",
      steps: [
        "Primero prueba con un código de recuperación: en la pantalla de entrada pulsa **Usar un código de recuperación**. No los guardó.",
        "El administrador abre **Mi cuenta**, tarjeta Seguridad, lista **Quién la tiene**, y pulsa **Restablecer** en su fila.",
        "El jefe de bodega entra con su contraseña y configura la app en su teléfono nuevo.",
        "Esta vez descarga los códigos de recuperación y pulsa **Ya los guardé**.",
      ],
      outcome: "Recibe el camión esa mañana. La empresa agrega a su lista de ingreso de personal: guardar los códigos de recuperación.",
    },
  ],
  mistakes: [
    { wrong: "Compartir un usuario para ahorrar un puesto.", instead: "Un usuario por persona. Con cuentas compartidas la auditoría no puede decir quién hizo qué, y dar de baja a uno deja fuera a todos." },
    { wrong: "Creer que Inactivo libera un puesto del plan.", instead: "Los inactivos y los pendientes también cuentan. Elimina a quien no va a volver si necesitas el lugar." },
    { wrong: "Desactivar a quien renunció y dejar vivas sus llaves de API.", instead: "La llave no es de la persona: crea una nueva, cámbiala en el otro sistema y revoca la vieja." },
    { wrong: "Dejar a alguien sin ninguna bodega marcada pensando que así ve todas.", instead: "Marca **Todas las bodegas**. Ninguna marcada significa que no ve ninguna." },
    { wrong: "Nombrar administradores a todos para que nadie pida permiso.", instead: "Analista alcanza para comprar, recibir y entrenar. Deja dos administradores: uno que trabaja y uno de respaldo." },
    { wrong: "Exigir la verificación en dos pasos un lunes temprano sin avisar.", instead: "Avisa antes: quien no la tenga cierra sesión en ese momento y la configura al volver a entrar." },
  ],
  tryIt: [
    { task: "Abre **Mi cuenta** y busca en **Uso y límites** cuántos usuarios llevas y cuántos admite tu plan.", check: "Ves una línea del tipo «1 de 2» en Usuarios. En una cuenta de prueba el máximo es 5." },
    { task: "En **Usuarios**, al pie, abre **Roles personalizados** y crea un rol Consulta con solo ver pronósticos y ver inventario. No se lo asignes a nadie.", check: "El rol aparece con «0 personas» y sus dos permisos. Puedes eliminarlo porque nadie lo tiene." },
    { task: "Abre **Sesiones y contraseñas** y lee la nota de qué pasa sin política. No guardes nada.", check: "La tarjeta dice «Sin política: todo funciona como siempre.»" },
    { task: "Abre la campana, pulsa **Ver todo el historial** y busca el rol Consulta que acabas de crear.", check: "Aparece «Rol personalizado creado» con la hora. Como administrador, en la pestaña **Auditoría** ves además quién lo hizo." },
    { task: "Intenta invitar a alguien desde una cuenta de prueba y lee el mensaje.", check: "No se envía: una cuenta de prueba no tiene correo verificado, así que no puede escribirle a nadie. En una cuenta normal verificada, la persona aparece en **Pendiente**." },
  ],
  faq: [
    { q: "¿Un usuario de Solo lectura recibe el aviso diario?", a: "No. El aviso es una llamada a actuar y va a administradores y analistas. Solo lectura puede ver lo mismo en la campana y en Qué ha pasado." },
    { q: "¿Puedo tener dos administradores?", a: "Sí, y conviene. Si el único administrador pierde su acceso, nadie más puede invitar ni cambiar roles desde la app." },
    { q: "¿Qué pasa con las órdenes que aprobó alguien que dejo inactivo?", a: "Nada. Siguen aprobadas y con su nombre. Deja de contar como aprobador desde ese momento, así que revisa que quede otro." },
    { q: "¿Suspendido es más fuerte que Inactivo?", a: "Los dos cortan el acceso igual y los dos se revierten. La diferencia aparece si usas altas automáticas con tu proveedor de identidad: a un suspendido solo lo reactiva un administrador de StockAI." },
    { q: "¿La verificación en dos pasos afecta a mis llaves de API?", a: "No. Una llave es de un sistema, no de una persona. Protégela guardándola solo en ese sistema y revocándola cuando sobre." },
    { q: "¿Un rol personalizado cambia lo que la persona ve al instante?", a: "El servidor lo revisa en cada acción, así que quitar un permiso vale desde su siguiente clic. No hace falta que cierre sesión." },
  ],
  questions: [
    {
      q: "Tu plan Pro admite 5 usuarios. Tienes 4 activos y 1 inactivo, y quieres invitar a una persona. ¿Qué pasa?",
      options: ["No se crea: el inactivo también ocupa un puesto", "Se crea: los inactivos no cuentan", "Se crea y el inactivo se borra solo", "Se crea, pero queda en Solo lectura"],
      why: "El tope cuenta todos los usuarios creados, en cualquier estado. Puedes eliminar a quien no vuelve o pedir más espacio; StockAI no borra a nadie por su cuenta.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "La encargada de la sucursal Norte debe ver y mover solo su bodega. ¿Qué haces?",
      options: ["En su fila de Usuarios, desmarcas Todas las bodegas y marcas solo Norte", "Le das el rol Solo lectura", "Le creas una empresa aparte para Norte", "Borras las otras bodegas de su pantalla"],
      why: "El control Bodegas limita dónde aplica su rol sin cambiar lo que puede hacer. Sigue siendo analista, pero solo en Norte.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "El programa de ventas usa una llave que creó un empleado que acabas de dejar Inactivo. ¿Qué pasa con la llave?",
      options: ["Sigue funcionando hasta que alguien la revoque", "Deja de funcionar al instante", "Pasa a ser de solo lectura", "Se borra a los 30 días"],
      why: "Una llave pertenece a la empresa y no a quien la creó. Por eso, al dar de baja a alguien, se crea una nueva para el otro sistema y se revoca la que esa persona conocía.",
      more: "/docs/tutorial-administracion/automatizacion",
    },
    {
      q: "Un compañero perdió el teléfono con su app de códigos y no guardó los códigos de recuperación. ¿Cómo entra?",
      options: ["Un administrador pulsa Restablecer en su verificación en dos pasos y él la configura de nuevo", "Tiene que crear otra cuenta con otro correo", "Hay que quitarle la exigencia a toda la empresa", "No se puede: pierde su cuenta"],
      why: "Restablecer quita la app registrada y cierra su sesión. Entra con su contraseña y vuelve a configurarla en el teléfono nuevo.",
      more: "/docs/tutorial-administracion/mi-cuenta",
    },
    {
      q: "Le quitas el permiso Exportar datos al rol personalizado de alguien que está usando la app. ¿Desde cuándo vale?",
      options: ["Desde su siguiente clic", "Desde que cierre sesión y vuelva a entrar", "Desde el día siguiente", "Desde que el administrador reinicie la app"],
      why: "El servidor lee el rol en cada acción. No hay espera ni hace falta avisarle que salga.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "Un analista limitado a la bodega Sur dice que nunca le llega el reporte programado de los lunes. ¿Por qué?",
      options: ["El reporte es de toda la empresa y no se envía a quien tiene bodegas limitadas", "Su correo está bloqueado", "Los analistas no reciben reportes", "Los reportes solo salen por WhatsApp"],
      why: "Un reporte con totales de la empresa le mostraría bodegas que no debe ver. Su aviso diario sí le llega, calculado con su bodega.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
  ],
}
