import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: 'Fornecedores',
  summary: 'O cadastro, o prazo de entrega, os mínimos, as faixas de preço e o Scorecard.',
  lesson: [
    'Em **Fornecedores** você cadastra de quem compra. Só o **Nome** é obrigatório, e é a chave: escreva-o igual nos seus produtos, porque a comparação ignora maiúsculas mas não abreviaturas.',
    'O prazo de entrega usado é o primeiro que existir: o aprendido de 3 ou mais entregas completas, o da ficha do produto, o do cadastro do fornecedor, ou 15 dias marcados como **estimado**.',
    '**Variabilidade (dias)** aumenta a margem de segurança e **Frequência de pedido (dias)** faz a quantidade durar até a sua próxima compra.',
    '**Mínimo por pedido** (MOQ) é um piso por produto. O **Pedido mínimo (valor)** do fornecedor é pelo pedido inteiro e é usado pelo **Plano com restrições**. As **Faixas de preço** avisam quando vale a pena pedir mais.',
    'O **Scorecard** mede o que cada fornecedor cumpre: **% No prazo**, **% Fill rate**, **Promessas cumpridas** e **Tendência**. «(provisório)» quer dizer que sai de uma única entrega.',
    'Excluir um fornecedor o desativa: os pedidos dele se conservam, o nome fica reservado e é possível **Reativar**.',
  ],
  guides: [
    { label: 'Fornecedores', href: '/docs/tutorial-compras/proveedores' },
    { label: 'Scorecard', href: '/docs/tutorial-compras/scorecard' },
    { label: 'Prazo de entrega aprendido', href: '/docs/conceptos/tiempo-de-entrega-aprendido' },
    { label: 'Portal do fornecedor', href: '/docs/tutorial-acceso-y-portales/portal-del-proveedor' },
  ],
  questions: [
    {
      q: 'Você vai cadastrar um fornecedor novo e só sabe o nome dele. Dá para salvar?',
      options: ['Sim: o nome é o único obrigatório', 'Não: também falta o e-mail', 'Não: falta o prazo de entrega', 'Sim, mas fica desativado até ser completado'],
      why: 'Com o nome basta. Sem e-mail nem WhatsApp o envio de pedidos o ignora, e a linha lembra você com «Falta e-mail ou WhatsApp».',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Você deixou vazio o prazo de entrega no cadastro, os produtos também não o têm e ainda não há entregas. Com quantos dias se planeja?',
      options: ['Com 15 dias, marcados como estimado', 'Com 0 dias', 'Com 30 dias, marcados como declarado', 'Com nenhum: o produto fica sem sinal'],
      why: 'O StockAI supõe 15 e avisa. Como ninguém o escreveu, o Scorecard não o trata como uma promessa do fornecedor.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'O cadastro do fornecedor diz 7 dias, a ficha do produto diz 10 e a média de quatro entregas completas é 12. Qual se usa?',
      options: ['12', '10', '7', 'A média dos três'],
      why: 'O aprendido de três ou mais entregas ganha do escrito, na ficha do produto e no cadastro do fornecedor.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'Você sobe a variabilidade de um fornecedor de 1 para 5 dias. O que muda nos produtos dele, se ainda não há entregas para aprender?',
      options: ['Cresce o estoque de segurança, e com ele o ponto de pedido', 'Baixa a quantidade mínima de pedido', 'A previsão de vendas sobe', 'Nada: é só uma observação'],
      why: 'Se a entrega pode se mover mais dias, é preciso mais margem. Com três entregas completas, o StockAI usa a variação real no lugar da escrita.',
      more: '/docs/conceptos/stock-de-seguridad',
    },
    {
      q: 'Um fornecedor leva 4 dias e você compra dele a cada 10. Para quantos dias de venda se calcula o pedido, além da margem?',
      options: ['14', '10', '4', '6'],
      why: 'O pedido precisa durar até chegar o seguinte: os dias de entrega mais os dias até a sua próxima compra. 4 + 10 = 14.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Seu fornecedor não despacha pedidos de menos de 2.000. Onde você registra isso para o StockAI levar em conta?',
      options: ['No cadastro dele, em «Pedido mínimo (valor)»; o Plano com restrições usa', 'Em «Mínimo por pedido» de cada produto', 'Em uma faixa de preço de 2.000', 'Em «Observações»'],
      why: 'O mínimo por pedido do produto é em unidades desse produto. O do fornecedor é sobre o pedido inteiro e ajusta o Plano com restrições do Painel.',
      more: '/docs/tutorial-compras/panel-de-compras',
    },
    {
      q: 'Há uma faixa com 8% de desconto e o Painel diz que deixaria você com excesso de estoque. Por que ela não é proposta?',
      options: ['Porque com essa quantidade você teria mais dias de cobertura que o limite', 'Porque o desconto é menor que 10%', 'Porque o fornecedor não tem e-mail', 'Porque já há outro pedido a caminho'],
      why: 'O limite é o menor entre 90 dias e três vezes o prazo de entrega. Um preço melhor não compensa mercadoria que você demoraria demais para vender.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Você excluiu um fornecedor por engano e ao criá-lo outra vez aparece que está desativado. O que faz?',
      options: ['Toca em «Reativar» nesse mesmo aviso', 'Cria com outro nome e perde a história dele', 'Escreve ao suporte: não dá para recuperar', 'Espera 24 horas até o nome ser liberado'],
      why: 'Excluir é desativar. O nome fica reservado justamente para poder recuperá-lo, com os pedidos dele e o que o StockAI aprendeu.',
      more: '/docs/tutorial-compras/proveedores',
    },
  ],
}
