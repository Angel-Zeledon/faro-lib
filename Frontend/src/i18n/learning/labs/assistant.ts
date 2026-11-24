import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: [
        'La pantalla del Asistente IA',
        'The AI Assistant screen',
        'A tela do Assistente IA',
      ],
      img: 'asistente-01-pantalla',
      alt: [
        'Asistente IA con el saludo y el resumen del día, las preguntas sugeridas y la lista de conversaciones',
        'AI Assistant with the greeting and the day summary, the suggested questions and the list of conversations',
        'Assistente IA (Asistente IA) com a saudação e o resumo do dia, as perguntas sugeridas e a lista de conversas',
      ],
      points: [
        {
          at: { es: [49.5, 44.5, 35.5, 5.0], en: [51.5, 44.5, 31.5, 5.0] },
          label: ['El resumen del día', 'The day summary', 'O resumo do dia'],
          text: [
            'Te saluda con lo que ve hoy en tus datos: aquí, 4 para pedir ya, 17 para pedir pronto y 6 con sobrestock.',
            'It greets you with what it sees today in your data: here, 4 to order now, 17 to order soon and 6 overstocked.',
            'Cumprimenta você com o que vê hoje nos seus dados: aqui, 4 para pedir já, 17 para pedir logo e 6 com excesso de estoque.',
          ],
        },
        {
          at: { es: [49.5, 54.0, 36.0, 13.8], en: [51.4, 54.0, 32.0, 13.8] },
          label: ['Preguntas sugeridas', 'Suggested questions', 'Perguntas sugeridas'],
          text: [
            'Están hechas con tus propios productos y proveedores. Pulsa una y la envía como pregunta.',
            'They are built from your own products and suppliers. Press one and it is sent as a question.',
            'São feitas com seus próprios produtos e fornecedores. Clique em uma e ela é enviada como pergunta.',
          ],
        },
        {
          at: { es: [16.3, 11.5, 17.5, 4.5], en: [16.3, 11.5, 17.5, 4.5] },
          label: ['Conversaciones y Favoritos', 'Conversations and Favorites', 'Conversas e Favoritos'],
          text: [
            'Dos pestañas: todas tus conversaciones, y las respuestas que marcaste con la estrella para volver a ellas.',
            'Two tabs: all your conversations, and the answers you starred so you can come back to them.',
            'Duas abas: todas as suas conversas e as respostas que você marcou com a estrela para voltar a elas.',
          ],
        },
        {
          at: { es: [61.0, 69.0, 12.5, 4.7], en: [63.5, 69.0, 8.0, 4.7] },
          label: ['Nueva conversación', 'New chat', 'Nova conversa'],
          text: [
            'Empieza un tema desde cero. Conviene una conversación por tema, para que no se mezclen los productos.',
            'It starts a topic from scratch. One conversation per topic works best, so products do not get mixed.',
            'Começa um tema do zero. Convém uma conversa por tema, para os produtos não se misturarem.',
          ],
        },
        {
          at: { es: [89.5, 1.0, 3.0, 4.4], en: [89.5, 1.0, 3.0, 4.4] },
          label: ['El micrófono', 'The microphone', 'O microfone'],
          text: [
            'Enciende el modo de voz. Desde ese momento, lo que dices es una orden o una pregunta.',
            'It turns on voice mode. From then on, what you say is a command or a question.',
            'Liga o modo de voz. A partir daí, o que você diz é um comando ou uma pergunta.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 1. Asking the assistant
    [
      {
        t: 'tour',
        title: [
          'Una conversación',
          'A conversation',
          'Uma conversa',
        ],
        img: 'asistente-03-conversacion',
        alt: [
          'Conversación con el asistente: la pregunta, la respuesta con productos y la etiqueta de origen',
          'Conversation with the assistant: the question, the answer with products and the source label',
          'Conversa com o assistente: a pergunta, a resposta com produtos e o rótulo de origem',
        ],
        points: [
          {
            at: { es: [36.0, 93.8, 55.8, 5.0], en: [36.0, 93.8, 55.8, 5.0] },
            label: ['La pregunta', 'The question', 'A pergunta'],
            text: [
              'Se envía con Enter. Shift+Enter baja una línea. Nombra el producto o el proveedor para obtener una respuesta precisa.',
              'It is sent with Enter. Shift+Enter starts a new line. Name the product or the supplier to get a precise answer.',
              'É enviada com Enter. Shift+Enter pula uma linha. Cite o produto ou o fornecedor para obter uma resposta precisa.',
            ],
          },
          {
            at: { es: [39.0, 22.4, 48.4, 37.2], en: [39.0, 22.4, 48.4, 29.2] },
            label: ['La respuesta', 'The answer', 'A resposta'],
            text: [
              'Aquí muestra el stock de cada producto, cuántos días dura y cuánto ya viene en camino, con tus propios números.',
              'Here it shows each product\'s stock, how many days it lasts and how much is already on the way, with your own numbers.',
              'Aqui mostra o estoque de cada produto, quantos dias dura e quanto já está a caminho, com seus próprios números.',
            ],
          },
          {
            at: { es: [54.3, 59.8, 1.8, 2.6], en: [54.0, 52.0, 1.8, 2.8] },
            label: ['La estrella', 'The star', 'A estrela'],
            text: [
              'Guarda la respuesta en Favoritos para encontrarla otro día.',
              'It saves the answer in Favorites so you can find it another day.',
              'Salva a resposta em Favoritos para encontrá-la outro dia.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            '¿Cuál de estas preguntas le saca mejor respuesta al asistente?',
            'Which of these questions gets the best answer from the assistant?',
            'Qual destas perguntas obtém a melhor resposta do assistente?',
          ],
          options: [
            [
              '¿Por qué está en rojo el aceite de oliva de 1 L?',
              'Why is the 1 L olive oil in the red?',
              'Por que o azeite de oliva de 1 L está no vermelho?',
            ],
            [
              '¿Cómo voy?',
              'How am I doing?',
              'Como estou indo?',
            ],
            [
              '¿Cuánto vendió toda la empresa el año pasado?',
              'How much did the whole company sell last year?',
              'Quanto toda a empresa vendeu no ano passado?',
            ],
          ],
          why: [
            'Una pregunta sobre un producto concreto se responde con sus datos. «¿Cómo voy?» es demasiado vaga, y el total de ventas de toda la empresa en un periodo está en Mis ventas, no en el asistente.',
            'A question about a specific product is answered with its data. "How am I doing?" is too vague, and the company-wide sales total for a period is in My sales, not in the assistant.',
            'Uma pergunta sobre um produto específico é respondida com seus dados. "Como estou indo?" é vaga demais, e o total de vendas de toda a empresa em um período está em Minhas vendas (Mis ventas), não no assistente.',
          ],
        },
      },
    ],
    // 2. Verified figures and what it does not do
    [
      {
        t: 'check',
        question: {
          q: [
            'Una respuesta del asistente trae un número que StockAI no encontró en tus datos. ¿Qué ves en ella?',
            'An assistant answer carries a number that StockAI did not find in your data. What do you see on it?',
            'Uma resposta do assistente traz um número que o StockAI não encontrou nos seus dados. O que você vê nela?',
          ],
          options: [
            [
              'La etiqueta Revisa las cifras',
              'The label Check the figures',
              'O rótulo Revise os números (Revisa las cifras)',
            ],
            [
              'La etiqueta Tus datos, igual que si estuviera comprobada',
              'The label Your data, just as if it were verified',
              'O rótulo Seus dados (Tus datos), como se estivesse comprovada',
            ],
            [
              'Nada: StockAI borra el número sin avisar',
              'Nothing: StockAI deletes the number without saying so',
              'Nada: o StockAI apaga o número sem avisar',
            ],
          ],
          why: [
            'StockAI busca cada número en tus datos después de que el modelo responde. Si alguno queda sin respaldo, lo avisa con la etiqueta Revisa las cifras para que verifiques ese dato antes de usarlo.',
            'StockAI looks up every number in your data after the model answers. If one stays unsupported, it says so with the Check the figures label so you verify that figure before using it.',
            'O StockAI procura cada número nos seus dados depois que o modelo responde. Se algum fica sem respaldo, avisa com o rótulo Revise os números (Revisa las cifras) para você verificar esse dado antes de usá-lo.',
          ],
        },
      },
    ],
    // 3. Voice mode
    [
      {
        t: 'check',
        question: {
          q: [
            'Con el modo de voz encendido dices «cambia el stock a 24». ¿Qué hace la app?',
            'With voice mode on you say "change the stock to 24". What does the app do?',
            'Com o modo de voz ligado você diz "mude o estoque para 24". O que o app faz?',
          ],
          options: [
            [
              'Muestra Voy a: con lo que haría y espera tu «sí»',
              'It shows I will: with what it would do and waits for your "yes"',
              'Mostra Vou: (Voy a:) com o que faria e espera seu "sim"',
            ],
            [
              'Lo cambia al instante, porque lo pediste',
              'It changes it instantly, because you asked',
              'Muda na hora, porque você pediu',
            ],
            [
              'Lo rechaza siempre: la voz solo sirve para buscar',
              'It always refuses: voice is only for searching',
              'Recusa sempre: a voz só serve para buscar',
            ],
          ],
          why: [
            'Abrir pantallas, moverse y buscar se hace al instante. Lo que cambia un dato se muestra primero y espera tu «sí». Una confirmación de algo que no se deshace nunca la pulsa, y las contraseñas nunca las escribe.',
            'Opening screens, moving around and searching happen instantly. Anything that changes data is shown first and waits for your "yes". It never presses a confirmation for something that cannot be undone, and it never types passwords.',
            'Abrir telas, se mover e buscar acontece na hora. O que muda um dado é mostrado primeiro e espera seu "sim". Nunca clica numa confirmação de algo que não se desfaz e nunca digita senhas.',
          ],
        },
      },
    ],
    // 4. Notices: bell, email, WhatsApp
    [
      {
        t: 'tour',
        title: [
          'Vincular WhatsApp',
          'Link WhatsApp',
          'Vincular WhatsApp',
        ],
        img: 'mi-cuenta-04-whatsapp',
        alt: [
          'Tarjeta Vincular WhatsApp en Mi cuenta con el país, el número y el botón Enviar código',
          'Link WhatsApp card in My account with the country, the number and the Send code button',
          'Cartão Vincular WhatsApp em Minha conta (Mi cuenta) com o país, o número e o botão Enviar código',
        ],
        points: [
          {
            at: { es: [4.2, 30.0, 90.0, 11.5], en: [4.2, 32.2, 88.5, 5.0] },
            label: ['Para qué sirve', 'What it is for', 'Para que serve'],
            text: [
              'Vinculas tu WhatsApp para recibir alertas de inventario y consultar tus compras conversando con el bot.',
              'You link your WhatsApp to get inventory alerts and check your purchasing by chatting with the bot.',
              'Você vincula seu WhatsApp para receber alertas de estoque e consultar suas compras conversando com o bot.',
            ],
          },
          {
            at: { es: [4.2, 53.8, 62.5, 13.5], en: [4.2, 50.6, 62.5, 14.5] },
            label: ['País y número', 'Country and number', 'País e número'],
            text: [
              'Eliges tu país y escribes tu número sin el código de país. Aquí, Costa Rica (+506) y 88887777.',
              'You pick your country and type your number without the country code. Here, Costa Rica (+506) and 88887777.',
              'Você escolhe seu país e digita seu número sem o código do país. Aqui, Costa Rica (+506) e 88887777.',
            ],
          },
          {
            at: { es: [4.2, 79.2, 22.8, 12.5], en: [4.2, 78.0, 20.0, 13.5] },
            label: ['Enviar código', 'Send code', 'Enviar código'],
            text: [
              'Te llega un código de 6 dígitos que vence en 15 minutos. Lo escribes y pulsas Confirmar.',
              'A 6-digit code arrives and expires in 15 minutes. You type it and press Confirm.',
              'Chega um código de 6 dígitos que vence em 15 minutos. Você o digita e clica em Confirmar.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Pediste el código para vincular tu WhatsApp, pero lo escribes a los 20 minutos. ¿Qué pasa?',
            'You asked for the code to link your WhatsApp, but you type it after 20 minutes. What happens?',
            'Você pediu o código para vincular seu WhatsApp, mas o digita depois de 20 minutos. O que acontece?',
          ],
          options: [
            [
              'Ya venció: hay que pedir otro, porque el código dura 15 minutos',
              'It has expired: you have to ask for another, because the code lasts 15 minutes',
              'Já venceu: é preciso pedir outro, porque o código dura 15 minutos',
            ],
            [
              'Funciona, porque el código dura 24 horas',
              'It works, because the code lasts 24 hours',
              'Funciona, porque o código dura 24 horas',
            ],
            [
              'Funciona, pero solo si no lo habías usado antes',
              'It works, but only if you had not used it before',
              'Funciona, mas só se você não o tinha usado antes',
            ],
          ],
          why: [
            'El código de 6 dígitos vence en 15 minutos. Si pasó ese tiempo, pulsas Enviar código otra vez.',
            'The 6-digit code expires in 15 minutes. If that time has passed, you press Send code again.',
            'O código de 6 dígitos vence em 15 minutos. Se esse tempo passou, você clica em Enviar código de novo.',
          ],
        },
      },
    ],
    // 5. Scheduled reports
    [
      {
        t: 'check',
        question: {
          q: [
            'Un reporte programado falla tres veces seguidas. ¿Qué pasa con él?',
            'A scheduled report fails three times in a row. What happens to it?',
            'Um relatório programado falha três vezes seguidas. O que acontece com ele?',
          ],
          options: [
            [
              'Se pausa solo: miras el Historial y pulsas Reanudar cuando esté resuelto',
              'It pauses by itself: you look at the History and press Resume when it is fixed',
              'Pausa sozinho: você olha o Histórico e clica em Retomar quando estiver resolvido',
            ],
            [
              'Se borra, y hay que crearlo de nuevo',
              'It is deleted, and you have to create it again',
              'É apagado, e é preciso criá-lo de novo',
            ],
            [
              'Sigue reintentando cada día sin límite',
              'It keeps retrying every day with no limit',
              'Continua tentando todo dia sem limite',
            ],
          ],
          why: [
            'Tres fallos seguidos pausan el reporte para no seguir mandando algo roto. El Historial dice qué falló y Reanudar lo vuelve a poner en marcha.',
            'Three failures in a row pause the report so it does not keep sending something broken. History says what failed and Resume sets it going again.',
            'Três falhas seguidas pausam o relatório para não continuar enviando algo quebrado. O Histórico diz o que falhou e Retomar o coloca em marcha de novo.',
          ],
        },
      },
    ],
    // 6. Webhooks and API
    [
      {
        t: 'tour',
        title: [
          'Crear un aviso para otro sistema',
          'Create a notice for another system',
          'Criar um aviso para outro sistema',
        ],
        img: 'automatizacion-07-nuevo-aviso',
        alt: [
          'Formulario de nuevo webhook en Automatización con la dirección, la lista de eventos y los botones Cancelar y Guardar',
          'New webhook form in Automation with the address, the list of events and the Cancel and Save buttons',
          'Formulário de novo webhook em Automação (Automatización) com o endereço, a lista de eventos e os botões Cancelar e Salvar (Guardar)',
        ],
        points: [
          {
            at: { es: [19.8, 25.0, 75.8, 3.8], en: [19.8, 25.0, 75.8, 3.8] },
            label: ['La dirección', 'The address', 'O endereço'],
            text: [
              'Es la dirección https de tu sistema, a la que StockAI manda un mensaje cuando pasa algo.',
              'It is the https address of your system, to which StockAI sends a message when something happens.',
              'É o endereço https do seu sistema, para o qual o StockAI manda uma mensagem quando algo acontece.',
            ],
          },
          {
            at: { es: [19.8, 31.0, 75.8, 46.0], en: [19.8, 31.0, 75.8, 46.0] },
            label: ['Los eventos', 'The events', 'Os eventos'],
            text: [
              'Marcas los que quieres recibir: pronósticos terminados o fallidos, órdenes aprobadas, rechazadas, enviadas o canceladas, quiebre inminente, compromisos y sincronizaciones de inventario.',
              'You tick the ones you want to receive: forecasts finished or failed, orders approved, rejected, sent or cancelled, imminent stockout, commitments and inventory syncs.',
              'Você marca os que quer receber: previsões concluídas ou com falha, pedidos aprovados, rejeitados, enviados ou cancelados, ruptura iminente, compromissos e sincronizações de estoque.',
            ],
          },
          {
            at: { es: [90.2, 77.8, 5.4, 3.3], en: [91.5, 77.8, 4.2, 3.3] },
            label: ['Guardar', 'Save', 'Salvar (Guardar)'],
            text: [
              'Crea el webhook. La clave de firma se muestra una sola vez: cópiala en tu sistema para comprobar que los mensajes vienen de StockAI.',
              'It creates the webhook. The signing key is shown only once: copy it into your system to check that messages come from StockAI.',
              'Cria o webhook. A chave de assinatura é mostrada uma única vez: copie-a no seu sistema para conferir que as mensagens vêm do StockAI.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Perdiste la clave de firma de un webhook. ¿Qué haces?',
            'You lost the signing key of a webhook. What do you do?',
            'Você perdeu a chave de assinatura de um webhook. O que faz?',
          ],
          options: [
            [
              'Rotar clave: crea otra y la anterior deja de valer al instante',
              'Rotate key: it creates another and the old one stops working at once',
              'Girar chave (Rotar clave): cria outra e a anterior deixa de valer na hora',
            ],
            [
              'Abrir el webhook y volver a ver la clave de siempre',
              'Open the webhook and see the same key again',
              'Abrir o webhook e ver a mesma chave de sempre',
            ],
            [
              'Nada: la clave no se necesita después de crear el webhook',
              'Nothing: the key is not needed after creating the webhook',
              'Nada: a chave não é necessária depois de criar o webhook',
            ],
          ],
          why: [
            'La clave se muestra una sola vez. Si se pierde, Rotar clave genera una nueva, y tu sistema debe actualizarla porque la anterior ya no sirve.',
            'The key is shown only once. If it is lost, Rotate key generates a new one, and your system has to update it because the old one no longer works.',
            'A chave é mostrada uma única vez. Se for perdida, Girar chave gera uma nova, e seu sistema deve atualizá-la porque a anterior já não serve.',
          ],
        },
      },
    ],
    // 7. Claude, ChatGPT and others over MCP
    [
      {
        t: 'tour',
        title: [
          'Conecta tu asistente (MCP)',
          'Connect your assistant (MCP)',
          'Conecte seu assistente (MCP)',
        ],
        img: 'pantalla-api-05-mcp',
        alt: [
          'Sección MCP de la pantalla API con la URL del servidor, la lista de herramientas y el aviso sobre los cambios',
          'MCP section of the API screen with the server URL, the list of tools and the notice about changes',
          'Seção MCP da tela API com a URL do servidor, a lista de ferramentas e o aviso sobre as mudanças',
        ],
        points: [
          {
            at: { es: [2.8, 20.8, 31.5, 4.6], en: [2.8, 20.8, 31.5, 4.6] },
            label: ['URL del servidor', 'Server URL', 'URL do servidor'],
            text: [
              'Es la dirección que pegas como conector en claude.ai o ChatGPT, o con una llave en otras herramientas.',
              'It is the address you paste as a connector in claude.ai or ChatGPT, or with a key in other tools.',
              'É o endereço que você cola como conector no claude.ai ou ChatGPT, ou com uma chave em outras ferramentas.',
            ],
          },
          {
            at: { es: [2.8, 29.5, 94.0, 21.0], en: [2.8, 29.5, 94.0, 21.0] },
            label: ['Las herramientas', 'The tools', 'As ferramentas'],
            text: [
              'Son las 29 herramientas que el asistente puede usar, y entre todas alcanzan las 307 operaciones de la API.',
              'These are the 29 tools the assistant can use, and together they reach all 307 API operations.',
              'São as 29 ferramentas que o assistente pode usar, e juntas alcançam as 307 operações da API.',
            ],
          },
          {
            at: { es: [2.8, 55.2, 94.5, 10.4], en: [2.8, 55.2, 94.5, 10.4] },
            label: ['Los cambios los apruebas tú', 'You approve the changes', 'Você aprova as mudanças'],
            text: [
              'Con una llave de solo lectura el asistente solo consulta. Lo que no se deshace se rechaza sin una confirmación explícita, y el asistente te pregunta antes.',
              'With a read-only key the assistant only looks things up. Anything that cannot be undone is refused without explicit confirmation, and the assistant asks you first.',
              'Com uma chave só de leitura o assistente apenas consulta. O que não se desfaz é recusado sem uma confirmação explícita, e o assistente pergunta antes.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Conectaste un asistente de IA con nivel Consultar y le pides cancelar una orden. ¿Qué pasa?',
            'You connected an AI assistant at the Look up level and ask it to cancel an order. What happens?',
            'Você conectou um assistente de IA no nível Consultar e pede para cancelar um pedido. O que acontece?',
          ],
          options: [
            [
              'No puede: ese nivel solo lee, y cancelar necesitaría Consultar y modificar',
              'It cannot: that level only reads, and cancelling would need Look up and modify',
              'Não pode: esse nível só lê, e cancelar exigiria Consultar e modificar',
            ],
            [
              'La cancela de inmediato, porque lo pediste tú',
              'It cancels it right away, because you asked',
              'Cancela na hora, porque você pediu',
            ],
            [
              'La cancela después de que le digas «sí» una vez',
              'It cancels it after you say "yes" once',
              'Cancela depois que você disser "sim" uma vez',
            ],
          ],
          why: [
            'Consultar da acceso de lectura. Para crear o cambiar algo hace falta Consultar y modificar, y aun así lo que no se deshace corre solo con una confirmación explícita.',
            'Look up gives read access. To create or change anything you need Look up and modify, and even then what cannot be undone runs only with an explicit confirmation.',
            'Consultar dá acesso de leitura. Para criar ou mudar algo é preciso Consultar e modificar, e mesmo assim o que não se desfaz só roda com uma confirmação explícita.',
          ],
        },
      },
    ],
    // 8. What data leaves and what does not
    [
      {
        t: 'tour',
        title: [
          'Modelo de IA',
          'AI model',
          'Modelo de IA',
        ],
        img: 'modelo-ia-01-pantalla',
        alt: [
          'Pantalla Modelo de IA con el modelo en uso, el consumo de siete y treinta días y la lista de proveedores',
          'AI model screen with the model in use, the seven and thirty day usage and the list of providers',
          'Tela Modelo de IA com o modelo em uso, o consumo de sete e trinta dias e a lista de provedores',
        ],
        points: [
          {
            at: { es: [32.5, 8.0, 50.2, 5.6], en: [32.5, 8.0, 50.2, 5.6] },
            label: ['Qué usa el modelo', 'What uses the model', 'O que usa o modelo'],
            text: [
              'El asistente, los resúmenes y el diagnóstico de datos usan un modelo de lenguaje. Puedes dejar el de StockAI o usar tu propia cuenta de otro proveedor.',
              'The assistant, the summaries and the data diagnosis use a language model. You can keep StockAI\'s or use your own account at another provider.',
              'O assistente, os resumos e o diagnóstico de dados usam um modelo de linguagem. Você pode manter o do StockAI ou usar sua própria conta em outro provedor.',
            ],
          },
          {
            at: { es: [32.5, 14.2, 50.5, 17.0], en: [32.5, 14.2, 50.5, 12.8] },
            label: ['En uso', 'In use', 'Em uso'],
            text: [
              'Dice qué modelo está en uso y cuántas consultas, fallidas y tokens enviados y recibidos llevas en 7 y 30 días.',
              'It says which model is in use and how many requests, failed ones and tokens sent and received you have over 7 and 30 days.',
              'Diz qual modelo está em uso e quantas consultas, falhas e tokens enviados e recebidos você tem em 7 e 30 dias.',
            ],
          },
          {
            at: { es: [33.6, 38.0, 48.0, 16.2], en: [33.6, 34.0, 48.0, 16.2] },
            label: ['Proveedor', 'Provider', 'Provedor'],
            text: [
              'OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek o un servidor compatible. Eliges uno y pegas su llave; si falla, StockAI no responde con otro en silencio.',
              'OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek or a compatible server. You pick one and paste its key; if it fails, StockAI does not answer with another one in silence.',
              'OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek ou um servidor compatível. Você escolhe um e cola sua chave; se falhar, o StockAI não responde com outro em silêncio.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Cuando le haces una pregunta al asistente, ¿qué le llega al proveedor del modelo de IA?',
            'When you ask the assistant a question, what reaches the AI model provider?',
            'Quando você faz uma pergunta ao assistente, o que chega ao provedor do modelo de IA?',
          ],
          options: [
            [
              'Tu pregunta, los últimos mensajes, tu nombre de pila, rol y empresa, y una selección de datos relacionados',
              'Your question, the latest messages, your first name, role and company, and a selection of related data',
              'Sua pergunta, as últimas mensagens, seu primeiro nome, cargo e empresa, e uma seleção de dados relacionados',
            ],
            [
              'Tus archivos de ventas completos, para que el modelo los revise',
              'Your complete sales files, so the model can review them',
              'Seus arquivos de vendas completos, para o modelo revisá-los',
            ],
            [
              'Todo lo anterior y además tus contraseñas y llaves',
              'All of the above plus your passwords and keys',
              'Tudo isso e também suas senhas e chaves',
            ],
          ],
          why: [
            'Salen la pregunta, el contexto reciente y datos relacionados como códigos, nombres, cantidades, costos y proveedores. No van los archivos de ventas completos, ni contraseñas ni llaves, y el pronóstico y el semáforo se calculan en StockAI sin pasar por el modelo.',
            'The question, recent context and related data such as codes, names, quantities, costs and suppliers go out. Complete sales files, passwords and keys do not, and the forecast and signal are calculated in StockAI without passing through the model.',
            'Saem a pergunta, o contexto recente e dados relacionados como códigos, nomes, quantidades, custos e fornecedores. Não vão os arquivos de vendas completos, nem senhas nem chaves, e a previsão e o semáforo são calculados no StockAI sem passar pelo modelo.',
          ],
        },
      },
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: [
        'Que otro sistema se entere de cada orden aprobada',
        'Let another system know about every approved order',
        'Fazer outro sistema saber de cada pedido aprovado',
      ],
      goal: [
        'Tu programa de facturación necesita saber cuando se aprueba una orden de compra, para no copiarla a mano.',
        'Your billing program needs to know when a purchase order is approved, so you do not copy it by hand.',
        'Seu programa de faturamento precisa saber quando um pedido de compra é aprovado, para você não copiá-lo à mão.',
      ],
      steps: [
        {
          img: 'automatizacion-06-avisos',
          alt: [
            'Pestaña Avisos automáticos sin webhooks configurados y el botón Agregar webhook',
            'Automatic notices tab with no webhooks configured and the Add webhook button',
            'Aba Avisos automáticos (Avisos automáticos) sem webhooks configurados e o botão Adicionar webhook (Agregar webhook)',
          ],
          ask: [
            'Empieza a crear un aviso para otro sistema.',
            'Start creating a notice for another system.',
            'Comece a criar um aviso para outro sistema.',
          ],
          at: { es: [86.5, 22.8, 10.2, 4.0], en: [88.2, 22.8, 8.5, 4.0] },
          hint: [
            'Es el botón verde arriba a la derecha de la tarjeta.',
            'It is the green button at the top right of the card.',
            'É o botão verde no alto à direita do cartão.',
          ],
          done: [
            'Se abre el formulario con la dirección y la lista de eventos. Recuerda que la dirección debe empezar con https y tu correo debe estar verificado.',
            'The form opens with the address and the list of events. Remember the address must start with https and your email must be verified.',
            'Abre-se o formulário com o endereço e a lista de eventos. Lembre que o endereço deve começar com https e seu e-mail deve estar verificado.',
          ],
        },
        {
          img: 'automatizacion-07-nuevo-aviso',
          alt: [
            'Formulario de webhook con la lista de eventos',
            'Webhook form with the list of events',
            'Formulário de webhook com a lista de eventos',
          ],
          ask: [
            'Elige el evento que dice que una orden de compra fue aprobada.',
            'Pick the event that says a purchase order was approved.',
            'Escolha o evento que diz que um pedido de compra foi aprovado.',
          ],
          at: { es: [19.8, 38.9, 28.5, 3.6], en: [19.8, 38.9, 25.0, 3.6] },
          hint: [
            'Está en la lista de eventos a suscribir, la tercera casilla de arriba abajo.',
            'It is in the list of events to subscribe to, the third box from the top.',
            'Está na lista de eventos a assinar, a terceira caixa de cima para baixo.',
          ],
          done: [
            'Cada evento tiene su nombre técnico en gris, como purchase_order.approved, que es el que verá tu sistema.',
            'Each event has its technical name in grey, like purchase_order.approved, which is what your system will see.',
            'Cada evento tem seu nome técnico em cinza, como purchase_order.approved, que é o que seu sistema verá.',
          ],
        },
        {
          img: 'automatizacion-07-nuevo-aviso',
          alt: [
            'Formulario de webhook con los botones Cancelar y Guardar',
            'Webhook form with the Cancel and Save buttons',
            'Formulário de webhook com os botões Cancelar e Salvar (Guardar)',
          ],
          ask: [
            'Guarda el webhook.',
            'Save the webhook.',
            'Salve o webhook.',
          ],
          at: { es: [90.2, 77.8, 5.4, 3.3], en: [91.5, 77.8, 4.2, 3.3] },
          hint: [
            'Es el botón verde al final del formulario, a la derecha de Cancelar.',
            'It is the green button at the end of the form, to the right of Cancel.',
            'É o botão verde no fim do formulário, à direita de Cancelar.',
          ],
          done: [
            'El webhook queda creado y se muestra la clave de firma una sola vez. Cópiala en tu sistema de facturación y revisa las entregas durante la primera semana.',
            'The webhook is created and the signing key is shown once. Copy it into your billing system and check the deliveries during the first week.',
            'O webhook é criado e a chave de assinatura é mostrada uma única vez. Copie-a no seu sistema de faturamento e confira as entregas durante a primeira semana.',
          ],
        },
      ],
      outcome: [
        'Cada orden aprobada llega sola a tu sistema. Si el servidor se cae, StockAI reintenta y deja una lista de entregas para completar a mano.',
        'Every approved order reaches your system by itself. If the server goes down, StockAI retries and leaves a list of deliveries to complete by hand.',
        'Cada pedido aprovado chega sozinho ao seu sistema. Se o servidor cair, o StockAI tenta de novo e deixa uma lista de entregas para completar à mão.',
      ],
    },
    {
      t: 'guide',
      title: [
        'Conectar un asistente de IA con cuidado',
        'Connect an AI assistant carefully',
        'Conectar um assistente de IA com cuidado',
      ],
      goal: [
        'Quieres preguntarle a Claude por tu stock desde el teléfono, pero no quieres que compre algo sin querer.',
        'You want to ask Claude about your stock from your phone, but you do not want it to buy something by accident.',
        'Você quer perguntar ao Claude sobre seu estoque pelo celular, mas não quer que ele compre algo sem querer.',
      ],
      steps: [
        {
          img: 'pantalla-api-05-mcp',
          alt: [
            'Sección MCP con la URL del servidor',
            'MCP section with the server URL',
            'Seção MCP com a URL do servidor',
          ],
          ask: [
            'Localiza la dirección que vas a pegar como conector en el asistente.',
            'Find the address you will paste as a connector in the assistant.',
            'Localize o endereço que você vai colar como conector no assistente.',
          ],
          at: { es: [2.8, 20.8, 31.5, 4.6], en: [2.8, 20.8, 31.5, 4.6] },
          hint: [
            'Está bajo el rótulo URL del servidor, en un recuadro gris con letra de máquina.',
            'It is under the label Server URL, in a grey box with monospaced type.',
            'Está sob o rótulo URL do servidor (URL del servidor), num quadro cinza com letra de máquina.',
          ],
          done: [
            'Esa es la dirección del servidor MCP. En claude.ai y ChatGPT la pegas como conector y inicias sesión en StockAI.',
            'That is the address of the MCP server. In claude.ai and ChatGPT you paste it as a connector and sign in to StockAI.',
            'Esse é o endereço do servidor MCP. No claude.ai e no ChatGPT você o cola como conector e entra no StockAI.',
          ],
        },
        {
          img: 'pantalla-api-05-mcp',
          alt: [
            'Sección MCP con el recuadro sobre quién aprueba los cambios',
            'MCP section with the box about who approves changes',
            'Seção MCP com o quadro sobre quem aprova as mudanças',
          ],
          ask: [
            'Encuentra dónde se explica qué pasa con lo que no se deshace.',
            'Find where it explains what happens with what cannot be undone.',
            'Encontre onde se explica o que acontece com o que não se desfaz.',
          ],
          at: { es: [2.8, 55.2, 94.5, 10.4], en: [2.8, 55.2, 94.5, 10.4] },
          hint: [
            'Es el recuadro azul claro que empieza con una frase en negrita sobre los cambios.',
            'It is the light blue box that starts with a bold sentence about changes.',
            'É o quadro azul claro que começa com uma frase em negrito sobre as mudanças.',
          ],
          done: [
            'Con solo lectura el asistente consulta. Lo que no se deshace se rechaza sin confirmación explícita y el asistente te pregunta antes.',
            'With read-only the assistant looks things up. Anything that cannot be undone is refused without explicit confirmation and the assistant asks you first.',
            'Com só leitura o assistente consulta. O que não se desfaz é recusado sem confirmação explícita e o assistente pergunta antes.',
          ],
        },
        {
          img: 'pantalla-api-05-mcp',
          alt: [
            'Parte superior de la sección MCP con el botón Generar una clave',
            'Top of the MCP section with the Generate a key button',
            'Parte superior da seção MCP com o botão Gerar uma chave (Generar una clave)',
          ],
          ask: [
            'Para una herramienta que no es claude.ai ni ChatGPT, crea la llave que necesitará.',
            'For a tool that is not claude.ai or ChatGPT, create the key it will need.',
            'Para uma ferramenta que não é o claude.ai nem o ChatGPT, crie a chave de que ela precisará.',
          ],
          at: { es: [58.0, 4.0, 16.7, 4.2], en: [67.8, 4.0, 14.5, 4.0] },
          hint: [
            'Es el botón con un icono de llave, arriba, junto a Referencia completa de la API.',
            'It is the button with a key icon, at the top, next to Full API reference.',
            'É o botão com um ícone de chave, no alto, ao lado de Referência completa da API (Referencia completa de la API).',
          ],
          done: [
            'Elige primero solo lectura. Cuando entiendas cómo se comporta, puedes subir a lectura y escritura. Cada llamada cuenta en el consumo de la pantalla y la llave se revoca en Automatización.',
            'Choose read-only first. Once you understand how it behaves, you can move up to read and write. Every call counts in the screen\'s usage and the key is revoked under Automation.',
            'Escolha primeiro só leitura. Quando entender como ele se comporta, você pode subir para leitura e escrita. Cada chamada conta no consumo da tela e a chave é revogada em Automação (Automatización).',
          ],
        },
      ],
      outcome: [
        'Empiezas con acceso de solo consulta y subes el permiso solo cuando lo decides. Si dejas de usar el asistente, lo desconectas.',
        'You start with look-up-only access and raise the permission only when you decide. If you stop using the assistant, you disconnect it.',
        'Você começa com acesso só de consulta e sobe a permissão apenas quando decidir. Se parar de usar o assistente, desconecte-o.',
      ],
    },
    { t: 'sim', sim: 'assistant' },
    {
      t: 'order',
      title: [
        'Programar un reporte semanal',
        'Schedule a weekly report',
        'Programar um relatório semanal',
      ],
      prompt: [
        'Pon los pasos en el orden correcto.',
        'Put the steps in the right order.',
        'Coloque os passos na ordem certa.',
      ],
      items: [
        [
          'Abrir Reportes programados en Configuración, Automatización y API',
          'Open Scheduled reports in Settings, Automation and API',
          'Abrir Relatórios programados em Configuração, Automação e API',
        ],
        [
          'Pulsar Nuevo reporte y escribir el nombre',
          'Press New report and type the name',
          'Clicar em Novo relatório e digitar o nome',
        ],
        [
          'Elegir Cada semana, el día y la hora',
          'Choose Every week, the day and the time',
          'Escolher A cada semana, o dia e a hora',
        ],
        [
          'Marcar las secciones y las personas que lo reciben',
          'Tick the sections and the people who receive it',
          'Marcar as seções e as pessoas que o recebem',
        ],
        [
          'Pulsar Vista previa para ver cómo saldría hoy',
          'Press Preview to see how it would look today',
          'Clicar em Pré-visualização para ver como sairia hoje',
        ],
        [
          'Pulsar Guardar',
          'Press Save',
          'Clicar em Salvar',
        ],
      ],
      why: [
        'Primero defines qué es el reporte y cuándo sale, luego qué lleva y quién lo recibe. La vista previa va antes de guardar porque no envía nada: solo te deja revisar.',
        'You first define what the report is and when it goes out, then what it carries and who receives it. The preview comes before saving because it sends nothing: it only lets you review.',
        'Primeiro você define o que é o relatório e quando sai, depois o que ele leva e quem o recebe. A pré-visualização vem antes de salvar porque não envia nada: só deixa você revisar.',
      ],
    },
    {
      t: 'match',
      title: [
        'Cada etiqueta, su significado',
        'Each label, its meaning',
        'Cada rótulo, seu significado',
      ],
      prompt: [
        'Une cada etiqueta del asistente con lo que significa.',
        'Match each assistant label with what it means.',
        'Ligue cada rótulo do assistente ao seu significado.',
      ],
      pairs: [
        [
          ['Tus datos', 'Your data', 'Seus dados'],
          ['Las cifras se comprobaron contra tus datos', 'The figures were checked against your data', 'Os números foram conferidos com seus dados'],
        ],
        [
          ['Revisa las cifras', 'Check the figures', 'Revise os números'],
          ['Alguna cifra quedó sin respaldo en tus datos', 'A figure stayed without support in your data', 'Algum número ficou sem respaldo nos seus dados'],
        ],
        [
          ['Resumen de tus datos', 'Summary of your data', 'Resumo dos seus dados'],
          ['Hecho con reglas, sin IA, cuando no hay modelo o falló', 'Made with rules, without AI, when there is no model or it failed', 'Feito com regras, sem IA, quando não há modelo ou ele falhou'],
        ],
        [
          ['General', 'General', 'Geral'],
          ['Una pregunta sobre pronósticos o sobre la plataforma', 'A question about forecasting or about the platform', 'Uma pergunta sobre previsões ou sobre a plataforma'],
        ],
        [
          ['Sin acceso', 'No access', 'Sem acesso'],
          ['Pediste algo que tu rol o tus bodegas no permiten ver', 'You asked for something your role or warehouses do not let you see', 'Você pediu algo que seu cargo ou seus depósitos não permitem ver'],
        ],
      ],
      why: [
        'Las etiquetas dicen de dónde sale cada respuesta y cuánto puedes confiar en ella. Mira siempre la etiqueta antes de decidir una compra grande.',
        'The labels say where each answer comes from and how much you can rely on it. Always check the label before deciding a big purchase.',
        'Os rótulos dizem de onde sai cada resposta e quanto você pode confiar nela. Olhe sempre o rótulo antes de decidir uma compra grande.',
      ],
    },
    {
      t: 'sort',
      title: [
        'Qué hace la voz y qué no',
        'What voice does and what it does not',
        'O que a voz faz e o que não faz',
      ],
      prompt: [
        'Pon cada orden de voz en su grupo.',
        'Put each voice command in its group.',
        'Coloque cada comando de voz no seu grupo.',
      ],
      buckets: [
        ['Lo hace al instante', 'It does it instantly', 'Faz na hora'],
        ['Primero muestra Voy a: y espera tu sí', 'It first shows I will: and waits for your yes', 'Primeiro mostra Vou: e espera seu sim'],
        ['Nunca lo hace', 'It never does it', 'Nunca faz'],
      ],
      items: [
        {
          text: ['Ve a Pedidos', 'Go to Orders', 'Vá para Pedidos'],
          bucket: 0,
          why: [
            'Abrir pantallas no cambia ningún dato.',
            'Opening screens does not change any data.',
            'Abrir telas não muda nenhum dado.',
          ],
        },
        {
          text: ['Busca arroz', 'Search for rice', 'Busque arroz'],
          bucket: 0,
          why: [
            'Buscar es una lectura y se hace al instante.',
            'Searching is a read and happens instantly.',
            'Buscar é uma leitura e acontece na hora.',
          ],
        },
        {
          text: ['Escribe 24 en el campo de stock', 'Type 24 in the stock field', 'Digite 24 no campo de estoque'],
          bucket: 1,
          why: [
            'Escribir en un campo cambia algo, así que se muestra primero y espera tu sí.',
            'Typing in a field changes something, so it is shown first and waits for your yes.',
            'Digitar num campo muda algo, então é mostrado primeiro e espera seu sim.',
          ],
        },
        {
          text: ['Pulsa el botón que guarda un cambio', 'Press the button that saves a change', 'Clique no botão que salva uma mudança'],
          bucket: 1,
          why: [
            'Un botón que cambia algo también se muestra como Voy a: antes de actuar.',
            'A button that changes something is also shown as I will: before acting.',
            'Um botão que muda algo também é mostrado como Vou: antes de agir.',
          ],
        },
        {
          text: ['Confirmar algo que no se deshace', 'Confirm something that cannot be undone', 'Confirmar algo que não se desfaz'],
          bucket: 2,
          why: [
            'Nunca pulsa una confirmación de algo irreversible: eso lo haces tú.',
            'It never presses a confirmation for something irreversible: you do that.',
            'Nunca clica numa confirmação de algo irreversível: isso é você quem faz.',
          ],
        },
        {
          text: ['Escribir una contraseña', 'Type a password', 'Digitar uma senha'],
          bucket: 2,
          why: [
            'Nunca escribe contraseñas ni toca el formulario de pago.',
            'It never types passwords or touches the payment form.',
            'Nunca digita senhas nem toca no formulário de pagamento.',
          ],
        },
      ],
    },
  ],
}
