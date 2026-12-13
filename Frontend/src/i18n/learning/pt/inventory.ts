import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    'Escolher a forma certa de carregar o estoque: uma linha, o editor rápido, um arquivo, uma contagem física ou uma sincronização.',
    'Saber o que o StockAI faz quando falta a um produto o estoque, o custo ou os dias de entrega.',
    'Preparar um arquivo de estoque e revisar a pré-visualização sem surpresas.',
    'Reconhecer de onde veio cada valor (seu, do seu arquivo, de uma regra, aprendido ou estimado) e o que conta como a caminho.',
    'Contar o depósito, registrar saídas, desfazer um envio errado e entender o freio de segurança de uma sincronização.',
  ],
  sections: [
    {
      title: 'Os três dados que movem a sugestão',
      body: [
        'A previsão diz quanto você vai vender. Para dizer o que pedir, o StockAI precisa de mais três dados de cada produto: o estoque (as unidades que você tem hoje, sem o que está a caminho), os dias de entrega (quanto o fornecedor demora desde o pedido até a mercadoria estar no seu depósito) e o custo (o que você paga por unidade, não o seu preço de venda).',
        'Sem estoque registrado, o produto fica em **Sem dados**: não há sinal nem quantidade. Sem dias de entrega há sinal, mas calculado sobre 15 dias supostos e marcado como estimado. Sem custo, o sinal e a quantidade são calculados do mesmo jeito, mas o produto fica fora de tudo o que se mede em dinheiro, como **Valor do estoque**.',
        'Zero e "sem registro" não são a mesma coisa. Zero quer dizer "contei e não há": se o produto vende, o StockAI o pede com urgência. Sem registro quer dizer "ninguém me informou".',
      ],
      warn: 'Não carregue zeros para preencher. Um zero inventado coloca o produto em **Pedir JÁ** mesmo com a prateleira cheia.',
    },
    {
      title: 'Carregar à mão: uma linha ou muitas',
      body: [
        'Para um produto, abra **Estoque**, aba **Todos os produtos**, e toque no lápis (**Editar**). Ali você muda nome, categoria, unidade, código de barras, estoque, fornecedor, dias de entrega, mínimo por pedido, preços e o nível de serviço (a "Segurança para não ficar sem produto": quão protegido você quer estar contra uma falta).',
        'Para muitas linhas use **Atualizar estoque**. É uma tabela com três campos por produto: **Estoque atual**, **Dias de entrega** e **Fornecedor**.',
      ],
      steps: [
        'Em **Estoque**, toque em **Atualizar estoque** (o analista e o administrador veem esse botão).',
        'Digite os valores. Um ponto âmbar marca cada linha com alterações não salvas.',
        'Pressione Enter para salvar essa linha e descer para a próxima, ou Esc para descartá-la.',
        'Para salvar tudo junto, toque em **Salvar N alterações**. Se houver várias páginas, o que você mudou nas outras também é salvo.',
        'Volte a **Todos os produtos** e confirme que o sinal e a cobertura mudaram como você esperava.',
      ],
      tip: 'O formulário de uma linha vem preenchido com os valores em uso, inclusive os aprendidos ou supostos. O que você não tocar não é salvo como seu.',
      warn: 'A lixeira (**Excluir**) apaga o registro de estoque do produto em todos os depósitos e não pode ser desfeita. O produto continua na previsão, mas volta para **Sem dados**.',
    },
    {
      title: 'Carregar com um arquivo CSV ou Excel',
      body: [
        'Em **Mais ações → Importar estoque (CSV)**, ou em **Configurar estoque**, você envia o arquivo como o seu sistema exporta (.csv, .txt, .xlsx, .xlsm ou .xls). Só o código do produto é obrigatório. O StockAI reconhece nomes como Codigo, Stock, Unit Cost ou Lead time, com ou sem acentos, e separadores de vírgula ou ponto e vírgula. Esses nomes equivalentes se chamam alias. Se um nome em português não for reconhecido, você o atribui na tela.',
        'Antes de gravar qualquer coisa você vê a pré-visualização: qual coluna foi lida como qual dado, quantas linhas estão prontas, quantas têm problemas e as primeiras linhas como ficariam. Um importador só adiciona e atualiza: um produto que não vem no arquivo fica como estava.',
        'Se o mesmo produto aparece duas vezes para o mesmo depósito, as duas linhas viram uma e, se trazem o mesmo dado, fica o valor da última.',
      ],
      steps: [
        'Toque em **Escolher arquivo**.',
        'Revise **Foi assim que entendemos suas colunas**. Corrija a que estiver errada ou escolha **Não importar**.',
        'Se o arquivo escreve números como 1.250, responda o que significa o ponto. Sem resposta não é possível importar.',
        'Decida se marca a caixa que evita sobrescrever o que você corrigiu à mão.',
        'Veja **Linhas prontas para importar** e **Linhas com problemas que ficam de fora**, e toque em **Importar (N)**.',
      ],
      tip: 'A caixa que evita sobrescrever o que você corrigiu à mão protege os dias de entrega, o custo, a compra mínima e o nível de serviço que você digitou, e em textos como fornecedor ou categoria só preenche o que está vazio. O estoque é sempre atualizado: é para isso que serve o envio.',
      warn: 'Um produto novo que entra com um arquivo sem coluna de estoque é criado com estoque 0. Se ele vende, vai aparecer em **Pedir JÁ**.',
    },
    {
      title: 'Configurar estoque: comece pelo dinheiro',
      body: [
        '**Configurar estoque** (em **Mais ações**) ordena os produtos aos quais falta algo pelo que vai custar repor a venda deles nos próximos 30 dias. A barra mede dinheiro, não linhas: completar os primeiros costuma cobrir a maior parte da sua compra do mês.',
        'Se falta o custo a um produto, o StockAI ordena com o seu preço de venda e, se este também falta, com um custo estimado a partir dos demais. Cada linha diz qual usou.',
        'Na mesma tela ficam as **Regras do semáforo** (a partir de quando acende Pedir JÁ e a partir de quando sobra) e o **Nível de serviço por classe ABC**. A classe A são os produtos que somam 80% do valor da sua demanda, a B chega a 95% e a C é o resto. O sugerido é 98% para A, 95% para B e 90% para C.',
      ],
      steps: [
        'Em **Comece por estes**, digite o que falta em Estoque, Custo ou Dias de entrega da primeira linha.',
        'Toque em **Salvar** nessa linha.',
        'Continue descendo até que **Acumulado** chegue perto de 80%.',
        'Se quiser, toque em **Aplicar** em uma classe do nível de serviço. Só mudam os produtos que usam o valor de fábrica; os que têm um nível definido por alguém não são tocados.',
      ],
    },
    {
      title: 'De onde veio cada número',
      body: [
        'Para os dias de entrega, o StockAI usa o primeiro que existir nesta lista: o aprendido com as entregas reais desse fornecedor (a partir de 3 recebimentos completos), o que você digitou no produto ou que o seu arquivo trouxe, o da ficha do fornecedor e, se não houver nenhum, 15 dias.',
        'Abra ▶ (**Ver como foi calculado**) em uma linha e veja **Valores por trás deste pedido**. Cada valor traz a sua origem: você configurou, do seu arquivo, regra, aprendido com suas entregas ou estimado. "Estimado" quer dizer que nós definimos o número porque você ainda não nos passou o seu.',
        'A compra mínima (**MOQ**) é um piso: se é preciso pedir 60 e o mínimo é 100, a sugestão é 100. Não é um múltiplo: se é preciso 150 com mínimo 100, a sugestão é 150.',
      ],
      tip: 'Se um fornecedor entrega 200 produtos, digite os dias de entrega uma única vez na ficha dele em **Fornecedores**. Vale para todos os que não têm um valor próprio.',
    },
    {
      title: 'A caminho: o que você já pediu',
      body: [
        'A quantidade sugerida é o ponto de pedido (o que você vende enquanto o pedido chega, mais a margem de segurança) menos o seu estoque e menos o que já está a caminho. Sem essa última subtração ele pediria o mesmo todos os dias até o caminhão chegar.',
        'Conta como a caminho cada linha de um pedido aberto, menos o que já foi recebido. Não importa se você o enviou pelo StockAI ou o baixou e mandou por conta própria. Um pedido marcado **Não chegou** continua contando: quer dizer "ainda não", não "nunca". Só cancelá-lo o tira da conta. Com vários depósitos, as transferências em trânsito contam para o depósito de destino.',
      ],
      tip: 'Se um produto parece pedir pouco, abra **Pedidos** e procure um pedido antigo que ninguém recebeu nem cancelou. Ele está descontando unidades que talvez não venham.',
    },
    {
      title: 'Contar, registrar saídas e os vencidos',
      body: [
        'A **Contagem física** percorre um depósito com o celular, um leitor de códigos ou digitando o código. Guarda quanto você contou e quanto o sistema dizia na primeira leitura. Ao aplicar, grava a diferença sobre o estoque daquele momento, nunca abaixo de zero. Os produtos que ninguém contou não são tocados.',
        'Para unidades que saíram sem venda use **Mais ações → Registrar saída**, com o motivo: **Quebra / dano**, **Vencimento**, **Consumo próprio** ou **Brinde / amostra**. O estoque baixa na hora, e você não pode tirar mais do que está registrado.',
        'O StockAI guarda uma única quantidade por produto e depósito. Não controla lotes nem datas de vencimento: se o seu sistema os tem separados, a sincronização pode somar essas linhas em uma só quantidade.',
      ],
      steps: [
        'Toque em **Iniciar contagem** (você pode digitar uma categoria em **Somente esta categoria (opcional)**).',
        'Escaneie ou digite cada código e a quantidade, e toque em **Próximo**.',
        'Toque em **Concluir** e revise **Sobra**, **Falta** e **Efeito líquido**.',
        'Desmarque o que não bate e toque em **Aplicar todas as diferenças** ou **Aplicar as N selecionadas**.',
      ],
      warn: 'Uma contagem é aplicada uma única vez. O que você deixar desmarcado não pode ser aplicado depois: seria preciso outra contagem.',
    },
    {
      title: 'Sincronizar, esvaziar e desfazer',
      body: [
        'Em **Sincronização de estoque** o estoque se atualiza sozinho. Há três fontes: um banco de dados que o StockAI lê (somente leitura), o seu sistema que envia os dados, ou uma pasta SFTP ou S3 onde o seu ERP deixa um arquivo. Uma sincronização nova fica desligada até você revisar a **Prévia (sem gravar)** e tocar em **Ligar**; com uma pasta, o primeiro arquivo espera você confirmar.',
        'Para os dados que uma sincronização traz, vale a fonte: se você corrige um à mão, a tela avisa e a próxima sincronização o substitui. Em **Estoque**, a etiqueta **Dados de …** diz quão atual está o estoque e **Atualizar agora** pede uma execução.',
        'O freio de segurança para uma execução sem mudar nada se a fonte vem vazia ou se algo mudou demais de uma vez. De fábrica: mais de 20% dos produtos conhecidos somem, chegam menos da metade das linhas da última vez, mais de 50% das linhas são rejeitadas ou mais de 20% das quantidades mudam mais de 10 vezes (esta última regra precisa de pelo menos 20 produtos para comparar).',
        'Se você enviou o arquivo errado, um administrador com o e-mail verificado pode usar **Esvaziar estoque**, dentro de **Atualizar estoque**. Apaga as quantidades e os dados de produto de todos os depósitos, não altera vendas, previsões, pedidos nem fornecedores, e pode ser desfeito uma vez com **Desfazer**.',
      ],
      warn: 'Ao desfazer, vale o que você enviou depois: só voltam as linhas que já não existiam.',
    },
  ],
  examples: [
    {
      title: 'Um zero a mais muda a decisão',
      situation:
        'Café moído: vendem-se 12 por dia, o fornecedor demora 10 dias e você pede a ele a cada 7. Seu estoque mínimo é 30 e a venda quase não varia, então a margem de segurança é esse mínimo. Há 40 a caminho e a compra mínima é 48. No depósito há 50, mas alguém digitou 500.',
      table: {
        head: ['', 'Com 50 (real)', 'Com 500 (digitado errado)'],
        rows: [
          ['Ponto de pedido (12 × 17 + 30)', '234', '234'],
          ['Cobertura ((estoque + a caminho) ÷ 12)', '7,5 dias', '45 dias'],
          ['Sinal', 'Pedir em breve (menos de 19,5 dias)', 'Excesso de estoque (39 dias ou mais)'],
          ['Quantidade sugerida', '144', '0'],
        ],
      },
      steps: [
        'O ponto de pedido cobre a entrega e o pedido seguinte: 12 × (10 + 7) = 204 unidades, mais a margem de 30, dá 234, ou 19,5 dias de venda.',
        'A cobertura conta o que há e o que vem a caminho: (50 + 40) ÷ 12 = 7,5 dias. Pedir JÁ acende com menos da metade do prazo de entrega (10 × 0,5 = 5 dias): não é o caso. Está abaixo de 19,5: Pedir em breve.',
        'A quantidade é 234 − 50 − 40 = 144. Como 144 é maior que a compra mínima de 48, fica em 144.',
        'Excesso de estoque começa no maior entre 3 vezes a entrega (30 dias) e o dobro do ponto de pedido (2 × 19,5 = 39 dias): 39 dias. Com 500 há (500 + 40) ÷ 12 = 45.',
      ],
      result: 'Um dígito a mais transformou um pedido de 144 unidades em "não peça nada". Corrigir essa célula em **Atualizar estoque** devolve o sinal certo.',
    },
    {
      title: '15 dias supostos contra 45 reais',
      situation:
        'Um importador vende 8 por dia de uma peça e tem 200. A venda varia 3 unidades por dia e o nível de serviço é 95% (fator 1,645). O fornecedor demora 45 dias, mas ninguém cadastrou. O fornecedor não tem variabilidade nem frequência de pedido configuradas, então o StockAI supõe que você pede a ele a cada 7 dias.',
      table: {
        head: ['', 'Com 15 dias (estimado)', 'Com 45 dias (real)'],
        rows: [
          ['Dias a cobrir (entrega + 7)', '15 + 7 = 22', '45 + 7 = 52'],
          ['Venda nesses dias', '8 × 22 = 176', '8 × 52 = 416'],
          ['Margem (1,645 × 3 × √dias)', '23,15', '35,59'],
          ['Ponto de pedido', '199,15', '451,59'],
          ['Cobertura', '25 dias', '25 dias'],
          ['Sinal', 'OK', 'Pedir em breve'],
          ['Quantidade sugerida', '0', '252'],
        ],
      },
      steps: [
        'Com 15 dias: 199,15 ÷ 8 = 24,9 dias. A cobertura de 25 fica logo acima, e o excesso só começa em 49,8 (o dobro do ponto de pedido, que passa dos 45 de três entregas). O sinal é OK.',
        'Com 45 dias: Pedir JÁ seria com menos de 22,5 dias. Há 25, então não. Mas o ponto de pedido equivale a 451,59 ÷ 8 = 56,4 dias, e 25 está abaixo: Pedir em breve.',
        'Quantidade: 451,59 − 200 = 251,59. Arredonda-se para cima: 252 unidades.',
      ],
      result: 'Com o dado suposto, a tela dizia que não era preciso pedir. Com o dado real faltam 252 unidades.',
    },
    {
      title: 'Uma contagem com um recebimento no meio',
      situation:
        'Você conta quatro produtos. Enquanto termina, é registrado um recebimento de 60 unidades do produto A.',
      table: {
        head: ['Produto', 'Sistema na leitura', 'Contado', 'Diferença', 'Custo', 'Valor'],
        rows: [
          ['A', '95', '88', '−7', '$4,50', '−$31,50'],
          ['B', '36', '40', '+4', '$2,00', '+$8,00'],
          ['C', '12', '12', '0', '$1,00', '$0,00'],
          ['D', '9', '5', '−4', 'Sem custo', 'Não entra'],
        ],
      },
      steps: [
        'Sobra: 4 unidades, $8,00. Falta: 7 + 4 = 11 unidades, $31,50 (D não soma dinheiro porque não tem custo).',
        'Efeito líquido: 8,00 − 31,50 = −$23,50.',
        'A tinha 95 e entraram 60: agora há 155. Ao aplicar grava-se a diferença: 155 − 7 = 148.',
      ],
      result: 'A fica em 148 e o recebimento é respeitado. Se a contagem substituísse o número, A ficaria em 88 e as 60 unidades recebidas sumiriam.',
    },
    {
      title: 'O que significa o ponto em 1.250',
      situation:
        'Seu arquivo traz estoques escritos "1.250" e "2.400" com custo de 3 por unidade. O importador pergunta o que significa o ponto antes de gravar qualquer coisa.',
      table: {
        head: ['Célula', 'Se o ponto é decimal', 'Se separa milhares'],
        rows: [
          ['1.250', '1,25 unidades', '1250 unidades'],
          ['2.400', '2,4 unidades', '2400 unidades'],
          ['Valor a custo 3', '3,75 + 7,20 = 10,95', '3750 + 7200 = 10950'],
        ],
      },
      steps: [
        'Olhe um produto que você conhece: você tem 1250 unidades ou uma e um quarto?',
        'Escolha a leitura certa: cada opção mostra o número que daria.',
        'Confirme e toque em **Importar (N)**.',
      ],
      result: 'A diferença é de mil vezes. Com a leitura errada quase todo o seu catálogo ficaria com poucas unidades e passaria para **Pedir JÁ**.',
    },
  ],
  cases: [
    {
      title: 'A primeira carga de uma loja de ferragens',
      business: 'Loja de ferragens com 1 depósito e 820 produtos (plano Pro)',
      situation:
        'Já enviaram as vendas e têm previsão, mas o semáforo diz **Sem dados** em quase tudo. O sistema deles exporta um CSV separado por ponto e vírgula com Código, Descrição, Estoque e Custo.',
      steps: [
        'Abrem **Mais ações → Importar estoque (CSV)** e escolhem o arquivo sem mudá-lo.',
        'Em **Foi assim que entendemos suas colunas** veem que o código foi reconhecido. Estoque e Custo não, então atribuem essas colunas a **Estoque atual** e **Custo**.',
        'A pré-visualização diz 808 linhas prontas e 12 com problemas: trazem texto onde vai um número. Importam as 808.',
        'Corrigem as 12 no sistema deles e enviam de novo só essas.',
        'Vão a **Configurar estoque** e, de cima para baixo, preenchem os dias de entrega dos produtos que mais movimentam dinheiro.',
      ],
      outcome:
        'Os 820 produtos têm estoque e custo. Os dias de entrega que ainda faltam aparecem como estimados, e a equipe sabe quais são porque a tela os marca.',
    },
    {
      title: 'Os vencidos de uma farmácia',
      business: 'Farmácia de bairro, 1 depósito, 2 usuários (plano grátis)',
      situation:
        'Todo mês retiram produtos vencidos. Tiravam da prateleira mas não do sistema, e o semáforo achava que continuavam ali.',
      steps: [
        'Encontram 14 cremes vencidos com custo de $6,50.',
        'Em **Estoque**, **Mais ações → Registrar saída**, escolhem o produto, quantidade 14 e motivo **Vencimento**. A tela mostra o custo estimado: $91,00.',
        'Para revisar o resto da categoria fazem uma **Contagem física** com **Somente esta categoria (opcional)**: Dermatologia.',
        'Aplicam as diferenças que entendem e deixam desmarcadas duas que querem olhar de novo.',
      ],
      outcome:
        'O estoque baixa 14 unidades com o motivo e $91,00 de custo registrado. Para as duas linhas que não aplicaram fazem outra contagem no dia seguinte. As datas de vencimento continuam no sistema deles, porque o StockAI não as guarda.',
    },
    {
      title: 'O freio que evitou um desastre',
      business: 'Atacado de alimentos com o ERP conectado por banco de dados',
      situation:
        'Uma manhã a sincronização aparece **Parada pelo freio**. Alguém de sistemas mudou a view que o StockAI lê e agora ela só traz produtos com movimento no mês.',
      steps: [
        'Abrem **Sincronização de estoque** e leem o motivo: de 2000 produtos conhecidos, 620 sumiram.',
        'Calculam: 620 ÷ 2000 = 31%, acima do máximo de 20%. Nada mudou no estoque deles.',
        'Corrigem a view no banco de dados.',
        'Tocam em **Prévia (sem gravar)** e confirmam que os 2000 voltaram.',
        'Tocam em **Sincronizar agora**.',
      ],
      outcome:
        'O estoque nunca esteve errado. Não usaram **Aplicar mesmo assim, uma vez**, porque a mudança não era real: era um erro da fonte.',
    },
    {
      title: 'Os dias de entrega de um importador de peças',
      business: 'Autopeças, 300 produtos de um mesmo fornecedor no exterior',
      situation:
        'Todos apareciam com 15 dias estimados. O fornecedor demora 45. Em 12 produtos o comprador já tinha digitado 60 à mão porque vêm por outra rota.',
      steps: [
        'Em **Fornecedores** digitam 45 no prazo de entrega da ficha.',
        'Em **Estoque** abrem ▶ em vários produtos e revisam **Valores por trás deste pedido**.',
        'Veem 45 dias com origem "regra" nos 288 que não tinham valor próprio.',
        'Veem 60 dias com "você configurou" nos 12 especiais.',
      ],
      outcome:
        'Com um único dado corrigiram 288 produtos sem tocar nos 12 especiais. Quando registrarem 3 recebimentos completos desse fornecedor, a média real vai substituir os dois números.',
    },
    {
      title: 'O arquivo do ano passado',
      business: 'Padaria com insumos e produtos de revenda',
      situation:
        'Importaram por engano uma lista antiga de 140 produtos. Oito já não são vendidos, e as quantidades eram do ano anterior.',
      steps: [
        'O administrador entra em **Atualizar estoque** e toca em **Esvaziar estoque**.',
        'Lê o que se apaga e o que não, digita o nome da empresa e confirma. A tela diz que 140 linhas foram removidas.',
        'Enviam o arquivo certo, com 132 produtos.',
        'Alguém propõe tocar em **Desfazer** "por via das dúvidas". O administrador explica o que aconteceria: voltariam os 8 descontinuados e as 132 novas ficariam como estão.',
      ],
      outcome:
        'Não desfizeram. O estoque ficou com os 132 certos e sem os 8 antigos. Vendas, previsões, pedidos e fornecedores nunca foram alterados.',
    },
  ],
  mistakes: [
    { wrong: 'Digitar zero nos produtos que você ainda não contou.', instead: 'Deixe-os sem registro ou conte-os. Zero quer dizer que não há, e pede com urgência.' },
    { wrong: 'Carregar como estoque o que está para chegar.', instead: 'Carregue só o que há fisicamente. O que você pediu é descontado sozinho como a caminho enquanto o pedido estiver aberto.' },
    { wrong: 'Colocar o preço de venda na coluna do custo.', instead: 'O custo é o que você paga. Com o preço de venda, o valor do depósito e a ordem de prioridades saem inflados.' },
    { wrong: 'Corrigir à mão todo dia um dado que uma sincronização traz.', instead: 'Corrija na fonte. A próxima sincronização substitui a sua mudança.' },
    { wrong: 'Tocar em Aplicar mesmo assim, uma vez sempre que o freio aparece.', instead: 'Leia o motivo e revise a fonte. Use só quando a mudança é real, por exemplo se você limpou o catálogo.' },
    { wrong: 'Usar a lixeira para "limpar" um produto e carregá-lo de novo.', instead: 'Edite o valor que está errado. Excluir apaga o registro em todos os depósitos e não se desfaz.' },
  ],
  tryIt: [
    {
      task: 'Com os dados de exemplo, em **Todos os produtos** anote a cobertura do SKU-001 (Aceite de Oliva 1L). Em **Atualizar estoque** mude o estoque dele de 100 para 600 e salve.',
      check: 'A cobertura se multiplica por seis e ele sai de **Pedir JÁ**. Volte a colocar 100 ao terminar.',
    },
    {
      task: 'Escolha um produto em **Pedir em breve**, abra ▶ (**Ver como foi calculado**) e refaça a conta a lápis: ponto de pedido menos estoque menos a caminho.',
      check: 'Você chega ao mesmo número antes do mínimo. Se a quantidade final é maior, é porque a compra mínima a subiu.',
    },
    {
      task: 'Mude os dias de entrega do SKU-003 (Leche Entera 1L) de 5 para 30.',
      check: 'Ele passa para **Pedir JÁ**, e em **Valores por trás deste pedido** os dias dizem "você configurou". Devolva para 5.',
    },
    {
      task: 'Faça uma **Contagem física** de dois produtos digitando o código. No primeiro coloque uma unidade a menos que o sistema. Antes de aplicar, saia e veja **Estoque**.',
      check: 'O estoque não mudou. Volte à contagem, toque em **Concluir** e aplique: só o primeiro baixa uma unidade, e os demais produtos não são tocados.',
    },
    {
      task: 'Crie um CSV com as colunas Codigo e Existencia e três produtos de exemplo. Importe-o com **Mais ações → Importar estoque (CSV)**.',
      check: 'As colunas são reconhecidas sozinhas, a pré-visualização diz 3 linhas prontas e no fim você vê "Produtos importados: 3.". Os dias de entrega desses produtos continuam iguais.',
    },
  ],
  faq: [
    {
      q: 'O StockAI controla lotes e datas de vencimento?',
      a: 'Sim, e é opcional. Anote a **vida útil** do produto e, ao receber, o **lote** com a data de vencimento. O StockAI avisa o que está para vencer e reduz a compra ao que dá para vender antes de vencer. Se você não usa, ele guarda uma quantidade por produto e depósito, e o vencido é descontado com **Registrar saída**, motivo **Vencimento**.',
    },
    {
      q: 'Importar um arquivo apaga os produtos que não vêm nele?',
      a: 'Não. O importador adiciona e atualiza. Para começar do zero existe **Esvaziar estoque**, que é só do administrador e pode ser desfeito uma vez.',
    },
    {
      q: 'Para que serve o estoque mínimo?',
      a: 'É um piso para a margem de segurança. Se a margem que o StockAI calcula é 23,15 e o seu mínimo é 40, usa-se 40 e o ponto de pedido sobe: 8 × 22 + 40 = 216, em vez de 199,15. O sinal e a quantidade se movem com ele. Se a margem calculada já é maior que o seu mínimo, o mínimo não muda nada.',
    },
    {
      q: 'Corrigi uma quantidade e uma hora depois voltou a anterior. Por quê?',
      a: 'Uma sincronização é dona desse dado e vale a fonte. Corrija o número no seu sistema. A tela avisa antes de salvar.',
    },
    {
      q: 'O estoque pode ficar negativo?',
      a: 'Não. Os formulários não aceitam negativos, uma saída não pode superar o que há, uma contagem nunca fica abaixo de zero e, de fábrica, uma sincronização rejeita as linhas com estoque negativo.',
    },
    {
      q: 'Meu arquivo de vendas também pode trazer o estoque?',
      a: 'Sim. Se o seu arquivo de vendas tem colunas de estoque, dias de entrega, custo ou preço e você as atribui, elas são carregadas durante o treinamento. No dia a dia é mais claro usar o arquivo de estoque.',
    },
  ],
  questions: [
    {
      q: 'Você envia um arquivo com 40 produtos novos. Ele traz código e custo, mas não tem coluna de estoque. Como ficam esses produtos?',
      options: [
        'São criados com estoque 0, então os que vendem vão aparecer em Pedir JÁ',
        'Ficam em Sem dados até você contá-los',
        'São criados com o estoque médio dos demais',
        'O arquivo inteiro é recusado por falta de uma coluna',
      ],
      why: 'Só o código é obrigatório, e uma linha nova sem estoque nasce em zero. Zero é lido como "não há". Adicione a coluna de estoque antes de importar produtos novos.',
      more: '/docs/tutorial-inventario/configurar-inventario',
    },
    {
      q: 'Você digitou 12 dias de entrega em um produto. Importa um arquivo que traz estoque 80 e 20 dias para ele, com a caixa que evita sobrescrever o corrigido à mão marcada. O que fica?',
      options: ['Estoque 80 e 12 dias', 'Estoque 80 e 20 dias', 'O estoque anterior e 12 dias', 'O estoque anterior e 20 dias'],
      why: 'A caixa protege os dias que você digitou, mas o estoque é sempre atualizado: é para isso que se importa.',
      more: '/docs/tutorial-inventario/configurar-inventario',
    },
    {
      q: 'Uma sincronização traz o estoque do seu ERP a cada hora. Você vê 30 unidades, conta 42 e corrige no StockAI. O que vai acontecer?',
      options: [
        'Fica salvo 42, e a próxima sincronização volta a colocar o que o ERP disser',
        'O StockAI não deixa salvar a mudança',
        'O 42 é enviado ao ERP',
        'A sincronização se desliga sozinha para respeitar a sua contagem',
      ],
      why: 'Para os campos que a sincronização traz, vale a fonte. A correção duradoura é feita no ERP.',
      more: '/docs/tutorial-inventario/sincronizacion',
    },
    {
      q: 'O freio parou uma sincronização: de 500 produtos conhecidos, 150 já não estão na fonte. O que você faz primeiro?',
      options: [
        'Revisar a fonte: o estoque não mudou, e só se a mudança for real usar Aplicar mesmo assim, uma vez',
        'Aplicar mesmo assim, porque o estoque já ficou pela metade',
        'Esvaziar o estoque e recomeçar',
        'Apagar os 150 produtos à mão em Estoque',
      ],
      why: '150 de 500 é 30%, mais que os 20% permitidos de fábrica. O freio para sem mudar nada, então há tempo para ver se a fonte quebrou ou se você de fato limpou o catálogo.',
      more: '/docs/tutorial-inventario/sincronizacion',
    },
    {
      q: 'Na ficha do fornecedor você coloca 45 dias. Um produto dele continua mostrando 20 com a etiqueta "você configurou". Por quê?',
      options: [
        'Porque o valor digitado no produto ganha do valor da ficha do fornecedor',
        'Porque é preciso treinar a previsão de novo',
        'Porque a ficha só vale para pedidos novos',
        'Porque o fornecedor ainda não tem 3 entregas',
      ],
      why: 'A ordem é: aprendido com entregas reais, valor do produto, ficha do fornecedor e, por fim, 15 dias. Se os 20 já não valem, mude-os no produto.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'Um administrador esvaziou o estoque (200 linhas). Depois enviaram 180 produtos, todos entre os que já existiam. Alguém toca em Desfazer. O que fica?',
      options: [
        'As 180 linhas novas como estão, mais as 20 que faltavam',
        'As 200 linhas antigas, e as 180 novas se perdem',
        'Um estoque com 380 linhas',
        'Nada: depois de enviar dados já não é possível desfazer',
      ],
      why: 'Desfazer nunca passa por cima do que você enviou depois. Voltam só as linhas que já não existiam, e pode ser usado uma vez.',
      more: '/docs/tutorial-inventario/inventario',
    },
  ],
}
