"use strict";

const $ = (id) => document.getElementById(id);
const CAT_IT = {
  crypto: "Crypto", encoding: "Encoding", web: "Web", services: "Servizi",
  stego: "Stego", forensics: "Forensics", binary: "Binary", flag: "Flag",
  meta: "Nota",
};
const CAT_COLOR = {
  crypto: "#5ef0ff", encoding: "#46e0c8", web: "#a77bff", services: "#6aa8ff",
  stego: "#ff78c8", forensics: "#ffbe5c", binary: "#b6e24a", flag: "#58e6a0",
  meta: "#e8873b",
};

const selected = new Set();
let currentRun = null;
let es = null;

function setState(s) { document.body.dataset.state = s; }
function setStatus(t) { $("status").textContent = t; }

function logLine(text, cls) {
  const log = $("log");
  const span = document.createElement("span");
  if (cls) span.className = cls;
  span.textContent = text + "\n";
  log.appendChild(span);
  log.scrollTop = log.scrollHeight;
}

function refreshSelCount() {
  const n = selected.size;
  $("selcount").textContent = n ? `${n} selezionat${n === 1 ? "a" : "e"}` : "niente selezionato";
  $("run-sel").disabled = n === 0 || running();
}

function running() { return currentRun && es; }

async function loadUnits() {
  let units = [];
  try {
    units = await (await fetch("/api/units")).json();
  } catch { setStatus("backend non raggiungibile"); return; }
  const byCat = {};
  for (const u of units) (byCat[u.category] ||= []).push(u);
  const host = $("sections");
  host.innerHTML = "";
  for (const cat of Object.keys(byCat)) {
    const sec = document.createElement("div");
    sec.className = "section";
    sec.style.setProperty("--cat", CAT_COLOR[cat] || "#a77bff");
    const h = document.createElement("header");
    h.innerHTML = `<span class="tick"></span>${CAT_IT[cat] || cat}`;
    sec.appendChild(h);
    const list = document.createElement("div");
    list.className = "units";
    for (const u of byCat[cat]) {
      const el = document.createElement("div");
      el.className = "unit";
      el.dataset.unit = u.name;
      el.dataset.cat = u.category;
      el.setAttribute("role", "button");
      el.setAttribute("aria-pressed", "false");
      el.setAttribute("tabindex", "0");
      el.innerHTML =
        `<div class="u-top"><span class="u-name">${u.label || u.name}</span><span class="u-cost">costo ${u.cost}</span></div>` +
        `<div class="u-desc">${u.description || ""}</div>`;
      const toggle = () => {
        if (selected.has(u.name)) { selected.delete(u.name); el.setAttribute("aria-pressed", "false"); }
        else { selected.add(u.name); el.setAttribute("aria-pressed", "true"); }
        refreshSelCount();
      };
      el.addEventListener("click", toggle);
      el.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); toggle(); } });
      list.appendChild(el);
    }
    sec.appendChild(list);
    host.appendChild(sec);
  }
  refreshSelCount();
}

function resetView(targetName) {
  $("log").innerHTML = "";
  $("findings").querySelector("tbody").innerHTML = "";
  $("flag-banner").classList.add("hidden");
  $("report-link").classList.add("hidden");
  document.querySelectorAll(".unit.running").forEach((u) => u.classList.remove("running"));
  $("target-name").textContent = targetName;
  $("target-kind").textContent = "avvio…";
}

function addFinding(d) {
  const tb = $("findings").querySelector("tbody");
  const tr = document.createElement("tr");
  tr.style.setProperty("--cat", CAT_COLOR[d.category] || "transparent");
  for (const k of ["value", "category", "tool"]) {
    const td = document.createElement("td");
    td.textContent = d[k] != null ? String(d[k]) : "";
    tr.appendChild(td);
  }
  tb.appendChild(tr);
}

function markRunning(cat, on) {
  document.querySelectorAll('.unit[data-cat="' + cat + '"]').forEach((u) => u.classList.toggle("running", on));
}

function showFlag(v) {
  const b = $("flag-banner");
  b.textContent = "FLAG · " + v;
  b.classList.remove("hidden");
  setState("flag");
}

function onEvent(ev) {
  const m = JSON.parse(ev.data);
  const d = m.data || {};
  switch (m.kind) {
    case "unit_start":
      logLine("▸ " + (CAT_IT[d.category] || d.category));
      $("target-kind").textContent = "scansione: " + (CAT_IT[d.category] || d.category);
      markRunning(d.category, true);
      break;
    case "tool_start": logLine("  $ " + (d.cmd || []).join(" "), "ev-tool"); break;
    case "finding": logLine("  [" + d.category + "] " + d.value, "ev-find"); addFinding(d); break;
    case "flag": logLine("  ⚡ FLAG " + d.value, "ev-flag"); showFlag(d.value); break;
    case "unit_done": markRunning(d.category, false); break;
    case "done": finish(d); break;
  }
}

