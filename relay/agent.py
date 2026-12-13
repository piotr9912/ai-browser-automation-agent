import base64
import csv
import io
import json
import os
import sys
import unicodedata
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from playwright.async_api import Error as BrowserError
from playwright.async_api import async_playwright

from . import domain, store

COMMANDS = {
    "compare": [
        "Porównaj dane z dwóch systemów",
        "Porównaj transakcje",
        "Przygotuj zestawienie znalezionych rozbieżności",
        "Compare trades",
    ],
    "open": [
        "Znajdź wszystkie nierozliczone transakcje",
        "Pokaż nierozliczone transakcje",
        "Show unsettled trades",
    ],
    "report": [
        "Pobierz raport",
        "Otwórz stronę internetową i pobierz raport",
        "Download report",
    ],
    "form": [
        "Uzupełnij formularz na podstawie pliku Excel",
        "Wypełnij formularz z Excela",
        "Prepare assignment",
    ],
}


def normalize(text):
    text = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    return " ".join(
        "".join(c for c in text if not unicodedata.combining(c)).strip(" .!?").split()
    )


def intent(text):
    for k, phrases in COMMANDS.items():
        if normalize(text) in map(normalize, phrases):
            return k
    raise ValueError(
        "Wybierz jedno z czterech poleceń. Dowolne strony nie są obsługiwane."
    )


class State(TypedDict, total=False):
    mode: str
    page: object
    base: str
    desk: list
    bank: list
    trace: list
    fields: dict
    output: dict


async def snapshot(page):
    return base64.b64encode(
        await page.screenshot(type="jpeg", quality=75, full_page=True)
    ).decode()


async def download(s):
    page = s["page"]
    await page.goto(s["base"] + "/desk")
    async with page.expect_download() as info:
        await page.get_by_role("link", name="Download CSV").click()
    artifact = await info.value
    raw = (await artifact.path()).read_bytes()
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True))
    if not rows or rows[0] != domain.FIELDS or len(rows) != 9:
        raise ValueError("Desk schema or row count changed")
    domain.index(rows[1:])
    return {"desk": rows[1:], "trace": ["Summit Desk · CSV · 8"]}


async def custody(s):
    page = s["page"]
    await page.goto(s["base"] + "/bank")
    rows = []
    for i in [1, 2]:
        if i == 2:
            await page.get_by_role("link", name="Next page").click()
        await page.get_by_role("heading", name=f"Cedar Custody / {i}").wait_for()
        if await page.locator("th").all_text_contents() != domain.FIELDS:
            raise ValueError("Bank schema changed")
        table = page.locator("tbody tr")
        if await table.count() != 4:
            raise ValueError("Incomplete page")
        for r in await table.all():
            rows.append(await r.locator("td").all_text_contents())
    domain.index(rows)
    return {"bank": rows, "trace": s["trace"] + ["Cedar Custody · HTML · 4 + 4"]}


async def fill(page, base, fields):
    await page.goto(base + "/desk/form/" + fields["trade"])
    if await page.get_by_label("Trade").input_value() != fields["trade"]:
        raise ValueError("Wrong trade")
    await page.get_by_label("Owner").select_option(fields["owner"])
    await page.get_by_label("Review note").fill(fields["note"])


async def analyze(s):
    desk = s["desk"]
    mode = s["mode"]
    trace = s["trace"].copy()
    output = {"mode": mode, "trace": trace}
    if mode == "compare":
        rows = domain.compare(desk, s["bank"])
        headers = ["ID", "Summit Desk", "Cedar Custody", "Różnica"]
        trace.append("Porównanie po ID · 9 unikalnych")
    elif mode == "form":
        f = s["fields"]
        if f["trade"] not in [r[0] for r in desk if r[3] != "SETTLED"]:
            raise ValueError("Wybierz otwartą transakcję z Summit Desk.")
        await fill(s["page"], s["base"], f)
        trace.append("Excel → formularz · bez zapisu")
        output["preview"] = store.propose(f)
        rows = [[f["trade"], f["owner"], f["note"]]]
        headers = ["ID", "Opiekun", "Notatka"]
    else:
        headers = domain.FIELDS
        rows = [r for r in desk if mode == "report" or r[3] != "SETTLED"]
        if mode == "open":
            trace.append("Filtr · PENDING + FAILED")
    output.update(rows=rows, headers=headers, image=await snapshot(s["page"]))
    return {"output": output}


builder = StateGraph(State)
for f in (download, custody, analyze):
    builder.add_node(f.__name__, f)
builder.add_edge(START, "download")
builder.add_conditional_edges(
    "download", lambda s: "custody" if s["mode"] == "compare" else "analyze"
)
builder.add_edge("custody", "analyze")
builder.add_edge("analyze", END)
graph = builder.compile()


async def local_route(route, base):
    if route.request.url.startswith(base + "/"):
        await route.continue_()
    else:
        await route.abort()


async def launch(pw):
    if os.getenv("RELAY_EDGE") == "1":
        return await pw.chromium.launch(channel="msedge")
    try:
        return await pw.chromium.launch(executable_path=os.getenv("RELAY_CHROMIUM"))
    except BrowserError:
        if sys.platform != "win32" or os.getenv("RELAY_CHROMIUM"):
            raise
        return await pw.chromium.launch(channel="msedge")


async def browse(base, mode, fields=None, authorization=None):
    async with async_playwright() as pw:
        browser = await launch(pw)
        try:
            page = await browser.new_page(
                viewport={"width": 960, "height": 480}, service_workers="block"
            )
            page.set_default_timeout(8000)

            async def restrict(route):
                await local_route(route, base)

            await page.route("**/*", restrict)
            if authorization:
                key, cap = authorization
                await fill(page, base, fields)
                await page.set_extra_http_headers({"X-Plan": key, "X-Grant": cap})
                await page.get_by_role("button", name="Save assignment").click()
                await page.get_by_role("heading", name="Assignment saved").wait_for()
                return {"saved": True}
            state = await graph.ainvoke(
                {"mode": mode, "page": page, "base": base, "fields": fields}
            )
            return state["output"]
        finally:
            await browser.close()


async def narrative(result):
    from collections import Counter

    if result["mode"] != "compare" or not os.getenv("RELAY_MODEL"):
        return
    counts = Counter(r[-1] for r in result["rows"])
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=30) as c:
            r = await c.post(
                "http://127.0.0.1:11434/api/generate",
                json={
                    "model": os.environ["RELAY_MODEL"],
                    "stream": False,
                    "options": {"num_predict": 120},
                    "prompt": "Opisz po polsku w dwóch zdaniach liczbę rozbieżności według kategorii. Nie dopowiadaj przyczyn. "
                    + json.dumps(counts),
                },
            )
            r.raise_for_status()
            text = r.json()["response"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError()
            result["summary"] = text[:700]
    except (ValueError, TypeError, KeyError, httpx.HTTPError):
        result["summary"] = "Brak odpowiedzi Ollama. Sprawdź tabelę."
