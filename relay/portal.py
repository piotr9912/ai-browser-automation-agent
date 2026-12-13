from html import escape

from .domain import BANK, DESK, FIELDS, OWNERS


def page(title, body):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>
<link rel="stylesheet" href="/static/style.css"><body class="portal"><main><small>SIMULATED PORTAL / TRAINING</small>
<h1>{title}</h1>{body}</main></body></html>"""


def registry(bank, num, records=()):
    start = (num - 1) * 4
    rows = BANK[start : start + 4] if bank else DESK
    headers = "".join(f"<th>{c}</th>" for c in FIELDS)
    cells = "".join(
        "<tr>" + "".join(f"<td>{escape(v)}</td>" for v in r) + "</tr>" for r in rows
    )
    link = (
        (
            '<a href="/bank?page=2">Next page</a>'
            if num == 1
            else '<a href="/bank">First page</a>'
        )
        if bank
        else '<a download href="/desk/export">Download CSV</a>'
    )
    review = ""
    if records:
        review = "<h2>Local assignments</h2>" + "".join(
            f"<p>{escape(k)} · {escape(o)} · v{int(v)}</p>" for k, o, v in records
        )
    return page(
        "Cedar Custody / " + str(num) if bank else "Summit Desk",
        f"<table><thead><tr>{headers}</tr></thead><tbody>{cells}</tbody></table><p>{link}</p>{review}",
    )


def form(trade):
    options = "".join(f"<option>{o}</option>" for o in OWNERS)
    return page(
        "Summit Desk / Assignment",
        f"""<form method="post" action="/desk/save">
<label>Trade<input name="trade" readonly value="{escape(trade)}"></label>
<label>Owner<select name="owner">{options}</select></label>
<label>Review note<input name="note" required maxlength="140"></label>
<button>Save assignment</button></form>""",
    )
