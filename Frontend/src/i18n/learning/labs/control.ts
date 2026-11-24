import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['La pantalla Aprobación de órdenes', 'The Order approval screen', 'A tela Aprovação de pedidos (Aprobación de órdenes)'],
      img: 'aprobaciones-01-pantalla',
      alt: [
        'Pantalla de aprobación de órdenes con quién puede aprobar, reglas y centros de costo',
        'Order approval screen with who can approve, rules and cost centers',
        'Tela de aprovação de pedidos com quem pode aprovar, regras e centros de custo (captura em espanhol)',
      ],
      points: [
        {
          at: { es: [32.7, 8.5, 49.9, 4.0], en: [32.7, 8.5, 49.9, 4.0] },
          label: ['Sin reglas, todo sale', 'No rules, everything goes out', 'Sem regras, tudo sai'],
          text: [
            'Mientras no haya reglas, las órdenes se envían como siempre. Con una regla, las que la cumplen esperan aprobación.',
            'While there are no rules, orders are sent as usual. With a rule, the orders that match it wait for approval.',
            'Enquanto não houver regras, os pedidos são enviados como sempre. Com uma regra, os que a cumprem esperam aprovação.',
          ],
        },
        {
          at: { es: [32.7, 14.8, 49.9, 15.0], en: [32.7, 14.8, 49.9, 15.0] },
          label: ['Quién puede aprobar', 'Who can approve', 'Quem pode aprovar (Quién puede aprobar)'],
          text: [
            'Solo administradores y analistas. Se marcan primero las personas, porque sin ellas no se puede crear una regla.',
            'Administrators and analysts only. You tick the people first, because without them you cannot create a rule.',
            'Só administradores e analistas. As pessoas são marcadas primeiro, porque sem elas não dá para criar uma regra.',
          ],
        },
        {
          at: { es: [33.8, 43.3, 47.6, 10.7], en: [33.8, 43.3, 47.6, 10.7] },
          label: ['Valor y límite de autoaprobación', 'Value and self-approval limit', 'Valor e limite de autoaprovação'],
          text: [
            'El valor desde el que se pide aprobación y, si quieres, el límite por debajo del cual quien pidió puede aprobar.',
            'The value from which approval is needed and, if you want, the limit below which the requester may approve.',
            'O valor a partir do qual se pede aprovação e, se quiser, o limite abaixo do qual quem pediu pode aprovar.',
          ],
        },
        {
          at: { es: [33.8, 62.9, 7.0, 3.5], en: [33.8, 62.9, 5.0, 3.5] },
          label: ['Agregar regla', 'Add rule', 'Adicionar regra (Agregar regla)'],
          text: [
            'Guarda la regla. Está apagado hasta que escribes un valor.',
            'Saves the rule. It stays off until you type a value.',
            'Salva a regra. Fica desativado até você digitar um valor.',
          ],
        },
      ],
    },
  ],

  sections: [
    // 1. What StockAI controls
    [
      {
        t: 'check',
        question: {
          q: [
            'Una orden espera aprobación. ¿Qué se puede hacer con ella mientras tanto?',
            'An order is waiting for approval. What can you do with it meanwhile?',
            'Um pedido espera aprovação. O que dá para fazer com ele nesse meio-tempo?',
          ],
          options: [
            ['Verla en Pedidos, pero no enviarla ni sacar su PDF', 'See it in Orders, but not send it or get its PDF', 'Vê-lo em Pedidos, mas não enviá-lo nem tirar o PDF'],
            ['Enviarla, porque aprobar es solo un aviso', 'Send it, because approval is only a notice', 'Enviá-lo, porque aprovar é só um aviso'],
            ['Nada: la orden todavía no existe', 'Nothing: the order does not exist yet', 'Nada: o pedido ainda não existe'],
          ],
          why: [
            'La orden ya existe y sus unidades cuentan como en camino. Lo que se frena es que salga hacia el proveedor.',
            'The order already exists and its units count as on the way. What is held back is its going out to the supplier.',
            'O pedido já existe e suas unidades contam como a caminho. O que fica retido é a saída para o fornecedor.',
          ],
        },
      },
    ],
    // 2. Turn on approvals
    [
      {
        t: 'tour',
        title: ['Agregar una regla', 'Adding a rule', 'Adicionar uma regra'],
        img: 'aprobaciones-02-regla',
        alt: [
          'Formulario para agregar una regla con valor desde el que se pide aprobación, límite de autoaprobación, bodega y proveedor',
          'Form to add a rule with the value from which approval is needed, self-approval limit, warehouse and supplier',
          'Formulário para adicionar uma regra com valor para pedir aprovação, limite de autoaprovação, depósito e fornecedor (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [2.3, 31.4, 31.0, 17.2], en: [2.3, 31.4, 31.0, 17.2] },
            label: ['Valor desde el que se pide aprobación', 'Value from which approval is needed', 'Valor a partir do qual se pede aprovação'],
            text: [
              'Aquí hay 2.000.000: toda orden de ese valor o más espera aprobación.',
              'Here it says 2,000,000: any order of that value or more waits for approval.',
              'Aqui está 2.000.000: todo pedido desse valor ou mais espera aprovação.',
            ],
          },
          {
            at: { es: [34.5, 31.4, 31.0, 28.0], en: [34.5, 31.4, 31.0, 28.0] },
            label: ['Límite de autoaprobación', 'Self-approval limit', 'Limite de autoaprovação'],
            text: [
              'Con 3.000.000, por debajo de ese valor quien pidió la orden puede aprobarla si también es aprobador. Tiene que ser mayor que el valor de la regla.',
              'With 3,000,000, below that value the requester may approve it if also an approver. It must be greater than the rule value.',
              'Com 3.000.000, abaixo desse valor quem pediu o pedido pode aprová-lo se também for aprovador. Precisa ser maior que o valor da regra.',
            ],
          },
          {
            at: { es: [2.3, 64.0, 31.0, 17.0], en: [2.3, 64.0, 31.0, 17.0] },
            label: ['Bodega y proveedor', 'Warehouse and supplier', 'Depósito e fornecedor'],
            text: [
              'Con «Todas» la regla vale para todo. Elige una bodega o un proveedor para acotarla.',
              'With "Any" the rule applies to everything. Pick a warehouse or a supplier to narrow it.',
              'Com «Todas» a regra vale para tudo. Escolha um depósito ou um fornecedor para restringi-la.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Intentas crear una regla pero nadie está marcado en Quién puede aprobar. ¿Qué pasa?',
            'You try to create a rule but nobody is ticked in Who can approve. What happens?',
            'Você tenta criar uma regra, mas ninguém está marcado em Quem pode aprovar. O que acontece?',
          ],
          options: [
            ['StockAI no deja crearla: congelaría todas las órdenes', 'StockAI will not let you create it: it would freeze every order', 'O StockAI não deixa criar: congelaria todos os pedidos'],
            ['Se crea, y el administrador aprueba por defecto', 'It is created, and the administrator approves by default', 'É criada, e o administrador aprova por padrão'],
            ['Se crea, pero queda pausada', 'It is created, but paused', 'É criada, mas fica pausada'],
          ],
          why: [
            'Sin aprobadores nadie podría liberar las órdenes que cumplen la regla. Por eso se marcan las personas primero, y se recomienda marcar al menos dos.',
            'Without approvers nobody could release orders that match the rule. That is why people are ticked first, and at least two are advised.',
            'Sem aprovadores ninguém poderia liberar os pedidos que cumprem a regra. Por isso as pessoas são marcadas primeiro, e recomenda-se marcar pelo menos duas.',
          ],
        },
      },
    ],
    // 3. Order value
    [
      {
        t: 'shot',
        img: 'panel-de-compras-03-carrito',
        alt: [
          'Barra del carrito del Panel de compras con dos productos aprobados y un total',
          'Cart bar of the Purchasing Panel with two approved products and a total',
          'Barra do carrinho do Painel de compras com dois produtos aprovados e um total (captura em espanhol)',
        ],
        caption: [
          'El total de la barra es la suma de cantidad por precio de cada línea. Es el número que la regla compara con su valor mínimo.',
          'The bar total is the sum of quantity times price of each line. It is the number the rule compares with its minimum value.',
          'O total da barra é a soma de quantidade vezes preço de cada linha. É o número que a regra compara com seu valor mínimo.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Una línea no tiene precio ni costo guardado en el producto y la regla pide aprobación desde 50.000. El resto de la orden suma 1.000. ¿Qué pasa?',
            'A line has no price and no stored cost on the product, and the rule asks for approval from 50,000. The rest of the order adds up to 1,000. What happens?',
            'Uma linha não tem preço nem custo guardado no produto, e a regra pede aprovação a partir de 50.000. O resto do pedido soma 1.000. O que acontece?',
          ],
          options: [
            ['Valor desconocido: necesita aprobación y nadie aprueba su propia orden', 'Unknown value: it needs approval and nobody approves their own order', 'Valor desconhecido: precisa de aprovação e ninguém aprova o próprio pedido'],
            ['No necesita aprobación: 1.000 es menor que 50.000', 'It needs no approval: 1,000 is below 50,000', 'Não precisa de aprovação: 1.000 é menor que 50.000'],
            ['La línea sin precio se valora en cero y se envía', 'The line without price is valued at zero and goes out', 'A linha sem preço é valorada em zero e sai'],
          ],
          why: [
            'Desconocido no es pequeño. Si hay cualquier regla que coincida con la bodega y el proveedor, la orden pide aprobación.',
            'Unknown is not small. If any rule matches the warehouse and supplier, the order asks for approval.',
            'Desconhecido não é pequeno. Se qualquer regra coincide com o depósito e o fornecedor, o pedido pede aprovação.',
          ],
        },
      },
    ],
    // 4. Request, decide, self-approve
    [
      {
        t: 'check',
        question: {
          q: [
            'Una regla pide aprobación desde 5.000 con límite de autoaprobación de 8.000. Quien compra, que también es aprobador, genera una orden de 7.400. ¿Qué puede hacer?',
            'A rule asks for approval from 5,000 with a self-approval limit of 8,000. The buyer, who is also an approver, generates an order of 7,400. What can they do?',
            'Uma regra pede aprovação a partir de 5.000 com limite de autoaprovação de 8.000. Quem compra, que também é aprovador, gera um pedido de 7.400. O que pode fazer?',
          ],
          options: [
            ['Pedir la aprobación y aprobarla él mismo', 'Request approval and approve it himself', 'Pedir a aprovação e aprová-la ele mesmo'],
            ['Enviarla directamente, sin pasar por la regla', 'Send it directly, skipping the rule', 'Enviá-lo direto, sem passar pela regra'],
            ['Solo esperar a que otra persona la apruebe', 'Only wait for someone else to approve it', 'Só esperar que outra pessoa o aprove'],
          ],
          why: [
            '7.400 está por debajo de 8.000, así que puede autoaprobarse. La orden igual pasó por la regla: no se salta, se resuelve.',
            '7,400 is below 8,000, so self-approval is allowed. The order still went through the rule: it is not skipped, it is resolved.',
            '7.400 está abaixo de 8.000, então pode se autoaprovar. O pedido passou pela regra do mesmo jeito: não é ignorada, é resolvida.',
          ],
        },
      },
    ],
    // 5. When the approver is away
    [
      {
        t: 'check',
        question: {
          q: [
            'Una aprobadora sale 18 meses de licencia y quiere delegar todo ese tiempo. ¿Puede?',
            'An approver goes on leave for 18 months and wants to delegate the whole time. Can she?',
            'Uma aprovadora sai de licença por 18 meses e quer delegar todo esse tempo. Ela pode?',
          ],
          options: [
            ['No: una delegación dura un año como máximo', 'No: a delegation lasts one year at most', 'Não: uma delegação dura no máximo um ano'],
            ['Sí, la delegación no tiene límite', 'Yes, a delegation has no limit', 'Sim, a delegação não tem limite'],
            ['Sí, pero solo si un administrador lo confirma cada mes', 'Yes, but only if an administrator confirms it every month', 'Sim, mas só se um administrador confirmar todo mês'],
          ],
          why: [
            'Va entre dos fechas, termina sola el último día y se puede anular antes. Al vencer el año, hay que crear otra.',
            'It runs between two dates, ends by itself on the last day and can be cancelled earlier. When the year ends, create another.',
            'Vai entre duas datas, termina sozinha no último dia e pode ser anulada antes. Ao vencer o ano, crie outra.',
          ],
        },
      },
    ],
    // 6. Cost centers and chains
    [
      {
        t: 'tour',
        title: ['Armar una cadena de aprobación', 'Building an approval chain', 'Montar uma cadeia de aprovação'],
        img: 'aprobaciones-03-cadena',
        alt: [
          'Formulario de agregar una cadena con nombre, centro de costo, un tramo y dos niveles de aprobación',
          'Form to add a chain with a name, cost center, one band and two approval levels',
          'Formulário para adicionar uma cadeia com nome, centro de custo, uma faixa e dois níveis de aprovação (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [50.7, 8.4, 47.4, 15.8], en: [50.7, 8.6, 47.4, 13.3] },
            label: ['Centro de costo', 'Cost center', 'Centro de custo (Centro de costo)'],
            text: [
              'Sin elegir uno, la cadena es la de por defecto y no se puede cambiar después.',
              'If you pick none, it is the default chain, and that cannot be changed later.',
              'Sem escolher um, a cadeia é a padrão e isso não pode ser mudado depois.',
            ],
          },
          {
            at: { es: [3.5, 31.8, 93.0, 9.6], en: [3.5, 30.0, 93.0, 9.7] },
            label: ['Desde este monto', 'From this amount', 'A partir deste valor (Desde este monto)'],
            text: [
              'Cada tramo empieza en un valor. Aquí el tramo vale desde 5.000.000.',
              'Each band starts at a value. Here the band applies from 5,000,000.',
              'Cada faixa começa em um valor. Aqui a faixa vale a partir de 5.000.000.',
            ],
          },
          {
            at: { es: [3.5, 43.8, 93.0, 40.0], en: [3.5, 42.3, 93.0, 38.0] },
            label: ['Niveles', 'Levels', 'Níveis'],
            text: [
              'Nivel 1 es un rol analista o superior y nivel 2 un rol administrador. Se firman en orden, y se agregan más con Agregar nivel.',
              'Level 1 is an analyst role or above and level 2 an admin role. They sign in order, and more are added with Add level.',
              'O nível 1 é um papel de analista ou superior e o nível 2 um papel de administrador. Assinam em ordem, e mais níveis entram com Adicionar nível.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'En una cadena de dos niveles, quien pidió la orden también cumple el nivel 1. ¿Puede firmar ese nivel?',
            'In a two-level chain, the person who requested the order also meets level 1. Can they sign that level?',
            'Em uma cadeia de dois níveis, quem pediu o pedido também cumpre o nível 1. Pode assinar esse nível?',
          ],
          options: [
            ['No: quien pide nunca aprueba un nivel', 'No: the requester never approves a level', 'Não: quem pede nunca aprova um nível'],
            ['Sí, si firma antes que los demás', 'Yes, if they sign before the others', 'Sim, se assinar antes dos outros'],
            ['Sí, pero solo el nivel 1', 'Yes, but only level 1', 'Sim, mas só o nível 1'],
          ],
          why: [
            'Cada nivel es una mirada distinta. Tampoco nadie aprueba dos niveles de la misma orden.',
            'Each level is a different pair of eyes. Nobody approves two levels of the same order either.',
            'Cada nível é um olhar diferente. Ninguém aprova dois níveis do mesmo pedido.',
          ],
        },
      },
    ],
    // 7. Budgets
    [
      {
        t: 'tour',
        title: ['Crear un presupuesto', 'Creating a budget', 'Criar um orçamento'],
        img: 'panel-de-compras-05-presupuesto',
        alt: [
          'Formulario del presupuesto de compras con periodo, monto, alcance, nota y casilla de tope duro',
          'Purchase budget form with period, amount, scope, note and hard cap checkbox',
          'Formulário do orçamento de compras com período, valor, alcance, observação e caixa de teto rígido (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [2.1, 27.5, 95.8, 13.0], en: [2.1, 27.5, 95.8, 13.0] },
            label: ['Periodo', 'Period', 'Período'],
            text: [
              'Un mes, un trimestre o un rango propio, y un día cualquiera de ese periodo.',
              'A month, a quarter or your own range, and any day in that period.',
              'Um mês, um trimestre ou um intervalo próprio, e um dia qualquer desse período.',
            ],
          },
          {
            at: { es: [2.1, 44.4, 95.8, 12.8], en: [2.1, 44.4, 95.8, 12.8] },
            label: ['Monto y alcance', 'Amount and scope', 'Valor e alcance'],
            text: [
              'El monto del periodo y a qué aplica: toda la empresa, una bodega, un proveedor, una categoría o un centro de costo.',
              'The amount for the period and what it applies to: the whole company, a warehouse, a supplier, a category or a cost center.',
              'O valor do período e a que se aplica: toda a empresa, um depósito, um fornecedor, uma categoria ou um centro de custo.',
            ],
          },
          {
            at: { es: [2.1, 76.0, 54.0, 9.0], en: [2.1, 76.0, 50.0, 9.0] },
            label: ['Tope duro', 'Hard cap', 'Teto rígido (Tope duro)'],
            text: [
              'Sin marcar, el presupuesto avisa y registra. Marcado, un pedido que no cabe se rechaza salvo autorización de un administrador con motivo.',
              'Unticked, the budget warns and records. Ticked, an order that does not fit is refused unless an administrator overrides it with a reason.',
              'Sem marcar, o orçamento avisa e registra. Marcado, um pedido que não cabe é recusado, salvo autorização de um administrador com motivo.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un presupuesto con tope duro tiene 4.200 disponibles. Llega un pedido de 5.000 hecho con una llave de API. ¿Qué pasa?',
            'A budget with a hard cap has 4,200 left. An order of 5,000 comes in made with an API key. What happens?',
            'Um orçamento com teto rígido tem 4.200 disponíveis. Chega um pedido de 5.000 feito com uma chave de API. O que acontece?',
          ],
          options: [
            ['Se rechaza: una llave de API no puede autorizar el exceso', 'It is refused: an API key cannot override the excess', 'É recusado: uma chave de API não pode autorizar o excesso'],
            ['Se acepta y el exceso queda registrado', 'It is accepted and the excess is recorded', 'É aceito e o excesso fica registrado'],
            ['Se acepta por 4.200 y se corta el resto', 'It is accepted for 4,200 and the rest is cut', 'É aceito por 4.200 e o resto é cortado'],
          ],
          why: [
            'Con tope duro solo un administrador puede autorizar el exceso, con un motivo escrito. Una llave de API no puede.',
            'With a hard cap only an administrator can override the excess, with a written reason. An API key cannot.',
            'Com teto rígido só um administrador pode autorizar o excesso, com um motivo escrito. Uma chave de API não pode.',
          ],
        },
      },
    ],
    // 8. Cash, payments and record
    [
      {
        t: 'tour',
        title: ['Dónde queda el registro', 'Where the record lives', 'Onde fica o registro'],
        img: 'actividad-03-auditoria',
        alt: [
          'Pestaña Auditoría de Qué ha pasado con filtros, botón de exportar CSV y la tabla de quién hizo qué',
          'Audit trail tab of What happened with filters, an export CSV button and the table of who did what',
          'Aba Auditoria de O que aconteceu com filtros, botão de exportar CSV e a tabela de quem fez o quê (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [16.7, 17.6, 71.5, 3.8], en: [16.7, 17.6, 74.6, 3.8] },
            label: ['Filtros', 'Filters', 'Filtros'],
            text: [
              'Por objeto, acción, persona, resultado y fechas, para encontrar quién autorizó qué.',
              'By object, action, person, result and dates, to find who authorized what.',
              'Por objeto, ação, pessoa, resultado e datas, para achar quem autorizou o quê.',
            ],
          },
          {
            at: { es: [90.7, 22.3, 7.8, 3.6], en: [91.4, 22.3, 7.1, 3.6] },
            label: ['Exportar CSV', 'Export CSV', 'Exportar CSV'],
            text: [
              'Descarga lo filtrado, por ejemplo para una revisión con auditores.',
              'Downloads the filtered rows, for example for a review with auditors.',
              'Baixa o filtrado, por exemplo para uma revisão com auditores.',
            ],
          },
          {
            at: { es: [27.9, 27.7, 13.8, 35.0], en: [27.4, 27.7, 13.8, 35.0] },
            label: ['Quién', 'Who', 'Quem (Quién)'],
            text: [
              'La persona que hizo cada cambio, con la hora exacta en la columna de la izquierda.',
              'The person who made each change, with the exact time in the column on the left.',
              'A pessoa que fez cada mudança, com a hora exata na coluna da esquerda.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un proveedor tiene como plazo de pago «a convenir». ¿Cómo cuenta su parte en una compra nueva dentro del panel de caja?',
            'A supplier has "to be agreed" as its payment term. How does its part count in a new purchase in the cash panel?',
            'Um fornecedor tem como prazo de pagamento «a combinar». Como sua parte conta em uma compra nova no painel de caixa?',
          ],
          options: [
            ['Como de contado', 'As cash on delivery', 'Como à vista'],
            ['Con 30 días de crédito', 'With 30 days of credit', 'Com 30 dias de crédito'],
            ['No cuenta', 'It does not count', 'Não conta'],
          ],
          why: [
            'StockAI no adivina plazos que no puede leer. Lo ya enviado se lista aparte, y lo nuevo se cuenta de contado. Escribir el plazo en la ficha lo corrige.',
            'StockAI does not guess terms it cannot read. What was already sent is listed apart, and the new purchase counts as cash. Writing the term on the record fixes it.',
            'O StockAI não adivinha prazos que não consegue ler. O já enviado é listado à parte, e o novo conta como à vista. Escrever o prazo na ficha corrige.',
          ],
        },
      },
    ],
  ],

  practice: [
    {
      t: 'guide',
      title: ['Encender las aprobaciones', 'Turn on approvals', 'Ligar as aprovações'],
      goal: [
        'Quieres que toda orden de 2.000.000 o más espere a un aprobador, y que las menores a 3.000.000 se las pueda aprobar quien las pide.',
        'You want every order of 2,000,000 or more to wait for an approver, and those under 3,000,000 to be approvable by the requester.',
        'Você quer que todo pedido de 2.000.000 ou mais espere um aprovador, e que os abaixo de 3.000.000 possam ser aprovados por quem pede.',
      ],
      steps: [
        {
          img: 'aprobaciones-01-pantalla',
          alt: ['Pantalla de aprobación de órdenes', 'Order approval screen', 'Tela de aprovação de pedidos (captura em espanhol)'],
          ask: ['Primero, elige a una persona que pueda aprobar.', 'First, choose a person who can approve.', 'Primeiro, escolha uma pessoa que possa aprovar.'],
          at: { es: [33.7, 22.7, 12.0, 3.2], en: [33.7, 22.7, 12.0, 3.2] },
          hint: ['Son las casillas de la tarjeta de arriba, junto a cada nombre.', 'They are the boxes of the top card, next to each name.', 'São as caixas do cartão de cima, ao lado de cada nome.'],
          done: ['Sin aprobadores marcados, StockAI no te dejaría crear la regla.', 'With no approvers ticked, StockAI would not let you create the rule.', 'Sem aprovadores marcados, o StockAI não deixaria criar a regra.'],
        },
        {
          img: 'aprobaciones-01-pantalla',
          alt: ['Pantalla de aprobación de órdenes', 'Order approval screen', 'Tela de aprovação de pedidos (captura em espanhol)'],
          ask: ['Escribe desde qué valor se pide aprobación.', 'Type from what value approval is requested.', 'Digite a partir de que valor se pede aprovação.'],
          at: { es: [33.8, 43.3, 15.5, 6.0], en: [33.8, 43.3, 15.5, 6.0] },
          hint: ['Es el primer campo de la tarjeta Reglas, a la izquierda.', 'It is the first field of the Rules card, on the left.', 'É o primeiro campo do cartão Regras, à esquerda.'],
          done: ['Toda orden de ese valor o más esperará aprobación.', 'Any order of that value or more will wait for approval.', 'Todo pedido desse valor ou mais esperará aprovação.'],
        },
        {
          img: 'aprobaciones-02-regla',
          alt: ['Formulario de regla con valores escritos', 'Rule form with values typed', 'Formulário de regra com valores digitados (captura em espanhol)'],
          ask: ['Pon el límite hasta el cual quien pide puede aprobar.', 'Set the limit up to which the requester may approve.', 'Defina o limite até o qual quem pede pode aprovar.'],
          at: { es: [34.5, 31.4, 31.0, 17.2], en: [34.5, 31.4, 31.0, 17.2] },
          hint: ['Es el campo del medio, marcado como opcional.', 'It is the middle field, marked optional.', 'É o campo do meio, marcado como opcional.'],
          done: ['Tiene que ser mayor que el valor de la regla; por debajo de él se puede autoaprobar.', 'It must be greater than the rule value; below it, self-approval is allowed.', 'Precisa ser maior que o valor da regra; abaixo dele pode haver autoaprovação.'],
        },
        {
          img: 'aprobaciones-02-regla',
          alt: ['Formulario de regla con valores escritos', 'Rule form with values typed', 'Formulário de regra com valores digitados (captura em espanhol)'],
          ask: ['Guarda la regla.', 'Save the rule.', 'Salve a regra.'],
          at: { es: [2.4, 85.0, 13.9, 9.3], en: [2.4, 85.0, 10.2, 9.3] },
          hint: ['Es el botón blanco al pie de la tarjeta.', 'It is the white button at the foot of the card.', 'É o botão branco no pé do cartão.'],
          done: ['La pantalla pasa a decir que las aprobaciones están activas.', 'The screen now says approvals are active.', 'A tela passa a dizer que as aprovações estão ativas.'],
        },
      ],
      outcome: [
        'Las órdenes grandes esperan una firma y las medianas fluyen sin que nadie se salte el control.',
        'Large orders wait for a signature and medium ones flow without anyone skipping the control.',
        'Os pedidos grandes esperam uma assinatura e os médios fluem sem que ninguém ignore o controle.',
      ],
    },
    {
      t: 'guide',
      title: ['Un presupuesto con tope duro', 'A budget with a hard cap', 'Um orçamento com teto rígido'],
      goal: [
        'La empresa no puede pasarse del gasto del mes. Crea un presupuesto que rechace lo que no cabe.',
        'The company cannot exceed this month\'s spending. Create a budget that refuses what does not fit.',
        'A empresa não pode passar do gasto do mês. Crie um orçamento que recuse o que não cabe.',
      ],
      steps: [
        {
          img: 'panel-de-compras-05-presupuesto',
          alt: ['Tarjeta del presupuesto de compras', 'Purchase budget card', 'Cartão do orçamento de compras (captura em espanhol)'],
          ask: ['Empieza un presupuesto nuevo.', 'Start a new budget.', 'Comece um orçamento novo.'],
          at: { es: [83.0, 4.6, 15.0, 7.7], en: [87.0, 4.6, 11.0, 7.7] },
          hint: ['Es el botón verde arriba a la derecha de la tarjeta.', 'It is the green button at the top right of the card.', 'É o botão verde no alto à direita do cartão.'],
          done: ['Se abre el formulario con periodo, monto y alcance.', 'The form opens with period, amount and scope.', 'O formulário abre com período, valor e alcance.'],
        },
        {
          img: 'panel-de-compras-05-presupuesto',
          alt: ['Formulario del presupuesto', 'Budget form', 'Formulário do orçamento (captura em espanhol)'],
          ask: ['Escribe cuánto quieres gastar en el periodo.', 'Type how much you want to spend in the period.', 'Digite quanto você quer gastar no período.'],
          at: { es: [2.1, 44.4, 47.4, 12.8], en: [2.1, 44.4, 47.4, 12.8] },
          hint: ['Es el campo vacío de la izquierda, bajo el periodo.', 'It is the empty field on the left, under the period.', 'É o campo vazio à esquerda, abaixo do período.'],
          done: ['Ese monto es contra el que se mide lo recibido y lo que va en camino.', 'That amount is what received and on-the-way orders are measured against.', 'Esse valor é contra o qual se mede o recebido e o que vem a caminho.'],
        },
        {
          img: 'panel-de-compras-05-presupuesto',
          alt: ['Formulario del presupuesto', 'Budget form', 'Formulário do orçamento (captura em espanhol)'],
          ask: ['Haz que el límite sea firme y no solo un aviso.', 'Make the limit firm, not just a warning.', 'Faça com que o limite seja firme e não só um aviso.'],
          at: { es: [2.1, 76.0, 54.0, 9.0], en: [2.1, 76.0, 50.0, 9.0] },
          hint: ['Es la casilla con la explicación sobre un administrador y un motivo.', 'It is the checkbox with the note about an administrator and a reason.', 'É a caixa com a explicação sobre um administrador e um motivo.'],
          done: ['Con tope duro, un pedido que no cabe se rechaza salvo autorización con motivo.', 'With a hard cap, an order that does not fit is refused unless overridden with a reason.', 'Com teto rígido, um pedido que não cabe é recusado, salvo autorização com motivo.'],
        },
        {
          img: 'panel-de-compras-05-presupuesto',
          alt: ['Formulario del presupuesto', 'Budget form', 'Formulário do orçamento (captura em espanhol)'],
          ask: ['Guarda el presupuesto.', 'Save the budget.', 'Salve o orçamento.'],
          at: { es: [2.2, 87.2, 6.9, 7.9], en: [2.2, 87.2, 5.0, 7.9] },
          hint: ['Es el botón verde abajo a la izquierda, junto a Cancelar.', 'It is the green button at the bottom left, next to Cancel.', 'É o botão verde embaixo à esquerda, ao lado de Cancelar.'],
          done: ['Queda un presupuesto vigente y los pedidos nuevos se miden contra él.', 'A budget is now in force and new orders are measured against it.', 'Fica um orçamento vigente e os pedidos novos são medidos contra ele.'],
        },
      ],
      outcome: [
        'Un tope firme: el exceso solo pasa con nombre y motivo en el registro.',
        'A firm cap: any excess only passes with a name and a reason in the record.',
        'Um teto firme: o excesso só passa com nome e motivo no registro.',
      ],
    },
    { t: 'sim', sim: 'approval' },
    {
      t: 'order',
      title: ['El camino de una aprobación', 'The path of an approval', 'O caminho de uma aprovação'],
      prompt: [
        'Ordena lo que ocurre desde que se genera una orden que cumple una regla.',
        'Put in order what happens from the moment an order that matches a rule is generated.',
        'Ordene o que acontece desde que um pedido que cumpre uma regra é gerado.',
      ],
      items: [
        ['Quien compra genera la orden y ve que necesita aprobación', 'The buyer generates the order and sees it needs approval', 'Quem compra gera o pedido e vê que precisa de aprovação'],
        ['Pulsa Pedir aprobación y el botón pasa a Esperando aprobación', 'They press request approval and the button changes to awaiting approval', 'Aperta pedir aprovação e o botão passa a aguardando aprovação'],
        ['El aprobador abre Pedidos y lee el monto y los proveedores', 'The approver opens Orders and reads the amount and suppliers', 'O aprovador abre Pedidos e lê o valor e os fornecedores'],
        ['Aprueba, o rechaza con un motivo', 'They approve, or refuse with a reason', 'Aprova, ou recusa com um motivo'],
        ['Quien la pidió recibe un correo y la envía al proveedor', 'The requester gets an email and sends it to the supplier', 'Quem pediu recebe um e-mail e o envia ao fornecedor'],
        ['La decisión queda en Qué ha pasado', 'The decision stays in What happened', 'A decisão fica em O que aconteceu'],
      ],
      why: [
        'Aprobar solo libera la orden: alguien tiene que enviarla después. Y todo queda con nombre y hora.',
        'Approving only releases the order: someone must send it afterwards. And everything stays with a name and a time.',
        'Aprovar só libera o pedido: alguém precisa enviá-lo depois. E tudo fica com nome e hora.',
      ],
    },
    {
      t: 'match',
      title: ['Cada control con su función', 'Each control with its job', 'Cada controle com sua função'],
      prompt: [
        'Une cada concepto con lo que hace.',
        'Pair each concept with what it does.',
        'Una cada conceito ao que faz.',
      ],
      pairs: [
        [
          ['Aprobación', 'Approval', 'Aprovação'],
          ['Decide si una orden ya creada puede salir al proveedor', 'Decides whether an order already created can go to the supplier', 'Decide se um pedido já criado pode sair para o fornecedor'],
        ],
        [
          ['Presupuesto', 'Budget', 'Orçamento'],
          ['Mira, al crear la orden, si cabe en lo que quieres gastar', 'Checks, when the order is created, whether it fits what you want to spend', 'Olha, ao criar o pedido, se cabe no que você quer gastar'],
        ],
        [
          ['Tope duro', 'Hard cap', 'Teto rígido'],
          ['Rechaza lo que no cabe salvo autorización con motivo', 'Refuses what does not fit unless overridden with a reason', 'Recusa o que não cabe, salvo autorização com motivo'],
        ],
        [
          ['Centro de costo', 'Cost center', 'Centro de custo'],
          ['Un lugar desde el que se gasta, como una sucursal', 'A place spending comes from, such as a branch', 'Um lugar de onde se gasta, como uma filial'],
        ],
        [
          ['Cadena', 'Chain', 'Cadeia'],
          ['Varios niveles de firma según el monto', 'Several signing levels according to the amount', 'Vários níveis de assinatura conforme o valor'],
        ],
      ],
      why: [
        'La aprobación controla la salida de una orden; el presupuesto controla la suma de lo pedido. Se complementan.',
        'Approval controls an order going out; the budget controls the sum of what is ordered. They complement each other.',
        'A aprovação controla a saída de um pedido; o orçamento controla a soma do pedido. Complementam-se.',
      ],
    },
    {
      t: 'sort',
      title: ['¿Qué control es?', 'Which control is it?', 'Que controle é?'],
      prompt: [
        'Pon cada dato en el control al que pertenece.',
        'Put each item in the control it belongs to.',
        'Coloque cada dado no controle a que pertence.',
      ],
      buckets: [
        ['Reglas de aprobación', 'Approval rules', 'Regras de aprovação'],
        ['Presupuesto', 'Budget', 'Orçamento'],
        ['Panel de caja', 'Cash panel', 'Painel de caixa'],
      ],
      items: [
        {
          text: ['Valor desde el que se pide aprobación', 'Value from which approval is needed', 'Valor a partir do qual se pede aprovação'],
          bucket: 0,
          why: ['Es el umbral de la regla.', 'It is the rule threshold.', 'É o limite da regra.'],
        },
        {
          text: ['Límite de autoaprobación', 'Self-approval limit', 'Limite de autoaprovação'],
          bucket: 0,
          why: ['Marca hasta dónde quien pide puede aprobar.', 'It marks how far the requester may approve.', 'Marca até onde quem pede pode aprovar.'],
        },
        {
          text: ['Tope duro', 'Hard cap', 'Teto rígido'],
          bucket: 1,
          why: ['Es una opción del presupuesto.', 'It is a budget option.', 'É uma opção do orçamento.'],
        },
        {
          text: ['Recibido y en camino contra el monto', 'Received and on the way against the amount', 'Recebido e a caminho contra o valor'],
          bucket: 1,
          why: ['Así se calcula lo que queda del presupuesto.', 'That is how what remains of the budget is calculated.', 'É assim que se calcula o que resta do orçamento.'],
        },
        {
          text: ['Caja disponible', 'Available cash', 'Caixa disponível'],
          bucket: 2,
          why: ['Es lo que escribes para ver si la compra cabe en 30 días.', 'It is what you type to see whether the purchase fits in 30 days.', 'É o que você digita para ver se a compra cabe em 30 dias.'],
        },
        {
          text: ['Días de crédito de cada proveedor', 'Credit days of each supplier', 'Dias de crédito de cada fornecedor'],
          bucket: 2,
          why: ['Con ellos se fecha cuándo vence cada orden enviada.', 'They date when each sent order falls due.', 'Com eles se data quando cada pedido enviado vence.'],
        },
      ],
    },
  ],
}
