# Translating StockAI's interface into Brazilian Portuguese

StockAI is purchasing software for distributors in Latin America: it forecasts
sales per product and tells the buyer what to order, how much and from whom.
You translate interface strings from Spanish (`es`) into Brazilian Portuguese
(`pt-BR`). The English (`en`) value is there to disambiguate meaning only.

## Output

A JSON object: `{ "<key>": "<Portuguese text>", ... }` with EVERY key of the
input exactly once, in the same order, and nothing else. Valid JSON (escape `"`
and newlines as `\"` and `\n`). Write it with the Write tool to the path you are
given. Do not write anything else.

## Rules that break the app if ignored

1. Placeholders stay byte-for-byte: `{name}`, `{count}`, `{n}`, `{{x}}`, `%s`,
   `<b>`, `</b>`, `<br>`, markdown `**`, `` ` ``, `\n`. Same number, same names.
   Never translate the word inside braces.
2. Do not translate: URLs, e-mail addresses, file names, code and anything in
   backticks, keyboard keys, `StockAI`, `SKU`, `API`, `MCP`, `CSV`, `Excel`,
   `WhatsApp`, `ERP`, `SAML`, `SCIM`, `SSO`, `JSON`, model names (LightGBM,
   XGBoost, Prophet, ARIMA, ETS, Croston, LSTM), currency codes and signs.
3. File column names the importer reads (`fecha`, `sku`, `cantidad`, `ventas`,
   `producto`, `proveedor`, `categoria`, `current_stock`, `lead_time_days`, …)
   stay exactly as written when the text is telling the user what to put in a
   file. Translate the sentence around them.
4. Keys ending in `.alias.*` or containing `alias`/`keywords`/`synonyms` are
   comma-separated search words: give Portuguese search words in the same
   comma-separated form.
5. Keep length close to the Spanish: buttons and table headers must still fit.
   Keep the same capitalisation style (sentence case) and end punctuation.

## Voice

Brazilian Portuguese, "você" (never "tu"), direct and plain, the way a
Brazilian purchasing tool talks to a buyer. Imperatives in the "você" form:
"Envie o arquivo", "Escolha o fornecedor".

## Glossary (use exactly these)

| Spanish | Portuguese |
|---|---|
| Pedir YA | Pedir JÁ |
| Pedir pronto | Pedir em breve |
| OK | OK |
| Sobrestock / Sobra mercadería | Excesso de estoque |
| semáforo | semáforo |
| inventario / existencias / stock | estoque |
| bodega | depósito |
| proveedor | fornecedor |
| orden de compra / OC | pedido de compra / PC |
| pedido (to a supplier) | pedido |
| pronóstico | previsão |
| demanda comprometida | demanda comprometida |
| tiempo de entrega | prazo de entrega |
| punto de reorden | ponto de pedido |
| stock de seguridad | estoque de segurança |
| nivel de servicio | nível de serviço |
| cobertura | cobertura |
| sesión (a forecast run) | execução |
| entrenar / entrenamiento | treinar / treinamento |
| quincena | quinzena |
| aguinaldo | 13º salário |
| Panel de compras | Painel de compras |
| Mis ventas | Minhas vendas |
| Asistente IA | Assistente IA |
| Centro de ayuda | Central de ajuda |
| Configuración | Configurações |
| analista / lector / administrador | analista / leitor / administrador |
| plan Gratis / Pro / Max / Corporativo | plano Grátis / Pro / Max / Corporativo |
| empresa (the customer's tenant) | empresa |
| Escríbenos | Fale conosco |
