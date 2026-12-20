// Coralis — practising a part in the player: «Mi cuerda» + «Cómo» (presets built from the existing
// volume / Destacar / Sola controls), the session of each hymn (where you were, speed, tone, stretch, mix),
// «Compases difíciles» (marcadores.json in the hymn's folder), speeding up a little each time round, and the
// score in the whole window. Shares the page's global scope with index.html (pl, $, show, esc…).

const pr = {pending: null};   // a preset asked from another tab (e.g. «Mi voz con piano» opens the track)

function prSung() {   // the voices of the hymn that are sung (not the piano, instruments or «Para mi voz»)
  return pl.data.voices.filter((v) => !v.inst && v.id !== "piano" && !v.mine);
}
function prMode() { return pl && pl.mine ? null : pl && pl.accomp ? "pista" : "coro"; }

function prSetup() {   // called by openPlayer once the voices are known
  const mode = prMode(), sung = pl ? prSung() : [];
  show("plPractice", !!mode && sung.length > 1);
  if (!mode) return;
  $("prVoice").innerHTML = sung.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join("");
  const remembered = localStorage.getItem("coralis.prVoice");
  if (sung.some((v) => v.id === remembered)) $("prVoice").value = remembered;
  pl.prMix = null;
  $("prMode").value = mode === "pista" ? "piano" : "all";
  show("prRestore", false);
  prMarksLoad();
}

function prSync() {   // «Destacar» / «Sola» pressed below: the panel says the same
  if (!pl || !prMode()) return;
  const id = pl.solo || pl.hl;
  if (id && [...$("prVoice").options].some((o) => o.value === id)) $("prVoice").value = id;
  const sung = prSung(), others = sung.filter((v) => v.id !== id);
  let m = "custom";
  if (pl.solo) m = "solo";
  else if (pl.hl && pl.vol[pl.hl] >= 0.9 && others.every((v) => Math.abs(pl.vol[v.id] - 0.25) < 0.01)) m = "hl";
  else if (!pl.hl && sung.every((v) => Math.abs(pl.vol[v.id] - 0.8) < 0.01)) m = "all";
  $("prMode").value = m;
}

function prMixed() {   // a volume moved by hand: that is «Mi mezcla»
  if (!pl || !prMode()) return;
  $("prMode").value = "custom"; pl.prMix = null; show("prRestore", false);
}

function prApply(m, voice) {
  if (!pl || !prMode()) return;
  voice = voice || $("prVoice").value;
  if (m === "piano" && prMode() === "coro") { prToTrack(voice); return; }
  if ($("prMode").value === "custom" || !pl.prMix) pl.prMix = mixSnapshot();   // what to go back to
  const sung = prSung();
  pl.solo = null; pl.hl = null;
  if (m === "all") sung.forEach((v) => { pl.vol[v.id] = 0.8; });
  else if (m === "hl") { pl.hl = voice; sung.forEach((v) => { pl.vol[v.id] = v.id === voice ? 1 : 0.25; }); }
  else if (m === "solo") { pl.hl = voice; pl.solo = voice; pl.vol[voice] = Math.max(pl.vol[voice], 0.8); }
  else if (m === "minus") sung.forEach((v) => { pl.vol[v.id] = v.id === voice ? 0 : 0.8; });
  else if (m === "piano") {   // the track: my voice as the guide, the other voices silent, the instruments as they are
    pl.hl = voice; sung.forEach((v) => { pl.vol[v.id] = v.id === voice ? 0.9 : 0; });
  }
  $("prMode").value = m;
  try { localStorage.setItem("coralis.prVoice", voice); } catch (e) { /* convenience */ }
  applyGains(); renderVoices();
  show("prRestore", !!pl.prMix);
}

function prRestoreMix() {
  if (!pl || !pl.prMix) return;
  mixRestore(pl.prMix); pl.prMix = null;
  $("prMode").value = "custom"; show("prRestore", false);
}

function prToTrack(voice) {   // «Mi voz con piano» from the choir: the Acompañamiento tab, with my voice as the guide
  pr.pending = {voice, mode: "piano"};
  try { localStorage.setItem("coralis.prVoice", voice); } catch (e) { /* convenience */ }
  if (ws.run === pl.run_dir) { wsGo("acomp"); return; }
  const run = pl.run_dir;
  closePlayer(true); accompPrefs(); openPlayer(run, trackOpts(run));
}

