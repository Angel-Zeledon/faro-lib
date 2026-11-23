import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Approvals, budgets and control",
  summary: "Who authorizes a purchase, how much can be spent and where it is recorded.",
  lesson: [
    "With no rules, orders are sent as usual. An administrator turns control on in **Order approval**: ticks **Who can approve** and adds a rule, for example “orders of 5,000 or more”.",
    "An order that matches a rule does not go to the supplier until somebody authorized approves it. Whoever requested it presses **Request approval**; whoever approves decides in **Orders**, box **Orders to approve**.",
    "Whoever requests an order does not approve it, except below the rule’s **Self-approval limit**. Rejecting requires writing the reason.",
    "A line with no price is valued at the cost on file for the product. If there is no cost either, the value is unknown and the order needs approval if any rule applies to it, whatever the amount.",
    "The **Purchase budget** caps what is ordered in a period. A plain one warns and records the excess. With a **Hard cap**, the order is refused unless an administrator authorizes it with a reason.",
    "Requesting approval, approving, rejecting, going over a budget and authorizing an excess stay in **What happened** with name, date and reason.",
  ],
  guides: [
    { label: "Order approvals", href: "/docs/tutorial-compras/aprobaciones" },
    { label: "Approve by link", href: "/docs/tutorial-acceso-y-portales/aprobar-por-enlace" },
    { label: "Purchasing Panel", href: "/docs/tutorial-compras/panel-de-compras" },
    { label: "What happened", href: "/docs/tutorial-administracion/actividad" },
  ],
  questions: [
    {
      q: "Your company has created no approval rule. What happens to an order worth 80,000?",
      options: ["It is sent as usual: no order needs approval", "It waits for the owner to approve it", "It is rejected for being too large", "It is split into several orders"],
      why: "Control is optional. As long as there are no active rules or chains, everything works as it did before they existed.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Who can create an approval rule?",
      options: ["An administrator with access to every warehouse", "Any analyst", "The supplier, from its portal", "Whoever requested the order"],
      why: "Rules govern the whole company’s orders. An administrator limited to some warehouses cannot change them.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Whom can you tick under “Who can approve”?",
      options: ["Active administrators and analysts", "Any user, including Read only", "Only the account owner", "Trusted suppliers"],
      why: "Approving a purchase is an action, and Read only cannot act. If someone stops being active or becomes Read only, they no longer count as an approver.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "The rule says “Orders of 5,000 or more”. You generate one of exactly 5,000. Does it need approval?",
      options: ["Yes: the rule includes that value", "No: it has to be above it", "Only if the supplier is new", "Only if it has more than 10 products"],
      why: "“Or more” includes the exact amount. If you want 5,000 to go through, set the rule a little higher.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "An approver wants to reject an order. What must they do besides pressing Reject?",
      options: ["Write the reason", "Call the supplier", "Delete the order", "Ask another approver for permission"],
      why: "The reason is required (at least 3 letters) and reaches whoever requested the order by email, so they know what to fix.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "You are an approver and got an email about a pending order. On which screen do you decide it?",
      options: ["In Orders, box Orders to approve", "In Order approval, inside Settings", "In My account", "In Suppliers"],
      why: "The Settings screen is for writing the rules. Decisions are made in Orders, next to the order.",
      more: "/docs/tutorial-compras/aprobaciones",
    },
    {
      q: "Your order is 300 over a budget with no hard cap. What happens?",
      options: ["You can still place it and the excess is recorded", "It is always refused", "It is trimmed until it fits", "It goes to the supplier for approval"],
      why: "A plain budget warns. The cart says so before you generate, and the excess stays in the activity with who did it.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
    {
      q: "The month’s budget has a Hard cap and your order goes over it. You are an analyst. What do you do?",
      options: ["Trim the order or ask an administrator to authorize it with a reason", "Write the reason yourself and send it", "Generate it twice", "Wait: the cap lifts by itself in an hour"],
      why: "Only an administrator can go over a hard cap, and must write why. It is recorded as an authorization.",
      more: "/docs/tutorial-compras/panel-de-compras",
    },
  ],
}
