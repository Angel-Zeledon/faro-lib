/** The "Picture it" of each lesson: small diagrams drawn by
 *  components/learning/LearningDiagrams.tsx. `intro` opens the module; a number
 *  is the section it goes under. Every text is [es, en, pt]. */
import type { QuizKey } from '../learningQuiz'
import type { Tri } from './labs'

export type Tone = 'red' | 'amber' | 'green' | 'blue' | 'accent' | 'plain'
export type Diagram =
  /** Boxes joined by arrows. */
  | { t: 'flow'; steps: { title: Tri; note?: Tri; tone?: Tone }[]; caption: Tri }
  /** A bar split in stretches, left to right. */
  | { t: 'scale'; parts: { title: Tri; note: Tri; tone: Tone; w: number }[]; caption: Tri }
  /** Blocks of an arithmetic, with the sign before each one. */
  | { t: 'sum'; blocks: { op: string; title: Tri; value?: string; tone?: Tone }[]; caption: Tri }
  /** Columns side by side. */
  | { t: 'columns'; cols: { title: Tri; tone?: Tone; items: Tri[] }[]; caption: Tri }
  /** Boxes one inside another, from the smallest to the largest. */
  | { t: 'nested'; layers: { title: Tri; note: Tri }[]; caption: Tri }
  /** Stock going down and up, with the reorder point and the cushion. */
  | { t: 'saw'; labels: { stock: Tri; rop: Tri; safety: Tri; order: Tri; arrives: Tri }; caption: Tri }
  /** History, forecast and its band. */
  | { t: 'band'; labels: { past: Tri; future: Tri; band: Tri }; caption: Tri }

export const DIAGRAM_TITLE: Tri = ['En una imagen', 'Picture it', 'Em uma imagem']

