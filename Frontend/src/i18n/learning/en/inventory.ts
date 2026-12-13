import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Choose the right way to load stock: one row, the quick editor, a file, a stock count or a sync.",
    "Know what StockAI does when a product is missing its stock, its cost or its lead time.",
    "Prepare a stock file and review its preview without surprises.",
    "Recognize where each value came from (yours, your file, a rule, learned or estimated) and what counts as on its way.",
    "Count the warehouse, log stock-outs, undo a wrong upload and understand the safety brake of a sync.",
  ],
  sections: [
    {
      title: "The three facts that drive the suggestion",
      body: [
        "The forecast says how much you will sell. To tell you what to order, StockAI needs three more facts about each product: the stock (the units you hold today, without what is on its way), the lead time (how many days pass from placing the order until the goods are in your warehouse) and the cost (what you pay per unit, not your sale price).",
        "Without recorded stock, the product stays in **No data**: there is no signal and no quantity. Without a lead time there is a signal, but it is calculated on an assumed 15 days and marked as estimated. Without a cost, the signal and the quantity are calculated the same way, but the product is left out of everything measured in money, such as **Inventory value**.",
        "Zero and \"no record\" are not the same. Zero means \"I counted it and there is none\": if the product sells, StockAI asks for it urgently. No record means \"nobody has told me\".",
      ],
      warn: "Do not load zeros to fill gaps. An invented zero puts the product in **Order NOW** even when your shelf is full.",
    },
    {
      title: "Loading by hand: one row or many",
      body: [
        "For one product, open **Inventory**, the **All products** tab, and press the pencil (**Edit**). There you change the name, category, unit, barcode, stock, supplier, delivery days, minimum per order, prices and the service level (the \"Safety against running out\": how protected you want to be against a shortage).",
        "For many rows use **Update stock**. It is a table with three fields per product: **Current stock**, **Delivery days** and **Provider**.",
      ],
      steps: [
        "In **Inventory**, press **Update stock** (analysts and administrators see it).",
        "Type the values. An amber dot marks each row with unsaved changes.",
        "Press Enter to save that row and move to the next one, or Esc to discard it.",
        "To save everything together, press **Save N changes**. If there are several pages, what you changed on the others is saved too.",
        "Go back to **All products** and confirm that the signal and the coverage changed as you expected.",
      ],
      tip: "The form of a row comes filled with the values in use, even the learned or assumed ones. What you do not touch is not saved as yours.",
      warn: "The trash can (**Delete**) removes the stock record of the product in every warehouse and cannot be undone. The product stays in the forecast, but goes back to **No data**.",
    },
    {
      title: "Loading with a CSV or Excel file",
      body: [
        "In **More actions → Import stock (CSV)**, or in **Set up inventory**, you upload the file exactly as your system exports it (.csv, .txt, .xlsx, .xlsm or .xls). Only the product code is required. StockAI recognizes names such as Codigo, Existencia, Costo Unitario or Lead time, with or without accents, and comma or semicolon separators. We call those equivalent names aliases.",
        "Before anything is written you see the preview: which column was read as which field, how many rows are ready, how many have problems and the first rows exactly as they would be saved. An import only adds and updates: a product that is not in the file stays as it was.",
        "If the same product appears twice for the same warehouse, the two rows are merged into one and, when both carry the same field, the value of the last one stays.",
      ],
      steps: [
        "Press **Choose file**.",
        "Review **This is how we read your columns**. Correct the wrong one or choose **Do not import**.",
        "If the file writes numbers like 1.250, answer what the dot means. Without an answer you cannot import.",
        "Decide whether to tick **Do not overwrite what I corrected by hand**.",
        "Look at **Rows ready to import** and **Rows with problems left out**, and press **Import (N)**.",
      ],
      tip: "**Do not overwrite what I corrected by hand** protects the lead time, cost, minimum order and service level you typed, and in text fields such as supplier or category it only fills what is empty. Stock is always refreshed: that is what the upload is for.",
      warn: "A new product that comes in with a file that has no stock column is created with stock 0. If it sells, it will show up in **Order NOW**.",
    },
    {
      title: "Set up inventory: start with the money",
      body: [
        "**Set up inventory** (in **More actions**) ranks the products that are missing something by what it will cost you to replace their sales of the next 30 days. The bar measures money, not rows: completing the first few usually covers most of this month's purchase.",
        "If a product has no cost, StockAI ranks it with your sale price, and if that is missing too, with a cost estimated from the others. Each row says which one it used.",
        "The same screen holds the **Stock signal rules** (from when Order NOW lights up and from when there is too much) and the **Service level by ABC class**. Class A is the products that add up to 80% of your demand value, B reaches 95% and C is the rest. The suggestion is 98% for A, 95% for B and 90% for C.",
      ],
      steps: [
        "In **Start with these**, type what is missing in Stock, Cost or Lead time (days) of the first row.",
        "Press **Save** on that row.",
        "Keep going down until **Cumulative** gets close to 80%.",
        "If you want, press **Apply** on a service level class. Only products that use the factory value change; the ones with a level somebody set are not touched.",
      ],
    },
    {
      title: "Where each number came from",
      body: [
        "For the lead time, StockAI takes the first one that exists in this list: the one learned from that supplier's real deliveries (from 3 complete receptions), the one you typed on the product or your file carried, the one on the supplier's card and, if there is none, 15 days.",
        "Open ▶ (**See how this was calculated**) on a row and look at **Values behind this order**. Each value carries its origin: you set it, from your file, rule, learned from your deliveries or estimated. \"Estimated\" means we chose the number because you have not given us yours yet.",
        "The minimum order (**MOQ**) is a floor: if you need 60 and the minimum is 100, the suggestion is 100. It is not a multiple: if you need 150 with a minimum of 100, the suggestion is 150.",
      ],
      tip: "If one supplier ships 200 products, type the lead time once on the supplier's card in **Suppliers**. It applies to all the products that have no value of their own.",
    },
    {
      title: "On its way: what you already ordered",
      body: [
        "The suggested quantity is the reorder point (what you sell while the order arrives, plus the safety buffer) minus your stock and minus what is already on its way. Without that last subtraction it would ask you for the same units every day until the truck arrived.",
        "Every line of an open order counts as on its way, minus what was already received. It does not matter whether you sent it from StockAI or downloaded it and sent it yourself. An order marked **Did not arrive** still counts: it means \"not yet\", not \"never\". Only cancelling it takes it out. With several warehouses, transfers in transit count for the destination warehouse.",
      ],
      tip: "If a product seems to ask for too little, open **Orders** and look for an old order nobody received or cancelled. It is subtracting units that may never come.",
    },
    {
      title: "Counting, logging stock-outs and expired goods",
      body: [
        "The **Stock count** walks one warehouse with your phone, a barcode reader or by typing the code. It keeps how much you counted and what the system said at the first scan. When you apply it, it writes the difference onto the stock of that moment, never below zero. Products nobody counted are not touched.",
        "For units that left without being sold use **More actions → Log stock-out**, with its reason: **Breakage / damage**, **Expiry**, **Self-consumption** or **Gift / sample**. Stock drops at once, and you cannot take out more than what is on record.",
        "StockAI keeps a single quantity per product and warehouse. It does not track lots or expiry dates: if your system keeps them apart, the sync can add those rows into one quantity.",
      ],
      steps: [
        "Press **Start counting** (you can type a category in **Only this category (optional)**).",
        "Scan or type each code and the quantity, and press **Next**.",
        "Press **Finish** and review **Surplus**, **Shortfall** and **Net effect**.",
        "Untick what does not add up and press **Apply all differences** or **Apply the N selected**.",
      ],
      warn: "A count is applied only once. What you leave unticked cannot be applied later: it would take another count.",
    },
    {
      title: "Syncing, clearing and undoing",
      body: [
        "In **Inventory sync** the stock updates by itself. There are three sources: a database that StockAI reads (read-only), your system sending the data, or an SFTP or S3 folder where your ERP leaves a file. A new sync stays off until you review its **Preview (dry run)** and press **Turn on**; with a folder, the first file waits for you to confirm it.",
        "For the fields a sync brings, the source wins: if you correct one by hand, the screen warns you and the next sync replaces it. In **Inventory**, the label **Data as of …** says how current the stock is and **Refresh now** asks for a run.",
        "The safety brake stops a run without changing anything if the source comes empty or if something changed too much at once. By default: more than 20% of the known products vanish, fewer than half the rows of the last run arrive, more than 50% of the rows are rejected, or more than 20% of the quantities change by more than 10 times (this last rule needs at least 20 products to compare).",
        "If you uploaded the wrong file, an administrator with a verified email can use **Clear stock**, inside **Update stock**. It removes the stock and product data of every warehouse, does not touch sales, forecasts, orders or suppliers, and can be undone once with **Undo**.",
      ],
      warn: "When you undo, what you uploaded afterwards wins: only the rows that no longer existed come back.",
    },
  ],
  examples: [
    {
      title: "One extra zero changes the decision",
      situation:
        "Ground coffee: 12 sold per day, the supplier takes 10 days and you order from it every 7. Your minimum stock is 30 and sales barely vary, so the safety buffer is that minimum. There are 40 on the way and the minimum order is 48. There are 50 in the warehouse, but somebody typed 500.",
      table: {
        head: ["", "With 50 (real)", "With 500 (mistyped)"],
        rows: [
          ["Reorder point (12 × 17 + 30)", "234", "234"],
          ["Coverage ((stock + on the way) ÷ 12)", "7.5 days", "45 days"],
          ["Signal", "Order soon (under 19.5 days)", "Overstock (39 days or more)"],
          ["Suggested quantity", "144", "0"],
        ],
      },
      steps: [
        "The reorder point covers the delivery and the next order: 12 × (10 + 7) = 204 units, plus the buffer of 30, makes 234, or 19.5 days of sales.",
        "Coverage counts what is on hand and what is on the way: (50 + 40) ÷ 12 = 7.5 days. Order NOW lights up below half the lead time (10 × 0.5 = 5 days): not the case. It is below 19.5: Order soon.",
        "The quantity is 234 − 50 − 40 = 144. Since 144 is above the minimum of 48, it stays at 144.",
        "Overstock starts at the larger of 3 times the lead time (30 days) and twice the reorder point (2 × 19.5 = 39 days): 39 days. With 500 there are (500 + 40) ÷ 12 = 45.",
      ],
      result: "One extra digit turned an order of 144 units into \"order nothing\". Correcting that cell in **Update stock** brings back the right signal.",
    },
    {
      title: "An assumed 15 days against a real 45",
      situation:
        "An importer sells 8 per day of a spare part and holds 200. Sales vary by 3 units per day and the service level is 95% (factor 1.645). The supplier takes 45 days, but nobody loaded it. The supplier has no variability and no order cadence set, so StockAI assumes you order from it every 7 days.",
      table: {
        head: ["", "With 15 days (estimated)", "With 45 days (real)"],
        rows: [
          ["Days to cover (lead time + 7)", "15 + 7 = 22", "45 + 7 = 52"],
          ["Sales in those days", "8 × 22 = 176", "8 × 52 = 416"],
          ["Buffer (1.645 × 3 × √days)", "23.15", "35.59"],
          ["Reorder point", "199.15", "451.59"],
          ["Coverage", "25 days", "25 days"],
          ["Signal", "OK", "Order soon"],
          ["Suggested quantity", "0", "252"],
        ],
      },
      steps: [
        "With 15 days: 199.15 ÷ 8 = 24.9 days. The coverage of 25 is just above it, and overstock only starts at 49.8 (twice the reorder point, which is more than the 45 of three lead times). The signal is OK.",
        "With 45 days: Order NOW would be under 22.5 days. There are 25, so no. But the reorder point equals 451.59 ÷ 8 = 56.4 days, and 25 is below it: Order soon.",
        "Quantity: 451.59 − 200 = 251.59. It is rounded up to 252 units.",
      ],
      result: "With the assumed figure, the screen said there was nothing to order. With the real figure 252 units are missing.",
    },
    {
      title: "A count with a reception in the middle",
      situation:
        "You count four products. While you finish, a reception of 60 units of product A is recorded.",
      table: {
        head: ["Product", "System at the scan", "Counted", "Difference", "Cost", "Value"],
        rows: [
          ["A", "95", "88", "−7", "$4.50", "−$31.50"],
          ["B", "36", "40", "+4", "$2.00", "+$8.00"],
          ["C", "12", "12", "0", "$1.00", "$0.00"],
          ["D", "9", "5", "−4", "No cost", "Left out"],
        ],
      },
      steps: [
        "Surplus: 4 units, $8.00. Shortfall: 7 + 4 = 11 units, $31.50 (D adds no money because it has no cost).",
        "Net effect: 8.00 − 31.50 = −$23.50.",
        "A had 95 and 60 came in: now there are 155. Applying writes the difference: 155 − 7 = 148.",
      ],
      result: "A ends at 148 and the reception is respected. If the count replaced the number, A would end at 88 and the 60 units received would vanish.",
    },
    {
      title: "What the dot means in 1.250",
      situation:
        "Your file carries stock written as \"1.250\" and \"2.400\" with a cost of 3 per unit. The importer asks what the dot means before writing anything.",
      table: {
        head: ["Cell", "If the dot is a decimal point", "If it separates thousands"],
        rows: [
          ["1.250", "1.25 units", "1250 units"],
          ["2.400", "2.4 units", "2400 units"],
          ["Value at cost 3", "3.75 + 7.20 = 10.95", "3750 + 7200 = 10950"],
        ],
      },
      steps: [
        "Look at a product you know: do you have 1250 units or one and a quarter?",
        "Choose the right reading: each option shows the number it would give.",
        "Confirm and press **Import (N)**.",
      ],
      result: "The difference is a thousand times. With the wrong reading almost your whole catalog would be left with a few units and move to **Order NOW**.",
    },
  ],
  cases: [
    {
      title: "The first load of a hardware store",
      business: "Hardware store with 1 warehouse and 820 products (Pro plan)",
      situation:
        "They already uploaded their sales and have a forecast, but the traffic light says **No data** on almost everything. Their system exports a semicolon CSV with Código, Descripción, Existencia and Ultimo Costo.",
      steps: [
        "They open **More actions → Import stock (CSV)** and choose the file without changing it.",
        "In **This is how we read your columns** they see that Existencia was read as **Current stock** and Ultimo Costo as **Cost**. That is right.",
        "The preview says 808 rows ready and 12 with problems: they carry text where a number goes. They import the 808.",
        "They correct the 12 in their system and upload only those again.",
        "They go to **Set up inventory** and, from top to bottom, fill in the lead time of the products that move the most money.",
      ],
      outcome:
        "All 820 products have stock and cost. The lead times still missing show as estimated, and the team knows which ones they are because the screen marks them.",
    },
    {
      title: "The expired goods of a pharmacy",
      business: "Neighborhood pharmacy, 1 warehouse, 2 users (free plan)",
      situation:
        "Every month they pull expired products. They took them off the shelf but not out of the system, so the traffic light believed they were still there.",
      steps: [
        "They find 14 expired creams with a cost of $6.50.",
        "In **Inventory**, **More actions → Log stock-out**, they choose the product, quantity 14 and the reason **Expiry**. The screen shows the estimated cost: $91.00.",
        "To review the rest of the category they run a **Stock count** with **Only this category (optional)**: Dermatology.",
        "They apply the differences they understand and leave unticked two they want to look at again.",
      ],
      outcome:
        "Stock drops by 14 units with its reason and $91.00 of cost on record. For the two lines they did not apply, they run another count the next day. They keep tracking expiry dates in their own system, because StockAI does not store them.",
    },
    {
      title: "The brake that prevented a disaster",
      business: "Grocery wholesaler with its ERP connected through a database",
      situation:
        "One morning the sync shows **Stopped by the brake**. Somebody in IT changed the view StockAI reads and now it only brings products that moved this month.",
      steps: [
        "They open **Inventory sync** and read the reason: of 2000 known products, 620 vanished.",
        "They do the math: 620 ÷ 2000 = 31%, above the 20% maximum. Nothing changed in their inventory.",
        "They fix the view in their database.",
        "They press **Preview (dry run)** and confirm that the 2000 are back.",
        "They press **Sync now**.",
      ],
      outcome:
        "The stock was never wrong. They did not use **Apply anyway, once**, because the change was not real: it was an error in the source.",
    },
    {
      title: "The lead time of a parts importer",
      business: "Auto parts, 300 products from the same supplier abroad",
      situation:
        "All of them showed an estimated 15 days. The supplier takes 45. For 12 products the buyer had already typed 60 by hand because they come by another route.",
      steps: [
        "In **Suppliers** they type 45 in the lead time of the card.",
        "In **Inventory** they open ▶ on several products and check **Values behind this order**.",
        "They see 45 days with the origin \"rule\" on the 288 that had no value of their own.",
        "They see 60 days with \"you set it\" on the 12 special ones.",
      ],
      outcome:
        "With a single figure they corrected 288 products without touching the 12 special ones. When they record 3 complete receptions from that supplier, the real average will replace both numbers.",
    },
    {
      title: "Last year's file",
      business: "Bakery with ingredients and resale products",
      situation:
        "By mistake they imported an old list of 140 products. Eight are no longer sold, and the quantities were from the year before.",
      steps: [
        "The administrator opens **Update stock** and presses **Clear stock**.",
        "They read what is removed and what is not, type the company's name and confirm. The screen says 140 rows were removed.",
        "They upload the right file, with 132 products.",
        "Somebody suggests pressing **Undo** \"just in case\". The administrator explains what would happen: the 8 discontinued ones would come back and the 132 new ones would stay as they are.",
      ],
      outcome:
        "They did not undo it. The inventory ended with the 132 right products and without the 8 old ones. Sales, forecasts, orders and suppliers were never touched.",
    },
  ],
  mistakes: [
    { wrong: "Typing zero for the products you have not counted yet.", instead: "Leave them with no record or count them. Zero means there is none, and asks for it urgently." },
    { wrong: "Loading as stock what is about to arrive.", instead: "Load only what is physically there. What you ordered is subtracted on its own as on its way while the order stays open." },
    { wrong: "Putting the sale price in the cost column.", instead: "The cost is what you pay. With the sale price, the warehouse value and the priority order come out inflated." },
    { wrong: "Correcting by hand every day a value that a sync brings.", instead: "Correct it at the source. The next sync replaces your change." },
    { wrong: "Pressing Apply anyway, once every time the brake appears.", instead: "Read the reason and check the source. Use it only when the change is real, for example if you cleaned up the catalog." },
    { wrong: "Using the trash can to \"clean\" a product and load it again.", instead: "Edit the value that is wrong. Delete removes the record in every warehouse and cannot be undone." },
  ],
  tryIt: [
    {
      task: "With the sample data, in **All products** write down the coverage of SKU-001 (Aceite de Oliva 1L). In **Update stock** change its stock from 100 to 600 and save.",
      check: "The coverage is multiplied by six and it leaves **Order NOW**. Put 100 back when you finish.",
    },
    {
      task: "Choose a product in **Order soon**, open ▶ (**See how this was calculated**) and redo the math with a pencil: reorder point minus stock minus on its way.",
      check: "You reach the same number before the minimum. If the final quantity is larger, the minimum order raised it.",
    },
    {
      task: "Change the delivery days of SKU-003 (Leche Entera 1L) from 5 to 30.",
      check: "It moves to **Order NOW**, and in **Values behind this order** the days say \"you set it\". Set it back to 5.",
    },
    {
      task: "Run a **Stock count** of two products by typing their code. On the first one enter one unit less than the system. Before applying, leave and look at **Inventory**.",
      check: "The stock did not change. Go back to the count, press **Finish** and apply: only the first one drops by one unit, and the other products are not touched.",
    },
    {
      task: "Create a CSV with the columns Codigo and Existencia and three sample products. Import it with **More actions → Import stock (CSV)**.",
      check: "The columns are recognized on their own, the preview says 3 rows ready and at the end you see \"Products imported: 3.\". The lead time of those products stays the same.",
    },
  ],
  faq: [
    {
      q: "Does StockAI handle lots and expiry dates?",
      a: "Yes, and it is optional. Enter the product's **shelf life** and, when you receive, the **lot** with its expiry date. StockAI warns you about what is about to expire and trims the purchase to what can sell before it does. If you do not use it, it keeps one quantity per product and warehouse, and expired goods are taken out with **Log stock-out**, reason **Expiry**.",
    },
    {
      q: "Does importing a file delete the products that are not in it?",
      a: "No. The importer adds and updates. To start from scratch there is **Clear stock**, which is only for the administrator and can be undone once.",
    },
    {
      q: "What is the minimum stock for?",
      a: "It is a floor under the safety buffer. If the buffer StockAI calculates is 23.15 and your minimum is 40, 40 is used and the reorder point goes up: 8 × 22 + 40 = 216, instead of 199.15. The signal and the quantity move with it. If the calculated buffer is already above your minimum, the minimum changes nothing.",
    },
    {
      q: "I corrected a quantity and an hour later the old one came back. Why?",
      a: "A sync owns that value and the source wins. Correct the number in your system. The screen warns you before saving.",
    },
    {
      q: "Can stock become negative?",
      a: "No. The forms do not accept negatives, a stock-out cannot exceed what is there, a count never goes below zero and, by default, a sync rejects rows with negative stock.",
    },
    {
      q: "Can my sales file also bring the stock?",
      a: "Yes. If your sales file has stock, lead time, cost or price columns and you assign them, they are loaded during the training. For everyday use the stock file is clearer.",
    },
  ],
  questions: [
    {
      q: "You upload a file with 40 new products. It carries code and cost, but has no stock column. How do those products end up?",
      options: [
        "They are created with stock 0, so the ones that sell will show up in Order NOW",
        "They stay in No data until you count them",
        "They are created with the average stock of the others",
        "The whole file is refused because a column is missing",
      ],
      why: "Only the code is required, and a new row with no stock figure starts at zero. Zero reads as \"there is none\". Add the stock column before importing new products.",
      more: "/docs/tutorial-inventario/configurar-inventario",
    },
    {
      q: "You typed a lead time of 12 days on a product. You import a file that carries stock 80 and 20 days for it, with the box that keeps what you corrected by hand ticked. What remains?",
      options: ["Stock 80 and 12 days", "Stock 80 and 20 days", "The previous stock and 12 days", "The previous stock and 20 days"],
      why: "The box protects the days you typed, but the stock is always refreshed: that is what an import is for.",
      more: "/docs/tutorial-inventario/configurar-inventario",
    },
    {
      q: "A sync brings the stock from your ERP every hour. You see 30 units, count 42 and correct it in StockAI. What will happen?",
      options: [
        "42 is saved, and the next sync puts back whatever the ERP says",
        "StockAI does not let you save the change",
        "The 42 is sent to the ERP",
        "The sync turns itself off to respect your count",
      ],
      why: "For the fields a sync brings, the source wins. The lasting correction is made in the ERP.",
      more: "/docs/tutorial-inventario/sincronizacion",
    },
    {
      q: "The brake stopped a sync: of 500 known products, 150 are no longer in the source. What do you do first?",
      options: [
        "Check the source: stock did not change, and only if the change is real use Apply anyway, once",
        "Apply anyway, because the stock was already left halfway",
        "Clear the stock and start over",
        "Delete the 150 products by hand in Inventory",
      ],
      why: "150 of 500 is 30%, more than the 20% allowed by default. The brake stops without changing anything, so there is time to see whether the source broke or you really cleaned up the catalog.",
      more: "/docs/tutorial-inventario/sincronizacion",
    },
    {
      q: "You put 45 days on the supplier's card. One of its products still shows 20 with the label \"you set it\". Why?",
      options: [
        "Because the value typed on the product wins over the supplier's card",
        "Because the forecast has to be trained again",
        "Because the card only applies to new orders",
        "Because the supplier does not have 3 deliveries yet",
      ],
      why: "The order is: learned from real deliveries, the product's value, the supplier's card and, last, 15 days. If the 20 is no longer valid, change it on the product.",
      more: "/docs/conceptos/tiempo-de-entrega-aprendido",
    },
    {
      q: "An administrator cleared the stock (200 rows). Then 180 products were uploaded, all of them among the ones that were there. Somebody presses Undo. What remains?",
      options: [
        "The 180 new rows as they are, plus the 20 that were missing",
        "The 200 old rows, and the 180 new ones are lost",
        "An inventory with 380 rows",
        "Nothing: after uploading data it can no longer be undone",
      ],
      why: "Undo never overwrites what you uploaded afterwards. Only the rows that no longer existed come back, and it can be used once.",
      more: "/docs/tutorial-inventario/inventario",
    },
  ],
}
