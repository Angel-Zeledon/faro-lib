import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Assistente, avisos e conexões",
  summary: "Perguntar com os seus dados, falar com o aplicativo, receber avisos e conectar outros sistemas sem perder o controle.",
  lesson: [
    "O **Assistente IA** responde com os dados da sua conta e só com o que o seu papel pode ver. Ele lê, nunca altera nada: para fazer algo, leva você à tela onde se faz.",
    "Cada resposta diz de onde saiu. **Seus dados** são números conferidos; **Confira os números** avisa que algum não pôde ser conferido; **Resumo dos seus dados** é uma resposta sem IA.",
    "O **modo de voz** abre telas e responde perguntas. O que altera algo é mostrado primeiro (“Vou: …”) e espera o seu “sim”. O que não pode ser desfeito você clica com a mão.",
    "O **sino** traz o que precisa de uma decisão; **O que aconteceu** guarda tudo. O alerta diário sai às 8:00 UTC por e-mail, e por WhatsApp se o plano inclui e você vinculou o seu número.",
    "Os **Relatórios agendados** enviam um resumo por e-mail toda semana ou todo mês. Os **webhooks** avisam outro sistema quando algo ocorre na sua conta.",
    "Por **MCP**, o Claude ou o ChatGPT trabalham com a sua conta com as permissões de quem os conectou. Com acesso de leitura só consultam; o que não pode ser desfeito exige uma confirmação.",
  ],
  guides: [
    { label: "Assistente IA", href: "/docs/tutorial-datos-y-analisis/asistente" },
    { label: "Privacidade do assistente", href: "/docs/asistente/privacidad-del-asistente" },
    { label: "Relatórios agendados", href: "/docs/tutorial-administracion/reportes-programados" },
    { label: "O servidor MCP", href: "/docs/api-paso-a-paso/mcp" },
  ],
  questions: [
    {
      q: "Você escreve ao assistente: “envie o pedido OC-000012 ao fornecedor”. O que ele faz?",
      options: ["Não envia: diz em que tela isso se faz", "Envia e avisa você", "Envia se você for administrador", "Deixa agendado para amanhã"],
      why: "O assistente só lê. Um chat não pode mostrar uma confirmação nem dar um botão de desfazer, então as ações se fazem na tela delas, neste caso Pedidos.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "Uma resposta do assistente traz a etiqueta “Confira os números”. O que significa?",
      options: ["Que algum número não pôde ser conferido com os seus dados", "Que os seus dados estão danificados", "Que a resposta é falsa", "Que é preciso pagar para ver o detalhe"],
      why: "O StockAI compara cada número com os seus dados depois que o modelo responde. Se algum fica sem respaldo, ele diz e lista; compare na tela antes de decidir.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "No modo de voz você diz “salve o produto” e o painel mostra “Vou: clicar em “Salvar””. O que falta?",
      options: ["Dizer “sim” para fazer ou “não” para cancelar", "Nada: já foi salvo", "Digitar a senha", "Esperar um administrador aprovar"],
      why: "Abrir telas e buscar acontece na hora. O que altera dados é mostrado e espera um sim explícito.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "Qual é a diferença entre o sino e “O que aconteceu”?",
      options: ["O sino traz o que precisa de uma decisão; O que aconteceu guarda a história completa", "São a mesma coisa com outro nome", "O sino é só para administradores", "O que aconteceu só guarda erros"],
      why: "Se o sino tocasse a cada importação correta, ninguém o leria. A história completa, inclusive o informativo, está em O que aconteceu.",
      more: "/docs/tutorial-administracion/actividad",
    },
    {
      q: "Com que frequência pode sair um relatório agendado?",
      options: ["Toda semana ou todo mês", "A cada hora", "Só uma vez por ano", "Quando o fornecedor pedir"],
      why: "Você escolhe o dia e o horário, no fuso horário da empresa. Nos mensais o dia vai até 28, para que exista em todos os meses.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "O que é um webhook (aviso automático)?",
      options: ["Uma mensagem que o StockAI envia a um endereço do seu sistema quando algo ocorre", "Um vírus que é preciso apagar", "Um relatório impresso", "Uma cópia de segurança das suas vendas"],
      why: "Serve para que outro programa fique sabendo sem perguntar o tempo todo: por exemplo, quando um pedido é aprovado ou um produto entra em Pedir JÁ.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "Você conectou o Claude com uma chave somente leitura e pede que ele crie um pedido. O que acontece?",
      options: ["Ele não consegue: com acesso de leitura só consulta", "Cria mesmo assim", "Cria como rascunho escondido", "Pede permissão ao fornecedor"],
      why: "Com uma chave somente leitura não se mostram a ele ferramentas que escrevem. Para criar ou alterar algo ele precisa de acesso de escrita.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "Você pergunta ao assistente sobre um produto. O que sai do StockAI para o provedor de IA?",
      options: ["A sua pergunta e os dados necessários para respondê-la, nunca os seus arquivos completos", "Toda a base de dados da empresa", "As senhas da sua equipe", "Nada: o modelo roda no seu celular"],
      why: "Enviam-se a pergunta, as últimas mensagens e uma seleção de dados relacionados. A previsão e o semáforo são calculados no StockAI e não passam pelo modelo de linguagem.",
      more: "/docs/asistente/privacidad-del-asistente",
    },
  ],
}
