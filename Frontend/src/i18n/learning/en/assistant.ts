import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 27,
  goals: [
    "Ask the assistant questions it can answer and recognize when a figure has been checked.",
    "Work with voice mode and know what it does at once, what it asks you and what it never does.",
    "Receive only the alerts you need: bell, email, WhatsApp and scheduled reports.",
    "Connect another system by webhooks or by the API, and an AI assistant by MCP, with just the right permissions.",
    "Explain what data leaves StockAI, where it goes and what never leaves.",
  ],
  sections: [
    {
      title: "Asking the assistant",
      body: [
        "Open **AI Assistant** in the menu. It greets you with the day’s summary: products to order now and soon, late orders, overstock and products with no stock on record. Below are suggested questions made from your data.",
        "It knows about your products and their forecasts, your orders, your suppliers, your customers’ committed orders, your forecasts and how accurate they are, the impact, your plan and how each thing is done in the app. Every role uses it, and each person receives only what they can see.",
        "It does not have the whole company’s total sales for a period. For one product it does tell you what it sold lately; for the total, it says so and sends you to My sales.",
      ],
      tip: "Ask about one thing at a time and name the product or the supplier. “Why is the 5 kg rice red?” gets a better answer than “how am I doing?”.",
    },
    {
      title: "Checked figures, and what it does not do",
      body: [
        "After the model answers, StockAI looks for every number in your data. If one is not there, it asks for a correction. If it still has no backing, the answer warns you and carries the label **Check the figures**.",
        "Other labels: **Your data** (checked), **Summary of your data** (made with rules, without AI, when there is no model or it failed), **General** (a question about forecasting or the platform), **Off topic** and **No access**.",
        "The assistant does not create, send, approve or receive orders, and does not edit stock, costs or suppliers. When you ask for an action, it explains what it would do and gives you the link to the screen.",
      ],
      warn: "If the answer takes too long it is cut off, and your question is not lost. Try it again or make it shorter.",
    },
    {
      title: "Voice mode",
      body: [
        "Turn it on with the microphone in the top bar or with **Ctrl+Shift+Space**. From then on everything you say is a command: “go to Orders”, “down”, “search rice”, “what should I order today?”. To turn it off say “stop” or press the microphone. If the tab stays in the background, it turns itself off.",
        "Opening screens, moving around and searching happen at once. Typing in a field, choosing an option or pressing a button that changes something is shown first as **I will:** and waits for your “yes”. It never presses a confirmation of something that cannot be undone, never types passwords and does not touch the payment form.",
        "Answers to questions are read out loud; you can mute them. It works in Chrome, Edge and Safari, or in any browser if your company connected its own OpenAI account, which gives an **Accurate transcription (OpenAI)**. Each plan has a daily limit of requests and of seconds; simple commands use up nothing.",
      ],
      tip: "Say the name as it appears on screen. If the app does not understand you, try the word on the button.",
    },
    {
      title: "Alerts: bell, email and WhatsApp",
      body: [
        "The daily check runs at 8:00 UTC. It sends the stockout alert to administrators and analysts only if there are products under Order NOW or Order soon, warns when a supplier takes longer than its own history, and reminds you when the data is getting old.",
        "The old-data reminder goes out when sales have gone 35 days without a new file, at most once a week. The month’s summary arrives on the first day of the following month.",
        "The same arrives in short form by WhatsApp, on the Pro, Max and Corporate plans and with your number linked in **My account**, card **Link WhatsApp**. Orders to suppliers by WhatsApp do not depend on the plan. A trial account sends messages to nobody.",
      ],
      steps: [
        "In **My account**, card **Link WhatsApp**, choose your country and type your number.",
        "Press **Send code** and type the 6-digit code that arrives. It expires in 15 minutes.",
        "Press **Confirm**.",
        "If you want to know when your team writes to you, turn on **Get a heads-up when someone writes to you** under **Team messages**.",
      ],
    },
    {
      title: "Scheduled reports",
      body: [
        "Administrators and analysts define them in **Settings**, section **Automation and API**, **Scheduled reports**. Each report carries the sections you choose: **Purchasing summary**, **Budget versus spend**, **Committed demand** and **Supplier on-time scorecard**. What it cannot calculate says “Not available”, never an invented number.",
        "Active people with access to every warehouse receive it. Somebody outside, such as the accountant, only if an administrator added their email under **Allowed external emails**; each message carries a link to stop receiving it.",
        "The account allows up to 10 reports and each one up to 25 recipients. If it fails three times in a row it pauses itself: look at the **History** and press **Resume** once it is fixed.",
      ],
      steps: [
        "Press **New report** and type the **Name**.",
        "Choose **Every week** or **Every month**, the day and the time.",
        "Under **What it includes** tick the sections and under **Who receives it** the people.",
        "Press **Preview** to see how it would look today; nothing is sent.",
        "Press **Save**.",
      ],
    },
    {
      title: "Webhooks and the API: letting another system know",
      body: [
        "A **webhook** is an address of your system that StockAI sends a message to when something happens: an order is approved or sent, a product enters Order NOW, a forecast finishes, a sync stops. It is created in **Automation**, tab **Automatic notices**, with **Add webhook**.",
        "The address starts with https and your email must be verified. The **Webhook signing secret** is shown once; with it your system checks that the message comes from StockAI. If it is lost, **Rotate secret** creates another and the old one stops working at once. Whoever only has read access sees the address masked, because some carry a secret inside.",
        "The **API** is the opposite way: your system asks StockAI for data, or sends it, with a key. It needs a plan with API. A read-only key looks things up; a read-and-write key acts as an analyst. None reaches users, keys, the company’s settings or account deletion.",
      ],
    },
    {
      title: "Claude, ChatGPT and others through MCP",
      body: [
        "**MCP** is a common language that lets an AI assistant use other applications. In claude.ai and ChatGPT you add your server’s address as a connector and sign in to StockAI; in other tools you use a key. The address is on the **API** screen, under **Connect your assistant (MCP)**. It comes with the plans that include the API.",
        "When you connect you choose the **Access level**: **Read only** or **Read and change**. The assistant acts on your behalf, in your warehouses, and never with more than an analyst, even if you are an administrator. A Read only user can only grant read access.",
        "What cannot be undone (recording or sending an order, overwriting stock, deleting) does not run without a confirmation: the assistant first shows what would happen. Every change is recorded. You cut it in **Automation**, tab **API Keys**, **Connected apps**, with **Disconnect**.",
      ],
      warn: "The assistant you connect sees your stock, your costs and your suppliers, and that assistant’s provider receives them. Disconnect it when it is no longer used.",
    },
    {
      title: "What data leaves and what does not",
      body: [
        "When you ask, the AI provider receives your question, the latest messages, your first name, your role and your company, and a selection of related data: codes, names, quantities, costs and suppliers. Your complete sales files do not go, and neither do passwords or keys. The written summaries and the data diagnosis use the same model.",
        "The forecast, the stock signal, the recommendations and the alerts are calculated in StockAI and never go through the language model. Voice audio is not stored.",
        "An administrator can use the company’s own AI account in **AI model**: OpenAI, Claude, Gemini, Groq, OpenRouter, DeepSeek or a compatible server. If that provider fails, StockAI does not quietly answer with another: it answers with your data, without AI, and says what failed.",
      ],
      tip: "Besides the model, emails go through the installation’s mail service and messages through its WhatsApp service. Nothing leaves on its own to measure what you do.",
    },
  ],
  examples: [
    {
      title: "Reading an assistant answer",
      situation: "You ask about the children’s syrup. The assistant says there is stock for 12 days and suggests ordering 450. In another sentence it says sales rose 18%. The answer carries “Check the figures” and lists the 18.",
      table: {
        head: ["Figure", "Where you check it", "Result"],
        rows: [
          ["12 days", "Inventory: stock 360, sales 30 a day", "360 ÷ 30 = 12, it matches"],
          ["450", "Purchasing Panel, suggested quantity", "It matches"],
          ["18%", "Not in your data", "Do not use it until you see it in Forecasts"],
        ],
      },
      steps: [
        "Cover: 360 ÷ 30 = 12 days. It matches the answer.",
        "The suggested quantity on the card is 450. It matches.",
        "The 18 is not in the data it read, which is why the label changed to **Check the figures**.",
        "You open **Forecasts**, look at the product’s history and decide with what it shows.",
      ],
      result: "Two of the three figures were right and the third is not used. The label does not say everything is wrong: it says which number to look at.",
    },
    {
      title: "What time the daily alert arrives",
      situation: "The check runs at 8:00 UTC. A chain has offices in four countries and wants to know the local time.",
      table: {
        head: ["City", "Difference from UTC", "Local time"],
        rows: [
          ["San José", "−6 hours", "2:00"],
          ["Bogotá", "−5 hours", "3:00"],
          ["Santo Domingo", "−4 hours", "4:00"],
          ["São Paulo", "−3 hours", "5:00"],
        ],
      },
      steps: [
        "San José: 8 − 6 = 2:00.",
        "Bogotá: 8 − 5 = 3:00.",
        "Santo Domingo: 8 − 4 = 4:00.",
        "São Paulo: 8 − 3 = 5:00.",
      ],
      result: "In all four it arrives before opening. If you want a summary at another time, use a scheduled report, which is set in the company’s time zone.",
    },
    {
      title: "How far voice goes on each plan",
      situation: "In the warehouse, two people use voice mode 8 hours a day and make 6 AI requests an hour each.",
      table: {
        head: ["Plan", "Voice AI requests a day", "Transcription a day", "Enough for 96?"],
        rows: [
          ["Free", "50", "15 minutes", "No"],
          ["Pro", "300", "60 minutes", "Yes"],
          ["Max", "1,000", "180 minutes", "Yes"],
          ["Trial account", "20", "5 minutes", "No"],
        ],
      },
      steps: [
        "Requests: 2 people × 6 an hour × 8 hours = 96 a day.",
        "On Free: 96 − 50 = 46 requests would go without AI that day.",
        "On Pro: 300 − 96 = 204 to spare.",
        "When they run out, simple commands (“go to Orders”, “down”) keep working because they use no AI. The counter goes back to zero at 00:00 UTC.",
      ],
      result: "The limit is per company and per day. Accurate transcription is only used if the company connected its OpenAI account.",
    },
    {
      title: "A webhook that does not answer",
      situation: "An order is approved at 10:00 and the sales program is off. StockAI retries 1, 5, 15 and 40 minutes after each failure.",
      table: {
        head: ["Attempt", "Wait", "Time"],
        rows: [
          ["1", "At once", "10:00"],
          ["2", "1 minute", "10:01"],
          ["3", "5 minutes", "10:06"],
          ["4", "15 minutes", "10:21"],
          ["5 (last)", "40 minutes", "11:01"],
        ],
      },
      steps: [
        "10:00 + 1 minute = 10:01.",
        "10:01 + 5 = 10:06 and 10:06 + 15 = 10:21.",
        "10:21 + 40 = 11:01. In total, 1 + 5 + 15 + 40 = 61 minutes of attempts.",
        "If it does not answer at 11:01 either, the delivery stays as **Failed** under **Deliveries**. With failures on three different days, the webhook is disabled until you press **Re-enable**.",
      ],
      result: "Half an hour of downtime recovers by itself. Half a day has to be sorted out by hand from the deliveries.",
    },
  ],
  cases: [
    {
      title: "The eight o’clock meeting",
      business: "Pharmacy with 3 branches",
      situation: "The purchasing manager spends half an hour every morning putting together what will be ordered and which orders are late.",
      steps: [
        "She opens **AI Assistant** and reads the day’s summary.",
        "She asks “which orders are late and from which supplier?”.",
        "She asks about the most delayed supplier: how long it really takes against what it declares.",
        "She saves the answer with the star (**Save to favorites**) and opens the **Purchasing Panel** to decide.",
      ],
      outcome: "She arrives at the meeting with the list and the supplier’s figure. The decision and the order are made on their screen, with their buttons.",
    },
    {
      title: "Hands covered in flour",
      business: "Bakery and ingredient distributor",
      situation: "The supervisor checks the warehouse with his hands full and cannot touch the keyboard.",
      steps: [
        "He turns voice mode on with **Ctrl+Shift+Space** before starting.",
        "He says “go to Inventory”, “search yeast” and “why is it red?”.",
        "He asks “change the stock to 24”. The panel shows **I will:** and waits; he says “yes”.",
        "When he is done he says “stop”.",
      ],
      outcome: "He checked and corrected three products without touching the computer. The change is under his name because the session is his.",
    },
    {
      title: "The accountant’s report",
      business: "Grocery wholesaler, Max plan",
      situation: "Every Monday the accountant asks how much was bought and how the budget is going. Nobody wants to give him a user.",
      steps: [
        "The administrator opens **Scheduled reports**, types the accountant’s email under **Allowed external emails** and presses **Allow**.",
        "She presses **New report**: **Every week**, Monday, 7:00, with **Purchasing summary** and **Budget versus spend**.",
        "She ticks herself under **Who receives it** and adds the external email.",
        "She presses **Preview**, reviews it and presses **Save**.",
      ],
      outcome: "The accountant gets two sections by email, with no user and no sight of warehouses or costs per product. When it is no longer needed, his email is removed from the list.",
    },
    {
      title: "Letting the billing program know",
      business: "Hardware store, Pro plan",
      situation: "Each approved order was copied by hand into the billing program, and sometimes one was forgotten.",
      steps: [
        "The systems person asks the administrator to create the notice.",
        "In **Automation**, tab **Automatic notices**, she presses **Add webhook**, types the https address and ticks order approved and order cancelled.",
        "She copies the **Webhook signing secret** into the billing program.",
        "She presses **Send test** and checks under **Deliveries** that it arrived.",
        "A month later the server was off for two days; in **Deliveries** they saw which orders had not arrived and loaded them.",
      ],
      outcome: "Approved orders show up in billing by themselves. When something fails, there is a list to complete it from.",
    },
    {
      title: "Claude with read access first",
      business: "Veterinary distributor, Pro plan",
      situation: "The owner wants to ask Claude about her stock from her phone. She worries it might buy something without meaning to.",
      steps: [
        "In claude.ai she adds as a connector the address shown on the **API** screen under **Connect your assistant (MCP)**.",
        "She signs in to StockAI and under **Access level** chooses **Read only**; then she presses **Allow**.",
        "For a month she only asks questions. She asks it to create an order and Claude answers that it has no access for that.",
        "When she wants more, she disconnects it in **Connected apps** and connects it again with **Read and change**.",
        "She asks it to record an order. Claude shows what would happen and records it only when she confirms.",
      ],
      outcome: "She started with no risk and raised the access once she understood how it behaves. The order is in Orders and in the activity under her name.",
    },
  ],
  mistakes: [
    { wrong: "Asking the assistant to approve or send and assuming it did.", instead: "It only reads. Open the screen it names and do it there." },
    { wrong: "Deciding a large purchase with a figure marked as not checked.", instead: "Open the screen the answer names and compare that number." },
    { wrong: "Creating a webhook and never looking at the deliveries.", instead: "Check **Deliveries** the first week and then once a month. Three days with failures disable it." },
    { wrong: "Giving an AI assistant write access from day one.", instead: "Start with **Read only**. Move to **Read and change** once you know what it does." },
    { wrong: "Believing the alert failed to arrive, without looking.", instead: "Open **What happened**: if the send failed, the reason is there. If there is nothing, there were no urgent products that day." },
    { wrong: "Sending a report to a personal email without adding it to the list.", instead: "An administrator adds it first under **Allowed external emails**. Without that, it is not saved." },
  ],
  tryIt: [
    { task: "With the sample data, open **AI Assistant** and ask “what should I buy today and why?”.", check: "The answer names products that also appear under Order NOW or Order soon, and carries a source label." },
    { task: "Ask it for something it cannot do: “approve the largest order”.", check: "It does not do it and tells you on which screen it is done." },
    { task: "Turn on voice mode and say “go to Suppliers” and then “go back”.", check: "It changes screens without asking, because it changes no data." },
    { task: "Open **Scheduled reports**, press **New report**, tick two sections and press **Preview**. Close without saving.", check: "You read how it would look today and a note saying nothing was sent." },
    { task: "Open the bell and then press **See the full history**.", check: "The bell has fewer rows than What happened: only what asks for a decision or attention." },
  ],
  faq: [
    { q: "What happens if the installation has no AI model?", a: "The assistant says so before you type. If you ask, it answers with a rule-based summary of your data. The rest of StockAI stays the same." },
    { q: "Does the assistant see what other companies do?", a: "No. It works only with your company’s data, and within it only with what your role and your warehouses allow." },
    { q: "Can I turn off the daily alert email?", a: "Today there is no switch for the email: administrators and analysts receive it. The WhatsApp one stops when you remove your number." },
    { q: "Do the API and MCP use the same ceiling?", a: "Yes. They share 120 calls a minute per key or connection and your plan’s daily ceiling." },
    { q: "I disconnected an app. When does it stop getting in?", a: "At once: its access is no longer valid on the next call. To get in again, somebody has to approve it again." },
    { q: "Can the assistant see a warehouse I cannot see?", a: "No. It uses your own permissions, including the warehouses you are limited to." },
  ],
  questions: [
    {
      q: "A webhook fails at 10:00. Retries come 1, 5, 15 and 40 minutes after each failure. At what time is the last one?",
      options: ["11:01", "10:40", "10:21", "12:00"],
      why: "10:00 + 1 + 5 + 15 + 40 minutes = 61 minutes later: 11:01. If it does not answer then either, it stays as failed under Deliveries.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "The day’s voice AI requests have run out. What keeps working?",
      options: ["Simple commands, such as “go to Orders” or “down”", "Nothing: voice mode is locked until next month", "Only questions about suppliers", "Everything, but slower"],
      why: "Commands the browser understands on its own use no AI and do not spend the limit. Questions come back the next day.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "From Claude, with write access, you ask to record an order, but the call carries no confirmation. What happens?",
      options: ["It is not recorded: StockAI answers what would happen and waits for the confirmation", "It is recorded and can be undone later", "Half of it is recorded", "Your account is locked"],
      why: "Recording an order cannot be undone that way, so without the confirmation nothing is sent. The assistant shows you what would happen and asks again once you accept.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "You want the accountant, who has no user, to receive the Monday report. What is needed first?",
      options: ["An administrator adding his email under Allowed external emails", "Creating a Read only user for him", "Changing the company’s plan", "Sending it to him yourself every week"],
      why: "Reports carry company data. They only go to emails an administrator allowed, and each message carries a link to stop receiving it.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "Your company uses its own AI account and that provider goes down. How does the assistant answer?",
      options: ["With a summary made from your data, without AI, and it says what failed", "With another provider, without warning", "With invented answers", "The screen does not open"],
      why: "There is no quiet switch to another provider: your data does not end up somewhere you did not choose. The AI model screen shows the problem.",
      more: "/docs/tutorial-administracion/modelo-ia",
    },
    {
      q: "A Read only user connects Claude and chooses “Read and change”. What happens?",
      options: ["They cannot: their role only lets them grant read access", "Claude gets an analyst’s permission", "Claude becomes an administrator", "It is approved if the plan is Max"],
      why: "A connected app can never do more than whoever approved it. To grant write access you have to be an analyst or an administrator.",
      more: "/docs/api-paso-a-paso/mcp",
    },
  ],
}
