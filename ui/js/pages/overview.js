/* ============================================================
   Command Overview Dashboard (Genel Bakış)
   ============================================================ */
async function openOverviewView() {
  activeView = "__overview__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("overview_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `<div class="empty-state">${t("scanning")}</div>`;

  let ov;
  try {
    ov = await window.pywebview.api.get_overview_state();
  } catch (err) {
    panel.innerHTML = `<div class="card"><div class="card-title">Error</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }
  if (activeView !== "__overview__") return;

  const devsSummary = ov.devices_summary || [];
  const aud = ov.master_audio || {};
  let winLocked = Boolean(ov.win_key_lock);
  const profiles = ov.profiles || [];
  const activePid = ov.active_profile_id || "default";
  const game = (ov.game_status || {}).detected_game;

  for (const d of devsSummary) {
    if (d.battery) patchBattery(d.id, d.battery);
  }
  renderSidebar();

  panel.innerHTML = `
    <!-- Active Profile & Quick Actions -->
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("quick_cmds")}</div>
          ${game ? `<div class="muted">${t("detected_game")}: <strong style="color: var(--success);">${escapeHtml(game)}</strong></div>` : ""}
        </div>
        <div class="pill-group">
          ${profiles.slice(0, 4).map((p) => `
            <button class="pill ov-prof-btn ${p.id === activePid ? "active" : ""}" data-id="${escapeHtml(p.id)}">${escapeHtml(localizeProfileName(p))}</button>
          `).join("")}
        </div>
      </div>

      <div class="grid-2">
        <button id="qa-mic-mute" class="quick-action-btn ${aud.mic_muted ? "active" : ""}">
          <span>${t("qa_mic")}</span>
          <span class="quick-action-sub">${aud.mic_muted ? t("qa_mic_muted") : t("qa_mic_open")}</span>
        </button>
        <button id="qa-winlock" class="quick-action-btn ${winLocked ? "active" : ""}">
          <span>${t("qa_winlock")}</span>
          <span class="quick-action-sub">${winLocked ? t("qa_winlock_on") : t("qa_winlock_off")}</span>
        </button>
      </div>
    </div>

    ${ov.lighting ? lightingPanel(ov.lighting) : ""}

    <!-- Dynamic Connected Devices Grid -->
    <div class="overview-section-bar">
      <div class="overview-section-title">${t("ov_devices_heading")}</div>
      <button id="btn-ov-rescan" class="btn-secondary ov-rescan-btn">${t("btn_rescan_devices")}</button>
    </div>

    ${devsSummary.length === 0 ? `
      <div class="card" style="text-align: center; align-items: center; padding: 24px;">
        <div class="card-title">${t("no_devices_title")}</div>
        <p class="muted">${t("no_devices_desc")}</p>
        <button id="ov-open-disc" class="btn-primary">${t("no_devices_btn")}</button>
      </div>
    ` : `
      <div class="overview-grid">
        ${devsSummary.map((d) => {
          const b = d.battery || {};
          const badgeText = b.available && b.percent != null
            ? `%${b.percent}${b.charging ? " ⚡" : ""}`
            : (d.id === "logitech-g733" ? t("standby") : t("connected"));
          const badgeCls = (b.available || d.id !== "logitech-g733") ? "green" : "";
          return `
            <div class="overview-card ov-dyn-card" data-dev-id="${escapeHtml(d.id)}">
              <button type="button" class="ov-remove-btn" data-dev-id="${escapeHtml(d.id)}" title="${t("ov_remove_device")}" aria-label="${t("ov_remove_device")}">×</button>
              <div class="overview-thumb">
                <img data-device-img="${escapeHtml(d.id)}" data-device-cat="${escapeHtml(d.category || "")}" src="${escapeHtml(getDeviceAsset(d.id, d.category))}" alt="${escapeHtml(d.name)}" onerror="this.style.display='none'; this.nextElementSibling.style.display='grid';" />
                <span style="display: none; place-items: center; color: var(--muted); transform: scale(1.8);">${categorySvg(d.category)}</span>
              </div>
              <div class="card-header">
                <div class="card-title">${escapeHtml(d.name)}</div>
                <span class="badge ${badgeCls}">${escapeHtml(badgeText)}</span>
              </div>
              <div class="hero-stats">
                ${(d.stats || []).map((st) => {
                  const lblMap = { "ses": "stat_vol", "mikrofon": "stat_mic", "polling": "stat_polling", "dpi": "stat_dpi", "win kilidi": "stat_winlock", "wi̇n ki̇li̇di̇": "stat_winlock", "durum": "connected" };
                  const valMap = { "açık": "stat_open", "kapalı": "stat_closed", "kilitli": "stat_locked", "sessiz": "mixer_muted", "bağlı": "connected", "beklemede": "standby" };
                  const lk = String(st.label || "").toLocaleLowerCase("tr-TR");
                  const vk = String(st.value || "").toLocaleLowerCase("tr-TR");
                  const locLbl = lk === "durum" ? (window.currentLang === "en" ? "STATUS" : "DURUM") : (lblMap[lk] ? t(lblMap[lk]) : st.label);
                  const locVal = valMap[vk] ? t(valMap[vk]) : st.value;
                  return `
                  <div class="hero-stat">
                    <span class="hero-stat-label">${escapeHtml(locLbl)}</span>
                    <span class="hero-stat-val" data-stat="${escapeHtml(st.label)}">${escapeHtml(locVal)}</span>
                  </div>
                `;
                }).join("")}
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `}
  `;

  if (ov.lighting) bindLightingPanel(ov.lighting);
  const ovDisc = document.getElementById("ov-open-disc");
  if (ovDisc) ovDisc.onclick = openDiscoveryView;

  const btnOvRescan = document.getElementById("btn-ov-rescan");
  if (btnOvRescan) {
    btnOvRescan.onclick = async () => {
      btnOvRescan.disabled = true;
      try {
        devices = await window.pywebview.api.scan_devices();
        cachedBatteries = Object.create(null);
        refreshVisibleProductImages();
        await refreshAllBatteries();
        showToast(t("toast_rescanned"));
        await openOverviewView();
      } catch (_) {
        btnOvRescan.disabled = false;
      }
    };
  }

  panel.querySelectorAll(".ov-remove-btn").forEach((rmBtn) => {
    rmBtn.onclick = async (e) => {
      e.stopPropagation();
      const devId = rmBtn.dataset.devId;
      const res = await window.pywebview.api.remove_or_hide_device(devId);
      if (res && res.ok) {
        devices = res.devices || [];
        delete cachedBatteries[devId];
        renderSidebar();
        showToast(t("toast_device_removed"));
        await openOverviewView();
      }
    };
  });

  panel.querySelectorAll(".ov-dyn-card").forEach((card) => {
    card.onclick = () => selectDevice(card.dataset.devId);
  });

  panel.querySelectorAll(".ov-prof-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.apply_profile(btn.dataset.id);
      if (res.ok) {
        showToast(`${localizeProfileName(res.profile)} ✓`);
        await openOverviewView();
      } else {
        showToast(res.error || t("device_failed"));
      }
    };
  });

  const mic = document.getElementById("qa-mic-mute");
  mic.onclick = async () => {
    mic.disabled = true;
    try {
      const result = await window.pywebview.api.set_master_mic_mute(!aud.mic_muted);
      if (typeof result?.mic_muted !== "boolean") return showToast(t("device_failed"));
      aud.mic_muted = result.mic_muted;
      mic.classList.toggle("active", aud.mic_muted);
      setText(mic.querySelector(".quick-action-sub"), t(aud.mic_muted ? "qa_mic_muted" : "qa_mic_open"));
      showToast(t(aud.mic_muted ? "mixer_muted" : "mixer_open"));
      const endpoints = await window.pywebview.api.headset_mic_status();
      if (!mic.isConnected) return;
      panel.querySelectorAll(".ov-dyn-card").forEach(card => {
        const state = endpoints[card.dataset.devId];
        if (state) setText(card.querySelector('[data-stat="Mikrofon"]'),
          state.muted ? t("stat_closed") : `${state.volume}%`);
      });
    } catch (_) {
      showToast(t("device_failed"));
    } finally {
      mic.disabled = false;
    }
  };

  const lock = document.getElementById("qa-winlock");
  lock.onclick = async () => {
    lock.disabled = true;
    try {
      const result = await window.pywebview.api.set_any_win_key_lock(!winLocked);
      if (!result.ok) return showToast(t("device_failed"));
      winLocked = result.win_key_lock;
      lock.classList.toggle("active", winLocked);
      const message = t(winLocked ? "qa_winlock_on" : "qa_winlock_off");
      setText(lock.querySelector(".quick-action-sub"), message);
      if (lock.isConnected) panel.querySelectorAll('[data-stat="Win Kilidi"]').forEach(el =>
        setText(el, t(winLocked ? "stat_locked" : "stat_open")));
      showToast(message);
    } catch (_) {
      showToast(t("device_failed"));
    } finally {
      lock.disabled = false;
    }
  };
}
