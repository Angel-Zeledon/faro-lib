import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 35,
  goals: [
    'Acompanhar um pedido de compra desde que você o cria até chegar a última unidade, e saber o que significa cada marca da tabela.',
    'Criar um pedido à mão, importar vários de um arquivo e enviá-los por e-mail ou WhatsApp.',
    'Registrar chegadas completas e por partes sem prejudicar o estoque nem o que o StockAI aprende do fornecedor.',
    'Corrigir um recebimento, um envio, um pagamento ou um cancelamento, e saber em que ordem cada coisa se desfaz.',
    'Decidir o que fazer com um pedido atrasado, com uma resposta do fornecedor e com uma entrega que nunca se completa.',
  ],
  sections: [
    {
      title: 'A vida de um pedido',
      body: [
        'Um pedido de compra é o registro do que você pediu a um fornecedor. No StockAI ele nasce de três formas: ao tocar em **Baixar pedido de compra** no Painel de compras, à mão com **Novo pedido**, ou de um arquivo com **Importar pedidos**. Ao ser salvo recebe um número sequencial, por exemplo OC-000123, que não se repete nem se apaga.',
        'A partir desse momento as unidades contam como a caminho: mercadoria pedida que ainda não chegou. O StockAI as desconta do que sugere comprar. Isso acontece mesmo que você não envie pelo StockAI, por exemplo se baixou o arquivo e o mandou você mesmo do seu telefone.',
        'O status de recebimento diz o que chegou: **A caminho** (nada ainda), **Parcial** (uma parte), **Recebido** (tudo) e **Não chegou** (você salvou a chegada com todas as quantidades em 0). À parte há duas marcas que não dependem da chegada: **Paga** e **Cancelado**.',
      ],
      tip: 'A caminho não é o mesmo que enviado. Um pedido salvo já desconta das sugestões, mas só um pedido enviado pelo StockAI entra no calendário de pagamentos.',
    },
    {
      title: 'Ler a tabela de Pedidos',
      body: [
        'Cada linha da tabela é um pedido. **Pedido** é o número; se veio de um arquivo, embaixo aparece «Ref. ERP» com o número do seu sistema (um ERP é o programa contábil ou de gestão da empresa). **Urgentes** e **Próximos** contam quantos itens estavam em Pedir JÁ e em Pedir em breve quando foram pedidos. Um item é um produto dentro do pedido.',
        '**Valor total** soma só os itens que têm custo. Se falta algum, o número leva «≥» na frente, que se lê «pelo menos», e embaixo aparece «Linhas sem custo unitário». Se há itens em outra moeda sem taxa de câmbio, também avisa. Um traço significa que nenhum item pôde ser valorizado, não que o pedido valha zero.',
        'No alto, o contador «a receber» conta todos os pedidos abertos da empresa, mesmo que você filtre a tabela. Os botões de **Pagamento** (**Todos**, **Não pagos**, **Pagos**, **Cancelados**) filtram a lista. **Não pagos** mostra os pedidos enviados que você deve: um rascunho sem enviar não aparece ali.',
        'Um usuário somente leitura vê os pedidos e as marcas, mas não os botões para receber, enviar, pagar ou cancelar.',
      ],
    },
    {
      title: 'Criar um pedido à mão',
      body: [
        'Serve para comprar algo que não saiu da previsão: um produto novo, uma peça avulsa, uma oferta. Quem cria é um analista ou um administrador, e é preciso ter pelo menos um fornecedor cadastrado.',
        'O custo unitário é opcional. Se deixar vazio, o documento do fornecedor dirá «a convenir» (a combinar) nesse item. Para as aprovações e os orçamentos, um item sem preço é valorizado com o custo da ficha do produto, então deixá-lo em branco não evita um controle.',
      ],
      steps: [
        'Em **Pedidos** toque em **Novo pedido**.',
        'Escolha o **Fornecedor**. Se tem dois ou mais depósitos, escolha também o **Depósito de destino**.',
        'Em cada item escreva o código em **Produto**, a **Quantidade** e, se souber, o **Custo unit.**. Use **Moeda** quando o fornecedor cobra em outra.',
        'Com **Adicionar produto** você soma outro item; a lixeira o remove.',
        'Toque em **Criar pedido**. O pedido aparece na tabela com o número seguinte.',
      ],
      warn: 'O pedido manual não verifica se o código existe no seu estoque. Se você o escrever errado, o pedido é criado do mesmo jeito, e ao registrar a chegada o estoque entra em um produto novo com esse código errado.',
    },
    {
      title: 'Enviar por e-mail e WhatsApp',
      body: [
        'Um pedido pode ter itens de vários fornecedores. Ao enviá-lo, o StockAI monta um documento PDF por fornecedor, só com os itens dele, e o manda para os dados do cadastro: por e-mail vai anexado, por WhatsApp vai um texto com um link para o PDF. Se o fornecedor tem os dois, saem os dois. O PDF leva quantidades e custos, e está em espanhol.',
        'Antes de sair, o aviso diz a quem será enviado e quem será ignorado por não ter e-mail nem WhatsApp. Depois, a linha diz por qual canal chegou a cada um e por que não chegou aos outros: sem dados de contato, ou com dados mas a mensagem não saiu.',
        'Para enviar a um fornecedor o seu e-mail precisa estar verificado. Por isso em uma conta de teste o envio é recusado. Em **Mais ações** há outras três formas que não dependem disso: **Enviar para meu WhatsApp**, **Abrir no WhatsApp** e **Copiar mensagem**, para você mesmo encaminhar o texto. Essas não marcam o pedido como enviado.',
      ],
      steps: [
        'Na linha toque em **Enviar pedido**.',
        'Leia a quem será enviado e quem será ignorado.',
        'Deixe ou desmarque a caixa **Pedir confirmação ao fornecedor**. O StockAI lembra a sua escolha.',
        'Toque em **Enviar** e leia o resultado na linha.',
      ],
      tip: 'Se o pedido precisa de aprovação, você verá **Pedir aprovação** no lugar de **Enviar pedido**. Enquanto não for aprovado, também não dá para encaminhar o texto por WhatsApp. Um pedido com algum valor desconhecido pede aprovação se houver uma regra que o alcance.',
    },
    {
      title: 'Registrar o que chegou',
      body: [
        'O recebimento faz duas coisas ao mesmo tempo: sobe o estoque no depósito de destino e, quando o pedido se completa, ensina ao StockAI quantos dias esse fornecedor levou. A data que fica salva é o momento em que você registra; não há um campo para pôr outra. Se registrar três dias depois, o StockAI aprende três dias a mais.',
        'As chegadas parciais se somam. Você pode registrar hoje uma parte e na semana que vem outra. O que falta continua a caminho. Não é possível registrar mais do que falta no item: se chegaram unidades a mais, o pedido aceita só o pendente e o excedente se ajusta em Estoque.',
        'O prazo de entrega é o número de dias que o fornecedor leva para entregar. Ele se mede desde a criação do pedido até a chegada que o completa. Se o pedido é de vários fornecedores, todos ficam com essa mesma data final, inclusive o que entregou antes.',
      ],
      steps: [
        'Toque em **Registrar chegada** na linha (ou **Confirmar chegada** se o pedido está atrasado).',
        'Compare **Pedido** e **Recebido antes** com o que você tem em mãos. **Chega agora** vem preenchido com o que falta.',
        'Se chegou tudo, toque em **Chegou tudo completo**.',
        'Se chegou uma parte, corrija **Chega agora** em cada item e toque em **Salvar quantidades**. Ponha 0 no que não veio.',
      ],
      tip: 'Quando um fornecedor entrega sempre muito depois de outro, faça um pedido por fornecedor. Assim cada um aprende o seu próprio prazo.',
    },
    {
      title: 'Corrigir: recebimento, envio, cancelamento',
      body: [
        '**Desfazer recebimento** aparece em pedidos **Recebido** e **Parcial**. Tira do estoque todas as unidades que esse pedido somou, não só as da última chegada, deixa o pedido **A caminho** e apaga o que ensinou sobre o prazo de entrega. Se parte dessas unidades já não está no depósito porque foi vendida ou transferida, o StockAI não permite e diz em que produto e em que depósito falta.',
        '**Desfazer envio** aparece em pedidos enviados, **A caminho** e não pagos. Tira o pedido do calendário de pagamentos. Não recupera a mensagem que já chegou ao fornecedor, e o pedido continua contando como a caminho.',
        '**Cancelar pedido** aparece em **A caminho** e **Não chegou**, se não está pago. O pedido deixa de contar como a caminho, sai dos atrasados e do calendário de pagamentos, e o link do fornecedor deixa de funcionar. O StockAI não avisa ninguém. **Reabrir pedido** o devolve exatamente como estava.',
        'As ações se desfazem na ordem inversa. Um pedido pago não se cancela nem se marca como não enviado até **Desmarcar pagamento**. Um pedido com mercadoria recebida não se cancela nem se marca como não enviado até **Desfazer recebimento**.',
      ],
      warn: 'Um pedido **Parcial** cujo resto nunca vai chegar não se fecha sozinho: salvar uma quantidade menor o deixa **Parcial** e o que falta continua descontando das sugestões. Para tirá-lo do caminho: **Desfazer recebimento**, depois **Cancelar pedido**, e por último escreva em Estoque as unidades que chegaram de verdade.',
    },
    {
      title: 'Pedidos atrasados e resposta do fornecedor',
      body: [
        'O StockAI espera cada pedido na data em que foi criado mais o prazo de entrega desse fornecedor. Passada essa data, a linha mostra **Chegada a confirmar** e **Atrasado N d**, e o botão muda para **Confirmar chegada**. A data sai do prazo aprendido se há três entregas ou mais, senão do que você escreveu no cadastro do fornecedor, e se não há nenhum, de 15 dias.',
        'Se enviou com **Pedir confirmação ao fornecedor**, a linha mostra a resposta: **Aguardando o fornecedor**, **Confirmado**, **Mudança proposta** ou **Recusado**. **Link não entregue** quer dizer que a mensagem não saiu: confira o contato e envie de novo. O link vai por e-mail em todos os planos e por WhatsApp só em Pro, Max e Corporativo.',
        'Toque na marca para ver **Confirmação do fornecedor** item por item. O que ele responde não muda nada por si só. Com **Aceitar mudança**, a data prometida substitui a data estimada desse item. A quantidade proposta é só um aviso: o pedido continua com a quantidade que você pediu.',
      ],
      tip: '**Aceitar mudança** não pode ser desfeito. Se o fornecedor se enganou, use **Permitir que responda de novo**. Se o link caiu em mãos erradas, use **Revogar link**.',
    },
    {
      title: 'Pagamentos e arquivos',
      body: [
        'Quando um pedido enviado já foi pago, toque em **Marcar como paga**: ele sai do calendário de pagamentos do Painel de compras. É um registro seu, o StockAI não movimenta dinheiro nem vê o seu banco. Marca o pedido inteiro, com todos os fornecedores. **Desmarcar pagamento** o devolve com o vencimento original.',
        '**Importar pedidos** cria pedidos a partir de um CSV ou um Excel. Fornecedor, produto e quantidade são obrigatórios e precisam existir no StockAI. As linhas com a mesma referência, fornecedor e depósito formam um pedido; sem referência, forma-se um por fornecedor. Se um produto se repete, as quantidades se somam. Se a linha não traz custo, usa-se o da ficha do produto. Importar duas vezes o mesmo arquivo não duplica nada.',
        '**Exportar para o ERP** faz o contrário: baixa pedidos aprovados no formato que o seu sistema importa. Há um CSV e um Excel genéricos, e formatos de alguns sistemas marcados «não verificado», que vale testar com um único pedido. Quando o seu sistema der um número a ele, escreva-o em **Nº no ERP** e toque em **Salvar**.',
      ],
      steps: [
        'Toque em **Importar pedidos** e baixe o **Modelo CSV** ou o **Modelo Excel** se não tem arquivo próprio.',
        'Toque em **Escolher arquivo** e revise **Como lemos suas colunas**. O que não quiser, ponha em **Não importar**.',
        'Leia a prévia: quantos pedidos seriam criados e quais linhas não puderam ser resolvidas e por quê. Até aqui nada foi salvo.',
        'Toque no botão **Criar pedidos** com a quantidade.',
      ],
    },
  ],
  examples: [
    {
      title: 'Um pedido que chega em três viagens',
      situation: 'Você pediu 120 caixas de A, 60 de B e 40 de C. O fornecedor entrega em três dias diferentes.',
      table: {
        head: ['Chegada', 'A (pedido 120)', 'B (pedido 60)', 'C (pedido 40)', 'A caminho depois'],
        rows: [
          ['Primeira', '120', '36', '0', '0 + 24 + 40 = 64'],
          ['Segunda', '0', '24', '30', '0 + 0 + 10 = 10'],
          ['Terceira', '0', '0', '10', '0'],
        ],
      },
      steps: [
        'Primeira chegada: você escreve 120, 36 e 0 em **Chega agora** e toca em **Salvar quantidades**. O pedido fica **Parcial**. O estoque sobe 156 unidades.',
        'Segunda chegada: o formulário já mostra o pendente (0, 24 e 40). Você muda C para 30. Continua **Parcial**, com 10 a caminho.',
        'Terceira chegada: restam só 10 de C. Você toca em **Chegou tudo completo** e entram 10, não 40 outra vez.',
        'O pedido passa a **Recebido**. O prazo de entrega aprendido vai da criação do pedido até a terceira chegada. As duas primeiras não ensinaram nada.',
      ],
      result: 'Entraram 120 + 60 + 40 = 220 unidades no total, exatamente o pedido, e o fornecedor soma uma única entrega ao seu histórico.',
    },
    {
      title: 'O que você deve e quando, pelas condições de pagamento',
      situation: 'Hoje é 15 de março. Quatro pedidos enviados, todos de fornecedores com condições diferentes no cadastro. Nenhum está pago.',
      table: {
        head: ['Pedido', 'Enviado', 'Condições de pagamento', 'Valor', 'Vence'],
        rows: [
          ['OC-000041', '10 de março', 'Contado (à vista, 0 dias)', '1.200', '10 de março'],
          ['OC-000042', '4 de março', '30 días (30 dias)', '3.600', '3 de abril'],
          ['OC-000043', '12 de março', '60 días (60 dias)', '2.400', '11 de maio'],
          ['OC-000044', '13 de março', 'Otro (outro)', '900', 'Não se sabe'],
        ],
      },
      steps: [
        'O vencimento é a data de envio mais os dias de crédito. 4 de março mais 30 dias é 3 de abril, porque março tem 31.',
        'OC-000041 venceu em 10 de março: aparece como já vencido, 1.200.',
        'Nos próximos 30 dias (até 14 de abril) vence OC-000042: 3.600. OC-000043 fica de fora.',
        'OC-000044 não tem um prazo que se possa ler. O StockAI não inventa uma data: mostra-o à parte como sem prazo cadastrado, 900.',
        'Se você já pagou OC-000041, toca em **Marcar como paga** e o vencido passa a 0.',
      ],
      result: 'Vencido 1.200, a vencer em 30 dias 3.600 e 900 sem prazo. Se você não marca os pagamentos, o vencido só cresce e deixa de servir.',
    },
    {
      title: 'Um arquivo com seis linhas que vira três pedidos',
      situation: 'Você importa um Excel. Os fornecedores Tornillos del Norte e Pinturas Sol existem no StockAI; Herrajes Uno não. Todos os produtos existem.',
      table: {
        head: ['Linha', 'Referência', 'Fornecedor', 'Produto', 'Quantidade', 'Custo'],
        rows: [
          ['1', 'PO-1', 'Tornillos del Norte', 'T-10', '100', '0,20'],
          ['2', 'PO-1', 'Tornillos del Norte', 'T-12', '50', '0,30'],
          ['3', 'PO-1', 'Tornillos del Norte', 'T-10', '40', '0,20'],
          ['4', 'PO-1', 'Pinturas Sol', 'P-01', '12', '8,00'],
          ['5', '(vazia)', 'Pinturas Sol', 'P-02', '6', '9,50'],
          ['6', 'PO-2', 'Herrajes Uno', 'H-9', '5', '3,00'],
        ],
      },
      steps: [
        'Linhas 1 a 3: mesma referência e fornecedor, um pedido. T-10 aparece duas vezes, soma-se: 100 + 40 = 140. Valor: 140 × 0,20 + 50 × 0,30 = 28 + 15 = 43.',
        'Linha 4: mesma referência mas outro fornecedor, então é outro pedido. Valor: 12 × 8 = 96.',
        'Linha 5: sem referência, mais um pedido para Pinturas Sol. Valor: 6 × 9,50 = 57.',
        'Linha 6: é rejeitada, porque o fornecedor não está cadastrado. As demais são importadas do mesmo jeito.',
        'Você cria Herrajes Uno em Fornecedores e importa o mesmo arquivo. Os três pedidos saem como «já importado» e só se cria o de PO-2.',
      ],
      result: 'Três pedidos por 43 + 96 + 57 = 196, uma linha somada a outra e uma rejeitada com o motivo.',
    },
    {
      title: 'Quanto vale um pedido com preços incompletos',
      situation: 'Pedido manual de três itens. A: 100 unidades a 12. B: 50 unidades sem preço, mas a ficha diz que custa 8. C: 20 unidades sem preço e sem custo na ficha. Sua empresa tem uma regra que pede aprovação a partir de 2.000.',
      steps: [
        'Na tabela, **Valor total** soma só o que tem preço no pedido: 100 × 12 = 1.200. Vê-se «≥ 1.200» e «Linhas sem custo unitário: 2».',
        'Para a aprovação, B é valorizado com a ficha: 50 × 8 = 400. A e B somam 1.600.',
        'C não tem custo em lugar nenhum: o valor dele é desconhecido, e portanto o do pedido também.',
        'Um pedido de valor desconhecido pede aprovação se houver uma regra que o alcance, mesmo que o conhecido (1.600) esteja abaixo de 2.000.',
        'Você escreve o custo de C na ficha, por exemplo 5: 20 × 5 = 100. O pedido vale 1.700, menos de 2.000, e já não precisa de aprovação.',
      ],
      result: 'Completar o custo dos produtos evita pedir aprovações desnecessárias. Deixá-lo vazio não é um atalho.',
    },
  ],
  cases: [
    {
      title: 'O caminhão chegou com a metade',
      business: 'Loja de ferragens, 2 depósitos',
      situation: 'Pedem 80 rolos de cabo e 40 caixas de tomadas para o depósito Norte. Chegam 80 rolos e 10 caixas. O fornecedor diz que o resto chega na próxima semana.',
      steps: [
        'Em **Pedidos**, a pessoa do depósito abre o pedido no celular e toca em **Registrar chegada**.',
        'Deixa 80 no cabo e muda as tomadas para 10 em **Chega agora**. Toca em **Salvar quantidades**.',
        'O pedido fica **Parcial**. O estoque do depósito Norte sobe 80 e 10. As 30 caixas que faltam continuam a caminho.',
        'No Painel de compras, a sugestão de tomadas desconta essas 30, então ninguém as pede de novo.',
        'Na semana seguinte, ao chegarem as 30, toca em **Registrar chegada** e **Chegou tudo completo**.',
      ],
      outcome: 'O pedido ficou **Recebido** com 80 + 40 = 120 unidades. O prazo de entrega foi medido até a segunda chegada, que é quando tiveram tudo de verdade.',
    },
    {
      title: 'A chegada foi registrada no pedido errado',
      business: 'Farmácia de bairro',
      situation: 'Havia dois pedidos abertos do mesmo laboratório. Registraram como recebido o OC-000018 (60 frascos de xarope), mas o que chegou foi o OC-000019 (60 frascos de suspensão).',
      steps: [
        'No OC-000018 abrem **Mais ações** e tocam em **Desfazer recebimento**. Leem o aviso e confirmam.',
        'O StockAI tira os 60 frascos de xarope, o pedido volta a **A caminho** e o prazo de entrega que havia aprendido é apagado.',
        'No OC-000019 tocam em **Registrar chegada** e **Chegou tudo completo**.',
        'Em Estoque conferem que o xarope voltou ao estoque anterior e que a suspensão subiu 60.',
      ],
      outcome: 'Deu certo porque corrigiram no mesmo dia. Se já tivessem vendido xarope até ficar com menos de 60 unidades, o StockAI não teria deixado desfazer e teria dito em que depósito falta.',
    },
    {
      title: 'Limpeza de pedidos antigos',
      business: 'Atacadista de alimentos',
      situation: 'O Painel deixa de sugerir arroz embora reste pouco. Há três pedidos de meses atrás sem registrar: um que chegou, um que o fornecedor nunca despachou e outro que ficou em **Não chegou** e está pago.',
      steps: [
        'Em Pedidos procuram as linhas com **Atrasado N d**.',
        'No primeiro, tocam em **Confirmar chegada**. Antes contam o arroz: como uma contagem já tinha corrigido o estoque, registrar a chegada o somaria duas vezes, então depois ajustam o estoque à contagem.',
        'No segundo, **Mais ações** e **Cancelar pedido**. Avisam o fornecedor por telefone, porque o StockAI não escreve para ele.',
        'No terceiro, **Cancelar pedido** não aparece: está pago. Tocam em **Desmarcar pagamento** e depois em **Cancelar pedido**, e anotam que é preciso pedir a devolução.',
        'Dois dias depois o fornecedor do segundo avisa que despachou. Filtram por **Cancelados** e tocam em **Reabrir pedido**.',
      ],
      outcome: 'O Painel voltou a sugerir arroz com as unidades que de verdade estão a caminho. O pedido reaberto voltou a contar igual a antes, sem digitá-lo de novo.',
    },
    {
      title: 'Os pedidos são feitos no sistema contábil',
      business: 'Distribuidora de autopeças',
      situation: 'A chefe de compras emite pedidos no sistema contábil e não quer digitá-los duas vezes, mas precisa que o StockAI saiba o que está a caminho.',
      steps: [
        'Exporta do sistema um Excel com referência, fornecedor, código, quantidade e custo.',
        'Em **Pedidos** toca em **Importar pedidos**, escolhe o arquivo e corrige uma coluna em **Como lemos suas colunas**.',
        'A prévia diz que 2 linhas não se resolvem porque o fornecedor está escrito diferente. Corrige os nomes no Excel e o escolhe de novo.',
        'Toca em **Criar pedidos**. Cada um fica com o número OC e, embaixo, a referência do sistema dela.',
        'Os pedidos que nascem no Painel ela leva ao sistema com **Exportar para o ERP** e anota o número em **Nº no ERP**.',
      ],
      outcome: 'As duas listas coincidem e ninguém digita um pedido duas vezes. Por engano importou o mesmo arquivo no dia seguinte e os pedidos saíram como «já importado».',
    },
    {
      title: 'O fornecedor propõe outra data e outra quantidade',
      business: 'Distribuidora de cosméticos',
      situation: 'Enviam um pedido de 100 cremes e 50 tônicos com **Pedir confirmação ao fornecedor**. O fornecedor responde: cremes, 80 unidades e uma semana depois; tônicos, não consegue atender.',
      steps: [
        'A linha mostra **Mudança proposta** com um item para decidir. Tocam nela e leem a observação do fornecedor.',
        'Aceitam a data dos cremes com **Aceitar mudança** e confirmam.',
        'Entendem que o pedido continua dizendo 100 cremes e 50 tônicos: o aceito é a data. Os 20 cremes e os 50 tônicos vão continuar contando como a caminho.',
        'Como não chegou nada, tocam em **Cancelar pedido** e fazem um **Novo pedido** de 80 cremes a esse fornecedor, e outro de 50 tônicos a um segundo fornecedor.',
        'Enviam os dois com **Pedir confirmação ao fornecedor**.',
      ],
      outcome: 'A caminho ficaram 80 cremes e 50 tônicos, que é o que de verdade vai chegar. Se tivessem deixado o pedido original, o StockAI teria esperado 20 cremes e 50 tônicos que ninguém ia despachar.',
    },
  ],
  mistakes: [
    { wrong: 'Subir o estoque à mão em Estoque quando chega um pedido.', instead: 'Registre a chegada em Pedidos. Se você corrige o estoque à mão, o pedido continua a caminho e o StockAI não aprende quanto o fornecedor levou.' },
    { wrong: 'Usar **Não chegou** para dar por encerrada uma compra que não vai vir.', instead: '**Não chegou** deixa o pedido aberto e contando como a caminho. Se não vai vir, use **Cancelar pedido**.' },
    { wrong: 'Cancelar um pedido já enviado e não avisar o fornecedor.', instead: 'Cancelar não envia nenhuma mensagem. Ligue ou escreva você, ou a mercadoria pode chegar do mesmo jeito.' },
    { wrong: 'Registrar todas as chegadas na sexta-feira para fazer de uma vez.', instead: 'Registre no dia em que chega. A data salva é a do registro, e alguns dias de atraso repetidos tornam mais lento um fornecedor que cumpre.' },
    { wrong: 'Tocar em **Aceitar mudança** achando que também aceita a quantidade proposta.', instead: 'Só se aceita a data. Se a quantidade muda de verdade, cancele o pedido antes de receber algo e crie outro com a quantidade nova.' },
    { wrong: 'Pagar os fornecedores e não marcar no StockAI.', instead: 'Toque em **Marcar como paga**. Senão, o total vencido do Painel cresce sem parar e já não diz se a compra de hoje cabe no seu caixa.' },
  ],
  tryIt: [
    { task: 'Com os dados de exemplo, crie em Fornecedores a Distribuidora Andina (só o nome) e em Pedidos faça um **Novo pedido** de 40 unidades de SKU-001 a 8,50.', check: 'O pedido aparece **A caminho**, com 40 unidades e um valor total de 340. Se SKU-001 tinha uma quantidade sugerida, a explicação em Estoque diz que já se descontam as 40 que estão a caminho.' },
    { task: 'Nesse pedido toque em **Registrar chegada**, escreva 15 em **Chega agora** e **Salvar quantidades**.', check: 'O pedido fica **Parcial** e o estoque de SKU-001 sobe 15. Ao abrir o formulário de novo, **Recebido antes** diz 15 e **Chega agora** propõe 25.' },
    { task: 'Tente registrar mais 30 unidades no mesmo pedido.', check: 'Nada é salvo: o aviso diz que a quantidade excede o pendente, que é 25.' },
    { task: 'Abra **Mais ações**, toque em **Desfazer recebimento** e confirme. Depois toque em **Cancelar pedido**.', check: 'O estoque desce 15 e o pedido passa por **A caminho** e depois **Cancelado**. Com o filtro **Cancelados** você o encontra e ele tem o botão **Reabrir pedido**.' },
    { task: 'Toque em **Importar pedidos**, baixe o **Modelo CSV**, abra-o e acrescente uma linha com um fornecedor que não exista. Escolha o arquivo e leia a prévia sem confirmar.', check: 'A linha aparece entre as rejeitadas com o motivo «não está cadastrado», e na tabela de Pedidos não se criou nenhum pedido.' },
  ],
  faq: [
    { q: 'Posso apagar um pedido?', a: 'Não. Um pedido salvo não se apaga, para que fique o registro do que aconteceu. Se foi um erro, use **Cancelar pedido**: deixa de contar como a caminho e continua no filtro **Cancelados**.' },
    { q: 'Posso mudar as quantidades de um pedido já criado?', a: 'Não. Cancele o pedido, enquanto não tiver recebido nada, e crie outro com as quantidades certas.' },
    { q: 'Desfazer um recebimento dá erro porque já vendi parte. O que faço?', a: 'É de propósito: não se podem tirar unidades que já não estão. Se o recebimento estava certo e o que falta nunca vai chegar, a outra saída é registrar o resto com **Chegou tudo completo** e corrigir logo o estoque com uma contagem. Leve em conta que então o fornecedor vai aparecer como se tivesse entregado tudo.' },
    { q: 'Baixei o pedido e o mandei do meu telefone. Por que não vejo Marcar como paga?', a: 'Porque para o StockAI o pedido não foi enviado. Essa ação e o calendário de pagamentos só usam pedidos enviados com **Enviar pedido** (ou com o envio do Painel). Ele conta, sim, como a caminho.' },
    { q: 'O fornecedor pode mudar meu pedido pelo link dele?', a: 'Não. Ele só vê o produto, a quantidade e a data solicitada, e responde. Não vê preços, estoque nem outros pedidos. Nada muda até alguém da sua empresa tocar em **Aceitar mudança**.' },
    { q: 'Em que formatos saem os pedidos?', a: 'O fornecedor recebe um PDF. **Baixar pedido de compra** no Painel baixa um CSV, que abre no Excel. **Exportar para o ERP** dá um CSV ou um Excel genéricos e os formatos de alguns sistemas.' },
  ],
  questions: [
    {
      q: 'De um pedido de 200 chegaram 150 e o fornecedor confirma que as outras 50 não vão vir nunca. As 150 continuam no seu depósito. Como você deixa de contar as 50 como a caminho?',
      options: [
        'Desfazer recebimento, Cancelar pedido e depois escrever em Estoque as 150 que chegaram',
        'Registrar a chegada outra vez com 0 no item: isso fecha o pedido',
        'Cancelar o pedido diretamente: as 150 já recebidas se conservam',
        'Esperar: depois de 30 dias o pedido parcial se fecha sozinho',
      ],
      why: 'Um pedido com mercadoria recebida não pode ser cancelado, e salvar quantidades menores o deixa Parcial. Primeiro se desfaz o recebimento, depois se cancela e por último se corrige o estoque.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Você recebeu 60 unidades, vendeu 15 e quer desfazer esse recebimento. No depósito restam 55 desse produto. O que acontece?',
      options: [
        'É recusado: são necessárias 60 e há 55, e o aviso diz o produto e o depósito',
        'É desfeito e o estoque fica em 0',
        'É desfeito e o estoque fica em menos 5',
        'É desfeito só para 55 unidades',
      ],
      why: 'Desfazer devolve todas as unidades que o pedido somou, ou nenhuma. Como não há o bastante, o StockAI não toca no estoque nem no aprendido, e diz o que falta.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Em um pedido manual você escreveu o código T-1O, com a letra O, em vez de T-10. O que ocorre?',
      options: [
        'O pedido é criado com esse código; ao recebê-lo, o estoque entraria em um produto novo chamado T-1O',
        'O StockAI corrige o código porque se parece com T-10',
        'O botão Criar pedido fica desativado até o código existir',
        'O pedido é criado, mas esse item é descartado',
      ],
      why: 'O pedido manual aceita qualquer código. A importação de um arquivo, sim, rejeita os produtos que não existem. Confira os códigos antes de criar o pedido.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'Você baixou o pedido do Painel e o mandou ao fornecedor do seu próprio WhatsApp. O que o StockAI sabe dele?',
      options: [
        'Que as unidades estão a caminho, mas não que foi enviado: não entra no calendário de pagamentos',
        'Nada, até você registrar a chegada',
        'Que foi enviado, porque o arquivo foi baixado',
        'Que está pago, porque saiu do sistema',
      ],
      why: 'Todo pedido salvo conta como a caminho. O calendário de pagamentos e Marcar como paga usam só os pedidos enviados pelo StockAI.',
      more: '/docs/conceptos/en-camino',
    },
    {
      q: 'Um pedido tem dois itens do mesmo fornecedor e a data estimada já passou. O fornecedor propõe outra data para os dois, e você aceita só a do primeiro item. Continua atrasado?',
      options: [
        'Sim: o item que você não aceitou conserva a data que já passou',
        'Não: basta aceitar um item para mover o pedido inteiro',
        'Não: com a resposta do fornecedor a data já se move',
        'Sim, e ficará atrasado para sempre',
      ],
      why: 'Cada item conserva a data estimada até você aceitar a mudança dele, e o pedido é esperado na mais próxima. Assim, aceitar um atraso em um item não esconde outro que já deveria estar ali.',
      more: '/docs/tutorial-acceso-y-portales/portal-del-proveedor',
    },
    {
      q: 'Seu fornecedor entregou na segunda, mas você registrou na quinta. Que efeito tem?',
      options: [
        'O StockAI aprende três dias a mais: usa o momento em que você registrou',
        'Nenhum: o StockAI usa a data que o fornecedor confirmou',
        'Nenhum: você pode escrever a data real no formulário',
        'A entrega não conta para o aprendizado por estar atrasada',
      ],
      why: 'O formulário de chegada não pede data: salva o momento do registro. Registrar no mesmo dia é o que mantém honesto o prazo de entrega.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
  ],
}
