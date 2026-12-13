"""Synthetic source snapshots and deterministic controls."""

import csv
import io
import re
import zipfile
from decimal import Decimal

from openpyxl import Workbook, load_workbook

FIELDS = ["trade", "currency", "amount", "status"]
DESK = [
    ["FX-101", "EUR", "12500.00", "SETTLED"],
    ["FX-102", "USD", "4800.00", "PENDING"],
    ["FX-103", "EUR", "9100.00", "SETTLED"],
    ["FX-104", "GBP", "3200.00", "FAILED"],
    ["FX-105", "USD", "17500.00", "PENDING"],
    ["FX-106", "EUR", "8600.00", "SETTLED"],
    ["FX-107", "GBP", "2250.00", "SETTLED"],
    ["FX-108", "USD", "7800.00", "SETTLED"],
]
BANK = [
    DESK[0],
    ["FX-102", "USD", "4800.00", "SETTLED"],
    DESK[2],
    DESK[3],
    ["FX-106", "EUR", "8650.00", "SETTLED"],
    DESK[6],
    DESK[7],
    ["FX-109", "EUR", "670.00", "PENDING"],
]
OWNERS = ["Marta", "Leon", "Anna"]


def csv_text(rows):
    out = io.StringIO(newline="")
    csv.writer(out).writerows(rows)
    return out.getvalue()


def index(rows):
    out = {}
    for row in rows:
        key, ccy, amt, status = row
        if (
            key in out
            or not re.fullmatch("FX-[0-9]{3}", key)
            or ccy not in {"EUR", "USD", "GBP"}
            or not re.fullmatch(r"[0-9]{1,14}\.[0-9]{2}", amt)
            or status not in {"PENDING", "FAILED", "SETTLED"}
        ):
            raise ValueError("Invalid or duplicate trade")
        out[key] = (ccy, Decimal(amt), status)
    if not out:
        raise ValueError("Empty feed")
    return out


def compare(left, right):
    a, b = index(left), index(right)

    def show(v):
        return f"{v[0]} {v[1]:,.2f} / {v[2]}" if v else "—"

    result = []
    for key in sorted(a.keys() | b.keys()):
        x, y = a.get(key), b.get(key)
        if x == y:
            continue
        reason = (
            "Bank only"
            if not x
            else "Desk only"
            if not y
            else " + ".join(
                label
                for i, label in enumerate(["Currency", "Amount", "Status"])
                if x[i] != y[i]
            )
        )
        result.append([key, show(x), show(y), reason])
    return result


def template():
    wb = Workbook()
    ws = wb.active
    ws.title = "Assignment"
    ws.append(["trade", "owner", "note"])
    ws.append(["FX-102", "Marta", "Confirm status with the custodian."])
    for col, w in zip("ABC", [18, 18, 55]):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse(raw):
    if len(raw) > 250000:
        raise ValueError("Workbook too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.infolist()) > 100 or sum(x.file_size for x in z.infolist()) > 2000000:
            raise ValueError("Workbook too large")
    wb = load_workbook(
        io.BytesIO(raw), read_only=True, data_only=False, keep_links=False
    )
    try:
        if len(wb.worksheets) != 1:
            raise ValueError("One sheet required")
        ws = wb.active
        if (ws.max_row, ws.max_column) != (2, 3):
            raise ValueError("Expected two rows and three columns")
        header, row = list(ws.rows)
        if [c.value for c in header] != ["trade", "owner", "note"] or any(
            c.data_type == "f" or not isinstance(c.value, str) for c in row
        ):
            raise ValueError("Invalid cells")
        key, owner, note = [c.value.strip() for c in row]
        if (
            not re.fullmatch("FX-[0-9]{3}", key)
            or owner not in OWNERS
            or not 5 <= len(note) <= 140
            or not note.isprintable()
            or note[0] in "=+-@"
        ):
            raise ValueError("Invalid assignment")
        return {"trade": key, "owner": owner, "note": note}
    finally:
        wb.close()