function finish(d) {
  if (es) { es.close(); es = null; }
  $("cancel").disabled = true;
  $("run-all").disabled = false;
  refreshSelCount();
  if (d && d.flag) { showFlag(d.flag); setStatus("flag trovato"); }
  else { setState("idle"); setStatus(d && d.cancelled ? "annullato" : "nessun flag"); logLine(d && d.cancelled ? "— annullato —" : "— flag: non disponibile —"); }
  $("target-kind").textContent = "fatto";
  if (currentRun) { const l = $("report-link"); l.href = "/api/report/" + currentRun; l.classList.remove("hidden"); }
}

async function loadWordlists() {
  const host = $("wordlists");
  if (!host) return;
  let roles = [];
  try {
    roles = await (await fetch("/api/wordlists")).json();
  } catch { return; }
  host.innerHTML = "";
  for (const r of roles) {
    const cur = r.file ? r.file.split("/").pop() : "non disponibile";
    const tiers = (r.tiers && r.tiers.length) ? r.tiers.join("·") : "—";
    const row = document.createElement("div");
    row.className = "wl-row";
    row.innerHTML =
      `<div class="wl-head"><span class="wl-role">${r.role}</span>` +
      `<span class="wl-tiers">${tiers}</span></div>` +
      `<div class="wl-cur" title="${r.file || ""}">${cur}</div>`;
    const ov = document.createElement("input");
    ov.type = "text";
    ov.className = "wl-ov";
    ov.dataset.role = r.role;
    ov.autocomplete = "off";
    ov.placeholder = "override (percorso file)";
    row.appendChild(ov);
    host.appendChild(row);
  }
}

function collectOpts() {
  const o = { level: $("level").value };
  const tier = $("tier") ? $("tier").value : ""; if (tier) o.tier = tier;
  const px = $("proxy") ? $("proxy").value.trim() : ""; if (px) o.proxy = px;
  const ff = $("flag_format").value.trim(); if (ff) o.flag_format = ff;
  const mt = $("max_time").value.trim(); if (mt) o.max_time = parseInt(mt, 10);
  for (const k of ["cookie", "creds", "path"]) { const v = $(k).value.trim(); if (v) o[k] = v; }
  const h = $("header").value.trim(); if (h) o.header = [h];
  const wl = {};
  document.querySelectorAll("#wordlists .wl-ov").forEach((i) => {
    const v = i.value.trim(); if (v) wl[i.dataset.role] = v;
  });
  if (Object.keys(wl).length) o.wordlists = wl;
  const addDir = $("wl-add") ? $("wl-add").value.trim() : ""; if (addDir) o.wordlist_dirs = [addDir];
  return o;
}

async function resolveTarget() {
  const f = $("file").files[0];
  if (f) {
    const fd = new FormData(); fd.append("file", f);
    const r = await fetch("/api/upload", { method: "POST", body: fd });
    if (!r.ok) throw new Error("upload fallito");
    return { target: (await r.json()).path, name: f.name };
  }
  const t = $("target").value.trim();
  return { target: t, name: t };
}

async function launch(unitNames) {
  if (running()) return;
  setStatus("preparo…");
  let tgt;
  try { tgt = await resolveTarget(); } catch (e) { setStatus(String(e.message || e)); return; }
  if (!tgt.target) { setStatus("indica un bersaglio o un file"); return; }

  resetView(tgt.name);
  const body = Object.assign({ target: tgt.target }, collectOpts());
  if (unitNames && unitNames.length) body.units = unitNames;

  const r = await fetch("/api/run", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (r.status === 409) { setStatus("una run è già in corso"); return; }
  if (!r.ok) { setStatus("avvio fallito"); return; }
  currentRun = (await r.json()).run_id;

  setState("scanning"); setStatus("in corso…");
  $("run-all").disabled = true; $("run-sel").disabled = true; $("cancel").disabled = false;
  es = new EventSource("/api/events/" + currentRun);
  es.onmessage = onEvent;
  es.onerror = () => {};
}

$("run-all").addEventListener("click", () => launch(null));
// Invio nel dock di lancio = avvia tutto (il bersaglio è spesso l'ultima cosa digitata)
const launchForm = document.querySelector(".launch");
if (launchForm) launchForm.addEventListener("submit", (e) => { e.preventDefault(); launch(null); });
$("run-sel").addEventListener("click", () => launch([...selected]));
$("cancel").addEventListener("click", () => { if (currentRun) fetch("/api/cancel/" + currentRun, { method: "POST" }); });
$("file").addEventListener("change", () => {
  const f = $("file").files[0];
  $("file-label").textContent = f ? f.name.slice(0, 16) : "File";
  $("file-label").classList.toggle("set", !!f);
});

const BURP_DEFAULT = "127.0.0.1:8080";
if ($("burp") && $("proxy")) {
  $("burp").addEventListener("change", () => {
    const px = $("proxy");
    if ($("burp").checked) { if (!px.value.trim()) px.value = BURP_DEFAULT; }
    else if (px.value.trim() === BURP_DEFAULT) { px.value = ""; }
  });
  // se l'utente scrive un proxy a mano, riflettilo sulla spunta
  $("proxy").addEventListener("input", () => {
    $("burp").checked = $("proxy").value.trim() === BURP_DEFAULT;
  });
}

loadUnits();
loadWordlists();
