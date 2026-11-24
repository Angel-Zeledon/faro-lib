//! Wave 3, the inventory hub. One router for every route moved in this wave,
//! so `routes/mod.rs` needs a single `.merge(w3::router())` and a merge with
//! other waves stays a one-line conflict at worst.
//!
//! What moved: stock rows (`stock`), physical counts (`stock_counts`),
//! reception reversals (`reversals`). What did not, and why, is in
//! docs/rust-migration.md section "Wave 3".

pub mod price_breaks;
pub mod receive;
pub mod reversals;
pub mod shrinkage;
pub mod stock;
pub mod stock_counts;
pub mod suppliers;
pub mod warehouses;
pub mod transfers;

#[allow(unused_imports)]
use axum::routing::{delete, get, patch, post, put};
use axum::Router;

use crate::state::AppState;

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/api/v1/inventory/stock", get(stock::list))
        .route("/api/v1/inventory/stock/page", get(stock::page))
        .route("/api/v1/inventory/stock/lookup", get(stock::lookup_route))
        .route(
            "/api/v1/inventory/stock/{sku}",
            get(stock::get_one).put(stock::put).patch(stock::patch).delete(stock::delete),
        )
        .route("/api/v1/inventory/stock-counts", post(stock_counts::create).get(stock_counts::list))
        .route("/api/v1/inventory/stock-counts/{count_id}", get(stock_counts::get_one))
        .route("/api/v1/inventory/stock-counts/{count_id}/lines", put(stock_counts::upsert_line))
        .route("/api/v1/inventory/stock-counts/{count_id}/lines/{sku}", delete(stock_counts::delete_line))
        .route("/api/v1/inventory/stock-counts/{count_id}/close", post(stock_counts::close))
        .route("/api/v1/inventory/stock-counts/{count_id}/preview", get(stock_counts::preview))
        .route("/api/v1/inventory/stock-counts/{count_id}/apply", post(stock_counts::apply))
        .route("/api/v1/inventory/stock-counts/{count_id}/cancel", post(stock_counts::cancel))
        .route("/api/v1/inventory/po/{po_log_id}/unreceive", post(reversals::unreceive))
        .route("/api/v1/inventory/po/{po_log_id}/unsend", post(reversals::unsend))
        // Wave 3b: PO reception, transfers, shrinkage.
        .route("/api/v1/inventory/po/{po_log_id}/items", get(receive::items))
        .route("/api/v1/inventory/po/{po_log_id}/receive", post(receive::receive))
        .route("/api/v1/inventory/transfers", post(transfers::create).get(transfers::list))
        .route("/api/v1/inventory/transfers/{transfer_id}/receive", post(transfers::receive))
        .route("/api/v1/inventory/transfers/{transfer_id}/cancel", post(transfers::cancel))
        .route("/api/v1/inventory/transfers/{transfer_id}/close", post(transfers::close))
        .route("/api/v1/inventory/transfers/{transfer_id}/approve", post(transfers::approve))
        .route("/api/v1/inventory/transfers/{transfer_id}/reject", post(transfers::reject))
        .route("/api/v1/inventory/transfers/{transfer_id}/reverse", post(transfers::reverse))
        .route("/api/v1/inventory/shrinkage", post(shrinkage::create).get(shrinkage::list))
        .route("/api/v1/inventory/shrinkage/reasons", get(shrinkage::reasons))
        // Suppliers (group 1 of the second pass). `/suppliers/page` also answers a
        // PATCH / DELETE as the `{supplier_id}` route does in Python.
        .route("/api/v1/inventory/suppliers", get(suppliers::list).post(suppliers::create))
        .route(
            "/api/v1/inventory/suppliers/page",
            get(suppliers::page).patch(suppliers::patch_literal).delete(suppliers::delete_literal),
        )
        .route("/api/v1/inventory/suppliers/{supplier_id}", patch(suppliers::patch).delete(suppliers::delete))
        .route("/api/v1/inventory/suppliers/{supplier_id}/reactivate", post(suppliers::reactivate))
        .route("/api/v1/inventory/suppliers/{supplier_id}/price-breaks", post(price_breaks::upsert))
        .route("/api/v1/inventory/price-breaks", get(price_breaks::list))
        .route("/api/v1/inventory/price-breaks/{price_break_id}", delete(price_breaks::delete))
        // Warehouses and transfer lanes. `/warehouses/lanes` also answers a PATCH
        // as the `{name}` route does in Python.
        .route("/api/v1/inventory/warehouses", get(warehouses::list).post(warehouses::create))
        .route(
            "/api/v1/inventory/warehouses/lanes",
            get(warehouses::lanes_list)
                .put(warehouses::lane_upsert)
                .delete(warehouses::lane_delete)
                .patch(warehouses::patch_lanes_literal),
        )
        .route("/api/v1/inventory/warehouses/{name}", patch(warehouses::patch))
        .route("/api/v1/inventory/warehouses/{name}/legal-entity", put(warehouses::legal_entity))
        .route("/api/v1/inventory/stock/{sku}/suppliers", get(suppliers::sku_suppliers))
        .route(
            "/api/v1/inventory/stock/{sku}/suppliers/{supplier_id}",
            put(suppliers::assign).delete(suppliers::remove),
        )
}
