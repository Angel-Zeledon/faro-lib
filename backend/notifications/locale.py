"""
Spanish copy catalog for backend-only channels (WhatsApp, email, PDF) that the
frontend never renders, so frontend i18n cannot localize them.

Code references an English snake_case key and interpolates params via
``render_es`` — the Spanish string itself lives only here, never inline in
backend logic (see CLAUDE.md, Language section).
"""

from __future__ import annotations

_ES: dict[str, str] = {
    # The public certification: the certificate PDF and the mail that carries it.
    "cert_pdf_title": "Certificado de usuario de StockAI",
    "cert_pdf_intro": "Se certifica que",
    "cert_pdf_body": "aprobó el examen de certificación de usuario de StockAI, que evalúa el uso de la plataforma para planificar compras e inventario.",
    "cert_pdf_score": "Resultado: {score} de {total}",
    "cert_pdf_issued": "Emitido el {date}",
    "cert_pdf_code": "Código {code}",
    "cert_pdf_verify": "Verifícalo en {url}",
    "cert_pdf_note": "Examen en línea, no supervisado.",
    "learning_cert_email_subject": "Tu certificado de usuario de StockAI",
    "learning_cert_email_title": "Certificación StockAI",
    "learning_cert_email_heading": "¡Felicidades, {name}!",
    "learning_cert_email_intro": "Aprobaste el examen de certificación de usuario de StockAI con {score} de {total}. Tu certificado va adjunto en PDF, y cualquiera puede verificarlo con el código {code}.",
    "learning_cert_email_button": "Ver mi certificado",
    "learning_email_footer": "Recibes este correo porque usaste esta dirección en la certificación de StockAI.",
    "email_footer": "Este correo lo envió {app}.",
    "whatsapp_verification_code": "Tu código de verificación de StockAI es: {code}",
    # Team-messaging heads-up (WhatsApp first, SMS fallback): intentionally
    # omits the message body (SMS is unencrypted and billed per segment), so it
    # only names the sender.
    "dm_new_message_heads_up": "StockAI: tienes un mensaje nuevo de {sender}. Léelo en {url}",
    # Daily stockout digest: the rows a channel could not fit are announced, so
    # the listed rows are never mistaken for the full count.
    "alert_email_more_row":  "… y {n} producto{s} más en la misma condición — velos en el tablero",
    "alert_whatsapp_more":   "  … y {n} más",
    # Supplier-facing PO message (sent by StockAI straight to the supplier).
    "po_supplier_header":    "📦 *Nueva orden de compra* para {supplier}",
    "po_supplier_count":     "{n} producto{s}:",
    "po_supplier_line":      "  • {name} — {qty}",
    "po_supplier_more":      "  … y {n} más",
    "po_supplier_footer":    "\nDetalle completo en el PDF adjunto. Referencia: {reference}",
    # Buyer-facing PO message: the buyer receives this on their own WhatsApp
    # and forwards it to the supplier, so no StockAI↔supplier integration is
    # needed (PENDIENTES #1).
    "po_forward_header":     "📦 *Orden de compra {reference}*",
    "po_forward_supplier":   "\n*{supplier}*",
    "po_forward_line":       "  • {name} — {qty}",
    "po_forward_more":       "  … y {n} más",
    "po_forward_footer":     "\nReenvía este mensaje a tu proveedor para confirmar el pedido.",
    # Supplier confirmation link: the supplier opens it with no account and, per
    # line, confirms the quantity and a delivery date, proposes another, or
    # declines. The link is a credential, so it appears only in messages that go
    # to that supplier.
    "po_confirm_email_text":   "Para agilizar el pedido, confirma las cantidades y la fecha de entrega de cada línea en este enlace. No necesitas crear una cuenta.",
    "po_confirm_email_button": "Confirmar el pedido",
    "po_confirm_email_expiry": "El enlace funciona hasta el {date}.",
    "po_confirm_whatsapp":     "✅ Confirma cantidades y fechas de entrega aquí: {url}",
    "po_confirm_pdf_cta":      "Confirma las cantidades y las fechas de entrega en línea:",
    # Buyer-facing: the supplier answered.
    "po_response_email_subject":   "{supplier} respondió a la orden {reference}",
    "po_response_email_title":     "Tu proveedor respondió",
    "po_response_email_all_ok":    "{supplier} confirmó todas las líneas de la orden {reference}.",
    "po_response_email_changes":   "{supplier} respondió a la orden {reference}: {confirmed} confirmada(s), {changed} con cambio propuesto y {declined} rechazada(s). Los cambios no se aplican hasta que los aceptes.",
    "po_response_email_button":    "Ver la respuesta",
    # Data-freshness reminder: the one message that has to reach someone who
    # stopped opening the app, so it states the age and asks for one thing.
    "freshness_email_subject":       "Tus ventas son de hace {days} días — sube el archivo de este mes",
    "freshness_email_subject_stock": "Tu stock tiene {days} días sin actualizarse",
    "freshness_email_title":         "Tus datos se están quedando viejos",
    "freshness_email_sales":         "Tus ventas son de hace <strong>{days} días</strong>. StockAI sigue pronosticando con ese archivo, así que lo que compres hoy se decide con lo que vendías hace más de un mes.",
    "freshness_email_stock":         "Tu stock lleva <strong>{days} días</strong> sin actualizarse. Mientras tanto el semáforo no puede confirmar cuánto te queda, así que dejó de mostrarse en verde.",
    "freshness_email_subject_warehouses": "Hay bodegas que dejaron de reportar",
    "freshness_email_warehouses":    "Estas bodegas no han reportado stock ni ventas mientras el resto sí: <strong>{list}</strong>. Lo que StockAI te sugiere para ellas se calcula con cifras viejas.",
    "freshness_whatsapp_warehouses": "🏬 Bodegas sin reportar: {list}",
    "freshness_email_cta":           "Subir el archivo de este mes",
    "freshness_email_footer":        "Te escribimos porque hace tiempo que no subes datos. En cuanto subas el archivo, dejamos de avisarte.",
    "freshness_whatsapp_sales":      "📅 *StockAI*: tus ventas son de hace {days} días — sube el archivo de este mes",
    "freshness_whatsapp_stock":      "📦 Tu stock lleva {days} días sin actualizarse; el semáforo quedó en “desactualizado”",
    "freshness_whatsapp_cta":        "Subir ahora: {url}",
    # ── Daily operator digest (stability §14.g) ───────────────────────────────
    # Read by whoever operates the installation, across every tenant. Only sent
    # when something failed, so the subject leads with the count. Error
    # excerpts, loop names and event actions are interpolated as recorded
    # (English identifiers) — they are what the operator will grep the logs for.
    "operator_digest_subject":           "StockAI — {n} falla{s} en la instalación en las últimas 24 horas",
    "operator_digest_title":             "Resumen diario de fallas",
    "operator_digest_intro":             "Esto falló en la instalación entre {start} y {end} (UTC), en todas las empresas. Este correo solo llega a los operadores y solo los días en que algo falló.",
    "operator_digest_section_jobs":      "Entrenamientos fallidos ({n})",
    "operator_digest_section_schedules": "Reentrenamientos programados que no se pudieron disparar ({n})",
    "operator_digest_section_loops":     "Tareas de fondo que no completaron su pasada ({n})",
    "operator_digest_section_events":    "Eventos críticos y envíos fallidos ({n})",
    "operator_digest_job_line":          "{tenant} · sesión «{session}» · {at}",
    "operator_digest_loop_line":         "{loop} · estado {status} · {at}",
    "operator_digest_event_line":        "{tenant} · {action} · {at}",
    "operator_digest_no_error":          "(sin mensaje de error registrado)",
    "operator_digest_more":              "… y {n} más",
    "operator_digest_footer":            "Lo envía el resumen diario de operador (12:00 UTC). Destinatarios: INSTANCE_ADMIN_EMAILS o, si está vacía y hay una sola empresa, sus administradores. No es un servicio de monitoreo: los detalles completos están en los registros del servidor y en /health.",
    # ── Auth emails ───────────────────────────────────────────────────────────
    # Read in an inbox, never rendered by the frontend, so the Spanish lives
    # here. `{app}` is the product name the module passes in.
    "change_password_email_title":      "Código de verificación",
    "change_password_email_subject":    "Código de verificación para cambio de contraseña",
    "change_password_email_heading":    "Cambio de contraseña",
    "change_password_email_intro":      "Alguien solicitó cambiar la contraseña de tu cuenta en {app}. Usa el siguiente código para confirmar el cambio:",
    "change_password_email_expiry":     "Este código expira en {duration}. Si no solicitaste este cambio, ignora este correo.",
    "password_reset_otp_email_title":   "Recuperar contraseña",
    "password_reset_otp_email_subject": "Código de verificación para recuperar contraseña",
    "password_reset_otp_email_heading": "Recupera tu contraseña",
    "password_reset_otp_email_intro":   "Recibimos una solicitud para restablecer la contraseña de tu cuenta en {app}. Usa el siguiente código de verificación para continuar:",
    "password_reset_otp_email_expiry":  "Este código expira en {duration}. Si no solicitaste este cambio, puedes ignorar este correo de forma segura.",
    "account_setup_email_title":        "Activa tu cuenta",
    "account_setup_email_subject":      "Activa tu cuenta en {app}",
    "account_setup_email_heading":      "Bienvenido a {app}, {name}!",
    "account_setup_email_intro":        "Un administrador ha creado una cuenta para ti en {app}. Haz clic en el botón de abajo para verificar tu correo y activar tu cuenta.",
    "account_setup_email_cta":          "Activar mi cuenta",
    "wa_po_needs_approval": "Esta orden necesita aprobación antes de enviarse. Pídela desde la app.",
    # Purchase-order approval (opt-in workflow): mail to the approver and back
    # to the person who asked.
    "po_approval_amount_unknown":  "un valor que no se puede calcular (faltan costos)",
    "po_approval_request_title":   "Una orden espera tu aprobación",
    "po_approval_request_subject": "Aprobación pendiente: {ref} por {amount}",
    "po_approval_request_heading":  "Orden {ref} pendiente de aprobación",
    "po_approval_request_body":     "{requester} pidió aprobar la orden {ref} por {amount}. No se enviará al proveedor hasta que la apruebes.",
    "po_approval_request_cta":      "Revisar la orden",
    # Decision link: approve or reject from the message, without opening the app.
    "po_approval_request_decide_cta":  "Aprobar o rechazar desde este mensaje",
    "po_approval_request_decide_note": "Este enlace es personal, funciona una sola vez y caduca en {hours} horas. No lo reenvíes.",
    "po_approval_link_whatsapp":       "StockAI: la orden {ref} por {amount} espera tu decisión. Apruébala o recházala aquí: {url}\nEl enlace es personal, funciona una sola vez y caduca en {hours} horas.",
    "po_approval_decision_approved_title":   "Tu orden fue aprobada",
    "po_approval_decision_approved_subject": "Orden {ref} aprobada",
    "po_approval_decision_approved_heading": "Orden {ref} aprobada",
    "po_approval_decision_approved_body":    "{decider} aprobó la orden {ref} por {amount}. Ya puedes enviarla al proveedor.",
    "po_approval_decision_rejected_title":   "Tu orden fue rechazada",
    "po_approval_decision_rejected_subject": "Orden {ref} rechazada",
    "po_approval_decision_rejected_heading": "Orden {ref} rechazada",
    "po_approval_decision_rejected_body":    "{decider} rechazó la orden {ref} por {amount}. No se enviará al proveedor.",
    "po_approval_decision_comment":          "Motivo",
    "po_approval_decision_cta":              "Abrir la orden",
    "account_setup_email_expiry":       "Este enlace expira en {duration}. Si no esperabas esta invitación, puedes ignorar este correo.",
    # Two different windows: the 6-digit codes expire in minutes, the setup
    # LINK in hours. They used to share one label and the codes were announced
    # as lasting 30 hours when they died after 15 minutes. Numbers come from
    # backend.config (OTP_EXPIRE_MINUTES / SETUP_LINK_EXPIRE_HOURS).
    "hours_duration":                   "{hours} horas",
    "minutes_duration":                 "{minutes} minutos",
    # ── Daily stockout digest (email) ─────────────────────────────────────────
    # `{s}` is the plural suffix the module decides, matching the convention of
    # `alert_email_more_row` above.
    "alert_email_title":            "Alerta de inventario",
    "alert_email_subject_critical": "🔴 {n} SKU{s} en riesgo de stockout",
    "alert_email_subject_warning":  "🟡 {n} SKU{s} por reabastecer",
    "alert_email_summary_critical": "{n} producto{s} en riesgo inmediato de stockout.",
    "alert_email_summary_warning":  "{n} producto{s} deben reabastecerse pronto.",
    "alert_email_badge_critical":   "🔴 PEDIR YA",
    "alert_email_badge_warning":    "🟡 PEDIR PRONTO",
    "alert_email_coverage_days":    "{days} días",
    "alert_email_col_sku":          "SKU",
    "alert_email_col_name":         "Nombre",
    "alert_email_col_signal":       "Señal",
    "alert_email_col_coverage":     "Cobertura",
    "alert_email_col_order":        "Pedir",
    "alert_email_col_supplier":     "Proveedor",
    "alert_email_cta":              "Ver tablero de inventario",
    "alert_email_footer":           "Esta alerta se genera automáticamente cuando hay productos en riesgo de stockout.",
    # ── Warehouse-scoped digests (a user limited to some warehouses) ──────────
    # The same digests as the company ones, restricted to the recipient's own
    # warehouses; these keys only say so. `{warehouses}` is a comma-joined list.
    "digest_scope_subject":         "{subject} (bodegas: {warehouses})",
    "digest_scope_line":            "Este resumen cubre solo tus bodegas: <strong>{warehouses}</strong>.",
    "digest_scope_whatsapp":        "🏬 Solo tus bodegas: {warehouses}",
    # ── Daily stockout digest (WhatsApp) ──────────────────────────────────────
    # Separate singular/plural entries wherever the verb agrees with the count —
    # a `{s}` suffix cannot express "se agota" → "se agotan".
    "alert_whatsapp_critical_one":  "🔴 *StockAI*: {n} producto se agota antes de tu próximo pedido",
    "alert_whatsapp_critical_many": "🔴 *StockAI*: {n} productos se agotan antes de tu próximo pedido",
    "alert_whatsapp_order_qty":     " · pedir {qty}",
    "alert_whatsapp_warning":       "🟡 {n} por reabastecer esta semana",
    # Network-aware suggestion: the stock exists, it is in the wrong warehouse.
    "alert_whatsapp_transfer_one":  "🔁 {n} producto se resuelve moviendo stock, sin comprar",
    "alert_whatsapp_transfer_many": "🔁 {n} productos se resuelven moviendo stock, sin comprar",
    "alert_whatsapp_cta":           "Ver y aprobar: {url}",
    # ── Supplier lead-time drift digest (email) ───────────────────────────────
    "lead_time_email_title":            "Desviación de lead time",
    "lead_time_email_subject":          "⏱️ {n} proveedor{s} tardando más de lo habitual",
    "lead_time_email_heading":          "Tus proveedores están tardando más",
    "lead_time_email_body_one":         "{n} proveedor se ha desviado de su lead time histórico. Si sigues pidiendo con el plazo anterior, el stock puede agotarse antes de que llegue la reposición.",
    "lead_time_email_body_many":        "{n} proveedores se han desviado de su lead time histórico. Si sigues pidiendo con el plazo anterior, el stock puede agotarse antes de que llegue la reposición.",
    "lead_time_email_col_supplier":     "Proveedor",
    "lead_time_email_col_current":      "Ahora",
    "lead_time_email_col_historical":   "Histórico",
    "lead_time_email_col_deviation":    "Desviación",
    "lead_time_email_col_receptions":   "Recepciones",
    "lead_time_email_days":             "{days} días",
    "lead_time_email_deviation_days":   "+{days} días",
    "lead_time_email_receptions_ratio": "{recent} de {baseline}",
    "lead_time_email_cta":              "Ver scorecard de proveedores",
    "lead_time_email_footer":           "Detectado comparando las últimas recepciones contra el historial propio de cada proveedor (regla de control estadístico de 3 sigma).",
    # ── Purchase order emailed to the supplier (PDF attached) ─────────────────
    "po_email_title":       "Nueva orden de compra",
    "po_email_subject":     "Orden de compra {reference}",
    "po_email_body":        "Hola {supplier}, adjuntamos una nueva orden de compra. El detalle completo está en el PDF adjunto.",
    "po_email_reference":   "Referencia: {reference}",
    "po_email_col_sku":     "SKU",
    "po_email_col_product": "Producto",
    "po_email_col_qty":     "Cantidad",
    # ── PO document (PDF/TXT) that StockAI sends to the supplier ────────────────
    # A line with no cost on file used to print "₡0", and the total with it, so
    # the document leaving the tenant's name quoted a price of zero to their
    # supplier. An unknown price is stated as unknown; the total then covers
    # only the priced lines and says so, instead of adding zeros in silence.
    "po_pdf_cost_unknown":  "a convenir",
    "po_pdf_total":         "Total: {amount}",
    "po_pdf_total_partial": "Total ({priced} de {total} líneas con precio): {amount}",
    "po_pdf_total_none":    "Total: pendiente de cotizar",
    # ── Monthly recap email ───────────────────────────────────────────────────
    # Every tile states where its number came from, so the copy never implies a
    # saving StockAI cannot measure.
    # These four tiles mirror the /impacto recap key for key. When one changes,
    # both change: a buyer who reads "liberaste ₡8M" in the inbox and "bajó tu
    # sobrestock ₡8M" on screen is looking at two claims about one number.
    "roi_email_title":                  "Tu resumen de {month}",
    "roi_email_subject_capital":        "StockAI — tu sobrestock bajó {amount} en {month}",
    "roi_email_subject_default":        "StockAI — tu resumen de {month}",
    "roi_email_headline_capital":       "En {month} tu inventario detenido bajó {amount}.",
    "roi_email_headline_default":       "Esto es lo que hiciste con StockAI en {month}.",
    "roi_email_metric_adoption_label":  "de las recomendaciones que decidiste",
    "roi_email_metric_adoption_note":   "Seguiste {followed} de las {shown} líneas sobre las que llegaste a decidir. Las que dejaste pasar sin tocar no están en ninguno de los dos lados.",
    "roi_email_metric_urgent_lines_label":     "líneas urgentes que pediste",
    "roi_email_metric_urgent_lines_note":      "Líneas marcadas “Pedir ya” que sí ordenaste en el mes — no productos distintos. Es lo que hiciste, no una estimación de quiebres evitados, y no comprueba que hayan llegado.",
    "roi_email_metric_capital_label":   "de baja en tu sobrestock",
    "roi_email_metric_capital_note":    "Diferencia medida entre el valor de tu inventario en sobrestock al inicio y al final del mes. No sabemos cuánto de esa baja fue por tus compras: el sobrestock también baja al vender, al registrar merma, al borrar productos y al reentrenar.",
    "roi_email_metric_purchases_label": "en compras gestionadas",
    "roi_email_metric_purchases_note":  "Unidades ordenadas × costo unitario de tus propios datos, hayan llegado o no.",
    # A partial month is a floor ("≥"): the note says which lines are missing
    # from the sum, both kinds, so it is never read as the month's total.
    "roi_email_metric_purchases_floor": "Es un mínimo, no el total del mes. No suma:",
    "roi_email_metric_purchases_without_cost": "{n} línea(s) sin costo unitario",
    "roi_email_metric_purchases_unconverted": "{n} línea(s) en otra moneda sin tipo de cambio",
    "roi_email_cta":                    "Ver el resumen completo",
    "roi_email_footer":                 "Cada cifra sale de tus propios registros en StockAI: las órdenes que generaste y las mediciones mensuales de tu inventario. No estimamos ahorros ni contamos quiebres evitados, porque eso no se puede medir con certeza — solo te mostramos lo que quedó registrado. Y “registrado” no es lo mismo que “atribuido a StockAI”: son cosas que pasaron en tu inventario mientras lo usabas.",
    # ── Inventory summary PDF (downloaded, then forwarded to other people) ────
    # The buyer downloads this and sends it on, so it never passes through the
    # frontend and its Spanish belongs here. Note `inventory_pdf_generated_on`
    # takes an already-formatted date: `strftime("%B")` returns whatever the
    # SERVER's locale is, which on a machine running in English printed
    # "03 de August de 2026" on a Spanish document.
    "inventory_pdf_title":           "RESUMEN DE INVENTARIO",
    "inventory_pdf_generated_on":    "Generado el {date}",
    "inventory_pdf_kpi_total":       "Total SKUs",
    "inventory_pdf_kpi_urgent":      "Pedir YA",
    "inventory_pdf_kpi_warning":     "Pedir pronto",
    "inventory_pdf_kpi_ok":          "OK",
    "inventory_pdf_kpi_overstock":   "Sobrestock",
    "inventory_pdf_kpi_value":       "Valor bodega",
    "inventory_pdf_section_action":  "Productos que requieren acción",
    "inventory_pdf_section_rest":    "Resto del inventario",
    "inventory_pdf_col_sku":         "SKU",
    "inventory_pdf_col_name":        "Nombre",
    "inventory_pdf_col_signal":      "Señal",
    "inventory_pdf_col_stock":       "Stock actual",
    # The cells carry their own unit (días / semanas / meses).
    "inventory_pdf_col_coverage":    "Cobertura",
    "inventory_pdf_col_order":       "Pedir",
    "inventory_pdf_col_supplier":    "Proveedor",
    "inventory_pdf_col_abc_xyz":     "ABC-XYZ",
    # The signal VALUES stay as stored (PEDIR_YA…); these are their labels.
    "inventory_pdf_signal_order_now":  "🔴 PEDIR YA",
    "inventory_pdf_signal_order_soon": "🟡 Pedir pronto",
    "inventory_pdf_signal_ok":         "🟢 OK",
    "inventory_pdf_signal_overstock":  "🔵 Sobrestock",
    "inventory_pdf_signal_no_data":    "Sin datos",
    "inventory_pdf_footer":          "Generado automáticamente · Sesión {session} · Nivel de servicio {level}%",
    # ── Purchase-order PDF header block ───────────────────────────────────────
    # Two forms on purpose: the PDF's heading is sentence case, the plain-text
    # fallback's banner is upper case. `.title()` would have written "Orden De
    # Compra" — Spanish does not capitalize the preposition.
    "po_pdf_heading":          "Orden de Compra",
    "po_pdf_title":            "ORDEN DE COMPRA",
    "po_pdf_date":             "Fecha",
    "po_pdf_reference":        "Referencia",
    "po_pdf_issued_on":        "Fecha de emisión",
    "po_pdf_supplier":         "Proveedor",
    "po_pdf_section_lines":    "Líneas del pedido",
    "po_pdf_col_sku":          "SKU",
    "po_pdf_col_product":      "Producto",
    "po_pdf_col_qty":          "Cantidad",
    "po_pdf_col_unit_cost":    "Costo unitario",
    "po_pdf_col_subtotal":     "Subtotal",
    # ── Inventory status export (CSV the user downloads) ──────────────────────
    "inventory_csv_col_sku":            "SKU",
    "inventory_csv_col_name":           "Nombre",
    "inventory_csv_col_supplier":       "Proveedor",
    "inventory_csv_col_signal":         "Señal",
    "inventory_csv_col_stock":          "Stock actual",
    # Coverage is counted in the planning period's buckets (inventory/service.py
    # `coverage_days` carries PERIODS on a weekly or monthly tenant), so the
    # header names the unit the column actually holds: one key per period.
    "inventory_csv_col_coverage_daily":   "Cobertura (días)",
    "inventory_csv_col_coverage_weekly":  "Cobertura (semanas)",
    "inventory_csv_col_coverage_monthly": "Cobertura (meses)",
    # `lead_time_demand` is the demand over the PROTECTION interval: lead time
    # plus the supplier's order frequency (review period), not the lead time
    # alone. Units.
    "inventory_csv_col_lead_demand":    "Demanda (lead time + frecuencia de pedido, unidades)",
    "inventory_csv_col_lead_time":      "Lead time (días)",
    "inventory_csv_col_lead_source":    "Origen lead time",
    "inventory_csv_col_recommended":    "Cantidad recomendada",
    "inventory_csv_col_moq":            "MOQ",
    "inventory_csv_col_unit_cost":      "Costo unitario",
    "inventory_csv_col_order_value":    "Valor orden",
    "inventory_csv_lead_source_learned":   "Aprendido",
    "inventory_csv_lead_source_declared":  "Configurado",
    # Nobody set a lead time for this product, its supplier or a rule: the
    # number is StockAI's default (inventory/defaults.py), not the tenant's.
    "inventory_csv_lead_source_default":   "Supuesto (sin configurar)",
    # ── WhatsApp assistant ────────────────────────────────────────────────────
    # Everything the bot says back on WhatsApp. The channel never reaches the
    # frontend, so this is the catalogue that owns its wording.
    "wa_unknown_number":     "Hola 👋 No reconozco este número. Vincula tu WhatsApp desde tu perfil en StockAI para poder ayudarte por aquí.",
    "wa_rate_limited":       "Vas muy rápido 🙏 Espera un momento y vuelve a escribirme.",
    "wa_help":               "Puedo ayudarte con tu inventario: pregúntame por el semáforo (qué pedir), tus órdenes pendientes o el pronóstico de un SKU. Aprobar una orden o registrar una recepción se hace en la app.",
    "wa_write_in_app":       "Eso se hace en la app 🙂 Aprobar una orden o registrar una recepción no se puede deshacer, así que por aquí no lo ejecuto. Entra a StockAI y lo haces en dos clics.",
    "wa_generic_mode":       "Recibí tu mensaje. Por ahora estoy en modo básico: puedo confirmar una acción pendiente si respondes “sí”. Muy pronto podré responder tus consultas de inventario por aquí.",
    "wa_apology":            "Perdón, tuve un problema procesando tu mensaje. ¿Puedes intentarlo de nuevo?",
    "wa_plan_locked":        "El asistente de WhatsApp no está incluido en el plan de tu empresa. Pídele a tu administrador que lo active escribiéndonos desde StockAI; mientras tanto, todo sigue disponible en la aplicación.",
    "wa_scoped_user":        "Tu usuario está limitado a algunas bodegas, y por aquí todavía no puedo responderte solo con esas. Entra a StockAI para ver y registrar lo de tus bodegas.",
    "wa_read_only":          "Tu perfil es de solo lectura, así que no puedo ejecutar acciones. Puedo darte información de inventario si quieres.",
    "wa_read_only_tool":     "Tu perfil es de solo lectura; no puedes ejecutar esta acción.",
    "wa_no_analysis_yet":    "Aún no hay un análisis de inventario listo. Sube tus ventas y entrena un modelo primero.",
    "wa_status_line":        "🔴 {risks} para pedir ya · 🟡 {warnings} por reabastecer · 🟢 {overstock} con sobrestock",
    "wa_no_pending_pos":     "No tienes órdenes de compra pendientes de recibir.",
    "wa_no_forecasts_yet":   "Aún no hay pronósticos listos para esta cuenta.",
    "wa_forecast_not_found": "No encontré pronóstico para el SKU {sku}.",
    "wa_forecast_too_short": "El pronóstico del SKU {sku} aún no tiene suficientes puntos.",
    "wa_trend_up":           "sube",
    "wa_trend_down":         "baja",
    "wa_trend_flat":         "estable",
    "wa_ask_sku_for_forecast": "¿De qué SKU quieres el pronóstico? Indícame el código.",
    "wa_forecast_summary":     "Pronóstico SKU {sku}: {periods} periodos, promedio {avg} uds/periodo, tendencia {trend} (de {first} a {last}).",
    "wa_pending_pos_header":   "Órdenes pendientes:",
    "wa_pending_po_line":      "  • {reference} — {skus} SKU{total} ({status})",
    "wa_status_item_line":     "  • {name} ({coverage}{qty})",
    "wa_status_order_qty":     " · pedir {qty}",
    # Every write is confirmed in two steps; the confirmation word is Spanish
    # copy and the matcher for it lives in the agent, keyed off this same
    # catalog rather than a second literal.
    "wa_confirm_suffix":       " ¿Confirmas? (responde SÍ)",
    "wa_confirm_send_po":      "Aprobar y enviar la orden {reference} — {suppliers} proveedor(es), total {amount}.",
    "wa_confirm_reception":    "Registrar recepción de {qty} uds de {sku} en {warehouse} (orden {reference}).",
    "wa_ask_po_to_approve":    "Indícame el número de la orden de compra a aprobar.",
    "wa_po_not_found":         "No encontré esa orden de compra.",
    "wa_po_already_sent":      "Esa orden ya fue enviada.",
    "wa_ask_quantity":         "¿Cuántas unidades llegaron? Indícame la cantidad.",
    "wa_ask_reception_sku":    "¿De qué SKU es la recepción?",
    "wa_quantity_positive":    "La cantidad recibida debe ser mayor a cero.",
    "wa_no_pending_po_sku":    "No encontré una orden pendiente con el SKU {sku}.",
    "wa_no_pending_po_sku_wh": "No encontré una orden pendiente con el SKU {sku} en {warehouse}.",
    "wa_po_sent_ok":           "Listo ✅ Orden {reference} aprobada y marcada como enviada.",
    "wa_reception_ok":         "Listo ✅ Registré {qty} uds de {sku} en {warehouse}.",
    "wa_unknown_action":       "Acción no reconocida.",
    # ── Duration nouns for the Spanish channels ───────────────────────────────
    # `backend/formatting.py` composes "1 día" / "N semanas" for the PDF, the
    # WhatsApp digest and the recap email. Those nouns are Spanish copy, so they
    # belong here rather than as literals in a formatting helper — and they must
    # agree in number, or the PDF shown when a product is about to run out reads
    # "1 días de stock".
    "unit_day_one":     "1 día",
    "unit_day_many":    "{n} días",
    "unit_week_one":    "1 semana",
    "unit_week_many":   "{n} semanas",
    "unit_month_one":   "1 mes",
    "unit_month_many":  "{n} meses",
    # Compact forms, for the WhatsApp digest — the one channel where the
    # message has to stay scannable on a phone. It printed a bare "4d" for
    # every tenant, including the weekly and monthly ones whose coverage_days
    # actually carries PERIODS (see inventory/service.py): the 8:00 email said
    # "4 semanas" and the WhatsApp sent in the same loop iteration, off the
    # same list, said "4d".
    "unit_day_short":   "{n}d",
    "unit_week_short":  "{n} sem",
    "unit_month_short": "{n} mes",
    # Month names for the recap's "junio de 2026" label. Keyed in English so the
    # module indexes them with an English identifier, never a Spanish literal.
    "month_label":        "{month} de {year}",
    "day_month_year":     "{day} de {month} de {year}",
    "month_name_january":   "enero",
    "month_name_february":  "febrero",
    "month_name_march":     "marzo",
    "month_name_april":     "abril",
    "month_name_may":       "mayo",
    "month_name_june":      "junio",
    "month_name_july":      "julio",
    "month_name_august":    "agosto",
    "month_name_september": "septiembre",
    "month_name_october":   "octubre",
    "month_name_november":  "noviembre",
    "month_name_december":  "diciembre",
    # ── The assistant, when it answers WITHOUT the model ──────────────────────
    # `backend/assistant/core.py` writes these when there is no DEEPSEEK_API_KEY
    # or the model failed / ran out of time, and when a reply carries figures
    # the grounding guard could not find in the account's data. Stored as a
    # chat message or sent over WhatsApp, so the frontend's i18n never sees
    # them. The web chat is read in either UI language, so these keys also
    # exist in `_EN` below.
    "assistant_greeting":             "Hola {name}. ",
    "assistant_intro_not_configured": "El asistente con IA no está activado en esta instalación, así que te respondo directo con tus datos:",
    "assistant_intro_failed":         "No pude generar una respuesta con IA en este momento, así que te dejo lo que dicen tus datos ahora:",
    # The company's OWN AI provider failed (backend/ai/providers/). {problem}
    # is one of the llm_problem_* lines below.
    "assistant_intro_provider_failed": "Tu proveedor de IA ({provider}) no respondió: {problem} Mientras tanto, esto es lo que dicen tus datos:",
    "llm_custom_provider":            "el servidor que indicaste",
    "llm_problem_invalid_key":        "rechazó la llave de API. Un administrador debe revisarla en Configuración > Modelo de IA.",
    "llm_problem_quota_exceeded":     "tu cuenta allí no tiene saldo o llegó a su límite de gasto.",
    "llm_problem_rate_limited":       "está recibiendo demasiadas consultas; intenta de nuevo en un minuto.",
    "llm_problem_model_not_found":    "no reconoce el modelo configurado.",
    "llm_problem_bad_request":        "rechazó la consulta (puede ser demasiado larga para ese modelo).",
    "llm_problem_content_blocked":    "su filtro de contenido bloqueó la consulta.",
    "llm_problem_provider_down":      "está fallando de su lado en este momento.",
    "llm_problem_timeout":            "tardó demasiado en contestar.",
    "llm_problem_unreachable":        "no se pudo conectar con su servidor.",
    "llm_problem_malformed_response": "devolvió una respuesta incompleta o ilegible.",
    "llm_problem_base_url_refused":   "su dirección no está permitida en esta instalación.",
    "llm_problem_circuit_open":       "falló varias veces seguidas, así que está en pausa unos minutos.",
    "assistant_no_forecast":          "Todavía no hay un pronóstico entrenado, así que no puedo decirte qué pedir. Sube tus ventas en /ventas para empezar.",
    "assistant_counts":               "Hoy tienes {order_now} producto(s) para pedir ya, {order_soon} para pedir pronto y {overstock} con sobrestock.",
    "assistant_nothing_urgent":       "No tienes productos en rojo hoy.",
    "assistant_risk_line":            "• {name}: quedan {stock} ({cover} {unit}) — pedir {qty}",
    "assistant_risk_supplier":        " a {supplier}",
    # The order is already covered by what is on its way: "pedir 0" would read
    # as a contradiction next to "pedir ya".
    "assistant_risk_line_incoming":   "• {name}: quedan {stock} ({cover} {unit}) — ya vienen {incoming} en camino, no hace falta pedir más",
    "assistant_risk_incoming":        " (ya vienen {incoming} en camino)",
    "assistant_overdue_line":         "• La orden {reference} de {supplier} va {days} días atrasada.",
    "assistant_sin_datos":            "{n} producto(s) no tienen stock registrado: cárgalo en /inventario para que el semáforo pueda evaluarlos.",
    "assistant_stale":                "Ojo: tus datos están desactualizados; súbelos de nuevo en /ventas para que esto sea confiable.",
    "assistant_footer":               "El detalle completo está en /compras.",
    "assistant_unverified":           "⚠️ No pude verificar estas cifras contra tus datos: {numbers}. Confírmalas en la app antes de decidir.",
    "assistant_unit_day":             "días",
    "assistant_unit_week":            "semanas",
    "assistant_unit_month":           "meses",
    # A screen said by its name, never its path: the spoken assistant
    # (assistant/channels.py VoiceChannel) replaces `/compras` with this. The
    # names match the sidebar (Frontend nav.* keys).
    "screen_name_compras":            "Panel de compras",
    "screen_name_pedidos":            "Pedidos",
    "screen_name_inventario":         "Inventario",
    "screen_name_proveedores":        "Proveedores",
    "screen_name_pronosticos":        "Pronósticos",
    "screen_name_ventas":             "Mis ventas",
    "screen_name_impacto":            "Impacto",
    "screen_name_historial":          "Historial",
    "screen_name_precision":          "Pronóstico vs. realidad",
    "screen_name_archivos":           "Fuentes de datos",
    "screen_name_plan-de-demanda":    "Plan de demanda",
    "screen_name_actividad":          "Qué ha pasado",
    "screen_name_mi-cuenta":          "Mi cuenta",
    # Scheduled management reports (backend/scheduled_reports/render.py).
    "report_subject":                 "Reporte programado: {name}",
    "report_title":                   "Reporte programado",
    "report_intro":                   "{name}. Generado el {date}, hora de {zone}.",
    "report_section_purchasing_summary": "Resumen de compras",
    "report_section_budget_vs_spend":    "Presupuesto frente al gasto",
    "report_section_committed_demand":   "Demanda comprometida",
    "report_section_supplier_scorecard": "Puntualidad de proveedores",
    "report_not_available":           "No disponible: {reason}",
    "report_reason_no_running_budget":   "no hay un presupuesto vigente hoy.",
    "report_reason_no_receptions_recorded": "todavía no hay recepciones registradas.",
    "report_reason_build_failed":        "no se pudo calcular esta sección.",
    "report_reason_unknown_section":     "esta sección ya no existe.",
    "report_reason_verdict_unavailable": "no se pudo calcular el veredicto de cumplimiento.",
    "report_period":                  "Del {start} al {end}",
    "report_orders_generated":        "Órdenes generadas",
    "report_orders_cancelled":        "Generadas y luego canceladas",
    "report_orders_sent":             "Órdenes enviadas",
    "report_orders_received":         "Órdenes recibidas completas",
    "report_orders_received_partial": "Órdenes recibidas parcialmente",
    "report_orders_value":            "Valor de las órdenes generadas",
    "report_value_unknown":           "No disponible: ninguna orden tiene costo registrado",
    # A floor, never printed as the total: "≥" plus what the sum leaves out.
    "report_value_partial":           "≥ {value} (sin contar {missing})",
    "report_value_missing_orders":    "{n} orden(es) sin costo",
    "report_value_missing_without_cost": "{n} línea(s) sin costo unitario",
    "report_value_missing_unconverted":  "{n} línea(s) en otra moneda sin tipo de cambio",
    "report_budget_line":             "{label}: gastado {spent}, comprometido {committed}, disponible {remaining} de {amount}",
    "report_budget_pace_over":        "Se pasó del presupuesto",
    "report_budget_pace_ahead":       "Va por encima del ritmo; proyección de exceso {overrun}",
    "report_budget_pace_on_track":    "Dentro del ritmo",
    "report_budget_unknown_cost":     "{n} línea(s) ordenadas sin costo no están incluidas en estas cifras.",
    "report_budget_unconverted":      "{n} línea(s) ordenadas en otra moneda sin tipo de cambio no están incluidas en estas cifras.",
    "report_budget_limited_parent":   "El disponible está limitado por el presupuesto superior.",
    "report_budget_more":             "… y {n} presupuesto(s) más en la app.",
    "report_scope_company":           "Toda la empresa",
    "report_commitments_total":       "Compromisos registrados: {n}",
    "report_commitments_status":      "Abiertos {open}, cumplidos {fulfilled}, cancelados {cancelled}",
    "report_commitments_verdict":     "De los abiertos: en riesgo {at_risk}, cubiertos {covered}, sin veredicto {no_verdict}",
    "report_commitments_truncated":   "Se muestran los primeros {n}; hay más en la app.",
    "report_supplier_line":           "{supplier}: {rate} a tiempo en {n} recepción(es)",
    "report_supplier_not_declared":   "sin plazo declarado, no se puede medir la puntualidad",
    "report_supplier_summary":        "{n} proveedor(es) con recepciones, {m} sin plazo declarado.",
    "report_supplier_more":           "… y {n} proveedor(es) más en la app.",
    "report_footer_open_app":         "Abrir StockAI",
    "report_footer_why":              "Recibes este reporte porque está programado en tu cuenta de StockAI.",
    "report_footer_unsubscribe":      "Dejar de recibir este reporte",
    # Advice (backend/advice/): the rule wording of each advice item, keyed by
    # its `text_code`, for the daily digest. The panel on /compras renders the
    # same items from the frontend catalogue (`advice.<text_code>`).
    "advice_sales_sync_failing":        "La sincronización de ventas con «{source}» lleva {days} días sin traer ventas nuevas. Mientras no se arregle, el pronóstico sigue planeando con ventas viejas.",
    "advice_sales_sync_failing_recent": "La sincronización de ventas con «{source}» falló en sus últimas corridas. Revisa la conexión antes de que el pronóstico se quede atrás.",
    "advice_stock_sync_failing":        "Tu sincronización de stock «{source}» lleva {days} días sin actualizar el stock. Mientras tanto, el semáforo juzga el día de hoy con cantidades viejas.",
    "advice_stock_sync_failing_recent": "Tu sincronización de stock «{source}» falló en sus últimas corridas. Las cantidades en pantalla siguen siendo las de su última corrida buena.",
    "advice_stock_sync_never_ran":      "Tu sincronización de stock «{source}» nunca ha terminado una corrida, así que el semáforo todavía no tiene cantidades de ella.",
    "advice_forecast_behind_sales":     "Tu pronóstico se entrenó con ventas hasta el {through}, pero tu base de datos ya tiene ventas hasta el {latest} ({days} días más). Actualiza el pronóstico para que las cantidades de hoy las cuenten.",
    "advice_sales_data_stale":          "Tus ventas más recientes tienen {days} días. El pronóstico está extrapolando desde ahí: sube las ventas al día para que planee con lo que se vende ahora.",
    "advice_stock_data_stale":          "Nadie actualiza las cantidades de stock desde hace {days} días. Todas las ventas desde entonces faltan en el semáforo: carga el stock de hoy.",
    "advice_no_stock_data_all":         "Ninguno de tus productos tiene stock registrado ({total} sin stock), así que el semáforo no puede juzgarlos. Carga tu stock para recibir recomendaciones reales.",
    "advice_no_stock_data_some":        "Productos sin stock registrado: {n} de {total}. Quedan fuera de las recomendaciones de hoy hasta que cargues su stock.",
    "advice_late_order_holds_risk":     "La orden {reference} de {supplier} debía llegar el {due} y no ha llegado; trae productos que estás por agotar: {names}. Pídele a {supplier} una fecha firme antes de volver a pedirlos.",
    "advice_overdue_orders":            "Órdenes que ya debían haber llegado: {n}. La más atrasada, de {supplier}, debía llegar el {due}. Registra lo que llegó para que el stock y los plazos reales sigan al día.",
    "advice_supplier_slower_hits_risk": "{supplier} está tardando {recent} días en entregar en vez de los {usual} de siempre, y de él dependen productos en riesgo: {names}. Pídelos antes o pide una fecha firme.",
    "advice_supplier_unreliable":       "{supplier} llegó a tiempo solo en el {pct}% de sus últimas {receptions} entregas. Sus productos necesitan más colchón del que sugiere su plazo declarado.",
    "advice_supplier_unreliable_hits_risk": "{supplier} llegó a tiempo solo en el {pct}% de sus últimas {receptions} entregas, y de él dependen productos en riesgo: {names}. Dales más colchón o busca un segundo proveedor.",
    "advice_overstock_concentrated":    "Tienes {amount} en productos con sobrestock. {names} concentran {top_amount} ({pct}%): pausa primero sus próximos pedidos.",
    "advice_overstock_single":          "Tienes {amount} en productos con sobrestock, todo en {names}. Pausa su próximo pedido para no inmovilizar más dinero.",
    "advice_demand_rising":             "La demanda sube en varios productos a la vez (hasta +{pct}%): {names}. Si se mantiene, habrá que pedirlos antes; revisa sus pronósticos antes del próximo pedido.",
    "advice_demand_falling":            "La demanda baja en varios productos (hasta {pct}%): {names}. Frena sus próximos pedidos para que no se acumule stock.",
    "advice_upcoming_spike":            "{name} va hacia un pico (+{pct}%) alrededor del {peak_date}. Para tener el stock a tiempo, pídelo antes del {order_by}.",
    "advice_upcoming_spike_late":       "{name} va hacia un pico (+{pct}%) alrededor del {peak_date} y la fecha para pedir a tiempo ({order_by}) ya pasó. Pídelo ya o cuenta con quedarte corto.",
    "advice_accuracy_dropping":         "Tu pronóstico está fallando más que cuando se entrenó: su error pasó del {baseline}% al {realised}% con las ventas posteriores. Reentrénalo con las ventas más recientes.",
    "advice_committed_at_risk":         "Compromisos con clientes que el stock y lo que viene en camino no cubren: {n}. El primero vence el {date} ({customer}).",
    "advice_committed_at_risk_late":    "Compromisos con clientes que el stock y lo que viene en camino no cubren: {n}. El primero vence el {date} ({customer}) y para algunos ya pasó la fecha para pedir a tiempo.",
    # The advice block of the daily digest.
    "digest_advice_title":              "Consejos para hoy",
    "digest_advice_rules_note":         "Basados en reglas sobre tus datos: el asistente de IA no está disponible en este momento.",
    "digest_advice_link":               "Abrir",
    "digest_advice_whatsapp_title":     "💡 *Consejos para hoy*",
    # Public certification exam code (learning.stockai.es).
    "learning_code_email_title": "Certificación StockAI",
    "learning_code_email_subject": "Tu código para el examen de certificación de StockAI",
    "learning_code_email_heading": "Tu código para empezar",
    "learning_code_email_intro": "Escribe este código en learning.stockai.es para rendir el examen de certificación de usuario de StockAI:",
    "learning_code_email_expiry": "El código vence en {minutes} minutos. Si no lo pediste, ignora este correo.",
}

