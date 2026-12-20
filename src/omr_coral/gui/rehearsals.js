// Coralis — «🎼 Ensayos»: repertoires for an event or a rehearsal (name, date, the hymns in order, for each one
// its state, notes for the director and the track version to use). A hymn opens in its context (◀ anterior /
// siguiente ▶), and the whole repertoire can be exported (each hymn into its own folder, plus a copy together in
// Documentos/Coralis/Ensayos/<nombre>). Hymns are referred to by their folder: nothing is copied or duplicated.
// Shares the global scope with index.html and workspace.js (ws, openHymn, wsGo, sqRun…).

const rh = {items: [], open: null, picking: false};
const RH_STATUS = {pendiente: "Pendiente", practicando: "Practicando", listo: "Listo ✓"};

async function openRehearsals() {
  if (ws.run && !(await wsLeave())) return;
  ws.run = null; show("wsBar", false);
  show("home", false); show("learn", false); show("rehearsals", true);
  rh.items = await pywebview.api.rehearsals();
  rh.open = null; rhRender();
}
function closeRehearsals() {
  show("rehearsals", false); show("home", true);
  if (typeof loadHistory === "function") loadHistory();
}
const rhFolder = (run) => run.split(/[\\/]/).filter(Boolean).pop();
async function rhSave(msg = "") {
  const ok = await pywebview.api.rehearsals_save(rh.items.map((r) => Object.assign({}, r, {hymns: r.hymns.map(({run_dir, present, ...h}) => h)})));
  $("rhMsg").textContent = ok ? msg : "No se pudo guardar la lista de ensayos.";
}

