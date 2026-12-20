// Coralis — the library and each hymn's workspace (phase 1 of the user's plan, «PLAN_MEJORAS_CORALIS.md»).
// One list of hymns (the home screen); a hymn opens with a bar of tabs: Practicar · Mi voz · Acompañamiento ·
// Revisar · Archivos. The tabs reuse the screens that already exist (the player, «Para mi voz», the editor);
// nothing here changes how they work, only how one gets to them without looking for the hymn again.
// Shares the global scope with index.html and learn.js: no top-level name may repeat one of theirs
// (tests/test_gui_scripts.py checks it).

const ws = {run: null, title: "", own: false, fav: false, reviewed: false, tab: null};
const WS_TABS = [
  ["practicar", "▶ Practicar", "Escuchar las voces: destacar o dejar sola la tuya, velocidad, tono, repetir un tramo, ver la partitura y guardar audio, video, PDF…"],
  ["mivoz", "🎤 Mi voz", "Qué puedes cantar tú según tu voz (la melodía, una octava abajo, una segunda voz…), o un reparto para varias personas, y la letra con acordes para guitarra"],
  ["acomp", "🎹 Acompañamiento", "Una pista de piano (y otros instrumentos) hecha con la armonía del himno, ajustable"],
  ["revisar", "✎ Revisar", "Corregir notas, ritmo, letra, compases y signos viendo el original; completar voces; juntar compases"],
  ["archivos", "📁 Archivos", "Las partituras de este himno y todo lo que has guardado de él (audio, video, PDF, MIDI…)"],
];

const wsVisible = (id) => !!$(id) && !$(id).classList.contains("hidden");

function wsRenderBar() {
  $("wsTitle").textContent = ws.title;
  $("wsStar").textContent = ws.fav ? "★" : "☆";
  $("wsStar").classList.toggle("on", ws.fav);
  $("wsStar").title = ws.fav ? "Quitar de favoritos" : "Marcar como favorito";
  show("wsReviewed", !ws.own);
  $("wsReviewed").classList.toggle("on", ws.reviewed);
  $("wsReviewed").textContent = ws.reviewed ? "✓ Revisado" : "✓ Himno revisado";
  $("wsReviewed").title = ws.reviewed
    ? "Lo marcaste como revisado: no sale en «Necesitan atención». Toca para quitar la marca. Si luego aparece un compás dudoso nuevo (al rehacer o corregir), vuelve a contar."
    : "Ya lo revisaste: que no salga en «Necesitan atención» de la biblioteca. Es solo una marca: las notas no cambian y se quita con otro clic.";
  $("wsTabs").innerHTML = WS_TABS.map(([id, label, hint]) => {
    const off = id === "revisar" && ws.own;
    return `<button type="button" class="btn${ws.tab === id ? " on ws-on" : ""}" data-ws="${id}" ${off ? "disabled" : ""}
      title="${esc(off ? "Este himno lo hiciste tú (MuseScore o MusicXML): no hay lecturas que revisar. Corrígelo en MuseScore y ábrelo otra vez." : hint)}"
      onclick="wsGo('${id}')">${label}</button>`;
  }).join("");
  if (typeof rhBar === "function") rhBar();
}

// open a hymn of the library in its workspace (from the list, or from a quick action)
async function openHymn(run, tab = "practicar") {
  if (!(await wsLeave())) return;
  let r = histItems.find((x) => x.run_dir === run);
  if (!r) { histItems = await pywebview.api.history(); r = histItems.find((x) => x.run_dir === run) || {}; }
  Object.assign(ws, {run, title: r.title || "", own: !!r.own, fav: !!r.favorite, reviewed: !!r.hymn_reviewed, tab: null,
                     rehearsal: (typeof rh !== "undefined" && rh.next) || null});   // opened from «Ensayos», or not
  if (typeof rh !== "undefined") rh.next = null;
  show("home", false);
  show("wsBar", true);
  await wsGo(tab === "revisar" && ws.own ? "practicar" : tab);
}