# English values for the few keys a channel can read in English. Only the
# assistant's rule-based replies need this today (the web chat follows the UI
# language); every other backend-only channel is Spanish-only.
_EN: dict[str, str] = {
    # The public certification: the certificate PDF and the mail that carries it.
    "cert_pdf_title": "StockAI user certificate",
    "cert_pdf_intro": "This certifies that",
    "cert_pdf_body": "passed the StockAI user certification exam, which assesses the use of the platform to plan purchasing and inventory.",
    "cert_pdf_score": "Score: {score} of {total}",
    "cert_pdf_issued": "Issued on {date}",
    "cert_pdf_code": "Code {code}",
    "cert_pdf_verify": "Verify it at {url}",
    "cert_pdf_note": "Online, unproctored exam.",
    "learning_cert_email_subject": "Your StockAI user certificate",
    "learning_cert_email_title": "StockAI certification",
    "learning_cert_email_heading": "Congratulations, {name}!",
    "learning_cert_email_intro": "You passed the StockAI user certification exam with {score} of {total}. Your certificate is attached as a PDF, and anyone can verify it with the code {code}.",
    "learning_cert_email_button": "View my certificate",
    "learning_email_footer": "You get this email because this address was used for the StockAI certification.",
    "email_footer": "This email was sent by {app}.",
    "po_confirm_email_text":          "To speed things up, please confirm the quantities and the delivery date of each line at this link. You do not need to create an account.",
    "po_confirm_email_button":        "Confirm the order",
    "po_confirm_email_expiry":        "The link works until {date}.",
    "po_confirm_whatsapp":            "✅ Confirm quantities and delivery dates here: {url}",
    "po_confirm_pdf_cta":             "Confirm quantities and delivery dates online:",
    "po_response_email_subject":      "{supplier} replied to order {reference}",
    "po_response_email_title":        "Your supplier replied",
    "po_response_email_all_ok":       "{supplier} confirmed every line of order {reference}.",
    "po_response_email_changes":      "{supplier} replied to order {reference}: {confirmed} confirmed, {changed} with a proposed change and {declined} declined. Changes do not apply until you accept them.",
    "po_response_email_button":       "See the reply",
    "assistant_greeting":             "Hi {name}. ",
    "assistant_intro_not_configured": "The AI assistant is not enabled on this installation, so here is what your data says directly:",
    "assistant_intro_failed":         "I could not produce an AI answer right now, so here is what your data says at the moment:",
    "assistant_intro_provider_failed": "Your AI provider ({provider}) did not answer: {problem} Meanwhile, here is what your data says:",
    "llm_custom_provider":            "the server you entered",
    "llm_problem_invalid_key":        "it rejected the API key. An administrator needs to check it in Settings > AI model.",
    "llm_problem_quota_exceeded":     "your account there has no credit or reached its spending limit.",
    "llm_problem_rate_limited":       "it is receiving too many requests; try again in a minute.",
    "llm_problem_model_not_found":    "it does not recognise the configured model.",
    "llm_problem_bad_request":        "it rejected the request (it may be too long for that model).",
    "llm_problem_content_blocked":    "its content filter blocked the request.",
    "llm_problem_provider_down":      "it is failing on its side right now.",
    "llm_problem_timeout":            "it took too long to answer.",
    "llm_problem_unreachable":        "its server could not be reached.",
    "llm_problem_malformed_response": "it returned an incomplete or unreadable answer.",
    "llm_problem_base_url_refused":   "its address is not allowed on this installation.",
    "llm_problem_circuit_open":       "it failed several times in a row, so it is paused for a few minutes.",
    "assistant_no_forecast":          "There is no trained forecast yet, so I cannot tell you what to order. Upload your sales at /ventas to start.",
    "assistant_counts":               "Today you have {order_now} product(s) to order now, {order_soon} to order soon and {overstock} overstocked.",
    "assistant_nothing_urgent":       "Nothing is in the red today.",
    "assistant_risk_line":            "• {name}: {stock} left ({cover} {unit}) — order {qty}",
    "assistant_risk_supplier":        " from {supplier}",
    "assistant_risk_line_incoming":   "• {name}: {stock} left ({cover} {unit}) — {incoming} already on the way, nothing more to order",
    "assistant_risk_incoming":        " ({incoming} already on the way)",
    "assistant_overdue_line":         "• Order {reference} from {supplier} is {days} days late.",
    "assistant_sin_datos":            "{n} product(s) have no stock on record: load it at /inventario so the stock signal can judge them.",
    "assistant_stale":                "Heads-up: your data is out of date; upload it again at /ventas so this is reliable.",
    "assistant_footer":               "Full detail is at /compras.",
    "assistant_unverified":           "⚠️ I could not verify these figures against your data: {numbers}. Check them in the app before deciding.",
    "assistant_unit_day":             "days",
    "assistant_unit_week":            "weeks",
    "assistant_unit_month":           "months",
    "screen_name_compras":            "Purchasing Panel",
    "screen_name_pedidos":            "Orders",
    "screen_name_inventario":         "Inventory",
    "screen_name_proveedores":        "Suppliers",
    "screen_name_pronosticos":        "Forecasts",
    "screen_name_ventas":             "My sales",
    "screen_name_impacto":            "Impact",
    "screen_name_historial":          "History",
    "screen_name_precision":          "Forecast vs. reality",
    "screen_name_archivos":           "Data sources",
    "screen_name_plan-de-demanda":    "Demand plan",
    "screen_name_actividad":          "What happened",
    "screen_name_mi-cuenta":          "My account",
    "digest_scope_subject":           "{subject} (warehouses: {warehouses})",
    "digest_scope_line":              "This summary covers only your warehouses: <strong>{warehouses}</strong>.",
    "digest_scope_whatsapp":          "🏬 Your warehouses only: {warehouses}",
    "wa_plan_locked":                 "The WhatsApp assistant is not included in your company's plan. Ask your administrator to enable it by writing to us from StockAI; everything else stays available in the app.",
    "advice_sales_sync_failing":        "The sales sync with “{source}” has brought no new sales for {days} days. Until it is fixed, the forecast keeps planning on old sales.",
    "advice_sales_sync_failing_recent": "The sales sync with “{source}” failed on its latest runs. Check the connection before the forecast falls behind.",
    "advice_stock_sync_failing":        "Your stock sync “{source}” has not updated stock in {days} days. Until it does, the stock signal judges today with old quantities.",
    "advice_stock_sync_failing_recent": "Your stock sync “{source}” failed on its latest runs. The quantities on screen are still the ones from its last good run.",
    "advice_stock_sync_never_ran":      "Your stock sync “{source}” has never completed a run, so the stock signal has no quantities from it yet.",
    "advice_forecast_behind_sales":     "Your forecast was trained on sales up to {through}, but your database already has sales up to {latest} ({days} more days). Update the forecast so today's quantities count them.",
    "advice_sales_data_stale":          "Your newest sales are {days} days old. The forecast is extrapolating from there: upload the latest sales so it plans on what is selling now.",
    "advice_stock_data_stale":          "Nobody has updated the stock quantities in {days} days. Every sale since then is missing from the stock signal: load today's stock.",
    "advice_no_stock_data_all":         "None of your products has stock on record ({total} without stock), so the stock signal cannot judge them. Load your stock to get real recommendations.",
    "advice_no_stock_data_some":        "Products with no stock on record: {n} of {total}. They stay out of today's recommendations until you load their stock.",
    "advice_late_order_holds_risk":     "Order {reference} from {supplier} was due on {due} and has not arrived; it carries products you are about to run out of: {names}. Ask {supplier} for a firm date before ordering them again.",
    "advice_overdue_orders":            "Orders past their expected arrival: {n}. The oldest, from {supplier}, was due on {due}. Record what arrived so stock and lead times stay true.",
    "advice_supplier_slower_hits_risk": "{supplier} is taking {recent} days to deliver instead of its usual {usual}, and products at risk depend on it: {names}. Order them earlier or ask for a firm date.",
    "advice_supplier_unreliable":       "{supplier} arrived on time in only {pct}% of its last {receptions} deliveries. Its products need a larger cushion than its declared lead time suggests.",
    "advice_supplier_unreliable_hits_risk": "{supplier} arrived on time in only {pct}% of its last {receptions} deliveries, and products at risk depend on it: {names}. Keep a larger cushion for them or line up a second supplier.",
    "advice_overstock_concentrated":    "You hold {amount} in overstocked products. {names} hold {top_amount} of it ({pct}%): pause their next orders first.",
    "advice_overstock_single":          "You hold {amount} in overstocked products, all of it in {names}. Pause its next order so no more cash gets tied up.",
    "advice_demand_rising":             "Demand is rising for several products at once (up to +{pct}%): {names}. If it holds, they will need to be ordered sooner; check their forecasts before the next order.",
    "advice_demand_falling":            "Demand is falling for several products (down to {pct}%): {names}. Hold their next orders so stock does not pile up.",
    "advice_upcoming_spike":            "{name} is heading for a peak (+{pct}%) around {peak_date}. To have the stock in time, order by {order_by}.",
    "advice_upcoming_spike_late":       "{name} is heading for a peak (+{pct}%) around {peak_date} and the date to order in time ({order_by}) has passed. Order now or expect to fall short.",
    "advice_accuracy_dropping":         "Your forecast is missing by more than when it was trained: its error went from {baseline}% to {realised}% on the sales since. Retrain it with the latest sales.",
    "advice_committed_at_risk":         "Customer commitments not covered by stock and arrivals: {n}. The first falls due on {date} ({customer}).",
    "advice_committed_at_risk_late":    "Customer commitments not covered by stock and arrivals: {n}. The first falls due on {date} ({customer}), and for some the date to order in time has already passed.",
    "digest_advice_title":              "Advice for today",
    "digest_advice_rules_note":         "Rule-based, from your data: the AI assistant is not available right now.",
    "digest_advice_link":               "Open",
    "digest_advice_whatsapp_title":     "💡 *Advice for today*",
    # Public certification exam code (learning.stockai.es).
    "learning_code_email_title": "StockAI certification",
    "learning_code_email_subject": "Your code for the StockAI certification exam",
    "learning_code_email_heading": "Your code to begin",
    "learning_code_email_intro": "Type this code at learning.stockai.es to take the StockAI user certification exam:",
    "learning_code_email_expiry": "The code expires in {minutes} minutes. If you did not ask for it, ignore this email.",
}


