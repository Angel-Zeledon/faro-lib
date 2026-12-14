import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 30,
  goals: [
    "Calcular à mão o ponto de pedido, a margem e a quantidade a pedir como o StockAI faz, e conferir na tela.",
    "Explicar de onde saiu o prazo de entrega de um produto e quando o aprendido o substitui.",
    "Escolher um nível de serviço por produto ou por classe ABC sabendo quanto dinheiro ele acrescenta à margem.",
    "Decidir se vale a pena aumentar uma quantidade por um desconto, contando o que custa manter a mercadoria.",
    "Reconhecer uma falta escondida no histórico e evitar que a previsão a aprenda como falta de interesse.",
  ],
  sections: [
    {
      title: "Prazo de entrega e sua variabilidade",
      body: [
        "O **prazo de entrega** são os dias entre fazer o pedido e a mercadoria estar no seu depósito. O StockAI usa o primeiro que encontrar nesta lista: o aprendido com os recebimentos desse fornecedor; o que você digitou no produto; o **Prazo de entrega (dias)** da ficha do fornecedor; e, se não houver nenhum, 15 dias, marcado como suposição.",
        "Ele é aprendido com 3 recebimentos completos ou mais. Calcula-se a média dos dias entre o pedido e a chegada das últimas unidades, dando mais peso às entregas recentes: a cada três recebimentos para trás, o peso cai pela metade. Assim um fornecedor que passou a demorar mais é notado logo, e uma entrega atípica não reescreve tudo. O resultado é arredondado para dias inteiros. A evidência vale mais que o declarado: se o fornecedor promete 7 e chega em 12, o planejamento usa 12.",
        "A **variabilidade** é o quanto esse prazo muda de uma entrega para outra. Sai dos mesmos recebimentos. Com menos de 3, usa-se **Variabilidade (dias)** da ficha do fornecedor. Se não houver nenhuma, não se supõe variabilidade e a margem cobre só as mudanças da venda.",
      ],
      tip: "Em **Fornecedores**, a coluna de aprendizado diz em que ponto cada um está: quantas entregas tem registradas e quantas faltam para o prazo se ajustar sozinho.",
    },
    {
      title: "Cobertura e ponto de pedido",
      body: [
        "A **cobertura** é calculada sobre a sua posição, que é o estoque atual mais o que está a caminho e chega dentro do prazo de entrega e da frequência de pedido, dividida pela venda esperada por período. A venda esperada é a média da previsão durante o prazo de entrega, com os eventos e ajustes que caem ali.",
        "O **ponto de pedido** é o nível em que é hora de pedir: venda por dia × (prazo de entrega + frequência de pedido) + estoque de segurança. A **frequência de pedido** é de quanto em quanto tempo você pede a esse fornecedor e é digitada na ficha dele, em **Frequência de pedido (dias)**. Entra na conta porque o pedido de hoje precisa durar até chegar o seguinte. Se você a deixar vazia, o StockAI usa a que aprendeu dos seus pedidos a esse fornecedor (com 3 ou mais) e, se não houver, supõe 7 dias, o ciclo semanal, e a marca como suposta.",
        "Se a sua conta calcula por semana ou por mês, o StockAI converte os dias para essa unidade antes de multiplicar: 14 dias são 2 semanas. Por isso, ao fazer a conta à mão, use a mesma unidade em tudo.",
      ],
      warn: "Se você pede a um fornecedor a cada 15 dias e não digita a frequência, o StockAI supõe 7 e a quantidade sugerida fica curta em 8 dias de venda.",
    },
    {
      title: "Estoque de segurança e nível de serviço",
      body: [
        "O **estoque de segurança** (ou margem) é o que você tem a mais para duas surpresas: vender mais do que o esperado e o fornecedor atrasar. A fórmula é z × √(T × σd² + d² × σT²). T é prazo de entrega mais frequência de pedido, σd (sigma) é o quanto a venda varia por dia, d é a venda por dia, σT é a variabilidade do prazo de entrega e z é um número que depende do nível de serviço.",
        "O **nível de serviço** é a segurança de não ficar sem produto enquanto você espera o pedido. De fábrica é 95%. O z vale 1,282 para 90%, 1,645 para 95%, 1,881 para 97% e 2,326 para 99%. Cada ponto a mais custa mais do que o anterior. De fábrica o percentual é por ciclo de pedido: 95% é ficar sem estoque em 1 ciclo de cada 20. A empresa pode medi-lo em **unidades atendidas (fill rate)**, ou seja, despachar 95 de cada 100 unidades pedidas, e então costuma bastar um colchão menor; escolhe-se em **Estoque**, em «O que significa o seu nível de serviço».",
        "Quando o motor conseguiu medir os erros reais da previsão ao longo do prazo de entrega, essa margem medida substitui a parte da venda na fórmula. A parte do fornecedor continua sendo somada. A tela deixa claro: a margem vem dos erros reais e não da fórmula padrão.",
      ],
      tip: "As duas partes se combinam com quadrados, não se somam. Por isso, se uma é muito maior, a outra quase não pesa: reduzir a variabilidade do fornecedor pode baixar mais a margem do que afinar a previsão.",
    },
    {
      title: "Os cinco sinais, com a regra exata",
      body: [
        "**Pedir JÁ**: a cobertura é menor que 0,5 vezes o prazo de entrega. **Pedir em breve**: a cobertura não passa do ponto de pedido em dias. **Excesso de estoque**: a cobertura chega ao maior entre 3 vezes o prazo de entrega ou 2 vezes o ponto de pedido em dias. **OK**: tudo o que fica no meio. **Sem dados**: falta o estoque ou a previsão.",
        "Os números 0,5 e 3 são alterados em **Configurar estoque**, em **Regras do semáforo**, para a empresa toda ou para um fornecedor. O primeiro aceita de 0,1 a 0,95 e o segundo de 1,5 a 12. Antes de salvar você vê quantos produtos mudariam de sinal. **Pedir em breve** não é configurável: para ser avisado antes, aumenta-se o nível de serviço.",
        "Dois casos especiais: um produto com estoque e sem venda prevista fica em **Excesso de estoque**, e um sem estoque e sem venda fica em **OK**, porque não há nada a pedir nem nada parado.",
      ],
      warn: "O sinal olha a sua posição: o que você tem mais o que está a caminho e chega dentro do prazo de entrega e da frequência de pedido. Um pedido que chega depois ainda não conta, e um que já vem a tempo evita que você peça a mesma coisa duas vezes. Registre a chegada quando ocorrer.",
    },
    {
      title: "Quanto pedir: mínimo, caixas e o que está a caminho",
      body: [
        "Quantidade = ponto de pedido - estoque atual - a caminho, nunca menos que zero, arredondada para cima em unidades inteiras. **A caminho** é o que foi pedido em pedidos abertos menos o que já foi recebido, mais as transferências entre depósitos que vão para lá. Só **Pedir JÁ** e **Pedir em breve** levam quantidade.",
        "A **compra mínima** (MOQ) é um piso. Se faltam 520 e o mínimo é 500, sugerem-se 520, não 1.000. Se faltam 13 e o mínimo é 60, sugerem-se 60. Um fornecedor que só vende caixas fechadas é outra coisa: isso é anotado em **Unidades por caixa** do produto e a quantidade sobe para caixas inteiras, depois de aplicado o mínimo. Se faltam 37 e a caixa traz 24, sugerem-se 48: duas caixas. O **Plano com restrições** do **Painel de compras** também as respeita quando ajusta tudo junto.",
        "O StockAI não calcula o lote econômico (EOQ), uma fórmula dos livros que busca a quantidade que equilibra o custo de fazer pedidos com o de guardar. Ele pede o necessário para voltar ao ponto de pedido e, se há descontos por quantidade, avalia à parte se vale subir.",
      ],
      tip: "Para refazer a conta, abra a linha do produto em **Estoque** e leia **Como esta recomendação foi calculada**: os passos estão na mesma ordem desta lição.",
    },
    {
      title: "ABC e XYZ: nem todos os produtos merecem o mesmo",
      body: [
        "A classe **ABC** ordena os produtos pelo dinheiro que movimentam: venda por dia × custo. Somam-se do maior para o menor. São A enquanto o acumulado antes deles é menor que 80%, B enquanto é menor que 95% e C o resto. Um produto sem custo registrado entra como se custasse 1, então pode cair em uma classe que não é a dele.",
        "A classe **XYZ** mede o quanto a venda é previsível com o coeficiente de variação: o desvio padrão (o quanto a venda se afasta da média) dividido por essa média. X é menos de 0,5, Y até menos de 1,0 e Z a partir de 1,0. Um AZ movimenta muito dinheiro e é difícil de prever: é o que merece mais atenção.",
        "Em **Configurar estoque**, **Nível de serviço por classe ABC**, o StockAI sugere 98% para A, 95% para B e 90% para C. Nada muda até você clicar em **Aplicar**, e só mexe nos produtos que usam o valor de fábrica.",
      ],
      warn: "Um produto que depois muda de classe mantém o nível que você aplicou. Revise as classes de vez em quando: um produto que passou de A para C fica com a margem grande.",
    },
    {
      title: "Excesso, dinheiro parado e descontos por quantidade",
      body: [
        "Guardar mercadoria custa: o dinheiro fica imobilizado, ocupa espaço e pode vencer. O StockAI usa 20% do valor ao ano como custo de manter se a empresa não configurou outro. Com esse número ele avalia os descontos: no **Painel de compras** aparece **Vale a pena aumentar a quantidade** quando a economia supera o que custa manter as unidades extras.",
        "A economia é quantidade nova × (preço atual - preço com desconto). O custo de manter as unidades extras é unidades extras × (2 × estoque na chegada + quantidade nova) ÷ (2 × venda por dia) × preço com desconto × 20% ÷ 365. Não é recomendado se a cobertura passaria do menor entre 3 vezes o prazo de entrega ou 90 dias, nem se a economia líquida é menos de 1% do pedido.",
        "**Dinheiro parado**, em **Análise** de **Estoque**, olha outra coisa: produtos cujo estoque não caiu há 90 dias ou mais, segundo o registro real. Pode incluir produtos em **OK**. Os que não têm custo ficam fora do total.",
      ],
      tip: "As faixas de preço são carregadas em **Fornecedores**, em **Faixas de preço**. Sem faixas carregadas, não há nada a avaliar.",
    },
    {
      title: "Vendas perdidas e faltas escondidas no histórico",
      body: [
        "Um arquivo de vendas registra o que foi vendido, não o que as pessoas queriam comprar. Se o produto estava esgotado, aquele dia aparece com zero. A previsão lê isso como falta de interesse, sugere menos, o produto se esgota de novo e o erro se alimenta sozinho.",
        "Se o seu arquivo traz o estoque e você o indica ao confirmar colunas, o StockAI encontra os dias com estoque em zero e eleva essas vendas até o que a série vinha vendendo, segundo o nível recente e o dia da semana. Nunca baixa uma venda e não a eleva a mais de 3 vezes o nível. Precisa de pelo menos 14 períodos sem falta por produto. Ele conta isso nos avisos da execução, em **Corrigimos automaticamente**. Sem essa coluna não consegue distinguir um dia sem vendas de um sem produto, e avisa ao revisar o arquivo.",
        "**Custo de ignorar** (em **Análise**) olha os produtos que o semáforo marcou para pedir e que você não pediu dentro da margem (14 dias de fábrica). Só fala em ruptura se o estoque foi de fato visto em zero, e estima: venda por dia × dias sem estoque, vezes o preço de venda de hoje. Cinco dias sem um produto que vende 12 por dia a 7 são 60 unidades e 420.",
      ],
      warn: "Uma venda perdida não deixa registro no seu sistema. Se alguém pergunta por um produto esgotado, anote: é uma informação que nenhuma tela consegue reconstruir.",
    },
  ],
  examples: [
    {
      title: "Ponto de pedido e quantidade, passo a passo",
      situation: "Um produto vende 20 por dia e essa venda varia 6 por dia. O fornecedor leva 12 dias, com variabilidade de 2. Você pede a cada 7 dias. Nível de serviço de 95%. Há 250 em estoque e 60 a caminho, que chegam dentro dessa janela. A compra mínima é 1.",
      table: {
        head: ["Peça", "Conta", "Resultado"],
        rows: [
          ["Dias a cobrir", "12 + 7", "19"],
          ["Venda nesses dias", "20 × 19", "380"],
          ["Parte da venda", "19 × 6²", "684"],
          ["Parte do fornecedor", "20² × 2²", "1.600"],
          ["Margem", "1,645 × √2.284", "78,62"],
          ["Ponto de pedido", "380 + 78,62", "458,62"],
        ],
      },
      steps: [
        "Raiz de 2.284: 47,79. Vezes 1,645: 78,62.",
        "Quantidade: 458,62 - 250 - 60 = 148,62.",
        "Arredonda-se para cima: 149.",
        "Posição: 250 + 60 = 310 unidades. Cobertura: 310 ÷ 20 = 15,5 dias. O ponto de pedido em dias é 458,62 ÷ 20 = 22,9 e a metade do prazo de entrega é 6.",
        "15,5 não é menor que 6 e é menor que 22,9.",
      ],
      result: "Sinal **Pedir em breve**, quantidade 149. Quem manda na margem é o fornecedor: a parte dele (1.600) pesa mais que o dobro da parte da venda (684).",
    },
    {
      title: "Quanto custa subir o nível de serviço",
      situation: "O mesmo produto, com uma variação combinada de 47,79 unidades e um custo de 5 por unidade. Quanto dinheiro a margem ocupa em cada nível?",
      table: {
        head: ["Nível", "z", "Margem (unidades)", "Dinheiro na margem"],
        rows: [
          ["90%", "1,282", "61,27", "306,35"],
          ["95%", "1,645", "78,62", "393,10"],
          ["97%", "1,881", "89,90", "449,50"],
          ["99%", "2,326", "111,16", "555,80"],
        ],
      },
      steps: [
        "Margem = z × 47,79.",
        "Dinheiro = margem × 5.",
        "De 90% para 95%: 393,10 - 306,35 = 86,75 por 5 pontos.",
        "De 97% para 99%: 555,80 - 449,50 = 106,30 por apenas 2 pontos.",
      ],
      result: "Os últimos pontos são os mais caros. Por isso vale reservar 98% ou 99% para os produtos que realmente não podem faltar.",
    },
    {
      title: "Classes ABC de uma loja de ferragens pequena",
      situation: "Seis produtos, com a venda por dia e o custo. São ordenados por valor e olha-se o acumulado antes de cada um.",
      table: {
        head: ["Produto", "Venda × custo", "Parte", "Acumulado antes", "Classe"],
        rows: [
          ["Cimento", "30 × 8 = 240", "48%", "0%", "A"],
          ["Tinta", "10 × 12 = 120", "24%", "48%", "A"],
          ["Vergalhão", "12 × 5 = 60", "12%", "72%", "A"],
          ["Cabo", "5 × 10 = 50", "10%", "84%", "B"],
          ["Pincel", "10 × 2 = 20", "4%", "94%", "B"],
          ["Parafusos", "4 × 2,50 = 10", "2%", "98%", "C"],
        ],
      },
      steps: [
        "Total: 240 + 120 + 60 + 50 + 20 + 10 = 500.",
        "O vergalhão começa com 72% acumulado, menos de 80%: é A, embora com ele se chegue a 84%.",
        "O pincel começa em 94%, menos de 95%: é B.",
        "Os parafusos começam em 98%: são C.",
      ],
      result: "Três produtos concentram 84% do valor. É ali que vai o nível de serviço alto e é ali que se conta o estoque primeiro.",
    },
    {
      title: "O desconto que vale e o que não vale",
      situation: "Você pede 100 unidades a 10. O fornecedor oferece 9,50 a partir de 150 e 9,20 a partir de 300. Você vende 10 por dia, tem 60 em estoque e o fornecedor leva 10 dias.",
      table: {
        head: ["Faixa", "Economia", "Cobertura", "Limite", "Decisão"],
        rows: [
          ["150 a 9,50", "150 × 0,50 = 75", "(60 + 150) ÷ 10 = 21 dias", "30 dias", "Vale a pena"],
          ["300 a 9,20", "300 × 0,80 = 240", "(60 + 300) ÷ 10 = 36 dias", "30 dias", "Não: sobraria"],
        ],
      },
      steps: [
        "Limite: o menor entre 3 × 10 = 30 dias e 90 dias, ou seja, 30.",
        "Estoque quando chegar: 60 - 10 × 10 é negativo, então conta como 0.",
        "Custo de manter as 50 extras: 50 × (0 + 150) ÷ (2 × 10) = 375 unidades-dia; × 9,50 × 20% ÷ 365 = 1,95.",
        "Economia líquida: 75 - 1,95 = 73,05, mais que 1% de 1.425 (14,25).",
        "Desembolso adicional hoje: 150 × 9,50 - 100 × 10 = 425.",
      ],
      result: "Vale a pena subir para 150 se você puder pagar 425 a mais hoje. A faixa de 300 economiza mais no papel, mas deixaria 36 dias de mercadoria e o semáforo a chamaria de excesso.",
    },
  ],
  cases: [
    {
      title: "Os medicamentos que não podem faltar",
      business: "Farmácia com duas filiais",
      situation: "Tudo está nos 95% de fábrica. Querem mais segurança só no que movimenta o negócio. Em um desses produtos, a variação combinada é de 30 unidades.",
      steps: [
        "Abrem **Configurar estoque** e leem **Nível de serviço por classe ABC**: produtos e valor de cada classe.",
        "Na classe A clicam em **Aplicar** e confirmam «Aplicar 98% à classe A».",
        "Em **Estoque** filtram por **Classe A** e abrem uma linha para ver a margem nova.",
        "Deixam B em 95% e ainda não mexem em C.",
      ],
      outcome: "Para 98% o z é 2,054. A margem desse produto passa de 1,645 × 30 = 49,35 para 2,054 × 30 = 61,62, umas 12 unidades a mais. Os que já tinham um nível definido à mão não mudaram.",
    },
    {
      title: "O fornecedor que diz sete e leva doze",
      business: "Distribuidora de bebidas",
      situation: "Um refrigerante vende 40 por dia e essa venda varia 10. A ficha do fornecedor diz 7 dias, sem variabilidade. Registram três chegadas completas, nesta ordem: 9, 14 e 13 dias. Há 500 em estoque e ninguém digitou a frequência de pedido, então o StockAI supõe 7 dias.",
      steps: [
        "Cada vez que chega mercadoria, em **Pedidos** usam **Registrar chegada** com o pedido completo.",
        "Em **Fornecedores** veem que o aprendizado chegou a três entregas.",
        "Em **Estoque** abrem o refrigerante: o prazo de entrega diz que foi aprendido.",
        "Conversam com o fornecedor com os três dados na mão.",
      ],
      outcome: "Média ponderada para o recente (13, 14 e 9, a mais nova primeiro): 12,3 dias, arredondados para 12; variabilidade 2,46. O ponto de pedido passa de 40 × 14 + 61,55 = 621,55 para 40 × 19 + 177,33 = 937,33. Com 500 em estoque, o sinal continua em **Pedir em breve**, mas a quantidade passa de 122 para 438 unidades. Antes, o pedido sairia curto.",
    },
    {
      title: "A temporada que não vendeu",
      business: "Loja de roupas, três pontos",
      situation: "Sobraram 400 jaquetas de 12 cada. O semáforo as tem em **Excesso de estoque** em um ponto e em **OK** em outro.",
      steps: [
        "Em **Estoque** abrem **Análise** e escolhem **Dinheiro parado**, com 90 dias mínimos sem se mover.",
        "Leem o valor parado e a coluna de dias parado, ordenada de mais para menos dinheiro.",
        "Verificam em **Pedidos** se há pedidos abertos desse produto e cancelam o que não é necessário.",
        "Abrem a visão de cada ponto em **Estoque** para ver se o StockAI propõe transferir unidades para outro, e planejam a remarcação.",
      ],
      outcome: "Há 400 × 12 = 4.800 imobilizados. A 20% ao ano, que o StockAI usa como custo de manter, são 960 por ano ou 80 por mês enquanto não vendem. Com esse número decidem quanto desconto vale a pena dar.",
    },
    {
      title: "Quarenta e uma necessárias e mínimo de sessenta",
      business: "Clínica veterinária que vende ração",
      situation: "Uma ração vende 4 por dia, o fornecedor leva 15 dias, você pede a cada 7, a margem é 15 e há 62 sacos. O mínimo do fornecedor é 60.",
      steps: [
        "Em **Estoque** abrem a linha: ponto de pedido 4 × (15 + 7) + 15 = 103.",
        "Leem «Antes de arredondar»: 103 - 62 = 41, e abaixo o arredondamento ao mínimo do fornecedor: 60.",
        "Calculam o que acontece depois: (62 + 60) ÷ 4 = 30,5 dias.",
        "Anotam para pedir ao fornecedor um mínimo menor ou uma faixa de preço.",
      ],
      outcome: "O limite de excesso é o maior entre 3 × 15 = 45 dias e 2 × 25,75 = 51,5 dias, ou seja, 51,5. Com 30,5 dias, o produto fica em **OK**: aceitar o mínimo é razoável. A compra é de 60 porque o mínimo é um piso.",
    },
    {
      title: "Quatro dias sem arroz",
      business: "Supermercado pequeno de bairro",
      situation: "O arroz vende 50 por dia, de forma pareja todos os dias. Em 4 dos últimos 28 dias não houve produto e o arquivo diz zero. O fornecedor leva 10 dias. O sistema da loja também exporta o estoque de cada dia.",
      steps: [
        "Em **Minhas vendas** enviam o arquivo e, no passo de colunas, indicam qual é a coluna de estoque.",
        "Treinam e abrem **Previsões**.",
        "Leem nos avisos da execução, em **Corrigimos automaticamente**, os dias esgotados que foram corrigidos.",
        "Comparam a sugestão nova com a anterior.",
      ],
      outcome: "Sem a correção, a média seria 24 × 50 ÷ 28 = 42,86 por dia e a venda em 10 dias, 428,6. Com os 4 dias corrigidos volta a 50 e a 500. São umas 71 unidades que o pedido teria esquecido.",
    },
  ],
  mistakes: [
    {
      wrong: "Colocar o nível de serviço em 99% em todos os produtos por garantia.",
      instead: "Use as classes. O último ponto é o mais caro e o dinheiro da margem dos C pode fazer falta nos A.",
    },
    {
      wrong: "Mudar o prazo de entrega do produto porque uma vez o fornecedor atrasou muito.",
      instead: "Registre as chegadas e deixe aprender. Com 3 entregas, a média e a variabilidade entram sozinhas.",
    },
    {
      wrong: "Deixar a frequência de pedido vazia quando se compra a cada quinzena.",
      instead: "Digite-a na ficha do fornecedor. Sem ela, o StockAI supõe 7 dias e a quantidade dura uma semana depois da entrega, não até o pedido seguinte.",
    },
    {
      wrong: "Tratar o mínimo do fornecedor como se fosse um múltiplo e pedir 1.000 quando faltavam 520.",
      instead: "O mínimo é um piso. Se o fornecedor vende só caixas fechadas, anote as **Unidades por caixa** e a quantidade sugerida sobe sozinha para caixas inteiras.",
    },
    {
      wrong: "Comprar mais só porque o preço por unidade cai.",
      instead: "Olhe a economia líquida e a cobertura. Um desconto que deixa meses de mercadoria é pago com espaço e dinheiro imobilizado.",
    },
    {
      wrong: "Confirmar colunas sem indicar a de estoque quando o arquivo a tem.",
      instead: "Indique-a. É a única coisa que permite ao StockAI distinguir um dia sem vendas de um dia sem produto.",
    },
  ],
  tryIt: [
    {
      task: "Com os dados de exemplo, em **Estoque**, aba **Todos os produtos**, abra a linha de SKU-009 (Atun en Lata 160g) e refaça a conta do detalhamento com uma calculadora.",
      check: "Venda diária × dias + margem - estoque atual dá o que diz **Antes de arredondar**, com pequenas diferenças por decimais. Se der menos de 48, a sugestão é 48, o mínimo do fornecedor.",
    },
    {
      task: "Clique em **Editar** em SKU-009, mude **Segurança para não ficar sem produto** para 99% e salve. Anote a margem antes e depois.",
      check: "A margem cresceu e a quantidade a pedir também. Volte para 95% e o número retorna ao de antes.",
    },
    {
      task: "Em **Configurar estoque**, **Regras do semáforo**, troque 0,5 por 0,9 em **Pedir JÁ quando o estoque alcançar menos de** e espere a pré-visualização. Não salve.",
      check: "A tela diz quantos dos 14 produtos mudariam de sinal. Saia sem salvar: em **Estoque** tudo continua igual.",
    },
    {
      task: "Na mesma tela, leia **Nível de serviço por classe ABC** com os dados de exemplo.",
      check: "Os produtos das três classes somam 14 e os níveis sugeridos são 98%, 95% e 90%. A soma dos valores da demanda é 100%.",
    },
    {
      task: "Calcule se SKU-004 (Azucar 2kg: 7.000 em estoque, 15 dias de entrega) deveria estar em **Excesso de estoque**. Procure a venda diária dele no detalhamento.",
      check: "7.000 dividido pela venda diária dá muito mais dias que 3 × 15 = 45. O sinal na tela é **Excesso de estoque**.",
    },
  ],
  faq: [
    {
      q: "Por que meu produto continua em Pedir JÁ se já fiz o pedido?",
      a: "O sinal olha a sua posição: o estoque mais o que está a caminho e chega dentro do prazo de entrega mais a frequência de pedido. Se o pedido chega depois dessa janela, ou é pequeno demais para levar a posição acima da metade do prazo de entrega, o cartão continua em **Pedir JÁ**. Quando conta, o cartão desce para Pedir em breve ou OK.",
    },
    {
      q: "Os 95% querem dizer que a previsão acerta 95% das vezes?",
      a: "Não. É a meta de disponibilidade enquanto você espera um pedido. O quanto a previsão acerta é medido à parte, em **Previsão vs. realidade**.",
    },
    {
      q: "Por que o prazo de entrega diz que é estimado?",
      a: "Porque ninguém o carregou e ainda não há 3 entregas completas desse fornecedor: usam-se 15 dias. É escolhido longo de propósito, porque supor de menos se descobre com uma falta.",
    },
    {
      q: "Posso fazer o Pedir em breve avisar antes?",
      a: "Sim, aumentando o nível de serviço do produto ou anotando a frequência de pedido real do fornecedor. As duas coisas aumentam o ponto de pedido.",
    },
    {
      q: "Um produto intermitente tem um aviso ao lado do nível de serviço. O que significa?",
      a: "Que a margem dele não pôde ser medida com segurança e, em produtos com muitos dias em zero, pode não alcançar o que você pede. Revise a quantidade antes de aprovar. O aviso some quando o motor conseguiu calibrá-la com o seu histórico.",
    },
    {
      q: "Quem pode mudar estes valores?",
      a: "Analistas e administradores editam produtos, fornecedores, regras do semáforo e níveis por classe. Só um administrador muda se as compras são calculadas por dia, semana ou mês. Somente leitura vê tudo e não muda nada.",
    },
  ],
  questions: [
    {
      q: "Um produto vende 8 por dia, o fornecedor leva 10 dias, o ponto de pedido é 240 e há 450 unidades. Com as regras de fábrica, que sinal ele tem?",
      options: ["OK", "Excesso de estoque", "Pedir em breve", "Sem dados"],
      why: "A cobertura é 450 ÷ 8 = 56 dias. O limite de excesso é o maior entre 3 × 10 = 30 e 2 × (240 ÷ 8) = 60 dias. Como 56 é menos que 60 e mais que 30 (o ponto de pedido em dias), está em OK.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Você registrou duas entregas de um fornecedor: 20 e 22 dias. A ficha dele diz 12. Com que prazo são calculados hoje os produtos dele?",
      options: [
        "Com 12, porque ainda falta uma entrega para usar o aprendido",
        "Com 21, porque é a média das duas entregas registradas",
        "Com 15, porque é o valor de fábrica quando há diferenças",
        "Com 22, porque sempre vale a entrega mais recente",
      ],
      why: "O prazo aprendido precisa de 3 recebimentos completos. Com menos, uma única entrega rara mudaria todas as sugestões desse fornecedor.",
      more: "/docs/conceptos/tiempo-de-entrega-aprendido",
    },
    {
      q: "Você quer que um produto crítico passe antes para Pedir em breve. O que muda?",
      options: [
        "O nível de serviço dele, que aumenta a margem e o ponto de pedido",
        "O múltiplo de Pedir em breve nas Regras do semáforo",
        "A compra mínima dele, para que cada pedido seja maior",
        "A classe ABC dele, passando à mão de B para A",
      ],
      why: "Pedir em breve não é um múltiplo: acende no ponto de pedido. A classe ABC é calculada sozinha e a compra mínima só muda a quantidade, não o momento.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Você vende 10 por dia, o fornecedor leva 8 dias e você pede a cada 7. A margem é 20. Qual é o ponto de pedido?",
      options: ["170", "100", "150", "90"],
      why: "10 × (8 + 7) + 20 = 170. Sem somar os 7 dias, o pedido duraria até chegar, mas não até chegar o seguinte.",
      more: "/docs/conceptos/punto-de-reorden",
    },
    {
      q: "Você aplicou 98% à classe A. Um mês depois, um produto que era A passou a ser C. Com que nível ele fica?",
      options: [
        "Com 98%, até alguém mudar no produto",
        "Com 90%, porque é o sugerido para a classe C",
        "Com 95%, porque volta sozinho ao valor de fábrica",
        "Com uma média dos níveis das duas classes",
      ],
      why: "O nível aplicado passa a ser um valor seu. O StockAI não o muda quando o produto muda de classe, por isso vale revisar as classes de vez em quando.",
      more: "/docs/tutorial-inventario/configurar-inventario",
    },
    {
      q: "Um produto ficou esgotado uma semana e o seu arquivo não traz estoque. O que a previsão aprende dessa semana?",
      options: [
        "Que não houve interesse: a venda sai baixa e ela sugere pedir menos",
        "Que houve uma falta: ela detecta sozinha pelos zeros seguidos",
        "Nada: os períodos em zero são descartados antes de treinar",
        "Que a venda foi igual à média das semanas vizinhas",
      ],
      why: "Sem a coluna de estoque não há como distinguir um dia sem vendas de um dia sem produto. Com ela, o StockAI eleva essas vendas até o que a série vinha vendendo.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
