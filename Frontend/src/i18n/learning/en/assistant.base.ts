import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Assistant, alerts and connections",
  summary: "Asking with your data, talking to the app, getting alerts and connecting other systems without losing control.",
  lesson: [
    "The **AI Assistant** answers with your account’s data and only with what your role can see. It reads, it never changes anything: to do something, it sends you to the screen where it is done.",
    "Each answer says where it came from. **Your data** means checked figures; **Check the figures** warns that one could not be checked; **Summary of your data** is an answer without AI.",
    "**Voice mode** opens screens and answers questions. What changes something is shown first (“I will: …”) and waits for your “yes”. What cannot be undone you press by hand.",
    "The **bell** carries what needs a decision; **What happened** keeps everything. The daily alert goes out at 8:00 UTC by email, and by WhatsApp if the plan includes it and you linked your number.",
    "**Scheduled reports** send a summary by email every week or every month. **Webhooks** tell another system when something happens in your account.",
    "Through **MCP**, Claude or ChatGPT work with your account with the permissions of whoever connected them. With read access they only look things up; what cannot be undone requires a confirmation.",
  ],
  guides: [
    { label: "AI Assistant", href: "/docs/tutorial-datos-y-analisis/asistente" },
    { label: "Assistant privacy", href: "/docs/asistente/privacidad-del-asistente" },
    { label: "Scheduled reports", href: "/docs/tutorial-administracion/reportes-programados" },
    { label: "The MCP server", href: "/docs/api-paso-a-paso/mcp" },
  ],
  questions: [
    {
      q: "You write to the assistant: “send order OC-000012 to the supplier”. What does it do?",
      options: ["It does not send it: it tells you on which screen it is done", "It sends it and lets you know", "It sends it if you are an administrator", "It schedules it for tomorrow"],
      why: "The assistant only reads. A chat cannot show you a confirmation or give you an undo button, so actions are done on their screen, in this case Orders.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "An assistant answer carries the label “Check the figures”. What does it mean?",
      options: ["That some figure could not be checked against your data", "That your data is damaged", "That the answer is false", "That you must pay to see the detail"],
      why: "StockAI compares every number with your data after the model answers. If one has no backing, it says so and lists it; compare it on the screen before deciding.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "In voice mode you say “save the product” and the panel shows “I will: press “Save””. What is missing?",
      options: ["Saying “yes” to do it or “no” to cancel", "Nothing: it was already saved", "Typing your password", "Waiting for an administrator to approve it"],
      why: "Opening screens and searching happen at once. What changes data is shown and waits for an explicit yes.",
      more: "/docs/tutorial-datos-y-analisis/asistente",
    },
    {
      q: "What is the difference between the bell and “What happened”?",
      options: ["The bell carries what needs a decision; What happened keeps the full history", "They are the same with another name", "The bell is only for administrators", "What happened only keeps errors"],
      why: "If the bell rang for every successful import, nobody would read it. The full history, informative rows included, is in What happened.",
      more: "/docs/tutorial-administracion/actividad",
    },
    {
      q: "How often can a scheduled report go out?",
      options: ["Every week or every month", "Every hour", "Only once a year", "Whenever the supplier asks for it"],
      why: "You choose the day and the time, in the company’s time zone. For monthly ones the day goes up to the 28th, so it exists every month.",
      more: "/docs/tutorial-administracion/reportes-programados",
    },
    {
      q: "What is a webhook (automatic notice)?",
      options: ["A message StockAI sends to an address of your system when something happens", "A virus that must be deleted", "A report that is printed", "A backup of your sales"],
      why: "It lets another program find out without asking all the time: for example, when an order is approved or a product enters Order NOW.",
      more: "/docs/api-paso-a-paso/webhooks",
    },
    {
      q: "You connected Claude with a read-only key and ask it to create an order. What happens?",
      options: ["It cannot: with read access it only looks things up", "It creates it anyway", "It creates it as a hidden draft", "It asks the supplier for permission"],
      why: "With a read-only key it is shown no tools that write. To create or change something it needs write access.",
      more: "/docs/api-paso-a-paso/mcp",
    },
    {
      q: "You ask the assistant about a product. What leaves StockAI towards the AI provider?",
      options: ["Your question and the data needed to answer it, never your complete files", "The company’s whole database", "Your team’s passwords", "Nothing: the model runs on your phone"],
      why: "The question, the latest messages and a selection of related data are sent. The forecast and the stock signal are calculated in StockAI and do not go through the language model.",
      more: "/docs/asistente/privacidad-del-asistente",
    },
  ],
}
