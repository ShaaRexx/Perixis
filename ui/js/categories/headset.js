/* ============================================================
   Shared headset controls selected by device capabilities
   ============================================================ */
function renderFamilyHeadsetPanel(panel, dev, state) {
  const write = deviceWriter(panel, state, () => renderFamilyHeadsetPanel(panel, dev, state));
  const bat = state.battery || {};
  const audio = state.audio || {};
  const isWired = Boolean(state.wired || bat.wired);
  const pct = !isWired && bat.available && bat.percent != null ? bat.percent : null;
  const hasLighting = supports(state, "lighting");
  const hasHwEq = supports(state, "eq");
  const hasHw71 = supports(state, "surround_71");
  const singleColor = state.single_color_hex || null;
  const light = Object.assign({ mode: "fixed", color: singleColor || "#ef4444", brightness: 100 }, state.lighting || {});
  light.color = safeRgb(light.color, "#ef4444");
  const gains = Array.isArray(state.eq) && state.eq.length === 10 ? [...state.eq] : new Array(10).fill(0);
  const cw = getActiveColorwayObj(dev);
  const heroGlow = hasLighting
    ? (light.mode === "off" ? "transparent" : `${light.color || "#ef4444"}44`)
    : (dev.id === "asus-fusion-300" ? "rgba(239, 68, 68, 0.24)" : (cw.glow || "rgba(56, 189, 248, 0.24)"));

  panel.innerHTML = `
    ${renderDeviceHero(dev, "fh", {
      glow: heroGlow
    })}

    <div class="telemetry-strip">
      <div class="telemetry-pill">${isWired ? `🔌 <strong>${t("battery_wired")}</strong>` : `🔋 <strong data-battery-label>${pct != null ? `%${escapeHtml(pct)}${bat.charging ? " ⚡" : ""}` : t("connected")}</strong>`}</div>
      ${audio.matched_endpoint ? `<div class="telemetry-pill">🔊 Ses: <strong data-channel-status="out">${audio.output_muted ? t("mixer_muted") : escapeHtml(audio.output_volume ?? 0) + "%"}</strong></div>` : ""}
      ${audio.mic_matched_endpoint ? `<div class="telemetry-pill">🎙️ Mikrofon: <strong data-channel-status="mic">${audio.mic_muted ? "Sessiz" : `%${escapeHtml(audio.mic_volume ?? 0)}`}</strong></div>` : ""}
      ${hasHw71 ? `<div class="telemetry-pill">🎧 7.1 Surround: <strong id="fh-71-pill">${state.surround_71 ? "Açık" : "Kapalı"}</strong></div>` : ""}
      ${supports(state, "sidetone") ? `<div class="telemetry-pill">🎛️ Sidetone: <strong id="fh-side-pill">${escapeHtml(state.sidetone ?? 0)}%</strong></div>` : ""}
    </div>

    ${renderDeviceLayout("headset", state, {
      audio: () => `
        <div class="card-header">
          <div class="card-title">SES & MİKROFON</div>
          <span class="badge accent">${escapeHtml(dev.brand)}</span>
        </div>
        ${renderAudioChannels(state, "fh")}
      `,
      sidetone: () => `
        <div class="control-row">
          <div class="control-label"><span>Sidetone · <strong id="fh-side-lbl">${escapeHtml(state.sidetone ?? 0)}%</strong></span></div>
          <input id="fh-side" type="range" min="0" max="100" value="${escapeHtml(state.sidetone ?? 0)}" />
        </div>
      `,
      surround: () => `
        <hr class="divider" />
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">7.1 Sanal Surround</div>
            <div class="muted" style="font-size: 11px;">Çevresel ses ve ayak sesi derinliği</div>
          </div>
          ${renderToggle("fh-71", Boolean(state.surround_71))}
        </div>
      `,
      mic_led: () => `
        <div class="control-row">
          <div class="control-label"><span>Mikrofon LED Parlaklığı</span></div>
          <div class="pill-group">
            ${[[0, "Kapalı"], [1, "Düşük"], [2, "Orta"], [3, "Yüksek"]].map(([v, l]) => `<button class="pill fh-mled-btn ${Number(state.mic_led ?? 2) === v ? "active" : ""}" data-lvl="${v}">${l}</button>`).join("")}
          </div>
        </div>
      `,
      eq: () => renderEqualizer(gains, "10-Bant Pro EQ"),
      lighting: () => `
        <div class="card-header">
          <div class="card-title">AYDINLATMA</div>
          <span id="fh-rgb-hex" class="hex-pill" style="background: ${escapeHtml(light.mode === "off" ? "#3f3f46" : light.color)};">${escapeHtml(light.mode === "off" ? "KAPALI" : light.color.toUpperCase())}</span>
        </div>
        <div class="sub-box">
          <div class="rgb-row">
            <strong style="font-size: 12.5px;">${singleColor ? "Kırmızı ROG LED" : "LED Rengi"}</strong>
            ${singleColor
              ? `<span class="badge accent">ROG Red</span>`
              : `<input id="fh-rgb-color" type="color" value="${escapeHtml(light.color)}" />`}
          </div>
          <div class="pill-group">
            ${(singleColor
              ? [["fixed", "Sabit"], ["breathing", "Nefes"], ["off", "Kapalı"]]
              : [["fixed", "Sabit"], ["breathing", "Nefes"], ["cycle", "Gökkuşağı"], ["off", "Kapalı"]]
            ).map(([m, label]) => `
              <button class="pill fh-rgb-mode ${light.mode === m ? "active" : ""}" data-mode="${m}">${label}</button>
            `).join("")}
          </div>
          <div class="control-row">
            <div class="control-label"><span>Parlaklık</span><strong id="fh-rgb-bright-lbl" class="tabular">${escapeHtml(light.brightness)}%</strong></div>
            <input id="fh-rgb-bright" type="range" min="10" max="100" value="${escapeHtml(light.brightness)}" />
          </div>
        </div>
      `,
      battery: !isWired && (() => `
        <div class="card-header">
          <div class="card-title">${supports(state, "inactive_min") ? "PİL & UYKU" : "PİL DURUMU"}</div>
          <span data-battery-percent class="badge green">${pct != null ? `%${escapeHtml(pct)}` : t("connected")}</span>
        </div>
        <div class="battery-bar-wrap">
          <div class="battery-bar-fill" style="width: ${Number(pct ?? 0)}%"></div>
        </div>
      `),
      sleep: !isWired && (() => `
        <div class="control-row">
          <div class="control-label"><span>Otomatik Uyku Süresi</span><strong id="fh-sleep-lbl">${escapeHtml(state.inactive_min ?? 15)} dk</strong></div>
          <div class="pill-group">
            ${[0, 5, 15, 30, 60].map((m) => `<button class="pill fh-sleep-btn ${Number(state.inactive_min ?? 15) === m ? "active" : ""}" data-min="${m}">${m === 0 ? "Kapalı" : `${m} dk`}</button>`).join("")}
          </div>
        </div>
      `),
      info: isWired && (() => `
        <div class="card-header">
          <div class="card-title">DONANIM BİLGİSİ</div>
          <span class="badge green">${t("battery_wired")}</span>
        </div>
        <p class="muted" style="line-height: 1.6;">
          <strong>${escapeHtml(dev.name)}</strong> (${escapeHtml(dev.vendor_id)}:${escapeHtml(dev.product_id)}) · ${escapeHtml(dev.brand)}.<br/>
          ${audio.matched_endpoint ? escapeHtml(audio.endpoint_name) : t("endpoint_missing")}
        </p>
        <button id="fh-open-win-sound" class="btn-secondary" style="align-self: flex-start;">${t("mixer_win_sound")}</button>
      `)
    })}
  `;

  wireDeviceHero(panel, dev, "fh");

  if (hasHwEq) {
    wireEqualizer(panel, gains, values => write(window.pywebview.api.family_headset_set(dev.id, "eq", values)), "", dev, state);
  }

  // Wire Lighting
  if (hasLighting) {
    const applyFamilyLight = async () => {
      const hexPill = document.getElementById("fh-rgb-hex");
      const hero = document.getElementById("fh-hero");
      if (hexPill) {
        hexPill.style.background = light.mode === "off" ? "#3f3f46" : light.color;
        hexPill.textContent = light.mode === "off" ? "KAPALI" : light.color.toUpperCase();
      }
      if (hero) {
        hero.style.setProperty("--glow-top", light.mode === "off" ? "transparent" : `${light.color}44`);
      }
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "lighting", light))) return;
      showToast("Aydınlatma güncellendi");
    };
    panel.querySelectorAll(".fh-rgb-mode").forEach((btn) => {
      btn.onclick = async () => {
        light.mode = btn.dataset.mode;
        panel.querySelectorAll(".fh-rgb-mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === light.mode));
        await applyFamilyLight();
      };
    });
    const colInp = document.getElementById("fh-rgb-color");
    if (colInp) {
      colInp.onchange = async (e) => {
        light.color = e.target.value;
        await applyFamilyLight();
      };
    }
    const brSl = document.getElementById("fh-rgb-bright");
    if (brSl) {
      brSl.oninput = (e) => (document.getElementById("fh-rgb-bright-lbl").textContent = `${e.target.value}%`);
      brSl.onchange = async (e) => {
        light.brightness = Number(e.target.value);
        await applyFamilyLight();
      };
    }
  }

  wireAudioChannels(panel, (key, value) => write(window.pywebview.api.family_headset_set(dev.id, key, value)));
  const sideEl = document.getElementById("fh-side");
  if (sideEl) {
    sideEl.oninput = (e) => {
      document.getElementById("fh-side-lbl").textContent = `${e.target.value}%`;
      const sp = document.getElementById("fh-side-pill");
      if (sp) sp.textContent = `${e.target.value}%`;
    };
    sideEl.onchange = (e) => write(window.pywebview.api.family_headset_set(dev.id, "sidetone", Number(e.target.value)));
  }
  const winSndBtn = document.getElementById("fh-open-win-sound");
  if (winSndBtn) {
    winSndBtn.onclick = () => window.pywebview.api.open_url("ms-settings:sound");
  }
  const chk71 = document.getElementById("fh-71");
  if (chk71) {
    chk71.onchange = async (e) => {
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "surround_71", e.target.checked))) return;
      const p71 = document.getElementById("fh-71-pill");
      if (p71) p71.textContent = e.target.checked ? "Açık" : "Kapalı";
      showToast(e.target.checked ? "7.1 Surround açıldı" : "7.1 Surround kapatıldı");
    };
  }
  panel.querySelectorAll(".fh-sleep-btn").forEach((btn) => {
    btn.onclick = async () => {
      const m = Number(btn.dataset.min);
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "inactive_min", m))) return;
      panel.querySelectorAll(".fh-sleep-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("fh-sleep-lbl").textContent = m === 0 ? "Kapalı" : `${m} dk`;
      showToast(`Uyku süresi: ${m === 0 ? "Kapalı" : `${m} dk`}`);
    };
  });
  panel.querySelectorAll(".fh-mled-btn").forEach((btn) => {
    btn.onclick = async () => {
      const lvl = Number(btn.dataset.lvl);
      if (!await write(window.pywebview.api.family_headset_set(dev.id, "mic_led", lvl))) return;
      panel.querySelectorAll(".fh-mled-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      showToast("Mikrofon LED güncellendi");
    };
  });
}
