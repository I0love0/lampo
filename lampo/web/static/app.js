"use strict";

const $ = (id) => document.getElementById(id);
let currentRun = null;
let eventSource = null;

function setRunning(on) {
  $("run-btn").disabled = on;
  $("cancel-btn").disabled = !on;
  $("status").textContent = on ? "in corso…" : "";
}

function logLine(text) {
  const log = $("log");
  log.textContent += text + "\n";
  log.scrollTop = log.scrollHeight;
}

function addFinding(d) {
  const tb = $("findings").querySelector("tbody");
  const tr = document.createElement("tr");
  for (const key of ["value", "category", "tool", "command"]) {
    const td = document.createElement("td");
    td.textContent = d[key] != null ? String(d[key]) : "";
    tr.appendChild(td);
  }
  tb.appendChild(tr);
}

function showFlag(value) {
  const b = $("flag-banner");
  b.textContent = "FLAG: " + value;
  b.classList.remove("hidden");
}

function reset() {
  $("log").textContent = "";
  $("findings").querySelector("tbody").innerHTML = "";
  $("flag-banner").classList.add("hidden");
  $("report-link").classList.add("hidden");
}

function onEvent(ev) {
  const msg = JSON.parse(ev.data);
  const d = msg.data || {};
  switch (msg.kind) {
    case "unit_start": logLine("> " + d.category + " …"); break;
    case "tool_start": logLine("    $ " + (d.cmd || []).join(" ")); break;
    case "finding": logLine("  [" + d.category + "] " + d.value); addFinding(d); break;
    case "flag": logLine("  == FLAG: " + d.value); showFlag(d.value); break;
    case "unit_done": break;
    case "done": finish(d); break;
  }
}

function finish(d) {
  setRunning(false);
  if (eventSource) { eventSource.close(); eventSource = null; }
  if (d && d.flag) showFlag(d.flag);
  else logLine(d && d.cancelled ? "-- annullato --" : "-- flag: non disponibile --");
  if (currentRun) {
    const link = $("report-link");
    link.href = "/api/report/" + currentRun;
    link.classList.remove("hidden");
  }
}

async function collectOpts() {
  const opts = {};
  const level = $("level").value; if (level) opts.level = level;
  const ff = $("flag_format").value.trim(); if (ff) opts.flag_format = ff;
  const mt = $("max_time").value.trim(); if (mt) opts.max_time = parseInt(mt, 10);
  for (const k of ["cookie", "creds", "path"]) {
    const v = $(k).value.trim(); if (v) opts[k] = v;
  }
  const hdr = $("header").value.trim(); if (hdr) opts.header = [hdr];
  return opts;
}

async function resolveTarget() {
  const file = $("file").files[0];
  if (file) {
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch("/api/upload", { method: "POST", body: fd });
    if (!r.ok) throw new Error("upload fallito");
    return (await r.json()).path;
  }
  return $("target").value.trim();
}

$("run-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  reset();
  setRunning(true);
  try {
    const target = await resolveTarget();
    if (!target) { setRunning(false); $("status").textContent = "indica un bersaglio o un file"; return; }
    const opts = await collectOpts();
    const r = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ target }, opts)),
    });
    if (r.status === 409) { setRunning(false); $("status").textContent = "una run è già in corso"; return; }
    if (!r.ok) throw new Error("avvio fallito");
    currentRun = (await r.json()).run_id;
    eventSource = new EventSource("/api/events/" + currentRun);
    eventSource.onmessage = onEvent;
    eventSource.onerror = () => { /* lo stream si chiude a fine run */ };
  } catch (err) {
    setRunning(false);
    $("status").textContent = String(err.message || err);
  }
});

$("cancel-btn").addEventListener("click", async () => {
  if (currentRun) await fetch("/api/cancel/" + currentRun, { method: "POST" });
});
