"""Schema for the constraints the constrained purchase plan respects
(`purchase_plan_service.py`). Additive and nullable: NULL (or 0) means "no such
constraint", so every existing tenant plans exactly as before until somebody
types a number.
"""

MIGRATIONS: list[tuple[str, str]] = [
    # Per product (stock rows, like `moq`): the supplier ships whole cases of
    # `case_pack` units; one unit takes `unit_volume_m3` / `unit_weight_kg`.
    ("add_inventory_stock_case_pack",
     "ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS case_pack DOUBLE PRECISION "
     "CHECK (case_pack IS NULL OR case_pack >= 0)"),
    ("add_inventory_stock_unit_volume_m3",
     "ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS unit_volume_m3 DOUBLE PRECISION "
     "CHECK (unit_volume_m3 IS NULL OR unit_volume_m3 >= 0)"),
    ("add_inventory_stock_unit_weight_kg",
     "ALTER TABLE inventory_stock ADD COLUMN IF NOT EXISTS unit_weight_kg DOUBLE PRECISION "
     "CHECK (unit_weight_kg IS NULL OR unit_weight_kg >= 0)"),
    # Per supplier: the smallest order it accepts (money in the company's
    # currency, or units), what one container/truck holds, and what one costs.
    ("add_suppliers_min_order_value",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS min_order_value DOUBLE PRECISION "
     "CHECK (min_order_value IS NULL OR min_order_value >= 0)"),
    ("add_suppliers_min_order_units",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS min_order_units DOUBLE PRECISION "
     "CHECK (min_order_units IS NULL OR min_order_units >= 0)"),
    ("add_suppliers_shipment_capacity_m3",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS shipment_capacity_m3 DOUBLE PRECISION "
     "CHECK (shipment_capacity_m3 IS NULL OR shipment_capacity_m3 >= 0)"),
    ("add_suppliers_shipment_capacity_kg",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS shipment_capacity_kg DOUBLE PRECISION "
     "CHECK (shipment_capacity_kg IS NULL OR shipment_capacity_kg >= 0)"),
    ("add_suppliers_shipment_cost",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS shipment_cost DOUBLE PRECISION "
     "CHECK (shipment_cost IS NULL OR shipment_cost >= 0)"),
]
