//! Warehouses and transfer lanes: `GET` / `POST /inventory/warehouses`,
//! `PATCH /inventory/warehouses/{name}` (the manual demand share),
//! `PUT /inventory/warehouses/{name}/legal-entity`, and
//! `GET` / `PUT` / `DELETE /inventory/warehouses/lanes`, from
//! `backend/api/v1/inventory.py`, `warehouse_service.py` and
//! `transfer_lane_service.py`.
//!
//! The Python router has no delete and no "make default" route for a
//! warehouse; there is nothing to port for them. Writes need the company-wide
//! scope (`require_company_wide`); `POST`, `PATCH`, the lanes `PUT`/`DELETE` and
//! the legal-entity `PUT` are in the audit catalogue, the handler's
//! `audit.note` included.

use axum::body::Bytes;
use axum::extract::{Path, RawQuery, State};
use axum::http::{HeaderMap, StatusCode};
use axum::{Extension, Json};
use serde_json::{json, Map, Value};

use crate::audit::{self, Note};
use crate::auth::warehouse_scope::{self, in_scope};
use crate::auth::{self, CurrentUser, Exposure, RequestActors, RouteAuth};
use crate::error::ApiError;
use crate::inventory::scope::filter_rows;
use crate::inventory::validate::{float_ge, int_field};
use crate::inventory::warehouses as wh;
use crate::pycompat::py_strip;
use crate::routes::ok;
use crate::routes::r1::query_params::QueryParams;
use crate::routes::sessions::row_json;
use crate::state::AppState;
use crate::validation::{self, body_object, bool_field, str_field, Bound, Errors, Field, StrRules};

const READ: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: false }, is_mcp: false };
const WRITE: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: true }, is_mcp: false };
const ADMIN_WRITE: RouteAuth = RouteAuth { exposure: Exposure::Internal("admin only: no API key can hold the admin role"), is_mcp: false };

const LEGAL_ENTITY_MAX: usize = 120;

fn wh_not_found(name: &str) -> ApiError {
    // `_svc_error`: a ValueError naming "not found" is a plain 404 sentence.
    ApiError::http(404, format!("Warehouse '{name}' not found"))
}

async fn writer(
    state: &AppState,
    actors: &RequestActors,
    headers: &HeaderMap,
    bytes: Option<&Bytes>,
    admin: bool,
) -> Result<(CurrentUser, Option<Map<String, Value>>), ApiError> {
    let raw = match bytes {
        Some(b) => {
            let ct = headers.get(axum::http::header::CONTENT_TYPE).and_then(|v| v.to_str().ok());
            Some(validation::read_body(ct, b)?)
        }
        None => None,
    };
    let user = auth::current_user(state, headers, if admin { ADMIN_WRITE } else { WRITE }, actors).await?;
    if admin {
        auth::require_role(&user, &["admin"])?;
        // `refuse_suspended_admin_write`: the legal entity is not a write a
        // suspended company keeps, and the refusal comes before the warehouse
        // is looked up (Python's dependency runs before the handler).
        auth::refuse_if_suspended(state, &user).await?;
    } else {
        auth::require_analyst_or_above(state, &user).await?;
    }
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
    let user = auth::current_user(&state, &headers, READ, &actors).await?;
    let rows = sqlx::query("SELECT * FROM warehouses WHERE tenant_id = $1 ORDER BY name")
        .bind(&user.tenant_id)
        .fetch_all(&state.pool)
        .await?;
    let rows: Vec<Map<String, Value>> = rows.iter().map(row_json).collect::<Result<_, _>>()?;
    let sc = warehouse_scope::scope_names(&state.pool, &user).await?;
    Ok(ok(Value::Array(filter_rows(&sc, rows, "name").into_iter().map(Value::Object).collect())))
}

