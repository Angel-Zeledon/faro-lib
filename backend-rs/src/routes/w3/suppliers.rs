//! Suppliers: `GET /inventory/suppliers`, `GET /inventory/suppliers/page`,
//! `POST /inventory/suppliers`, `PATCH` / `DELETE /inventory/suppliers/{id}`,
//! `POST /inventory/suppliers/{id}/reactivate`, and the SKU links
//! `GET /inventory/stock/{sku}/suppliers`,
//! `PUT` / `DELETE /inventory/stock/{sku}/suppliers/{supplier_id}`, from
//! `backend/api/v1/inventory.py` and `backend/inventory/supplier_service.py`.
//!
//! None of these handlers records an activity event or an `audit.*` row in
//! Python (they are not in the audit catalogue); the machine `api_write` audit
//! is the middleware's. Warehouse scope does not apply either.

use axum::body::Bytes;
use axum::extract::{Path, RawQuery, State};
use axum::http::{HeaderMap, StatusCode};
use axum::{Extension, Json};
use regex::Regex;
use serde_json::{json, Map, Value};
use sqlx::PgPool;
use std::sync::OnceLock;

use crate::auth::{self, CurrentUser, Exposure, RequestActors, RouteAuth};
use crate::error::ApiError;
use crate::inventory::calc::py_round;
use crate::inventory::payment_terms::parse_payment_terms_days;
use crate::inventory::validate::{float_ge, int_field};
use crate::pycompat::{py_strip, take_chars};
use crate::routes::ok;
use crate::routes::r1::currency::{currency_code_of, is_supported, sorted_codes};
use crate::routes::r1::query_params::{sql_int, QueryParams};
use crate::routes::sessions::row_json;
use crate::state::AppState;
use crate::validation::{self, body_object, bool_field, float_field, loc, str_field, Bound, Errors, Field, StrRules, NO_STR_RULES};

const READ: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: false }, is_mcp: false };
const WRITE: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: true }, is_mcp: false };

/// `MIN_LEAD_TIME_OBSERVATIONS`.
const MIN_LEAD_TIME_OBSERVATIONS: i64 = 3;
/// `DEFAULT_LEAD_TIME_DAYS`.
const DEFAULT_LEAD_TIME_DAYS: i32 = 15;
const MAX_1E9: i64 = 1_000_000_000;

/// What a null empties in a PATCH (`CLEARABLE_FIELDS`).
const CLEARABLE: [&str; 8] = [
    "email", "phone", "whatsapp", "notes", "payment_terms", "payment_terms_days", "erp_code", "lead_time_days",
];

pub fn supplier_not_found() -> ApiError {
    ApiError::app("supplier_not_found", "Supplier not found", 404, json!({}))
}

// ── Typed values for the dynamic INSERT / UPDATE ─────────────────────────────

#[derive(Debug, Clone)]
pub enum V {
    S(Option<String>),
    I(Option<i32>),
    F(Option<f64>),
    B(Option<bool>),
}

impl V {
    fn is_null(&self) -> bool {
        matches!(self, V::S(None) | V::I(None) | V::F(None) | V::B(None))
    }
}

#[derive(Debug, Clone, Default)]
pub struct Data(pub Vec<(&'static str, V)>);

impl Data {
    pub fn set(&mut self, k: &'static str, v: V) {
        match self.0.iter_mut().find(|(n, _)| *n == k) {
            Some(slot) => slot.1 = v,
            None => self.0.push((k, v)),
        }
    }
    pub fn get(&self, k: &str) -> Option<&V> {
        self.0.iter().find(|(n, _)| *n == k).map(|(_, v)| v)
    }
    pub fn remove(&mut self, k: &str) {
        self.0.retain(|(n, _)| *n != k);
    }
}

type PgQuery<'q> = sqlx::query::Query<'q, sqlx::Postgres, sqlx::postgres::PgArguments>;

fn bind_v<'q>(q: PgQuery<'q>, v: &V) -> PgQuery<'q> {
    match v {
        V::S(s) => q.bind(s.clone()),
        V::I(i) => q.bind(*i),
        V::F(f) => q.bind(*f),
        V::B(b) => q.bind(*b),
    }
}

// ── Field validators (`_validated_email`, `_validated_phone`) ────────────────

fn email_ok(text: &str) -> bool {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"^[^@\s,;]+@[^@\s,;.]+(\.[^@\s,;.]+)+$").expect("static pattern")).is_match(text)
}