// close whatever the workspace shows now; false if the user wants to stay (unsaved changes)
async function wsLeave() {
  if (wsVisible("player")) {
    if (vid && !confirm("Se está grabando un video. ¿Cancelarlo?")) return false;
    closePlayer(true);
  }
  if (wsVisible("lynotes")) {
    if (le && le.dirty) { clearTimeout(rvw.auto); await saveLyricNotes(false); }   // saved by itself
    if (le && le.dirty && !confirm("No se pudieron guardar los últimos cambios de Revisar. ¿Salir de todos modos?")) return false;
    le = null; document.body.classList.remove("wide"); show("lynotes", false);
  }
  if (wsVisible("review")) {
    if (Object.keys(rvChanges).length && !confirm("Hay cambios sin guardar en los signos. ¿Salir de todos modos?")) return false;
    rv = null; show("review", false);
  }
  if (wsVisible("lyrics")) {
    if (ly && $("lyText").value !== ly.original && !confirm("Hay cambios sin guardar en la letra. ¿Salir de todos modos?")) return false;
    ly = null; show("lyrics", false);
  }
  for (const id of ["myvoice", "wsFiles", "accomp"]) show(id, false);
  return true;
}

async function wsGo(tab) {
  if (!ws.run) return;
  if (tab === ws.tab && tab !== "archivos") return;
  if (!(await wsLeave())) return;
  ws.tab = tab;
  wsRenderBar();
  window.scrollTo(0, 0);
  if (tab === "practicar") return openPlayer(ws.run);
  if (tab === "acomp") {   // in a rehearsal, the track version chosen there
    accompPrefs();
    const ver = typeof rhVersionFor === "function" ? rhVersionFor(ws.run) : "";
    return openPlayer(ws.run, ver ? {version: ver} : trackOpts(ws.run));
  }
  if (tab === "revisar") return openLyricNotes(ws.run);
  if (tab === "mivoz") return wsMyVoice();
  if (tab === "archivos") return wsFiles();
}

// back to the library: its search and filter stay as they were
async function wsHome() {
  if (!(await wsLeave())) return;
  Object.assign(ws, {run: null, title: "", tab: null});
  show("wsBar", false);
  show("home", true);
  loadHistory();
}

// a screen of the workspace closed by its own «Volver»: «Para mi voz»'s player goes back to «Mi voz»
// (closePlayer does that); the signs and the text of the words go back to «Revisar»; the rest, to the library
function wsBack(from) {
  if (!ws.run) return false;
  if (from === "review" || from === "lyrics") { ws.tab = null; wsGo("revisar"); return true; }
  wsHome();
  return true;
}

async function wsToggleReviewed() {   // «✓ Himno revisado»: a mark only (see Api.set_hymn_reviewed)
  if (!ws.run || ws.own) return;
  const res = await pywebview.api.set_hymn_reviewed(ws.run, !ws.reviewed);
  if (!res || !res.ok) return;
  ws.reviewed = res.hymn_reviewed;
  const r = histItems.find((x) => x.run_dir === ws.run);
  if (r) Object.assign(r, {hymn_reviewed: res.hymn_reviewed, todo: res.todo, reviewed_all: res.reviewed_all});
  wsRenderBar();
}

async function wsToggleStar() {
  if (!ws.run) return;
  ws.fav = !ws.fav;
  await pywebview.api.set_favorite(ws.run, ws.fav);
  const r = histItems.find((x) => x.run_dir === ws.run);
  if (r) r.favorite = ws.fav;
  wsRenderBar();
}

// «Mi voz»: the screen «Para mi voz» with this hymn already chosen (its own list is not shown)
async function wsMyVoice() {
  await openMyVoice(true);
  mv.run = ws.run; mv.shift = 0; mv.base = 0;
  show("mvPick", false); show("mvHymn", true);
  mvLoad();
}

