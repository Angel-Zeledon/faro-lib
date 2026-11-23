import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Preparar um arquivo de vendas que o app consiga ler sem perguntas desnecessárias.",
    "Decidir bem o que fazer com devoluções, linhas repetidas, datas duvidosas e várias lojas.",
    "Escolher o detalhe (diário, semanal ou mensal), o prazo e a velocidade do treinamento de acordo com o seu histórico.",
    "Saber o que acontece enquanto o app treina e o que você pode adiantar nesse tempo.",
    "Manter a previsão em dia com vendas novas sem encher a cota de previsões salvas.",
  ],
  sections: [
    {
      title: "Preparar o arquivo",
      body: [
        "Um histórico de vendas é uma lista que diz qual produto foi vendido, em que dia e quantas unidades. A primeira linha traz os nomes das colunas e cada linha abaixo é um único produto em uma única data. As três colunas obrigatórias são a data, o código do produto (também chamado de SKU, o código com que você o identifica) e a quantidade vendida em unidades, não em dinheiro. O arquivo precisa no mínimo dessas três colunas.",
        "As demais colunas são opcionais: loja, estoque, prazo de entrega, preço, custo e promoções. Você pode deixá-las ou apagá-las. Se o seu arquivo traz a coluna de estoque, o seu estoque também é atualizado.",
        "O tamanho máximo do arquivo depende do plano: 25 MB no Free, 100 MB no Pro e 500 MB no Max. Em uma conta de teste de 24 horas são 100 MB.",
      ],
      steps: [
        "Entre em **Minhas vendas** e abra o guia que fica abaixo da área de envio. Ali estão as colunas **Obrigatórias** e **Opcionais**.",
        "Clique em **Baixar modelo CSV** ou **Baixar modelo Excel (.xlsx)** e compare com o que o seu sistema exporta.",
        "Exporte suas vendas com todo o histórico que tiver. Com 20 datas de um mesmo produto já dá para treinar; com uns 6 meses a sugestão de compra fica confiável.",
        "Arraste o arquivo para a área de envio ou clique para escolhê-lo.",
      ],
      tip: "Use nas vendas o mesmo código de produto que você usa no estoque. Se de um lado está 00123 e do outro 123, o app não consegue unir a demanda com o estoque.",
      warn: "Um arquivo de estoque (quanto há hoje) não é um histórico de vendas. Se você o envia aqui, o app avisa e oferece **Ir para a importação de estoque**.",
    },
    {
      title: "Datas e códigos: o que o app corrige e o que ele pergunta",
      body: [
        "O app lê o seu arquivo e mostra **Foi assim que lemos seu arquivo**. Muitas coisas ele corrige sozinho e anota em **O que fizemos por você**: ignora linhas de título e de totais, converte datas que vinham como número do Excel, mantém os zeros no início dos códigos, remove espaços sobrando e, se o seu arquivo traz um mês por coluna, transforma em linhas. O seu arquivo original não é alterado. Com **Usar meu arquivo exatamente como está** você desfaz essas correções.",
        "Quando há duas leituras possíveis, ele pergunta. O caso mais delicado é a data: 03/04/2026 pode ser 3 de abril ou 4 de março. Se algum dia passa de 12 no seu arquivo, o app já sabe a ordem e não pergunta. Se todas as datas servem das duas formas, ele pede para escolher entre **Dia/mês/ano (31/12/2025)** e **Mês/dia/ano (12/31/2025)**. Escolher errado não dá erro: move as vendas de mês e a previsão sai torta sem aviso.",
        "Ele também pergunta quando o mesmo código aparece escrito de várias formas, por exemplo SKU-1 e sku-1. Se for o mesmo produto, una os dois: senão a história dele fica partida em pedaços e nenhum tem dados suficientes.",
      ],
      tip: "Se você pode escolher o formato no seu sistema, exporte as datas como 2026-01-31. Essa forma não tem duas leituras.",
    },
    {
      title: "Problemas do arquivo: três tipos",
      body: [
        "Primeiro tipo, os que não têm conserto: o arquivo está vazio, não há coluna de data, não há números, todas as linhas têm a mesma data, a coluna de produto muda em cada linha (é um número de nota), todas as vendas são zero ou nenhum produto chega a 20 períodos. Você verá **Este arquivo não pode gerar uma previsão**, com o motivo. Não existe um botão para continuar mesmo assim: corrija a coluna escolhida ou envie outro arquivo com **Enviar outro arquivo**.",
        "Segundo tipo, os que você decide: aparecem em **Você precisa decidir algo antes de continuar**, cada um com suas opções e o que acontece com cada uma. São, entre outros, quantidades negativas, várias linhas do mesmo produto no mesmo dia, datas anteriores ao ano 2000 ou a mais de 365 dias no futuro, 30 dias ou mais em que nenhum produto vendeu nada, quantidades que parecem um acumulado, quantidades que parecem dinheiro e 10% ou mais de quantidades vazias. A opção marcada como **recomendado** é a mais comum, mas só você sabe o que aconteceu. Enquanto faltar uma resposta, o botão de continuar fica desligado.",
        "Terceiro tipo, os avisos: não impedem o treinamento. Por exemplo, vendas muito fora do normal, produtos com menos de 20 períodos (terão uma previsão mais simples) ou a falta de uma coluna de estoque, porque sem ela um dia sem vendas não se distingue de um dia sem produto.",
      ],
      tip: "Antes de enviar um CSV, o navegador confere e mostra as linhas ruins pelo número. Se mais de 20% das datas ou das quantidades estiverem erradas, ou mais de 10% das linhas tiverem outro número de colunas, o arquivo é recusado sem ser enviado. Com menos, ele avisa e segue.",
    },
    {
      title: "Devoluções, linhas repetidas e várias lojas",
      body: [
        "Uma devolução costuma vir como quantidade negativa. Você tem três opções: subtrair das vendas do mesmo dia e produto (a recomendada; se um dia tem mais devoluções que vendas, fica em 0), ler como 0, ou eliminar essas linhas. Subtrair é o correto quando a devolução pertence a esse mesmo dia.",
        "Várias linhas do mesmo produto no mesmo dia podem significar duas coisas. Se o seu sistema exporta uma linha por venda, é preciso somá-las. Se cada linha nova corrige a anterior, fique com a última. Errar aqui dobra a demanda ou a reduz a uma parte.",
        "Se você vende em várias lojas, marque a coluna da filial em **Loja**. Assim duas linhas do mesmo dia em duas filiais não contam como repetidas. O app soma todas as lojas e faz uma única previsão por produto com o total.",
      ],
      steps: [
        "Na etapa **Confirme as colunas**, clique em **Ver todas as colunas (avançado)**.",
        "Procure **Loja** e escolha a coluna da filial. Se você não tem essa coluna, deixe em **Não está no meu arquivo**.",
        "Revise a lista de pontos a decidir: ao escolher a loja, o arquivo é conferido de novo.",
        "Clique em **Está certo, continuar →**.",
      ],
      warn: "O app não faz uma previsão diferente por filial: ele prevê o total de cada produto.",
    },
    {
      title: "Detalhe: diário, semanal ou mensal",
      body: [
        "O detalhe é de quanto em quanto tempo a venda é resumida. O app olha a distância entre as datas diferentes do seu arquivo: se normalmente há um dia, é diário; até 8 dias, semanal; até 35 dias, mensal. Com **Automático (recomendado)** ele treina o detalhe mais fino que os seus dados têm e também os mais grossos que alcancem pelo menos 20 períodos: 20 semanas com vendas para o semanal e 20 meses para o mensal.",
        "Um arquivo mensal não pode ser transformado em diário. Se você pede um detalhe que os seus dados não têm, o app não falha: treina o que dá, igual ao Automático.",
        "As visões diária, semanal e mensal de um mesmo treinamento contam como uma única previsão salva. O app calcula suas compras com a mais fina disponível. Um administrador pode mudar isso em **Minha conta**, em **Com que frequência suas compras são calculadas**; essa mudança afeta as quantidades sugeridas e os alertas da empresa inteira.",
      ],
      tip: "Se alguns produtos são reportados por dia e outros por mês, separe o arquivo ou use o detalhe mais grosso para todos. Misturados, o produto mensal é lido como se vendesse todos os dias e a compra dele sai muito baixa.",
    },
    {
      title: "Prazo, país e velocidade",
      body: [
        "Em **Opções** você escolhe o prazo, isto é, até onde a previsão olha (também se chama horizonte): **4 semanas**, **8 semanas**, **6 meses** ou **Outro prazo**, até 365 dias. Cada detalhe tem seu alcance: o diário chega a 90 dias, o semanal a 26 semanas e o mensal a 12 meses. Se você pede mais, a tela diz até onde vai chegar.",
        "Como guia, planeje até um terço do seu histórico. Se você passa disso, o app não pula a etapa das colunas e mostra um aviso; você pode continuar. Por outro lado, se você configurou o prazo de entrega ou a frequência de pedido de um fornecedor, o app aumenta o prazo quando é preciso: soma os dois, acrescenta 15% de margem e diz isso na tela. Nunca o encurta.",
        "O país serve para os feriados. A velocidade decide quantos modelos competem: um modelo é uma forma de calcular a previsão, e em cada produto vence o que mais acerta em testes com as suas vendas passadas. **Rápido** usa 3, **Equilibrado** 5 e **Mais preciso** 6. O colchão de segurança é medido igual nas três.",
      ],
      tip: "Com um catálogo grande, comece com **Rápido** para conferir se os dados estão certos. Quando confiar no arquivo, repita com **Equilibrado**.",
    },
    {
      title: "Enquanto treina",
      body: [
        "A tela **O sistema está aprendendo** mostra o avanço em três etapas: **Ler e revisar suas vendas**, **Treinar os modelos de previsão** e **Calcular o que e quanto pedir**. Pode levar alguns minutos. Você não precisa ficar olhando: o treinamento continua no servidor, e no alto você verá **Treinando** com a porcentagem enquanto usa outras telas.",
        "Se a sua empresa ainda não tem estoque, a mesma tela oferece **Enquanto treina: envie seu estoque**. Sem estoque a previsão sai, mas o app não consegue dizer quanto pedir.",
        "Se você fica na tela, ao terminar abre **Previsões** com o resultado. Essa previsão passa a ser a que o app inteiro usa. Se o cálculo falha, a tela diz por quê, e **Tentar novamente** reaproveita o arquivo que você já enviou. Se o app pulou a etapa das colunas porque as reconheceu, **Alterar colunas** permite voltar.",
      ],
      warn: "Cada treinamento gasta um do dia: 1 no Free, 10 no Pro e 40 no Max; em uma conta de teste, 1. Os dados de exemplo também gastam um.",
    },
    {
      title: "Manter em dia e cuidar da cota",
      body: [
        "Quando você tiver vendas novas, entre em **Fontes de dados**, abra o seu arquivo e use **Atualizar arquivo**. **Adicionar vendas** soma os dias novos, atualiza um dia que já estava e não apaga nada. **Substituir tudo** é para um arquivo corrigido com todo o histórico; o arquivo anterior fica guardado à parte.",
        "Depois, em **Previsões** aparece **Atualizar com as vendas novas**: faz uma previsão nova com os modelos que já aprenderam, sem treinar de novo e sem gastar um treinamento do dia. Se as vendas novas chegam longe demais de onde o treinamento terminou, ou se o ritmo das datas mudou, será preciso treinar de novo. Você também pode programar: **Configurações**, **Automação**, **Tarefas agendadas** (só administradores). Se não há vendas novas, a execução não treina e isso fica anotado.",
        "As previsões salvas têm um teto por plano: 3 no Free, 20 no Pro, 100 no Max e 2 em uma conta de teste. Contam as ativas, inclusive as que ficaram configuradas pela metade, e uma previsão feita com **Atualizar com as vendas novas** conta à parte. Para liberar cota, abra **Histórico** e use **Arquivar**: nada é apagado e você pode **Restaurar** quando quiser. Uma previsão arquivada precisa ser restaurada antes de ser treinada de novo. As tarefas agendadas arquivam sozinhas as suas execuções anteriores.",
      ],
      tip: "Se uma execução tem visão diária e semanal, arquive as duas: a cota é liberada quando nenhuma das visões fica ativa.",
    },
  ],
  examples: [
    {
      title: "Quais visões saem de cada arquivo",
      situation: "Quatro empresas enviam arquivos diferentes com **Automático (recomendado)**. A regra: o detalhe próprio do arquivo sempre sai; um mais grosso sai se o histórico tem pelo menos 20 dos seus períodos.",
      table: {
        head: ["Arquivo", "Semanas aprox.", "Meses", "Visões que saem"],
        rows: [
          ["Diário, 90 dias (jan a mar)", "13", "3", "Diária"],
          ["Diário, 15 meses (dados de exemplo)", "65", "15", "Diária e semanal"],
          ["Semanal, 120 semanas", "120", "28", "Semanal e mensal"],
          ["Mensal, 24 meses", "não se aplica", "24", "Mensal"],
        ],
      },
      steps: [
        "90 dias são umas 13 semanas: menos de 20, então não há visão semanal. Mensal também não.",
        "15 meses são umas 65 semanas: passa de 20, há visão semanal. 15 meses é menos de 20, não há mensal.",
        "O arquivo semanal não pode dar visão diária. 120 semanas são uns 28 meses: passa de 20, há mensal.",
        "O arquivo mensal só pode dar mensal.",
      ],
      result: "Cada empresa gasta uma única previsão salva, mesmo que a segunda e a terceira recebam duas visões.",
    },
    {
      title: "O prazo em passos de cada detalhe",
      situation: "O prazo é escolhido em dias e o app o converte em passos: dias divididos por 1, 7 ou 30, arredondado para cima. Mínimo de 2 passos; máximo de 90 dias, 26 semanas ou 12 meses.",
      table: {
        head: ["Você escolhe", "Dias", "Diário", "Semanal", "Mensal"],
        rows: [
          ["4 semanas", "28", "28", "4", "2"],
          ["8 semanas", "56", "56", "8", "2"],
          ["6 meses", "180", "90", "26", "6"],
        ],
      },
      steps: [
        "4 semanas no mensal: 28 dividido por 30 é menos de 1, arredonda para 1 e o mínimo sobe para 2.",
        "8 semanas no mensal: 56 dividido por 30 é 1,87, arredonda para 2.",
        "6 meses no diário: 180 passa do máximo, fica em 90 dias.",
        "6 meses no semanal: 180 dividido por 7 é 25,7, arredonda para 26, exatamente o máximo.",
      ],
      result: "Se você precisa olhar 6 meses, o detalhe diário não chega: use semanal ou mensal. A tela avisa quando você escolhe.",
    },
    {
      title: "Três formas de tratar uma devolução",
      situation: "Um produto tem estas linhas: segunda vendeu 12 e devolveram 2; terça só houve uma devolução de 4; quarta vendeu 9. As linhas do mesmo dia são somadas.",
      table: {
        head: ["Opção", "Segunda", "Terça", "Quarta", "Total"],
        rows: [
          ["Subtrair do mesmo dia (recomendado)", "10", "0", "9", "19"],
          ["Ler os negativos como 0", "12", "0", "9", "21"],
          ["Eliminar as linhas negativas", "12", "sem linha", "9", "21"],
        ],
      },
      steps: [
        "Subtrair: segunda 12 menos 2 são 10. Terça 0 menos 4 daria negativo, fica em 0. Total 10 + 0 + 9 = 19.",
        "Ler como 0: a devolução de segunda não conta, ficam 12. Total 12 + 0 + 9 = 21.",
        "Eliminar: segunda 12, a terça some do histórico, quarta 9. Total 21 e uma data a menos.",
      ],
      result: "Subtrair é o mais próximo do que de fato foi consumido. As outras duas deixam a demanda 2 unidades acima em apenas três dias.",
    },
    {
      title: "Três filiais no mesmo dia",
      situation: "Em 5 de junho um produto vendeu 10 no Centro, 4 no Norte e 2 no Sul. O arquivo traz uma linha por filial.",
      steps: [
        "Com a coluna escolhida em **Loja**: o app entende três filiais e soma 10 + 4 + 2 = 16.",
        "Sem **Loja**, escolhendo somar as linhas do mesmo dia: também 16.",
        "Sem **Loja**, escolhendo ficar com a última linha: só resta a do Sul, 2.",
        "A diferença: 16 menos 2 são 14 unidades que somem nesse dia.",
      ],
      result: "Com várias filiais, marque **Loja**. Ficar com a última linha apagaria 14 das 16 unidades vendidas.",
    },
  ],
  cases: [
    {
      title: "A padaria que anota as devoluções",
      business: "Padaria com entrega para 30 lojas de bairro, 45 produtos, plano Free",
      situation: "O sistema dela exporta vendas por dia e, no dia seguinte, as devoluções de pão como quantidades negativas. Tem 8 meses de história e compra farinha toda semana.",
      steps: [
        "Em **Minhas vendas** arrasta o arquivo. O app mostra que há quantidades negativas em **Você precisa decidir algo antes de continuar**.",
        "Como o sistema anota a devolução com a data do dia seguinte, muda o relatório para sair com a data da venda e exporta outra vez.",
        "Com o arquivo corrigido, escolhe subtrair as devoluções das vendas do mesmo dia.",
        "Em **Opções** deixa **4 semanas** e **Automático (recomendado)**, e escolhe o país para os feriados.",
        "Clica em **Está certo, continuar →** e, enquanto treina, envia o estoque.",
      ],
      outcome: "A demanda que o app vê é o pão que de fato foi consumido. Com 8 meses diários saem as visões diária e semanal, e ela gasta uma das suas 3 previsões salvas.",
    },
    {
      title: "Peças que chegam de navio",
      business: "Importadora de autopeças, 900 produtos, plano Pro",
      situation: "O fornecedor principal demora 75 dias e o pedido é feito uma vez por mês. O comprador tinha escolhido 8 semanas e não entendia por que o app falava de mais dias.",
      steps: [
        "No cadastro do fornecedor ele tem **Prazo de entrega (dias)** em 75 e **Frequência de pedido (dias)** em 30.",
        "Em **Opções** deixa 8 semanas, que são 56 dias. A tela avisa que vai ampliar o horizonte: 75 + 30 são 105 dias e, com a margem, 121.",
        "Escolhe **Semanal** porque tem 3 anos de história e se interessa mais pela tendência do que por cada dia.",
        "O app treina 18 semanas, que cobrem os 121 dias.",
      ],
      outcome: "O pedido de hoje é calculado com uma previsão que alcança até a chegada do próximo navio, e não com 56 dias que ficavam curtos no meio do caminho.",
    },
    {
      title: "Quatro lojas de roupa, um só arquivo",
      business: "Rede de roupas com 4 lojas e compras centralizadas, 700 produtos, plano Pro",
      situation: "O arquivo traz uma linha por loja, produto e dia. No primeiro envio o app perguntou por linhas repetidas e alguém escolheu ficar com a última.",
      steps: [
        "O comprador vê em **Previsões** que uma camiseta que vende umas 16 por dia aparece com 3.",
        "Em **Minhas vendas** abre **Usar um arquivo já enviado**, escolhe o arquivo e clica em **Usar**.",
        "Clica em **Ver todas as colunas (avançado)** e marca a coluna da filial em **Loja**. A pergunta das linhas repetidas some.",
        "Treina de novo e arquiva no **Histórico** a previsão errada.",
      ],
      outcome: "Cada produto tem o total das quatro lojas e a previsão ruim deixa de ocupar cota, sem ser apagada.",
    },
    {
      title: "A papelaria com meses em colunas",
      business: "Papelaria atacadista, 80 produtos, plano Free",
      situation: "O sistema dela só entrega uma tabela mensal: os produtos em linhas e os meses em colunas, sem o ano. Tem 34 meses.",
      steps: [
        "Envia o Excel como está. O app reconhece que cada coluna é um mês e pergunta de que ano são.",
        "Responde a pergunta e confere em **O que fizemos por você** que as colunas viraram linhas.",
        "Deixa **Automático (recomendado)**: os dados são mensais, então sai a visão mensal.",
        "Em **Outro prazo** escolhe 6 meses, menos de um terço dos 34 que tem.",
      ],
      outcome: "Consegue uma previsão mensal sem refazer a tabela à mão. Para a volta às aulas é suficiente; se um dia quiser ver semanas, precisa exportar vendas por data.",
    },
    {
      title: "O atacadista que roda sozinho toda manhã",
      business: "Atacadista de mercearia, 640 produtos, plano Pro",
      situation: "O sistema dele exporta o acumulado do mês e em fevereiro se perderam 34 dias de dados por uma troca de servidor. Além disso, ninguém se lembra de atualizar a previsão.",
      steps: [
        "Ao enviar, o app diz que as quantidades parecem um acumulado. Escolhe converter para venda por período.",
        "Também avisa do trecho sem nenhuma venda. Como a empresa vendeu e os dados se perderam, deixa a lacuna como está em vez de preencher com 0.",
        "Com a previsão pronta, o administrador abre **Configurações**, **Automação**, **Tarefas agendadas**, escolhe a frequência e marca **Modo rápido diário**.",
        "Clica em **Salvar programação**. Toda manhã o arquivo é pego da pasta conectada e, se há vendas novas, a previsão avança.",
      ],
      outcome: "O modelo não aprende uma queda que nunca aconteceu e a previsão se move sozinha. Os dias sem dados novos ficam em **Últimas execuções programadas** com o seu motivo.",
    },
  ],
  mistakes: [
    { wrong: "Escolher o número da nota como produto. Cada produto teria uma única venda e não há o que aprender.", instead: "Escolha a coluna que se repete em muitas linhas: o código ou o nome do item." },
    { wrong: "Usar a coluna de vendas em dinheiro como quantidade. O app pediria milhares de unidades.", instead: "Escolha a coluna de unidades. Se o arquivo só traz dinheiro, exporte de novo com unidades." },
    { wrong: "Preencher com 0 um mês que não foi exportado. O modelo aprende que o catálogo inteiro desabou.", instead: "Consiga os dados que faltam. Se eles não existem, deixe a lacuna exatamente como está." },
    { wrong: "Enviar só o último mês com **Substituir tudo**. O histórico fica reduzido a esse mês.", instead: "Para dias novos use **Adicionar vendas**. **Substituir tudo** é só para o histórico completo." },
    { wrong: "Planejar 6 meses com 5 meses de história. Os números parecem exatos, mas não são confiáveis.", instead: "Planeje até um terço do que você tem: com 5 meses, umas 7 semanas." },
    { wrong: "Escolher qualquer opção para tirar a pergunta das datas ou das linhas repetidas.", instead: "Abra o arquivo e olhe três linhas reais. Cada opção diz o que acontece se você errar." },
  ],
  tryIt: [
    {
      task: "Em **Minhas vendas**, clique em **Baixar modelo CSV**. Abra o arquivo, troque as duas primeiras quantidades por N/D, salve e envie.",
      check: "Aparece **Não foi possível usar este arquivo** com o grupo **Quantidades não numéricas**, que mostra as linhas 2 e 3. O arquivo não foi enviado.",
    },
    {
      task: "Em **Minhas vendas**, abra **Opções**, escolha **Diário** e depois **6 meses**. Em seguida mude para **Semanal**.",
      check: "Com Diário aparece o aviso de que esse detalhe chega até 3 meses. Com Semanal o aviso some.",
    },
    {
      task: "Com os dados de exemplo já carregados, abra **Usar um arquivo já enviado**, deixe **6 meses** em Opções e clique em **Usar** no demo_ventas.csv. Não continue.",
      check: "O app fica em **Confirme as colunas** e avisa que com 456 dias de histórico recomenda planejar até 152 dias (456 dividido por 3).",
    },
    {
      task: "Abra **Histórico**. Procure o envio não terminado do exercício anterior, clique em **Arquivar** e depois, em **Mostrar**, escolha **Arquivadas**.",
      check: "O envio aparece na lista das arquivadas com o botão **Restaurar**. Não foi apagado e já não ocupa cota.",
    },
    {
      task: "Com um usuário administrador, abra **Automação**, **Tarefas agendadas**, e marque e desmarque **Modo rápido diário** sem salvar.",
      check: "Em **O que acontece em cada execução, nesta ordem** muda o terceiro passo: treinar uma previsão nova ou avançar com os modelos já treinados.",
    },
  ],
  faq: [
    { q: "Posso fechar a aba enquanto treina?", a: "Sim. O treinamento roda no servidor. Se você voltar a **Minhas vendas** enquanto ele segue, verá o avanço real. A única aba que não convém fechar é a que ainda está enviando o arquivo." },
    { q: "Preciso carregar preços e estoque para prever?", a: "Não. Data, produto e quantidade bastam. Para o app sugerir quanto comprar, aí sim é preciso o estoque, e para ver dinheiro é preciso o custo ou o preço." },
    { q: "Os dados de exemplo mudam meu estoque?", a: "Eles carregam vendas fictícias de 14 produtos e estoque desses 14, mas só para os códigos que você ainda não tem. Não sobrescrevem o seu estoque. Gastam um treinamento do dia e ocupam uma previsão salva." },
    { q: "Por que no Histórico aparecem duas linhas do mesmo treinamento?", a: "São as visões dele, por exemplo a diária e a semanal. Para o teto do plano contam como uma única previsão salva." },
    { q: "O que acontece com um produto novo com poucas vendas?", a: "Se tem menos de 20 períodos, recebe uma previsão mais simples e a tela diz isso. Melhora sozinho à medida que acumula vendas." },
    { q: "Arquivar uma previsão apaga os resultados dela?", a: "Não. Ela sai da lista das ativas e deixa de contar para o teto, mas os resultados ficam guardados. Para treiná-la de novo, primeiro restaure." },
  ],
  questions: [
    {
      q: "Seu arquivo traz devoluções como quantidades negativas, com a mesma data da venda. O que você escolhe quando o app pergunta?",
      options: [
        "Subtrair das vendas do mesmo dia e produto",
        "Ler toda quantidade negativa como 0",
        "Eliminar as linhas com quantidade negativa",
        "Trocar o sinal para que somem às vendas",
      ],
      why: "Subtrair deixa a demanda líquida de cada dia. Ler como 0 ou eliminar deixa a demanda acima do que de fato foi consumido, e aí você compra a mais.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "O app diz que há várias linhas do mesmo produto no mesmo dia. Você confere e cada linha é uma venda diferente de uma única loja. O que você escolhe?",
      options: [
        "Somar as linhas do mesmo dia e produto",
        "Ficar só com a última linha do dia",
        "Apagar o produto do arquivo",
        "Marcar a quantidade como se fosse dinheiro",
      ],
      why: "Se cada linha é uma venda, o dia vale a soma: 4 + 3 + 3 são 10. Com a última linha ficariam 3 e você pediria menos de um terço do necessário.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "Seu arquivo é semanal e em Opções você pediu detalhe Diário. O que acontece ao treinar?",
      options: [
        "Treina o semanal, e o mensal se o histórico alcançar, porque o diário não existe nos dados",
        "Divide cada semana por 7 e treina diário",
        "O treinamento falha e você perde um do dia",
        "O app pede que você envie o arquivo em outro formato",
      ],
      why: "Um detalhe mais fino que o dos seus dados não pode ser inventado. O app não falha: volta ao que dá para treinar, igual ao Automático.",
      more: "/docs/conceptos/granularidad",
    },
    {
      q: "Você está no Free e o app diz que chegou ao máximo de 3 previsões ativas. Como continuar sem perder nada?",
      options: [
        "Você arquiva no Histórico uma que já não usa, com todas as visões, e tenta de novo",
        "Você apaga o arquivo de vendas mais antigo em Fontes de dados",
        "Você espera até amanhã, porque o teto reinicia todo dia",
        "Você cria outro usuário, porque cada um tem o próprio teto",
      ],
      why: "O teto conta as previsões ativas da empresa. Arquivar libera a cota e conserva os resultados. O teto que reinicia todo dia é o dos treinamentos, não este.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "É 1º de julho e o seu sistema exporta um arquivo só com as vendas de junho. Como você as incorpora?",
      options: [
        "Atualizar arquivo com Adicionar vendas, e depois Atualizar com as vendas novas",
        "Atualizar arquivo com Substituir tudo, e depois treinar",
        "Enviar como arquivo novo e treinar com um único mês",
        "Repetir um envio anterior, que busca junho por conta própria",
      ],
      why: "Adicionar vendas soma os dias novos sem apagar o que havia. Substituir tudo deixaria só junho. Depois, a previsão avança com os modelos já treinados.",
      more: "/docs/tutorial-datos-y-analisis/archivos",
    },
    {
      q: "Você escolheu 8 semanas e a tela avisa que vai ampliar o horizonte por um fornecedor que demora 60 dias e a quem você pede a cada 30. Por quê?",
      options: [
        "Porque 60 + 30 são 90 dias e, com 15% de margem, 8 semanas não bastam",
        "Porque 8 semanas é menos do mínimo que o seu plano permite",
        "Porque o detalhe diário sempre chega a 90 dias",
        "Porque o histórico é curto demais para 8 semanas",
      ],
      why: "O pedido de hoje precisa durar até chegar o próximo: 90 dias mais a margem, 104 dias. O app aumenta o prazo quando é preciso e nunca o encurta.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