pub async fn create(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<(StatusCode, Json<Value>), ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, Some(&bytes), false).await?;
    let obj = obj.ok_or_else(ApiError::internal)?;
    let mut errs = Errors::default();
    let p = [json!("body")];
    let rules = StrRules { min_length: Some(1), max_length: None, pattern: None };
    let name = str_field(&mut errs, &obj, &p, "name", true, false, &rules);
    let is_default = bool_field(&mut errs, &obj, &p, "is_default", false);
    errs.into_result()?;
    let Field::Value(name) = name else { return Err(ApiError::internal()) };
    let is_default = matches!(is_default, Field::Value(true));

    warehouse_scope::require_company_wide(&state.pool, &user).await?;
    if py_strip(&name).is_empty() {
        return Err(ApiError::app("warehouse_name_required", "Warehouse name is required", 422, json!({})));
    }
    let tenant = user.tenant_id.as_str();
    // Resolve first so a case variant of an existing warehouse is the idempotent
    // re-create it is, not a new location for the ceiling.
    let mut conn = state.pool.acquire().await?;
    let canonical = wh::resolve_canonical_name(&mut conn, tenant, Some(&name)).await?;
    let exists = sqlx::query_scalar::<_, i32>("SELECT 1 FROM warehouses WHERE tenant_id = $1 AND name = $2")
        .bind(tenant)
        .bind(&canonical)
        .fetch_optional(&mut *conn)
        .await?
        .is_some();
    drop(conn);

    let row = if !exists {
        // The write stays inside the lock, or the next caller counts a catalogue
        // that does not include it yet and the ceiling is advisory again.
        let mut tx = state.pool.begin().await?;
        crate::limits::take_tenant_lock(&mut tx, tenant).await?;
        let count = wh::count(&mut tx, tenant).await?;
        crate::limits::enforce_limit(&state.pool, &mut tx, state.settings.testing_mode, tenant, "max_locations", count, 1)
            .await?;
        let row = create_warehouse(&mut tx, tenant, &canonical, is_default).await?;
        tx.commit().await?;
        row
    } else {
        let mut conn = state.pool.acquire().await?;
        create_warehouse(&mut conn, tenant, &canonical, is_default).await?
    };
    let note = Note {
        target_id: Some(canonical.clone()),
        label: Some(canonical.clone()),
        before: None,
        after: Some(json!({"name": canonical, "is_default": is_default})),
    };
    audit::record(&state, &actors, "POST", "/inventory/warehouses", None, note, 201).await;
    Ok((StatusCode::CREATED, ok(Value::Object(row))))
}

/// `warehouse_service.create_warehouse` for a name already resolved: idempotent;
/// the tenant's first warehouse is its default whatever was asked.
async fn create_warehouse(
    conn: &mut sqlx::PgConnection,
    tenant: &str,
    name: &str,
    is_default: bool,
) -> Result<Map<String, Value>, ApiError> {
    let is_default = is_default || wh::count(conn, tenant).await? == 0;
    sqlx::query("INSERT INTO warehouses (tenant_id, name, is_default) VALUES ($1, $2, $3) ON CONFLICT (tenant_id, name) DO NOTHING")
        .bind(tenant)
        .bind(name)
        .bind(is_default)
        .execute(&mut *conn)
        .await?;
    let row = sqlx::query("SELECT * FROM warehouses WHERE tenant_id = $1 AND name = $2")
        .bind(tenant)
        .bind(name)
        .fetch_one(&mut *conn)
        .await?;
    Ok(row_json(&row)?)
}

async fn get_by_name(pool: &sqlx::PgPool, tenant: &str, name: &str) -> Result<Option<Map<String, Value>>, ApiError> {
    let row = sqlx::query("SELECT * FROM warehouses WHERE tenant_id = $1 AND name = $2")
        .bind(tenant)
        .bind(name)
        .fetch_optional(pool)
        .await?;
    Ok(row.map(|r| row_json(&r)).transpose()?)
}

pub async fn patch(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(name): Path<String>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    patch_named(&state, &actors, &name, &headers, &bytes).await
}

/// `PATCH /warehouses/lanes` is the `{name}` route with `name = "lanes"`.
pub async fn patch_lanes_literal(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    patch_named(&state, &actors, "lanes", &headers, &bytes).await
}

