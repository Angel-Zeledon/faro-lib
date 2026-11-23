import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Escolher o papel certo para cada pessoa e explicar o que ele pode e o que não pode fazer.",
    "Convidar alguém, reenviar o convite e saber por que a pessoa continua em Pendente.",
    "Limitar uma pessoa a certos depósitos ou a certas permissões sem emprestar a senha de outra.",
    "Tirar o acesso de quem sai da empresa sem deixar portas abertas: usuário, chaves e aplicativos conectados.",
    "Encontrar quem fez uma alteração, proteger as contas com verificação em duas etapas e saber como se pedem os dados da empresa.",
  ],
  sections: [
    {
      title: "Os três papéis, com exatidão",
      body: [
        "**Somente leitura** vê todas as telas, usa o assistente e escreve mensagens para a equipe. Não altera nada: não aprova compras, não recebe mercadoria, não envia arquivos.",
        "**Analista** faz o trabalho diário: envia vendas, treina previsões, edita estoque, fornecedores e regras do semáforo, e gera, envia, recebe, marca como pagos e cancela pedidos. Não administra pessoas nem as configurações da empresa.",
        "**Administrador** faz tudo isso e também cuida das pessoas, da aprovação de pedidos, da moeda, do fuso horário e da frequência com que as compras são calculadas, da automação e do modelo de IA da empresa.",
      ],
      tip: "Comece pelo papel mais baixo que permita à pessoa trabalhar. Subir um papel leva segundos; desfazer um erro em 200 produtos, não.",
    },
    {
      title: "Convidar uma pessoa",
      body: [
        "O convite sai de **Configurações**, seção **Equipe**, tela **Usuários**. Só um administrador a vê, e o próprio e-mail dele precisa estar verificado, porque o StockAI vai escrever a outra pessoa em nome da sua empresa.",
        "A pessoa fica em **Pendente** até abrir o link do e-mail e ativar a conta. O link vale 30 horas. Se venceu ou não chegou, o envelope da linha dela (**Reenviar e-mail de verificação**) envia um novo.",
      ],
      steps: [
        "Clique em **Criar usuário**.",
        "Escreva o **Nome completo (opcional)** e o **E-mail** dessa pessoa. Não use um e-mail compartilhado.",
        "Escolha o **Papel**. Analista já vem marcado; mude se for o caso.",
        "Clique em **Criar usuário** e leia o aviso: ele diz se o convite saiu ou se não pôde ser enviado.",
        "Se não pôde ser enviado, a conta fica pendente. Quando o e-mail funcionar, reenvie o convite com o envelope.",
      ],
      warn: "Um e-mail só pode pertencer a uma conta do StockAI. Se a pessoa já criou uma empresa própria com esse e-mail, o convite é recusado.",
    },
    {
      title: "Status: quem pode entrar hoje",
      body: [
        "**Ativo** entra. **Pendente** ainda não confirmou o e-mail. **Inativo** e **Suspenso** não entram: o corte é imediato, mesmo que o aplicativo estivesse aberto. Os dois são revertidos voltando para **Ativo** e mantêm o nome da pessoa em tudo o que ela fez.",
        "Ninguém pode alterar o próprio status nem se excluir. E o StockAI não deixa excluir, rebaixar, desativar nem trocar o e-mail do último administrador ativo com acesso a todos os depósitos, para que a empresa não fique sem quem a administre.",
        "Trocar o e-mail de alguém o devolve para **Pendente**: é preciso verificar o endereço novo antes de entrar outra vez.",
      ],
    },
    {
      title: "Depósitos: limitar onde, não o quê",
      body: [
        "Se a empresa tem dois ou mais depósitos, embaixo do e-mail de cada pessoa aparece **Depósitos**. Ali você decide quais depósitos ela vê e altera. O papel continua o mesmo: um analista limitado ao depósito Norte é analista no Norte e nada fora dele.",
        "Quem está limitado vê apenas os números dos seus depósitos. O que é da empresa toda, como a auditoria, os relatórios agendados ou o resumo mensal, não é mostrado nem enviado a ele. O alerta diário chega, calculado só com os depósitos dele.",
        "Um administrador limitado a alguns depósitos não pode ampliar o acesso de ninguém nem alterar as regras de aprovação, e quem ele convidar começa com esses mesmos depósitos.",
      ],
      warn: "Nenhum depósito marcado significa nenhum, não todos. A pessoa entra e não vê estoque.",
    },
    {
      title: "Papéis personalizados",
      body: [
        "Um **papel personalizado** é uma lista de permissões com nome que se coloca em cima do papel da pessoa. Serve para que alguém possa menos do que o papel permite: por exemplo, um analista que trabalha com o estoque mas não aprova compras.",
        "As permissões são marcadas uma a uma: ver e gerenciar estoque, aprovar compras, exportar dados, gerenciar integrações, ver a auditoria e outras. Se você marcar só algumas, a pessoa perde as demais no clique seguinte.",
        "Pelo menos um administrador ativo deve ficar sem papel personalizado, ninguém altera o próprio papel personalizado, e um papel que alguém tem atribuído não pode ser excluído até reatribuir essas pessoas.",
      ],
      steps: [
        "No fim de **Usuários**, abra **Papéis personalizados** e clique em **Novo papel**.",
        "Escreva o **Nome** e a **Descrição**, e marque as **Permissões** que ele vai ter.",
        "Clique em **Salvar papel**.",
        "Na linha da pessoa, escolha o papel no seletor. **Sem papel personalizado** volta a deixá-la só com o papel dela.",
      ],
      warn: "Um papel personalizado limita a pessoa, não as chaves de API. Uma chave mantém a permissão de leitura ou de leitura e escrita.",
    },
    {
      title: "Proteger as contas",
      body: [
        "A **Verificação em duas etapas** pede, além da senha, um código de 6 dígitos que um app do celular mostra. Cada pessoa a ativa em **Minha conta**, cartão Segurança, e guarda os códigos de recuperação: cada um vale uma única vez se o celular se perder.",
        "Um administrador pode **Exigir para toda a organização**, mas primeiro precisa tê-la ativa. Ao exigir, quem não a tinha é desconectado e a configura ao entrar de novo. Vale para quem entra com senha; quem entra com Google, Microsoft ou o provedor da empresa segue as regras desse provedor.",
        "Em **Sessões e senhas** um administrador define, se quiser, a duração máxima da sessão, o encerramento por inatividade, o tamanho e a validade da senha, as sessões simultâneas e o bloqueio por tentativas falhas. Vazio significa sem limite. Em **IPs permitidos** dá para aceitar só o endereço de rede do escritório.",
      ],
      tip: "Antes de ativar IPs permitidos, olhe o seu endereço atual nesse mesmo cartão. O servidor recusa uma alteração que deixaria você de fora.",
    },
    {
      title: "Chaves de API e limites do plano",
      body: [
        "Uma **chave de API** é uma senha para outro sistema (o seu programa de vendas, um script). São criadas em **Automação**, aba **Chaves de API**, nos planos com API: Pro, Max e Corporativo. **Somente leitura** atua como um usuário de Somente leitura; **Ler e escrever**, como um analista. Nenhuma chave pode ser administrador, e nenhuma chega a usuários, chaves nem à exclusão da conta.",
        "A chave aparece uma única vez, ao ser criada. Ela não pertence a quem a criou: continua funcionando mesmo que essa pessoa fique inativa, até alguém clicar em **Revogar**.",
        "Os limites do plano estão em **Minha conta**, cartão **Uso e limites**: usuários, produtos, depósitos, previsões salvas, treinamentos e chaves. Ao chegar a um deles, só aquela ação para. Contam todos os usuários criados, também os inativos e os pendentes.",
      ],
    },
    {
      title: "Quem fez o quê, e os dados da empresa",
      body: [
        "**O que aconteceu** tem duas abas. **Atividade** conta o que ocorreu e qualquer papel lê. **Auditoria** diz quem mudou o quê, com o valor de antes e o de depois, e só é vista por um administrador com acesso a todos os depósitos. Filtra-se por tipo de objeto, ação, pessoa, resultado e datas, e baixa-se com **Exportar CSV**.",
        "Baixar todos os dados da empresa ou apagar a empresa inteira não tem botão no aplicativo: um administrador da conta faz isso pela API, ou nós fazemos se você nos escrever do e-mail da sua conta. Senhas e chaves nunca vão nessa cópia.",
        "Apagar a empresa pede que você escreva uma confirmação, não pode ser desfeito e é recusado enquanto houver uma assinatura que se renova: primeiro é preciso cancelá-la.",
      ],
      warn: "Excluir um usuário e apagar a empresa são coisas diferentes. A lixeira de uma linha tira só aquela pessoa.",
    },
  ],
  examples: [
    {
      title: "Cabe mais uma pessoa?",
      situation: "Uma distribuidora de cosméticos tem o plano Pro, que admite 5 usuários. Quer convidar uma compradora nova.",
      table: {
        head: ["Pessoa", "Papel", "Status", "Ocupa uma vaga?"],
        rows: [
          ["Dona", "Administrador", "Ativo", "Sim"],
          ["Comprador", "Analista", "Ativo", "Sim"],
          ["Responsável pelo depósito", "Analista", "Ativo", "Sim"],
          ["Vendedor", "Somente leitura", "Pendente", "Sim"],
          ["Assistente que saiu", "Analista", "Inativo", "Sim"],
        ],
      },
      steps: [
        "Contam todos os usuários criados: 3 ativos + 1 pendente + 1 inativo = 5.",
        "O teto do plano Pro é 5. Restam 5 − 5 = 0 vagas.",
        "Ao clicar em **Criar usuário** abre-se **Você atingiu o limite do seu plano** e nada é criado.",
        "Saídas: excluir a assistente que não volta (5 − 1 = 4, sobra 1 vaga) ou pedir mais espaço.",
      ],
      result: "Um usuário inativo continua ocupando uma vaga. Se a pessoa não vai voltar e você precisa do lugar, exclua; se ela pode voltar, vale mais ampliar o plano.",
    },
    {
      title: "O que cada um vê com depósitos limitados",
      situation: "Uma farmácia tem três depósitos. Do xarope infantil há 300 unidades no Central, 120 no Norte e 80 no Sul.",
      table: {
        head: ["Pessoa", "Depósitos marcados", "Unidades que vê"],
        rows: [
          ["Gerente de compras", "Todos", "500"],
          ["Encarregada regional", "Norte e Sul", "200"],
          ["Responsável do Norte", "Norte", "120"],
          ["Conta mal configurada", "Nenhum", "Não vê nenhum depósito"],
        ],
      },
      steps: [
        "Todos: 300 + 120 + 80 = 500.",
        "Norte e Sul: 120 + 80 = 200.",
        "Só o Norte: 120.",
        "Sem nenhum marcado não há depósitos para somar: a tela não mostra estoque.",
      ],
      result: "O mesmo produto dá números diferentes e todos estão certos. Se alguém diz que falta estoque, olhe primeiro quais depósitos estão marcados para ele.",
    },
    {
      title: "Quantas chamadas faz uma integração",
      situation: "No plano Pro cada chave pode fazer 120 chamadas por minuto e 2.000 por dia. A loja de ferragens quer saber se é suficiente.",
      table: {
        head: ["Uso", "Conta", "Chamadas por dia", "Cabe em 2.000?"],
        rows: [
          ["Consultar a cada minuto das 8:00 às 18:00", "10 horas × 60", "600", "Sim"],
          ["Envio noturno do arquivo, em partes", "400 chamadas", "400", "Sim"],
          ["As duas coisas com a mesma chave", "600 + 400", "1.000", "Sim"],
          ["Consultar a cada 30 segundos o dia todo", "2 × 60 × 24", "2.880", "Não"],
        ],
      },
      steps: [
        "Consulta durante o dia: 10 × 60 = 600 chamadas.",
        "Com o envio noturno: 600 + 400 = 1.000, metade do teto.",
        "A cada 30 segundos o dia todo: 2 por minuto × 60 minutos × 24 horas = 2.880.",
        "2.880 − 2.000 = 880 chamadas seriam recusadas por dia.",
      ],
      result: "Consultar a cada minuto no horário de trabalho é mais que suficiente. Consultar mais vezes não traz dados mais novos se o arquivo é carregado à noite.",
    },
    {
      title: "Uma política de sessões, com o relógio na mão",
      situation: "O administrador define em Sessões e senhas: duração máxima de 10 horas, encerramento por inatividade de 60 minutos, 5 tentativas falhas e 30 minutos de bloqueio. A compradora entra às 7:30.",
      steps: [
        "Duração máxima: 7:30 + 10 horas = 17:30. Nessa hora ela precisa entrar de novo, mesmo que esteja trabalhando.",
        "Inatividade: o último clique foi às 12:05, então a sessão se encerra às 13:05 (12:05 + 60 minutos).",
        "Ao voltar, ela erra a senha 5 vezes seguidas e às 13:20 a conta é bloqueada até as 13:50.",
        "Às 13:30 digita a senha certa e também não entra. Pode esperar até as 13:50, redefinir a senha ou pedir a um administrador que clique em **Desbloquear**.",
      ],
      result: "Os três relógios correm separados. O bloqueio não se pula com a senha certa: espera-se, redefine-se ou um administrador o retira.",
    },
  ],
  cases: [
    {
      title: "Deixar de compartilhar uma única conta",
      business: "Loja de ferragens, 1 depósito, plano grátis",
      situation: "O dono e o comprador entram com o mesmo e-mail. Alguém baixou o estoque de 40 produtos e ninguém sabe quem foi. A responsável pelo depósito também quer consultar.",
      steps: [
        "O dono abre **Minha conta** e vê em **Uso e limites** que o plano grátis admite 2 usuários e há 1.",
        "Em **Usuários** clica em **Criar usuário** e cadastra o comprador com o próprio e-mail e o papel **Analista**.",
        "Troca a senha que compartilhavam em **Minha conta**, cartão Segurança.",
        "Para incluir a responsável pelo depósito, clica em **Preciso de mais espaço** em **Uso e limites**.",
        "Na próxima vez que aparece uma alteração estranha, abre **O que aconteceu**, aba **Auditoria**, e filtra por **Pessoa**.",
      ],
      outcome: "Cada alteração passa a ter um nome. A responsável pelo depósito espera a ampliação do plano em vez de usar a conta de outra pessoa.",
    },
    {
      title: "Uma rede com um encarregado por filial",
      business: "Farmácia, 3 filiais, plano Max",
      situation: "Cada responsável deve receber e contar só na sua filial. Um deles recebeu por engano a mercadoria de outra.",
      steps: [
        "O administrador abre **Usuários** e, embaixo do e-mail de cada responsável, clica em **Depósitos: Todos**.",
        "Desmarca **Todos os depósitos**, marca a filial correspondente e clica em **Salvar alterações**.",
        "A gerente de compras fica com todos.",
        "Um responsável pergunta por que o relatório semanal não chega: ele é da empresa toda, e uma pessoa com depósitos limitados não o recebe.",
      ],
      outcome: "Cada responsável vê e movimenta só o que é seu, e o alerta diário traz só a filial dele. O relatório semanal vai para a gerente.",
    },
    {
      title: "O comprador vai para a concorrência",
      business: "Atacadista de alimentos, plano Pro",
      situation: "O comprador pede demissão na sexta. Ele montou a conexão com o programa de vendas, aprovava pedidos e tinha o StockAI conectado ao Claude.",
      steps: [
        "Em **Aprovação de pedidos**, a administradora marca outra pessoa em **Quem pode aprovar** antes de tirá-lo.",
        "Em **Usuários**, na seta **Alterar status**, coloca-o em **Inativo**.",
        "Em **Automação**, aba **Chaves de API**, cria uma chave nova para o programa de vendas, troca a chave lá e clica em **Revogar** na antiga.",
        "Em **Aplicativos conectados**, clica em **Desconectar** no que ele aprovou.",
        "Na aba **Avisos automáticos**, clica em **Rotacionar chave** no webhook que ele configurou e atualiza o sistema que o recebe.",
        "Revisa a **Auditoria** dos últimos dias dele.",
      ],
      outcome: "Nenhuma porta fica aberta: nem o usuário dele, nem a chave que ele conhecia, nem o aplicativo. O programa de vendas continuou funcionando com a chave nova.",
    },
    {
      title: "Um analista que não deve exportar",
      business: "Cosméticos, distribuidora de 2 marcas",
      situation: "Uma das marcas pede que os temporários não possam baixar relatórios nem alterar integrações.",
      steps: [
        "A administradora abre **Papéis personalizados** e clica em **Novo papel**: nome Temporário.",
        "Marca ver previsões, ver estoque e gerenciar estoque. Deixa sem marcar exportar dados, aprovar compras e gerenciar integrações.",
        "Clica em **Salvar papel** e escolhe Temporário na linha das três pessoas temporárias, que são analistas.",
        "Uma delas tenta baixar o relatório em PDF e o aplicativo diz que o papel personalizado não inclui essa permissão.",
      ],
      outcome: "Elas continuam recebendo e contando mercadoria, mas não levam arquivos nem mexem em conexões. Quando a temporada acaba, passam para Inativo.",
    },
    {
      title: "Celular perdido numa segunda às sete",
      business: "Distribuidora veterinária, 6 pessoas, plano Max",
      situation: "A empresa exige a verificação em duas etapas. O chefe do depósito perdeu o celular e não consegue entrar para receber um caminhão.",
      steps: [
        "Primeiro tenta um código de recuperação: na tela de entrada clica em **Usar um código de recuperação**. Ele não os guardou.",
        "A administradora abre **Minha conta**, cartão Segurança, lista **Quem tem**, e clica em **Redefinir** na linha dele.",
        "O chefe do depósito entra com a senha e configura o app no celular novo.",
        "Desta vez baixa os códigos de recuperação e clica em **Já os guardei**.",
      ],
      outcome: "Ele recebe o caminhão naquela manhã. A empresa inclui na lista de entrada de pessoal: guardar os códigos de recuperação.",
    },
  ],
  mistakes: [
    { wrong: "Compartilhar um usuário para economizar uma vaga.", instead: "Um usuário por pessoa. Com contas compartilhadas a auditoria não consegue dizer quem fez o quê, e tirar um deixa todos de fora." },
    { wrong: "Achar que Inativo libera uma vaga do plano.", instead: "Inativos e pendentes também contam. Exclua quem não vai voltar se você precisa do lugar." },
    { wrong: "Desativar quem pediu demissão e deixar vivas as chaves de API.", instead: "A chave não é da pessoa: crie uma nova, troque no outro sistema e revogue a antiga." },
    { wrong: "Deixar alguém sem nenhum depósito marcado achando que assim vê todos.", instead: "Marque **Todos os depósitos**. Nenhum marcado significa que não vê nenhum." },
    { wrong: "Tornar todos administradores para ninguém pedir permissão.", instead: "Analista basta para comprar, receber e treinar. Mantenha dois administradores: um que trabalha e um de reserva." },
    { wrong: "Exigir a verificação em duas etapas numa segunda cedo, sem avisar.", instead: "Avise antes: quem não a tem é desconectado naquele momento e a configura ao entrar de novo." },
  ],
  tryIt: [
    { task: "Abra **Minha conta** e procure em **Uso e limites** quantos usuários você tem e quantos o seu plano admite.", check: "Você vê uma linha como “1 de 2” em Usuários. Em uma conta de teste o máximo é 5." },
    { task: "No fim de **Usuários**, abra **Papéis personalizados** e crie um papel Consulta só com ver previsões e ver estoque. Não o atribua a ninguém.", check: "O papel aparece com “0 pessoas” e as duas permissões. Dá para excluí-lo porque ninguém o tem." },
    { task: "Abra **Sessões e senhas** e leia a nota sobre o que acontece sem política. Não salve nada.", check: "O cartão diz “Sem política: tudo funciona como sempre.”" },
    { task: "Abra o sino, clique em **Ver todo o histórico** e procure o papel Consulta que você acabou de criar.", check: "Aparece “Papel personalizado criado” com a hora. Como administrador, na aba **Auditoria** você vê também quem fez." },
    { task: "Tente convidar alguém de uma conta de teste e leia a mensagem.", check: "Nada é enviado: uma conta de teste não tem e-mail verificado, então não pode escrever a ninguém. Em uma conta normal verificada, a pessoa aparece em **Pendente**." },
  ],
  faq: [
    { q: "Um usuário de Somente leitura recebe o alerta diário?", a: "Não. O alerta é um chamado para agir e vai para administradores e analistas. Somente leitura pode ver o mesmo no sino e em O que aconteceu." },
    { q: "Posso ter dois administradores?", a: "Sim, e é recomendável. Se o único administrador perder o acesso, ninguém mais pode convidar nem alterar papéis pelo aplicativo." },
    { q: "O que acontece com os pedidos aprovados por alguém que deixo inativo?", a: "Nada. Continuam aprovados e com o nome dele. A partir desse momento ele deixa de contar como aprovador, então confira se sobra outro." },
    { q: "Suspenso é mais forte que Inativo?", a: "Os dois cortam o acesso do mesmo jeito e os dois se revertem. A diferença aparece se você usa cadastro automático com o seu provedor de identidade: só um administrador do StockAI reativa um suspenso." },
    { q: "A verificação em duas etapas afeta as minhas chaves de API?", a: "Não. Uma chave é de um sistema, não de uma pessoa. Proteja-a guardando-a só nesse sistema e revogando-a quando não for mais necessária." },
    { q: "Um papel personalizado muda na hora o que a pessoa pode fazer?", a: "O servidor verifica em cada ação, então uma permissão retirada vale a partir do próximo clique. Não é preciso sair e entrar." },
  ],
  questions: [
    {
      q: "O seu plano Pro admite 5 usuários. Você tem 4 ativos e 1 inativo, e quer convidar uma pessoa. O que acontece?",
      options: ["Não é criada: o inativo também ocupa uma vaga", "É criada: os inativos não contam", "É criada e o inativo se apaga sozinho", "É criada, mas como Somente leitura"],
      why: "O teto conta todos os usuários criados, em qualquer status. Você pode excluir quem não volta ou pedir mais espaço; o StockAI não apaga ninguém por conta própria.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "A encarregada da filial Norte deve ver e movimentar só o seu depósito. O que você faz?",
      options: ["Na linha dela em Usuários, desmarca Todos os depósitos e marca só o Norte", "Dá a ela o papel Somente leitura", "Cria uma empresa separada para o Norte", "Apaga os outros depósitos da tela dela"],
      why: "O controle Depósitos limita onde o papel dela vale, sem mudar o que ela pode fazer. Continua sendo analista, mas só no Norte.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "O programa de vendas usa uma chave criada por um funcionário que você acabou de deixar Inativo. O que acontece com a chave?",
      options: ["Continua funcionando até alguém revogá-la", "Para de funcionar na hora", "Passa a ser somente leitura", "É apagada em 30 dias"],
      why: "Uma chave pertence à empresa e não a quem a criou. Por isso, quando alguém sai, cria-se uma nova para o outro sistema e revoga-se a que essa pessoa conhecia.",
      more: "/docs/tutorial-administracion/automatizacion",
    },
    {
      q: "Um colega perdeu o celular com o app de códigos e não guardou os códigos de recuperação. Como ele entra?",
      options: ["Um administrador clica em Redefinir na verificação em duas etapas dele e ele a configura de novo", "Precisa criar outra conta com outro e-mail", "É preciso tirar a exigência da empresa toda", "Não dá: ele perde a conta"],
      why: "Redefinir tira o app registrado e encerra a sessão dele. Ele entra com a senha e configura outra vez no celular novo.",
      more: "/docs/tutorial-administracion/mi-cuenta",
    },
    {
      q: "Você tira a permissão Exportar dados do papel personalizado de alguém que está usando o aplicativo. A partir de quando vale?",
      options: ["A partir do próximo clique", "Depois que sair e entrar de novo", "A partir do dia seguinte", "Depois que o administrador reiniciar o aplicativo"],
      why: "O servidor lê o papel em cada ação. Não há espera nem é preciso pedir que a pessoa saia.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "Um analista limitado ao depósito Sul diz que nunca recebe o relatório agendado das segundas. Por quê?",
      options: ["O relatório é da empresa toda e não é enviado a quem tem depósitos limitados", "O e-mail dele está bloqueado", "Analistas não recebem relatórios", "Os relatórios só saem por WhatsApp"],
      why: "Um relatório com totais da empresa mostraria depósitos que ele não deve ver. O alerta diário chega, calculado com o depósito dele.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
  ],
}
