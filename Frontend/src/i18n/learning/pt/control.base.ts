import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Aprovações, orçamentos e controle",
  summary: "Quem autoriza uma compra, quanto se pode gastar e onde fica registrado.",
  lesson: [
    "Sem regras, os pedidos são enviados como de costume. Um administrador liga o controle em **Aprovação de pedidos**: marca **Quem pode aprovar** e adiciona uma regra, por exemplo “pedidos de 5.000 ou mais”.",
    "Um pedido que cumpre uma regra não sai para o fornecedor até alguém autorizado aprová-lo. Quem o fez clica em **Pedir aprovação**; quem aprova decide em **Pedidos**, quadro **Pedidos para aprovar**.",
    "Quem faz um pedido não o aprova, exceto abaixo do **Limite de autoaprovação** da regra. Recusar exige escrever o motivo.",
    "Uma linha sem preço é avaliada pelo custo cadastrado do produto. Se também não há custo, o valor é desconhecido e o pedido precisa de aprovação se alguma regra se aplicar a ele, seja qual for o valor.",
    "O **Orçamento de compras** coloca um teto no que se pede em um período. O simples avisa e registra o excesso. Com **Teto rígido**, o pedido é recusado, a menos que um administrador o autorize com um motivo.",
    "Pedir aprovação, aprovar, recusar, ultrapassar um orçamento e autorizar um excesso ficam em **O que aconteceu** com nome, data e motivo.",
  ],
  guides: [
    { label: "Aprovações de pedidos", href: "/docs/tutorial-compras/aprobaciones" },
    { label: "Aprovar por link", href: "/docs/tutorial-acceso-y-portales/aprobar-por-enlace" },
    { label: "Painel de compras", href: "/docs/tutorial-compras/panel-de-compras" },
    { label: "O que aconteceu", href: "/docs/tutorial-administracion/actividad" },
  ],
  questions: [
    {
      q: "A sua empresa não criou nenhuma regra de aprovação. O que acontece com um pedido de 80.000?",
      options: ["É enviado como de costume: nenhum pedido precisa de aprovação", "Espera o dono aprovar", "É recusado por ser grande demais", "É dividido em vários pedidos"],
      why: "O controle é opcional. Enquanto não houver regras nem cadeias ativas, tudo funciona como antes de existirem.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Quem pode criar uma regra de aprovação?",
      options: ["Um administrador com acesso a todos os depósitos", "Qualquer analista", "O fornecedor, pelo portal dele", "Quem fez o pedido"],
      why: "As regras governam os pedidos da empresa toda. Um administrador limitado a alguns depósitos não pode alterá-las.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Quem você pode marcar em “Quem pode aprovar”?",
      options: ["Administradores e analistas ativos", "Qualquer usuário, inclusive Somente leitura", "Só o dono da conta", "Os fornecedores de confiança"],
      why: "Aprovar uma compra é uma ação, e Somente leitura não pode agir. Se alguém deixa de estar ativo ou passa a Somente leitura, deixa de contar como aprovador.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "A regra diz “Pedidos de 5.000 ou mais”. Você gera um de exatamente 5.000. Precisa de aprovação?",
      options: ["Sim: a regra inclui esse valor", "Não: precisa ultrapassá-lo", "Só se o fornecedor for novo", "Só se tiver mais de 10 produtos"],
      why: "“Ou mais” inclui o valor exato. Se você quer que 5.000 passe, coloque a regra um pouco mais acima.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Um aprovador quer recusar um pedido. O que precisa fazer além de clicar em Recusar?",
      options: ["Escrever o motivo", "Ligar para o fornecedor", "Apagar o pedido", "Pedir permissão a outro aprovador"],
      why: "O motivo é obrigatório (pelo menos 3 letras) e chega por e-mail a quem fez o pedido, para saber o que corrigir.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Você é aprovador e recebeu um e-mail sobre um pedido pendente. Em que tela você decide?",
      options: ["Em Pedidos, quadro Pedidos para aprovar", "Em Aprovação de pedidos, dentro de Configurações", "Em Minha conta", "Em Fornecedores"],
      why: "A tela de Configurações é para escrever as regras. As decisões são tomadas em Pedidos, junto do pedido.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "O seu pedido ultrapassa em 300 um orçamento sem teto rígido. O que acontece?",
      options: ["Você ainda pode fazê-lo e o excesso fica registrado", "É sempre recusado", "É cortado até caber", "Vai para aprovação do fornecedor"],
      why: "Um orçamento simples avisa. O carrinho diz isso antes de gerar, e o excesso fica na atividade com quem o fez.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "O orçamento do mês tem Teto rígido e o seu pedido o ultrapassa. Você é analista. O que faz?",
      options: ["Reduz o pedido ou pede a um administrador que o autorize com um motivo", "Escreve você mesmo o motivo e envia", "Gera o pedido duas vezes", "Espera: o teto some sozinho em uma hora"],
      why: "Só um administrador pode ultrapassar um teto rígido, e precisa escrever por quê. Fica registrado como uma autorização.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