/// `Optional[str]` with the supplier email validator: blank is null.
fn email_field(errs: &mut Errors, obj: &Map<String, Value>, p: &[Value], name: &str) -> Field<String> {
    match str_field(errs, obj, p, name, false, true, &NO_STR_RULES) {
        Field::Value(s) => {
            let t = py_strip(&s);
            if t.is_empty() {
                Field::Null
            } else if !email_ok(t) {
                let shown = take_chars(t, 64);
                errs.push(
                    "supplier_email_shape",
                    &loc(p, name),
                    format!(
                        "'{shown}' cannot receive mail \u{2014} a purchase order sent there would never arrive. \
                         Use an address like name@company.com."
                    ),
                    &Value::String(s.clone()),
                    Some(json!({"email": shown})),
                );
                Field::Absent
            } else {
                Field::Value(t.to_string())
            }
        }
        other => other,
    }
}

/// `Optional[str]` with the supplier phone validator: separators stripped,
/// `00` becomes `+`, blank is null.
fn phone_field(errs: &mut Errors, obj: &Map<String, Value>, p: &[Value], name: &str) -> Field<String> {
    static INTL: OnceLock<Regex> = OnceLock::new();
    static LOCAL: OnceLock<Regex> = OnceLock::new();
    match str_field(errs, obj, p, name, false, true, &NO_STR_RULES) {
        Field::Value(s) => {
            let stripped = py_strip(&s);
            let mut text: String = stripped
                .chars()
                .filter(|c| !(c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(c) || matches!(c, '(' | ')' | '.' | '-')))
                .collect();
            if text.is_empty() {
                return Field::Null;
            }
            if let Some(rest) = text.strip_prefix("00") {
                text = format!("+{rest}");
            }
            let valid = if text.starts_with('+') {
                INTL.get_or_init(|| Regex::new(r"^\+[1-9]\d{7,14}$").expect("static pattern")).is_match(&text)
            } else {
                LOCAL.get_or_init(|| Regex::new(r"^\d{6,15}$").expect("static pattern")).is_match(&text)
            };
            if !valid {
                let shown = take_chars(stripped, 32);
                errs.push(
                    "supplier_phone_shape",
                    &loc(p, name),
                    format!("'{shown}' is not a phone number. Use the country code and digits, like +50688887777."),
                    &Value::String(s.clone()),
                    Some(json!({"phone": shown})),
                );
                return Field::Absent;
            }
            Field::Value(text)
        }
        other => other,
    }
}

// ── The SupplierCreate / SupplierPatch models ────────────────────────────────

