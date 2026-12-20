// Coralis — «Acompañamiento»: the simple choices first (plan, style, intensity, instrument, beginning, end,
// instruments); the rest under «Opciones avanzadas»; which version is sounding, always said; the player's «Tono»
// told apart from major/minor and from the score. Runs once when loaded (the page is already parsed), before
// index.html remembers which sections are open. Shares the global scope with index.html.

(function ptAdvanced() {
  const secs = document.getElementById("ptSecs");
  if (!secs) return;
  const adv = document.createElement("details");
  adv.className = "pt-sec"; adv.dataset.sec = "advanced";
  adv.innerHTML = '<summary><b>⚙ Opciones avanzadas</b><span class="pt-sum" id="ptSum_advanced">estrofas e interludios, ' +
    'detalles del pianista, mayor o menor, cambiar solo unos compases</span></summary><div class="pt-sec-body pt-adv"></div>';
  const body = adv.querySelector(".pt-adv");
  for (const s of ["stanzas", "piano", "tone", "section"]) {
    const d = secs.querySelector(`:scope > details[data-sec="${s}"]`);
    if (d) body.appendChild(d);
  }
  const versions = secs.querySelector(':scope > details[data-sec="versions"]');
  secs.insertBefore(adv, versions || null);
  const tone = body.querySelector('details[data-sec="tone"] summary b');
  if (tone) tone.textContent = "🎼 Mayor o menor";
  const active = document.createElement("p");
  active.id = "ptActive"; active.className = "hint"; active.style.margin = "0 0 6px";
  const plans = document.getElementById("ptPlans");
  if (plans) plans.parentNode.insertBefore(active, plans);
})();

function ptActiveText() {   // which track is sounding: the one being adjusted, or a version saved by name
  const el = $("ptActive");
  if (!el || !pl || !pl.data || !pl.data.accomp) return;
  const v = pl.data.accomp.version || "";
  el.innerHTML = v
    ? `Suena la versión guardada <b>«${esc(v)}»</b>, tal como la guardaste. Si cambias algo, vuelves a la pista actual y la versión no se toca.`
    : "Suena <b>la pista actual</b> (la que vas ajustando; se guarda sola en la carpeta del himno).";
}

function ptToneHint() {   // the player's «Tono» only moves what sounds and what is saved, never the hymn's score
  const el = $("plToneHint");
  if (el) el.textContent = pl && pl.shift
    ? "Este tono vale para escuchar y para lo que guardes; la partitura del himno no cambia."
    : "";
}
