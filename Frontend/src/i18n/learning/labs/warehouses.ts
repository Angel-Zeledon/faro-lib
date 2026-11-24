import type { RawLab, RawLabs, Rect, Spot, Tri } from '../labs'

const at = (es: Rect, en: Rect, pt?: Rect): Spot => ({ es, en, pt })
const ch = (q: Tri, options: Tri[], why: Tri): RawLab => ({ t: 'check', question: { q, options, why } })

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['Dónde viven las bodegas', 'Where warehouses live', 'Onde vivem os depósitos'],
      img: 'inventario-10-bodegas',
      alt: [
        'Inventario con el selector de bodegas y el menú de Configurar bodegas abierto.',
        'Inventory with the warehouse selector and the warehouse settings menu open.',
        'Estoque com o seletor de depósitos e o menu de configuração de depósitos aberto.',
      ],
      points: [
        {
          at: at([16.8, 39.4, 24.3, 2.9], [16.8, 39.4, 23.2, 2.9]),
          label: ['El selector', 'The selector', 'O seletor'],
          text: [
            '**Todas** y una pestaña por bodega. **Todas** suma las bodegas y sirve para mirar la empresa; el stock se edita en la pestaña de cada bodega.',
            '**All** and one tab per warehouse. **All** adds up the warehouses and is for looking at the company; stock is edited on each warehouse tab.',
            '**Todos** e uma aba por depósito. **Todos** soma os depósitos e serve para olhar a empresa; o estoque se edita na aba de cada depósito.',
          ],
        },
        {
          at: at([41.7, 42.7, 14.6, 14.9], [40.7, 42.7, 14.5, 14.9], [42, 42.7, 14.7, 14.7]),
          label: ['El menú de bodegas', 'The warehouse menu', 'O menu de depósitos'],
          text: [
            'El ícono junto a las pestañas abre cuatro opciones: reparto de demanda, rutas de traslado, agregar bodega y entidades legales.',
            'The icon next to the tabs opens four options: demand split, transfer lanes, add warehouse and legal entities.',
            'O ícone ao lado das abas abre quatro opções: divisão da demanda, rotas de transferência, adicionar depósito e entidades legais.',
          ],
        },
        {
          at: at([41.9, 43.2, 14.3, 3.0], [40.9, 43.2, 14.3, 3.0]),
          label: ['Reparto de demanda', 'Demand split', 'Divisão da demanda'],
          text: [
            'Aquí dices qué porcentaje de la venta sale de cada bodega cuando tu archivo de ventas no trae la tienda.',
            'Here you say what percentage of sales happens at each warehouse when your sales file has no store.',
            'Aqui você diz que porcentagem da venda sai de cada depósito quando seu arquivo de vendas não traz a loja.',
          ],
        },
        {
          at: at([41.9, 46.6, 14.3, 3.5], [40.9, 46.6, 14.3, 3.5]),
          label: ['Rutas de traslado', 'Transfer lanes', 'Rotas de transferência'],
          text: [
            'Cuánto tarda y cuánto cuesta mover mercadería de una bodega a otra. Sin rutas, la app supone 1 día y costo cero.',
            'How long it takes and what it costs to move goods from one warehouse to another. With no lanes, the app assumes 1 day and zero cost.',
            'Quanto demora e quanto custa mover mercadoria de um depósito a outro. Sem rotas, o app supõe 1 dia e custo zero.',
          ],
        },
        {
          at: at([41.9, 53.9, 14.3, 3.5], [40.9, 53.9, 14.3, 3.5]),
          label: ['Entidades legales', 'Legal entities', 'Entidades legais'],
          text: [
            'Si dos bodegas son de razones sociales distintas, una transferencia entre ellas espera la aprobación de un administrador.',
            'If two warehouses belong to different legal entities, a transfer between them waits for an administrator to approve it.',
            'Se dois depósitos são de razões sociais diferentes, uma transferência entre eles espera a aprovação de um administrador.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 0 Qué es una bodega
    [
      ch(
        ['Tu cuenta tiene una sola bodega. ¿Qué ves de las funciones de varias bodegas en Inventario?', 'Your account has a single warehouse. What do you see of the multi-warehouse features in Inventory?', 'Sua conta tem um só depósito. O que você vê das funções de vários depósitos em Estoque?'],
        [
          ['Solo el enlace Agregar bodega; lo demás aparece desde la segunda', 'Only the Add warehouse link; the rest appears from the second one', 'Só o link Adicionar depósito; o resto aparece a partir do segundo'],
          ['El selector completo y la pestaña Transferencias', 'The full selector and the Transfers tab', 'O seletor completo e a aba Transferências'],
          ['Nada: hay que pedir las bodegas al soporte', 'Nothing: you must ask support for warehouses', 'Nada: é preciso pedir os depósitos ao suporte'],
        ],
        ['El selector, la pestaña **Transferencias** y la pregunta del destino de cada orden aparecen cuando existe una segunda bodega.', 'The selector, the **Transfers** tab and the question about each order destination appear once a second warehouse exists.', 'O seletor, a aba **Transferências** e a pergunta do destino de cada ordem aparecem quando existe um segundo depósito.'],
      ),
    ],
    // 1 Crear bodegas
    [
      {
        t: 'shot',
        img: 'inventario-10-bodegas',
        alt: [
          'El menú de bodegas con la opción Agregar bodega entre Rutas de traslado y Entidades legales.',
          'The warehouse menu with the Add warehouse option between Transfer lanes and Legal entities.',
          'O menu de depósitos com a opção Adicionar depósito entre Rotas de transferência e Entidades legais.',
        ],
        caption: [
          'Con dos o más bodegas, **Agregar bodega** vive dentro de este menú. Revisa bien el nombre antes de guardar: desde la pantalla no se puede borrar ni renombrar una bodega.',
          'With two or more warehouses, **Add warehouse** lives inside this menu. Check the name carefully before saving: from the screen you cannot delete or rename a warehouse.',
          'Com dois ou mais depósitos, **Adicionar depósito** fica dentro deste menu. Confira bem o nome antes de salvar: pela tela não é possível apagar nem renomear um depósito.',
        ],
      },
      ch(
        ['Ya existe la bodega Norte y alguien intenta crear "norte" en minúscula. ¿Qué pasa?', 'The warehouse Norte already exists and someone tries to create "norte" in lowercase. What happens?', 'O depósito Norte já existe e alguém tenta criar "norte" em minúscula. O que acontece?'],
        [
          ['Es la misma bodega: los nombres no distinguen mayúsculas', 'It is the same warehouse: names are not case-sensitive', 'É o mesmo depósito: os nomes não distinguem maiúsculas'],
          ['Se crea una segunda bodega distinta', 'A second, different warehouse is created', 'Cria-se um segundo depósito diferente'],
          ['Se renombra Norte a norte', 'Norte is renamed to norte', 'Norte é renomeado para norte'],
        ],
        ['"norte" y "Norte" son la misma bodega. Importar un archivo con una columna de bodega también crea las que falten, y cuentan para el tope del plan.', '"norte" and "Norte" are the same warehouse. Importing a file with a warehouse column also creates the missing ones, and they count toward the plan ceiling.', '"norte" e "Norte" são o mesmo depósito. Importar um arquivo com uma coluna de depósito também cria os que faltam, e contam para o limite do plano.'],
      ),
    ],
    // 2 Cargar stock
    [
      {
        t: 'tour',
        title: ['La pestaña de una bodega', 'A warehouse tab', 'A aba de um depósito'],
        img: 'inventario-14-bodega',
        alt: [
          'La pestaña Norte con el aviso de importar CSV, la columna Stock editable y la acción sugerida.',
          'The Norte tab with the import CSV notice, the editable Stock column and the suggested action.',
          'A aba Norte com o aviso de importar CSV, a coluna Estoque editável e a ação sugerida.',
        ],
        points: [
          {
            at: at([25.4, 5.3, 3.9, 2.8], [24.3, 5.3, 3.8, 2.8]),
            label: ['La bodega abierta', 'The open warehouse', 'O depósito aberto'],
            text: [
              'La pestaña resaltada es la bodega con la que trabajas. Lo que escribas o importes sin columna de bodega entra aquí.',
              'The highlighted tab is the warehouse you work with. What you type or import without a warehouse column lands here.',
              'A aba destacada é o depósito com que você trabalha. O que você digitar ou importar sem coluna de depósito entra aqui.',
            ],
          },
          {
            at: at([16.8, 10.2, 81.7, 3.5], [16.8, 10.2, 81.7, 3.5]),
            label: ['Importar a esta bodega', 'Import into this warehouse', 'Importar neste depósito'],
            text: [
              'Importa un CSV con sku, current_stock y lead_time_days y las filas entran en Norte. Si el archivo trae una columna de bodega, esa manda.',
              'Import a CSV with sku, current_stock and lead_time_days and the rows land in Norte. If the file has a warehouse column, that one wins.',
              'Importe um CSV com sku, current_stock e lead_time_days e as linhas entram em Norte. Se o arquivo traz uma coluna de depósito, ela manda.',
            ],
          },
          {
            at: at([27.5, 21.6, 6.8, 78.4], [28.2, 21.6, 6.7, 78.4]),
            label: ['Stock por producto', 'Stock per product', 'Estoque por produto'],
            text: [
              'Escribe la cantidad en la casilla de **Stock** y pulsa Enter. Aquí sí se edita, porque la bodega tiene un lugar a donde ir.',
              'Type the quantity in the **Stock** box and press Enter. Here you can edit, because the warehouse is a place the stock can go.',
              'Digite a quantidade na caixa de **Estoque** e aperte Enter. Aqui se edita, porque o depósito é um lugar para onde o estoque vai.',
            ],
          },
        ],
      },
      ch(
        ['Ya cargaste stock en Central y en Norte. Un producto vende en Norte pero nunca se registró allí. ¿Cómo lo calcula StockAI?', 'You have loaded stock in Central and Norte. A product sells in Norte but was never recorded there. How does StockAI calculate it?', 'Você carregou estoque em Central e Norte. Um produto vende em Norte mas nunca foi registrado ali. Como o StockAI calcula?'],
        [
          ['Como vacío en esa bodega, así que pide', 'As empty in that warehouse, so it orders', 'Como vazio nesse depósito, então pede'],
          ['Como Sin datos, sin pedir nada', 'As No data, ordering nothing', 'Como Sem dados, sem pedir nada'],
          ['Con el stock de Central', 'With the stock of Central', 'Com o estoque de Central'],
        ],
        ['Mientras solo una bodega tiene stock, el producto sin registro en otra muestra **Sin datos**. En cuanto hay stock en dos o más, se calcula como vacío y pide. Por eso conviene cargar la bodega completa.', 'While only one warehouse has stock, a product with no record in another shows **No data**. Once two or more have stock, it is calculated as empty and orders. That is why you should load the whole warehouse.', 'Enquanto só um depósito tem estoque, o produto sem registro em outro mostra **Sem dados**. Quando há estoque em dois ou mais, é calculado como vazio e pede. Por isso convém carregar o depósito completo.'],
      ),
    ],
    // 3 Reparto de demanda
    [
      {
        t: 'tour',
        title: ['La línea de reparto', 'The split row', 'A linha de divisão'],
        img: 'inventario-13-reparto',
        alt: [
          'La línea de reparto con un porcentaje por bodega y la línea Va a aplicar así.',
          'The split row with a percentage per warehouse and the Will apply as line.',
          'A linha de divisão com uma porcentagem por depósito e a linha Será aplicado assim.',
        ],
        points: [
          {
            at: at([19.3, 41.6, 45.7, 27.2], [21.0, 41.6, 45.5, 27.2], [18.5, 41.6, 46.5, 27.2]),
            label: ['Un porcentaje por bodega', 'One percentage per warehouse', 'Uma porcentagem por depósito'],
            text: [
              'La pregunta es qué porcentaje de la venta sale de cada bodega. Escribes un número por cada una; no tienen que sumar 100.',
              'The question is what percentage of sales happens at each warehouse. You type one number for each; they do not have to add up to 100.',
              'A pergunta é que porcentagem da venda sai de cada depósito. Você digita um número para cada um; não precisam somar 100.',
            ],
          },
          {
            at: at([1.8, 72.8, 30.8, 11.2], [1.8, 72.8, 29.7, 11.2], [1.8, 72.4, 33, 11.4]),
            label: ['Va a aplicar así', 'Will apply as', 'Será aplicado assim'],
            text: [
              'Antes de guardar, esta línea muestra el resultado real, con los números repartidos en proporción. Léela siempre.',
              'Before saving, this line shows the real result, with the numbers shared in proportion. Always read it.',
              'Antes de salvar, esta linha mostra o resultado real, com os números repartidos em proporção. Leia-a sempre.',
            ],
          },
          {
            at: at([66.7, 47.2, 3.9, 14.4], [68.2, 47.2, 2.3, 14.4], [65.5, 46.2, 3.4, 14.4]),
            label: ['Guardar', 'Save', 'Salvar'],
            text: [
              'Guarda el reparto para todos los productos. Una bodega que dejes en blanco recibe cero demanda y sale de la planificación.',
              'Saves the split for all products. A warehouse you leave blank gets zero demand and drops out of planning.',
              'Salva a divisão para todos os produtos. Um depósito que você deixar em branco recebe demanda zero e sai do planejamento.',
            ],
          },
        ],
      },
      ch(
        ['Escribes 40 en Central y 10 en Norte. ¿Qué porcentaje aplica a cada una?', 'You type 40 for Central and 10 for Norte. What percentage applies to each?', 'Você digita 40 em Central e 10 em Norte. Que porcentagem se aplica a cada um?'],
        [
          ['80 % y 20 %', '80% and 20%', '80% e 20%'],
          ['40 % y 10 %, y el resto queda sin asignar', '40% and 10%, with the rest unassigned', '40% e 10%, e o resto fica sem atribuir'],
          ['No guarda: tienen que sumar 100', 'It does not save: they must add up to 100', 'Não salva: precisam somar 100'],
        ],
        ['Se reparten en proporción: 40 ÷ 50 es 80 % y 10 ÷ 50 es 20 %. Por eso no hace falta que sumen 100.', 'They are shared in proportion: 40 ÷ 50 is 80% and 10 ÷ 50 is 20%. That is why they do not need to add up to 100.', 'São repartidos em proporção: 40 ÷ 50 é 80% e 10 ÷ 50 é 20%. Por isso não precisam somar 100.'],
      ),
    ],
    // 4 Rutas de traslado
    [
      {
        t: 'tour',
        title: ['Una ruta de traslado', 'A transfer lane', 'Uma rota de transferência'],
        img: 'inventario-12-rutas',
        alt: [
          'El formulario de una ruta con origen, destino, días, costo por unidad y costo fijo.',
          'The form of a lane with origin, destination, days, cost per unit and fixed cost.',
          'O formulário de uma rota com origem, destino, dias, custo por unidade e custo fixo.',
        ],
        points: [
          {
            at: at([1.8, 37.2, 30.3, 25.0], [1.8, 37.2, 35.4, 25.0], [1.8, 37, 33.2, 28.5]),
            label: ['Lo que supone sin ruta', 'What it assumes without a lane', 'O que supõe sem rota'],
            text: [
              'Dice que sin rutas configuradas StockAI asume 1 día y costo cero entre bodegas. Ese supuesto siempre favorece el traslado.',
              'It says that with no lanes configured StockAI assumes 1 day and zero cost between warehouses. That assumption always favours the transfer.',
              'Diz que sem rotas configuradas o StockAI assume 1 dia e custo zero entre depósitos. Essa suposição sempre favorece a transferência.',
            ],
          },
          {
            at: at([1.8, 70.9, 19.4, 16.9], [1.8, 70.9, 17.8, 16.9], [1.7, 70.9, 17.9, 16.9]),
            label: ['Desde y hacia', 'From and to', 'De e para'],
            text: [
              'Cada sentido es una ruta distinta: de Este a Norte no es lo mismo que de Norte a Este.',
              'Each direction is a different lane: from Este to Norte is not the same as from Norte to Este.',
              'Cada sentido é uma rota diferente: de Este para Norte não é o mesmo que de Norte para Este.',
            ],
          },
          {
            at: at([21.8, 70.9, 31.5, 16.9], [20.4, 70.9, 29.6, 16.9], [20, 70, 37.9, 17.5]),
            label: ['Días y costos', 'Days and costs', 'Dias e custos'],
            text: [
              '**Días**, **Costo por unidad** y **Costo fijo** por viaje. Se guardan con **Guardar ruta**.',
              '**Days**, **Cost per unit** and **Fixed cost** per trip. They are saved with **Save lane**.',
              '**Dias**, **Custo por unidade** e **Custo fixo** por viagem. Salvam-se com **Salvar rota**.',
            ],
          },
        ],
      },
      ch(
        ['Configuraste la ruta de Central a Norte, pero no la de Norte a Central. ¿Qué usa StockAI para mover de Norte a Central?', 'You set the lane from Central to Norte, but not the one from Norte to Central. What does StockAI use to move from Norte to Central?', 'Você configurou a rota de Central para Norte, mas não a de Norte para Central. O que o StockAI usa para mover de Norte para Central?'],
        [
          ['1 día y costo cero, y la sugerencia lo dice', '1 day and zero cost, and the suggestion says so', '1 dia e custo zero, e a sugestão diz isso'],
          ['La misma ruta de ida, al revés', 'The same outbound lane, reversed', 'A mesma rota de ida, ao contrário'],
          ['No sugiere ningún traslado en ese sentido', 'It suggests no transfer in that direction', 'Não sugere nenhuma transferência nesse sentido'],
        ],
        ['Cada sentido es una ruta aparte. Si falta, se supone 1 día y costo cero, y la sugerencia lo avisa para que lo corrijas.', 'Each direction is a separate lane. If it is missing, 1 day and zero cost are assumed, and the suggestion says so for you to fix it.', 'Cada sentido é uma rota à parte. Se faltar, supõe-se 1 dia e custo zero, e a sugestão avisa para você corrigir.'],
      ),
    ],
    // 5 Mover o comprar
    [
      {
        t: 'shot',
        img: 'inventario-14-bodega',
        alt: [
          'La pestaña Norte con la columna Acción sugerida que dice Pedir al proveedor y explica por qué.',
          'The Norte tab with the Suggested action column saying Order from supplier and explaining why.',
          'A aba Norte com a coluna Ação sugerida que diz Pedir ao fornecedor e explica por quê.',
        ],
        caption: [
          'La columna **Acción sugerida** dice qué conviene y por qué. Aquí: pedir al proveedor, porque la otra bodega solo tiene para pocos días y prestarlas la dejaría por debajo del mínimo de 30 días.',
          'The **Suggested action** column says what makes sense and why. Here: order from the supplier, because the other warehouse holds only a few days and lending would drop it below the 30-day floor.',
          'A coluna **Ação sugerida** diz o que convém e por quê. Aqui: pedir ao fornecedor, porque o outro depósito só tem para poucos dias e emprestar o deixaria abaixo do piso de 30 dias.',
        ],
      },
      ch(
        ['¿Qué debe conservar una bodega después de prestar unidades a otra?', 'What must a warehouse keep after lending units to another?', 'O que um depósito deve manter depois de emprestar unidades a outro?'],
        [
          ['Al menos su punto de pedido y al menos 30 días de cobertura', 'At least its reorder point and at least 30 days of coverage', 'Pelo menos seu ponto de pedido e pelo menos 30 dias de cobertura'],
          ['Solo la mitad de su stock', 'Only half of its stock', 'Só a metade do seu estoque'],
          ['Nada: puede quedar vacía si la otra lo necesita más', 'Nothing: it can end up empty if the other needs it more', 'Nada: pode ficar vazio se o outro precisar mais'],
        ],
        ['Prestar no puede dejar a la bodega que presta en problemas. Además, el traslado debe llegar antes que el proveedor y costar menos que comprar.', 'Lending cannot leave the lending warehouse in trouble. Besides, the transfer must arrive before the supplier and cost less than buying.', 'Emprestar não pode deixar em apuros o depósito que empresta. Além disso, a transferência deve chegar antes do fornecedor e custar menos que comprar.'],
      ),
    ],
    // 6 El viaje de una transferencia
    [
      {
        t: 'tour',
        title: ['Pedidos, pestaña Transferencias', 'Orders, Transfers tab', 'Pedidos, aba Transferências'],
        img: 'inventario-15-transferencias',
        alt: [
          'La pestaña Transferencias con una transferencia recibida y el cuadro para revertirla con un motivo.',
          'The Transfers tab with a received transfer and the box to reverse it with a reason.',
          'A aba Transferências com uma transferência recebida e a caixa para revertê-la com um motivo.',
        ],
        points: [
          {
            at: at([16.8, 18.8, 15.8, 2.8], [16.8, 18.8, 12.7, 2.8]),
            label: ['Dónde se siguen', 'Where you follow them', 'Onde se acompanham'],
            text: [
              'Dentro de **Pedidos**, la pestaña **Transferencias** junto a **Órdenes de compra**. Solo aparece cuando hay dos o más bodegas.',
              'Inside **Orders**, the **Transfers** tab next to **Purchase orders**. It only shows when there are two or more warehouses.',
              'Dentro de **Pedidos**, a aba **Transferências** ao lado de **Pedidos de compra**. Só aparece quando há dois ou mais depósitos.',
            ],
          },
          {
            at: at([16.8, 24.0, 81.7, 4.8], [16.8, 24.0, 81.7, 4.8]),
            label: ['Origen, destino y estado', 'Origin, destination and status', 'Origem, destino e estado'],
            text: [
              'Cada tarjeta dice de dónde a dónde va (aquí Norte a Sur), la fecha, cuántos SKUs y el estado: **Recibida**. A la derecha está **Revertir**.',
              'Each card says where it goes from and to (here Norte to Sur), the date, how many SKUs and the status: **Received**. On the right is **Reverse**.',
              'Cada cartão diz de onde para onde vai (aqui Norte para Sur), a data, quantos SKUs e o estado: **Recebida**. À direita está **Reverter**.',
            ],
          },
          {
            at: at([17.6, 30.4, 80.0, 10.2], [17.6, 30.4, 80.0, 10.2]),
            label: ['Revertir pide un motivo', 'Reversing asks for a reason', 'Reverter pede um motivo'],
            text: [
              'Todo vuelve al origen, y el motivo es obligatorio. Si parte de lo recibido ya salió del destino, no se podrá revertir.',
              'Everything goes back to the origin, and the reason is required. If part of what arrived has already left the destination, it cannot be reversed.',
              'Tudo volta à origem, e o motivo é obrigatório. Se parte do recebido já saiu do destino, não será possível reverter.',
            ],
          },
        ],
      },
      ch(
        ['Dos bodegas de razones sociales distintas: un analista acepta un traslado. ¿Qué pasa?', 'Two warehouses of different legal entities: an analyst accepts a transfer. What happens?', 'Dois depósitos de razões sociais diferentes: um analista aceita uma transferência. O que acontece?'],
        [
          ['Queda Por aprobar y no se mueve nada hasta que un administrador la apruebe', 'It stays Awaiting approval and nothing moves until an administrator approves it', 'Fica Por aprovar e nada se move até um administrador aprová-la'],
          ['Sale de inmediato y queda En tránsito', 'It leaves at once and becomes In transit', 'Sai na hora e fica Em trânsito'],
          ['Se rechaza sola', 'It rejects itself', 'É rejeitada sozinha'],
        ],
        ['Con entidades legales distintas, la transferencia espera la aprobación de un administrador. Entre bodegas de la misma entidad, o sin entidad, el traslado sale de inmediato.', 'With different legal entities, the transfer waits for an administrator to approve it. Between warehouses of the same entity, or none, the transfer leaves at once.', 'Com entidades legais diferentes, a transferência espera a aprovação de um administrador. Entre depósitos da mesma entidade, ou sem entidade, a transferência sai na hora.'],
      ),
    ],
    // 7 Personas limitadas
    [
      {
        t: 'tour',
        title: ['Limitar las bodegas de una persona', 'Limiting a person warehouses', 'Limitar os depósitos de uma pessoa'],
        img: 'usuarios-05-bodegas',
        alt: [
          'La lista de usuarios con el control de bodegas abierto bajo una persona.',
          'The user list with the warehouse control open under a person.',
          'A lista de usuários com o controle de depósitos aberto sob uma pessoa.',
        ],
        points: [
          {
            at: at([22.9, 37.1, 6.4, 1.9], [22.9, 37.1, 6.4, 1.9]),
            label: ['Bodegas: Todas', 'Warehouses: All', 'Depósitos: Todos'],
            text: [
              'Bajo el correo de cada persona aparece a cuáles bodegas tiene acceso. Pulsarlo abre el control.',
              'Under each person email it shows which warehouses they can use. Clicking it opens the control.',
              'Sob o e-mail de cada pessoa aparece a quais depósitos ela tem acesso. Clicar abre o controle.',
            ],
          },
          {
            at: at([23.8, 41.1, 8.3, 2.3], [23.8, 41.1, 7.3, 2.3], [23.8, 41.1, 8.8, 2.3]),
            label: ['Todas las bodegas', 'All warehouses', 'Todos os depósitos'],
            text: [
              'Mientras esté marcada, las bodegas de abajo quedan en gris. Desmárcala para elegir solo algunas. Ninguna marcada significa ninguna, nunca todas.',
              'While it is ticked, the warehouses below stay greyed out. Untick it to choose only some. None ticked means none, never all.',
              'Enquanto estiver marcada, os depósitos abaixo ficam cinza. Desmarque para escolher só alguns. Nenhum marcado significa nenhum, nunca todos.',
            ],
          },
          {
            at: at([30.6, 57.6, 8.1, 2.7], [31.9, 57.6, 6.8, 2.7]),
            label: ['Guardar cambios', 'Save changes', 'Salvar alterações'],
            text: [
              'Guarda la limitación. Desde ese momento la persona ve y edita solo esas bodegas.',
              'It saves the limit. From then on the person sees and edits only those warehouses.',
              'Salva a limitação. A partir daí a pessoa vê e edita só esses depósitos.',
            ],
          },
        ],
      },
      ch(
        ['Limitas a una persona y no marcas ninguna bodega. ¿Qué ve esa persona?', 'You limit a person and tick no warehouse. What does that person see?', 'Você limita uma pessoa e não marca nenhum depósito. O que essa pessoa vê?'],
        [
          ['Ninguna bodega', 'No warehouse', 'Nenhum depósito'],
          ['Todas las bodegas, porque no hay límite', 'All warehouses, because there is no limit', 'Todos os depósitos, porque não há limite'],
          ['Solo la bodega principal', 'Only the main warehouse', 'Só o depósito principal'],
        ],
        ['Ninguna marcada quiere decir ninguna. Para que vea todas hay que dejar marcada **Todas las bodegas**.', 'None ticked means none. For the person to see all, **All warehouses** must stay ticked.', 'Nenhum marcado quer dizer nenhum. Para que a pessoa veja todos é preciso deixar marcado **Todos os depósitos**.'],
      ),
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: ['Repartir la demanda entre bodegas', 'Share demand between warehouses', 'Dividir a demanda entre depósitos'],
      goal: [
        'Tu archivo de ventas no trae la tienda y las bodegas salen sin señal. Dile a StockAI cuánto vende cada una.',
        'Your sales file has no store and the warehouses come out with no signal. Tell StockAI how much each one sells.',
        'Seu arquivo de vendas não traz a loja e os depósitos saem sem sinal. Diga ao StockAI quanto cada um vende.',
      ],
      steps: [
        {
          img: 'inventario-10-bodegas',
          alt: ['Inventario con el selector de bodegas y un ícono de ajustes a su derecha.', 'Inventory with the warehouse selector and a settings icon to its right.', 'Estoque com o seletor de depósitos e um ícone de ajustes à direita.'],
          ask: ['Abre las opciones de las bodegas.', 'Open the warehouse options.', 'Abra as opções dos depósitos.'],
          at: at([41.7, 39.4, 2.5, 2.9], [40.7, 39.4, 2.5, 2.9]),
          hint: ['Es el ícono de ajustes, justo después de la pestaña de la última bodega.', 'It is the settings icon, right after the last warehouse tab.', 'É o ícone de ajustes, logo depois da aba do último depósito.'],
          done: ['Se abre un menú con reparto, rutas, agregar bodega y entidades legales.', 'A menu opens with split, lanes, add warehouse and legal entities.', 'Abre-se um menu com divisão, rotas, adicionar depósito e entidades legais.'],
        },
        {
          img: 'inventario-10-bodegas',
          alt: ['El menú de bodegas abierto con cuatro opciones.', 'The warehouse menu open with four options.', 'O menu de depósitos aberto com quatro opções.'],
          ask: ['Elige la opción que decide qué parte de la venta sale de cada bodega.', 'Choose the option that decides what part of sales comes from each warehouse.', 'Escolha a opção que decide que parte da venda sai de cada depósito.'],
          at: at([41.9, 43.2, 14.3, 3.0], [40.9, 43.2, 14.3, 3.0]),
          hint: ['Es la primera de la lista, con un símbolo de porcentaje.', 'It is the first in the list, with a percent symbol.', 'É a primeira da lista, com um símbolo de porcentagem.'],
          done: ['Aparece una línea con un porcentaje por bodega.', 'A row appears with a percentage per warehouse.', 'Aparece uma linha com uma porcentagem por depósito.'],
        },
        {
          img: 'inventario-13-reparto',
          alt: ['La línea de reparto con los porcentajes y el resultado Va a aplicar así.', 'The split row with the percentages and the Will apply as result.', 'A linha de divisão com as porcentagens e o resultado Será aplicado assim.'],
          ask: ['Revisa cómo se va a aplicar el reparto antes de guardarlo.', 'Check how the split will apply before saving it.', 'Confira como a divisão será aplicada antes de salvá-la.'],
          at: at([1.8, 72.8, 30.8, 11.2], [1.8, 72.8, 29.7, 11.2], [1.8, 72.4, 33, 11.4]),
          hint: ['Es el texto pequeño debajo de los campos, que lista las bodegas con su porcentaje.', 'It is the small text under the fields, listing the warehouses with their percentage.', 'É o texto pequeno embaixo dos campos, que lista os depósitos com sua porcentagem.'],
          done: ['Ahí ves el resultado real. Una bodega sin porcentaje saldría en rojo, porque recibiría cero demanda.', 'There you see the real result. A warehouse with no percentage would show in red, because it would get zero demand.', 'Ali você vê o resultado real. Um depósito sem porcentagem apareceria em vermelho, porque receberia demanda zero.'],
        },
        {
          img: 'inventario-13-reparto',
          alt: ['La línea de reparto con el botón Guardar.', 'The split row with the Save button.', 'A linha de divisão com o botão Salvar.'],
          ask: ['Deja el reparto guardado para todos los productos.', 'Leave the split saved for all products.', 'Deixe a divisão salva para todos os produtos.'],
          at: at([66.7, 47.2, 3.9, 14.4], [68.2, 47.2, 2.3, 14.4], [65.5, 46.2, 3.4, 14.4]),
          hint: ['Es el enlace verde a la derecha de las casillas de porcentaje.', 'It is the green link to the right of the percentage boxes.', 'É o link verde à direita das caixas de porcentagem.'],
          done: ['El reparto vale para todos los productos. Cada bodega ya tiene su parte de la venta para decidir cuánto pedir.', 'The split applies to all products. Each warehouse now has its share of sales to decide how much to order.', 'A divisão vale para todos os produtos. Cada depósito já tem sua parte da venda para decidir quanto pedir.'],
        },
      ],
      outcome: [
        'Las sugerencias ahora dicen qué falta en cada bodega y no todo en la principal.',
        'The suggestions now say what is missing in each warehouse and not everything in the main one.',
        'As sugestões agora dizem o que falta em cada depósito e não tudo no principal.',
      ],
    },
    {
      t: 'guide',
      title: ['Limitar a una encargada a su sucursal', 'Limit a manager to her branch', 'Limitar uma encarregada à sua filial'],
      goal: [
        'Una encargada solo debe ver y corregir la bodega Este. Configura su acceso como administrador.',
        'A manager should only see and fix the Este warehouse. Set up her access as an administrator.',
        'Uma encarregada deve ver e corrigir só o depósito Este. Configure o acesso dela como administrador.',
      ],
      steps: [
        {
          img: 'usuarios-05-bodegas',
          alt: ['La lista de usuarios con el texto Bodegas bajo el correo de una persona.', 'The user list with the Warehouses text under a person email.', 'A lista de usuários com o texto Depósitos sob o e-mail de uma pessoa.'],
          ask: ['Abre el control de bodegas de la persona.', 'Open the warehouse control of the person.', 'Abra o controle de depósitos da pessoa.'],
          at: at([22.9, 37.1, 6.4, 1.9], [22.9, 37.1, 6.4, 1.9]),
          hint: ['Está bajo el correo de la persona y dice que tiene acceso a todas.', 'It is under the person email and says she has access to all.', 'Está sob o e-mail da pessoa e diz que ela tem acesso a todos.'],
          done: ['Se abre una lista con una casilla por bodega.', 'A list opens with a box per warehouse.', 'Abre-se uma lista com uma caixa por depósito.'],
        },
        {
          img: 'usuarios-05-bodegas',
          alt: ['El control abierto con Todas las bodegas marcada y las demás en gris.', 'The control open with All warehouses ticked and the others greyed out.', 'O controle aberto com Todos os depósitos marcado e os demais em cinza.'],
          ask: ['Quita el acceso general para poder elegir bodegas una por una.', 'Remove the general access so you can choose warehouses one by one.', 'Tire o acesso geral para poder escolher depósitos um por um.'],
          at: at([23.8, 41.1, 8.3, 2.3], [23.8, 41.1, 7.3, 2.3], [23.8, 41.1, 8.8, 2.3]),
          hint: ['Es la casilla marcada en azul, la primera de la lista.', 'It is the box ticked in blue, the first in the list.', 'É a caixa marcada em azul, a primeira da lista.'],
          done: ['Ahora puedes marcar solo Este. Recuerda: si no marcas ninguna, la persona no ve ninguna.', 'Now you can tick only Este. Remember: if you tick none, the person sees none.', 'Agora você pode marcar só Este. Lembre: se não marcar nenhum, a pessoa não vê nenhum.'],
        },
        {
          img: 'usuarios-05-bodegas',
          alt: ['Los botones Cancelar y Guardar cambios al final del control.', 'The Cancel and Save changes buttons at the end of the control.', 'Os botões Cancelar e Salvar alterações no fim do controle.'],
          ask: ['Aplica la limitación a la persona.', 'Apply the limit to the person.', 'Aplique a limitação à pessoa.'],
          at: at([30.6, 57.6, 8.1, 2.7], [31.9, 57.6, 6.8, 2.7]),
          hint: ['Es el botón verde, a la derecha de Cancelar.', 'It is the green button, to the right of Cancel.', 'É o botão verde, à direita de Cancelar.'],
          done: ['Desde ahora la encargada ve, cuenta y recibe solo en Este. No crea bodegas ni cambia reparto, rutas o entidades.', 'From now on she sees, counts and receives only in Este. She cannot create warehouses or change the split, lanes or entities.', 'A partir de agora a encarregada vê, conta e recebe só em Este. Não cria depósitos nem muda divisão, rotas ou entidades.'],
        },
      ],
      outcome: [
        'La encargada trabaja con sus cifras y no puede tocar las de otra sucursal; tú sigues viendo todo.',
        'The manager works with her figures and cannot touch another branch; you still see everything.',
        'A encarregada trabalha com seus números e não pode mexer nos de outra filial; você continua vendo tudo.',
      ],
    },
    { t: 'sim', sim: 'transfer' },
    {
      t: 'order',
      title: ['El viaje de una transferencia', 'The journey of a transfer', 'A viagem de uma transferência'],
      prompt: ['Pon los pasos en el orden en que ocurren.', 'Put the steps in the order they happen.', 'Coloque os passos na ordem em que acontecem.'],
      items: [
        ['Aceptas la sugerencia Transferir N desde la otra bodega', 'You accept the suggestion Transfer N from the other warehouse', 'Você aceita a sugestão Transferir N do outro depósito'],
        ['El origen baja y la transferencia queda En tránsito', 'The origin goes down and the transfer becomes In transit', 'A origem baixa e a transferência fica Em trânsito'],
        ['Llega la mercadería y pulsas Registrar llegada', 'The goods arrive and you press Register arrival', 'A mercadoria chega e você clica em Registrar chegada'],
        ['Escribes lo que llegó con Registrar cantidades: queda Parcial', 'You type what arrived with Register quantities: it becomes Partial', 'Você digita o que chegou com Registrar quantidades: fica Parcial'],
        ['Cuando llega el resto repites y las cantidades se suman', 'When the rest arrives you repeat and the quantities add up', 'Quando o resto chega você repete e as quantidades se somam'],
        ['Si lo que falta se perdió, pulsas Cerrar con faltante', 'If what is missing was lost, you press Close with shortfall', 'Se o que falta se perdeu, você clica em Fechar com falta'],
      ],
      why: [
        'El origen pierde las unidades al crear la transferencia, el destino las gana al registrar cada llegada, y lo que nunca llega se cierra como merma.',
        'The origin loses the units when the transfer is created, the destination gains them as each arrival is recorded, and what never arrives is closed as shrinkage.',
        'A origem perde as unidades ao criar a transferência, o destino as ganha ao registrar cada chegada, e o que nunca chega se fecha como perda.',
      ],
    },
    {
      t: 'match',
      title: ['Cada situación con su efecto', 'Each situation with its effect', 'Cada situação com seu efeito'],
      prompt: ['Une cada situación con lo que pasa.', 'Match each situation with what happens.', 'Una cada situação com o que acontece.'],
      pairs: [
        [['Una bodega en blanco en el reparto', 'A warehouse left blank in the split', 'Um depósito em branco na divisão'], ['Recibe cero demanda y sale de la planificación', 'It gets zero demand and drops out of planning', 'Recebe demanda zero e sai do planejamento']],
        [['Un sentido sin ruta', 'A direction with no lane', 'Um sentido sem rota'], ['Se suponen 1 día y costo cero', '1 day and zero cost are assumed', 'Supõem-se 1 dia e custo zero']],
        [['Cancelar transferencia', 'Cancel transfer', 'Cancelar transferência'], ['Sirve mientras no haya llegado nada', 'Works while nothing has arrived', 'Serve enquanto nada tiver chegado']],
        [['Revertir', 'Reverse', 'Reverter'], ['Solo un administrador, con un motivo', 'Only an administrator, with a reason', 'Só um administrador, com um motivo']],
        [['Cerrar con faltante', 'Close with shortfall', 'Fechar com falta'], ['Registra una merma llamada Pérdida en transferencia', 'Records a shrinkage called Transfer loss', 'Registra uma perda chamada Perda em transferência']],
      ],
      why: [
        'Las cinco situaciones son las que más sorprenden: un blanco no es "como estaba", una ruta ausente favorece el traslado, y cada salida de una transferencia tiene su puerta propia.',
        'These five situations surprise people most: a blank is not "as it was", a missing lane favours the transfer, and each way out of a transfer has its own door.',
        'Estas cinco situações são as que mais surpreendem: um branco não é "como estava", uma rota ausente favorece a transferência, e cada saída de uma transferência tem sua própria porta.',
      ],
    },
    {
      t: 'sort',
      title: ['Quién puede hacer qué', 'Who can do what', 'Quem pode fazer o quê'],
      prompt: ['Pon cada acción donde corresponde.', 'Put each action where it belongs.', 'Coloque cada ação onde corresponde.'],
      buckets: [
        ['Solo un administrador', 'Only an administrator', 'Só um administrador'],
        ['Analista o administrador', 'Analyst or administrator', 'Analista ou administrador'],
        ['No se puede desde las pantallas', 'Not possible from the screens', 'Não é possível pelas telas'],
      ],
      items: [
        { text: ['Aprobar una transferencia entre entidades distintas', 'Approving a transfer between different entities', 'Aprovar uma transferência entre entidades diferentes'], bucket: 0, why: ['Solo un administrador aprueba y rechaza.', 'Only an administrator approves and rejects.', 'Só um administrador aprova e rejeita.'] },
        { text: ['Revertir una transferencia que ya llegó', 'Reversing a transfer that already arrived', 'Reverter uma transferência que já chegou'], bucket: 0, why: ['Revertir pide un motivo y es del administrador.', 'Reversing asks for a reason and belongs to the administrator.', 'Reverter pede um motivo e é do administrador.'] },
        { text: ['Registrar la llegada de una transferencia', 'Recording the arrival of a transfer', 'Registrar a chegada de uma transferência'], bucket: 1, why: ['Un analista o un administrador envía, recibe, cancela y cierra.', 'An analyst or an administrator sends, receives, cancels and closes.', 'Um analista ou um administrador envia, recebe, cancela e fecha.'] },
        { text: ['Cancelar una transferencia que no ha llegado', 'Cancelling a transfer that has not arrived', 'Cancelar uma transferência que não chegou'], bucket: 1, why: ['Mientras no haya llegado nada, cancelar devuelve las unidades al origen.', 'While nothing has arrived, cancelling returns the units to the origin.', 'Enquanto nada tiver chegado, cancelar devolve as unidades à origem.'] },
        { text: ['Crear una transferencia libre con un botón', 'Creating a free transfer with a button', 'Criar uma transferência livre com um botão'], bucket: 2, why: ['Se crea desde una sugerencia o desde un sistema conectado por la API.', 'It is created from a suggestion or from a system connected by the API.', 'É criada a partir de uma sugestão ou de um sistema conectado pela API.'] },
        { text: ['Borrar o renombrar una bodega', 'Deleting or renaming a warehouse', 'Apagar ou renomear um depósito'], bucket: 2, why: ['Desde la pantalla no existe esa opción: revisa el nombre antes de guardar.', 'That option does not exist on the screen: check the name before saving.', 'Essa opção não existe na tela: confira o nome antes de salvar.'] },
      ],
    },
  ],
}