/// Every supplier field of a body in the model's order, as the model holds
/// them: `Absent` (not sent), `Null`, or a value. `patch` turns on the
/// `Optional` shape of `SupplierPatch`.
fn parse_supplier_body(obj: &Map<String, Value>, patch: bool) -> Result<Vec<(&'static str, Field<V>)>, ApiError> {
    let mut errs = Errors::default();
    let p = [json!("body")];
    let s = |f: Field<String>| match f {
        Field::Value(v) => Field::Value(V::S(Some(v))),
        Field::Null => Field::Null,
        Field::Absent => Field::Absent,
    };
    let i = |f: Field<i64>| match f {
        Field::Value(v) => Field::Value(V::I(Some(v as i32))),
        Field::Null => Field::Null,
        Field::Absent => Field::Absent,
    };
    let f = |f: Field<f64>| match f {
        Field::Value(v) => Field::Value(V::F(Some(v))),
        Field::Null => Field::Null,
        Field::Absent => Field::Absent,
    };
    let mut out: Vec<(&'static str, Field<V>)> = Vec::new();
    out.push(("name", s(str_field(&mut errs, obj, &p, "name", !patch, patch, &NO_STR_RULES))));
    out.push(("email", s(email_field(&mut errs, obj, &p, "email"))));
    out.push(("phone", s(phone_field(&mut errs, obj, &p, "phone"))));
    out.push(("whatsapp", s(phone_field(&mut errs, obj, &p, "whatsapp"))));
    out.push(("lead_time_days", i(int_field(&mut errs, obj, &p, "lead_time_days", false, true, Some(1), Some(365)))));
    out.push(("lead_time_std", i(int_field(&mut errs, obj, &p, "lead_time_std", false, patch, Some(0), Some(60)))));
    out.push(("review_period_days", i(int_field(&mut errs, obj, &p, "review_period_days", false, patch, Some(0), Some(365)))));
    out.push(("payment_terms", s(str_field(&mut errs, obj, &p, "payment_terms", false, true, &NO_STR_RULES))));
    out.push(("payment_terms_days", i(int_field(&mut errs, obj, &p, "payment_terms_days", false, true, Some(0), Some(365)))));
    out.push(("notes", s(str_field(&mut errs, obj, &p, "notes", false, true, &NO_STR_RULES))));
    let erp_rules = StrRules { min_length: None, max_length: Some(64), pattern: None };
    out.push(("erp_code", s(str_field(&mut errs, obj, &p, "erp_code", false, true, &erp_rules))));
    for name in ["min_order_value", "min_order_units", "shipment_capacity_m3", "shipment_capacity_kg", "shipment_cost"] {
        out.push((name, f(float_ge(&mut errs, obj, &p, name, false, true, Some(Bound::Int(0)), Some(Bound::Int(MAX_1E9))))));
    }
    errs.into_result()?;
    Ok(out)
}

/// `_stamp_lead_time_provenance`: a supplied lead time is user-declared.
fn stamp_lead_time(safe: &mut Data, supplied_lead_time: bool) {
    if supplied_lead_time {
        safe.set("lead_time_set_by", V::S(Some("user".into())));
    }
}

fn strip_erp(safe: &mut Data) {
    if let Some(V::S(s)) = safe.get("erp_code").cloned() {
        let cleaned = s.map(|t| py_strip(&t).to_string()).filter(|t| !t.is_empty());
        safe.set("erp_code", V::S(cleaned));
    }
}

// ── supplier_service ─────────────────────────────────────────────────────────

fn shape_percentiles(p80: Option<f64>, p95: Option<f64>, observations: i64) -> (Option<f64>, Option<f64>) {
    if observations < MIN_LEAD_TIME_OBSERVATIONS {
        return (None, None);
    }
    let (Some(a), Some(b)) = (p80, p95) else { return (None, None) };
    if a.is_nan() || b.is_nan() || b <= 0.0 {
        return (None, None);
    }
    let a = a.max(0.0);
    (Some(py_round(a, 1)), Some(py_round(a.max(b), 1)))
}

pub async fn list_suppliers(
    pool: &PgPool,
    tenant: &str,
    q: Option<&str>,
    paging: Option<(i64, i64)>,
) -> Result<Vec<Map<String, Value>>, ApiError> {
    let mut extra = String::new();
    let mut like: Option<String> = None;
    if let Some(q) = q.map(py_strip).filter(|q| !q.is_empty()) {
        extra = " AND (s.name ILIKE $3 OR s.phone ILIKE $3 OR s.email ILIKE $3)".into();
        like = Some(format!("%{q}%"));
    }
    let page = if paging.is_some() {
        let n = if like.is_some() { 4 } else { 3 };
        format!(" LIMIT ${n} OFFSET ${}", n + 1)
    } else {
        String::new()
    };
    let sql = format!(
        "SELECT s.*,
                COALESCE(o.n, 0) AS lead_time_observations,
                o.avg_days       AS lead_time_learned_days,
                o.p80_days       AS lead_time_p80_days,
                o.p95_days       AS lead_time_p95_days
           FROM suppliers s
           LEFT JOIN (
               SELECT LOWER(supplier)     AS supplier,
                      COUNT(*)::int       AS n,
                      AVG(lead_time_days)::float8 AS avg_days,
                      (PERCENTILE_CONT(0.8)  WITHIN GROUP (ORDER BY lead_time_days))::float8 AS p80_days,
                      (PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY lead_time_days))::float8 AS p95_days
                 FROM supplier_lead_time_obs
                WHERE tenant_id = $1
                GROUP BY LOWER(supplier)
           ) o ON o.supplier = LOWER(s.name)
          WHERE s.tenant_id = $2 AND s.active = TRUE{extra}
          ORDER BY s.name{page}"
    );
    let mut query = sqlx::query(&sql).bind(tenant).bind(tenant);
    if let Some(l) = &like {
        query = query.bind(l);
    }
    if let Some((limit, offset)) = paging {
        query = query.bind(limit).bind(offset);
    }
    let rows = query.fetch_all(pool).await?;
    let mut out = Vec::with_capacity(rows.len());
    for r in rows.iter() {
        let mut row = row_json(r)?;
        let observations = row.get("lead_time_observations").and_then(Value::as_i64).unwrap_or(0);
        let average = row.get("lead_time_learned_days").and_then(Value::as_f64);
        let usable = average.is_some_and(|a| a > 0.0);
        let p80 = row.get("lead_time_p80_days").and_then(Value::as_f64);
        let p95 = row.get("lead_time_p95_days").and_then(Value::as_f64);
        row.insert("lead_time_observations".into(), json!(observations));
        row.insert("lead_time_observations_needed".into(), json!(MIN_LEAD_TIME_OBSERVATIONS));
        let learned = match average {
            Some(a) if usable && observations >= MIN_LEAD_TIME_OBSERVATIONS => json!(py_round(a, 1)),
            _ => Value::Null,
        };
        row.insert("lead_time_learned_days".into(), learned);
        let (a, b) = shape_percentiles(p80, p95, observations);
        row.insert("lead_time_p80_days".into(), a.map(|v| json!(v)).unwrap_or(Value::Null));
        row.insert("lead_time_p95_days".into(), b.map(|v| json!(v)).unwrap_or(Value::Null));
        row.insert("lead_time_learned_unusable".into(), json!(observations >= MIN_LEAD_TIME_OBSERVATIONS && !usable));
        out.push(row);
    }
    Ok(out)
}

