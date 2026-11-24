import type { RawLabs } from '../labs'

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: [
        'Un producto en Pronósticos',
        'One product in Forecasts',
        'Um produto em Previsões (Pronósticos)',
      ],
      img: 'pronosticos-01-comprador',
      alt: [
        'Pantalla Pronósticos en la Vista comprador, con las tres tarjetas y el gráfico del producto SKU-034',
        'Forecasts screen in Buyer view, with the three cards and the chart for product SKU-034',
        'Tela Previsões (Pronósticos) na Vista do comprador (Vista comprador), com os três cartões e o gráfico do produto SKU-034',
      ],
      points: [
        {
          at: { es: [41.0, 56.0, 19.0, 13.0], en: [41.0, 56.0, 19.0, 13.0] },
          label: ['Qué se espera vender', 'What is expected to sell', 'O que se espera vender'],
          text: [
            'Suma los próximos periodos del pronóstico. En esta captura son 88 unidades para los próximos 4 días.',
            'It adds up the next periods of the forecast. In this capture it is 88 units for the next 4 days.',
            'Soma os próximos períodos da previsão. Nesta captura são 88 unidades para os próximos 4 dias.',
          ],
        },
        {
          at: { es: [60.0, 56.0, 18.5, 13.0], en: [60.0, 56.0, 18.5, 13.0] },
          label: ['Hasta cuándo alcanza tu stock', 'How long your stock lasts', 'Até quando seu estoque dura'],
          text: [
            'Da la fecha en que se acaba el producto y cuántos días quedarías sin stock si el proveedor tarda más. Aquí: el 17 de noviembre, con 3 días sin producto.',
            'It gives the date the product runs out and how many days you would be without stock if the supplier takes longer. Here: November 17, with 3 days out of stock.',
            'Mostra a data em que o produto acaba e quantos dias você ficaria sem estoque se o fornecedor demorar mais. Aqui: 17 de novembro, com 3 dias sem produto.',
          ],
        },
        {
          at: { es: [78.5, 56.0, 19.2, 13.0], en: [78.5, 56.0, 19.2, 13.0] },
          label: ['Qué pedir', 'What to order', 'O que pedir'],
          text: [
            'Repite la cantidad sugerida y dice cuánto ya viene en camino. Aquí no hace falta pedir ahora, porque ya hay 310 en camino.',
            'It repeats the suggested quantity and says how much is already on the way. Here there is no need to order now, because 310 are already on the way.',
            'Repete a quantidade sugerida e diz quanto já está a caminho. Aqui não precisa pedir agora, porque já há 310 a caminho.',
          ],
        },
        {
          at: { es: [41.0, 50.0, 15.0, 4.0], en: [41.0, 50.0, 14.5, 4.0] },
          label: ['Granularidad D W M Q Y', 'Granularity D W M Q Y', 'Granularidade D W M Q Y'],
          text: [
            'Cambian solo cómo se ve el gráfico: día, semana, mes, trimestre y año. No cambian cómo se calculan tus compras.',
            'They change only how the chart looks: day, week, month, quarter and year. They do not change how your purchases are calculated.',
            'Mudam apenas como o gráfico é exibido: dia, semana, mês, trimestre e ano. Não mudam como suas compras são calculadas.',
          ],
        },
        {
          at: { es: [42.0, 71.0, 54.5, 26.0], en: [42.0, 71.0, 54.5, 26.0] },
          label: ['El gráfico', 'The chart', 'O gráfico'],
          text: [
            'A la izquierda de la línea Hoy están las ventas reales. A la derecha, la línea Probable y el rango entre Bajo y Alto.',
            'To the left of the Today line are the real sales. To the right, the Likely line and the range between Low and High.',
            'À esquerda da linha Hoje estão as vendas reais. À direita, a linha Provável e a faixa entre Baixo e Alto.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 1. What you see when you open a product
    [
      {
        t: 'check',
        question: {
          q: [
            'La tarjeta Qué se espera vender dice 88 unidades con la unidad en días. ¿Qué número es ese?',
            'The card What is expected to sell says 88 units with the unit set to days. What is that number?',
            'O cartão O que se espera vender mostra 88 unidades com a unidade em dias. Que número é esse?',
          ],
          options: [
            [
              'La suma del pronóstico de los próximos 4 periodos',
              'The sum of the forecast for the next 4 periods',
              'A soma da previsão dos próximos 4 períodos',
            ],
            [
              'Lo que se vendió en los últimos 4 periodos',
              'What was sold in the last 4 periods',
              'O que foi vendido nos últimos 4 períodos',
            ],
            [
              'El stock que tienes dividido entre 4',
              'The stock you have divided by 4',
              'O estoque que você tem dividido por 4',
            ],
          ],
          why: [
            'La tarjeta suma los próximos 4 periodos del pronóstico. Un periodo puede ser un día, una semana o un mes.',
            'The card adds up the next 4 forecast periods. A period can be a day, a week or a month.',
            'O cartão soma os próximos 4 períodos da previsão. Um período pode ser um dia, uma semana ou um mês.',
          ],
        },
      },
    ],
    // 2. How accuracy is measured
    [
      {
        t: 'check',
        question: {
          q: [
            'Un pronóstico tuvo WAPE de 10 % y sesgo de +15 %. ¿Cómo lo lees?',
            'A forecast had a WAPE of 10% and a bias of +15%. How do you read it?',
            'Uma previsão teve WAPE de 10% e viés de +15%. Como você lê isso?',
          ],
          options: [
            [
              'Acierta bastante en tamaño, pero se pasa casi siempre: hay riesgo de sobrestock',
              'It hits the size fairly well, but it almost always overshoots: there is a risk of overstock',
              'Acerta bastante no tamanho, mas quase sempre passa do ponto: há risco de excesso de estoque',
            ],
            [
              'Se queda corto casi siempre: hay riesgo de quedarte sin producto',
              'It almost always falls short: there is a risk of running out of product',
              'Quase sempre fica abaixo: há risco de ficar sem produto',
            ],
            [
              'No sirve: un sesgo mayor que el error siempre invalida el pronóstico',
              'It is useless: a bias larger than the error always invalidates the forecast',
              'Não serve: um viés maior que o erro sempre invalida a previsão',
            ],
          ],
          why: [
            'El WAPE mide el tamaño del error y el sesgo mide hacia qué lado se equivoca. Un sesgo positivo dice que el pronóstico se pasó, así que el riesgo es sobrestock.',
            'WAPE measures the size of the error and bias measures which side it errs on. A positive bias says the forecast overshot, so the risk is overstock.',
            'O WAPE mede o tamanho do erro e o viés mede para que lado ele erra. Um viés positivo diz que a previsão passou do ponto, então o risco é excesso de estoque.',
          ],
        },
      },
    ],
    // 3. Which model was used
    [
      {
        t: 'tour',
        title: [
          'La Vista técnica',
          'The Technical view',
          'A Vista técnica (Vista técnica)',
        ],
        img: 'pronosticos-04-tecnica',
        alt: [
          'Vista técnica de Pronósticos con el selector de modelos, la precisión y las pestañas del producto SKU-034',
          'Technical view of Forecasts with the model selector, the accuracy and the tabs for product SKU-034',
          'Vista técnica (Vista técnica) de Previsões com o seletor de modelos, a precisão e as abas do produto SKU-034',
        ],
        points: [
          {
            at: { es: [44.0, 59.0, 51.0, 4.8], en: [44.0, 59.0, 47.0, 4.8] },
            label: ['Modelo', 'Model', 'Modelo'],
            text: [
              'Aquí eliges la curva de qué modelo ver en el gráfico. Ver otra curva no cambia de dónde sale tu compra: la compra sale del modelo elegido por costo.',
              'Here you choose which model\'s curve to see on the chart. Viewing another curve does not change where your purchase comes from: the purchase comes from the model chosen by cost.',
              'Aqui você escolhe a curva de qual modelo ver no gráfico. Ver outra curva não muda de onde sai sua compra: a compra sai do modelo escolhido por custo.',
            ],
          },
          {
            at: { es: [85.0, 37.5, 7.0, 3.3], en: [83.5, 37.5, 6.5, 3.3] },
            label: ['Precisión: 89%', 'Accuracy: 89%', 'Precisão: 89%'],
            text: [
              'Es 100 % menos el error medido sobre la historia del producto. Un 89 % de precisión es un error de 11 %.',
              'It is 100% minus the error measured on the product\'s history. An accuracy of 89% is an error of 11%.',
              'É 100% menos o erro medido sobre o histórico do produto. Uma precisão de 89% é um erro de 11%.',
            ],
          },
          {
            at: { es: [55.0, 49.5, 5.5, 3.8], en: [53.0, 49.5, 4.5, 3.8] },
            label: ['Métricas', 'Metrics', 'Métricas'],
            text: [
              'Lista todos los modelos con su error, su sesgo y su costo. También están las referencias, que se usan de vara y nunca ganan.',
              'It lists all the models with their error, bias and cost. The baselines are there too, used as a yardstick, and they never win.',
              'Lista todos os modelos com seu erro, viés e custo. As referências também estão ali, usadas como régua, e nunca ganham.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Dos modelos quedan a menos de 10 % de distancia en costo. ¿Cómo se desempata?',
            'Two models end up within 10% of each other on cost. How is the tie broken?',
            'Dois modelos ficam a menos de 10% de distância em custo. Como se desempata?',
          ],
          options: [
            [
              'Esa ventaja se considera ruido y gana el que lo hizo mejor en el resto del catálogo',
              'That edge is treated as noise and the one that did better across the rest of the catalog wins',
              'Essa vantagem é considerada ruído e ganha o que foi melhor no resto do catálogo',
            ],
            [
              'Gana el que tiene menos error, sin mirar el costo',
              'The one with less error wins, ignoring cost',
              'Ganha o que tem menos erro, sem olhar o custo',
            ],
            [
              'Gana la referencia, porque es la más simple',
              'The baseline wins, because it is the simplest',
              'Ganha a referência, porque é a mais simples',
            ],
          ],
          why: [
            'El ganador se elige por costo. Si la diferencia es menor que 10 %, no se confía en ella y decide el desempeño en el resto de tu catálogo. Las referencias nunca ganan.',
            'The winner is chosen by cost. If the gap is under 10%, it is not trusted and performance across the rest of your catalog decides. Baselines never win.',
            'O vencedor é escolhido por custo. Se a diferença é menor que 10%, ela não é levada em conta e o desempenho no resto do catálogo decide. As referências nunca ganham.',
          ],
        },
      },
    ],
    // 4. The range
    [
      {
        t: 'check',
        question: {
          q: [
            'Dos productos venden lo mismo, pero uno tiene el rango el doble de ancho. ¿Qué haces?',
            'Two products sell the same, but one has a range twice as wide. What do you do?',
            'Dois produtos vendem o mesmo, mas um tem a faixa duas vezes mais larga. O que você faz?',
          ],
          options: [
            [
              'Entiendes que el ancho es más difícil de anticipar y que necesita más colchón',
              'You understand the wider one is harder to anticipate and needs more cushion',
              'Entende que o mais largo é mais difícil de antecipar e precisa de mais colchão',
            ],
            [
              'Avisas de un error en la pantalla, porque venden lo mismo',
              'You report a screen error, because they sell the same',
              'Avisa de um erro na tela, porque vendem o mesmo',
            ],
            [
              'Excluyes el periodo más reciente para angostar el rango',
              'You exclude the most recent period to narrow the range',
              'Exclui o período mais recente para estreitar a faixa',
            ],
          ],
          why: [
            'El rango sale de los errores que el pronóstico cometió sobre tu historia. Uno ancho es un producto difícil de anticipar, y el stock de seguridad usa ese mismo cálculo.',
            'The range comes from the errors the forecast made on your history. A wide one is a product that is hard to anticipate, and safety stock uses that same calculation.',
            'A faixa vem dos erros que a previsão cometeu sobre seu histórico. Uma faixa larga é um produto difícil de antecipar, e o estoque de segurança usa esse mesmo cálculo.',
          ],
        },
      },
    ],
    // 5. Compare with what really sold
    [
      {
        t: 'tour',
        title: [
          'Pronóstico vs. realidad',
          'Forecast vs. reality',
          'Previsão vs. realidade (Pronóstico vs. realidad)',
        ],
        img: 'precision-01-pantalla',
        alt: [
          'Pantalla Pronóstico vs. realidad con los selectores de corrida y archivo, el aviso de que las ventas nuevas no cubren el periodo y los botones de acción',
          'Forecast vs. reality screen with the run and file selectors, the notice that new sales do not cover the period and the action buttons',
          'Tela Previsão vs. realidade (Pronóstico vs. realidad) com os seletores de execução e arquivo, o aviso de que as vendas novas não cobrem o período e os botões de ação',
        ],
        points: [
          {
            at: { es: [19.5, 49.0, 45.0, 4.8], en: [18.5, 49.0, 45.5, 4.8] },
            label: ['Corrida y Comparar con', 'Run and Compare with', 'Execução e Comparar com'],
            text: [
              'Eliges qué cálculo revisar y contra qué archivo de ventas compararlo. Con la opción automática se usa el archivo que más coincide.',
              'You choose which run to check and which sales file to compare it with. With the automatic option, the file that overlaps most is used.',
              'Você escolhe qual cálculo revisar e com qual arquivo de vendas compará-lo. Na opção automática, usa-se o arquivo que mais coincide.',
            ],
          },
          {
            at: { es: [16.5, 62.8, 82.0, 18.0], en: [16.5, 62.8, 82.0, 18.0] },
            label: ['El aviso', 'The notice', 'O aviso'],
            text: [
              'Dice que ninguno de tus archivos tiene ventas de las fechas que pronosticó la corrida. Sin ventas posteriores no hay nada contra qué comparar todavía.',
              'It says none of your files has sales for the dates the run forecast. With no later sales there is nothing to compare against yet.',
              'Diz que nenhum dos seus arquivos tem vendas das datas que a execução previu. Sem vendas posteriores ainda não há com o que comparar.',
            ],
          },
          {
            at: { es: [24.5, 74.5, 12.0, 4.5], en: [24.8, 74.5, 8.5, 4.5] },
            label: ['Hacer una prueba histórica', 'Run a back-test', 'Fazer um teste histórico (Hacer una prueba histórica)'],
            text: [
              'Es la salida cuando no hay ventas nuevas: oculta los últimos periodos de tus datos, pronostica con lo anterior y compara.',
              'It is the way out when there are no new sales: it hides the last periods of your data, forecasts from what came before and compares.',
              'É a saída quando não há vendas novas: oculta os últimos períodos dos seus dados, prevê com o que veio antes e compara.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Comparas un pronóstico con solo 3 puntos de venta real. ¿Qué veredicto muestra?',
            'You compare a forecast with only 3 real sales points. What verdict does it show?',
            'Você compara uma previsão com apenas 3 pontos de venda real. Que veredito aparece?',
          ],
          options: [
            [
              'Ninguno: con menos de 5 puntos no emite juicio',
              'None: with fewer than 5 points it gives no verdict',
              'Nenhum: com menos de 5 pontos não emite julgamento',
            ],
            [
              'Están acertando, porque pocos puntos dan poco error',
              'They are hitting, because few points give little error',
              'Estão acertando, porque poucos pontos dão pouco erro',
            ],
            [
              'No están acertando, porque falta historia',
              'They are not hitting, because history is missing',
              'Não estão acertando, porque falta histórico',
            ],
          ],
          why: [
            'Hacen falta al menos 5 puntos comparados para emitir un veredicto. Con menos, la pantalla no opina, para no darte una certeza que no tiene.',
            'At least 5 compared points are needed for a verdict. With fewer, the screen gives no opinion, so it does not give you a certainty it does not have.',
            'São necessários pelo menos 5 pontos comparados para um veredito. Com menos, a tela não opina, para não dar uma certeza que ela não tem.',
          ],
        },
      },
    ],
    // 6. Adjust by hand
    [
      {
        t: 'check',
        question: {
          q: [
            'Tu proveedor tarda 10 días. Ajustas +30 % el pronóstico solo para 3 de esos días. ¿Cuánto sube la demanda del pedido?',
            'Your supplier takes 10 days. You adjust the forecast +30% for only 3 of those days. How much does the order demand rise?',
            'Seu fornecedor demora 10 dias. Você ajusta a previsão em +30% para apenas 3 desses dias. Quanto sobe a demanda do pedido?',
          ],
          options: [
            ['9 %', '9%', '9%'],
            ['30 %', '30%', '30%'],
            ['3 %', '3%', '3%'],
          ],
          why: [
            'El ajuste se reparte por los días que cubre: 3 ÷ 10 × 30 % = 9 %. Los otros 7 días son normales.',
            'The adjustment is spread over the days it covers: 3 ÷ 10 × 30% = 9%. The other 7 days are normal.',
            'O ajuste é distribuído pelos dias que cobre: 3 ÷ 10 × 30% = 9%. Os outros 7 dias são normais.',
          ],
        },
      },
    ],
    // 7. Events, outliers, announced orders, new products
    [
      {
        t: 'tour',
        title: [
          'Eventos y temporadas',
          'Events and seasons',
          'Eventos e temporadas (Eventos y temporadas)',
        ],
        img: 'inventario-22-eventos',
        alt: [
          'Lista de eventos y temporadas en Inventario, con Quincena, Black Friday, Aguinaldo y Navidad y sus multiplicadores',
          'List of events and seasons in Inventory, with Quincena, Black Friday, Aguinaldo and Navidad and their multipliers',
          'Lista de eventos e temporadas em Estoque (Inventario), com Quincena, Black Friday, Aguinaldo e Navidad e seus multiplicadores',
        ],
        points: [
          {
            at: { es: [18.0, 16.2, 14.5, 3.6], en: [18.0, 14.4, 13.2, 3.5] },
            label: ['Mis eventos y Calendario LatAm', 'My events and LatAm calendar', 'Meus eventos e Calendário LatAm'],
            text: [
              'Mis eventos son los que registraste o activaste. El Calendario LatAm trae fechas conocidas por país, con multiplicadores de partida que son una estimación.',
              'My events are the ones you registered or turned on. The LatAm calendar brings known dates by country, with starting multipliers that are an estimate.',
              'Meus eventos são os que você registrou ou ativou. O Calendário LatAm traz datas conhecidas por país, com multiplicadores iniciais que são uma estimativa.',
            ],
          },
          {
            at: { es: [84.6, 28.6, 3.5, 3.6], en: [84.2, 26.2, 3.8, 3.6] },
            label: ['El multiplicador ×2.2', 'The multiplier ×2.2', 'O multiplicador ×2.2'],
            text: [
              'Dice cuánto más alta que lo normal suele ser la demanda en esas fechas. Black Friday aparece con ×2.2.',
              'It says how much higher than normal demand tends to be on those dates. Black Friday shows ×2.2.',
              'Diz quanto mais alta que o normal a demanda costuma ser nessas datas. Black Friday aparece com ×2.2.',
            ],
          },
          {
            at: { es: [88.4, 28.2, 5.8, 3.9], en: [88.2, 26.6, 6.0, 3.8] },
            label: ['Simular', 'Simulate', 'Simular'],
            text: [
              'Muestra qué productos no llegarían a cubrir ese evento y antes de qué fecha tendrías que pedir. Es una simulación, no cambia nada.',
              'It shows which products would not cover that event and by what date you would have to order. It is a simulation and changes nothing.',
              'Mostra quais produtos não cobririam esse evento e antes de que data você teria que pedir. É uma simulação e não muda nada.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Un cliente anunció 100 unidades para dentro de 8 días, con 60 % de probabilidad. La entrega cae dentro del tiempo de entrega. ¿Cuánto suma el compromiso?',
            'A customer announced 100 units for 8 days from now, with 60% probability. The delivery falls inside the lead time. How much does the commitment add?',
            'Um cliente anunciou 100 unidades para daqui a 8 dias, com 60% de probabilidade. A entrega cai dentro do prazo de entrega. Quanto o compromisso soma?',
          ],
          options: [
            ['60 unidades', '60 units', '60 unidades'],
            ['100 unidades', '100 units', '100 unidades'],
            ['40 unidades', '40 units', '40 unidades'],
          ],
          why: [
            'Un compromiso cuenta la cantidad por su probabilidad: 100 × 0,6 = 60 unidades. Si la entrega cae fuera de lo que tu pedido tiene que cubrir, no suma.',
            'A commitment counts the quantity times its probability: 100 × 0.6 = 60 units. If the delivery falls outside what your order has to cover, it does not add.',
            'Um compromisso conta a quantidade multiplicada pela probabilidade: 100 × 0,6 = 60 unidades. Se a entrega cai fora do que seu pedido precisa cobrir, não soma.',
          ],
        },
      },
    ],
    // 8. Scenarios, History, Demand plan, Consensus, Impact
    [
      {
        t: 'shot',
        img: 'historial-01-lista',
        alt: [
          'Historial de actualizaciones con la lista de corridas, su estado, precisión y modelos',
          'Update history with the list of runs, their status, accuracy and models',
          'Histórico de atualizações (Historial) com a lista de execuções, seu estado, precisão e modelos',
        ],
        caption: [
          'El Historial guarda todas las corridas. Archivar una la saca de la planificación, pero no borra nada: puedes restaurarla.',
          'History keeps every run. Archiving one takes it out of planning, but erases nothing: you can restore it.',
          'O Histórico (Historial) guarda todas as execuções. Arquivar uma a tira do planejamento, mas não apaga nada: você pode restaurá-la.',
        ],
      },
      {
        t: 'tour',
        title: [
          'Impacto: lo que hiciste con StockAI',
          'Impact: what you did with StockAI',
          'Impacto: o que você fez com o StockAI',
        ],
        img: 'impacto-01-pantalla',
        alt: [
          'Pantalla Impacto con el resumen del mes: órdenes generadas, recomendaciones decididas, líneas urgentes y compras gestionadas',
          'Impact screen with the monthly recap: orders generated, recommendations decided on, urgent lines and managed purchases',
          'Tela Impacto com o resumo do mês: pedidos gerados, recomendações decididas, linhas urgentes e compras gerenciadas',
        ],
        points: [
          {
            at: { es: [38.0, 62.0, 19.5, 18.0], en: [38.0, 62.0, 19.5, 18.0] },
            label: ['Recomendaciones que decidiste', 'Recommendations you decided on', 'Recomendações que você decidiu'],
            text: [
              'Es la tasa de adopción: de las recomendaciones que aprobaste o descartaste, cuántas seguiste. Las que dejaste sin tocar no cuentan para ningún lado.',
              'This is the adoption rate: of the recommendations you approved or discarded, how many you followed. The ones you left untouched count on neither side.',
              'É a taxa de adoção: das recomendações que você aprovou ou descartou, quantas seguiu. As que você deixou sem tocar não contam para nenhum lado.',
            ],
          },
          {
            at: { es: [58.0, 62.0, 19.0, 18.5], en: [58.0, 62.0, 19.0, 18.5] },
            label: ['Líneas urgentes que pediste', 'Urgent lines you ordered', 'Linhas urgentes que você pediu'],
            text: [
              'Cuenta líneas marcadas Pedir ya que sí ordenaste. Es lo que hiciste, no una estimación de quiebres evitados.',
              'It counts lines flagged Order now that you did order. It is what you did, not an estimate of stockouts avoided.',
              'Conta linhas marcadas como Pedir já que você de fato pediu. É o que você fez, não uma estimativa de rupturas evitadas.',
            ],
          },
          {
            at: { es: [18.0, 81.5, 19.5, 15.0], en: [18.0, 81.5, 19.5, 15.0] },
            label: ['Compras gestionadas', 'Managed purchases', 'Compras gerenciadas'],
            text: [
              'Son las unidades ordenadas por el costo unitario de tus propios datos, hayan llegado o no.',
              'These are the units ordered times the unit cost from your own data, whether or not they arrived.',
              'São as unidades pedidas vezes o custo unitário dos seus próprios dados, tenham chegado ou não.',
            ],
          },
        ],
      },
      {
        t: 'check',
        question: {
          q: [
            'Simulas Servicio al 99 % en Escenarios y comparas con el plan actual. ¿Qué cambia en tus pedidos?',
            'You simulate Service level 99% in Scenarios and compare with the current plan. What changes in your orders?',
            'Você simula Nível de serviço 99% em Cenários (Escenarios) e compara com o plano atual. O que muda nos seus pedidos?',
          ],
          options: [
            [
              'Nada: Escenarios solo simula y no toca tu inventario ni tus pedidos',
              'Nothing: Scenarios only simulates and does not touch your inventory or orders',
              'Nada: Cenários só simula e não toca seu estoque nem seus pedidos',
            ],
            [
              'Las cantidades sugeridas suben en Inventario hasta que borres el escenario',
              'Suggested quantities go up in Inventory until you delete the scenario',
              'As quantidades sugeridas sobem em Estoque até você apagar o cenário',
            ],
            [
              'Se genera una orden de compra con el nivel de servicio nuevo',
              'A purchase order is generated with the new service level',
              'Gera-se um pedido de compra com o novo nível de serviço',
            ],
          ],
          why: [
            'Escenarios compara el plan actual con el simulado, en dinero y unidades, y no cambia nada. Para mover las compras usas ajustes, eventos, compromisos o un Consenso publicado.',
            'Scenarios compares the current plan with the simulated one, in money and units, and changes nothing. To move purchases you use adjustments, events, commitments or a published Consensus.',
            'Cenários compara o plano atual com o simulado, em dinheiro e unidades, e não muda nada. Para mover as compras você usa ajustes, eventos, compromissos ou um Consenso publicado.',
          ],
        },
      },
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: [
        'Medir un pronóstico sin esperar al futuro',
        'Measure a forecast without waiting for the future',
        'Medir uma previsão sem esperar o futuro',
      ],
      goal: [
        'Un comprador desconfía del pronóstico, pero todavía no hay ventas posteriores para compararlo. Quieres una medida de su acierto hoy.',
        'A buyer distrusts the forecast, but there are no later sales yet to compare it with. You want a measure of how well it hits today.',
        'Um comprador desconfia da previsão, mas ainda não há vendas posteriores para compará-la. Você quer uma medida de seu acerto hoje.',
      ],
      steps: [
        {
          img: 'precision-01-pantalla',
          alt: [
            'Pronóstico vs. realidad con el aviso de que las ventas nuevas no cubren el periodo',
            'Forecast vs. reality with the notice that new sales do not cover the period',
            'Previsão vs. realidade (Pronóstico vs. realidad) com o aviso de que as vendas novas não cobrem o período',
          ],
          ask: [
            'La pantalla dice que no hay ventas de las fechas pronosticadas. Elige la salida que mide el acierto sin esperar.',
            'The screen says there are no sales for the forecast dates. Pick the way out that measures accuracy without waiting.',
            'A tela diz que não há vendas das datas previstas. Escolha a saída que mede o acerto sem esperar.',
          ],
          at: { es: [24.5, 74.5, 12.0, 4.5], en: [24.8, 74.5, 8.5, 4.5] },
          hint: [
            'Está dentro del aviso, junto a Subir ventas. Es el botón que habla de una prueba.',
            'It is inside the notice, next to Upload sales. It is the button that mentions a test.',
            'Está dentro do aviso, ao lado de Subir vendas (Subir ventas). É o botão que fala de um teste.',
          ],
          done: [
            'Te lleva a la sección de la prueba histórica, que usa solo tus datos anteriores. No necesita ventas nuevas.',
            'It takes you to the back-test section, which uses only your earlier data. It needs no new sales.',
            'Leva você à seção do teste histórico, que usa apenas seus dados anteriores. Não precisa de vendas novas.',
          ],
        },
        {
          img: 'precision-04-prueba-historica',
          alt: [
            'Sección Prueba histórica con el valor 28 días y el botón Hacer la prueba',
            'Back-test section with the value 28 days and the Run the back-test button',
            'Seção Teste histórico (Prueba histórica) com o valor 28 dias e o botão Fazer o teste (Hacer la prueba)',
          ],
          ask: [
            'Con 28 días ocultos, lanza la prueba.',
            'With 28 days held out, start the test.',
            'Com 28 dias ocultos, inicie o teste.',
          ],
          at: { es: [18.8, 53.0, 9.6, 21.0], en: [18.2, 53.0, 10.5, 21.0] },
          hint: [
            'Es el botón verde a la derecha del número de días.',
            'It is the green button to the right of the number of days.',
            'É o botão verde à direita do número de dias.',
          ],
          done: [
            'La línea de abajo explica el corte: el pronóstico se calcula con ventas hasta el 18 de octubre y se compara con lo vendido del 19 de octubre al 15 de noviembre. Se crea una corrida nueva marcada como prueba histórica y no se usa para tus compras.',
            'The line below explains the cut: the forecast is computed from sales up to October 18 and compared with what sold from October 19 to November 15. A new run is created, marked as a back-test, and it is not used for your purchasing.',
            'A linha abaixo explica o corte: a previsão é calculada com vendas até 18 de outubro e comparada com o que foi vendido de 19 de outubro a 15 de novembro. Cria-se uma execução nova marcada como teste histórico, que não é usada nas suas compras.',
          ],
        },
        {
          img: 'historial-01-lista',
          alt: [
            'Historial con las corridas completadas y sus iconos de acción',
            'History with the completed runs and their action icons',
            'Histórico (Historial) com as execuções concluídas e seus ícones de ação',
          ],
          ask: [
            'Quieres abrir la comparación de la corrida diaria Demo StockAI desde la lista de corridas.',
            'You want to open the comparison for the daily run Demo StockAI from the list of runs.',
            'Você quer abrir a comparação da execução diária Demo StockAI a partir da lista de execuções.',
          ],
          at: { es: [92.0, 42.4, 2.8, 3.8], en: [92.0, 47.4, 2.8, 3.8] },
          hint: [
            'Es el icono con forma de diana, a la izquierda del lápiz, en la fila de Demo StockAI con detalle Diaria.',
            'It is the bullseye icon, to the left of the pencil, on the Demo StockAI row with Daily detail.',
            'É o ícone em forma de alvo, à esquerda do lápis, na linha Demo StockAI com detalhe Diária.',
          ],
          done: [
            'Ese icono abre Pronóstico vs. realidad con esa corrida. Allí eliges la prueba en Corrida y lees el veredicto con su porcentaje de error.',
            'That icon opens Forecast vs. reality with that run. There you pick the back-test in Run and read the verdict with its error percentage.',
            'Esse ícone abre Previsão vs. realidade (Pronóstico vs. realidad) com essa execução. Ali você escolhe o teste em Execução (Corrida) e lê o veredito com sua porcentagem de erro.',
          ],
        },
      ],
      outcome: [
        'Mides el acierto de hoy con los datos que ya tienes, sin tocar tus compras. Recuerda: la prueba cuenta en el límite de pronósticos guardados de tu plan.',
        'You measure today\'s accuracy with the data you already have, without touching your purchases. Remember: the back-test counts toward your plan\'s limit of saved forecasts.',
        'Você mede o acerto de hoje com os dados que já tem, sem tocar nas suas compras. Lembre: o teste conta no limite de previsões salvas do seu plano.',
      ],
    },
    {
      t: 'guide',
      title: [
        'Prepararte para un pico de temporada',
        'Get ready for a seasonal peak',
        'Preparar-se para um pico de temporada',
      ],
      goal: [
        'Se acerca Black Friday. Quieres saber qué productos no alcanzarían, probar un atraso del proveedor y dejar un registro del plan.',
        'Black Friday is coming. You want to know which products would fall short, test a supplier delay and leave a record of the plan.',
        'A Black Friday está chegando. Você quer saber quais produtos não dariam conta, testar um atraso do fornecedor e deixar um registro do plano.',
      ],
      steps: [
        {
          img: 'inventario-22-eventos',
          alt: [
            'Eventos y temporadas en Inventario con Black Friday en la lista',
            'Events and seasons in Inventory with Black Friday in the list',
            'Eventos e temporadas em Estoque (Inventario) com Black Friday na lista',
          ],
          ask: [
            'Mira qué productos no cubrirían el Black Friday y antes de qué fecha tendrías que pedir.',
            'See which products would not cover Black Friday and by what date you would have to order.',
            'Veja quais produtos não cobririam a Black Friday e antes de que data você teria que pedir.',
          ],
          at: { es: [88.4, 28.2, 5.8, 3.9], en: [88.2, 26.6, 6.0, 3.8] },
          hint: [
            'Es el botón con borde dorado en la fila de Black Friday, a la derecha del multiplicador.',
            'It is the gold-outlined button on the Black Friday row, to the right of the multiplier.',
            'É o botão com borda dourada na linha da Black Friday, à direita do multiplicador.',
          ],
          done: [
            'Simular no cambia tu inventario ni tus pedidos. Solo te muestra el efecto del evento sobre lo que ya tienes.',
            'Simulate does not change your inventory or your orders. It only shows the effect of the event on what you already have.',
            'Simular não muda seu estoque nem seus pedidos. Só mostra o efeito do evento sobre o que você já tem.',
          ],
        },
        {
          img: 'escenarios-01-pantalla',
          alt: [
            'Escenarios con los ejemplos Demanda +40 %, Proveedor 7 días tarde y Servicio al 99 %',
            'Scenarios with the examples Demand +40%, Supplier 7 days late and Service level 99%',
            'Cenários (Escenarios) com os exemplos Demanda +40%, Fornecedor 7 dias atrasado e Nível de serviço 99%',
          ],
          ask: [
            'Prueba qué pasaría si tu proveedor se atrasa una semana.',
            'Try what would happen if your supplier is a week late.',
            'Teste o que aconteceria se seu fornecedor atrasasse uma semana.',
          ],
          at: { es: [66.7, 79.5, 11.3, 4.3], en: [66.7, 81.9, 9.8, 4.3] },
          hint: [
            'Está en el panel de la derecha, en la fila de ejemplos bajo Define tus supuestos y simula.',
            'It is in the right panel, in the row of examples under Set your assumptions and simulate.',
            'Está no painel da direita, na linha de exemplos sob Defina suas premissas e simule (Define tus supuestos y simula).',
          ],
          done: [
            'El ejemplo carga la regla de atraso. Al simular verás tu plan actual y el escenario lado a lado, en dinero, unidades y productos urgentes.',
            'The example loads the delay rule. When you simulate you see your current plan and the scenario side by side, in money, units and urgent products.',
            'O exemplo carrega a regra de atraso. Ao simular você vê seu plano atual e o cenário lado a lado, em dinheiro, unidades e produtos urgentes.',
          ],
        },
        {
          img: 'plan-de-demanda-01-pantalla',
          alt: [
            'Plan de demanda con el formulario para guardar el plan actual como versión',
            'Demand plan with the form to save the current plan as a version',
            'Plano de demanda (Plan de demanda) com o formulário para salvar o plano atual como versão',
          ],
          ask: [
            'Congela el plan actual como una versión con fecha para que alguien lo apruebe.',
            'Freeze the current plan as a dated version for someone to approve.',
            'Congele o plano atual como uma versão com data para que alguém o aprove.',
          ],
          at: { es: [18.0, 80.5, 9.2, 3.8], en: [18.0, 76.8, 8.0, 3.7] },
          hint: [
            'Es el botón al final del formulario Guardar el plan actual como versión.',
            'It is the button at the end of the form Save current plan as version.',
            'É o botão no fim do formulário Salvar o plano atual como versão (Guardar el plan actual como versión).',
          ],
          done: [
            'Queda guardada como borrador con el pronóstico, tus ajustes y la demanda comprometida. Una versión es un registro y una medición: no cambia las recomendaciones de compra.',
            'It is saved as a draft with the forecast, your adjustments and the committed demand. A version is a record and a measurement: it does not change purchase recommendations.',
            'Fica salva como rascunho com a previsão, seus ajustes e a demanda comprometida. Uma versão é um registro e uma medição: não muda as recomendações de compra.',
          ],
        },
      ],
      outcome: [
        'Viste el efecto del evento, probaste un atraso sin tocar nada y dejaste un registro. Para que el evento mueva tus compras, debe estar registrado como evento en Inventario.',
        'You saw the effect of the event, tested a delay without touching anything and left a record. For the event to move your purchases, it has to be registered as an event in Inventory.',
        'Você viu o efeito do evento, testou um atraso sem tocar em nada e deixou um registro. Para o evento mover suas compras, ele precisa estar registrado como evento em Estoque (Inventario).',
      ],
    },
    {
      t: 'sim',
      sim: 'series',
      intro: [
        'Mira cómo un pronóstico se apoya en la historia de un producto. Mueve la serie y observa qué línea esperada sale.',
        'See how a forecast leans on a product\'s history. Move the series and watch which expected line comes out.',
        'Veja como uma previsão se apoia no histórico de um produto. Mova a série e observe qual linha esperada sai.',
      ],
      tries: [
        [
          'Pon un pico único enorme en una semana y mira cuánto sube la línea esperada.',
          'Put one huge single spike in a week and see how much the expected line rises.',
          'Coloque um pico único enorme em uma semana e veja quanto a linha esperada sobe.',
        ],
        [
          'Repite el pico en la misma semana de todos los años. Compara: ¿es temporada o es un hecho aislado?',
          'Repeat the spike in the same week every year. Compare: is it a season or an isolated event?',
          'Repita o pico na mesma semana de todos os anos. Compare: é temporada ou um fato isolado?',
        ],
        [
          'Excluye el periodo del pico único y observa que la línea vuelve al nivel de las semanas normales.',
          'Exclude the one-off spike period and notice the line goes back to the level of normal weeks.',
          'Exclua o período do pico único e observe que a linha volta ao nível das semanas normais.',
        ],
      ],
    },
    {
      t: 'sim',
      sim: 'uncertainty',
      intro: [
        'Compara dos productos que venden lo mismo, uno estable y uno difícil de anticipar, y mira cómo se ensancha el rango.',
        'Compare two products that sell the same, one steady and one hard to anticipate, and see how the range widens.',
        'Compare dois produtos que vendem o mesmo, um estável e outro difícil de antecipar, e veja como a faixa se alarga.',
      ],
      tries: [
        [
          'Aumenta la irregularidad de las ventas y mira cómo crece el rango.',
          'Increase how irregular the sales are and watch the range grow.',
          'Aumente a irregularidade das vendas e veja a faixa crescer.',
        ],
        [
          'Fíjate en cuánto colchón pide el producto con el rango más ancho para dar la misma seguridad.',
          'Notice how much cushion the product with the wider range needs to give the same safety.',
          'Observe quanto colchão o produto com a faixa mais larga pede para dar a mesma segurança.',
        ],
        [
          'Añade historia y comprueba que el rango se angosta y el colchón baja.',
          'Add history and check that the range narrows and the cushion goes down.',
          'Acrescente histórico e confirme que a faixa se estreita e o colchão diminui.',
        ],
      ],
    },
    {
      t: 'sim',
      sim: 'intermittent',
      intro: [
        'Prueba un producto que vende de vez en cuando. Con 40 % o más de los periodos en cero se considera intermitente.',
        'Try a product that sells only now and then. With 40% or more of periods at zero it counts as intermittent.',
        'Teste um produto que vende só de vez em quando. Com 40% ou mais dos períodos em zero ele é considerado intermitente.',
      ],
      tries: [
        [
          'Sube la cantidad de periodos en cero hasta pasar de 40 % y mira qué cambia en el tipo de producto.',
          'Raise the number of zero periods past 40% and see what changes in the product type.',
          'Aumente a quantidade de períodos em zero até passar de 40% e veja o que muda no tipo de produto.',
        ],
        [
          'Mira por qué un promedio de ventas diario engaña en estos productos: muchos días en cero y pocos días con venta.',
          'See why a daily sales average misleads on these products: many days at zero and few days with a sale.',
          'Veja por que uma média diária de vendas engana nesses produtos: muitos dias em zero e poucos dias com venda.',
        ],
        [
          'Compara el tamaño del pedido sugerido antes y después de que aparezca un compromiso de un cliente.',
          'Compare the size of the suggested order before and after a customer commitment appears.',
          'Compare o tamanho do pedido sugerido antes e depois de aparecer um compromisso de um cliente.',
        ],
      ],
    },
    {
      t: 'order',
      title: [
        'Hacer una prueba histórica',
        'Run a back-test',
        'Fazer um teste histórico',
      ],
      prompt: [
        'Pon los pasos en el orden correcto.',
        'Put the steps in the right order.',
        'Coloque os passos na ordem certa.',
      ],
      items: [
        [
          'Abrir Pronóstico vs. realidad y elegir la corrida',
          'Open Forecast vs. reality and choose the run',
          'Abrir Previsão vs. realidade e escolher a execução',
        ],
        [
          'Bajar hasta la sección de prueba histórica',
          'Scroll down to the back-test section',
          'Descer até a seção de teste histórico',
        ],
        [
          'Dejar los días a ocultar o escribir otro número entero',
          'Keep the days to hold out or type another whole number',
          'Manter os dias a ocultar ou digitar outro número inteiro',
        ],
        [
          'Pulsar Hacer la prueba',
          'Press Run the back-test',
          'Pressionar Fazer o teste',
        ],
        [
          'Seguir el avance en Historial',
          'Follow the progress in History',
          'Acompanhar o andamento no Histórico',
        ],
        [
          'Elegir la prueba en Corrida y leer el veredicto',
          'Pick the back-test in Run and read the verdict',
          'Escolher o teste em Execução e ler o veredito',
        ],
      ],
      why: [
        'Primero eliges qué medir, luego defines cuánto ocultar, lanzas la prueba y esperas a que termine. Solo entonces hay un veredicto que leer.',
        'First you choose what to measure, then define how much to hold out, start the test and wait for it to finish. Only then is there a verdict to read.',
        'Primeiro você escolhe o que medir, depois define quanto ocultar, inicia o teste e espera terminar. Só então há um veredito para ler.',
      ],
    },
    {
      t: 'match',
      title: [
        'Cada situación, su herramienta',
        'Each situation, its tool',
        'Cada situação, sua ferramenta',
      ],
      prompt: [
        'Une lo que sabes con la herramienta que lo corrige.',
        'Match what you know with the tool that handles it.',
        'Ligue o que você sabe à ferramenta que resolve.',
      ],
      pairs: [
        [
          ['Habrá una promoción de tres días', 'There will be a three-day promotion', 'Haverá uma promoção de três dias'],
          ['Ajuste a mano con fechas', 'Manual adjustment with dates', 'Ajuste manual com datas'],
        ],
        [
          ['Todo tu catálogo vende más en Semana Santa', 'Your whole catalog sells more at Easter', 'Todo o seu catálogo vende mais na Semana Santa'],
          ['Evento con multiplicador', 'Event with a multiplier', 'Evento com multiplicador'],
        ],
        [
          ['Un pedido único enorme no se va a repetir', 'A huge one-off order will not repeat', 'Um pedido único enorme não vai se repetir'],
          ['Excluir el periodo atípico', 'Exclude the outlier period', 'Excluir o período atípico'],
        ],
        [
          ['Un cliente anunció una compra futura', 'A customer announced a future purchase', 'Um cliente anunciou uma compra futura'],
          ['Demanda comprometida con probabilidad', 'Committed demand with a probability', 'Demanda comprometida com probabilidade'],
        ],
        [
          ['Lanzas un producto sin historia', 'You launch a product with no history', 'Você lança um produto sem histórico'],
          ['Pronóstico por analogía', 'Forecast by analogy', 'Previsão por analogia'],
        ],
      ],
      why: [
        'Lo que sabes del futuro va a ajuste, evento o compromiso. Lo que pasó y no volverá se excluye. Lo que no tiene pasado usa analogía.',
        'What you know about the future goes to adjustment, event or commitment. What happened and will not return is excluded. What has no past uses analogy.',
        'O que você sabe do futuro vai para ajuste, evento ou compromisso. O que aconteceu e não vai voltar é excluído. O que não tem passado usa analogia.',
      ],
    },
    {
      t: 'sort',
      title: [
        'Qué mueve tus compras y qué no',
        'What moves your purchases and what does not',
        'O que move suas compras e o que não move',
      ],
      prompt: [
        'Pon cada herramienta en su grupo.',
        'Put each tool in its group.',
        'Coloque cada ferramenta no seu grupo.',
      ],
      buckets: [
        ['Cambia la cantidad a pedir', 'Changes the quantity to order', 'Muda a quantidade a pedir'],
        ['No cambia la cantidad a pedir', 'Does not change the quantity to order', 'Não muda a quantidade a pedir'],
      ],
      items: [
        {
          text: ['Un ajuste al pronóstico', 'A forecast adjustment', 'Um ajuste à previsão'],
          bucket: 0,
          why: [
            'Se aplica encima de la cantidad sugerida, en proporción a los días que cubre.',
            'It is applied on top of the suggested quantity, in proportion to the days it covers.',
            'É aplicado sobre a quantidade sugerida, em proporção aos dias que cobre.',
          ],
        },
        {
          text: ['Un evento activo', 'An active event', 'Um evento ativo'],
          bucket: 0,
          why: [
            'Si cae dentro del tiempo de entrega, entra en la cantidad sugerida.',
            'If it falls inside the lead time, it enters the suggested quantity.',
            'Se cai dentro do prazo de entrega, entra na quantidade sugerida.',
          ],
        },
        {
          text: ['Un compromiso de cliente', 'A customer commitment', 'Um compromisso de cliente'],
          bucket: 0,
          why: [
            'Suma la cantidad por su probabilidad cuando la entrega cae en lo que el pedido cubre.',
            'It adds the quantity times its probability when the delivery falls in what the order covers.',
            'Soma a quantidade vezes sua probabilidade quando a entrega cai no que o pedido cobre.',
          ],
        },
        {
          text: ['Una versión del Plan de demanda', 'A Demand plan version', 'Uma versão do Plano de demanda'],
          bucket: 1,
          why: [
            'Es un registro y una medición. Aprobarla no cambia las compras.',
            'It is a record and a measurement. Approving it does not change purchases.',
            'É um registro e uma medição. Aprová-la não muda as compras.',
          ],
        },
        {
          text: ['Una simulación en Escenarios', 'A simulation in Scenarios', 'Uma simulação em Cenários'],
          bucket: 1,
          why: [
            'Solo compara el plan actual con el simulado y no toca inventario ni pedidos.',
            'It only compares the current plan with the simulated one and does not touch inventory or orders.',
            'Só compara o plano atual com o simulado e não toca em estoque nem pedidos.',
          ],
        },
        {
          text: ['Una prueba histórica', 'A back-test', 'Um teste histórico'],
          bucket: 1,
          why: [
            'Existe para medir. Queda marcada y la planificación la ignora siempre.',
            'It exists to measure. It is marked and planning always ignores it.',
            'Existe para medir. Fica marcada e o planejamento sempre a ignora.',
          ],
        },
      ],
    },
  ],
}