async fn patch_named(
    state: &AppState,
    actors: &RequestActors,
    name: &str,
    headers: &HeaderMap,
    bytes: &Bytes,
) -> Result<Json<Value>, ApiError> {
    let (user, obj) = writer(state, actors, headers, Some(bytes), false).await?;
    let obj = obj.ok_or_else(ApiError::internal)?;
    let mut errs = Errors::default();
    let share = float_ge(&mut errs, &obj, &[json!("body")], "demand_share", false, true,
        Some(Bound::Int(0)), Some(Bound::Int(100)));
    errs.into_result()?;
    let share = match share { Field::Value(s) => Some(s), _ => None };

    warehouse_scope::require_company_wide(&state.pool, &user).await?;
    let tenant = user.tenant_id.as_str();
    let previous = get_by_name(&state.pool, tenant, name).await?.unwrap_or_default();
    let row = sqlx::query("UPDATE warehouses SET demand_share = $1 WHERE tenant_id = $2 AND name = $3 RETURNING *")
        .bind(share)
        .bind(tenant)
        .bind(name)
        .fetch_optional(&state.pool)
        .await?;
    let Some(row) = row else { return Err(wh_not_found(name)) };
    let note = Note {
        target_id: None,
        label: Some(name.to_string()),
        before: Some(json!({"demand_share": previous.get("demand_share").cloned().unwrap_or(Value::Null)})),
        after: Some(json!({"demand_share": share})),
    };
    audit::record(state, actors, "PATCH", "/inventory/warehouses/{name}", Some(name), note, 200).await;
    Ok(ok(Value::Object(row_json(&row)?)))
}

pub async fn legal_entity(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(name): Path<String>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, Some(&bytes), true).await?;
    let obj = obj.ok_or_else(ApiError::internal)?;
    let mut errs = Errors::default();
    let rules = StrRules { min_length: None, max_length: Some(LEGAL_ENTITY_MAX * 2), pattern: None };
    let entity = str_field(&mut errs, &obj, &[json!("body")], "legal_entity", false, true, &rules);
    errs.into_result()?;
    let entity = match entity { Field::Value(e) => Some(e), _ => None };

    warehouse_scope::require_company_wide(&state.pool, &user).await?;
    let tenant = user.tenant_id.as_str();
    let previous = get_by_name(&state.pool, tenant, &name).await?.unwrap_or_default();
    // `normalize_entity`: whitespace runs collapse to one space, blank is None.
    let cleaned = entity
        .map(|e| e.split(|c: char| c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)).filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" "))
        .filter(|e| !e.is_empty());
    if cleaned.as_ref().is_some_and(|e| e.chars().count() > LEGAL_ENTITY_MAX) {
        return Err(ApiError::app("warehouse_legal_entity_too_long",
            format!("A legal entity name is at most {LEGAL_ENTITY_MAX} characters"), 422, json!({"max": LEGAL_ENTITY_MAX})));
    }
    let row = sqlx::query("UPDATE warehouses SET legal_entity = $1 WHERE tenant_id = $2 AND name = $3 RETURNING *")
        .bind(&cleaned)
        .bind(tenant)
        .bind(&name)
        .fetch_optional(&state.pool)
        .await?;
    let Some(row) = row else { return Err(wh_not_found(&name)) };
    let row = row_json(&row)?;
    let note = Note {
        target_id: None,
        label: Some(name.clone()),
        before: Some(json!({"legal_entity": previous.get("legal_entity").cloned().unwrap_or(Value::Null)})),
        after: Some(json!({"legal_entity": row.get("legal_entity").cloned().unwrap_or(Value::Null)})),
    };
    audit::record(&state, &actors, "PUT", "/inventory/warehouses/{name}/legal-entity", Some(&name), note, 200).await;
    Ok(ok(Value::Object(row)))
}

// ── Transfer lanes ───────────────────────────────────────────────────────────

pub async fn lanes_list(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let user = auth::current_user(&state, &headers, READ, &actors).await?;
    let rows = sqlx::query("SELECT * FROM transfer_lanes WHERE tenant_id = $1 ORDER BY from_warehouse, to_warehouse")
        .bind(&user.tenant_id)
        .fetch_all(&state.pool)
        .await?;
    let mut rows: Vec<Map<String, Value>> = rows.iter().map(row_json).collect::<Result<_, _>>()?;
    let sc = warehouse_scope::scope_names(&state.pool, &user).await?;
    if sc.is_some() {
        // A lane is visible from either end.
        rows.retain(|l| {
            in_scope(&sc, l.get("from_warehouse").and_then(Value::as_str))
                || in_scope(&sc, l.get("to_warehouse").and_then(Value::as_str))
        });
    }
    Ok(ok(Value::Array(rows.into_iter().map(Value::Object).collect())))
}

