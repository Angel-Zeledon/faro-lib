import type { QuizModule } from '../../learningQuiz'

export const base: QuizModule = {
  label: "Several warehouses",
  summary: "Creating warehouses, splitting demand, moving goods and limiting which warehouses each person sees.",
  lesson: [
    "With two or more warehouses, **Inventory** shows a selector: **All** (the sum, read only) and one tab per warehouse, where stock is edited. They are created with **Add warehouse**.",
    "**Demand split** says what part of sales happens at each warehouse. With no split, all demand goes to the default warehouse; a warehouse left blank gets zero and drops out of planning.",
    "Before buying, StockAI checks whether another warehouse can lend without running short: the lender must keep its reorder point and at least 30 days of coverage.",
    "A transfer takes the units out of the origin when it is sent. While it travels it counts in no warehouse, but it does count as on its way for the destination. The arrival is recorded in **Orders → Transfers**.",
    "Between warehouses of different legal entities, the transfer stays **Awaiting approval** and no stock moves until an administrator approves it.",
    "In **Users** an administrator can limit a person to some warehouses. The plan decides how many warehouses fit: 1 on Free, 3 on Pro, 10 on Max.",
  ],
  guides: [
    { label: "Inventory: warehouses and transfers", href: "/docs/tutorial-inventario/inventario" },
    { label: "Orders: the Transfers tab", href: "/docs/tutorial-compras/pedidos" },
    { label: "Users: limiting warehouses", href: "/docs/tutorial-administracion/usuarios" },
    { label: "Plans and limits", href: "/docs/administracion/limites-del-plan" },
  ],
  questions: [
    {
      q: "You created a second warehouse and did not set the demand split. Which warehouse does StockAI assign the sales to?",
      options: ["All of it to the default warehouse", "Half and half", "To the one with more stock", "To none, until you train again"],
      why: "With no percentages, all demand goes to the default one. The screen says so, and the split is set in the Warehouse setup menu.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "Your company opens a second warehouse. Where do you create it?",
      options: ["In Inventory, with Add warehouse", "In Suppliers, as one more supplier", "In My account", "By writing to support"],
      why: "With a single warehouse you see the Add warehouse link in Inventory. From the second one on, the selector and the Warehouse setup menu appear.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "You are on the Free plan with one warehouse and try to create another. What happens?",
      options: [
        "The warehouse is not created and the plan limit notice opens; what you already have stays the same",
        "It is created, but you cannot load stock into it",
        "It is created and the previous one is deleted",
        "The account is locked until you pay",
      ],
      why: "The Free plan allows 1 warehouse, Pro 3 and Max 10. At the ceiling the action stops and nothing is deleted.",
      more: "/docs/administracion/limites-del-plan",
    },
    {
      q: "In the Norte tab a product says No data, with the note that its stock was never recorded there. What does it mean?",
      options: [
        "Nobody knows how much there is in Norte: it has to be loaded, and it is not taken as zero",
        "That there are zero units in Norte",
        "That the product is discontinued",
        "That Norte has no supplier",
      ],
      why: "When all the stock is recorded in a single warehouse, a product with no record in the others is not assumed to be zero. Load its stock in that warehouse and it will get a signal.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "You sent 50 units from Central to Norte and they have not arrived yet. Where do they count?",
      options: [
        "In no warehouse as stock; they count as on their way for Norte",
        "In both at once",
        "They stay in Central until they arrive",
        "They are already in Norte's stock",
      ],
      why: "The origin loses them when they are sent and the destination gains them when the arrival is recorded. Meanwhile they are subtracted from what Norte would order.",
      more: "/docs/conceptos/en-camino",
    },
    {
      q: "Of a transfer of 40, 33 arrived and the other 7 were lost on the road. How do you record it?",
      options: [
        "Record quantities with 33 and then Close with loss",
        "Everything arrived, and then edit the stock by hand",
        "Cancel the transfer and create another one of 33",
        "Leave it as Partial forever",
      ],
      why: "Partial arrivals add up. Close with loss records the 7 as shrinkage (transfer loss) without changing stock, because they had already left the origin.",
      more: "/docs/tutorial-compras/pedidos",
    },
    {
      q: "Two warehouses belong to different legal entities and you set them up that way. An analyst creates a transfer between them. What happens to the stock?",
      options: [
        "It does not move: the transfer stays Awaiting approval until an administrator decides",
        "It leaves the origin at once",
        "It enters the destination without leaving the origin",
        "It is split in halves between the two",
      ],
      why: "Approval is needed only when both warehouses have a legal entity and they differ. On approval, the stock is checked again.",
      more: "/docs/tutorial-inventario/inventario",
    },
    {
      q: "A person is limited to the Norte warehouse. What can they do with a transfer that goes from Norte to Sur?",
      options: [
        "See it and send it, but not record its arrival in Sur",
        "Record the arrival in Sur, but not send it",
        "Everything, because the transfer touches their warehouse",
        "Nothing: they cannot even see it",
      ],
      why: "A transfer is visible from either end. Sending affects the origin and receiving the destination, and each action requires having that warehouse.",
      more: "/docs/tutorial-administracion/usuarios",
    },
  ],
}