export const DIAGRAMS: Record<QuizKey, { intro: Diagram } & Partial<Record<number, Diagram>>> = {
  start: {
    intro: {
      t: 'flow',
      steps: [
        { title: ['Tu archivo', 'Your file', 'Seu arquivo'], note: ['Fecha, producto y cantidad', 'Date, product and quantity', 'Data, produto e quantidade'] },
        { title: ['Revisión', 'Review', 'Revisão'], note: ['Arregla, pregunta o frena', 'Fixes, asks or stops', 'Arruma, pergunta ou para'], tone: 'amber' },
        { title: ['Entrenamiento', 'Training', 'Treinamento'], note: ['En el servidor', 'On the server', 'No servidor'], tone: 'accent' },
        { title: ['Pronóstico', 'Forecast', 'Previsão'], note: ['Uno por producto', 'One per product', 'Uma por produto'], tone: 'green' },
      ],
      caption: ['De un archivo de ventas a un pronóstico por producto. Solo los pasos del medio te piden decidir algo.', 'From a sales file to a forecast per product. Only the middle steps ask you to decide anything.', 'De um arquivo de vendas a uma previsão por produto. Só os passos do meio pedem que você decida algo.'],
    },
    2: {
      t: 'columns',
      cols: [
        { title: ['La arregla sola', 'Fixed on its own', 'Resolve sozinho'], tone: 'green', items: [['Filas de títulos y totales', 'Title and total rows', 'Linhas de títulos e totais'], ['Fechas en número de Excel', 'Excel number dates', 'Datas em número do Excel'], ['Espacios sobrantes', 'Extra spaces', 'Espaços sobrando']] },
        { title: ['La decides tú', 'You decide', 'Você decide'], tone: 'amber', items: [['Cantidades negativas', 'Negative quantities', 'Quantidades negativas'], ['Varias filas del mismo día', 'Several rows on one day', 'Várias linhas do mesmo dia'], ['Fechas muy lejanas', 'Far-off dates', 'Datas muito distantes']] },
        { title: ['No se puede seguir', 'It cannot go on', 'Não dá para seguir'], tone: 'red', items: [['Hay que corregir el archivo y volver a subirlo', 'The file has to be fixed and uploaded again', 'É preciso corrigir o arquivo e enviar de novo']] },
      ],
      caption: ['Las tres clases de problemas de un archivo.', 'The three kinds of problems in a file.', 'Os três tipos de problemas de um arquivo.'],
    },
    4: {
      t: 'columns',
      cols: [
        { title: ['Diario', 'Daily', 'Diário'], items: [['Más detalle y más ruido', 'More detail and more noise', 'Mais detalhe e mais ruído'], ['Para lo que se repone seguido', 'For what is restocked often', 'Para o que se repõe com frequência']] },
        { title: ['Semanal', 'Weekly', 'Semanal'], tone: 'accent', items: [['Más estable', 'Steadier', 'Mais estável'], ['Encaja con pedir cada semana', 'Fits ordering every week', 'Combina com pedir toda semana']] },
        { title: ['Mensual', 'Monthly', 'Mensal'], items: [['Lo más suave', 'The smoothest', 'O mais suave'], ['Para plazos largos', 'For long horizons', 'Para prazos longos']] },
      ],
      caption: ['El mismo historial visto con tres lupas.', 'The same history through three lenses.', 'O mesmo histórico com três lupas.'],
    },
  },
  today: {
    intro: {
      t: 'scale',
      parts: [
        { title: ['Pedir YA', 'Order NOW', 'Pedir JÁ'], note: ['menos de ½ entrega', 'under ½ delivery', 'menos de ½ entrega'], tone: 'red', w: 14 },
        { title: ['Pedir pronto', 'Order soon', 'Pedir em breve'], note: ['hasta el punto de reorden', 'up to the reorder point', 'até o ponto de reposição'], tone: 'amber', w: 24 },
        { title: ['OK', 'OK', 'OK'], note: ['por encima', 'above it', 'acima'], tone: 'green', w: 34 },
        { title: ['Sobra', 'Overstock', 'Excesso'], note: ['3 entregas o 2 puntos', '3 deliveries or 2 points', '3 entregas ou 2 pontos'], tone: 'blue', w: 28 },
      ],
      caption: ['Los días que te dura el stock, de menos a más. Cada corte depende de lo que tarda tu proveedor. Para que sobre hay que pasar el mayor de los dos límites.', 'The days your stock lasts, from fewer to more. Each cut depends on how long your supplier takes. To be overstock it has to pass the larger of the two limits.', 'Os dias que dura seu estoque, de menos para mais. Cada corte depende de quanto demora seu fornecedor. Para sobrar, é preciso passar o maior dos dois limites.'],
    },
    2: {
      t: 'sum',
      blocks: [
        { op: '', title: ['Venta por los días a cubrir', 'Sales over the days to cover', 'Venda pelos dias a cobrir'], value: '70' },
        { op: '+', title: ['Colchón', 'Cushion', 'Folga'], value: '30' },
        { op: '−', title: ['Stock', 'Stock', 'Estoque'], value: '40', tone: 'blue' },
        { op: '−', title: ['En camino', 'On the way', 'A caminho'], value: '25', tone: 'blue' },
        { op: '=', title: ['Pedir', 'Order', 'Pedir'], value: '35', tone: 'green' },
      ],
      caption: ['Con 10 por día y 7 días a cubrir. Si el mínimo del proveedor fuera 50, se pedirían 50.', 'With 10 a day and 7 days to cover. If the supplier’s minimum were 50, it would be 50.', 'Com 10 por dia e 7 dias a cobrir. Se o mínimo do fornecedor fosse 50, seriam 50.'],
    },
    6: {
      t: 'flow',
      steps: [
        { title: ['Aprobar', 'Approve', 'Aprovar'], note: ['cada tarjeta', 'each card', 'cada cartão'] },
        { title: ['Carrito', 'Cart', 'Carrinho'], note: ['revisa el total', 'check the total', 'confira o total'] },
        { title: ['Descargar orden', 'Download order', 'Baixar pedido'], note: ['queda guardada', 'it is saved', 'fica salvo'], tone: 'accent' },
        { title: ['Enviar', 'Send', 'Enviar'], note: ['ahora o desde Pedidos', 'now or from Orders', 'agora ou em Pedidos'], tone: 'green' },
      ],
      caption: ['Guardar la orden y enviarla son dos pasos distintos.', 'Saving the order and sending it are two different steps.', 'Salvar o pedido e enviá-lo são dois passos diferentes.'],
    },
  },
  inventory: {
    intro: {
      t: 'sum',
      blocks: [
        { op: '', title: ['Lo que tienes', 'What you have', 'O que você tem'], value: '120', tone: 'accent' },
        { op: '+', title: ['Lo que viene en camino', 'What is on the way', 'O que está a caminho'], value: '60' },
        { op: '=', title: ['Con lo que cuentas', 'What you can count on', 'Com o que você conta'], value: '180', tone: 'green' },
      ],
      caption: ['La señal mira tu posición: lo que hay más lo que llega a tiempo. La cantidad a pedir descuenta lo mismo.', 'The signal looks at your position: what you have plus what arrives in time. The quantity to order takes off the same.', 'O sinal olha a sua posição: o que há mais o que chega a tempo. A quantidade a pedir desconta o mesmo.'],
    },
    5: {
      t: 'flow',
      steps: [
        { title: ['Orden guardada', 'Order saved', 'Pedido salvo'], note: ['ya cuenta en camino', 'already on the way', 'já conta a caminho'], tone: 'amber' },
        { title: ['Llega una parte', 'Part arrives', 'Chega uma parte'], note: ['sube el stock', 'stock goes up', 'o estoque sobe'] },
        { title: ['Llega el resto', 'The rest arrives', 'Chega o resto'], note: ['nada en camino', 'nothing on the way', 'nada a caminho'], tone: 'green' },
      ],
      caption: ['Una orden vieja que nunca recibiste ni cancelaste sigue restando de las sugerencias.', 'An old order you never received or cancelled keeps taking off the suggestions.', 'Um pedido antigo que você nunca recebeu nem cancelou continua descontando das sugestões.'],
    },
  },
  warehouses: {
    intro: {
      t: 'flow',
      steps: [
        { title: ['Pronóstico total', 'Total forecast', 'Previsão total'], note: ['uno por producto', 'one per product', 'uma por produto'], tone: 'accent' },
        { title: ['Reparto', 'Split', 'Divisão'], note: ['qué parte sale de cada bodega', 'which share leaves each warehouse', 'que parte sai de cada depósito'] },
        { title: ['Cada bodega', 'Each warehouse', 'Cada depósito'], note: ['su cobertura y su señal', 'its coverage and signal', 'sua cobertura e sinal'], tone: 'green' },
      ],
      caption: ['El pronóstico es del producto completo; las bodegas se lo reparten.', 'The forecast is for the whole product; the warehouses share it.', 'A previsão é do produto inteiro; os depósitos a dividem.'],
    },
    6: {
      t: 'flow',
      steps: [
        { title: ['Enviar', 'Send', 'Enviar'], note: ['sale del origen', 'leaves the origin', 'sai da origem'], tone: 'amber' },
        { title: ['En tránsito', 'In transit', 'Em trânsito'], note: ['cuenta como en camino', 'counts as on the way', 'conta como a caminho'] },
        { title: ['Recibir', 'Receive', 'Receber'], note: ['entra al destino', 'enters the destination', 'entra no destino'], tone: 'green' },
      ],
      caption: ['Mientras viaja, la mercadería no está en ninguna de las dos bodegas.', 'While it travels, the goods are in neither warehouse.', 'Enquanto viaja, a mercadoria não está em nenhum dos dois depósitos.'],
    },
  },
  suppliers: {
    intro: {
      t: 'columns',
      cols: [
        { title: ['Escrito', 'Typed', 'Escrito'], items: [['El que tú pusiste en la ficha', 'The one you put on the record', 'O que você pôs na ficha']] },
        { title: ['Aprendido', 'Learned', 'Aprendido'], tone: 'green', items: [['De las entregas que registras', 'From the deliveries you record', 'Das entregas que você registra'], ['Desde la tercera', 'From the third one', 'A partir da terceira']] },
        { title: ['Supuesto', 'Assumed', 'Suposto'], tone: 'amber', items: [['15 días si no hay ninguno', '15 days if there is none', '15 dias se não houver nenhum'], ['Es lo primero que conviene corregir', 'The first thing worth correcting', 'É o primeiro que convém corrigir']] },
      ],
      caption: ['De dónde sale el tiempo de entrega que usa cada cálculo.', 'Where the lead time every calculation uses comes from.', 'De onde sai o prazo de entrega que cada cálculo usa.'],
    },
    4: {
      t: 'scale',
      parts: [
        { title: ['1 a 49', '1 to 49', '1 a 49'], note: ['10 cada una', '10 each', '10 cada'], tone: 'plain', w: 34 },
        { title: ['50 a 199', '50 to 199', '50 a 199'], note: ['9 cada una', '9 each', '9 cada'], tone: 'blue', w: 33 },
        { title: ['200 o más', '200 or more', '200 ou mais'], note: ['8 cada una', '8 each', '8 cada'], tone: 'green', w: 33 },
      ],
      caption: ['Una escala de precio: cada unidad cuesta menos desde cierta cantidad. Antes de aprovecharla, mira cuántos días de venta te deja guardados.', 'A price break: each unit costs less from a certain quantity on. Before using it, look at how many days of sales it leaves you holding.', 'Uma faixa de preço: cada unidade custa menos a partir de certa quantidade. Antes de usar, veja quantos dias de venda você fica guardando.'],
    },
  },
  orders: {
    intro: {
      t: 'flow',
      steps: [
        { title: ['Creada', 'Created', 'Criado'], note: ['con su número', 'with its number', 'com seu número'] },
        { title: ['Enviada', 'Sent', 'Enviado'], note: ['correo o WhatsApp', 'email or WhatsApp', 'e-mail ou WhatsApp'], tone: 'accent' },
        { title: ['Parcial', 'Partial', 'Parcial'], note: ['llegó una parte', 'part arrived', 'chegou uma parte'], tone: 'amber' },
        { title: ['Recibida', 'Received', 'Recebido'], note: ['llegó todo', 'everything arrived', 'chegou tudo'], tone: 'green' },
      ],
      caption: ['El camino normal de una orden. Se puede cancelar mientras no tenga recepciones.', 'The normal path of an order. It can be cancelled while it has no receptions.', 'O caminho normal de um pedido. Pode ser cancelado enquanto não tiver recebimentos.'],
    },
    4: {
      t: 'sum',
      blocks: [
        { op: '', title: ['Pedido', 'Ordered', 'Pedido'], value: '50' },
        { op: '−', title: ['Primera entrega', 'First delivery', 'Primeira entrega'], value: '30', tone: 'blue' },
        { op: '=', title: ['Sigue en camino', 'Still on the way', 'Continua a caminho'], value: '20', tone: 'amber' },
      ],
      caption: ['Las entregas se suman. Escribe siempre lo que llegó ahora, no el total.', 'Deliveries add up. Always type what arrived now, not the total.', 'As entregas se somam. Escreva sempre o que chegou agora, não o total.'],
    },
  },
  control: {
    intro: {
      t: 'flow',
      steps: [
        { title: ['Orden', 'Order', 'Pedido'] },
        { title: ['¿Cabe en el presupuesto?', 'Does it fit the budget?', 'Cabe no orçamento?'], note: ['al crearla', 'when created', 'ao criar'], tone: 'amber' },
        { title: ['¿Cumple una regla?', 'Does a rule match?', 'Alguma regra se aplica?'], note: ['antes de enviarla', 'before sending', 'antes de enviar'], tone: 'amber' },
        { title: ['Sale al proveedor', 'Goes to the supplier', 'Vai ao fornecedor'], tone: 'green' },
      ],
      caption: ['Dos controles distintos en dos momentos distintos.', 'Two different controls at two different moments.', 'Dois controles diferentes em dois momentos diferentes.'],
    },
    2: {
      t: 'columns',
      cols: [
        { title: ['Con precio', 'With a price', 'Com preço'], tone: 'green', items: [['Vale cantidad por precio', 'Worth quantity times price', 'Vale quantidade vezes preço']] },
        { title: ['Sin precio', 'Without a price', 'Sem preço'], tone: 'amber', items: [['Vale lo que cuesta en tu inventario', 'Worth its cost in your inventory', 'Vale o custo no seu estoque']] },
        { title: ['Sin ningún costo', 'No cost anywhere', 'Sem nenhum custo'], tone: 'red', items: [['Valor desconocido', 'Unknown value', 'Valor desconhecido'], ['Cualquier regla que aplique pide aprobación', 'Any rule that applies asks for approval', 'Qualquer regra que se aplique pede aprovação']] },
      ],
      caption: ['Cuánto vale una línea para las aprobaciones y los presupuestos. Dejar el precio vacío no la hace barata.', 'What a line is worth for approvals and budgets. Leaving the price empty does not make it cheap.', 'Quanto vale uma linha para as aprovações e os orçamentos. Deixar o preço vazio não a torna barata.'],
    },
  },
  forecast: {
    intro: {
      t: 'band',
      labels: { past: ['Lo que vendiste', 'What you sold', 'O que você vendeu'], future: ['Pronóstico', 'Forecast', 'Previsão'], band: ['Rango probable', 'Probable range', 'Faixa provável'] },
      caption: ['Un pronóstico es una línea con su duda alrededor. Entre más lejos, más ancha.', 'A forecast is a line with its doubt around it. The further away, the wider.', 'Uma previsão é uma linha com sua dúvida ao redor. Quanto mais longe, mais larga.'],
    },
    4: {
      t: 'flow',
      steps: [
        { title: ['Se esconden las últimas ventas', 'The last sales are hidden', 'As últimas vendas são escondidas'] },
        { title: ['Se pronostica sin verlas', 'It forecasts without them', 'Prevê sem vê-las'], tone: 'accent' },
        { title: ['Se compara con lo real', 'Compared with reality', 'Compara com o real'], tone: 'green' },
      ],
      caption: ['La prueba histórica: medir el acierto sin esperar al futuro.', 'The back-test: measuring accuracy without waiting for the future.', 'O teste histórico: medir o acerto sem esperar o futuro.'],
    },
  },
  assistant: {
    intro: {
      t: 'flow',
      steps: [
        { title: ['Tu pregunta', 'Your question', 'Sua pergunta'] },
        { title: ['Busca en tus datos', 'Looks in your data', 'Busca nos seus dados'], note: ['solo lo que tú puedes ver', 'only what you may see', 'só o que você pode ver'] },
        { title: ['Redacta', 'Writes', 'Redige'], tone: 'accent' },
        { title: ['Comprueba cada número', 'Checks every number', 'Confere cada número'], note: ['o te avisa', 'or warns you', 'ou avisa você'], tone: 'green' },
      ],
      caption: ['Responde y te lleva a la pantalla. No crea, envía ni aprueba nada por ti.', 'It answers and takes you to the screen. It creates, sends and approves nothing for you.', 'Responde e leva você à tela. Não cria, envia nem aprova nada por você.'],
    },
    5: {
      t: 'columns',
      cols: [
        { title: ['Webhook', 'Webhook', 'Webhook'], tone: 'accent', items: [['StockAI le avisa a tu sistema', 'StockAI tells your system', 'O StockAI avisa seu sistema'], ['Cuando pasa algo', 'When something happens', 'Quando algo acontece']] },
        { title: ['API', 'API', 'API'], items: [['Tu sistema le pide a StockAI', 'Your system asks StockAI', 'Seu sistema pede ao StockAI'], ['Cuando lo necesita', 'When it needs to', 'Quando precisa']] },
      ],
      caption: ['Dos caminos en sentido contrario.', 'Two roads in opposite directions.', 'Dois caminhos em sentidos opostos.'],
    },
  },
  team: {
    intro: {
      t: 'nested',
      layers: [
        { title: ['Solo lectura', 'Read only', 'Somente leitura'], note: ['consulta', 'looks', 'consulta'] },
        { title: ['Analista', 'Analyst', 'Analista'], note: ['además compra, carga y entrena', 'also buys, loads and trains', 'também compra, carrega e treina'] },
        { title: ['Administrador', 'Administrator', 'Administrador'], note: ['además maneja personas y reglas', 'also manages people and rules', 'também cuida de pessoas e regras'] },
      ],
      caption: ['Cada rol incluye lo del anterior.', 'Each role includes the one before.', 'Cada papel inclui o anterior.'],
    },
    3: {
      t: 'columns',
      cols: [
        { title: ['El rol', 'The role', 'O papel'], tone: 'accent', items: [['Dice QUÉ puede hacer', 'Says WHAT they may do', 'Diz O QUE pode fazer']] },
        { title: ['Las bodegas', 'The warehouses', 'Os depósitos'], items: [['Dicen DÓNDE lo puede hacer', 'Say WHERE they may do it', 'Dizem ONDE pode fazer']] },
      ],
      caption: ['Son dos límites aparte y se combinan.', 'They are two separate limits and they combine.', 'São dois limites separados e se combinam.'],
    },
  },
  concepts: {
    intro: {
      t: 'saw',
      labels: {
        stock: ['Stock', 'Stock', 'Estoque'], rop: ['Punto de reorden', 'Reorder point', 'Ponto de reposição'],
        safety: ['Stock de seguridad', 'Safety stock', 'Estoque de segurança'], order: ['Pides', 'You order', 'Você pede'], arrives: ['Llega', 'It arrives', 'Chega'],
      },
      caption: ['El stock baja con la venta. Pides al tocar el punto de reorden y lo que llega lo vuelve a subir antes de gastar el colchón.', 'Stock goes down with sales. You order at the reorder point and what arrives brings it back up before the cushion is used.', 'O estoque cai com a venda. Você pede ao tocar o ponto de reposição e o que chega o sobe de novo antes de gastar a folga.'],
    },
    1: {
      t: 'sum',
      blocks: [
        { op: '', title: ['Venta por día', 'Sales per day', 'Venda por dia'], value: '10' },
        { op: '×', title: ['Días de entrega', 'Delivery days', 'Dias de entrega'], value: '7' },
        { op: '+', title: ['Stock de seguridad', 'Safety stock', 'Estoque de segurança'], value: '30', tone: 'amber' },
        { op: '=', title: ['Punto de reorden', 'Reorder point', 'Ponto de reposição'], value: '100', tone: 'green' },
      ],
      caption: ['Cuando quedan 100, es el momento de pedir.', 'When 100 are left, it is time to order.', 'Quando restam 100, é hora de pedir.'],
    },
    5: {
      t: 'scale',
      parts: [
        { title: ['A', 'A', 'A'], note: ['hasta el 80 % del valor', 'up to 80% of the value', 'até 80% do valor'], tone: 'red', w: 80 },
        { title: ['B', 'B', 'B'], note: ['al 95 %', 'to 95%', 'a 95%'], tone: 'amber', w: 15 },
        { title: ['C', 'C', 'C'], note: ['el resto', 'the rest', 'o resto'], tone: 'plain', w: 5 },
      ],
      caption: ['Cuánto del valor de tu demanda junta cada clase. Los A son pocos productos y casi todo el dinero.', 'How much of your demand’s value each class gathers. The As are few products and almost all the money.', 'Quanto do valor da sua demanda cada classe reúne. Os A são poucos produtos e quase todo o dinheiro.'],
    },
  },
}

/** The app screen each module is about, for "Open in StockAI". */
export const MODULE_SCREEN: Record<QuizKey, string> = {
  start: '/ventas', today: '/compras', inventory: '/inventario', warehouses: '/inventario', suppliers: '/proveedores',
  orders: '/pedidos', control: '/aprobaciones', forecast: '/pronosticos', assistant: '/asistente', team: '/usuarios', concepts: '/inventario',
}
export const OPEN_APP: Tri = ['Abrir en StockAI', 'Open in StockAI', 'Abrir no StockAI']
export const TRY_DEMO: Tri = ['Probar sin registrarme', 'Try without signing up', 'Testar sem se cadastrar']