// ------------------------------------------------------------------ session of each hymn (not the score itself)
function prKey() { return `coralis.session.${prMode()}:${pl.run_dir}`; }

function prSaveSession() {
  if (!pl || !pl.data || !prMode()) return;
  const s = {v: 1, tempo: tempoValue(), shift: pl.shift, from: +$("plFrom").value || 1,
             loop: $("plLoop").checked, a: +$("plLoopA").value || 1, b: +$("plLoopB").value || 1,
             voice: $("prVoice").value, mode: $("prMode").value, side: $("plSide").value,
             measures: pl.data.measures.length};
  if (s.mode === "custom") s.vol = Object.assign({}, pl.vol);
  try { localStorage.setItem(prKey(), JSON.stringify(s)); } catch (e) { /* convenience */ }
}

async function prRestoreSession() {   // where you left it; if the hymn changed size, only what still fits
  if (!pl || !prMode()) return;
  let s = null;
  try { s = JSON.parse(localStorage.getItem(prKey()) || "null"); } catch (e) { s = null; }
  const ask = pr.pending; pr.pending = null;
  if (s && s.v === 1) {
    const n = pl.data.measures.length, same = s.measures === n;
    if (prMode() === "coro" && s.tempo) setTempo(s.tempo);
    if (same) {
      $("plFrom").value = Math.min(n, Math.max(1, s.from || 1));
      $("plLoopA").value = Math.min(n, s.a || 1); $("plLoopB").value = Math.min(n, s.b || 1);
      $("plLoop").checked = !!s.loop;
      if (s.from > 1) showPos(pl.data.measures[+$("plFrom").value - 1].start);
    } else if (s.from > 1 || s.loop) {
      $("plLoad").textContent += " (El himno cambió desde la última vez: empieza desde el principio.)";
    }
    if ([...$("prVoice").options].some((o) => o.value === s.voice)) $("prVoice").value = s.voice;
    if (s.mode === "custom" && s.vol) {
      for (const [k, x] of Object.entries(s.vol)) if (k in pl.vol) pl.vol[k] = x;
      applyGains(); renderVoices(); $("prMode").value = "custom";
    } else if (s.mode && s.mode !== "custom" && !ask && !(s.mode === "piano" && prMode() === "coro")) prApply(s.mode);
    if (s.side === "split" && pl.hl) { $("plSide").value = "split"; $("plSide").dispatchEvent(new Event("change")); }
    if (s.shift) await setShift(s.shift);
  }
  if (ask && [...$("prVoice").options].some((o) => o.value === ask.voice)) prApply(ask.mode, ask.voice);
  if (typeof plSummaries === "function") plSummaries();
}

// ------------------------------------------------------------------ speeding up each time round (off by default)
function prRampNext() {   // the next tempo, or null: called just before the stretch starts again
  if (!$("prRamp").checked) return null;
  const now = tempoValue(), step = Math.max(1, Math.min(20, +$("prRampStep").value || 2));
  const to = Math.max(20, Math.min(240, +$("prRampTo").value || now));
  if (now >= to) return null;
  const t = Math.min(to, now + step);
  $("plTempo").value = t;
  return 60 / (t * pl.beatQ);
}

// ------------------------------------------------------------------ «Compases difíciles»
function prNumbers() {   // the hymn's measure number → index in this player (the first one that is not intro/final)
  const m = {};
  pl.data.measures.forEach((x, i) => { const k = String(x.number); if (!(k in m) && !x.intro && !x.coda) m[k] = i; });
  return m;
}
function prIndexText(i) { return String(pl.data.measures[i].number); }

