import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: 'Suppliers',
  summary: 'The card, the lead time, the minimums, the price breaks and the Scorecard.',
  lesson: [
    'In **Suppliers** you register who you buy from. Only the **Name** is required, and it is the key: write it the same way on your products, because the comparison ignores upper and lower case but not abbreviations.',
    'The lead time used is the first one that exists: the one learned from 3 or more complete deliveries, the one on the product card, the one on the supplier card, or 15 days marked as **estimated**.',
    '**Variability (days)** enlarges the safety cushion, and **Order frequency (days)** makes the quantity last until your next purchase.',
    '**Minimum per order** (MOQ) is a floor per product. The supplier’s **Minimum order (amount)** is about the whole order and the **Constrained plan** uses it. **Price breaks** tell you when ordering more pays off.',
    'The **Scorecard** measures what each supplier delivers on: **% On time**, **% Fill rate**, **Promises kept** and **Trend**. "(provisional)" means it comes from a single delivery.',
    'Deleting a supplier deactivates them: their orders are kept, their name stays reserved and you can **Reactivate** them.',
  ],
  guides: [
    { label: 'Suppliers', href: '/docs/tutorial-compras/proveedores' },
    { label: 'Scorecard', href: '/docs/tutorial-compras/scorecard' },
    { label: 'Learned lead time', href: '/docs/conceptos/tiempo-de-entrega-aprendido' },
    { label: 'Supplier portal', href: '/docs/tutorial-acceso-y-portales/portal-del-proveedor' },
  ],
  questions: [
    {
      q: 'You are going to register a new supplier and you only know their name. Can you save it?',
      options: ['Yes: the name is the only required field', 'No: the email is needed too', 'No: the lead time is needed', 'Yes, but it stays deactivated until it is complete'],
      why: 'The name is enough. With no email or WhatsApp, sending orders skips them, and the row reminds you with "Email or WhatsApp missing".',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'You left the lead time empty on the card, the products do not have one either and there are no deliveries yet. How many days does planning use?',
      options: ['15 days, marked as estimated', '0 days', '30 days, marked as declared', 'None: the product gets no signal'],
      why: 'StockAI assumes 15 and says so. Since nobody typed it, the Scorecard does not treat it as a promise from the supplier.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'The supplier card says 7 days, the product card says 10 and the average of four complete deliveries is 12. Which one is used?',
      options: ['12', '10', '7', 'The average of the three'],
      why: 'What is learned from three or more deliveries wins over what is typed, on the product card and on the supplier card.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
    {
      q: 'You raise a supplier’s variability from 1 to 5 days. What changes on their products, if there are no deliveries to learn from yet?',
      options: ['Safety stock grows, and with it the reorder point', 'The minimum order quantity goes down', 'The sales forecast goes up', 'Nothing: it is only a note'],
      why: 'If the delivery can move more days, more cushion is needed. With three complete deliveries, StockAI uses the real variation instead of the typed one.',
      more: '/docs/conceptos/stock-de-seguridad',
    },
    {
      q: 'A supplier takes 4 days and you buy from them every 10. For how many days of sales is the order calculated, besides the cushion?',
      options: ['14', '10', '4', '6'],
      why: 'The order has to last until the next one arrives: the delivery days plus the days until your next purchase. 4 + 10 = 14.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'Your supplier does not ship orders below 2,000. Where do you record it so StockAI takes it into account?',
      options: ['On their card, in "Minimum order (amount)"; the Constrained plan uses it', 'In "Minimum per order" on each product', 'In a price break of 2,000', 'In "Notes"'],
      why: 'The product’s minimum per order is in units of that product. The supplier’s is about the whole order and shapes the Constrained plan on the Panel.',
      more: '/docs/tutorial-compras/panel-de-compras',
    },
    {
      q: 'There is a price break with an 8% discount and the Panel says it would leave you overstocked. Why is it not proposed?',
      options: ['Because with that quantity you would have more days of coverage than the limit', 'Because the discount is below 10%', 'Because the supplier has no email', 'Because another order is already on the way'],
      why: 'The limit is the smaller of 90 days and three times the lead time. A better price does not make up for goods you would take too long to sell.',
      more: '/docs/tutorial-compras/proveedores',
    },
    {
      q: 'You deleted a supplier by mistake, and when you create it again it says it is deactivated. What do you do?',
      options: ['Press "Reactivate" on that same notice', 'Create it with another name and lose its history', 'Write to support: it cannot be recovered', 'Wait 24 hours for the name to be released'],
      why: 'Deleting is deactivating. The name stays reserved precisely so you can recover it, with its orders and what StockAI learned from it.',
      more: '/docs/tutorial-compras/proveedores',
    },
  ],
}
