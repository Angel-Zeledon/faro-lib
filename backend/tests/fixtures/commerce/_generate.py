"""Writes the contract fixtures. Run once; the JSON files are what the tests read.

Every fixture has `_source` (the documentation page it follows) and `_provenance`
(what in it is the documentation's own example, and what we derived from the
documented schema to exercise an edge case). Nothing here was captured from a
live store.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent

SHOPIFY_ORDERS_DOC = "https://shopify.dev/docs/api/admin-graphql/latest/queries/orders"
SHOPIFY_STOCK_DOC = "https://shopify.dev/docs/api/admin-graphql/latest/queries/inventoryItems"
SHOPIFY_RATE_DOC = "https://shopify.dev/docs/apps/build/apis/graphql-admin/rate-limits"
ML_ORDERS_DOC = "https://developers.mercadolibre.com.ar/en_us/manage-sales"
ML_AUTH_DOC = "https://developers.mercadolibre.com.ar/en_us/authentication-and-authorization"
ML_ITEMS_DOC = "https://developers.mercadolibre.com.ar/en_us/items-and-searches"
TN_ORDER_DOC = "https://tiendanube.github.io/api-documentation/resources/order"
TN_VARIANT_DOC = "https://tiendanube.github.io/api-documentation/resources/product-variant"
TN_AUTH_DOC = "https://tiendanube.github.io/api-documentation/authentication"
TN_INTRO_DOC = "https://tiendanube.github.io/api-documentation/intro"

NOT_FETCHED = ("The vendor's developer site refused automated fetches (HTTP 403) when this fixture was written: "
               "the shape follows the documented field names recalled from the reference, NOT a captured or "
               "re-read payload. The first real connection is the verification.")


def write(name, source, provenance, body, **extra):
    doc = {"_source": source, "_provenance": provenance, **extra, "body": body}
    (HERE / name).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def sline(name, qty, sku, price="10.00"):
    return {"id": f"gid://shopify/LineItem/{abs(hash((name, sku))) % 10**8}", "name": name, "quantity": qty,
            "sku": sku, "originalUnitPriceSet": {"shopMoney": {"amount": price}}}


# ── Shopify ──────────────────────────────────────────────────────────────────
write("shopify_orders_page1.json", SHOPIFY_ORDERS_DOC,
      "Order #2000 (id, name, createdAt, line 'Draft - 151cm' quantity 10 sku 'draft-151') is the documentation's "
      "own example. The cancelled order, the SKU-less line and the paginated line list are derived by us from the "
      "documented schema (cancelledAt, sku nullable, lineItems connection with pageInfo).",
      {"data": {"orders": {
          "pageInfo": {"hasNextPage": True, "endCursor": "CURSOR-1"},
          "nodes": [
              {"id": "gid://shopify/Order/158040885", "name": "#2000", "createdAt": "2024-01-01T00:00:00Z",
               "cancelledAt": None, "lineItems": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [
                   {"id": "gid://shopify/LineItem/1", "name": "Draft - 151cm", "quantity": 10, "sku": "draft-151",
                    "originalUnitPriceSet": {"shopMoney": {"amount": "12.50"}}},
                   {"id": "gid://shopify/LineItem/2", "name": "Custom engraving", "quantity": 1, "sku": None,
                    "originalUnitPriceSet": {"shopMoney": {"amount": "5.00"}}}]}},
              {"id": "gid://shopify/Order/158040886", "name": "#2001", "createdAt": "2024-01-02T10:00:00Z",
               "cancelledAt": "2024-01-02T12:00:00Z", "lineItems": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [
                   {"id": "gid://shopify/LineItem/3", "name": "Draft - 151cm", "quantity": 99, "sku": "draft-151",
                    "originalUnitPriceSet": {"shopMoney": {"amount": "12.50"}}}]}},
              {"id": "gid://shopify/Order/158040887", "name": "#2002", "createdAt": "2024-01-03T09:30:00Z",
               "cancelledAt": None, "lineItems": {"pageInfo": {"hasNextPage": True, "endCursor": "LINES-1"}, "nodes": [
                   {"id": "gid://shopify/LineItem/4", "name": "Element 151", "quantity": 2, "sku": "element-151",
                    "originalUnitPriceSet": {"shopMoney": {"amount": "30.00"}}}]}}]}},
       "extensions": {"cost": {"requestedQueryCost": 101, "actualQueryCost": 46,
                               "throttleStatus": {"maximumAvailable": 1000.0, "currentlyAvailable": 954,
                                                  "restoreRate": 50.0}}}})

write("shopify_orders_page2.json", SHOPIFY_ORDERS_DOC, "Derived: the second page of the cursor walk (hasNextPage false).",
      {"data": {"orders": {"pageInfo": {"hasNextPage": False, "endCursor": "CURSOR-2"}, "nodes": [
          {"id": "gid://shopify/Order/158040888", "name": "#2003", "createdAt": "2024-01-04T15:00:00Z",
           "cancelledAt": None, "lineItems": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [
               {"id": "gid://shopify/LineItem/5", "name": "Draft - 151cm", "quantity": 3, "sku": "draft-151",
                "originalUnitPriceSet": {"shopMoney": {"amount": "12.50"}}}]}}]}},
       "extensions": {"cost": {"requestedQueryCost": 101, "actualQueryCost": 30,
                               "throttleStatus": {"maximumAvailable": 1000.0, "currentlyAvailable": 940,
                                                  "restoreRate": 50.0}}}})

write("shopify_more_lines.json", SHOPIFY_ORDERS_DOC, "Derived: the rest of order #2002's line items (node(id) query).",
      {"data": {"node": {"lineItems": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [
          {"id": "gid://shopify/LineItem/6", "name": "Element 152", "quantity": 4, "sku": "element-152",
           "originalUnitPriceSet": {"shopMoney": {"amount": "31.00"}}}]}}}})

write("shopify_throttled.json", SHOPIFY_RATE_DOC,
      "The cost block and its field names (requestedQueryCost, actualQueryCost, throttleStatus.maximumAvailable / "
      "currentlyAvailable / restoreRate) are the documentation's example values (101 / 46 / 1000 / 954 / 50). The "
      "THROTTLED error object (extensions.code = 'THROTTLED') is the documented error code; the surrounding JSON is "
      "assembled by us.",
      {"errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED",
                                                           "documentation": "https://shopify.dev/api/usage/rate-limits"}}],
       "extensions": {"cost": {"requestedQueryCost": 101, "actualQueryCost": 0,
                               "throttleStatus": {"maximumAvailable": 1000.0, "currentlyAvailable": 12,
                                                  "restoreRate": 50.0}}}})

write("shopify_stock_page1.json", SHOPIFY_STOCK_DOC,
      "inventoryItems(first) with id, sku, tracked follows the documentation's example (element-151 tracked, "
      "draft-151). The nested inventoryLevels / location / quantities(names: [\"available\"]) shape follows the "
      "Admin GraphQL reference for InventoryItem and InventoryLevel (quantity name 'available' is listed in "
      "https://shopify.dev/docs/apps/build/orders-fulfillment/inventory-management-apps); the documentation pages "
      "fetched carried no sample response for it, so the response is derived by us.",
      {"data": {"inventoryItems": {"pageInfo": {"hasNextPage": False, "endCursor": "S1"}, "nodes": [
          {"id": "gid://shopify/InventoryItem/30322695", "sku": "element-151", "tracked": True,
           "variant": {"displayName": "Element 151"},
           "inventoryLevels": {"pageInfo": {"hasNextPage": False}, "nodes": [
               {"location": {"id": "gid://shopify/Location/1", "name": "Warehouse", "isActive": True},
                "quantities": [{"name": "available", "quantity": 7}]},
               {"location": {"id": "gid://shopify/Location/2", "name": "Shop", "isActive": True},
                "quantities": [{"name": "available", "quantity": 3}]},
               {"location": {"id": "gid://shopify/Location/3", "name": "Closed", "isActive": False},
                "quantities": [{"name": "available", "quantity": 500}]}]}},
          {"id": "gid://shopify/InventoryItem/30322696", "sku": "draft-151", "tracked": True,
           "variant": {"displayName": "Draft - 151cm"},
           "inventoryLevels": {"pageInfo": {"hasNextPage": False}, "nodes": [
               {"location": {"id": "gid://shopify/Location/1", "name": "Warehouse", "isActive": True},
                "quantities": [{"name": "available", "quantity": 20}]}]}},
          {"id": "gid://shopify/InventoryItem/30322697", "sku": None, "tracked": True,
           "variant": {"displayName": "Mystery variant"},
           "inventoryLevels": {"pageInfo": {"hasNextPage": False}, "nodes": [
               {"location": {"id": "gid://shopify/Location/1", "name": "Warehouse", "isActive": True},
                "quantities": [{"name": "available", "quantity": 9}]}]}},
          {"id": "gid://shopify/InventoryItem/30322698", "sku": "gift-card", "tracked": False,
           "variant": {"displayName": "Gift card"},
           "inventoryLevels": {"pageInfo": {"hasNextPage": False}, "nodes": []}}]}}})

write("shopify_shop.json", "https://shopify.dev/docs/api/admin-graphql/latest/queries/shop",
      "Derived: { shop { name myshopifyDomain currencyCode } }.",
      {"data": {"shop": {"name": "Distribuidora Demo", "myshopifyDomain": "demo-shop.myshopify.com",
                         "currencyCode": "USD"}}})

write("shopify_scopes.json", "https://shopify.dev/docs/api/admin-graphql/latest/objects/AppInstallation",
      "Derived: currentAppInstallation { accessScopes { handle } }.",
      {"data": {"currentAppInstallation": {"accessScopes": [
          {"handle": "read_orders"}, {"handle": "read_products"}, {"handle": "read_inventory"},
          {"handle": "read_locations"}]}}})

# ── MercadoLibre ─────────────────────────────────────────────────────────────
write("ml_token.json", ML_AUTH_DOC, NOT_FETCHED + " Fields: access_token, token_type, expires_in (21600 = 6 h), "
      "scope, user_id, refresh_token.",
      {"access_token": "APP_USR-123-new", "token_type": "Bearer", "expires_in": 21600, "scope": "offline_access read write",
       "user_id": 8812345, "refresh_token": "TG-new-refresh"})

write("ml_users_me.json", ML_AUTH_DOC, NOT_FETCHED, {"id": 8812345, "nickname": "DISTRIBUIDORA.DEMO", "site_id": "MLA"})

write("ml_orders_search.json", ML_ORDERS_DOC, NOT_FETCHED + " Fields: results[] with id, status, date_created, "
      "order_items[] (item.id/title/seller_sku/seller_custom_field, quantity, unit_price) and paging {total, offset, limit}.",
      {"query": "8812345", "results": [
          {"id": 2000001, "status": "paid", "date_created": "2026-11-02T10:15:00.000-03:00", "order_items": [
              {"item": {"id": "MLA111", "title": "Cable USB", "seller_sku": "CAB-USB", "seller_custom_field": None},
               "quantity": 2, "unit_price": 1500.5},
              {"item": {"id": "MLA222", "title": "Funda sin SKU", "seller_sku": None, "seller_custom_field": None},
               "quantity": 1, "unit_price": 900}]},
          {"id": 2000002, "status": "cancelled", "date_created": "2026-11-03T08:00:00.000-03:00", "order_items": [
              {"item": {"id": "MLA111", "title": "Cable USB", "seller_sku": "CAB-USB"}, "quantity": 50, "unit_price": 1500.5}]},
          {"id": 2000003, "status": "paid", "date_created": "2026-11-04T19:45:00.000-03:00", "order_items": [
              {"item": {"id": "MLA333", "title": "Cargador", "seller_sku": None, "seller_custom_field": "CARG-01"},
               "quantity": 3, "unit_price": 2500}]}],
       "paging": {"total": 3, "offset": 0, "limit": 50}})

write("ml_items_search.json", ML_ITEMS_DOC, NOT_FETCHED + " users/{id}/items/search returns results[] of item ids and paging.",
      {"seller_id": "8812345", "results": ["MLA111", "MLA333", "MLA444", "MLA999"],
       "paging": {"limit": 100, "offset": 0, "total": 4}})

write("ml_items_multiget.json", ML_ITEMS_DOC, NOT_FETCHED + " GET /items?ids=... returns a list of {code, body}.",
      [{"code": 200, "body": {"id": "MLA111", "title": "Cable USB", "status": "active", "seller_custom_field": "CAB-USB",
                              "available_quantity": 40, "variations": []}},
       {"code": 200, "body": {"id": "MLA333", "title": "Cargador", "status": "active", "seller_custom_field": None,
                              "attributes": [{"id": "SELLER_SKU", "value_name": "CARG-01"}], "available_quantity": 12,
                              "variations": []}},
       {"code": 200, "body": {"id": "MLA444", "title": "Remera", "status": "active", "seller_custom_field": None,
                              "available_quantity": 30, "variations": [
                                  {"id": 1, "available_quantity": 10, "seller_custom_field": "REM-S", "attributes": []},
                                  {"id": 2, "available_quantity": 20, "seller_custom_field": None,
                                   "attributes": [{"id": "SELLER_SKU", "value_name": "REM-M"}]},
                                  {"id": 3, "available_quantity": 5, "seller_custom_field": None, "attributes": []}]}},
       {"code": 404, "body": {"message": "Item not found", "error": "not_found", "status": 404}}])

# ── Tiendanube ───────────────────────────────────────────────────────────────
write("tn_orders_page1.json", TN_ORDER_DOC,
      "The first order is the documentation's example (id 871254203, status open, created_at "
      "'2022-11-15T19:36:59+0000', product 111334785 / variant '426215948' sku '12389012348124801234890', "
      "quantity '1', price '6000.00'). The cancelled order and the SKU-less line are derived by us from the "
      "documented fields (status 'cancelled', cancelled_at).",
      [{"id": 871254203, "number": 101, "status": "open", "cancelled_at": None, "created_at": "2022-11-15T19:36:59+0000",
        "products": [{"product_id": 111334785, "variant_id": "426215948", "sku": "12389012348124801234890",
                      "quantity": "1", "price": "6000.00", "name": "Remera"},
                     {"product_id": 111334786, "variant_id": "426215949", "sku": "", "quantity": "2",
                      "price": "100.00", "name": {"es": "Gorra sin SKU"}}]},
       {"id": 871254204, "number": 102, "status": "cancelled", "cancelled_at": "2022-11-16T10:00:00+0000",
        "created_at": "2022-11-16T09:00:00+0000",
        "products": [{"product_id": 111334785, "variant_id": "426215948", "sku": "12389012348124801234890",
                      "quantity": "40", "price": "6000.00", "name": "Remera"}]}])

write("tn_orders_page2.json", TN_ORDER_DOC, "Derived: page 2 of the Link-header walk.",
      [{"id": 871254205, "number": 103, "status": "closed", "cancelled_at": None, "created_at": "2022-11-17T11:00:00+0000",
        "products": [{"product_id": 111334785, "variant_id": "426215948", "sku": "12389012348124801234890",
                      "quantity": "3", "price": "6000.00", "name": "Remera"}]}])

write("tn_products.json", TN_VARIANT_DOC,
      "Variant fields (id, product_id, sku 'BSG1234A', stock 5, stock_management true) follow the documented example "
      "response; the documentation states stock is null when stock_management is false (infinite stock). GET /products "
      "carrying a variants array is the documented product resource shape recalled by us, not re-read.",
      [{"id": 1234, "name": {"es": "Bolso"}, "variants": [
          {"id": 101, "product_id": 1234, "stock_management": True, "stock": 5, "sku": "BSG1234A"},
          {"id": 102, "product_id": 1234, "stock_management": True, "stock": 8, "sku": None},
          {"id": 103, "product_id": 1234, "stock_management": False, "stock": None, "sku": "BSG1234C"}]},
       {"id": 1235, "name": {"es": "Mochila"}, "variants": [
           {"id": 201, "product_id": 1235, "stock_management": True, "stock": 11, "sku": "MOCH-1"}]}])

write("tn_store.json", "https://tiendanube.github.io/api-documentation/resources/store",
      "Derived: GET /store.", {"id": 1234567, "name": {"es": "Tienda Demo"}, "main_currency": "ARS"})

write("tn_token.json", TN_AUTH_DOC,
      "Response fields (access_token, token_type 'bearer', scope as a comma-separated string, user_id = the store id) "
      "follow the documentation; the values are invented.",
      {"access_token": "tn-token-abc", "token_type": "bearer", "scope": "read_orders,read_products", "user_id": 1234567})

print("fixtures written")
