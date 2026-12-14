import type { GuidesCopy } from './landingGuides'

// Brazilian Portuguese guides (translated from es).
export const pt: GuidesCopy = {
  footerHead: 'Guias',
  nextTitle: 'Outros guias',
  productTitle: 'E para ver o produto',
  productLinks: ['Como funciona o StockAI', 'Preço e código-fonte', 'Como cada número é calculado'],
  ctaTrial: 'Testar sem se cadastrar',
  ctaSignup: 'Criar conta',
  items: {
    // ── (e) Brand page ───────────────────────────────────────────────────────
    about: {
      label: 'O que é o StockAI',
      title: 'O que é o StockAI (Stock AI): previsão de vendas com IA, produto por produto.',
      intro: 'StockAI, às vezes escrito «Stock AI», é um aplicativo web de previsão de vendas para distribuidores, atacadistas, lojas e fabricantes. Ele prevê quanto você vai vender de cada produto com o seu próprio histórico e, com essa previsão, diz quais produtos estão prestes a acabar, quanto pedir e de qual fornecedor. Aqui está, em palavras simples, o que ele é, para quem é e o que não é.',
      metaTitle: 'O que é o StockAI (Stock AI): previsão de vendas com IA',
      metaDesc: 'StockAI, ou Stock AI, prevê a venda de cada produto com modelos de IA que competem sobre o seu histórico e, a partir disso, diz o que pedir. O que é, para quem é e o que não faz.',
      sections: [
        {
          h: 'StockAI em uma frase',
          p: [
            'StockAI é um software de previsão de vendas: ele prevê a venda de cada produto a partir do seu histórico e, com essa previsão, o seu estoque e o prazo de entrega de cada fornecedor, entrega todas as manhãs uma lista de decisões: quais produtos pedir já, quais pedir em breve, quais estão bem e de quais você tem sobra.',
            'Escreve-se StockAI, tudo junto, e muita gente pesquisa como «stock ai» ou «stockai». É o mesmo produto. O nome junta duas ideias: stock, o seu estoque, e AI, a inteligência artificial que prevê a demanda de cada produto.',
          ],
        },
        {
          h: 'O que faz, passo a passo',
          p: ['O percurso completo está em [como funciona o StockAI](/como-funciona); este é o resumo:'],
          list: [
            'Você envia as suas vendas em CSV ou Excel, ou conecta um banco de dados Postgres ou MySQL. Antes de treinar qualquer coisa, a ferramenta revisa o arquivo e avisa sobre datas que faltam ou históricos curtos demais.',
            'Para cada produto, até seis modelos de previsão competem sobre o seu próprio histórico, e fica o que erra menos. O detalhe está em [como é calculado](/como-se-calcula).',
            'A previsão é cruzada com o seu estoque, com o que está a caminho e com o prazo do fornecedor. Daí saem o ponto de pedido, o semáforo (PEDIR JÁ, PEDIR EM BREVE, OK ou EXCESSO DE ESTOQUE) e a quantidade sugerida.',
            'Você gera o pedido de compra, revisa, ajusta e envia você mesmo. Quando a mercadoria chega, registra o recebimento, e o StockAI vai aprendendo quanto tempo cada fornecedor realmente leva.',
          ],
        },
        {
          h: 'Para quem é',
          p: [
            'Para quem compra mercadoria de fornecedores com prazo de entrega: distribuidores, atacadistas, lojas, lojas de ferragens, farmácias, casas de peças de reposição e fabricantes. Encaixa sobretudo quando há centenas ou milhares de produtos, a equipe é pequena e as compras hoje são decididas em uma planilha de Excel ou na memória do comprador. Há páginas por setor em [setores](/industrias).',
            'O StockAI é vendido apenas como código-fonte, com pagamento único, para instalar na sua própria infraestrutura. O detalhe está em [preço](/precios).',
          ],
        },
        {
          h: 'O que não é',
          p: ['Melhor dizer logo de cara, antes de você enviar o primeiro arquivo:'],
          list: [
            'Não é um sistema de faturamento, de contabilidade nem um ponto de venda. Você continua faturando onde sempre faturou; o StockAI lê esse histórico.',
            'Não compra sozinho. Sugere o quê, quanto e de quem; o pedido você revisa e envia.',
            'Não faz rastreabilidade por lote nem por data de validade de cada unidade.',
            'Não inventa previsões sem histórico: um produto com menos de 20 períodos fica marcado SEM DADOS em vez de receber um número fabricado.',
            'Não publica índices de acerto de marketing: o erro que você vê é o dos seus próprios dados.',
          ],
        },
        {
          h: 'Como começar',
          p: [
            'O jeito mais rápido é testar: você pode abrir uma conta de teste na hora, sem se cadastrar, ou criar uma conta e enviar o seu arquivo. Se você já tem vendas históricas, a primeira lista do que pedir pode estar pronta em menos de uma hora.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 0, after: 2, label: 'Em resumo', lines: ['Entram as suas vendas; sai uma previsão por produto e, com o seu estoque, uma lista do que pedir, quanto e de qual fornecedor. O pedido você revisa e envia.'] },
      ],
      faqTitle: 'Perguntas sobre o StockAI',
      faq: [
        { q: 'O que é o StockAI?', a: 'É um software web de previsão de vendas para distribuidores, atacadistas, lojas e fabricantes. Ele prevê quanto você vai vender de cada produto e, com isso e o seu estoque, diz o que pedir, quanto e de qual fornecedor.' },
        { q: '«Stock AI» e «StockAI» são a mesma coisa?', a: 'Sim. O nome correto é StockAI, tudo junto; «stock ai» com espaço é como muita gente digita na hora de pesquisar.' },
        { q: 'O StockAI substitui o meu ERP?', a: 'Não, ele complementa. O seu ERP registra o que aconteceu (vendas, estoque, compras); o StockAI lê esse histórico e diz o que comprar. Você continua faturando e contabilizando onde sempre fez.' },
        { q: 'Quanto custa?', a: 'O StockAI é vendido apenas como código-fonte: $14.999 USD, em pagamento único, para instalar na sua própria infraestrutura. Fale conosco para comprar.' },
      ],
      ctaLead: 'Teste o StockAI com os seus próprios dados e veja a sua primeira lista de compras, com o motor completo.',
      next: ['distributors', 'reorderPoint', 'forecast'],
    },

    // ── (a) Sales forecasting for distributors (URL keeps the old query) ────
    distributors: {
      label: 'Previsão de vendas para distribuidores',
      title: 'Previsão de vendas para distribuidores: o que precisa resolver e como escolher.',
      intro: 'Um distribuidor não compra para consumir: compra para revender, com fornecedores que levam semanas e milhares de códigos para vigiar. Um software de estoque diz quanto há; o que decide a compra é quanto você vai vender. Estas são as perguntas que a sua ferramenta precisa responder todas as manhãs, e como o StockAI as responde.',
      metaTitle: 'Previsão de vendas para distribuidores | StockAI',
      metaDesc: 'O que decide a compra de um distribuidor é quanto ele vai vender: uma previsão de venda por produto e, a partir dela, o que pedir, quanto e de quem. O que exigir e como escolher.',
      sections: [
        {
          h: 'O problema real de um distribuidor',
          p: [
            'Controlar o estoque não é o difícil: quase qualquer sistema diz quantas unidades existem. O difícil é decidir a compra: quanto pedir de cada produto, quando e de qual fornecedor, sabendo que o pedido leva tempo e que a demanda muda. Pedir de menos deixa a prateleira vazia e a venda se perde; pedir de mais deixa dinheiro parado e produto envelhecendo.',
            'Por isso o estoque de um distribuidor se ganha ou se perde na compra, não na contagem. Um bom software não é o que guarda mais dados, mas o que transforma as suas vendas e o seu estoque em decisões que um comprador possa revisar e aprovar em minutos.',
          ],
        },
        {
          h: 'O que uma ferramenta de previsão e compras para distribuidores deveria fazer',
          p: [],
          list: [
            'Prever a demanda de cada produto com o seu próprio histórico, não com uma média geral. Um produto estável e outro que vende aos saltos precisam de modelos diferentes; veja [previsão de demanda para compras](/pronostico-de-demanda-para-compras).',
            'Usar o prazo real de cada fornecedor, não o que está escrito na ficha. O StockAI aprende isso com os seus recebimentos: a partir do terceiro, o cálculo usa a média real.',
            'Calcular um ponto de pedido por produto e avisar quando ele é cruzado, em vez de esperar que alguém perceba. A explicação está em [como calcular o ponto de pedido](/como-calcular-el-punto-de-reorden).',
            'Dimensionar um colchão de segurança conforme a variação da venda e o atraso do fornecedor; veja [estoque de segurança](/stock-de-seguridad).',
            'Marcar o excesso de estoque, que é o outro custo de comprar no achismo, e mostrar quanto dinheiro está parado no que não gira.',
            'Fechar o ciclo: pedidos de compra, recebimentos parciais ou totais e acompanhamento do que está a caminho, para não pedir duas vezes a mesma coisa.',
            'Gerenciar várias unidades de depósito e sugerir uma transferência antes de comprar quando uma tem sobra do que outra precisa.',
          ],
        },
        {
          h: 'Como o StockAI resolve isso',
          p: [
            'Todas as manhãs você vê uma lista ordenada por urgência, com quatro situações: PEDIR JÁ (cobertura menor que meio prazo de entrega), PEDIR EM BREVE (no ponto de pedido ou abaixo), OK e EXCESSO DE ESTOQUE. Não é uma caixa-preta: a regra que decide a cor é publicada e você pode conferi-la à mão; está em [como funciona](/como-funciona) e [como é calculado](/como-se-calcula).',
            'A quantidade sugerida desconta o que já está a caminho, de um fornecedor ou de uma transferência entre depósitos, e respeita o pedido mínimo. O pedido você ajusta e envia, por e-mail ou por WhatsApp. Há páginas com exemplos por setor, como [consumo de massa, ferragens, farmácia, autopeças e varejo](/industrias).',
          ],
        },
        {
          h: 'Como avaliar qualquer opção, inclusive esta',
          p: ['Antes de escolher, peça a qualquer fornecedor de software que mostre isto com os seus dados, não com os de uma demonstração:'],
          list: [
            'Se o prazo de cada fornecedor entra no cálculo e se corrige sozinho com as entregas reais.',
            'Se o erro da previsão aparece por produto e em datas que o modelo não viu.',
            'O que faz com produtos de pouco histórico: um bom sistema os marca em vez de inventar um número.',
            'Se explica de onde vem cada quantidade sugerida.',
            'Se você pode levar os seus dados e apagá-los quando quiser.',
          ],
        },
        {
          h: 'O que o StockAI não faz',
          p: [
            'Não fatura, não faz contabilidade nem é um ponto de venda, e não compra por você. Se a sua necessidade principal for alguma dessas, você precisa de outra ferramenta; o StockAI trabalha ao lado do seu ERP, não no lugar dele. Se hoje você leva tudo em Excel, a comparação honesta está em [StockAI vs. Excel](/stockai-vs-excel).',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 0, after: 2, label: 'Em resumo', lines: ['O estoque de um distribuidor se ganha ou se perde na compra, não na contagem: quanto pedir de cada produto, quando e de qual fornecedor.'] },
      ],
      faqTitle: 'Perguntas frequentes sobre previsão de vendas para distribuidores',
      faq: [
        { q: 'Qual é a diferença entre controlar o estoque e planejar as compras?', a: 'Controlar é saber quanto há; planejar é decidir quanto, quando e de quem pedir. O StockAI se concentra no segundo: pega o estoque que você já registra no seu sistema e o cruza com a previsão e o prazo do fornecedor.' },
        { q: 'Preciso de um analista de dados para usar?', a: 'Não. Você envia as suas vendas e vê a lista do que pedir; não há modelos para configurar nem código.' },
        { q: 'Funciona se eu tiver várias unidades de depósito?', a: 'Sim. Você pode definir rotas entre depósitos com os seus dias de trânsito, e o StockAI sugere uma transferência antes de comprar quando um depósito tem sobra do que outro precisa.' },
        { q: 'Quais dados preciso para começar?', a: 'Um arquivo de vendas com data, produto e quantidade vendida, em CSV ou Excel, com pelo menos 20 períodos de histórico por produto. O estoque atual e o prazo de cada fornecedor completam o cálculo.' },
      ],
      ctaLead: 'Envie o seu histórico e veja a sua primeira lista de compras, com o motor completo.',
      next: ['reorderPoint', 'safetyStock', 'about'],
    },

    // ── (b) Reorder point ────────────────────────────────────────────────────
    reorderPoint: {
      label: 'Como calcular o ponto de pedido',
      title: 'Como calcular o ponto de pedido, com um exemplo passo a passo.',
      intro: 'O ponto de pedido é o nível de estoque em que convém fazer o pedido. Se você o calcula bem, o pedido chega justo antes de o produto acabar. Este guia explica a fórmula, um exemplo com números e como o StockAI a aplica.',
      metaTitle: 'Como calcular o ponto de pedido: fórmula e exemplo',
      metaDesc: 'O que é o ponto de pedido, a fórmula (demanda durante o prazo mais estoque de segurança), um exemplo com números e como o StockAI o calcula para cada produto.',
      sections: [
        {
          h: 'O que é o ponto de pedido',
          p: [
            'É a quantidade de estoque com a qual você faz um pedido novo. Enquanto o fornecedor demora para entregar, você continua vendendo; por isso o ponto de pedido precisa cobrir o que você vai vender durante essa espera e, além disso, um colchão caso a venda suba ou o fornecedor atrase.',
          ],
        },
        {
          h: 'A fórmula',
          p: [
            'A demanda durante o prazo é a venda diária média multiplicada pelos dias que o fornecedor leva. O estoque de segurança é o colchão; como ele é calculado tem o seu próprio guia: [estoque de segurança](/stock-de-seguridad).',
          ],
        },
        {
          h: 'Um exemplo com números',
          p: [
            'Os números deste exemplo são inventados, para ilustrar a regra. Um produto vende em média 20 unidades por dia. O fornecedor leva 9 dias para entregar. O colchão de segurança calculado é de 30 unidades. Hoje há 150 unidades e nada a caminho.',
            'A cobertura de hoje já está abaixo do ponto de pedido, então é hora de pedir. A quantidade sugerida é o que falta para cobrir o prazo com o colchão.',
          ],
        },
        {
          h: 'Como o StockAI aplica',
          p: [
            'O StockAI calcula o ponto de pedido de cada produto com a demanda que ele prevê, não com a média histórica simples, e com o prazo real do fornecedor: o que você digita na ficha no início e, a partir do terceiro recebimento registrado, a média do que de fato levou. Se você pede em intervalos fixos (por exemplo, um pedido semanal), esse intervalo também é somado ao prazo que precisa ser coberto: o que você declara, o que o app aprende dos seus pedidos ou 7 dias se não houver nenhum. O exemplo acima o deixa em zero para a conta à mão ser simples; com 7 dias o ponto de pedido seria 20 × 16 + 30 = 350.',
            'O semáforo usa esse ponto como fronteira. No exemplo acima, 7,5 dias de cobertura são mais que a metade do prazo (4,5 dias), então não é PEDIR JÁ, mas está abaixo de 10,5 dias: é PEDIR EM BREVE. PEDIR JÁ aparece quando a cobertura cai abaixo de meio prazo de entrega. No outro extremo, EXCESSO DE ESTOQUE começa a partir do maior valor entre três prazos de cobertura e duas vezes o ponto de pedido. Esses limites são os de fábrica e podem ser configurados por empresa, fornecedor ou categoria. Tudo está em [como é calculado](/como-se-calcula).',
          ],
        },
        {
          h: 'Erros comuns ao calcular',
          p: [],
          list: [
            'Usar o prazo que o fornecedor promete em vez do que ele realmente cumpre. Se leva 12 dias e diz 7, você fica sem produto antes de o pedido chegar.',
            'Usar a média de vendas do ano inteiro em um produto sazonal: na alta temporada o ponto de pedido fica curto.',
            'Esquecer o colchão: sem estoque de segurança, qualquer semana um pouco melhor que o normal deixa você sem produto.',
            'Ignorar o que já está a caminho e pedir duas vezes a mesma coisa.',
            'Usar uma única regra para todo o catálogo: cada produto tem a sua própria variabilidade.',
          ],
        },
        {
          h: 'Fazer à mão ou deixar o sistema fazer',
          p: [
            'Para dez produtos estáveis, uma planilha basta. Com centenas ou milhares de códigos, um prazo diferente por fornecedor e uma demanda que muda, recalcular tudo toda semana deixa de ser realista. Para esse caso existe o StockAI, e você pode comparar as duas abordagens em [StockAI vs. Excel](/stockai-vs-excel).',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 0, label: 'Fórmula', lines: ['Ponto de pedido = demanda durante o prazo de entrega + estoque de segurança'] },
        { kind: 'example', section: 2, after: 1, label: 'Exemplo resolvido', lines: ['Demanda durante o prazo: 20 × 9 = 180 unidades', 'Ponto de pedido: 180 + 30 = 210 unidades', 'Em dias de cobertura: 210 ÷ 20 = 10,5 dias', 'Cobertura de hoje: 150 ÷ 20 = 7,5 dias', 'Quantidade sugerida: 180 + 30 − 150 − 0 a caminho = 60 unidades'] },
      ],
      faqTitle: 'Perguntas frequentes sobre o ponto de pedido',
      faq: [
        { q: 'Qual é a fórmula do ponto de pedido?', a: 'Demanda durante o prazo de entrega mais estoque de segurança. A demanda durante o prazo é a venda diária média multiplicada pelos dias que o fornecedor leva.' },
        { q: 'O ponto de pedido é o mesmo que estoque mínimo?', a: 'Não necessariamente. O estoque mínimo costuma ser um número fixo que alguém decidiu; o ponto de pedido é calculado com a venda, o prazo e a variabilidade de cada produto, e muda quando essas coisas mudam.' },
        { q: 'Com que frequência é preciso recalcular?', a: 'Sempre que mudar a demanda ou o prazo do fornecedor. No StockAI ele é recalculado quando você carrega vendas novas, ou com um recálculo programado.' },
        { q: 'O que o StockAI faz quando o ponto de pedido é cruzado?', a: 'O produto passa para PEDIR EM BREVE (ou para PEDIR JÁ, se a cobertura for menor que meio prazo de entrega) e aparece com uma quantidade sugerida que desconta o que já está a caminho.' },
      ],
      ctaLead: 'Deixe o StockAI calcular o ponto de pedido de cada produto com o seu histórico.',
      next: ['safetyStock', 'forecast', 'distributors'],
    },

    // ── (c) Safety stock ─────────────────────────────────────────────────────
    safetyStock: {
      label: 'Estoque de segurança',
      title: 'Estoque de segurança: o que é e como se calcula.',
      intro: 'O estoque de segurança é o colchão de unidades que protege você quando a venda sobe mais do que o esperado ou o fornecedor atrasa. Sem ele, o ponto de pedido só funciona numa semana perfeita. Aqui estão a fórmula, um exemplo com números e como o StockAI decide o seu tamanho.',
      metaTitle: 'Estoque de segurança: o que é, fórmula e como calcular',
      metaDesc: 'O que é o estoque de segurança, a fórmula com nível de serviço, um exemplo com números, e como a variabilidade da venda e o atraso do fornecedor influenciam.',
      sections: [
        {
          h: 'O que é o estoque de segurança',
          p: [
            'É o estoque extra que você mantém acima do que espera vender durante o prazo de entrega. Ele existe porque tanto a demanda quanto o fornecedor são incertos: você pode vender mais do que o previsto, ou o pedido pode chegar atrasado. Ele equivale à metade do ponto de pedido: veja [como calcular o ponto de pedido](/como-calcular-el-punto-de-reorden).',
          ],
        },
        {
          h: 'A fórmula',
          p: [
            'Aqui z depende do nível de serviço que você quer e σ mede a incerteza durante o prazo de entrega. Com demanda variável e prazo fixo, só conta a variação da venda; se o fornecedor também for irregular, soma-se uma segunda fonte de incerteza e as duas se combinam em quadratura.',
            'O nível de serviço é a probabilidade de não ficar sem produto durante um ciclo de reposição. Valores usuais de z: 1,28 para 90%, 1,645 para 95%, 2,05 para 98% e 2,33 para 99%. O StockAI parte de 95%.',
          ],
        },
        {
          h: 'Um exemplo com números',
          p: [
            'Os números são inventados, para ilustrar a regra. Um produto vende 20 unidades por dia com desvio de 6 unidades por dia, e o fornecedor leva 9 dias. Com 95% de nível de serviço:',
            'Agora suponha que o fornecedor seja irregular: o prazo dele varia uns 2 dias. O atraso do fornecedor pesou mais que a variação da venda, e essa é a razão de medi-lo em vez de supor que ele sempre cumpre.',
          ],
        },
        {
          h: 'Como o StockAI decide',
          p: [
            'O StockAI calcula o colchão por produto, com a variabilidade da venda dele, e soma a irregularidade do fornecedor a partir das entregas que você registra. O nível de serviço parte de 95% e você pode mudá-lo para toda a empresa, por fornecedor, por categoria ou por produto: um produto crítico pode ter 98% e um secundário, 90%. O cálculo completo está descrito em [como é calculado](/como-se-calcula).',
            'Um aviso honesto: em produtos de venda intermitente (muitos períodos em zero e, de repente, uma venda grande), uma fórmula baseada na distribuição normal não mantém com precisão o nível de serviço nominal. O StockAI não exibe uma porcentagem que não se cumpre: marca essas linhas com um aviso de demanda intermitente.',
          ],
        },
        {
          h: 'O que move o tamanho do colchão',
          p: [],
          list: [
            'Mais variabilidade na venda, mais colchão.',
            'Um prazo mais longo, mais colchão, embora ele cresça com a raiz do prazo e não em linha reta.',
            'Um fornecedor irregular, mais colchão, e ele pode pesar mais que a própria demanda.',
            'Um nível de serviço mais alto, mais colchão e mais dinheiro imobilizado: cada ponto extra custa mais que o anterior.',
          ],
        },
        {
          h: 'O custo de exagerar e o de ficar curto',
          p: [
            'Um colchão enorme parece seguro, mas é dinheiro parado e produto envelhecendo. Um insuficiente produz rupturas e vendas perdidas. Por isso convém fixar o nível de serviço por produto conforme o quanto dói ficar sem ele, e revisar o excesso de estoque que se acumula: [software de gestão de estoque para distribuidores](/software-de-inventario-para-distribuidores).',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 0, label: 'Fórmula', lines: ['Estoque de segurança = z × σ', 'Prazo fixo: σ = desvio diário da venda × √(prazo em dias)', 'Fornecedor irregular: σ = √(prazo × desvio da venda² + venda diária² × desvio do prazo²)'] },
        { kind: 'example', section: 2, after: 1, label: 'Exemplo resolvido', lines: ['Só demanda variável: 1,645 × 6 × √9 = 1,645 × 6 × 3 ≈ 30 unidades', 'Atraso do fornecedor (prazo variável de uns 2 dias): 1,645 × 20 × 2 ≈ 66', 'As duas combinadas em quadratura: √(30² + 66²) ≈ 72 unidades'] },
      ],
      faqTitle: 'Perguntas frequentes sobre o estoque de segurança',
      faq: [
        { q: 'Qual é a fórmula do estoque de segurança?', a: 'z × σ, em que z vem do nível de serviço escolhido e σ é a incerteza da demanda durante o prazo de entrega, combinada com a do fornecedor quando ele é irregular.' },
        { q: 'Qual nível de serviço devo usar?', a: 'Depende de quanto custa ficar sem o produto. O StockAI parte de 95% e deixa você mudar por empresa, fornecedor, categoria ou produto.' },
        { q: 'Estoque de segurança e estoque mínimo são a mesma coisa?', a: 'Não. O estoque mínimo costuma ser um número fixo decidido à mão; o de segurança é calculado com a variabilidade real da venda e do prazo.' },
        { q: 'E os produtos que quase não vendem?', a: 'Com muitos períodos em zero, a fórmula normal não mantém com precisão o nível de serviço, e o StockAI avisa na linha em vez de mostrar uma porcentagem que não se sustenta. Com menos de 20 períodos de histórico, o produto fica como SEM DADOS.' },
      ],
      ctaLead: 'Veja o colchão de cada produto calculado com o seu próprio histórico.',
      next: ['reorderPoint', 'forecast', 'about'],
    },

    // ── (d) Demand forecasting for purchasing ────────────────────────────────
    forecast: {
      label: 'Previsão de demanda para compras',
      title: 'Previsão de demanda para compras: da venda passada ao pedido de compra.',
      intro: 'Prever a demanda não é adivinhar o futuro: é estimar quanto de cada produto será vendido durante o tempo que um pedido leva para chegar, com a margem de erro à vista. Este guia explica como essa previsão é usada para comprar melhor e como o StockAI faz isso.',
      metaTitle: 'Previsão de demanda para compras: como usar bem',
      metaDesc: 'Como usar a previsão de demanda para decidir compras: o que se prevê, por que um único método não basta, como o erro é medido e como o StockAI faz.',
      sections: [
        {
          h: 'Para que serve prever nas compras',
          p: [
            'A previsão é a entrada de quase todas as decisões de compra: o ponto de pedido, o estoque de segurança e a quantidade a pedir dependem de quanto se espera vender. Uma média simples serve enquanto a demanda é estável; falha com sazonalidades, tendências, promoções ou vendas que chegam em saltos.',
          ],
        },
        {
          h: 'Por que um único método não basta',
          p: [
            'Nem todos os produtos vendem do mesmo jeito. Um estável se prevê bem com um modelo simples; um sazonal precisa de um modelo que entenda o calendário; um intermitente, com muitos períodos em zero, precisa de modelos pensados para isso. Por isso o StockAI classifica cada produto pelo jeito como vende (estável, sazonal, intermitente ou volátil) e faz competir, produto por produto, até seis modelos: LightGBM, XGBoost, Prophet, Croston, ETS (no modo «Mais preciso») e um modelo global que aprende com todo o catálogo. ARIMA, SARIMAX, LSTM e TSB existem no motor e são usados pela API.',
          ],
        },
        {
          h: 'Como o modelo vencedor é escolhido',
          p: [],
          list: [
            'Cada modelo tem um trecho do final do seu histórico escondido e é solicitado a prevê-lo, em vários cortes. Assim ele é medido contra dados que não viu.',
            'O vencedor é escolhido com um custo em que ficar sem produto pesa três vezes mais que sobrar, porque em compras uma ruptura e um excesso não custam o mesmo.',
            'Ele é comparado com duas previsões ingênuas: repetir o último valor e repetir a temporada anterior. Se uma previsão ingênua erra menos em um produto, esse produto fica marcado: talvez não tenha um padrão que um modelo complexo possa aprender.',
            'O vencedor é treinado de novo com todo o histórico e projeta a demanda com uma faixa provável ao redor, não um número único.',
          ],
        },
        {
          h: 'Da demanda prevista até a compra',
          p: [
            'A previsão não é o fim. Ela é cruzada com o estoque, com o que está a caminho e com o prazo do fornecedor para dar o ponto de pedido, o sinal do semáforo e a quantidade sugerida. A explicação dessa parte está em [como calcular o ponto de pedido](/como-calcular-el-punto-de-reorden) e [estoque de segurança](/stock-de-seguridad). O percurso completo, com capturas de tela, está em [como funciona o StockAI](/como-funciona).',
          ],
        },
        {
          h: 'Os limites, ditos de cara',
          p: [],
          list: [
            'Um produto com menos de 20 períodos de histórico fica fora da previsão e aparece como SEM DADOS: não se inventa um número para ele.',
            'A faixa não é uma garantia: é a região onde a venda provavelmente vai cair.',
            'Não adivinha o que nunca aconteceu. Uma promoção nova ou um grande cliente novo são testados no simulador de cenários.',
            'A cor do semáforo é decidida por uma regra publicada, não pelo modelo: a IA prevê e a regra decide.',
            'Não compra por você: sugere, e quem envia o pedido é você.',
          ],
        },
        {
          h: 'Como medir se a previsão é boa',
          p: [
            'Em datas que o modelo não viu, produto por produto, e contra o que de fato foi vendido depois. O StockAI mostra o erro de cada produto, não um único percentual para todo o catálogo, e não publica um número de precisão de marketing: o que você vê é o dos seus dados.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 1, after: 1, label: 'Em resumo', lines: ['Nenhum método serve para todos os produtos: cada produto tem a sua própria disputa entre modelos, e vence o que menos custa errar.'] },
      ],
      faqTitle: 'Perguntas frequentes sobre a previsão de demanda',
      faq: [
        { q: 'Que histórico preciso para prever?', a: 'Pelo menos 20 períodos por produto, em um arquivo CSV ou Excel com data, produto e quantidade vendida.' },
        { q: 'Quais modelos o StockAI usa?', a: 'De fábrica o aplicativo treina cinco: LightGBM por produto, XGBoost, Prophet, Croston e um modelo global (o ETS entra no modo «Mais preciso»). ARIMA, SARIMAX, uma rede LSTM e o TSB estão disponíveis só pela API. Eles competem por produto e vence o que menos custa errar.' },
        { q: 'E uma promoção nova?', a: 'O modelo não pode conhecer o que nunca aconteceu. Ela é testada no simulador de cenários, que mostra o que muda na compra.' },
        { q: 'Com que frequência a previsão é atualizada?', a: 'Sempre que você carrega vendas novas, ou com um recálculo programado: semanal, diário, só dias úteis, a cada hora ou mensal.' },
      ],
      ctaLead: 'Envie o seu histórico e veja a previsão e o erro de cada produto.',
      next: ['reorderPoint', 'safetyStock', 'distributors'],
    },
  },
}
