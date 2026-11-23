import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 35,
  goals: [
    'Follow a purchase order from the moment you create it until the last unit arrives, and know what every mark in the table means.',
    'Create an order by hand, import several from a file, and send them by email or WhatsApp.',
    'Record complete and partial arrivals without damaging your stock or what StockAI learns about the supplier.',
    'Correct a reception, a send, a payment or a cancellation, and know in which order each thing is undone.',
    'Decide what to do with a late order, with a supplier reply, and with a delivery that is never completed.',
  ],
  sections: [
    {
      title: 'The life of an order',
      body: [
        'A purchase order is the record of what you asked a supplier for. In StockAI it is born in three ways: when you press **Download purchase order** in the Purchasing Panel, by hand with **New order**, or from a file with **Import orders**. When it is saved it gets a running number, for example OC-000123, which is never repeated and never deleted.',
        'From that moment its units count as on the way: goods you ordered that have not arrived yet. StockAI subtracts them from what it suggests buying. That happens even if you do not send it from StockAI, for example if you downloaded the file and sent it yourself from your phone.',
        'The reception status says what arrived: **On the way** (nothing yet), **Partial** (a part), **Received** (everything) and **Did not arrive** (you saved the arrival with every quantity at 0). Separately there are two marks that do not depend on the arrival: **Paid** and **Cancelled**.',
      ],
      tip: 'On the way is not the same as sent. A saved order already subtracts from the suggestions, but only an order sent from StockAI enters the payments calendar.',
    },
    {
      title: 'Reading the Orders table',
      body: [
        'Each row is an order. **Order** is its number; if it came from a file, below it you read "ERP ref." with the number from your system (an ERP is the accounting or management program of the company). **Urgent** and **Upcoming** count how many lines were in Order NOW and in Order soon when they were ordered. A line is one product inside the order.',
        '**Total value** adds only the lines that have a cost. If one is missing, the figure starts with "≥", which reads "at least", and below it says "Lines with no unit cost". If there are lines in another currency without an exchange rate, it says so too. A dash means no line could be valued, not that the order is worth zero.',
        'At the top, the "awaiting reception" counter counts every open order of the company, even if you filter the table. The **Payment** buttons (**All**, **Unpaid**, **Paid**, **Cancelled**) filter the list. **Unpaid** shows the sent orders you owe: an unsent draft does not appear there.',
        'A read-only user sees the orders and their marks, but not the buttons to receive, send, pay or cancel.',
      ],
    },
    {
      title: 'Creating an order by hand',
      body: [
        'Use it to buy something that did not come from the forecast: a new product, a single spare part, a special offer. An analyst or an administrator creates it, and it needs at least one registered supplier.',
        'The unit cost is optional. If you leave it empty, the supplier document will say "a convenir" (to be agreed) on that line. For approvals and budgets, a line with no price is valued at the cost on the product card, so leaving it blank does not avoid a control.',
      ],
      steps: [
        'In **Orders** press **New order**.',
        'Choose the **Supplier**. If you have two or more warehouses, choose the **Destination warehouse** too.',
        'On each line type the code in **Product**, the **Quantity** and, if you know it, the **Unit cost**. Use **Currency** when the supplier charges in another one.',
        '**Add product** adds another line; the trash icon removes it.',
        'Press **Create order**. The order appears in the table with the next number.',
      ],
      warn: 'A manual order does not check that the code exists in your inventory. If you mistype it, it is created anyway, and when you record the arrival the stock goes into a new product with that wrong code.',
    },
    {
      title: 'Sending by email and WhatsApp',
      body: [
        'One order can have lines from several suppliers. When you send it, StockAI builds one PDF document per supplier, with only their lines, and sends it to the details on their card: by email it is attached, by WhatsApp it is a text with a link to the PDF. If the supplier has both, both go out. The PDF carries quantities and costs, and it is in Spanish.',
        'Before it goes out, the notice tells you who it will be sent to and who will be skipped for having no email or WhatsApp. Afterwards, the row says through which channel it reached each one and why it did not reach the others: no contact details, or details on file but the message did not go out.',
        'To send to a supplier your email must be verified. That is why sending is refused in a trial account. Under **More actions** you have three other ways that do not depend on it: **Send to my WhatsApp**, **Open in WhatsApp** and **Copy message**, so you forward the text yourself. Those do not mark the order as sent.',
      ],
      steps: [
        'On the row press **Send order**.',
        'Read who it will be sent to and who will be skipped.',
        'Leave or clear the **Ask the supplier to confirm** box. StockAI remembers your choice.',
        'Press **Send** and read the result on the row.',
      ],
      tip: 'If the order needs approval you will see **Request approval** instead of **Send order**. Until it is approved, the text cannot be forwarded by WhatsApp either. An order with an unknown value asks for approval if there is a rule that covers it.',
    },
    {
      title: 'Recording what arrived',
      body: [
        'A reception does two things at once: it raises the stock in the destination warehouse and, when the order is completed, it teaches StockAI how many days that supplier took. The date saved is the moment you record it; there is no field to enter another one. If you record three days late, StockAI learns three extra days.',
        'Partial arrivals add up. You can record one part today and another next week. What is missing stays on the way. You cannot record more than what is missing on the line: if extra units came, the order accepts only what was pending and the surplus is adjusted in Inventory.',
        'The lead time is the number of days a supplier takes to deliver. It is measured from when the order was created to the arrival that completes it. If the order covers several suppliers, all of them get that same final date, even the one who delivered earlier.',
      ],
      steps: [
        'Press **Log arrival** on the row (or **Confirm arrival** if the order is late).',
        'Compare **Ordered** and **Received before** with what you have in your hands. **Arriving now** comes filled with what is missing.',
        'If everything came, press **Everything arrived**.',
        'If a part came, correct **Arriving now** on each line and press **Save quantities**. Put 0 on what did not come.',
      ],
      tip: 'When one supplier always delivers much later than another, make one order per supplier. That way each one learns its own time.',
    },
    {
      title: 'Correcting: reception, send, cancellation',
      body: [
        '**Undo reception** appears on **Received** and **Partial** orders. It takes out of stock every unit that order added, not only those of the last arrival, leaves the order **On the way** and deletes what it taught about the lead time. If some of those units are no longer in the warehouse because they were sold or moved, StockAI does not allow it and says which product and which warehouse fall short.',
        '**Undo send** appears on sent orders that are **On the way** and unpaid. It takes the order out of the payments calendar. It does not recover the message the supplier already got, and the order keeps counting as on the way.',
        '**Cancel order** appears on **On the way** and **Did not arrive**, if it is not paid. The order stops counting as on the way, leaves the late ones and the payments calendar, and the supplier link stops working. StockAI does not notify anyone. **Reopen order** brings it back exactly as it was.',
        'Actions are undone in reverse order. A paid order cannot be cancelled or marked as not sent until **Unmark paid**. An order with received goods cannot be cancelled or marked as not sent until **Undo reception**.',
      ],
      warn: 'A **Partial** order whose remainder will never come does not close by itself: saving a smaller quantity leaves it **Partial** and what is missing keeps subtracting from the suggestions. To get it out of the way: **Undo reception**, then **Cancel order**, and last write in Inventory the units that did arrive.',
    },
    {
      title: 'Late orders and the supplier reply',
      body: [
        'StockAI expects each order on the date it was created plus that supplier’s lead time. Once that date has passed, the row shows **Arrival to confirm** and **Late N d**, and the button changes to **Confirm arrival**. The date comes from the learned time if there are three deliveries or more, otherwise from the one you typed on the supplier card, and if there is neither, from 15 days.',
        'If you sent it with **Ask the supplier to confirm**, the row shows the reply: **Waiting for supplier**, **Confirmed**, **Change proposed** or **Declined**. **Link not delivered** means the message did not go out: check the contact and send again. The link goes by email on every plan and by WhatsApp only on Pro, Max and Corporate.',
        'Press the mark to see **Supplier confirmation** line by line. What they reply changes nothing by itself. With **Accept change**, the promised date replaces the estimated date of that line. The proposed quantity is only a warning: the order stays at the quantity you asked for.',
      ],
      tip: '**Accept change** cannot be undone. If the supplier made a mistake, use **Let them answer again**. If the link fell into the wrong hands, use **Revoke link**.',
    },
    {
      title: 'Payments and files',
      body: [
        'When a sent order has been paid, press **Mark as paid**: it leaves the payments calendar of the Purchasing Panel. It is your own record; StockAI does not move money or see your bank. It marks the whole order, with all its suppliers. **Unmark paid** brings it back with its original due date.',
        '**Import orders** creates orders from a CSV or an Excel file. Supplier, product and quantity are required and must exist in StockAI. Rows with the same reference, supplier and warehouse form one order; with no reference, one is made per supplier. If a product is repeated, the quantities are added. If the row has no cost, the one on the product card is used. Importing the same file twice duplicates nothing.',
        '**Export to ERP** does the opposite: it downloads approved orders in the layout your system imports. There is a generic CSV and a generic Excel, and layouts for some systems marked "unverified", which are worth trying with a single order first. When your system gives it a number, write it in **ERP number** and press **Save**.',
      ],
      steps: [
        'Press **Import orders** and download the **CSV template** or the **Excel template** if you have no file of your own.',
        'Press **Choose file** and check **How we read your columns**. Set what you do not want to **Do not import**.',
        'Read the preview: how many orders would be created and which rows could not be resolved and why. Nothing has been saved so far.',
        'Press the **Create orders** button with the count.',
      ],
    },
  ],
  examples: [
    {
      title: 'An order that arrives in three trips',
      situation: 'You ordered 120 boxes of A, 60 of B and 40 of C. The supplier delivers on three different days.',
      table: {
        head: ['Arrival', 'A (ordered 120)', 'B (ordered 60)', 'C (ordered 40)', 'On the way afterwards'],
        rows: [
          ['First', '120', '36', '0', '0 + 24 + 40 = 64'],
          ['Second', '0', '24', '30', '0 + 0 + 10 = 10'],
          ['Third', '0', '0', '10', '0'],
        ],
      },
      steps: [
        'First arrival: you type 120, 36 and 0 in **Arriving now** and press **Save quantities**. The order is **Partial**. Stock goes up 156 units.',
        'Second arrival: the form already shows what is pending (0, 24 and 40). You change C to 30. It stays **Partial**, with 10 on the way.',
        'Third arrival: only 10 of C are left. You press **Everything arrived** and 10 come in, not 40 again.',
        'The order becomes **Received**. The learned lead time runs from the creation of the order to the third arrival. The first two taught nothing.',
      ],
      result: 'In all, 120 + 60 + 40 = 220 units came in, exactly what was ordered, and the supplier adds a single delivery to their history.',
    },
    {
      title: 'What you owe and when, by payment terms',
      situation: 'Today is March 15. Four sent orders, all from suppliers with different terms on their card. None is paid.',
      table: {
        head: ['Order', 'Sent', 'Payment terms', 'Value', 'Due'],
        rows: [
          ['OC-000041', 'March 10', 'Contado (cash, 0 days)', '1,200', 'March 10'],
          ['OC-000042', 'March 4', '30 días (30 days)', '3,600', 'April 3'],
          ['OC-000043', 'March 12', '60 días (60 days)', '2,400', 'May 11'],
          ['OC-000044', 'March 13', 'Otro (other)', '900', 'Unknown'],
        ],
      },
      steps: [
        'The due date is the send date plus the credit days. March 4 plus 30 days is April 3, because March has 31.',
        'OC-000041 was due on March 10: it appears as already overdue, 1,200.',
        'In the next 30 days (until April 14) OC-000042 falls due: 3,600. OC-000043 stays out.',
        'OC-000044 has no term that can be read. StockAI does not invent a date: it shows it apart as having no terms on file, 900.',
        'If you already paid OC-000041, you press **Mark as paid** and the overdue amount goes to 0.',
      ],
      result: 'Overdue 1,200, due in 30 days 3,600, and 900 with no terms. If you do not mark payments, the overdue amount only grows and stops being useful.',
    },
    {
      title: 'A file with six rows that becomes three orders',
      situation: 'You import an Excel file. The suppliers Tornillos del Norte and Pinturas Sol exist in StockAI; Herrajes Uno does not. All the products exist.',
      table: {
        head: ['Row', 'Reference', 'Supplier', 'Product', 'Quantity', 'Cost'],
        rows: [
          ['1', 'PO-1', 'Tornillos del Norte', 'T-10', '100', '0.20'],
          ['2', 'PO-1', 'Tornillos del Norte', 'T-12', '50', '0.30'],
          ['3', 'PO-1', 'Tornillos del Norte', 'T-10', '40', '0.20'],
          ['4', 'PO-1', 'Pinturas Sol', 'P-01', '12', '8.00'],
          ['5', '(empty)', 'Pinturas Sol', 'P-02', '6', '9.50'],
          ['6', 'PO-2', 'Herrajes Uno', 'H-9', '5', '3.00'],
        ],
      },
      steps: [
        'Rows 1 to 3: same reference and supplier, one order. T-10 appears twice, so it is added: 100 + 40 = 140. Value: 140 × 0.20 + 50 × 0.30 = 28 + 15 = 43.',
        'Row 4: same reference but another supplier, so it is another order. Value: 12 × 8 = 96.',
        'Row 5: no reference, one more order for Pinturas Sol. Value: 6 × 9.50 = 57.',
        'Row 6: rejected, because the supplier is not registered. The others are imported anyway.',
        'You create Herrajes Uno in Suppliers and import the same file. The three orders show as "already imported" and only the one for PO-2 is created.',
      ],
      result: 'Three orders for 43 + 96 + 57 = 196, one row added to another and one rejected with its reason.',
    },
    {
      title: 'What an order with incomplete prices is worth',
      situation: 'A manual order with three lines. A: 100 units at 12. B: 50 units with no price, but its card says it costs 8. C: 20 units with no price and no cost on the card. Your company has a rule that asks for approval from 2,000.',
      steps: [
        'In the table, **Total value** adds only what has a price on the order: 100 × 12 = 1,200. You see "≥ 1,200" and "Lines with no unit cost: 2".',
        'For the approval, B is valued with its card: 50 × 8 = 400. A and B add up to 1,600.',
        'C has no cost anywhere: its value is unknown, and therefore so is the value of the order.',
        'An order of unknown value asks for approval if a rule covers it, even if the known part (1,600) is below 2,000.',
        'You write the cost of C on its card, for example 5: 20 × 5 = 100. The order is worth 1,700, less than 2,000, and no longer needs approval.',
      ],
      result: 'Completing the cost of your products avoids asking for needless approvals. Leaving it empty is not a shortcut.',
    },
  ],
  cases: [
    {
      title: 'The truck came with half',
      business: 'Hardware store, 2 warehouses',
      situation: 'They order 80 rolls of cable and 40 boxes of outlets for the Norte warehouse. 80 rolls and 10 boxes arrive. The supplier says the rest comes next week.',
      steps: [
        'In **Orders**, the warehouse person opens the order on the phone and presses **Log arrival**.',
        'They leave 80 on the cable and change the outlets to 10 in **Arriving now**. They press **Save quantities**.',
        'The order is **Partial**. The stock of the Norte warehouse goes up 80 and 10. The 30 missing boxes stay on the way.',
        'In the Purchasing Panel, the outlets suggestion subtracts those 30, so nobody orders them again.',
        'The next week, when the 30 arrive, they press **Log arrival** and **Everything arrived**.',
      ],
      outcome: 'The order ended **Received** with 80 + 40 = 120 units. The lead time was measured to the second arrival, which is when they really had everything.',
    },
    {
      title: 'The arrival was recorded on the wrong order',
      business: 'Neighborhood pharmacy',
      situation: 'There were two open orders from the same laboratory. They recorded OC-000018 as received (60 bottles of syrup), but what came was OC-000019 (60 bottles of suspension).',
      steps: [
        'On OC-000018 they open **More actions** and press **Undo reception**. They read the notice and confirm.',
        'StockAI takes out the 60 bottles of syrup, the order goes back to **On the way** and the lead time it had learned is deleted.',
        'On OC-000019 they press **Log arrival** and **Everything arrived**.',
        'In Inventory they check that the syrup is back to its previous stock and that the suspension went up 60.',
      ],
      outcome: 'It ended well because they corrected it the same day. If they had already sold syrup down below 60 units, StockAI would not have allowed the undo and would have said which warehouse falls short.',
    },
    {
      title: 'Cleaning up old orders',
      business: 'Grocery wholesaler',
      situation: 'The Panel stops suggesting rice although little is left. There are three orders from months ago with nothing recorded: one that did arrive, one the supplier never shipped, and another left as **Did not arrive** that is paid.',
      steps: [
        'In Orders they look for the rows with **Late N d**.',
        'On the first, they press **Confirm arrival**. Before that they count the rice: since a stock count had already corrected the stock, recording the arrival would add it twice, so afterwards they adjust the stock to the count.',
        'On the second, **More actions** and **Cancel order**. They tell the supplier by phone, because StockAI does not write to them.',
        'On the third, **Cancel order** does not appear: it is paid. They press **Unmark paid** and then **Cancel order**, and note that a refund has to be asked for.',
        'Two days later the supplier of the second says they did ship it. They filter by **Cancelled** and press **Reopen order**.',
      ],
      outcome: 'The Panel went back to suggesting rice with the units that are really on the way. The reopened order counted again as before, without typing it again.',
    },
    {
      title: 'Orders are made in the accounting system',
      business: 'Auto parts distributor',
      situation: 'The head of purchasing issues orders in her accounting system and does not want to type them twice, but she needs StockAI to know what is on the way.',
      steps: [
        'She exports from the system an Excel file with reference, supplier, code, quantity and cost.',
        'In **Orders** she presses **Import orders**, chooses the file and corrects one column in **How we read your columns**.',
        'The preview says 2 rows cannot be resolved because the supplier is spelled differently. She fixes the names in Excel and chooses it again.',
        'She presses **Create orders**. Each one gets its OC number and, below it, the reference from her system.',
        'The orders that do start in the Panel she takes to the system with **Export to ERP** and writes the number in **ERP number**.',
      ],
      outcome: 'The two lists match and nobody types an order twice. By mistake she imported the same file the next day, and the orders showed as "already imported".',
    },
    {
      title: 'The supplier proposes another date and another quantity',
      business: 'Cosmetics distributor',
      situation: 'They send an order for 100 creams and 50 toners with **Ask the supplier to confirm**. The supplier replies: creams, 80 units and one week later; toners, they cannot supply them.',
      steps: [
        'The row shows **Change proposed** with one line to decide. They press it and read the supplier note.',
        'They accept the date of the creams with **Accept change** and confirm.',
        'They understand that the order still says 100 creams and 50 toners: what was accepted is the date. The 20 creams and the 50 toners will keep counting as on the way.',
        'Since nothing has arrived, they press **Cancel order** and make a **New order** for 80 creams to that supplier, and another for 50 toners to a second supplier.',
        'They send both with **Ask the supplier to confirm**.',
      ],
      outcome: 'On the way there are 80 creams and 50 toners, which is what will really arrive. If they had left the original order, StockAI would have waited for 20 creams and 50 toners nobody was going to ship.',
    },
  ],
  mistakes: [
    { wrong: 'Raising the stock by hand in Inventory when an order arrives.', instead: 'Record the arrival in Orders. If you correct the stock by hand, the order stays on the way and StockAI does not learn how long the supplier took.' },
    { wrong: 'Using **Did not arrive** to close a purchase that will not come.', instead: '**Did not arrive** leaves the order open and counting as on the way. If it will not come, use **Cancel order**.' },
    { wrong: 'Cancelling an order already sent and not telling the supplier.', instead: 'Cancelling sends no message. Call or write yourself, or the goods may come anyway.' },
    { wrong: 'Recording every arrival on Friday to do it all at once.', instead: 'Record on the day it arrives. The date saved is the date of recording, and a few days late, repeated, make a reliable supplier look slower.' },
    { wrong: 'Pressing **Accept change** believing it also accepts the proposed quantity.', instead: 'Only the date is accepted. If the quantity really changes, cancel the order before receiving anything and create another with the new quantity.' },
    { wrong: 'Paying suppliers and not marking it in StockAI.', instead: 'Press **Mark as paid**. Otherwise the overdue total in the Panel grows without end and no longer tells you whether today’s purchase fits your cash.' },
  ],
  tryIt: [
    { task: 'With the sample data, create Distribuidora Andina in Suppliers (only the name) and in Orders make a **New order** for 40 units of SKU-001 at 8.50.', check: 'The order appears **On the way**, with 40 units and a total value of 340. If SKU-001 had a suggested quantity, its explanation in Inventory says the 40 on their way are already subtracted.' },
    { task: 'On that order press **Log arrival**, type 15 in **Arriving now** and press **Save quantities**.', check: 'The order is **Partial** and the stock of SKU-001 goes up 15. When you open the form again, **Received before** says 15 and **Arriving now** proposes 25.' },
    { task: 'Try to record 30 more units on the same order.', check: 'Nothing is saved: the notice says the quantity exceeds what is pending, which is 25.' },
    { task: 'Open **More actions**, press **Undo reception** and confirm. Then press **Cancel order**.', check: 'The stock goes down 15 and the order goes through **On the way** and then **Cancelled**. With the **Cancelled** filter you find it, and it has the **Reopen order** button.' },
    { task: 'Press **Import orders**, download the **CSV template**, open it and add a row with a supplier that does not exist. Choose the file and read the preview without confirming.', check: 'The row appears among the rejected ones with the reason "is not registered", and no order was created in the Orders table.' },
  ],
  faq: [
    { q: 'Can I delete an order?', a: 'No. A saved order is not deleted, so the record of what happened remains. If it was a mistake, use **Cancel order**: it stops counting as on the way and stays under the **Cancelled** filter.' },
    { q: 'Can I change the quantities of an order already created?', a: 'No. Cancel the order, as long as nothing has been received, and create another with the right quantities.' },
    { q: 'Undoing a reception gives me an error because I already sold part of it. What do I do?', a: 'It is on purpose: units that are no longer there cannot be taken out. If the reception was right and what is missing will never come, the other way out is to record the rest with **Everything arrived** and correct the stock right away with a stock count. Keep in mind that the supplier will then look as if they delivered everything.' },
    { q: 'I downloaded the order and sent it from my phone. Why do I not see Mark as paid?', a: 'Because for StockAI the order was not sent. That action and the payments calendar only use orders sent with **Send order** (or with the send in the Panel). It does count as on the way.' },
    { q: 'Can the supplier change my order from their link?', a: 'No. They only see the product, the quantity and the requested date, and they reply. They see no prices, no stock and no other orders. Nothing changes until somebody in your company presses **Accept change**.' },
    { q: 'In which formats do orders come out?', a: 'The supplier gets a PDF. **Download purchase order** in the Panel downloads a CSV, which opens in Excel. **Export to ERP** gives a generic CSV or Excel and the layouts of some systems.' },
  ],
  questions: [
    {
      q: 'Of an order for 200, 150 arrived and the supplier confirms that the other 50 will never come. The 150 are still in your warehouse. How do you stop counting the 50 as on the way?',
      options: [
        'Undo reception, Cancel order and then write in Inventory the 150 that did arrive',
        'Record the arrival again with 0 on the line: that closes the order',
        'Cancel the order directly: the 150 already received are kept',
        'Wait: after 30 days a partial order closes by itself',
      ],
      why: 'An order with received goods cannot be cancelled, and saving smaller quantities leaves it Partial. First the reception is undone, then the order is cancelled and last the stock is corrected.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'You received 60 units, sold 15 and want to undo that reception. There are 55 of that product left in the warehouse. What happens?',
      options: [
        'It is refused: 60 are needed and there are 55, and the notice names the product and the warehouse',
        'It is undone and the stock is left at 0',
        'It is undone and the stock is left at minus 5',
        'It is undone for 55 units only',
      ],
      why: 'Undo gives back every unit the order added, or none. Since there are not enough, StockAI does not touch the stock or what it learned, and tells you what is short.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'In a manual order you typed the code T-1O, with the letter O, instead of T-10. What happens?',
      options: [
        'The order is created with that code; when you receive it, the stock would go into a new product called T-1O',
        'StockAI corrects the code because it looks like T-10',
        'The Create order button stays disabled until the code exists',
        'The order is created, but that line is dropped',
      ],
      why: 'A manual order accepts any code. Importing from a file does reject products that do not exist. Check the codes before creating the order.',
      more: '/docs/tutorial-compras/pedidos',
    },
    {
      q: 'You downloaded the order from the Panel and sent it to the supplier from your own WhatsApp. What does StockAI know about it?',
      options: [
        'That its units are on the way, but not that it was sent: it does not enter the payments calendar',
        'Nothing, until you record the arrival',
        'That it was sent, because the file was downloaded',
        'That it is paid, because it left the system',
      ],
      why: 'Every saved order counts as on the way. The payments calendar and Mark as paid use only orders sent from StockAI.',
      more: '/docs/conceptos/en-camino',
    },
    {
      q: 'An order has two lines from the same supplier and the estimated date has passed. The supplier proposes another date for both, and you accept only the one for the first line. Is it still late?',
      options: [
        'Yes: the line you did not accept keeps the date that has passed',
        'No: accepting one line is enough to move the whole order',
        'No: the supplier reply already moves the date',
        'Yes, and it will be late forever',
      ],
      why: 'Each line keeps its estimated date until you accept its change, and the order is expected on the nearest one. That way, accepting a delay on one line does not hide another that should already be there.',
      more: '/docs/tutorial-acceso-y-portales/portal-del-proveedor',
    },
    {
      q: 'Your supplier delivered on Monday, but you recorded it on Thursday. What effect does that have?',
      options: [
        'StockAI learns three extra days: it uses the moment you recorded it',
        'None: StockAI uses the date the supplier confirmed',
        'None: you can type the real date in the form',
        'The delivery does not count for learning because it is late',
      ],
      why: 'The arrival form does not ask for a date: it saves the moment of recording. Recording on the same day is what keeps the lead time honest.',
      more: '/docs/conceptos/tiempo-de-entrega-aprendido',
    },
  ],
}
