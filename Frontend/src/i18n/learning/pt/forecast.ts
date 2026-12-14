import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Ler a tela de um produto e responder a três perguntas: quanto vai vender, até quando dura o estoque e o que pedir.",
    "Calcular à mão o erro ponderado (WAPE) e o viés, e explicar por que o vencedor é escolhido pelo custo.",
    "Decidir o quanto confiar em uma previsão usando a faixa, a confiança, as referências e a comparação com as vendas reais.",
    "Escolher a ferramenta certa para corrigi-la: ajuste manual, evento, período excluído, compromisso de cliente ou analogia.",
    "Usar Cenários, o teste histórico, o Histórico, o Plano de demanda, o Consenso e Impacto sabendo o que muda as suas compras e o que não muda.",
  ],
  sections: [
    {
      title: "O que você vê ao abrir um produto",
      body: [
        "Em **Previsões**, a **Visão do comprador** responde a três perguntas em três cartões. **O que se espera vender** soma os próximos 4 períodos da previsão (um período é um dia, uma semana ou um mês). **Até quando dura o seu estoque** dá a data em que ele acaba e quantos dias você ficaria sem produto se o fornecedor demorar mais do que isso. **O que pedir** repete a quantidade sugerida e diz quanto já está a caminho.",
        "O gráfico mostra as **Vendas reais**, a linha **Hoje**, a linha **Provável** (o que se espera vender) e a faixa de **Baixo** a **Alto**. Também marca o dia em que o estoque acaba e o prazo do fornecedor. Os botões **D**, **W**, **M**, **Q** e **Y** (dia, semana, mês, trimestre e ano) mudam apenas como o gráfico aparece. A unidade com que as suas compras são calculadas é definida por um administrador em **Minha conta**, em **Com que frequência suas compras são calculadas**.",
        "Abaixo do gráfico há uma linha de confiança: **Confiança alta** se o erro medido é de 25% ou menos, **Confiança média** até 50% e **Confiança baixa** acima disso. Se a qualidade do histórico for pior que o erro, vale a pior das duas. Ao lado você lê **Costuma acertar ±N unidades** por dia, semana ou mês, e o erro médio.",
      ],
      tip: "Ordene a lista por **Impacto** quando tiver pouco tempo: ela coloca primeiro os produtos em que a quantidade a pedir vezes o custo movimenta mais dinheiro. **Precisão** ordena pelo quanto o modelo acerta.",
    },
    {
      title: "Como se mede o acerto",
      body: [
        "Para medir um modelo, o StockAI o treina com o histórico até uma data e o compara com o que foi vendido depois, que o modelo não viu. Repete isso em vários cortes seguidos. O erro que ele mostra é o **WAPE** (erro ponderado): somam-se todas as diferenças entre o previsto e o vendido, não importa para que lado, e divide-se pelo total vendido. A precisão é 100% menos esse erro. Se um produto diz **Acerta 88%**, o erro dele foi de 12%.",
        "O **viés** diz para que lado ele erra. É o total previsto menos o total vendido, dividido pelo total vendido. Positivo: a previsão exagerou e você arrisca excesso de estoque. Negativo: ficou aquém e você arrisca ficar sem produto. Uma previsão pode ter pouco erro e muito viés, e então o problema se repete sempre para o mesmo lado.",
        "**Confiabilidade** (Alta, Média ou Baixa) é outra coisa: mede o quanto o histórico é sólido. Um produto com pouco histórico, lacunas ou muitos zeros pode ter boa precisão por sorte.",
      ],
      tip: "O WAPE dá mais peso aos produtos que mais vendem. O **Erro médio (MAPE)** dá o mesmo peso a um produto de 5 unidades e a um de 5.000, por isso pode parecer muito pior sem que nada aconteça com o seu dinheiro.",
    },
    {
      title: "Qual modelo foi usado e contra o que compete",
      body: [
        "Um modelo é uma forma de calcular a previsão. O StockAI faz vários competirem por produto e escolhe o de menor **Custo**: cada unidade que faltou conta como três, cada unidade que sobrou conta como uma. Se dois modelos ficam a menos de 10% de distância, essa vantagem é considerada ruído e vence o que se saiu melhor no resto do seu catálogo. Na **Visão técnica**, a aba **Métricas** lista todos com o erro, o viés e o custo.",
        "Ali também estão as referências: **Referência (último valor)**, **Referência (sazonal)** e **Referência (média)**. São o que aconteceria sem prever, por exemplo repetir o último valor vendido. Servem de régua e nunca vencem. O **Modelo combinado** mistura os demais e é mostrado para comparar; nenhuma compra sai dele.",
        "Se o aviso **Produtos em que nenhum modelo superou “repetir o último valor”** cita um produto, o histórico dele ainda não tem um padrão aproveitável. Ele recebe uma sugestão mesmo assim, mas revise-a com o seu critério. Um produto com menos de 20 períodos de histórico não entra na competição e fica fora da previsão.",
      ],
      warn: "As referências são calculadas com o mesmo histórico. Um modelo superar uma referência não significa que seja exato: significa que é melhor do que não prever.",
    },
    {
      title: "A faixa: quanta dúvida existe",
      body: [
        "A faixa sai dos erros que a previsão cometeu ao ser testada sobre o seu próprio histórico. Na **Visão técnica** ela é desenhada em três anéis: a **Faixa ampla** cobre do percentil 5 ao 95, a **Faixa provável** do 10 ao 90 e a **Zona central** do 25 ao 75. Um percentil é um ponto de corte: o percentil 90 é o valor que a venda não ultrapassa em 90 de cada 100 casos.",
        "Uma faixa larga não é um erro da tela. É um produto difícil de antecipar, e por isso precisa de mais margem. O mesmo cálculo de erros alimenta o estoque de segurança, então uma faixa que se estreita com mais histórico também acaba pedindo menos margem.",
      ],
      tip: "Se dois produtos vendem o mesmo, mas um tem a faixa duas vezes mais larga, não os trate igual: o segundo precisa de mais estoque para dar a mesma segurança.",
    },
    {
      title: "Comparar com o que realmente foi vendido",
      body: [
        "**Previsão vs. realidade** pega uma execução (um cálculo concluído) e procura, entre os seus arquivos, vendas reais das datas que ela previu. O veredito sai do WAPE: até 20% **estão acertando**; entre 20% e 40% **servem, mas com folga**; acima de 40% **não estão acertando**. Com menos de 5 pontos comparados não há veredito. Se o viés passa de 10% para um lado, a tela diz: **Tendem a exagerar** ou **Tendem a ficar aquém**.",
        "O cartão **Acompanhamento automático** compara o erro real com o que havia no treinamento. Avisa que a previsão está com desempenho pior quando três coisas acontecem: o erro cresceu 25% ou mais (de 20% para 25%, por exemplo), a diferença é de pelo menos 5 pontos percentuais e foi possível comparar pelo menos 10 datas de produto. É um aviso: nada é treinado de novo sozinho.",
        "Se você ainda não tem vendas posteriores, faça um **teste histórico**. Ele oculta os últimos períodos dos seus dados, prevê com o que veio antes e compara. O teste nunca é usado para planejar compras. Conta como uma previsão salva no limite do seu plano, mas não como treinamento do dia.",
      ],
      steps: [
        "Abra **Previsão vs. realidade** e escolha a **Execução**.",
        "Desça até **Teste histórico: comparar sem esperar o futuro**.",
        "Em **Ocultar os últimos** deixe o valor que já vem (28 dias, 4 semanas ou 3 meses, conforme a execução) ou digite outro número inteiro.",
        "Clique em **Fazer o teste**. Só analistas e administradores veem esse botão.",
        "Acompanhe em **Histórico**. Quando terminar, escolha-o em **Execução** e leia o veredito.",
      ],
      tip: "A aba **Decisões de compra** olha outra coisa: para cada pedido que chegou completo, se o estoque durou até a chegada, com quantas semanas de cobertura ele chegou e se o fornecedor cumpriu o prazo planejado, com 2 dias de tolerância.",
    },
    {
      title: "Ajustar a previsão à mão",
      body: [
        "Quando você sabe algo que o histórico não sabe, ajuste o produto. Isso é feito em **Estoque**, ao abrir uma linha (**Ver o cálculo**), em **Ajustes à previsão**. Você pode mudar um percentual ou somar unidades em um período. Quem faz são analistas e administradores, com motivo obrigatório. A mudança não pode ficar abaixo de -100% nem passar de +1.000%, e um ajuste cobre no máximo 400 dias.",
        "O ajuste chega ao pedido só nos dias que cobre, dentro de todo o período que o pedido precisa cobrir (prazo de entrega mais frequência de pedido). Um +30% durante 6 dias soma 30% do que se vende nesses 6 dias, não 30% do período inteiro. O detalhamento diz quem ajustou, quanto e por quê. Um ajuste novo sobre as mesmas datas substitui o anterior, e um 0 apaga o efeito sem apagar o registro.",
        "Quando as vendas chegam, o cartão **Valor dos seus ajustes à previsão** compara a previsão ajustada com a que o modelo fez sozinho, sobre as mesmas vendas. Uma melhora de mais de 2% diz que os seus ajustes ajudaram; uma piora de mais de 2%, que atrapalharam. Com menos de 5 pontos não opina.",
      ],
      steps: [
        "Em **Estoque**, abra a linha do produto e desça até **Ajustes à previsão**.",
        "Clique em **Ajustar previsão** e escolha **Percentual** ou **Unidades no período**.",
        "Digite a mudança, **De**, **Até** e o **Motivo**. Se escolher Outro, o detalhe é obrigatório.",
        "Clique em **Salvar ajuste** e veja como muda a quantidade a pedir.",
      ],
      warn: "O ajuste por unidades precisa que a previsão tenha venda nessas datas, porque as unidades viram um percentual dela. Se não houver, use um percentual.",
    },
    {
      title: "Eventos, períodos atípicos, pedidos anunciados e produtos novos",
      body: [
        "Um **evento** (Semana Santa, Black Friday) aumenta a demanda de todos os produtos, ou de uma categoria, família ou produto com **Ajustar por produto**. É registrado em **Estoque**, em **Eventos e temporadas**, com um multiplicador de ×1.2 a ×3.0. Também conta só nos dias que cobre dentro do período que o pedido precisa cobrir (prazo de entrega mais frequência de pedido), mesmo que caiam depois da chegada do pedido. A aba **Calendário LatAm** traz datas conhecidas por país, e os multiplicadores dela são uma estimativa de partida.",
        "Um **período atípico** é o contrário: algo que aconteceu e não vai se repetir, como um pedido único enorme. É excluído em **Previsões**, abaixo do gráfico, e substituído pelo valor típico dos vizinhos no próximo treinamento. Um **compromisso** é um pedido futuro que um cliente já anunciou: em **Análise**, **Demanda comprometida**, conta a quantidade pela probabilidade se a entrega cai dentro do que o seu pedido precisa cobrir.",
        "Um produto **novo** não tem histórico. Com **Previsão por analogia** você diz com quais produtos ele vai se parecer (até 5) e com que fator (de 0,1 a 10). A faixa dele é 1,5 vez mais larga que a desses produtos, e o modelo próprio o substitui assim que existir. Um produto de venda **intermitente** (40% ou mais dos períodos em zero) tem modelos próprios para esse caso. Se o **Painel de compras** avisa que a margem dele não consegue garantir o nível escolhido, revise a quantidade antes de aprovar.",
      ],
      tip: "Pergunta de controle: se o que você sabe é do futuro, use ajuste, evento ou compromisso. Se é do passado e não vai se repetir, exclua o período. Se não há passado, use analogia.",
    },
    {
      title: "Cenários, Histórico, Plano de demanda, Consenso e Impacto",
      body: [
        "**Cenários** simula regras (mudança de demanda, promoção, atraso do fornecedor, estoque de segurança) e compara o plano atual com o simulado em dinheiro e unidades. Não muda nada. **Histórico** guarda todas as execuções: arquivar as tira do planejamento e restaurar as devolve. Uma execução com as visões diária, semanal e mensal conta como uma única previsão salva, e uma arquivada precisa ser restaurada antes de ser treinada de novo.",
        "**Plano de demanda** congela uma versão (previsão mais ajustes mais compromissos) para que alguém a aprove. É um registro e uma medição: não muda as compras. Aparece no menu quando já existe uma versão salva; antes disso, abre-se pela busca (Ctrl+K). O **Consenso** chega, sim, às compras: cada área (Vendas, Finanças, Operações) propõe o seu ajuste, uma regra os une e um aprovador publica o resultado. Nas datas que cobre, ele substitui o ajuste manual.",
        "**Impacto** conta o que você fez: pedidos gerados, linhas urgentes pedidas, valor de compras e **taxa de adoção** (das recomendações sobre as quais você decidiu, quantas seguiu). O cartão **E se você tivesse comprado com o StockAI?** repete o seu histórico com a regra de compra do StockAI e com uma regra simples (pedir a cada mês o que vendeu no mês anterior). É uma simulação e a tela diz isso.",
      ],
      warn: "**Atualizar com as vendas novas** cria uma previsão nova com os mesmos modelos e deixa a anterior intacta. Essa previsão nova também ocupa um lugar no limite de previsões salvas.",
    },
  ],
  examples: [
    {
      title: "WAPE e viés de cinco semanas",
      situation: "Um produto teve cinco semanas previstas e as vendas já são conhecidas. Que veredito aparece em Previsão vs. realidade?",
      table: {
        head: ["Semana", "Previsto", "Vendido", "Diferença (sem sinal)"],
        rows: [
          ["1", "120", "110", "10"],
          ["2", "130", "100", "30"],
          ["3", "100", "100", "0"],
          ["4", "130", "120", "10"],
          ["5", "90", "70", "20"],
          ["Total", "570", "500", "70"],
        ],
      },
      steps: [
        "WAPE: 70 ÷ 500 = 0,14, ou seja, 14%.",
        "Precisão: 100% - 14% = 86%.",
        "Viés: (570 - 500) ÷ 500 = +0,14, ou seja, +14%.",
        "Há 5 pontos comparados, exatamente os necessários para dar um veredito.",
      ],
      result: "O veredito é que as previsões estão acertando (14% é menos que 20%), mas a direção diz que tendem a exagerar (14% é mais que 10%). Acerta no tamanho e erra sempre para cima: cuidado com o excesso de estoque.",
    },
    {
      title: "Por que vence o modelo com mais erro",
      situation: "Em quatro dias foram vendidas 50 unidades por dia. O modelo A disse 45 todos os dias e o modelo B disse 57. O custo conta 3 por unidade que faltou e 1 por unidade que sobrou.",
      table: {
        head: ["Modelo", "Diferença por dia", "Erro (WAPE)", "Custo por dia"],
        rows: [
          ["A (45)", "5 a menos", "5 ÷ 50 = 10%", "3 × 5 = 15"],
          ["B (57)", "7 a mais", "7 ÷ 50 = 14%", "1 × 7 = 7"],
        ],
      },
      steps: [
        "Pelo erro, A é melhor: 10% contra 14%.",
        "Pelo custo, B é melhor: 7 contra 15.",
        "A distância é muito maior que 10%, então não é um empate técnico.",
      ],
      result: "Vence B. Com A faltam 5 unidades por dia, que são vendas perdidas. Com B sobram 7, que são vendidas depois.",
    },
    {
      title: "Quanto move um ajuste de +30% por seis dias",
      situation: "Um produto vende 40 por dia segundo a previsão. O fornecedor leva 15 dias, não há frequência de pedido declarada (o app supõe 7 dias, então se cobrem 22) e o estoque de segurança é 90. Você tem 500 e nada está a caminho. Você ajusta +30% para os próximos 6 dias por causa de uma promoção.",
      steps: [
        "Os 6 dias de promoção caem dentro dos 22 que o pedido cobre (15 de entrega e 7 de frequência).",
        "Unidades a mais nesses dias: 40 × 0,30 × 6 = 72.",
        "Demanda nos 22 dias: 40 × 22 + 72 = 952.",
        "Ponto de pedido antes: 40 × 22 + 90 = 970. Pedido sugerido antes: 970 - 500 = 470.",
        "Ponto de pedido com o ajuste: 952 + 90 = 1.042. Pedido sugerido com o ajuste: 1.042 - 500 = 542.",
        "Conferência: 542 - 470 = 72.",
      ],
      result: "O ajuste acrescenta 72 unidades ao pedido, exatamente o que se vende a mais nesses 6 dias. O ajuste conta só nos dias que cobre: os outros 16 dias do período continuam vendendo 40.",
    },
    {
      title: "Um produto novo por analogia",
      situation: "Você lança um xampu novo. Diz que ele vai se parecer com outros dois, com fator 0,8. As previsões semanais deles são estas:",
      table: {
        head: ["Semana", "Referência 1", "Referência 2", "Cálculo", "Produto novo"],
        rows: [
          ["1", "40", "60", "(40 × 0,8 + 60 × 0,8) ÷ 2", "40"],
          ["2", "45", "55", "(45 × 0,8 + 55 × 0,8) ÷ 2", "40"],
          ["3", "50", "70", "(50 × 0,8 + 70 × 0,8) ÷ 2", "48"],
        ],
      },
      steps: [
        "Cada referência é multiplicada pelo fator e depois se tira a média entre elas.",
        "Semana 1: (32 + 48) ÷ 2 = 40.",
        "A faixa é 1,5 vez a das referências e nunca fica abaixo de um piso: para a semana 1, cerca de 15 unidades para cada lado.",
        "Para ter sinal e quantidade a pedir, também é preciso ter o estoque registrado.",
      ],
      result: "O produto novo é planejado com 40, 40 e 48. A linha dele leva a marca **Por analogia** e confiança baixa até ter um modelo próprio.",
    },
  ],
  cases: [
    {
      title: "O pedido de catering que não se repete",
      business: "Padaria com entrega para cafeterias",
      situation: "Um produto vendeu 200, 210, 190, 900 e 200 unidades em cinco semanas. As 900 foram um pedido único para um evento. A média das cinco é 340, e a previsão seguinte saiu alta.",
      steps: [
        "Abrem **Previsões**, escolhem o produto e descem até **Períodos atípicos excluídos**.",
        "Clicam em **Excluir um período**, colocam as datas daquela semana e o motivo **Pedido único**.",
        "Clicam em **Excluir do cálculo base**. A linha fica com o nome de quem fez e diz que será aplicada no próximo treinamento.",
        "Treinam de novo em **Minhas vendas** com o arquivo do mês.",
      ],
      outcome: "As semanas normais têm média (200 + 210 + 190 + 200) ÷ 4 = 200. A previsão deixa de se apoiar na semana de 900, e a exclusão pode ser desfeita se for preciso.",
    },
    {
      title: "A volta às aulas já tem data",
      business: "Papelaria, um único depósito",
      situation: "Os cadernos vendem 30 por dia. O fornecedor leva 20 dias e a temporada ocupa 8 desses dias, com vendas 2,5 vezes maiores.",
      steps: [
        "Em **Estoque** abrem **Eventos e temporadas** e clicam em **Adicionar evento ou temporada**.",
        "Escrevem o nome, as datas e escolhem ×2.5 (muito alto) em **Multiplicador de demanda**. Salvam com **Salvar evento**.",
        "Clicam em **Simular** nesse evento para ver quais produtos não chegariam e antes de que data pedir.",
        "Abrem a linha dos cadernos e leem que um evento ativo afeta o cálculo.",
      ],
      outcome: "Os 8 dias de temporada caem dentro dos 27 que o pedido cobre (20 de entrega e os 7 dias de frequência de pedido que o app supõe). Nesses dias se vende 30 × 1,5 = 45 a mais por dia: 360 unidades a mais, e a demanda sobe de 810 para 1.170. A sugestão sobe 360 unidades sem mexer na previsão salva.",
    },
    {
      title: "Um lançamento sem histórico",
      business: "Distribuidora de cosméticos",
      situation: "Chega um creme novo. Ele se parece com dois cremes que vendem 12 e 20 por dia, mas esperam 25% a menos. Sem histórico, o produto aparece como **Sem dados**.",
      steps: [
        "Carregam o estoque do creme novo em **Estoque**.",
        "Em **Análise**, **Demanda comprometida**, procuram **Previsão por analogia (produtos novos)** e clicam em **Definir analogia**.",
        "Escrevem o código novo, os dois códigos de referência, fator 0,75 e a data de lançamento. Salvam com **Salvar analogia**.",
        "Abrem a linha e leem de onde sai o número.",
      ],
      outcome: "A demanda fica em (12 × 0,75 + 20 × 0,75) ÷ 2 = 12 por dia. O produto passa a ter sinal e quantidade, com a marca **Por analogia**. Quando tiver modelo próprio, a analogia sai sozinha e fica no registro.",
    },
    {
      title: "A frota que comprou com antecedência",
      business: "Peças para veículos pesados",
      situation: "Um filtro vende 6 unidades nos 15 dias que o fornecedor leva, com muitos dias em zero. Uma transportadora anuncia 40 unidades para daqui a 10 dias e a probabilidade de que compre é de 75%. Há 10 em estoque, a margem de segurança é 5, nada está a caminho e o app supõe 7 dias de frequência de pedido (se cobrem 22).",
      steps: [
        "Em **Estoque**, **Análise**, **Demanda comprometida**, clicam em **Adicionar compromisso**: produto, data, 40 unidades, cliente e 75%.",
        "Abrem a linha do filtro e veem o compromisso citado no detalhamento.",
        "Se o **Painel de compras** avisa que o produto é intermitente, revisam a quantidade com o vendedor da conta antes de aprovar.",
        "Quando o cliente retira, clicam em **Marcar como cumprido** no compromisso.",
      ],
      outcome: "O compromisso soma 40 × 0,75 = 30 unidades. A venda normal nos 22 dias é 6 ÷ 15 × 22 = 8,8. A necessidade passa de 8,8 + 5 - 10 = 3,8 (pedem-se 4) para 8,8 + 30 + 5 - 10 = 33,8 (pedem-se 34), e o sinal passa de Pedir em breve para Pedir JÁ. Sem o compromisso, a previsão não tinha como saber.",
    },
    {
      title: "Acreditamos ou não acreditamos?",
      business: "Atacado de mercearia, dois compradores",
      situation: "Um comprador desconfia da previsão semanal e continua usando a planilha dele. Ainda não há vendas posteriores para comparar.",
      steps: [
        "Abrem **Previsão vs. realidade**, escolhem a execução e clicam em **Fazer o teste** com 4 semanas ocultas.",
        "Quando termina, escolhem o teste em **Execução** e leem o veredito: 4.400 unidades previstas contra 5.000 vendidas, com 900 de diferença somada.",
        "Clicam nas primeiras linhas de **Por produto (os que mais erraram, primeiro)** e veem que erram os produtos de uma linha que cresceu.",
        "Enviam as vendas mais recentes, treinam de novo e repetem o teste.",
      ],
      outcome: "O WAPE é 900 ÷ 5.000 = 18%: estão acertando. O viés é (4.400 - 5.000) ÷ 5.000 = -12%: tendem a ficar aquém. A conversa passa de «não acredito» para «vamos revisar esta linha».",
    },
  ],
  mistakes: [
    {
      wrong: "Ler a linha Provável como se fosse exatamente o que vai vender.",
      instead: "Leia a linha junto com a faixa. A linha é a venda esperada; a faixa diz o quanto ela pode se afastar.",
    },
    {
      wrong: "Aumentar em 50% a previsão de um produto o mês inteiro por causa de uma promoção de três dias.",
      instead: "Coloque no ajuste só os três dias. O StockAI distribui o efeito pelos dias que ele realmente cobre.",
    },
    {
      wrong: "Registrar o mesmo evento e também um ajuste manual pela mesma causa.",
      instead: "Escolha um. Os dois se multiplicam entre si e você acabaria contando a promoção duas vezes.",
    },
    {
      wrong: "Excluir um pico que se repete todos os anos, como dezembro.",
      instead: "Os picos que se repetem são sazonalidade e o modelo precisa vê-los. Exclua só o que não vai acontecer de novo.",
    },
    {
      wrong: "Julgar a previsão com duas semanas de vendas.",
      instead: "Espere ter mais pontos comparados ou faça um teste histórico. Com menos de 5 pontos o StockAI também não dá veredito.",
    },
    {
      wrong: "Aprovar um Plano de demanda e esperar que as sugestões de compra mudem.",
      instead: "O Plano de demanda é um registro. Para mover as compras use ajustes, eventos, compromissos ou um Consenso publicado.",
    },
  ],
  tryIt: [
    {
      task: "Com os dados de exemplo (botão **▶ Testar com dados de exemplo** em **Minhas vendas**), abra **Previsões** e escolha SKU-001, Aceite de Oliva 1L. Leia os três cartões.",
      check: "O cartão **Até quando dura o seu estoque** fala de um fornecedor que leva 10 dias e **O que pedir** traz uma quantidade maior que zero.",
    },
    {
      task: "Mude para **Visão técnica**, abra a aba **Métricas** e procure as linhas que começam com «Referência».",
      check: "Nenhuma referência leva a etiqueta **MELHOR**, mesmo que alguma tenha pouco erro. Os modelos estão ordenados por **Custo**.",
    },
    {
      task: "Em **Estoque**, abra a linha de SKU-001, anote a quantidade a pedir e salve um ajuste de +20% por Promoção, a partir de hoje e por duas semanas.",
      check: "Em **Ajustes à previsão** aparece o ajuste com o seu nome, +20% e Promoção, e a quantidade a pedir subiu. Salve outro ajuste com 0 nas mesmas datas e ela volta ao número anterior.",
    },
    {
      task: "Em **Cenários**, antes de simular qualquer coisa, clique no exemplo **Fornecedor 7 dias atrasado** e depois em **Serviço a 99%**.",
      check: "O resultado compara **Plano atual** e **Cenário**. De volta a **Estoque**, as quantidades são as mesmas de antes: simular não mudou nada.",
    },
    {
      task: "Abra **Previsão vs. realidade** com a execução de exemplo e clique em **Fazer o teste** com o valor que já vem. (Em uma conta de teste há lugar para ele.)",
      check: "Em **Histórico** aparece uma execução com a marca **Teste histórico**. Quando termina e você a escolhe em **Execução**, vê um veredito com o percentual de erro.",
    },
  ],
  faq: [
    {
      q: "Posso escolher com qual modelo um produto é comprado?",
      a: "Não. Na **Visão técnica** você pode olhar a curva de outro modelo no gráfico, mas a compra sai do modelo escolhido pelo custo. Se um número não convence, corrija com um ajuste, que fica registrado e é medido.",
    },
    {
      q: "Por que o ponto de pedido da aba Estoque de Previsões não bate com o de Estoque?",
      a: "O de Previsões foi calculado no treinamento. O de **Estoque** é recalculado com o prazo de entrega, a frequência de pedido, os eventos e os ajustes de hoje. Para comprar, vale o de Estoque.",
    },
    {
      q: "Um ajuste manual treina o modelo de novo?",
      a: "Não. A previsão salva fica como está. O ajuste é aplicado por cima, na quantidade sugerida, e o detalhamento o cita.",
    },
    {
      q: "Enviei vendas novas. A previsão se atualiza sozinha?",
      a: "Não. Aparece **Atualizar com as vendas novas**, que cria uma previsão nova com os mesmos modelos, ou você pode treinar de novo em **Minhas vendas**. A previsão anterior não é alterada.",
    },
    {
      q: "O que faço com um produto que ficou fora da previsão?",
      a: "Veja o motivo no aviso de **Estoque**. Se diz que tem poucos registros (são necessários pelo menos 20), espere ter mais histórico e use uma analogia enquanto isso.",
    },
    {
      q: "Quem pode ver e quem pode mudar?",
      a: "Todas as funções veem previsões, comparações, cenários e Impacto. Ajustar, excluir períodos, fazer testes históricos, salvar cenários, arquivar e restaurar é para analistas e administradores. O **Consenso** é publicado por um administrador ou um aprovador designado.",
    },
  ],
  questions: [
    {
      q: "Seu fornecedor leva 13 dias e você pede a cada 7, então o pedido cobre 20 dias. Você ajusta +20% a previsão de um produto só para 5 desses dias. Quanto sobe a demanda usada para calcular o pedido?",
      options: ["5%", "20%", "4%", "25%"],
      why: "O ajuste conta só nos dias que cobre, dentro dos 20 que o pedido cobre: 5 ÷ 20 × 20% = 5%. Os outros 15 dias são normais.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Previsão vs. realidade mostra WAPE de 16% e viés de +18%, com 30 pontos comparados. Como você lê isso?",
      options: [
        "Acerta bastante, mas exagera de forma sistemática: há risco de excesso de estoque",
        "Não acerta: é preciso apagar a execução e começar do zero com outros dados",
        "Fica aquém: há risco de faltar produto nos próximos pedidos",
        "Ainda não dá para julgar porque faltam pontos para comparar",
      ],
      why: "Até 20% de WAPE é «estão acertando». O viés maior que +10% diz que tende a exagerar. As duas coisas podem ser verdade ao mesmo tempo.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "Um teste histórico terminou e um colega teme que as compras de amanhã saiam dele, porque foi calculado com dados incompletos. O que você diz?",
      options: [
        "Que um teste histórico nunca é usado para planejar nem para o semáforo",
        "Que é preciso arquivá-lo logo para que o semáforo não o pegue",
        "Que será usado só se nenhuma outra execução foi treinada esta semana",
        "Que será usado apenas nos produtos da classe C",
      ],
      why: "O teste histórico existe para medir. Fica marcado e o planejamento sempre o ignora, esteja ativo ou arquivado.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "Na próxima semana chega um produto sem nenhuma venda anterior, parecido com outros dois que você já vende. O que fazer para que tenha uma quantidade sugerida?",
      options: [
        "Definir uma analogia com esses dois produtos e carregar o estoque dele",
        "Enviar um arquivo com vendas inventadas dos últimos três meses",
        "Esperar 20 períodos sem fazer nada, porque não há outra forma",
        "Copiar a ficha de um dos produtos parecidos e trocar o código",
      ],
      why: "A analogia usa a previsão dos produtos parecidos, com um fator. Sem o estoque registrado, o semáforo não pode dar sinal mesmo que a analogia exista.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Um comprador ajustou +10% um produto do dia 1 ao 30. Depois foi publicado um Consenso de -5% para esse produto do dia 10 ao 20. O que se aplica?",
      options: [
        "O Consenso do dia 10 ao 20 e o ajuste do comprador nos demais dias",
        "Os dois ao mesmo tempo durante o mês todo, um por cima do outro",
        "Só o ajuste do comprador, porque foi feito primeiro",
        "Nenhum dos dois, até alguém resolver a diferença",
      ],
      why: "O Consenso publicado substitui o ajuste manual só nas datas que cobre. Aplicar os dois contaria a mesma opinião duas vezes.",
      more: "/docs/tutorial-datos-y-analisis/consenso",
    },
    {
      q: "Na Semana Santa a sua loja toda vende mais e você quer que os pedidos desta semana já considerem isso. O que você usa?",
      options: [
        "Um evento em Eventos e temporadas, com as datas e o multiplicador",
        "Uma regra de Promoção em Cenários, salva com o nome do feriado",
        "Uma exclusão de período atípico com as datas da Semana Santa",
        "Uma versão do Plano de demanda aprovada antes do feriado",
      ],
      why: "O evento entra na quantidade sugerida quando cai dentro do período que o pedido cobre (prazo de entrega mais frequência de pedido). Cenários só simula, excluir é para algo que já aconteceu e o Plano de demanda é um registro.",
      more: "/docs/tutorial-datos-y-analisis/escenarios",
    },
  ],
}
