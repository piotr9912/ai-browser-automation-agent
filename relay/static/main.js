const $ = (id) => document.getElementById(id);
let data,
  output,
  active = "compare",
  busy = false;
const labels = {
  compare: "Porównaj systemy",
  open: "Nierozliczone",
  report: "Raport CSV",
  form: "Formularz z Excela",
};
const titles = {
  compare: "Rozbieżności",
  open: "Nierozliczone w Summit Desk",
  report: "Raport Summit Desk",
  form: "Podgląd formularza",
};
function add(parent, tag, text) {
  let e = document.createElement(tag);
  e.textContent = text;
  parent.append(e);
  return e;
}
async function api(path, body) {
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Relay-Key": data.key,
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  const j = await r.json();
  if (!r.ok)
    throw Error(
      typeof j.detail === "string" ? j.detail : "Nieprawidłowe dane.",
    );
  return j;
}
function lock(on) {
  busy = on;
  for (let id of ["choices", "decision", "refresh"]) $(id).inert = on;
  document.querySelector("form").inert = on;
}
function trace(steps) {
  $("trace").replaceChildren();
  steps.forEach((s) => add($("trace"), "li", s));
}
function clearResult() {
  $("output").hidden = true;
  $("intro").hidden = false;
  $("status").textContent = "";
  output = null;
  trace(["Gotowy do uruchomienia"]);
}
function pick(k) {
  if (!data) return;
  clearResult();
  active = k;
  $("command").value = data.commands[k];
  $("excel").hidden = k !== "form";
  $("llm").hidden = k !== "compare" || !data.model;
  $("ai").checked = false;
  for (let btn of $("choices").children)
    btn.classList.toggle("chosen", btn.dataset.key === k);
}
async function refresh() {
  data = await api("info");
  $("history").replaceChildren();
  $("saved").replaceChildren();
  for (let [time, state, id] of data.history) {
    let row = add($("history"), "div", "");
    row.className = "event";
    add(
      row,
      "b",
      id +
        " · " +
        {
          Preview: "Podgląd",
          Cancel: "Anulowano",
          Approve: "Zgoda",
          Saved: "Zapisano",
        }[state],
    );
    add(row, "span", new Date(time * 1000).toLocaleTimeString("pl-PL"));
  }
  if (!data.history.length)
    add(
      $("history"),
      "p",
      "Po otwarciu formularza zobaczysz tu historię decyzji.",
    );
  for (let [key, owner, note, v] of data.assignments)
    add($("saved"), "p", key + " · v" + v + " · " + owner + " — " + note);
  if (!data.assignments.length) add($("saved"), "p", "Brak zapisów.");
}
function show(j) {
  output = j;
  $("output").hidden = false;
  $("intro").hidden = true;
  $("status").textContent = "";
  $("title").textContent = titles[j.mode] + " (" + j.rows.length + ")";
  $("table").replaceChildren();
  for (let [i, values] of [j.headers, ...j.rows].entries()) {
    let tr = add($("table"), "tr", "");
    for (let x of values) add(tr, i ? "td" : "th", x);
  }
  $("image").src = "data:image/jpeg;base64," + j.image;
  $("summary").textContent = j.summary ? "Szkic Ollama · " + j.summary : "";
  $("decision").hidden = !j.preview;
  $("export").hidden = !!j.preview;
  $("proof").open = !!j.preview;
  if (j.preview) {
    const old = j.preview.before;
    $("before").textContent =
      "Poprzednio: " + old.owner + " · " + old.note + " (v" + old.version + ")";
  }
  trace(j.trace.concat(j.preview ? "Oczekuję na decyzję" : "Gotowe"));
}
function fail(e) {
  $("status").textContent = e.message;
  trace(["Zatrzymano · sprawdź komunikat"]);
}
$("command").oninput = clearResult;
$("file").onchange = clearResult;
$("refresh").onclick = () => refresh().catch(fail);
document.querySelector("form").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  lock(true);
  clearResult();
  $("status").textContent = "Chromium otwiera portal i odczytuje dane…";
  trace(["Uruchamiam zadanie…"]);
  try {
    let workbook = null,
      file = $("file").files[0];
    if (active === "form" && file) {
      if (file.size > 250000) throw Error("Limit pliku to 250 KB.");
      let s = "";
      for (let v of new Uint8Array(await file.arrayBuffer()))
        s += String.fromCharCode(v);
      workbook = btoa(s);
    }
    let j = await api("run", {
      command: $("command").value,
      workbook,
      summary: $("ai").checked,
    });
    show(j);
    await refresh();
  } catch (e) {
    fail(e);
  } finally {
    lock(false);
  }
};
async function decide(approve) {
  if (busy || !output?.preview) return;
  lock(true);
  $("status").textContent = approve ? "Zapisuję przez formularz…" : "Anuluję…";
  try {
    let j = await api("decision", { approve, id: output.preview.id });
    $("decision").hidden = true;
    $("status").textContent = j.saved
      ? "Zapisano przypisanie w Summit Desk."
      : "Anulowano. Nie zmieniono przypisania.";
    trace(output.trace.concat(j.saved ? "Zapis potwierdzony" : "Anulowano"));
  } catch (e) {
    fail(e);
  } finally {
    lock(false);
    refresh().catch(fail);
  }
}
$("approve").onclick = () => decide(true);
$("cancel").onclick = () => decide(false);
$("export").onclick = () => {
  if (!output || output.preview) return;
  let csv = [output.headers, ...output.rows]
    .map((row) => row.map((x) => '"' + x.replaceAll('"', '""') + '"').join(","))
    .join("\r\n");
  let a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }),
  );
  a.download = "relay-" + output.mode + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
refresh()
  .then(() => {
    for (let [k, label] of Object.entries(labels)) {
      let b = add($("choices"), "button", label);
      b.dataset.key = k;
      b.onclick = () => pick(k);
    }
    pick("compare");
  })
  .catch(fail);
