import type { RawLab, RawLabs, Rect, Spot, Tri } from '../labs'

const at = (es: Rect, en: Rect): Spot => ({ es, en })
const ch = (q: Tri, options: Tri[], why: Tri): RawLab => ({ t: 'check', question: { q, options, why } })

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['Tu mañana en el Panel de compras', 'Your morning in the Purchasing Panel', 'Sua manhã no Painel de compras'],
      img: 'panel-de-compras-01-pantalla',
      alt: [
        'El Panel de compras con las cifras de arriba, el resumen del día y los consejos.',
        'The Purchasing Panel with the figures on top, the summary of the day and the advice.',
        'O Painel de compras com os números no alto, o resumo do dia e os conselhos.',
      ],
      points: [
        {
          at: at([22.9, 25.1, 41.3, 5.9], [22.9, 25.1, 41.7, 5.9]),
          label: ['Las cuatro cifras', 'The four figures', 'Os quatro números'],
          text: [
            '**Productos vigilados**, **Riesgo hoy**, **Esta semana** y **Valor en bodega**. Aquí hay 4 productos en riesgo hoy y 17 para esta semana.',
            '**Products watched**, **Risk today**, **This week** and **Warehouse value**. Here there are 4 products at risk today and 17 for this week.',
            '**Produtos monitorados** (**Productos vigilados**), **Risco hoje** (**Riesgo hoy**), **Esta semana** e **Valor em estoque** (**Valor en bodega**). Aqui há 4 produtos em risco hoje e 17 para esta semana.',
          ],
        },
        {
          at: at([53.9, 16.9, 15.0, 2.0], [50.6, 16.9, 16.6, 2.0]),
          label: ['Pedidos en camino', 'Orders on the way', 'Pedidos a caminho'],
          text: [
            'Este enlace te pregunta si ya llegaron los pedidos en camino. Confirmarlos antes de decidir mantiene el stock al día.',
            'This link asks whether the orders on the way have arrived. Confirming them before you decide keeps the stock current.',
            'Este link pergunta se os pedidos a caminho já chegaram. Confirmá-los antes de decidir mantém o estoque em dia.',
          ],
        },
        {
          at: at([22.9, 36.5, 69.4, 21.5], [22.9, 36.5, 69.4, 21.5]),
          label: ['Resumen ejecutivo del día', 'Executive summary of the day', 'Resumo executivo do dia'],
          text: [
            'En pocas líneas: cuántos productos están por quebrarse, cuántos necesitan pedido esta semana y cuánto dinero hay en sobrestock. Dice si es un análisis basado en reglas.',
            'In a few lines: how many products are about to run out, how many need an order this week and how much money sits in overstock. It says whether it is rule-based analysis.',
            'Em poucas linhas: quantos produtos estão para acabar, quantos precisam de pedido esta semana e quanto dinheiro há em excesso. Diz se é uma análise baseada em regras.',
          ],
        },
        {
          at: at([22.9, 61.7, 69.4, 19.9], [22.9, 61.7, 69.4, 17.9]),
          label: ['Consejos para hoy', 'Advice for today', 'Conselhos para hoje'],
          text: [
            'Lo que tus datos dicen además de los productos por pedir. Aquí: pausar los próximos pedidos de lo que sobra. Trae un enlace para revisar el sobrestock.',
            'What your data says besides the products to order. Here: pause the next orders of what is in excess. It brings a link to review the overstock.',
            'O que seus dados dizem além dos produtos a pedir. Aqui: pausar os próximos pedidos do que sobra. Traz um link para revisar o excesso.',
          ],
        },
        {
          at: at([22.9, 85.3, 69.4, 14.7], [22.9, 83.2, 69.4, 15.5]),
          label: ['Resolver sin comprar', 'Solve without buying', 'Resolver sem comprar'],
          text: [
            'Cuando otra bodega tiene de sobra, el Panel propone mover stock antes que comprar. El botón **Crear transferencia** deja el movimiento listo.',
            'When another warehouse has a surplus, the Panel suggests moving stock before buying. The **Create transfer** button leaves the move ready.',
            'Quando outro depósito tem sobra, o Painel sugere mover estoque antes de comprar. O botão **Criar transferência** (**Crear transferencia**) deixa a movimentação pronta.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 0 Qué hay en el Panel y en qué orden
    [
      ch(
        ['**Riesgo hoy** dice 23 y el Panel te muestra 10 tarjetas urgentes. ¿Qué pasa con las otras 13?', '**Risk today** says 23 and the Panel shows 10 urgent cards. What about the other 13?', '**Risco hoje** (**Riesgo hoy**) diz 23 e o Painel mostra 10 cartões urgentes. E os outros 13?'],
        [
          ['Existen, pero este grupo muestra como máximo 10; las ves todas en Inventario', 'They exist, but this group shows at most 10; you see them all in Inventory', 'Existem, mas este grupo mostra no máximo 10; você vê todos em Estoque (Inventario)'],
          ['No existen: la cifra cuenta mal', 'They do not exist: the figure counts wrong', 'Não existem: o número conta errado'],
          ['Se aprobaron solas para que no las veas', 'They were approved on their own so you do not see them', 'Foram aprovados sozinhos para você não os ver'],
        ],
        ['Cada grupo muestra 10 tarjetas como máximo, de mayor a menor dinero en riesgo. Para ver todas, entras a **Inventario** y pulsas el recuadro de la señal.', 'Each group shows at most 10 cards, from most to least money at risk. To see them all, go to **Inventory** and press the signal box.', 'Cada grupo mostra no máximo 10 cartões, do maior ao menor dinheiro em risco. Para ver todos, entre em **Estoque** (**Inventario**) e clique no quadro do sinal.'],
      ),
    ],
    // 1 Las cinco señales
    [
      {
        t: 'tour',
        title: ['Reglas del semáforo', 'Stock signal rules', 'Regras do semáforo'],
        img: 'configurar-inventario-05-reglas',
        alt: [
          'La pantalla Reglas del semáforo con los dos límites y un ejemplo con un proveedor de 10 días.',
          'The Stock signal rules screen with the two limits and an example for a 10-day supplier.',
          'A tela Regras do semáforo com os dois limites e um exemplo com fornecedor de 10 dias.',
        ],
        points: [
          {
            at: at([3.2, 25.2, 46.2, 13.6], [3.2, 25.2, 46.2, 13.6]),
            label: ['El límite de Pedir YA', 'The Order NOW limit', 'O limite de Pedir YA'],
            text: [
              'De fábrica es 0,5: Pedir YA cuando el stock alcanza para menos de la mitad de lo que tarda el proveedor. Se permite entre 0,1 y 0,95.',
              'The factory value is 0.5: Order NOW when stock covers less than half of what the supplier takes. It is allowed between 0.1 and 0.95.',
              'De fábrica é 0,5: Pedir YA quando o estoque cobre menos da metade do que o fornecedor demora. Permitido entre 0,1 e 0,95.',
            ],
          },
          {
            at: at([50.6, 25.2, 46.3, 13.6], [50.6, 25.2, 46.3, 13.6]),
            label: ['El límite de sobra', 'The overstock limit', 'O limite de excesso'],
            text: [
              'De fábrica es 3: sobra mercadería cuando el stock alcanza para 3 veces lo que tarda el proveedor o más. Se permite entre 1,5 y 12.',
              'The factory value is 3: overstock when stock covers 3 times the supplier lead time or more. It is allowed between 1.5 and 12.',
              'De fábrica é 3: excesso quando o estoque cobre 3 vezes o prazo do fornecedor ou mais. Permitido entre 1,5 e 12.',
            ],
          },
          {
            at: at([3.0, 40.4, 68.7, 5.0], [3.0, 40.4, 68.7, 5.0]),
            label: ['Pedir pronto no es un múltiplo', 'Order soon is not a multiple', 'Pedir logo não é um múltiplo'],
            text: [
              'Pedir pronto se enciende cuando el stock baja de tu punto de pedido: lo que vendes mientras llega el pedido más tu colchón de seguridad.',
              'Order soon lights up when stock falls below your reorder point: what you sell while the order travels plus your safety buffer.',
              'Pedir logo acende quando o estoque cai abaixo do seu ponto de pedido: o que você vende enquanto o pedido chega mais sua folga de segurança.',
            ],
          },
          {
            at: at([3.1, 47.4, 94.2, 20.9], [3.1, 47.4, 94.2, 20.9]),
            label: ['Un ejemplo con 10 días', 'An example with 10 days', 'Um exemplo com 10 dias'],
            text: [
              'Con un proveedor que tarda 10 días: Pedir YA con menos de 5 días de venta, OK hasta antes de 30 días y sobra mercadería desde 30 días de venta o el doble del punto de pedido, si es mayor.',
              'With a supplier who takes 10 days: Order NOW under 5 days of sales left, OK up to just under 30 days, and overstock from 30 days of sales or twice the reorder point, if larger.',
              'Com um fornecedor que demora 10 dias: Pedir YA com menos de 5 dias de venda, OK até pouco menos de 30 dias e excesso a partir de 30 dias de venda ou o dobro do ponto de pedido, se for maior.',
            ],
          },
        ],
      },
      ch(
        ['Un producto tiene stock para 4 días y su proveedor tarda 10 días. Con los valores de fábrica, ¿qué señal tiene?', 'A product has stock for 4 days and its supplier takes 10 days. With the factory values, which signal does it have?', 'Um produto tem estoque para 4 dias e seu fornecedor demora 10 dias. Com os valores de fábrica, qual sinal ele tem?'],
        [
          ['Pedir YA, porque 4 es menor que 5, la mitad de 10', 'Order NOW, because 4 is less than 5, half of 10', 'Pedir YA, porque 4 é menor que 5, a metade de 10'],
          ['OK, porque tiene stock', 'OK, because it has stock', 'OK, porque tem estoque'],
          ['Sobra mercadería, porque 4 es menor que 10', 'Overstock, because 4 is less than 10', 'Excesso, porque 4 é menor que 10'],
        ],
        ['La regla de Pedir YA es cobertura menor que 0,5 por el tiempo de entrega: 0,5 por 10 son 5 días, y 4 está por debajo.', 'The Order NOW rule is coverage below 0.5 times the lead time: 0.5 times 10 is 5 days, and 4 is below that.', 'A regra de Pedir YA é cobertura menor que 0,5 vez o prazo de entrega: 0,5 vezes 10 dá 5 dias, e 4 está abaixo.'],
      ),
    ],
    // 2 La cuenta de la cantidad
    [
      {
        t: 'tour',
        title: ['Dentro de Ver por qué', 'Inside Why?', 'Dentro de Ver por quê'],
        img: 'panel-de-compras-02-por-que',
        alt: [
          'Una tarjeta abierta con la explicación, seis cifras y la cantidad por pedir en 0.',
          'An open card with the explanation, six figures and the quantity to order at 0.',
          'Um cartão aberto com a explicação, seis números e a quantidade a pedir em 0.',
        ],
        points: [
          {
            at: at([3.2, 40.2, 93.7, 9.9], [3.2, 40.2, 93.7, 9.9]),
            label: ['La cuenta en palabras', 'The sum in words', 'A conta em palavras'],
            text: [
              'La tarjeta cuenta la historia: 279 unidades alcanzan para 2 días, el punto de pedido es 2.548 y, como se le pide a este proveedor cada 7 días, el pedido tiene que alcanzar 14 días.',
              'The card tells the story: 279 units last 2 days, the reorder point is 2,548 and, since this supplier is ordered from every 7 days, the order has to last 14 days.',
              'O cartão conta a história: 279 unidades duram 2 dias, o ponto de pedido é 2.548 e, como se pede a este fornecedor a cada 7 dias, o pedido precisa durar 14 dias.',
            ],
          },
          {
            at: at([2.0, 23.3, 23.2, 3.9], [2.0, 23.3, 23.2, 3.9]),
            label: ['Lo que ya viene', 'What is already coming', 'O que já está vindo'],
            text: [
              'Aquí dice que 2.270 unidades ya vienen en camino (OC-000005). Esas unidades se restan de la cantidad.',
              'Here it says 2,270 units are already on the way (OC-000005). Those units are subtracted from the quantity.',
              'Aqui diz que 2.270 unidades já estão a caminho (OC-000005). Essas unidades são subtraídas da quantidade.',
            ],
          },
          {
            at: at([3.2, 51.5, 95.1, 15.5], [3.2, 51.5, 95.1, 15.5]),
            label: ['Las seis cifras', 'The six figures', 'Os seis números'],
            text: [
              'Cobertura, demanda diaria pronosticada, tiempo de entrega, seguridad de no quedarte sin producto, costo unitario y MOQ. Debajo de cada una dice de dónde salió: "tú lo configuraste" o estimado.',
              'Coverage, forecasted daily demand, lead time, safety against running out, unit cost and MOQ. Under each one it says where it came from: "you set it" or estimated.',
              'Cobertura, demanda diária prevista, prazo de entrega, segurança contra falta, custo unitário e MOQ. Abaixo de cada um diz de onde veio: "você configurou" ou estimado.',
            ],
          },
          {
            at: at([2.0, 91.3, 96.3, 4.9], [2.0, 91.3, 96.3, 4.9]),
            label: ['Pedir: 0, y por qué', 'Order: 0, and why', 'Pedir: 0, e por quê'],
            text: [
              'La señal es Pedir YA pero la cantidad es 0: la nota de la derecha dice que está cubierto por lo que ya viene en camino.',
              'The signal is Order NOW but the quantity is 0: the note on the right says it is covered by what is already on the way.',
              'O sinal é Pedir YA mas a quantidade é 0: a nota à direita diz que está coberto pelo que já está a caminho.',
            ],
          },
        ],
      },
      ch(
        ['Venta diaria 5, días a cubrir 10, colchón de seguridad 20, stock 30 y nada en camino. ¿Qué cantidad sale antes de redondear?', 'Daily sales 5, days to cover 10, safety buffer 20, stock 30 and nothing on the way. What quantity comes out before rounding?', 'Venda diária 5, dias a cobrir 10, folga de segurança 20, estoque 30 e nada a caminho. Que quantidade sai antes de arredondar?'],
        [
          ['40', '40', '40'],
          ['70', '70', '70'],
          ['50', '50', '50'],
        ],
        ['5 por 10 son 50, más el colchón 20 es 70, el punto de pedido. Menos el stock 30 quedan 40.', '5 times 10 is 50, plus the buffer 20 is 70, the reorder point. Minus the stock 30 leaves 40.', '5 vezes 10 dá 50, mais a folga 20 dá 70, o ponto de pedido. Menos o estoque 30 sobram 40.'],
      ),
    ],
    // 3 Mínimo y cajas
    [
      ch(
        ['Necesitas 520 unidades y el mínimo por pedido del proveedor es 500. ¿Cuánto sugiere la tarjeta del Panel?', 'You need 520 units and the supplier minimum per order is 500. How much does the Panel card suggest?', 'Você precisa de 520 unidades e o mínimo por pedido do fornecedor é 500. Quanto o cartão do Painel sugere?'],
        [
          ['520, porque el mínimo es un piso y por encima se pide lo que hace falta', '520, because the minimum is a floor and above it you order what is needed', '520, porque o mínimo é um piso e acima dele se pede o que faz falta'],
          ['1.000, el siguiente múltiplo de 500', '1,000, the next multiple of 500', '1.000, o próximo múltiplo de 500'],
          ['500, porque es el mínimo', '500, because it is the minimum', '500, porque é o mínimo'],
        ],
        ['El mínimo de compra no es un múltiplo. Los múltiplos son las cajas completas, y esos redondeos los hace **Plan con restricciones**, no la tarjeta.', 'The purchase minimum is not a multiple. Multiples are full boxes, and that rounding is done by **Constrained plan**, not by the card.', 'O mínimo de compra não é um múltiplo. Os múltiplos são as caixas completas, e esse arredondamento é feito pelo **Plano com restrições** (**Plan con restricciones**), não pelo cartão.'],
      ),
    ],
    // 4 Riesgo y presupuesto
    [
      {
        t: 'tour',
        title: ['Presupuesto de compras', 'Purchase budget', 'Orçamento de compras'],
        img: 'panel-de-compras-05-presupuesto',
        alt: [
          'El formulario de un presupuesto nuevo con período, monto, a quién aplica y un tope duro opcional.',
          'The form for a new budget with period, amount, who it applies to and an optional hard cap.',
          'O formulário de um orçamento novo com período, valor, a quem se aplica e um teto rígido opcional.',
        ],
        points: [
          {
            at: at([2.1, 28.6, 97.9, 28.6], [2.1, 28.6, 97.9, 28.6]),
            label: ['Período, monto y a quién aplica', 'Period, amount and what it applies to', 'Período, valor e a quem se aplica'],
            text: [
              'Eliges el período (aquí **Mes**), un día cualquiera de ese período, el **Monto** y a qué se aplica: aquí **Toda la empresa**.',
              'You choose the period (here **Month**), any day in that period, the **Amount** and what it applies to: here **Whole company**.',
              'Você escolhe o período (aqui **Mês**), um dia qualquer desse período, o **Valor** (**Monto**) e a quem se aplica: aqui **Toda a empresa**.',
            ],
          },
          {
            at: at([2.1, 76.0, 54.6, 8.8], [2.1, 76.0, 50.0, 8.8]),
            label: ['Tope duro', 'Hard cap', 'Teto rígido'],
            text: [
              'Marcado, un pedido que supera lo que queda se rechaza, salvo que un administrador lo autorice con un motivo. Sin marcar, solo avisa.',
              'Ticked, an order that exceeds what is left is refused unless an administrator overrides it with a reason. Unticked, it only warns.',
              'Marcado, um pedido que passa do que sobra é recusado, salvo se um administrador o autorizar com um motivo. Desmarcado, apenas avisa.',
            ],
          },
          {
            at: at([2.1, 87.2, 7.1, 8.1], [2.1, 87.2, 5.2, 8.1]),
            label: ['Guardar', 'Save', 'Salvar'],
            text: [
              'El botón sigue apagado mientras falte el monto. Con un presupuesto vigente, cada tarjeta mostrará si va dentro del presupuesto, parcial o aplazada.',
              'The button stays off while the amount is missing. With a budget in force, each card will show whether it fits the budget, partly fits or is postponed.',
              'O botão fica apagado enquanto faltar o valor. Com um orçamento vigente, cada cartão mostrará se cabe no orçamento, cabe em parte ou fica adiado.',
            ],
          },
        ],
      },
      ch(
        ['Una tarjeta urgente dice **Valor desconocido: sin precio ni costo registrado** en el dinero en riesgo. ¿Cómo lo lees?', 'An urgent card says **Unknown value: no price or cost recorded** under money at risk. How do you read it?', 'Um cartão urgente diz **Valor desconhecido: sem preço nem custo registrado** no dinheiro em risco. Como você lê?'],
        [
          ['No es cero: falta cargar el precio o el costo para saber cuánto arriesga', 'It is not zero: you must load the price or the cost to know how much it risks', 'Não é zero: falta carregar o preço ou o custo para saber quanto arrisca'],
          ['No arriesga nada y puede esperar', 'It risks nothing and can wait', 'Não arrisca nada e pode esperar'],
          ['Arriesga el valor más alto de todos', 'It risks the highest value of all', 'Arrisca o maior valor de todos'],
        ],
        ['Sin precio ni costo la app no inventa un valor. Ese producto queda al final por falta de dato, no por ser menos importante.', 'Without price or cost the app does not invent a value. That product falls to the end for lack of data, not for being less important.', 'Sem preço nem custo o app não inventa um valor. Esse produto fica no fim por falta de dado, não por ser menos importante.'],
      ),
    ],
    // 5 Trabajar una tarjeta
    [
      {
        t: 'tour',
        title: ['Las tarjetas de esta semana', 'This week cards', 'Os cartões desta semana'],
        img: 'panel-de-compras-03-carrito',
        alt: [
          'Tarjetas de Esta semana con proveedor, cantidad a pedir, Aprobado y Deshacer, y la barra del carrito abajo.',
          'This week cards with supplier, quantity to order, Approved and Undo, and the cart bar at the bottom.',
          'Cartões de Esta semana com fornecedor, quantidade a pedir, Aprovado e Desfazer, e a barra do carrinho embaixo.',
        ],
        points: [
          {
            at: at([28.8, 46.9, 11.5, 2.9], [28.0, 47.1, 11.5, 2.9]),
            label: ['Proveedor', 'Supplier', 'Fornecedor'],
            text: [
              'Aquí eliges a quién va la línea. No recalcula la cantidad ni el tiempo de entrega: solo cambia el destino.',
              'Here you choose who the line goes to. It does not recalculate the quantity or the lead time: it only changes the destination.',
              'Aqui você escolhe a quem vai a linha. Não recalcula a quantidade nem o prazo de entrega: só muda o destino.',
            ],
          },
          {
            at: at([24.3, 50.7, 14.0, 2.9], [24.3, 50.7, 12.3, 2.9]),
            label: ['La cantidad por pedir', 'The quantity to order', 'A quantidade a pedir'],
            text: [
              'El número junto a **Pedir:** se puede tocar y cambiar. Al lado se ve el valor aproximado de la línea.',
              'The number next to **Order:** can be tapped and changed. Next to it you see the approximate value of the line.',
              'O número ao lado de **Pedir:** pode ser tocado e mudado. Ao lado você vê o valor aproximado da linha.',
            ],
          },
          {
            at: at([81.3, 51.1, 9.8, 2.0], [82.7, 51.1, 8.3, 2.0]),
            label: ['Aprobado y Deshacer', 'Approved and Undo', 'Aprovado e Desfazer'],
            text: [
              'Una línea aprobada muestra **Aprobado** y **Deshacer**. Deshacer saca la línea del carrito sin opinar sobre la sugerencia.',
              'An approved line shows **Approved** and **Undo**. Undo takes the line out of the cart without judging the suggestion.',
              'Uma linha aprovada mostra **Aprovado** e **Desfazer**. Desfazer tira a linha do carrinho sem opinar sobre a sugestão.',
            ],
          },
        ],
      },
      ch(
        ['Te equivocaste de botón y aprobaste una línea que no querías. ¿Qué usas?', 'You pressed the wrong button and approved a line you did not want. What do you use?', 'Você errou o botão e aprovou uma linha que não queria. O que usa?'],
        [
          ['Deshacer, que saca la línea del carrito sin opinar sobre la sugerencia', 'Undo, which takes the line out of the cart without judging the suggestion', 'Desfazer, que tira a linha do carrinho sem opinar sobre a sugestão'],
          ['Rechazar, que es lo mismo que Deshacer', 'Reject, which is the same as Undo', 'Rejeitar, que é o mesmo que Desfazer'],
          ['Recargar la página para que el carrito se vacíe poco a poco', 'Reload the page so the cart empties slowly', 'Recarregar a página para o carrinho esvaziar aos poucos'],
        ],
        ['Rechazar dice que no seguiste la sugerencia; Deshacer solo corrige un error de botón. Recargar la página vacía todo el carrito, no una línea.', 'Reject says you did not follow the suggestion; Undo only fixes a button mistake. Reloading the page empties the whole cart, not one line.', 'Rejeitar diz que você não seguiu a sugestão; Desfazer só corrige um erro de botão. Recarregar a página esvazia o carrinho inteiro, não uma linha.'],
      ),
    ],
    // 6 El carrito, la orden y el envío
    [
      {
        t: 'tour',
        title: ['Orden de compra generada', 'Purchase order generated', 'Ordem de compra gerada'],
        img: 'panel-de-compras-06-orden-generada',
        alt: [
          'El aviso de orden generada con la casilla de confirmación del proveedor y los botones de envío.',
          'The generated order notice with the supplier confirmation tick box and the send buttons.',
          'O aviso de ordem gerada com a caixa de confirmação do fornecedor e os botões de envio.',
        ],
        points: [
          {
            at: at([2.1, 40.8, 60.0, 11.9], [2.1, 40.8, 53.9, 11.9]),
            label: ['Pedir confirmación', 'Ask for confirmation', 'Pedir confirmação'],
            text: [
              'Con la casilla marcada, cada proveedor recibe un enlace seguro para confirmar cantidades y fechas de entrega, sin crear cuenta.',
              'With the box ticked, each supplier gets a secure link to confirm quantities and delivery dates, with no account needed.',
              'Com a caixa marcada, cada fornecedor recebe um link seguro para confirmar quantidades e datas de entrega, sem criar conta.',
            ],
          },
          {
            at: at([2.1, 55.8, 30.0, 11.9], [2.1, 55.8, 27.5, 11.9]),
            label: ['Enviar ahora o después', 'Send now or later', 'Enviar agora ou depois'],
            text: [
              '**Enviar a proveedores ahora** manda a cada uno solo sus líneas. **Ir a Pedidos** guarda la orden para enviarla después desde allí.',
              '**Send to suppliers now** sends each one only its own lines. **Go to Orders** keeps the order so you send it later from there.',
              '**Enviar aos fornecedores agora** (**Enviar a proveedores ahora**) manda a cada um só as suas linhas. **Ir para Pedidos** (**Ir a Pedidos**) guarda a ordem para enviar depois de lá.',
            ],
          },
          {
            at: at([2.1, 86.4, 41.7, 7.5], [2.1, 86.4, 40.3, 7.5]),
            label: ['Por WhatsApp', 'By WhatsApp', 'Por WhatsApp'],
            text: [
              'También puedes mandártelo a tu WhatsApp, abrirlo en WhatsApp o copiar el mensaje, y reenviarlo tú al proveedor.',
              'You can also send it to your own WhatsApp, open it in WhatsApp or copy the message, and forward it to the supplier yourself.',
              'Você também pode mandá-lo ao seu WhatsApp, abri-lo no WhatsApp ou copiar a mensagem, e reenviá-la você mesmo ao fornecedor.',
            ],
          },
        ],
      },
      ch(
        ['Aprobaste varias tarjetas de tres proveedores y generaste la orden. Si pulsas **Enviar a proveedores ahora**, ¿qué recibe cada uno?', 'You approved several cards from three suppliers and generated the order. If you press **Send to suppliers now**, what does each one get?', 'Você aprovou vários cartões de três fornecedores e gerou a ordem. Se clicar em **Enviar aos fornecedores agora**, o que cada um recebe?'],
        [
          ['Solo las líneas que le corresponden', 'Only the lines that belong to it', 'Só as linhas que lhe cabem'],
          ['La orden completa con las líneas de todos', 'The whole order with everyone lines', 'A ordem completa com as linhas de todos'],
          ['Nada: tienes que mandar cada archivo a mano', 'Nothing: you must send each file by hand', 'Nada: você precisa mandar cada arquivo à mão'],
        ],
        ['La orden se guarda como una sola, pero el envío reparte a cada proveedor únicamente sus líneas.', 'The order is saved as one, but sending gives each supplier only its own lines.', 'A ordem é salva como uma só, mas o envio entrega a cada fornecedor apenas as suas linhas.'],
      ),
    ],
    // 7 Rutina semanal
    [
      {
        t: 'tour',
        title: ['Más análisis', 'More analysis', 'Mais análises'],
        img: 'panel-de-compras-04-mas-analisis',
        alt: [
          'La sección Más análisis con compras sugeridas por bodega y botones Convertir en OC.',
          'The More analysis section with suggested purchases per warehouse and Convert to PO buttons.',
          'A seção Mais análises com compras sugeridas por depósito e botões Converter em OC.',
        ],
        points: [
          {
            at: at([24.3, 13.1, 66.4, 9.3], [24.3, 13.1, 66.4, 9.3]),
            label: ['Otra pregunta', 'A different question', 'Outra pergunta'],
            text: [
              'Las compras sugeridas de aquí cubren el plazo del plan (14 días o más), no solo "pídelo hoy". Por eso sus cantidades pueden diferir de las tarjetas.',
              'The suggested purchases here cover the plan period (14 days or more), not just "order it today". That is why their quantities can differ from the cards.',
              'As compras sugeridas aqui cobrem o prazo do plano (14 dias ou mais), não só "peça hoje". Por isso suas quantidades podem diferir das dos cartões.',
            ],
          },
          {
            at: at([24.3, 27.7, 66.4, 5.9], [24.3, 27.7, 66.4, 5.9]),
            label: ['Plan aproximado', 'Approximate plan', 'Plano aproximado'],
            text: [
              'Esta nota avisa cuando el optimizador de costo no terminó a tiempo y la lista no considera mover stock entre bodegas: revisa los traslados antes de pedir.',
              'This note warns when the cost optimiser did not finish in time and the list does not consider moving stock between warehouses: check the transfers before ordering.',
              'Esta nota avisa quando o otimizador de custo não terminou a tempo e a lista não considera mover estoque entre depósitos: confira as transferências antes de pedir.',
            ],
          },
          {
            at: at([24.3, 38.4, 66.4, 4.8], [24.3, 38.4, 66.4, 4.8]),
            label: ['Convertir en OC', 'Convert to PO', 'Converter em OC'],
            text: [
              'Cada línea trae su botón **Convertir en OC**, que crea la orden al instante. No pidas el mismo producto desde una tarjeta y desde aquí.',
              'Each line has its **Convert to PO** button, which creates the order at once. Do not order the same product from a card and from here.',
              'Cada linha traz seu botão **Converter em OC** (**Convertir en OC**), que cria a ordem na hora. Não peça o mesmo produto por um cartão e por aqui.',
            ],
          },
        ],
      },
      ch(
        ['Es lunes por la mañana y tienes 15 minutos. ¿Qué haces primero?', 'It is Monday morning and you have 15 minutes. What do you do first?', 'É segunda de manhã e você tem 15 minutos. O que faz primeiro?'],
        [
          ['Confirmar las entregas que llegaron y actualizar el stock', 'Confirm the deliveries that arrived and update the stock', 'Confirmar as entregas que chegaram e atualizar o estoque'],
          ['Generar una orden con todo lo que aparezca', 'Generate an order with everything that shows up', 'Gerar uma ordem com tudo o que aparecer'],
          ['Abrir Más análisis y convertir todo en OC', 'Open More analysis and turn everything into POs', 'Abrir Mais análises e converter tudo em OC'],
        ],
        ['Sin eso las cuentas usan números viejos y decides sobre un stock que ya cambió. Primero los datos al día y después las urgentes.', 'Without that the sums use old numbers and you decide on a stock that already changed. Current data first, then the urgent ones.', 'Sem isso as contas usam números velhos e você decide sobre um estoque que já mudou. Primeiro os dados em dia e depois as urgentes.'],
      ),
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: ['Entender por qué una tarjeta no pide nada', 'Understand why a card orders nothing', 'Entender por que um cartão não pede nada'],
      goal: [
        'Entras al Panel y ves productos en riesgo hoy. Una tarjeta urgente dice que pidas 0 unidades y quieres saber por qué.',
        'You open the Panel and see products at risk today. An urgent card says to order 0 units and you want to know why.',
        'Você abre o Painel e vê produtos em risco hoje. Um cartão urgente diz para pedir 0 unidades e você quer saber por quê.',
      ],
      steps: [
        {
          img: 'panel-de-compras-01-pantalla',
          alt: ['El Panel con las cuatro cifras de arriba.', 'The Panel with the four figures on top.', 'O Painel com os quatro números no alto.'],
          ask: ['Encuentra la cifra que cuenta los productos en urgencia máxima.', 'Find the figure that counts the products in maximum urgency.', 'Encontre o número que conta os produtos em urgência máxima.'],
          at: at([34.4, 25.1, 5.4, 5.9], [34.4, 25.1, 5.6, 5.9]),
          hint: ['Lleva un punto rojo y es la segunda cifra.', 'It has a red dot and is the second figure.', 'Tem um ponto vermelho e é o segundo número.'],
          done: ['**Riesgo hoy** son los productos en Pedir YA: aquí 4. Debajo de ellos están las tarjetas.', '**Risk today** are the products in Order NOW: here 4. Their cards are below.', '**Risco hoje** (**Riesgo hoy**) são os produtos em Pedir YA: aqui 4. Os cartões estão abaixo.'],
        },
        {
          img: 'panel-de-compras-02-por-que',
          alt: ['Una tarjeta urgente abierta con su explicación.', 'An urgent card opened with its explanation.', 'Um cartão urgente aberto com sua explicação.'],
          ask: ['Encuentra el motivo por el que la cantidad por pedir es 0.', 'Find the reason why the quantity to order is 0.', 'Encontre o motivo pelo qual a quantidade a pedir é 0.'],
          at: at([77.5, 91.3, 21.0, 4.9], [77.9, 91.3, 20.2, 4.9]),
          hint: ['Está en cursiva, abajo a la derecha, junto al 0.', 'It is in italics, bottom right, next to the 0.', 'Está em itálico, embaixo à direita, junto ao 0.'],
          done: ['Está cubierto por lo que ya viene en camino: la señal mira la bodega, pero la cantidad descuenta lo que viene.', 'It is covered by what is already on the way: the signal looks at the warehouse, but the quantity subtracts what is coming.', 'Está coberto pelo que já está a caminho: o sinal olha o depósito, mas a quantidade desconta o que vem.'],
        },
        {
          img: 'panel-de-compras-02-por-que',
          alt: ['La misma tarjeta con la explicación en palabras.', 'The same card with the explanation in words.', 'O mesmo cartão com a explicação em palavras.'],
          ask: ['Averigua cuántos días tiene que alcanzar el pedido de este proveedor.', 'Find out how many days this supplier order has to last.', 'Descubra quantos dias o pedido deste fornecedor precisa durar.'],
          at: at([3.2, 40.2, 93.7, 9.9], [3.2, 40.2, 93.7, 9.9]),
          hint: ['Es el párrafo dentro del recuadro gris, con la cuenta contada en frases.', 'It is the paragraph inside the grey box, with the sum told in sentences.', 'É o parágrafo dentro da caixa cinza, com a conta contada em frases.'],
          done: ['Dice 14 días: el tiempo de entrega de 7 más la frecuencia de pedido de 7. El pedido debe durar hasta que llegue el siguiente.', 'It says 14 days: the lead time of 7 plus the order frequency of 7. The order must last until the next one arrives.', 'Diz 14 dias: o prazo de entrega de 7 mais a frequência de pedido de 7. O pedido precisa durar até chegar o próximo.'],
        },
      ],
      outcome: [
        'Entendiste que una tarjeta urgente con cantidad 0 no es un error: ya viene un pedido. No hay que pedir otra vez.',
        'You saw that an urgent card with quantity 0 is not a mistake: an order is already coming. There is no need to order again.',
        'Você viu que um cartão urgente com quantidade 0 não é um erro: já vem um pedido. Não é preciso pedir de novo.',
      ],
    },
    {
      t: 'guide',
      title: ['Del carrito a los proveedores', 'From the cart to the suppliers', 'Do carrinho aos fornecedores'],
      goal: [
        'Aprobaste varias tarjetas pero una de ellas no la quieres. Deja el carrito como lo necesitas, genera la orden y envíala.',
        'You approved several cards but you do not want one of them. Leave the cart as you need it, generate the order and send it.',
        'Você aprovou vários cartões mas um deles não quer. Deixe o carrinho como precisa, gere a ordem e envie.',
      ],
      steps: [
        {
          img: 'panel-de-compras-03-carrito',
          alt: ['Tarjetas aprobadas de Esta semana.', 'Approved This week cards.', 'Cartões aprovados de Esta semana.'],
          ask: ['Saca del carrito la primera línea aprobada, sin rechazarla.', 'Take the first approved line out of the cart, without rejecting it.', 'Tire do carrinho a primeira linha aprovada, sem rejeitá-la.'],
          at: at([87.4, 51.1, 3.7, 2.3], [88.5, 51.1, 2.9, 2.3]),
          hint: ['Está junto a la palabra Aprobado, a la derecha.', 'It is next to the word Approved, on the right.', 'Está junto à palavra Aprovado, à direita.'],
          done: ['Deshacer quita la línea del carrito. La barra de abajo recalcula el total.', 'Undo removes the line from the cart. The bar below recalculates the total.', 'Desfazer remove a linha do carrinho. A barra de baixo recalcula o total.'],
        },
        {
          img: 'panel-de-compras-03-carrito',
          alt: ['La barra del carrito abajo con el total y el botón verde.', 'The cart bar at the bottom with the total and the green button.', 'A barra do carrinho embaixo com o total e o botão verde.'],
          ask: ['Convierte lo aprobado en una orden de compra.', 'Turn what is approved into a purchase order.', 'Transforme o aprovado em uma ordem de compra.'],
          at: at([75.8, 88.4, 15.1, 4.7], [76.8, 88.4, 14.2, 4.7]),
          hint: ['Es el botón verde grande de la barra, a la derecha.', 'It is the big green button of the bar, on the right.', 'É o botão verde grande da barra, à direita.'],
          done: ['Se guarda una sola orden con todas las líneas y esas unidades pasan a contar como en camino.', 'One order with all the lines is saved and those units now count as on the way.', 'Uma única ordem com todas as linhas é salva e essas unidades passam a contar como a caminho.'],
        },
        {
          img: 'panel-de-compras-06-orden-generada',
          alt: ['El aviso de orden generada con botones para enviar.', 'The generated order notice with send buttons.', 'O aviso de ordem gerada com botões para enviar.'],
          ask: ['Haz que cada proveedor reciba su parte ahora mismo.', 'Make each supplier receive its part right now.', 'Faça cada fornecedor receber a sua parte agora mesmo.'],
          at: at([2.1, 55.8, 21.7, 11.9], [2.1, 55.8, 19.2, 11.9]),
          hint: ['Es el botón verde con un avión de papel.', 'It is the green button with a paper plane.', 'É o botão verde com um avião de papel.'],
          done: ['Cada proveedor recibe solo sus líneas. Si hubieras dejado marcada la confirmación, recibe además un enlace para confirmar.', 'Each supplier gets only its lines. If you had left the confirmation ticked, it also gets a link to confirm.', 'Cada fornecedor recebe só as suas linhas. Se você tivesse deixado a confirmação marcada, também recebe um link para confirmar.'],
        },
      ],
      outcome: [
        'La compra quedó registrada y enviada. Si quisieras enviarla después, la orden también queda en Pedidos.',
        'The purchase is recorded and sent. If you had wanted to send it later, the order also stays in Orders.',
        'A compra ficou registrada e enviada. Se quisesse enviá-la depois, a ordem também fica em Pedidos.',
      ],
    },
    {
      t: 'sim',
      sim: 'signal',
      intro: [
        'Mueve los controles de stock, venta por día, días de entrega y colchón de seguridad. Mira cómo cambia la señal del semáforo.',
        'Move the controls for stock, sales per day, delivery days and safety days. Watch how the traffic-light signal changes.',
        'Mexa nos controles de estoque, venda por dia, dias de entrega e folga de segurança. Veja como o sinal do semáforo muda.',
      ],
      tries: [
        ['Baja el stock hasta que la señal pase a Pedir YA y anota el valor justo en el que cambia.', 'Lower the stock until the signal turns to Order NOW and note the exact value where it changes.', 'Baixe o estoque até o sinal virar Pedir YA e anote o valor exato em que muda.'],
        ['Duplica los días de entrega sin tocar el stock y mira qué señal aparece.', 'Double the delivery days without touching the stock and see which signal appears.', 'Dobre os dias de entrega sem mexer no estoque e veja que sinal aparece.'],
        ['Sube el stock hasta que aparezca Sobra mercadería y comprueba si coincide con 3 veces el tiempo de entrega.', 'Raise the stock until Overstock appears and check whether it matches 3 times the lead time.', 'Suba o estoque até aparecer Excesso e confira se coincide com 3 vezes o prazo de entrega.'],
      ],
    },
    {
      t: 'sim',
      sim: 'quantity',
      intro: [
        'Cambia el punto de reorden, el stock, lo que va en camino y el mínimo de compra. Mira cuántas unidades sugiere la cuenta.',
        'Change the reorder point, the stock, what is on the way and the purchase minimum. See how many units the sum suggests.',
        'Mude o ponto de pedido, o estoque, o que está a caminho e o mínimo de compra. Veja quantas unidades a conta sugere.',
      ],
      tries: [
        ['Pon unidades en camino hasta que la cantidad llegue a 0 y comprueba que el producto sigue en Pedir YA.', 'Put units on the way until the quantity reaches 0 and check that the product is still Order NOW.', 'Coloque unidades a caminho até a quantidade chegar a 0 e confira que o produto segue em Pedir YA.'],
        ['Sube el mínimo de compra por encima de la cantidad calculada y mira que se sube hasta el mínimo.', 'Raise the purchase minimum above the calculated quantity and see it rise to the minimum.', 'Suba o mínimo de compra acima da quantidade calculada e veja que ela sobe até o mínimo.'],
        ['Pon un mínimo menor que la cantidad calculada y confirma que no cambia nada: el mínimo es un piso, no un múltiplo.', 'Set a minimum lower than the calculated quantity and confirm nothing changes: the minimum is a floor, not a multiple.', 'Ponha um mínimo menor que a quantidade calculada e confirme que nada muda: o mínimo é um piso, não um múltiplo.'],
      ],
    },
    {
      t: 'order',
      title: ['Un lunes en el Panel', 'A Monday in the Panel', 'Uma segunda no Painel'],
      prompt: ['Pon los pasos en el orden en que conviene hacerlos.', 'Put the steps in the order that makes sense.', 'Coloque os passos na ordem em que convém fazê-los.'],
      items: [
        ['Confirma las entregas que llegaron y actualiza el stock', 'Confirm the deliveries that arrived and update the stock', 'Confirme as entregas que chegaram e atualize o estoque'],
        ['Lee las tarjetas urgentes de arriba hacia abajo', 'Read the urgent cards from top to bottom', 'Leia os cartões urgentes de cima para baixo'],
        ['Cambia cantidad o proveedor si hace falta y aprueba', 'Change quantity or supplier if needed and approve', 'Mude a quantidade ou o fornecedor se preciso e aprove'],
        ['Revisa el aviso de presupuesto y la caja sobre el carrito', 'Check the budget notice and the cash above the cart', 'Confira o aviso de orçamento e o caixa acima do carrinho'],
        ['Descarga la orden de compra', 'Download the purchase order', 'Baixe a ordem de compra'],
        ['Envía a proveedores o déjalo para Pedidos', 'Send to suppliers or leave it for Orders', 'Envie aos fornecedores ou deixe para Pedidos'],
      ],
      why: [
        'Con el stock al día las tarjetas son confiables; después viene decidir, revisar el dinero, generar la orden y enviarla en la misma visita.',
        'With current stock the cards are reliable; then you decide, check the money, generate the order and send it in the same visit.',
        'Com o estoque em dia os cartões são confiáveis; depois vem decidir, conferir o dinheiro, gerar a ordem e enviá-la na mesma visita.',
      ],
    },
    {
      t: 'match',
      title: ['Cada señal con su regla', 'Each signal with its rule', 'Cada sinal com sua regra'],
      prompt: ['Une cada señal con la condición que la enciende.', 'Match each signal with the condition that turns it on.', 'Una cada sinal com a condição que o acende.'],
      pairs: [
        [['Pedir YA', 'Order NOW', 'Pedir YA'], ['Cobertura menor que la mitad del tiempo de entrega', 'Coverage below half the lead time', 'Cobertura menor que a metade do prazo de entrega']],
        [['Pedir pronto', 'Order soon', 'Pedir logo'], ['Stock en el punto de pedido o por debajo, sin ser urgente', 'Stock at or below the reorder point, not urgent', 'Estoque no ponto de pedido ou abaixo, sem ser urgente']],
        [['OK', 'OK', 'OK'], ['Por encima del punto de pedido y por debajo del límite de sobra', 'Above the reorder point and below the overstock limit', 'Acima do ponto de pedido e abaixo do limite de excesso']],
        [['Sobra mercadería', 'Overstock', 'Excesso'], ['Cobertura de 3 veces el tiempo de entrega o más', 'Coverage of 3 times the lead time or more', 'Cobertura de 3 vezes o prazo de entrega ou mais']],
        [['Sin datos', 'No data', 'Sem dados'], ['Falta el stock o el pronóstico', 'Stock or forecast is missing', 'Falta o estoque ou a previsão']],
      ],
      why: [
        'Cada señal sale de la cobertura, el tiempo de entrega y el punto de pedido. Sin stock o pronóstico no hay cuenta posible.',
        'Each signal comes from coverage, lead time and the reorder point. Without stock or a forecast no sum is possible.',
        'Cada sinal sai da cobertura, do prazo de entrega e do ponto de pedido. Sem estoque ou previsão não há conta possível.',
      ],
    },
    {
      t: 'sort',
      title: ['Qué mueve cada dato', 'What each input moves', 'O que cada dado move'],
      prompt: ['Pon cada cambio donde produce su efecto.', 'Put each change where it takes effect.', 'Coloque cada mudança onde produz seu efeito.'],
      buckets: [
        ['Mueve la señal', 'Moves the signal', 'Move o sinal'],
        ['Mueve solo la cantidad', 'Moves only the quantity', 'Move só a quantidade'],
        ['No mueve ninguna cuenta', 'Moves no sum', 'Não move nenhuma conta'],
      ],
      items: [
        { text: ['Actualizar el stock con un conteo nuevo', 'Updating the stock with a new count', 'Atualizar o estoque com uma contagem nova'], bucket: 0, why: ['La señal mira lo que hay en la bodega.', 'The signal looks at what is in the warehouse.', 'O sinal olha o que há no depósito.'] },
        { text: ['Corregir el tiempo de entrega de 15 a 4 días', 'Fixing the lead time from 15 to 4 days', 'Corrigir o prazo de entrega de 15 para 4 dias'], bucket: 0, why: ['Mueve el límite de Pedir YA y también la cantidad.', 'It moves the Order NOW limit and also the quantity.', 'Move o limite de Pedir YA e também a quantidade.'] },
        { text: ['Un pedido en camino de 100 unidades', 'An order of 100 units on the way', 'Um pedido de 100 unidades a caminho'], bucket: 1, why: ['Se resta de la cantidad, pero la señal sigue mirando la bodega.', 'It is subtracted from the quantity, but the signal still looks at the warehouse.', 'É subtraído da quantidade, mas o sinal continua olhando o depósito.'] },
        { text: ['Un mínimo por pedido de 50', 'A minimum per order of 50', 'Um mínimo por pedido de 50'], bucket: 1, why: ['Sube la cantidad si la cuenta da menos; la señal no cambia.', 'It raises the quantity if the sum gives less; the signal does not change.', 'Sobe a quantidade se a conta der menos; o sinal não muda.'] },
        { text: ['Cambiar el proveedor en la tarjeta', 'Changing the supplier on the card', 'Mudar o fornecedor no cartão'], bucket: 2, why: ['Solo cambia a quién va la línea.', 'It only changes who the line goes to.', 'Só muda a quem vai a linha.'] },
        { text: ['Activar un presupuesto sin tope duro', 'Turning on a budget without a hard cap', 'Ativar um orçamento sem teto rígido'], bucket: 2, why: ['Es solo una guía: no cambia cantidades.', 'It is only a guide: it does not change quantities.', 'É só um guia: não muda quantidades.'] },
      ],
    },
  ],
}