async fn count_suppliers(pool: &PgPool, tenant: &str, q: Option<&str>) -> Result<i64, ApiError> {
    let n: i64 = match q.map(py_strip).filter(|q| !q.is_empty()) {
        Some(q) => {
            let like = format!("%{q}%");
            sqlx::query_scalar(
                "SELECT COUNT(*) FROM suppliers WHERE tenant_id = $1 AND active = TRUE
                   AND (name ILIKE $2 OR phone ILIKE $2 OR email ILIKE $2)",
            )
            .bind(tenant)
            .bind(like)
            .fetch_one(pool)
            .await?
        }
        None => {
            sqlx::query_scalar("SELECT COUNT(*) FROM suppliers WHERE tenant_id = $1 AND active = TRUE")
                .bind(tenant)
                .fetch_one(pool)
                .await?
        }
    };
    Ok(n)
}

pub async fn get_supplier(pool: &PgPool, tenant: &str, id: &str) -> Result<Option<Map<String, Value>>, ApiError> {
    let row = sqlx::query("SELECT * FROM suppliers WHERE tenant_id = $1 AND id = $2 AND active = TRUE")
        .bind(tenant)
        .bind(id)
        .fetch_optional(pool)
        .await?;
    Ok(row.map(|r| row_json(&r)).transpose()?)
}

/// `assert_name_available`: 409 naming the row in the way, case-insensitively.
async fn assert_name_available(pool: &PgPool, tenant: &str, name: Option<&str>, exclude_id: Option<&str>) -> Result<(), ApiError> {
    let Some(name) = name.filter(|n| !n.is_empty()) else { return Ok(()) };
    let row = sqlx::query(
        "SELECT * FROM suppliers WHERE tenant_id = $1 AND LOWER(name) = LOWER($2)
          ORDER BY COALESCE(active, TRUE) DESC LIMIT 1",
    )
    .bind(tenant)
    .bind(py_strip(name))
    .fetch_optional(pool)
    .await?;
    let Some(row) = row else { return Ok(()) };
    let existing = row_json(&row)?;
    let id = existing.get("id").and_then(Value::as_str).unwrap_or_default();
    if exclude_id.is_some_and(|x| x == id) {
        return Ok(());
    }
    let found_name = existing.get("name").cloned().unwrap_or(Value::Null);
    if existing.get("active") == Some(&Value::Bool(false)) {
        return Err(ApiError::app(
            "supplier_name_taken_by_deactivated",
            "A deactivated supplier is already registered under this name",
            409,
            json!({"name": found_name, "supplier_id": id}),
        ));
    }
    Err(ApiError::app(
        "supplier_name_taken",
        "A supplier is already registered under this name",
        409,
        json!({"name": found_name}),
    ))
}

fn is_unique_violation(e: &sqlx::Error) -> bool {
    matches!(e, sqlx::Error::Database(d) if d.code().as_deref() == Some("23505"))
}

fn name_of(data: &Data) -> Option<String> {
    match data.get("name") {
        Some(V::S(Some(s))) => Some(s.clone()),
        _ => None,
    }
}

