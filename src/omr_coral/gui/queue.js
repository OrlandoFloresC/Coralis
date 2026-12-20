// Coralis — queues. Importing: more scores can be added while one is being read; they are read one after the
// other (reading takes the whole computer), each with its state, removable while waiting, retried if it failed.
// Saving («⬇ Guardar…» / «⬇ Exportar»): ready-made sets (audios per voice, videos per voice, rehearsal material,
// scores), each file with its state, «Cancelar» after the current one (never half a file), «Reintentar» only
// what failed. Shares the global scope with index.html (files, lyrics, start, pl, runSave, svMark…).

const iq = {items: [], running: null, done: []};   // import queue: {paths, names, lyrics, title}

function iqConverting() { return !!iq.running || !$("progress").classList.contains("hidden"); }

function iqAdd() {   // «Agregar a la cola» while another one is being read
  if (!files.length) return;
  iq.items.push({paths: files.map((f) => f.path), names: files.map((f) => f.name), lyrics: lyrics ? lyrics.path : null,
                 title: $("title").value.trim() || null});
  files = []; renderFiles(); setLyrics(null); $("title").value = "";
  iqRender();
}

async function iqStart(item) {   // like «Convertir», for an item of the queue
  iq.running = item;
  const res = await pywebview.api.start(item.paths, item.lyrics, item.title);
  if (!res.ok) { iq.running = null; iqFinished(false, res.error); return; }
  show("result", false); show("progress", true);
  $("bar").classList.add("indet"); $("msg").textContent = `Empezando «${iqName(item)}»…`;
  t0 = Date.now();
  clearInterval(timer);
  timer = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    $("elapsed").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }, 1000);
  iqRender();
}

function iqName(it) { return it.title || it.names[0] + (it.names.length > 1 ? ` (+${it.names.length - 1})` : ""); }

function iqFinished(ok, error) {   // called when a conversion ends (well or not): the next one starts
  const it = iq.running;
  if (it) iq.done.push(Object.assign({}, it, {ok, error}));
  iq.running = null;
  const next = iq.items.shift();
  if (next) setTimeout(() => iqStart(next), 300);
  iqRender();
}

function iqRetry(j) {
  const it = iq.done.splice(j, 1)[0];
  if (!it) return;
  delete it.ok; delete it.error;
  if (iqConverting()) iq.items.push(it); else iqStart(it);
  iqRender();
}

function iqRemove(j) { iq.items.splice(j, 1); iqRender(); }

function iqRender() {
  const el = $("impQueue");
  if (!el) return;
  const bad = iq.done.map((d, j) => [d, j]).filter(([d]) => !d.ok);
  const rows = [];
  if (iq.running) rows.push(`<li>⏳ Leyendo: <b>${esc(iqName(iq.running))}</b></li>`);
  iq.items.forEach((it, j) => rows.push(`<li>• En cola: ${esc(iqName(it))} <button class="icon-btn" title="Quitar de la cola" onclick="iqRemove(${j})">✕</button></li>`));
  bad.forEach(([d, j]) => rows.push(`<li>⚠ No se pudo: ${esc(iqName(d))} <span class="hint">${esc(d.error || "")}</span>
      <button class="btn" style="padding:1px 8px" onclick="iqRetry(${j})">Reintentar</button></li>`));
  el.innerHTML = rows.length ? `<b>Cola de lectura</b><ul style="margin:4px 0 0;padding-left:18px">${rows.join("")}</ul>` : "";
  show("impQueue", rows.length > 0);
  const busy = iqConverting();
  $("go").textContent = busy ? "Agregar a la cola" : "Convertir";
}

