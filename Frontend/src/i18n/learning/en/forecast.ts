import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 28,
  goals: [
    "Read a product's screen and answer three questions: how much will sell, how long the stock lasts and what to order.",
    "Work out the weighted error (WAPE) and the bias by hand, and explain why the winner is chosen by cost.",
    "Decide how far to trust a forecast using the range, the confidence, the references and the comparison with real sales.",
    "Choose the right tool to correct it: manual adjustment, event, excluded period, customer commitment or analogy.",
    "Use Scenarios, the back-test, History, the Demand plan, Consensus and Impact knowing what changes your purchases and what does not.",
  ],
  sections: [
    {
      title: "What you see when you open a product",
      body: [
        "In **Forecasts**, the **Buyer view** answers three questions in three cards. **What is expected to sell** adds up the next 4 periods of the forecast (a period is a day, a week or a month). **How long your stock lasts** gives the date it runs out and how many days you would be without the product if the supplier takes longer than that. **What to order** repeats the suggested quantity and says how much is already on the way.",
        "The chart shows **Actual sales**, the **Today** line, the **Likely** line (what is expected to sell) and the range from **Low** to **High**. It also marks the day the stock runs out and the supplier lead time. The **D**, **W**, **M**, **Q** and **Y** buttons (day, week, month, quarter and year) only change how the chart looks. The unit your purchases are calculated in is set by an administrator in **My account**, in **How often your purchases are calculated**.",
        "Below the chart there is a confidence line: **High confidence** when the measured error is 25% or less, **Medium confidence** up to 50% and **Low confidence** above that. If the quality of the history is worse than the error, the worse of the two wins. Next to it you read **Usually within ±N units** per day, week or month, and the average error.",
      ],
      tip: "Sort the list by **Impact** when you are short of time: it puts first the products where the quantity to order times its cost moves the most money. **Accuracy** sorts by how often the model is right.",
    },
    {
      title: "How accuracy is measured",
      body: [
        "To measure a model, StockAI trains it on the history up to a date and compares it with what sold afterwards, which the model did not see. It repeats this at several successive cut-offs. The error it shows is the **WAPE** (weighted error): all the differences between forecast and sold are added up, whichever way they go, and divided by the total sold. Accuracy is 100% minus that error. If a product says **Right 88% of the time**, its error was 12%.",
        "The **bias** tells you which way it is wrong. It is the total forecast minus the total sold, divided by the total sold. Positive: the forecast ran high and you risk overstock. Negative: it ran low and you risk running out. A forecast can have a small error and a large bias, and then the problem always repeats in the same direction.",
        "**Reliability** (High, Medium or Low) is something else: it measures how solid the history is. A product with little history, gaps or many zeros can have good accuracy by luck.",
      ],
      tip: "WAPE gives more weight to the products that sell the most. **Average error (MAPE)** gives the same weight to a product that sells 5 units and one that sells 5,000, so it can look much worse while nothing happens to your money.",
    },
    {
      title: "Which model was used and what it competes against",
      body: [
        "A model is a way of calculating the forecast. StockAI makes several compete for each product and picks the one with the lowest **Cost**: each unit that was short counts as three, each unit left over counts as one. If two models are less than 10% apart, that lead is treated as noise and the one that did better across the rest of your catalog wins. In the **Technical view**, the **Metrics** tab lists them all with their error, their bias and their cost.",
        "The references are there too: **Reference (last value)**, **Reference (season)** and **Reference (average)**. They are what would happen without forecasting, for example repeating the last sale. They are a yardstick and never win. The **Combined model** blends the others and is shown for comparison; no purchase comes from it.",
        "If the notice **Products where no model beat \"repeat the last value\"** names a product, its history has no usable pattern yet. It still gets a suggestion, but review it with your own judgment. A product with fewer than 20 periods of history does not enter the competition and is left out of the forecast.",
      ],
      warn: "The references are calculated on the same history. A model beating a reference does not mean it is exact: it means it is better than not forecasting.",
    },
    {
      title: "The range: how much doubt there is",
      body: [
        "The range comes from the errors the forecast made when it was tested on your own history. In the **Technical view** it is drawn as three rings: the **Wide range** covers the 5th to the 95th percentile, the **Likely range** the 10th to the 90th and the **Middle zone** the 25th to the 75th. A percentile is a cut-off point: the 90th percentile is the value sales do not go above in 90 out of 100 cases.",
        "A wide range is not a screen error. It is a product that is hard to anticipate, and that is why it needs more cushion. The same error calculation feeds the safety stock, so a range that narrows with more history also ends up asking for less cushion.",
      ],
      tip: "If two products sell the same but one has a range twice as wide, do not treat them the same: the second one needs more stock to give the same safety.",
    },
    {
      title: "Comparing with what really sold",
      body: [
        "**Forecast vs. reality** takes a run (a finished calculation) and looks, among your files, for real sales on the dates it forecast. The verdict comes from the WAPE: up to 20% **on target**; between 20% and 40% **usable but loose**; above 40% **not hitting the mark**. With fewer than 5 compared points it gives no verdict. If the bias goes past 10% either way, it says so: **They tend to overshoot** or **They tend to fall short**.",
        "The **Automatic tracking** card compares the real error with the one at training time. It warns that the forecast is performing worse when three things hold: the error grew by 25% or more (from 20% to 25%, for example), the difference is at least 5 percentage points, and at least 10 product dates could be compared. It is a notice: nothing retrains by itself.",
        "If you have no later sales yet, run a **back-test**. It hides the last periods of your data, forecasts with what came before and compares. The back-test is never used to plan purchases. It counts as one saved forecast in your plan limit, but not as a training of the day.",
      ],
      steps: [
        "Open **Forecast vs. reality** and choose the **Run**.",
        "Scroll down to **Back-test: compare without waiting for the future**.",
        "In **Hold out the last** keep the value that is already there (28 days, 4 weeks or 3 months, depending on the run) or type another whole number.",
        "Press **Run the back-test**. Only analysts and administrators see that button.",
        "Follow the progress in **History**. When it finishes, choose it in **Run** and read the verdict.",
      ],
      tip: "The **Purchase decisions** tab looks at something else: for each order that arrived complete, whether the stock lasted until it arrived, how many weeks of cover it landed on and whether the supplier arrived within the planned lead time, with 2 days of grace.",
    },
    {
      title: "Adjusting the forecast by hand",
      body: [
        "When you know something the history does not, adjust the product. It is done in **Inventory**, by opening a row (**Show calculation**), under **Forecast adjustments**. You can change a percentage or add units over a period. Analysts and administrators do it, and a reason is required. The change cannot go below -100% or above +1,000%, and one adjustment covers at most 400 days.",
        "The adjustment reaches the order only on the days it covers, inside the whole period the order has to cover (lead time plus order frequency). A +30% during 6 days adds 30% of what sells in those 6 days, not 30% of the whole period. The breakdown names who adjusted, how much and why. A new adjustment over the same dates replaces the previous one, and a 0 clears the effect without erasing the record.",
        "When the sales arrive, the **Value of your forecast adjustments** card compares the adjusted forecast with the one the model made on its own, on the same sales. An improvement of more than 2% says your adjustments helped; a worsening of more than 2%, that they got in the way. With fewer than 5 points it gives no opinion.",
      ],
      steps: [
        "In **Inventory**, open the product's row and scroll to **Forecast adjustments**.",
        "Press **Adjust forecast** and choose **Percentage** or **Units over the period**.",
        "Enter the change, **From**, **To** and the **Reason**. If you choose Other, the detail is required.",
        "Press **Save adjustment** and watch how the quantity to order changes.",
      ],
      warn: "An adjustment in units needs the forecast to have sales on those dates, because the units are turned into a percentage of them. If it has none, use a percentage.",
    },
    {
      title: "Events, one-off periods, announced orders and new products",
      body: [
        "An **event** (Easter, Black Friday) raises the demand of every product, or of one category, family or product with **Adjust per product**. It is recorded in **Inventory**, under **Events and seasons**, with a multiplier from ×1.2 to ×3.0. It also counts only on the days it covers inside the period the order has to cover (lead time plus order frequency), even if they fall after the order arrives. The **LatAm calendar** tab brings known dates by country, and its multipliers are a starting estimate.",
        "A **one-off period** is the opposite: something that happened and will not repeat, such as a single huge order. It is excluded in **Forecasts**, below the chart, and it is replaced by the typical value of its neighbors at the next training. A **commitment** is a future order a customer already announced: in **Analysis**, **Committed demand**, it counts the quantity times its probability if the delivery falls inside what your order has to cover.",
        "A **new** product has no history. With **Forecast by analogy** you say which products it will resemble (up to 5) and with what factor (from 0.1 to 10). Its range is 1.5 times wider than those products' range, and its own model replaces it as soon as there is one. A product with **intermittent** sales (40% or more of the periods at zero) has models made for that case. If the **Purchasing Panel** warns that its cushion cannot guarantee the level you chose, check the quantity before approving.",
      ],
      tip: "Control question: if what you know is about the future, use an adjustment, an event or a commitment. If it is about the past and will not repeat, exclude the period. If there is no past, use an analogy.",
    },
    {
      title: "Scenarios, History, Demand plan, Consensus and Impact",
      body: [
        "**Scenarios** simulates rules (demand change, promotion, supplier delay, safety stock) and compares the current plan with the simulated one in money and units. It changes nothing. **History** keeps every run: archiving takes it out of planning and restoring brings it back. A run with its daily, weekly and monthly views counts as one saved forecast, and an archived one has to be restored before it can be trained again.",
        "**Demand plan** freezes a version (forecast plus adjustments plus commitments) so somebody can approve it. It is a record and a measurement: it does not change purchases. It appears in the menu once there is a saved version; before that you open it from the search box (Ctrl+K). **Consensus** does reach purchases: each area (Sales, Finance, Operations) proposes its adjustment, a rule joins them and an approver publishes the result. On the dates it covers, it replaces the manual adjustment.",
        "**Impact** counts what you did: orders generated, urgent lines ordered, purchase value and **adoption rate** (of the recommendations you decided on, how many you followed). The card **What if you had bought with StockAI?** replays your history with StockAI's ordering rule and with a simple rule (every month order what sold the month before). It is a simulation and it says so.",
      ],
      warn: "**Update with the new sales** creates a new forecast with the same models and leaves the previous one untouched. That new forecast also takes one place in the saved forecasts limit.",
    },
  ],
  examples: [
    {
      title: "WAPE and bias over five weeks",
      situation: "A product had five forecast weeks and the sales are now known. What verdict does Forecast vs. reality show?",
      table: {
        head: ["Week", "Forecast", "Sold", "Difference (no sign)"],
        rows: [
          ["1", "120", "110", "10"],
          ["2", "130", "100", "30"],
          ["3", "100", "100", "0"],
          ["4", "130", "120", "10"],
          ["5", "90", "70", "20"],
          ["Total", "570", "500", "70"],
        ],
      },
      steps: [
        "WAPE: 70 ÷ 500 = 0.14, that is 14%.",
        "Accuracy: 100% - 14% = 86%.",
        "Bias: (570 - 500) ÷ 500 = +0.14, that is +14%.",
        "There are 5 compared points, exactly what it takes to give a verdict.",
      ],
      result: "The verdict is that the forecasts are on target (14% is less than 20%), but the direction says they tend to overshoot (14% is more than 10%). It is right in size and always wrong upward: watch out for overstock.",
    },
    {
      title: "Why the model with more error wins",
      situation: "Over four days, 50 units sold each day. Model A said 45 every day and model B said 57. The cost counts 3 for each unit short and 1 for each unit left over.",
      table: {
        head: ["Model", "Difference per day", "Error (WAPE)", "Cost per day"],
        rows: [
          ["A (45)", "5 short", "5 ÷ 50 = 10%", "3 × 5 = 15"],
          ["B (57)", "7 over", "7 ÷ 50 = 14%", "1 × 7 = 7"],
        ],
      },
      steps: [
        "By error, A is better: 10% against 14%.",
        "By cost, B is better: 7 against 15.",
        "The distance is far more than 10%, so it is not a near tie.",
      ],
      result: "B wins. With A you are 5 units short every day, which are lost sales. With B you have 7 left over, which sell later.",
    },
    {
      title: "How much a +30% adjustment for six days moves",
      situation: "A product sells 40 per day according to the forecast. The supplier takes 15 days, no order frequency is declared (the app assumes 7 days, so 22 are covered) and the safety stock is 90. You have 500 and nothing is on the way. You adjust +30% for the next 6 days because of a promotion.",
      steps: [
        "The 6 promotion days fall inside the 22 the order covers (15 of lead time and 7 of order frequency).",
        "Extra units on those days: 40 × 0.30 × 6 = 72.",
        "Demand over the 22 days: 40 × 22 + 72 = 952.",
        "Reorder point before: 40 × 22 + 90 = 970. Suggested order before: 970 - 500 = 470.",
        "Reorder point with the adjustment: 952 + 90 = 1,042. Suggested order with the adjustment: 1,042 - 500 = 542.",
        "Check: 542 - 470 = 72.",
      ],
      result: "The adjustment adds 72 units to the order, exactly what sells extra in those 6 days. The adjustment counts only on the days it covers: the other 16 days of the period keep selling 40.",
    },
    {
      title: "A new product by analogy",
      situation: "You launch a new shampoo. You say it will resemble two others with a factor of 0.8. Their weekly forecasts are these:",
      table: {
        head: ["Week", "Reference 1", "Reference 2", "Calculation", "New product"],
        rows: [
          ["1", "40", "60", "(40 × 0.8 + 60 × 0.8) ÷ 2", "40"],
          ["2", "45", "55", "(45 × 0.8 + 55 × 0.8) ÷ 2", "40"],
          ["3", "50", "70", "(50 × 0.8 + 70 × 0.8) ÷ 2", "48"],
        ],
      },
      steps: [
        "Each reference is multiplied by the factor and they are averaged together.",
        "Week 1: (32 + 48) ÷ 2 = 40.",
        "The range is 1.5 times the references' range and never goes below a floor: for week 1, around 15 units on each side.",
        "For it to have a signal and a quantity to order, its stock also has to be on record.",
      ],
      result: "The new product is planned with 40, 40 and 48. Its row carries the **By analogy** mark and low confidence until it has a model of its own.",
    },
  ],
  cases: [
    {
      title: "The catering order that will not repeat",
      business: "Bakery delivering to coffee shops",
      situation: "A product sold 200, 210, 190, 900 and 200 units over five weeks. The 900 were a one-off order for an event. The average of the five is 340, and the next forecast came out high.",
      steps: [
        "They open **Forecasts**, choose the product and scroll to **Excluded one-off periods**.",
        "They press **Exclude a period**, enter the dates of that week and the reason **One-off order**.",
        "They press **Exclude from the baseline**. The line keeps the name of whoever did it and says it applies at the next training.",
        "They train again from **My sales** with this month's file.",
      ],
      outcome: "The ordinary weeks average (200 + 210 + 190 + 200) ÷ 4 = 200. The forecast no longer leans on the week of 900, and the exclusion can be undone if needed.",
    },
    {
      title: "Back-to-school season already has a date",
      business: "Stationery shop, one warehouse",
      situation: "Notebooks sell 30 per day. The supplier takes 20 days and the season takes up 8 of those days, with sales 2.5 times higher.",
      steps: [
        "In **Inventory** they open **Events and seasons** and press **Add event or season**.",
        "They type the name, the dates and choose ×2.5 (very high) in **Demand multiplier**. They save with **Save event**.",
        "They press **Simulate** on that event to see which products would not make it and by what date to order.",
        "They open the notebooks row and read that an active event affects the calculation.",
      ],
      outcome: "The 8 season days fall inside the 27 the order covers (20 of lead time and the 7 days of order frequency the app assumes). On those days 30 × 1.5 = 45 more sell per day: 360 extra units, and demand goes from 810 to 1,170. The suggestion goes up by 360 units without touching the saved forecast.",
    },
    {
      title: "A launch with no history",
      business: "Cosmetics distributor",
      situation: "A new cream arrives. It resembles two creams that sell 12 and 20 per day, but they expect 25% less. With no history, the product shows as **No data**.",
      steps: [
        "They load the new cream's stock in **Inventory**.",
        "In **Analysis**, **Committed demand**, they look for **Forecast by analogy (new products)** and press **Define an analogy**.",
        "They enter the new code, the two reference codes, factor 0.75 and the launch date. They save with **Save analogy**.",
        "They open the row and read where the number comes from.",
      ],
      outcome: "Demand comes out at (12 × 0.75 + 20 × 0.75) ÷ 2 = 12 per day. The product now has a signal and a quantity, with the **By analogy** mark. When it has a model of its own, the analogy retires by itself and stays on record.",
    },
    {
      title: "The fleet that bought ahead",
      business: "Heavy vehicle parts",
      situation: "A filter sells 6 units in the 15 days the supplier takes, with many days at zero. A transport company announces 40 units for 10 days from now and the probability that it buys is 75%. There are 10 in stock, the cushion is 5, nothing is on the way and the app assumes 7 days of order frequency (22 are covered).",
      steps: [
        "In **Inventory**, **Analysis**, **Committed demand**, they press **Add commitment**: product, date, 40 units, customer and 75%.",
        "They open the filter's row and see the commitment named in the breakdown.",
        "If the **Purchasing Panel** warns that the product is intermittent, they review the quantity with the account's salesperson before approving.",
        "When the customer picks up, they press **Mark fulfilled** on the commitment.",
      ],
      outcome: "The commitment adds 40 × 0.75 = 30 units. Normal sales over the 22 days are 6 ÷ 15 × 22 = 8.8. The need goes from 8.8 + 5 - 10 = 3.8 (4 are ordered) to 8.8 + 30 + 5 - 10 = 33.8 (34 are ordered), and the signal goes from Order soon to Order NOW. Without the commitment, the forecast had no way of knowing.",
    },
    {
      title: "Do we believe it or not?",
      business: "Grocery wholesaler, two buyers",
      situation: "One buyer distrusts the weekly forecast and keeps using a spreadsheet. There are no later sales yet to compare with.",
      steps: [
        "They open **Forecast vs. reality**, choose the run and press **Run the back-test** with 4 weeks held out.",
        "When it finishes, they choose the back-test in **Run** and read the verdict: 4,400 units forecast against 5,000 sold, with 900 of total difference.",
        "They click the first rows of **By product (the ones that missed most first)** and see that the misses are in a line that grew.",
        "They upload the latest sales, train again and repeat the back-test.",
      ],
      outcome: "The WAPE is 900 ÷ 5,000 = 18%: on target. The bias is (4,400 - 5,000) ÷ 5,000 = -12%: they tend to fall short. The conversation moves from 'I don't believe it' to 'let's look at this line'.",
    },
  ],
  mistakes: [
    {
      wrong: "Reading the Likely line as exactly what will sell.",
      instead: "Read the line together with the range. The line is the expected sale; the range says how far it can drift.",
    },
    {
      wrong: "Raising a product's forecast by 50% for the whole month because of a three-day promotion.",
      instead: "Put only the three days in the adjustment. StockAI spreads the effect over the days it really covers.",
    },
    {
      wrong: "Recording the same event and also a manual adjustment for the same reason.",
      instead: "Choose one. The two multiply each other and you would end up counting the promotion twice.",
    },
    {
      wrong: "Excluding a peak that repeats every year, like December.",
      instead: "Peaks that repeat are seasonality and the model has to see them. Exclude only what will not happen again.",
    },
    {
      wrong: "Judging the forecast with two weeks of sales.",
      instead: "Wait until there are more compared points or run a back-test. With fewer than 5 points StockAI gives no verdict either.",
    },
    {
      wrong: "Approving a Demand plan and expecting the purchase suggestions to change.",
      instead: "The Demand plan is a record. To move purchases use adjustments, events, commitments or a published Consensus.",
    },
  ],
  tryIt: [
    {
      task: "With the sample data (the **▶ Try with sample data** button in **My sales**), open **Forecasts** and choose SKU-001, Aceite de Oliva 1L. Read the three cards.",
      check: "The **How long your stock lasts** card talks about a supplier that takes 10 days and **What to order** carries a quantity above zero.",
    },
    {
      task: "Switch to **Technical view**, open the **Metrics** tab and look for the rows that start with 'Reference'.",
      check: "No reference carries the **BEST** label, even if one of them has a small error. The models are sorted by **Cost**.",
    },
    {
      task: "In **Inventory**, open the row of SKU-001, write down the quantity to order and save a +20% adjustment for Promotion, from today and for two weeks.",
      check: "Under **Forecast adjustments** you see 'Adjusted by' with your name, +20% and Promotion, and the quantity to order went up. Save another adjustment of 0 on the same dates and it goes back to the previous figure.",
    },
    {
      task: "In **Scenarios**, before simulating anything, press the example **Supplier 7 days late** and then **Service level 99%**.",
      check: "The result compares **Current plan** and **Scenario**. Back in **Inventory**, the quantities are the same as before: simulating changed nothing.",
    },
    {
      task: "Open **Forecast vs. reality** with the sample run and press **Run the back-test** with the value that is already there. (A trial account has room for it.)",
      check: "A run with the **Back-test** mark appears in **History**. When it finishes and you choose it in **Run**, you see a verdict with its error percentage.",
    },
  ],
  faq: [
    {
      q: "Can I choose which model a product is bought with?",
      a: "No. In the **Technical view** you can look at another model's curve on the chart, but the purchase comes from the model chosen by cost. If a number does not convince you, correct it with an adjustment, which is recorded and measured.",
    },
    {
      q: "Why does the reorder point in the Inventory tab of Forecasts not match the one in Inventory?",
      a: "The one in Forecasts was calculated at training time. The one in **Inventory** is recalculated with today's lead time, order frequency, events and adjustments. For buying, Inventory is the one that counts.",
    },
    {
      q: "Does a manual adjustment retrain the model?",
      a: "No. The saved forecast stays as it is. The adjustment is applied on top, in the suggested quantity, and the breakdown names it.",
    },
    {
      q: "I uploaded new sales. Does the forecast update by itself?",
      a: "No. **Update with the new sales** appears, which creates a new forecast with the same models, or you can train again from **My sales**. The previous forecast is not modified.",
    },
    {
      q: "What do I do with a product that was left out of the forecast?",
      a: "Look at the reason in the notice in **Inventory**. If it says it has few records (at least 20 are needed), wait until there is more history and use an analogy in the meantime.",
    },
    {
      q: "Who can look and who can change things?",
      a: "Every role sees forecasts, comparisons, scenarios and Impact. Adjusting, excluding periods, running back-tests, saving scenarios, archiving and restoring is for analysts and administrators. **Consensus** is published by an administrator or a designated approver.",
    },
  ],
  questions: [
    {
      q: "Your supplier takes 13 days and you order every 7, so the order covers 20 days. You adjust a product's forecast by +20% for only 5 of those days. How much does the demand used to calculate the order go up?",
      options: ["5%", "20%", "4%", "25%"],
      why: "The adjustment counts only on the days it covers, inside the 20 the order covers: 5 ÷ 20 × 20% = 5%. The other 15 days are ordinary.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Forecast vs. reality shows a WAPE of 16% and a bias of +18%, with 30 compared points. How do you read it?",
      options: [
        "It is fairly accurate, but it runs high systematically: there is a risk of overstock",
        "It is not accurate: the run should be deleted and started over with other data",
        "It runs low: there is a risk of running out of product on the next orders",
        "It cannot be judged yet because there are too few compared points",
      ],
      why: "Up to 20% of WAPE is 'on target'. A bias above +10% says it tends to overshoot. Both things can be true at once.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "A back-test finished and a coworker fears that tomorrow's purchases will come from it, because it was calculated on incomplete data. What do you tell them?",
      options: [
        "That a back-test is never used for planning or for the traffic light",
        "That it has to be archived right away so the traffic light does not pick it up",
        "That it will be used only if no other run was trained this week",
        "That it will be used only for the class C products",
      ],
      why: "The back-test exists to measure. It is marked and planning always ignores it, whether it is active or archived.",
      more: "/docs/tutorial-datos-y-analisis/precision",
    },
    {
      q: "Next week a product arrives with no previous sales, similar to two others you already sell. What do you do so it has a suggested quantity?",
      options: [
        "Define an analogy with those two products and load its stock",
        "Upload a file with invented sales for the last three months",
        "Wait 20 periods without doing anything, because there is no other way",
        "Copy the card of one of the similar products and change its code",
      ],
      why: "The analogy uses the forecast of the similar products, with a factor. Without stock on record, the traffic light cannot give a signal even if the analogy exists.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "A buyer adjusted a product by +10% from the 1st to the 30th. Then a Consensus of -5% for that product was published from the 10th to the 20th. What applies?",
      options: [
        "The Consensus from the 10th to the 20th and the buyer's adjustment on the other days",
        "Both at once during the whole month, one on top of the other",
        "Only the buyer's adjustment, because it was made first",
        "Neither of them, until somebody settles the difference",
      ],
      why: "The published Consensus replaces the manual adjustment only on the dates it covers. Applying both would count the same opinion twice.",
      more: "/docs/tutorial-datos-y-analisis/consenso",
    },
    {
      q: "At Easter your whole store sells more and you want this week's orders to take it into account already. What do you use?",
      options: [
        "An event in Events and seasons, with its dates and its multiplier",
        "A Promotion rule in Scenarios, saved with the name of the holiday",
        "A one-off period exclusion with the dates of Easter week",
        "A version of the Demand plan approved before the holiday",
      ],
      why: "The event enters the suggested quantity when it falls inside the period the order covers (lead time plus order frequency). Scenarios only simulates, excluding is for something that already happened and the Demand plan is a record.",
      more: "/docs/tutorial-datos-y-analisis/escenarios",
    },
  ],
}