async fn create_supplier(pool: &PgPool, tenant: &str, data: Data) -> Result<Map<String, Value>, ApiError> {
    let supplied_lead = matches!(data.get("lead_time_days"), Some(v) if !v.is_null());
    let mut safe = data.clone();
    stamp_lead_time(&mut safe, supplied_lead);
    strip_erp(&mut safe);
    let name = name_of(&safe);
    assert_name_available(pool, tenant, name.as_deref(), None).await?;

    let cols: Vec<&str> = safe.0.iter().map(|(k, _)| *k).collect();
    let phs: Vec<String> = (2..2 + cols.len()).map(|n| format!("${n}")).collect();
    let sql = format!("INSERT INTO suppliers (tenant_id, {}) VALUES ($1, {}) RETURNING *", cols.join(", "), phs.join(", "));
    let mut q = sqlx::query(&sql).bind(tenant);
    for (_, v) in &safe.0 {
        q = bind_v(q, v);
    }
    match q.fetch_one(pool).await {
        Ok(row) => Ok(row_json(&row)?),
        Err(e) => {
            // The pre-check loses to a concurrent insert of the same name: say so.
            if is_unique_violation(&e) {
                assert_name_available(pool, tenant, name.as_deref(), None).await?;
            }
            Err(e.into())
        }
    }
}

async fn update_supplier(pool: &PgPool, tenant: &str, id: &str, data: Data) -> Result<Option<Map<String, Value>>, ApiError> {
    let supplied_lead = matches!(data.get("lead_time_days"), Some(v) if !v.is_null());
    let mut safe = data.clone();
    stamp_lead_time(&mut safe, supplied_lead);
    if matches!(safe.get("lead_time_days"), Some(v) if v.is_null()) {
        // Nobody declares a lead time any more: back to the column default with
        // no author, and only a declared one is undone.
        safe.remove("lead_time_days");
        let current = get_supplier(pool, tenant, id).await?;
        let declared = current
            .as_ref()
            .and_then(|c| c.get("lead_time_set_by"))
            .is_some_and(|v| crate::pycompat::truthy(v));
        if declared {
            safe.set("lead_time_days", V::I(Some(DEFAULT_LEAD_TIME_DAYS)));
            safe.set("lead_time_set_by", V::S(None));
        }
    }
    strip_erp(&mut safe);
    if safe.0.is_empty() {
        return get_supplier(pool, tenant, id).await;
    }
    if let Some(name) = name_of(&safe).filter(|n| !n.is_empty()) {
        assert_name_available(pool, tenant, Some(&name), Some(id)).await?;
    }
    let sets: Vec<String> = safe.0.iter().enumerate().map(|(n, (k, _))| format!("{k} = ${}", n + 1)).collect();
    let n = safe.0.len();
    let sql = format!(
        "UPDATE suppliers SET {} WHERE tenant_id = ${} AND id = ${} AND active = TRUE RETURNING *",
        sets.join(", "),
        n + 1,
        n + 2
    );
    let mut q = sqlx::query(&sql);
    for (_, v) in &safe.0 {
        q = bind_v(q, v);
    }
    let row = q.bind(tenant).bind(id).fetch_optional(pool).await?;
    Ok(row.map(|r| row_json(&r)).transpose()?)
}

// ── handlers ─────────────────────────────────────────────────────────────────

async fn reader(state: &AppState, actors: &RequestActors, headers: &HeaderMap) -> Result<CurrentUser, ApiError> {
    auth::current_user(state, headers, READ, actors).await
}

/// Body read, then the guard chain, like FastAPI: a malformed body is refused
/// before authentication, field validation after it.
async fn writer(
    state: &AppState,
    actors: &RequestActors,
    headers: &HeaderMap,
    bytes: &Bytes,
    wants_body: bool,
) -> Result<(CurrentUser, Option<Map<String, Value>>), ApiError> {
    let raw = if wants_body {
        let ct = headers.get(axum::http::header::CONTENT_TYPE).and_then(|v| v.to_str().ok());
        Some(validation::read_body(ct, bytes)?)
    } else {
        None
    };
    let user = auth::current_user(state, headers, WRITE, actors).await?;
    auth::require_analyst_or_above(state, &user).await?;
    let obj = match raw {
        Some(b) => Some(body_object(&b)?),
        None => None,
    };
    Ok((user, obj))
}

pub async fn list(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let user = reader(&state, &actors, &headers).await?;
    let rows = list_suppliers(&state.pool, &user.tenant_id, None, None).await?;
    Ok(ok(Value::Array(rows.into_iter().map(Value::Object).collect())))
}

