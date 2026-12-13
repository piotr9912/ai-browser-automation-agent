# Relay · AI Browser Automation Agent

An operations analyst needs to reconcile two legacy portals. Summit Desk offers a CSV download. Cedar Custody displays four rows per page. Relay drives both interfaces in a fresh headless browser, explains differences and previews an Excel assignment before a human decides whether to save it.

[Windows guide in Polish](START_PL.md) · [Playwright workflow](relay/agent.py) · [Approval logic](relay/store.py) · [Tests](tests/test_relay.py)

## Run

On Windows 11 with Python 3.12–3.14 x64, extract the archive and run `.\start_windows.bat`. The first run downloads dependencies and Chromium. To use an existing Microsoft Edge installation in an isolated session run `.\start_windows.bat edge`. The launcher selects a free loopback port and opens the dashboard. Use the URL printed in that terminal.

On Linux, use a Python environment with the system libraries required by Playwright.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --with-deps --only-shell chromium
python -m unittest discover -v
python -m relay.launch
```

For Docker use the following commands and open [the local dashboard](http://127.0.0.1:8012). The named volume retains the demo database.

```bash
docker build -t relay .
docker run --rm --shm-size=1g -p 127.0.0.1:8012:8012 -v relay-data:/data relay
```

## Three-minute customer demo

1. Click **Uruchom**. The first task compares both systems. Eight records per source produce nine unique IDs and four exceptions. Open both portal links to inspect the originals. The expandable screenshot captures the last page visited by the agent.
2. Select **Nierozliczone** and run again. FX-104 is FAILED on both sides. It needs attention despite being absent from the discrepancy report. Ask which team owns these two queues.
3. Choose **Formularz z Excela**. Download the example or leave the file field empty to use a generated workbook. Run the preview and inspect the filled form. No assignment has been written. Cancel once, run again and approve. Refresh Summit Desk to see the new version. Settlement records never change.
4. Open two previews for the same trade in separate tabs. Approve one. The second is stale and must be prepared again.

| Trade | Expected finding |
|---|---|
| FX-102 | Desk pending, custody settled |
| FX-105 | Desk only |
| FX-106 | EUR 8,600.00 on desk and 8,650.00 at custody |
| FX-109 | Custody only |

Suggested pilot metrics include time per verified comparison, false exceptions, incomplete extractions detected and duplicate writes prevented. The fictional demo supplies acceptance cases only. No production savings have been measured.

## Design

The FastAPI process hosts the dashboard and two simulated portals. Playwright downloads the CSV via an actual click and reads the custody DOM with a pagination click. LangGraph routes four supported intents through download, optional custody retrieval and analysis. The UI offers Polish commands. The [command catalog](relay/agent.py) also accepts Compare trades, Show unsettled trades, Download report and Prepare assignment.

Matching uses trade ID, currency, exact decimals and status. Expected row counts are fixed by these fixtures. Changed headers, missing pages or duplicate keys fail the comparison. The open queue is desk-only. The report download regenerates a UTF-8 CSV from parsed rows. A form workbook contains one sheet, headers trade, owner, note and one data row. The file limit is 250 KB. Choose FX-102, FX-104 or FX-105, owner Marta, Leon or Anna, and a printable 5–140 character note. Formulas are rejected.

**Approval.** The server freezes validated fields and the previous assignment version in SQLite for a five-minute preview. Approval issues a single-use internal grant. The browser reopens the form, fills it and clicks Save. The destination checks the grant, content and prior version before writing the assignment and Saved event in one transaction. Approval alone does not establish a successful write. After interruption check the register before retrying. Cancel consumes the plan. Inputs and audit events persist unencrypted in relay.sqlite3.

**Optional AI.** Set RELAY_MODEL to an installed local Ollama model before launch. Opt in on a comparison to send category counts to localhost port 11434. Neither amounts nor workbook contents are included. The draft is advisory. If the service fails, the table is still available. Matching, routing and approval use deterministic rules. No cloud API key is required.

**Boundaries.** Use synthetic inputs and a single local operator. The browser is restricted to the two simulated portals on the same origin. It has no user profile, generic URL input or arbitrary click tool. The request key protects against accidental cross-origin submissions and is not user authentication. The two portals share a server. Real deployments need approved connectors, authenticated reviewers, independent audit retention and reconciliation after ambiguous writes.

## API and verification

GET /api/info returns commands, assignments, recent events and the local X-Relay-Key required for dashboard POST requests. POST /api/run accepts command, optional base64 workbook and optional boolean summary. POST /api/decision accepts a preview id and boolean approve. GET /example.xlsx generates the demo workbook.

Tests exercise a real HTTP server with Playwright, CSV download, pagination, Excel upload, approval, replay rejection and persistence. Additional tests cover malformed data, concurrent decisions, timeouts and stale previews. The optional model and Edge selection tests use mocks. GitHub Actions defines Windows and Linux test jobs plus a Docker integration check.
