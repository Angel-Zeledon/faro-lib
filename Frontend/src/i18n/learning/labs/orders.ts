import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['La pantalla Pedidos', 'The Orders screen', 'A tela Pedidos'],
      img: 'pedidos-01-lista',
      alt: [
        'Lista de órdenes de compra con su estado de recepción y los botones de cada fila',
        'List of purchase orders with their reception status and the buttons on each row',
        'Lista de pedidos de compra com o estado de recebimento e os botões de cada linha (captura em espanhol)',
      ],
      points: [
        {
          at: { es: [62.5, 15.4, 6.9, 2.9], en: [62.2, 15.4, 9.7, 2.9] },
          label: ['Por recibir', 'Awaiting reception', 'A receber (Por recibir)'],
          text: [
            'Cuenta todas las órdenes abiertas de la empresa, aunque filtres la tabla.',
            'Counts every open order in the company, even if you filter the table.',
            'Conta todos os pedidos abertos da empresa, mesmo que você filtre a tabela.',
          ],
        },
        {
          at: { es: [69.7, 14.9, 29.0, 3.7], en: [72.6, 14.9, 26.0, 3.7] },
          label: ['Importar, exportar y crear', 'Import, export and create', 'Importar, exportar e criar'],
          text: [
            'Tres formas de que nazca una orden o de llevarla a tu sistema: importar desde un archivo, exportar al ERP y crear una a mano.',
            'Three ways to bring an order in or take it to your system: import from a file, export to the ERP and create one by hand.',
            'Três formas de trazer um pedido ou levá-lo ao seu sistema: importar de um arquivo, exportar para o ERP e criar um à mão.',
          ],
        },
        {
          at: { es: [16.7, 26.0, 22.0, 3.3], en: [16.7, 26.0, 19.6, 3.3] },
          label: ['Filtros de pago', 'Payment filters', 'Filtros de pagamento'],
          text: [
            'Todas, sin pagar, pagadas y canceladas. Sin pagar muestra solo las órdenes enviadas que debes.',
            'All, unpaid, paid and cancelled. Unpaid shows only sent orders that you owe.',
            'Todas, não pagas, pagas e canceladas. Não pagas mostra só os pedidos enviados que você deve.',
          ],
        },
        {
          at: { es: [60.5, 32.0, 6.5, 52.0], en: [58.5, 32.0, 6.0, 52.0] },
          label: ['Valor total', 'Total value', 'Valor total'],
          text: [
            'Suma lo que se pudo valorar de cada orden. Esta pantalla muestra órdenes de ejemplo.',
            'Adds up what could be valued in each order. This screen shows sample orders.',
            'Soma o que foi possível valorar em cada pedido. Esta tela mostra pedidos de exemplo.',
          ],
        },
        {
          at: { es: [67.0, 37.5, 29.0, 3.5], en: [64.0, 36.8, 33.0, 3.5] },
          label: ['Recepción y acciones de la fila', 'Reception and row actions', 'Recebimento e ações da linha'],
          text: [
            'El estado dice qué llegó. A su lado están registrar la llegada, enviar y más acciones.',
            'The status says what arrived. Next to it are log arrival, send and more actions.',
            'O estado diz o que chegou. Ao lado estão registrar chegada, enviar e mais ações.',
          ],
        },
      ],
    },
  ],

  sections: [
    // 1. Life of an order
    [
      {
        t: 'check',
        question: {
          q: [
            'Descargaste la orden del Panel y se la mandaste al proveedor desde tu propio WhatsApp. ¿Sus unidades cuentan como en camino?',
            'You downloaded the order from the Panel and sent it to the supplier from your own WhatsApp. Do its units count as on the way?',
            'Você baixou o pedido do Painel e o mandou ao fornecedor pelo seu próprio WhatsApp. As unidades contam como a caminho?',
          ],
          options: [
            ['Sí, toda orden guardada cuenta como en camino', 'Yes, every saved order counts as on the way', 'Sim, todo pedido salvo conta como a caminho'],
            ['No, solo cuentan las enviadas desde StockAI', 'No, only orders sent from StockAI count', 'Não, só contam os enviados pelo StockAI'],
            ['Solo cuentan cuando llega la primera unidad', 'They count only when the first unit arrives', 'Só contam quando chega a primeira unidade'],
          ],
          why: [
            'Las unidades en camino se descuentan de lo que StockAI sugiere comprar. Lo que cambia es que esa orden no entra al calendario de pagos.',
            'On-the-way units are subtracted from what StockAI suggests buying. What changes is that this order does not enter the payment calendar.',
            'As unidades a caminho são descontadas do que o StockAI sugere comprar. O que muda é que esse pedido não entra no calendário de pagamentos.',
          ],
        },
      },
    ],
    // 2. Read the table
    [
      {
        t: 'tour',
        title: ['Marcas de una fila', 'Marks on a row', 'Marcas de uma linha'],
        img: 'pedidos-01-lista',
        alt: [
          'Tabla de órdenes con las columnas Urgentes, Próximos y Valor total y una orden con cambio propuesto',
          'Orders table with the Urgent, Upcoming and Total value columns and an order with a proposed change',
          'Tabela de pedidos com as colunas Urgentes, Próximos e Valor total e um pedido com mudança proposta (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [42.9, 32.0, 8.3, 52.0], en: [42.2, 32.0, 7.5, 52.0] },
            label: ['Urgentes y Próximos', 'Urgent and Upcoming', 'Urgentes e Próximos'],
            text: [
              'Cuántas líneas estaban en Pedir YA y en Pedir pronto cuando se hizo la orden.',
              'How many lines were in Order now and Order soon when the order was made.',
              'Quantas linhas estavam em Pedir já e em Pedir em breve quando o pedido foi feito.',
            ],
          },
          {
            at: { es: [60.5, 32.0, 6.5, 52.0], en: [58.5, 32.0, 6.0, 52.0] },
            label: ['Valor total', 'Total value', 'Valor total'],
            text: [
              'Si faltara algún costo, la cifra llevaría «≥» delante: por lo menos.',
              'If a cost were missing, the figure would carry "≥" in front: at least.',
              'Se faltasse algum custo, o número viria com «≥» na frente: pelo menos.',
            ],
          },
          {
            at: { es: [67.0, 46.2, 20.0, 2.9], en: [77.0, 48.5, 19.4, 2.9] },
            label: ['Cambio propuesto', 'Change proposed', 'Mudança proposta (Cambio propuesto)'],
            text: [
              'El proveedor respondió con otra fecha o cantidad: 1 línea por decidir y 1 sin entregar.',
              'The supplier answered with another date or quantity: 1 line to decide and 1 not delivered.',
              'O fornecedor respondeu com outra data ou quantidade: 1 linha por decidir e 1 sem entregar.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'En la columna Valor total ves «≥ 1.200» y debajo «Líneas sin costo unitario: 2». ¿Qué significa?',
            'In Total value you see "≥ 1,200" and below it "Lines without unit cost: 2". What does it mean?',
            'Na coluna Valor total você vê «≥ 1.200» e embaixo «Linhas sem custo unitário: 2». O que significa?',
          ],
          options: [
            ['La orden vale por lo menos 1.200: dos líneas no se pudieron valorar', 'The order is worth at least 1,200: two lines could not be valued', 'O pedido vale pelo menos 1.200: duas linhas não puderam ser valoradas'],
            ['La orden vale exactamente 1.200', 'The order is worth exactly 1,200', 'O pedido vale exatamente 1.200'],
            ['La orden vale 1.200 menos dos descuentos', 'The order is worth 1,200 minus two discounts', 'O pedido vale 1.200 menos dois descontos'],
          ],
          why: [
            'El signo «≥» se lee «por lo menos». Una raya, en cambio, significa que ninguna línea se pudo valorar, no que valga cero.',
            'The "≥" sign reads "at least". A dash, on the other hand, means no line could be valued, not that it is worth zero.',
            'O sinal «≥» se lê «pelo menos». Um traço, por outro lado, significa que nenhuma linha pôde ser valorada, não que valha zero.',
          ],
        },
      },
    ],
    // 3. Create by hand
    [
      {
        t: 'tour',
        title: ['El formulario de nueva orden', 'The new order form', 'O formulário de novo pedido'],
        img: 'pedidos-05-nueva-orden',
        alt: [
          'Ventana de nueva orden de compra con proveedor, bodega, producto, cantidad, costo y moneda',
          'New purchase order window with supplier, warehouse, product, quantity, cost and currency',
          'Janela de novo pedido de compra com fornecedor, depósito, produto, quantidade, custo e moeda (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [32.3, 37.6, 35.4, 6.5], en: [32.3, 36.8, 35.4, 6.2] },
            label: ['Proveedor', 'Supplier', 'Fornecedor (Proveedor)'],
            text: [
              'La orden es de un proveedor registrado. Sin proveedores no se puede crear.',
              'The order is for a registered supplier. Without suppliers you cannot create one.',
              'O pedido é de um fornecedor cadastrado. Sem fornecedores não dá para criar.',
            ],
          },
          {
            at: { es: [32.3, 53.7, 35.4, 8.0], en: [32.3, 52.8, 35.4, 8.0] },
            label: ['Producto, cantidad, costo y moneda', 'Product, quantity, cost and currency', 'Produto, quantidade, custo e moeda'],
            text: [
              'Una fila por producto. El código no se valida: revísalo antes de crear.',
              'One row per product. The code is not checked: review it before creating.',
              'Uma linha por produto. O código não é validado: revise antes de criar.',
            ],
          },
          {
            at: { es: [60.9, 67.3, 6.8, 3.8], en: [60.7, 66.2, 7.0, 3.9] },
            label: ['Crear orden', 'Create order', 'Criar pedido (Crear orden)'],
            text: [
              'Guarda la orden con el siguiente número OC.',
              'Saves the order with the next OC number.',
              'Salva o pedido com o próximo número OC.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Dejas vacío el costo unitario de una línea. ¿Qué dirá el documento del proveedor en esa línea?',
            'You leave the unit cost of a line empty. What will the supplier document say on that line?',
            'Você deixa vazio o custo unitário de uma linha. O que o documento do fornecedor dirá nessa linha?',
          ],
          options: [
            ['«A convenir»', '"To be agreed"', '«A combinar»'],
            ['Cero', 'Zero', 'Zero'],
            ['El costo del último pedido', 'The cost of the last order', 'O custo do último pedido'],
          ],
          why: [
            'Dejarlo vacío es honesto, pero no evita un control: para las aprobaciones y presupuestos se valora con el costo de la ficha del producto.',
            'Leaving it empty is honest, but it does not avoid a control: for approvals and budgets it is valued with the cost on the product record.',
            'Deixar vazio é honesto, mas não evita um controle: para aprovações e orçamentos usa-se o custo da ficha do produto.',
          ],
        },
      },
    ],
    // 4. Send by email and WhatsApp
    [
      {
        t: 'tour',
        title: ['Antes de enviar', 'Before sending', 'Antes de enviar'],
        img: 'pedidos-04-enviar',
        alt: [
          'Ventana que pregunta si enviar la orden a los proveedores, con la casilla de pedir confirmación',
          'Window asking whether to send the order to the suppliers, with the ask-to-confirm checkbox',
          'Janela que pergunta se deve enviar o pedido aos fornecedores, com a caixa de pedir confirmação (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [37.1, 43.0, 17.0, 2.3], en: [37.1, 43.0, 17.0, 2.3] },
            label: ['A quién se envía', 'Who it goes to', 'Para quem vai'],
            text: [
              'Aquí el aviso nombra al proveedor que recibirá la orden. Si hay otros sin datos de contacto, también los nombra.',
              'The notice names the supplier that will receive the order. If others have no contact data, it names them too.',
              'O aviso nomeia o fornecedor que receberá o pedido. Se outros não tiverem contato, também os nomeia.',
            ],
          },
          {
            at: { es: [37.1, 47.4, 26.5, 6.4], en: [37.1, 47.4, 23.8, 6.4] },
            label: ['Pedir confirmación al proveedor', 'Ask the supplier to confirm', 'Pedir confirmação ao fornecedor (Pedir confirmación al proveedor)'],
            text: [
              'Cada proveedor recibe un enlace seguro para confirmar cantidades y fechas, sin crear cuenta.',
              'Each supplier gets a secure link to confirm quantities and dates, without an account.',
              'Cada fornecedor recebe um link seguro para confirmar quantidades e datas, sem criar conta.',
            ],
          },
          {
            at: { es: [51.6, 56.2, 11.3, 4.3], en: [52.8, 56.2, 10.0, 4.3] },
            label: ['Cancelar o Enviar', 'Cancel or Send', 'Cancelar ou Enviar'],
            text: [
              'Hasta tocar Enviar no sale nada. Después, la fila dice por cuál canal salió a cada proveedor.',
              'Nothing leaves until you tap Send. Afterwards, the row says which channel each supplier got.',
              'Nada sai até tocar em Enviar. Depois, a linha diz por qual canal saiu para cada fornecedor.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un proveedor de la orden tiene solo teléfono, sin correo ni WhatsApp cargados. ¿Qué pasa al enviar?',
            'One supplier on the order has only a phone, with no email or WhatsApp saved. What happens when you send?',
            'Um fornecedor do pedido tem só telefone, sem e-mail nem WhatsApp cadastrados. O que acontece ao enviar?',
          ],
          options: [
            ['Se omite y la fila dice que no tenía datos de contacto', 'It is skipped and the row says it had no contact data', 'É omitido e a linha diz que não tinha dados de contato'],
            ['Se le llama automáticamente', 'It is called automatically', 'Ele é chamado automaticamente'],
            ['Se envía al teléfono por SMS', 'It is sent to the phone by SMS', 'É enviado ao telefone por SMS'],
          ],
          why: [
            'El teléfono no cuenta para enviar. Antes de salir, el aviso te dice a quién se omitirá.',
            'The phone does not count for sending. Before it goes out, the notice tells you who will be skipped.',
            'O telefone não conta para enviar. Antes de sair, o aviso diz quem será omitido.',
          ],
        },
      },
    ],
    // 5. Log what arrived
    [
      {
        t: 'tour',
        title: ['La ventana de llegada', 'The arrival window', 'A janela de chegada'],
        img: 'pedidos-03-recibir',
        alt: [
          'Ventana de registrar llegada del pedido con las columnas pedido, recibido antes y llega ahora',
          'Log arrival window with the ordered, received before and arriving now columns',
          'Janela de registrar chegada do pedido com as colunas pedido, recebido antes e chega agora (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [49.2, 43.5, 8.6, 15.8], en: [49.0, 42.3, 8.0, 16.5] },
            label: ['Pedido y recibido antes', 'Ordered and received before', 'Pedido e recebido antes'],
            text: [
              'Lo que pediste y lo que ya entró en llegadas anteriores. Aquí todavía es 0.',
              'What you ordered and what already came in earlier arrivals. Here it is still 0.',
              'O que você pediu e o que já entrou em chegadas anteriores. Aqui ainda é 0.',
            ],
          },
          {
            at: { es: [59.5, 43.9, 7.0, 15.4], en: [59.5, 42.3, 7.0, 16.7] },
            label: ['Llega ahora', 'Arriving now', 'Chega agora (Llega ahora)'],
            text: [
              'Viene lleno con lo que falta. Corrígelo si llegó menos y pon 0 en lo que no vino.',
              'It comes filled with what is missing. Fix it if less arrived and put 0 on what did not come.',
              'Vem preenchido com o que falta. Corrija se chegou menos e ponha 0 no que não veio.',
            ],
          },
          {
            at: { es: [43.6, 62.1, 22.8, 4.8], en: [46.3, 63.0, 20.0, 4.7] },
            label: ['Guardar o llegó todo', 'Save or everything arrived', 'Salvar ou chegou tudo'],
            text: [
              'Guardar cantidades es para llegadas por partes. El botón verde da todo por recibido.',
              'Save quantities is for partial arrivals. The green button marks everything received.',
              'Salvar quantidades é para chegadas parciais. O botão verde dá tudo como recebido.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Una línea pide 120 y ya registraste 70. Hoy llegan otras 70 y las escribes. ¿Qué entra?',
            'A line orders 120 and you already logged 70. Today another 70 arrive and you type them. What comes in?',
            'Uma linha pede 120 e você já registrou 70. Hoje chegam outras 70 e você as digita. O que entra?',
          ],
          options: [
            ['Solo 50: la orden acepta lo pendiente y el excedente se ajusta en Inventario', 'Only 50: the order accepts what is pending and the surplus is adjusted in Inventory', 'Só 50: o pedido aceita o pendente e o excedente é ajustado no Estoque'],
            ['Las 70, y la orden queda con 140 recibidas', 'All 70, and the order ends with 140 received', 'As 70, e o pedido fica com 140 recebidas'],
            ['Nada: el formulario rechaza la cantidad', 'Nothing: the form rejects the quantity', 'Nada: o formulário rejeita a quantidade'],
          ],
          why: [
            'No se puede registrar más de lo que falta. Lo sobrante se corrige a mano en Inventario.',
            'You cannot log more than what is missing. The leftover is fixed by hand in Inventory.',
            'Não dá para registrar mais do que falta. O que sobra é corrigido à mão no Estoque.',
          ],
        },
      },
    ],
    // 6. Correct
    [
      {
        t: 'shot',
        img: 'pedidos-02-mas-acciones',
        alt: [
          'Fila de una orden con el menú Más acciones abierto: enviarme por WhatsApp, abrir en WhatsApp, copiar mensaje y cancelar orden',
          'Row of an order with the More actions menu open: send to my WhatsApp, open in WhatsApp, copy message and cancel order',
          'Linha de um pedido com o menu Mais ações aberto: enviar para meu WhatsApp, abrir no WhatsApp, copiar mensagem e cancelar pedido (captura em espanhol)',
        ],
        caption: [
          'En Más acciones están las salidas de emergencia: cancelar la orden y tres formas de reenviar el texto tú mismo. Estas tres no marcan la orden como enviada.',
          'More actions holds the emergency exits: cancel the order and three ways to resend the text yourself. Those three do not mark the order as sent.',
          'Em Mais ações ficam as saídas de emergência: cancelar o pedido e três formas de reenviar o texto você mesmo. Essas três não marcam o pedido como enviado.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Quieres cancelar una orden que ya está pagada. ¿Qué haces primero?',
            'You want to cancel an order that is already paid. What do you do first?',
            'Você quer cancelar um pedido que já está pago. O que faz primeiro?',
          ],
          options: [
            ['Desmarcar el pago, y luego cancelar', 'Unmark the payment, then cancel', 'Desmarcar o pagamento e depois cancelar'],
            ['Cancelar directamente: el botón siempre aparece', 'Cancel directly: the button always appears', 'Cancelar direto: o botão sempre aparece'],
            ['Deshacer el envío, que borra el pago', 'Undo the sending, which erases the payment', 'Desfazer o envio, que apaga o pagamento'],
          ],
          why: [
            'Las acciones se deshacen en orden inverso: una orden pagada no se cancela hasta desmarcar el pago.',
            'Actions are undone in reverse order: a paid order is not cancelled until the payment is unmarked.',
            'As ações são desfeitas na ordem inversa: um pedido pago não é cancelado até desmarcar o pagamento.',
          ],
        },
      },
    ],
    // 7. Late orders and supplier reply
    [
      {
        t: 'shot',
        img: 'proveedor-02-cambio-y-sin-surtir',
        alt: [
          'Portal del proveedor con una línea con cambio propuesto y otra marcada como sin surtir',
          'Supplier portal with one line with a proposed change and another marked as not supplied',
          'Portal do fornecedor com uma linha com mudança proposta e outra marcada como sem atender (captura em espanhol)',
        ],
        caption: [
          'Esto es lo que respondió el proveedor y lo que ves después en tu fila como «Cambio propuesto · 1 por decidir · 1 sin entregar». Nada cambia hasta que alguien de tu empresa lo decide.',
          'This is what the supplier answered, and what you later see on your row as "Change proposed · 1 to decide · 1 not delivered". Nothing changes until someone in your company decides.',
          'Isto é o que o fornecedor respondeu e o que você vê depois na sua linha como «Mudança proposta · 1 por decidir · 1 sem entregar». Nada muda até alguém da sua empresa decidir.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'El proveedor propone 80 unidades en lugar de 100 y una fecha nueva. Tocas Aceptar cambio. ¿Qué cambió en la orden?',
            'The supplier proposes 80 units instead of 100 and a new date. You tap Accept change. What changed on the order?',
            'O fornecedor propõe 80 unidades em vez de 100 e uma data nova. Você toca em Aceitar mudança. O que mudou no pedido?',
          ],
          options: [
            ['Solo la fecha estimada de esa línea', 'Only the estimated date of that line', 'Só a data estimada dessa linha'],
            ['La cantidad y la fecha', 'The quantity and the date', 'A quantidade e a data'],
            ['Nada: hay que aceptarlo dos veces', 'Nothing: you must accept it twice', 'Nada: é preciso aceitar duas vezes'],
          ],
          why: [
            'La cantidad propuesta es solo un aviso. Si cambia de verdad, cancela la orden antes de recibir algo y crea otra.',
            'The proposed quantity is only a notice. If it really changes, cancel the order before receiving anything and create another.',
            'A quantidade proposta é só um aviso. Se mudar de verdade, cancele o pedido antes de receber algo e crie outro.',
          ],
        },
      },
    ],
    // 8. Payments and files
    [
      {
        t: 'tour',
        title: ['Importar órdenes desde un archivo', 'Import orders from a file', 'Importar pedidos de um arquivo'],
        img: 'pedidos-07-importar',
        alt: [
          'Ventana de importar órdenes con las plantillas, la tabla de columnas, un ejemplo y el botón de elegir archivo',
          'Import orders window with the templates, the columns table, an example and the choose file button',
          'Janela de importar pedidos com os modelos, a tabela de colunas, um exemplo e o botão de escolher arquivo (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [32.3, 24.1, 16.8, 3.4], en: [33.7, 24.1, 17.6, 3.4] },
            label: ['Plantillas', 'Templates', 'Modelos'],
            text: [
              'Baja la plantilla CSV o la de Excel si no tienes un archivo propio.',
              'Download the CSV or Excel template if you have no file of your own.',
              'Baixe o modelo CSV ou Excel se não tiver um arquivo seu.',
            ],
          },
          {
            at: { es: [23.3, 34.9, 53.5, 21.6], en: [23.3, 34.9, 53.5, 21.6] },
            label: ['Columnas', 'Columns', 'Colunas'],
            text: [
              'Proveedor, producto y cantidad son obligatorios, y deben existir ya en StockAI.',
              'Supplier, product and quantity are required, and must already exist in StockAI.',
              'Fornecedor, produto e quantidade são obrigatórios e já devem existir no StockAI.',
            ],
          },
          {
            at: { es: [23.3, 60.2, 28.2, 12.2], en: [23.3, 60.2, 28.2, 12.2] },
            label: ['Ejemplo', 'Example', 'Exemplo'],
            text: [
              'Dos filas con la misma referencia y proveedor forman una sola orden.',
              'Two rows with the same reference and supplier form a single order.',
              'Duas linhas com a mesma referência e fornecedor formam um único pedido.',
            ],
          },
        ],
      },
      {
        t: 'shot',
        img: 'pedidos-06-erp',
        alt: [
          'Ventana de exportar órdenes al ERP con el formato del archivo y la lista de órdenes con su campo de número en el ERP',
          'Export orders to your ERP window with the file format and the list of orders with their ERP number field',
          'Janela de exportar pedidos para o ERP com o formato do arquivo e a lista de pedidos com o campo de número no ERP (captura em espanhol)',
        ],
        caption: [
          'Exportar al ERP descarga las órdenes marcadas. Cuando tu sistema les ponga número, lo escribes en el campo de cada orden y lo guardas.',
          'Export to ERP downloads the ticked orders. When your system gives them a number, you type it in each order\'s field and save.',
          'Exportar para o ERP baixa os pedidos marcados. Quando seu sistema der um número, você o digita no campo de cada pedido e salva.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Importas el mismo archivo de órdenes dos veces. ¿Qué ocurre la segunda vez?',
            'You import the same orders file twice. What happens the second time?',
            'Você importa o mesmo arquivo de pedidos duas vezes. O que acontece na segunda vez?',
          ],
          options: [
            ['No se duplica nada: salen como «ya importada»', 'Nothing is duplicated: they appear as "already imported"', 'Nada é duplicado: aparecem como «já importado»'],
            ['Se crean las mismas órdenes otra vez', 'The same orders are created again', 'Os mesmos pedidos são criados de novo'],
            ['Se borran las primeras y se crean de nuevo', 'The first ones are deleted and created again', 'Os primeiros são apagados e criados de novo'],
          ],
          why: [
            'Importar es seguro de repetir. Y hasta que confirmas en la vista previa, no se guarda nada.',
            'Importing is safe to repeat. And until you confirm in the preview, nothing is saved.',
            'Importar é seguro de repetir. E até você confirmar na prévia, nada é salvo.',
          ],
        },
      },
    ],
  ],

  practice: [
    {
      t: 'guide',
      title: ['Crear una orden a mano', 'Create an order by hand', 'Criar um pedido à mão'],
      goal: [
        'Una oferta te obliga a comprar 120 unidades de SKU-003 a un proveedor que no estaba en el pronóstico. Registra la orden.',
        'An offer makes you buy 120 units of SKU-003 from a supplier that was not in the forecast. Record the order.',
        'Uma oferta obriga você a comprar 120 unidades de SKU-003 de um fornecedor que não estava na previsão. Registre o pedido.',
      ],
      steps: [
        {
          img: 'pedidos-01-lista',
          alt: ['Lista de órdenes', 'Order list', 'Lista de pedidos (captura em espanhol)'],
          ask: ['Empieza una orden nueva.', 'Start a new order.', 'Comece um pedido novo.'],
          at: { es: [90.2, 14.9, 8.3, 3.7], en: [91.1, 14.9, 7.4, 3.7] },
          hint: ['Es el botón verde arriba a la derecha.', 'It is the green button at the top right.', 'É o botão verde no alto à direita.'],
          done: ['Se abre el formulario de orden manual.', 'The manual order form opens.', 'O formulário de pedido manual abre.'],
        },
        {
          img: 'pedidos-05-nueva-orden',
          alt: ['Formulario de nueva orden', 'New order form', 'Formulário de novo pedido (captura em espanhol)'],
          ask: ['Elige a quién le compras.', 'Choose who you buy from.', 'Escolha de quem você compra.'],
          at: { es: [32.3, 37.6, 35.4, 6.5], en: [32.3, 36.8, 35.4, 6.2] },
          hint: ['Es la primera lista desplegable del formulario.', 'It is the first dropdown of the form.', 'É a primeira lista suspensa do formulário.'],
          done: ['Sin proveedor registrado no se puede crear la orden.', 'Without a registered supplier you cannot create the order.', 'Sem fornecedor cadastrado não dá para criar o pedido.'],
        },
        {
          img: 'pedidos-05-nueva-orden',
          alt: ['Formulario de nueva orden', 'New order form', 'Formulário de novo pedido (captura em espanhol)'],
          ask: ['Prepárate para sumar un segundo producto.', 'Get ready to add a second product.', 'Prepare-se para somar um segundo produto.'],
          at: { es: [32.3, 62.3, 8.2, 2.6], en: [32.3, 61.3, 6.5, 2.6] },
          hint: ['Es el enlace con un signo más, bajo la primera fila.', 'It is the link with a plus sign under the first row.', 'É o link com sinal de mais, abaixo da primeira linha.'],
          done: ['Cada producto es una línea. La papelera de la línea la quita.', 'Each product is a line. The line\'s trash can removes it.', 'Cada produto é uma linha. A lixeira da linha a remove.'],
        },
        {
          img: 'pedidos-05-nueva-orden',
          alt: ['Formulario de nueva orden', 'New order form', 'Formulário de novo pedido (captura em espanhol)'],
          ask: ['Guarda la orden.', 'Save the order.', 'Salve o pedido.'],
          at: { es: [60.9, 67.3, 6.8, 3.8], en: [60.7, 66.2, 7.0, 3.9] },
          hint: ['Es el botón verde al pie de la ventana.', 'It is the green button at the foot of the window.', 'É o botão verde no rodapé da janela.'],
          done: ['La orden aparece en la tabla con el siguiente número y en camino.', 'The order appears in the table with the next number and on the way.', 'O pedido aparece na tabela com o próximo número e a caminho.'],
        },
      ],
      outcome: [
        'Una orden guardada que ya descuenta de lo que StockAI te sugiere comprar.',
        'A saved order that already subtracts from what StockAI suggests you buy.',
        'Um pedido salvo que já desconta do que o StockAI sugere comprar.',
      ],
    },
    {
      t: 'guide',
      title: ['Registrar una llegada parcial', 'Log a partial arrival', 'Registrar uma chegada parcial'],
      goal: [
        'Llegó el camión con el primer producto completo y solo una parte del segundo. Regístralo sin dar la orden por cerrada.',
        'The truck arrived with the first product complete and only part of the second. Log it without closing the order.',
        'O caminhão chegou com o primeiro produto completo e só uma parte do segundo. Registre sem encerrar o pedido.',
      ],
      steps: [
        {
          img: 'pedidos-01-lista',
          alt: ['Lista de órdenes', 'Order list', 'Lista de pedidos (captura em espanhol)'],
          ask: ['Abre el registro de llegada de la primera orden de la lista.', 'Open the arrival log of the first order on the list.', 'Abra o registro de chegada do primeiro pedido da lista.'],
          at: { es: [72.3, 37.5, 8.6, 3.3], en: [70.2, 37.5, 6.3, 3.3] },
          hint: ['Es el botón con un camión, junto a «Enviar pedido».', 'It is the button with a truck, next to "Send order".', 'É o botão com um caminhão, junto de «Enviar pedido».'],
          done: ['Se abre la ventana con lo pedido y lo recibido antes.', 'The window opens with what was ordered and received before.', 'A janela abre com o pedido e o recebido antes.'],
        },
        {
          img: 'pedidos-03-recibir',
          alt: ['Ventana de registrar llegada', 'Log arrival window', 'Janela de registrar chegada (captura em espanhol)'],
          ask: ['Corrige la cantidad del segundo producto, que llegó incompleto.', 'Fix the quantity of the second product, which arrived incomplete.', 'Corrija a quantidade do segundo produto, que chegou incompleto.'],
          at: { es: [59.9, 55.4, 6.0, 3.8], en: [59.9, 55.2, 6.0, 3.8] },
          hint: ['Es el segundo campo de la columna de lo que llega ahora.', 'It is the second field of the arriving now column.', 'É o segundo campo da coluna do que chega agora.'],
          done: ['Cada línea acepta su propia cantidad. Pon 0 en lo que no vino.', 'Each line takes its own quantity. Put 0 on what did not come.', 'Cada linha aceita sua própria quantidade. Ponha 0 no que não veio.'],
        },
        {
          img: 'pedidos-03-recibir',
          alt: ['Ventana de registrar llegada', 'Log arrival window', 'Janela de registrar chegada (captura em espanhol)'],
          ask: ['Guarda lo recibido sin dar todo por completo.', 'Save what arrived without marking everything complete.', 'Salve o recebido sem dar tudo como completo.'],
          at: { es: [43.6, 62.1, 10.7, 4.8], en: [46.3, 63.0, 8.8, 4.7] },
          hint: ['Es el botón blanco, no el verde.', 'It is the white button, not the green one.', 'É o botão branco, não o verde.'],
          done: ['La orden queda Parcial, el stock sube lo que llegó y el resto sigue en camino.', 'The order becomes Partial, stock rises by what arrived and the rest stays on the way.', 'O pedido fica Parcial, o estoque sobe o que chegou e o resto continua a caminho.'],
        },
      ],
      outcome: [
        'Stock exacto hoy y lo pendiente sigue descontándose de las sugerencias. StockAI no aprende un tiempo de entrega hasta que la orden se completa.',
        'Exact stock today and the pending part keeps being subtracted from suggestions. StockAI learns no lead time until the order is complete.',
        'Estoque exato hoje e o pendente continua sendo descontado das sugestões. O StockAI não aprende prazo de entrega até o pedido ser completado.',
      ],
    },
    {
      t: 'sim',
      sim: 'reception',
      intro: [
        'Tres líneas con lo pedido. Escribe lo que llega en cada entrega y mira cómo se suma, qué estado queda y cuánto sigue en camino.',
        'Three lines with what was ordered. Type what arrives in each delivery and watch how it adds up, what status results and how much stays on the way.',
        'Três linhas com o que foi pedido. Digite o que chega em cada entrega e veja como soma, que estado resulta e quanto continua a caminho.',
      ],
      tries: [
        [
          'Registra una entrega con las tres líneas completas y mira el estado.',
          'Log one delivery with all three lines complete and check the status.',
          'Registre uma entrega com as três linhas completas e veja o estado.',
        ],
        [
          'Registra solo una parte de una línea y luego prueba escribir más de lo que falta.',
          'Log only part of one line, then try typing more than what is missing.',
          'Registre só uma parte de uma linha e depois tente digitar mais do que falta.',
        ],
        [
          'Guarda una entrega con todo en 0. ¿Qué estado queda y cuánto sigue en camino?',
          'Save a delivery with everything at 0. What status results and how much stays on the way?',
          'Salve uma entrega com tudo em 0. Que estado resulta e quanto continua a caminho?',
        ],
      ],
    },
    {
      t: 'order',
      title: ['El camino de una orden', 'The path of an order', 'O caminho de um pedido'],
      prompt: [
        'Pon estas acciones en el orden en que ocurren con una orden normal.',
        'Put these actions in the order they happen with a normal order.',
        'Coloque estas ações na ordem em que ocorrem com um pedido normal.',
      ],
      items: [
        ['Creas la orden con Nueva orden', 'You create the order with New order', 'Você cria o pedido com Novo pedido'],
        ['La envías a los proveedores pidiendo confirmación', 'You send it to the suppliers asking for confirmation', 'Você o envia aos fornecedores pedindo confirmação'],
        ['El proveedor responde desde su enlace', 'The supplier answers from its link', 'O fornecedor responde pelo link'],
        ['Registras la primera llegada parcial', 'You log the first partial arrival', 'Você registra a primeira chegada parcial'],
        ['Registras la llegada que completa la orden', 'You log the arrival that completes the order', 'Você registra a chegada que completa o pedido'],
        ['Marcas la orden como pagada', 'You mark the order as paid', 'Você marca o pedido como pago'],
      ],
      why: [
        'El tiempo de entrega se mide hasta la llegada que completa la orden, y el pago se marca sobre una orden ya enviada.',
        'The lead time is measured up to the arrival that completes the order, and payment is marked on an order already sent.',
        'O prazo de entrega é medido até a chegada que completa o pedido, e o pagamento é marcado em um pedido já enviado.',
      ],
    },
    {
      t: 'match',
      title: ['Cada estado con su significado', 'Each status with its meaning', 'Cada estado com seu significado'],
      prompt: [
        'Une cada estado con lo que quiere decir.',
        'Pair each status with what it means.',
        'Una cada estado ao que significa.',
      ],
      pairs: [
        [
          ['En camino', 'On the way', 'A caminho'],
          ['Se pidió y todavía no llegó nada', 'Ordered and nothing has arrived yet', 'Foi pedido e ainda não chegou nada'],
        ],
        [
          ['Parcial', 'Partial', 'Parcial'],
          ['Llegó una parte y lo demás sigue pendiente', 'Part arrived and the rest is still pending', 'Chegou uma parte e o resto continua pendente'],
        ],
        [
          ['Recibida', 'Received', 'Recebido'],
          ['Llegó todo lo pedido', 'Everything ordered arrived', 'Chegou tudo o que foi pedido'],
        ],
        [
          ['No llegó', 'Did not arrive', 'Não chegou'],
          ['Guardaste la llegada con todas las cantidades en 0', 'You saved the arrival with all quantities at 0', 'Você salvou a chegada com todas as quantidades em 0'],
        ],
        [
          ['Cancelada', 'Cancelled', 'Cancelado'],
          ['La orden deja de contar como en camino', 'The order stops counting as on the way', 'O pedido deixa de contar como a caminho'],
        ],
      ],
      why: [
        'No llegó deja la orden abierta y contando como en camino. Solo Cancelada la saca de lo que viene.',
        'Did not arrive leaves the order open and counting as on the way. Only Cancelled takes it out of what is coming.',
        'Não chegou deixa o pedido aberto e contando como a caminho. Só Cancelado o tira do que vem.',
      ],
    },
    {
      t: 'sort',
      title: ['¿Qué hace falta para corregir?', 'What does fixing take?', 'O que é preciso para corrigir?'],
      prompt: [
        'Clasifica cada corrección según lo que exige.',
        'Sort each correction by what it requires.',
        'Classifique cada correção pelo que exige.',
      ],
      buckets: [
        ['Se hace con un botón', 'One button does it', 'Um botão resolve'],
        ['Primero hay que deshacer otra cosa', 'Something else must be undone first', 'Primeiro é preciso desfazer outra coisa'],
        ['No se puede: se hace otra orden', 'Not possible: make another order', 'Não é possível: faça outro pedido'],
      ],
      items: [
        {
          text: ['Quitar del stock lo que sumó una recepción de una orden Parcial', 'Take out of stock what a reception of a Partial order added', 'Tirar do estoque o que um recebimento de um pedido Parcial somou'],
          bucket: 0,
          why: ['Deshacer recepción lo hace, si las unidades siguen en la bodega.', 'Undo reception does it, if the units are still in the warehouse.', 'Desfazer recebimento faz isso, se as unidades ainda estão no depósito.'],
        },
        {
          text: ['Sacar una orden enviada del calendario de pagos', 'Take a sent order off the payment calendar', 'Tirar um pedido enviado do calendário de pagamentos'],
          bucket: 0,
          why: ['Deshacer envío la saca, aunque no recupera el mensaje que ya salió.', 'Undo sending takes it out, though it does not recall the message already sent.', 'Desfazer envio a tira, embora não recupere a mensagem que já saiu.'],
        },
        {
          text: ['Devolver una orden cancelada a como estaba', 'Return a cancelled order to how it was', 'Devolver um pedido cancelado a como estava'],
          bucket: 0,
          why: ['Reabrir orden la devuelve exactamente igual.', 'Reopen order returns it exactly as it was.', 'Reabrir pedido o devolve exatamente igual.'],
        },
        {
          text: ['Cancelar una orden que ya está pagada', 'Cancel an order that is already paid', 'Cancelar um pedido que já está pago'],
          bucket: 1,
          why: ['Antes hay que desmarcar el pago.', 'The payment must be unmarked first.', 'Antes é preciso desmarcar o pagamento.'],
        },
        {
          text: ['Cancelar una orden con mercadería ya recibida', 'Cancel an order with goods already received', 'Cancelar um pedido com mercadoria já recebida'],
          bucket: 1,
          why: ['Antes hay que deshacer la recepción.', 'The reception must be undone first.', 'Antes é preciso desfazer o recebimento.'],
        },
        {
          text: ['Cambiar las cantidades de una orden ya creada', 'Change the quantities of an order already created', 'Mudar as quantidades de um pedido já criado'],
          bucket: 2,
          why: ['Se cancela, mientras no haya recibido nada, y se crea otra con las cantidades correctas.', 'You cancel it, as long as nothing was received, and create another with the right quantities.', 'Cancela-se, enquanto nada foi recebido, e cria-se outro com as quantidades certas.'],
        },
      ],
    },
  ],
}
