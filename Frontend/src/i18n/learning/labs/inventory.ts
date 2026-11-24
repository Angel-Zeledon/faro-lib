import type { RawLab, RawLabs, Rect, Spot, Tri } from '../labs'

const at = (es: Rect, en: Rect): Spot => ({ es, en })
const ch = (q: Tri, options: Tri[], why: Tri): RawLab => ({ t: 'check', question: { q, options, why } })

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['La pantalla Inventario', 'The Inventory screen', 'A tela Estoque (Inventario)'],
      img: 'inventario-05-todos',
      alt: [
        'Inventario en la pestaña Todos los productos, con las cifras por señal y la tabla de productos.',
        'Inventory on the All products tab, with the figures per signal and the product table.',
        'Estoque (Inventario) na aba Todos os produtos, com os números por sinal e a tabela de produtos.',
      ],
      points: [
        {
          at: at([16.8, 12.7, 24.1, 3.8], [16.8, 12.7, 21.3, 3.8]),
          label: ['Tres vistas', 'Three views', 'Três visões'],
          text: [
            '**Qué pedir**, **Todos los productos** y **Por proveedor**. Para cargar y corregir datos trabajas en **Todos los productos**.',
            '**What to order**, **All products** and **By supplier**. To load and fix data you work in **All products**.',
            'Três abas: **O que pedir** (**Qué pedir**), **Todos os produtos** (**Todos los productos**) e **Por fornecedor** (**Por proveedor**). Para carregar e corrigir dados você trabalha em **Todos os produtos**.',
          ],
        },
        {
          at: at([77.7, 7.3, 9.3, 3.4], [78.6, 7.3, 8.2, 3.4]),
          label: ['Actualizar stock', 'Update stock', 'Atualizar estoque'],
          text: [
            'El botón verde abre la tabla para escribir el stock de muchos productos a la vez.',
            'The green button opens the table to type the stock of many products at once.',
            'O botão verde abre a tabela para digitar o estoque de muitos produtos de uma vez.',
          ],
        },
        {
          at: at([16.8, 26.5, 81.7, 10.8], [16.8, 26.5, 81.7, 10.8]),
          label: ['Las cifras por señal', 'The figures per signal', 'Os números por sinal'],
          text: [
            'Aquí ves el total de productos, cuántos están en **Pedir YA**, **Pedir pronto**, **OK** y **Sobra mercadería**, y el **Valor inventario**, que solo suma productos con costo registrado.',
            'Here you see the total products, how many are in **Order NOW**, **Order soon**, **OK** and **Overstock**, and the **Inventory value**, which only adds up products with a cost on record.',
            'Aqui você vê o total de produtos, quantos estão em **Pedir YA**, **Pedir logo**, **OK** e **Excesso**, e o **Valor do estoque** (**Valor inventario**), que só soma produtos com custo registrado.',
          ],
        },
        {
          at: at([17.9, 45.6, 79.6, 3.2], [17.9, 45.6, 79.6, 3.2]),
          label: ['Buscar y filtrar', 'Search and filter', 'Buscar e filtrar'],
          text: [
            'Busca por código, nombre o proveedor, y filtra por clase. A la derecha dice cuántos SKUs muestra.',
            'Search by code, name or supplier, and filter by class. On the right it says how many SKUs it shows.',
            'Busque por código, nome ou fornecedor e filtre por classe. À direita diz quantos SKUs mostra.',
          ],
        },
        {
          at: at([16.8, 50.4, 81.7, 24.4], [16.8, 50.4, 81.7, 27.6]),
          label: ['La tabla', 'The table', 'A tabela'],
          text: [
            'Cada fila muestra señal, producto, stock, cobertura, cantidad por pedir, días de entrega y MOQ. Una fila con la barra roja es una urgente.',
            'Each row shows signal, product, stock, coverage, quantity to order, delivery days and MOQ. A row with a red bar is an urgent one.',
            'Cada linha mostra sinal, produto, estoque, cobertura, quantidade a pedir, dias de entrega e MOQ. Uma linha com barra vermelha é urgente.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 0 Los tres datos
    [
      {
        t: 'shot',
        img: 'inventario-05-todos',
        alt: [
          'La tabla de productos de Inventario con las columnas Stock, Entrega (días) y MOQ.',
          'The Inventory product table with the Stock, Delivery (days) and MOQ columns.',
          'A tabela de produtos de Estoque (Inventario) com as colunas Estoque, Entrega (dias) e MOQ.',
        ],
        caption: [
          'En la tabla ves el stock de cada producto, sus días de entrega (**Entrega (días)**) y el **MOQ**. Si falta alguno de los datos, la fila lo avisa en vez de inventarlo.',
          'In the table you see each product stock, its delivery days (**Delivery (days)**) and the **MOQ**. If one of the data is missing, the row says so instead of making it up.',
          'Na tabela você vê o estoque de cada produto, seus dias de entrega (**Entrega (dias)**) e o **MOQ**. Se algum dado falta, a linha avisa em vez de inventá-lo.',
        ],
      },
      ch(
        ['Un producto tiene stock y costo, pero nadie escribió sus días de entrega. ¿Qué hace StockAI?', 'A product has stock and cost, but nobody typed its delivery days. What does StockAI do?', 'Um produto tem estoque e custo, mas ninguém digitou seus dias de entrega. O que o StockAI faz?'],
        [
          ['Calcula la señal sobre 15 días supuestos y la marca como estimada', 'It calculates the signal on an assumed 15 days and marks it as estimated', 'Calcula o sinal sobre 15 dias supostos e o marca como estimado'],
          ['Lo deja en Sin datos hasta que lo escribas', 'It leaves it as No data until you type it', 'Deixa em Sem dados até você digitar'],
          ['Usa 0 días, así que nunca pide', 'It uses 0 days, so it never orders', 'Usa 0 dia, então nunca pede'],
        ],
        ['Sin días de entrega sí hay señal, pero sobre 15 días supuestos. Sin stock sí queda en **Sin datos**. Por eso corregir esos días es lo primero que conviene hacer.', 'Without delivery days there is a signal, but over an assumed 15 days. Without stock it does become **No data**. That is why fixing those days is the first thing to do.', 'Sem dias de entrega há sinal, mas sobre 15 dias supostos. Sem estoque sim fica em **Sem dados**. Por isso corrigir esses dias é a primeira coisa a fazer.'],
      ),
    ],
    // 1 Cargar a mano
    [
      {
        t: 'tour',
        title: ['La tabla Actualizar stock', 'The Update stock table', 'A tabela Atualizar estoque'],
        img: 'inventario-08-actualizar-stock',
        alt: [
          'La pantalla Actualizar stock con una tabla editable de stock, días de entrega y proveedor.',
          'The Update stock screen with an editable table of stock, delivery days and supplier.',
          'A tela Atualizar estoque com uma tabela editável de estoque, dias de entrega e fornecedor.',
        ],
        points: [
          {
            at: at([16.8, 49.8, 81.7, 4.4], [16.8, 49.8, 81.7, 4.4]),
            label: ['Importar desde aquí', 'Import from here', 'Importar daqui'],
            text: [
              'Esta línea te recuerda que puedes importar un CSV con las columnas sku, current_stock y lead_time_days. El botón **Importar CSV** lo abre.',
              'This line reminds you that you can import a CSV with the columns sku, current_stock and lead_time_days. The **Import CSV** button opens it.',
              'Esta linha lembra que você pode importar um CSV com as colunas sku, current_stock e lead_time_days. O botão **Importar CSV** o abre.',
            ],
          },
          {
            at: at([17.9, 55.7, 9.8, 3.5], [17.9, 55.7, 7.4, 3.5]),
            label: ['Vaciar inventario', 'Clear stock', 'Esvaziar estoque'],
            text: [
              'En rojo porque borra existencias de todas las bodegas. Solo un administrador lo usa, y se puede deshacer una vez.',
              'In red because it deletes stock in every warehouse. Only an administrator uses it, and it can be undone once.',
              'Em vermelho porque apaga estoque de todos os depósitos. Só um administrador o usa, e pode ser desfeito uma vez.',
            ],
          },
          {
            at: at([81.3, 61.0, 16.3, 3.8], [83.3, 61.0, 14.2, 3.8]),
            label: ['Descartar y guardar', 'Discard and save', 'Descartar e salvar'],
            text: [
              'Con cambios pendientes se encienden **Descartar** y **Guardar cambios**. Mientras no hay ninguno, la pantalla dice **Sin cambios**.',
              'With pending changes **Discard** and **Save changes** turn on. While there are none, the screen says **No changes**.',
              'Com mudanças pendentes **Descartar** e **Salvar alterações** (**Guardar cambios**) se acendem. Enquanto não há nenhuma, a tela diz **Sem alterações** (**Sin cambios**).',
            ],
          },
          {
            at: at([17.9, 68.8, 80.6, 31.2], [17.9, 68.8, 80.6, 31.2]),
            label: ['Tres campos por producto', 'Three fields per product', 'Três campos por produto'],
            text: [
              '**Stock actual**, **Días de entrega** y **Proveedor**. Escribes encima del valor que ya está.',
              '**Current stock**, **Delivery days** and **Provider**. You type over the value that is there.',
              '**Estoque atual** (**Stock actual**), **Dias de entrega** (**Días de entrega**) e **Fornecedor** (**Proveedor**). Você digita sobre o valor que já está.',
            ],
          },
        ],
      },
      ch(
        ['Cambiaste el stock de cinco filas y pulsaste Enter solo en la primera. ¿Qué pasa con las otras cuatro?', 'You changed the stock of five rows and pressed Enter only on the first one. What happens to the other four?', 'Você mudou o estoque de cinco linhas e apertou Enter só na primeira. O que acontece com as outras quatro?'],
        [
          ['Siguen con cambios sin guardar hasta que pulses el botón de guardar todo', 'They stay with unsaved changes until you press the save-all button', 'Continuam com mudanças não salvas até você apertar o botão de salvar tudo'],
          ['Se guardan solas al salir de la fila', 'They save on their own when you leave the row', 'Salvam sozinhas ao sair da linha'],
          ['Se pierden en cuanto guardas la primera', 'They are lost as soon as you save the first', 'Se perdem assim que você salva a primeira'],
        ],
        ['Enter guarda solo esa fila y baja a la siguiente. Las demás siguen marcadas con un punto ámbar hasta que pulses **Guardar N cambios**, o Esc para descartarlas.', 'Enter saves only that row and moves down. The others stay marked with an amber dot until you press **Save N changes**, or Esc to discard them.', 'Enter salva só aquela linha e desce para a próxima. As outras continuam marcadas com um ponto âmbar até você apertar **Salvar N alterações** (**Guardar N cambios**), ou Esc para descartá-las.'],
      ),
    ],
    // 2 Cargar con archivo
    [
      {
        t: 'tour',
        title: ['El importador de existencias', 'The stock importer', 'O importador de estoque'],
        img: 'configurar-inventario-03-mapeo',
        alt: [
          'El importador con la asignación de columnas, una pregunta sobre un número y la vista previa.',
          'The importer with the column mapping, a question about a number and the preview.',
          'O importador com a atribuição de colunas, uma pergunta sobre um número e a prévia.',
        ],
        points: [
          {
            at: at([3.0, 16.5, 37.5, 4.0], [3.0, 16.5, 31.6, 4.0]),
            label: ['Archivo leído', 'File read', 'Arquivo lido'],
            text: [
              'Muestra el nombre del archivo y cuántas filas leyó. **Cambiar archivo** te deja elegir otro.',
              'It shows the file name and how many rows it read. **Change file** lets you pick another one.',
              'Mostra o nome do arquivo e quantas linhas leu. **Trocar arquivo** (**Cambiar archivo**) deixa você escolher outro.',
            ],
          },
          {
            at: at([3.0, 22.5, 94.1, 34.5], [3.0, 22.5, 94.1, 34.5]),
            label: ['Así entendimos tus columnas', 'How we read your columns', 'Como entendemos suas colunas'],
            text: [
              'Cada dato de StockAI tiene su lista con las columnas de tu archivo. Corrige la que esté mal o deja **No importar**: lo que queda en blanco no se importa.',
              'Each StockAI field has its list with your file columns. Fix the one that is wrong or leave **Do not import**: anything left blank is not imported.',
              'Cada dado do StockAI tem sua lista com as colunas do seu arquivo. Corrija a que estiver errada ou deixe **Não importar** (**No importar**): o que fica em branco não é importado.',
            ],
          },
          {
            at: at([3.0, 61.2, 94.1, 8.3], [3.0, 61.2, 94.1, 8.3]),
            label: ['La pregunta del punto', 'The dot question', 'A pergunta do ponto'],
            text: [
              'Tu archivo escribe números como 2.480 y la app pregunta cuánto es: 2480 o 2.48. Sin respuesta no se puede importar.',
              'Your file writes numbers like 2.480 and the app asks how much that is: 2480 or 2.48. Without an answer it cannot import.',
              'Seu arquivo escreve números como 2.480 e o app pergunta quanto é: 2480 ou 2.48. Sem resposta não dá para importar.',
            ],
          },
          {
            at: at([3.0, 89.2, 50.0, 3.8], [3.0, 89.2, 44.9, 3.8]),
            label: ['No sobrescribir', 'Do not overwrite', 'Não sobrescrever'],
            text: [
              'Marcada, solo llena lo que está vacío o vino de una importación anterior. Lo que editaste tú se queda como está.',
              'Ticked, it fills only what is empty or came from an earlier import. Whatever you edited yourself stays as it is.',
              'Marcada, só preenche o que está vazio ou veio de uma importação anterior. O que você editou fica como está.',
            ],
          },
        ],
      },
      ch(
        ['Importas un archivo que trae los productos A y B. En StockAI ya existe el producto C, que no viene en el archivo. ¿Qué pasa con C?', 'You import a file that has products A and B. StockAI already has product C, which is not in the file. What happens to C?', 'Você importa um arquivo que traz os produtos A e B. No StockAI já existe o produto C, que não vem no arquivo. O que acontece com C?'],
        [
          ['Se queda como estaba: el importador solo agrega y actualiza', 'It stays as it was: the importer only adds and updates', 'Fica como estava: o importador só adiciona e atualiza'],
          ['Se borra, porque el archivo es la lista completa', 'It is deleted, because the file is the full list', 'É apagado, porque o arquivo é a lista completa'],
          ['Pasa a stock 0', 'It goes to stock 0', 'Vai para estoque 0'],
        ],
        ['Un importador no borra nada. Para empezar de cero existe **Vaciar inventario**, que es aparte y solo del administrador.', 'An importer deletes nothing. To start from scratch there is **Clear stock**, which is separate and for the administrator only.', 'Um importador não apaga nada. Para começar do zero existe **Esvaziar estoque** (**Vaciar inventario**), que é à parte e só do administrador.'],
      ),
    ],
    // 3 Configurar inventario
    [
      {
        t: 'tour',
        title: ['Empieza por estos', 'Start with these', 'Comece por estes'],
        img: 'configurar-inventario-04-empieza',
        alt: [
          'La tarjeta Empieza por estos con una barra de progreso al 100 %.',
          'The Start with these card with a progress bar at 100%.',
          'O cartão Comece por estes com uma barra de progresso em 100%.',
        ],
        points: [
          {
            at: at([3.0, 22.2, 94.0, 12.2], [3.0, 22.2, 94.0, 12.2]),
            label: ['Próximos 30 días', 'Next 30 days', 'Próximos 30 dias'],
            text: [
              'La lista se ordena por lo que te cuesta reponer la venta de los próximos 30 días. **Actualizar** recalcula la lista.',
              'The list is sorted by what it costs to restock the next 30 days of sales. **Refresh** recalculates the list.',
              'A lista é ordenada pelo que custa repor a venda dos próximos 30 dias. **Atualizar** recalcula a lista.',
            ],
          },
          {
            at: at([3.0, 60.0, 94.0, 6.7], [3.0, 60.0, 94.0, 6.7]),
            label: ['La barra', 'The bar', 'A barra'],
            text: [
              'Aquí está llena: todos los productos con venta proyectada ya tienen stock y costo. Si falta algo, aparecen filas para completar.',
              'Here it is full: every product with projected sales already has stock and cost. If something is missing, rows appear to fill in.',
              'Aqui está cheia: todos os produtos com venda projetada já têm estoque e custo. Se faltar algo, aparecem linhas para completar.',
            ],
          },
          {
            at: at([3.0, 72.2, 57.0, 8.3], [3.0, 72.2, 57.0, 8.3]),
            label: ['Dinero, no filas', 'Money, not rows', 'Dinheiro, não linhas'],
            text: [
              'Dice el porcentaje de tu compra del mes ya configurado y aclara que la barra mide dinero, no filas: 40 de 40 productos listos.',
              'It says the share of this month purchase already configured and clarifies the bar measures money, not rows: 40 of 40 products done.',
              'Diz a porcentagem da sua compra do mês já configurada e esclarece que a barra mede dinheiro, não linhas: 40 de 40 produtos prontos.',
            ],
          },
        ],
      },
      ch(
        ['La barra de **Empieza por estos** está en 80 %. ¿Qué significa?', 'The **Start with these** bar is at 80%. What does it mean?', 'A barra de **Comece por estes** (**Empieza por estos**) está em 80%. O que significa?'],
        [
          ['Los productos configurados cubren el 80 % del dinero de tu compra del mes, aunque falten muchas filas', 'The configured products cover 80% of the money of your monthly purchase, even if many rows are missing', 'Os produtos configurados cobrem 80% do dinheiro da sua compra do mês, mesmo que faltem muitas linhas'],
          ['Faltan el 20 % de los productos del catálogo', 'The remaining 20% of the catalogue products are missing', 'Faltam 20% dos produtos do catálogo'],
          ['El pronóstico tiene un 80 % de precisión', 'The forecast has 80% accuracy', 'A previsão tem 80% de precisão'],
        ],
        ['La barra pesa cada producto por lo que cuesta reponerlo, no lo cuenta como una fila más. Con los primeros productos sueles cubrir la mayor parte de la compra.', 'The bar weighs each product by what it costs to restock, it does not count it as one more row. With the first products you usually cover most of the purchase.', 'A barra pesa cada produto pelo que custa repô-lo, não o conta como mais uma linha. Com os primeiros produtos você costuma cobrir a maior parte da compra.'],
      ),
    ],
    // 4 De dónde salió cada número
    [
      ch(
        ['Un proveedor tiene 3 recepciones completas que promedian 9 días, y tú escribiste 12 días en el producto. ¿Qué días usa StockAI?', 'A supplier has 3 complete receptions averaging 9 days, and you typed 12 days on the product. Which days does StockAI use?', 'Um fornecedor tem 3 recebimentos completos com média de 9 dias, e você digitou 12 dias no produto. Quais dias o StockAI usa?'],
        [
          ['9, el aprendido de las entregas reales', '9, the one learned from real deliveries', '9, o aprendido das entregas reais'],
          ['12, porque lo escribiste tú', '12, because you typed it', '12, porque você digitou'],
          ['15, el valor supuesto', '15, the assumed value', '15, o valor suposto'],
        ],
        ['El orden es: aprendido de entregas reales (desde 3 recepciones completas), el valor del producto, la ficha del proveedor y, al final, 15 días.', 'The order is: learned from real deliveries (from 3 complete receptions), the product value, the supplier record and, last, 15 days.', 'A ordem é: aprendido de entregas reais (a partir de 3 recebimentos completos), o valor do produto, a ficha do fornecedor e, por último, 15 dias.'],
      ),
    ],
    // 5 En camino
    [
      ch(
        ['Una orden quedó marcada **No llegó**. ¿Sus unidades cuentan como en camino?', 'An order was marked **Did not arrive**. Do its units count as on the way?', 'Uma ordem ficou marcada como **Não chegou** (**No llegó**). Suas unidades contam como a caminho?'],
        [
          ['Sí, sigue contando hasta que la cancelas o se recibe', 'Yes, it keeps counting until you cancel it or it is received', 'Sim, continua contando até você cancelá-la ou ela ser recebida'],
          ['No, ya dejó de contar al marcarla', 'No, it stopped counting once you marked it', 'Não, deixou de contar ao marcá-la'],
          ['Cuenta solo si la enviaste desde StockAI', 'It counts only if you sent it from StockAI', 'Conta só se você a enviou pelo StockAI'],
        ],
        ['**No llegó** significa "todavía no", no "nunca". Solo cancelarla la saca de la cuenta, y mientras tanto sigue restando de la cantidad sugerida.', '**Did not arrive** means "not yet", not "never". Only cancelling it takes it out of the sum, and meanwhile it keeps subtracting from the suggested quantity.', '**Não chegou** significa "ainda não", não "nunca". Só cancelá-la a tira da conta, e enquanto isso continua subtraindo da quantidade sugerida.'],
      ),
    ],
    // 6 Contar y salidas
    [
      {
        t: 'shot',
        img: 'inventario-09-salida',
        alt: [
          'El diálogo Registrar salida de inventario con producto, bodega, cantidad, motivo y notas.',
          'The dialog Log a non-sale stock-out with product, warehouse, quantity, reason and notes.',
          'O diálogo Registrar saída de estoque com produto, depósito, quantidade, motivo e notas.',
        ],
        caption: [
          'En **Registrar salida de inventario** eliges producto, bodega, cantidad y motivo (aquí **Rotura / daño**). El stock se descuenta de inmediato y el costo se acumula para el resumen de mermas.',
          'In **Log a non-sale stock-out** you choose product, warehouse, quantity and reason (here **Breakage / damage**). Stock is decremented immediately and the cost accumulates for the shrinkage summary.',
          'Em **Registrar saída de estoque** (**Registrar salida de inventario**) você escolhe produto, depósito, quantidade e motivo (aqui **Quebra / dano**). O estoque é descontado na hora e o custo se acumula para o resumo de perdas.',
        ],
      },
      {
        t: 'tour',
        title: ['Revisar un conteo', 'Reviewing a count', 'Revisar uma contagem'],
        img: 'conteo-fisico-03-revision',
        alt: [
          'La revisión de un conteo con sobrante, faltante, efecto neto y botones para aplicar.',
          'The review of a count with surplus, shortfall, net effect and buttons to apply.',
          'A revisão de uma contagem com sobra, falta, efeito líquido e botões para aplicar.',
        ],
        points: [
          {
            at: at([31.3, 15.2, 52.7, 8.3], [31.3, 15.2, 52.7, 8.3]),
            label: ['Sobrante, faltante y efecto neto', 'Surplus, shortfall and net effect', 'Sobra, falta e efeito líquido'],
            text: [
              'Tres tarjetas resumen cuántas unidades sobran, cuántas faltan y cuánto dinero implica el total. Nada cambia hasta que apliques.',
              'Three cards sum up how many units are over, how many are missing and how much money the total implies. Nothing changes until you apply.',
              'Três cartões resumem quantas unidades sobram, quantas faltam e quanto dinheiro o total implica. Nada muda até você aplicar.',
            ],
          },
          {
            at: at([31.3, 24.8, 52.7, 2.2], [31.3, 24.8, 52.7, 2.2]),
            label: ['Lo que no se contó', 'What was not counted', 'O que não foi contado'],
            text: [
              'La app te recuerda cuántos productos de la bodega no se contaron. No se tocan: no contarlos no significa que no haya.',
              'The app reminds you how many products in the warehouse were not counted. They are left alone: not counting them does not mean there are none.',
              'O app lembra quantos produtos do depósito não foram contados. Ficam intactos: não contá-los não significa que não haja.',
            ],
          },
          {
            at: at([31.3, 39.9, 52.7, 4.3], [31.3, 39.9, 52.7, 4.3]),
            label: ['Aplicar', 'Apply', 'Aplicar'],
            text: [
              '**Aplicar todas las diferencias** o solo las seleccionadas. Un conteo se aplica una sola vez.',
              '**Apply all differences** or only the selected ones. A count is applied only once.',
              '**Aplicar todas as diferenças** (**Aplicar todas las diferencias**) ou só as selecionadas. Uma contagem se aplica uma só vez.',
            ],
          },
        ],
      },
      ch(
        ['Terminaste un conteo físico y estás en la pantalla de revisión, sin aplicar. ¿Qué cambió en el stock?', 'You finished a stock count and you are on the review screen, not yet applied. What changed in the stock?', 'Você terminou uma contagem física e está na tela de revisão, sem aplicar. O que mudou no estoque?'],
        [
          ['Nada: el stock solo cambia cuando aplicas las diferencias', 'Nothing: stock only changes when you apply the differences', 'Nada: o estoque só muda quando você aplica as diferenças'],
          ['Ya cambió todo lo contado', 'Everything counted already changed', 'Tudo o que foi contado já mudou'],
          ['Cambió solo lo que sobra, no lo que falta', 'Only the surplus changed, not the shortfall', 'Mudou só a sobra, não a falta'],
        ],
        ['La pantalla lo dice: nada cambia hasta que apliques. Y al aplicar se escribe la diferencia sobre el stock de ese momento, así una recepción hecha mientras contabas no se pierde.', 'The screen says it: nothing changes until you apply. And on applying the difference is written over the stock of that moment, so a reception made while you were counting is not lost.', 'A tela diz: nada muda até você aplicar. E ao aplicar escreve-se a diferença sobre o estoque daquele momento, assim um recebimento feito enquanto você contava não se perde.'],
      ),
    ],
    // 7 Sincronizar
    [
      {
        t: 'tour',
        title: ['Sincronización de inventario', 'Inventory sync', 'Sincronização de estoque'],
        img: 'sincronizacion-01-pantalla',
        alt: [
          'La pantalla de sincronización con un archivo en espera y una carpeta de archivos conectada.',
          'The sync screen with a held file and a connected file drop.',
          'A tela de sincronização com um arquivo em espera e uma pasta de arquivos conectada.',
        ],
        points: [
          {
            at: at([23.6, 8.6, 68.1, 14.6], [23.6, 8.6, 68.1, 14.6]),
            label: ['Requiere tu atención', 'Needs your attention', 'Requer sua atenção'],
            text: [
              'Algo solo una persona puede decidirlo. Mientras tanto tus existencias no cambian. Aquí hay un archivo en espera: el primero necesita que confirmes qué columna es cada dato.',
              'Something only a person can decide. Meanwhile your stock does not change. Here a file is held: the first one needs you to confirm which column is each piece of data.',
              'Algo que só uma pessoa pode decidir. Enquanto isso seu estoque não muda. Aqui há um arquivo em espera: o primeiro precisa que você confirme qual coluna é cada dado.',
            ],
          },
          {
            at: at([23.6, 34.4, 68.1, 20.8], [23.6, 34.4, 68.1, 19.6]),
            label: ['Carpetas de archivos', 'File drops', 'Pastas de arquivos'],
            text: [
              'Tu equipo deja un archivo en una carpeta SFTP o un bucket S3 y StockAI lo lee solo. Si el archivo viene vacío, cambió de columnas o trae muchas menos filas, lo deja en espera para que decidas.',
              'Your team leaves a file in an SFTP folder or an S3 bucket and StockAI reads it by itself. If the file is empty, changed columns or has far fewer rows, it is held for you to decide.',
              'Sua equipe deixa um arquivo em uma pasta SFTP ou um bucket S3 e o StockAI o lê sozinho. Se o arquivo vem vazio, mudou de colunas ou traz muito menos linhas, fica em espera para você decidir.',
            ],
          },
          {
            at: at([74.8, 51.4, 14.3, 2.3], [75.4, 50.2, 13.2, 2.2]),
            label: ['Revisar y confirmar', 'Review and confirm', 'Revisar e confirmar'],
            text: [
              '**Revisar y confirmar** abre la vista previa del primer archivo. **Rechazar** lo descarta sin tocar tu inventario.',
              '**Review and confirm** opens the preview of the first file. **Reject** discards it without touching your stock.',
              '**Revisar e confirmar** abre a prévia do primeiro arquivo. **Rejeitar** (**Rechazar**) o descarta sem tocar no seu estoque.',
            ],
          },
        ],
      },
      ch(
        ['Corriges a mano un dato que trae una sincronización. ¿Qué pasa en la próxima corrida?', 'You fix by hand a value that a sync brings. What happens on the next run?', 'Você corrige à mão um dado que uma sincronização traz. O que acontece na próxima rodada?'],
        [
          ['La sincronización lo reemplaza, porque manda la fuente', 'The sync replaces it, because the source rules', 'A sincronização o substitui, porque quem manda é a fonte'],
          ['Tu corrección se mantiene para siempre', 'Your fix stays forever', 'Sua correção fica para sempre'],
          ['La sincronización se apaga hasta que la reactives', 'The sync turns off until you turn it back on', 'A sincronização se desliga até você reativá-la'],
        ],
        ['Para los datos que una sincronización trae, manda la fuente. Corrígelo en tu sistema de origen; la pantalla te avisa antes de guardar.', 'For the data a sync brings, the source rules. Fix it in your source system; the screen warns you before you save.', 'Para os dados que uma sincronização traz, quem manda é a fonte. Corrija no seu sistema de origem; a tela avisa antes de salvar.'],
      ),
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: ['Importar un archivo de existencias', 'Import a stock file', 'Importar um arquivo de estoque'],
      goal: [
        'Tu sistema te dio un archivo con códigos, existencias y costo. Cárgalo sin pisar lo que corregiste a mano y sin equivocarte con los miles.',
        'Your system gave you a file with codes, stock and cost. Load it without overwriting what you corrected by hand and without mistaking the thousands.',
        'Seu sistema lhe deu um arquivo com códigos, estoque e custo. Carregue-o sem sobrescrever o que você corrigiu à mão e sem errar os milhares.',
      ],
      steps: [
        {
          img: 'inventario-08-actualizar-stock',
          alt: ['Actualizar stock con la línea para importar un CSV.', 'Update stock with the line to import a CSV.', 'Atualizar estoque com a linha para importar um CSV.'],
          ask: ['Abre el importador de archivos.', 'Open the file importer.', 'Abra o importador de arquivos.'],
          at: at([88.3, 50.7, 9.0, 3.0], [89.1, 50.7, 8.3, 3.0]),
          hint: ['Es un botón con una flecha hacia arriba, a la derecha de la línea que habla de un CSV.', 'It is a button with an upward arrow, on the right of the line that talks about a CSV.', 'É um botão com uma seta para cima, à direita da linha que fala de um CSV.'],
          done: ['Se abre el importador: eliges el archivo y la app muestra cómo entendió tus columnas.', 'The importer opens: you choose the file and the app shows how it read your columns.', 'O importador abre: você escolhe o arquivo e o app mostra como entendeu suas colunas.'],
        },
        {
          img: 'configurar-inventario-03-mapeo',
          alt: ['La pregunta sobre números como 2.480 con dos respuestas.', 'The question about numbers like 2.480 with two answers.', 'A pergunta sobre números como 2.480 com duas respostas.'],
          ask: ['Dile a la app que 2.480 en tu archivo significa dos mil cuatrocientos ochenta.', 'Tell the app that 2.480 in your file means two thousand four hundred and eighty.', 'Diga ao app que 2.480 no seu arquivo significa dois mil quatrocentos e oitenta.'],
          at: at([4.2, 65.0, 4.3, 3.5], [4.2, 65.0, 4.3, 3.5]),
          hint: ['Es la opción sin punto, la primera de las dos.', 'It is the option without a dot, the first of the two.', 'É a opção sem ponto, a primeira das duas.'],
          done: ['Sin esta respuesta no se puede importar: la diferencia entre las dos lecturas es de mil veces.', 'Without this answer you cannot import: the difference between the two readings is a thousand times.', 'Sem esta resposta não dá para importar: a diferença entre as duas leituras é de mil vezes.'],
        },
        {
          img: 'configurar-inventario-03-mapeo',
          alt: ['La casilla No sobrescribir lo que corregí a mano, debajo de la vista previa.', 'The Do not overwrite what I corrected by hand tick box, under the preview.', 'A caixa Não sobrescrever o que corrigi à mão, abaixo da prévia.'],
          ask: ['Protege los datos que ya escribiste a mano.', 'Protect the data you already typed by hand.', 'Proteja os dados que você já digitou à mão.'],
          at: at([3.0, 89.2, 50.0, 3.8], [3.0, 89.2, 44.9, 3.8]),
          hint: ['Es una casilla de verificación con una explicación pequeña debajo.', 'It is a tick box with a small explanation below.', 'É uma caixa de seleção com uma pequena explicação embaixo.'],
          done: ['Con la casilla marcada, tus días de entrega, costo y compra mínima escritos a mano se quedan como están. El stock siempre se actualiza.', 'With the box ticked, your hand-typed delivery days, cost and minimum order stay as they are. Stock is always updated.', 'Com a caixa marcada, seus dias de entrega, custo e compra mínima digitados à mão ficam como estão. O estoque sempre é atualizado.'],
        },
        {
          img: 'configurar-inventario-03-mapeo',
          alt: ['El botón Importar con el número de filas listas.', 'The Import button with the number of rows ready.', 'O botão Importar com o número de linhas prontas.'],
          ask: ['Escribe las existencias en tu inventario.', 'Write the stock into your inventory.', 'Grave o estoque no seu inventário.'],
          at: at([3.0, 94.4, 9.2, 3.8], [3.0, 94.4, 8.2, 3.8]),
          hint: ['Es el botón al final de la pantalla, con un número entre paréntesis.', 'It is the button at the end of the screen, with a number in brackets.', 'É o botão no fim da tela, com um número entre parênteses.'],
          done: ['El número entre paréntesis es cuántas filas están listas. Solo se agrega y actualiza: un producto que no viene en el archivo se queda como estaba.', 'The number in brackets is how many rows are ready. It only adds and updates: a product that is not in the file stays as it was.', 'O número entre parênteses é quantas linhas estão prontas. Só adiciona e atualiza: um produto que não vem no arquivo fica como estava.'],
        },
      ],
      outcome: [
        'El stock quedó cargado con los miles bien leídos y tus datos a mano intactos.',
        'The stock is loaded with the thousands read correctly and your hand-typed data intact.',
        'O estoque ficou carregado com os milhares bem lidos e seus dados à mão intactos.',
      ],
    },
    {
      t: 'guide',
      title: ['Contar una bodega', 'Count a warehouse', 'Contar um depósito'],
      goal: [
        'Vas a contar una bodega con el celular y aplicar solo las diferencias que entiendes.',
        'You are going to count a warehouse with your phone and apply only the differences you understand.',
        'Você vai contar um depósito com o celular e aplicar só as diferenças que entende.',
      ],
      steps: [
        {
          img: 'conteo-fisico-01-inicio',
          alt: ['La pantalla Conteo físico con el formulario para empezar un conteo.', 'The Stock count screen with the form to start a count.', 'A tela Contagem física com o formulário para iniciar uma contagem.'],
          ask: ['Empieza a contar la bodega elegida.', 'Start counting the chosen warehouse.', 'Comece a contar o depósito escolhido.'],
          at: at([35.5, 35.3, 44.3, 4.8], [35.5, 35.3, 44.3, 4.8]),
          hint: ['Es el botón verde ancho debajo de los dos campos.', 'It is the wide green button under the two fields.', 'É o botão verde largo embaixo dos dois campos.'],
          done: ['Empieza el conteo. Escaneas o escribes cada código y la cantidad, y al terminar pasas a la revisión.', 'The count starts. You scan or type each code and the quantity, and when you finish you go to the review.', 'A contagem começa. Você escaneia ou digita cada código e a quantidade, e ao terminar passa à revisão.'],
        },
        {
          img: 'conteo-fisico-03-revision',
          alt: ['La revisión del conteo con una casilla marcada por cada producto con diferencia.', 'The count review with a ticked box for each product with a difference.', 'A revisão da contagem com uma caixa marcada para cada produto com diferença.'],
          ask: ['Deja fuera una diferencia que no te cuadra.', 'Leave out a difference that does not add up for you.', 'Deixe de fora uma diferença que não bate para você.'],
          at: at([31.8, 32.8, 2.2, 2.8], [31.8, 32.8, 2.2, 2.8]),
          hint: ['Es la casilla azul a la izquierda del nombre del producto.', 'It is the blue box to the left of the product name.', 'É a caixa azul à esquerda do nome do produto.'],
          done: ['Desmarcada, esa línea no se aplicará. Pero cuidado: lo que no apliques ya no podrá aplicarse después con este conteo.', 'Unticked, that line will not be applied. But beware: what you do not apply can no longer be applied later with this count.', 'Desmarcada, essa linha não será aplicada. Mas atenção: o que você não aplicar já não poderá ser aplicado depois com esta contagem.'],
        },
        {
          img: 'conteo-fisico-03-revision',
          alt: ['Los botones para aplicar todas las diferencias o solo las seleccionadas.', 'The buttons to apply all differences or only the selected ones.', 'Os botões para aplicar todas as diferenças ou só as selecionadas.'],
          ask: ['Aplica solo lo que dejaste marcado.', 'Apply only what you left ticked.', 'Aplique só o que você deixou marcado.'],
          at: at([58.3, 39.9, 25.7, 4.3], [57.9, 39.9, 26.1, 4.3]),
          hint: ['Es el botón blanco, el de la derecha, que menciona las seleccionadas.', 'It is the white button, the one on the right, that mentions the selected ones.', 'É o botão branco, o da direita, que menciona as selecionadas.'],
          done: ['Se escribe la diferencia sobre el stock de ese momento, nunca por debajo de cero. Los productos que nadie contó no se tocan.', 'The difference is written over the stock of that moment, never below zero. Products nobody counted are left alone.', 'Escreve-se a diferença sobre o estoque daquele momento, nunca abaixo de zero. Os produtos que ninguém contou ficam intactos.'],
        },
      ],
      outcome: [
        'El conteo quedó aplicado una sola vez y el stock refleja lo que contaste, sin perder lo recibido mientras contabas.',
        'The count was applied once and the stock reflects what you counted, without losing what was received while you counted.',
        'A contagem foi aplicada uma só vez e o estoque reflete o que você contou, sem perder o recebido enquanto contava.',
      ],
    },
    { t: 'sim', sim: 'stockLedger' },
    {
      t: 'order',
      title: ['Importar un archivo de existencias', 'Importing a stock file', 'Importar um arquivo de estoque'],
      prompt: ['Pon los pasos en el orden en que los haces.', 'Put the steps in the order you do them.', 'Coloque os passos na ordem em que você os faz.'],
      items: [
        ['Elige el archivo de tu sistema', 'Choose the file from your system', 'Escolha o arquivo do seu sistema'],
        ['Revisa cómo se entendieron tus columnas', 'Check how your columns were read', 'Confira como suas colunas foram entendidas'],
        ['Responde qué significa el punto en los números', 'Answer what the dot means in the numbers', 'Responda o que significa o ponto nos números'],
        ['Decide si marcas no sobrescribir lo corregido a mano', 'Decide whether to tick do not overwrite hand-fixed data', 'Decida se marca não sobrescrever o corrigido à mão'],
        ['Mira las filas listas y las que tienen problemas', 'Look at the rows ready and the ones with problems', 'Veja as linhas prontas e as que têm problemas'],
        ['Pulsa Importar', 'Press Import', 'Clique em Importar'],
      ],
      why: [
        'Importar escribe en tu inventario, así que todo lo que puede estar mal se revisa antes: columnas, el significado del punto y las filas con problemas.',
        'Importing writes into your inventory, so everything that can go wrong is checked first: columns, the meaning of the dot and the rows with problems.',
        'Importar grava no seu inventário, então tudo o que pode dar errado se confere antes: colunas, o significado do ponto e as linhas com problemas.',
      ],
    },
    {
      t: 'match',
      title: ['Palabras del stock', 'Stock words', 'Palavras do estoque'],
      prompt: ['Une cada término con lo que significa.', 'Match each term with what it means.', 'Una cada termo com o que significa.'],
      pairs: [
        [['Cero', 'Zero', 'Zero'], ['Lo conté y no hay: si se vende, se pide de urgencia', 'I counted it and there is none: if it sells, it is ordered urgently', 'Eu contei e não há: se vende, é pedido com urgência']],
        [['Sin registro', 'No record', 'Sem registro'], ['Nadie me ha dicho cuánto hay', 'Nobody has told me how much there is', 'Ninguém me disse quanto há']],
        [['Compra mínima (MOQ)', 'Minimum order (MOQ)', 'Compra mínima (MOQ)'], ['Un piso: nunca se sugiere menos', 'A floor: never suggest less', 'Um piso: nunca se sugere menos']],
        [['En camino', 'On the way', 'A caminho'], ['Líneas de una orden abierta menos lo ya recibido', 'Lines of an open order minus what was already received', 'Linhas de uma ordem aberta menos o já recebido']],
        [['Freno de seguridad', 'Safety brake', 'Freio de segurança'], ['Detiene una sincronización sin cambiar nada', 'Stops a sync without changing anything', 'Para uma sincronização sem mudar nada']],
      ],
      why: [
        'Estas cinco ideas explican casi toda sorpresa en Inventario: qué es cero y qué es vacío, qué se descuenta y cuándo se frena una carga.',
        'These five ideas explain almost every surprise in Inventory: what is zero and what is empty, what is subtracted and when a load is stopped.',
        'Estas cinco ideias explicam quase toda surpresa em Estoque: o que é zero e o que é vazio, o que se desconta e quando uma carga é parada.',
      ],
    },
    {
      t: 'sort',
      title: ['Cuándo cambia el stock', 'When stock changes', 'Quando o estoque muda'],
      prompt: ['Pon cada acción donde corresponde.', 'Put each action where it belongs.', 'Coloque cada ação onde corresponde.'],
      buckets: [
        ['Cambia el stock de inmediato', 'Changes stock at once', 'Muda o estoque na hora'],
        ['Cambia solo después de aplicar o confirmar', 'Changes only after you apply or confirm', 'Muda só depois de aplicar ou confirmar'],
        ['No cambia el stock', 'Does not change stock', 'Não muda o estoque'],
      ],
      items: [
        { text: ['Registrar una salida por vencimiento', 'Logging a stock-out for expiry', 'Registrar uma saída por vencimento'], bucket: 0, why: ['El stock baja de inmediato y se guarda el motivo.', 'Stock drops at once and the reason is recorded.', 'O estoque baixa na hora e o motivo é guardado.'] },
        { text: ['Guardar cambios en Actualizar stock', 'Saving changes in Update stock', 'Salvar alterações em Atualizar estoque'], bucket: 0, why: ['Los valores guardados reemplazan a los anteriores.', 'The saved values replace the earlier ones.', 'Os valores salvos substituem os anteriores.'] },
        { text: ['Terminar un conteo físico', 'Finishing a stock count', 'Terminar uma contagem física'], bucket: 1, why: ['Nada cambia hasta que apliques las diferencias.', 'Nothing changes until you apply the differences.', 'Nada muda até você aplicar as diferenças.'] },
        { text: ['El primer archivo de una carpeta SFTP', 'The first file of an SFTP folder', 'O primeiro arquivo de uma pasta SFTP'], bucket: 1, why: ['Espera a que confirmes qué columna es cada dato.', 'It waits for you to confirm which column is each piece of data.', 'Espera você confirmar qual coluna é cada dado.'] },
        { text: ['Mirar la vista previa (sin escribir)', 'Looking at the preview (without writing)', 'Olhar a prévia (sem gravar)'], bucket: 2, why: ['La vista previa muestra, pero no escribe nada.', 'The preview shows but writes nothing.', 'A prévia mostra, mas não grava nada.'] },
        { text: ['Importar un archivo que no trae un producto existente', 'Importing a file that lacks an existing product', 'Importar um arquivo que não traz um produto existente'], bucket: 2, why: ['Ese producto se queda como estaba: el importador solo agrega y actualiza.', 'That product stays as it was: the importer only adds and updates.', 'Esse produto fica como estava: o importador só adiciona e atualiza.'] },
      ],
    },
  ],
}
