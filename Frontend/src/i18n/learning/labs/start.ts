import type { RawLab, RawLabs, Rect, Spot, Tri } from '../labs'

const at = (es: Rect, en: Rect): Spot => ({ es, en })
const ch = (q: Tri, options: Tri[], why: Tri): RawLab => ({ t: 'check', question: { q, options, why } })

export const labs: RawLabs = {
  intro: [
    {
      t: 'tour',
      title: ['Tu punto de partida: Mis ventas', 'Your starting point: My sales', 'Seu ponto de partida: Minhas vendas (Mis ventas)'],
      img: 'mis-ventas-01-subir',
      alt: [
        'La pantalla Mis ventas con los tres pasos arriba y la zona para soltar el archivo.',
        'The My sales screen with the three steps on top and the area to drop the file.',
        'A tela Minhas vendas (Mis ventas) com os três passos no alto e a área para soltar o arquivo.',
      ],
      points: [
        {
          at: at([40.4, 18.4, 34.2, 7.3], [40.8, 18.4, 33.3, 7.3]),
          label: ['Los tres pasos', 'The three steps', 'Os três passos'],
          text: [
            'Siempre vas por el mismo camino: **Sube tus ventas**, **Confirma columnas** y **El sistema aprende**. El número que está resaltado te dice dónde estás.',
            'You always follow the same path: **Upload your sales**, **Confirm columns** and **The system learns**. The highlighted number tells you where you are.',
            'Você segue sempre o mesmo caminho: **Envie suas vendas** (**Sube tus ventas**), **Confirme as colunas** (**Confirma columnas**) e **O sistema aprende** (**El sistema aprende**). O número destacado mostra onde você está.',
          ],
        },
        {
          at: at([39.8, 40.5, 35.8, 4.7], [39.8, 40.5, 35.8, 6.7]),
          label: ['Tres formas de empezar', 'Three ways to start', 'Três formas de começar'],
          text: [
            'Puedes **Subir archivo nuevo**, **Usar un archivo ya subido** o **Repetir una carga anterior**. La primera vez usas la primera.',
            'You can **Upload a new file**, **Use a file you already uploaded** or **Repeat a previous upload**. The first time you use the first one.',
            'Você pode **Enviar arquivo novo** (**Subir archivo nuevo**), **Usar um arquivo já enviado** (**Usar un archivo ya subido**) ou **Repetir um envio anterior** (**Repetir una carga anterior**). Na primeira vez, use o primeiro.',
          ],
        },
        {
          at: at([39.8, 46.7, 35.8, 22.7], [39.8, 48.9, 35.8, 22.5]),
          label: ['La zona de carga', 'The drop area', 'A área de envio'],
          text: [
            'Arrastra tu archivo aquí o haz clic para elegirlo. Acepta CSV y Excel (.xlsx y .xls).',
            'Drag your file here or click to choose it. It accepts CSV and Excel (.xlsx and .xls).',
            'Arraste seu arquivo para cá ou clique para escolhê-lo. Aceita CSV e Excel (.xlsx e .xls).',
          ],
        },
        {
          at: at([39.8, 78.7, 26.2, 3.0], [39.8, 80.9, 24.0, 3.0]),
          label: ['Opciones en una línea', 'Options in one line', 'Opções em uma linha'],
          text: [
            'Esta línea resume tus **Opciones**: plazo, detalle, país y velocidad. Si haces clic se abren y las puedes cambiar antes de subir.',
            'This line sums up your **Options**: period, detail, country and speed. Click it to open them and change them before you upload.',
            'Esta linha resume suas **Opções**: prazo, detalhe, país e velocidade. Clique para abri-las e mudá-las antes de enviar.',
          ],
        },
        {
          at: at([48.8, 89.6, 17.8, 5.2], [50.5, 91.7, 14.3, 5.1]),
          label: ['Datos de ejemplo', 'Sample data', 'Dados de exemplo'],
          text: [
            'Si aún no tienes tu archivo, **Probar con datos de ejemplo** carga ventas ficticias y te lleva directo al semáforo. Gasta uno de tus entrenamientos del día.',
            'If you do not have your file yet, **Try with sample data** loads fictional sales and takes you straight to the traffic light. It uses one of your trainings for the day.',
            'Se você ainda não tem seu arquivo, **Testar com dados de exemplo** (**Probar con datos de ejemplo**) carrega vendas fictícias e leva você direto ao semáforo. Gasta um dos seus treinamentos do dia.',
          ],
        },
      ],
    },
  ],
  sections: [
    // 0 Preparar el archivo
    [
      {
        t: 'shot',
        img: 'mis-ventas-01-subir',
        alt: [
          'Mis ventas con la guía "Qué archivo subir: ventas históricas" cerrada debajo de la zona de carga.',
          'My sales with the "What to upload: sales history" guide closed below the drop area.',
          'Minhas vendas (Mis ventas) com o guia "Qué archivo subir: ventas históricas" fechado abaixo da área de envio.',
        ],
        caption: [
          'Debajo de la zona de carga está la guía **Qué archivo subir: ventas históricas**. Ábrela antes de exportar: lista las columnas obligatorias y las opcionales.',
          'Below the drop area is the guide **What to upload: sales history**. Open it before you export: it lists the required and the optional columns.',
          'Abaixo da área de envio está o guia **Qué archivo subir: ventas históricas**. Abra-o antes de exportar: ele lista as colunas obrigatórias e as opcionais.',
        ],
      },
      ch(
        ['Tu sistema exporta fecha, producto, cantidad vendida y precio. ¿Qué columnas necesita la app como mínimo?', 'Your system exports date, product, quantity sold and price. Which columns does the app need at a minimum?', 'Seu sistema exporta data, produto, quantidade vendida e preço. De quais colunas o app precisa no mínimo?'],
        [
          ['Fecha, producto y cantidad vendida en unidades', 'Date, product and quantity sold in units', 'Data, produto e quantidade vendida em unidades'],
          ['Fecha, producto y precio', 'Date, product and price', 'Data, produto e preço'],
          ['Producto, cantidad y costo', 'Product, quantity and cost', 'Produto, quantidade e custo'],
        ],
        ['Con esas tres el pronóstico ya se puede entrenar. El precio y el costo sirven para ver dinero, pero no son obligatorios.', 'Those three are enough to train a forecast. Price and cost help you see money, but they are not required.', 'Com essas três já dá para treinar a previsão. Preço e custo servem para ver dinheiro, mas não são obrigatórios.'],
      ),
    ],
    // 1 Fechas y códigos
    [
      {
        t: 'tour',
        title: ['El paso Confirma columnas', 'The Confirm columns step', 'A etapa Confirmar colunas'],
        img: 'mis-ventas-03-columnas',
        alt: [
          'El paso 2 con una tabla de las primeras filas y una pregunta sobre la columna del producto.',
          'Step 2 with a table of the first rows and a question about the product column.',
          'A etapa 2 com uma tabela das primeiras linhas e uma pergunta sobre a coluna do produto.',
        ],
        points: [
          {
            at: at([39.8, 29.6, 34.0, 2.8], [39.8, 29.2, 34.7, 2.8]),
            label: ['Lo que se revisó', 'What was checked', 'O que foi verificado'],
            text: [
              'La app te dice cuántas cosas revisó (**Revisamos 4 de 6 cosas**) y nombra cada una: la tabla, los productos, las fechas, la cantidad, los números y el historial.',
              'The app tells you how many things it checked (**We checked 4 of 6 things**) and names each one: the table, the products, the dates, the quantity, the numbers and the history.',
              'O app diz quantas coisas verificou (**Revisamos 4 de 6 cosas**) e nomeia cada uma: a tabela, os produtos, as datas, a quantidade, os números e o histórico.',
            ],
          },
          {
            at: at([39.8, 36.8, 35.8, 37.6], [39.8, 36.3, 35.8, 37.6]),
            label: ['Cómo leyó tus filas', 'How it read your rows', 'Como leu suas linhas'],
            text: [
              'Aquí ves las primeras filas como las lee el sistema. Debajo de cada fecha está la fecha escrita con el mes en letras: así notas al instante si 05/01 se leyó como 5 de enero o como 1 de mayo.',
              'Here you see the first rows as the system reads them. Under each date is the date written with the month in words: that way you spot at once whether 05/01 was read as January 5 or as May 1.',
              'Aqui você vê as primeiras linhas como o sistema as lê. Embaixo de cada data está a data escrita com o mês por extenso: assim você percebe na hora se 05/01 foi lido como 5 de janeiro ou 1º de maio.',
            ],
          },
          {
            at: at([39.8, 75.7, 30.0, 2.7], [39.8, 75.3, 30.5, 2.7]),
            label: ['Un aviso naranja', 'An orange notice', 'Um aviso laranja'],
            text: [
              'El triángulo naranja marca lo que la app quiere que mires. Aquí dice que la columna "Clave" es el producto y pide revisarlo. Las líneas con tilde verde ya están claras.',
              'The orange triangle marks what the app wants you to look at. Here it says the "Clave" column is the product and asks you to check it. The lines with a green tick are already clear.',
              'O triângulo laranja marca o que o app quer que você olhe. Aqui diz que a coluna "Clave" é o produto e pede que você confira. As linhas com visto verde já estão claras.',
            ],
          },
          {
            at: at([39.8, 86.0, 35.8, 12.7], [39.8, 85.5, 35.8, 12.9]),
            label: ['La pregunta', 'The question', 'A pergunta'],
            text: [
              'Cuando hay dos lecturas posibles, la app pregunta. Aquí: **¿Cuál columna identifica el producto?** Elige mirando los ejemplos, no el nombre de la columna.',
              'When there are two possible readings, the app asks. Here: **Which column identifies the product?** Choose by looking at the examples, not at the column name.',
              'Quando há duas leituras possíveis, o app pergunta. Aqui: **Qual coluna identifica o produto?** (**¿Cuál columna identifica el producto?**) Escolha olhando os exemplos, não o nome da coluna.',
            ],
          },
        ],
      },
      ch(
        ['Todas las fechas de tu archivo son de la forma 03/04/2026 o 05/06/2026, ninguna pasa de 12 en el primer número. ¿Qué hace la app?', 'All dates in your file look like 03/04/2026 or 05/06/2026, and none has a first number above 12. What does the app do?', 'Todas as datas do seu arquivo são do tipo 03/04/2026 ou 05/06/2026, e nenhuma tem o primeiro número acima de 12. O que o app faz?'],
        [
          ['Te pide elegir entre día/mes/año y mes/día/año', 'It asks you to choose between day/month/year and month/day/year', 'Pede que você escolha entre dia/mês/ano e mês/dia/ano'],
          ['Elige día/mes/año sin preguntar', 'It picks day/month/year without asking', 'Escolhe dia/mês/ano sem perguntar'],
          ['Rechaza el archivo con un error', 'It rejects the file with an error', 'Rejeita o arquivo com um erro'],
        ],
        ['Cuando ningún día pasa de 12, las dos lecturas son posibles y solo tú sabes cuál es. Elegir mal no da error: mueve las ventas de mes y el pronóstico sale torcido.', 'When no day goes above 12 both readings are possible and only you know which is right. A wrong choice gives no error: it moves sales to another month and the forecast comes out skewed.', 'Quando nenhum dia passa de 12, as duas leituras são possíveis e só você sabe qual é a certa. Errar não dá erro: move as vendas de mês e a previsão sai torta.'],
      ),
    ],
    // 2 Tres clases
    [
      ch(
        ['Subes un archivo que no tiene ninguna columna de fecha. ¿Qué ves?', 'You upload a file that has no date column at all. What do you see?', 'Você envia um arquivo que não tem nenhuma coluna de data. O que aparece?'],
        [
          ['Un mensaje de que no puede generar un pronóstico, con el motivo, y no hay botón para seguir de todos modos', 'A message that it cannot build a forecast, with the reason, and no button to go on anyway', 'Uma mensagem de que não é possível gerar previsão, com o motivo, e sem botão para seguir mesmo assim'],
          ['Una pregunta con la opción recomendada marcada', 'A question with the recommended option marked', 'Uma pergunta com a opção recomendada marcada'],
          ['Solo un aviso y puedes entrenar igual', 'Only a notice and you can train anyway', 'Apenas um aviso e você pode treinar mesmo assim'],
        ],
        ['Sin fecha no hay historia en el tiempo: es un problema sin arreglo. Las preguntas son para cosas que tú puedes decidir y los avisos para cosas que no impiden entrenar.', 'Without a date there is no history over time: it is a problem with no fix. Questions are for things you can decide and notices are for things that do not stop training.', 'Sem data não há histórico no tempo: é um problema sem conserto. As perguntas são para coisas que você pode decidir e os avisos para coisas que não impedem o treino.'],
      ),
    ],
    // 3 Devoluciones, filas repetidas y tiendas
    [
      {
        t: 'tour',
        title: ['Elegir las columnas a mano', 'Choosing the columns by hand', 'Escolher as colunas à mão'],
        img: 'mis-ventas-04-columnas-avanzado',
        alt: [
          'La lista avanzada de columnas con las tres obligatorias y, debajo, Tienda, Región e Inventario.',
          'The advanced column list with the three required ones and, below, Store, Region and Inventory.',
          'A lista avançada de colunas com as três obrigatórias e, abaixo, Loja, Região e Estoque.',
        ],
        points: [
          {
            at: at([39.8, 42.7, 12.9, 2.0], [39.8, 42.7, 11.7, 2.0]),
            label: ['El interruptor', 'The switch', 'O interruptor'],
            text: [
              'Este enlace muestra u oculta la lista completa. Pasa de **Ver todas las columnas (avanzado)** a **Ocultar las columnas (avanzado)**.',
              'This link shows or hides the full list. It switches between showing all the columns (advanced) and **Hide the columns (advanced)**.',
              'Este link mostra ou oculta a lista completa. Alterna entre ver todas as colunas (avançado) e **Ocultar as colunas (avançado)** (**Ocultar las columnas (avanzado)**).',
            ],
          },
          {
            at: at([39.8, 50.7, 35.8, 19.3], [39.8, 50.7, 35.8, 19.3]),
            label: ['Las tres obligatorias', 'The three required ones', 'As três obrigatórias'],
            text: [
              'Código del producto, Fecha y Cantidad vendida llevan una estrella roja. Mientras estén en **Selecciona una columna**, la app no puede seguir.',
              'Product code, Date and Quantity sold carry a red star. While they say **Select a column**, the app cannot go on.',
              'Código do produto, Data e Quantidade vendida têm uma estrela vermelha. Enquanto estiverem em **Selecione uma coluna** (**Selecciona una columna**), o app não pode continuar.',
            ],
          },
          {
            at: at([39.8, 73.3, 35.8, 5.3], [39.8, 73.3, 35.8, 5.3]),
            label: ['Tienda', 'Store', 'Loja'],
            text: [
              'Si vendes en varias sucursales, aquí eliges la columna que las nombra. Si no, se queda en **No está en mi archivo** y la app lo toma como una sola tienda.',
              'If you sell in several branches, here you choose the column that names them. If not, it stays on **Not in my file** and the app treats it as a single store.',
              'Se você vende em várias filiais, aqui escolhe a coluna que as nomeia. Se não, fica em **Não está no meu arquivo** (**No está en mi archivo**) e o app considera uma loja só.',
            ],
          },
        ],
      },
      ch(
        ['Un producto vendió 12 el lunes y se devolvieron 2 ese mismo día. Eliges restar las devoluciones. ¿Cuánto cuenta el lunes?', 'A product sold 12 on Monday and 2 were returned that same day. You choose to subtract returns. How much counts for Monday?', 'Um produto vendeu 12 na segunda e 2 foram devolvidos no mesmo dia. Você escolhe subtrair as devoluções. Quanto conta a segunda?'],
        [
          ['10', '10', '10'],
          ['12', '12', '12'],
          ['14', '14', '14'],
        ],
        ['Restar deja la demanda neta: 12 menos 2 son 10. Leer la devolución como 0 o eliminarla dejaría 12, por encima de lo que de verdad se consumió.', 'Subtracting leaves the net demand: 12 minus 2 is 10. Reading the return as 0 or removing it would leave 12, above what was really consumed.', 'Subtrair deixa a demanda líquida: 12 menos 2 dá 10. Ler a devolução como 0 ou eliminá-la deixaria 12, acima do que realmente foi consumido.'],
      ),
    ],
    // 4 Detalle
    [
      ch(
        ['Tus fechas distintas están separadas por 7 días y en **Resumir tus ventas por** dejas **Auto (recomendado)**. ¿Qué detalle propio tiene tu archivo?', 'Your distinct dates are 7 days apart and under **Sum up your sales by** you leave **Auto (recommended)**. What detail does your file have by itself?', 'Suas datas distintas estão separadas por 7 dias e em **Resumir suas vendas por** (**Resumir tus ventas por**) você deixa **Auto (recomendado)**. Qual é o detalhe próprio do seu arquivo?'],
        [
          ['Semanal', 'Weekly', 'Semanal'],
          ['Diario', 'Daily', 'Diário'],
          ['Mensual', 'Monthly', 'Mensal'],
        ],
        ['La app mira la distancia entre fechas: un día es diario, hasta 8 días es semanal y hasta 35 días es mensual. Un archivo semanal no puede convertirse en diario.', 'The app looks at the distance between dates: one day is daily, up to 8 days is weekly and up to 35 days is monthly. A weekly file cannot become daily.', 'O app olha a distância entre as datas: um dia é diário, até 8 dias é semanal e até 35 dias é mensal. Um arquivo semanal não vira diário.'],
      ),
    ],
    // 5 Plazo, país y velocidad
    [
      {
        t: 'tour',
        title: ['Las Opciones abiertas', 'The Options opened', 'As Opções abertas'],
        img: 'mis-ventas-02-opciones',
        alt: [
          'El panel de Opciones con el plazo, el detalle, la velocidad y el país.',
          'The Options panel with the period, the detail, the speed and the country.',
          'O painel de Opções com o prazo, o detalhe, a velocidade e o país.',
        ],
        points: [
          {
            at: at([39.8, 22.1, 19.3, 4.0], [39.8, 22.1, 17.7, 4.0]),
            label: ['El plazo', 'The period', 'O prazo'],
            text: [
              '**4 semanas**, **8 semanas** o **6 meses**. También puedes escribir **Otro plazo**. Hasta dónde llega de verdad depende del detalle que se entrene.',
              '**4 weeks**, **8 weeks** or **6 months**. You can also type **Another period**. How far it really reaches depends on the detail that gets trained.',
              '**4 semanas**, **8 semanas** ou **6 meses**. Você também pode digitar **Outro prazo** (**Otro plazo**). Até onde realmente chega depende do detalhe que for treinado.',
            ],
          },
          {
            at: at([39.8, 36.4, 35.8, 5.5], [39.8, 36.4, 35.8, 4.0]),
            label: ['La app lo alarga', 'The app extends it', 'O app o amplia'],
            text: [
              'El texto en naranja avisa que ampliará el horizonte porque un proveedor tarda en entregar. Nunca lo acorta si elegiste un plazo mayor.',
              'The orange text says it will extend the horizon because a supplier takes time to deliver. It never shortens it if you chose a longer period.',
              'O texto laranja avisa que vai ampliar o horizonte porque um fornecedor demora a entregar. Nunca o encurta se você escolheu um prazo maior.',
            ],
          },
          {
            at: at([39.8, 55.1, 19.8, 4.0], [39.8, 53.3, 18.6, 4.0]),
            label: ['La velocidad', 'The speed', 'A velocidade'],
            text: [
              '**Rápido**, **Equilibrado** o **Más preciso**: cuántos modelos compiten por cada producto. Con **Equilibrado** son 5 y gana el que mejor acierta.',
              '**Fast**, **Balanced** or **More accurate**: how many models compete for each product. With **Balanced** there are 5 and the most accurate wins.',
              '**Rápido**, **Equilibrado** ou **Mais preciso** (**Más preciso**): quantos modelos competem por cada produto. Com **Equilibrado** são 5 e ganha o que mais acerta.',
            ],
          },
          {
            at: at([39.8, 66.3, 15.3, 4.4], [39.8, 64.4, 15.3, 4.3]),
            label: ['El país', 'The country', 'O país'],
            text: [
              'Sirve para los feriados, que son de los días que más mueven las ventas. Cada país tiene los suyos.',
              'It is used for public holidays, which are among the days that move sales the most. Every country has its own.',
              'Serve para os feriados, que estão entre os dias que mais movimentam as vendas. Cada país tem os seus.',
            ],
          },
        ],
      },
      ch(
        ['Tienes 9 meses de historial. Como guía, ¿hasta dónde conviene planificar?', 'You have 9 months of history. As a guide, how far ahead should you plan?', 'Você tem 9 meses de histórico. Como guia, até onde convém planejar?'],
        [
          ['Hasta un tercio del historial: unos 3 meses', 'Up to a third of the history: about 3 months', 'Até um terço do histórico: uns 3 meses'],
          ['Hasta el doble del historial: 18 meses', 'Up to twice the history: 18 months', 'Até o dobro do histórico: 18 meses'],
          ['Cualquier plazo, el modelo se ajusta', 'Any period, the model adjusts', 'Qualquer prazo, o modelo se ajusta'],
        ],
        ['Más lejos que eso las cifras parecen exactas y no lo son. La pantalla lo dice con una guía: planificar hasta un tercio del historial.', 'Further out than that the numbers look precise and are not. The screen says so with a guide: plan up to a third of the history.', 'Mais longe que isso os números parecem exatos e não são. A tela diz isso com um guia: planejar até um terço do histórico.'],
      ),
    ],
    // 6 Mientras entrena
    [
      ch(
        ['Pulsaste para entrenar y tienes otra tarea urgente. ¿Qué haces?', 'You started the training and you have another urgent task. What do you do?', 'Você iniciou o treinamento e tem outra tarefa urgente. O que faz?'],
        [
          ['Sigues en otras pantallas: el entrenamiento corre en el servidor y arriba ves el porcentaje', 'You go to other screens: training runs on the server and you see the percentage on top', 'Segue em outras telas: o treinamento roda no servidor e no alto você vê a porcentagem'],
          ['Te quedas mirando, porque si sales se cancela', 'You stay and watch, because leaving cancels it', 'Fica olhando, porque se sair ele é cancelado'],
          ['Subes el archivo otra vez para no perder tiempo', 'You upload the file again to save time', 'Envia o arquivo de novo para ganhar tempo'],
        ],
        ['El entrenamiento no depende de tu pantalla. Si vuelves a **Mis ventas** mientras sigue, ves el avance real. Subir otra vez solo gastaría otro entrenamiento del día.', 'Training does not depend on your screen. If you go back to **My sales** while it runs, you see the real progress. Uploading again would only use another training of the day.', 'O treinamento não depende da sua tela. Se você voltar a **Minhas vendas** (**Mis ventas**) enquanto ele roda, vê o avanço real. Enviar de novo só gastaria outro treinamento do dia.'],
      ),
    ],
    // 7 Mantener al día
    [
      {
        t: 'tour',
        title: ['El Historial de actualizaciones', 'The Update history', 'O Histórico de atualizações'],
        img: 'historial-01-lista',
        alt: [
          'La lista del Historial con filtros arriba y una fila por actualización.',
          'The History list with filters on top and one row per update.',
          'A lista do Histórico com filtros no alto e uma linha por atualização.',
        ],
        points: [
          {
            at: at([56.4, 20.3, 11.9, 3.9], [55.2, 20.3, 12.0, 3.9]),
            label: ['Activas', 'Active', 'Ativas'],
            text: [
              'Por defecto ves las activas, que son las que cuentan para el tope de pronósticos guardados. Cambia este filtro para ver las archivadas.',
              'By default you see the active ones, which count toward the saved forecasts ceiling. Change this filter to see the archived ones.',
              'Por padrão você vê as ativas, que contam para o limite de previsões salvas. Mude este filtro para ver as arquivadas.',
            ],
          },
          {
            at: at([55.0, 34.9, 26.7, 12.4], [55.0, 39.9, 26.7, 12.5]),
            label: ['Dos vistas del mismo entrenamiento', 'Two views of one training', 'Duas visões do mesmo treinamento'],
            text: [
              'Las columnas **Planifica hasta**, **Detalle** y **Productos** cuentan cada corrida. Aquí hay una diaria y otra semanal del mismo archivo: son vistas de un mismo entrenamiento.',
              'The **Plan through**, **Detail** and **Products** columns describe each run. Here there is a daily and a weekly one of the same file: they are views of one training.',
              'As colunas **Planeja até** (**Planifica hasta**), **Detalhe** (**Detalle**) e **Produtos** descrevem cada rodada. Aqui há uma diária e uma semanal do mesmo arquivo: são visões de um mesmo treinamento.',
            ],
          },
          {
            at: at([94.2, 30.9, 3.5, 15.1], [94.2, 30.9, 3.5, 19.5]),
            label: ['Renombrar y archivar', 'Rename and archive', 'Renomear e arquivar'],
            text: [
              'El lápiz renombra y la caja archiva. Archivar no borra nada y libera cupo.',
              'The pencil renames and the box archives. Archiving deletes nothing and frees a slot.',
              'O lápis renomeia e a caixa arquiva. Arquivar não apaga nada e libera vaga.',
            ],
          },
        ],
      },
      ch(
        ['Hoy es 1 de julio y tienes las ventas de junio en un archivo corto. ¿Cómo las sumas a tu historial sin perder lo anterior?', 'Today is July 1 and you have June sales in a short file. How do you add them to your history without losing the earlier data?', 'Hoje é 1º de julho e você tem as vendas de junho em um arquivo curto. Como soma ao histórico sem perder o anterior?'],
        [
          ['En Fuentes de datos, Actualizar archivo, con Agregar ventas', 'In Data sources, Update file, with Add sales', 'Em Fontes de dados, Atualizar arquivo, com Adicionar vendas'],
          ['En Fuentes de datos, Actualizar archivo, con Reemplazar todo', 'In Data sources, Update file, with Replace all', 'Em Fontes de dados, Atualizar arquivo, com Substituir tudo'],
          ['Archivas el pronóstico y subes solo junio como archivo nuevo', 'You archive the forecast and upload only June as a new file', 'Arquiva a previsão e envia só junho como arquivo novo'],
        ],
        ['Agregar ventas suma los días nuevos y no borra nada. Reemplazar todo es para un archivo corregido con todo el historial; con solo junio dejaría un mes de datos.', 'Add sales adds the new days and deletes nothing. Replace all is for a corrected file with the whole history; with only June it would leave one month of data.', 'Adicionar vendas soma os dias novos e não apaga nada. Substituir tudo é para um arquivo corrigido com todo o histórico; com só junho deixaria um mês de dados.'],
      ),
    ],
  ],
  practice: [
    {
      t: 'guide',
      title: ['Tu primer pronóstico', 'Your first forecast', 'Sua primeira previsão'],
      goal: [
        'Tienes un archivo de ventas de varias sucursales y quieres un pronóstico a 8 semanas. Recorre el camino de la primera pantalla hasta marcar la sucursal.',
        'You have a sales file from several branches and want an 8-week forecast. Walk the path from the first screen to marking the branch.',
        'Você tem um arquivo de vendas de várias filiais e quer uma previsão de 8 semanas. Percorra o caminho da primeira tela até marcar a filial.',
      ],
      steps: [
        {
          img: 'mis-ventas-01-subir',
          alt: ['La pantalla Mis ventas lista para recibir un archivo.', 'The My sales screen ready to receive a file.', 'A tela Minhas vendas (Mis ventas) pronta para receber um arquivo.'],
          ask: ['Entrega tu archivo nuevo a la app.', 'Hand your new file to the app.', 'Entregue seu arquivo novo ao app.'],
          at: at([39.8, 46.7, 35.8, 22.7], [39.8, 48.9, 35.8, 22.5]),
          hint: ['Es el recuadro grande con borde punteado.', 'It is the big box with a dashed border.', 'É a caixa grande com borda pontilhada.'],
          done: ['Aquí sueltas o eliges el CSV o Excel. Con la guía de abajo puedes revisar antes qué columnas necesita.', 'Here you drop or choose the CSV or Excel file. The guide below lets you check beforehand which columns it needs.', 'Aqui você solta ou escolhe o CSV ou Excel. Com o guia abaixo você confere antes quais colunas ele precisa.'],
        },
        {
          img: 'mis-ventas-02-opciones',
          alt: ['Las Opciones abiertas con los botones de plazo.', 'The Options opened with the period buttons.', 'As Opções abertas com os botões de prazo.'],
          ask: ['Pide que el pronóstico mire 8 semanas hacia adelante.', 'Ask for the forecast to look 8 weeks ahead.', 'Peça que a previsão olhe 8 semanas à frente.'],
          at: at([46.8, 22.3, 5.3, 3.7], [45.8, 22.3, 5.3, 3.7]),
          hint: ['Está en la fila de plazos, entre los otros dos.', 'It is in the row of periods, between the other two.', 'Está na fila de prazos, entre os outros dois.'],
          done: ['El plazo queda marcado. Recuerda que la app puede alargarlo si un proveedor tarda mucho, pero nunca lo acorta.', 'The period is set. Remember the app may extend it if a supplier is slow, but it never shortens it.', 'O prazo fica marcado. Lembre que o app pode ampliá-lo se um fornecedor demora, mas nunca o encurta.'],
        },
        {
          img: 'mis-ventas-03-columnas',
          alt: ['El paso 2 con la pregunta sobre qué columna identifica el producto.', 'Step 2 with the question about which column identifies the product.', 'A etapa 2 com a pergunta sobre qual coluna identifica o produto.'],
          ask: ['Confirma cuál columna del archivo identifica el producto.', 'Confirm which column of the file identifies the product.', 'Confirme qual coluna do arquivo identifica o produto.'],
          at: at([39.8, 86.0, 35.8, 12.7], [39.8, 85.5, 35.8, 12.9]),
          hint: ['Es el recuadro de abajo con una pregunta en negrita.', 'It is the box at the bottom with a bold question.', 'É a caixa de baixo com uma pergunta em negrito.'],
          done: ['La app propuso la columna "Clave" y tú la confirmas mirando los ejemplos A-100 y B-200.', 'The app proposed the "Clave" column and you confirm it by looking at the examples A-100 and B-200.', 'O app propôs a coluna "Clave" e você a confirma olhando os exemplos A-100 e B-200.'],
        },
        {
          img: 'mis-ventas-04-columnas-avanzado',
          alt: ['La lista avanzada de columnas con Tienda, Región e Inventario.', 'The advanced column list with Store, Region and Inventory.', 'A lista avançada de colunas com Loja, Região e Estoque.'],
          ask: ['Dile a la app qué columna nombra la sucursal.', 'Tell the app which column names the branch.', 'Diga ao app qual coluna nomeia a filial.'],
          at: at([58.1, 73.7, 17.4, 4.0], [58.1, 73.7, 17.4, 4.0]),
          hint: ['Es la lista desplegable que ahora dice que no está en tu archivo, en la fila de Tienda.', 'It is the dropdown that now says it is not in your file, in the Store row.', 'É a lista suspensa que agora diz que não está no seu arquivo, na linha de Loja.'],
          done: ['Con la sucursal marcada, dos filas del mismo día en dos tiendas no se toman como repetidas y la app suma el total por producto.', 'With the branch marked, two rows of the same day in two stores are not taken as repeated and the app adds the total per product.', 'Com a filial marcada, duas linhas do mesmo dia em duas lojas não são tomadas como repetidas e o app soma o total por produto.'],
        },
      ],
      outcome: [
        'Quedó listo: archivo, plazo y columnas. Lo que sigue es entrenar y esperar, sin necesidad de quedarte en la pantalla.',
        'Done: file, period and columns. Next is training and waiting, with no need to stay on the screen.',
        'Pronto: arquivo, prazo e colunas. Agora é treinar e esperar, sem precisar ficar na tela.',
      ],
    },
    {
      t: 'guide',
      title: ['Mantenerlo al día y cuidar el cupo', 'Keep it current and watch your slots', 'Manter em dia e cuidar da cota'],
      goal: [
        'Llegaron ventas nuevas y ya tienes demasiados pronósticos guardados. Súmalas y libera un cupo sin borrar nada.',
        'New sales arrived and you already have too many saved forecasts. Add them and free a slot without deleting anything.',
        'Chegaram vendas novas e você já tem previsões salvas demais. Some-as e libere uma vaga sem apagar nada.',
      ],
      steps: [
        {
          img: 'archivos-03-editar',
          alt: ['Fuentes de datos con un archivo abierto y cuatro pestañas.', 'Data sources with a file open and four tabs.', 'Fontes de dados com um arquivo aberto e quatro abas.'],
          ask: ['Entra a la opción para traer ventas nuevas a este archivo.', 'Go to the option to bring new sales into this file.', 'Entre na opção para trazer vendas novas a este arquivo.'],
          at: at([60.7, 28.7, 7.7, 3.3], [61.5, 28.7, 5.2, 3.3]),
          hint: ['Es la última pestaña, a la derecha de Análisis.', 'It is the last tab, to the right of Analysis.', 'É a última aba, à direita de Análise.'],
          done: ['Ahí eliges **Agregar ventas** para sumar los días nuevos sin borrar nada.', 'There you choose **Add sales** to add the new days without deleting anything.', 'Ali você escolhe **Adicionar vendas** (**Agregar ventas**) para somar os dias novos sem apagar nada.'],
        },
        {
          img: 'historial-01-lista',
          alt: ['La lista del Historial con iconos de lápiz y caja al final de cada fila.', 'The History list with pencil and box icons at the end of each row.', 'A lista do Histórico com ícones de lápis e caixa no fim de cada linha.'],
          ask: ['Elige la actualización vieja que ya no usas para archivarla.', 'Pick the old update you no longer use in order to archive it.', 'Escolha a atualização velha que você não usa mais para arquivá-la.'],
          at: at([96.0, 30.9, 1.7, 2.7], [96.0, 30.9, 1.7, 2.7]),
          hint: ['Busca el icono de caja a la derecha de la primera fila.', 'Look for the box icon on the right of the first row.', 'Procure o ícone de caixa à direita da primeira linha.'],
          done: ['La app te pedirá confirmar. Archivar no es borrar.', 'The app will ask you to confirm. Archiving is not deleting.', 'O app vai pedir confirmação. Arquivar não é apagar.'],
        },
        {
          img: 'historial-03-archivar',
          alt: ['Un diálogo que pregunta si quieres archivar esta actualización.', 'A dialog asking whether you want to archive this update.', 'Um diálogo perguntando se você quer arquivar esta atualização.'],
          ask: ['Confirma que la actualización salga de la lista activa.', 'Confirm that the update leaves the active list.', 'Confirme que a atualização saia da lista ativa.'],
          at: at([57.3, 54.3, 5.5, 4.3], [57.6, 54.3, 5.3, 4.3]),
          hint: ['Es el botón verde del diálogo.', 'It is the green button of the dialog.', 'É o botão verde do diálogo.'],
          done: ['La actualización sale de la lista activa, pero sus pronósticos y resultados quedan guardados y puedes restaurarla desde las archivadas.', 'The update leaves the active list, but its forecasts and results stay saved and you can restore it from the archived ones.', 'A atualização sai da lista ativa, mas suas previsões e resultados ficam salvos e você pode restaurá-la nas arquivadas.'],
        },
      ],
      outcome: [
        'Sumaste las ventas nuevas y liberaste cupo sin perder nada. Lo siguiente es **Actualizar con las ventas nuevas** en Pronósticos.',
        'You added the new sales and freed a slot without losing anything. Next is **Update with the new sales** in Forecasts.',
        'Você somou as vendas novas e liberou vaga sem perder nada. O próximo passo é **Atualizar com as vendas novas** (**Actualizar con las ventas nuevas**) em Previsões.',
      ],
    },
    {
      t: 'sim',
      sim: 'columns',
      intro: [
        'Aquí tienes un archivo de ventas desordenado. Asigna cuál columna es la fecha, el producto y la cantidad, y busca las filas que estarían mal.',
        'Here is a messy sales file. Assign which column is the date, the product and the quantity, and spot the rows that would be wrong.',
        'Aqui está um arquivo de vendas bagunçado. Atribua qual coluna é a data, o produto e a quantidade, e ache as linhas que estariam erradas.',
      ],
      tries: [
        ['Elige como producto una columna que cambia en cada fila, como un número de factura, y mira por qué no sirve.', 'Choose as product a column that changes on every row, like an invoice number, and see why it does not work.', 'Escolha como produto uma coluna que muda em cada linha, como um número de nota, e veja por que não serve.'],
        ['Pon el dinero como cantidad y observa qué cifras absurdas pediría la app.', 'Put the money column as quantity and see what absurd figures the app would ask for.', 'Coloque o dinheiro como quantidade e veja que números absurdos o app pediria.'],
        ['Busca las filas con cantidad no numérica o con fecha imposible y piensa qué harías con cada una.', 'Find the rows with a non-numeric quantity or an impossible date and think what you would do with each.', 'Ache as linhas com quantidade não numérica ou data impossível e pense no que faria com cada uma.'],
      ],
    },
    {
      t: 'order',
      title: ['De cero a un pronóstico', 'From zero to a forecast', 'Do zero a uma previsão'],
      prompt: ['Pon los pasos en el orden en que los haces.', 'Put the steps in the order you do them.', 'Coloque os passos na ordem em que você os faz.'],
      items: [
        ['Exporta tus ventas con fecha, producto y cantidad', 'Export your sales with date, product and quantity', 'Exporte suas vendas com data, produto e quantidade'],
        ['Arrastra el archivo a la zona de carga', 'Drag the file to the drop area', 'Arraste o arquivo para a área de envio'],
        ['Revisa las columnas que la app reconoció', 'Check the columns the app recognized', 'Confira as colunas que o app reconheceu'],
        ['Responde las preguntas que la app te hace', 'Answer the questions the app asks you', 'Responda as perguntas que o app faz'],
        ['Continúa y deja que el sistema aprenda', 'Go on and let the system learn', 'Continue e deixe o sistema aprender'],
        ['Abre Pronósticos con el resultado', 'Open Forecasts with the result', 'Abra Previsões com o resultado'],
      ],
      why: [
        'Primero el archivo, luego subirlo, confirmar columnas y decidir lo dudoso. Solo entonces tiene sentido entrenar y mirar el pronóstico.',
        'First the file, then upload, confirm columns and decide the doubtful points. Only then does it make sense to train and look at the forecast.',
        'Primeiro o arquivo, depois enviar, confirmar colunas e decidir o duvidoso. Só então faz sentido treinar e olhar a previsão.',
      ],
    },
    {
      t: 'match',
      title: ['Cada caso con su decisión', 'Each case with its decision', 'Cada caso com sua decisão'],
      prompt: ['Une cada situación con lo que conviene hacer.', 'Match each situation with what makes sense to do.', 'Una cada situação com o que convém fazer.'],
      pairs: [
        [['Devolución del mismo día como cantidad negativa', 'A return on the same day as a negative quantity', 'Devolução no mesmo dia como quantidade negativa'], ['Restarla de las ventas de ese día', 'Subtract it from that day sales', 'Subtraí-la das vendas daquele dia']],
        [['Varias filas del mismo producto y día, cada una una venta', 'Several rows of the same product and day, each one a sale', 'Várias linhas do mesmo produto e dia, cada uma uma venda'], ['Sumarlas', 'Add them up', 'Somá-las']],
        [['Vendes en varias sucursales', 'You sell in several branches', 'Você vende em várias filiais'], ['Marcar la columna Tienda', 'Mark the Store column', 'Marcar a coluna Loja']],
        [['Pides detalle diario con un archivo semanal', 'You ask for daily detail with a weekly file', 'Você pede detalhe diário com um arquivo semanal'], ['La app entrena lo que sí se puede', 'The app trains what is possible', 'O app treina o que é possível']],
        [['Llegaste al tope de pronósticos guardados', 'You reached the saved forecasts ceiling', 'Você chegou ao limite de previsões salvas'], ['Archivar uno en Historial', 'Archive one in History', 'Arquivar uma no Histórico']],
      ],
      why: [
        'Cada decisión protege la demanda real: restar y sumar la dejan fiel, la tienda evita falsas repeticiones y archivar libera cupo sin borrar.',
        'Each decision protects real demand: subtracting and adding keep it faithful, the store column avoids false repeats and archiving frees a slot without deleting.',
        'Cada decisão protege a demanda real: subtrair e somar a mantêm fiel, a loja evita falsas repetições e arquivar libera vaga sem apagar.',
      ],
    },
    {
      t: 'sort',
      title: ['Tres clases de problemas', 'Three kinds of problems', 'Três classes de problemas'],
      prompt: ['Pon cada problema en su clase.', 'Put each problem in its kind.', 'Coloque cada problema na sua classe.'],
      buckets: [
        ['Sin arreglo: hay que subir otro archivo', 'No fix: upload another file', 'Sem conserto: é preciso enviar outro arquivo'],
        ['Tú decides', 'You decide', 'Você decide'],
        ['Solo un aviso', 'Just a notice', 'Apenas um aviso'],
      ],
      items: [
        { text: ['El archivo no tiene columna de fecha', 'The file has no date column', 'O arquivo não tem coluna de data'], bucket: 0, why: ['Sin fecha no hay historia en el tiempo.', 'Without a date there is no history over time.', 'Sem data não há histórico no tempo.'] },
        { text: ['Todas las ventas son cero', 'All sales are zero', 'Todas as vendas são zero'], bucket: 0, why: ['No hay nada que aprender.', 'There is nothing to learn.', 'Não há nada a aprender.'] },
        { text: ['Hay cantidades negativas', 'There are negative quantities', 'Há quantidades negativas'], bucket: 1, why: ['Pueden ser devoluciones: tú decides si restarlas, leerlas como 0 o eliminarlas.', 'They may be returns: you decide whether to subtract them, read them as 0 or remove them.', 'Podem ser devoluções: você decide se as subtrai, lê como 0 ou elimina.'] },
        { text: ['Hay 30 días seguidos sin ninguna venta', 'There are 30 days in a row with no sales at all', 'Há 30 dias seguidos sem nenhuma venda'], bucket: 1, why: ['Solo tú sabes si no se vendió o si se perdieron los datos.', 'Only you know whether nothing was sold or the data was lost.', 'Só você sabe se não se vendeu ou se os dados se perderam.'] },
        { text: ['Un producto tiene menos de 20 períodos', 'A product has fewer than 20 periods', 'Um produto tem menos de 20 períodos'], bucket: 2, why: ['Se entrena con un pronóstico más simple, sin bloquear nada.', 'It is trained with a simpler forecast, with nothing blocked.', 'Treina com uma previsão mais simples, sem bloquear nada.'] },
        { text: ['El archivo no trae columna de inventario', 'The file has no inventory column', 'O arquivo não traz coluna de estoque'], bucket: 2, why: ['Puedes entrenar igual; solo no se distingue un día sin ventas de un día sin producto.', 'You can train anyway; you just cannot tell a day without sales from a day without stock.', 'Dá para treinar igual; só não se distingue um dia sem vendas de um dia sem produto.'] },
      ],
    },
  ],
}