function rhRender() {
  const r = rh.open != null ? rh.items[rh.open] : null;
  show("rhList", !r); show("rhOne", !!r);
  if (!r) {
    $("rhItems").innerHTML = rh.items.length ? rh.items.map((x, i) => {
      const ready = x.hymns.filter((h) => h.status === "listo").length;
      return `<li><div class="t"><b class="ws-open" onclick="rhOpen(${i})">${esc(x.name)}</b>
        <small>${x.date ? esc(x.date) + " · " : ""}${x.hymns.length} himno${x.hymns.length === 1 ? "" : "s"}${x.hymns.length ? ` · ${ready} listo${ready === 1 ? "" : "s"}` : ""}</small></div>
        <div class="row"><button class="btn" onclick="rhOpen(${i})">Abrir</button>
        <button class="btn" title="Borrar este ensayo (los himnos no se tocan)" onclick="rhDelete(${i})">🗑</button></div></li>`;
    }).join("") : '<li class="empty">Todavía no hay ensayos. Crea uno arriba: un nombre (y la fecha si quieres), y luego agrega los himnos.</li>';
    return;
  }
  $("rhName").value = r.name; $("rhDate").value = r.date || ""; $("rhNotes").value = r.notes || "";
  $("rhHymns").innerHTML = r.hymns.length ? r.hymns.map((h, j) => `
    <li class="rh-hymn" draggable="true" data-j="${j}">
      <span class="rh-grip" title="Arrastra para cambiar el orden">⠿</span>
      <div class="t" style="flex:1">
        <b>${j + 1}. ${h.present ? `<span class="ws-open" onclick="rhPlay(${j})">${esc(h.title)}</span>` : esc(h.title)}</b>
        ${h.present ? "" : '<small class="warn-text">⚠ Ya no está en la biblioteca (se borró o se cambió de nombre). Quítalo o vuelve a importarlo.</small>'}
        <div class="row" style="gap:8px;margin-top:4px;flex-wrap:wrap">
          <label>Estado <select onchange="rhSet(${j}, 'status', this.value)">${Object.entries(RH_STATUS).map(([k, t]) => `<option value="${k}" ${h.status === k ? "selected" : ""}>${t}</option>`).join("")}</select></label>
          ${h.present ? `<label title="La pista que se usa en este ensayo (las versiones guardadas en Acompañamiento)">Pista <select data-ver="${j}" onchange="rhSet(${j}, 'version', this.value)"><option value="">La pista actual</option>${h.version ? `<option value="${esc(h.version)}" selected>${esc(h.version)}</option>` : ""}</select></label>` : ""}
          <input type="text" placeholder="Notas de dirección (respiraciones, compases difíciles…)" value="${esc(h.notes || "")}" style="flex:1;min-width:200px"
            onchange="rhSet(${j}, 'notes', this.value)">
        </div>
      </div>
      <div class="row" style="flex-direction:column;gap:4px">
        <button class="icon-btn" title="Subir" ${j === 0 ? "disabled" : ""} onclick="rhMove(${j}, -1)">▲</button>
        <button class="icon-btn" title="Bajar" ${j === r.hymns.length - 1 ? "disabled" : ""} onclick="rhMove(${j}, 1)">▼</button>
        <button class="icon-btn" title="Quitar del ensayo (el himno no se borra)" onclick="rhRemove(${j})">✕</button>
      </div>
    </li>`).join("") : '<li class="empty">Agrega himnos de tu biblioteca con «＋ Agregar himnos».</li>';
  const ready = r.hymns.filter((h) => h.status === "listo").length;
  $("rhSum").textContent = r.hymns.length ? `${r.hymns.length} himnos · ${ready} listos` : "";
  rhVersions(r);
  rhDrag();
}
async function rhVersions(r) {   // the saved track versions of each hymn, for the «Pista» lists
  for (const [j, h] of r.hymns.entries()) {
    if (!h.present) continue;
    const vs = await pywebview.api.accomp_versions(h.run_dir);
    const sel = document.querySelector(`select[data-ver="${j}"]`);
    if (!sel || rh.items[rh.open] !== r) return;
    sel.innerHTML = `<option value="">La pista actual</option>` + vs.map((v) => `<option value="${esc(v.name)}" ${v.name === h.version ? "selected" : ""}>${esc(v.name)}</option>`).join("");
  }
}
function rhDrag() {   // reorder by dragging (the ▲ ▼ buttons do the same with the keyboard)
  let from = null;
  for (const li of document.querySelectorAll("#rhHymns .rh-hymn")) {
    li.addEventListener("dragstart", () => { from = +li.dataset.j; li.classList.add("drag"); });
    li.addEventListener("dragend", () => li.classList.remove("drag"));
    li.addEventListener("dragover", (ev) => ev.preventDefault());
    li.addEventListener("drop", (ev) => {
      ev.preventDefault();
      const to = +li.dataset.j;
      if (from == null || from === to) return;
      const hs = rh.items[rh.open].hymns, [x] = hs.splice(from, 1);
      hs.splice(to, 0, x); rhSave("Orden guardado."); rhRender();
    });
  }
}

async function rhCreate() {
  const name = $("rhNew").value.trim();
  if (!name) { $("rhMsg").textContent = "Escribe un nombre para el ensayo (p. ej. «Culto del sábado»)."; $("rhNew").focus(); return; }
  rh.items.push({id: String(Date.now()), name, date: $("rhNewDate").value || "", notes: "", hymns: []});
  $("rhNew").value = ""; $("rhNewDate").value = "";
  await rhSave(`✓ Ensayo «${name}» creado.`);
  rhOpen(rh.items.length - 1);
}
function rhOpen(i) { rh.open = i; rhRender(); }
async function rhDelete(i) {
  if (!confirm(`¿Borrar el ensayo «${rh.items[i].name}»? Los himnos no se tocan.`)) return;
  rh.items.splice(i, 1); await rhSave("Ensayo borrado."); rhRender();
}
function rhBack() { rh.open = null; rhRender(); }
function rhSet(j, key, val) { rh.items[rh.open].hymns[j][key] = val; rhSave("✓ Guardado."); if (key === "status") rhRender(); }
function rhMove(j, d) {
  const hs = rh.items[rh.open].hymns;
  [hs[j], hs[j + d]] = [hs[j + d], hs[j]];
  rhSave("Orden guardado."); rhRender();
  const btn = document.querySelectorAll("#rhHymns .rh-hymn")[j + d]; if (btn) btn.querySelector(d < 0 ? 'button[title="Subir"]' : 'button[title="Bajar"]')?.focus();
}
function rhRemove(j) { rh.items[rh.open].hymns.splice(j, 1); rhSave("Quitado del ensayo."); rhRender(); }
function rhField(key, el) { rh.items[rh.open][key] = el.value.trim(); rhSave("✓ Guardado."); }