async function prMarksLoad() {
  pl.marks = [];
  try { pl.marks = await pywebview.api.marks_get(pl.run_dir); } catch (e) { pl.marks = []; }
  prMarksRender();
}
function prMarksRender() {
  if (!pl) return;
  const nums = prNumbers();
  $("prMarks").innerHTML = pl.marks.length ? pl.marks.map((m, j) => {
    const ok = m.from in nums && m.to in nums;
    return `<div class="pr-mark"><span>Compás ${esc(m.from)}${m.to !== m.from ? "–" + esc(m.to) : ""}${m.note ? " · " + esc(m.note) : ""}
      ${ok ? "" : '<em class="hint">(ya no está en este himno)</em>'}</span>
      <button class="btn" ${ok ? "" : "disabled"} onclick="prMarkGo(${j}, false)">Ir</button>
      <button class="btn" ${ok ? "" : "disabled"} onclick="prMarkGo(${j}, true)">🔁 Repetir</button>
      <button class="btn" title="Quitar" onclick="prMarkDel(${j})">✕</button></div>`;
  }).join("") : '<p class="hint" style="margin:4px 0 0">Todavía no hay compases marcados.</p>';
  const s = $("plSum_marks"); if (s) s.textContent = pl.marks.length ? `${pl.marks.length} marcado(s)` : "";
}
async function prMarkAdd() {
  const n = pl.data.measures.length;
  let a = Math.max(1, Math.min(n, +$("prMarkA").value || 1)), b = Math.max(1, Math.min(n, +$("prMarkB").value || a));
  if (b < a) [a, b] = [b, a];
  pl.marks.push({from: prIndexText(a - 1), to: prIndexText(b - 1), note: $("prMarkNote").value.trim()});
  $("prMarkNote").value = "";
  if (!await pywebview.api.marks_save(pl.run_dir, pl.marks)) $("plLoad").textContent = "No se pudo guardar el marcador.";
  prMarksRender();
}
async function prMarkDel(j) {
  pl.marks.splice(j, 1);
  await pywebview.api.marks_save(pl.run_dir, pl.marks);
  prMarksRender();
}
function prMarkGo(j, repeat) {
  const m = pl.marks[j], nums = prNumbers();
  if (!(m.from in nums)) return;
  const a = nums[m.from], b = nums[m.to] != null ? nums[m.to] : a;
  if (repeat) {
    $("plLoopA").value = a + 1; $("plLoopB").value = b + 1; $("plLoop").checked = true;
    const sec = document.querySelector('#plSecs [data-sec="loop"]'); if (sec) sec.open = true;
    loopChanged();
  }
  goToMeasure(a);
  if (typeof plSummaries === "function") plSummaries();
}

// ------------------------------------------------------------------ the score in the whole window
function svFull(on) {
  const card = $("plScoreCard");
  if (!card) return;
  on = on == null ? !card.classList.contains("sv-full") : on;
  card.classList.toggle("sv-full", on);
  $("svFull").textContent = on ? "✕ Salir de pantalla completa" : "⛶ Pantalla completa";
  if (on) $("svPlay").textContent = pl && pl.playing ? "⏸" : "▶";
}

window.addEventListener("DOMContentLoaded", () => {
  $("prVoice").addEventListener("change", () => {
    const m = $("prMode").value;
    if (m !== "custom" && m !== "all") prApply(m); else try { localStorage.setItem("coralis.prVoice", $("prVoice").value); } catch (e) { /* */ }
  });
  $("prMode").addEventListener("change", () => { if ($("prMode").value !== "custom") prApply($("prMode").value); });
  $("prRestore").addEventListener("click", prRestoreMix);
  $("prMarkAdd").addEventListener("click", prMarkAdd);
  $("prRampTo").addEventListener("focus", () => { if (!$("prRampTo").dataset.touched) $("prRampTo").value = tempoValue() + 20; });
  $("prRampTo").addEventListener("input", () => { $("prRampTo").dataset.touched = "1"; });
  $("svFull").addEventListener("click", () => svFull());
  $("svPlay").addEventListener("click", () => { if (!$("plPlay").disabled) { $("plPlay").click(); setTimeout(() => svFull(true), 50); } });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && $("plScoreCard").classList.contains("sv-full")) svFull(false);
  });
  // the stretch being repeated → offered as the next mark
  for (const id of ["plLoopA", "plLoopB", "plFrom"]) $(id).addEventListener("change", () => {
    if (!pl) return;
    $("prMarkA").value = id === "plFrom" ? $("plFrom").value : $("plLoopA").value;
    $("prMarkB").value = id === "plFrom" ? $("plFrom").value : $("plLoopB").value;
  });
  window.addEventListener("beforeunload", prSaveSession);
});
