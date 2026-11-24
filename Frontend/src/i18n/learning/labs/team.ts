import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['La pantalla Usuarios', 'The Users screen', 'A tela Usuários (Usuarios)'],
      img: 'usuarios-01-lista',
      alt: [
        'Lista de usuarios de la empresa con estado, rol, fechas y acciones, y tarjetas de seguridad al pie',
        'List of company users with status, role, dates and actions, and security cards at the bottom',
        'Lista de usuários da empresa com estado, papel, datas e ações, e cartões de segurança no rodapé (captura em espanhol)',
      ],
      points: [
        {
          at: { es: [84.6, 11.2, 9.0, 4.0], en: [85.4, 11.2, 8.2, 4.0] },
          label: ['Crear usuario', 'Create user', 'Criar usuário (Crear usuario)'],
          text: [
            'Invita a una persona nueva. Solo un administrador ve esta pantalla.',
            'Invites a new person. Only an administrator sees this screen.',
            'Convida uma pessoa nova. Só um administrador vê esta tela.',
          ],
        },
        {
          at: { es: [73.9, 19.4, 18.5, 3.9], en: [76.7, 19.4, 15.7, 3.9] },
          label: ['Filtros', 'Filters', 'Filtros'],
          text: [
            'Filtra la lista por estado y por rol, además de buscar por nombre o correo.',
            'Filters the list by status and by role, besides searching by name or email.',
            'Filtra a lista por estado e por papel, além de buscar por nome ou e-mail.',
          ],
        },
        {
          at: { es: [55.0, 27.6, 6.0, 31.1], en: [55.0, 27.6, 6.0, 31.1] },
          label: ['Rol', 'Role', 'Papel (Rol)'],
          text: [
            'Solo lectura, analista o administrador. Define qué puede hacer cada persona.',
            'Read only, analyst or administrator. It sets what each person can do.',
            'Somente leitura, analista ou administrador. Define o que cada pessoa pode fazer.',
          ],
        },
        {
          at: { es: [22.8, 37.0, 6.5, 2.0], en: [22.8, 37.0, 6.5, 2.0] },
          label: ['Bodegas', 'Warehouses', 'Depósitos (Bodegas)'],
          text: [
            'Debajo del correo dice a qué bodegas llega cada persona. Aquí todas ven todas.',
            'Under the email it says which warehouses each person can reach. Here all of them see all.',
            'Abaixo do e-mail diz a quais depósitos cada pessoa chega. Aqui todas veem todos.',
          ],
        },
        {
          at: { es: [85.8, 33.5, 6.6, 4.2], en: [85.8, 33.5, 6.6, 4.2] },
          label: ['Acciones de la fila', 'Row actions', 'Ações da linha'],
          text: [
            'Cambiar estado, editar y eliminar. En tu propia fila solo puedes editar.',
            'Change status, edit and delete. On your own row you can only edit.',
            'Mudar estado, editar e excluir. Na sua própria linha você só pode editar.',
          ],
        },
      ],
    },
  ],

  sections: [
    // 1. The three roles
    [
      {
        t: 'check',
        question: {
          q: [
            'Una persona de tu equipo necesita cambiar la zona horaria de la empresa. ¿Qué rol hace falta?',
            'A person on your team needs to change the company time zone. What role is needed?',
            'Uma pessoa da sua equipe precisa mudar o fuso horário da empresa. Que papel é necessário?',
          ],
          options: [
            ['Administrador', 'Administrator', 'Administrador'],
            ['Analista', 'Analyst', 'Analista'],
            ['Solo lectura', 'Read only', 'Somente leitura'],
          ],
          why: [
            'La moneda, la zona horaria y cada cuánto se calculan las compras son configuración de la empresa. El analista hace el trabajo diario pero no administra.',
            'Currency, time zone and how often purchases are calculated are company settings. The analyst does daily work but does not administer.',
            'Moeda, fuso horário e a frequência de cálculo das compras são configurações da empresa. O analista faz o trabalho diário, mas não administra.',
          ],
        },
      },
    ],
    // 2. Invite
    [
      {
        t: 'tour',
        title: ['El formulario de invitación', 'The invitation form', 'O formulário de convite'],
        img: 'usuarios-02-crear',
        alt: [
          'Ventana de crear usuario con nombre, correo, rol y un aviso de que se enviará un correo de verificación',
          'Create user window with name, email, role and a notice that a verification email will be sent',
          'Janela de criar usuário com nome, e-mail, papel e um aviso de que será enviado um e-mail de verificação (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [35.3, 41.9, 29.1, 6.8], en: [35.3, 42.9, 29.1, 6.8] },
            label: ['Correo electrónico', 'Email address', 'E-mail (Correo electrónico)'],
            text: [
              'El único dato obligatorio, con asterisco. Usa el de la persona, no uno compartido.',
              'The only required field, marked with an asterisk. Use the person\'s own, not a shared one.',
              'O único dado obrigatório, com asterisco. Use o da própria pessoa, não um compartilhado.',
            ],
          },
          {
            at: { es: [35.3, 50.3, 29.1, 6.8], en: [35.3, 51.3, 29.1, 6.8] },
            label: ['Rol', 'Role', 'Papel (Rol)'],
            text: [
              'Viene marcado Analista. Cámbialo si corresponde: empieza por el rol más bajo que le permita trabajar.',
              'It comes set to Analyst. Change it if needed: start from the lowest role that lets the person work.',
              'Vem marcado Analista. Mude se for o caso: comece pelo papel mais baixo que permita trabalhar.',
            ],
          },
          {
            at: { es: [35.3, 58.8, 29.1, 6.3], en: [35.3, 59.7, 29.1, 4.3] },
            label: ['Aviso de verificación', 'Verification notice', 'Aviso de verificação'],
            text: [
              'Se envía un correo con un enlace para activar la cuenta. Hasta que lo abra, la persona queda pendiente.',
              'An email with a link to activate the account is sent. Until it is opened, the person stays pending.',
              'É enviado um e-mail com um link para ativar a conta. Até que seja aberto, a pessoa fica pendente.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Creas un usuario y el aviso dice que la invitación no se pudo enviar. ¿Qué queda?',
            'You create a user and the notice says the invitation could not be sent. What remains?',
            'Você cria um usuário e o aviso diz que o convite não pôde ser enviado. O que fica?',
          ],
          options: [
            ['La cuenta, pendiente: reenvías la invitación cuando el correo funcione', 'The account, pending: you resend the invitation once email works', 'A conta, pendente: você reenvia o convite quando o e-mail funcionar'],
            ['Nada: hay que crear al usuario de nuevo', 'Nothing: you must create the user again', 'Nada: é preciso criar o usuário de novo'],
            ['Una cuenta activa sin contraseña', 'An active account with no password', 'Uma conta ativa sem senha'],
          ],
          why: [
            'La cuenta se creó pero nadie la activó. El sobre de su fila manda un enlace nuevo, que sirve 30 horas.',
            'The account exists but nobody activated it. The envelope on its row sends a new link, valid for 30 hours.',
            'A conta foi criada, mas ninguém a ativou. O envelope da linha manda um link novo, válido por 30 horas.',
          ],
        },
      },
    ],
    // 3. States
    [
      {
        t: 'tour',
        title: ['Cambiar el estado de una persona', 'Changing a person\'s status', 'Mudar o estado de uma pessoa'],
        img: 'usuarios-04-estado',
        alt: [
          'Tabla de usuarios con el menú de estado abierto mostrando Activo, Inactivo y Suspendido',
          'Users table with the status menu open showing Active, Inactive and Suspended',
          'Tabela de usuários com o menu de estado aberto mostrando Ativo, Inativo e Suspenso (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [80.1, 33.0, 12.4, 34.0], en: [80.1, 33.0, 12.4, 34.0] },
            label: ['Menú de estado', 'Status menu', 'Menu de estado'],
            text: [
              'Tres opciones. Inactivo y Suspendido cortan el acceso al instante y se revierten volviendo a Activo.',
              'Three options. Inactive and Suspended cut access at once and are reversed by going back to Active.',
              'Três opções. Inativo e Suspenso cortam o acesso na hora e se revertem voltando para Ativo.',
            ],
          },
          {
            at: { es: [30.0, 3.0, 7.0, 28.0], en: [30.0, 3.0, 7.0, 28.0] },
            label: ['Columna de estado', 'Status column', 'Coluna de estado'],
            text: [
              'Las tres personas aparecen como Activo: pueden entrar hoy.',
              'All three people show as Active: they can sign in today.',
              'As três pessoas aparecem como Ativo: podem entrar hoje.',
            ],
          },
          {
            at: { es: [96.0, 82.0, 2.2, 6.8], en: [96.0, 82.0, 2.2, 6.8] },
            label: ['Tu propia fila', 'Your own row', 'Sua própria linha'],
            text: [
              'En tu fila solo hay lápiz: nadie puede cambiar su propio estado ni eliminarse.',
              'On your row there is only a pencil: nobody can change their own status or delete themselves.',
              'Na sua linha só há lápis: ninguém pode mudar o próprio estado nem se excluir.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Eres el único administrador activo con acceso a todas las bodegas e intentas pasarte a Analista. ¿Qué pasa?',
            'You are the only active administrator with access to all warehouses and try to switch yourself to Analyst. What happens?',
            'Você é o único administrador ativo com acesso a todos os depósitos e tenta se passar para Analista. O que acontece?',
          ],
          options: [
            ['StockAI lo rechaza para que la empresa no quede sin administrador', 'StockAI refuses it so the company is not left without an administrator', 'O StockAI recusa para a empresa não ficar sem administrador'],
            ['Se hace y el siguiente usuario se vuelve administrador', 'It happens and the next user becomes administrator', 'Acontece e o próximo usuário vira administrador'],
            ['Se hace, pero con la sesión cerrada', 'It happens, but with the session closed', 'Acontece, mas com a sessão encerrada'],
          ],
          why: [
            'Lo mismo vale para desactivarlo, quitarle el correo o eliminarlo. Primero hace falta otro administrador.',
            'The same goes for deactivating, changing the email or deleting. Another administrator is needed first.',
            'O mesmo vale para desativar, mudar o e-mail ou excluir. Primeiro é preciso outro administrador.',
          ],
        },
      },
    ],
    // 4. Warehouses
    [
      {
        t: 'tour',
        title: ['Limitar a una persona a ciertas bodegas', 'Limiting a person to some warehouses', 'Limitar uma pessoa a certos depósitos'],
        img: 'usuarios-05-bodegas',
        alt: [
          'Cuadro de bodegas de una persona con la casilla Todas las bodegas y la lista de bodegas',
          'A person\'s warehouse box with the All warehouses checkbox and the list of warehouses',
          'Caixa de depósitos de uma pessoa com a opção Todos os depósitos e a lista de depósitos (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [23.8, 40.9, 10.0, 2.6], en: [23.8, 40.9, 8.5, 2.6] },
            label: ['Todas las bodegas', 'All warehouses', 'Todos os depósitos (Todas las bodegas)'],
            text: [
              'Está marcada, por eso la lista de abajo aparece gris. Desmárcala para elegir bodegas una a una.',
              'It is ticked, which is why the list below looks grey. Untick it to pick warehouses one by one.',
              'Está marcada, por isso a lista abaixo aparece cinza. Desmarque para escolher depósitos um a um.',
            ],
          },
          {
            at: { es: [23.5, 43.9, 15.0, 12.8], en: [23.5, 43.9, 15.0, 12.8] },
            label: ['Lista de bodegas', 'Warehouse list', 'Lista de depósitos'],
            text: [
              'Cinco bodegas: Este, Norte, Oeste, Sur y principal. Ninguna marcada significa que no ve ninguna.',
              'Five warehouses: Este, Norte, Oeste, Sur and principal. None ticked means it sees none.',
              'Cinco depósitos: Este, Norte, Oeste, Sur e principal. Nenhum marcado significa que não vê nenhum.',
            ],
          },
          {
            at: { es: [25.3, 57.6, 13.4, 3.2], en: [27.4, 57.6, 11.3, 3.2] },
            label: ['Guardar cambios', 'Save changes', 'Salvar alterações (Guardar cambios)'],
            text: [
              'Nada cambia hasta guardar. Cancelar deja todo como estaba.',
              'Nothing changes until you save. Cancel leaves everything as it was.',
              'Nada muda até salvar. Cancelar deixa tudo como estava.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un administrador limitado a la bodega Sur invita a una persona nueva. ¿Con qué bodegas nace?',
            'An administrator limited to the Sur warehouse invites a new person. Which warehouses do they start with?',
            'Um administrador limitado ao depósito Sur convida uma pessoa nova. Com quais depósitos ela nasce?',
          ],
          options: [
            ['Con las mismas de quien la invita: solo Sur', 'The same as whoever invited them: only Sur', 'Com os mesmos de quem a convida: só Sur'],
            ['Con todas, porque es una cuenta nueva', 'All of them, because it is a new account', 'Com todos, porque é uma conta nova'],
            ['Con ninguna hasta que alguien las asigne', 'None until someone assigns them', 'Com nenhum até alguém atribuir'],
          ],
          why: [
            'Un administrador limitado no puede ampliar el acceso de nadie, así que su invitado nace con sus mismas bodegas.',
            'A limited administrator cannot widen anyone\'s access, so the invitee starts with the same warehouses.',
            'Um administrador limitado não pode ampliar o acesso de ninguém, então o convidado nasce com os mesmos depósitos.',
          ],
        },
      },
    ],
    // 5. Custom roles
    [
      {
        t: 'tour',
        title: ['Tarjetas de seguridad al pie de Usuarios', 'Security cards at the foot of Users', 'Cartões de segurança no pé de Usuários'],
        img: 'usuarios-07-seguridad',
        alt: [
          'Parte baja de Usuarios con las tarjetas de roles personalizados, inicio de sesión, IP permitidas, sesiones y SAML',
          'Lower part of Users with the cards for custom roles, sign-in, allowed IPs, sessions and SAML',
          'Parte de baixo de Usuários com os cartões de papéis personalizados, login, IPs permitidos, sessões e SAML (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [21.7, 47.7, 71.9, 6.4], en: [21.7, 47.7, 71.9, 6.4] },
            label: ['Roles personalizados', 'Custom roles', 'Papéis personalizados (Roles personalizados)'],
            text: [
              'Una lista de permisos con nombre que se pone sobre el rol: sirve para que alguien pueda menos de lo que su rol permite.',
              'A named list of permissions placed on top of the role: it lets someone do less than their role allows.',
              'Uma lista de permissões com nome colocada sobre o papel: serve para alguém poder menos do que o papel permite.',
            ],
          },
          {
            at: { es: [21.7, 57.5, 71.9, 7.5], en: [21.7, 57.5, 71.9, 7.5] },
            label: ['Inicio de sesión de la empresa', 'Company sign-in', 'Login da empresa (Inicio de sesión de la empresa)'],
            text: [
              'Para que el equipo entre con la cuenta de la empresa. Quien entra así sigue las reglas de ese proveedor.',
              'So the team signs in with the company account. Those who sign in this way follow that provider\'s rules.',
              'Para a equipe entrar com a conta da empresa. Quem entra assim segue as regras desse provedor.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un rol personalizado marca solo ver inventario y se lo asignas a una analista que trabaja ahora mismo. ¿Qué pasa con lo demás?',
            'A custom role ticks only view inventory and you assign it to an analyst who is working right now. What happens to the rest?',
            'Um papel personalizado marca só ver estoque e você o atribui a uma analista que está trabalhando agora. O que acontece com o resto?',
          ],
          options: [
            ['Lo pierde desde su siguiente clic, sin cerrar sesión', 'She loses it from her next click, without signing out', 'Ela perde a partir do próximo clique, sem encerrar a sessão'],
            ['Lo pierde mañana, cuando vuelva a entrar', 'She loses it tomorrow, when she signs in again', 'Ela perde amanhã, quando entrar de novo'],
            ['No pierde nada: el rol personalizado solo suma', 'She loses nothing: a custom role only adds', 'Ela não perde nada: o papel personalizado só soma'],
          ],
          why: [
            'El rol personalizado limita, no suma. El servidor lo revisa en cada acción, así que no hace falta que salga.',
            'A custom role limits, it does not add. The server checks it on every action, so she does not need to sign out.',
            'O papel personalizado limita, não soma. O servidor o verifica a cada ação, então ela não precisa sair.',
          ],
        },
      },
    ],
    // 6. Protect accounts
    [
      {
        t: 'tour',
        title: ['Controles de acceso de la empresa', 'Company access controls', 'Controles de acesso da empresa'],
        img: 'usuarios-07-seguridad',
        alt: [
          'Tarjetas de IP permitidas, sesiones y contraseñas, e inicio de sesión SAML de la pantalla Usuarios',
          'Allowed IPs, sessions and passwords, and SAML sign-in cards of the Users screen',
          'Cartões de IPs permitidos, sessões e senhas, e login SAML da tela Usuários (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [21.7, 68.1, 71.9, 7.5], en: [21.7, 68.1, 71.9, 7.5] },
            label: ['IP permitidas', 'Allowed IP addresses', 'IPs permitidos (IP permitidas)'],
            text: [
              'Acepta solo la dirección de red de la oficina. Mira tu dirección actual antes de activarlo.',
              'Accepts only the office network address. Check your current address before turning it on.',
              'Aceita só o endereço de rede do escritório. Veja seu endereço atual antes de ativar.',
            ],
          },
          {
            at: { es: [21.7, 77.6, 71.9, 7.5], en: [21.7, 77.6, 71.9, 7.5] },
            label: ['Sesiones y contraseñas', 'Sessions and passwords', 'Sessões e senhas (Sesiones y contraseñas)'],
            text: [
              'Duración de la sesión, cierre por inactividad, vigencia de la contraseña y bloqueo por intentos. Vacío significa sin límite.',
              'Session length, inactivity logout, password validity and lockout. Empty means no limit.',
              'Duração da sessão, encerramento por inatividade, validade da senha e bloqueio por tentativas. Vazio significa sem limite.',
            ],
          },
          {
            at: { es: [21.7, 86.9, 71.9, 7.5], en: [21.7, 86.9, 71.9, 7.5] },
            label: ['SAML', 'SAML', 'SAML'],
            text: [
              'Entrar con Okta, Entra ID, ADFS o Google Workspace.',
              'Sign in with Okta, Entra ID, ADFS or Google Workspace.',
              'Entrar com Okta, Entra ID, ADFS ou Google Workspace.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Quieres exigir la verificación en dos pasos a toda la organización, pero tú no la tienes activa. ¿Qué haces primero?',
            'You want to require two-step verification for the whole organization, but you do not have it on yourself. What do you do first?',
            'Você quer exigir a verificação em duas etapas de toda a organização, mas não a tem ativa. O que faz primeiro?',
          ],
          options: [
            ['Activarla tú: un administrador tiene que tenerla antes de exigirla', 'Turn it on yourself: an administrator must have it before requiring it', 'Ativá-la você: um administrador precisa tê-la antes de exigir'],
            ['Nada: exigirla la activa para ti', 'Nothing: requiring it turns it on for you', 'Nada: exigir ativa para você'],
            ['Pedirle a cada persona que la active antes', 'Ask each person to turn it on first', 'Pedir a cada pessoa que ative antes'],
          ],
          why: [
            'Al exigirla, quien no la tenía cierra sesión y la configura al volver a entrar. Por eso conviene avisar antes.',
            'When it is required, anyone without it is signed out and sets it up when returning. That is why you should warn people first.',
            'Ao exigir, quem não a tinha é desconectado e a configura ao voltar. Por isso convém avisar antes.',
          ],
        },
      },
    ],
    // 7. API keys and plan limits
    [
      {
        t: 'tour',
        title: ['Llaves de API y aplicaciones conectadas', 'API keys and connected apps', 'Chaves de API e aplicativos conectados'],
        img: 'automatizacion-02-llaves',
        alt: [
          'Pestaña API Keys de Automatización con el aviso, una llave existente y la sección de aplicaciones conectadas',
          'API Keys tab of Automation with the notice, an existing key and the connected apps section',
          'Aba API Keys de Automação com o aviso, uma chave existente e a seção de aplicativos conectados (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [18.8, 23.2, 77.7, 5.6], en: [18.8, 23.2, 77.7, 5.6] },
            label: ['La clave se ve una vez', 'The key is shown once', 'A chave aparece uma vez'],
            text: [
              'No se guarda en ningún lado. Si se pierde, se crea otra y se revoca la anterior.',
              'It is stored nowhere. If lost, create another and revoke the old one.',
              'Não é guardada em lugar nenhum. Se for perdida, cria-se outra e revoga-se a anterior.',
            ],
          },
          {
            at: { es: [18.8, 35.9, 77.7, 9.2], en: [18.8, 35.9, 77.7, 9.2] },
            label: ['Llave, permiso y revocar', 'Key, access and revoke', 'Chave, permissão e revogar'],
            text: [
              'Cada llave dice su permiso, aquí lectura y escritura, y se corta con Revocar. No depende de quien la creó.',
              'Each key shows its access, here read and write, and is cut with Revoke. It does not depend on who created it.',
              'Cada chave mostra sua permissão, aqui leitura e escrita, e é cortada com Revogar. Não depende de quem a criou.',
            ],
          },
          {
            at: { es: [18.8, 48.0, 77.7, 22.4], en: [18.8, 48.0, 77.7, 22.4] },
            label: ['Aplicaciones conectadas', 'Connected apps', 'Aplicativos conectados (Aplicaciones conectadas)'],
            text: [
              'Asistentes como Claude o ChatGPT. Cada uno actúa en nombre de quien lo aprobó y nunca con más permisos que esa persona.',
              'Assistants such as Claude or ChatGPT. Each acts on behalf of whoever approved it, never with more permissions than that person.',
              'Assistentes como Claude ou ChatGPT. Cada um age em nome de quem o aprovou e nunca com mais permissões que essa pessoa.',
            ],
          },
        ],
      },
      {
        t: 'shot',
        img: 'mi-cuenta-05-limites',
        alt: [
          'Tarjeta Uso y límites con los topes del plan Pro: productos, usuarios, bodegas, pronósticos, entrenamientos, llaves y voz',
          'Usage and limits card with the Pro plan ceilings: products, users, warehouses, forecasts, trainings, keys and voice',
          'Cartão Uso e limites com os tetos do plano Pro: produtos, usuários, depósitos, previsões, treinos, chaves e voz (captura em espanhol)',
        ],
        caption: [
          'Cada barra es un tope. Aquí bodegas marca 5 de 3 en rojo: ya está pasado, y al llegar a un tope solo se detiene esa acción. Usuarios van en 3 de 5.',
          'Each bar is a ceiling. Here warehouses reads 5 of 3 in red: it is already over, and at a ceiling only that action stops. Users stand at 3 of 5.',
          'Cada barra é um teto. Aqui depósitos marca 5 de 3 em vermelho: já passou, e ao chegar a um teto só essa ação para. Usuários estão em 3 de 5.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Perdiste la clave que mostró la pantalla al crear una llave. ¿Qué haces?',
            'You lost the key the screen showed when you created an API key. What do you do?',
            'Você perdeu a chave que a tela mostrou ao criar uma chave de API. O que faz?',
          ],
          options: [
            ['Creas otra y revocas la anterior', 'Create another and revoke the old one', 'Cria outra e revoga a anterior'],
            ['La consultas en la tabla de llaves', 'Look it up in the keys table', 'Consulta na tabela de chaves'],
            ['Se la pides al soporte', 'Ask support for it', 'Pede ao suporte'],
          ],
          why: [
            'StockAI no guarda la clave completa. La tabla solo muestra el final y el permiso de cada llave.',
            'StockAI does not keep the full key. The table only shows the ending and the access of each key.',
            'O StockAI não guarda a chave completa. A tabela só mostra o final e a permissão de cada chave.',
          ],
        },
      },
    ],
    // 8. Who did what
    [
      {
        t: 'shot',
        img: 'actividad-01-feed',
        alt: [
          'Pestaña Actividad de Qué ha pasado con avisos de llaves de API creadas y revocadas, planes guardados y conteos aplicados',
          'Activity tab of What happened with notices of API keys created and revoked, saved plans and stock counts applied',
          'Aba Atividade de O que aconteceu com avisos de chaves de API criadas e revogadas, planos salvos e contagens aplicadas (captura em espanhol)',
        ],
        caption: [
          'La pestaña Actividad cuenta lo que pasó y la lee cualquier rol. Los cambios de accesos llevan un aviso naranja para que reconozcas si fueron tuyos. Quién cambió qué, con antes y después, está en Auditoría.',
          'The Activity tab tells what happened and any role can read it. Access changes carry an orange warning so you can tell whether they were yours. Who changed what, with before and after, is in the Audit trail.',
          'A aba Atividade conta o que aconteceu e qualquer papel pode lê-la. As mudanças de acesso trazem um aviso laranja para você reconhecer se foram suas. Quem mudou o quê, com antes e depois, está em Auditoria.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Una analista limitada a la bodega Norte quiere ver la pestaña Auditoría. ¿Puede?',
            'An analyst limited to the Norte warehouse wants to open the Audit trail tab. Can she?',
            'Uma analista limitada ao depósito Norte quer abrir a aba Auditoria. Ela pode?',
          ],
          options: [
            ['No: solo la ve un administrador con acceso a todas las bodegas', 'No: only an administrator with access to all warehouses sees it', 'Não: só um administrador com acesso a todos os depósitos a vê'],
            ['Sí, pero solo lo de Norte', 'Yes, but only what concerns Norte', 'Sim, mas só o de Norte'],
            ['Sí: todos los analistas la ven', 'Yes: every analyst sees it', 'Sim: todos os analistas a veem'],
          ],
          why: [
            'La auditoría es de toda la empresa. Quien tiene bodegas limitadas no la ve, igual que no recibe los reportes de toda la empresa.',
            'The audit trail covers the whole company. Anyone with limited warehouses does not see it, just as they do not get company-wide reports.',
            'A auditoria é de toda a empresa. Quem tem depósitos limitados não a vê, assim como não recebe os relatórios de toda a empresa.',
          ],
        },
      },
    ],
  ],

  practice: [
    {
      t: 'guide',
      title: ['Invitar a una compradora', 'Invite a buyer', 'Convidar uma compradora'],
      goal: [
        'Entra Ana a hacer las compras del día a día. Dale su propia cuenta con el rol adecuado.',
        'Ana joins to handle the day-to-day buying. Give her her own account with the right role.',
        'Ana entra para fazer as compras do dia a dia. Dê a ela a própria conta com o papel adequado.',
      ],
      steps: [
        {
          img: 'usuarios-01-lista',
          alt: ['Lista de usuarios', 'User list', 'Lista de usuários (captura em espanhol)'],
          ask: ['Empieza una persona nueva.', 'Start a new person.', 'Comece uma pessoa nova.'],
          at: { es: [84.6, 11.2, 9.0, 4.0], en: [85.4, 11.2, 8.2, 4.0] },
          hint: ['Es el botón verde arriba a la derecha de la lista.', 'It is the green button at the top right of the list.', 'É o botão verde no alto à direita da lista.'],
          done: ['Se abre la ventana de crear usuario.', 'The create user window opens.', 'A janela de criar usuário abre.'],
        },
        {
          img: 'usuarios-02-crear',
          alt: ['Ventana de crear usuario', 'Create user window', 'Janela de criar usuário (captura em espanhol)'],
          ask: ['Escribe a dónde le llegará la invitación.', 'Type where the invitation will arrive.', 'Digite para onde o convite chegará.'],
          at: { es: [35.3, 41.9, 29.1, 6.8], en: [35.3, 42.9, 29.1, 6.8] },
          hint: ['Es el campo con asterisco, bajo el nombre.', 'It is the field with an asterisk, under the name.', 'É o campo com asterisco, abaixo do nome.'],
          done: ['Ese correo recibe el enlace de activación. No uses uno compartido.', 'That email receives the activation link. Do not use a shared one.', 'Esse e-mail recebe o link de ativação. Não use um compartilhado.'],
        },
        {
          img: 'usuarios-02-crear',
          alt: ['Ventana de crear usuario', 'Create user window', 'Janela de criar usuário (captura em espanhol)'],
          ask: ['Revisa qué podrá hacer Ana en StockAI.', 'Check what Ana will be able to do in StockAI.', 'Revise o que Ana poderá fazer no StockAI.'],
          at: { es: [35.3, 50.3, 29.1, 6.8], en: [35.3, 51.3, 29.1, 6.8] },
          hint: ['Es la lista desplegable que viene con Analista.', 'It is the dropdown that comes set to Analyst.', 'É a lista suspensa que vem com Analista.'],
          done: ['Analista alcanza para comprar, recibir y entrenar, sin administrar personas.', 'Analyst is enough to buy, receive and train, without managing people.', 'Analista basta para comprar, receber e treinar, sem administrar pessoas.'],
        },
        {
          img: 'usuarios-02-crear',
          alt: ['Ventana de crear usuario', 'Create user window', 'Janela de criar usuário (captura em espanhol)'],
          ask: ['Envía la invitación.', 'Send the invitation.', 'Envie o convite.'],
          at: { es: [56.4, 67.1, 8.3, 4.1], en: [57.3, 66.1, 7.4, 4.1] },
          hint: ['Es el botón verde al pie de la ventana, no Cancelar.', 'It is the green button at the foot of the window, not Cancel.', 'É o botão verde no rodapé da janela, não Cancelar.'],
          done: ['Ana queda como pendiente hasta que abra su correo. Lee el aviso: dice si salió o no.', 'Ana stays pending until she opens her email. Read the notice: it says whether it went out.', 'Ana fica pendente até abrir o e-mail. Leia o aviso: diz se saiu ou não.'],
        },
      ],
      outcome: [
        'Una cuenta propia, con nombre en la auditoría, y un puesto menos en el tope de usuarios de tu plan.',
        'An account of her own, with a name in the audit trail, and one seat less in your plan\'s user ceiling.',
        'Uma conta própria, com nome na auditoria, e um lugar a menos no teto de usuários do seu plano.',
      ],
    },
    {
      t: 'guide',
      title: ['Limitar a la regente a su sucursal', 'Limit the pharmacist to her branch', 'Limitar a regente à sua filial'],
      goal: [
        'Diego solo debe ver y mover la bodega Norte. Su rol no cambia: cambia dónde lo aplica.',
        'Diego should only see and move the Norte warehouse. His role does not change: where it applies does.',
        'Diego só deve ver e mover o depósito Norte. Seu papel não muda: muda onde se aplica.',
      ],
      steps: [
        {
          img: 'usuarios-01-lista',
          alt: ['Lista de usuarios', 'User list', 'Lista de usuários (captura em espanhol)'],
          ask: ['Abre las bodegas de Diego, la primera persona de la lista.', 'Open the warehouses of Diego, the first person on the list.', 'Abra os depósitos de Diego, a primeira pessoa da lista.'],
          at: { es: [22.8, 37.0, 6.5, 2.0], en: [22.8, 37.0, 6.5, 2.0] },
          hint: ['Es la línea con un pin, bajo su correo.', 'It is the line with a pin icon, under his email.', 'É a linha com um alfinete, abaixo do e-mail dele.'],
          done: ['Se abre un cuadro con las bodegas de la empresa.', 'A box opens with the company warehouses.', 'Abre uma caixa com os depósitos da empresa.'],
        },
        {
          img: 'usuarios-05-bodegas',
          alt: ['Cuadro de bodegas', 'Warehouse box', 'Caixa de depósitos (captura em espanhol)'],
          ask: ['Deja de darle todas las bodegas.', 'Stop giving him every warehouse.', 'Deixe de dar a ele todos os depósitos.'],
          at: { es: [23.8, 40.9, 10.0, 2.6], en: [23.8, 40.9, 8.5, 2.6] },
          hint: ['Es la casilla que está marcada arriba de la lista.', 'It is the ticked box above the list.', 'É a caixa marcada acima da lista.'],
          done: ['Ahora puedes marcar bodegas una por una. Marca solo Norte.', 'Now you can tick warehouses one by one. Tick only Norte.', 'Agora você pode marcar depósitos um por um. Marque só Norte.'],
        },
        {
          img: 'usuarios-05-bodegas',
          alt: ['Cuadro de bodegas', 'Warehouse box', 'Caixa de depósitos (captura em espanhol)'],
          ask: ['Aplica el cambio.', 'Apply the change.', 'Aplique a mudança.'],
          at: { es: [30.6, 57.6, 8.1, 3.2], en: [31.9, 57.6, 6.8, 3.2] },
          hint: ['Es el botón verde del cuadro.', 'It is the green button of the box.', 'É o botão verde da caixa.'],
          done: ['Diego ve solo los números de Norte y no recibe lo que es de toda la empresa. Nunca dejes ninguna marcada: sería ninguna bodega.', 'Diego sees only Norte numbers and does not get company-wide items. Never leave none ticked: that would be no warehouse.', 'Diego vê só os números de Norte e não recebe o que é de toda a empresa. Nunca deixe nenhuma marcada: seria nenhum depósito.'],
        },
      ],
      outcome: [
        'Sigue siendo quien era, pero solo en su bodega. El aviso diario le llega calculado con ella.',
        'He is still who he was, but only in his warehouse. His daily notice arrives calculated with it.',
        'Continua sendo quem era, mas só no seu depósito. O aviso diário chega calculado com ele.',
      ],
    },
    { t: 'sim', sim: 'roles' },
    {
      t: 'order',
      title: ['Cuando una persona deja la empresa', 'When a person leaves the company', 'Quando uma pessoa sai da empresa'],
      prompt: [
        'Ordena los pasos para no dejar ninguna puerta abierta. La persona aprobaba compras y usaba una llave.',
        'Put the steps in order so no door is left open. The person approved purchases and used a key.',
        'Ordene os passos para não deixar nenhuma porta aberta. A pessoa aprovava compras e usava uma chave.',
      ],
      items: [
        ['Marcas a otra persona en Quién puede aprobar', 'You tick someone else in Who can approve', 'Você marca outra pessoa em Quem pode aprovar'],
        ['Cambias su estado a Inactivo', 'You change its status to Inactive', 'Você muda o estado dela para Inativo'],
        ['Creas una llave nueva y la pones en el otro sistema', 'You create a new key and put it in the other system', 'Você cria uma chave nova e a coloca no outro sistema'],
        ['Revocas la llave vieja', 'You revoke the old key', 'Você revoga a chave velha'],
        ['Desconectas las aplicaciones que él aprobó', 'You disconnect the apps he approved', 'Você desconecta os aplicativos que ele aprovou'],
        ['Revisas la auditoría de sus últimos días', 'You review the audit trail of his last days', 'Você revisa a auditoria dos últimos dias dele'],
      ],
      why: [
        'Si quitas al último aprobador primero, las órdenes quedan sin quien las decida. Y la llave no es de la persona: sigue viva hasta revocarla.',
        'If you remove the last approver first, orders are left with nobody to decide. And the key is not the person\'s: it stays alive until revoked.',
        'Se você tira o último aprovador primeiro, os pedidos ficam sem quem decida. E a chave não é da pessoa: continua viva até ser revogada.',
      ],
    },
    {
      t: 'match',
      title: ['Cada estado y cada rol', 'Each status and each role', 'Cada estado e cada papel'],
      prompt: [
        'Une cada término con lo que significa.',
        'Pair each term with what it means.',
        'Una cada termo ao que significa.',
      ],
      pairs: [
        [
          ['Solo lectura', 'Read only', 'Somente leitura'],
          ['Ve todo, usa el asistente, pero no cambia nada', 'Sees everything and uses the assistant, but changes nothing', 'Vê tudo, usa o assistente, mas não muda nada'],
        ],
        [
          ['Analista', 'Analyst', 'Analista'],
          ['Hace el trabajo diario, pero no administra personas', 'Does the daily work, but does not manage people', 'Faz o trabalho diário, mas não administra pessoas'],
        ],
        [
          ['Administrador', 'Administrator', 'Administrador'],
          ['Además maneja personas, aprobaciones y configuración', 'Also manages people, approvals and settings', 'Além disso gerencia pessoas, aprovações e configurações'],
        ],
        [
          ['Pendiente', 'Pending', 'Pendente'],
          ['Todavía no confirmó su correo', 'Has not confirmed its email yet', 'Ainda não confirmou o e-mail'],
        ],
        [
          ['Inactivo o Suspendido', 'Inactive or Suspended', 'Inativo ou Suspenso'],
          ['No entra, y se revierte volviendo a Activo', 'Cannot sign in, and is reversed by going back to Active', 'Não entra, e se reverte voltando para Ativo'],
        ],
      ],
      why: [
        'Inactivo y Suspendido cortan el acceso al instante, incluso con la app abierta, y conservan el nombre en todo lo que la persona hizo.',
        'Inactive and Suspended cut access at once, even with the app open, and keep the name on everything the person did.',
        'Inativo e Suspenso cortam o acesso na hora, mesmo com o app aberto, e preservam o nome em tudo o que a pessoa fez.',
      ],
    },
    {
      t: 'sort',
      title: ['¿Quién puede hacerlo?', 'Who can do it?', 'Quem pode fazer?'],
      prompt: [
        'Pon cada acción en el rol mínimo que la permite.',
        'Put each action under the lowest role that allows it.',
        'Coloque cada ação no papel mínimo que a permite.',
      ],
      buckets: [
        ['Cualquier rol, incluso Solo lectura', 'Any role, even Read only', 'Qualquer papel, até Somente leitura'],
        ['Analista o superior', 'Analyst or above', 'Analista ou superior'],
        ['Solo un administrador', 'Administrator only', 'Só um administrador'],
      ],
      items: [
        {
          text: ['Ver pronósticos y usar el asistente', 'View forecasts and use the assistant', 'Ver previsões e usar o assistente'],
          bucket: 0,
          why: ['Solo lectura ve todas las pantallas y usa el asistente.', 'Read only sees every screen and uses the assistant.', 'Somente leitura vê todas as telas e usa o assistente.'],
        },
        {
          text: ['Escribir mensajes al equipo', 'Write messages to the team', 'Escrever mensagens para a equipe'],
          bucket: 0,
          why: ['Es de lo poco que Solo lectura sí escribe.', 'It is one of the few things Read only does write.', 'É das poucas coisas que Somente leitura escreve.'],
        },
        {
          text: ['Recibir mercadería de una orden', 'Receive goods of an order', 'Receber mercadoria de um pedido'],
          bucket: 1,
          why: ['Es trabajo diario del analista.', 'It is the analyst\'s daily work.', 'É trabalho diário do analista.'],
        },
        {
          text: ['Marcar una orden como pagada', 'Mark an order as paid', 'Marcar um pedido como pago'],
          bucket: 1,
          why: ['El analista envía, recibe, marca como pagadas y cancela órdenes.', 'The analyst sends, receives, marks as paid and cancels orders.', 'O analista envia, recebe, marca como pago e cancela pedidos.'],
        },
        {
          text: ['Invitar a una persona nueva', 'Invite a new person', 'Convidar uma pessoa nova'],
          bucket: 2,
          why: ['Manejar personas es del administrador.', 'Managing people belongs to the administrator.', 'Gerenciar pessoas é do administrador.'],
        },
        {
          text: ['Cambiar la moneda de la empresa', 'Change the company currency', 'Mudar a moeda da empresa'],
          bucket: 2,
          why: ['Es configuración de la empresa.', 'It is a company setting.', 'É configuração da empresa.'],
        },
      ],
    },
  ],
}
