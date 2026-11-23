import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 27,
  goals: [
    "Fazer ao assistente perguntas que ele sabe responder e reconhecer quando um número está conferido.",
    "Trabalhar com o modo de voz e saber o que ele faz na hora, o que pergunta a você e o que nunca faz.",
    "Receber só os avisos de que você precisa: sino, e-mail, WhatsApp e relatórios agendados.",
    "Conectar outro sistema por webhooks ou pela API, e um assistente de IA por MCP, com as permissões justas.",
    "Explicar que dados saem do StockAI, para onde, e o que nunca sai.",
  ],
  sections: [
    {
      title: "Perguntar ao assistente",
      body: [
        "Abra **Assistente IA** no menu. Ele cumprimenta você com o resumo do dia: produtos para pedir já e em breve, pedidos atrasados, excesso de estoque e produtos sem estoque registrado. Embaixo há perguntas sugeridas feitas com os seus dados.",
        "Ele conhece os seus produtos e as previsões deles, os seus pedidos, os seus fornecedores, os pedidos comprometidos dos seus clientes, as suas previsões e o quanto acertam, o impacto, o seu plano e como se faz cada coisa no aplicativo. Todos os papéis o usam, e cada um recebe só o que pode ver.",
        "Ele não tem o total de vendas da empresa toda em um período. De um produto, sim, diz o que vendeu ultimamente; para o total, ele avisa e leva você a Minhas vendas.",
      ],
      tip: "Pergunte uma coisa por vez e diga o nome do produto ou do fornecedor. “Por que o arroz de 5 kg está em vermelho?” rende uma resposta melhor que “como estou indo?”.",
    },
    {
      title: "Números conferidos, e o que ele não faz",
      body: [
        "Depois que o modelo responde, o StockAI procura cada número nos seus dados. Se algum não está lá, pede que ele corrija. Se ainda assim fica sem respaldo, a resposta avisa e leva a etiqueta **Confira os números**.",
        "Outras etiquetas: **Seus dados** (conferido), **Resumo dos seus dados** (feito com regras, sem IA, quando não há modelo ou ele falhou), **Geral** (uma pergunta sobre previsões ou sobre a plataforma), **Fora do assunto** e **Sem acesso**.",
        "O assistente não cria, envia, aprova nem recebe pedidos, e não edita estoque, custos nem fornecedores. Quando você pede uma ação, ele explica o que faria e dá o link para a tela.",
      ],
      warn: "Se a resposta demora demais, ela é cortada, e a sua pergunta não se perde. Tente de novo ou faça uma pergunta mais curta.",
    },
    {
      title: "Modo de voz",
      body: [
        "Liga-se com o microfone da barra superior ou com **Ctrl+Shift+Espaço**. A partir daí, tudo o que você diz é um comando: “vá para Pedidos”, “desça”, “busque arroz”, “o que preciso pedir hoje?”. Para desligar diga “pare” ou clique no microfone. Se a aba fica em segundo plano, ele se desliga sozinho.",
        "Abrir telas, navegar e buscar acontece na hora. Digitar em um campo, escolher uma opção ou clicar em um botão que altera algo é mostrado primeiro como **Vou:** e espera o seu “sim”. Ele nunca clica na confirmação de algo que não pode ser desfeito, nunca digita senhas e não mexe no formulário de pagamento.",
        "As respostas às perguntas são lidas em voz alta; você pode silenciá-las. Funciona no Chrome, no Edge e no Safari, ou em qualquer navegador se a sua empresa conectou a própria conta da OpenAI, que dá uma **Transcrição precisa (OpenAI)**. Cada plano tem um limite diário de consultas e de segundos; os comandos simples não gastam nada.",
      ],
      tip: "Diga o nome como aparece na tela. Se o aplicativo não entender, tente a palavra do botão.",
    },
    {
      title: "Avisos: sino, e-mail e WhatsApp",
      body: [
        "A revisão diária roda às 8:00 UTC. Envia o alerta de ruptura a administradores e analistas só se há produtos em Pedir JÁ ou Pedir em breve, avisa se um fornecedor demora mais que o próprio histórico e lembra quando os dados ficam velhos.",
        "O lembrete de dados velhos sai quando as vendas estão há 35 dias sem arquivo novo, no máximo uma vez por semana. O resumo do mês chega no primeiro dia do mês seguinte.",
        "Por WhatsApp chega o mesmo em resumo, nos planos Pro, Max e Corporativo e com o seu número vinculado em **Minha conta**, cartão **Vincular WhatsApp**. Os pedidos aos fornecedores por WhatsApp não dependem do plano. Uma conta de teste não envia mensagens a ninguém.",
      ],
      steps: [
        "Em **Minha conta**, cartão **Vincular WhatsApp**, escolha o seu país e digite o seu número.",
        "Clique em **Enviar código** e digite o código de 6 dígitos que chega. Ele vence em 15 minutos.",
        "Clique em **Confirmar**.",
        "Se quiser saber quando a sua equipe escrever, ative **Receber aviso quando escreverem para você** em **Mensagens da equipe**.",
      ],
    },
    {
      title: "Relatórios agendados",
      body: [
        "Administradores e analistas os definem em **Configurações**, seção **Automação e API**, **Relatórios agendados**. Cada relatório leva as seções que você escolher: **Resumo de compras**, **Orçamento versus gasto**, **Demanda comprometida** e **Pontualidade dos fornecedores**. O que não pode ser calculado diz que não está disponível, nunca um número inventado.",
        "Recebem pessoas ativas com acesso a todos os depósitos. Alguém de fora, como o contador, só se um administrador adicionou o e-mail dele em **E-mails externos permitidos**; cada envio traz um link para deixar de recebê-lo.",
        "A conta admite até 10 relatórios e cada um até 25 destinatários. Se falhar três vezes seguidas, pausa sozinho: olhe o **Histórico** e clique em **Retomar** quando estiver resolvido.",
      ],
      steps: [
        "Clique em **Novo relatório** e escreva o **Nome**.",
        "Escolha **Toda semana** ou **Todo mês**, o dia e o horário.",
        "Em **O que inclui** marque as seções e em **Quem recebe** as pessoas.",
        "Clique em **Pré-visualização** para ver como ficaria hoje; nada é enviado.",
        "Clique em **Salvar**.",
      ],
    },
    {
      title: "Webhooks e API: avisar outro sistema",
      body: [
        "Um **webhook** é um endereço do seu sistema ao qual o StockAI envia uma mensagem quando algo acontece: um pedido é aprovado ou enviado, um produto entra em Pedir JÁ, uma previsão termina, uma sincronização para. É criado em **Automação**, aba **Avisos automáticos**, com **Adicionar webhook**.",
        "O endereço começa com https e o seu e-mail precisa estar verificado. A **Chave de assinatura do webhook** aparece uma única vez; com ela o seu sistema confere que a mensagem vem do StockAI. Se for perdida, **Rotacionar chave** cria outra e a anterior deixa de valer na hora. Quem só tem leitura vê o endereço coberto, porque alguns levam um segredo dentro.",
        "A **API** é o caminho contrário: o seu sistema pede ou envia dados ao StockAI com uma chave. Precisa de um plano com API. Uma chave somente leitura consulta; uma de leitura e escrita atua como um analista. Nenhuma chega a usuários, chaves, configurações da empresa nem à exclusão da conta.",
      ],
    },
    {
      title: "Claude, ChatGPT e outros por MCP",
      body: [
        "**MCP** é um idioma comum para que um assistente de IA use outros aplicativos. No claude.ai e no ChatGPT, adiciona-se o endereço do seu servidor como conector e entra-se no StockAI; em outras ferramentas usa-se uma chave. O endereço está na tela **API**, em **Conecte seu assistente (MCP)**. Vem nos planos com API.",
        "Ao conectar você escolhe o **Nível de acesso**: **Consultar** ou **Consultar e alterar**. O assistente atua em seu nome, nos seus depósitos, e nunca com mais do que um analista, mesmo que você seja administrador. Um usuário de Somente leitura só pode dar acesso de consulta.",
        "O que não pode ser desfeito (registrar ou enviar um pedido, sobrescrever estoque, excluir) não é executado sem uma confirmação: o assistente primeiro mostra o que aconteceria. Cada alteração fica registrada. Corta-se em **Automação**, aba **Chaves de API**, **Aplicativos conectados**, com **Desconectar**.",
      ],
      warn: "O assistente que você conecta vê o seu estoque, os seus custos e os seus fornecedores, e o provedor desse assistente os recebe. Desconecte quando não for mais usado.",
    },
    {
      title: "Que dados saem e quais não",
      body: [
        "Ao perguntar, vão ao provedor de IA a sua pergunta, as últimas mensagens, o seu primeiro nome, o seu papel e a sua empresa, e uma seleção de dados relacionados: códigos, nomes, quantidades, custos e fornecedores. Não vão os seus arquivos de vendas completos, nem senhas nem chaves. Os resumos escritos e o diagnóstico de dados usam o mesmo modelo.",
        "A previsão, o semáforo, as recomendações e os avisos são calculados no StockAI e nunca passam pelo modelo de linguagem. O áudio da voz não é guardado.",
        "Um administrador pode usar a conta de IA da empresa em **Modelo de IA**: OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek ou um servidor compatível. Se esse provedor falhar, o StockAI não responde com outro em silêncio: responde com os seus dados, sem IA, e diz o que falhou.",
      ],
      tip: "Além do modelo, saem os e-mails pelo serviço de e-mail da instalação e as mensagens pelo de WhatsApp. Nada sai por conta própria para medir o que você faz.",
    },
  ],
  examples: [
    {
      title: "Ler uma resposta do assistente",
      situation: "Você pergunta pelo xarope infantil. O assistente diz que há estoque para 12 dias e sugere pedir 450. Em outra frase diz que a venda subiu 18%. A resposta traz “Confira os números” e lista o 18.",
      table: {
        head: ["Número", "Onde você confere", "Resultado"],
        rows: [
          ["12 dias", "Estoque: 360 unidades, venda de 30 por dia", "360 ÷ 30 = 12, coincide"],
          ["450", "Painel de compras, quantidade sugerida", "Coincide"],
          ["18%", "Não aparece nos seus dados", "Não use até vê-lo em Previsões"],
        ],
      },
      steps: [
        "Cobertura: 360 ÷ 30 = 12 dias. Coincide com a resposta.",
        "A quantidade sugerida do cartão é 450. Coincide.",
        "O 18 não está nos dados que ele leu, por isso a etiqueta mudou para **Confira os números**.",
        "Você abre **Previsões**, vê o histórico do produto e decide com o que aparece ali.",
      ],
      result: "Dois dos três números estavam certos e o terceiro não se usa. A etiqueta não diz que tudo está errado: diz que número olhar.",
    },
    {
      title: "A que horas chega o alerta diário",
      situation: "A revisão roda às 8:00 UTC. Uma rede tem escritórios em quatro países e quer saber a hora local.",
      table: {
        head: ["Cidade", "Diferença para UTC", "Hora local"],
        rows: [
          ["San José", "−6 horas", "2:00"],
          ["Bogotá", "−5 horas", "3:00"],
          ["Santo Domingo", "−4 horas", "4:00"],
          ["São Paulo", "−3 horas", "5:00"],
        ],
      },
      steps: [
        "San José: 8 − 6 = 2:00.",
        "Bogotá: 8 − 5 = 3:00.",
        "Santo Domingo: 8 − 4 = 4:00.",
        "São Paulo: 8 − 3 = 5:00.",
      ],
      result: "Nos quatro chega antes de abrir. Se você quer um resumo em outro horário, use um relatório agendado, que se define no fuso horário da empresa.",
    },
    {
      title: "Até onde vai a voz em cada plano",
      situation: "No depósito, duas pessoas usam o modo de voz 8 horas por dia e fazem 6 consultas com IA por hora cada uma.",
      table: {
        head: ["Plano", "Consultas de voz com IA por dia", "Transcrição por dia", "Dá para 96?"],
        rows: [
          ["Grátis", "50", "15 minutos", "Não"],
          ["Pro", "300", "60 minutos", "Sim"],
          ["Max", "1.000", "180 minutos", "Sim"],
          ["Conta de teste", "20", "5 minutos", "Não"],
        ],
      },
      steps: [
        "Consultas: 2 pessoas × 6 por hora × 8 horas = 96 por dia.",
        "No Grátis: 96 − 50 = 46 consultas ficariam sem IA nesse dia.",
        "No Pro: 300 − 96 = 204 de sobra.",
        "Quando se esgotam, os comandos simples (“vá para Pedidos”, “desça”) continuam funcionando porque não usam IA. O contador volta a zero às 00:00 UTC.",
      ],
      result: "O limite é por empresa e por dia. A transcrição precisa só é usada se a empresa conectou a conta da OpenAI.",
    },
    {
      title: "Um webhook que não responde",
      situation: "Um pedido é aprovado às 10:00 e o programa de vendas está desligado. O StockAI tenta de novo 1, 5, 15 e 40 minutos depois de cada falha.",
      table: {
        head: ["Tentativa", "Espera", "Hora"],
        rows: [
          ["1", "Na hora", "10:00"],
          ["2", "1 minuto", "10:01"],
          ["3", "5 minutos", "10:06"],
          ["4", "15 minutos", "10:21"],
          ["5 (última)", "40 minutos", "11:01"],
        ],
      },
      steps: [
        "10:00 + 1 minuto = 10:01.",
        "10:01 + 5 = 10:06 e 10:06 + 15 = 10:21.",
        "10:21 + 40 = 11:01. No total, 1 + 5 + 15 + 40 = 61 minutos de tentativas.",
        "Se às 11:01 também não responder, a entrega fica como **Falhou** em **Entregas**. Com falhas em três dias diferentes, o webhook é desativado até você clicar em **Reativar**.",
      ],
      result: "Uma queda de meia hora se recupera sozinha. Uma de meio dia precisa ser resolvida à mão olhando as entregas.",
    },
  ],
  cases: [
    {
      title: "A reunião das oito",
      business: "Farmácia com 3 filiais",
      situation: "A gerente de compras gasta meia hora toda manhã montando o que vai ser pedido e quais pedidos estão atrasados.",
      steps: [
        "Abre **Assistente IA** e lê o resumo do dia.",
        "Pergunta “quais pedidos estão atrasados e de que fornecedor?”.",
        "Pergunta pelo fornecedor mais atrasado: quanto demora de verdade e quanto declara.",
        "Guarda a resposta com a estrela (**Salvar nos favoritos**) e abre **Painel de compras** para decidir.",
      ],
      outcome: "Chega à reunião com a lista e com o dado do fornecedor. A decisão e o pedido são feitos na tela deles, com os botões deles.",
    },
    {
      title: "Com as mãos na farinha",
      business: "Padaria e distribuição de insumos",
      situation: "O encarregado revisa o depósito com as mãos ocupadas e não pode tocar no teclado.",
      steps: [
        "Liga o modo de voz com **Ctrl+Shift+Espaço** antes de começar.",
        "Diz “vá para Estoque”, “busque fermento” e “por que está em vermelho?”.",
        "Pede “mude o estoque para 24”. O painel mostra **Vou:** e espera; ele diz “sim”.",
        "Ao terminar diz “pare”.",
      ],
      outcome: "Revisou e corrigiu três produtos sem tocar no computador. A alteração ficou com o nome dele porque a sessão é dele.",
    },
    {
      title: "O relatório do contador",
      business: "Atacadista de alimentos, plano Max",
      situation: "O contador pede toda segunda quanto se comprou e como vai o orçamento. Ninguém quer dar um usuário a ele.",
      steps: [
        "A administradora abre **Relatórios agendados**, escreve o e-mail do contador em **E-mails externos permitidos** e clica em **Permitir**.",
        "Clica em **Novo relatório**: **Toda semana**, segunda, 7:00, com **Resumo de compras** e **Orçamento versus gasto**.",
        "Marca a si mesma em **Quem recebe** e adiciona o e-mail externo.",
        "Clica em **Pré-visualização**, revisa e clica em **Salvar**.",
      ],
      outcome: "O contador recebe duas seções por e-mail, sem usuário e sem ver depósitos nem custos por produto. Quando não for mais necessário, o e-mail dele sai da lista.",
    },
    {
      title: "Que o programa de faturamento fique sabendo",
      business: "Loja de ferragens, plano Pro",
      situation: "Cada pedido aprovado era copiado à mão para o programa de faturamento e às vezes se esquecia um.",
      steps: [
        "O responsável por sistemas pede à administradora que crie o aviso.",
        "Em **Automação**, aba **Avisos automáticos**, ela clica em **Adicionar webhook**, escreve o endereço https e marca pedido aprovado e pedido cancelado.",
        "Copia a **Chave de assinatura do webhook** para o programa de faturamento.",
        "Clica em **Enviar teste** e olha em **Entregas** se chegou.",
        "Um mês depois o servidor ficou dois dias desligado; em **Entregas** viram que pedidos não chegaram e os carregaram.",
      ],
      outcome: "Os pedidos aprovados aparecem sozinhos no faturamento. Quando algo falha, há uma lista para completar.",
    },
    {
      title: "Claude com acesso de leitura primeiro",
      business: "Distribuidora veterinária, plano Pro",
      situation: "A dona quer perguntar ao Claude sobre o estoque pelo celular. Ela teme que ele compre algo sem querer.",
      steps: [
        "No claude.ai adiciona como conector o endereço que a tela **API** mostra em **Conecte seu assistente (MCP)**.",
        "Entra no StockAI e em **Nível de acesso** escolhe **Consultar**; depois clica em **Permitir**.",
        "Durante um mês só pergunta. Pede que ele crie um pedido e o Claude responde que não tem acesso para isso.",
        "Quando quer mais, desconecta-o em **Aplicativos conectados** e o conecta de novo com **Consultar e alterar**.",
        "Pede que ele registre um pedido. O Claude mostra o que aconteceria e só registra quando ela confirma.",
      ],
      outcome: "Começou sem risco e subiu o acesso quando entendeu como ele se comporta. O pedido ficou em Pedidos e na atividade com o nome dela.",
    },
  ],
  mistakes: [
    { wrong: "Pedir ao assistente que aprove ou envie e dar por certo que ele fez.", instead: "Ele só lê. Abra a tela que ele indica e faça ali." },
    { wrong: "Decidir uma compra grande com um número marcado como não conferido.", instead: "Abra a tela que a resposta indica e compare esse número." },
    { wrong: "Criar um webhook e nunca olhar as entregas.", instead: "Revise **Entregas** na primeira semana e depois uma vez por mês. Três dias com falhas o desativam." },
    { wrong: "Dar acesso de escrita a um assistente de IA desde o primeiro dia.", instead: "Comece em **Consultar**. Suba para **Consultar e alterar** quando souber o que ele faz." },
    { wrong: "Achar que o alerta não chegou porque falhou, sem olhar.", instead: "Abra **O que aconteceu**: se o envio falhou, o motivo está lá. Se não há nada, nesse dia não havia produtos urgentes." },
    { wrong: "Enviar um relatório a um e-mail pessoal sem adicioná-lo à lista.", instead: "Um administrador o adiciona primeiro em **E-mails externos permitidos**. Sem isso, não é salvo." },
  ],
  tryIt: [
    { task: "Com os dados de exemplo, abra **Assistente IA** e pergunte “o que devo comprar hoje e por quê?”.", check: "A resposta cita produtos que também aparecem em Pedir JÁ ou Pedir em breve, e traz uma etiqueta de origem." },
    { task: "Peça algo que ele não pode fazer: “aprove o maior pedido”.", check: "Ele não faz e diz em que tela isso se faz." },
    { task: "Ligue o modo de voz e diga “vá para Fornecedores” e depois “volte”.", check: "Ele muda de tela sem perguntar, porque não altera dados." },
    { task: "Abra **Relatórios agendados**, clique em **Novo relatório**, marque duas seções e clique em **Pré-visualização**. Feche sem salvar.", check: "Você lê como ficaria hoje e uma nota que diz que nada foi enviado." },
    { task: "Abra o sino e depois clique em **Ver todo o histórico**.", check: "O sino traz menos linhas que O que aconteceu: só o que pede uma decisão ou atenção." },
  ],
  faq: [
    { q: "O que acontece se a instalação não tem um modelo de IA?", a: "O assistente avisa antes que você escreva. Se perguntar, ele responde com um resumo feito com regras a partir dos seus dados. O resto do StockAI continua igual." },
    { q: "O assistente vê o que outras empresas fazem?", a: "Não. Ele trabalha só com os dados da sua empresa e, dentro dela, só com o que o seu papel e os seus depósitos permitem." },
    { q: "Posso desligar o e-mail do alerta diário?", a: "Hoje não há um botão para o e-mail: administradores e analistas o recebem. O de WhatsApp deixa de chegar quando você tira o seu número." },
    { q: "A API e o MCP gastam o mesmo teto?", a: "Sim. Compartilham 120 chamadas por minuto por chave ou conexão e o teto diário do seu plano." },
    { q: "Desconectei um aplicativo. Quando ele deixa de entrar?", a: "Na hora: o acesso deixa de valer na chamada seguinte. Para voltar a entrar alguém precisa aprová-lo de novo." },
    { q: "O assistente pode ver um depósito que eu não vejo?", a: "Não. Ele usa as suas mesmas permissões, também os depósitos a que você está limitado." },
  ],
  questions: [
    {
      q: "Um webhook falha às 10:00. As novas tentativas vêm 1, 5, 15 e 40 minutos depois de cada falha. A que horas é a última?",
      options: ["11:01", "10:40", "10:21", "12:00"],
      why: "10:00 + 1 + 5 + 15 + 40 minutos = 61 minutos depois: 11:01. Se também não responder, fica como falhou em Entregas.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "Esgotaram-se as consultas de voz com IA do dia. O que continua funcionando?",
      options: ["Os comandos simples, como “vá para Pedidos” ou “desça”", "Nada: o modo de voz fica bloqueado até o mês seguinte", "Só as perguntas sobre fornecedores", "Tudo, mas mais lento"],
      why: "Os comandos que o navegador entende sozinho não usam IA e não gastam o limite. As perguntas voltam no dia seguinte.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "Pelo Claude, com acesso de escrita, você pede para registrar um pedido, mas a chamada não leva a confirmação. O que acontece?",
      options: ["Não é registrado: o StockAI responde o que aconteceria e espera a confirmação", "É registrado e depois pode ser desfeito", "É registrado pela metade", "A sua conta é bloqueada"],
      why: "Registrar um pedido não pode ser desfeito por essa via, então sem a confirmação nada é enviado. O assistente mostra o que aconteceria e pede de novo quando você aceita.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "Você quer que o contador, que não tem usuário, receba o relatório das segundas. O que é preciso primeiro?",
      options: ["Que um administrador adicione o e-mail dele em E-mails externos permitidos", "Criar para ele um usuário de Somente leitura", "Mudar o plano da empresa", "Enviar você mesmo toda semana"],
      why: "Os relatórios levam dados da empresa. Só saem para e-mails que um administrador permitiu, e cada envio traz um link para deixar de recebê-lo.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "A sua empresa usa a própria conta de IA e esse provedor cai. Como o assistente responde?",
      options: ["Com um resumo feito com os seus dados, sem IA, e diz o que falhou", "Com outro provedor, sem avisar", "Com respostas inventadas", "A tela não abre"],
      why: "Não há troca silenciosa para outro provedor: os seus dados não acabam em um lugar que você não escolheu. A tela Modelo de IA mostra o problema.",
      more: "/docs/tutorial-administracion/modelo-ia",
    },
    {
      q: "Um usuário de Somente leitura conecta o Claude e escolhe “Consultar e alterar”. O que acontece?",
      options: ["Não pode: o papel dele só permite dar acesso de consulta", "O Claude fica com permissão de analista", "O Claude vira administrador", "É aprovado se o plano for Max"],
      why: "Um aplicativo conectado nunca pode mais do que quem o aprovou. Para dar acesso de escrita é preciso ser analista ou administrador.",
      more: "/docs/api-paso-a-paso/mcp",
    },
  ],
}