pub async fn page(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    RawQuery(raw): RawQuery,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let user = reader(&state, &actors, &headers).await?;
    let qp = QueryParams::parse(raw.as_deref());
    let mut errs = Errors::default();
    let limit = qp.int(&mut errs, "limit", 50, Some(1), Some(200));
    let offset = qp.int(&mut errs, "offset", 0, Some(0), None);
    let q = qp.get("q").map(str::to_string);
    if let Some(v) = &q {
        if v.chars().count() > 100 {
            errs.push("string_too_long", &[json!("query"), json!("q")],
                "String should have at most 100 characters".into(), &Value::String(v.clone()),
                Some(json!({"max_length": 100})));
        }
    }
    errs.into_result()?;
    let (limit, offset) = (sql_int(limit)?, sql_int(offset)?);
    let items = list_suppliers(&state.pool, &user.tenant_id, q.as_deref(), Some((limit, offset))).await?;
    let total = count_suppliers(&state.pool, &user.tenant_id, q.as_deref()).await?;
    Ok(ok(json!({
        "items": items.into_iter().map(Value::Object).collect::<Vec<_>>(),
        "total": total, "limit": limit, "offset": offset,
    })))
}

pub async fn create(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<(StatusCode, Json<Value>), ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, &bytes, true).await?;
    let fields = parse_supplier_body(&obj.ok_or_else(ApiError::internal)?, false)?;
    // `model_dump(exclude_none=True)`: the two defaulted ints are always there.
    let mut data = Data::default();
    for (k, f) in fields {
        match (k, f) {
            (_, Field::Value(v)) => data.set(k, v),
            ("lead_time_std", Field::Absent) => data.set(k, V::I(Some(3))),
            ("review_period_days", Field::Absent) => data.set(k, V::I(Some(0))),
            _ => {}
        }
    }
    // `_with_derived_credit_days`: credit days come from the text unless sent.
    if data.get("payment_terms_days").is_none() {
        if let Some(V::S(Some(terms))) = data.get("payment_terms").cloned() {
            if !terms.is_empty() {
                if let Some(days) = parse_payment_terms_days(Some(&terms)) {
                    data.set("payment_terms_days", V::I(Some(days as i32)));
                }
            }
        }
    }
    let row = create_supplier(&state.pool, &user.tenant_id, data).await?;
    Ok((StatusCode::CREATED, ok(Value::Object(row))))
}

pub async fn patch(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(supplier_id): Path<String>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, &bytes, true).await?;
    patch_one(&state, &user, &supplier_id, obj.ok_or_else(ApiError::internal)?).await
}

/// `PATCH /suppliers/page` and friends: the literal routes of the GET-only
/// handlers still answer a PATCH / DELETE as the `{supplier_id}` route does.
pub async fn patch_literal(
    state: State<AppState>,
    actors: Extension<RequestActors>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    patch(state, actors, Path("page".to_string()), headers, bytes).await
}

pub async fn delete_literal(
    state: State<AppState>,
    actors: Extension<RequestActors>,
    headers: HeaderMap,
) -> Result<StatusCode, ApiError> {
    delete(state, actors, Path("page".to_string()), headers).await
}

async fn patch_one(state: &AppState, user: &CurrentUser, supplier_id: &str, obj: Map<String, Value>) -> Result<Json<Value>, ApiError> {
    let fields = parse_supplier_body(&obj, true)?;
    // A field left out stays; one sent as null is emptied only where empty means something.
    let mut data = Data::default();
    for (k, f) in fields {
        match f {
            Field::Value(v) => data.set(k, v),
            Field::Null if CLEARABLE.contains(&k) => data.set(
                k,
                match k {
                    "payment_terms_days" | "lead_time_days" => V::I(None),
                    _ => V::S(None),
                },
            ),
            _ => {}
        }
    }
    if data.get("payment_terms").is_some() && data.get("payment_terms_days").is_none() {
        // New terms never keep the old terms' credit days.
        let days = match data.get("payment_terms") {
            Some(V::S(Some(t))) if !t.is_empty() => parse_payment_terms_days(Some(t)).map(|d| d as i32),
            _ => None,
        };
        data.set("payment_terms_days", V::I(days));
    }
    match update_supplier(&state.pool, &user.tenant_id, supplier_id, data).await? {
        Some(row) => Ok(ok(Value::Object(row))),
        None => Err(supplier_not_found()),
    }
}