# Brazilian Portuguese. The screen names — what voice mode says and labels a
# link with (`assistant/links.py`, the voice channel) — written exactly as the
# app's own Portuguese navigation names them (Frontend/src/i18n/translations.ts
# `pt`; `test_voice_links.py` compares), plus the assistant's own sentences
# (`test_locale_portuguese.py`). Every other key still renders the Spanish
# (see `render`).
_PT: dict[str, str] = {
    # The public certification: the certificate PDF and the mail that carries it.
    "cert_pdf_title": "Certificado de usuário StockAI",
    "cert_pdf_intro": "Certificamos que",
    "cert_pdf_body": "foi aprovado(a) no exame de certificação de usuário StockAI, que avalia o uso da plataforma para planejar compras e estoque.",
    "cert_pdf_score": "Resultado: {score} de {total}",
    "cert_pdf_issued": "Emitido em {date}",
    "cert_pdf_code": "Código {code}",
    "cert_pdf_verify": "Verifique em {url}",
    "cert_pdf_note": "Exame on-line, não supervisionado.",
    "learning_cert_email_subject": "Seu certificado de usuário StockAI",
    "learning_cert_email_title": "Certificação StockAI",
    "learning_cert_email_heading": "Parabéns, {name}!",
    "learning_cert_email_intro": "Você foi aprovado(a) no exame de certificação de usuário StockAI com {score} de {total}. Seu certificado segue anexo em PDF, e qualquer pessoa pode verificá-lo com o código {code}.",
    "learning_cert_email_button": "Ver meu certificado",
    "learning_email_footer": "Você recebe este e-mail porque este endereço foi usado na certificação StockAI.",
    "email_footer": "Este e-mail foi enviado pelo {app}.",
    "screen_name_compras":            "Painel de compras",
    "screen_name_pedidos":            "Pedidos",
    "screen_name_inventario":         "Estoque",
    "screen_name_proveedores":        "Fornecedores",
    "screen_name_pronosticos":        "Previsões",
    "screen_name_ventas":             "Minhas vendas",
    "screen_name_impacto":            "Impacto",
    "screen_name_historial":          "Histórico",
    "screen_name_precision":          "Previsão vs. realidade",
    "screen_name_archivos":           "Fontes de dados",
    "screen_name_plan-de-demanda":    "Plano de demanda",
    "screen_name_actividad":          "O que aconteceu",
    "screen_name_mi-cuenta":          "Minha conta",
    # The assistant's own sentences — the same set `_EN` carries, so an answer
    # given in Portuguese never ends in a Spanish warning or intro.
    "assistant_greeting":             "Olá {name}. ",
    "assistant_intro_not_configured": "O assistente com IA não está ativado nesta instalação, então te respondo direto com os seus dados:",
    "assistant_intro_failed":         "Não consegui gerar uma resposta com IA agora, então aqui está o que os seus dados dizem neste momento:",
    "assistant_intro_provider_failed": "O seu provedor de IA ({provider}) não respondeu: {problem} Enquanto isso, aqui está o que os seus dados dizem:",
    "llm_custom_provider":            "o servidor que você informou",
    "llm_problem_invalid_key":        "recusou a chave de API. Um administrador precisa verificá-la em Configurações > Modelo de IA.",
    "llm_problem_quota_exceeded":     "a sua conta lá está sem crédito ou atingiu o limite de gastos.",
    "llm_problem_rate_limited":       "está recebendo solicitações demais; tente de novo em um minuto.",
    "llm_problem_model_not_found":    "não reconhece o modelo configurado.",
    "llm_problem_bad_request":        "recusou a solicitação (pode ser longa demais para esse modelo).",
    "llm_problem_content_blocked":    "o filtro de conteúdo dele bloqueou a solicitação.",
    "llm_problem_provider_down":      "está falhando do lado dele agora.",
    "llm_problem_timeout":            "demorou demais para responder.",
    "llm_problem_unreachable":        "não foi possível alcançar o servidor dele.",
    "llm_problem_malformed_response": "devolveu uma resposta incompleta ou ilegível.",
    "llm_problem_base_url_refused":   "o endereço dele não é permitido nesta instalação.",
    "llm_problem_circuit_open":       "falhou várias vezes seguidas, então está pausado por alguns minutos.",
    "assistant_no_forecast":          "Ainda não há uma previsão treinada, então não posso dizer o que pedir. Envie as suas vendas em /ventas para começar.",
    "assistant_counts":               "Hoje você tem {order_now} produto(s) para pedir já, {order_soon} para pedir em breve e {overstock} com excesso de estoque.",
    "assistant_nothing_urgent":       "Nenhum produto está no vermelho hoje.",
    "assistant_risk_line":            "• {name}: restam {stock} ({cover} {unit}) — pedir {qty}",
    "assistant_risk_supplier":        " a {supplier}",
    "assistant_risk_line_incoming":   "• {name}: restam {stock} ({cover} {unit}) — já vêm {incoming} a caminho, não precisa pedir mais",
    "assistant_risk_incoming":        " (já vêm {incoming} a caminho)",
    "assistant_overdue_line":         "• O pedido {reference} de {supplier} está {days} dias atrasado.",
    "assistant_sin_datos":            "{n} produto(s) não têm estoque registrado: carregue-o em /inventario para que o semáforo possa avaliá-los.",
    "assistant_stale":                "Atenção: os seus dados estão desatualizados; envie-os de novo em /ventas para que isto seja confiável.",
    "assistant_footer":               "O detalhe completo está em /compras.",
    "assistant_unverified":           "⚠️ Não consegui verificar estes números com os seus dados: {numbers}. Confirme-os no app antes de decidir.",
    "assistant_unit_day":             "dias",
    "assistant_unit_week":            "semanas",
    "assistant_unit_month":           "meses",
    # Public certification exam code (learning.stockai.es).
    "learning_code_email_title": "Certificação StockAI",
    "learning_code_email_subject": "Seu código para o exame de certificação da StockAI",
    "learning_code_email_heading": "Seu código para começar",
    "learning_code_email_intro": "Digite este código em learning.stockai.es para fazer o exame de certificação de usuário da StockAI:",
    "learning_code_email_expiry": "O código expira em {minutes} minutos. Se você não o pediu, ignore este e-mail.",
}


