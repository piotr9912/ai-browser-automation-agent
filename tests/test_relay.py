import asyncio
import base64
import io
import os
import socket
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import uvicorn
from openpyxl import load_workbook

from relay import agent, store
from relay import domain as d
from relay.app import app


class Logic(unittest.TestCase):
    def test_compare(self):
        rows = d.compare(d.DESK, d.BANK[::-1])
        self.assertEqual(
            [(r[0], r[-1]) for r in rows],
            [
                ("FX-102", "Status"),
                ("FX-105", "Desk only"),
                ("FX-106", "Amount"),
                ("FX-109", "Bank only"),
            ],
        )

    def test_match(self):
        self.assertEqual(d.compare(d.DESK, d.DESK), [])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            d.index(d.DESK + d.DESK)

    def test_bad_amount(self):
        for v in ["nan", "-20", "0.001"]:
            with self.assertRaises(ValueError):
                d.index([["FX-100", "EUR", v, "FAILED"]])

    def test_edge(self):
        pw = AsyncMock()
        with patch.dict(os.environ, RELAY_EDGE="1"):
            asyncio.run(agent.launch(pw))
        pw.chromium.launch.assert_awaited_once_with(channel="msedge")

    def test_commands(self):
        for k, cmds in agent.COMMANDS.items():
            for cmd in cmds:
                self.assertEqual(agent.intent(cmd + "!"), k)
        for text in [
            "Otwórz https://example.org",
            "Nie pobieraj raportu",
            "Zapisz formularz",
        ]:
            with self.assertRaises(ValueError):
                agent.intent(text)

    def test_template(self):
        self.assertEqual(d.parse(d.template())["owner"], "Marta")

    def test_excel(self):
        for cell, val in [
            ("A1", "wrong"),
            ("B2", "unknown"),
            ("C2", "=SUM(1,2)"),
            ("C2", "@foo bar"),
            ("C3", "extra"),
        ]:
            wb = load_workbook(io.BytesIO(d.template()))
            wb.active[cell] = val
            out = io.BytesIO()
            wb.save(out)
            with self.assertRaises(ValueError):
                d.parse(out.getvalue())

    def test_llm_timeout(self):
        r = {"mode": "compare", "rows": d.compare(d.DESK, d.BANK)}
        with (
            patch.dict(os.environ, RELAY_MODEL="test"),
            patch.object(
                httpx.AsyncClient,
                "post",
                AsyncMock(side_effect=httpx.TimeoutException("test")),
            ) as call,
        ):
            asyncio.run(agent.narrative(r))
            self.assertNotIn("FX-102", str(call.call_args))
            self.assertEqual(len(r["rows"]), 4)
            self.assertIn("Brak", r["summary"])


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, RELAY_DB=str(Path(tmp.name) / "test.db"))
        env.start()
        self.addCleanup(env.stop)
        store.init()
        self.f = d.parse(d.template())
        self.key = store.propose(self.f)["id"]

    def test_cancel(self):
        store.transition(self.key, "Cancel")
        with self.assertRaises(store.Conflict):
            store.transition(self.key, "Approve")

    def test_pending(self):
        with self.assertRaises(store.Conflict):
            store.transition(self.key, "Saved", None, self.f)

    def test_expired(self):
        with (
            patch.object(store.time, "time", return_value=time.time() + 301),
            self.assertRaises(store.Conflict),
        ):
            store.transition(self.key, "Approve")

    def test_tamper(self):
        _, cap = store.transition(self.key, "Approve")
        for code, payload in [("invalid", self.f), (cap, self.f | {"owner": "Anna"})]:
            with self.assertRaises(store.Conflict):
                store.transition(self.key, "Saved", code, payload)
        with store.tx() as db:
            self.assertEqual(store.current(db, "FX-102")["version"], 0)

    def test_stale(self):
        k = store.propose(self.f)["id"]
        _, cap = store.transition(self.key, "Approve")
        store.transition(self.key, "Saved", cap, self.f)
        with self.assertRaises(store.Conflict):
            store.transition(k, "Approve")

    def test_race(self):
        def vote(i):
            try:
                store.transition(self.key, "Approve")
            except store.Conflict:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(vote, range(2))), 1)


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        env = patch.dict(os.environ, RELAY_DB=str(Path(tmp.name) / "browser.db"))
        env.start()
        cls.addClassCleanup(env.stop)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = patch.object(app.state, "port", port)
        config.start()
        cls.addClassCleanup(config.stop)
        server = uvicorn.Server(
            uvicorn.Config(app, port=port, log_config=None, access_log=False)
        )
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()

        def stop():
            server.should_exit = True
            worker.join(8)
            sock.close()

        cls.addClassCleanup(stop)
        for _ in range(150):
            if server.started:
                break
            time.sleep(0.05)
        cls.c = httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False
        )
        cls.addClassCleanup(cls.c.close)
        cls.c.headers["X-Relay-Key"] = cls.c.get("/api/info").json()["key"]

    def task(self, mode, **kw):
        r = self.c.post("/api/run", json={"command": agent.COMMANDS[mode][0], **kw})
        self.assertEqual(r.status_code, 200, r.text[:200])
        return r.json()

    def test_comparison(self):
        j = self.task("compare")
        self.assertEqual(len(j["rows"]), 4)
        self.assertTrue(base64.b64decode(j["image"]).startswith(b"\xff\xd8"))

    def test_open(self):
        self.assertEqual(
            [x[0] for x in self.task("open")["rows"]], ["FX-102", "FX-104", "FX-105"]
        )

    def test_report(self):
        self.assertEqual(self.task("report")["rows"], d.DESK)

    def test_confirm(self):
        raw = self.c.get("/example.xlsx").content
        j = self.task("form", workbook=base64.b64encode(raw).decode())
        self.assertEqual(self.c.get("/api/info").json()["assignments"], [])
        payload = {"id": j["preview"]["id"], "approve": True}
        r = self.c.post("/api/decision", json=payload)
        self.assertEqual(r.json(), {"saved": True})
        self.assertEqual(self.c.post("/api/decision", json=payload).status_code, 409)
        self.assertEqual(self.c.get("/api/info").json()["assignments"][0][1], "Marta")

        self.assertIn("FX-102 · Marta · v1", self.c.get("/desk").text)

    def test_invalid(self):
        self.assertEqual(
            self.c.post(
                "/api/run",
                json={"command": "Pobierz raport", "url": "https://example.org"},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.c.post(
                "/api/decision", json={"id": "x", "approve": "true"}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.c.post("/desk/save", data={"trade": "FX-102"}).status_code, 409
        )
        self.assertEqual(
            self.c.get(
                "/api/info", headers={"Origin": "http://example.org"}
            ).status_code,
            403,
        )