// ------------------------------------------------------------------ saving: sets and a queue with states
const SV_PRESETS = {
  audios: {label: "🎧 Audios por cuerda", keys: [["audio", "each-hl"]]},
  videos: {label: "🎬 Videos por cuerda", keys: [["video", "each-hl"]]},
  ensayo: {label: "📦 Material de ensayo", keys: [["audio", "each-hl"], ["pdf", "*"], ["xml", "*"]]},
  partituras: {label: "🎼 Partituras", keys: [["pdf", "*"], ["xml", "*"], ["midi", "*"]]},
};
function svPresetButtons() {   // only the sets that can be made from this player
  const have = (w, who) => !!document.querySelector(who === "*" ? `#svList input[data-sv^="${w}|"]` : `#svList input[data-sv="${w}|${who}"]`);
  $("svPresets").innerHTML = Object.entries(SV_PRESETS)
    .filter(([, p]) => p.keys.some(([w, who]) => have(w, who)))
    .map(([k, p]) => `<button class="btn" type="button" onclick="svPreset('${k}')">${p.label}</button>`).join("");
}
function svPreset(k) {   // marks that set (the first choice of a kind when any will do)
  svMark(false);
  for (const [w, who] of SV_PRESETS[k].keys) {
    const box = who === "*" ? document.querySelector(`#svList input[data-sv^="${w}|"]`) : document.querySelector(`#svList input[data-sv="${w}|${who}"]`);
    if (box) { box.checked = true; const g = box.closest("details"); if (g) g.open = true; }
  }
  svCount();
}

const sq = {cancel: false, failed: [], running: false};
function sqLabel(key) {
  const box = document.querySelector(`#svList input[data-sv="${CSS.escape(key)}"]`);
  const [what] = key.split("|");
  return `${(SV_WHAT[what] || what).replace(/<[^>]+>/g, "")}: ${box ? box.nextElementSibling.textContent : key.slice(what.length + 1)}`;
}
function sqRender(rows) {
  $("plQueue").innerHTML = `<b>Guardando</b> ${sq.running ? '<button class="btn" style="padding:1px 8px" onclick="sq.cancel = true; this.disabled = true; this.textContent = \'Se detiene tras el actual…\'">Cancelar</button>' : ""}
    <ul style="margin:4px 0 0;padding-left:18px">${rows.map((r) => `<li>${r.icon} ${esc(r.label)}${r.msg ? ` <span class="hint">${esc(r.msg)}</span>` : ""}</li>`).join("")}</ul>
    ${!sq.running && sq.failed.length ? `<button class="btn" style="margin-top:4px" onclick="sqRetry()">Reintentar los ${sq.failed.length} que fallaron</button>` : ""}`;
  show("plQueue", true);
}
async function sqRun(files) {   // one after another; a file in progress is always finished (never left in half)
  sq.cancel = false; sq.failed = []; sq.running = true;
  const rows = files.map((k) => ({key: k, label: sqLabel(k), icon: "•", msg: ""}));
  sqRender(rows);
  for (const r of rows) {
    if (sq.cancel) { r.icon = "⏹"; r.msg = "cancelado"; sq.failed.push(r.key); continue; }
    r.icon = "⏳"; sqRender(rows);
    const [what, ...rest] = r.key.split("|");
    try { await runSave(what, rest.join("|")); } catch (e) { $("plLoad").textContent = "No se pudo: " + (e && e.message ? e.message : e); }
    const said = $("plLoad").textContent.trim();
    if (said.startsWith("✓")) { r.icon = "✓"; r.msg = said.replace(/\s*Abrir carpeta\s*$/, "").split(": ").pop(); }
    else { r.icon = "⚠"; r.msg = said || "no se guardó"; sq.failed.push(r.key); }
    sqRender(rows);
  }
  sq.running = false; sqRender(rows);
  const ok = rows.filter((r) => r.icon === "✓").length;
  $("plLoad").innerHTML = `${ok ? `✓ ${ok} archivo${ok > 1 ? "s" : ""} guardado${ok > 1 ? "s" : ""} en la carpeta del himno` : "No se guardó nada"}
    <button class="btn" style="padding:2px 10px;margin-left:6px" onclick='pywebview.api.open_result(${esc(JSON.stringify(pl.run_dir))}, "folder")'>Abrir carpeta</button>`;
  return rows;
}
function sqRetry() { const again = sq.failed.slice(); if (again.length) sqRun(again); }

// «⬇ Exportar» in the hymn's bar: the same list, from any tab (opens «Practicar» if it is not open)
async function wsExport() {
  if (!ws.run) return;
  if (!(pl && pl.run_dir === ws.run && !$("player").classList.contains("hidden"))) {
    await wsGo("practicar");
    for (let i = 0; i < 400 && !(pl && pl.data && !$("plSave").disabled); i++) await new Promise((r) => setTimeout(r, 100));
  }
  if (pl && !$("plSave").disabled) $("plSave").click();
}
