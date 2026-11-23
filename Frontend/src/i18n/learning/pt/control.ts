import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Ligar as aprovações: escolher quem aprova e escrever uma regra que não trave o trabalho diário.",
    "Saber quanto vale um pedido para o StockAI, mesmo quando faltam preços.",
    "Pedir, aprovar, recusar e delegar sem deixar um pedido parado.",
    "Definir um orçamento simples ou com teto rígido e ler quanto resta de verdade.",
    "Usar o painel de caixa antes de comprar e encontrar depois quem autorizou o quê.",
  ],
  sections: [
    {
      title: "O que o StockAI controla e o que não controla",
      body: [
        "Há dois controles diferentes. A **aprovação** decide se um pedido já criado pode sair para o fornecedor. O **orçamento** olha, no momento de criar o pedido, se ele cabe no que a empresa quer gastar.",
        "Um pedido que espera aprovação existe e aparece em **Pedidos**, mas não pode ser enviado nem ter o PDF gerado. Ninguém consegue pular o controle deixando de pedir a aprovação: o pedido fica sujeito à regra desde que o valor a cumpre.",
        "O StockAI não movimenta dinheiro nem conhece a sua conta bancária. O orçamento mede o que se pede; o painel de caixa calcula vencimentos com o que você registrou.",
      ],
    },
    {
      title: "Ligar as aprovações",
      body: [
        "Quem faz isso é um administrador com acesso a todos os depósitos, em **Configurações**, seção Equipe, **Aprovação de pedidos**. Primeiro se marcam as pessoas: o StockAI não deixa criar uma regra se não há quem aprove, porque congelaria todos os pedidos.",
        "Uma regra pode valer para todos os pedidos ou só para um depósito ou um fornecedor. Dá para **Pausar** e **Reativar** sem perdê-la. Ao excluí-la, os pedidos que dependiam dela deixam de precisar de aprovação.",
      ],
      steps: [
        "Em **Quem pode aprovar**, marque pelo menos duas pessoas.",
        "Em **Adicionar uma regra**, escreva o **Valor a partir do qual se pede aprovação**.",
        "Se quiser, defina o **Limite de autoaprovação (opcional)**. Ele precisa ser maior que o valor da regra.",
        "Se quiser, escolha **Somente para o depósito** ou **Somente para o fornecedor**.",
        "Clique em **Adicionar regra** e confira se aparece **As aprovações estão ativas.**",
      ],
      warn: "Com regras ativas você não pode tirar o último aprovador. Marque outra pessoa primeiro ou pause as regras.",
    },
    {
      title: "Quanto vale um pedido",
      body: [
        "O valor é a soma das linhas: quantidade vezes preço, na moeda da sua empresa. As linhas em outra moeda são convertidas com a taxa que o pedido tinha.",
        "Se uma linha não tem preço, ou o preço é zero, ela é avaliada pelo custo cadastrado do produto: o mais alto entre os seus depósitos. Assim, deixar o preço em branco não serve para passar por baixo de uma regra. O preço do pedido não muda; é só a avaliação.",
        "Se também não há custo cadastrado, ou falta a taxa de câmbio, o valor é desconhecido e aparece **Valor desconhecido: faltam custos**. Desconhecido não é pequeno: o pedido precisa de aprovação se houver qualquer regra que coincida com o depósito e o fornecedor dele, e ninguém pode aprovar o próprio.",
      ],
      tip: "Cadastre os custos em Estoque. Um pedido com todos os custos é aprovado mais rápido do que um com lacunas.",
    },
    {
      title: "Pedir, decidir e autoaprovar",
      body: [
        "Quem pede a aprovação é um analista ou um administrador. Os aprovadores recebem um e-mail, e no sino aparece que há pedidos aguardando a decisão deles. Ao decidir, quem fez o pedido recebe um e-mail.",
        "Uma aprovação vale pelo valor que foi visto. Se depois o pedido passa a valer mais, por exemplo porque subiu o custo cadastrado de uma linha sem preço, ele volta para **Precisa de aprovação** e é preciso pedir de novo. Se vale menos, a aprovação continua valendo.",
        "Com várias regras que coincidem, manda a mais rígida: a que não permite autoaprovação ganha da que permite e, entre iguais, a de maior valor. Abaixo do limite de autoaprovação, quem fez o pedido pode aprová-lo se também for aprovador.",
      ],
      steps: [
        "Quem compra gera o pedido e clica em **Pedir aprovação**. O botão passa a **Aguardando aprovação**.",
        "Quem aprova abre **Pedidos**, quadro **Pedidos para aprovar**, e lê o valor, quem pediu, os fornecedores e o depósito.",
        "Clica em **Aprovar**, ou em **Recusar**, escreve o **Motivo da recusa (obrigatório)** e clica em **Recusar o pedido**.",
        "Se foi aprovado, quem o fez já pode enviá-lo. Se foi recusado, corrige o que faltava e pede outra vez, ou cancela e faz outro.",
      ],
    },
    {
      title: "Quando quem aprova não está",
      body: [
        "**Delegar minhas aprovações**, em Pedidos, nomeia um substituto entre duas datas, de no máximo um ano. Termina sozinha no último dia e pode ser revogada antes. O substituto decide só o que a pessoa substituída poderia decidir: os depósitos dela e o limite de autoaprovação dela. A decisão fica em nome das duas.",
        "Se a sua instalação tem os links de decisão ativados, o e-mail de aviso traz um botão que abre uma página para aprovar ou recusar sem entrar no aplicativo. Cada link é de uma só pessoa, vale uma vez e vence em 72 horas. Abrir a página não decide nada; é preciso clicar no botão.",
        "Também pode chegar por WhatsApp, se o plano inclui WhatsApp e a pessoa tem o número verificado.",
      ],
      steps: [
        "Em **Pedidos**, clique em **Delegar aprovações**.",
        "Escolha **Quem substitui você**, **Desde** e **Até (incluso)**. Escreva uma observação se quiser.",
        "Clique em **Salvar delegação**. Você verá quem substitui você e até quando.",
        "Para encerrá-la antes, clique em **Revogar**.",
      ],
      warn: "A delegação cobre as aprovações por regra. Em uma cadeia, cada nível é decidido por alguém que cumpre esse nível por si mesmo.",
    },
    {
      title: "Centros de custo e cadeias de aprovação",
      body: [
        "Um **centro de custo** é um lugar de onde se gasta, como uma filial ou um departamento. O pedido é lançado em um ao ser criado. Os centros podem ficar dentro de outros e nunca são apagados: são pausados, porque os pedidos antigos continuam apontando para eles.",
        "Uma **cadeia** pede vários níveis de assinatura conforme o valor. Cada faixa começa em um valor e tem um ou mais níveis, em ordem; cada nível é um papel ou pessoas nomeadas. Quem fez o pedido nunca aprova um nível e ninguém aprova dois níveis do mesmo pedido. Uma recusa em qualquer nível recusa o pedido.",
        "Uma cadeia padrão cobre os pedidos sem centro. Sem ela, esses pedidos ficam com **Falta centro ou cadeia** e não podem ser enviados até receberem um centro. Um pedido que ultrapassou um orçamento ao ser criado, ou que tem alguma linha sem valor conhecido, vai para a faixa mais alta da cadeia.",
      ],
      tip: "Se a tela diz que centros e cadeias não estão disponíveis nesta instalação, as regras de cima continuam funcionando.",
    },
    {
      title: "Orçamentos de compras",
      body: [
        "São criados no **Painel de compras**, quadro **Orçamento de compras**, com **Novo orçamento**. Quem os define são analistas e administradores. O período pode ser um mês, um trimestre ou um intervalo personalizado, e aplica-se à empresa toda, a um depósito, um fornecedor, uma categoria ou um centro de custo. Não pode haver dois ativos do mesmo escopo que se cruzem em datas.",
        "Ele conta os pedidos criados dentro do período que não foram cancelados. **Recebido** é o que já chegou, **A caminho** o que falta. O que resta é o valor menos as duas coisas. Um orçamento dentro de outro nunca pode usar mais do que resta ao de cima.",
        "O plano do que financiar primeiro só marca as linhas: dentro do orçamento, parcial ou adiado. Não cria pedidos nem altera quantidades. Com **Teto rígido**, um pedido que não cabe, ou que não pode ser medido porque falta custo ou taxa de câmbio, é recusado, a menos que um administrador o autorize com um motivo. Uma chave de API não pode autorizar.",
      ],
    },
    {
      title: "Caixa, pagamentos e registro",
      body: [
        "O painel **Caixa — contas a pagar** aparece no Painel de compras, junto do carrinho, quando há algo a pagar. Ele pega os pedidos enviados e não pagos e soma os dias de crédito de cada fornecedor. Escreva a sua **Caixa disponível:** e ele diz se a compra cabe nos próximos 30 dias.",
        "Ele entende prazos como “30 dias”, “2 meses” ou “contado” (a palavra que hoje reconhece para à vista). Um como “30/60/90” ou “a combinar” não é adivinhado: o que já foi enviado é listado à parte e, na compra nova, conta como à vista. Ao pagar uma fatura, clique em **Marcar como paga** em Pedidos; **Desmarcar pagamento** a devolve.",
        "Tudo fica em **O que aconteceu**: regras alteradas, aprovações pedidas, níveis assinados, recusas com o motivo, orçamentos ultrapassados e tetos autorizados. Na aba **Auditoria** um administrador filtra e exporta.",
      ],
    },
  ],
  examples: [
    {
      title: "Duas regras ao mesmo tempo",
      situation: "Regra A: pedidos de 5.000 ou mais, com autoaprovação abaixo de 8.000. Regra B: pedidos de 20.000 ou mais, sem autoaprovação. A compradora, que também é aprovadora, gera quatro pedidos.",
      table: {
        head: ["Pedido", "Regras que cumpre", "Precisa de aprovação?", "Ela pode aprovar?"],
        rows: [
          ["3.900", "Nenhuma", "Não", "Não é necessário"],
          ["6.200", "A", "Sim", "Sim: 6.200 é menor que 8.000"],
          ["9.500", "A", "Sim", "Não: 9.500 não é menor que 8.000"],
          ["24.000", "A e B", "Sim", "Não: B não permite"],
        ],
      },
      steps: [
        "3.900 é menor que 5.000: não cumpre nenhuma regra e é enviado como de costume.",
        "6.200 cumpre A e está abaixo do limite de autoaprovação (8.000): ela pede e aprova.",
        "9.500 cumpre A, mas já não está abaixo de 8.000: outra pessoa decide.",
        "24.000 cumpre A e B. Manda a mais rígida, B, que não permite autoaprovação.",
      ],
      result: "O limite de autoaprovação deixa fluir as compras médias e reserva as grandes para outra pessoa.",
    },
    {
      title: "Um pedido com uma linha sem preço",
      situation: "Regra: pedidos de 700 ou mais. O pedido tem 40 caixas a 12 cada uma e 30 sacos sem preço. O custo cadastrado do saco é 9,20 no Norte e 9,50 no Centro.",
      table: {
        head: ["Linha", "Quantidade", "Preço no pedido", "Avaliada a", "Valor"],
        rows: [
          ["Caixas", "40", "12,00", "12,00", "480"],
          ["Sacos", "30", "Sem preço", "9,50 (o custo mais alto)", "285"],
          ["Total", "", "", "", "765"],
        ],
      },
      steps: [
        "Caixas: 40 × 12 = 480.",
        "Sacos: sem preço, usa-se o custo mais alto cadastrado: 30 × 9,50 = 285.",
        "Total: 480 + 285 = 765. Como 765 é 700 ou mais, precisa de aprovação.",
        "Se o saco não tivesse nenhum custo cadastrado, o total seria desconhecido: também precisaria de aprovação, mesmo que a regra fosse de 50.000, e ninguém poderia aprovar o próprio pedido.",
      ],
      result: "Deixar um preço em branco não baixa o valor que o controle vê. Cadastrar o custo, sim, tira a dúvida.",
    },
    {
      title: "Quanto resta do orçamento do mês",
      situation: "Orçamento de junho para a empresa toda: 12.000. Recebido: 4.500. A caminho: 3.300. Hoje é 15 de junho (30 dias). Chega um pedido de 5.000.",
      table: {
        head: ["Item", "Conta", "Resultado"],
        rows: [
          ["Pedido até hoje", "4.500 + 3.300", "7.800"],
          ["Resta", "12.000 − 7.800", "4.200"],
          ["Parte usada", "7.800 ÷ 12.000", "65%"],
          ["Parte do mês", "15 ÷ 30", "50%"],
          ["Fechamento no ritmo atual", "7.800 × 30 ÷ 15", "15.600"],
          ["Excesso projetado", "15.600 − 12.000", "3.600"],
          ["O pedido de 5.000 ultrapassa em", "5.000 − 4.200", "800"],
        ],
      },
      steps: [
        "Soma-se o recebido e o que está a caminho: 7.800. Restam 4.200.",
        "Gastaram-se 65% com 50% do mês: o painel avisa que no ritmo atual o período fecha em 15.600, 3.600 acima.",
        "O pedido de 5.000 ultrapassa o que resta em 800.",
        "Sem teto rígido: dá para fazê-lo e o excesso de 800 fica registrado. Com teto rígido: é recusado, a menos que um administrador escreva o motivo.",
      ],
      result: "Olhar só o recebido (4.500) faria crer que restam 7.500. O que está a caminho já está comprometido.",
    },
    {
      title: "A compra cabe no caixa?",
      situation: "Há 600 já vencidos e 2.400 que vencem nos próximos 30 dias. O carrinho tem: A, 1.500 à vista; B, 2.000 a 45 dias; C, 800 com prazo “30/60/90”. A caixa disponível é 5.000.",
      table: {
        head: ["Parte", "Valor", "Entra nos 30 dias?"],
        rows: [
          ["Já comprometido", "600 + 2.400 = 3.000", "Sim"],
          ["Fornecedor A, à vista", "1.500", "Sim, vence hoje"],
          ["Fornecedor B, 45 dias", "2.000", "Não, vence depois dos 30 dias"],
          ["Fornecedor C, 30/60/90", "800", "Sim: prazo não legível, conta como à vista"],
        ],
      },
      steps: [
        "Esta compra dentro dos 30 dias: 1.500 + 800 = 2.300.",
        "Total necessário: 3.000 + 2.300 = 5.300.",
        "A caixa é 5.000, então não cabe: faltam 5.300 − 5.000 = 300.",
        "Os 2.000 de B ficam fora da janela pelo crédito do fornecedor.",
      ],
      result: "Se a dona confirma com C que o prazo é de 45 dias e o escreve no cadastro, a compra baixa para 1.500 na janela: 3.000 + 1.500 = 4.500, e cabe em 5.000.",
    },
  ],
  cases: [
    {
      title: "Pedidos divididos para não pedir permissão",
      business: "Atacadista de alimentos, 2 depósitos",
      situation: "A regra pede aprovação a partir de 5.000. O gerente nota dois pedidos no mesmo dia ao mesmo fornecedor, de 2.600 cada um. Juntos são 5.200.",
      steps: [
        "Abre **O que aconteceu**, aba **Auditoria**, e filtra os pedidos criados naquele dia por aquela pessoa.",
        "Confirma que a regra olha cada pedido separadamente, então nenhum a cumpria.",
        "No **Painel de compras** cria um **Novo orçamento** para esse fornecedor, por mês, com **Teto rígido**.",
        "Desde então, o segundo pedido é medido contra o que resta do mês, mesmo que seja pequeno.",
      ],
      outcome: "A regra cuida de cada pedido grande e o orçamento cuida da soma. As duas coisas juntas fecham a brecha.",
    },
    {
      title: "Um pedido urgente acima do teto",
      business: "Distribuidora de bebidas, temporada de calor",
      situation: "Orçamento do mês com teto rígido: 30.000. Recebido 14.000 e a caminho 9.500. É preciso pedir 8.000 de água engarrafada.",
      steps: [
        "A analista monta o pedido no **Painel de compras**. Restam 30.000 − 14.000 − 9.500 = 6.500, e o carrinho avisa que ultrapassa em 1.500.",
        "Ela lê **Somente um administrador pode autorizar este pedido.** e liga para a gerente.",
        "A gerente abre o mesmo pedido e escreve o **Motivo para ultrapassar o teto (obrigatório)**: onda de calor, pedido dos supermercados.",
        "Gera o pedido. Na atividade fica **Teto rígido ultrapassado com autorização**, com o nome dela e o motivo.",
      ],
      outcome: "A compra sai no mesmo dia e o fechamento do mês não tem surpresas: o excesso de 1.500 tem responsável e explicação.",
    },
    {
      title: "Mercadoria nova sem custos",
      business: "Roupa importada, 3 lojas",
      situation: "Cadastram 60 modelos novos sem custo e geram o pedido. A aprovadora vê **Valor desconhecido: faltam custos** e não sabe o que está aprovando.",
      steps: [
        "A aprovadora clica em **Recusar** e escreve o motivo: faltam os custos da coleção nova.",
        "O comprador cadastra os custos dos modelos em **Estoque**.",
        "Volta para **Pedidos** e clica em **Pedir aprovação**. Agora o pedido mostra o valor.",
        "A aprovadora revisa e clica em **Aprovar**.",
      ],
      outcome: "Aprova-se um número, não uma intenção. A loja inclui o custo na lista de passos para cadastrar produtos.",
    },
    {
      title: "Filiais com assinatura em dois níveis",
      business: "Autopeças, 4 filiais",
      situation: "As compras de cada filial são revisadas pelo chefe dela. A partir de 15.000 a gerência também deve assinar.",
      steps: [
        "A administradora cria quatro **Centros de custo**, um por filial, dentro de um chamado Filiais.",
        "Cria uma cadeia por filial: uma faixa a partir de 2.000 com Nível 1 **Pessoas nomeadas** (o chefe daquela filial), e outra a partir de 15.000 com esse mesmo Nível 1 e Nível 2 **Papel administrador**.",
        "Adiciona uma cadeia padrão para o que não tiver centro.",
        "Ao comprar, quem gera o pedido escolhe o **Centro de custo**.",
        "Um pedido de 16.400 espera primeiro o chefe e depois a gerência; um de 1.800 não entra na cadeia.",
      ],
      outcome: "Cada chefe decide o do dia a dia e a gerência só vê o que é grande. Ninguém assina duas vezes o mesmo pedido.",
    },
    {
      title: "Férias sem travar as compras",
      business: "Papelaria, volta às aulas",
      situation: "A única aprovadora sai por duas semanas justo quando entram os pedidos de cadernos.",
      steps: [
        "Antes de sair, abre **Pedidos** e clica em **Delegar aprovações**.",
        "Escolhe a chefe de vendas em **Quem substitui você**, coloca as datas e clica em **Salvar delegação**.",
        "A chefe de vendas vê em Pedidos o quadro **Pedidos para aprovar** com um aviso de que está substituindo uma aprovadora.",
        "Aprova seis pedidos. A delegação termina sozinha no último dia.",
      ],
      outcome: "Os cadernos chegaram a tempo. No registro, cada decisão mostra quem a tomou e em nome de quem.",
    },
  ],
  mistakes: [
    { wrong: "Colocar a regra tão baixa que tudo espera aprovação.", instead: "Comece com um valor que pegue de 10 a 20 por cento dos seus pedidos e ajuste depois de um mês." },
    { wrong: "Marcar um único aprovador.", instead: "Dois ou mais. Se há um e é ele quem faz o pedido, ninguém mais pode decidir, exceto abaixo do limite de autoaprovação." },
    { wrong: "Achar que aprovar um pedido o envia.", instead: "Aprovar só o libera. Alguém precisa enviá-lo depois em Pedidos." },
    { wrong: "Ler o que resta do orçamento olhando só o recebido.", instead: "Some também o que está a caminho: já está comprometido." },
    { wrong: "Deixar os fornecedores sem prazo de pagamento e confiar no painel de caixa.", instead: "Escreva o prazo no cadastro. Sem prazo, a compra nova conta como à vista." },
    { wrong: "Usar um orçamento simples quando a empresa não pode ultrapassar por nada.", instead: "Ative **Teto rígido**. O simples avisa e registra, mas deixa passar." },
  ],
  tryIt: [
    { task: "Com os dados de exemplo, abra **Aprovação de pedidos**, marque você em **Quem pode aprovar** e adicione uma regra de 1 com limite de autoaprovação de 1.000.000.", check: "A tela diz **As aprovações estão ativas.** e a regra aparece com os dois valores." },
    { task: "Aprove um produto no **Painel de compras** e gere o pedido. Abra-o em **Pedidos**.", check: "O pedido mostra **Precisa de aprovação** e, em vez de enviar, aparece **Pedir aprovação**." },
    { task: "Clique em **Pedir aprovação** e depois em **Aprovar** em **Pedidos para aprovar**.", check: "A marca de aprovação some: está abaixo do seu limite de autoaprovação, então você pôde decidir." },
    { task: "Crie um **Novo orçamento** do mês de 1, sem teto rígido, e aprove de novo um produto no carrinho. Depois edite e marque **Teto rígido**.", check: "Primeiro você lê que ainda pode fazê-lo e que ficará registrado. Com teto rígido, o carrinho pede o **Motivo para ultrapassar o teto (obrigatório)** porque você é administrador." },
    { task: "Deixe tudo como estava: pause a regra, desmarque **Orçamento ativo** e olhe **O que aconteceu**.", check: "A tela de aprovações diz que nenhum pedido precisa de aprovação, e na atividade estão os orçamentos e o pedido." },
  ],
  faq: [
    { q: "A aprovação impede de criar o pedido?", a: "Não. O pedido é criado, aparece em Pedidos e as unidades contam como a caminho. O que para é a saída: não é enviado nem se gera o PDF." },
    { q: "O que acontece se eu excluir uma regra com pedidos esperando?", a: "Os pedidos que dependiam só dela deixam de precisar de aprovação. Se preferir não soltá-los, pause a regra depois de decidi-los." },
    { q: "Um administrador pode aprovar sem estar marcado?", a: "Não para as regras: aprovar exige estar marcado em Quem pode aprovar ou substituir alguém que esteja. Em uma cadeia decide quem cumpre o nível." },
    { q: "Quando um orçamento começa a projetar o fechamento?", a: "A partir do terceiro dia do período. Antes diz que ainda é cedo, porque com um ou dois dias a projeção seria ruído." },
    { q: "Cancelei um pedido. Ele devolve dinheiro ao orçamento?", a: "Sim: os pedidos cancelados não contam. Se você o reabre, volta a contar." },
    { q: "Os orçamentos convertem moedas?", a: "Uma linha em outra moeda conta pelo valor registrado quando o pedido foi criado. Se não havia taxa de câmbio, ela não é somada e o painel diz quantas linhas ficaram de fora." },
  ],
  questions: [
    {
      q: "Aprovaram um pedido seu que valia 8.000, com uma linha sem preço. Antes de enviá-lo, alguém aumenta o custo cadastrado desse produto e o pedido passa a valer 9.200. O que acontece?",
      options: ["Volta a precisar de aprovação: o aprovado foi 8.000", "É enviado: já estava aprovado", "Enviam-se só 8.000", "Aprova-se sozinho por ser o mesmo pedido"],
      why: "A aprovação vale pelo valor que foi visto. Se o pedido passa a valer mais, é preciso pedir de novo; se vale menos, continua valendo.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Uma linha de 30 unidades não tem preço e o produto tem um custo cadastrado de 9,50. Quanto ela soma ao pedido para a regra?",
      options: ["285: é avaliada pelo custo cadastrado", "0: sem preço não vale nada", "30: uma unidade monetária por peça", "Nada: a linha é ignorada"],
      why: "30 × 9,50 = 285. Deixar o preço em branco não serve para passar por baixo de uma regra.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Luis, que só vê o depósito Norte, delega as aprovações a Marta. Chega um pedido para o depósito Sul. Marta pode decidi-lo por essa delegação?",
      options: ["Não: ela só decide o que Luis poderia decidir", "Sim: a delegação dá a ela todos os depósitos", "Sim, se Luis avisar por e-mail", "Só se o pedido for pequeno"],
      why: "Quem substitui nunca pode mais do que quem delega: os mesmos depósitos e o mesmo limite de autoaprovação.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Orçamento do mês: 12.000. Recebido 4.500, a caminho 3.300. Quanto resta?",
      options: ["4.200", "7.500", "8.700", "12.000"],
      why: "12.000 − 4.500 − 3.300 = 4.200. O que está a caminho já está comprometido, mesmo que não tenha chegado.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "No painel de caixa, um fornecedor dá a você 45 dias de crédito. Como conta a parte dele do carrinho nos próximos 30 dias?",
      options: ["Não conta: vence depois da janela", "Conta inteira, porque é pedido hoje", "Conta a metade", "Conta como à vista"],
      why: "Cada linha é datada pelo crédito do fornecedor. A tela diz quanto da compra cai fora da janela.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Uma cadeia tem dois níveis e o mesmo administrador cumpre os dois. Ele já aprovou o primeiro. O que acontece com o segundo?",
      options: ["Outra pessoa precisa assinar: ninguém aprova dois níveis do mesmo pedido", "Ele mesmo aprova com outro clique", "Aprova-se sozinho", "É pulado, porque já há uma assinatura"],
      why: "Dois níveis querem dizer dois olhares. Ao pedir a aprovação, o StockAI confere se há pessoas diferentes para cada nível.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
  ],
}