pub async fn delete(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(supplier_id): Path<String>,
    headers: HeaderMap,
) -> Result<StatusCode, ApiError> {
    let (user, _) = writer(&state, &actors, &headers, &Bytes::new(), false).await?;
    if get_supplier(&state.pool, &user.tenant_id, &supplier_id).await?.is_none() {
        return Err(supplier_not_found());
    }
    sqlx::query("UPDATE suppliers SET active = FALSE WHERE tenant_id = $1 AND id = $2")
        .bind(&user.tenant_id)
        .bind(&supplier_id)
        .execute(&state.pool)
        .await?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn reactivate(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(supplier_id): Path<String>,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let (user, _) = writer(&state, &actors, &headers, &Bytes::new(), false).await?;
    let tenant = &user.tenant_id;
    let row = sqlx::query("SELECT * FROM suppliers WHERE tenant_id = $1 AND id = $2")
        .bind(tenant)
        .bind(&supplier_id)
        .fetch_optional(&state.pool)
        .await?;
    let Some(row) = row else { return Err(supplier_not_found()) };
    let current = row_json(&row)?;
    if current.get("active") != Some(&Value::Bool(false)) {
        return Ok(ok(Value::Object(current)));
    }
    let row = sqlx::query("UPDATE suppliers SET active = TRUE WHERE tenant_id = $1 AND id = $2 RETURNING *")
        .bind(tenant)
        .bind(&supplier_id)
        .fetch_optional(&state.pool)
        .await?;
    match row {
        Some(r) => Ok(ok(Value::Object(row_json(&r)?))),
        None => Err(supplier_not_found()),
    }
}

// ── SKU links ────────────────────────────────────────────────────────────────

/// `_PRIMARY_ORDER`, then the name as a display tie-break.
async fn get_sku_suppliers(pool: &PgPool, tenant: &str, sku: &str) -> Result<Vec<Map<String, Value>>, ApiError> {
    let rows = sqlx::query(
        "SELECT ss.id, ss.sku, ss.supplier_id, ss.is_primary, ss.unit_cost, ss.currency, ss.moq,
                ss.lead_time_days, ss.notes, ss.created_at,
                s.name AS supplier_name, s.email AS supplier_email, s.phone AS supplier_phone,
                COALESCE(ss.lead_time_days, s.lead_time_days) AS effective_lead_time
           FROM sku_suppliers ss
           JOIN suppliers s ON s.id = ss.supplier_id
          WHERE ss.tenant_id = $1 AND ss.sku = $2 AND s.active = TRUE
          ORDER BY ss.is_primary DESC, ss.created_at ASC, ss.supplier_id ASC, s.name",
    )
    .bind(tenant)
    .bind(sku)
    .fetch_all(pool)
    .await?;
    Ok(rows.iter().map(row_json).collect::<Result<_, _>>()?)
}

pub async fn sku_suppliers(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(sku): Path<String>,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let user = reader(&state, &actors, &headers).await?;
    let rows = get_sku_suppliers(&state.pool, &user.tenant_id, &sku).await?;
    Ok(ok(Value::Array(rows.into_iter().map(Value::Object).collect())))
}

pub async fn assign(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path((sku, supplier_id)): Path<(String, String)>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, &bytes, true).await?;
    let obj = obj.ok_or_else(ApiError::internal)?;
    // SkuSupplierUpsert, in field order.
    let mut errs = Errors::default();
    let p = [json!("body")];
    let is_primary = bool_field(&mut errs, &obj, &p, "is_primary", false);
    let unit_cost = float_field(&mut errs, &obj, &p, "unit_cost", false, true, None, None);
    let cur_rules = StrRules { min_length: None, max_length: Some(8), pattern: None };
    let currency = str_field(&mut errs, &obj, &p, "currency", false, true, &cur_rules);
    let moq = float_ge(&mut errs, &obj, &p, "moq", false, false, Some(Bound::Int(1)), None);
    let lead = int_field(&mut errs, &obj, &p, "lead_time_days", false, true, Some(1), Some(365));
    let notes = str_field(&mut errs, &obj, &p, "notes", false, true, &NO_STR_RULES);
    errs.into_result()?;

    let tenant = user.tenant_id.as_str();
    if get_supplier(&state.pool, tenant, &supplier_id).await?.is_none() {
        return Err(supplier_not_found());
    }
    let mut data = Data::default();
    data.set("is_primary", V::B(Some(match is_primary { Field::Value(b) => b, _ => true })));
    if let Field::Value(c) = unit_cost { data.set("unit_cost", V::F(Some(c))); }
    if let Field::Value(raw) = currency {
        // `clean_line_currency`: the company's own currency is stored as NULL.
        let code = py_strip(&raw).to_uppercase();
        let cleaned = if code.is_empty() {
            None
        } else {
            if !is_supported(&code) {
                return Err(ApiError::app(
                    "currency_not_supported",
                    format!("Currency '{code}' is not supported."),
                    400,
                    json!({"code": code, "supported": sorted_codes()}),
                ));
            }
            let base = currency_code_of(&state.pool, tenant).await?;
            if code == base { None } else { Some(code) }
        };
        data.set("currency", V::S(cleaned));
    }
    data.set("moq", V::F(Some(match moq { Field::Value(m) => m, _ => 1.0 })));
    if let Field::Value(l) = lead { data.set("lead_time_days", V::I(Some(l as i32))); }
    if let Field::Value(n) = notes { data.set("notes", V::S(Some(n))); }

    // upsert_sku_supplier: demote the other primaries and write, one transaction.
    let upd: Vec<String> = data.0.iter().map(|(k, _)| format!("{k} = EXCLUDED.{k}")).collect();
    let cols: Vec<&str> = data.0.iter().map(|(k, _)| *k).collect();
    let phs: Vec<String> = (4..4 + cols.len()).map(|n| format!("${n}")).collect();
    let sql = format!(
        "INSERT INTO sku_suppliers (tenant_id, sku, supplier_id, {}) VALUES ($1, $2, $3, {})
         ON CONFLICT (tenant_id, sku, supplier_id) DO UPDATE SET {} RETURNING *",
        cols.join(", "), phs.join(", "), upd.join(", ")
    );
    let mut tx = state.pool.begin().await?;
    if matches!(data.get("is_primary"), Some(V::B(Some(true)))) {
        sqlx::query(
            "UPDATE sku_suppliers SET is_primary = FALSE
              WHERE tenant_id = $1 AND sku = $2 AND supplier_id <> $3 AND is_primary = TRUE",
        )
        .bind(tenant)
        .bind(&sku)
        .bind(&supplier_id)
        .execute(&mut *tx)
        .await?;
    }
    let mut q = sqlx::query(&sql).bind(tenant).bind(&sku).bind(&supplier_id);
    for (_, v) in &data.0 {
        q = bind_v(q, v);
    }
    let raw_row = q.fetch_one(&mut *tx).await?;
    tx.commit().await?;
    let rows = get_sku_suppliers(&state.pool, tenant, &sku).await?;
    let found = rows.into_iter().find(|r| r.get("supplier_id").and_then(Value::as_str) == Some(supplier_id.as_str()));
    let row = match found {
        Some(r) => r,
        None => row_json(&raw_row)?,
    };
    Ok(ok(Value::Object(row)))
}

