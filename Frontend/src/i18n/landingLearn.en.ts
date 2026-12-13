import type { LearnCopy } from './landingLearn'

// English "Aprende" copy (translated from es in landingLearn.ts).
export const en: LearnCopy = {
  footerHead: 'Learn',
  hub: {
    label: 'Learn',
    title: 'The statistics behind StockAI, explained without formulas.',
    intro: 'Six short chapters to understand what happens between the sales file you upload and the quantity StockAI suggests you buy. No jargon, with invented examples and simulators you can move. You do not need to know math: if you manage inventory, you already know what matters.',
    metaTitle: 'Learn: the statistics of sales forecasting, without formulas',
    metaDesc: 'A guide for non-technical readers: what a time series is, how a forecast is measured, what each model does, intermittent demand, the forecast range, and how it turns into a purchase.',
    howTitle: 'How to read this guide',
    how: [
      'The chapters go in order: each one uses an idea from the previous one. If you only have five minutes, read the first and the last.',
      'The numbers in the examples and simulators are invented to illustrate. They are not from a customer and not a measured result.',
      'Every rule described here is the one the program actually applies, with the same thresholds. If something is a simplification, we say so.',
    ],
    chaptersTitle: 'The chapters',
    chapterWord: 'Chapter',
    minutesWord: 'min read',
    honestyTitle: 'What this guide does not do',
    honesty: [
      'It does not promise an accuracy percentage: that depends on your data, and the one that matters is the one you see in your account, product by product.',
      'It does not replace your judgment. A forecast learns from the past; if you know something the past does not show (a new customer, a promotion, a supplier that is closing), you have the final say.',
    ],
  },
  ui: {
    takeawaysTitle: 'What you take away',
    inAppTitle: 'Where you see it in StockAI',
    prev: 'Previous chapter',
    next: 'Next chapter',
    backToHub: 'Back to the index',
    simBadge: 'Simulator',
    formulaLabel: 'The math',
    ctaLead: 'The best way to understand it is to see it with your own products.',
    ctaTrial: 'Try it without signing up',
    ctaMethod: 'How it is calculated, in brief',
  },
  chapters: {
    // ── 1. Time series ─────────────────────────────────────────────────────
    series: {
      label: 'What a time series is',
      title: 'Your sales are a time series: level, trend, season and noise.',
      intro: 'Before forecasting, you have to look. This chapter explains how the sales of a product look over time and which parts it can be broken into.',
      metaTitle: 'What a time series is: level, trend, season and noise',
      metaDesc: 'A simple explanation of a sales time series and its four parts, and how StockAI classifies each product as stable, seasonal, intermittent or volatile.',
      summary: 'The four pieces of your sales history, and how StockAI classifies each product.',
      minutes: 5,
      sections: [
        {
          h: 'One row per day, in order',
          p: [
            'A time series is simply a list of numbers ordered by date: how much of a product you sold each day, each week or each month. Your sales file contains one series per product (and per warehouse, if you sell from several).',
            'What sets it apart from an ordinary table is that order matters. What you sold yesterday says something about what you will sell tomorrow; what you sold in the same month last year does too. Every forecast relies on that.',
          ],
        },
        {
          h: 'The four pieces',
          p: [
            'Almost any sales history can be read as the sum of four pieces:',
          ],
          list: [
            '**Level**: how much you normally sell. The height of the line.',
            '**Trend**: whether that level is going up or down over time.',
            '**Season**: a pattern that repeats. In daily sales the most common is the weekly one (with more on Fridays and Saturdays); in monthly sales, the yearly one (December, back to school).',
            '**Noise**: what is left over and nobody can predict. A customer who came early, a rainy day.',
          ],
        },
        {
          h: 'What can be learned and what cannot',
          p: [
            'A forecasting model tries to learn the first three pieces and project them forward. Noise, by definition, cannot be learned: you can only measure how much there is, and that tells you how much to trust the forecast (chapter 5 covers that).',
            'Move the simulator: with little noise, the season is visible at a glance. Raise the noise and the same pattern gets lost among the jumps. That is exactly what happens to a model with a very irregular product.',
          ],
        },
        {
          h: 'How StockAI classifies each product',
          p: [
            'Before training, StockAI looks at the series of each product and attaches one or more labels based on how it sells. The rules are simple and fixed:',
          ],
          list: [
            '**Short**: it has fewer than 20 points of history. With so little, complex models are not trained.',
            '**Intermittent**: 40% or more of the periods have zero sales (chapter 4).',
            '**Volatile**: the variation is very large compared with the average (the coefficient of variation reaches 1.5).',
            '**Seasonal**: the weekly pattern explains a clear part of the variation (a "seasonal strength" above 0.3).',
            '**Stable**: none of the above.',
          ],
        },
        {
          h: 'What the label is for',
          p: [
            'The label decides which models compete for that product. It makes no sense to use a seasonal model for a product that sells twice a month, or one for sporadic sales with one that sells every day. Chapter 3 explains which model goes with which label.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'The idea in one line', lines: ['sales = level + trend + season + noise'] },
      ],
      sim: { key: 'series', section: 2, after: 2 },
      takeaways: [
        'Your history for each product is a time series: the order of the dates matters.',
        'It reads as level, trend, season and noise. The model learns the first three; noise can only be measured.',
        'StockAI labels each product (short, intermittent, volatile, seasonal or stable) before choosing models.',
      ],
      inApp: 'On each product page, the chart of its history and the label for its sales pattern. When you upload a file, the pre-upload check warns you about products with little history.',
    },

    // ── 2. Measuring a forecast ────────────────────────────────────────────
    accuracy: {
      label: 'How a forecast is measured',
      title: 'How you know a forecast is good: its ending is hidden.',
      intro: 'A forecast is not judged by how well it explains the past, but by how well it guesses what it has not seen. This chapter explains how each model is put to the test and why running out of product weighs more than having too much.',
      metaTitle: 'How a sales forecast is measured: validation and error',
      metaDesc: 'How StockAI tests each model with hidden stretches of your history, which error it measures, why running out of stock costs three times as much, and what naive forecasts are.',
      summary: 'Validate with hidden dates, measure the error, and why running short costs more than overstocking.',
      minutes: 6,
      sections: [
        {
          h: 'The test with the answers covered',
          p: [
            'If you ask a model about dates it has already seen, it always looks good: it is like grading a student with the same questions they studied. The honest approach is to hide the end of the history, ask the model to forecast it, and compare with what was actually sold.',
            'StockAI does this not once but eight times. It cuts your history at eight different points; at each one, the model trains on everything before and forecasts what follows. That way a model does not win by luck on a single stretch.',
          ],
        },
        {
          h: 'What the error is',
          p: [
            'On each hidden date, the error is the difference between what was forecast and what was sold. There are several ways to summarize it; StockAI shows two that can be understood without formulas:',
          ],
          list: [
            '**Average error in units**: on average, how many units off it is per period.',
            '**Percentage error on sales** (WAPE): everything it got wrong, added up, divided by everything sold. 20% means that, in total, the error was a fifth of sales.',
          ],
        },
        {
          h: 'Running short does not cost the same as having extra',
          p: [
            'Being wrong on the high side and on the low side does not hurt equally. If you forecast too much, you have extra stock sitting around for a while. If you forecast too little, you lose the sale and sometimes the customer.',
            'That is why the winning model is not chosen by the plain error but by a cost in which falling short weighs three times as much as overshooting. Between two models that are wrong by the same amount, the one that errs in the direction that costs you less wins.',
          ],
        },
        {
          h: 'Naive forecasts, as a yardstick',
          p: [
            'Alongside the models, three deliberately simple forecasts are calculated: repeat the last value, repeat the previous week, and repeat the average of the whole history. They do not compete to be chosen: they serve as a yardstick.',
            'If for a product one of those naive forecasts is wrong less than all the models, StockAI flags it. That is a useful signal: that product may have no pattern to learn, or its history may not be representative.',
          ],
        },
        {
          h: 'Ties',
          p: [
            'When two models are less than 10% apart, they are considered tied. The tie goes to the one that has performed best across the rest of your catalog in that same run, so the winner does not change over a minimal difference.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'The cost used to choose', lines: ['cost = units over × 1 + units under × 3', 'the model with the lowest cost on the hidden dates wins'] },
        { kind: 'example', section: 2, after: 2, label: 'Example (invented numbers)', lines: ['Model A: over by 10 units and short by 10 → cost 10 + 30 = 40', 'Model B: over by 25 units and short by 2 → cost 25 + 6 = 31', 'B wins, even though in total it was off by 27 and A by 20.'] },
      ],
      sim: null,
      takeaways: [
        'A model is judged on dates it has not seen, across eight different cuts.',
        'StockAI shows the error in units and as a percentage of what was sold.',
        'The winner is the one that costs least: falling short weighs three times as much as overshooting.',
        'If a naive forecast beats every model, the product is flagged so you can take a look.',
      ],
      inApp: 'In Forecasts, each product shows its winning model and its error measured on the hidden dates. In Accuracy you can compare what was forecast with what was actually sold afterward.',
    },

    // ── 3. The models ──────────────────────────────────────────────────────
    models: {
      label: 'The models, explained',
      title: 'What each model does, without formulas.',
      intro: 'StockAI does not use one model: it uses several and lets them compete product by product. This chapter explains the idea behind each one and the type of product it is used for.',
      metaTitle: 'Forecasting models explained: ETS, ARIMA, Prophet, LightGBM and more',
      metaDesc: 'A formula-free explanation of the forecasting models in StockAI (ETS, ARIMA, SARIMAX, Prophet, LightGBM, XGBoost, LSTM, Croston and the global model) and which one competes for each product.',
      summary: 'The idea behind each model and why different ones compete depending on the product.',
      minutes: 7,
      sections: [
        {
          h: 'Why several models',
          p: [
            'No model is the best for everything. One that understands seasons is overkill for a product that sells evenly; one that learns from lots of data gets confused by a new product. Rather than picking one blindly, several are tested with the rule from chapter 2, and for each product the one that costs least is kept.',
          ],
        },
        {
          h: 'The classics: they look only at past sales',
          p: [],
          list: [
            '**ETS (exponential smoothing)**: an average that gives more weight to recent values and gradually "forgets" the old ones. It can follow a trend and a season. Simple and hard to fool.',
            '**ARIMA**: describes each value as a mix of the previous values and the previous errors. Good for series that move with momentum.',
            '**SARIMAX**: ARIMA with seasonality.',
            '**Prophet**: splits the series into trend, seasons and special days, and adds them up. Designed for sales with a strong seasonality and holidays.',
          ],
        },
        {
          h: 'The machine-learning models: they learn rules from the data',
          p: [],
          list: [
            '**LightGBM and XGBoost**: build hundreds of small decision trees ("if yesterday sold more than 30 and it is a Friday, then..."), each one correcting the errors of the previous one. They are fed with what sold 1, 7 and 14 days ago, averages of the last 1, 2 and 4 weeks, and the calendar: day of the week, month, national holidays, Holy Week, Christmas.',
            '**LSTM**: a small neural network that reads the last two weeks of sales and learns the shape of the curve. It needs at least 30 points of history.',
            '**Global model**: a single LightGBM trained on all your products at once. Each product is scaled to its own size, so it learns shared patterns (the fortnight effect, for example) and is most useful for products with little history, which lean on the rest of the catalog.',
          ],
        },
        {
          h: 'The sporadic-sales models',
          p: [
            '**Croston** (with the SBA correction) and **TSB** are built for products that sell nothing on many days. Chapter 4 explains them with a simulator.',
          ],
        },
        {
          h: 'Which model competes for which product',
          p: [
            'The label from chapter 1 decides who competes. A product can have several labels, and then the models for all of them compete:',
          ],
          list: [
            '**Short**: only simple forecasts (repeat the last value or the last week). With so little history, anything more complex would invent patterns.',
            '**Intermittent**: Croston and ETS.',
            '**Seasonal**: Prophet, ETS, LightGBM, SARIMAX and LSTM.',
            '**Stable**: LightGBM, XGBoost, ARIMA, SARIMAX and LSTM.',
            '**Volatile**: LightGBM, XGBoost, Prophet, ARIMA, ETS and SARIMAX.',
          ],
        },
        {
          h: 'You choose the menu',
          p: [
            'The classification only narrows the list of models you turned on: it never trains one you did not choose. If no model is left for a product, all the models you turned on compete. And the global model, if you turn it on, always runs.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 0, after: 1, label: 'The rule', lines: ['There is no favorite model: for each product, the one that costs least on the hidden dates wins.'] },
      ],
      sim: null,
      takeaways: [
        'The classics (ETS, ARIMA, Prophet) look only at the past of each product.',
        'LightGBM, XGBoost and LSTM learn rules using recent sales and the calendar.',
        'The global model learns from your whole catalog and helps products with little history.',
        'The label of each product decides which models compete, among the ones you turned on.',
      ],
      inApp: 'When you set up a training run, you choose which models to turn on. In the results, each product shows which one won and its error, and you can see the comparison among those that competed. By default the app trains LightGBM, XGBoost, Prophet, Croston and the global model (and ETS in the "More accurate" mode); ARIMA, SARIMAX, LSTM and TSB are available through the API only.',
    },

    // ── 4. Intermittent demand ─────────────────────────────────────────────
    intermittent: {
      label: 'Intermittent demand',
      title: 'When a product almost never sells: intermittent demand.',
      intro: 'A spare part that goes out three times a month, a niche medicine, a special screw. Many days at zero and then suddenly a large sale. This chapter explains why the average misleads and how these products are forecast.',
      metaTitle: 'Intermittent demand: how to forecast slow-moving products',
      metaDesc: 'What intermittent demand is, why the simple average fails, and how the Croston (SBA) and TSB methods that StockAI uses for products that sell now and then work.',
      summary: 'Products with many days at zero: why the average misleads and how they are forecast.',
      minutes: 5,
      sections: [
        {
          h: 'Many zeros',
          p: [
            'StockAI calls a product intermittent when 40% or more of its periods have zero sales. It is more common than it seems: in a hardware or auto-parts catalog it can be half of the item codes.',
            'The problem is that most models expect a line that rises and falls, not a row of zeros with jumps. They try to follow every jump and end up forecasting sales on days when there will be none, or zeros right before a large order.',
          ],
        },
        {
          h: 'The Croston idea: two questions instead of one',
          p: [
            'Instead of asking "how much sells per day?", the Croston method separates two questions: when something sells, how much does the customer take? And how many days pass between sales?',
            'Each answer is updated with an average that gives a bit more weight to recent data (10% to the new data point). The forecast is the ratio: typical size divided by typical interval, with a small correction (the SBA one) because the original Croston tends to overshoot.',
          ],
        },
        {
          h: 'The forecast is a rate, not a calendar',
          p: [
            'The result is a flat line: "on average, 0.4 units per day". It does not say which day the customer will come, because that cannot be known. For buying that is not needed: what matters is how much will sell during the supplier lead time, and a rate answers that well.',
            'Move the simulator. With few sales, the simple average jumps with each sale; Croston moves much less, because it separates the size from the interval.',
          ],
        },
        {
          h: 'When a product stops selling',
          p: [
            'Croston has a weak point: if a product stops selling, it keeps forecasting the same rate, because it only updates when a sale happens. **TSB** fixes that: each period it updates the probability that a sale happens, and if weeks pass at zero the forecast drops on its own.',
            'Today, for an intermittent product, Croston and ETS compete automatically. TSB is available in the model list: if you turn it on and neither Croston nor ETS is in your selection, it competes alongside the other models you chose.',
          ],
        },
        {
          h: 'An honest warning',
          p: [
            'With intermittent demand, the service level you set (chapter 6) is less reliable: the safety stock math assumes sales that are more even. That is why StockAI flags these products with a warning, so you review them with your own judgment.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 1, after: 1, label: 'The Croston math', lines: ['rate per period = typical sale size ÷ typical periods between sales', 'with the SBA correction: × (1 − 0.05)'] },
        { kind: 'example', section: 2, after: 0, label: 'Example (invented numbers)', lines: ['When something sells, 6 units are taken; a sale happens every 15 days.', 'Rate ≈ 6 ÷ 15 × 0.95 ≈ 0.38 per day', 'Over a 20-day lead time: about 7.6 units.'] },
      ],
      sim: { key: 'intermittent', section: 2, after: 2 },
      takeaways: [
        'A product is intermittent if 40% or more of its periods have zero sales.',
        'Croston separates how much the customer takes from how often sales happen, and forecasts a rate.',
        'TSB, available as an option, lowers the forecast when a product stops selling.',
        'For these products the service level is less reliable, and StockAI warns you about it.',
      ],
      inApp: 'Intermittent products carry their label on the forecast and a warning in Inventory. If a product has stopped selling, also check its signal: it is probably at OVERSTOCK.',
    },

    // ── 5. Uncertainty ─────────────────────────────────────────────────────
    uncertainty: {
      label: 'The forecast range',
      title: 'No forecast is a single number: it is a range.',
      intro: 'The StockAI forecast comes with a band around it. This chapter explains where it comes from, what it means, and why it widens the further ahead you look.',
      metaTitle: 'The forecast range: uncertainty explained without formulas',
      metaDesc: 'What the band around a sales forecast is, how StockAI calculates it from its own past errors, and why it widens with distance.',
      summary: 'Where the band around the forecast comes from and why it widens.',
      minutes: 5,
      sections: [
        {
          h: 'The middle number and the band',
          p: [
            'The forecast line is the most likely value. But we have already seen that there is always noise: actual sales almost never land exactly on the line. The band shows the range within which it is reasonable for sales to fall.',
            'In StockAI the band runs from 5% to 95%: if the past repeats itself, actual sales should land inside it about nine times out of ten, and above the top edge about one time in twenty.',
          ],
        },
        {
          h: 'It comes from real errors, not a formula',
          p: [
            'There are two ways to draw that band. One is to assume the errors follow a bell curve and calculate. The other, the one StockAI uses, is to look at the errors the model actually made on the hidden dates (chapter 2) and see how large they were.',
            'If in those tests 90% of the one-week errors fell between −12 and +15 units, the one-week band is that range. It assumes nothing about the shape of the errors: if your product is wrong more on the high side than the low side, the band shows it.',
          ],
        },
        {
          h: 'Why it widens',
          p: [
            'Forecasting tomorrow is easier than forecasting a month ahead. That is why errors are measured separately for each distance: one, two, three periods ahead. And the ones further away are almost always larger, so the band opens up as it goes.',
            'Move the simulator: with a more irregular product, the whole band widens. That is the information a single number hides.',
          ],
        },
        {
          h: 'What it is for',
          p: [
            'The band is not decoration. It tells you how much to trust each product. Two products with the same forecast of 100 units are not equal if one has a band from 90 to 110 and the other from 40 to 170. The second needs more cushion, and chapter 6 explains how that is calculated.',
          ],
        },
      ],
      callouts: [
        { kind: 'takeaway', section: 1, after: 2, label: 'A limitation, stated plainly', lines: ['The band assumes the future resembles the past. If something changes (a new customer, a competitor closing), sales can fall outside it.'] },
      ],
      sim: { key: 'uncertainty', section: 2, after: 2 },
      takeaways: [
        'The forecast is a most-likely value with a 5% to 95% band around it.',
        'The band comes from the real errors the model made on the hidden dates, not from an assumed curve.',
        'It widens the further ahead you forecast.',
        'A wide band means more uncertainty and therefore more cushion.',
      ],
      inApp: 'On each product chart in Forecasts, the shaded area around the line is this band.',
    },

    // ── 6. From forecast to purchase ───────────────────────────────────────
    buying: {
      label: 'From forecast to purchase',
      title: 'From forecast to purchase: safety stock, reorder point and lead time.',
      intro: 'A forecast does not tell anyone what to buy. This chapter explains how StockAI turns expected sales, their uncertainty and the lead time of your supplier into a signal and a quantity.',
      metaTitle: 'From forecast to purchase: safety stock and reorder point',
      metaDesc: 'How StockAI turns the forecast into a purchase: service level, safety stock with the variability of sales and of the supplier, reorder point, learned lead time and the ORDER NOW signal.',
      summary: 'Service level, cushion, reorder point and the lead time learned from your receipts.',
      minutes: 7,
      sections: [
        {
          h: 'The real question',
          p: [
            'To decide whether to buy today, the question is not how much I will sell tomorrow, but: will what I have last until what I order today arrives? That depends on three things: the expected sales, how much they can vary, and how long the supplier takes.',
          ],
        },
        {
          h: 'The service level',
          p: [
            'No one can guarantee never running out: keeping warehouses full would be too costly. What you can choose is how often you accept the risk. The service level is that choice: a 95% means the cushion covers the variation in 95 out of every 100 purchase cycles.',
            'StockAI uses 95% by default, and you can change it by product, supplier or category. Raising it from 95% to 99% does not cost 4% more: the cushion grows considerably more, because covering rare cases is expensive. The simulator shows this.',
          ],
        },
        {
          h: 'The cushion (safety stock)',
          p: [
            'The cushion covers two surprises at once: that more is sold than expected while you wait, and that the supplier takes longer than promised. The two are combined like the sides of a triangle, not added: it is rare for both to happen at the same time.',
            'Once StockAI has measured the errors of your forecast on the hidden dates, it uses those real errors at the distance of your lead time instead of the bell-curve formula. It is the same idea as chapter 5, applied to buying.',
          ],
        },
        {
          h: 'The reorder point and the signal',
          p: [
            'The reorder point is what will sell during the lead time and until the next order can arrive, plus the cushion. When your stock (plus what is on the way) falls below that, it is time to order.',
            'The signal translates this into days of coverage: **ORDER NOW** if what you have does not last even half the lead time; **ORDER SOON** if you have already crossed the reorder point; **OK** if you are fine; **OVERSTOCK** if you have more than you need for a good while. The thresholds can be adjusted.',
          ],
        },
        {
          h: 'The lead time that is learned',
          p: [
            'At first StockAI uses the lead time you enter for each supplier (or 15 days if there is none). Each time you record a receipt, it stores how many days it actually took. From the third receipt on it uses the real average, which gives more weight to recent deliveries (every three receipts back, the weight is halved), so a supplier that has started taking longer shows up soon; and the variation between deliveries feeds the part of the cushion that covers the supplier.',
          ],
        },
        {
          h: 'The suggested quantity',
          p: [
            'If the signal is ORDER NOW or ORDER SOON, the quantity is what will sell during the lead time and until the next order, plus the cushion, minus what you have and what is already on the way. If the supplier has a minimum order, the quantity never falls below it, and if the product comes in cases, it is rounded up to whole cases. For any other signal, the suggestion is zero.',
          ],
        },
      ],
      callouts: [
        { kind: 'formula', section: 2, after: 1, label: 'The cushion math', lines: ['part from sales = z × daily variation × √(lead time + order frequency)', 'part from supplier = z × daily sales × variation in lead time', 'cushion = √(part from sales² + part from supplier²)', 'z comes from the service level: 90% → 1.28 · 95% → 1.64 · 99% → 2.33'] },
        { kind: 'formula', section: 3, after: 0, label: 'The reorder point', lines: ['reorder point = daily sales × (lead time + order frequency) + cushion', 'order frequency = how often you order from that supplier; if you do not know, StockAI assumes 7 days'] },
        { kind: 'example', section: 3, after: 1, label: 'Example (invented numbers)', lines: ['You sell 10 a day, the supplier takes 12 days, you order from it every 7 and the cushion comes to 25.', 'Reorder point = 10 × (12 + 7) + 25 = 215 units.', 'With 250 in the warehouse you are fine; with 200, it is time to order.'] },
      ],
      sim: { key: 'buying', section: 1, after: 2 },
      takeaways: [
        'The service level is how much risk you accept; 95% by default.',
        'The cushion combines the variation in sales and in the supplier, and grows fast near 100%.',
        'Reorder point = sales during the lead time and the next order + cushion.',
        'The lead time of each supplier is learned from your receipts, starting with the third one.',
      ],
      inApp: 'In Inventory, each product shows its signal, its reorder point, its cushion and where the lead time came from (yours or learned). The suggested quantity arrives ready in the Purchasing cart.',
    },
  },

  sims: {
    series: {
      title: 'Build a sales series',
      lead: 'Eight weeks of invented daily sales. Move the knobs and watch how the line changes and how StockAI would classify it.',
      chartLabel: 'Simulated daily sales over eight weeks',
      note: 'Simulation with invented numbers. The label uses the same rules as StockAI (seasonal strength above 0.3, variation of 1.5), applied to this series.',
      labels: {
        level: 'Typical sales per day', trend: 'Trend per week', season: 'Weekend weight', noise: 'Noise',
        sales: 'Sales of the day', signal: 'What can be learned', strength: 'Seasonal strength', cv: 'Variation (CV)',
        label: 'StockAI would label it', seasonal: 'Seasonal', volatile: 'Volatile', stable: 'Stable', units: 'units',
      },
    },
    intermittent: {
      title: 'A product that almost never sells',
      lead: 'Sixty days of a sporadic product. Compare the simple average with the Croston rate.',
      chartLabel: 'Sporadic daily sales and two estimates of the sales rate',
      note: 'Simulation with invented numbers. Croston with the SBA correction and the same weight StockAI uses (10% to the new data point).',
      labels: {
        prob: 'Probability of a sale on a day', size: 'Units per sale', sales: 'Sales of the day',
        avg: '14-day moving average', croston: 'Croston rate', zeros: 'Days at zero',
        intermittent: 'Intermittent (≥ 40% at zero)', yes: 'Yes', no: 'No', lead: 'Expected sales in 15 days',
        resample: 'Another sample',
      },
    },
    uncertainty: {
      title: 'The band is built from the errors',
      lead: 'An invented eight-week history and a two-week forecast. The band comes from testing the forecast on the past and measuring how far off it was at each distance.',
      chartLabel: 'History, forecast and the 5% to 95% band',
      note: 'Simulation with invented numbers. Here the "model" is a simple average, so the example is clear; StockAI does the same with the winning model of each product.',
      labels: {
        noise: 'Product irregularity', history: 'Actual sales', forecast: 'Forecast', band: '5%–95% band',
        width1: 'Width at 1 day', width14: 'Width at 14 days', units: 'units',
      },
    },
    buying: {
      title: 'Calculate a cushion',
      lead: 'Move the service level and the variation, and watch how the cushion and the reorder point change.',
      chartLabel: 'Stock running down day by day, with the reorder point and the cushion marked',
      note: 'Simulation with invented numbers and the same formula StockAI uses when it has not yet measured the errors of your forecast. It assumes you order from the supplier every 7 days, which is what StockAI assumes if you do not say otherwise.',
      labels: {
        demand: 'Average sales per day', sd: 'Daily variation in sales', lead: 'Supplier lead time (days)',
        leadSd: 'Variation in lead time (days)', service: 'Service level', stock: 'Stock',
        rop: 'Reorder point', ss: 'Cushion', z: 'z', units: 'units', days: 'days',
      },
    },
  },
}
