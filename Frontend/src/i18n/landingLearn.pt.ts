import type { LearnCopy } from './landingLearn'

// Brazilian Portuguese "Aprende" copy (translated from es in landingLearn.ts).
export const pt: LearnCopy = {
  footerHead: 'Aprenda',
  hub: {
    label: 'Aprenda',
    title: 'A estatística por trás do StockAI, explicada sem fórmulas.',
    intro: 'Seis capítulos curtos para entender o que acontece entre o arquivo de vendas que você envia e a quantidade que o StockAI sugere comprar. Sem jargão, com exemplos inventados e simuladores que você pode mexer. Não é preciso saber matemática: se você cuida de estoque, já sabe o essencial.',
    metaTitle: 'Aprenda: a estatística da previsão de vendas, sem fórmulas',
    metaDesc: 'Guia para não técnicos: o que é uma série temporal, como se mede uma previsão, o que faz cada modelo, a demanda intermitente, a faixa da previsão e como ela vira uma compra.',
    howTitle: 'Como ler este guia',
    how: [
      'Os capítulos seguem a ordem: cada um usa uma ideia do anterior. Se você só tiver cinco minutos, leia o primeiro e o último.',
      'Os números dos exemplos e dos simuladores são inventados para ilustrar. Não são de um cliente nem um resultado medido.',
      'Cada regra contada aqui é a que o programa aplica de fato, com os mesmos limites. Se algo for uma simplificação, dizemos isso.',
    ],
    chaptersTitle: 'Os capítulos',
    chapterWord: 'Capítulo',
    minutesWord: 'min de leitura',
    honestyTitle: 'O que este guia não faz',
    honesty: [
      'Não promete uma porcentagem de acerto: depende dos seus dados, e o que importa é o que você vê na sua conta, produto por produto.',
      'Não substitui o seu critério. A previsão aprende com o passado; se você sabe algo que o passado não mostra (um cliente novo, uma promoção, um fornecedor que fecha), a última palavra é sua.',
    ],
  },
  ui: {
    takeawaysTitle: 'O que você leva',
    inAppTitle: 'Onde você vê isso no StockAI',
    prev: 'Capítulo anterior',
    next: 'Próximo capítulo',
    backToHub: 'Voltar ao índice',
    simBadge: 'Simulador',
    formulaLabel: 'A conta',
    ctaLead: 'A melhor forma de entender é ver com os seus próprios produtos.',
    ctaTrial: 'Testar sem se cadastrar',
    ctaMethod: 'Como é calculado, em resumo',
  },
  chapters: {
    // ── 1. Time series ─────────────────────────────────────────────────────
    series: {
      label: 'O que é uma série temporal',
      title: 'Suas vendas são uma série temporal: nível, tendência, sazonalidade e ruído.',
      intro: 'Antes de prever, é preciso olhar. Este capítulo explica como a venda de um produto se vê ao longo do tempo e em que partes ela pode ser decomposta.',
      metaTitle: 'O que é uma série temporal: nível, tendência, sazonalidade e ruído',
      metaDesc: 'Explicação simples de uma série temporal de vendas e das suas quatro partes, e como o StockAI classifica cada produto como estável, sazonal, intermitente ou volátil.',
      summary: 'As quatro partes do seu histórico de vendas, e como o StockAI classifica cada produto.',
      minutes: 5,
      sections: [
        {
          h: 'Uma linha por dia, em ordem',
          p: [
            'Uma série temporal é simplesmente uma lista de números ordenada por data: quanto você vendeu de um produto a cada dia, a cada semana ou a cada mês. Seu arquivo de vendas contém uma série por produto (e por depósito, se você vende de vários).',
            'O que a diferencia de uma tabela qualquer é que a ordem importa. O que você vendeu ontem diz algo sobre o que vai vender amanhã; o que vendeu no mesmo mês do ano passado, também. Toda previsão se apoia nisso.',
          ],
        },
        {
          h: 'As quatro partes',
          p: [
            'Quase qualquer histórico de vendas pode ser lido como a soma de quatro partes:',
          ],
          list: [
            '**Nível**: quanto você costuma vender. A altura da linha.',
            '**Tendência**: se esse nível sobe ou desce com o tempo.',
            '**Sazonalidade**: um padrão que se repete. Em vendas diárias, o mais comum é o semanal (com mais vendas na sexta e no sábado); em mensais, o anual (dezembro, volta às aulas).',
            '**Ruído**: o que sobra e ninguém consegue prever. Um cliente que antecipou a compra, um dia de chuva.',
          ],
        },
        {
          h: 'O que se pode aprender e o que não',
          p: [
            'Um modelo de previsão tenta aprender as três primeiras partes e projetá-las para frente. O ruído, por definição, não se aprende: só dá para medir quanto há, e isso serve para saber quanto confiar na previsão (o capítulo 5 trata disso).',
            'Mexa no simulador: com pouco ruído, a sazonalidade se vê a olho nu. Aumente o ruído e o mesmo padrão se perde entre os saltos. Isso é exatamente o que acontece com um modelo quando o produto é muito irregular.',
          ],
        },
        {
          h: 'Como o StockAI classifica cada produto',
          p: [
            'Antes de treinar, o StockAI olha a série de cada produto e atribui uma ou mais etiquetas conforme a forma como ele vende. As regras são simples e fixas:',
          ],
          list: [
            '**Curto**: tem menos de 20 pontos de histórico. Com tão pouco, não se treinam modelos complexos.',
            '**Intermitente**: 40% ou mais dos períodos têm venda zero (capítulo 4).',
            '**Volátil**: a variação é muito grande em relação à média (o coeficiente de variação chega a 1,5).',
            '**Sazonal**: o padrão semanal explica uma parte clara da variação (uma «força sazonal» maior que 0,3).',
            '**Estável**: nenhuma das anteriores.',
          ],
        },
        {
          h: 'Para que serve a etiqueta',
          p: [
            'A etiqueta decide quais modelos competem por aquele produto. Não faz sentido usar um modelo de sazonalidade com um produto que vende duas vezes por mês, nem um modelo para vendas esporádicas com um que vende todos os dias. O capítulo 3 conta qual modelo vai com qual etiqueta.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'A ideia, em uma linha', lines: ['venda = nível + tendência + sazonalidade + ruído'] },
      ],
      sim: { key: 'series', section: 2, after: 2 },
      takeaways: [
        'Seu histórico de cada produto é uma série temporal: a ordem das datas importa.',
        'Ela se lê como nível, tendência, sazonalidade e ruído. O modelo aprende as três primeiras; o ruído só se mede.',
        'O StockAI etiqueta cada produto (curto, intermitente, volátil, sazonal ou estável) antes de escolher os modelos.',
      ],
      inApp: 'Na tela de cada produto, o gráfico do histórico e a etiqueta do seu padrão de venda. Ao enviar um arquivo, a revisão prévia avisa sobre os produtos com pouco histórico.',
    },

    // ── 2. Measuring a forecast ────────────────────────────────────────────
    accuracy: {
      label: 'Como se mede uma previsão',
      title: 'Como saber se uma previsão é boa: esconde-se o final.',
      intro: 'Uma previsão não se julga por quão bem explica o passado, mas por quão bem adivinha o que não viu. Este capítulo conta como cada modelo é posto à prova e por que ficar sem produto pesa mais do que sobrar.',
      metaTitle: 'Como medir uma previsão de vendas: validação e erro',
      metaDesc: 'Como o StockAI põe à prova cada modelo com trechos escondidos do seu histórico, qual erro mede, por que faltar produto custa o triplo e o que são as previsões ingênuas.',
      summary: 'Validar com datas escondidas, medir o erro e por que faltar custa mais que sobrar.',
      minutes: 6,
      sections: [
        {
          h: 'A prova com as respostas cobertas',
          p: [
            'Se você pergunta a um modelo sobre datas que ele já viu, ele sempre parece bom: é como avaliar um aluno com as mesmas perguntas que ele estudou. O honesto é cobrir o final do histórico, pedir que ele preveja e comparar com o que de fato foi vendido.',
            'O StockAI não faz isso uma vez, e sim oito. Divide o seu histórico em oito pontos diferentes; em cada um, o modelo treina com tudo o que vem antes e prevê o que segue. Assim, um modelo não ganha por sorte em um único trecho.',
          ],
        },
        {
          h: 'O que é o erro',
          p: [
            'Em cada data coberta, o erro é a diferença entre o previsto e o vendido. Há várias formas de resumi-lo; o StockAI mostra duas que se entendem sem fórmulas:',
          ],
          list: [
            '**Erro médio em unidades**: em média, quantas unidades ele erra por período.',
            '**Erro percentual sobre o vendido** (WAPE): tudo o que errou, somado, dividido pelo total vendido. Um 20% quer dizer que, no total, o erro foi a quinta parte da venda.',
          ],
        },
        {
          h: 'Faltar não custa o mesmo que sobrar',
          p: [
            'Errar para cima e para baixo não dói igual. Se você prevê a mais, o estoque sobra por um tempo. Se prevê a menos, você perde a venda e, às vezes, o cliente.',
            'Por isso, o modelo vencedor não é escolhido só pelo erro, e sim por um custo no qual ficar abaixo pesa três vezes mais que passar. Entre dois modelos que erram do mesmo tamanho, ganha o que erra para o lado que menos custa para você.',
          ],
        },
        {
          h: 'As previsões ingênuas, como régua para medir',
          p: [
            'Junto aos modelos, calculam-se três previsões propositalmente simples: repetir o último valor, repetir a semana anterior e repetir a média de todo o histórico. Elas não competem para ser escolhidas: servem de régua.',
            'Se, em algum produto, uma dessas ingênuas erra menos que todos os modelos, o StockAI o marca. É um sinal útil: esse produto talvez não tenha um padrão para aprender, ou seu histórico não é representativo.',
          ],
        },
        {
          h: 'Empates',
          p: [
            'Quando dois modelos ficam a menos de 10% de diferença, considera-se que empataram. O empate é ganho por quem se comportou melhor no resto do seu catálogo naquela mesma execução, para que o vencedor não mude por uma diferença mínima.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'O custo com o qual se escolhe', lines: ['custo = unidades a mais × 1 + unidades a menos × 3', 'ganha o modelo com o menor custo nas datas escondidas'] },
        { kind: 'example', section: 2, after: 2, label: 'Exemplo (números inventados)', lines: ['Modelo A: passa 10 unidades e fica 10 abaixo → custo 10 + 30 = 40', 'Modelo B: passa 25 unidades e fica 2 abaixo → custo 25 + 6 = 31', 'Ganha o B, embora no total tenha errado 27 e o A, 20.'] },
      ],
      sim: null,
      takeaways: [
        'Um modelo é julgado com datas que não viu, em oito cortes diferentes.',
        'O StockAI mostra o erro em unidades e como porcentagem do vendido.',
        'O vencedor é o que menos custa: ficar abaixo pesa três vezes mais que passar.',
        'Se uma previsão ingênua vence todos os modelos, o produto fica marcado para você olhar.',
      ],
      inApp: 'Em Previsões, cada produto mostra o modelo vencedor e o erro medido nas datas escondidas. Em Precisão, você pode comparar o previsto com o que de fato foi vendido depois.',
    },

    // ── 3. The models ──────────────────────────────────────────────────────
    models: {
      label: 'Os modelos, explicados',
      title: 'O que cada modelo faz, sem fórmulas.',
      intro: 'O StockAI não usa um modelo: usa vários e deixa que compitam produto por produto. Este capítulo explica a ideia por trás de cada um e com que tipo de produto ele é usado.',
      metaTitle: 'Modelos de previsão explicados: ETS, ARIMA, Prophet, LightGBM e mais',
      metaDesc: 'Explicação sem fórmulas dos modelos de previsão do StockAI (ETS, ARIMA, SARIMAX, Prophet, LightGBM, XGBoost, LSTM, Croston e o modelo global) e qual deles compete com cada produto.',
      summary: 'A ideia por trás de cada modelo e por que competem diferentes conforme o produto.',
      minutes: 7,
      sections: [
        {
          h: 'Por que vários modelos',
          p: [
            'Nenhum modelo é o melhor para tudo. Um que entende sazonalidade é desnecessário para um produto que vende de forma regular; um que aprende com muitos dados se confunde com um produto novo. Em vez de escolher um às cegas, testam-se vários com a regra do capítulo 2 e fica o que menos custa em cada produto.',
          ],
        },
        {
          h: 'Os clássicos: olham só o passado do produto',
          p: [],
          list: [
            '**ETS (suavização exponencial)**: uma média que dá mais peso ao recente e vai «esquecendo» o antigo. Pode acompanhar uma tendência e uma sazonalidade. Simples e difícil de enganar.',
            '**ARIMA**: descreve cada valor como uma mistura dos anteriores e dos erros anteriores. Bom para séries que se movem com inércia.',
            '**SARIMAX**: ARIMA com sazonalidade.',
            '**Prophet**: separa a série em tendência, sazonalidades e dias especiais, e os soma. Pensado para vendas com sazonalidade marcada e feriados.',
          ],
        },
        {
          h: 'Os de aprendizado de máquina: aprendem regras dos dados',
          p: [],
          list: [
            '**LightGBM e XGBoost**: constroem centenas de árvores de decisão pequenas («se ontem se vendeu mais de 30 e é sexta, então…»), cada uma corrigindo os erros da anterior. Alimentam-se do que se vendeu 1, 7 e 14 dias antes, de médias das últimas 1, 2 e 4 semanas e do calendário: dia da semana, mês, feriados nacionais, Páscoa, Natal.',
            '**LSTM**: uma pequena rede neural que lê as últimas duas semanas de venda e aprende a forma da curva. Precisa de pelo menos 30 pontos de histórico.',
            '**Modelo global**: um único LightGBM treinado com todos os seus produtos ao mesmo tempo. Cada produto é escalado ao seu próprio tamanho, então aprende padrões compartilhados (o efeito da quinzena, por exemplo) e serve sobretudo a produtos com pouco histórico, que se apoiam no resto do catálogo.',
          ],
        },
        {
          h: 'Os de venda esporádica',
          p: [
            '**Croston** (com a correção SBA) e **TSB** são feitos para produtos que muitos dias não vendem nada. O capítulo 4 os explica com um simulador.',
          ],
        },
        {
          h: 'Qual modelo compete com qual produto',
          p: [
            'A etiqueta do capítulo 1 decide quem compete. Um produto pode ter várias etiquetas, e então competem os modelos de todas elas:',
          ],
          list: [
            '**Curto**: só previsões simples (repetir o último valor ou a última semana). Com tão pouco histórico, algo mais complexo inventaria padrões.',
            '**Intermitente**: Croston e ETS.',
            '**Sazonal**: Prophet, ETS, LightGBM, SARIMAX e LSTM.',
            '**Estável**: LightGBM, XGBoost, ARIMA, SARIMAX e LSTM.',
            '**Volátil**: LightGBM, XGBoost, Prophet, ARIMA, ETS e SARIMAX.',
          ],
        },
        {
          h: 'Você escolhe o cardápio',
          p: [
            'A classificação só reduz a lista de modelos que você ativou: nunca treina um que você não escolheu. Se para um produto não sobrar nenhum, competem todos os que você ativou. E o modelo global, se você o ativar, roda sempre.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 0, after: 1, label: 'A regra', lines: ['Não há um modelo favorito: em cada produto vence o que menos custa nas datas escondidas.'] },
      ],
      sim: null,
      takeaways: [
        'Os clássicos (ETS, ARIMA, Prophet) olham só o passado de cada produto.',
        'LightGBM, XGBoost e LSTM aprendem regras usando vendas recentes e o calendário.',
        'O modelo global aprende com todo o seu catálogo e ajuda os produtos com pouco histórico.',
        'A etiqueta de cada produto decide quais modelos competem, dentro dos que você ativou.',
      ],
      inApp: 'Ao configurar um treinamento, você escolhe quais modelos ativar. Nos resultados, cada produto mostra qual ganhou e o seu erro, e você pode ver a comparação entre os que competiram. De fábrica o aplicativo treina LightGBM, XGBoost, Prophet, Croston e o modelo global (e ETS no modo «Mais preciso»); ARIMA, SARIMAX, LSTM e TSB estão disponíveis só pela API.',
    },

    // ── 4. Intermittent demand ─────────────────────────────────────────────
    intermittent: {
      label: 'Demanda intermitente',
      title: 'Quando um produto quase nunca se vende: a demanda intermitente.',
      intro: 'Uma peça de reposição que sai três vezes por mês, um medicamento de nicho, um parafuso especial. Muitos dias em zero e, de repente, uma venda grande. Este capítulo explica por que a média engana e como se preveem esses produtos.',
      metaTitle: 'Demanda intermitente: como prever produtos de baixa rotação',
      metaDesc: 'O que é a demanda intermitente, por que a média simples falha e como funcionam os métodos Croston (SBA) e TSB que o StockAI usa para produtos que vendem de vez em quando.',
      summary: 'Produtos com muitos dias em zero: por que a média engana e como se preveem.',
      minutes: 5,
      sections: [
        {
          h: 'Muitos zeros',
          p: [
            'O StockAI chama de intermitente um produto quando 40% ou mais dos seus períodos têm venda zero. É mais comum do que parece: em um catálogo de ferragens ou autopeças, pode ser metade dos códigos.',
            'O problema é que a maioria dos modelos espera uma linha que sobe e desce, não uma fileira de zeros com saltos. Eles tentam seguir cada salto e acabam prevendo vendas em dias em que não haverá, ou zeros justo antes de um pedido grande.',
          ],
        },
        {
          h: 'A ideia de Croston: duas perguntas em vez de uma',
          p: [
            'Em vez de perguntar «quanto se vende por dia?», o método de Croston separa duas perguntas: quando há venda, quanto o cliente leva? E de quantos em quantos dias ela acontece?',
            'Cada resposta vai sendo atualizada com uma média que dá um pouco mais de peso ao recente (10% para o dado novo). A previsão é o quociente: tamanho típico dividido pelo intervalo típico, com uma pequena correção (a do SBA), porque o Croston original tende a passar do ponto.',
          ],
        },
        {
          h: 'A previsão é uma taxa, não um calendário',
          p: [
            'O resultado é uma linha reta: «em média, 0,4 unidades por dia». Ela não diz em que dia o cliente vai aparecer, porque isso não se pode saber. Para comprar, não é preciso: o que importa é quanto será vendido durante o prazo do fornecedor, e uma taxa responde bem a isso.',
            'Mexa no simulador. Com poucas vendas, a média simples se move a cada venda; o Croston se move bem menos, porque separa o tamanho do intervalo.',
          ],
        },
        {
          h: 'Quando um produto deixa de vender',
          p: [
            'O Croston tem um ponto fraco: se um produto deixa de vender, ele continua prevendo a mesma taxa, porque só se atualiza quando há venda. O **TSB** corrige isso: a cada período atualiza a probabilidade de haver venda, e se passarem semanas em zero a previsão vai caindo sozinha.',
            'Hoje, com um produto intermitente, competem automaticamente o Croston e o ETS. O TSB está disponível na lista de modelos: se você o ativar e na sua seleção não estiverem nem o Croston nem o ETS, ele compete junto com os outros modelos que você escolheu.',
          ],
        },
        {
          h: 'Um aviso honesto',
          p: [
            'Com demanda intermitente, o nível de serviço que você pede (capítulo 6) é menos confiável: as contas do colchão supõem vendas mais regulares. Por isso o StockAI marca esses produtos com um aviso, para que você os olhe com o seu próprio critério.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'A conta do Croston', lines: ['taxa por período = tamanho típico de uma venda ÷ períodos típicos entre vendas', 'com a correção SBA: × (1 − 0,05)'] },
        { kind: 'example', section: 2, after: 0, label: 'Exemplo (números inventados)', lines: ['Quando há venda, levam-se 6 unidades; ela acontece a cada 15 dias.', 'Taxa ≈ 6 ÷ 15 × 0,95 ≈ 0,38 por dia', 'Em um prazo de 20 dias: cerca de 7,6 unidades.'] },
      ],
      sim: { key: 'intermittent', section: 2, after: 2 },
      takeaways: [
        'Um produto é intermitente se 40% ou mais dos seus períodos têm venda zero.',
        'O Croston separa quanto o cliente leva de com que frequência ele aparece, e prevê uma taxa.',
        'O TSB, disponível como opção, reduz a previsão quando um produto deixa de vender.',
        'Nesses produtos o nível de serviço é menos confiável, e o StockAI avisa.',
      ],
      inApp: 'Os produtos intermitentes levam a sua etiqueta na previsão e um aviso no Estoque. Se um produto deixou de vender, confira também o seu sinal: provavelmente esteja em EXCESSO DE ESTOQUE.',
    },

    // ── 5. Uncertainty ─────────────────────────────────────────────────────
    uncertainty: {
      label: 'A faixa da previsão',
      title: 'Nenhuma previsão é um número: é uma faixa.',
      intro: 'A previsão do StockAI vem com uma faixa em volta. Este capítulo explica de onde ela sai, o que quer dizer e por que se alarga quanto mais longe você olha.',
      metaTitle: 'A faixa da previsão: incerteza explicada sem fórmulas',
      metaDesc: 'O que é a faixa em volta da previsão de vendas, como o StockAI a calcula a partir dos próprios erros passados e por que ela se alarga com a distância.',
      summary: 'De onde sai a faixa em volta da previsão e por que ela se alarga.',
      minutes: 5,
      sections: [
        {
          h: 'O número do meio e a faixa',
          p: [
            'A linha da previsão é o valor mais provável. Mas já vimos que sempre há ruído: a venda real quase nunca cai exatamente na linha. A faixa mostra entre quais valores é razoável que ela caia.',
            'No StockAI a faixa vai de 5% a 95%: se o passado se repetir, a venda real deve ficar dentro dela cerca de nove em cada dez vezes, e acima da borda de cima, mais ou menos uma em cada vinte.',
          ],
        },
        {
          h: 'Sai dos erros reais, não de uma fórmula',
          p: [
            'Há duas maneiras de desenhar essa faixa. Uma é supor que os erros seguem uma curva de sino e calcular. A outra, a que o StockAI usa, é olhar os erros que o modelo cometeu de fato nas datas escondidas (capítulo 2) e ver quão grandes foram.',
            'Se nesses testes 90% dos erros de uma semana ficaram entre −12 e +15 unidades, a faixa de uma semana é essa. Ela não supõe nada sobre a forma dos erros: se o seu produto erra mais para cima do que para baixo, a faixa mostra isso.',
          ],
        },
        {
          h: 'Por que ela se alarga',
          p: [
            'Prever amanhã é mais fácil do que prever daqui a um mês. Por isso os erros são medidos separadamente para cada distância: um, dois, três períodos à frente. E quase sempre os de mais longe são maiores, então a faixa se abre à medida que avança.',
            'Mexa no simulador: com um produto mais irregular, toda a faixa se alarga. Essa é a informação que um número só esconde.',
          ],
        },
        {
          h: 'Para que serve',
          p: [
            'A faixa não é um enfeite. É o que diz quanto confiar em cada produto. Duas previsões de 100 unidades não são iguais se uma tem faixa de 90 a 110 e a outra de 40 a 170. A segunda precisa de mais colchão, e o capítulo 6 conta como ele é calculado.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 1, after: 2, label: 'Uma limitação, dita de frente', lines: ['A faixa supõe que o futuro se parece com o passado. Se algo mudar (um cliente novo, um concorrente que fecha), a venda pode sair dela.'] },
      ],
      sim: { key: 'uncertainty', section: 2, after: 2 },
      takeaways: [
        'A previsão é um valor mais provável e uma faixa de 5% a 95% em volta.',
        'A faixa sai dos erros reais do modelo nas datas escondidas, não de uma curva presumida.',
        'Ela se alarga quanto mais longe se prevê.',
        'Uma faixa larga significa mais incerteza e, portanto, mais colchão.',
      ],
      inApp: 'No gráfico de cada produto em Previsões, a área sombreada em volta da linha é essa faixa.',
    },

    // ── 6. From forecast to purchase ───────────────────────────────────────
    buying: {
      label: 'Da previsão à compra',
      title: 'Da previsão à compra: colchão, ponto de pedido e prazo.',
      intro: 'Uma previsão não diz a ninguém o que comprar. Este capítulo conta como o StockAI converte a venda esperada, a sua incerteza e o prazo do seu fornecedor em um sinal e em uma quantidade.',
      metaTitle: 'Da previsão à compra: estoque de segurança e ponto de pedido',
      metaDesc: 'Como o StockAI converte a previsão em compra: nível de serviço, estoque de segurança com a variabilidade da venda e do fornecedor, ponto de pedido, prazo aprendido e o sinal PEDIR JÁ.',
      summary: 'Nível de serviço, colchão, ponto de pedido e o prazo que se aprende das suas recepções.',
      minutes: 7,
      sections: [
        {
          h: 'A pergunta real',
          p: [
            'Para decidir se compra hoje, a pergunta não é quanto vou vender amanhã, e sim: o que eu tenho me basta até chegar o que pedir hoje? Isso depende de três coisas: a venda esperada, quanto ela pode variar e quanto demora o fornecedor.',
          ],
        },
        {
          h: 'O nível de serviço',
          p: [
            'Ninguém consegue garantir nunca ficar sem produto: custaria ter depósitos cheios. O que se pode escolher é com que frequência você aceita o risco. O nível de serviço é essa escolha: 95% significa que o colchão cobre a variação em 95 de cada 100 ciclos de compra.',
            'O StockAI usa 95% por padrão, e você pode mudar por produto, fornecedor ou categoria. Subir de 95% para 99% não custa 4% a mais: o colchão cresce bem mais, porque cobrir os casos raros é caro. O simulador mostra isso.',
          ],
        },
        {
          h: 'O colchão (estoque de segurança)',
          p: [
            'O colchão cobre duas surpresas ao mesmo tempo: que se venda mais do que o esperado enquanto você aguarda, e que o fornecedor demore mais do que o prometido. As duas se combinam como os lados de um triângulo, não se somam: é raro que aconteçam as duas ao mesmo tempo.',
            'Quando o StockAI já mediu os erros da sua previsão nas datas escondidas, usa esses erros reais na distância do seu prazo, em vez da fórmula da curva de sino. É a mesma ideia do capítulo 5, aplicada à compra.',
          ],
        },
        {
          h: 'O ponto de pedido e o sinal',
          p: [
            'O ponto de pedido é o que se vai vender durante o prazo e até que o pedido seguinte possa chegar, mais o colchão. Quando o seu estoque (mais o que está a caminho) cai abaixo disso, é hora de pedir.',
            'O sinal traduz isso em dias de cobertura: **PEDIR JÁ** se o que você tem não basta nem para metade do prazo; **PEDIR EM BREVE** se você já cruzou o ponto de pedido; **OK** se está tudo bem; **EXCESSO DE ESTOQUE** se você tem mais do que precisa por um bom tempo. Os limites podem ser ajustados.',
          ],
        },
        {
          h: 'O prazo que se aprende',
          p: [
            'No início, o StockAI usa o prazo que você digita para cada fornecedor (ou 15 dias, se não houver nenhum). Cada vez que você registra uma recepção, ele guarda quantos dias realmente levou. A partir da terceira recepção usa a média real, que dá mais peso às entregas recentes (a cada três recepções para trás, o peso cai pela metade), de modo que um fornecedor que passou a demorar mais é notado logo; e a variação entre as entregas alimenta a parte do colchão que cobre o fornecedor.',
          ],
        },
        {
          h: 'A quantidade sugerida',
          p: [
            'Se o sinal for PEDIR JÁ ou PEDIR EM BREVE, a quantidade é o que se vai vender durante o prazo e até o pedido seguinte, mais o colchão, menos o que você tem e o que já está a caminho. Se o fornecedor tiver um pedido mínimo, a quantidade nunca fica abaixo dele, e se o produto vem em caixas, sobe para caixas inteiras. Em qualquer outro sinal, a sugestão é zero.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'A conta do colchão', lines: ['parte da venda = z × variação diária × √(prazo + frequência de pedido)', 'parte do fornecedor = z × venda diária × variação do prazo', 'colchão = √(parte da venda² + parte do fornecedor²)', 'z sai do nível de serviço: 90% → 1,28 · 95% → 1,64 · 99% → 2,33'] },
        { kind: 'formula', section: 3, after: 0, label: 'O ponto de pedido', lines: ['ponto de pedido = venda diária × (prazo + frequência de pedido) + colchão', 'frequência de pedido = de quanto em quanto tempo você pede a esse fornecedor; se não souber, o StockAI supõe 7 dias'] },
        { kind: 'example', section: 3, after: 1, label: 'Exemplo (números inventados)', lines: ['Você vende 10 por dia, o fornecedor demora 12 dias, você pede a ele a cada 7 e o colchão dá 25.', 'Ponto de pedido = 10 × (12 + 7) + 25 = 215 unidades.', 'Com 250 no depósito você está bem; com 200, é hora de pedir.'] },
      ],
      sim: { key: 'buying', section: 1, after: 2 },
      takeaways: [
        'O nível de serviço é quanto risco você aceita; 95% por padrão.',
        'O colchão combina a variação da venda e a do fornecedor, e cresce rápido perto de 100%.',
        'Ponto de pedido = venda durante o prazo e o pedido seguinte + colchão.',
        'O prazo de cada fornecedor se aprende das suas recepções a partir da terceira.',
      ],
      inApp: 'Em Estoque, cada produto mostra o seu sinal, o seu ponto de pedido, o seu colchão e de onde veio o prazo (o seu ou o aprendido). A quantidade sugerida chega pronta ao carrinho de Compras.',
    },
  },

  sims: {
    series: {
      title: 'Monte uma série de vendas',
      lead: 'Oito semanas de venda diária inventada. Mexa nos botões e veja como a linha muda e como o StockAI a classificaria.',
      chartLabel: 'Vendas diárias simuladas durante oito semanas',
      note: 'Simulação com números inventados. A etiqueta usa as mesmas regras do StockAI (força sazonal maior que 0,3, variação de 1,5), aplicadas a esta série.',
      labels: {
        level: 'Venda típica por dia', trend: 'Tendência por semana', season: 'Peso do fim de semana', noise: 'Ruído',
        sales: 'Venda do dia', signal: 'O que se pode aprender', strength: 'Força sazonal', cv: 'Variação (CV)',
        label: 'O StockAI a classificaria', seasonal: 'Sazonal', volatile: 'Volátil', stable: 'Estável', units: 'un.',
      },
    },
    intermittent: {
      title: 'Um produto que quase não se vende',
      lead: 'Sessenta dias de um produto esporádico. Compare a média simples com a taxa de Croston.',
      chartLabel: 'Vendas diárias esporádicas e duas estimativas da taxa de venda',
      note: 'Simulação com números inventados. Croston com a correção SBA e o mesmo peso que o StockAI usa (10% para o dado novo).',
      labels: {
        prob: 'Probabilidade de venda em um dia', size: 'Unidades por venda', sales: 'Venda do dia',
        avg: 'Média móvel de 14 dias', croston: 'Taxa de Croston', zeros: 'Dias em zero',
        intermittent: 'Intermitente (≥ 40% em zero)', yes: 'Sim', no: 'Não', lead: 'Venda esperada em 15 dias',
        resample: 'Outra amostra',
      },
    },
    uncertainty: {
      title: 'A faixa se monta com os erros',
      lead: 'Um histórico inventado de oito semanas e uma previsão de duas. A faixa sai de testar a previsão no passado e medir quanto ela errou a cada distância.',
      chartLabel: 'Histórico, previsão e faixa de 5% a 95%',
      note: 'Simulação com números inventados. Aqui o «modelo» é uma média simples, para o exemplo ficar claro; o StockAI faz o mesmo com o modelo vencedor de cada produto.',
      labels: {
        noise: 'Irregularidade do produto', history: 'Venda real', forecast: 'Previsão', band: 'Faixa 5%–95%',
        width1: 'Largura em 1 dia', width14: 'Largura em 14 dias', units: 'un.',
      },
    },
    buying: {
      title: 'Calcule um colchão',
      lead: 'Mexa no nível de serviço e na variação, e veja como mudam o colchão e o ponto de pedido.',
      chartLabel: 'Estoque caindo dia a dia, com o ponto de pedido e o colchão marcados',
      note: 'Simulação com números inventados e a mesma fórmula que o StockAI usa quando ainda não mediu os erros da sua previsão. Supõe que você pede ao fornecedor a cada 7 dias, que é o que o StockAI supõe se você não disser o contrário.',
      labels: {
        demand: 'Venda média por dia', sd: 'Variação diária da venda', lead: 'Prazo do fornecedor (dias)',
        leadSd: 'Variação do prazo (dias)', service: 'Nível de serviço', stock: 'Estoque',
        rop: 'Ponto de pedido', ss: 'Colchão', z: 'z', units: 'un.', days: 'dias',
      },
    },
  },
}
