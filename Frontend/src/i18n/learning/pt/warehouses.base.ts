import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: 'Vários depósitos',
  summary: 'Criar depósitos, dividir a demanda, transferir mercadoria e limitar quais depósitos cada pessoa vê.',
  lesson: [
    'Com dois ou mais depósitos, **Estoque** mostra um seletor: **Todos** (a soma, só para leitura) e uma aba por depósito, onde se edita o estoque. Eles são criados com **Adicionar depósito**.',
    '**Divisão da demanda** diz que parte da venda sai de cada depósito. Sem divisão, toda a demanda vai para o depósito principal; um depósito em branco recebe zero e sai do planejamento.',
    'Antes de comprar, o StockAI verifica se outro depósito pode emprestar sem ficar em falta: quem empresta precisa manter o seu ponto de pedido e pelo menos 30 dias de cobertura.',
    'Uma transferência tira as unidades da origem ao ser enviada. Enquanto viaja não conta em nenhum depósito, mas conta como a caminho para o destino. A chegada é registrada em **Pedidos → Transferências**.',
    'Entre depósitos de entidades legais diferentes, a transferência fica **Aguardando aprovação** e o estoque não se move até um administrador aprová-la.',
    'Em **Usuários** um administrador pode limitar uma pessoa a certos depósitos. O plano decide quantos depósitos cabem: 1 no Grátis, 3 no Pro, 10 no Max.',
  ],
  guides: [
    { label: 'Estoque: depósitos e transferências', href: '/docs/tutorial-inventario/inventario' },
    { label: 'Pedidos: a aba Transferências', href: '/docs/tutorial-compras/pedidos' },
    { label: 'Usuários: limitar depósitos', href: '/docs/tutorial-administracion/usuarios' },
    { label: 'Planos e limites', href: '/docs/administracion/limites-del-plan' },
  ],
  questions: [
    {
      q: 'Você criou um segundo depósito e não configurou a divisão da demanda. A qual depósito o StockAI atribui a venda?',
      options: ['Toda ao depósito principal', 'Metade para cada um', 'Ao que tiver mais estoque', 'A nenhum, até você treinar de novo'],
      why: 'Sem percentuais, toda a demanda vai para o principal. A tela avisa, e a divisão é definida no menu Configurar depósitos.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Sua empresa abre um segundo depósito. Onde você o cria?',
      options: ['Em Estoque, com Adicionar depósito', 'Em Fornecedores, como mais um fornecedor', 'Em Minha conta', 'Escrevendo ao suporte'],
      why: 'Com um só depósito você vê o link Adicionar depósito em Estoque. A partir do segundo aparecem o seletor e o menu Configurar depósitos.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Você está no plano Grátis com um depósito e tenta criar outro. O que acontece?',
      options: [
        'O depósito não é criado e abre o aviso de limite do plano; o que você já tem continua igual',
        'Ele é criado, mas sem poder receber estoque',
        'Ele é criado e o anterior é apagado',
        'A conta fica bloqueada até pagar',
      ],
      why: 'O plano Grátis admite 1 depósito, o Pro 3 e o Max 10. Ao chegar ao teto a ação para e nada é apagado.',
      more: '/docs/administracion/limites-del-plan',
    },
    {
      q: 'Na aba Norte um produto diz Sem dados, com a nota de que nunca foi registrado o estoque dele ali. O que significa?',
      options: [
        'Não se sabe quanto há em Norte: falta carregar, e não é tratado como zero',
        'Que em Norte há zero unidades',
        'Que o produto foi descontinuado',
        'Que Norte não tem fornecedor',
      ],
      why: 'Quando todo o estoque está registrado em um só depósito, um produto sem registro nos outros não é suposto como zero. Carregue o estoque dele nesse depósito e ele terá sinal.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Você enviou 50 unidades de Central para Norte e elas ainda não chegaram. Onde contam?',
      options: [
        'Em nenhum depósito como estoque; contam como a caminho para Norte',
        'Nos dois ao mesmo tempo',
        'Continuam em Central até chegarem',
        'Já estão no estoque de Norte',
      ],
      why: 'A origem as perde ao enviar e o destino as ganha ao registrar a chegada. Enquanto isso são descontadas do que Norte pediria.',
      more: '/docs/conceptos/en-camino',
    },
    {
      q: 'De uma transferência de 40 chegaram 33 e as outras 7 se perderam na viagem. Como você registra?',
      options: [
        'Registrar quantidades com 33 e depois Encerrar com perda',
        'Chegou tudo, e depois editar o estoque à mão',
        'Cancelar a transferência e criar outra de 33',
        'Deixá-la Parcial para sempre',
      ],
      why: 'As chegadas parciais se somam. Encerrar com perda registra as 7 como perda em transferência sem mudar o estoque, porque já tinham saído da origem.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Dois depósitos pertencem a razões sociais diferentes e você os configurou assim. Um analista cria uma transferência entre eles. O que acontece com o estoque?',
      options: [
        'Não se move: a transferência fica Aguardando aprovação até um administrador decidir',
        'Sai da origem na hora',
        'Entra no destino sem passar pela origem',
        'É dividido ao meio entre os dois',
      ],
      why: 'Só é preciso aprovação quando os dois depósitos têm entidade legal e elas são diferentes. Ao aprovar, o estoque é verificado de novo.',
      more: '/docs/tutorial-inventario/inventario',
    },
    {
      q: 'Uma pessoa está limitada ao depósito Norte. O que ela pode fazer com uma transferência que vai de Norte para Sur?',
      options: [
        'Vê-la e enviá-la, mas não registrar a chegada em Sur',
        'Registrar a chegada em Sur, mas não enviá-la',
        'Tudo, porque a transferência toca o depósito dela',
        'Nada: nem sequer a vê',
      ],
      why: 'Uma transferência é vista de qualquer uma das pontas. Enviar afeta a origem e receber o destino, e cada ação exige ter esse depósito.',
      more: '/docs/tutorial-administracion/usuarios',
    },
  ],
}
