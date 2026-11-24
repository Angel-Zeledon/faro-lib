/** What to try in each simulator (components/learning/LearningSims.tsx and the
 *  four of /aprende). Kept in one place, next to what each simulator can do, so
 *  a lesson never asks for a control that is not there. [es, en, pt]. */
import type { SimKey, Tri } from './labs'

export const SIM_TASKS: Record<SimKey, { intro: Tri; tries: Tri[] }> = {
  columns: {
    intro: ['Un archivo de ventas como los que llegan en la vida real.', 'A sales file like the ones that turn up in real life.', 'Um arquivo de vendas como os que chegam na vida real.'],
    tries: [
      ['Elige la descripción como producto y mira por qué no sirve.', 'Choose the description as the product and see why it does not work.', 'Escolha a descrição como produto e veja por que não serve.'],
      ['Elige el total como cantidad. ¿Qué mediría el pronóstico?', 'Choose the total as the quantity. What would the forecast measure?', 'Escolha o total como quantidade. O que a previsão mediria?'],
      ['Toca las seis filas. ¿Cuáles te preguntaría StockAI y cuál arregla sola?', 'Tap the six rows. Which ones would StockAI ask about and which one does it handle alone?', 'Toque nas seis linhas. Sobre quais o StockAI perguntaria e qual ele resolve sozinho?'],
    ],
  },
  signal: {
    intro: ['El semáforo compara cuántos días te dura el stock con lo que tarda el proveedor. Muévelo con las reglas de fábrica.', 'The traffic light compares how many days your stock lasts with how long the supplier takes. Move it with the factory rules.', 'O semáforo compara quantos dias dura o estoque com quanto o fornecedor demora. Mova com as regras de fábrica.'],
    tries: [
      ['Baja el stock hasta que pase a Pedir YA. ¿Cuántos días de cobertura tenía justo antes?', 'Lower the stock until it turns to Order NOW. How many days of coverage did it have just before?', 'Baixe o estoque até virar Pedir JÁ. Quantos dias de cobertura tinha logo antes?'],
      ['Duplica los días del proveedor sin tocar el stock. La señal cambia sin que vendas más.', 'Double the supplier’s days without touching the stock. The signal changes without selling more.', 'Dobre os dias do fornecedor sem mexer no estoque. O sinal muda sem vender mais.'],
      ['Sube el colchón: Pedir pronto aparece antes y Sobra mercadería más tarde.', 'Raise the cushion: Order soon shows up earlier and Overstock later.', 'Aumente a folga: Pedir em breve aparece antes e Excesso de estoque mais tarde.'],
    ],
  },
  quantity: {
    intro: ['De dónde sale la cantidad que sugiere el Panel.', 'Where the quantity the Panel suggests comes from.', 'De onde sai a quantidade que o Painel sugere.'],
    tries: [
      ['Sube lo que viene en camino hasta que la sugerencia llegue a 0.', 'Raise what is on the way until the suggestion reaches 0.', 'Aumente o que está a caminho até a sugestão chegar a 0.'],
      ['Pon un mínimo mayor que lo que falta: la sugerencia sube hasta el mínimo.', 'Set a minimum above what is missing: the suggestion rises to the minimum.', 'Ponha um mínimo maior do que falta: a sugestão sobe até o mínimo.'],
      ['Pon un mínimo menor que lo que falta: no cambia nada, porque es un piso y no un múltiplo.', 'Set a minimum below what is missing: nothing changes, because it is a floor and not a multiple.', 'Ponha um mínimo menor do que falta: nada muda, porque é um piso e não um múltiplo.'],
    ],
  },
  stockLedger: {
    intro: ['El stock es la suma de todo lo que pasó: ventas, recepciones y conteos.', 'Stock is the sum of everything that happened: sales, receptions and counts.', 'O estoque é a soma de tudo o que aconteceu: vendas, recebimentos e contagens.'],
    tries: [
      ['Vende hasta llegar a 0 y prueba vender una vez más.', 'Sell down to 0 and try to sell once more.', 'Venda até chegar a 0 e tente vender mais uma vez.'],
      ['Recibe 50 y mira cuántos días de cobertura suma.', 'Receive 50 and see how many days of coverage it adds.', 'Receba 50 e veja quantos dias de cobertura soma.'],
      ['Registra un conteo con 5 menos: el sistema decía una cosa y el estante otra.', 'Record a count with 5 fewer: the system said one thing and the shelf another.', 'Registre uma contagem com 5 a menos: o sistema dizia uma coisa e a prateleira outra.'],
    ],
  },
  transfer: {
    intro: ['A veces no hace falta comprar: la mercadería está en la otra bodega.', 'Sometimes there is no need to buy: the goods are in the other warehouse.', 'Às vezes não é preciso comprar: a mercadoria está no outro depósito.'],
    tries: [
      ['Busca cuánto mover para que las dos bodegas queden bien.', 'Find how much to move so both warehouses end well.', 'Descubra quanto mover para que os dois depósitos fiquem bem.'],
      ['Mueve de más y mira cómo Norte se queda corto.', 'Move too much and see North run short.', 'Mova demais e veja Norte ficar curto.'],
      ['Mueve muy poco: Sur sigue por debajo de su tiempo de entrega.', 'Move too little: South stays below its delivery time.', 'Mova muito pouco: Sul continua abaixo do seu prazo de entrega.'],
    ],
  },
  suppliers: {
    intro: ['Precio, mínimo y tiempo, los tres a la vez.', 'Price, minimum and time, all three at once.', 'Preço, mínimo e tempo, os três de uma vez.'],
    tries: [
      ['Con 80 unidades y 8 días de stock, ¿quién llega a tiempo?', 'With 80 units and 8 days of stock, who arrives in time?', 'Com 80 unidades e 8 dias de estoque, quem chega a tempo?'],
      ['Sube la cantidad hasta 200 y mira la escala de precio de Pacífico.', 'Raise the quantity to 200 and see Pacífico’s price break.', 'Aumente a quantidade até 200 e veja a faixa de preço de Pacífico.'],
      ['Busca un caso en que Global sea la mejor compra.', 'Find a case where Global is the best buy.', 'Encontre um caso em que Global seja a melhor compra.'],
    ],
  },
  reception: {
    intro: ['Una orden de tres productos que llega en más de una entrega.', 'An order of three products that arrives in more than one delivery.', 'Um pedido de três produtos que chega em mais de uma entrega.'],
    tries: [
      ['Registra una parte y mira que el estado pasa a Parcial.', 'Record part of it and see the status turn to Partial.', 'Registre uma parte e veja o status virar Parcial.'],
      ['Completa lo que falta en otra entrega.', 'Complete what is missing in another delivery.', 'Complete o que falta em outra entrega.'],
      ['Empieza de nuevo y guarda con todo vacío. ¿Qué estado queda?', 'Start over and save with everything empty. What status is left?', 'Recomece e salve com tudo vazio. Que status fica?'],
    ],
  },
  approval: {
    intro: ['Una regla de aprobación y un presupuesto, juntos.', 'An approval rule and a budget, together.', 'Uma regra de aprovação e um orçamento, juntos.'],
    tries: [
      ['Pon la orden justo debajo del umbral y luego justo en él.', 'Set the order just below the threshold and then right at it.', 'Ponha o pedido logo abaixo do limite e depois exatamente nele.'],
      ['Marca que hay líneas sin costo: no por eso vale poco.', 'Mark that some lines have no cost: that does not make it worth little.', 'Marque que há linhas sem custo: nem por isso vale pouco.'],
      ['Pasa el presupuesto con el tope duro y sin él.', 'Go past the budget with the hard cap and without it.', 'Passe do orçamento com o teto rígido e sem ele.'],
    ],
  },
  roles: {
    intro: ['Tres roles y lo que cada uno puede hacer.', 'Three roles and what each one may do.', 'Três papéis e o que cada um pode fazer.'],
    tries: [
      ['Antes de tocar, di en voz alta si puede o no.', 'Before tapping, say out loud whether they can.', 'Antes de tocar, diga em voz alta se pode ou não.'],
      ['Busca qué puede hacer un administrador que un analista no.', 'Find what an administrator may do that an analyst may not.', 'Descubra o que um administrador pode fazer e um analista não.'],
      ['Piensa en tu equipo: ¿quién necesita de verdad ser administrador?', 'Think of your team: who really needs to be an administrator?', 'Pense na sua equipe: quem realmente precisa ser administrador?'],
    ],
  },
  assistant: {
    intro: ['Cuatro preguntas y cuatro tipos de respuesta.', 'Four questions and four kinds of answer.', 'Quatro perguntas e quatro tipos de resposta.'],
    tries: [
      ['Pídele que cree y envíe una orden. ¿Qué hace en vez de eso?', 'Ask it to create and send an order. What does it do instead?', 'Peça que crie e envie um pedido. O que ele faz em vez disso?'],
      ['Pregunta algo que no sabe y mira cómo lo dice.', 'Ask something it does not know and see how it says so.', 'Pergunte algo que ele não sabe e veja como diz.'],
      ['Compara preguntar por un producto con preguntar en general.', 'Compare asking about one product with asking in general.', 'Compare perguntar sobre um produto com perguntar em geral.'],
    ],
  },
  series: {
    intro: ['Qué hay dentro de un historial de ventas: nivel, tendencia, fin de semana y ruido.', 'What is inside a sales history: level, trend, weekend and noise.', 'O que há dentro de um histórico de vendas: nível, tendência, fim de semana e ruído.'],
    tries: [
      ['Sube el ruido hasta que la etiqueta cambie. La línea que se puede aprender sigue ahí, pero cuesta verla.', 'Raise the noise until the label changes. The line that can be learned is still there, but it is hard to see.', 'Aumente o ruído até a etiqueta mudar. A linha que se pode aprender continua lá, mas é difícil vê-la.'],
      ['Quita el peso del fin de semana: ya no es estacional.', 'Remove the weekend weight: it is no longer seasonal.', 'Tire o peso do fim de semana: já não é sazonal.'],
      ['Pon una tendencia negativa y mira dónde termina en ocho semanas.', 'Set a negative trend and see where it ends in eight weeks.', 'Ponha uma tendência negativa e veja onde termina em oito semanas.'],
    ],
  },
  intermittent: {
    intro: ['Un producto que vende de vez en cuando. El promedio engaña.', 'A product that sells now and then. The average misleads.', 'Um produto que vende de vez em quando. A média engana.'],
    tries: [
      ['Baja la probabilidad de venta hasta que sea intermitente.', 'Lower the chance of a sale until it is intermittent.', 'Baixe a probabilidade de venda até ser intermitente.'],
      ['Pide otra muestra varias veces: el promedio salta y la tasa se mueve menos.', 'Draw another sample several times: the average jumps and the rate moves less.', 'Peça outra amostra várias vezes: a média salta e a taxa se move menos.'],
      ['Sube las unidades por venta y mira la venta esperada en 15 días.', 'Raise the units per sale and see the expected sales in 15 days.', 'Aumente as unidades por venda e veja a venda esperada em 15 dias.'],
    ],
  },
  uncertainty: {
    intro: ['Un pronóstico no es una línea, es una franja.', 'A forecast is not a line, it is a band.', 'Uma previsão não é uma linha, é uma faixa.'],
    tries: [
      ['Sube la irregularidad y mira cómo se abre la franja.', 'Raise the irregularity and see the band open up.', 'Aumente a irregularidade e veja a faixa se abrir.'],
      ['Compara el ancho a 1 día y a 14 días.', 'Compare the width at 1 day and at 14 days.', 'Compare a largura em 1 dia e em 14 dias.'],
      ['Piensa: ¿cuánto colchón pedirías con la franja más ancha?', 'Think: how much cushion would you want with the widest band?', 'Pense: quanta folga você pediria com a faixa mais larga?'],
    ],
  },
  buying: {
    intro: ['El colchón crece con la variación de la venta, la del proveedor y el nivel de servicio que elijas.', 'The cushion grows with the variation of sales, the supplier’s and the service level you choose.', 'A folga cresce com a variação da venda, a do fornecedor e o nível de serviço que você escolher.'],
    tries: [
      ['Pasa el nivel de servicio de 95 a 99: mira cuánto colchón cuesta.', 'Take the service level from 95 to 99: see how much cushion it costs.', 'Passe o nível de serviço de 95 para 99: veja quanta folga custa.'],
      ['Pon en 0 la variación del plazo: un proveedor puntual ahorra stock.', 'Set the delivery variation to 0: a punctual supplier saves stock.', 'Zere a variação do prazo: um fornecedor pontual economiza estoque.'],
      ['Duplica el plazo y mira el punto de reorden.', 'Double the delivery time and see the reorder point.', 'Dobre o prazo e veja o ponto de reposição.'],
    ],
  },
}