pub async fn remove(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path((sku, supplier_id)): Path<(String, String)>,
    headers: HeaderMap,
) -> Result<StatusCode, ApiError> {
    let (user, _) = writer(&state, &actors, &headers, &Bytes::new(), false).await?;
    sqlx::query("DELETE FROM sku_suppliers WHERE tenant_id = $1 AND sku = $2 AND supplier_id = $3")
        .bind(&user.tenant_id)
        .bind(&sku)
        .bind(&supplier_id)
        .execute(&state.pool)
        .await?;
    Ok(StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn email_shape_matches_the_python_regex() {
        assert!(email_ok("a@b.co"));
        assert!(email_ok("a.b@x.y.z"));
        assert!(!email_ok("a@b"));
        assert!(!email_ok("a b@c.co"));
        assert!(!email_ok("a@b..co"));
        assert!(!email_ok("a@@b.co"));
        assert!(!email_ok("a,b@c.co"));
    }

    #[test]
    fn percentiles_are_shaped_like_python() {
        assert_eq!(shape_percentiles(Some(5.0), Some(9.0), 2), (None, None));
        assert_eq!(shape_percentiles(Some(5.04), Some(4.0), 3), (Some(5.0), Some(5.0)));
        assert_eq!(shape_percentiles(Some(1.0), Some(0.0), 3), (None, None));
        assert_eq!(shape_percentiles(None, Some(1.0), 3), (None, None));
    }
}
