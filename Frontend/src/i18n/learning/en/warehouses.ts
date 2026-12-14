import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Create warehouses, load their stock and know which one is the default.",
    "Split demand between warehouses and recognize when one is left out of planning.",
    "Understand why StockAI proposes moving, buying, or moving part and buying the rest.",
    "Take a transfer from start to finish: send, approve, receive in parts, close with loss, cancel or reverse.",
    "Limit a person's warehouses and know what they stop seeing.",
  ],
  sections: [
    {
      title: "What a warehouse is in StockAI",
      body: [
        "A warehouse is any place where you keep goods: a depot, a store, a delivery truck. StockAI keeps one quantity for each product in each warehouse.",
        "With a single warehouse you see none of this: only the **Add warehouse** link in **Inventory**. From the second one on you get the selector (**All** and one tab per warehouse), the **Transfers** tab in **Orders** and the question of which warehouse each order arrives at.",
        "**All** shows the sum of the warehouses. It is good for looking at the whole company, but stock is not edited there, because a sum has no place to go.",
        "The plan sets two ceilings that matter here. Warehouses: 1 on Free, 3 on Pro, 10 on Max, no ceiling on Corporate and 2 in a trial account. Products: each product counts in each warehouse. A product kept in three warehouses takes three places.",
      ],
      tip: "In **My account**, the **Usage and limits** card shows how many products and warehouses you have.",
    },
    {
      title: "Creating warehouses and knowing the default",
      body: [
        "The first warehouse your account had is the default one. If you never created one, loading stock creates it by itself with the name \"principal\". Everything that names no warehouse goes there: a file without that column or an order with no destination.",
        "Names ignore upper and lower case: \"norte\" and \"Norte\" are the same. Importing a file with a warehouse column also creates the missing ones, and they count toward the plan ceiling.",
      ],
      steps: [
        "In **Inventory**, press **Add warehouse**. If you already have two or more, it is inside the **Warehouse setup** icon.",
        "Type the **Warehouse name** and press **Save**.",
        "Choose its tab in the selector.",
        "Load its stock: the next part explains how.",
      ],
      warn: "A warehouse cannot be deleted or renamed from the screen. Check the name before saving, especially if your system already uses one.",
    },
    {
      title: "Loading the stock of each warehouse",
      body: [
        "There are two ways. With the warehouse tab open, type the quantity in the **Stock** column and press Enter. Or import a file: rows with no warehouse column land in the open tab, and if the file carries a warehouse column, that one wins.",
        "A warehouse also gets stock when an order with that destination or a transfer arrives. If the product was never there, the transfer creates its record with the name and the supplier. It does not copy the cost or the lead time.",
        "In **All products**, the pencil of a product held in several warehouses does not let you touch the stock, but the rest of what you change (lead time, cost, supplier, service level) is written to all its warehouses.",
      ],
      tip: "When you open a warehouse, import code, stock, lead time and cost at once. That way its products do not start with an estimated 15 days.",
      warn: "While only one warehouse has recorded stock, a product with no record in another shows **No data**: zero is not assumed. As soon as you keep stock in two or more warehouses, a product that has demand in one and no record there is calculated as empty and asks for goods. Load the whole warehouse.",
    },
    {
      title: "Demand split",
      body: [
        "To decide warehouse by warehouse, StockAI needs to know how much sells at each one. If your sales file carries the store and its name matches the warehouse's, each warehouse uses its own forecast.",
        "If not, you split it: in **Warehouse setup → Demand split** you type what percentage of sales happens at each one. The numbers do not have to add up to 100, because they are split in proportion. 60 and 30 mean 66.7% and 33.3%. The split applies to every product.",
        "Before saving, the line **Will apply as:** shows the result, and the warehouses left without a percentage appear in red.",
      ],
      steps: [
        "Open **Warehouse setup** (the gear next to the selector) and choose **Demand split**.",
        "Type a percentage per warehouse.",
        "Read **Will apply as:** and correct anything that does not add up.",
        "Press **Save**.",
      ],
      warn: "Leaving a warehouse blank is not \"leaving it as it was\": it gets zero demand and drops out of planning. If none has a percentage, all demand goes to the default one.",
    },
    {
      title: "Transfer lanes",
      body: [
        "A lane says how long it takes and how much it costs to move goods from one warehouse to another: **Days**, **Cost per unit** and **Fixed cost** per trip. It is set in **Warehouse setup → Transfer lanes**.",
        "Each direction is a different lane: from Central to Norte and from Norte to Central are saved separately. If a direction has no lane, StockAI assumes 1 day and zero cost, and the suggestion says so.",
        "The arrival date of a transfer is calculated with the lane in place when it was sent. Changing the lane later does not move the ones already on the road.",
      ],
      tip: "Start with the lanes that really cost money. The assumption of 1 day and zero cost always favors the transfer.",
    },
    {
      title: "Moving or buying: how it decides",
      body: [
        "When a warehouse is in **Order NOW** or **Order soon**, StockAI checks whether another one can lend. The lender has to meet all of this: after lending it keeps at least its reorder point, it keeps at least 30 days of coverage, and it lends whole units that cover 80% or more of what is missing.",
        "If one qualifies, it compares with buying: the transfer has to arrive before the supplier (not the same day) and cost less than buying those units. If the product has no recorded cost, only the time is compared and it tells you so. If several qualify, the one left with the most coverage is tried first.",
        "In the warehouse tab you will see **Transfer N from X**, **Order N from supplier** with the reason the transfer lost, or **Move N from X and buy the other M** when the other warehouse can lend only part. In the **Purchasing Panel** they come first, in \"N can be solved by moving stock, no purchase needed\", with the **Create transfer** button.",
        "In **More analysis**, the **Suggested purchases and transfers** section shows the lowest-cost plan for the whole company. Its purchases have **Convert to PO**; its transfers are a list to read. A transfer is created from a suggestion in **Inventory** or the Panel, or from a system connected through the API: there is no button to create a free one.",
      ],
    },
    {
      title: "The journey of a transfer",
      body: [
        "You follow it in **Orders → Transfers**. When it is created, the origin loses the units and the transfer stays **In transit**. If both warehouses have a legal entity (the company that owns the warehouse, which an administrator sets in **Warehouse setup → Legal entities**) and they differ, it stays **Awaiting approval** and nothing moves.",
        "Who does what: an analyst or an administrator sends, receives, cancels and closes. Only an administrator approves, rejects and reverses.",
        "**Cancel transfer** works while nothing has arrived, or while it is still awaiting approval: if it was in transit, the units return to the origin. **Reverse** works when everything or part has arrived: it asks for a reason and returns everything to the origin, unless part of what arrived has already left the destination. In that case it is refused and nothing changes.",
      ],
      steps: [
        "When the goods arrive, press **Record arrival**.",
        "If everything came, press **Everything arrived**. If not, type what arrived of each product and press **Record quantities**: it stays **Partial**.",
        "When the rest arrives, repeat. The quantities add up.",
        "If what is missing was lost, press **Close with loss**: it is recorded as shrinkage (**Transfer loss**) with the origin's cost.",
      ],
      warn: "On approval, StockAI checks the origin's stock again. If it is no longer enough because it was sold, the approval is refused and the transfer stays awaiting approval.",
    },
    {
      title: "Limited people, counts and orders",
      body: [
        "In **Users**, an administrator with access to every warehouse can limit a person with the **Warehouses:** control. No warehouse ticked means none, never all. At least one active administrator must always keep access to all.",
        "A limited person sees and edits only their warehouses. They see the transfers that leave one of theirs or arrive at one of theirs, but they only send from theirs and receive in theirs. They do not create warehouses or change the split, the lanes or the entities. Company-wide totals, such as the summary of the **Purchasing Panel**, are refused with a message, and they do not receive the daily alert or the scheduled reports, which cover the whole company.",
        "A **Stock count** is always of a single warehouse. A manual order asks for the **Destination warehouse** and the Panel's cart asks **Deliver to**: when the arrival is recorded, the stock goes up there.",
      ],
      tip: "If a limited person imports a file with a single row from another warehouse, the whole file is refused. That way it never ends up half loaded without anybody noticing.",
    },
  ],
  examples: [
    {
      title: "What a split of 60, 30 and blank does",
      situation:
        "A company sells 90 units per day of a product and has three warehouses: Central, Norte and Sur. Somebody types 60 in Central, 30 in Norte and leaves Sur blank.",
      table: {
        head: ["Warehouse", "Typed", "Applied", "Demand per day"],
        rows: [
          ["Central", "60", "60 ÷ 90 = 66.7%", "60"],
          ["Norte", "30", "30 ÷ 90 = 33.3%", "30"],
          ["Sur", "Blank", "0%", "0"],
        ],
      },
      steps: [
        "Only the ones with a value are added: 60 + 30 = 90.",
        "Each one gets its part: 60 ÷ 90 and 30 ÷ 90 of the 90 daily units.",
        "Sur gets zero. If Sur really sells 20 per day, its products are not planned and those 20 are charged to the other two.",
      ],
      result: "The screen warns in red that Sur is left out. Typing, for example, 47, 23 and 20 (adds up to 90) gives Sur 22.2%, which is 20 units per day.",
    },
    {
      title: "The transfer that wins",
      situation:
        "Sur needs oil: it sells 10 per day, the supplier takes 15 days, the order frequency is the assumed 7, the buffer is 40 and 40 units are left. The minimum order is 100 and the cost is $8. Norte has 900, sells 12 per day and its reorder point is 228. The lane from Norte to Sur takes 2 days, costs $0.50 per unit and $20 fixed.",
      table: {
        head: ["Check", "Math", "Result"],
        rows: [
          ["How much is missing in Sur", "10 × (15 + 7) + 40 − 40", "220"],
          ["Norte keeps its reorder point", "900 − 228", "Can lend 672"],
          ["Norte keeps 30 days", "900 − 12 × 30", "Can lend 540"],
          ["Covers 80% of what is missing", "220 of 220", "Yes"],
          ["Arrives before the supplier", "2 days against 15", "Yes"],
          ["Costs less than buying", "220 × 0.50 + 20 = $130 against 220 × 8 = $1760", "Yes"],
        ],
      },
      steps: [
        "Sur has 40 ÷ 10 = 4 days of coverage, below 7.5 (half of 15): Order NOW.",
        "Norte lends the smallest of the three numbers: what is missing (220), 672 and 540. It lends 220.",
        "Norte is left with 680 units: 680 ÷ 12 = 56.7 days of coverage.",
      ],
      result: "The Sur tab says **Transfer 220 from Norte**. Moving costs $130 and avoids a $1760 purchase that would arrive 13 days later.",
    },
    {
      title: "Moving part and buying the rest",
      situation:
        "Sur sells 9 per day, the supplier takes 20 days, the order frequency is the assumed 7, the buffer is 34 and it has 40 units. The minimum order is 50. Norte has 400, sells 10 per day and its reorder point is 260.",
      table: {
        head: ["Step", "Math", "Result"],
        rows: [
          ["Missing in Sur", "9 × (20 + 7) + 34 − 40", "237"],
          ["Norte by reorder point", "400 − 260", "140"],
          ["Norte by 30 days", "400 − 10 × 30", "100"],
          ["80% of what is missing", "0.8 × 237", "189.6"],
        ],
      },
      steps: [
        "Norte can lend 100, the smallest of 237, 140 and 100.",
        "100 is less than 189.6: the transfer alone does not close the gap, so the recommendation is still to buy 237.",
        "Since the lane is worth it, **Move 100 from Norte and buy the other 137** also appears.",
        "When you accept it, the 100 count as on their way: 277 − 40 − 100 = 137, which is above the minimum of 50.",
      ],
      result: "100 are moved and the purchase drops by itself from 237 to 137. Norte is left with 300 units, exactly 30 days.",
    },
    {
      title: "A transfer that arrives in parts and loses 12",
      situation:
        "Central has 500 and Norte 30 of a product with a cost of $3.20. 120 are sent from Central to Norte.",
      table: {
        head: ["Moment", "Central", "On the road", "Norte", "Status"],
        rows: [
          ["Before", "500", "0", "30", ""],
          ["When sent", "380", "120", "30", "In transit"],
          ["90 arrive", "380", "30", "120", "Partial"],
          ["18 arrive", "380", "12", "138", "Partial"],
          ["Close with loss", "380", "0", "138", "Closed with loss"],
        ],
      },
      steps: [
        "When sent, Central drops to 500 − 120 = 380.",
        "Norte goes up with each arrival: 30 + 90 = 120, and 120 + 18 = 138.",
        "120 − 90 − 18 = 12 are missing. On closing they are recorded as shrinkage: 12 × 3.20 = $38.40.",
      ],
      result: "The company had 530 and now has 380 + 138 = 518. The 12 that are missing are explained, with their cost and their route.",
    },
  ],
  cases: [
    {
      title: "Three warehouses and a single forecast",
      business: "Grocery wholesaler, 3 warehouses, 310 products (Pro plan)",
      situation:
        "Their system sells from three points, but the sales file does not carry the store. At first the whole shortage showed in the default warehouse and the other two had no signal.",
      steps: [
        "In **Inventory** they open each tab and import the stock of that warehouse.",
        "In **Warehouse setup → Demand split** they type 50, 30 and 20, based on last quarter's invoices.",
        "They read **Will apply as:** and confirm that none is blank.",
        "In **Transfer lanes** they save the lanes between them, in both directions.",
        "They check **Usage and limits**: 310 × 3 = 930 of 1000 products.",
      ],
      outcome:
        "The suggestions now say what is missing in each warehouse. They also see that 70 places are left: with 24 more products in all three warehouses (72 places) they would go over the Pro ceiling.",
    },
    {
      title: "Two companies, one warehouse each",
      business: "Spare parts, with an importing company and a retail company",
      situation:
        "The two warehouses belong to different legal entities, and accounting wants to review every movement between them before it happens.",
      steps: [
        "An administrator opens **Warehouse setup → Legal entities** and types the legal name of each warehouse.",
        "An analyst accepts **Transfer 24 from Importadora**. In **Orders → Transfers** it stays **Awaiting approval**.",
        "The administrator approves it on Thursday. That day the stock leaves Importadora and the arrival date starts counting.",
        "Another transfer, of 30 units, cannot be approved: in the meantime they were sold and only 18 are left. It stays awaiting approval.",
        "The administrator rejects it and the analyst creates a new one when there is stock.",
      ],
      outcome:
        "No movement between companies happens without a review. Transfers between warehouses of the same entity, or with no entity, still leave at once.",
    },
    {
      title: "One manager per branch",
      business: "Chain of 2 pharmacies with 4 users (Pro plan)",
      situation:
        "The manager of the Este branch corrected the other branch's stock by mistake, and the Panel's totals confused her.",
      steps: [
        "An administrator opens **Users** and, under the manager's email, presses **Warehouses:**.",
        "She unticks **All warehouses**, ticks only Este and presses **Save changes**.",
        "The manager signs in: in **Inventory** she sees only Este, counts Este and records the arrivals at Este.",
        "When somebody hands her a file with rows from both branches, the system refuses the whole file and she splits it.",
        "The administrator tells her she will no longer receive the daily alert, which covers the whole company, and to look at **What to order** in the morning.",
      ],
      outcome:
        "The manager works with her own figures and cannot touch the other branch's. The administrator still sees everything and receives the company's alerts.",
    },
    {
      title: "Opening a seasonal store",
      business: "Clothing, a catalog of 40 products, one central warehouse and a new store",
      situation:
        "They create the Tienda warehouse and want to fill it with goods from Central without inventing numbers.",
      steps: [
        "They create Tienda with **Add warehouse** and give it a split of 15, with 85 for Central.",
        "The products appear in Tienda as **No data**, with the note that their stock was never recorded there.",
        "In that tab they import a file with the 40 products of the catalog, stock 0, their lead time and their cost.",
        "The Tienda tab proposes **Transfer N from Central** on several lines. They accept the ones that make sense for the opening.",
        "When the truck arrives, in **Orders → Transfers** they press **Record arrival** and **Everything arrived**.",
      ],
      outcome:
        "The store opens with real stock and every movement recorded. They loaded the lead time and the cost from day one, so no line uses the estimated 15 days.",
    },
    {
      title: "When moving costs more than buying",
      business: "Beverage distributor, two cities 300 km apart",
      situation:
        "StockAI proposed moving 200 cases of water between cities because no lane was set and it assumed 1 day and zero cost.",
      steps: [
        "They work out the real freight: $1.10 per case and $60 per trip.",
        "In **Warehouse setup → Transfer lanes** they save **From** Puerto, **To** Capital, 1 day, 1.10 and 60.",
        "The case of water costs $0.90. Moving 200 costs 200 × 1.10 + 60 = $280. Buying them costs 200 × 0.90 = $180.",
        "The row now says **Order 200 from supplier**, with the explanation that transferring costs more than buying.",
        "They also set the return lane, which costs something different.",
      ],
      outcome:
        "They stop moving water between cities. On expensive products, where the freight weighs little, the suggestion to transfer still appears.",
    },
  ],
  mistakes: [
    { wrong: "Leaving the split of a warehouse that does sell blank.", instead: "Give it its percentage. Blank means zero demand and out of planning." },
    { wrong: "Passing units from one warehouse to another by editing the stock in both.", instead: "Use a transfer: it leaves a record, does not count the units twice and the destination sees them on their way." },
    { wrong: "Pressing Everything arrived without counting.", instead: "Type what arrived with Record quantities. If something is missing, it stays Partial and you can close it with loss." },
    { wrong: "Loading only some products in a new warehouse and leaving the others with no record.", instead: "Load all the ones that sell there. With stock in two warehouses, a product with no record is calculated as empty." },
    { wrong: "Not setting lanes and being surprised that it always proposes moving.", instead: "Save the real days and cost, in each direction. With no lane, 1 day and zero cost are assumed." },
    { wrong: "Limiting a person to no warehouse, thinking they will see all of them.", instead: "None means none. For them to see everything, tick All warehouses." },
  ],
  tryIt: [
    {
      task: "In a trial account with the sample data, create the Norte warehouse with **Add warehouse**.",
      check: "The selector appears with **All**, principal and Norte, and the **Transfers** tab in **Orders**.",
    },
    {
      task: "With the Norte tab open, import a CSV with Codigo, Existencia and Dias de entrega: SKU-004, 10, 15 and SKU-012, 5, 12.",
      check: "In **All**, SKU-004 shows 7010 and SKU-012 shows 2105, with how much there is in each warehouse.",
    },
    {
      task: "In **Warehouse setup → Demand split** type 70 in principal and clear Norte. Read the warning without saving. Then type 30 in Norte and save.",
      check: "With Norte blank you see the warning in red. With 70 and 30 the line says principal 70% and Norte 30%.",
    },
    {
      task: "In the Norte tab look for SKU-004 (Azucar 2kg). It should propose **Transfer N from principal**. Write N down and accept it.",
      check: "In the principal tab SKU-004 drops to 7000 minus N, and in **Orders → Transfers** it shows **In transit**, arriving tomorrow because there is no lane.",
    },
    {
      task: "Record the arrival in two parts: first half with **Record quantities**, then **Everything arrived**.",
      check: "It goes through **Partial** and ends in **Received**. Norte is left with 10 plus N of SKU-004, and the sum of both warehouses is 7010 again.",
    },
  ],
  faq: [
    {
      q: "Can I change which warehouse is the default?",
      a: "Not from the screen: it stays the first one your account had. You can choose the destination on each order, each import and each count.",
    },
    {
      q: "Why does a product show OK in All and Order NOW in one warehouse?",
      a: "Because **All** adds them up. The company may have plenty and one warehouse be empty. That is exactly the case a transfer solves.",
    },
    {
      q: "Can a product have a different cost or lead time in each warehouse?",
      a: "Yes, if you load them per warehouse with a file. The pencil in **All products** writes the same value in all of them. The whole-company view uses those of the default warehouse.",
    },
    {
      q: "Can I transfer without StockAI suggesting it?",
      a: "From the screens there is no button for a free transfer. A system connected through the API can create one.",
    },
    {
      q: "I sent a transfer by mistake and part of it already arrived. What do I do?",
      a: "It can no longer be cancelled. An administrator presses **Reverse** and writes the reason: what arrived leaves the destination and everything goes back to the origin. If part was already sold at the destination, the reversal is refused.",
    },
    {
      q: "Does the Read only role see transfers?",
      a: "Yes, it sees the list and the suggestions, but not the buttons to create, receive, cancel or close.",
    },
  ],
  questions: [
    {
      q: "You have Central, Norte and Sur. You type 50 in Central and 25 in Norte, and leave Sur blank although it sells every day. What happens when you save?",
      options: [
        "Sur gets zero demand and drops out of planning; Central is left with 66.7% and Norte with 33.3%",
        "Sur automatically gets the 25% missing to reach 100",
        "It does not let you save because it does not add up to 100",
        "Sur keeps the percentage it had before",
      ],
      why: "It is split only among the ones with a value: 50 ÷ 75 and 25 ÷ 75. The screen warns in red that Sur is left out.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Norte needs 120. Sur has 300 units, sells 10 per day and its reorder point is 180. Why does StockAI propose buying?",
      options: [
        "Because Sur has exactly 30 days of coverage: lending anything would leave it below the minimum",
        "Because Sur is below its reorder point",
        "Because 120 is more than half of Sur's stock",
        "Because buying is always better when there is a supplier",
      ],
      why: "300 ÷ 10 = 30 days. The lending warehouse must keep 30 days after lending, so it cannot give up a single unit.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "The lane between two warehouses takes 6 days. That product's supplier delivers in 5. There is plenty of stock in the other warehouse. What does StockAI recommend?",
      options: [
        "Buying: the transfer does not arrive before the supplier",
        "Moving: your own stock always wins",
        "Doing both for the same quantity",
        "Nothing, until you type the product's cost",
      ],
      why: "The transfer has to arrive before the supplier. If it takes the same or longer it does not solve the shortage, and the row explains it.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "A transfer of 100 units was created to the wrong warehouse. The arrival of 20 was already recorded. What is the right way out?",
      options: [
        "An administrator reverses it with a reason and the 100 go back to the origin",
        "An analyst cancels it and the 100 go back to the origin",
        "Close with loss: that way the pending 80 go back to the origin",
        "Edit the stock of both warehouses by hand",
      ],
      why: "Cancelling only works if nothing arrived, and closing with loss records a loss. Reversing returns what arrived and what was on the road, if the 20 are still at the destination.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "With the Sur tab open you import a file that carries a warehouse column with the value \"norte\" on every row. A Norte warehouse exists. Where does the stock go?",
      options: [
        "To Norte: the file's column wins, and \"norte\" is the same as Norte",
        "To Sur, because it is the open tab",
        "To a new warehouse called \"norte\"",
        "To the default one, because the two do not match",
      ],
      why: "The open tab only decides the rows with no warehouse. Names ignore upper and lower case, so no repeated warehouse is created.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "A company on the Pro plan (1000 products) has 600 products in its Central warehouse and wants to load them into a second warehouse too. What will happen?",
      options: [
        "The import stops at the ceiling: each product counts in each warehouse and it would be 1200",
        "It goes in with no problem: they are still 600 products",
        "400 go in and the others stay in No data",
        "200 products are deleted from Central to make room",
      ],
      why: "The ceiling counts stock rows, one per product and warehouse. The import is checked whole before writing, so it does not end up half loaded.",
      more: "/docs/administracion/limites-del-plan",
    },
  ],
}
