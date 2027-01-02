const EQ_FREQS = ["32Hz", "64Hz", "125Hz", "250Hz", "500Hz", "1kHz", "2kHz", "4kHz", "8kHz", "16kHz"];
const EQ_PRESETS = {
  Flat: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  "Bass Boost": [6, 5, 4, 2, 0, 0, 0, 1, 2, 2],
  "FPS Ayak Sesi": [-2, -1, 0, 1, 2, 3, 5, 6, 4, 2],
  "Müzik / Sinema": [4, 3, 1, 0, -1, 0, 2, 3, 4, 3],
};

function renderEqCurveSvg(gains) {
  const w = 600;
  const h = 86;
  const padX = 22;
  const padY = 14;
  const usableW = w - padX * 2;
  const usableH = h - padY * 2;
  const pts = gains.map((g, i) => {
    const x = padX + (i / (gains.length - 1)) * usableW;
    const norm = (12 - g) / 24;
    const y = padY + norm * usableH;
    return [x, y];
  });

  let d = `M ${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const cp1x = p1[0] + (p2[0] - p0[0]) / 6;
    const cp1y = p1[1] + (p2[1] - p0[1]) / 6;
    const cp2x = p2[0] - (p3[0] - p1[0]) / 6;
    const cp2y = p2[1] - (p3[1] - p1[1]) / 6;
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
  }

  const areaD = `${d} L ${pts[pts.length - 1][0].toFixed(1)} ${h} L ${pts[0][0].toFixed(1)} ${h} Z`;
  const midY = (h / 2).toFixed(1);

  return `
    <svg class="eq-curve-svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <defs>
        <linearGradient id="eqLineGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stop-color="#38bdf8"/>
          <stop offset="55%" stop-color="#818cf8"/>
          <stop offset="100%" stop-color="#c084fc"/>
        </linearGradient>
        <linearGradient id="eqFillGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.28"/>
          <stop offset="100%" stop-color="#a855f7" stop-opacity="0.01"/>
        </linearGradient>
        <filter id="eqGlow" x="-20%" y="-40%" width="140%" height="180%">
          <feGaussianBlur stdDeviation="3" result="blur"/>
          <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
        </filter>
      </defs>
      <line x1="0" y1="${midY}" x2="${w}" y2="${midY}" stroke="currentColor" stroke-opacity="0.12" stroke-dasharray="4 4" stroke-width="1"/>
      <path d="${areaD}" fill="url(#eqFillGrad)"/>
      <path d="${d}" fill="none" stroke="url(#eqLineGrad)" stroke-width="2.6" stroke-linecap="round" filter="url(#eqGlow)"/>
      ${pts.map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.4" fill="#0b0d12" stroke="#38bdf8" stroke-width="1.8"/>`).join("")}
    </svg>
  `;
}

function renderEqualizer(gains, subtitle) {
  return `
    <div class="card-header">
      <div>
        <div class="card-title">EQUALIZER</div>
        <div class="muted">${escapeHtml(subtitle)}</div>
      </div>
      <div class="pill-group eq-memory">
        <select class="field-input" aria-label="${t("eq_memory")}">
          <option value="A">A</option><option value="B">B</option><option value="C">C</option>
        </select>
        <button class="pill eq-store">${t("eq_store")}</button>
        <button class="pill eq-recall" disabled>${t("eq_recall")}</button>
      </div>
    </div>
    <div class="pill-group" id="eq-presets">
      ${Object.keys(EQ_PRESETS).map((name) => `<button class="pill eq-preset-btn" data-preset="${name}">${name}</button>`).join("")}
    </div>
    <div id="eq-curve" class="eq-curve-wrap">
      ${renderEqCurveSvg(gains)}
    </div>
    <div class="eq-grid">
      ${EQ_FREQS.map((freq, idx) => `
        <div class="eq-band">
          <span class="eq-val" id="eq-val-${idx}">${gains[idx] > 0 ? "+" : ""}${escapeHtml(gains[idx])}</span>
          <div class="eq-slider-wrap">
            <input class="eq-slider" id="eq-band-${idx}" type="range" min="-12" max="12" step="1" value="${escapeHtml(gains[idx])}" data-idx="${idx}" />
          </div>
          <span class="eq-freq">${freq.replace("Hz", "")}</span>
        </div>
      `).join("")}
    </div>
  `;
}

// One active panel. Only the commit callback knows the device's bridge method.
function wireEqualizer(panel, gains, commit, unit = "", dev, state) {
  const curve = panel.querySelector("#eq-curve");
  function updateBand(idx, value) {
    gains[idx] = value;
    setText(panel.querySelector("#eq-val-" + idx), (value > 0 ? "+" : "") + value + unit);
  }
  function draw() {
    if (curve) curve.innerHTML = renderEqCurveSvg(gains);
  }
  async function save() {
    if (await commit([...gains])) showToast("Ekolayzır uygulandı");
  }
  panel.querySelectorAll(".eq-slider").forEach(slider => {
    slider.oninput = () => {
      updateBand(Number(slider.dataset.idx), Number(slider.value));
      draw();
    };
    slider.onchange = save;
  });
  const selector = panel.querySelector(".eq-memory select");
  const store = panel.querySelector(".eq-store");
  const recall = panel.querySelector(".eq-recall");
  if (selector && store && recall && state) {
    function refresh() {
      const saved = state.eq_slots?.[selector.value];
      recall.disabled = !saved;
      store.textContent = t(saved ? "eq_replace" : "eq_store");
      for (const option of selector.options) {
        option.textContent = option.value + (state.eq_slots?.[option.value] ? " •" : "");
      }
    }
    selector.onchange = refresh;
    store.onclick = async () => {
      store.disabled = selector.disabled = true;
      try {
        const result = await window.pywebview.api.save_eq_slot(dev.id, selector.value, [...gains]);
        if (!result?.ok) throw new Error();
        state.eq_slots = result.slots;
        if (!store.isConnected) return;
        refresh();
        showToast(t("eq_saved"));
      } catch {
        showToast(t("device_failed"));
      } finally {
        store.disabled = selector.disabled = false;
      }
    };
    recall.onclick = () => apply(state.eq_slots?.[selector.value]);
    refresh();
  }
  async function apply(values) {
    if (!Array.isArray(values) || values.length !== 10) return;
    values.forEach((value, idx) => {
      panel.querySelector("#eq-band-" + idx).value = value;
      updateBand(idx, value);
    });
    draw();
    await save();
  }
  panel.querySelectorAll(".eq-preset-btn").forEach(btn => {
    btn.onclick = () => apply(EQ_PRESETS[btn.dataset.preset]);
  });
}
