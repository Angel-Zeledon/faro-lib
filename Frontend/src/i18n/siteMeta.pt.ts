// Brazilian Portuguese page titles and descriptions (SEO).
import type { SiteMetaCopy } from './siteMeta'

export const pt: SiteMetaCopy = {
  home: {
    title: 'StockAI: previsão de vendas com IA, produto por produto',
    description:
      'A StockAI (Stock AI) prevê a venda de cada produto: modelos de IA competem sobre o seu histórico e são testados contra o seu passado. Com essa previsão, você sabe o que pedir.',
    keywords: [
      'previsão de vendas', 'projeção de vendas', 'previsão de demanda',
      'forecasting', 'demanda comprometida', 'cenários de demanda', 'S&OP',
      'distribuidores', 'atacadistas', 'compras', 'ruptura de estoque', 'Costa Rica', 'América Latina',
    ],
    imageAlt: 'StockAI: previsão de vendas com IA, produto por produto',
  },
  subpages: {
    pricing: {
      title: 'Preços da StockAI: Grátis, Pro ($59) e Max ($199) por mês',
      description:
        'A StockAI tem um plano Grátis para sempre, Pro a $59 e Max a $199 por mês, e um plano Corporativo sob cotação. ' +
        'O mesmo motor de previsão em todos; a API e o servidor MCP a partir do Pro.',
    },
    how: {
      title: 'StockAI: como funciona, das suas vendas à previsão e à compra',
      description:
        'Envie suas vendas em CSV ou Excel: os modelos competem para prever cada produto e, com essa previsão, ' +
        'a StockAI diz o que pedir. Os passos, a regra do semáforo e cada tela com capturas reais.',
    },
    faq: {
      title: 'Perguntas frequentes da StockAI: dados, previsão e compra',
      description:
        'Quais dados você precisa, como a previsão é medida, como se compra a StockAI, se ela funciona com vários depósitos, ' +
        'como aprende o prazo de cada fornecedor e quem vê seus dados na StockAI.',
    },
    security: {
      title: 'Segurança da StockAI: seus dados, permissões e exclusão completa',
      description:
        'Cada empresa vê somente os seus dados, permissões por função, credenciais criptografadas e exclusão completa se você sair. ' +
        'Assim a StockAI cuida das suas vendas e do seu estoque.',
    },
    contact: {
      title: 'Contato StockAI: WhatsApp, e-mail e telefone',
      description:
        'Fale com a equipe da StockAI pelo WhatsApp, por e-mail ou por telefone, crie sua conta ou experimente o aplicativo ' +
        'sem se cadastrar, com dados de exemplo.',
    },
  },
  developers: {
    title: 'API e servidor MCP da StockAI para desenvolvedores: documentação e exemplos',
    description:
      'Conecte seu ERP, POS ou sistema próprio à StockAI com a API, ou adicione a StockAI como conector MCP no Claude, ' +
      'no ChatGPT, no Cursor ou no VS Code. Chaves de leitura ou escrita, limites e a referência completa de endpoints e ferramentas.',
  },
  ogCard: {
    headline: ['Previsão de vendas', 'com IA, produto', 'por produto.'],
    lead: 'Modelos que competem sobre o seu histórico. Com essa previsão, você sabe o que pedir.',
    pill: '9 modelos competem por cada produto',
    chartTitle: 'Previsão por produto',
    chartRange: 'Faixa provável',
    history: 'Histórico',
    today: 'Hoje',
    forecast: 'Previsão',
  },
}
