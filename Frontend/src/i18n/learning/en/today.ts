import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Say from memory where each traffic-light signal starts and ends.",
    "Redo with a calculator the quantity a card suggests.",
    "Tell the minimum order from whole cases and use each one where it belongs.",
    "Decide what to order first when the money does not cover everything.",
    "Keep a weekly routine that ends in recorded orders and not in loose lists.",
  ],
  sections: [
    {
      title: "What the Panel shows and in what order",
      body: [
        "At the top there are four figures: **Products watched**, **Risk today** (the ones in Order NOW), **This week** (the ones in Order soon) and **Warehouse value**. Below are the cards: first the urgent ones and then this week's. Inside each group they go from most to least money at risk, and each group shows 10 cards at most. If **Risk today** says 23, there are 13 more you do not see here.",
        "The Panel has no filters. To see every product with a given signal, go to **Inventory** and click that signal's box; there you can also search by code, name or supplier and filter by class.",
        "The math uses the stock you loaded and the sales you trained with. If the stock has gone 21 days or more without an update, or the sales are 45 days old or more, you will see **The signal is out of date**. With data like that, having no alerts does not mean everything is fine.",
      ],
      tip: "With the sample data that notice is normal: its sales end on March 31, 2025.",
    },
    {
      title: "The five signals and their exact limits",
      body: [
        "It all starts from three numbers. Coverage is how many days your stock lasts: your position (stock plus what is on the way and arrives in time) divided by forecasted daily sales. Lead time is how many days the supplier takes from the moment you order. The reorder point (the card calls it **When to order**) is the number of units at which you already have to order: what sells while the order travels and until the next one arrives, plus a safety cushion.",
        "**Order NOW**: coverage is less than half of the lead time. **Order soon**: not urgent, but stock is at the reorder point or below. **OK**: above the reorder point and below the overstock limit. **Overstock**: coverage reaches 3 times the lead time or twice the reorder point measured in days, whichever is greater. **No data**: stock or forecast is missing.",
        "Two special cases: a product with no forecasted demand and with stock is **Overstock**; with no demand and no stock it is **OK**, because there is nothing to order.",
      ],
      tip: "The numbers 0.5 and 3 are the factory values. An analyst or administrator can change them for the whole company, for a supplier or for a category under **Stock signal rules**, inside **Set up inventory**. The Order soon limit is not changed there: it is always the reorder point.",
    },
    {
      title: "The quantity, step by step",
      body: [
        "The suggested quantity is what is missing to get back to the reorder point. It only appears on Order NOW and Order soon; on the other signals it is 0. The safety cushion comes from how wrong the forecast has been and from the safety level you asked for (95% unless you chose another). If the supplier's deliveries are irregular, the cushion grows.",
        "The days to cover are the lead time plus the order frequency: the order must last until the next one arrives. The frequency is the one you recorded under **Order frequency (days)**, or the one the app learned from your orders, or 7 days if there is neither (the card flags it as an assumption). The Order NOW limit still looks only at the lead time.",
        "Units on the way (orders and transfers that have not arrived) are subtracted from the quantity and also count in the signal, as long as they arrive within the lead time plus the order frequency: the signal looks at your position, not just the shelf. What arrives after that window changes nothing. That is why a product whose truck lands in time is not painted urgent just because the shelf is empty.",
      ],
      steps: [
        "Daily sales times the days to cover: what is going to sell.",
        "Plus the safety cushion: the result is the reorder point.",
        "Minus current stock and minus what is already on the way.",
        "If the result is 0 or less, there is nothing to order. If it is positive, it is rounded up to whole units.",
        "If the minimum order is greater, it goes up to the minimum.",
      ],
      tip: "In **Inventory**, open a product to see **How this recommendation was calculated**: it is these same steps with your numbers.",
      warn: "If you did not set the lead time, the app assumes 15 days and marks the value as estimated. It is the first thing worth fixing: it moves the signal and the quantity.",
    },
    {
      title: "Minimum order and whole cases are not the same",
      body: [
        "The minimum order (**Minimum per order**, also called MOQ) is a floor: nothing below it is ever suggested, and above it exactly what is needed is suggested. If you need 520 and the minimum is 500, the suggestion is 520, not 1,000.",
        "Whole cases (**Units per case**) are a multiple: if the supplier only sells cases of 24, you cannot order 28. The Panel card already rounds the quantity up to whole cases, after the minimum is applied. What it does not look at is the whole order: that is done by **Constrained plan**, which adjusts all the quantities together to cases, minimums, price breaks, the supplier's minimum order, containers and budget.",
        "The plan is a proposal. It changes nothing until you click **Use these quantities in the cart**; at that moment the products that already have a card take the plan's quantity and enter the cart.",
      ],
      steps: [
        "Click **Compute plan**.",
        "Compare the Panel column with the Plan column and read the Why column.",
        "If you are convinced, click **Use these quantities in the cart**.",
        "Check the cart before generating the order.",
      ],
    },
    {
      title: "When the money does not cover everything: risk and budget",
      body: [
        "**At risk if you wait** is the value of what you could fail to sell: daily sales times the days of lead time your stock does not cover, times the sale price. If there is no price, it uses the cost. If there is neither, it says **Value unknown: no price or cost on file**; that is not zero. With an empty shelf it counts the whole lead time. The card with the highest amount carries **Order first**.",
        "Under **Purchase budget** an analyst or administrator sets an amount for a month, a quarter or a custom range, and for the whole company, a warehouse, a supplier, a category or a cost center. What was received and what is on the way both count. With an active budget, each card shows **Funded within budget**, **Partly funded: budget**, **Deferred: budget** or **Cost unknown**. It is a guide only: it does not change quantities.",
        "The order is fixed: first the Order NOW ones and then the Order soon ones. Inside each group, first those that protect the most money at risk for each unit of money spent. If a line does not fit whole, a part is funded only if it reaches the minimum order and at least a quarter of what was suggested.",
      ],
      warn: "A normal budget warns and lets you through. One with **Hard cap** rejects the order, unless an administrator authorizes it by writing the reason. It also stops it when a line has no cost on file, because it cannot be measured.",
    },
    {
      title: "Working a card",
      body: [
        "Tap the number next to **Order:** to change the quantity; it accepts decimals for products sold by weight. Under **Supplier:** you choose another supplier. When you change either one, the product enters the cart even if you did not click **Approve**.",
        "Changing the supplier on the card does not recalculate the quantity or the lead time: it only changes who the line goes to. If the change is permanent, make it in the product's record in **Inventory**.",
        "**Undo** takes the line out of the cart without judging the suggestion. **Reject** says you did not follow it. They are not the same: use Undo when you tapped the wrong button. **Restore** brings back a rejected one and leaves it approved.",
      ],
      tip: "Read the small notes on the card: **Email or WhatsApp missing** means the order cannot be sent to that supplier by itself, and the one with the clock says they are taking longer than usual.",
    },
    {
      title: "The cart, the order and sending it",
      body: [
        "When you approve, the cart bar appears with the products, the total and, if you have prices, how much the order protects in sales and in margin. The total uses the cost: products with no cost are left out and the bar says how many there are. The cart lives on the screen: if you leave the Panel or reload the page before generating the order, it is lost.",
        "Before generating, check the panels that appear above: the budget notice, **Worth increasing the quantity** (when ordering more lowers the price and really pays off, with **Increase quantity**) and, if you have bills to pay, **Cash available:**, where you write how much money you have and the app says whether the purchase fits with what is already due. With two or more warehouses, choose under **Deliver to** which one it goes to.",
        "**Download purchase order** saves a single order with all the lines, even if they are from several suppliers, and downloads the file. Each card then says which order it is on, and those units count as on the way. After that, **Send to suppliers now** sends each supplier only their lines.",
      ],
      steps: [
        "Approve the cards and check the total.",
        "Deal with the budget notice, the price break and the cash.",
        "Click **Download purchase order**.",
        "If the order needs approval, click **Request approval**. If not, click **Send to suppliers now** or leave it for later in **Orders**.",
      ],
      warn: "A line with no price is valued at the cost on file. If there is no cost either, the order's value is unknown and approval is required if any rule applies to it by warehouse and supplier.",
    },
    {
      title: "A weekly routine that works",
      body: [
        "Signals are recalculated with the stock of each moment, so the Panel works if you look at it often and if stock is up to date. Fifteen minutes three times a week do more than a whole morning once a month.",
        "What is under **More analysis** (suggested purchases, demand peaks, demand changes, recommendations and money tied up) is for when you have time. The suggested purchases there answer another question, covering the whole planning period, and that is why their quantities can differ from the cards. Do not order the same product from both places.",
      ],
      steps: [
        "Monday: confirm the deliveries that arrived (**Confirm**, at the top) and update stock. Without that, the math uses old numbers.",
        "Monday: settle all the urgent ones. Each one ends approved, edited or rejected.",
        "Wednesday: review **This week** and put the lines of the same supplier in one order.",
        "Friday: open **More analysis**, look at the demand peaks and at what is left over, and hold those orders.",
        "Once a month: load the new sales, update the forecast and fix the estimated values with **What to configure first**.",
      ],
      tip: "If another warehouse has more than enough, the Panel suggests moving it before buying it: **Create transfer** costs no money.",
    },
  ],
  examples: [
    {
      title: "A whole card, from coverage to money at risk",
      situation: "A product sells 12 units a day, the supplier takes 10 days, no order frequency is recorded (the app assumes 7), the safety cushion is 30, 45 units are left, nothing is on the way, the minimum order is 1 and it sells at $9.",
      steps: [
        "Coverage: 45 divided by 12 is 3.75 days.",
        "Order NOW limit: half of 10 is 5 days. 3.75 is less than 5, the signal is **Order NOW**.",
        "Days to cover: 10 of lead time plus 7 assumed is 17. Sales in those days: 12 times 17 is 204. Reorder point: 204 + 30 = 234.",
        "Quantity: 234 minus 45 is 189. It is a whole number and above the minimum, so 189 is suggested.",
        "Money at risk: the uncovered days are 10 minus 3.75, that is 6.25. 12 times 6.25 times $9 is $675.",
      ],
      result: "The card says Order NOW, 189 units, and $675 at risk at sale price.",
    },
    {
      title: "The same product with six stock levels",
      situation: "It sells 10 a day, the supplier takes 10 days and the cushion is 40. You order every 7 days. Reorder point: 10 times 17 (10 of lead time and 7 of order frequency) plus 40 is 210 units, which is 21 days. Overstock limit: the greater of 30 days (3 times 10) and 42 days (2 times 21), so 42.",
      table: {
        head: ["Stock", "Coverage (days)", "Signal", "Quantity"],
        rows: [
          ["49", "4.9", "Order NOW", "161"],
          ["50", "5.0", "Order soon", "160"],
          ["209", "20.9", "Order soon", "1"],
          ["211", "21.1", "OK", "0"],
          ["419", "41.9", "OK", "0"],
          ["420", "42.0", "Overstock", "0"],
        ],
      },
      steps: [
        "49: 4.9 is less than 5, half of 10. Quantity: 210 minus 49 is 161.",
        "50: 5.0 is no longer less than 5. It is below the reorder point: Order soon, 160.",
        "209: still below 210. 1 unit is missing.",
        "211: above 210. Nothing is suggested.",
        "419 and 420: the overstock limit is 42 days, and 42.0 is already overstock.",
      ],
      result: "Going from 50 to 49 units changes the urgency but barely the quantity. The signal says when, the quantity says how much.",
    },
    {
      title: "Minimum, whole units and what is already coming",
      situation: "It sells 8.5 a day, the supplier takes 12 days, the order frequency is the assumed 7, the cushion is 25.4 and there are 40 in the warehouse. What is on the way arrives inside the 19-day window and counts as part of the position.",
      table: {
        head: ["On the way", "Minimum", "Before rounding", "Suggested quantity"],
        rows: [
          ["60", "1", "86.9", "87"],
          ["60", "24", "86.9", "87"],
          ["60", "100", "86.9", "100"],
          ["150", "100", "0", "0"],
        ],
      },
      steps: [
        "Days to cover: 12 plus 7 is 19. Sales in those days: 8.5 times 19 is 161.5. Reorder point: 161.5 + 25.4 = 186.9.",
        "With 60 on the way: 186.9 minus 40 minus 60 is 86.9. It rounds up to 87. The position is 100, which is 11.8 days: below the reorder point (22 days), so it is **Order soon**.",
        "With minimum 24: 87 is already above 24. It does not go up to 96, because the minimum is not a multiple.",
        "With minimum 100: 87 does not reach it, it goes up to 100.",
        "With 150 on the way: the position is 190, 22.4 days. 186.9 minus 190 is negative: there is nothing to order and the signal is **OK**.",
      ],
      result: "87, 87, 100 and 0. In the last case what is already on the way covers the reorder point and the card does not even show as pending.",
    },
    {
      title: "$2,000 of budget is left and $2,600 is needed",
      situation: "Three lines. A and B are in Order NOW, C in Order soon. The order comes from the money at risk divided by the cost of the line.",
      table: {
        head: ["Line", "Signal", "Units and cost", "Total cost", "At risk", "Risk divided by cost"],
        rows: [
          ["A", "Order NOW", "120 at $10", "$1,200", "$1,800", "1.5"],
          ["B", "Order NOW", "90 at $10", "$900", "$1,800", "2.0"],
          ["C", "Order soon", "100 at $5", "$500", "$1,000", "2.0"],
        ],
      },
      steps: [
        "First the Order NOW ones. B has 2.0 and A 1.5: B goes, $900. $1,100 is left.",
        "A costs $1,200 and does not fit whole. $1,100 covers 110 units.",
        "A's minimum is 50 and a quarter of 120 is 30. 110 is above both: it is partly funded, $1,100. $0 is left.",
        "C is deferred because the budget ran out, even though it also has 2.0: it is Order soon.",
      ],
      result: "B **Funded within budget**, A **Partly funded: budget** with 110 of 120, C **Deferred: budget**. Total $2,000.",
    },
  ],
  cases: [
    {
      title: "The hardware store that bought out of habit",
      business: "Hardware store, 1 warehouse, 600 products",
      situation: "The owner ordered the same things every Monday. The Panel shows 14 products at risk today and there is money for only a few.",
      steps: [
        "They read the urgent cards from top to bottom: they already come sorted by money at risk.",
        "They open **Why?** on the first ones and find two with stock for 6 days and a lead time estimated at 15. The urgency limit is 7.5, but the supplier actually takes 4.",
        "They fix those days in the supplier's record and go back to the Panel. With 4 days the limit is 2, and 6 is no longer urgent.",
        "They click **Inventory** and the **Order NOW** box to see the ones that did not fit in the 10 cards.",
        "They approve what is urgent and generate the order.",
      ],
      outcome: "The two products with the corrected lead time stop being among the urgent ones, and the money goes to the ones really at risk. The Monday list no longer decides.",
    },
    {
      title: "The pharmacy with closed cases",
      business: "Neighborhood pharmacy with 3 distributors",
      situation: "One distributor only sells cases of 12 and requires a minimum order in money. The Panel's quantities (for example 28) cannot be ordered because the case is not loaded in StockAI yet.",
      steps: [
        "In **Inventory** they record 12 under **Units per case** for those products, and the minimum order in the supplier's record.",
        "In the Panel they open **Constrained plan** and click **Compute plan**.",
        "They read the Why column: **Supplier's minimum order** and what it adjusted.",
        "Back on the cards, the product that was at 28 now says 36, three cases, because two cases are 24 and not enough. The case recorded in step 1 did that.",
        "They click **Use these quantities in the cart** and generate the order.",
      ],
      outcome: "The order goes out in whole cases and reaches the minimum, without doing the math on a separate sheet.",
    },
    {
      title: "The vet distributor that orders every two weeks",
      business: "Veterinary distributor",
      situation: "Its vaccine supplier takes 10 days, but it only orders from them every 14. Between orders it ran out even though it followed the suggestion.",
      steps: [
        "They record 14 under **Order frequency (days)** for the supplier. The app now covers 24 days instead of the 17 it assumed.",
        "A vaccine sells 6 a day, with a cushion of 20: the reorder point is 6 times 24 plus 20, 164 units.",
        "With 90 in the warehouse that is 15 days, more than 5: it is not Order NOW, but it is below 164 and comes out under **This week**.",
        "The quantity is 164 minus 90, 74 units. They approve and send it.",
      ],
      outcome: "Without the frequency recorded, the app assumed 7 days: reorder point 6 times 17 plus 20, 122 units, and it suggested 32. With the real 14 days it asks for 74, what is truly needed to reach the next cycle.",
    },
    {
      title: "Cosmetics with a hard-capped budget",
      business: "Cosmetics store, 2 buyers and one administrator",
      situation: "The administrator set a monthly budget with **Hard cap**. Halfway through the month $800 is left and the cart adds up to $1,050.",
      steps: [
        "The buyer sees above the cart that the order goes $250 over what is left and that only an administrator can approve it.",
        "They look at the labels on the cards: a $300 line says **Deferred: budget**. They take it out with **Undo**.",
        "The cart drops to $750 and fits. They click **Download purchase order**.",
        "For the deferred line, the administrator decides whether it is worth it: if they approve it, they write the reason before generating the order.",
      ],
      outcome: "The urgent purchase goes out the same day, and the exception is decided by the right person, with its reason on record.",
    },
    {
      title: "A beverage distributor before a holiday",
      business: "Beverage distributor, 2 warehouses",
      situation: "A long holiday is coming. The traffic light shows OK for water and sodas, but the buyer knows more will sell.",
      steps: [
        "They open **More analysis** and read the demand peaks: water has a peak in 12 days and the supplier takes 9, so the screen gives a deadline to order.",
        "They see a suggestion to move cases from the other warehouse and click **Create transfer**.",
        "For the rest, they create the order by hand in **Orders** before the deadline.",
        "In the Panel they check that what was ordered shows as on the way, so as not to order it twice.",
      ],
      outcome: "Part of the need is solved without buying, and the order goes out before the traffic light changes color.",
    },
  ],
  mistakes: [
    { wrong: "Treating the minimum order as if it were the case size and raising 520 to 1,000 by hand.", instead: "The minimum is a floor. For cases, record **Units per case**: the card already rounds up to whole cases." },
    { wrong: "Ordering again an urgent card with quantity 0.", instead: "Look at what is on the way: it is already ordered. If that order is not going to arrive, cancel it or record what arrived." },
    { wrong: "Believing that Value unknown means there is no money at risk.", instead: "Load the sale price or the cost. With neither, the line goes last even if it is the most important." },
    { wrong: "Changing the supplier on the card and expecting the quantity to change.", instead: "The card only changes who the line goes to. The lead time is fixed in the product's or the supplier's record." },
    { wrong: "Building the cart in the morning and leaving the Panel to generate it in the afternoon.", instead: "Generate the order in the same visit. It stays saved in **Orders** and you can send it later." },
    { wrong: "Ordering the same thing from a card and from **Convert to PO** under **More analysis**.", instead: "Choose one path per product. The button under More analysis creates the order instantly." },
  ],
  tryIt: [
    {
      task: "With the sample data, open the Panel and count the cards. Then compare with **Products watched**, **Risk today** and **This week**.",
      check: "**Products watched** says 14 and Aceite de Oliva 1L is among the urgent ones. The number of cards in each group matches **Risk today** and **This week**.",
    },
    {
      task: "Open **Why?** on Aceite de Oliva 1L and divide **Current stock** by **Forecasted daily demand**.",
      check: "The result is, apart from rounding, the **Current coverage** (there are 100 units). And it is less than half of the 10 days of lead time: that is why it is Order NOW.",
    },
    {
      task: "Change the quantity of a card by tapping the number next to **Order:**, without clicking **Approve**. Then click **Clear**.",
      check: "When you change the number the cart bar appears. With **Clear** the bar disappears and the card offers **Approve** again.",
    },
    {
      task: "In **Inventory**, open Arroz 5kg and redo **How this recommendation was calculated** with a calculator.",
      check: "Daily sales times days, plus cushion, minus stock, minus what is on the way, gives the **Before rounding** line (there may be a small difference from rounding).",
    },
    {
      task: "Under **Purchase budget** click **New budget**, for the whole company and the current month, with an amount of 500 and no hard cap. Save.",
      check: "At least one card shows **Deferred: budget** or **Partly funded: budget**. No suggested quantity changed.",
    },
  ],
  faq: [
    { q: "Why does an urgent card suggest 0 units?", a: "Because an order or a transfer on the way already covers what is missing. The signal looks at your position (what you have plus what arrives within the lead time plus the order frequency) and the quantity discounts the same. If what is coming covers the reorder point, the card shows OK with 0." },
    { q: "Why does coverage say weeks and not days?", a: "Because your purchases are calculated by week, for example if your file is weekly. The lead time is always shown in days." },
    { q: "Does the app send orders by itself?", a: "No. It saves the order when you generate it and sends it when you ask. With approvals configured, it also waits for someone to approve." },
    { q: "What does the safety against running out percentage do?", a: "The higher it is, the bigger the cushion and the earlier it orders. Raising it on products that cannot run out is better than raising the quantity by hand every week." },
    { q: "Can a read-only user use the Panel?", a: "They can read the cards and **Why?**, but not change quantities, approve or generate orders." },
    { q: "What does the intermittent sales notice mean?", a: "That the product goes many days with no sales and the app cannot promise the safety percentage you chose. Check the quantity with your own judgment before approving." },
  ],
  questions: [
    {
      q: "A product needs 27.4 units and the supplier has a minimum of 24. How much does the card suggest?",
      options: ["28", "48", "24", "27.4"],
      why: "It is rounded up to whole units, 28, and since that is already above the minimum it stays there. The minimum is not a multiple: 48 would be the result if they were cases of 24.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "On a card you change the supplier to one that takes twice as long. What happens to the suggested quantity?",
      options: [
        "It does not change: the line is only redirected to the other supplier and enters the cart",
        "It doubles because the lead time is twice as long",
        "It becomes 0 until you train again",
        "The card rejects itself",
      ],
      why: "The card changes where the line goes, not the math. If the change is permanent, fix the supplier and the days in the product's record, and the signal and the quantity are recalculated.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "The Panel shows nothing urgent, but says the signal is out of date because stock has not changed in 25 days. What do you do?",
      options: [
        "You update the stock before trusting the Panel",
        "Nothing: without alerts there is no risk",
        "You train again with the same sales",
        "You raise the safety level of every product",
      ],
      why: "With stock from 25 days ago the math runs on quantities that have already changed. Having no alerts is not good news, it is missing information.",
      more: "/docs/conceptos/semaforo",
    },
    {
      q: "You are an analyst and your cart goes over a budget with Hard cap. What is the way forward?",
      options: [
        "Take lines out until it fits, or ask an administrator to authorize it with a reason",
        "Generate the order twice, because the second one goes through",
        "Delete the products' cost so they do not add up",
        "Change the supplier of the lines so the cap does not notice",
      ],
      why: "The hard cap rejects the order and only an administrator can authorize it. Removing costs does not help: a line with no cost does not pass a hard cap either, because it cannot be measured.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "Two products are in Order NOW. One shows $675 at risk and the other Value unknown. How do you read it?",
      options: [
        "The second may be more or less important: you have to load its price or cost to know",
        "The second risks nothing and can wait",
        "The second is worth more, that is why it is not shown",
        "The second is loaded wrong and must be rejected",
      ],
      why: "With no price or cost, the app does not invent a value. It goes last in the list because data is missing, not because it matters less.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "You tapped a card's quantity just to try it and changed it from 60 to 80. You did not click Approve. Where is that line?",
      options: [
        "In the cart with 80 units, until you click Undo or Clear",
        "Nowhere: without Approve it does not count",
        "In Orders, as a draft",
        "In the cart, but with the original 60",
      ],
      why: "Editing the quantity or the supplier counts as a decision and puts the line in the cart. Undo takes it out; Clear empties the whole cart.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
