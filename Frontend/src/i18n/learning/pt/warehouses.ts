import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    'Criar depósitos, carregar o estoque deles e saber qual é o principal.',
    'Dividir a demanda entre depósitos e reconhecer quando um fica fora do planejamento.',
    'Entender por que o StockAI propõe transferir, comprar, ou mover uma parte e comprar o resto.',
    'Levar uma transferência do começo ao fim: enviar, aprovar, receber em partes, encerrar com perda, cancelar ou reverter.',
    'Limitar os depósitos de uma pessoa e saber o que ela deixa de ver.',
  ],
  sections: [
    {
      title: 'O que é um depósito no StockAI',
      body: [
        'Um depósito é qualquer lugar onde você guarda mercadoria: um galpão, uma loja, um caminhão de entrega. O StockAI guarda uma quantidade para cada produto em cada depósito.',
        'Com um só depósito você não verá nada disto: só o link **Adicionar depósito** em **Estoque**. A partir do segundo aparecem o seletor (**Todos** e uma aba por depósito), a aba **Transferências** em **Pedidos** e a pergunta de a qual depósito chega cada pedido.',
        '**Todos** mostra a soma dos depósitos. Serve para olhar a empresa inteira, mas o estoque não é editado ali, porque uma soma não tem para onde ir.',
        'O plano define dois tetos que importam aqui. Depósitos: 1 no Grátis, 3 no Pro, 10 no Max, sem teto no Corporativo e 2 em uma conta de teste. Produtos: conta-se cada produto em cada depósito. Um produto guardado em três depósitos ocupa três lugares.',
      ],
      tip: 'Em **Minha conta**, o cartão **Uso e limites** mostra quantos produtos e depósitos você tem.',
    },
    {
      title: 'Criar depósitos e saber qual é o principal',
      body: [
        'O primeiro depósito que a sua conta teve fica como o principal. Se você nunca criou um, ao carregar estoque ele é criado sozinho com o nome "principal". Vai para lá tudo o que não diz depósito: um arquivo sem essa coluna ou um pedido sem destino.',
        'Os nomes não diferenciam maiúsculas: "norte" e "Norte" são o mesmo. Importar um arquivo com uma coluna de depósito também cria os que faltam, e eles contam para o teto do plano.',
      ],
      steps: [
        'Em **Estoque**, toque em **Adicionar depósito**. Se você já tem dois ou mais, ele está dentro do ícone **Configurar depósitos**.',
        'Digite o **Nome do depósito** e toque em **Salvar**.',
        'Escolha a aba dele no seletor.',
        'Carregue o estoque: a próxima parte explica como.',
      ],
      warn: 'Pela tela não é possível apagar nem renomear um depósito. Confira o nome antes de salvar, principalmente se o seu sistema já usa um.',
    },
    {
      title: 'Carregar o estoque de cada depósito',
      body: [
        'Há duas formas. Com a aba do depósito aberta, digite a quantidade na coluna **Estoque** e pressione Enter. Ou importe um arquivo: as linhas sem coluna de depósito entram na aba aberta, e se o arquivo traz uma coluna de depósito, ela prevalece.',
        'Um depósito também recebe estoque quando chega um pedido com esse destino ou uma transferência. Se o produto nunca esteve ali, a transferência cria o registro dele com o nome e o fornecedor. Não copia o custo nem os dias de entrega.',
        'Em **Todos os produtos**, o lápis de um produto que está em vários depósitos não deixa tocar no estoque, mas o resto que você mudar (dias de entrega, custo, fornecedor, nível de serviço) é gravado em todos os depósitos dele.',
      ],
      tip: 'Quando abrir um depósito, importe de uma vez código, estoque, dias de entrega e custo. Assim os produtos dele não começam com 15 dias estimados.',
      warn: 'Enquanto só um depósito tiver estoque registrado, um produto sem registro em outro mostra **Sem dados**: não se supõe zero. Assim que você mantém estoque em dois ou mais depósitos, um produto que tem demanda em um e não tem registro ali é calculado como vazio e pede. Carregue o depósito inteiro.',
    },
    {
      title: 'Divisão da demanda',
      body: [
        'Para decidir depósito por depósito, o StockAI precisa saber quanto se vende em cada um. Se o seu arquivo de vendas traz a loja e o nome dela coincide com o do depósito, cada depósito usa a própria previsão.',
        'Se não, você divide: em **Configurar depósitos → Divisão da demanda** digita qual percentual da venda sai de cada um. Os números não precisam somar 100, porque são divididos em proporção. 60 e 30 equivalem a 66,7% e 33,3%. A divisão vale para todos os produtos.',
        'Antes de salvar, a linha **Será aplicado assim:** mostra o resultado, e em vermelho aparecem os depósitos que ficam sem percentual.',
      ],
      steps: [
        'Abra **Configurar depósitos** (a engrenagem ao lado do seletor) e escolha **Divisão da demanda**.',
        'Digite um percentual por depósito.',
        'Leia **Será aplicado assim:** e corrija se algo não bate.',
        'Toque em **Salvar**.',
      ],
      warn: 'Deixar um depósito em branco não é "deixá-lo como estava": ele recebe demanda zero e sai do planejamento. Se nenhum tem percentual, toda a demanda vai para o principal.',
    },
    {
      title: 'Rotas de transferência',
      body: [
        'Uma rota diz quanto tempo leva e quanto custa mover mercadoria de um depósito a outro: **Dias**, **Custo por unidade** e **Custo fixo** por viagem. Configura-se em **Configurar depósitos → Rotas de transferência**.',
        'Cada sentido é uma rota diferente: de Central para Norte e de Norte para Central são salvas separadas. Se um sentido não tem rota, o StockAI supõe 1 dia e custo zero, e a sugestão diz isso.',
        'A data de chegada de uma transferência é calculada com a rota que havia ao enviá-la. Mudar a rota depois não altera as que já estão a caminho.',
      ],
      tip: 'Comece pelas rotas que de fato custam dinheiro. A suposição de 1 dia e custo zero sempre favorece a transferência.',
    },
    {
      title: 'Mover ou comprar: como decide',
      body: [
        'Quando um depósito está em **Pedir JÁ** ou **Pedir em breve**, o StockAI verifica se outro pode emprestar. Quem empresta precisa cumprir tudo isto: depois de emprestar mantém pelo menos o seu ponto de pedido, mantém pelo menos 30 dias de cobertura, e empresta unidades inteiras que cubram 80% ou mais do que falta.',
        'Se algum cumpre, compara com comprar: a transferência tem de chegar antes do fornecedor (não no mesmo dia) e custar menos que comprar essas unidades. Se o produto não tem custo registrado, compara só o tempo e avisa. Se vários cumprem, tenta-se primeiro o que fica com mais cobertura.',
        'Na aba do depósito você verá **Transferir N de X**, **Pedir N ao fornecedor** com o motivo pelo qual a transferência perdeu, ou **Mover N de X e comprar as outras M** quando o outro depósito só pode emprestar uma parte. No **Painel de compras** elas saem primeiro, em "N podem ser resolvidos movendo estoque, sem comprar", com o botão **Criar transferência**.',
        'Em **Mais análises**, a seção **Compras e transferências sugeridas** mostra o plano de menor custo da empresa inteira. As compras têm **Converter em PC**; as transferências são uma lista para ler. Uma transferência é criada a partir de uma sugestão do **Estoque** ou do Painel, ou de um sistema conectado pela API: não há um botão para criar uma livre.',
      ],
    },
    {
      title: 'A viagem de uma transferência',
      body: [
        'Acompanha-se em **Pedidos → Transferências**. Ao criá-la, a origem perde as unidades e a transferência fica **Em trânsito**. Se os dois depósitos têm entidade legal (a razão social dona do depósito, que um administrador define em **Configurar depósitos → Entidades legais**) e elas são diferentes, fica **Aguardando aprovação** e nada se move.',
        'Quem faz o quê: um analista ou um administrador envia, recebe, cancela e encerra. Só um administrador aprova, recusa e reverte.',
        '**Cancelar transferência** serve enquanto nada chegou, ou enquanto ela ainda aguarda aprovação: se já estava em trânsito, as unidades voltam à origem. **Reverter** serve quando já chegou tudo ou uma parte: pede um motivo e devolve tudo à origem, a menos que parte do recebido já tenha saído do destino. Nesse caso é recusada e nada muda.',
      ],
      steps: [
        'Quando a mercadoria chegar, toque em **Registrar chegada**.',
        'Se chegou tudo, toque em **Chegou tudo**. Se não, digite o que chegou de cada produto e toque em **Registrar quantidades**: fica **Parcial**.',
        'Quando chegar o resto, repita. As quantidades se somam.',
        'Se o que falta se perdeu, toque em **Encerrar com perda**: fica registrado como perda (**Perda em transferência**) com o custo da origem.',
      ],
      warn: 'Ao aprovar, o StockAI verifica de novo o estoque da origem. Se já não basta porque foi vendido, a aprovação é recusada e a transferência continua aguardando aprovação.',
    },
    {
      title: 'Pessoas limitadas, contagens e pedidos',
      body: [
        'Em **Usuários**, um administrador com acesso a todos os depósitos pode limitar uma pessoa com o controle **Depósitos:**. Nenhum depósito marcado quer dizer nenhum, nunca todos. Sempre precisa restar pelo menos um administrador ativo com acesso a todos.',
        'Uma pessoa limitada vê e edita só os depósitos dela. Vê as transferências que saem de um dela ou chegam a um dela, mas só envia dos dela e recebe nos dela. Não cria depósitos, nem muda a divisão, as rotas ou as entidades. Os totais da empresa inteira, como o resumo do **Painel de compras**, são negados com uma mensagem, e ela não recebe o alerta diário nem os relatórios programados, que são da empresa inteira.',
        'Uma **Contagem física** é sempre de um só depósito. Um pedido manual pede o **Depósito de destino** e o carrinho do Painel pergunta **Entregar em**: ao registrar a chegada, o estoque sobe ali.',
      ],
      tip: 'Se uma pessoa limitada importa um arquivo com uma única linha de outro depósito, o arquivo inteiro é recusado. Assim ele nunca fica carregado pela metade sem que se perceba.',
    },
  ],
  examples: [
    {
      title: 'O que faz uma divisão de 60, 30 e em branco',
      situation:
        'Uma empresa vende 90 unidades por dia de um produto e tem três depósitos: Central, Norte e Sur. Alguém digita 60 em Central, 30 em Norte e deixa Sur em branco.',
      table: {
        head: ['Depósito', 'Digitado', 'Aplica-se', 'Demanda por dia'],
        rows: [
          ['Central', '60', '60 ÷ 90 = 66,7%', '60'],
          ['Norte', '30', '30 ÷ 90 = 33,3%', '30'],
          ['Sur', 'Em branco', '0%', '0'],
        ],
      },
      steps: [
        'Somam-se só os que têm valor: 60 + 30 = 90.',
        'Cada um recebe a sua parte: 60 ÷ 90 e 30 ÷ 90 das 90 unidades diárias.',
        'Sur recebe zero. Se Sur de fato vende 20 por dia, os produtos dele não são planejados e essas 20 são cobradas dos outros dois.',
      ],
      result: 'A tela avisa em vermelho que Sur fica de fora. Digitar, por exemplo, 47, 23 e 20 (soma 90) dá a Sur 22,2%, que são 20 unidades por dia.',
    },
    {
      title: 'A transferência que ganha',
      situation:
        'Sur precisa de óleo: vende 10 por dia, o fornecedor demora 15 dias, a frequência de pedido é a suposta de 7, a margem é 40 e restam 40 unidades. A compra mínima é 100 e o custo é $8. Norte tem 900, vende 12 por dia e o ponto de pedido dele é 228. A rota de Norte para Sur leva 2 dias, custa $0,50 por unidade e $20 fixos.',
      table: {
        head: ['Verificação', 'Conta', 'Resultado'],
        rows: [
          ['Quanto falta em Sur', '10 × (15 + 7) + 40 − 40', '220'],
          ['Norte mantém o ponto de pedido', '900 − 228', 'Pode emprestar 672'],
          ['Norte mantém 30 dias', '900 − 12 × 30', 'Pode emprestar 540'],
          ['Cobre 80% do que falta', '220 de 220', 'Sim'],
          ['Chega antes do fornecedor', '2 dias contra 15', 'Sim'],
          ['Custa menos que comprar', '220 × 0,50 + 20 = $130 contra 220 × 8 = $1760', 'Sim'],
        ],
      },
      steps: [
        'Sur tem 40 ÷ 10 = 4 dias de cobertura, menos de 7,5 (a metade de 15): Pedir JÁ.',
        'Norte empresta o menor dos três números: o que falta (220), 672 e 540. Empresta 220.',
        'Norte fica com 680 unidades: 680 ÷ 12 = 56,7 dias de cobertura.',
      ],
      result: 'A aba de Sur diz **Transferir 220 de Norte**. Mover custa $130 e evita uma compra de $1760 que chegaria 13 dias depois.',
    },
    {
      title: 'Mover uma parte e comprar o resto',
      situation:
        'Sur vende 9 por dia, o fornecedor demora 20 dias, a frequência de pedido é a suposta de 7, a margem é 34 e ele tem 40 unidades. A compra mínima é 50. Norte tem 400, vende 10 por dia e o ponto de pedido dele é 260.',
      table: {
        head: ['Passo', 'Conta', 'Resultado'],
        rows: [
          ['Falta em Sur', '9 × (20 + 7) + 34 − 40', '237'],
          ['Norte pelo ponto de pedido', '400 − 260', '140'],
          ['Norte pelos 30 dias', '400 − 10 × 30', '100'],
          ['80% do que falta', '0,8 × 237', '189,6'],
        ],
      },
      steps: [
        'Norte pode emprestar 100, o menor de 237, 140 e 100.',
        '100 é menos que 189,6: a transferência sozinha não resolve a falta, então a recomendação continua sendo comprar 237.',
        'Como a rota compensa, aparece também **Mover 100 de Norte e comprar as outras 137**.',
        'Ao aceitar, as 100 contam como a caminho: 277 − 40 − 100 = 137, que está acima da compra mínima de 50.',
      ],
      result: 'Movem-se 100 e a compra baixa sozinha de 237 para 137. Norte fica com 300 unidades, exatamente 30 dias.',
    },
    {
      title: 'Uma transferência que chega em partes e perde 12',
      situation:
        'Central tem 500 e Norte 30 de um produto com custo de $3,20. São enviadas 120 de Central para Norte.',
      table: {
        head: ['Momento', 'Central', 'Em viagem', 'Norte', 'Status'],
        rows: [
          ['Antes', '500', '0', '30', ''],
          ['Ao enviar', '380', '120', '30', 'Em trânsito'],
          ['Chegam 90', '380', '30', '120', 'Parcial'],
          ['Chegam 18', '380', '12', '138', 'Parcial'],
          ['Encerrar com perda', '380', '0', '138', 'Encerrada com perda'],
        ],
      },
      steps: [
        'Ao enviar, Central baixa para 500 − 120 = 380.',
        'Norte sobe a cada chegada: 30 + 90 = 120, e 120 + 18 = 138.',
        'Faltam 120 − 90 − 18 = 12. Ao encerrar são registradas como perda: 12 × 3,20 = $38,40.',
      ],
      result: 'A empresa tinha 530 e agora tem 380 + 138 = 518. As 12 que faltam ficaram explicadas, com o custo e a rota.',
    },
  ],
  cases: [
    {
      title: 'Três depósitos e uma só previsão',
      business: 'Atacado de alimentos, 3 depósitos, 310 produtos (plano Pro)',
      situation:
        'O sistema deles vende em três pontos, mas o arquivo de vendas não traz a loja. No começo toda a falta aparecia no depósito principal e os outros dois saíam sem sinal.',
      steps: [
        'Em **Estoque** abrem cada aba e importam o estoque desse depósito.',
        'Em **Configurar depósitos → Divisão da demanda** digitam 50, 30 e 20, conforme as notas do último trimestre.',
        'Leem **Será aplicado assim:** e confirmam que nenhum fica em branco.',
        'Em **Rotas de transferência** salvam as rotas entre eles, nos dois sentidos.',
        'Conferem **Uso e limites**: 310 × 3 = 930 de 1000 produtos.',
      ],
      outcome:
        'As sugestões agora dizem o que falta em cada depósito. Também veem que restam 70 lugares: com mais 24 produtos nos três depósitos (72 lugares) passariam do teto do Pro.',
    },
    {
      title: 'Duas empresas, um depósito cada',
      business: 'Autopeças, com uma empresa importadora e outra de varejo',
      situation:
        'Os dois depósitos são de razões sociais diferentes, e a contabilidade quer revisar cada movimento entre eles antes que aconteça.',
      steps: [
        'Um administrador abre **Configurar depósitos → Entidades legais** e digita a razão social de cada depósito.',
        'Um analista aceita **Transferir 24 de Importadora**. Em **Pedidos → Transferências** fica **Aguardando aprovação**.',
        'O administrador a aprova na quinta-feira. Nesse dia o estoque sai de Importadora e começa a contar a data de chegada.',
        'Outra transferência, de 30 unidades, não pode ser aprovada: nesse meio-tempo foram vendidas e só restam 18. Continua aguardando aprovação.',
        'O administrador a recusa e o analista cria uma nova quando houver estoque.',
      ],
      outcome:
        'Nenhum movimento entre empresas acontece sem revisão. As transferências entre depósitos da mesma entidade, ou sem entidade, continuam saindo na hora.',
    },
    {
      title: 'Uma encarregada por filial',
      business: 'Rede de 2 farmácias com 4 usuários (plano Pro)',
      situation:
        'A encarregada da filial Este corrigia por engano o estoque da outra filial, e os totais do Painel a confundiam.',
      steps: [
        'Uma administradora abre **Usuários** e, sob o e-mail da encarregada, toca em **Depósitos:**.',
        'Desmarca **Todos os depósitos**, marca só Este e toca em **Salvar alterações**.',
        'A encarregada entra: em **Estoque** vê só Este, conta Este e registra as chegadas a Este.',
        'Quando alguém lhe passa um arquivo com linhas das duas filiais, o sistema recusa o arquivo inteiro e ela o separa.',
        'A administradora avisa que ela não receberá mais o alerta diário, que é da empresa inteira, e que veja **O que pedir** pela manhã.',
      ],
      outcome:
        'A encarregada trabalha com os números dela e não pode tocar nos da outra filial. A administradora continua vendo tudo e recebe os alertas da empresa.',
    },
    {
      title: 'Abrir uma loja de temporada',
      business: 'Roupas, catálogo de 40 produtos, um depósito central e uma loja nova',
      situation:
        'Criam o depósito Loja e querem enchê-lo com mercadoria de Central sem inventar números.',
      steps: [
        'Criam Loja com **Adicionar depósito** e dão a ela uma divisão de 15, com 85 para Central.',
        'Os produtos aparecem em Loja como **Sem dados**, com a nota de que nunca foi registrado o estoque deles ali.',
        'Importam nessa aba um arquivo com os 40 produtos do catálogo, estoque 0, os dias de entrega e o custo.',
        'A aba de Loja propõe **Transferir N de Central** em várias linhas. Aceitam as que fazem sentido para a abertura.',
        'Quando o caminhão chega, em **Pedidos → Transferências** tocam em **Registrar chegada** e **Chegou tudo**.',
      ],
      outcome:
        'A loja abre com estoque real e cada movimento registrado. Carregaram os dias e o custo desde o primeiro dia, então nenhuma linha usa os 15 dias estimados.',
    },
    {
      title: 'Quando mover sai mais caro que comprar',
      business: 'Distribuidora de bebidas, duas cidades a 300 km',
      situation:
        'O StockAI propunha mover 200 caixas de água entre cidades porque não havia rota configurada e supunha 1 dia e custo zero.',
      steps: [
        'Calculam o frete real: $1,10 por caixa e $60 por viagem.',
        'Em **Configurar depósitos → Rotas de transferência** salvam **De** Puerto, **Para** Capital, 1 dia, 1,10 e 60.',
        'A caixa de água custa $0,90. Mover 200 custa 200 × 1,10 + 60 = $280. Comprá-las custa 200 × 0,90 = $180.',
        'A linha agora diz **Pedir 200 ao fornecedor**, com a explicação de que transferir custa mais que comprar.',
        'Configuram também a rota de volta, que custa diferente.',
      ],
      outcome:
        'Deixam de mover água entre cidades. Nos produtos caros, onde o frete pesa pouco, a sugestão de transferir continua aparecendo.',
    },
  ],
  mistakes: [
    { wrong: 'Deixar em branco a divisão de um depósito que vende.', instead: 'Coloque o percentual dele. Em branco recebe demanda zero e sai do planejamento.' },
    { wrong: 'Passar unidades de um depósito a outro editando o estoque nos dois.', instead: 'Use uma transferência: deixa registro, não conta as unidades duas vezes e o destino as vê a caminho.' },
    { wrong: 'Tocar em Chegou tudo sem contar.', instead: 'Digite o que chegou com Registrar quantidades. Se faltar algo, fica Parcial e você pode encerrá-la com perda.' },
    { wrong: 'Carregar só alguns produtos em um depósito novo e deixar os demais sem registro.', instead: 'Carregue todos os que se vendem ali. Com estoque em dois depósitos, um produto sem registro é calculado como vazio.' },
    { wrong: 'Não configurar rotas e se surpreender por ele sempre propor transferir.', instead: 'Salve os dias e o custo reais, em cada sentido. Sem rota supõem-se 1 dia e custo zero.' },
    { wrong: 'Limitar uma pessoa a nenhum depósito achando que assim ela vê todos.', instead: 'Nenhum quer dizer nenhum. Para que ela veja tudo, marque Todos os depósitos.' },
  ],
  tryIt: [
    {
      task: 'Em uma conta de teste com os dados de exemplo, crie o depósito Norte com **Adicionar depósito**.',
      check: 'Aparece o seletor com **Todos**, principal e Norte, e a aba **Transferências** em **Pedidos**.',
    },
    {
      task: 'Com a aba Norte aberta, importe um CSV com Código, Existencia e Dias de entrega: SKU-004, 10, 15 e SKU-012, 5, 12.',
      check: 'Em **Todos**, SKU-004 mostra 7010 e SKU-012 mostra 2105, com quanto há em cada depósito.',
    },
    {
      task: 'Em **Configurar depósitos → Divisão da demanda** digite 70 em principal e apague Norte. Leia o aviso sem salvar. Depois digite 30 em Norte e salve.',
      check: 'Com Norte em branco você vê o aviso em vermelho. Com 70 e 30 a linha diz principal 70% e Norte 30%.',
    },
    {
      task: 'Na aba Norte procure SKU-004 (Azucar 2kg). Deve propor **Transferir N de principal**. Anote N e aceite.',
      check: 'Na aba principal SKU-004 baixa para 7000 menos N, e em **Pedidos → Transferências** aparece **Em trânsito**, com chegada amanhã porque não há rota.',
    },
    {
      task: 'Registre a chegada em duas partes: primeiro a metade com **Registrar quantidades**, depois **Chegou tudo**.',
      check: 'Passa por **Parcial** e termina em **Recebida**. Norte fica com 10 mais N de SKU-004, e a soma dos dois depósitos volta a ser 7010.',
    },
  ],
  faq: [
    {
      q: 'Posso mudar qual é o depósito principal?',
      a: 'Não pela tela: fica o primeiro que a sua conta teve. Você pode escolher o destino em cada pedido, em cada importação e em cada contagem.',
    },
    {
      q: 'Por que um produto aparece OK em Todos e Pedir JÁ em um depósito?',
      a: 'Porque **Todos** soma. A empresa pode ter bastante e um depósito estar vazio. É exatamente o caso que se resolve com uma transferência.',
    },
    {
      q: 'Um produto pode ter custo ou dias diferentes em cada depósito?',
      a: 'Sim, se você os carrega por depósito com um arquivo. O lápis de **Todos os produtos** grava o mesmo valor em todos. Na visão da empresa inteira usam-se os do depósito principal.',
    },
    {
      q: 'Posso transferir sem que o StockAI sugira?',
      a: 'Pelas telas não há um botão para uma transferência livre. Um sistema conectado pela API pode criá-la.',
    },
    {
      q: 'Enviei uma transferência por engano e já chegou uma parte. O que faço?',
      a: 'Já não é possível cancelar. Um administrador toca em **Reverter** e escreve o motivo: o recebido sai do destino e tudo volta à origem. Se parte já foi vendida no destino, a reversão é recusada.',
    },
    {
      q: 'O papel Somente leitura vê as transferências?',
      a: 'Sim, vê a lista e as sugestões, mas não os botões para criar, receber, cancelar nem encerrar.',
    },
  ],
  questions: [
    {
      q: 'Você tem Central, Norte e Sur. Digita 50 em Central e 25 em Norte, e deixa Sur em branco embora ali se venda todos os dias. O que acontece ao salvar?',
      options: [
        'Sur recebe demanda zero e sai do planejamento; Central fica com 66,7% e Norte com 33,3%',
        'Sur recebe automaticamente os 25% que faltam para 100',
        'Não deixa salvar porque não soma 100',
        'Sur mantém o percentual que tinha antes',
      ],
      why: 'Divide-se só entre os que têm valor: 50 ÷ 75 e 25 ÷ 75. A tela avisa em vermelho que Sur fica de fora.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Norte precisa de 120. Sur tem 300 unidades, vende 10 por dia e o ponto de pedido dele é 180. Por que o StockAI propõe comprar?',
      options: [
        'Porque Sur tem exatamente 30 dias de cobertura: emprestar algo o deixaria abaixo do mínimo',
        'Porque Sur está abaixo do seu ponto de pedido',
        'Porque 120 é mais que a metade do estoque de Sur',
        'Porque comprar é sempre melhor quando há fornecedor',
      ],
      why: '300 ÷ 10 = 30 dias. O depósito que empresta precisa manter 30 dias depois de emprestar, então não pode ceder nenhuma unidade.',
      more: '/docs/tutorial-compras/panel-de-compras',
    },
    {
      q: 'A rota entre dois depósitos leva 6 dias. O fornecedor desse produto entrega em 5. Há estoque de sobra no outro depósito. O que o StockAI recomenda?',
      options: [
        'Comprar: a transferência não chega antes do fornecedor',
        'Transferir: o estoque próprio sempre ganha',
        'Fazer as duas coisas pela mesma quantidade',
        'Nada, até você digitar o custo do produto',
      ],
      why: 'A transferência tem de chegar antes do fornecedor. Se demora o mesmo ou mais, não resolve a falta, e a linha explica isso.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Uma transferência de 100 unidades foi criada para o depósito errado. Já foi registrada a chegada de 20. Qual é a saída certa?',
      options: [
        'Um administrador a reverte com um motivo e as 100 voltam à origem',
        'Um analista a cancela e as 100 voltam à origem',
        'Encerrar com perda: assim as 80 pendentes voltam à origem',
        'Editar à mão o estoque dos dois depósitos',
      ],
      why: 'Cancelar só serve se nada chegou, e encerrar com perda registra uma perda. Reverter devolve o recebido e o que estava em viagem, se no destino ainda estão as 20.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Com a aba Sur aberta você importa um arquivo que traz uma coluna de depósito com o valor "norte" em todas as linhas. Existe um depósito Norte. Para onde entra o estoque?',
      options: [
        'Para Norte: a coluna do arquivo prevalece, e "norte" é o mesmo que Norte',
        'Para Sur, porque é a aba aberta',
        'Para um depósito novo chamado "norte"',
        'Para o principal, porque os dois dados não coincidem',
      ],
      why: 'A aba aberta só decide as linhas sem depósito. Os nomes não diferenciam maiúsculas, então não se cria um depósito repetido.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Uma empresa no plano Pro (1000 produtos) tem 600 produtos no depósito Central e quer carregá-los também em um segundo depósito. O que vai acontecer?',
      options: [
        'A importação para no teto: conta-se cada produto em cada depósito e seriam 1200',
        'Entra sem problema: continuam sendo 600 produtos',
        'Entram 400 e os demais ficam em Sem dados',
        'São apagados 200 produtos de Central para abrir espaço',
      ],
      why: 'O teto conta linhas de estoque, uma por produto e depósito. A importação é verificada inteira antes de gravar, então não fica carregada pela metade.',
      more: '/docs/administracion/limites-del-plan',
    },
  ],
}
