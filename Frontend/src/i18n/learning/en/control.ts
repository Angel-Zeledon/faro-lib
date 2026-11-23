import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Turn approvals on: choose who approves and write a rule that does not slow down daily work.",
    "Know what an order is worth to StockAI, even when prices are missing.",
    "Request, approve, reject and delegate without leaving an order stuck.",
    "Set a plain or a hard-capped budget and read how much is really left.",
    "Use the cash panel before buying, and find afterwards who authorized what.",
  ],
  sections: [
    {
      title: "What StockAI controls and what it does not",
      body: [
        "There are two different controls. **Approval** decides whether an order that already exists may leave for the supplier. The **budget** looks, at the moment the order is created, at whether it fits in what the company wants to spend.",
        "An order waiting for approval exists and shows in **Orders**, but it cannot be sent and its PDF cannot be produced. Nobody can skip the control by not asking: the order is bound by the rule as soon as its value matches it.",
        "StockAI moves no money and does not know your bank account. The budget measures what is ordered; the cash panel works out due dates from what you recorded.",
      ],
    },
    {
      title: "Turning approvals on",
      body: [
        "An administrator with access to every warehouse does it, in **Settings**, section Team, **Order approval**. People are ticked first: StockAI will not create a rule when there is nobody to approve, because it would freeze every order.",
        "A rule can apply to every order or only to one warehouse or one supplier. You can **Pause** it and **Resume** it without losing it. When you delete it, the orders that depended on it stop needing approval.",
      ],
      steps: [
        "Under **Who can approve**, tick at least two people.",
        "Under **Add a rule**, type the **Value from which approval is needed**.",
        "If you want, set the **Self-approval limit (optional)**. It must be above the rule’s value.",
        "If you want, choose **Only for warehouse** or **Only for supplier**.",
        "Press **Add rule** and check that it says **Approvals are on.**",
      ],
      warn: "With active rules you cannot remove the last approver. Tick somebody else first or pause the rules.",
    },
    {
      title: "What an order is worth",
      body: [
        "The value is the sum of the lines: quantity times price, in your company’s currency. Lines in another currency are converted at the rate the order had.",
        "If a line has no price, or the price is zero, it is valued at the cost on file for the product: the highest across your warehouses. So leaving the price blank is not a way to slip under a rule. The price on the order does not change; this is only the valuation.",
        "If there is no cost on file either, or the exchange rate is missing, the value is unknown and **Value unknown: costs are missing** appears. Unknown is not small: the order needs approval if any rule matches its warehouse and supplier, and nobody can approve their own.",
      ],
      tip: "Load the costs in Inventory. An order with all its costs is approved faster than one with gaps.",
    },
    {
      title: "Requesting, deciding and self-approval",
      body: [
        "An analyst or an administrator requests the approval. Approvers get an email, and the bell shows that orders are waiting for their decision. When it is decided, whoever requested it gets an email.",
        "An approval stands for the amount that was seen. If the order is worth more afterwards, for example because the cost on file of an unpriced line went up, it goes back to **Needs approval** and must be requested again. If it is worth less, the approval still stands.",
        "When several rules match, the strictest one decides: one that allows no self-approval beats one that does, and between equals, the higher value. Below the self-approval limit, whoever requested the order can approve it if they are also an approver.",
      ],
      steps: [
        "The buyer generates the order and presses **Request approval**. The button becomes **Waiting for approval**.",
        "The approver opens **Orders**, box **Orders to approve**, and reads the amount, who requested it, the suppliers and the warehouse.",
        "They press **Approve**, or **Reject**, type the **Reason for rejecting (required)** and press **Reject the order**.",
        "If it was approved, whoever requested it can now send it. If it was rejected, they fix what was missing and request again, or cancel it and make another.",
      ],
    },
    {
      title: "When the approver is away",
      body: [
        "**Delegate my approvals**, in Orders, names a substitute between two dates, one year at most. It ends by itself on the last day and can be revoked earlier. The substitute decides only what the person they cover for could decide: their warehouses and their self-approval limit. The decision is recorded in both names.",
        "If your installation has decision links turned on, the notice email carries a button that opens a page to approve or reject without signing in. Each link belongs to one person, works once and expires after 72 hours. Opening the page decides nothing; the button does.",
        "It can also arrive by WhatsApp, if the plan includes WhatsApp and the person has a verified number.",
      ],
      steps: [
        "In **Orders**, press **Delegate approvals**.",
        "Choose **Who stands in for you**, **From** and **Until (included)**. Write a note if you want.",
        "Press **Save delegation**. You will see who covers for you and until when.",
        "To end it earlier, press **Revoke**.",
      ],
      warn: "Delegation covers rule approvals. In a chain, each level is decided by someone who fits that level on their own.",
    },
    {
      title: "Cost centers and approval chains",
      body: [
        "A **cost center** is a place money is spent from, such as a branch or a department. The order is charged to one when it is created. Centers can sit inside others and are never deleted: they are paused, because old orders still point at them.",
        "A **chain** asks for several levels of signature depending on the amount. Each band starts at a value and has one or more levels, in order; each level is a role or named people. Whoever requested the order never approves a level, and nobody approves two levels of the same order. A rejection at any level rejects the order.",
        "A default chain covers orders with no center. Without it, those orders show **Center or chain missing** and cannot be sent until they are given a center. An order that went over a budget when it was created, or that has a line with no known value, goes to the highest band of its chain.",
      ],
      tip: "If the screen says centers and chains are not available on this installation, the rules above keep working.",
    },
    {
      title: "Purchase budgets",
      body: [
        "They are created in the **Purchasing Panel**, box **Purchase budget**, with **New budget**. Analysts and administrators define them. The period can be a month, a quarter or a custom range, and it applies to the whole company, a warehouse, a supplier, a category or a cost center. Two active ones of the same scope cannot overlap in dates.",
        "It counts the orders created within the period that were not cancelled. **Received** is what already arrived, **On its way** what has not. What is left is the amount minus both. A budget inside another can never use more than what the one above has left.",
        "The plan of what to fund first only marks the lines: within budget, partly or deferred. It creates no orders and changes no quantity. With a **Hard cap**, an order that does not fit, or that cannot be measured because a cost or an exchange rate is missing, is refused unless an administrator authorizes it with a reason. An API key cannot authorize it.",
      ],
    },
    {
      title: "Cash, payments and the record",
      body: [
        "The panel **Cash — accounts payable** shows in the Purchasing Panel next to the cart when there is something to pay. It takes the orders sent and not paid, and adds each supplier’s credit days. Type your **Cash available:** and it says whether the purchase fits in the next 30 days.",
        "It understands terms such as “30 days”, “net 30”, “cash” or “COD”. One such as “30/60/90” or “to be agreed” is not guessed: what was already sent is listed apart and, in the new purchase, it counts as cash on delivery. When you pay an invoice, press **Mark as paid** in Orders; **Unmark paid** puts it back.",
        "Everything stays in **What happened**: rules changed, approvals requested, levels signed, rejections with their reason, budgets exceeded and caps authorized. In the **Audit trail** tab an administrator filters and exports it.",
      ],
    },
  ],
  examples: [
    {
      title: "Two rules at once",
      situation: "Rule A: orders of 5,000 or more, with self-approval below 8,000. Rule B: orders of 20,000 or more, with no self-approval. The buyer, who is also an approver, generates four orders.",
      table: {
        head: ["Order", "Rules it matches", "Needs approval?", "Can she approve it?"],
        rows: [
          ["3,900", "None", "No", "Not needed"],
          ["6,200", "A", "Yes", "Yes: 6,200 is below 8,000"],
          ["9,500", "A", "Yes", "No: 9,500 is not below 8,000"],
          ["24,000", "A and B", "Yes", "No: B does not allow it"],
        ],
      },
      steps: [
        "3,900 is below 5,000: it matches no rule and is sent as usual.",
        "6,200 matches A and is below its self-approval limit (8,000): she requests and approves it herself.",
        "9,500 matches A but is no longer below 8,000: somebody else decides.",
        "24,000 matches A and B. The strictest, B, decides, and it allows no self-approval.",
      ],
      result: "The self-approval limit lets medium purchases flow and keeps the large ones for somebody else.",
    },
    {
      title: "An order with an unpriced line",
      situation: "Rule: orders of 700 or more. The order has 40 boxes at 12 each and 30 bags with no price. The cost on file of the bag is 9.20 in North and 9.50 in Center.",
      table: {
        head: ["Line", "Quantity", "Price on the order", "Valued at", "Value"],
        rows: [
          ["Boxes", "40", "12.00", "12.00", "480"],
          ["Bags", "30", "No price", "9.50 (the highest cost)", "285"],
          ["Total", "", "", "", "765"],
        ],
      },
      steps: [
        "Boxes: 40 × 12 = 480.",
        "Bags: no price, so the highest cost on file is used: 30 × 9.50 = 285.",
        "Total: 480 + 285 = 765. Since 765 is 700 or more, it needs approval.",
        "If the bag had no cost on file at all, the total would be unknown: it would also need approval, even under a rule of 50,000, and nobody could approve their own order.",
      ],
      result: "Leaving a price blank does not lower the value the control sees. Loading the cost does remove the doubt.",
    },
    {
      title: "How much is left of the month’s budget",
      situation: "June budget for the whole company: 12,000. Received: 4,500. On its way: 3,300. Today is June 15 (30 days). An order of 5,000 comes in.",
      table: {
        head: ["Item", "Calculation", "Result"],
        rows: [
          ["Ordered so far", "4,500 + 3,300", "7,800"],
          ["Left", "12,000 − 7,800", "4,200"],
          ["Share used", "7,800 ÷ 12,000", "65%"],
          ["Share of the month", "15 ÷ 30", "50%"],
          ["Close at the current pace", "7,800 × 30 ÷ 15", "15,600"],
          ["Projected excess", "15,600 − 12,000", "3,600"],
          ["The order of 5,000 goes over by", "5,000 − 4,200", "800"],
        ],
      },
      steps: [
        "What was received and what is on its way add up to 7,800. 4,200 is left.",
        "65% was spent with 50% of the month gone: the panel warns that at the current pace it closes at 15,600, 3,600 over.",
        "The order of 5,000 is 800 over what is left.",
        "With no hard cap: it can be placed and the excess of 800 is recorded. With a hard cap: it is refused, unless an administrator writes the reason.",
      ],
      result: "Looking only at what was received (4,500) would suggest 7,500 is left. What is on its way is already committed.",
    },
    {
      title: "Does the purchase fit in the cash?",
      situation: "There is 600 already overdue and 2,400 due in the next 30 days. The cart has: A, 1,500 paid on the spot; B, 2,000 at 45 days; C, 800 with terms “30/60/90”. Cash available is 5,000.",
      table: {
        head: ["Part", "Amount", "Within the 30 days?"],
        rows: [
          ["Already committed", "600 + 2,400 = 3,000", "Yes"],
          ["Supplier A, on the spot", "1,500", "Yes, due today"],
          ["Supplier B, 45 days", "2,000", "No, due after the 30 days"],
          ["Supplier C, 30/60/90", "800", "Yes: terms not readable, taken as on the spot"],
        ],
      },
      steps: [
        "This purchase within the 30 days: 1,500 + 800 = 2,300.",
        "Total needed: 3,000 + 2,300 = 5,300.",
        "Cash is 5,000, so it does not fit: 5,300 − 5,000 = 300 short.",
        "The 2,000 of B falls outside the window thanks to the supplier’s credit.",
      ],
      result: "If the owner confirms with C that the terms are 45 days and writes it on the supplier’s card, the purchase drops to 1,500 in the window: 3,000 + 1,500 = 4,500, which fits in 5,000.",
    },
  ],
  cases: [
    {
      title: "Orders split to avoid asking",
      business: "Grocery wholesaler, 2 warehouses",
      situation: "The rule asks for approval from 5,000. The manager notices two orders on the same day to the same supplier, 2,600 each. Together they are 5,200.",
      steps: [
        "He opens **What happened**, tab **Audit trail**, and filters the orders created that day by that person.",
        "He confirms that the rule looks at each order separately, so neither matched it.",
        "In the **Purchasing Panel** he creates a **New budget** for that supplier, by month, with a **Hard cap**.",
        "From then on, the second order is measured against what is left of the month, even if it is small.",
      ],
      outcome: "The rule watches each large order and the budget watches the sum. Together they close the gap.",
    },
    {
      title: "An urgent order over the cap",
      business: "Beverage distributor, hot season",
      situation: "Month’s budget with a hard cap: 30,000. Received 14,000 and on its way 9,500. They need to order 8,000 of bottled water.",
      steps: [
        "The analyst builds the order in the **Purchasing Panel**. 30,000 − 14,000 − 9,500 = 6,500 is left, and the cart warns it goes over by 1,500.",
        "She reads **Only an administrator can approve this order.** and calls the manager.",
        "The manager opens the same order and writes the **Reason for going over the cap (required)**: heat wave, supermarket orders.",
        "She generates the order. The activity shows **Hard cap overridden**, with her name and the reason.",
      ],
      outcome: "The purchase leaves the same day and the month’s close holds no surprises: the 1,500 excess has an owner and an explanation.",
    },
    {
      title: "New goods with no costs",
      business: "Imported clothing, 3 stores",
      situation: "They load 60 new styles with no cost and generate the order. The approver sees **Value unknown: costs are missing** and does not know what she is approving.",
      steps: [
        "The approver presses **Reject** and writes the reason: the costs of the new collection are missing.",
        "The buyer loads the costs of the styles in **Inventory**.",
        "He goes back to **Orders** and presses **Request approval**. Now the order shows its amount.",
        "The approver reviews it and presses **Approve**.",
      ],
      outcome: "A number is approved, not an intention. The store adds the cost to its steps for setting up products.",
    },
    {
      title: "Branches with two levels of signature",
      business: "Auto parts, 4 branches",
      situation: "Each branch’s purchases are reviewed by its boss. From 15,000, management must also sign.",
      steps: [
        "The administrator creates four **Cost centers**, one per branch, inside one called Branches.",
        "She creates one chain per branch: a band from 2,000 with Level 1 **Named people** (that branch’s boss), and another from 15,000 with the same Level 1 and Level 2 **Admin role**.",
        "She adds a default chain for whatever has no center.",
        "When buying, whoever generates the order picks its **Cost center**.",
        "An order of 16,400 waits first for the boss and then for management; one of 1,800 does not enter the chain.",
      ],
      outcome: "Each boss decides the everyday purchases and management sees only the large ones. Nobody signs the same order twice.",
    },
    {
      title: "Holidays without stopping purchases",
      business: "Stationery, back-to-school season",
      situation: "The only approver is away for two weeks just as the notebook orders come in.",
      steps: [
        "Before leaving she opens **Orders** and presses **Delegate approvals**.",
        "She chooses the sales manager under **Who stands in for you**, sets the dates and presses **Save delegation**.",
        "The sales manager sees the box **Orders to approve** in Orders, with a notice that she is covering for an approver.",
        "She approves six orders. The delegation ends by itself on the last day.",
      ],
      outcome: "The notebooks arrived on time. In the record, each decision shows who took it and on whose behalf.",
    },
  ],
  mistakes: [
    { wrong: "Setting the rule so low that everything waits for approval.", instead: "Start with an amount that catches 10 to 20 percent of your orders and adjust it after a month." },
    { wrong: "Ticking a single approver.", instead: "Two or more. If there is one and they request the order, nobody else can decide it, except below the self-approval limit." },
    { wrong: "Believing that approving an order sends it.", instead: "Approving only releases it. Somebody must send it afterwards from Orders." },
    { wrong: "Reading what is left of the budget from what was received alone.", instead: "Add what is on its way: it is already committed." },
    { wrong: "Leaving suppliers with no payment terms and trusting the cash panel.", instead: "Write the terms on the supplier’s card. With none, the new purchase counts as cash on delivery." },
    { wrong: "Using a plain budget when the company cannot go over at all.", instead: "Turn on **Hard cap**. The plain one warns and records, but lets it through." },
  ],
  tryIt: [
    { task: "With the sample data, open **Order approval**, tick yourself under **Who can approve** and add a rule of 1 with a self-approval limit of 1,000,000.", check: "The screen says **Approvals are on.** and the rule appears with both amounts." },
    { task: "Approve a product in the **Purchasing Panel** and generate the order. Open it in **Orders**.", check: "The order shows **Needs approval**, and instead of sending you see **Request approval**." },
    { task: "Press **Request approval** and then **Approve** under **Orders to approve**.", check: "The approval mark disappears: it is below your self-approval limit, so you could decide it yourself." },
    { task: "Create a **New budget** for the month of 1, with no hard cap, and approve a product in the cart again. Then edit it and tick **Hard cap**.", check: "First you read that you can still place it and it will be recorded. With a hard cap, the cart asks you for the **Reason for going over the cap (required)** because you are an administrator." },
    { task: "Leave everything as it was: pause the rule, untick **Budget active** and look at **What happened**.", check: "The approvals screen says no order needs approval, and the budgets and the order are in the activity." },
  ],
  faq: [
    { q: "Does approval stop the order from being created?", a: "No. The order is created, shows in Orders, and its units count as on their way. What stops is its leaving: it is not sent and its PDF is not produced." },
    { q: "What happens if I delete a rule with orders waiting?", a: "The orders that depended only on it stop needing approval. If you would rather not let them go, pause the rule after deciding them." },
    { q: "Can an administrator approve without being ticked?", a: "Not for rules: approving requires being ticked under Who can approve, or covering for somebody who is. In a chain, whoever fits the level decides." },
    { q: "When does a budget start projecting where it ends?", a: "From the third day of the period. Before that it says it is too early, because with one or two days the projection would be noise." },
    { q: "I cancelled an order. Does it give money back to the budget?", a: "Yes: cancelled orders do not count. If you reopen it, it counts again." },
    { q: "Do budgets convert currencies?", a: "A line in another currency counts for the value recorded when the order was created. If there was no exchange rate it is not added, and the panel says how many lines were left out." },
  ],
  questions: [
    {
      q: "An order worth 8,000 was approved, with one unpriced line. Before you send it, somebody raises that product’s cost on file and the order is now worth 9,200. What happens?",
      options: ["It needs approval again: what was approved was 8,000", "It is sent: it was already approved", "Only 8,000 is sent", "It approves itself because it is the same order"],
      why: "An approval stands for the amount that was seen. If the order becomes worth more, it must be requested again; if it is worth less, it still stands.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "A line of 30 units has no price and the product has a cost on file of 9.50. How much does it add to the order for the rule?",
      options: ["285: it is valued at the cost on file", "0: with no price it is worth nothing", "30: one unit of money per piece", "Nothing: the line is ignored"],
      why: "30 × 9.50 = 285. Leaving the price blank is not a way to slip under a rule.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Luis, who only sees the North warehouse, delegates his approvals to Marta. An order for the South warehouse arrives. Can Marta decide it through that delegation?",
      options: ["No: she decides only what Luis could decide", "Yes: the delegation gives her every warehouse", "Yes, if Luis tells her by email", "Only if the order is small"],
      why: "A substitute never gets more than the person they cover for: the same warehouses and the same self-approval limit.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Month’s budget: 12,000. Received 4,500, on its way 3,300. How much is left?",
      options: ["4,200", "7,500", "8,700", "12,000"],
      why: "12,000 − 4,500 − 3,300 = 4,200. What is on its way is already committed even if it has not arrived.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "In the cash panel, a supplier gives you 45 days of credit. How does its part of the cart count in the next 30 days?",
      options: ["It does not count: it is due after the window", "It counts in full, because it is ordered today", "Half of it counts", "It counts as cash on delivery"],
      why: "Each line is dated by its supplier’s credit. The screen says how much of the purchase falls outside the window.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "A chain has two levels and the same administrator fits both. They already approved the first. What happens with the second?",
      options: ["Somebody else must sign it: nobody approves two levels of the same order", "They approve it themselves with another click", "It approves itself", "It is skipped, because there is already a signature"],
      why: "Two levels mean two pairs of eyes. When approval is requested, StockAI checks that there are different people for each level.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
  ],
}
