"""The "Excel in the cloud" of the QA: a sales workbook as a company keeps it
(Spanish headers, one row per product and day), written to argv[1].

    python make_cloud_excel.py ventas.xlsx [extra_days]

`extra_days` appends that many days after yesterday, to play the company
adding new sales to the same file the link points to.
"""
import random
import sys
from datetime import date, timedelta

from openpyxl import Workbook

out = sys.argv[1]
extra = int(sys.argv[2]) if len(sys.argv) > 2 else 0
random.seed(7)
wb = Workbook()
ws = wb.active
ws.title = "Ventas"
ws.append(["Fecha", "Código", "Descripción", "Unidades vendidas"])
start = date(2025, 7, 1)
end = date.today() - timedelta(days=1) + timedelta(days=extra)
d = start
while d <= end:
    for i in range(1, 26):
        base = 3 + i % 6
        qty = max(0, round(base * (1.4 if d.weekday() >= 4 else 1) * random.uniform(0.6, 1.4)))
        ws.append([d, f"X-{i:03d}", f"Artículo Excel {i}", qty])
    d += timedelta(days=1)
wb.save(out)
print(out, ws.max_row - 1, "rows")
