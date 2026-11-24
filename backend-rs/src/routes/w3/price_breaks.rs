//! Supplier price breaks: `GET /inventory/price-breaks`,
//! `POST /inventory/suppliers/{supplier_id}/price-breaks`,
//! `DELETE /inventory/price-breaks/{price_break_id}`, from
//! `backend/api/v1/inventory.py` and `backend/inventory/price_break_service.py`.
//! `POST /inventory/price-breaks/evaluate` reads the semaforo and stays Python.
//!
//! No activity event and no audit row in Python for any of the three.

use axum::body::Bytes;
use axum::extract::{Path, RawQuery, State};
use axum::http::{HeaderMap, StatusCode};
use axum::{Extension, Json};
use serde_json::{json, Map, Value};

use crate::auth::{self, Exposure, RequestActors, RouteAuth};
use crate::error::ApiError;
use crate::inventory::validate::float_ge;
use crate::routes::ok;
use crate::routes::sessions::row_json;
use crate::routes::w3::suppliers::{get_supplier, supplier_not_found};
use crate::state::AppState;
use crate::validation::{self, body_object, float_field, str_field, Bound, Errors, Field, StrRules, NO_STR_RULES};

const READ: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: false }, is_mcp: false };
const WRITE: RouteAuth = RouteAuth { exposure: Exposure::Exposed { write: true }, is_mcp: false };

pub async fn list(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    RawQuery(raw): RawQuery,
    headers: HeaderMap,
) -> Result<Json<Value>, ApiError> {
    let user = auth::current_user(&state, &headers, READ, &actors).await?;
    let q = crate::routes::r1::query_params::QueryParams::parse(raw.as_deref());
    let supplier_id = q.get("supplier_id").filter(|v| !v.is_empty());
    let sku = q.get("sku").filter(|v| !v.is_empty());
    let mut sql = String::from(
        "SELECT pb.id, pb.supplier_id, pb.sku, pb.min_qty, pb.unit_price, pb.notes, pb.created_at,
                s.name AS supplier_name
           FROM supplier_price_breaks pb
           JOIN suppliers s ON s.id = pb.supplier_id
          WHERE pb.tenant_id = $1 AND s.active = TRUE",
    );
    let mut n = 1;
    if supplier_id.is_some() { n += 1; sql.push_str(&format!(" AND pb.supplier_id = ${n}")); }
    if sku.is_some() { n += 1; sql.push_str(&format!(" AND pb.sku = ${n}")); }
    sql.push_str(" ORDER BY pb.sku, pb.min_qty");
    let mut query = sqlx::query(&sql).bind(&user.tenant_id);
    if let Some(v) = supplier_id { query = query.bind(v.to_string()); }
    if let Some(v) = sku { query = query.bind(v.to_string()); }
    let rows = query.fetch_all(&state.pool).await?;
    let rows: Vec<Map<String, Value>> = rows.iter().map(row_json).collect::<Result<_, _>>()?;
    Ok(ok(Value::Array(rows.into_iter().map(Value::Object).collect())))
}

pub async fn upsert(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(supplier_id): Path<String>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<(StatusCode, Json<Value>), ApiError> {
    let ct = headers.get(axum::http::header::CONTENT_TYPE).and_then(|v| v.to_str().ok());
    let raw = validation::read_body(ct, &bytes)?;
    let user = auth::current_user(&state, &headers, WRITE, &actors).await?;
    auth::require_analyst_or_above(&state, &user).await?;
    let obj = body_object(&raw)?;
    let mut errs = Errors::default();
    let p = [json!("body")];
    let sku_rules = StrRules { min_length: Some(1), max_length: None, pattern: None };
    let sku = str_field(&mut errs, &obj, &p, "sku", true, false, &sku_rules);
    let min_qty = float_field(&mut errs, &obj, &p, "min_qty", true, false, Some(Bound::Int(0)), None);
    let unit_price = float_ge(&mut errs, &obj, &p, "unit_price", true, false, Some(Bound::Int(0)), None);
    let notes = str_field(&mut errs, &obj, &p, "notes", false, true, &NO_STR_RULES);
    errs.into_result()?;
    let (Field::Value(sku), Field::Value(min_qty), Field::Value(unit_price)) = (sku, min_qty, unit_price) else {
        return Err(ApiError::internal());
    };
    let notes = match notes { Field::Value(n) => Some(n), _ => None };

    let tenant = user.tenant_id.as_str();
    if get_supplier(&state.pool, tenant, &supplier_id).await?.is_none() {
        return Err(supplier_not_found());
    }
    let row = sqlx::query(
        "INSERT INTO supplier_price_breaks (tenant_id, supplier_id, sku, min_qty, unit_price, notes)
         VALUES ($1, $2, $3, $4, $5, $6)
         ON CONFLICT (tenant_id, supplier_id, sku, min_qty) DO UPDATE
             SET unit_price = EXCLUDED.unit_price, notes = EXCLUDED.notes
         RETURNING *",
    )
    .bind(tenant)
    .bind(&supplier_id)
    .bind(&sku)
    .bind(min_qty)
    .bind(unit_price)
    .bind(&notes)
    .fetch_one(&state.pool)
    .await?;
    Ok((StatusCode::CREATED, ok(Value::Object(row_json(&row)?))))
}

pub async fn delete(
    State(state): State<AppState>,
    Extension(actors): Extension<RequestActors>,
    Path(price_break_id): Path<String>,
    headers: HeaderMap,
) -> Result<StatusCode, ApiError> {
    let user = auth::current_user(&state, &headers, WRITE, &actors).await?;
    auth::require_analyst_or_above(&state, &user).await?;
    let tenant = user.tenant_id.as_str();
    let found: Option<(String,)> = sqlx::query_as("SELECT id FROM supplier_price_breaks WHERE tenant_id = $1 AND id = $2")
        .bind(tenant)
        .bind(&price_break_id)
        .fetch_optional(&state.pool)
        .await?;
    if found.is_none() {
        return Err(ApiError::app("price_break_not_found", "Price break not found", 404, json!({})));
    }
    sqlx::query("DELETE FROM supplier_price_breaks WHERE tenant_id = $1 AND id = $2")
        .bind(tenant)
        .bind(&price_break_id)
        .execute(&state.pool)
        .await?;
    Ok(StatusCode::NO_CONTENT)
}
