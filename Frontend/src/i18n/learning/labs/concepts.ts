import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: [
        'Las piezas que pesan en una compra',
        'The pieces that weigh on a purchase',
        'As peças que pesam numa compra',
      ],
      img: 'inventario-07-editar',
      alt: [
        'Pantalla Inventario con las tarjetas de señales y la tabla de productos con cobertura, venta hasta que llegue y cantidad a pedir',
        'Inventory screen with the signal cards and the product table with coverage, sales until arrival and quantity to order',
        'Tela Estoque com os cartões de sinais e a tabela de produtos com cobertura, venda até chegar e quantidade a pedir',
      ],
      points: [
        {
          at: { es: [30.4, 13.9, 54.8, 11.4], en: [30.4, 13.2, 54.8, 11.4] },
          label: ['Las señales', 'The signals', 'Os sinais'],
          text: [
            'Cada tarjeta cuenta los productos en una señal: Pedir YA, Pedir pronto, OK y Sobra mercadería. Es el resumen de toda la lección.',
            'Each card counts the products in one signal: Order NOW, Order soon, OK and Overstock. It is the summary of the whole lesson.',
            'Cada cartão conta os produtos em um sinal: Pedir JÁ, Pedir em breve, OK e Excesso de estoque. É o resumo de toda a lição.',
          ],
        },
        {
          at: { es: [54.5, 64.8, 8.5, 19.5], en: [51.0, 65.0, 8.5, 21.5], pt: [52.4, 64.5, 5.5, 22.5] },
          label: ['Cobertura (D)', 'Coverage (D)', 'Cobertura (D)'],
          text: [
            'Son los días que dura el stock actual con la venta esperada. La señal compara este número con el tiempo de entrega.',
            'These are the days your current stock lasts at the expected sales. The signal compares this number with the lead time.',
            'São os dias que o estoque atual dura com a venda esperada. O sinal compara esse número com o prazo de entrega.',
          ],
        },
        {
          at: { es: [76.5, 87.0, 9.5, 11.0], en: [72.0, 88.0, 9.5, 11.0], pt: [75.3, 94.6, 5, 5] },
          label: ['Cantidad a pedir', 'Quantity to order', 'Quantidade a pedir'],
          text: [
            'Sale del punto de reorden menos el stock y lo que viene en camino. Solo los productos en Pedir YA y Pedir pronto la llevan.',
            'It comes from the reorder point minus the stock and what is on the way. Only products in Order NOW and Order soon carry it.',
            'Sai do ponto de reposição menos o estoque e o que está a caminho. Só os produtos em Pedir JÁ e Pedir em breve a levam.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 1. Lead time and its variability
    [
      {
        t: 'tour',
        title: [
          'Tiempo de entrega y variabilidad por proveedor',
          'Lead time and variability by supplier',
          'Prazo de entrega e variabilidade por fornecedor',
        ],
        img: 'proveedores-02-formulario',
        alt: [
          'Lista de proveedores con las columnas Tiempo de entrega, Cuánto se atrasa y Aprendizaje',
          'Supplier list with the columns Lead time, How much it slips and Learning',
          'Lista de fornecedores com as colunas Prazo de entrega, Quanto atrasa e Aprendizado',
        ],
        points: [
          {
            at: { es: [27.0, 75.0, 10.5, 22.0], en: [28.0, 75.0, 8.0, 22.0] },
            label: ['Tiempo de entrega', 'Lead time', 'Prazo de entrega'],
            text: [
              'Es el tiempo con el que se planifica hoy a ese proveedor: aprendido, el de la ficha, o 15 días si no hay ninguno.',
              'It is the time used to plan for that supplier today: learned, the one on the card, or 15 days if there is none.',
              'É o prazo com que se planeja hoje esse fornecedor: aprendido, o da ficha, ou 15 dias se não houver nenhum.',
            ],
          },
          {
            at: { es: [38.0, 75.0, 9.0, 22.0], en: [35.0, 75.0, 10.0, 22.0] },
            label: ['Cuánto se atrasa', 'How much it slips', 'Quanto atrasa'],
            text: [
              'Es la variabilidad: cuánto cambia el tiempo de una entrega a otra. Entra en la fórmula del colchón.',
              'This is the variability: how much the time changes from one delivery to the next. It goes into the cushion formula.',
              'É a variabilidade: quanto o prazo muda de uma entrega para outra. Entra na fórmula do colchão.',
            ],
          },
          {
            at: { es: [48.0, 75.0, 20.5, 22.0], en: [45.0, 75.0, 24.0, 22.0], pt: [46.8, 75, 19.6, 22] },
            label: ['Aprendizaje', 'Learning', 'Aprendizado'],
            text: [
              'Dice cuántas entregas lleva registradas el proveedor. Con 3 órdenes recibidas, StockAI ajusta el tiempo de entrega por su cuenta.',
              'It says how many deliveries are recorded for the supplier. Once 3 orders are received, StockAI adjusts the lead time on its own.',
              'Diz quantas entregas o fornecedor tem registradas. Com 3 pedidos recebidos, o StockAI ajusta o prazo de entrega por conta própria.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'La ficha de un proveedor dice 7 días. En tres recepciones completas tardó 10, 12 y 14. ¿Con cuántos días planifica StockAI?',
            'A supplier card says 7 days. In three complete receipts it took 10, 12 and 14. How many days does StockAI plan with?',
            'A ficha de um fornecedor diz 7 dias. Em três recebimentos completos ele levou 10, 12 e 14. Com quantos dias o StockAI planeja?',
          ],
          options: [
            ['12 días, el promedio de las tres recepciones', '12 days, the average of the three receipts', '12 dias, a média dos três recebimentos'],
            ['7 días, porque es lo que prometió el proveedor', '7 days, because it is what the supplier promised', '7 dias, porque é o que o fornecedor prometeu'],
            ['14 días, la entrega más lenta', '14 days, the slowest delivery', '14 dias, a entrega mais lenta'],
          ],
          why: [
            'Con 3 recepciones completas o más, la evidencia manda sobre lo declarado: (10 + 12 + 14) ÷ 3 = 12.',
            'With 3 or more complete receipts, evidence beats what was declared: (10 + 12 + 14) ÷ 3 = 12.',
            'Com 3 ou mais recebimentos completos, a evidência vale mais que o declarado: (10 + 12 + 14) ÷ 3 = 12.',
          ],
        },
      },
    ],
    // 2. Coverage and reorder point
    [
      {
        t: 'tour',
        title: [
          'De la cobertura a la cantidad',
          'From coverage to quantity',
          'Da cobertura à quantidade',
        ],
        img: 'inventario-07-editar',
        alt: [
          'Tabla de Inventario con las columnas de cobertura, venta hasta que llegue y cantidad a pedir',
          'Inventory table with the columns coverage, sales until arrival and quantity to order',
          'Tabela de Estoque com as colunas de cobertura, venda até chegar e quantidade a pedir',
        ],
        points: [
          {
            at: { es: [54.5, 64.8, 8.5, 19.5], en: [51.0, 65.0, 8.5, 21.5], pt: [52.4, 64.5, 5.5, 22.5] },
            label: ['Cobertura (D)', 'Coverage (D)', 'Cobertura (D)'],
            text: [
              'Tu posición (stock más lo que llega a tiempo en camino) dividida entre la venta esperada por día. Un 2 d significa que dura dos días.',
              'Your position (stock plus what is on the way and arrives in time) divided by expected sales per day. A 2 d means it lasts two days.',
              'Sua posição (estoque mais o que está a caminho e chega a tempo) dividida pela venda esperada por dia. Um 1 d significa que dura um dia.',
            ],
          },
          {
            at: { es: [76.5, 87.0, 9.5, 11.0], en: [72.0, 88.0, 9.5, 11.0], pt: [75.3, 94.6, 5, 5] },
            label: ['Cantidad a pedir', 'Quantity to order', 'Quantidade a pedir'],
            text: [
              'Punto de reorden menos stock menos lo que viene en camino, nunca menos de cero. Aquí aparecen 503 y 262 unidades.',
              'Reorder point minus stock minus what is on the way, never below zero. Here 503 and 262 units appear.',
              'Ponto de reposição menos estoque menos o que está a caminho, nunca menos que zero. Aqui aparecem 565 unidades.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Vendes 5 por día, el proveedor tarda 6 días, le pides cada 4 y el colchón es 10. ¿Cuál es el punto de reorden?',
            'You sell 5 per day, the supplier takes 6 days, you order every 4 and the cushion is 10. What is the reorder point?',
            'Você vende 5 por dia, o fornecedor leva 6 dias, você pede a cada 4 e o colchão é 10. Qual é o ponto de reposição?',
          ],
          options: [
            ['60', '60', '60'],
            ['40', '40', '40'],
            ['50', '50', '50'],
          ],
          why: [
            '5 × (6 + 4) + 10 = 60. Los 4 días de frecuencia entran porque el pedido de hoy tiene que durar hasta que llegue el siguiente.',
            '5 × (6 + 4) + 10 = 60. The 4 days of frequency count because today\'s order has to last until the next one arrives.',
            '5 × (6 + 4) + 10 = 60. Os 4 dias de frequência entram porque o pedido de hoje precisa durar até chegar o próximo.',
          ],
        },
      },
    ],
    // 3. Safety stock and service level
    [
      {
        t: 'check',
        question: {
          q: [
            'Subes el nivel de servicio de un producto de 95 % a 99 %. ¿Qué pasa con el colchón?',
            'You raise a product\'s service level from 95% to 99%. What happens to the cushion?',
            'Você sobe o nível de serviço de um produto de 95% para 99%. O que acontece com o colchão?',
          ],
          options: [
            [
              'Crece, porque z pasa de 1,645 a 2,326 y cada punto extra cuesta más',
              'It grows, because z goes from 1.645 to 2.326 and each extra point costs more',
              'Cresce, porque z passa de 1,645 para 2,326 e cada ponto extra custa mais',
            ],
            [
              'Se queda igual, porque depende solo del pronóstico',
              'It stays the same, because it depends only on the forecast',
              'Fica igual, porque depende só da previsão',
            ],
            [
              'Baja, porque el producto queda mejor protegido',
              'It goes down, because the product is better protected',
              'Diminui, porque o produto fica mais protegido',
            ],
          ],
          why: [
            'El colchón es z por la variación combinada de la venta y del proveedor. Un z mayor da un colchón mayor, y con él, un punto de reorden más alto.',
            'The cushion is z times the combined variation of sales and supplier. A larger z gives a larger cushion, and with it a higher reorder point.',
            'O colchão é z vezes a variação combinada da venda e do fornecedor. Um z maior dá um colchão maior e, com ele, um ponto de reposição mais alto.',
          ],
        },
      },
    ],
    // 4. The five signals
    [
      {
        t: 'tour',
        title: [
          'Reglas del semáforo',
          'Stock signal rules',
          'Regras do semáforo',
        ],
        img: 'configurar-inventario-05-reglas',
        alt: [
          'Pantalla de Reglas del semáforo en Configurar inventario, con los valores de Pedir YA y Sobra mercadería y un ejemplo',
          'Stock signal rules screen in Configure inventory, with the Order NOW and Overstock values and an example',
          'Tela Regras do semáforo em Configurar estoque, com os valores de Pedir JÁ e Excesso de estoque e um exemplo',
        ],
        points: [
          {
            at: { es: [3.0, 25.0, 46.5, 13.9], en: [3.0, 25.0, 46.5, 13.9] },
            label: ['Pedir YA', 'Order NOW', 'Pedir JÁ'],
            text: [
              'Se enciende cuando el stock alcanza para menos de este múltiplo del tiempo de entrega. De fábrica es 0,5, y se permite entre 0,1 y 0,95.',
              'It lights up when stock covers less than this multiple of the lead time. The factory value is 0.5, allowed between 0.1 and 0.95.',
              'Acende quando o estoque dura menos que este múltiplo do prazo de entrega. De fábrica é 0,5, permitido entre 0,1 e 0,95.',
            ],
          },
          {
            at: { es: [50.5, 25.0, 46.5, 13.9], en: [50.5, 25.0, 46.5, 13.9] },
            label: ['Sobra mercadería', 'Overstock', 'Excesso de estoque'],
            text: [
              'Se enciende cuando el stock alcanza para este múltiplo del tiempo de entrega o más. De fábrica es 3, y se permite entre 1,5 y 12.',
              'It lights up when stock covers this multiple of the lead time or more. The factory value is 3, allowed between 1.5 and 12.',
              'Acende quando o estoque dura este múltiplo do prazo de entrega ou mais. De fábrica é 3, permitido entre 1,5 e 12.',
            ],
          },
          {
            at: { es: [3.0, 40.6, 69.0, 5.2], en: [3.0, 40.6, 69.0, 5.2], pt: [3, 39.4, 71, 7.3] },
            label: ['Pedir pronto no es un múltiplo', 'Order soon is not a multiple', 'Pedir em breve não é um múltiplo'],
            text: [
              'Se enciende cuando el stock baja del punto de reorden. No se configura aquí: para que avise antes, sube el nivel de servicio del producto.',
              'It lights up when stock drops below the reorder point. It is not set here: for an earlier warning, raise the product\'s service level.',
              'Acende quando o estoque cai abaixo do ponto de reposição. Não se configura aqui: para avisar antes, suba o nível de serviço do produto.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un producto vende 10 por día, el proveedor tarda 8 días y quedan 30 unidades. Con las reglas de fábrica, ¿qué señal tiene?',
            'A product sells 10 per day, the supplier takes 8 days and 30 units are left. With the factory rules, what signal does it have?',
            'Um produto vende 10 por dia, o fornecedor leva 8 dias e restam 30 unidades. Com as regras de fábrica, que sinal ele tem?',
          ],
          options: [
            ['Pedir YA', 'Order NOW', 'Pedir JÁ'],
            ['Pedir pronto', 'Order soon', 'Pedir em breve'],
            ['OK', 'OK', 'OK'],
          ],
          why: [
            'La cobertura es 30 ÷ 10 = 3 días. Pedir YA se enciende por debajo de 0,5 × 8 = 4 días. Como 3 es menor que 4, es Pedir YA.',
            'Coverage is 30 ÷ 10 = 3 days. Order NOW lights up below 0.5 × 8 = 4 days. Since 3 is less than 4, it is Order NOW.',
            'A cobertura é 30 ÷ 10 = 3 dias. Pedir JÁ acende abaixo de 0,5 × 8 = 4 dias. Como 3 é menor que 4, é Pedir JÁ.',
          ],
        },
      },
    ],
    // 5. How much to order
    [
      {
        t: 'check',
        question: {
          q: [
            'El punto de reorden es 140, tienes 90 unidades, vienen 20 en camino y el mínimo del proveedor es 25. ¿Cuánto se sugiere?',
            'The reorder point is 140, you have 90 units, 20 are on the way and the supplier minimum is 25. How much is suggested?',
            'O ponto de reposição é 140, você tem 90 unidades, 20 estão a caminho e o mínimo do fornecedor é 25. Quanto se sugere?',
          ],
          options: [
            ['30 unidades', '30 units', '30 unidades'],
            ['25 unidades', '25 units', '25 unidades'],
            ['50 unidades', '50 units', '50 unidades'],
          ],
          why: [
            '140 - 90 - 20 = 30. Como 30 supera el mínimo de 25, se pide 30. El mínimo es un piso, no un múltiplo.',
            '140 - 90 - 20 = 30. Since 30 is above the minimum of 25, 30 is ordered. The minimum is a floor, not a multiple.',
            '140 - 90 - 20 = 30. Como 30 supera o mínimo de 25, pede-se 30. O mínimo é um piso, não um múltiplo.',
          ],
        },
      },
    ],
    // 6. ABC and XYZ
    [
      {
        t: 'tour',
        title: [
          'Nivel de servicio por clase ABC',
          'Service level by ABC class',
          'Nível de serviço por classe ABC',
        ],
        img: 'configurar-inventario-07-nivel-servicio',
        alt: [
          'Tabla Nivel de servicio por clase ABC con productos, valor de la demanda, nivel actual, sugerido y botones Aplicar',
          'Service level by ABC class table with products, demand value, current level, suggested level and Apply buttons',
          'Tabela Nível de serviço por classe ABC com produtos, valor da demanda, nível atual, sugerido e botões Aplicar',
        ],
        points: [
          {
            at: { es: [31.5, 32.6, 8.5, 45.7], en: [26.0, 34.3, 8.5, 48.1], pt: [28.9, 32.6, 11.3, 45.7] },
            label: ['Valor de la demanda', 'Demand value', 'Valor da demanda'],
            text: [
              'La clase A son los productos que juntos suman el 80 % del valor, la B llega hasta el 95 % y la C es el resto. Aquí A pesa 81,3 %.',
              'Class A is the products that together make up 80% of the value, B goes up to 95% and C is the rest. Here A weighs 81.3%.',
              'A classe A são os produtos que juntos somam 80% do valor, a B chega a 95% e a C é o resto. Aqui a A pesa 81,3%.',
            ],
          },
          {
            at: { es: [63.7, 32.6, 7.2, 45.7], en: [60.4, 34.3, 7.0, 48.1], pt: [61.8, 32.6, 9.3, 45.7] },
            label: ['Sugerido', 'Suggested', 'Sugerido'],
            text: [
              'StockAI sugiere 98 % para A, 95 % para B y 90 % para C. Es una sugerencia: no cambia nada hasta que la apliques.',
              'StockAI suggests 98% for A, 95% for B and 90% for C. It is a suggestion: nothing changes until you apply it.',
              'O StockAI sugere 98% para A, 95% para B e 90% para C. É uma sugestão: nada muda até você aplicá-la.',
            ],
          },
          {
            at: { es: [90.3, 42.0, 6.2, 8.8], en: [91.0, 44.2, 5.5, 9.2], pt: [90.6, 44.3, 5.5, 9] },
            label: ['Aplicar', 'Apply', 'Aplicar'],
            text: [
              'Aplica el nivel sugerido a esa clase y solo toca los productos que usan el valor de fábrica. Si la clase ya está en lo sugerido, el botón dice Sin cambios.',
              'It applies the suggested level to that class and only touches products that use the factory value. If the class is already at the suggestion, the button says No changes.',
              'Aplica o nível sugerido a essa classe e só toca nos produtos que usam o valor de fábrica. Se a classe já está no sugerido, o botão diz Sem alterações.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un producto no tiene costo registrado. ¿Cómo lo trata la clasificación ABC?',
            'A product has no cost on record. How does the ABC classification treat it?',
            'Um produto não tem custo registrado. Como a classificação ABC o trata?',
          ],
          options: [
            [
              'Como si costara 1, así que puede caer en una clase que no le toca',
              'As if it cost 1, so it may land in a class it does not belong to',
              'Como se custasse 1, então pode cair numa classe que não lhe cabe',
            ],
            [
              'Como si costara 0, y queda siempre en la clase C',
              'As if it cost 0, and it always lands in class C',
              'Como se custasse 0, e fica sempre na classe C',
            ],
            [
              'Se deja fuera de la clasificación hasta que alguien cargue el costo',
              'It is left out of the classification until someone loads the cost',
              'Fica de fora da classificação até alguém carregar o custo',
            ],
          ],
          why: [
            'El valor es venta por día por costo, y un producto sin costo entra con 1. Cargar el costo real corrige la clase.',
            'The value is sales per day times cost, and a product with no cost enters as 1. Loading the real cost corrects the class.',
            'O valor é venda por dia vezes custo, e um produto sem custo entra com 1. Carregar o custo real corrige a classe.',
          ],
        },
      },
    ],
    // 7. Overstock, idle money and volume discounts
    [
      {
        t: 'tour',
        title: [
          'Escalas de precio de un proveedor',
          'Price breaks of a supplier',
          'Faixas de preço de um fornecedor',
        ],
        img: 'proveedores-03-escalas',
        alt: [
          'Panel de Escalas de precio de un proveedor con el formulario para agregar una escala',
          'Price breaks panel of a supplier with the form to add a tier',
          'Painel de Faixas de preço de um fornecedor com o formulário para adicionar uma faixa',
        ],
        points: [
          {
            at: { es: [2.8, 47.0, 43.0, 6.0], en: [2.8, 44.7, 40.0, 7.0], pt: [2.7, 47, 46.7, 6] },
            label: ['Para qué sirven', 'What they are for', 'Para que servem'],
            text: [
              'A partir de cierta cantidad, cada unidad cuesta menos. Se usan para sugerir cuándo conviene pedir más.',
              'From a certain quantity on, each unit costs less. They are used to suggest when it is worth ordering more.',
              'A partir de certa quantidade, cada unidade custa menos. São usadas para sugerir quando vale a pena pedir mais.',
            ],
          },
          {
            at: { es: [2.7, 75.0, 85.0, 14.0], en: [2.7, 73.8, 90.0, 15.0] },
            label: ['Producto, cantidad y precio', 'Product, quantity and price', 'Produto, quantidade e preço'],
            text: [
              'Cada escala lleva un producto, una cantidad mínima y un precio unitario. Sin escalas cargadas, no hay nada que evaluar.',
              'Each tier carries a product, a minimum quantity and a unit price. With no tiers loaded, there is nothing to evaluate.',
              'Cada faixa leva um produto, uma quantidade mínima e um preço unitário. Sem faixas carregadas, não há nada a avaliar.',
            ],
          },
          {
            at: { es: [87.5, 76.0, 10.0, 14.0], en: [90.5, 74.5, 7.0, 14.5] },
            label: ['Agregar escala', 'Add tier', 'Adicionar faixa'],
            text: [
              'Guarda la escala. A partir de ahí, el Panel de compras puede mostrar Te conviene subir la cantidad cuando el ahorro supera el costo de mantener.',
              'It saves the tier. From then on, the Purchasing panel can show that it is worth raising the quantity when the saving beats the cost of holding.',
              'Salva a faixa. A partir daí, o Painel de compras pode mostrar que vale aumentar a quantidade quando a economia supera o custo de manter.',
            ],
          },
        ],
      },
      {
        t: 'shot',
        img: 'inventario-16-dinero-parado',
        alt: [
          'Análisis Dinero parado en Inventario con el mínimo de días sin moverse y el mensaje de que no hay dinero parado',
          'Money not moving analysis in Inventory with the minimum days without moving and the message that nothing is sitting idle',
          'Análise Dinheiro parado em Estoque com o mínimo de dias sem mover e a mensagem de que não há dinheiro parado',
        ],
        caption: [
          'Dinero parado lista los productos cuyo stock no ha bajado en el número de días que fijas arriba a la derecha. Aquí está en 7 y ningún producto cumple. Los que no tienen costo quedan fuera del total.',
          'Money not moving lists products whose stock has not fallen in the number of days you set at the top right. Here it is 7 and no product qualifies. Products with no cost are left out of the total.',
          'Dinheiro parado lista os produtos cujo estoque não caiu no número de dias que você define no alto à direita. Aqui está em 7 e nenhum produto se encaixa. Os que não têm custo ficam fora do total.',
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'En Inventario, el análisis Dinero parado muestra productos. ¿Qué tienen en común?',
            'In Inventory, the Money not moving analysis shows products. What do they have in common?',
            'Em Estoque, a análise Dinheiro parado mostra produtos. O que eles têm em comum?',
          ],
          options: [
            [
              'Su stock no ha bajado en los días mínimos que fijaste, según el registro real',
              'Their stock has not fallen in the minimum days you set, according to the actual record',
              'O estoque deles não caiu nos dias mínimos que você definiu, segundo o registro real',
            ],
            [
              'Todos están en la señal Sobra mercadería',
              'All of them are in the Overstock signal',
              'Todos estão no sinal Excesso de estoque',
            ],
            [
              'No tienen ventas pronosticadas para los próximos meses',
              'They have no forecast sales for the coming months',
              'Não têm vendas previstas para os próximos meses',
            ],
          ],
          why: [
            'Dinero parado mira el registro de movimiento del stock, no la señal. Puede incluir productos en OK.',
            'Money not moving looks at the stock movement record, not at the signal. It can include products in OK.',
            'Dinheiro parado olha o registro de movimento do estoque, não o sinal. Pode incluir produtos em OK.',
          ],
        },
      },
    ],
    // 8. Lost sales and hidden stockouts
    [
      {
        t: 'tour',
        title: [
          'Costo de ignorar',
          'Cost of ignoring',
          'Custo de ignorar',
        ],
        img: 'inventario-20-costo-ignorar',
        alt: [
          'Análisis Costo de ignorar con las fechas, los días de margen, las tarjetas de resumen y la tabla de productos marcados',
          'Cost of ignoring analysis with the dates, the days of margin, the summary cards and the table of flagged products',
          'Análise Custo de ignorar com as datas, os dias de margem, os cartões de resumo e a tabela de produtos marcados',
        ],
        points: [
          {
            at: { es: [17.9, 36.8, 38.5, 3.8], en: [63.5, 33.0, 34.0, 3.2], pt: [17.9, 36.7, 36.6, 3.8] },
            label: ['Fechas y días de margen', 'Dates and days of margin', 'Datas e dias de margem'],
            text: [
              'Eliges el periodo y cuántos días de margen tienes para pedir. De fábrica son 14.',
              'You choose the period and how many days of margin you have to order. The default is 14.',
              'Você escolhe o período e quantos dias de margem tem para pedir. O padrão é 14.',
            ],
          },
          {
            at: { es: [17.9, 41.0, 79.5, 8.2], en: [17.9, 37.5, 79.5, 8.2] },
            label: ['El resumen', 'The summary', 'O resumo'],
            text: [
              'Cuenta cuántos productos marcó el semáforo, cuántos pediste a tiempo, cuántos probablemente se quedaron sin stock y cuántos no se pueden saber.',
              'It counts how many products the signal flagged, how many you ordered in time, how many probably ran out of stock and how many cannot be told.',
              'Conta quantos produtos o semáforo marcou, quantos você pediu a tempo, quantos provavelmente ficaram sem estoque e quantos não é possível saber.',
            ],
          },
          {
            at: { es: [55.0, 62.8, 9.5, 36.0], en: [56.0, 59.2, 11.0, 40.0], pt: [54.3, 62.8, 8.6, 36] },
            label: ['Resultado', 'Outcome', 'Resultado'],
            text: [
              'Dice, producto por producto, si pediste a tiempo o no se puede saber. Solo habla de quiebre cuando de verdad se vio el stock en cero.',
              'It says, product by product, whether you ordered in time or it cannot be told. It only talks about a stockout when stock was actually seen at zero.',
              'Diz, produto por produto, se você pediu a tempo ou não é possível saber. Só fala de ruptura quando o estoque foi realmente visto em zero.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Indicas la columna de inventario al confirmar tus ventas. Un producto estuvo agotado y StockAI corrige esos días. ¿Hasta cuánto puede subir una venta?',
            'You mark the inventory column when you confirm your sales. A product was out of stock and StockAI corrects those days. How high can a sale be raised?',
            'Você indica a coluna de estoque ao confirmar suas vendas. Um produto esteve esgotado e o StockAI corrige esses dias. Até quanto uma venda pode subir?',
          ],
          options: [
            [
              'Hasta 3 veces el nivel que la serie venía vendiendo, y nunca baja una venta',
              'Up to 3 times the level the series was selling, and it never lowers a sale',
              'Até 3 vezes o nível que a série vinha vendendo, e nunca baixa uma venda',
            ],
            [
              'Hasta el doble del stock que había antes del faltante',
              'Up to twice the stock there was before the stockout',
              'Até o dobro do estoque que havia antes da falta',
            ],
            [
              'Sin tope, hasta que el promedio coincida con el de los meses anteriores',
              'No cap, until the average matches the earlier months',
              'Sem teto, até a média coincidir com a dos meses anteriores',
            ],
          ],
          why: [
            'La corrección sube la venta hasta lo que la serie venía vendiendo, según el nivel reciente y el día de la semana, con un tope de 3 veces el nivel. Necesita al menos 14 periodos sin faltante por producto.',
            'The correction raises the sale to what the series was selling, based on the recent level and weekday, capped at 3 times the level. It needs at least 14 periods without a stockout per product.',
            'A correção sobe a venda até o que a série vinha vendendo, segundo o nível recente e o dia da semana, com teto de 3 vezes o nível. Precisa de pelo menos 14 períodos sem falta por produto.',
          ],
        },
      },
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: [
        'Dar de alta un proveedor con su ritmo de compra',
        'Add a supplier with its buying rhythm',
        'Cadastrar um fornecedor com seu ritmo de compra',
      ],
      goal: [
        'Le pides a un proveedor todas las semanas y quiere un pedido mínimo de 2 cajas. Quieres que StockAI lo tenga en cuenta al calcular la cantidad.',
        'You order from a supplier every week and it wants a minimum order of 2 boxes. You want StockAI to take it into account when it calculates the quantity.',
        'Você pede a um fornecedor toda semana e ele quer um pedido mínimo de 2 caixas. Você quer que o StockAI considere isso ao calcular a quantidade.',
      ],
      steps: [
        {
          img: 'proveedores-02-formulario',
          alt: [
            'Formulario de proveedor con el campo Frecuencia de pedido en 7 días',
            'Supplier form with the Order frequency field set to 7 days',
            'Formulário de fornecedor com o campo Frequência de pedido (dias) em 7 dias',
          ],
          ask: [
            'Indica cada cuánto le pides a este proveedor.',
            'Set how often you order from this supplier.',
            'Indique a cada quanto tempo você pede a este fornecedor.',
          ],
          at: { es: [18.5, 8.3, 38.7, 6.7], en: [18.5, 8.3, 38.7, 6.7] },
          hint: [
            'Es el campo con el número 7, arriba, cuya etiqueta dice Frecuencia de pedido (días).',
            'It is the field with the number 7, at the top, whose label says Order frequency (days).',
            'É o campo com o número 7, no alto, cuja etiqueta diz Frequência de pedido (dias).',
          ],
          done: [
            'La frecuencia entra en el punto de reorden: el pedido de hoy tiene que durar hasta que llegue el siguiente. Si la dejas vacía, StockAI usa la que aprendió de tus órdenes o supone 7 días.',
            'The frequency goes into the reorder point: today\'s order has to last until the next one arrives. If you leave it empty, StockAI uses the one it learned from your orders or assumes 7 days.',
            'A frequência entra no ponto de reposição: o pedido de hoje precisa durar até chegar o próximo. Se ficar vazia, o StockAI usa a que aprendeu dos seus pedidos ou supõe 7 dias.',
          ],
        },
        {
          img: 'proveedores-02-formulario',
          alt: [
            'Sección Pedido mínimo y envío del formulario de proveedor',
            'Minimum order and shipping section of the supplier form',
            'Seção Pedido mínimo e envio do formulário de fornecedor',
          ],
          ask: [
            'Busca dónde se anota el pedido mínimo en unidades.',
            'Find where the minimum order in units is entered.',
            'Procure onde se anota o pedido mínimo em unidades.',
          ],
          at: { es: [58.0, 24.0, 39.0, 6.5], en: [58.0, 24.0, 39.0, 6.5] },
          hint: [
            'Está bajo Pedido mínimo y envío, en la columna de la derecha, junto al monto.',
            'It is under Minimum order and shipping, in the right-hand column, next to the amount.',
            'Está sob Pedido mínimo e envio, na coluna da direita, ao lado do valor.',
          ],
          done: [
            'El plan con restricciones del Panel de compras ajusta el pedido a estos datos. Si el proveedor solo vende cajas cerradas, se anota Unidades por caja en el producto y la cantidad sugerida ya sube a cajas completas.',
            'The constrained plan in the Purchasing panel fits the order to these figures. If the supplier only sells closed boxes, Units per box goes on the product and the suggested quantity is already rounded up to whole boxes.',
            'O plano com restrições do Painel de compras ajusta o pedido a esses dados. Se o fornecedor só vende caixas fechadas, anota-se Unidades por caixa no produto e a quantidade sugerida já sobe para caixas inteiras.',
          ],
        },
        {
          img: 'proveedores-02-formulario',
          alt: [
            'Final del formulario con el botón Crear proveedor',
            'End of the form with the Create supplier button',
            'Final do formulário com o botão Criar fornecedor',
          ],
          ask: [
            'Guarda el proveedor.',
            'Save the supplier.',
            'Salve o fornecedor.',
          ],
          at: { es: [86.5, 60.0, 10.5, 4.5], en: [87.2, 60.0, 9.8, 4.5] },
          hint: [
            'Es el botón verde en la esquina inferior derecha del formulario.',
            'It is the green button at the bottom right of the form.',
            'É o botão verde no canto inferior direito do formulário.',
          ],
          done: [
            'El proveedor aparece en la lista. Mientras no tenga 3 entregas registradas, su tiempo de entrega y su variabilidad vienen de la ficha.',
            'The supplier appears in the list. Until it has 3 deliveries recorded, its lead time and variability come from the card.',
            'O fornecedor aparece na lista. Enquanto não tiver 3 entregas registradas, seu prazo de entrega e variabilidade vêm da ficha.',
          ],
        },
      ],
      outcome: [
        'El proveedor queda con su frecuencia y su mínimo. Cuando lleguen 3 órdenes completas, StockAI aprenderá su tiempo de entrega real.',
        'The supplier now has its frequency and minimum. Once 3 complete orders arrive, StockAI will learn its real lead time.',
        'O fornecedor fica com sua frequência e seu mínimo. Quando chegarem 3 pedidos completos, o StockAI aprenderá seu prazo real de entrega.',
      ],
    },
    {
      t: 'guide',
      title: [
        'Proteger más a los productos importantes',
        'Protect the important products more',
        'Proteger mais os produtos importantes',
      ],
      goal: [
        'Quieres 98 % de seguridad en los productos de la clase A y una regla del semáforo aparte para un proveedor muy lento.',
        'You want 98% safety on class A products and a separate stock signal rule for a very slow supplier.',
        'Você quer 98% de segurança nos produtos da classe A e uma regra de semáforo separada para um fornecedor muito lento.',
      ],
      steps: [
        {
          img: 'configurar-inventario-07-nivel-servicio',
          alt: [
            'Tabla Nivel de servicio por clase ABC con el botón Aplicar en las clases A y C',
            'Service level by ABC class table with the Apply button on classes A and C',
            'Tabela Nível de serviço por classe ABC com o botão Aplicar nas classes A e C',
          ],
          ask: [
            'Aplica el nivel sugerido solo a los productos de la clase A.',
            'Apply the suggested level to class A products only.',
            'Aplique o nível sugerido só aos produtos da classe A.',
          ],
          at: { es: [90.3, 42.0, 6.2, 8.8], en: [91.0, 44.2, 5.5, 9.2], pt: [90.6, 44.3, 5.5, 9] },
          hint: [
            'Es el botón verde de la primera fila de la tabla, la de la clase A, en el borde derecho.',
            'It is the green button on the first row of the table, the class A one, at the right edge.',
            'É o botão verde da primeira linha da tabela, a da classe A, na borda direita.',
          ],
          done: [
            'Los productos de la clase A que usan el valor de fábrica pasan a 98 %. Los que ya tenían un nivel puesto a mano no cambian.',
            'Class A products that use the factory value move to 98%. Those with a level set by hand do not change.',
            'Os produtos da classe A que usam o valor de fábrica passam a 98%. Os que já tinham um nível definido à mão não mudam.',
          ],
        },
        {
          img: 'configurar-inventario-05-reglas',
          alt: [
            'Reglas del semáforo con el selector Aplicar a en Toda la empresa',
            'Stock signal rules with the Apply to selector on The whole company',
            'Regras do semáforo com o seletor Aplicar a em Toda a empresa',
          ],
          ask: [
            'Cambia a quién se aplica la regla, de toda la empresa a un solo proveedor.',
            'Change who the rule applies to, from the whole company to a single supplier.',
            'Mude a quem a regra se aplica, de toda a empresa para um único fornecedor.',
          ],
          at: { es: [7.6, 19.3, 21.7, 4.4], en: [7.5, 19.3, 20.5, 4.4] },
          hint: [
            'Es la lista desplegable junto a Aplicar a, justo bajo el título de las reglas.',
            'It is the dropdown next to Apply to, right under the title of the rules.',
            'É a lista suspensa ao lado de Aplicar a, logo abaixo do título das regras.',
          ],
          done: [
            'Una excepción manda sobre la regla de la empresa para los productos de ese proveedor. Un proveedor que entrega en 3 días y uno que importa en 45 no necesitan la misma regla.',
            'An exception overrides the company rule for that supplier\'s products. A supplier who delivers in 3 days and one who imports in 45 do not need the same rule.',
            'Uma exceção vale mais que a regra da empresa para os produtos desse fornecedor. Um fornecedor que entrega em 3 dias e outro que importa em 45 não precisam da mesma regra.',
          ],
        },
        {
          img: 'configurar-inventario-05-reglas',
          alt: [
            'Reglas del semáforo con el botón Guardar reglas',
            'Stock signal rules with the Save rules button',
            'Regras do semáforo com o botão Salvar regras',
          ],
          ask: [
            'Guarda la regla una vez que hayas visto cuántos productos cambiarían de señal.',
            'Save the rule once you have seen how many products would change signal.',
            'Salve a regra depois de ver quantos produtos mudariam de sinal.',
          ],
          at: { es: [3.0, 75.0, 11.0, 4.4], en: [3.0, 75.0, 8.8, 4.4], pt: [3, 75.5, 9.9, 4.2] },
          hint: [
            'Es el botón de la izquierda, debajo del cuadro de ejemplo.',
            'It is the button on the left, below the example box.',
            'É o botão da esquerda, abaixo do quadro de exemplo.',
          ],
          done: [
            'La regla se guarda. Antes de guardar ves cuántos productos cambiarían de señal, para no mover el semáforo a ciegas.',
            'The rule is saved. Before saving you see how many products would change signal, so you do not move the signal blindly.',
            'A regra é salva. Antes de salvar você vê quantos produtos mudariam de sinal, para não mexer no semáforo às cegas.',
          ],
        },
      ],
      outcome: [
        'Las clases importantes quedan mejor protegidas y el proveedor lento tiene su propia regla, sin cambiar la del resto de la empresa.',
        'The important classes are better protected and the slow supplier has its own rule, without changing the rest of the company.',
        'As classes importantes ficam mais protegidas e o fornecedor lento tem sua própria regra, sem mudar a do resto da empresa.',
      ],
    },
    { t: 'sim', sim: 'signal' },
    { t: 'sim', sim: 'buying' },
    {
      t: 'order',
      title: [
        'Calcular la cantidad a pedir',
        'Work out the quantity to order',
        'Calcular a quantidade a pedir',
      ],
      prompt: [
        'Pon los pasos de la cuenta en el orden en que StockAI los hace.',
        'Put the steps of the calculation in the order StockAI does them.',
        'Coloque os passos do cálculo na ordem em que o StockAI os faz.',
      ],
      items: [
        [
          'Sumar el tiempo de entrega y la frecuencia de pedido',
          'Add the lead time and the order frequency',
          'Somar o prazo de entrega e a frequência de pedido',
        ],
        [
          'Multiplicar esos días por la venta por día',
          'Multiply those days by the sales per day',
          'Multiplicar esses dias pela venda por dia',
        ],
        [
          'Sumar el stock de seguridad: ese total es el punto de reorden',
          'Add the safety stock: that total is the reorder point',
          'Somar o estoque de segurança: esse total é o ponto de reposição',
        ],
        [
          'Restar el stock actual',
          'Subtract the current stock',
          'Subtrair o estoque atual',
        ],
        [
          'Restar lo que viene en camino, sin bajar de cero',
          'Subtract what is on the way, without going below zero',
          'Subtrair o que está a caminho, sem descer abaixo de zero',
        ],
        [
          'Subir hasta la compra mínima del proveedor si hace falta',
          'Raise it to the supplier minimum if needed',
          'Subir até a compra mínima do fornecedor, se necessário',
        ],
      ],
      why: [
        'Primero se calcula cuánto debe haber (punto de reorden), luego se descuenta lo que ya tienes o viene, y al final el mínimo del proveedor funciona como piso.',
        'First you work out how much there should be (reorder point), then you subtract what you already have or is coming, and finally the supplier minimum acts as a floor.',
        'Primeiro se calcula quanto deveria haver (ponto de reposição), depois se desconta o que você já tem ou está chegando, e no fim o mínimo do fornecedor funciona como piso.',
      ],
    },
    {
      t: 'match',
      title: [
        'Cada concepto, su significado',
        'Each concept, its meaning',
        'Cada conceito, seu significado',
      ],
      prompt: [
        'Une cada concepto con lo que significa.',
        'Match each concept with what it means.',
        'Ligue cada conceito ao seu significado.',
      ],
      pairs: [
        [
          ['Tiempo de entrega aprendido', 'Learned lead time', 'Prazo de entrega aprendido'],
          ['Se calcula con 3 recepciones completas o más', 'Calculated from 3 or more complete receipts', 'Calculado com 3 ou mais recebimentos completos'],
        ],
        [
          ['Variabilidad del proveedor', 'Supplier variability', 'Variabilidade do fornecedor'],
          ['Cuánto cambia el tiempo de una entrega a otra', 'How much the time changes from one delivery to the next', 'Quanto o prazo muda de uma entrega para outra'],
        ],
        [
          ['Nivel de servicio', 'Service level', 'Nível de serviço'],
          ['La seguridad de no quedarte sin producto mientras esperas el pedido', 'The certainty of not running out while you wait for the order', 'A segurança de não ficar sem produto enquanto espera o pedido'],
        ],
        [
          ['Clase A', 'Class A', 'Classe A'],
          ['Los productos que juntos suman el primer 80 % del valor', 'The products that together make up the first 80% of value', 'Os produtos que juntos somam os primeiros 80% do valor'],
        ],
        [
          ['Dinero parado', 'Money not moving', 'Dinheiro parado'],
          ['Stock que no ha bajado en los días mínimos que fijas', 'Stock that has not fallen in the minimum days you set', 'Estoque que não caiu nos dias mínimos que você define'],
        ],
      ],
      why: [
        'Cada concepto tiene una regla exacta: tres recepciones para aprender, el 80 % del valor para la clase A y un número de días fijado por ti para el dinero parado.',
        'Each concept has an exact rule: three receipts to learn, 80% of value for class A and a number of days set by you for money not moving.',
        'Cada conceito tem uma regra exata: três recebimentos para aprender, 80% do valor para a classe A e um número de dias definido por você para o dinheiro parado.',
      ],
    },
    {
      t: 'sort',
      title: [
        'Qué pasa con el colchón',
        'What happens to the cushion',
        'O que acontece com o colchão',
      ],
      prompt: [
        'Pon cada cambio en el grupo según lo que le hace al stock de seguridad.',
        'Put each change in the group for what it does to safety stock.',
        'Coloque cada mudança no grupo conforme o que ela faz ao estoque de segurança.',
      ],
      buckets: [
        ['Agranda el colchón', 'Makes the cushion bigger', 'Aumenta o colchão'],
        ['Achica el colchón', 'Makes the cushion smaller', 'Diminui o colchão'],
      ],
      items: [
        {
          text: ['Subir el nivel de servicio de 95 % a 99 %', 'Raise the service level from 95% to 99%', 'Subir o nível de serviço de 95% para 99%'],
          bucket: 0,
          why: [
            'Un z mayor (de 1,645 a 2,326) multiplica la variación y agranda el colchón.',
            'A larger z (from 1.645 to 2.326) multiplies the variation and enlarges the cushion.',
            'Um z maior (de 1,645 para 2,326) multiplica a variação e aumenta o colchão.',
          ],
        },
        {
          text: ['Un proveedor cuyas entregas varían mucho', 'A supplier whose deliveries vary a lot', 'Um fornecedor cujas entregas variam muito'],
          bucket: 0,
          why: [
            'Más variabilidad del tiempo de entrega aumenta la parte del proveedor en la fórmula.',
            'More lead time variability increases the supplier part of the formula.',
            'Mais variabilidade do prazo de entrega aumenta a parte do fornecedor na fórmula.',
          ],
        },
        {
          text: ['Una venta diaria muy irregular', 'Very irregular daily sales', 'Uma venda diária muito irregular'],
          bucket: 0,
          why: [
            'Una σd mayor aumenta la parte de la venta en la fórmula.',
            'A larger σd increases the sales part of the formula.',
            'Um σd maior aumenta a parte da venda na fórmula.',
          ],
        },
        {
          text: ['Bajar el nivel de servicio de un producto C a 90 %', 'Lower a class C product\'s service level to 90%', 'Baixar o nível de serviço de um produto C para 90%'],
          bucket: 1,
          why: [
            'Un z menor (1,282) da un colchón menor para la misma variación.',
            'A smaller z (1.282) gives a smaller cushion for the same variation.',
            'Um z menor (1,282) dá um colchão menor para a mesma variação.',
          ],
        },
        {
          text: ['Un proveedor que siempre entrega en los mismos días', 'A supplier who always delivers in the same days', 'Um fornecedor que sempre entrega nos mesmos dias'],
          bucket: 1,
          why: [
            'Con variabilidad baja, la parte del proveedor casi no pesa en la fórmula.',
            'With low variability, the supplier part hardly weighs in the formula.',
            'Com variabilidade baixa, a parte do fornecedor quase não pesa na fórmula.',
          ],
        },
        {
          text: ['Una venta diaria muy estable', 'Very steady daily sales', 'Uma venda diária muito estável'],
          bucket: 1,
          why: [
            'Una σd menor reduce la parte de la venta en la fórmula.',
            'A smaller σd reduces the sales part of the formula.',
            'Um σd menor reduz a parte da venda na fórmula.',
          ],
        },
      ],
    },
  ],
}
