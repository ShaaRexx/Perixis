function buildW1StageSvg() {
  return `
    <svg width="84" height="92" viewBox="0 0 84 96" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="20" y="10" width="44" height="76" rx="22" fill="currentColor" fill-opacity="0.09" stroke="currentColor" stroke-opacity="0.32" stroke-width="1.6"/>
      <line x1="42" y1="10" x2="42" y2="38" stroke="currentColor" stroke-opacity="0.22" stroke-width="1.4"/>
      <path d="M20 38 H64" stroke="currentColor" stroke-opacity="0.16" stroke-width="1.2"/>
      <rect x="39" y="20" width="6" height="13" rx="3" fill="var(--accent)" fill-opacity="0.9"/>
      <circle cx="42" cy="60" r="3" fill="var(--accent)" fill-opacity="0.55"/>
    </svg>
  `;
}

/* ============================================================
   Wraith W1 Freestyle Panel
   ============================================================ */
function renderWraithW1Panel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderWraithW1Panel(panel, dev, state));
  const hw = state.hw || {};
  const bat = state.battery || {};
  const dpiSlots = Array.isArray(state.dpi_slots) ? state.dpi_slots : [];
  const activeSlot = Number(state.active_dpi_slot ?? -1);
  const maxDpi = Number(hw.max_dpi || state.max_dpi || 12800);
  const pollingHz = Number(state.polling_hz || 1000);
  const lodMm = Number(state.lod_mm ?? 1);
  const debounce = Number(state.debounce ?? 2);
  const sleepTimer = Number(state.sleep_timer ?? 300);

  const has = key => supports(state, key);
  const pollingRates = has("polling_rate") ? state.polling_rates || [] : [];
  const hasSensor = ["lod", "debounce", "motion_sync", "angle_snap", "ripple"].some(has);
  const hasDpi = has("dpi_slot") && dpiSlots.length > 0;
  const sleepOptions = [
    [30, "30 sn"],
    [60, "1 dk"],
    [180, "3 dk"],
    [300, "5 dk"],
    [600, "10 dk"],
    [900, "15 dk"],
  ];

  const batBadge = batteryLabel(bat, hw.connection_mode === "wired" ? t("battery_wired") : t("receiver_waiting"));
  const activeDpiObj = dpiSlots.find((s) => s.slot === activeSlot);

  panel.innerHTML = `
    ${renderDeviceHero(dev, "w1", {
      title: "WRAITH W1 FREESTYLE",
      callouts: `<div class="oled-callouts">
        <div class="callout-pill">
          <span class="callout-dot" style="background: #38bdf8; color: #38bdf8;"></span>
          <span>Sensör: ${escapeHtml(hw.sensor || "PAW3950 30K")}</span>
        </div>
        <div class="callout-pill">
          <span class="callout-dot" style="background: #22c55e; color: #22c55e;"></span>
          <span id="w1-bat-badge">${escapeHtml(batBadge)}</span>
        </div>
      </div>`
    })}

    <!-- Telemetry Strip -->
    <div class="telemetry-strip">
      ${pollingRates.length ? `<div class="telemetry-pill">⚡ Polling: <strong id="w1-hero-poll" data-compact-rate>${pollingHz >= 1000 ? `${pollingHz / 1000}K Hz` : `${escapeHtml(pollingHz)} Hz`}</strong></div>` : ""}
      ${hasDpi ? `<div class="telemetry-pill">🎯 Aktif DPI: <strong id="w1-hero-dpi" data-active-dpi>${escapeHtml(activeDpiObj?.dpi ?? "—")}</strong></div>` : ""}
      ${has("lod") ? `<div class="telemetry-pill">📏 LOD: <strong id="w1-hero-lod">${escapeHtml(lodMm)} mm</strong></div>` : ""}
      ${has("debounce") ? `<div class="telemetry-pill">⏱️ Debounce: <strong id="w1-hero-debounce">${escapeHtml(debounce)} ms</strong></div>` : ""}
      ${has("sleep") ? `<div class="telemetry-pill">💤 Uyku: <strong id="w1-hero-sleep">${escapeHtml(sleepTimer)} sn</strong></div>` : ""}
    </div>

    ${renderDeviceLayout("mouse", state, {
      dpi: hasDpi && (() => `
        <div class="card-header">
          <div>
            <div class="card-title">${dpiSlots.length} Kademeli DPI Kontrolü</div>
            <div class="muted">${escapeHtml(hw.sensor || "PAW3950")} · 50 – ${escapeHtml(maxDpi.toLocaleString("tr-TR"))} DPI</div>
          </div>
          <span class="badge" data-active-stage>Kademe ${activeSlot < 0 ? "—" : escapeHtml(activeSlot + 1)}</span>
        </div>

        <div style="display: flex; flex-direction: column; gap: 10px;">
          ${renderDpiStages(dpiSlots, activeSlot, maxDpi)}
        </div>
      `),
      sensor: (pollingRates.length || hasSensor) && (() => `
        <div class="card-header">
          <div class="card-title">Polling Rate & Sensör</div>
          <span id="w1-poll-badge" class="badge accent">${escapeHtml(pollingHz)} Hz</span>
        </div>

        ${pollingRates.length ? `<div class="control-row">
          <div class="control-label"><span>Polling Rate (Bildirim Hızı)</span></div>
          <div class="pill-group">
            ${renderPollingRates("w1", pollingRates, pollingHz)}
          </div>
        </div>` : ""}
        ${has("lod") ? `<div class="control-row">
          <div class="control-label"><span>Lift-Off Distance (LOD)</span></div>
          <div class="pill-group">
            ${[0.7, 1, 2].map((mm) => `
              <button class="pill w1-lod-btn ${mm === lodMm ? "active" : ""}" data-lod="${mm}">${mm} mm</button>
            `).join("")}
          </div>
        </div>` : ""}
        ${pollingRates.length && hasSensor ? '<hr class="divider" />' : ""}
      `),
      motion_sync: () => `
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Motion Sync</div>
            <div class="muted" style="font-size: 11.5px;">Sensör verisini USB polling ile senkronize eder</div>
          </div>
          ${renderToggle("chk-w1-motion", state.motion_sync)}
        </div>
      `,
      ripple: () => `
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Ripple Control</div>
            <div class="muted" style="font-size: 11.5px;">Yüksek DPI'da titremeyi yumuşatır</div>
          </div>
          ${renderToggle("chk-w1-ripple", state.ripple)}
        </div>
      `,
      angle_snap: () => `
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">Angle Snapping</div>
            <div class="muted" style="font-size: 11.5px;">FPS oyunları için kapalı önerilir</div>
          </div>
          ${renderToggle("chk-w1-angle", state.angle_snap)}
        </div>
      `,
      debounce: () => `
        <div class="control-row" style="margin-top: 2px;">
          <div class="control-label">
            <span>Debounce Süresi</span><strong id="lbl-w1-debounce">${escapeHtml(debounce)} ms</strong>
          </div>
          <input id="rng-w1-debounce" type="range" min="0" max="30" step="1" value="${escapeHtml(debounce)}" />
        </div>
      `,
      sleep: () => `
        <div class="card-header">
          <div class="card-title">Uyku Zamanlayıcısı</div>
          <span id="w1-sleep-badge" class="badge">${escapeHtml(sleepTimer)} sn</span>
        </div>
        <div class="pill-group">
          ${sleepOptions.map(([sec, label]) => `
            <button class="pill w1-sleep-btn ${sec === sleepTimer ? "active" : ""}" data-sec="${sec}">${label}</button>
          `).join("")}
        </div>
      `,
      windows: has("pointer_speed") && (() => `
        <div class="card-header">
          <div class="card-title">Windows Fare Ayarları</div>
          <button id="btn-open-w1-web" class="btn-ghost" style="padding: 4px 10px; font-size: 11.5px;">w1.software</button>
        </div>
        <div class="control-row">
          <div class="control-label">
            <span>İşaretçi Hızı</span><strong id="lbl-w1-speed">${escapeHtml(state.pointer_speed ?? 10)} / 20</strong>
          </div>
          <input id="rng-w1-speed" type="range" min="1" max="20" value="${escapeHtml(state.pointer_speed ?? 10)}" />
        </div>
        ${supports(state, "enhance_precision") ? `<div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">İşaretçi Hassasiyetini Artır (İvme)</div>
            <div class="muted" style="font-size: 11.5px;">FPS oyunları için kapalı olması önerilir</div>
          </div>
          ${renderToggle("chk-w1-epp", state.enhance_precision)}
        </div>` : ""}
      `),
      macros: '<div id="w1-macro-studio"></div>'
    })}
  `;

  prepareMacroStudio("w1-macro-studio");

  wireDeviceHero(panel, dev, "w1");

  const selectStage = wireDpiStages(panel, activeSlot, {
    save: (slot, dpi) => write(window.pywebview.api.w1_set_dpi(slot, dpi)),
    activate: slot => write(window.pywebview.api.w1_switch_dpi_slot(slot)),
  });

  const owner = panel.querySelector("#w1-bat-badge");
  if (owner) owner.onW1Stage = slot => {
    if (!owner?.isConnected || !dpiSlots.some(row => row.slot === slot)) return;
    state.active_dpi_slot = slot;
    selectStage(slot);
  };

  wirePollingRates(panel, "w1", hz => write(window.pywebview.api.w1_set_polling_rate(hz)));

  panel.querySelectorAll(".w1-lod-btn").forEach((btn) => {
    btn.onclick = async () => {
      const lod = Number(btn.dataset.lod);
      const res = await write(window.pywebview.api.w1_set_lod(lod));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".w1-lod-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        setText(document.getElementById("w1-hero-lod"), `${lod} mm`);
        showToast(`LOD: ${lod} mm`);
      }
    };
  });

  if (supports(state, "motion_sync")) document.getElementById("chk-w1-motion").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_motion_sync(e.target.checked))) return;
    showToast(e.target.checked ? "Motion Sync açıldı" : "Motion Sync kapatıldı");
  };
  if (supports(state, "ripple")) document.getElementById("chk-w1-ripple").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_ripple(e.target.checked))) return;
    showToast(e.target.checked ? "Ripple Control açıldı" : "Ripple Control kapatıldı");
  };
  if (supports(state, "angle_snap")) document.getElementById("chk-w1-angle").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_angle_snap(e.target.checked))) return;
    showToast(e.target.checked ? "Angle Snapping açıldı" : "Angle Snapping kapatıldı");
  };

  const rngDeb = document.getElementById("rng-w1-debounce");
  if (rngDeb) rngDeb.oninput = (e) => (document.getElementById("lbl-w1-debounce").textContent = `${e.target.value} ms`);
  if (rngDeb) rngDeb.onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_debounce(Number(e.target.value)))) return;
    setText(document.getElementById("w1-hero-debounce"), `${e.target.value} ms`);
    showToast(`Debounce: ${e.target.value} ms`);
  };

  panel.querySelectorAll(".w1-sleep-btn").forEach((btn) => {
    btn.onclick = async () => {
      const sec = Number(btn.dataset.sec);
      const res = await write(window.pywebview.api.w1_set_sleep_timer(sec));
      if (!res) return;
      if (res.ok) {
        panel.querySelectorAll(".w1-sleep-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        setText(document.getElementById("w1-hero-sleep"), `${sec} sn`);
        document.getElementById("w1-sleep-badge").textContent = `${sec} sn`;
        showToast(`Uyku süresi: ${btn.textContent}`);
      }
    };
  });

  if (!has("pointer_speed")) return;
  const rngSpeed = document.getElementById("rng-w1-speed");
  rngSpeed.oninput = (e) => (document.getElementById("lbl-w1-speed").textContent = `${e.target.value} / 20`);
  rngSpeed.onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_pointer_speed(Number(e.target.value)))) return;
    showToast(`İşaretçi hızı: ${e.target.value}/20`);
  };

  if (supports(state, "enhance_precision")) document.getElementById("chk-w1-epp").onchange = async (e) => {
    if (!await write(window.pywebview.api.w1_set_enhance_precision(e.target.checked))) return;
    showToast(e.target.checked ? "Fare ivmesi açıldı" : "Fare ivmesi kapatıldı");
  };

  document.getElementById("btn-open-w1-web").onclick = () => {
    window.pywebview.api.open_url("https://www.w1.software/");
  };
}
