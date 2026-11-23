import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Prepare a sales file the app can read without unnecessary questions.",
    "Decide well what to do with returns, repeated rows, doubtful dates and several stores.",
    "Choose the detail (daily, weekly or monthly), the period and the training speed that fit your history.",
    "Know what happens while the app trains and what you can get ahead on in the meantime.",
    "Keep the forecast current with new sales without filling up your saved forecasts.",
  ],
  sections: [
    {
      title: "Preparing the file",
      body: [
        "A sales history is a list that says which product sold, on what day, and how many units. The first row holds the column names and each row below is one product on one date. The three required columns are the date, the product code (also called SKU, the code you identify it by) and the quantity sold in units, not in money. The file needs at least those three columns.",
        "The other columns are optional: store, inventory, lead time, price, cost and promotions. You can leave them in or delete them. If your file has the inventory column, your stock is updated too.",
        "The maximum file size depends on the plan: 25 MB on Free, 100 MB on Pro and 500 MB on Max. On a 24-hour trial account it is 100 MB.",
      ],
      steps: [
        "Go to **My sales** and open the guide below the upload area. It lists the **Required** and **Optional** columns.",
        "Click **Download CSV template** or **Download Excel template (.xlsx)** and compare it with what your system exports.",
        "Export your sales with all the history you have. With 20 dates of one product it can already train; with about 6 months the purchase suggestion becomes reliable.",
        "Drag the file onto the upload area or click to choose it.",
      ],
      tip: "Use the same product code in sales and in inventory. If one says 00123 and the other 123, the app cannot join demand with stock.",
      warn: "A stock file (how much there is today) is not a sales history. If you upload one here, the app tells you and offers **Go to the stock import**.",
    },
    {
      title: "Dates and codes: what the app fixes and what it asks",
      body: [
        "The app reads your file and shows **This is how we read your file**. It fixes many things by itself and lists them under **What we did for you**: it ignores title and totals rows, converts dates that came as Excel numbers, keeps leading zeros in codes, removes extra spaces and, if your file has one month per column, turns it into rows. Your original file is not touched. With **Use my file exactly as it is** you undo those fixes.",
        "When two readings are possible, it asks. The most delicate case is the date: 03/04/2026 can be April 3 or March 4. If any day in your file goes past 12, the app already knows the order and does not ask. If every date works both ways, it asks you to choose between **Day/month/year (31/12/2025)** and **Month/day/year (12/31/2025)**. A wrong choice gives no error: it moves sales to another month and the forecast comes out crooked with no warning.",
        "It also asks when the same code is written several ways, for example SKU-1 and sku-1. If it is the same product, merge them: otherwise its history is split into pieces and none of them has enough data.",
      ],
      tip: "If you can choose the format in your system, export dates as 2026-01-31. That form has only one reading.",
    },
    {
      title: "Problems in the file: three kinds",
      body: [
        "First kind, the ones with no fix: the file is empty, there is no date column, there are no numbers, every row has the same date, the product column changes on every row (it is an invoice number), all sales are zero, or no product reaches 20 periods. You will see **This file cannot produce a forecast**, with the reason. There is no button to continue anyway: you correct the chosen column or upload another file with **Upload another file**.",
        "Second kind, the ones you decide: they appear under **There is something you have to decide first**, each with its options and what happens with each one. They include negative quantities, several rows of the same product on the same day, dates before the year 2000 or more than 365 days in the future, 30 days or more in which no product sold anything, quantities that look like a running total, quantities that look like money, and 10% or more empty quantities. The option marked **recommended** is the most common one, but only you know what happened. While an answer is missing, the continue button stays off.",
        "Third kind, notices: they do not stop the training. For example, sales far outside the normal range, products with fewer than 20 periods (they get a simpler forecast), or no inventory column, because without it a day with no sales looks the same as a day with no product.",
      ],
      tip: "Before uploading a CSV, the browser checks it and names the bad rows by number. If more than 20% of the dates or quantities are wrong, or more than 10% of the rows have a different number of columns, the file is rejected without being uploaded. With fewer, it warns you and goes on.",
    },
    {
      title: "Returns, repeated rows and several stores",
      body: [
        "A return usually comes as a negative quantity. You have three options: subtract it from the sales of the same day and product (the recommended one; if a day has more returns than sales it becomes 0), read it as 0, or remove those rows. Subtracting is right when the return belongs to that same day.",
        "Several rows of the same product on the same day can mean two things. If your system exports one row per sale, they must be added up. If each new row corrects the previous one, keep the last. Getting this wrong doubles the demand or cuts it to a fraction.",
        "If you sell in several stores, map the branch column to **Store**. That way two rows of the same day in two branches do not count as repeated. The app adds up all the stores and makes a single forecast per product with the total.",
      ],
      steps: [
        "In the **Confirm columns** step, click **Show all columns (advanced)**.",
        "Find **Store** and choose the branch column. If you do not have that column, leave it at **Not in my file**.",
        "Check the list of points to decide: when you choose the store, the file is checked again.",
        "Click **This looks good, continue →**.",
      ],
      warn: "The app does not make a separate forecast per branch: it forecasts the total of each product.",
    },
    {
      title: "Detail: daily, weekly or monthly",
      body: [
        "The detail is how often sales are summed up. The app looks at the distance between the distinct dates in your file: if it is normally one day, it is daily; up to 8 days, weekly; up to 35 days, monthly. With **Auto (recommended)** it trains the finest detail your data has and also the coarser ones that reach at least 20 periods: 20 weeks with sales for weekly and 20 months for monthly.",
        "A monthly file cannot be turned into daily. If you ask for a detail your data does not have, the app does not fail: it trains what it can, same as Auto.",
        "The daily, weekly and monthly views of one training count as a single saved forecast. The app calculates your purchases with the finest one available. An administrator can change it in **My account**, under **How often your purchases are calculated**; that change affects the suggested quantities and the alerts of the whole company.",
      ],
      tip: "If some products are reported daily and others monthly, split the file or use the coarser detail for all of them. Mixed together, the monthly product is read as if it sold every day and its purchase comes out far too low.",
    },
    {
      title: "Period, country and speed",
      body: [
        "Under **Options** you choose the period, that is, how far ahead the forecast looks (also called the horizon): **4 weeks**, **8 weeks**, **6 months** or **Another period**, up to 365 days. Each detail has its reach: daily gets to 90 days, weekly to 26 weeks and monthly to 12 months. If you ask for more, the screen says how far it will go.",
        "As a guide, plan up to a third of your history. If you go past that, the app does not skip the columns step and shows you a notice; you can go on. On the other hand, if you set a supplier's lead time or order frequency, the app lengthens the period when needed: it adds the two, adds a 15% margin and says so on screen. It never shortens it.",
        "The country is used for public holidays. The speed decides how many models compete: a model is one way of calculating the forecast, and for each product the winner is the one that does best in tests against your past sales. **Fast** uses 3, **Balanced** 5 and **More accurate** 6. The safety cushion is measured the same way in all three.",
      ],
      tip: "With a large catalog, start with **Fast** to check that the data is right. Once you trust the file, repeat with **Balanced**.",
    },
    {
      title: "While it trains",
      body: [
        "The screen **The system is learning** shows progress in three stages: **Read and check your sales**, **Train the forecast models** and **Work out what and how much to order**. It can take a few minutes. You do not have to sit and watch: the training goes on in the server, and at the top you will see **Training** with the percentage while you use other screens.",
        "If your company has no stock yet, the same screen offers **While it trains: upload your inventory**. Without stock the forecast comes out, but the app cannot tell you how much to order.",
        "If you stay on the screen, at the end **Forecasts** opens with the result. That forecast becomes the one the whole app uses. If the calculation fails, the screen says why, and **Try again** reuses the file you already uploaded. If the app skipped the columns step because it recognized them, **Change columns** lets you go back.",
      ],
      warn: "Each training uses one of the day's trainings: 1 on Free, 10 on Pro and 40 on Max; on a trial account, 1. The sample data uses one too.",
    },
    {
      title: "Keeping it current and looking after your ceiling",
      body: [
        "When you have new sales, go to **Data sources**, open your file and use **Update file**. **Add sales** adds the new days, updates a day that was already there and deletes nothing. **Replace everything** is for a corrected file with the whole history; the previous file is kept aside.",
        "Then, in **Forecasts**, **Update with the new sales** appears: it makes a new forecast with the models that already learned, without retraining and without using one of the day's trainings. If the new sales reach too far beyond where the training ended, or if the rhythm of the dates changed, you will need to train again. You can also schedule it: **Settings**, **Automation**, **Schedules** (administrators only). If there are no new sales, the run does not train and that is noted.",
        "Saved forecasts have a ceiling per plan: 3 on Free, 20 on Pro, 100 on Max and 2 on a trial account. Active ones count, including those left half configured, and a forecast made with **Update with the new sales** counts on its own. To free a slot, open **History** and use **Archive**: nothing is deleted and you can **Restore** it whenever you want. An archived forecast must be restored before it can be trained again. Scheduled runs archive their own previous runs.",
      ],
      tip: "If a run has a daily and a weekly view, archive both: the slot is freed when none of its views stays active.",
    },
  ],
  examples: [
    {
      title: "Which views come out of each file",
      situation: "Four companies upload different files with **Auto (recommended)**. The rule: the file's own detail always comes out; a coarser one comes out if the history has at least 20 of its periods.",
      table: {
        head: ["File", "Weeks approx.", "Months", "Views that come out"],
        rows: [
          ["Daily, 90 days (Jan to Mar)", "13", "3", "Daily"],
          ["Daily, 15 months (sample data)", "65", "15", "Daily and weekly"],
          ["Weekly, 120 weeks", "120", "28", "Weekly and monthly"],
          ["Monthly, 24 months", "n/a", "24", "Monthly"],
        ],
      },
      steps: [
        "90 days are about 13 weeks: fewer than 20, so there is no weekly view. No monthly one either.",
        "15 months are about 65 weeks: above 20, there is a weekly view. 15 months is fewer than 20, no monthly.",
        "The weekly file cannot give a daily view. 120 weeks are about 28 months: above 20, there is a monthly view.",
        "The monthly file can only give monthly.",
      ],
      result: "Each company uses a single saved forecast, even though the second and the third get two views.",
    },
    {
      title: "The period in steps of each detail",
      situation: "The period is chosen in days and the app converts it into steps: days divided by 1, 7 or 30, rounded up. Minimum 2 steps; maximum 90 days, 26 weeks or 12 months.",
      table: {
        head: ["You choose", "Days", "Daily", "Weekly", "Monthly"],
        rows: [
          ["4 weeks", "28", "28", "4", "2"],
          ["8 weeks", "56", "56", "8", "2"],
          ["6 months", "180", "90", "26", "6"],
        ],
      },
      steps: [
        "4 weeks in monthly: 28 divided by 30 is less than 1, it rounds to 1 and the minimum raises it to 2.",
        "8 weeks in monthly: 56 divided by 30 is 1.87, it rounds to 2.",
        "6 months in daily: 180 is above the maximum, it stays at 90 days.",
        "6 months in weekly: 180 divided by 7 is 25.7, it rounds to 26, exactly the maximum.",
      ],
      result: "If you need to look 6 months ahead, daily detail does not reach: use weekly or monthly. The screen tells you when you choose.",
    },
    {
      title: "Three ways to treat a return",
      situation: "A product has these rows: on Monday it sold 12 and 2 were returned; on Tuesday there was only a return of 4; on Wednesday it sold 9. Rows of the same day are added up.",
      table: {
        head: ["Option", "Monday", "Tuesday", "Wednesday", "Total"],
        rows: [
          ["Subtract from the same day (recommended)", "10", "0", "9", "19"],
          ["Read negatives as 0", "12", "0", "9", "21"],
          ["Remove the negative rows", "12", "no row", "9", "21"],
        ],
      },
      steps: [
        "Subtract: Monday 12 minus 2 is 10. Tuesday 0 minus 4 would be negative, it becomes 0. Total 10 + 0 + 9 = 19.",
        "Read as 0: Monday's return does not count, 12 remain. Total 12 + 0 + 9 = 21.",
        "Remove: Monday 12, Tuesday disappears from the history, Wednesday 9. Total 21 and one date fewer.",
      ],
      result: "Subtracting is closest to what was really consumed. The other two leave demand 2 units too high in just three days.",
    },
    {
      title: "Three branches on the same day",
      situation: "On June 5 a product sold 10 at Centro, 4 at Norte and 2 at Sur. The file has one row per branch.",
      steps: [
        "With the column mapped to **Store**: the app understands three branches and adds 10 + 4 + 2 = 16.",
        "Without **Store**, choosing to add up the rows of the same day: also 16.",
        "Without **Store**, choosing to keep only the last row: only Sur remains, 2.",
        "The difference: 16 minus 2 is 14 units that disappear that day.",
      ],
      result: "With several branches, map **Store**. Keeping the last row would erase 14 of the 16 units sold.",
    },
  ],
  cases: [
    {
      title: "The bakery that records returns",
      business: "Bakery delivering to 30 neighborhood stores, 45 products, Free plan",
      situation: "Its system exports sales per day and, on the next day, bread returns as negative quantities. It has 8 months of history and buys flour every week.",
      steps: [
        "In **My sales** they drop the file. The app shows there are negative quantities under **There is something you have to decide first**.",
        "Since their system records the return with the next day's date, they change the report so it comes out with the date of the sale and export it again.",
        "With the corrected file they choose to subtract the returns from the sales of the same day.",
        "Under **Options** they leave **4 weeks** and **Auto (recommended)**, and choose their country for holidays.",
        "They click **This looks good, continue →** and, while it trains, upload their stock.",
      ],
      outcome: "The demand the app sees is the bread that was really consumed. With 8 daily months they get the daily and weekly views, and use one of their 3 saved forecasts.",
    },
    {
      title: "Parts that arrive by ship",
      business: "Auto parts importer, 900 products, Pro plan",
      situation: "Its main supplier takes 75 days and they order once a month. The buyer had chosen 8 weeks and did not understand why the app talked about more days.",
      steps: [
        "In the supplier's record they have **Lead time (days)** at 75 and **Order frequency (days)** at 30.",
        "Under **Options** they leave 8 weeks, which is 56 days. The screen says it will extend the horizon: 75 + 30 is 105 days and, with the margin, 121.",
        "They choose **Weekly** because they have 3 years of history and care more about the trend than about each day.",
        "The app trains 18 weeks, which cover the 121 days.",
      ],
      outcome: "Today's order is calculated with a forecast that reaches until the next ship can arrive, instead of 56 days that fell short halfway.",
    },
    {
      title: "Four clothing stores, one file",
      business: "Clothing chain with 4 stores and central purchasing, 700 products, Pro plan",
      situation: "The file has one row per store, product and day. On the first upload the app asked about repeated rows and somebody chose to keep the last one.",
      steps: [
        "The buyer sees in **Forecasts** that a T-shirt that sells about 16 a day appears with 3.",
        "In **My sales** they open **Use a file you already uploaded**, choose the file and click **Use**.",
        "They click **Show all columns (advanced)** and map the branch column to **Store**. The question about repeated rows disappears.",
        "They train again and archive the wrong forecast in **History**.",
      ],
      outcome: "Each product has the total of the four stores, and the bad forecast no longer takes a slot, without being deleted.",
    },
    {
      title: "The stationery store with months in columns",
      business: "Wholesale stationery store, 80 products, Free plan",
      situation: "Its system only gives a monthly table: products in rows and months in columns, without the year. It has 34 months.",
      steps: [
        "They upload the Excel file as it is. The app recognizes that each column is a month and asks which year they are from.",
        "They answer the question and check under **What we did for you** that the columns became rows.",
        "They leave **Auto (recommended)**: their data is monthly, so the monthly view comes out.",
        "Under **Another period** they choose 6 months, less than a third of the 34 they have.",
      ],
      outcome: "They get a monthly forecast without rebuilding the table by hand. It is enough for back-to-school season; if one day they want to see weeks, they need to export sales by date.",
    },
    {
      title: "The wholesaler that runs on its own every morning",
      business: "Grocery wholesaler, 640 products, Pro plan",
      situation: "Its system exports the month-to-date total, and in February 34 days of data were lost in a server change. Besides, nobody remembers to update the forecast.",
      steps: [
        "On upload, the app says the quantities look like a running total. They choose to convert to sales per period.",
        "It also reports the stretch with no sales. Since the company did sell and the data was lost, they leave the gap as it is instead of filling it with 0.",
        "With the forecast finished, the administrator opens **Settings**, **Automation**, **Schedules**, chooses the frequency and checks **Fast daily mode**.",
        "They click **Save schedule**. Every morning their file is taken from the connected folder and, if there are new sales, the forecast moves forward.",
      ],
      outcome: "The model does not learn a collapse that never happened, and the forecast moves on its own. Days with no new data stay under **Recent scheduled runs** with their reason.",
    },
  ],
  mistakes: [
    { wrong: "Choosing the invoice number as the product. Each product would have a single sale and there is nothing to learn.", instead: "Choose the column that repeats across many rows: the code or name of the item." },
    { wrong: "Using the sales-in-money column as the quantity. The app would ask for thousands of units.", instead: "Choose the units column. If the file only has money, export it again with units." },
    { wrong: "Filling a month that was not exported with 0. The model learns that the whole catalog collapsed.", instead: "Get the missing data. If it does not exist, leave the gap exactly as it is." },
    { wrong: "Uploading only the last month with **Replace everything**. The history is reduced to that month.", instead: "For new days use **Add sales**. **Replace everything** is only for the full history." },
    { wrong: "Planning 6 months with 5 months of history. The numbers look exact, but they are not reliable.", instead: "Plan up to a third of what you have: with 5 months, about 7 weeks." },
    { wrong: "Choosing any option to make the question about dates or repeated rows go away.", instead: "Open the file and look at three real rows. Each option says what happens if you are wrong." },
  ],
  tryIt: [
    {
      task: "In **My sales**, click **Download CSV template**. Open the file, change the first two quantities to N/D, save it and upload it.",
      check: "**We could not use this file** appears with the group **Non-numeric quantities**, which names rows 2 and 3. The file was not uploaded.",
    },
    {
      task: "In **My sales**, open **Options**, choose **Daily** and then **6 months**. Then switch to **Weekly**.",
      check: "With Daily you see the notice that this detail reaches up to 3 months. With Weekly the notice disappears.",
    },
    {
      task: "With the sample data already loaded, open **Use a file you already uploaded**, leave **6 months** in Options and click **Use** on demo_ventas.csv. Do not continue.",
      check: "The app stays on **Confirm columns** and says that with 456 days of history it recommends planning up to 152 days (456 divided by 3).",
    },
    {
      task: "Open **History**. Find the unfinished upload from the previous exercise, click **Archive** and then, under **Show**, choose **Archived**.",
      check: "The upload appears in the archived list with the **Restore** button. It was not deleted and it no longer takes a slot.",
    },
    {
      task: "With an administrator user, open **Automation**, **Schedules**, and check and uncheck **Fast daily mode** without saving.",
      check: "Under **What happens on each run, in this order** the third step changes: train a new forecast, or move forward with the models already trained.",
    },
  ],
  faq: [
    { q: "Can I close the tab while it trains?", a: "Yes. The training runs in the server. If you come back to **My sales** while it is still going, you will see the real progress. The only tab you should not close is the one where the file is still uploading." },
    { q: "Do I need to load prices and stock to forecast?", a: "No. Date, product and quantity are enough. For the app to suggest how much to buy you do need stock, and to see money you need the cost or the price." },
    { q: "Does the sample data change my inventory?", a: "It loads made-up sales for 14 products and stock for those 14, but only for codes you do not have yet. It does not overwrite your stock. It does use one of the day's trainings and takes a saved forecast." },
    { q: "Why does History show two rows for the same training?", a: "They are its views, for example the daily and the weekly one. For the plan ceiling they count as a single saved forecast." },
    { q: "What happens with a new product with few sales?", a: "If it has fewer than 20 periods it gets a simpler forecast and the screen says so. It improves by itself as sales accumulate." },
    { q: "Does archiving a forecast delete its results?", a: "No. It leaves the active list and stops counting toward the ceiling, but its results are kept. To train it again, restore it first." },
  ],
  questions: [
    {
      q: "Your file has returns as negative quantities, with the same date as the sale. What do you choose when the app asks?",
      options: [
        "Subtract them from the sales of the same day and product",
        "Read every negative quantity as 0",
        "Remove the rows with a negative quantity",
        "Flip the sign so they add to the sales",
      ],
      why: "Subtracting leaves the net demand of each day. Reading them as 0 or removing them leaves demand above what was really consumed, and then you buy too much.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "The app says there are several rows of the same product on the same day. You check, and each row is a different sale from a single store. What do you choose?",
      options: [
        "Add up the rows of the same day and product",
        "Keep only the last row of the day",
        "Delete the product from the file",
        "Mark the quantity as if it were money",
      ],
      why: "If each row is a sale, the day is worth the sum: 4 + 3 + 3 is 10. With the last row only 3 would remain and you would order less than a third of what you need.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
    {
      q: "Your file is weekly and under Options you asked for Daily detail. What happens when you train?",
      options: [
        "It trains weekly, and monthly if the history is long enough, because daily does not exist in the data",
        "It divides each week by 7 and trains daily",
        "The training fails and you lose one of the day's trainings",
        "The app asks you to upload the file in another format",
      ],
      why: "A finer detail than your data has cannot be invented. The app does not fail: it goes back to what it can train, same as Auto.",
      more: "/docs/conceptos/granularidad",
    },
    {
      q: "You are on Free and the app says you reached the maximum of 3 active forecasts. How do you go on without losing anything?",
      options: [
        "You archive in History one you no longer use, with all its views, and try again",
        "You delete the oldest sales file in Data sources",
        "You wait until tomorrow, because the ceiling resets every day",
        "You create another user, because each one has its own ceiling",
      ],
      why: "The ceiling counts the company's active forecasts. Archiving frees the slot and keeps the results. The ceiling that resets every day is the one for trainings, not this one.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "It is July 1 and your system exports a file with June sales only. How do you bring them in?",
      options: [
        "Update file with Add sales, and then Update with the new sales",
        "Update file with Replace everything, and then train",
        "Upload it as a new file and train with a single month",
        "Repeat a previous upload, which looks up June by itself",
      ],
      why: "Add sales adds the new days without deleting what was there. Replace everything would leave June only. Then the forecast moves forward with the models already trained.",
      more: "/docs/tutorial-datos-y-analisis/archivos",
    },
    {
      q: "You chose 8 weeks and the screen says it will extend the horizon because of a supplier that takes 60 days and that you order from every 30. Why?",
      options: [
        "Because 60 + 30 is 90 days and, with a 15% margin, 8 weeks are not enough",
        "Because 8 weeks is below the minimum your plan allows",
        "Because daily detail always reaches 90 days",
        "Because the history is too short for 8 weeks",
      ],
      why: "Today's order must last until the next one arrives: 90 days plus the margin, 104 days. The app lengthens the period when needed and never shortens it.",
      more: "/docs/tutorial-datos-y-analisis/mis-ventas",
    },
  ],
}
