// Coralis — «Revisar»: the index of measures (all / to review / reviewed / conflicts), why a measure is
// doubtful, «Marcar revisado» (a mark, never a change of notes), hearing the measure as it is now, and saving
// by itself with the score updated in the background (no «Rehacer partitura» to remember).
// Shares the page's global scope with index.html (le, $, show, esc, showMeasure, saveLyricNotes…).

const RULE_ES = {
  duracion: "duración", votacion: "las lecturas no coinciden", sintesis: "la imagen no confirma las notas",
  letra: "letra", melodia: "melodía", rango: "fuera del rango de la voz", coherencia: "coherencia entre voces",
  alteraciones: "alteraciones", unisono: "voz perdida o unísono", estructura: "estructura", repeticion: "repetición",
};
const rvw = {items: [], byIndex: {}, filter: "todo", auto: null, state: "idle"};

async function rvwLoad() {   // called when the editor opens and after each update of the score
  if (!le) return;
  let r = {measures: []};
  try { r = await pywebview.api.review_index(le.run_dir); } catch (e) { r = {measures: []}; }
  rvw.items = r.measures || [];
  rvw.byIndex = Object.fromEntries(rvw.items.map((x) => [x.index, x]));
  try { rvw.filter = localStorage.getItem("coralis.rvwFilter") || "todo"; } catch (e) { /* */ }
  $("rvwFilter").value = rvw.filter;
  rvwRender(); rvwCurrent();
}

function rvwState(x) {   // to review: doubtful and not reviewed yet; a conflict: the readers disagreed
  if (!x) return "ok";
  if (x.reviewed) return "revisado";
  if (x.doubt) return x.conflict ? "conflicto" : "dudoso";
  return "ok";
}
function rvwShown() {
  const f = rvw.filter, it = rvw.items;
  if (f === "revisar") return it.filter((x) => x.doubt && !x.reviewed).sort((a, b) => b.severity - a.severity || a.index - b.index);
  if (f === "revisados") return it.filter((x) => x.reviewed);
  if (f === "conflictos") return it.filter((x) => x.conflict && !x.reviewed);
  return it;
}
function rvwRender() {
  const shown = rvwShown(), cur = le ? le.data.measures[le.k].index : -1;
  const mark = {revisado: "✓", conflicto: "⇄", dudoso: "⚠", ok: ""};
  $("rvwGrid").innerHTML = shown.length ? shown.map((x) => {
    const st = rvwState(x);
    const tip = x.reasons.length ? x.reasons.map((r) => `${RULE_ES[r.rule] || r.rule}: ${r.text}`).join("\n") : "Sin avisos";
    return `<button class="rvw-cell rvw-${st}${x.index === cur ? " cur" : ""}" title="${esc(tip)}" onclick="rvwGo(${x.index})">${esc(x.label)}${mark[st] ? " " + mark[st] : ""}</button>`;
  }).join("") : '<p class="hint" style="margin:4px 0">Ningún compás en esta lista.</p>';
  const n = (f) => rvw.items.filter(f).length;
  const todo = n((x) => x.doubt && !x.reviewed);
  $("rvwSum").textContent = `${todo} por revisar · ${n((x) => x.reviewed)} revisados · ${rvw.items.length} compases`;
  for (const [v, t] of [["todo", `Todos (${rvw.items.length})`], ["revisar", `Por revisar (${todo})`],
                        ["revisados", `Revisados (${n((x) => x.reviewed)})`], ["conflictos", `Lecturas en desacuerdo (${n((x) => x.conflict && !x.reviewed)})`]])
    $("rvwFilter").querySelector(`option[value="${v}"]`).textContent = t;
}
function rvwGo(index) {
  const k = le.data.measures.findIndex((m) => m.index === index);
  if (k >= 0) showMeasure(k, 0);
}

function rvwCurrent() {   // under the measure: why it is doubtful, and the «revisado» mark
  if (!le || !$("rvwWhy")) return;
  const x = rvw.byIndex[le.data.measures[le.k].index];
  const st = rvwState(x);
  $("rvwWhy").innerHTML = !x ? "" : x.reasons.length
    ? "<b>Por qué revisarlo:</b> " + x.reasons.map((r) => `<span class="rvw-why">${esc(RULE_ES[r.rule] || r.rule)}${r.voice ? " (" + esc(r.voice) + ")" : ""} — ${esc(r.text)}</span>`).join(" ")
    : (x.doubt ? "Marcado como dudoso por la votación." : "Sin avisos en este compás.");
  $("rvwMark").textContent = x && x.reviewed ? "✓ Revisado (quitar)" : "✓ Marcar revisado";
  $("rvwMark").classList.toggle("on", !!(x && x.reviewed));
  $("rvwState").textContent = {revisado: "revisado por ti", conflicto: "las lecturas no coinciden", dudoso: "por revisar", ok: ""}[st];
  rvwRender();
}