pub async fn lane_upsert(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Json<Value>, ApiError> {
    let (user, obj) = writer(&state, &actors, &headers, Some(&bytes), false).await?;
    let obj = obj.ok_or_else(ApiError::internal)?;
    let mut errs = Errors::default();
    let p = [json!("body")];
    let rules = StrRules { min_length: Some(1), max_length: None, pattern: None };
    let from = str_field(&mut errs, &obj, &p, "from_warehouse", true, false, &rules);
    let to = str_field(&mut errs, &obj, &p, "to_warehouse", true, false, &rules);
    let lead = int_field(&mut errs, &obj, &p, "lead_time_days", true, false, Some(0), Some(365));
    let cost = float_ge(&mut errs, &obj, &p, "cost_per_unit", false, false, Some(Bound::Int(0)), None);
    let fixed = float_ge(&mut errs, &obj, &p, "fixed_cost", false, false, Some(Bound::Int(0)), None);
    errs.into_result()?;
    let (Field::Value(from), Field::Value(to), Field::Value(lead)) = (from, to, lead) else {
        return Err(ApiError::internal());
    };
    let cost = match cost { Field::Value(c) => c, _ => 0.0 };
    let fixed = match fixed { Field::Value(c) => c, _ => 0.0 };

    warehouse_scope::require_company_wide(&state.pool, &user).await?;
    let tenant = user.tenant_id.as_str();
    let mut conn = state.pool.acquire().await?;
    let from = wh::resolve_canonical_name(&mut conn, tenant, Some(&from)).await?;
    let to = wh::resolve_canonical_name(&mut conn, tenant, Some(&to)).await?;
    if from == to {
        return Err(ApiError::http(422, "Origin and destination warehouses must differ"));
    }
    for name in [&from, &to] {
        if !wh::exists(&mut conn, tenant, name).await? {
            return Err(wh_not_found(name));
        }
    }
    let row = sqlx::query(
        "INSERT INTO transfer_lanes (tenant_id, from_warehouse, to_warehouse, lead_time_days, cost_per_unit, fixed_cost)
         VALUES ($1, $2, $3, $4, $5, $6)
         ON CONFLICT (tenant_id, from_warehouse, to_warehouse) DO UPDATE
             SET lead_time_days = EXCLUDED.lead_time_days,
                 cost_per_unit  = EXCLUDED.cost_per_unit,
                 fixed_cost     = EXCLUDED.fixed_cost
         RETURNING *",
    )
    .bind(tenant)
    .bind(&from)
    .bind(&to)
    .bind(lead as i32)
    .bind(cost)
    .bind(fixed)
    .fetch_one(&mut *conn)
    .await?;
    drop(conn);
    tracing::info!("[lane] upsert tenant={tenant} {from}->{to} days={lead} unit={cost} fixed={fixed}");
    audit::record(&state, &actors, "PUT", "/inventory/warehouses/lanes", None, Note::default(), 200).await;
    Ok(ok(Value::Object(row_json(&row)?)))
}

pub async fn lane_delete(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    RawQuery(raw): RawQuery,
    headers: HeaderMap,
) -> Result<StatusCode, ApiError> {
    let (user, _) = writer(&state, &actors, &headers, None, false).await?;
    let q = QueryParams::parse(raw.as_deref());
    let mut errs = Errors::default();
    let mut names = Vec::new();
    for key in ["from_warehouse", "to_warehouse"] {
        let at = [json!("query"), json!(key)];
        match q.get(key) {
            None => errs.push("missing", &at, "Field required".into(), &Value::Null, None),
            Some("") => errs.push("string_too_short", &at, "String should have at least 1 character".into(),
                &json!(""), Some(json!({"min_length": 1}))),
            Some(v) => names.push(v.to_string()),
        }
    }
    errs.into_result()?;
    warehouse_scope::require_company_wide(&state.pool, &user).await?;
    let deleted = sqlx::query(
        "DELETE FROM transfer_lanes WHERE tenant_id = $1 AND from_warehouse = $2 AND to_warehouse = $3",
    )
    .bind(&user.tenant_id)
    .bind(&names[0])
    .bind(&names[1])
    .execute(&state.pool)
    .await?
    .rows_affected();
    if deleted == 0 {
        return Err(ApiError::app("transfer_lane_not_found", "Transfer lane not found", 404, json!({})));
    }
    audit::record(&state, &actors, "DELETE", "/inventory/warehouses/lanes", None, Note::default(), 204).await;
    Ok(StatusCode::NO_CONTENT)
}