// «Archivos»: what Coralis made and what was saved from this hymn
async function wsFiles() {
  show("wsFiles", true);
  const d = esc(JSON.stringify(ws.run));
  const item = (what, label, hint) => `<button class="btn" type="button" title="${hint}"
    onclick='pywebview.api.open_result(${d}, "${what}")'>${label}</button>`;
  const has = (histItems.find((x) => x.run_dir === ws.run) || {});
  $("wsMain").innerHTML = item("score", "🎼 Para practicar (4 voces)", "Las 4 voces, una estrofa tras otra, en MuseScore: para la app de solfeo")
    + (has.has_digital ? item("digital", "🎼 Copia digital", "2 pentagramas como el original, con repeticiones y signos") : "")
    + (ws.own ? "" : item("report", "📋 Reporte", "Cada compás con su imagen, lo que entendió el programa y por qué es dudoso"))
    + item("folder", "📂 Abrir la carpeta", "Donde se guarda todo lo de este himno")
    + `<button class="btn primary" type="button" onclick="wsExport()" title="Audios, videos, PDF, partituras o MIDI: todo junto, por cuerda o uno por uno">⬇ Exportar…</button>`
    + (has.pending ? `<p class="hint" style="width:100%;margin:6px 0 0">Hay correcciones que la partitura todavía no tiene: se aplican solas antes de exportar o abrir.</p>` : "");
  $("wsList").innerHTML = `<li class="empty">Buscando…</li>`;
  const files = await pywebview.api.files_of(ws.run);
  if (!wsVisible("wsFiles")) return;
  const ICON = {partitura: "🎼", pdf: "📄", audio: "🎵", video: "🎬", midi: "🎹", texto: "🎸"};
  const size = (b) => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;
  $("wsList").innerHTML = files.length ? files.map((f) => `
    <li><div class="t"><b>${ICON[f.kind] || "📄"} ${esc(f.name)}</b><small>${esc(f.when)} · ${size(f.size)}</small></div>
      <div class="row"><button class="btn" type="button" onclick='wsOpenFile(${esc(JSON.stringify(f.name))})'>Abrir</button></div></li>`).join("")
    : `<li class="empty">Todavía no has guardado nada de este himno. En «Practicar», «Mi voz» o «Acompañamiento», usa «⬇ Guardar…».</li>`;
}
async function wsOpenFile(name) {
  if (!(await pywebview.api.open_file(ws.run, name))) $("wsMsg").textContent = "Ese archivo ya no está en la carpeta.";
}

// «Importar → Abrir una partitura propia»: hymns written by hand (.mscz / MusicXML) join the library
async function wsImportOwn() {
  const paths = await pywebview.api.pick_own();
  if (!paths.length) return;
  const errors = [], added = [];
  for (const [n, p] of paths.entries()) {
    $("ownMsg").textContent = `Abriendo ${n + 1} de ${paths.length}: ${p.split(/[\\/]/).pop()}…`;
    const r = await pywebview.api.import_own(p);
    if (r.ok) { if (!added.includes(r.title)) added.push(r.title); } else errors.push(r.error);
  }
  await loadHistory();
  if (added.length === 1 && !errors.length) { $("histSearch").value = added[0]; renderHistory(); }
  $("ownMsg").innerHTML = (added.length ? `✓ ${added.length === 1 ? "Agregado a la biblioteca" : added.length + " himnos agregados"}: ${esc(added.join(", "))}. ` : "")
    + (errors.length ? `<br>No se pudieron abrir: ${esc(errors.join(" · "))}` : "");
}

// «Mi voz» → «Practicar»: the written part of my voice, highlighted (nothing is arranged)
function wsPracticeMine() {
  const v = {soprano: "soprano", alto: "alto", tenor: "tenor", baritone: "tenor", bass: "bass"}[$("mvVoice").value];
  if (v) pr.pending = {voice: v, mode: "hl"};
  wsGo("practicar");
}