async function rvwToggle() {
  const x = rvw.byIndex[le.data.measures[le.k].index];
  if (!x) return;
  x.reviewed = !x.reviewed;
  await pywebview.api.set_reviewed(le.run_dir, x.index, x.reviewed);
  rvwCurrent();
  if (x.reviewed) $("leStatus").textContent = `Compás ${x.label} marcado como revisado (las notas no cambian).`;
}

function rvwNext(dir) {   // the next measure still to review (doubtful and not reviewed), by order of the hymn
  const idx = le.data.measures[le.k].index;
  const todo = rvw.items.filter((x) => x.doubt && !x.reviewed).map((x) => x.index);
  const t = dir > 0 ? todo.find((i) => i > idx) : [...todo].reverse().find((i) => i < idx);
  if (t == null) { $("leStatus").textContent = todo.length ? (dir > 0 ? "No hay más por revisar adelante." : "No hay más por revisar antes.") : "✓ No queda nada por revisar."; return; }
  rvwGo(t);
}

// ------------------------------------------------------------------ hearing the measure (the 4 voices as they are now)
function rvwNum(s) { s = String(s); if (s.includes("/")) { const [a, b] = s.split("/"); return +a / +b; } return +s; }
function rvwMidi(p) {
  const x = parsePitch(p);
  return 12 * (x.octave + 1) + {C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11}[x.step] + x.alter;
}
async function rvwListen(onlyVoice = null) {
  if (!le) return;
  const m = le.data.measures[le.k];
  const notes = [];
  for (const v of VOICE_IDS) {
    if (onlyVoice && v !== onlyVoice) continue;
    for (const e of eventsOf(m, v)) if (e.pitch && !e.filled) notes.push([rvwMidi(e.pitch), rvwNum(e.offset), rvwNum(e.duration)]);
  }
  if (!notes.length) { $("leStatus").textContent = "Este compás no tiene notas."; return; }
  $("rvwListen").disabled = true;
  try {
    await laReady([...new Set(notes.map((n) => n[0]))]);
    laStop();
    const sec = 60 / 80, t0 = LA.ctx.currentTime + 0.05;   // ♩ = 80
    for (const [midi, on, dur] of notes) laNote(midi, t0 + on * sec, dur * sec, 0.6);
  } catch (e) { $("leStatus").textContent = "No se pudo tocar el compás: " + (e && e.message || e); }
  setTimeout(() => { $("rvwListen").disabled = false; }, 600);
}

// ------------------------------------------------------------------ saving by itself; the score updated behind
function rvwSoon() {   // called by changed(): saves 1,5 s after the last change
  if (!le) return;
  clearTimeout(rvw.auto);
  rvw.auto = setTimeout(() => { if (le && le.dirty) saveLyricNotes(false); }, 1500);
}
async function rvwUpdate() {   // after a save: the score, the copy and what depends on them, in the background
  if (!le) return;
  rvwStatus("updating");
  const r = await pywebview.api.autosave_rebuild(le.run_dir);
  if (!r || !r.ok) rvwStatus("error", (r && r.error) || "no se pudo empezar");
}
function rvwStatus(state, msg = "") {
  rvw.state = state;
  const t = {updating: "✓ Guardado · actualizando la partitura…", done: "✓ Guardado · partitura al día",
             error: `⚠ Guardado, pero no se pudo actualizar la partitura: ${msg}`}[state] || "";
  if (t) $("leStatus").textContent = t;
  $("leRebuild").textContent = state === "error" ? "Reintentar" : "Actualizar partitura";
  show("leRebuild", state === "error");
}
function onAutoRebuild(r) {
  if (!le || r.run_dir !== le.run_dir) { if (typeof loadHistory === "function") loadHistory(); return; }
  if (r.state === "error") { rvwStatus("error", r.message); return; }
  if (le.dirty) return;   // more changes are on their way: they bring their own update
  rvwStatus(r.pending ? "updating" : "done");
  rvwLoad();   // the doubtful measures may have changed
}

window.addEventListener("DOMContentLoaded", () => {
  $("rvwFilter").addEventListener("change", () => {
    rvw.filter = $("rvwFilter").value;
    try { localStorage.setItem("coralis.rvwFilter", rvw.filter); } catch (e) { /* */ }
    rvwRender();
  });
  $("rvwMark").addEventListener("click", rvwToggle);
  $("rvwListen").addEventListener("click", () => rvwListen(null));
  document.addEventListener("keydown", (ev) => {   // ⌥N / ⌥⇧N: next/previous to review · ⌥R: reviewed · ⌥P: hear it
    if (!le || $("lynotes").classList.contains("hidden") || !ev.altKey || ev.metaKey || ev.ctrlKey) return;
    if (ev.code === "KeyN") { ev.preventDefault(); rvwNext(ev.shiftKey ? -1 : 1); }
    else if (ev.code === "KeyR") { ev.preventDefault(); rvwToggle(); }
    else if (ev.code === "KeyP") { ev.preventDefault(); rvwListen(null); }
  }, true);
});
