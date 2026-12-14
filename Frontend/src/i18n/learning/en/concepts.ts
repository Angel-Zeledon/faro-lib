import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 30,
  goals: [
    "Work out the reorder point, the cushion and the quantity to order by hand, the way StockAI does, and check it on screen.",
    "Explain where a product's lead time came from and when the learned one replaces it.",
    "Choose a service level per product or per ABC class knowing how much money it adds to the cushion.",
    "Decide whether a bigger quantity is worth a discount, counting what it costs to hold the goods.",
    "Recognize a shortage hidden in the history and keep the forecast from learning it as lack of interest.",
  ],
  sections: [
    {
      title: "Lead time and its variability",
      body: [
        "The **lead time** is the days between placing the order and the goods being in your warehouse. StockAI uses the first one it finds in this list: the one learned from that supplier's receptions; the one you typed on the product; the **Lead time (days)** on the supplier's record; and if there is none, 15 days, marked as an assumption.",
        "It is learned from 3 complete receptions or more. The days between the order and the arrival of the last units are averaged, giving more weight to recent deliveries: every three receptions back, the weight is halved. That way a supplier that has started taking longer shows up soon, and a single odd delivery does not rewrite everything. The result is rounded to whole days. Evidence outranks what was declared: if the supplier promises 7 and arrives in 12, planning uses 12.",
        "The **variability** is how much that time changes from one delivery to the next. It comes from the same receptions. With fewer than 3, **Variability (days)** on the supplier's record is used. If there is none, no variability is assumed and the cushion only covers changes in sales.",
      ],
      tip: "In **Suppliers**, the learning column says where each one stands: how many deliveries are recorded and how many are missing for the lead time to adjust on its own.",
    },
    {
      title: "Coverage and reorder point",
      body: [
        "**Coverage** is calculated on your position, which is the current stock plus what is on the way and arrives within the lead time and the order frequency, divided by the expected sales per period. The expected sales are the average of the forecast during the lead time, with the events and adjustments that fall there.",
        "The **reorder point** is the level at which it is time to order: sales per day × (lead time + order frequency) + safety stock. The **order frequency** is how often you order from that supplier, and it is typed on its record, in **Order frequency (days)**. It is part of the sum because today's order has to last until the next one arrives. If you leave it empty, StockAI uses the one it learned from your orders with that supplier (with 3 or more) and, if there is none, assumes 7 days, the weekly cycle, and labels it as an assumption.",
        "If your account calculates by week or by month, StockAI converts the days to that unit before multiplying: 14 days are 2 weeks. So when you do the sum by hand, use the same unit throughout.",
      ],
      warn: "If you order from a supplier every 15 days and do not type the frequency, StockAI assumes 7 and the suggested quantity falls 8 days of sales short.",
    },
    {
      title: "Safety stock and service level",
      body: [
        "The **safety stock** (or cushion) is what you hold extra for two surprises: selling more than expected and the supplier being late. The formula is z × √(T × σd² + d² × σT²). T is lead time plus order frequency, σd (sigma) is how much sales vary per day, d is sales per day, σT is the variability of the lead time and z is a number that depends on the service level.",
        "The **service level** is the safety of not running out while you wait for the order. The factory value is 95%. z is 1.282 for 90%, 1.645 for 95%, 1.881 for 97% and 2.326 for 99%. Each extra point costs more than the one before. By default the percentage is per order cycle: 95% means running out in 1 cycle out of 20. The company can measure it as **units served (fill rate)** instead, that is, shipping 95 of every 100 units asked for, and then a smaller cushion is usually enough; it is chosen in **Inventory**, under \"What your service level means\".",
        "When the engine could measure the forecast's real errors over the lead time, that measured cushion replaces the sales part of the formula. The supplier part is still added. The screen makes it clear: the cushion comes from the real errors and not from the standard formula.",
      ],
      tip: "The two parts are combined with squares, not added. So if one is much larger, the other barely weighs: reducing the supplier's variability can lower the cushion more than fine-tuning the forecast.",
    },
    {
      title: "The five signals, with their exact rule",
      body: [
        "**Order NOW**: coverage is less than 0.5 times the lead time. **Order soon**: coverage does not go above the reorder point expressed in days. **Overstock**: coverage reaches the greater of 3 times the lead time or 2 times the reorder point in days. **OK**: everything in between. **No data**: the stock or the forecast is missing.",
        "The numbers 0.5 and 3 are changed in **Set up inventory**, in **Stock signal rules**, for the whole company or for one supplier. The first accepts 0.1 to 0.95 and the second 1.5 to 12. Before saving you see how many products would change signal. **Order soon** is not configurable: to be warned earlier, you raise the service level.",
        "Two special cases: a product with stock and no forecast sales is **Overstock**, and one with no stock and no sales is **OK**, because there is nothing to order and nothing sitting still.",
      ],
      warn: "The signal looks at your position: what you have plus what is on the way and arrives within the lead time and the order frequency. An order that arrives later does not count yet, and one that is already coming in time stops you from ordering the same thing twice. Record the arrival when it happens.",
    },
    {
      title: "How much to order: minimum, cases and what is on the way",
      body: [
        "Quantity = reorder point - current stock - on the way, never below zero, rounded up to whole units. **On the way** is what was ordered on open orders minus what was already received, plus transfers between warehouses heading there. Only **Order NOW** and **Order soon** carry a quantity.",
        "The **minimum order** (MOQ) is a floor. If 520 are needed and the minimum is 500, 520 are suggested, not 1,000. If 13 are needed and the minimum is 60, 60 are suggested. A supplier that only sells closed cases is something else: it is noted in **Units per case** on the product and the quantity is rounded up to whole cases, after the minimum is applied. If you need 37 and a box holds 24, 48 is suggested: two cases. The **Constrained plan** in the **Purchasing Panel** respects them too when it adjusts everything together.",
        "StockAI does not calculate the economic order quantity (EOQ), a textbook formula that looks for the quantity balancing the cost of placing orders with the cost of holding them. It orders what it takes to get back to the reorder point and, if there are quantity discounts, it evaluates separately whether to go up.",
      ],
      tip: "To redo the sum, open the product's row in **Inventory** and read **How this recommendation was calculated**: the steps are in the same order as this lesson.",
    },
    {
      title: "ABC and XYZ: not every product deserves the same",
      body: [
        "The **ABC** class sorts products by the money they move: sales per day × cost. They are added from largest to smallest. They are A while the running total before them is under 80%, B while it is under 95% and C the rest. A product with no cost on record enters as if it cost 1, so it can land in a class it should not be in.",
        "The **XYZ** class measures how predictable sales are with the coefficient of variation: the standard deviation (how far sales stray from their average) divided by that average. X is under 0.5, Y under 1.0 and Z from 1.0. An AZ moves a lot of money and is hard to predict: it is the one that deserves the most attention.",
        "In **Set up inventory**, **Service level by ABC class**, StockAI suggests 98% for A, 95% for B and 90% for C. Nothing changes until you press **Apply**, and it only touches the products that use the factory value.",
      ],
      warn: "A product that later changes class keeps the level you applied. Review the classes now and then: a product that went from A to C keeps its large cushion.",
    },
    {
      title: "Overstock, money not moving and quantity discounts",
      body: [
        "Holding goods costs money: cash is tied up, they take space and they can expire. StockAI uses 20% of the value per year as the cost of holding if the company did not set another one. With that number it evaluates discounts: in the **Purchasing Panel**, **Worth increasing the quantity** appears when the saving is more than what it costs to hold the extra units.",
        "The saving is new quantity × (current price - discounted price). The cost of holding the extra units is extra units × (2 × stock on arrival + new quantity) ÷ (2 × sales per day) × discounted price × 20% ÷ 365. It is not recommended if coverage would go past the smaller of 3 times the lead time or 90 days, nor if the net saving is under 1% of the order.",
        "**Money not moving**, in **Analysis** in **Inventory**, looks at something else: products whose stock has not fallen for 90 days or more, according to the real record. It can include products in **OK**. The ones with no cost are left out of the total.",
      ],
      tip: "Price breaks are loaded in **Suppliers**, in **Price breaks**. With no breaks loaded, there is nothing to evaluate.",
    },
    {
      title: "Lost sales and shortages hidden in the history",
      body: [
        "A sales file records what was sold, not what people wanted to buy. If the product was out of stock, that day shows zero. The forecast reads it as lack of interest, suggests less, the product runs out again and the mistake feeds itself.",
        "If your file brings the inventory and you point to it when confirming columns, StockAI finds the days with zero stock and raises those sales to what the series had been selling, based on the recent level and the day of the week. It never lowers a sale and does not raise it above 3 times the level. It needs at least 14 periods without a shortage per product. It tells you in the run's notices, under **We corrected automatically**. Without that column it cannot tell a day with no sales from a day with no product, and it says so when checking the file.",
        "**Cost of ignoring** (in **Analysis**) looks at the products the traffic light flagged to order and that you did not order within the margin (14 days from the factory). It only speaks of a stockout if the stock was really seen at zero, and it estimates: sales per day × days out of stock, times today's sale price. Five days without a product that sells 12 per day at 7 are 60 units and 420.",
      ],
      warn: "A lost sale leaves no record in your system. If somebody asks for a product that is out of stock, write it down: it is information no screen can rebuild.",
    },
  ],
  examples: [
    {
      title: "Reorder point and quantity, step by step",
      situation: "A product sells 20 per day and those sales vary by 6 per day. The supplier takes 12 days, with a variability of 2. You order every 7 days. Service level 95%. There are 250 in stock and 60 on the way, arriving within that window. The minimum order is 1.",
      table: {
        head: ["Piece", "Sum", "Result"],
        rows: [
          ["Days to cover", "12 + 7", "19"],
          ["Sales over those days", "20 × 19", "380"],
          ["Sales part", "19 × 6²", "684"],
          ["Supplier part", "20² × 2²", "1,600"],
          ["Cushion", "1.645 × √2,284", "78.62"],
          ["Reorder point", "380 + 78.62", "458.62"],
        ],
      },
      steps: [
        "Square root of 2,284: 47.79. Times 1.645: 78.62.",
        "Quantity: 458.62 - 250 - 60 = 148.62.",
        "It is rounded up: 149.",
        "Position: 250 + 60 = 310 units. Coverage: 310 ÷ 20 = 15.5 days. The reorder point in days is 458.62 ÷ 20 = 22.9 and half the lead time is 6.",
        "15.5 is not less than 6 and it is less than 22.9.",
      ],
      result: "Signal **Order soon**, quantity 149. The supplier drives the cushion: its part (1,600) weighs more than twice the sales part (684).",
    },
    {
      title: "What it costs to raise the service level",
      situation: "The same product, with a combined variation of 47.79 units and a cost of 5 per unit. How much money does the cushion take at each level?",
      table: {
        head: ["Level", "z", "Cushion (units)", "Money in the cushion"],
        rows: [
          ["90%", "1.282", "61.27", "306.35"],
          ["95%", "1.645", "78.62", "393.10"],
          ["97%", "1.881", "89.90", "449.50"],
          ["99%", "2.326", "111.16", "555.80"],
        ],
      },
      steps: [
        "Cushion = z × 47.79.",
        "Money = cushion × 5.",
        "From 90% to 95%: 393.10 - 306.35 = 86.75 for 5 points.",
        "From 97% to 99%: 555.80 - 449.50 = 106.30 for only 2 points.",
      ],
      result: "The last points are the most expensive. That is why 98% or 99% is best kept for the products that really cannot run out.",
    },
    {
      title: "ABC classes of a small hardware store",
      situation: "Six products, with their sales per day and their cost. They are sorted by value and the running total before each one is checked.",
      table: {
        head: ["Product", "Sales × cost", "Share", "Running total before", "Class"],
        rows: [
          ["Cement", "30 × 8 = 240", "48%", "0%", "A"],
          ["Paint", "10 × 12 = 120", "24%", "48%", "A"],
          ["Rebar", "12 × 5 = 60", "12%", "72%", "A"],
          ["Cable", "5 × 10 = 50", "10%", "84%", "B"],
          ["Brush", "10 × 2 = 20", "4%", "94%", "B"],
          ["Screws", "4 × 2.50 = 10", "2%", "98%", "C"],
        ],
      },
      steps: [
        "Total: 240 + 120 + 60 + 50 + 20 + 10 = 500.",
        "Rebar starts at a running total of 72%, under 80%: it is A, even though it brings the total to 84%.",
        "Brush starts at 94%, under 95%: it is B.",
        "Screws start at 98%: they are C.",
      ],
      result: "Three products hold 84% of the value. That is where the high service level goes and where the stock count starts.",
    },
    {
      title: "The discount that is worth it and the one that is not",
      situation: "You order 100 units at 10. The supplier offers 9.50 from 150 and 9.20 from 300. You sell 10 per day, you have 60 in stock and the supplier takes 10 days.",
      table: {
        head: ["Break", "Saving", "Coverage", "Limit", "Decision"],
        rows: [
          ["150 at 9.50", "150 × 0.50 = 75", "(60 + 150) ÷ 10 = 21 days", "30 days", "Worth it"],
          ["300 at 9.20", "300 × 0.80 = 240", "(60 + 300) ÷ 10 = 36 days", "30 days", "No: too much"],
        ],
      },
      steps: [
        "Limit: the smaller of 3 × 10 = 30 days and 90 days, that is 30.",
        "Stock when it arrives: 60 - 10 × 10 is negative, so it counts as 0.",
        "Cost of holding the 50 extra: 50 × (0 + 150) ÷ (2 × 10) = 375 unit-days; × 9.50 × 20% ÷ 365 = 1.95.",
        "Net saving: 75 - 1.95 = 73.05, more than 1% of 1,425 (14.25).",
        "Extra cash out today: 150 × 9.50 - 100 × 10 = 425.",
      ],
      result: "Going up to 150 is worth it if you can pay 425 more today. The 300 break saves more on paper, but it would leave 36 days of goods and the traffic light would call it overstock.",
    },
  ],
  cases: [
    {
      title: "The medicines that cannot run out",
      business: "Pharmacy with two branches",
      situation: "Everything is at the factory 95%. They want more safety only on what drives the business. For one of those products, the combined variation is 30 units.",
      steps: [
        "They open **Set up inventory** and read **Service level by ABC class**: products and value of each class.",
        "On class A they press **Apply** and confirm 'Apply 98% to class A'.",
        "In **Inventory** they filter by **Class A** and open a row to see the new cushion.",
        "They leave B at 95% and do not touch C yet.",
      ],
      outcome: "For 98% the z is 2.054. That product's cushion goes from 1.645 × 30 = 49.35 to 2.054 × 30 = 61.62, some 12 more units. The ones that already had a level set by hand did not change.",
    },
    {
      title: "The supplier that says seven and takes twelve",
      business: "Beverage distributor",
      situation: "A soft drink sells 40 per day and those sales vary by 10. The supplier's record says 7 days, with no variability. They record three complete arrivals, in this order: 9, 14 and 13 days. There are 500 in stock and nobody typed an order frequency, so StockAI assumes 7 days.",
      steps: [
        "Every time goods arrive, in **Orders** they use **Record arrival** with the complete order.",
        "In **Suppliers** they see the learning reached three deliveries.",
        "In **Inventory** they open the soft drink: the lead time says it was learned.",
        "They talk to the supplier with the three figures in front of them.",
      ],
      outcome: "Average weighted toward the recent ones (13, 14 and 9, newest first): 12.3 days, rounded to 12; variability 2.46. The reorder point goes from 40 × 14 + 61.55 = 621.55 to 40 × 19 + 177.33 = 937.33. With 500 in stock, the signal stays at **Order soon**, but the quantity goes from 122 to 438 units. Before, the order would have gone out short.",
    },
    {
      title: "The season that did not sell",
      business: "Clothing store, three shops",
      situation: "400 jackets at 12 each were left over. The traffic light has them as **Overstock** in one shop and **OK** in another.",
      steps: [
        "In **Inventory** they open **Analysis** and choose **Money not moving**, with a minimum of 90 days without moving.",
        "They read the value sitting still and the days still column, sorted from most money to least.",
        "They check in **Orders** whether there are open orders for that product and cancel the one that is not needed.",
        "They open each shop's view in **Inventory** to see whether StockAI proposes transferring units to another, and they plan the markdown.",
      ],
      outcome: "There are 400 × 12 = 4,800 tied up. At the 20% per year StockAI uses as the cost of holding, that is 960 per year or 80 per month while they do not sell. With that number they decide how big a discount is worth giving.",
    },
    {
      title: "Forty-one needed and a minimum of sixty",
      business: "Veterinary clinic that sells food",
      situation: "A food sells 4 per day, the supplier takes 15 days, you order every 7, the cushion is 15 and there are 62 bags. The supplier's minimum is 60.",
      steps: [
        "In **Inventory** they open the row: reorder point 4 × (15 + 7) + 15 = 103.",
        "They read 'Before rounding': 103 - 62 = 41, and below it the rounding to the supplier minimum: 60.",
        "They work out what happens next: (62 + 60) ÷ 4 = 30.5 days.",
        "They note to ask the supplier for a smaller minimum or a price break.",
      ],
      outcome: "The overstock limit is the greater of 3 × 15 = 45 days and 2 × 25.75 = 51.5 days, that is 51.5. With 30.5 days, the product stays in **OK**: accepting the minimum is reasonable. The purchase is 60 because the minimum is a floor.",
    },
    {
      title: "Four days without rice",
      business: "Small neighborhood supermarket",
      situation: "Rice sells 50 per day, evenly every day. For 4 of the last 28 days there was no product and the file says zero. The supplier takes 10 days. The store's system also exports each day's inventory.",
      steps: [
        "In **My sales** they upload the file and, in the columns step, point to the inventory column.",
        "They train and open **Forecasts**.",
        "They read in the run's notices, under **We corrected automatically**, the out-of-stock days that were corrected.",
        "They compare the new suggestion with the previous one.",
      ],
      outcome: "Without the correction, the average would be 24 × 50 ÷ 28 = 42.86 per day and sales over 10 days, 428.6. With the 4 days corrected it goes back to 50 and to 500. Those are about 71 units the order would have forgotten.",
    },
  ],
  mistakes: [
    {
      wrong: "Setting the service level to 99% for every product just in case.",
      instead: "Use the classes. The last point is the most expensive and the money in the C cushion may be needed in the A products.",
    },
    {
      wrong: "Changing a product's lead time because the supplier was very late once.",
      instead: "Record the arrivals and let it learn. With 3 deliveries, the average and the variability come in on their own.",
    },
    {
      wrong: "Leaving the order frequency empty when you buy every two weeks.",
      instead: "Type it on the supplier's record. Without it, StockAI assumes 7 days and the quantity lasts one week after the delivery, not until the next order.",
    },
    {
      wrong: "Treating the supplier's minimum as a multiple and ordering 1,000 when 520 were needed.",
      instead: "The minimum is a floor. If the supplier only sells closed cases, note the **Units per case** and the suggested quantity rises to whole cases on its own.",
    },
    {
      wrong: "Buying more only because the unit price drops.",
      instead: "Look at the net saving and the coverage. A discount that leaves months of goods is paid with space and tied-up money.",
    },
    {
      wrong: "Confirming columns without pointing to the inventory one when the file has it.",
      instead: "Point to it. It is the only thing that lets StockAI tell a day with no sales from a day with no product.",
    },
  ],
  tryIt: [
    {
      task: "With the sample data, in **Inventory**, tab **All products**, open the row of SKU-009 (Atun en Lata 160g) and redo the breakdown with a calculator.",
      check: "Daily sales × days + cushion - current stock gives what **Before rounding** says, with small differences from decimals. If it comes out under 48, the suggestion is 48, the supplier's minimum.",
    },
    {
      task: "Press **Edit** on SKU-009, change **Safety against running out** to 99% and save. Write down the cushion before and after.",
      check: "The cushion grew and so did the quantity to order. Go back to 95% and the figure returns to what it was.",
    },
    {
      task: "In **Set up inventory**, **Stock signal rules**, change 0.5 to 0.9 in **Order NOW when stock covers less than** and wait for the preview. Do not save.",
      check: "The screen says how many of the 14 products would change signal. Leave without saving: in **Inventory** everything is the same.",
    },
    {
      task: "On the same screen, read **Service level by ABC class** with the sample data.",
      check: "The products of the three classes add up to 14 and the suggested levels are 98%, 95% and 90%. The demand values add up to 100%.",
    },
    {
      task: "Work out whether SKU-004 (Azucar 2kg: 7,000 in stock, 15 days of lead time) should be **Overstock**. Look up its daily sales in the breakdown.",
      check: "7,000 divided by its daily sales gives many more days than 3 × 15 = 45. The signal on screen is **Overstock**.",
    },
  ],
  faq: [
    {
      q: "Why is my product still in Order NOW if I already placed the order?",
      a: "The signal looks at your position: stock plus what is on the way and arrives within the lead time plus the order frequency. If the order is late for that window, or too small to lift the position over the half-lead-time limit, the card stays in **Order NOW**. Once it counts, the card drops to Order soon or OK.",
    },
    {
      q: "Does 95% mean the forecast is right 95% of the time?",
      a: "No. It is the availability target while you wait for an order. How accurate the forecast is gets measured separately, in **Forecast vs. reality**.",
    },
    {
      q: "Why does the lead time say it is estimated?",
      a: "Because nobody entered it and there are not yet 3 complete deliveries from that supplier: 15 days are used. It is chosen long on purpose, because assuming too few days is discovered through a shortage.",
    },
    {
      q: "Can I make Order soon warn earlier?",
      a: "Yes, by raising the product's service level or by noting the real order frequency of the supplier. Both raise the reorder point.",
    },
    {
      q: "An intermittent product has a notice next to its service level. What does it mean?",
      a: "That its cushion could not be measured with confidence and, on products with many zero days, it may not deliver what you ask. Check the quantity before approving. The notice disappears when the engine could calibrate it with your history.",
    },
    {
      q: "Who can change these values?",
      a: "Analysts and administrators edit products, suppliers, signal rules and levels by class. Only an administrator changes whether purchases are calculated by day, week or month. Read only sees everything and changes nothing.",
    },
  ],
  questions: [
    {
      q: "A product sells 8 per day, the supplier takes 10 days, the reorder point is 240 and there are 450 units. With the factory rules, what signal does it have?",
      options: ["OK", "Overstock", "Order soon", "No data"],
      why: "Coverage is 450 ÷ 8 = 56 days. The overstock limit is the greater of 3 × 10 = 30 and 2 × (240 ÷ 8) = 60 days. Since 56 is less than 60 and more than 30 (the reorder point in days), it is OK.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "You recorded two deliveries from a supplier: 20 and 22 days. Its record says 12. Which time are its products calculated with today?",
      options: [
        "With 12, because one more delivery is needed to use what was learned",
        "With 21, because it is the average of the two recorded deliveries",
        "With 15, because it is the factory value when there are differences",
        "With 22, because the latest delivery always wins",
      ],
      why: "The learned time needs 3 complete receptions. With fewer, one odd delivery would change every suggestion for that supplier.",
      more: "/docs/conceptos/tiempo-de-entrega-aprendido",
    },
    {
      q: "You want a critical product to reach Order soon earlier. What do you change?",
      options: [
        "Its service level, which enlarges the cushion and the reorder point",
        "The Order soon multiple in the Stock signal rules",
        "Its minimum order, so that each purchase is larger",
        "Its ABC class, moving it by hand from B to A",
      ],
      why: "Order soon is not a multiple: it lights up at the reorder point. The ABC class is calculated on its own and the minimum order only changes the quantity, not the moment.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "You sell 10 per day, the supplier takes 8 days and you order every 7. The cushion is 20. What is the reorder point?",
      options: ["170", "100", "150", "90"],
      why: "10 × (8 + 7) + 20 = 170. Without adding the 7 days, the order would last until it arrives, but not until the next one does.",
      more: "/docs/conceptos/punto-de-reorden",
    },
    {
      q: "You applied 98% to class A. A month later, a product that was A became C. Which level does it keep?",
      options: [
        "98%, until somebody changes it on the product",
        "90%, because it is the one suggested for class C",
        "95%, because it goes back to the factory value by itself",
        "An average of the levels of the two classes",
      ],
      why: "The applied level becomes your own value. StockAI does not change it when the product changes class, so it pays to review the classes now and then.",
      more: "/docs/tutorial-inventario/configurar-inventario",
    },
    {
      q: "A product was out of stock for a week and your file has no inventory. What does the forecast learn from that week?",
      options: [
        "That there was no interest: sales come out low and it suggests ordering less",
        "That there was a shortage: it detects it by itself from the zeros in a row",
        "Nothing: periods at zero are discarded before training",
        "That sales were equal to the average of the neighboring weeks",
      ],
      why: "Without the inventory column there is no way to tell a day with no sales from a day with no product. With it, StockAI raises those sales to what the series had been selling.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
