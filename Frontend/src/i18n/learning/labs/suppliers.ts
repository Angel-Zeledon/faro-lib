import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['La pantalla Proveedores', 'The Suppliers screen', 'A tela Fornecedores (Proveedores)'],
      img: 'proveedores-01-lista',
      alt: [
        'Lista de proveedores con sus tiempos de entrega, aprendizaje, términos de pago y contacto',
        'List of suppliers with their lead times, learning, payment terms and contact',
        'Lista de fornecedores com prazos de entrega, aprendizado, condições de pagamento e contato (captura em espanhol)',
      ],
      points: [
        {
          at: { es: [87.0, 8.0, 11.7, 4.3], en: [89.6, 8.0, 9.0, 4.3] },
          label: ['Agregar proveedor', 'Add supplier', 'Adicionar fornecedor (Agregar proveedor)'],
          text: [
            'Abre la ficha de un proveedor nuevo. Solo el nombre es obligatorio.',
            'Opens the form for a new supplier. Only the name is required.',
            'Abre a ficha de um fornecedor novo. Só o nome é obrigatório.',
          ],
        },
        {
          at: { es: [67.5, 8.0, 11.7, 4.3], en: [72.0, 8.0, 9.6, 4.3] },
          label: ['Importar proveedores', 'Import suppliers', 'Importar fornecedores (Importar proveedores)'],
          text: [
            'Sube tu lista en CSV o Excel para no escribirlos uno por uno.',
            'Upload your list as CSV or Excel so you do not type them one by one.',
            'Envie sua lista em CSV ou Excel para não digitar um por um.',
          ],
        },
        {
          at: { es: [79.6, 8.0, 6.8, 4.3], en: [82.0, 8.0, 7.0, 4.3] },
          label: ['Scorecard', 'Scorecard', 'Scorecard'],
          text: [
            'Compara lo que cada proveedor promete con lo que entrega de verdad.',
            'Compares what each supplier promises with what it really delivers.',
            'Compara o que cada fornecedor promete com o que entrega de verdade.',
          ],
        },
        {
          at: { es: [27.5, 20.7, 18.5, 43.0], en: [28.0, 20.7, 15.0, 43.0] },
          label: ['Tiempo de entrega y cuánto se atrasa', 'Lead time and how much it slips', 'Prazo de entrega e quanto atrasa (Tiempo de entrega y Cuánto se atrasa)'],
          text: [
            'Los días que tarda en llegar un pedido y cuánto puede moverse esa cifra.',
            'The days an order takes to arrive and how much that number can move.',
            'Os dias que um pedido leva para chegar e quanto esse número pode variar.',
          ],
        },
        {
          at: { es: [48.0, 20.7, 21.5, 43.0], en: [45.0, 20.7, 24.5, 43.0] },
          label: ['Aprendizaje', 'Learning', 'Aprendizado (Aprendizaje)'],
          text: [
            'Dice cuántas entregas te faltan para que StockAI ajuste solo el tiempo de entrega.',
            'Says how many deliveries are missing before StockAI adjusts the lead time on its own.',
            'Diz quantas entregas faltam para o StockAI ajustar sozinho o prazo de entrega.',
          ],
        },
      ],
    },
  ],

  sections: [
    // 1. The supplier record
    [
      {
        t: 'check',
        question: {
          q: [
            'Escribiste «Andina» en la ficha del proveedor y «andina» en un producto. ¿Qué pasa?',
            'You typed "Andina" on the supplier record and "andina" on a product. What happens?',
            'Você escreveu «Andina» na ficha do fornecedor e «andina» em um produto. O que acontece?',
          ],
          options: [
            ['StockAI los toma como el mismo proveedor', 'StockAI treats them as the same supplier', 'O StockAI os trata como o mesmo fornecedor'],
            ['Son dos proveedores distintos', 'They are two different suppliers', 'São dois fornecedores diferentes'],
            ['El producto queda sin proveedor', 'The product is left without a supplier', 'O produto fica sem fornecedor'],
          ],
          why: [
            'La comparación del nombre no distingue mayúsculas. Lo que sí distingue es una abreviatura distinta, como «Dist. Andina».',
            'The name comparison ignores capital letters. What does count is a different abbreviation, such as "Dist. Andina".',
            'A comparação do nome ignora maiúsculas. O que conta é uma abreviação diferente, como «Dist. Andina».',
          ],
        },
      },
    ],
    // 2. Lead time
    [
      {
        t: 'tour',
        title: ['Dónde ves el tiempo de entrega', 'Where you see the lead time', 'Onde você vê o prazo de entrega'],
        img: 'proveedores-01-lista',
        alt: [
          'Columnas de tiempo de entrega, cuánto se atrasa y aprendizaje de la lista de proveedores',
          'Lead time, how much it slips and learning columns of the supplier list',
          'Colunas de prazo de entrega, quanto atrasa e aprendizado da lista de fornecedores (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [27.5, 20.7, 8.5, 43.0], en: [28.0, 20.7, 7.0, 43.0] },
            label: ['Tiempo de entrega', 'Lead time', 'Prazo de entrega (Tiempo de entrega)'],
            text: [
              'Es el número que se usa hoy para ese proveedor: el escrito o, si ya hay tres entregas, el aprendido.',
              'This is the number used today for that supplier: the one you wrote or, once there are three deliveries, the learned one.',
              'É o número usado hoje para esse fornecedor: o escrito ou, com três entregas, o aprendido.',
            ],
          },
          {
            at: { es: [38.0, 20.7, 8.5, 43.0], en: [34.5, 20.7, 8.5, 43.0] },
            label: ['Cuánto se atrasa', 'How much it slips', 'Quanto atrasa (Cuánto se atrasa)'],
            text: [
              'La variabilidad. A más variabilidad, más colchón de stock.',
              'The variability. The more it slips, the bigger the stock cushion.',
              'A variabilidade. Quanto mais varia, maior a margem de estoque.',
            ],
          },
          {
            at: { es: [48.0, 20.7, 21.5, 43.0], en: [45.0, 20.7, 24.5, 43.0] },
            label: ['Aprendizaje', 'Learning', 'Aprendizado (Aprendizaje)'],
            text: [
              'En la captura casi todos dicen que aún no hay entregas. Granos del Valle lleva 1 de 3.',
              'In the capture almost all say there are no deliveries yet. Granos del Valle has 1 of 3.',
              'Na captura quase todos dizem que ainda não há entregas. Granos del Valle tem 1 de 3.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'En la ficha del producto escribiste 10 días. El proveedor ya tiene tres entregas completas con promedio de 12. ¿Qué usa StockAI?',
            'On the product you wrote 10 days. The supplier already has three complete deliveries averaging 12. What does StockAI use?',
            'Na ficha do produto você escreveu 10 dias. O fornecedor já tem três entregas completas com média de 12. O que o StockAI usa?',
          ],
          options: [
            ['12 días, porque lo aprendido gana', '12 days, because what it learned wins', '12 dias, porque o aprendido ganha'],
            ['10 días, porque lo escribiste tú', '10 days, because you wrote it', '10 dias, porque você escreveu'],
            ['15 días, el valor estimado', '15 days, the estimated value', '15 dias, o valor estimado'],
          ],
          why: [
            'Si el proveedor dice 10 y entrega en 12, planificar con 10 te deja sin mercadería. Lo aprendido va primero.',
            'If the supplier says 10 and delivers in 12, planning with 10 leaves you short. What was learned comes first.',
            'Se o fornecedor diz 10 e entrega em 12, planejar com 10 deixa você sem mercadoria. O aprendido vem primeiro.',
          ],
        },
      },
    ],
    // 3. Variability and order frequency
    [
      {
        t: 'tour',
        title: ['Frecuencia de pedido y notas', 'Order frequency and notes', 'Frequência de pedido e observações'],
        img: 'proveedores-02-formulario',
        alt: [
          'Parte baja de la ficha de un proveedor: frecuencia de pedido, pedido mínimo y envío, notas y botón de crear',
          'Lower part of a supplier form: order frequency, minimum order and shipping, notes and the create button',
          'Parte de baixo da ficha de um fornecedor: frequência de pedido, pedido mínimo e envio, observações e botão de criar (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [18.4, 8.3, 38.8, 6.7], en: [18.4, 8.3, 38.8, 6.7] },
            label: ['Frecuencia de pedido (días)', 'Order frequency (days)', 'Frequência de pedido (dias) (Frecuencia de pedido)'],
            text: [
              'Aquí hay un 7: se le compra una vez por semana. La cantidad sugerida alcanza hasta el siguiente pedido.',
              'It shows 7 here: you buy from this supplier once a week. The suggested quantity lasts until the next order.',
              'Aqui há um 7: você compra uma vez por semana. A quantidade sugerida dura até o próximo pedido.',
            ],
          },
          {
            at: { es: [18.4, 48.7, 78.5, 9.5], en: [18.4, 48.7, 78.5, 9.5] },
            label: ['Notas', 'Notes', 'Observações (Notas)'],
            text: [
              'Texto libre para lo que no cabe en un campo, como los días de reparto.',
              'Free text for what does not fit a field, such as delivery days.',
              'Texto livre para o que não cabe em um campo, como os dias de entrega.',
            ],
          },
          {
            at: { es: [86.6, 60.4, 10.3, 4.1], en: [87.1, 60.4, 9.7, 4.1] },
            label: ['Crear proveedor', 'Create supplier', 'Criar fornecedor (Crear proveedor)'],
            text: [
              'Guarda la ficha. Lo que dejaste vacío queda vacío, sin inventar nada.',
              'Saves the record. What you left empty stays empty, nothing is made up.',
              'Salva a ficha. O que ficou vazio continua vazio, sem inventar nada.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Pones variabilidad 0 a un proveedor que a veces se atrasa 3 días. ¿Qué riesgo corres?',
            'You set variability 0 for a supplier that is sometimes 3 days late. What is the risk?',
            'Você coloca variabilidade 0 em um fornecedor que às vezes atrasa 3 dias. Qual é o risco?',
          ],
          options: [
            ['El colchón queda corto justo el día que se atrasa', 'The cushion falls short on the day it is late', 'A margem fica curta justamente no dia em que atrasa'],
            ['StockAI pedirá de más todos los días', 'StockAI will over-order every day', 'O StockAI vai pedir demais todos os dias'],
            ['La ficha no se puede guardar', 'The record cannot be saved', 'A ficha não pode ser salva'],
          ],
          why: [
            'Un 0 le dice a StockAI que ese proveedor nunca se atrasa. Si no es verdad, el stock de seguridad no cubre el atraso.',
            'A 0 tells StockAI the supplier is never late. If that is not true, safety stock does not cover the delay.',
            'Um 0 diz ao StockAI que o fornecedor nunca atrasa. Se não for verdade, o estoque de segurança não cobre o atraso.',
          ],
        },
      },
    ],
    // 4. Minimums
    [
      {
        t: 'tour',
        title: ['Pedido mínimo y envío', 'Minimum order and shipping', 'Pedido mínimo e envio'],
        img: 'proveedores-02-formulario',
        alt: [
          'Bloque Pedido mínimo y envío de la ficha del proveedor',
          'Minimum order and shipping block of the supplier form',
          'Bloco de pedido mínimo e envio da ficha do fornecedor (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [18.4, 23.3, 79.2, 7.0], en: [18.4, 23.3, 79.2, 7.0] },
            label: ['Pedido mínimo (monto y unidades)', 'Minimum order (amount and units)', 'Pedido mínimo (valor e unidades) (Pedido mínimo)'],
            text: [
              'Es el mínimo del pedido entero, no de un producto. Déjalo vacío si no aplica.',
              'This is the minimum of the whole order, not of one product. Leave it empty if it does not apply.',
              'É o mínimo do pedido inteiro, não de um produto. Deixe vazio se não se aplica.',
            ],
          },
          {
            at: { es: [18.4, 32.0, 79.2, 7.0], en: [18.4, 32.0, 79.2, 7.0] },
            label: ['Capacidad por envío', 'Capacity per shipment', 'Capacidade por envio (Capacidad por envío)'],
            text: [
              'Metros cúbicos y kilos que caben en un camión o contenedor.',
              'Cubic meters and kilos that fit in one truck or container.',
              'Metros cúbicos e quilos que cabem em um caminhão ou contêiner.',
            ],
          },
          {
            at: { es: [18.4, 40.4, 38.8, 6.7], en: [18.4, 40.4, 38.8, 6.7] },
            label: ['Costo por envío', 'Cost per shipment', 'Custo por envio (Costo por envío)'],
            text: [
              'Lo que cuesta cada viaje. Sirve al plan con restricciones de Compras.',
              'What each trip costs. The constrained plan in Purchases uses it.',
              'O que cada viagem custa. O plano com restrições de Compras usa isso.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'El proveedor no despacha menos de 5.000 en total. ¿Dónde lo anotas?',
            'The supplier will not ship less than 5,000 in total. Where do you record it?',
            'O fornecedor não despacha menos de 5.000 no total. Onde você anota isso?',
          ],
          options: [
            ['En la ficha del proveedor, en Pedido mínimo (monto)', 'On the supplier record, in Minimum order (amount)', 'Na ficha do fornecedor, em Pedido mínimo (valor)'],
            ['En Mínimo por pedido de cada producto', 'In the Minimum per order of every product', 'Em Mínimo por pedido de cada produto'],
            ['En Notas, porque StockAI no lo calcula', 'In Notes, because StockAI does not calculate it', 'Em Observações, porque o StockAI não calcula'],
          ],
          why: [
            'El mínimo por producto es otra regla. El del pedido entero va en el proveedor y lo usa el Plan con restricciones.',
            'The per-product minimum is a different rule. The whole-order one goes on the supplier and the constrained plan uses it.',
            'O mínimo por produto é outra regra. O do pedido inteiro vai no fornecedor e o plano com restrições o usa.',
          ],
        },
      },
    ],
    // 5. Price breaks
    [
      {
        t: 'tour',
        title: ['El panel de escalas de precio', 'The price breaks panel', 'O painel de faixas de preço'],
        img: 'proveedores-03-escalas',
        alt: [
          'Panel de escalas de precio de un proveedor con producto, cantidad mínima y precio unitario',
          'Price breaks panel of a supplier with product, minimum quantity and unit price',
          'Painel de faixas de preço de um fornecedor com produto, quantidade mínima e preço unitário (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [2.5, 69.3, 24.0, 20.5], en: [2.5, 68.3, 24.5, 20.5] },
            label: ['Producto', 'Product', 'Produto (Producto)'],
            text: [
              'El código del producto al que aplica la escala, por ejemplo SKU-001.',
              'The code of the product the tier applies to, for example SKU-001.',
              'O código do produto ao qual a faixa se aplica, por exemplo SKU-001.',
            ],
          },
          {
            at: { es: [26.6, 69.3, 34.5, 20.5], en: [27.2, 68.3, 34.0, 20.5] },
            label: ['Cantidad mínima y precio unitario', 'Minimum quantity and unit price', 'Quantidade mínima e preço unitário (Cantidad mínima, Precio unitario)'],
            text: [
              'Desde cuántas unidades baja el precio y a cuánto queda. Los dos tienen que ser mayores que 0.',
              'From how many units the price drops and what it drops to. Both must be greater than 0.',
              'A partir de quantas unidades o preço cai e para quanto. Os dois precisam ser maiores que 0.',
            ],
          },
          {
            at: { es: [87.3, 76.2, 10.3, 13.5], en: [90.0, 75.5, 7.7, 13.0] },
            label: ['Agregar escala', 'Add tier', 'Adicionar faixa (Agregar escala)'],
            text: [
              'Guarda el peldaño. Si repites producto y cantidad mínima, reemplaza el precio anterior.',
              'Saves the step. If you repeat product and minimum quantity, it replaces the old price.',
              'Salva o degrau. Se repetir produto e quantidade mínima, substitui o preço anterior.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Una escala dice 300 unidades a 9,40 en lugar de 10,00. Pides 300. ¿A qué precio se compran las 300 unidades?',
            'A tier says 300 units at 9.40 instead of 10.00. You order 300. At what price are all 300 units bought?',
            'Uma faixa diz 300 unidades a 9,40 em vez de 10,00. Você pede 300. A que preço as 300 unidades são compradas?',
          ],
          options: [
            ['A 9,40 todas', '9.40 for all of them', '9,40 todas'],
            ['A 9,40 solo las que pasan de 300', '9.40 only for those above 300', '9,40 só as que passam de 300'],
            ['A 10,00 todas', '10.00 for all of them', '10,00 todas'],
          ],
          why: [
            'El precio de la escala vale para todas las unidades del pedido, no solo para el exceso.',
            'The tier price applies to every unit in the order, not only the excess.',
            'O preço da faixa vale para todas as unidades do pedido, não só para o excedente.',
          ],
        },
      },
    ],
    // 6. Assign, import, deactivate
    [
      {
        t: 'tour',
        title: ['Importar, buscar y dar de baja', 'Import, search and deactivate', 'Importar, buscar e desativar'],
        img: 'proveedores-01-lista',
        alt: [
          'Lista de proveedores con el botón de importar, el buscador y los iconos de acciones',
          'Supplier list with the import button, the search box and the action icons',
          'Lista de fornecedores com o botão de importar, a busca e os ícones de ações (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [67.5, 8.0, 11.7, 4.3], en: [72.0, 8.0, 9.6, 4.3] },
            label: ['Importar proveedores', 'Import suppliers', 'Importar fornecedores (Importar proveedores)'],
            text: [
              'Para los que ya existen eliges dejarlos como están o actualizarlos. Una celda vacía nunca borra lo que tienes.',
              'For those that already exist you choose to leave them or update them. An empty cell never erases what you have.',
              'Para os que já existem você escolhe deixá-los como estão ou atualizá-los. Uma célula vazia nunca apaga o que você tem.',
            ],
          },
          {
            at: { es: [16.7, 14.4, 25.0, 3.5], en: [16.7, 14.4, 25.0, 3.5] },
            label: ['Buscador', 'Search box', 'Busca'],
            text: [
              'Busca por nombre, teléfono o correo entre los 12 de la lista.',
              'Searches by name, phone or email among the 12 on the list.',
              'Busca por nome, telefone ou e-mail entre os 12 da lista.',
            ],
          },
          {
            at: { es: [95.8, 26.3, 2.2, 3.4], en: [95.8, 25.6, 2.2, 3.4] },
            label: ['Papelera', 'Trash can', 'Lixeira'],
            text: [
              'Da de baja al proveedor. Sus órdenes se conservan y su nombre queda reservado.',
              'Deactivates the supplier. Its orders are kept and its name stays reserved.',
              'Desativa o fornecedor. Os pedidos dele são mantidos e o nome fica reservado.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Diste de baja a un proveedor y luego intentas crearlo con el mismo nombre. ¿Qué ves?',
            'You deactivated a supplier and now try to create it with the same name. What do you see?',
            'Você desativou um fornecedor e agora tenta criá-lo com o mesmo nome. O que você vê?',
          ],
          options: [
            ['Un aviso con el botón Reactivar', 'A notice with a Reactivate button', 'Um aviso com o botão Reativar'],
            ['Se crea uno nuevo sin avisar', 'A new one is created without warning', 'Um novo é criado sem aviso'],
            ['Sus órdenes se borran y se crea de cero', 'Its orders are erased and it is created from scratch', 'Os pedidos são apagados e ele é criado do zero'],
          ],
          why: [
            'La baja no borra nada y el nombre queda reservado. Reactivar devuelve el proveedor a la lista.',
            'Deactivating erases nothing and the name stays reserved. Reactivating brings the supplier back to the list.',
            'Desativar não apaga nada e o nome fica reservado. Reativar traz o fornecedor de volta à lista.',
          ],
        },
      },
    ],
    // 7. Scorecard
    [
      {
        t: 'tour',
        title: ['Leer el Scorecard', 'Reading the Scorecard', 'Ler o Scorecard'],
        img: 'scorecard-01-tabla',
        alt: [
          'Scorecard de proveedores con recepciones, tiempo de entrega real, declarado, tendencia, porcentajes y valor comprado',
          'Supplier scorecard with receptions, real lead time, declared, trend, percentages and purchased value',
          'Scorecard de fornecedores com recebimentos, prazo real, declarado, tendência, porcentagens e valor comprado (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [26.0, 14.3, 5.5, 23.3], en: [29.5, 14.3, 5.5, 23.3] },
            label: ['Recepciones', 'Receptions', 'Recebimentos (Recepciones)'],
            text: [
              'Cuántas órdenes recibidas completas tiene cada proveedor. Granos del Valle tiene 1, los otros dos 0.',
              'How many fully received orders each supplier has. Granos del Valle has 1, the other two 0.',
              'Quantos pedidos recebidos por completo cada fornecedor tem. Granos del Valle tem 1, os outros dois 0.',
            ],
          },
          {
            at: { es: [56.6, 14.3, 7.2, 23.3], en: [55.5, 14.3, 8.8, 23.3] },
            label: ['% A tiempo', '% On time', '% No prazo (% A tiempo)'],
            text: [
              'Muestra 100 % con la marca «provisional»: sale de una sola entrega.',
              'Shows 100% with the "provisional" mark: it comes from a single delivery.',
              'Mostra 100 % com a marca «provisório»: vem de uma única entrega.',
            ],
          },
          {
            at: { es: [74.2, 14.3, 6.0, 23.3], en: [72.5, 14.3, 8.5, 23.3] },
            label: ['% Fill rate', '% Fill rate', '% Fill rate'],
            text: [
              'Qué parte de lo pedido llegó. Donde dice «1 en camino» la orden aún está dentro de su plazo.',
              'What share of what was ordered arrived. Where it says "1 on the way" the order is still within its window.',
              'Que parte do pedido chegou. Onde diz «1 a caminho» o pedido ainda está dentro do prazo.',
            ],
          },
          {
            at: { es: [50.2, 14.3, 5.2, 23.3], en: [50.2, 14.3, 4.6, 23.3] },
            label: ['Tendencia', 'Trend', 'Tendência (Tendencia)'],
            text: [
              'Dice «Aún no» en las tres filas: hacen falta al menos 6 entregas para hablar de tendencia.',
              'It says "Not yet" in all three rows: at least 6 deliveries are needed to talk about a trend.',
              'Diz «Ainda não» nas três linhas: são necessárias pelo menos 6 entregas para falar de tendência.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un proveedor nuevo muestra 100 % a tiempo «(provisional)» y otro, con 10 recepciones, 60 % en ámbar. ¿Cuál conviene elegir solo con esto?',
            'A new supplier shows 100% on time "(provisional)" and another, with 10 receptions, shows 60% in amber. Which one should you pick from this alone?',
            'Um fornecedor novo mostra 100 % no prazo «(provisório)» e outro, com 10 recebimentos, 60 % em âmbar. Qual escolher só com isso?',
          ],
          options: [
            ['Ninguno todavía: el 100 % sale de una sola entrega', 'Neither yet: the 100% comes from one delivery', 'Nenhum ainda: o 100 % vem de uma única entrega'],
            ['El nuevo, porque tiene el porcentaje más alto', 'The new one, because it has the higher percentage', 'O novo, porque tem a porcentagem mais alta'],
            ['El de 10 recepciones, porque el ámbar es bueno', 'The one with 10 receptions, because amber is good', 'O de 10 recebimentos, porque âmbar é bom'],
          ],
          why: [
            'La marca provisional avisa que la muestra es mínima. Espera más recepciones y mira también el fill rate y la tendencia.',
            'The provisional mark warns the sample is tiny. Wait for more receptions and also look at fill rate and trend.',
            'A marca provisória avisa que a amostra é mínima. Espere mais recebimentos e olhe também o fill rate e a tendência.',
          ],
        },
      },
    ],
    // 8. Portal, currencies and contracts
    [
      {
        t: 'tour',
        title: ['Lo que ve el proveedor', 'What the supplier sees', 'O que o fornecedor vê'],
        img: 'proveedor-01-pedido',
        alt: [
          'Portal del proveedor con dos productos del pedido OC-000007 listos para confirmar',
          'Supplier portal with two products of order OC-000007 ready to confirm',
          'Portal do fornecedor com dois produtos do pedido OC-000007 prontos para confirmar (captura em espanhol)',
        ],
        points: [
          {
            at: { es: [29.0, 24.5, 41.5, 4.5], en: [29.0, 24.5, 41.5, 4.5] },
            label: ['Cantidad pedida y fecha solicitada', 'Quantity ordered and requested date', 'Quantidade pedida e data solicitada'],
            text: [
              'Ve la cantidad y la fecha que pediste. No ve precios ni stock.',
              'It sees the quantity and date you asked for. It sees no prices or stock.',
              'Vê a quantidade e a data que você pediu. Não vê preços nem estoque.',
            ],
          },
          {
            at: { es: [29.0, 29.2, 41.9, 6.2], en: [29.0, 29.2, 41.9, 6.2] },
            label: ['Cantidad y fecha de entrega', 'Quantity and delivery date', 'Quantidade e data de entrega'],
            text: [
              'Aquí el proveedor cambia lo que no puede cumplir tal cual.',
              'Here the supplier changes what it cannot meet as ordered.',
              'Aqui o fornecedor altera o que não pode cumprir como pedido.',
            ],
          },
          {
            at: { es: [27.7, 85.4, 44.4, 4.0], en: [27.7, 85.4, 44.4, 4.0] },
            label: ['Confirmar todo / Enviar respuesta', 'Confirm everything / Send reply', 'Confirmar tudo / Enviar resposta'],
            text: [
              'Una respuesta de un solo toque o línea por línea. Cada envío nuevo reemplaza al anterior.',
              'One-tap reply or line by line. Each new reply replaces the previous one.',
              'Uma resposta com um toque ou linha por linha. Cada envio novo substitui o anterior.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Una línea de la orden está en dólares y no hay tasa cargada. ¿Cómo queda?',
            'An order line is in dollars and no exchange rate is loaded. How does it end up?',
            'Uma linha do pedido está em dólares e não há taxa cadastrada. Como fica?',
          ],
          options: [
            ['Sin convertir, fuera de los totales', 'Unconverted, left out of the totals', 'Sem converter, fora dos totais'],
            ['Convertida a 1, como si valieran igual', 'Converted at 1, as if they were worth the same', 'Convertida a 1, como se valessem o mesmo'],
            ['Se convierte con la tasa del día de internet', 'Converted with the day\'s rate from the internet', 'Convertida com a taxa do dia da internet'],
          ],
          why: [
            'Sin tasa no hay conversión y StockAI nunca supone 1. La orden guarda la tasa del día en que se crea.',
            'Without a rate there is no conversion and StockAI never assumes 1. The order keeps the rate of the day it is created.',
            'Sem taxa não há conversão e o StockAI nunca presume 1. O pedido guarda a taxa do dia em que é criado.',
          ],
        },
      },
    ],
  ],

  practice: [
    {
      t: 'guide',
      title: ['Dar de alta un proveedor semanal', 'Set up a weekly supplier', 'Cadastrar um fornecedor semanal'],
      goal: [
        'Le compras todos los lunes a un embotellador que no despacha menos de 5.000. Registra al proveedor con esas reglas.',
        'You buy every Monday from a bottler that will not ship under 5,000. Record the supplier with those rules.',
        'Você compra toda segunda de um engarrafador que não despacha menos de 5.000. Cadastre o fornecedor com essas regras.',
      ],
      steps: [
        {
          img: 'proveedores-01-lista',
          alt: ['Lista de proveedores', 'Supplier list', 'Lista de fornecedores (captura em espanhol)'],
          ask: ['Empieza una ficha nueva.', 'Start a new record.', 'Comece uma ficha nova.'],
          at: { es: [87.0, 8.0, 11.7, 4.3], en: [89.6, 8.0, 9.0, 4.3] },
          hint: ['Es el botón verde de arriba a la derecha.', 'It is the green button at the top right.', 'É o botão verde no alto à direita.'],
          done: ['Se abre la ficha con los campos del proveedor.', 'The form opens with the supplier fields.', 'A ficha abre com os campos do fornecedor.'],
        },
        {
          img: 'proveedores-02-formulario',
          alt: ['Ficha del proveedor', 'Supplier form', 'Ficha do fornecedor (captura em espanhol)'],
          ask: ['Dile a StockAI cada cuánto le compras.', 'Tell StockAI how often you buy from it.', 'Diga ao StockAI com que frequência você compra dele.'],
          at: { es: [18.4, 8.3, 38.8, 6.7], en: [18.4, 8.3, 38.8, 6.7] },
          hint: ['Es el campo que dice cuántos días hay entre pedidos.', 'It is the field about the days between orders.', 'É o campo sobre os dias entre pedidos.'],
          done: ['Con 7, la cantidad sugerida alcanza para los días de entrega más esos 7.', 'With 7, the suggested quantity covers the delivery days plus those 7.', 'Com 7, a quantidade sugerida cobre os dias de entrega mais esses 7.'],
        },
        {
          img: 'proveedores-02-formulario',
          alt: ['Ficha del proveedor', 'Supplier form', 'Ficha do fornecedor (captura em espanhol)'],
          ask: ['Anota que no despacha menos de 5.000 en total.', 'Record that it will not ship under 5,000 in total.', 'Anote que ele não despacha menos de 5.000 no total.'],
          at: { es: [18.4, 23.3, 38.8, 7.0], en: [18.4, 23.3, 38.8, 7.0] },
          hint: ['Está en el bloque de pedido mínimo y envío, el campo de monto.', 'It is in the minimum order and shipping block, the amount field.', 'Está no bloco de pedido mínimo e envio, o campo de valor.'],
          done: ['El Plan con restricciones usará ese mínimo para subir las cantidades.', 'The constrained plan will use that minimum to raise quantities.', 'O plano com restrições usará esse mínimo para subir as quantidades.'],
        },
        {
          img: 'proveedores-02-formulario',
          alt: ['Ficha del proveedor', 'Supplier form', 'Ficha do fornecedor (captura em espanhol)'],
          ask: ['Guarda el proveedor.', 'Save the supplier.', 'Salve o fornecedor.'],
          at: { es: [86.6, 60.4, 10.3, 4.1], en: [87.1, 60.4, 9.7, 4.1] },
          hint: ['Es el botón verde al final de la ficha.', 'It is the green button at the end of the form.', 'É o botão verde no fim da ficha.'],
          done: ['El proveedor aparece en la lista, listo para recibir órdenes.', 'The supplier shows on the list, ready to receive orders.', 'O fornecedor aparece na lista, pronto para receber pedidos.'],
        },
      ],
      outcome: [
        'Un proveedor con su ritmo de compra y su mínimo, sin inventar tiempos de entrega que no sabías.',
        'A supplier with its buying rhythm and its minimum, without made-up lead times you did not know.',
        'Um fornecedor com seu ritmo de compra e seu mínimo, sem prazos de entrega inventados que você não sabia.',
      ],
    },
    {
      t: 'guide',
      title: ['Responder como proveedor', 'Reply as the supplier', 'Responder como fornecedor'],
      goal: [
        'Recibes el pedido OC-000007. Puedes entregar el café, pero más tarde, y no puedes surtir el atún.',
        'You receive order OC-000007. You can deliver the coffee, but later, and you cannot supply the tuna.',
        'Você recebe o pedido OC-000007. Pode entregar o café, mas mais tarde, e não consegue atender o atum.',
      ],
      steps: [
        {
          img: 'proveedor-01-pedido',
          alt: ['Portal del proveedor con dos productos', 'Supplier portal with two products', 'Portal do fornecedor com dois produtos (captura em espanhol)'],
          ask: ['Propón otra fecha de entrega para el café.', 'Propose another delivery date for the coffee.', 'Proponha outra data de entrega para o café.'],
          at: { es: [50.5, 29.2, 20.8, 6.2], en: [50.5, 29.2, 20.8, 6.2] },
          hint: ['Es el campo de fecha de la primera tarjeta.', 'It is the date field of the first card.', 'É o campo de data do primeiro cartão.'],
          done: ['La línea pasa a «cambio propuesto» y se puede dejar una nota.', 'The line becomes "change proposed" and you can leave a note.', 'A linha passa a «mudança proposta» e dá para deixar uma observação.'],
        },
        {
          img: 'proveedor-01-pedido',
          alt: ['Portal del proveedor con dos productos', 'Supplier portal with two products', 'Portal do fornecedor com dois produtos (captura em espanhol)'],
          ask: ['Avisa que no puedes surtir el atún.', 'Say you cannot supply the tuna.', 'Avise que não consegue atender o atum.'],
          at: { es: [29.0, 76.8, 14.2, 2.5], en: [29.0, 76.8, 12.8, 2.5] },
          hint: ['Es el enlace rojo subrayado de la segunda tarjeta.', 'It is the underlined red link of the second card.', 'É o link vermelho sublinhado do segundo cartão.'],
          done: ['La tarjeta se marca como sin surtir y pide un motivo opcional.', 'The card is marked as not supplied and asks for an optional reason.', 'O cartão é marcado como sem atender e pede um motivo opcional.'],
        },
        {
          img: 'proveedor-02-cambio-y-sin-surtir',
          alt: ['Portal con un cambio propuesto y un producto sin surtir', 'Portal with one proposed change and one unsupplied product', 'Portal com uma mudança proposta e um produto sem atender (captura em espanhol)'],
          ask: ['Envía tu respuesta.', 'Send your reply.', 'Envie sua resposta.'],
          at: { es: [50.3, 81.2, 21.8, 4.0], en: [50.3, 81.2, 21.8, 4.0] },
          hint: ['Es el botón verde al pie, no el blanco.', 'It is the green button at the bottom, not the white one.', 'É o botão verde no rodapé, não o branco.'],
          done: ['El resumen dice 0 confirmados, 1 con cambio y 1 sin surtir. Quien compró lo verá en su orden.', 'The summary says 0 confirmed, 1 with a change and 1 not supplied. The buyer will see it on the order.', 'O resumo diz 0 confirmados, 1 com mudança e 1 sem atender. Quem comprou verá no pedido.'],
        },
      ],
      outcome: [
        'Respondiste línea por línea sin crear una cuenta ni ver precios ni stock.',
        'You replied line by line without creating an account or seeing prices or stock.',
        'Você respondeu linha por linha sem criar conta nem ver preços ou estoque.',
      ],
    },
    {
      t: 'sim',
      sim: 'suppliers',
      intro: [
        'Tres proveedores ofrecen el mismo producto con precio, días de entrega, mínimo y escala distintos. Elige el que conviene para una cantidad dada.',
        'Three suppliers offer the same product with different price, delivery days, minimum and price break. Pick the one that suits a given quantity.',
        'Três fornecedores oferecem o mesmo produto com preço, dias de entrega, mínimo e faixa diferentes. Escolha o que convém para uma quantidade dada.',
      ],
      tries: [
        [
          'Sube la cantidad hasta que pase la escala de un proveedor y mira cuánto cambia el costo total.',
          'Raise the quantity until it passes one supplier\'s price break and watch how the total cost changes.',
          'Aumente a quantidade até passar da faixa de um fornecedor e veja como o custo total muda.',
        ],
        [
          'Pide menos que el mínimo de uno de ellos. ¿Sigue siendo la mejor opción?',
          'Order less than one supplier\'s minimum. Is it still the best option?',
          'Peça menos que o mínimo de um deles. Ainda é a melhor opção?',
        ],
        [
          'Busca un caso en que el más barato no sea el mejor porque tarda más.',
          'Find a case where the cheapest is not the best because it takes longer.',
          'Procure um caso em que o mais barato não é o melhor porque demora mais.',
        ],
      ],
    },
    {
      t: 'order',
      title: ['Cómo aprende StockAI un tiempo de entrega', 'How StockAI learns a lead time', 'Como o StockAI aprende um prazo de entrega'],
      prompt: [
        'Pon los pasos en el orden en que ocurren.',
        'Put the steps in the order they happen.',
        'Coloque os passos na ordem em que acontecem.',
      ],
      items: [
        ['Creas la ficha del proveedor con su nombre', 'You create the supplier record with its name', 'Você cria a ficha do fornecedor com o nome'],
        ['Asignas el proveedor a sus productos', 'You assign the supplier to its products', 'Você atribui o fornecedor aos seus produtos'],
        ['Creas y envías las órdenes', 'You create and send the orders', 'Você cria e envia os pedidos'],
        ['Registras cada llegada completa el día que entra', 'You record each complete arrival the day it comes in', 'Você registra cada chegada completa no dia em que entra'],
        ['Con la tercera entrega, el promedio reemplaza el número', 'With the third delivery, the average replaces the number', 'Com a terceira entrega, a média substitui o número'],
        ['En el Scorecard comparas lo declarado con lo real', 'In the Scorecard you compare declared with real', 'No Scorecard você compara o declarado com o real'],
      ],
      why: [
        'Sin proveedor en el producto no hay a quién atribuirle las entregas, y el promedio solo se usa desde la tercera completa.',
        'With no supplier on the product there is nobody to credit the deliveries to, and the average is only used from the third complete one.',
        'Sem fornecedor no produto não há a quem atribuir as entregas, e a média só é usada a partir da terceira completa.',
      ],
    },
    {
      t: 'match',
      title: ['Cada campo con lo que hace', 'Each field with what it does', 'Cada campo com o que faz'],
      prompt: [
        'Une cada concepto con su significado.',
        'Pair each concept with its meaning.',
        'Una cada conceito ao seu significado.',
      ],
      pairs: [
        [
          ['Variabilidad (días)', 'Variability (days)', 'Variabilidade (dias)'],
          ['Cuánto puede moverse la entrega', 'How much the delivery can move', 'Quanto a entrega pode variar'],
        ],
        [
          ['Frecuencia de pedido', 'Order frequency', 'Frequência de pedido'],
          ['Cada cuánto le compras', 'How often you buy from it', 'Com que frequência você compra dele'],
        ],
        [
          ['Mínimo por pedido del producto', 'Product minimum per order', 'Mínimo por pedido do produto'],
          ['Un piso en unidades de ese producto', 'A floor in units of that product', 'Um piso em unidades daquele produto'],
        ],
        [
          ['Pedido mínimo (monto)', 'Minimum order (amount)', 'Pedido mínimo (valor)'],
          ['El mínimo del pedido entero al proveedor', 'The minimum of the whole order to the supplier', 'O mínimo do pedido inteiro ao fornecedor'],
        ],
        [
          ['Escala de precio', 'Price break', 'Faixa de preço'],
          ['Desde cierta cantidad, cada unidad cuesta menos', 'From a certain quantity, each unit costs less', 'A partir de certa quantidade, cada unidade custa menos'],
        ],
      ],
      why: [
        'Los dos mínimos son reglas distintas: uno por producto y otro por pedido completo.',
        'The two minimums are different rules: one per product and one for the whole order.',
        'Os dois mínimos são regras diferentes: um por produto e outro por pedido completo.',
      ],
    },
    {
      t: 'sort',
      title: ['¿Dónde vive cada dato?', 'Where does each item live?', 'Onde vive cada dado?'],
      prompt: [
        'Pon cada dato donde corresponde.',
        'Put each item where it belongs.',
        'Coloque cada dado onde corresponde.',
      ],
      buckets: [
        ['Ficha del proveedor', 'Supplier record', 'Ficha do fornecedor'],
        ['Ficha del producto', 'Product record', 'Ficha do produto'],
        ['Lo calcula StockAI', 'StockAI calculates it', 'O StockAI calcula'],
      ],
      items: [
        {
          text: ['Pedido mínimo (monto)', 'Minimum order (amount)', 'Pedido mínimo (valor)'],
          bucket: 0,
          why: ['Es un mínimo del pedido entero, va en el proveedor.', 'It is a minimum for the whole order, so it goes on the supplier.', 'É um mínimo do pedido inteiro, vai no fornecedor.'],
        },
        {
          text: ['Capacidad por envío', 'Capacity per shipment', 'Capacidade por envio'],
          bucket: 0,
          why: ['Describe el camión del proveedor, no un producto.', 'It describes the supplier\'s truck, not a product.', 'Descreve o caminhão do fornecedor, não um produto.'],
        },
        {
          text: ['Mínimo por pedido (MOQ)', 'Minimum per order (MOQ)', 'Mínimo por pedido (MOQ)'],
          bucket: 1,
          why: ['Es un piso en unidades de ese producto.', 'It is a floor in units of that product.', 'É um piso em unidades daquele produto.'],
        },
        {
          text: ['Unidades por caja', 'Units per box', 'Unidades por caixa'],
          bucket: 1,
          why: ['Depende del producto y de cómo se empaca.', 'It depends on the product and how it is packed.', 'Depende do produto e de como é embalado.'],
        },
        {
          text: ['Promedio de entregas reales', 'Average of real deliveries', 'Média das entregas reais'],
          bucket: 2,
          why: ['Sale de las recepciones que registras, no se escribe.', 'It comes from the receptions you record, you do not type it.', 'Vem dos recebimentos que você registra, não se digita.'],
        },
        {
          text: ['% A tiempo', '% On time', '% No prazo'],
          bucket: 2,
          why: ['Lo calcula el Scorecard comparando lo declarado con lo real.', 'The Scorecard calculates it by comparing declared with real.', 'O Scorecard calcula comparando o declarado com o real.'],
        },
      ],
    },
  ],
}
