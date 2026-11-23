import type { LessonDepth } from '../types'

export const depth: LessonDepth = {
  minutes: 24,
  goals: [
    "Pick the right role for each person and explain what it can and cannot do.",
    "Invite someone, resend the invitation and know why they are still Pending.",
    "Limit a person to some warehouses or some permissions without lending them anybody else's password.",
    "Remove access from someone who leaves without leaving doors open: user, keys and connected apps.",
    "Find who made a change, protect accounts with two-step verification and know how the company's data is requested.",
  ],
  sections: [
    {
      title: "The three roles, exactly",
      body: [
        "**Read only** sees every screen, uses the assistant and writes messages to the team. It changes nothing: it does not approve purchases, receive goods or upload files.",
        "**Analyst** does the daily work: uploads sales, trains forecasts, edits inventory, suppliers and stock signal rules, and generates, sends, receives, marks as paid and cancels orders. It does not manage people or the company's settings.",
        "**Administrator** does all of that and also manages people, order approval, the currency, the time zone and how often purchases are calculated, the automation and the company's AI model.",
      ],
      tip: "Start with the lowest role that lets the person work. Raising a role takes seconds; undoing a mistake made on 200 products does not.",
    },
    {
      title: "Inviting a person",
      body: [
        "You invite from **Settings**, section **Team**, screen **Users**. Only an administrator sees it, and their own email must be verified because StockAI is going to write to somebody else in your company's name.",
        "The person stays **Pending** until they open the link in their email and activate the account. The link works for 30 hours. If it expired or never arrived, the envelope on their row (**Resend verification email**) sends a new one.",
      ],
      steps: [
        "Press **Create user**.",
        "Type that person's **Full name (optional)** and **Email address**. Do not use a shared mailbox.",
        "Choose the **Role**. Analyst comes preselected; change it if needed.",
        "Press **Create user** and read the notice: it says whether the invitation left or could not be sent.",
        "If it could not be sent, the account stays pending. Once email works, resend the invitation with the envelope.",
      ],
      warn: "An email can belong to only one StockAI account. If the person already created a company of their own with that email, the invitation is refused.",
    },
    {
      title: "Statuses: who can get in today",
      body: [
        "**Active** gets in. **Pending** has not confirmed the email yet. **Inactive** and **Suspended** cannot get in: access is cut at once, even if they had the app open. Both are reversed by going back to **Active** and both keep the person's name on everything they did.",
        "Nobody can change their own status or delete themselves. And StockAI refuses to remove, demote, deactivate or change the email of the last active administrator with access to every warehouse, so the company is never left with nobody to run it.",
        "Changing someone's email sends them back to **Pending**: they must verify the new address before they get in again.",
      ],
    },
    {
      title: "Warehouses: limit where, not what",
      body: [
        "If the company has two or more warehouses, **Warehouses** appears under each person's email. There you decide which warehouses they see and change. The role stays the same: an analyst limited to the North warehouse is an analyst in North and nothing outside it.",
        "Someone who is limited sees only the figures of their warehouses. Whatever covers the whole company, such as the audit trail, the scheduled reports or the monthly summary, is neither shown nor sent to them. The daily alert does reach them, calculated with their warehouses only.",
        "An administrator limited to some warehouses cannot widen anybody's access or change the approval rules, and whoever they invite starts with those same warehouses.",
      ],
      warn: "No warehouse ticked means none, not all. The person gets in and sees no stock.",
    },
    {
      title: "Custom roles",
      body: [
        "A **custom role** is a named list of permissions placed on top of a person's role. It is for someone who should do less than their role allows: for example, an analyst who works with inventory but does not approve purchases.",
        "Permissions are ticked one by one: view and manage inventory, approve purchases, export data, manage integrations, view the audit trail and others. If you tick only some, the person loses the rest on their next click.",
        "At least one active administrator must stay without a custom role, nobody changes their own custom role, and a role that somebody holds cannot be deleted until those people are reassigned.",
      ],
      steps: [
        "At the bottom of **Users**, open **Custom roles** and press **New role**.",
        "Type the **Name** and the **Description**, and tick the **Permissions** the role will have.",
        "Press **Save role**.",
        "On the person's row, choose the role in the selector. **No custom role** leaves them with their role alone.",
      ],
      warn: "A custom role limits the person, not the API keys. A key keeps its read or read-and-write access.",
    },
    {
      title: "Protecting the accounts",
      body: [
        "**Two-step verification** asks, besides the password, for a 6-digit code from a phone app. Each person turns it on in **My account**, Security card, and saves their recovery codes: each one works once if the phone is lost.",
        "An administrator can **Require it for the whole organization**, but must have it on first. When it is required, whoever did not have it is signed out and sets it up on the way back in. It applies to people who sign in with a password; people who sign in with Google, Microsoft or the company's provider follow that provider's rules.",
        "In **Sessions and passwords** an administrator can set a maximum session length, sign out when idle, password length and lifetime, sessions at once, and locking after failed attempts. Empty means no limit. In **Allowed IP addresses** you can accept only the office's network address.",
      ],
      tip: "Before turning Allowed IP addresses on, look at your current address on that same card. The server refuses a change that would leave you out.",
    },
    {
      title: "API keys and plan limits",
      body: [
        "An **API key** is a password for another system (your sales program, a script). Keys are created in **Automation**, tab **API Keys**, on the plans with API: Pro, Max and Corporate. **Read only** acts as a Read only user; **Read and write** acts as an analyst. No key can be an administrator, and none reaches users, keys or account deletion.",
        "The key is shown once, when it is created. It does not belong to whoever created it: it keeps working even if that person becomes inactive, until somebody presses **Revoke**.",
        "Plan limits are in **My account**, card **Usage and limits**: users, products, warehouses, saved forecasts, trainings and keys. Reaching one stops only that action. Every user that exists counts, including inactive and pending ones.",
      ],
    },
    {
      title: "Who did what, and the company's data",
      body: [
        "**What happened** has two tabs. **Activity** tells what took place and any role reads it. **Audit trail** says who changed what, with the value before and after, and only an administrator with access to every warehouse sees it. You filter it by object type, action, person, result and dates, and download it with **Export CSV**.",
        "Downloading all the company's data or erasing the whole company has no button in the app: an administrator of the account does it through the API, or we do it if you write to us from your account's email. Passwords and keys never travel in that copy.",
        "Erasing the company asks you to type a confirmation, cannot be undone, and is refused while a subscription still renews: cancel it first.",
      ],
      warn: "Deleting a user and erasing the company are different things. The bin on a row removes that person only.",
    },
  ],
  examples: [
    {
      title: "Is there room for one more person?",
      situation: "A cosmetics distributor is on the Pro plan, which allows 5 users. It wants to invite a new buyer.",
      table: {
        head: ["Person", "Role", "Status", "Takes a seat?"],
        rows: [
          ["Owner", "Administrator", "Active", "Yes"],
          ["Buyer", "Analyst", "Active", "Yes"],
          ["Warehouse keeper", "Analyst", "Active", "Yes"],
          ["Salesperson", "Read only", "Pending", "Yes"],
          ["Assistant who left", "Analyst", "Inactive", "Yes"],
        ],
      },
      steps: [
        "Every user that exists counts: 3 active + 1 pending + 1 inactive = 5.",
        "The Pro ceiling is 5. That leaves 5 − 5 = 0 seats.",
        "Pressing **Create user** opens **You reached your plan limit** and nothing is created.",
        "Ways out: delete the assistant who is not coming back (5 − 1 = 4, 1 seat left) or ask for more room.",
      ],
      result: "An inactive user still takes a seat. If the person is not coming back and you need the place, delete them; if they may return, raise the plan instead.",
    },
    {
      title: "What each person sees with limited warehouses",
      situation: "A pharmacy has three warehouses. Of the children's syrup there are 300 units in Central, 120 in North and 80 in South.",
      table: {
        head: ["Person", "Warehouses ticked", "Units they see"],
        rows: [
          ["Purchasing manager", "All", "500"],
          ["Regional lead", "North and South", "200"],
          ["North branch lead", "North", "120"],
          ["Badly configured account", "None", "Sees no warehouse"],
        ],
      },
      steps: [
        "All: 300 + 120 + 80 = 500.",
        "North and South: 120 + 80 = 200.",
        "North only: 120.",
        "With none ticked there are no warehouses to add up: the screen shows no stock.",
      ],
      result: "The same product gives different numbers and all of them are right. If someone says stock is missing, first look at which warehouses they have ticked.",
    },
    {
      title: "How many calls an integration makes",
      situation: "On the Pro plan each key can make 120 calls a minute and 2,000 a day. The hardware store wants to know if that is enough.",
      table: {
        head: ["Use", "Calculation", "Calls a day", "Fits in 2,000?"],
        rows: [
          ["Check every minute from 8:00 to 18:00", "10 hours × 60", "600", "Yes"],
          ["Nightly upload of the file, in parts", "400 calls", "400", "Yes"],
          ["Both with the same key", "600 + 400", "1,000", "Yes"],
          ["Check every 30 seconds all day", "2 × 60 × 24", "2,880", "No"],
        ],
      },
      steps: [
        "Daytime check: 10 × 60 = 600 calls.",
        "With the nightly upload: 600 + 400 = 1,000, half the ceiling.",
        "Every 30 seconds all day: 2 a minute × 60 minutes × 24 hours = 2,880.",
        "2,880 − 2,000 = 880 calls would be refused each day.",
      ],
      result: "Checking every minute during working hours is plenty. Checking more often brings no newer data if the file is loaded at night.",
    },
    {
      title: "A session policy, clock in hand",
      situation: "The administrator sets in Sessions and passwords: maximum length 10 hours, sign out when idle 60 minutes, 5 failed attempts and a 30-minute lockout. The buyer signs in at 7:30.",
      steps: [
        "Maximum length: 7:30 + 10 hours = 17:30. At that time she must sign in again, even while working.",
        "Idle: her last click was at 12:05, so the session closes at 13:05 (12:05 + 60 minutes).",
        "Back at her desk she types the wrong password 5 times in a row, and at 13:20 the account locks until 13:50.",
        "At 13:30 she types the right one and still cannot get in. She can wait until 13:50, reset her password, or ask an administrator to press **Unlock**.",
      ],
      result: "The three clocks run separately. A lockout is not skipped with the right password: you wait, reset it, or an administrator lifts it.",
    },
  ],
  cases: [
    {
      title: "No more sharing one account",
      business: "Hardware store, 1 warehouse, free plan",
      situation: "The owner and the buyer sign in with the same email. Somebody lowered the stock of 40 products and nobody knows who. The warehouse keeper also wants to look things up.",
      steps: [
        "The owner opens **My account** and sees in **Usage and limits** that the free plan allows 2 users and there is 1.",
        "In **Users** he presses **Create user** and adds the buyer with his own email and the **Analyst** role.",
        "He changes the password they shared from **My account**, Security card.",
        "To add the warehouse keeper, he presses **I need more room** in **Usage and limits**.",
        "The next time an odd change appears, he opens **What happened**, tab **Audit trail**, and filters by **Person**.",
      ],
      outcome: "Every change now has a name on it. The warehouse keeper waits for the plan to be raised instead of using somebody else's account.",
    },
    {
      title: "A chain with one lead per branch",
      business: "Pharmacy, 3 branches, Max plan",
      situation: "Each branch lead must receive and count only at their branch. One of them received another branch's goods by mistake.",
      steps: [
        "The administrator opens **Users** and, under each lead's email, presses **Warehouses: All**.",
        "She unticks **All warehouses**, ticks that person's branch and presses **Save changes**.",
        "The purchasing manager stays with all of them.",
        "A lead asks why the weekly report does not arrive: it covers the whole company, and a person with limited warehouses does not receive it.",
      ],
      outcome: "Each lead sees and moves only their own goods, and their daily alert covers only their branch. The manager receives the weekly report.",
    },
    {
      title: "The buyer leaves for a competitor",
      business: "Grocery wholesaler, Pro plan",
      situation: "The buyer resigns on Friday. He built the connection with the sales program, approved orders and had StockAI connected to Claude.",
      steps: [
        "In **Order approval**, the administrator ticks another person under **Who can approve** before removing him.",
        "In **Users**, with the **Change status** arrow, she sets him to **Inactive**.",
        "In **Automation**, tab **API Keys**, she creates a new key for the sales program, replaces it there and presses **Revoke** on the old one.",
        "In **Connected apps** she presses **Disconnect** on the one he approved.",
        "In the **Automatic notices** tab she presses **Rotate secret** on the webhook he set up and updates the system that receives it.",
        "She goes over the **Audit trail** of his last days.",
      ],
      outcome: "No door is left open: not his user, not the key he knew, not his app. The sales program kept running with the new key.",
    },
    {
      title: "An analyst who must not export",
      business: "Cosmetics, distributor of 2 brands",
      situation: "One of the brands asks that temporary staff cannot download reports or change integrations.",
      steps: [
        "The administrator opens **Custom roles** and presses **New role**: name Temporary.",
        "She ticks view forecasts, view inventory and manage inventory. Export data, approve purchases and manage integrations stay unticked.",
        "She presses **Save role** and chooses Temporary on the rows of the three temporary people, who are analysts.",
        "One of them tries to download the PDF report and the app says their custom role does not include that permission.",
      ],
      outcome: "They keep receiving and counting goods, but take no files away and touch no connections. When the season ends they become Inactive.",
    },
    {
      title: "Lost phone on a Monday at seven",
      business: "Veterinary distributor, 6 people, Max plan",
      situation: "The company requires two-step verification. The warehouse manager lost his phone and cannot get in to receive a truck.",
      steps: [
        "First he tries a recovery code: on the sign-in screen he presses **Use a recovery code**. He never saved them.",
        "The administrator opens **My account**, Security card, list **Who has it**, and presses **Reset** on his row.",
        "The warehouse manager signs in with his password and sets up the app on his new phone.",
        "This time he downloads the recovery codes and presses **I have saved them**.",
      ],
      outcome: "He receives the truck that morning. The company adds one line to its onboarding list: save the recovery codes.",
    },
  ],
  mistakes: [
    { wrong: "Sharing one user to save a seat.", instead: "One user per person. With shared accounts the audit trail cannot say who did what, and removing one person locks everybody out." },
    { wrong: "Believing Inactive frees a seat in the plan.", instead: "Inactive and pending users count too. Delete whoever is not coming back if you need the place." },
    { wrong: "Deactivating someone who resigned and leaving their API keys alive.", instead: "The key is not the person's: create a new one, replace it in the other system and revoke the old one." },
    { wrong: "Leaving someone with no warehouse ticked, thinking that means all of them.", instead: "Tick **All warehouses**. None ticked means they see none." },
    { wrong: "Making everybody an administrator so nobody has to ask.", instead: "Analyst is enough to buy, receive and train. Keep two administrators: one who works and one as a backup." },
    { wrong: "Requiring two-step verification early on a Monday without warning.", instead: "Warn people first: whoever does not have it is signed out at that moment and sets it up on the way back in." },
  ],
  tryIt: [
    { task: "Open **My account** and find in **Usage and limits** how many users you have and how many your plan allows.", check: "You see a line such as “1 of 2” under Users. On a trial account the maximum is 5." },
    { task: "At the bottom of **Users**, open **Custom roles** and create a role called Lookup with only view forecasts and view inventory. Do not give it to anyone.", check: "The role appears with “0 people” and its two permissions. You can delete it because nobody holds it." },
    { task: "Open **Sessions and passwords** and read the note about what happens with no policy. Do not save anything.", check: "The card says “No policy: everything works as it always has.”" },
    { task: "Open the bell, press **See the full history** and look for the Lookup role you just created.", check: "“Custom role created” appears with the time. As an administrator, the **Audit trail** tab also tells you who did it." },
    { task: "Try to invite someone from a trial account and read the message.", check: "Nothing is sent: a trial account has no verified email, so it cannot write to anybody. On a normal verified account the person appears as **Pending**." },
  ],
  faq: [
    { q: "Does a Read only user get the daily alert?", a: "No. The alert is a call to act and goes to administrators and analysts. Read only can see the same in the bell and in What happened." },
    { q: "Can I have two administrators?", a: "Yes, and it is wise. If the only administrator loses access, nobody else can invite or change roles from the app." },
    { q: "What happens to the orders approved by someone I set to inactive?", a: "Nothing. They stay approved and under that name. From that moment the person no longer counts as an approver, so check that somebody else does." },
    { q: "Is Suspended stronger than Inactive?", a: "Both cut access the same way and both can be reversed. The difference shows if you use automatic provisioning with your identity provider: only a StockAI administrator can reactivate a suspended person." },
    { q: "Does two-step verification affect my API keys?", a: "No. A key belongs to a system, not a person. Protect it by storing it only in that system and revoking it when it is no longer needed." },
    { q: "Does a custom role change what the person can do at once?", a: "The server checks it on every action, so a removed permission is gone on their next click. They do not need to sign out." },
  ],
  questions: [
    {
      q: "Your Pro plan allows 5 users. You have 4 active and 1 inactive, and you want to invite someone. What happens?",
      options: ["They are not created: the inactive one also takes a seat", "They are created: inactive users do not count", "They are created and the inactive one is deleted by itself", "They are created, but as Read only"],
      why: "The ceiling counts every user that exists, in any status. You can delete whoever is not coming back or ask for more room; StockAI deletes nobody on its own.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "The North branch lead must see and move only her warehouse. What do you do?",
      options: ["On her row in Users, untick All warehouses and tick only North", "Give her the Read only role", "Create a separate company for North", "Delete the other warehouses from her screen"],
      why: "The Warehouses control limits where her role applies without changing what she can do. She is still an analyst, but only in North.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "The sales program uses a key created by an employee you just set to Inactive. What happens to the key?",
      options: ["It keeps working until somebody revokes it", "It stops working at once", "It becomes read only", "It is deleted after 30 days"],
      why: "A key belongs to the company, not to whoever created it. That is why, when someone leaves, you create a new one for the other system and revoke the one that person knew.",
      more: "/docs/tutorial-administracion/automatizacion",
    },
    {
      q: "A colleague lost the phone with the code app and never saved the recovery codes. How do they get in?",
      options: ["An administrator presses Reset on their two-step verification and they set it up again", "They have to create another account with another email", "The requirement must be lifted for the whole company", "They cannot: the account is lost"],
      why: "Reset removes the registered app and signs them out. They sign in with their password and set it up again on the new phone.",
      more: "/docs/tutorial-administracion/mi-cuenta",
    },
    {
      q: "You remove the Export data permission from the custom role of someone who is using the app. From when does it apply?",
      options: ["From their next click", "From when they sign out and back in", "From the next day", "From when the administrator restarts the app"],
      why: "The server reads the role on every action. There is no wait and no need to ask them to leave.",
      more: "/docs/tutorial-administracion/usuarios",
    },
    {
      q: "An analyst limited to the South warehouse says the Monday scheduled report never arrives. Why?",
      options: ["The report covers the whole company and is not sent to people with limited warehouses", "Their email is blocked", "Analysts do not receive reports", "Reports only go out by WhatsApp"],
      why: "A report with company totals would show warehouses they should not see. Their daily alert does arrive, calculated with their warehouse.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
  ],
}