_MONTH_KEYS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)


# period -> the unit key stem above. Unknown/legacy degrades to "day", matching
# how the service layer's _days_per_period degrades. Lives here, next to the
# strings, because email.py and whatsapp.py both need it and two copies of this
# map is how the two channels came to disagree in the first place.
COVERAGE_UNIT_STEM = {"daily": "day", "weekly": "week", "monthly": "month"}


def coverage_short(value: float, period: str) -> str:
    """Compact coverage for WhatsApp: 4 + "weekly" -> "4 sem"."""
    stem = COVERAGE_UNIT_STEM.get(period or "daily", "day")
    return render_es(f"unit_{stem}_short", n=f"{value:.0f}")


def render_es(key: str, **params: object) -> str:
    """Render the Spanish template for `key`, interpolating `params`.

    Raises KeyError on an unknown key — a missing catalog entry is a
    programming error that must fail loudly in tests, not ship a blank.
    """
    return _ES[key].format(**params)


def render(language: str, key: str, **params: object) -> str:
    """`render_es`, in `language` when the catalog has that key in it.

    English exists only for the keys listed in `_EN`, Portuguese only for those
    in `_PT`; any other language, or a key with no value in it, renders the
    Spanish — never a blank.
    """
    if language == "en" and key in _EN:
        return _EN[key].format(**params)
    if language == "pt" and key in _PT:
        return _PT[key].format(**params)
    return render_es(key, **params)


def render_month(year: int, month: int) -> str:
    """(2026, 6) -> 'junio de 2026'."""
    return render_es("month_label",
                     month=render_es(f"month_name_{_MONTH_KEYS[month - 1]}"),
                     year=year)


def render_date(d) -> str:
    """A date -> '3 de agosto de 2026'.

    Exists because `strftime("%d de %B de %Y")` reads the month name from the
    SERVER's locale: on a machine running in English it printed "03 de August
    de 2026" onto a Spanish PDF.
    """
    return render_es("day_month_year", day=d.day,
                     month=render_es(f"month_name_{_MONTH_KEYS[d.month - 1]}"),
                     year=d.year)