// «＋ Agregar himnos»: several at once from the library (with the search), without repeating one already in
async function rhPick() {
  if (!histItems.length && typeof loadHistory === "function") await loadHistory();
  rh.picking = true; $("rhPickSearch").value = ""; rhPickRender();
  $("rhPickDlg").showModal();
}
function rhPickRender() {
  const r = rh.items[rh.open], have = new Set(r.hymns.map((h) => h.folder));
  const f = (x) => String(x).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const q = f($("rhPickSearch").value.trim());
  const list = histItems.filter((x) => !q || f(x.title).includes(q));
  $("rhPickList").innerHTML = list.map((x) => {
    const folder = rhFolder(x.run_dir), dup = have.has(folder);
    return `<label style="display:flex;gap:8px;align-items:center;margin:3px 0;font-weight:normal">
      <input type="checkbox" data-folder="${esc(folder)}" data-title="${esc(x.title)}" ${dup ? "disabled checked" : ""}>
      ${esc(x.title)}${dup ? ' <span class="hint">(ya está)</span>' : ""}</label>`;
  }).join("") || '<p class="hint">Ningún himno con ese nombre.</p>';
}
async function rhPickDone() {
  const boxes = [...document.querySelectorAll("#rhPickList input:checked:not(:disabled)")];
  const r = rh.items[rh.open];
  for (const b of boxes) r.hymns.push({folder: b.dataset.folder, title: b.dataset.title, status: "pendiente", notes: "", version: ""});
  if (boxes.length) await rhSave(`✓ ${boxes.length} himno${boxes.length > 1 ? "s" : ""} agregado${boxes.length > 1 ? "s" : ""}.`);
  rh.items = await pywebview.api.rehearsals();   // with each one checked against the library
  rhRender();
}

// ------------------------------------------------------------------ a hymn inside its rehearsal
async function rhPlay(j, tab = "practicar") {
  const r = rh.items[rh.open], h = r.hymns[j];
  if (!h || !h.present) return;
  show("rehearsals", false);
  rh.next = {i: rh.open, j};
  await openHymn(h.run_dir, tab);
}
function rhBar() {   // in the hymn's bar: the rehearsal, previous / next, back to the rehearsal
  const box = $("wsRh");
  const c = ws.rehearsal, r = c && rh.items[c.i];
  if (!r || !ws.run) { box.innerHTML = ""; show("wsRh", false); return; }
  const hs = r.hymns, prev = hs.slice(0, c.j).reverse().findIndex((h) => h.present), next = hs.slice(c.j + 1).findIndex((h) => h.present);
  const pj = prev < 0 ? null : c.j - 1 - prev, nj = next < 0 ? null : c.j + 1 + next;
  const h = hs[c.j];
  box.innerHTML = `<span>🎼 <b>${esc(r.name)}</b> · ${c.j + 1} de ${hs.length}</span>
    <button class="btn" ${pj == null ? "disabled" : ""} onclick="rhPlay(${pj}, ws.tab || 'practicar')">◀ Anterior</button>
    <button class="btn" ${nj == null ? "disabled" : ""} onclick="rhPlay(${nj}, ws.tab || 'practicar')">Siguiente ▶</button>
    <button class="btn" onclick="rhReturn()">Volver al ensayo</button>
    ${h && h.notes ? `<span class="hint">📝 ${esc(h.notes)}</span>` : ""}`;
  show("wsRh", true);
}
async function rhReturn() {
  const c = ws.rehearsal;
  if (!(await wsLeave())) return;
  ws.run = null; ws.rehearsal = null; show("wsBar", false); show("wsRh", false);
  show("home", false); show("rehearsals", true);
  rh.items = await pywebview.api.rehearsals();
  rh.open = c ? c.i : null; rhRender();
}
function rhVersionFor(run) {   // the track version this rehearsal uses for the hymn open now, or ""
  const c = ws.rehearsal, r = c && rh.items[c.i], h = r && r.hymns[c.j];
  return h && h.run_dir === run ? (h.version || "") : "";
}

