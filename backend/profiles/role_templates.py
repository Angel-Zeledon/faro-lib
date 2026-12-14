"""Installable role and approval templates per business profile (CORE-27, B4-05).

Pure data: the permission sets use only keys of the existing catalogue
(`backend/auth/permissions.json`), so a template can never widen what the
permission system already knows. Installing one creates an ordinary custom role
(`backend/api/v1/roles.py`); nothing here is enforced separately.

Scope lives on the user (`users.warehouse_scope`), not on the role, so a
location-scoped template (`requires_warehouse`) is installed for one warehouse
and reports the scope to apply when a person is assigned the role.
"""
from __future__ import annotations

ROLE_TEMPLATES: dict[str, dict] = {
    "comprador": {
        "name": "Buyer",
        "description": "Plans and places purchase orders",
        "permissions": ["view_forecasts", "view_inventory", "manage_inventory",
                        "view_data_sources", "export_data"],
        "requires_warehouse": False,
        "approval_template": None,
    },
    "jefe_de_tienda": {
        "name": "Store manager",
        "description": "Runs one store: stock and orders for that location",
        "permissions": ["view_forecasts", "view_inventory", "manage_inventory"],
        "requires_warehouse": True,
        "approval_template": "store_order_over_twice_suggested",
    },
    "planificador_planta": {
        "name": "Plant planner",
        "description": "Runs forecasts and plans supply for a plant",
        "permissions": ["view_forecasts", "run_training", "manage_sessions", "export_data",
                        "view_inventory", "manage_inventory", "view_data_sources"],
        "requires_warehouse": False,
        "approval_template": None,
    },
    "jefe_de_bodega": {
        "name": "Warehouse manager",
        "description": "Keeps stock records and receives goods",
        "permissions": ["view_inventory", "manage_inventory", "view_data_sources"],
        "requires_warehouse": False,
        "approval_template": None,
    },
    "gerente": {
        "name": "Area manager",
        "description": "Approves purchases and reads results",
        "permissions": ["view_forecasts", "view_inventory", "approve_purchases",
                        "export_data", "view_analysts", "view_audit"],
        "requires_warehouse": False,
        "approval_template": None,
    },
}

# `po_approval_rules` shape (threshold_multiplier + threshold_basis instead of an
# absolute threshold, warehouse, supplier_id, self_approve_below). The evaluator
# (`po_approval_service`) compares the order's value with the multiplier times
# the value it was suggested at. `approver_template` is the role whose holders
# may decide (`po_approval_service.list_approvers`). Source: preset.
APPROVAL_TEMPLATES: dict[str, dict] = {
    "store_order_over_twice_suggested": {
        "threshold_multiplier": 2,
        "threshold_basis": "suggested_value",
        "warehouse": None,
        "supplier_id": None,
        "self_approve_below": None,
        "approver_template": "gerente",
    },
}
