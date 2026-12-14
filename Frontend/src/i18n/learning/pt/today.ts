import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Dizer de memória onde começa e onde termina cada sinal do semáforo.",
    "Refazer com uma calculadora a quantidade que um cartão sugere.",
    "Distinguir o mínimo de compra das caixas completas e usar cada um onde cabe.",
    "Decidir o que pedir primeiro quando o dinheiro não dá para tudo.",
    "Manter uma rotina semanal que termine em pedidos registrados e não em listas soltas.",
  ],
  sections: [
    {
      title: "O que há no Painel e em que ordem",
      body: [
        "No alto estão quatro números: **Produtos monitorados**, **Risco hoje** (os que estão em Pedir JÁ), **Esta semana** (os que estão em Pedir em breve) e **Valor em depósito**. Abaixo, os cartões: primeiro os urgentes e depois os desta semana. Dentro de cada grupo vão do maior para o menor dinheiro em risco, e cada grupo mostra no máximo 10 cartões. Se **Risco hoje** diz 23, há mais 13 que você não vê aqui.",
        "O Painel não tem filtros. Para ver todos os produtos de um sinal, entre em **Estoque** e clique no quadro desse sinal; ali você também pode buscar por código, nome ou fornecedor e filtrar por classe.",
        "As contas usam o estoque que você carregou e as vendas com que treinou. Se o estoque está há 21 dias ou mais sem atualização, ou as vendas têm 45 dias ou mais, você verá **O semáforo está desatualizado**. Com dados assim, não haver alertas não significa que esteja tudo bem.",
      ],
      tip: "Com os dados de exemplo esse aviso é normal: as vendas deles terminam em 31 de março de 2025.",
    },
    {
      title: "Os cinco sinais e seus limites exatos",
      body: [
        "Tudo parte de três números. A cobertura é para quantos dias o seu estoque dá: sua posição (estoque mais o que está a caminho e chega a tempo) dividida pela venda diária prevista. O prazo de entrega é quantos dias o fornecedor demora desde que você pede. O ponto de pedido (o cartão o chama de **Quando pedir**) são as unidades com as quais já é preciso pedir: o que se vende enquanto o pedido chega e até chegar o próximo, mais um colchão de segurança.",
        "**Pedir JÁ**: a cobertura é menor que a metade do prazo de entrega. **Pedir em breve**: não é urgente, mas o estoque está no ponto de pedido ou abaixo. **OK**: acima do ponto de pedido e abaixo do limite de excesso. **Excesso de estoque**: a cobertura chega a 3 vezes o prazo de entrega ou ao dobro do ponto de pedido medido em dias, o que for maior. **Sem dados**: falta o estoque ou a previsão.",
        "Dois casos especiais: um produto sem demanda prevista e com estoque é **Excesso de estoque**; sem demanda e sem estoque é **OK**, porque não há nada a pedir.",
      ],
      tip: "Os números 0,5 e 3 são os de fábrica. Um analista ou administrador pode mudá-los para a empresa toda, para um fornecedor ou para uma categoria em **Regras do semáforo**, dentro de **Configurar estoque**. O limite de Pedir em breve não se muda ali: é sempre o ponto de pedido.",
    },
    {
      title: "A conta da quantidade, passo a passo",
      body: [
        "A quantidade sugerida é o que falta para voltar ao ponto de pedido. Só aparece em Pedir JÁ e Pedir em breve; nos outros sinais é 0. O colchão de segurança vem de quanto a previsão tem errado e do nível de segurança que você pediu (95% se não escolheu outro). Se o fornecedor é irregular nas entregas, o colchão cresce.",
        "Os dias a cobrir são o prazo de entrega mais a frequência de pedido: o pedido precisa durar até chegar o próximo. A frequência é a que você registrou em **Frequência de pedido (dias)**, ou a que o app aprendeu dos seus pedidos, ou 7 dias se não houver nenhuma das duas (o cartão marca como suposição). O limite de Pedir JÁ continua olhando só o prazo de entrega.",
        "As unidades a caminho (pedidos e transferências que ainda não chegaram) são descontadas da quantidade e também contam no sinal, desde que cheguem dentro do prazo de entrega mais a frequência de pedido: o sinal olha a sua posição, não só a prateleira. O que chega depois dessa janela não muda nada. Por isso um produto com o caminhão chegando a tempo não fica urgente só porque a prateleira está vazia.",
      ],
      steps: [
        "Venda diária vezes os dias a cobrir: o que vai ser vendido.",
        "Mais o colchão de segurança: o resultado é o ponto de pedido.",
        "Menos o estoque atual e menos o que já está a caminho.",
        "Se o resultado é 0 ou menos, não há nada a pedir. Se é positivo, arredonda-se para cima em unidades inteiras.",
        "Se o mínimo de compra é maior, sobe até o mínimo.",
      ],
      tip: "Em **Estoque**, abra um produto para ver **Como esta recomendação foi calculada**: são esses mesmos passos com os seus números.",
      warn: "Se você não configurou o prazo de entrega, o app assume 15 dias e marca o valor como estimado. É a primeira coisa que vale corrigir: move o sinal e a quantidade.",
    },
    {
      title: "Mínimo de compra e caixas completas não são a mesma coisa",
      body: [
        "O mínimo de compra (**Mínimo por pedido**, também chamado de MOQ) é um piso: nunca se sugere menos que isso, e acima dele se sugere exatamente o que falta. Se você precisa de 520 e o mínimo é 500, a sugestão é 520, não 1.000.",
        "As caixas completas (**Unidades por caixa**) são um múltiplo: se o fornecedor só vende caixas de 24, você não pode pedir 28. O cartão do Painel já sobe a quantidade para caixas inteiras, depois de aplicado o mínimo. O que ele não olha é o pedido inteiro: isso é o **Plano com restrições**, que ajusta todas as quantidades juntas a caixas, mínimos, faixas de preço, pedido mínimo do fornecedor, contêineres e orçamento.",
        "O plano é uma proposta. Não muda nada até você clicar em **Usar estas quantidades no carrinho**; nesse momento os produtos que já têm cartão recebem a quantidade do plano e entram no carrinho.",
      ],
      steps: [
        "Clique em **Calcular plano**.",
        "Compare a coluna Painel com a coluna Plano e leia a coluna Por quê.",
        "Se você concorda, clique em **Usar estas quantidades no carrinho**.",
        "Revise o carrinho antes de gerar o pedido.",
      ],
    },
    {
      title: "Quando o dinheiro não dá para tudo: risco e orçamento",
      body: [
        "**Em risco se você esperar** é o valor do que você poderia deixar de vender: venda diária vezes os dias do prazo de entrega que o seu estoque não cobre, vezes o preço de venda. Se não há preço, usa o custo. Se não há nenhum, diz **Valor desconhecido: sem preço nem custo cadastrado**; isso não é zero. Com a prateleira vazia conta o prazo de entrega inteiro. O cartão com o valor mais alto leva **Pedir primeiro**.",
        "Em **Orçamento de compras** um analista ou administrador define um valor para um mês, um trimestre ou um intervalo próprio, e para a empresa toda, um depósito, um fornecedor, uma categoria ou um centro de custo. Contam o recebido e o que está a caminho. Com um orçamento ativo, cada cartão mostra **Dentro do orçamento**, **Parcial pelo orçamento**, **Adiado: orçamento** ou **Sem custo**. É só uma orientação: não muda quantidades.",
        "A ordem é fixa: primeiro os Pedir JÁ e depois os Pedir em breve. Dentro de cada grupo, primeiro os que protegem mais dinheiro em risco por cada unidade de dinheiro gasta. Se uma linha não cabe inteira, uma parte é financiada só se alcançar o mínimo de compra e pelo menos um quarto do sugerido.",
      ],
      warn: "Um orçamento normal avisa e deixa passar. Um com **Teto rígido** recusa o pedido, a menos que um administrador autorize escrevendo o motivo. Também barra quando uma linha não tem custo cadastrado, porque não dá para medir.",
    },
    {
      title: "Trabalhar um cartão",
      body: [
        "Toque no número de **Pedir:** para mudar a quantidade; aceita decimais para produtos vendidos por quilo. Em **Fornecedor:** você escolhe outro fornecedor. Ao mudar qualquer um dos dois, o produto entra no carrinho mesmo que você não tenha clicado em **Aprovar**.",
        "Mudar o fornecedor no cartão não recalcula a quantidade nem o prazo de entrega: só muda para quem vai a linha. Se a mudança é para sempre, faça no cadastro do produto em **Estoque**.",
        "**Desfazer** tira a linha do carrinho sem opinar sobre a sugestão. **Rejeitar** diz que você não a seguiu. Não são a mesma coisa: use Desfazer quando errou o botão. **Restaurar** traz de volta uma rejeitada e a deixa aprovada.",
      ],
      tip: "Leia as notas pequenas do cartão: **Falta e-mail ou WhatsApp** quer dizer que o pedido não poderá ser enviado sozinho a esse fornecedor, e a do relógio avisa que ele está demorando mais que o normal.",
    },
    {
      title: "O carrinho, o pedido e o envio",
      body: [
        "Ao aprovar aparece a barra do carrinho com os produtos, o total e, se você tem preços, quanto o pedido protege em vendas e em margem. O total usa o custo: os produtos sem custo ficam de fora e a barra diz quantos são. O carrinho vive na tela: se você sai do Painel ou recarrega a página antes de gerar o pedido, ele se perde.",
        "Antes de gerar, revise os painéis que aparecem acima: o aviso do orçamento, **Vale a pena aumentar a quantidade** (quando pedir mais baixa o preço e de fato compensa, com **Aumentar quantidade**) e, se você tem contas a pagar, **Caixa disponível:**, onde escreve quanto dinheiro tem e o app diz se a compra cabe com o que já vence. Com dois ou mais depósitos, escolha em **Entregar em** para qual vai.",
        "**Baixar pedido de compra** salva um único pedido com todas as linhas, mesmo que sejam de vários fornecedores, e baixa o arquivo. Cada cartão passa a dizer em que pedido ficou e essas unidades contam como a caminho. Depois, **Enviar aos fornecedores agora** manda a cada fornecedor só as linhas dele.",
      ],
      steps: [
        "Aprove os cartões e revise o total.",
        "Resolva o aviso de orçamento, a faixa de preço e o caixa.",
        "Clique em **Baixar pedido de compra**.",
        "Se o pedido precisa de aprovação, clique em **Pedir aprovação**. Se não, clique em **Enviar aos fornecedores agora** ou deixe para depois em **Pedidos**.",
      ],
      warn: "Uma linha sem preço é avaliada pelo custo cadastrado. Se também não há custo, o valor do pedido é desconhecido e a aprovação é pedida se existe alguma regra que se aplique por depósito e fornecedor.",
    },
    {
      title: "Uma rotina semanal que funciona",
      body: [
        "Os sinais são recalculados com o estoque de cada momento, então o Painel serve se você o olha com frequência e se o estoque está em dia. Quinze minutos três vezes por semana rendem mais que uma manhã inteira uma vez por mês.",
        "O que está em **Mais análises** (compras sugeridas, picos de demanda, mudanças de demanda, recomendações e dinheiro parado) é para quando você tem tempo. As compras sugeridas dali respondem outra pergunta, cobrir todo o prazo do plano, e por isso as quantidades podem ser diferentes das dos cartões. Não peça o mesmo produto pelos dois lados.",
      ],
      steps: [
        "Segunda: confirme as entregas que chegaram (**Confirmar**, no alto) e atualize o estoque. Sem isso, as contas usam números velhos.",
        "Segunda: resolva todas as urgentes. Cada uma termina aprovada, editada ou rejeitada.",
        "Quarta: revise **Esta semana** e junte as linhas do mesmo fornecedor em um pedido.",
        "Sexta: abra **Mais análises**, olhe os picos de demanda e o que sobra, e segure esses pedidos.",
        "Uma vez por mês: carregue as vendas novas, atualize a previsão e corrija os valores estimados com **O que configurar primeiro**.",
      ],
      tip: "Se outro depósito tem de sobra, o Painel sugere mover antes de comprar: **Criar transferência** não custa dinheiro.",
    },
  ],
  examples: [
    {
      title: "Um cartão completo, da cobertura ao dinheiro em risco",
      situation: "Um produto vende 12 unidades por dia, o fornecedor demora 10 dias, não há frequência de pedido registrada (o app supõe 7), o colchão de segurança é 30, restam 45 unidades, não há nada a caminho, o mínimo de compra é 1 e é vendido a R$ 9.",
      steps: [
        "Cobertura: 45 dividido por 12 são 3,75 dias.",
        "Limite de Pedir JÁ: a metade de 10 são 5 dias. 3,75 é menos que 5, o sinal é **Pedir JÁ**.",
        "Dias a cobrir: 10 de entrega mais 7 supostos são 17. Venda nesses dias: 12 vezes 17 são 204. Ponto de pedido: 204 + 30 = 234.",
        "Quantidade: 234 menos 45 são 189. É inteiro e passa do mínimo, sugere-se 189.",
        "Dinheiro em risco: os dias sem cobrir são 10 menos 3,75, ou seja, 6,25. 12 vezes 6,25 vezes R$ 9 são R$ 675.",
      ],
      result: "O cartão diz Pedir JÁ, 189 unidades, e R$ 675 em risco ao preço de venda.",
    },
    {
      title: "O mesmo produto com seis níveis de estoque",
      situation: "Vende 10 por dia, o fornecedor demora 10 dias e o colchão é 40. Você pede a cada 7 dias. Ponto de pedido: 10 vezes 17 (10 de entrega e 7 de frequência de pedido) mais 40 são 210 unidades, que são 21 dias. Limite de excesso: o maior entre 30 dias (3 vezes 10) e 42 dias (2 vezes 21), ou seja, 42.",
      table: {
        head: ["Estoque", "Cobertura (dias)", "Sinal", "Quantidade"],
        rows: [
          ["49", "4,9", "Pedir JÁ", "161"],
          ["50", "5,0", "Pedir em breve", "160"],
          ["209", "20,9", "Pedir em breve", "1"],
          ["211", "21,1", "OK", "0"],
          ["419", "41,9", "OK", "0"],
          ["420", "42,0", "Excesso de estoque", "0"],
        ],
      },
      steps: [
        "49: 4,9 é menor que 5, a metade de 10. Quantidade: 210 menos 49 são 161.",
        "50: 5,0 já não é menor que 5. Está abaixo do ponto de pedido: Pedir em breve, 160.",
        "209: ainda abaixo de 210. Falta 1 unidade.",
        "211: acima de 210. Não se sugere nada.",
        "419 e 420: o limite de excesso é 42 dias, e com 42,0 já é excesso.",
      ],
      result: "Passar de 50 para 49 unidades muda a urgência, mas quase não muda a quantidade. O sinal diz quando, a quantidade diz quanto.",
    },
    {
      title: "Mínimo, unidades inteiras e o que já vem",
      situation: "Vende 8,5 por dia, o fornecedor demora 12 dias, a frequência de pedido é a suposta de 7, o colchão é 25,4 e há 40 no depósito. O que está a caminho chega dentro da janela de 19 dias e conta como parte da posição.",
      table: {
        head: ["A caminho", "Mínimo", "Antes de arredondar", "Quantidade sugerida"],
        rows: [
          ["60", "1", "86,9", "87"],
          ["60", "24", "86,9", "87"],
          ["60", "100", "86,9", "100"],
          ["150", "100", "0", "0"],
        ],
      },
      steps: [
        "Dias a cobrir: 12 mais 7 são 19. Venda nesses dias: 8,5 vezes 19 são 161,5. Ponto de pedido: 161,5 + 25,4 = 186,9.",
        "Com 60 a caminho: 186,9 menos 40 menos 60 são 86,9. Arredonda para 87. A posição é 100, que são 11,8 dias: abaixo do ponto de pedido (22 dias), então é **Pedir em breve**.",
        "Com mínimo 24: 87 já passa de 24. Não sobe para 96, porque o mínimo não é um múltiplo.",
        "Com mínimo 100: 87 não chega, sobe para 100.",
        "Com 150 a caminho: a posição é 190, 22,4 dias. 186,9 menos 190 é negativo: não há nada a pedir e o sinal é **OK**.",
      ],
      result: "87, 87, 100 e 0. No último caso o que já está a caminho cobre o ponto de pedido e o cartão nem aparece como pendente.",
    },
    {
      title: "Restam R$ 2.000 de orçamento e são necessários R$ 2.600",
      situation: "Três linhas. A e B estão em Pedir JÁ, C em Pedir em breve. A ordem é dada pelo dinheiro em risco dividido pelo custo da linha.",
      table: {
        head: ["Linha", "Sinal", "Unidades e custo", "Custo total", "Em risco", "Risco dividido pelo custo"],
        rows: [
          ["A", "Pedir JÁ", "120 a R$ 10", "R$ 1.200", "R$ 1.800", "1,5"],
          ["B", "Pedir JÁ", "90 a R$ 10", "R$ 900", "R$ 1.800", "2,0"],
          ["C", "Pedir em breve", "100 a R$ 5", "R$ 500", "R$ 1.000", "2,0"],
        ],
      },
      steps: [
        "Primeiro os Pedir JÁ. B tem 2,0 e A 1,5: vai B, R$ 900. Restam R$ 1.100.",
        "A custa R$ 1.200 e não cabe inteira. Com R$ 1.100 dá para 110 unidades.",
        "O mínimo de A é 50 e um quarto de 120 é 30. 110 passa dos dois: financia-se em parte, R$ 1.100. Restam R$ 0.",
        "C fica adiada porque o orçamento acabou, embora também tenha 2,0: é Pedir em breve.",
      ],
      result: "B **Dentro do orçamento**, A **Parcial pelo orçamento** com 110 de 120, C **Adiado: orçamento**. Total R$ 2.000.",
    },
  ],
  cases: [
    {
      title: "A loja de ferragens que comprava por costume",
      business: "Loja de ferragens, 1 depósito, 600 produtos",
      situation: "O dono pedia toda segunda a mesma coisa. O Painel mostra 14 produtos em risco hoje e há dinheiro para poucos.",
      steps: [
        "Lê os cartões urgentes de cima para baixo: já vêm ordenados por dinheiro em risco.",
        "Abre **Ver por quê** nos primeiros e encontra dois com estoque para 6 dias e um prazo de entrega estimado em 15. O limite de urgência é 7,5, mas o fornecedor na verdade demora 4.",
        "Corrige esses dias no cadastro do fornecedor e volta ao Painel. Com 4 dias o limite é 2, e 6 já não é urgente.",
        "Clica em **Estoque** e no quadro **Pedir JÁ** para ver os que não cabiam nos 10 cartões.",
        "Aprova o urgente e gera o pedido.",
      ],
      outcome: "Os dois produtos com o prazo corrigido deixam de estar entre os urgentes e o dinheiro vai para os que de fato correm risco. A lista de segunda já não manda.",
    },
    {
      title: "A farmácia com caixas fechadas",
      business: "Farmácia de bairro com 3 distribuidoras",
      situation: "Uma distribuidora só vende caixas de 12 e exige um pedido mínimo em dinheiro. As quantidades do Painel (por exemplo 28) não podem ser pedidas porque a caixa ainda não está cadastrada no StockAI.",
      steps: [
        "Em **Estoque** registra 12 em **Unidades por caixa** desses produtos e o pedido mínimo no cadastro do fornecedor.",
        "No Painel abre **Plano com restrições** e clica em **Calcular plano**.",
        "Lê a coluna Por quê: **Pedido mínimo do fornecedor** e o que ajustou.",
        "De volta aos cartões, o produto que estava em 28 já diz 36, três caixas, porque duas caixas são 24 e não bastam. Isso foi feito pela caixa registrada no passo 1.",
        "Clica em **Usar estas quantidades no carrinho** e gera o pedido.",
      ],
      outcome: "O pedido sai em caixas inteiras e chega ao mínimo, sem fazer a conta em uma planilha à parte.",
    },
    {
      title: "A veterinária que pede a cada duas semanas",
      business: "Distribuidora veterinária",
      situation: "O fornecedor de vacinas demora 10 dias, mas ela só pede a cada 14. Entre um pedido e outro ficava sem produto mesmo seguindo a sugestão.",
      steps: [
        "Registra 14 em **Frequência de pedido (dias)** do fornecedor. O app agora cobre 24 dias em vez dos 17 que supunha.",
        "Uma vacina vende 6 por dia, com um colchão de 20: o ponto de pedido é 6 vezes 24 mais 20, 164 unidades.",
        "Com 90 no depósito são 15 dias, mais que 5: não é Pedir JÁ, mas está abaixo de 164 e sai em **Esta semana**.",
        "A quantidade é 164 menos 90, 74 unidades. Aprova e envia.",
      ],
      outcome: "Sem registrar a frequência, o app supunha 7 dias: ponto de pedido 6 vezes 17 mais 20, 122 unidades, e sugeria 32. Com os 14 dias reais pede 74, o que de fato falta para chegar ao próximo ciclo.",
    },
    {
      title: "Cosméticos com orçamento de teto rígido",
      business: "Loja de cosméticos, 2 compradoras e uma administradora",
      situation: "A administradora definiu um orçamento mensal com **Teto rígido**. No meio do mês restam R$ 800 e o carrinho soma R$ 1.050.",
      steps: [
        "A compradora vê sobre o carrinho que o pedido passa em R$ 250 do que resta e que só um administrador pode autorizá-lo.",
        "Olha as etiquetas dos cartões: uma linha de R$ 300 diz **Adiado: orçamento**. Tira essa linha com **Desfazer**.",
        "O carrinho cai para R$ 750 e cabe. Clica em **Baixar pedido de compra**.",
        "Para a linha adiada, a administradora decide se vale a pena: se aprova, escreve o motivo antes de gerar o pedido.",
      ],
      outcome: "A compra urgente sai no mesmo dia e a exceção fica decidida por quem cabe, com o motivo registrado.",
    },
    {
      title: "Distribuidora de bebidas antes de um feriado",
      business: "Distribuidora de bebidas, 2 depósitos",
      situation: "Vem um feriado prolongado. O semáforo mostra OK em água e refrigerantes, mas o comprador sabe que se vende mais.",
      steps: [
        "Abre **Mais análises** e lê os picos de demanda: a água tem um pico em 12 dias e o fornecedor demora 9, então a tela dá uma data limite para pedir.",
        "Vê uma sugestão de mover caixas do outro depósito e clica em **Criar transferência**.",
        "Para o resto, cria o pedido à mão em **Pedidos** antes da data limite.",
        "No Painel confere que o pedido aparece como a caminho para não pedir duas vezes.",
      ],
      outcome: "Parte da necessidade se resolve sem comprar e o pedido sai antes de o semáforo mudar de cor.",
    },
  ],
  mistakes: [
    { wrong: "Tratar o mínimo de compra como se fosse o tamanho da caixa e subir à mão de 520 para 1.000.", instead: "O mínimo é um piso. Para caixas, registre **Unidades por caixa**: o cartão já sobe para caixas inteiras." },
    { wrong: "Pedir de novo um cartão urgente com quantidade 0.", instead: "Olhe o que está a caminho: já foi pedido. Se esse pedido não vai chegar, cancele ou registre o que chegou." },
    { wrong: "Acreditar que Valor desconhecido significa que não há dinheiro em risco.", instead: "Carregue o preço de venda ou o custo. Sem nenhum, a linha fica no fim mesmo que seja a mais importante." },
    { wrong: "Mudar o fornecedor no cartão e esperar que a quantidade mude.", instead: "O cartão só muda para quem vai a linha. O prazo de entrega se corrige no cadastro do produto ou do fornecedor." },
    { wrong: "Montar o carrinho de manhã e sair do Painel para gerar o pedido à tarde.", instead: "Gere o pedido na mesma visita. Ele fica salvo em **Pedidos** e você pode enviar depois." },
    { wrong: "Pedir a mesma coisa por um cartão e por **Converter em PC** em **Mais análises**.", instead: "Escolha um só caminho por produto. O botão de Mais análises cria o pedido na hora." },
  ],
  tryIt: [
    {
      task: "Com os dados de exemplo, abra o Painel e conte os cartões. Depois compare com **Produtos monitorados**, **Risco hoje** e **Esta semana**.",
      check: "**Produtos monitorados** diz 14 e Aceite de Oliva 1L está entre os urgentes. A quantidade de cartões de cada grupo coincide com **Risco hoje** e **Esta semana**.",
    },
    {
      task: "Abra **Ver por quê** em Aceite de Oliva 1L e divida **Estoque atual** por **Demanda diária prevista**.",
      check: "O resultado é, salvo arredondamento, a **Cobertura atual** (há 100 unidades). E é menor que a metade dos 10 dias de entrega: por isso é Pedir JÁ.",
    },
    {
      task: "Mude a quantidade de um cartão tocando no número de **Pedir:**, sem clicar em **Aprovar**. Depois clique em **Limpar**.",
      check: "Ao mudar o número aparece a barra do carrinho. Com **Limpar** a barra some e o cartão volta a oferecer **Aprovar**.",
    },
    {
      task: "Em **Estoque**, abra Arroz 5kg e refaça com uma calculadora **Como esta recomendação foi calculada**.",
      check: "Venda diária vezes dias, mais colchão, menos estoque, menos o que está a caminho, dá a linha **Antes de arredondar** (pode haver uma diferença pequena pelo arredondamento).",
    },
    {
      task: "Em **Orçamento de compras** clique em **Novo orçamento**, para a empresa toda e o mês atual, com um valor de 500 e sem teto rígido. Salve.",
      check: "Pelo menos um cartão mostra **Adiado: orçamento** ou **Parcial pelo orçamento**. Nenhuma quantidade sugerida mudou.",
    },
  ],
  faq: [
    { q: "Por que um cartão urgente sugere 0 unidades?", a: "Porque há um pedido ou uma transferência a caminho que já cobre o que falta. O sinal olha a sua posição (o que há mais o que chega dentro do prazo de entrega mais a frequência de pedido) e a quantidade desconta o mesmo. Se o que vem cobre o ponto de pedido, o cartão aparece em OK com 0." },
    { q: "Por que a cobertura diz semanas e não dias?", a: "Porque as suas compras são calculadas por semana, por exemplo se o seu arquivo é semanal. O prazo de entrega sempre aparece em dias." },
    { q: "O app envia pedidos sozinho?", a: "Não. Ele salva o pedido quando você o gera e envia quando você pede. Com aprovações configuradas, além disso espera que alguém aprove." },
    { q: "O que faz a porcentagem de segurança para não ficar sem produto?", a: "Quanto mais alta, maior o colchão e mais cedo se pede. Subi-la nos produtos que não podem faltar é melhor que subir a quantidade à mão toda semana." },
    { q: "Um usuário somente leitura pode usar o Painel?", a: "Ele pode ler os cartões e **Ver por quê**, mas não mudar quantidades, aprovar nem gerar pedidos." },
    { q: "O que significa o aviso de venda intermitente?", a: "Que esse produto passa muitos dias sem vendas e o app não pode prometer a porcentagem de segurança escolhida. Revise a quantidade com o seu critério antes de aprovar." },
  ],
  questions: [
    {
      q: "Um produto precisa de 27,4 unidades e o fornecedor tem um mínimo de 24. Quanto o cartão sugere?",
      options: ["28", "48", "24", "27,4"],
      why: "Arredonda-se para unidades inteiras, 28, e como já passa do mínimo fica aí. O mínimo não é um múltiplo: 48 seria o resultado se fossem caixas de 24.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Em um cartão você muda o fornecedor para um que demora o dobro. O que acontece com a quantidade sugerida?",
      options: [
        "Não muda: a linha só fica dirigida ao outro fornecedor e entra no carrinho",
        "Dobra, porque o prazo de entrega é o dobro",
        "Vira 0 até você treinar outra vez",
        "O cartão se rejeita sozinho",
      ],
      why: "O cartão muda o destino da linha, não a conta. Se a mudança é definitiva, corrija o fornecedor e os dias no cadastro do produto, e o sinal e a quantidade são recalculados.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "O Painel não mostra nada urgente, mas diz que o semáforo está desatualizado porque o estoque está há 25 dias sem mudanças. O que você faz?",
      options: [
        "Atualiza o estoque antes de confiar no Painel",
        "Nada: sem alertas não há risco",
        "Treina de novo com as mesmas vendas",
        "Sobe o nível de segurança de todos os produtos",
      ],
      why: "Com o estoque de 25 dias atrás a conta é feita sobre quantidades que já mudaram. Não haver alertas não é boa notícia, é falta de informação.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "Você é analista e o seu carrinho passa de um orçamento com Teto rígido. Qual é o caminho?",
      options: [
        "Tirar linhas até caber, ou pedir a um administrador que autorize com um motivo",
        "Gerar o pedido duas vezes, porque a segunda passa",
        "Apagar o custo dos produtos para que não somem",
        "Mudar o fornecedor das linhas para o teto não perceber",
      ],
      why: "O teto rígido recusa o pedido e só um administrador pode autorizá-lo. Tirar custos não adianta: uma linha sem custo também não passa por um teto rígido, porque não dá para medir.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Dois produtos estão em Pedir JÁ. Um mostra R$ 675 em risco e o outro, Valor desconhecido. Como você lê isso?",
      options: [
        "O segundo pode ser mais ou menos importante: é preciso carregar o preço ou o custo dele para saber",
        "O segundo não arrisca nada e pode esperar",
        "O segundo vale mais, por isso não aparece",
        "O segundo está mal carregado e é preciso rejeitá-lo",
      ],
      why: "Sem preço nem custo, o app não inventa um valor. Fica no fim da lista por falta de dado, não por ser menos importante.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Você tocou na quantidade de um cartão só para testar e a mudou de 60 para 80. Não clicou em Aprovar. Onde está essa linha?",
      options: [
        "No carrinho com 80 unidades, até você clicar em Desfazer ou Limpar",
        "Em lugar nenhum: sem Aprovar não conta",
        "Em Pedidos, como rascunho",
        "No carrinho, mas com as 60 originais",
      ],
      why: "Editar a quantidade ou o fornecedor conta como uma decisão e coloca a linha no carrinho. Desfazer a tira; Limpar esvazia o carrinho inteiro.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