// ------------------------------------------------------------------ exporting the whole rehearsal
async function rhExport() {
  const r = rh.items[rh.open], kind = $("rhExportKind").value;
  const hs = r.hymns.filter((h) => h.present);
  if (!hs.length) { $("rhMsg").textContent = "No hay himnos para exportar."; return; }
  if (!confirm(`Se va a guardar «${$("rhExportKind").selectedOptions[0].textContent}» de ${hs.length} himno(s), uno tras otro. Puede tardar. ¿Seguir?`)) return;
  const entries = [], failed = [];
  const keys = {audios: [["audio", "each-hl"]], partituras: [["pdf", "all"], ["xml", "all"], ["midi", "all"]],
                ensayo: [["audio", "each-hl"], ["pdf", "all"], ["xml", "all"]]}[kind];
  rh.exporting = true;
  for (const [n, h] of hs.entries()) {
    $("rhMsg").textContent = `Exportando ${n + 1} de ${hs.length}: ${h.title}…`;
    rh.next = {i: rh.open, j: r.hymns.indexOf(h)};
    show("rehearsals", false);
    await openHymn(h.run_dir, "practicar");
    for (let i = 0; i < 600 && !(pl && pl.run_dir === h.run_dir && pl.data && !$("plSave").disabled); i++) await new Promise((ok) => setTimeout(ok, 100));
    if (!(pl && pl.run_dir === h.run_dir)) { failed.push(h.title); continue; }
    buildSaveList();   // the choices this hymn offers (its voices)
    const pick = [];
    for (const [w, who] of keys) {
      const box = document.querySelector(`#svList input[data-sv="${w}|${who}"]`) || document.querySelector(`#svList input[data-sv^="${w}|"]`);
      if (box) pick.push(box.dataset.sv);
    }
    const rows = await sqRun(pick);
    const names = rows.filter((x) => x.icon === "✓").map((x) => x.msg).filter((m) => /\.\w+$/.test(m));
    if (rows.some((x) => x.icon !== "✓")) failed.push(h.title);
    entries.push([h.run_dir, names]);
  }
  rh.exporting = false;
  const res = await pywebview.api.rehearsal_collect(r.name, entries);
  await rhReturn();
  $("rhMsg").innerHTML = `${res.copied ? `✓ ${res.copied} archivo${res.copied > 1 ? "s" : ""} en <b>Ensayos/${esc(r.name)}</b> (cada himno en su carpeta numerada; los originales siguen en la carpeta de cada himno).
      <button class="btn" style="padding:1px 8px" onclick='pywebview.api.open_folder(${esc(JSON.stringify(res.folder))})'>Abrir carpeta</button>` : esc(res.error || "No se copió nada.")}
    ${failed.length ? `<br>⚠ Con problemas: ${esc(failed.join(", "))}. Ábrelos y usa «⬇ Exportar» → «Reintentar».` : ""}`;
}

window.addEventListener("DOMContentLoaded", () => {
  $("rhPickSearch").addEventListener("input", rhPickRender);
  $("rhPickDlg").addEventListener("close", () => { if ($("rhPickDlg").returnValue === "ok") rhPickDone(); });
});
