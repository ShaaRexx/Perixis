/* ============================================================
   Settings & Theme View
   ============================================================ */
async function openSettingsView() {
  activeView = "__settings__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("settings_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  const cfg = await window.pywebview.api.get_settings();
  const hotkeysInfo = await window.pywebview.api.get_hotkeys_info();
  const catInfo = await window.pywebview.api.get_catalog_info();
  const history = await window.pywebview.api.battery_history();
  if (activeView !== "__settings__") return;
  const appCfg = cfg.app || {};
  const threshold = Number(appCfg.low_battery_threshold ?? 15);
  const theme = appCfg.theme || currentTheme;
  const accent = appCfg.accent || currentAccent;
  const lang = appCfg.language || window.currentLang || "tr";

  panel.innerHTML = `
    <!-- Language & Version Bar -->
    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">${t("settings_lang_title")}</div>
            <div class="muted">${t("settings_lang_sub")}</div>
          </div>
          <div class="pill-group">
            <button class="pill lang-btn ${lang === "tr" ? "active" : ""}" data-lang="tr">🇹🇷 Türkçe</button>
            <button class="pill lang-btn ${lang === "en" ? "active" : ""}" data-lang="en">🇬🇧 English</button>
          </div>
        </div>
      </div>

      <div id="card-settings-update" class="card">
        <div class="card-header">
          <div>
            <div class="card-title">${t("settings_update_title")}</div>
            <div id="lbl-manual-upd-status" class="muted">${
              latestUpdateInfo && latestUpdateInfo.update_available
                ? `v${escapeHtml(catInfo.app_version || "2.1.2")} → v${escapeHtml(latestUpdateInfo.latest_version)}`
                : `Perixis v${escapeHtml(catInfo.app_version || "2.1.2")}`
            }</div>
          </div>
          <div class="upd-actions">
            <button id="btn-install-upd" class="btn-update-green ${latestUpdateInfo && latestUpdateInfo.update_available ? "" : "hidden"}">
              <span class="update-dot" style="background:#fff;box-shadow:none;width:6px;height:6px;"></span>
              <span id="lbl-install-upd">${t("settings_install_btn")}${latestUpdateInfo && latestUpdateInfo.latest_version ? ` (v${escapeHtml(latestUpdateInfo.latest_version)})` : ""}</span>
            </button>
            <button id="btn-manual-check-upd" class="btn-secondary">${t("settings_update_btn")}</button>
          </div>
        </div>
        <div id="upd-progress-wrap" class="upd-progress-wrap hidden">
          <div class="upd-progress-meta">
            <span id="upd-progress-stage" class="upd-progress-stage">Hazırlanıyor...</span>
            <span id="upd-progress-stats" class="upd-progress-stats">0%</span>
          </div>
          <div class="upd-progress-track">
            <div id="upd-progress-fill" class="upd-progress-fill"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- Appearance & Theme Card -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("settings_appearance")}</div>
        <div class="pill-group">
          <button class="pill theme-mode-btn ${theme === "dark" ? "active" : ""}" data-theme="dark">${t("dark_theme")}</button>
          <button class="pill theme-mode-btn ${theme === "light" ? "active" : ""}" data-theme="light">${t("light_theme")}</button>
        </div>
      </div>

      <div class="control-row">
        <div class="control-label"><span>${t("settings_accent")}</span></div>
        <div class="swatch-grid">
          ${ACCENT_OPTIONS.map((opt) => `
            <button class="swatch-btn ${accent === opt.id ? "active" : ""}" data-accent="${opt.id}">
              <span class="swatch-dot" style="background: ${opt.dot};"></span>
              <span>${t("accent_" + opt.id)}</span>
            </button>
          `).join("")}
        </div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div class="card-title">${t("settings_auto_title")}</div>
          <span class="badge">${t("settings_auto_badge")}</span>
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_reapply")}</span>
          ${renderToggle("chk-auto-reapply", appCfg.auto_reapply)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_startup")}</span>
          ${renderToggle("chk-autostart", appCfg.start_with_windows)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_tray_bats")}</span>
          ${renderToggle("chk-tray-bats", appCfg.tray_battery_icons !== false)}
        </div>

        <div class="switch-row">
          <span style="font-size: 13px; font-weight: 600;">${t("settings_auto_osd")}</span>
          ${renderToggle("chk-osd", Boolean(appCfg.osd_notifications))}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">${t("settings_hotkeys_title")}</div>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-reset-hotkeys" class="btn-ghost" style="padding: 4px 8px; font-size: 11px;">${t("settings_reset")}</button>
            ${renderToggle("chk-hotkeys", appCfg.hotkeys_enabled !== false)}
          </div>
        </div>
        <div style="display: flex; flex-direction: column; gap: 6px;">
          ${(hotkeysInfo || []).map((hk) => `
            <div class="rgb-row" style="padding: 6px 10px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--border); opacity: ${hk.enabled === false ? "0.55" : "1"};">
              <span style="font-size: 12px; font-weight: 600;">${t("hk_" + hk.action) !== "hk_" + hk.action ? t("hk_" + hk.action) : escapeHtml(hk.label)}</span>
              <div style="display: flex; align-items: center; gap: 8px;">
                ${hk.error ? `<span class="muted">${t("hotkey_failed")} · ${escapeHtml(hk.error)}</span>` : ""}
                <button class="pill hk-bind-btn" data-action="${escapeHtml(hk.action)}" style="font-family: var(--font-mono); font-size: 11px;">${escapeHtml(hk.combo)}</button>
                <label class="toggle">
                  <input class="hk-item-toggle" data-action="${escapeHtml(hk.action)}" type="checkbox" ${hk.enabled !== false ? "checked" : ""} />
                  <span class="toggle-track"></span>
                </label>
              </div>
            </div>
          `).join("")}
        </div>

        <hr class="divider" />
        <div class="card-header">
          <div class="card-title">${t("settings_low_bat")}</div>
          <span class="badge green">${t("badge_active")}</span>
        </div>
        <div class="pill-group">
          ${[10, 15, 20, 25].map((val) => `
            <button class="pill low-bat-btn ${threshold === val ? "active" : ""}" data-val="${val}">%${val}</button>
          `).join("")}
        </div>
      </div>
    </div>
    <div class="card">
      <div class="card-header"><div class="card-title">${t("history_title")}</div></div>
      <div class="muted">${t("history_hint")}</div>
      <div class="history-grid">${renderBatteryHistory(history, appCfg.battery_rules || {})}</div>
    </div>
    <div class="card">
      <div class="card-header"><div class="card-title">${t("backup_title")}</div></div>
      <div class="muted">${t("backup_hint")}</div>
      <div class="pill-group">
        <button class="btn-primary" id="backup-export">${t("backup_save")}</button>
        <button class="btn-secondary" id="backup-import">${t("backup_restore")}</button>
      </div>
    </div>
  `;

  wireBatteryHistory(panel, history);
  const save = panel.querySelector("#backup-export");
  const restore = panel.querySelector("#backup-import");
  async function handleBackup(importing) {
    save.disabled = restore.disabled = true;
    try {
      const result = await window.pywebview.api.backup_settings(importing);
      if (result?.cancelled) return;
      if (!result?.ok) return showToast(t(importing ? "backup_invalid" : "backup_failed"));
      if (importing) {
        await initThemeFromConfig();
        await loadDevices();
        if (activeView !== "__settings__") await openSettingsView();
      }
      showToast(t(result.restart ? "backup_restart" : importing ? "backup_restored" : "backup_saved"));
    } catch (_) {
      showToast(t("backup_failed"));
    } finally {
      save.disabled = restore.disabled = false;
    }
  }
  save.onclick = () => handleBackup(false);
  restore.onclick = () => handleBackup(true);

  // Wire Theme & Accent
  panel.querySelectorAll(".theme-mode-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextTheme = btn.dataset.theme;
      applyThemeToDom(nextTheme, currentAccent);
      await window.pywebview.api.set_app_setting("theme", nextTheme);
      panel.querySelectorAll(".theme-mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.theme === nextTheme));
      showToast(nextTheme === "dark" ? "Koyu tema aktif" : "Açık tema aktif");
    };
  });

  panel.querySelectorAll(".swatch-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextAccent = btn.dataset.accent;
      applyThemeToDom(currentTheme, nextAccent);
      await window.pywebview.api.set_app_setting("accent", nextAccent);
      panel.querySelectorAll(".swatch-btn").forEach((b) => b.classList.toggle("active", b.dataset.accent === nextAccent));
      showToast("Tema rengi güncellendi");
    };
  });

  document.getElementById("chk-auto-reapply").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("auto_reapply", e.target.checked);
    showToast(e.target.checked ? "Otomatik uygulama açıldı" : "Otomatik uygulama kapatıldı");
  };

  document.getElementById("chk-autostart").onchange = async (e) => {
    const res = await window.pywebview.api.set_app_setting("start_with_windows", e.target.checked);
    showToast(res.start_with_windows ? "Windows başlangıcına eklendi" : "Windows başlangıcından kaldırıldı");
  };

  document.getElementById("chk-tray-bats").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("tray_battery_icons", e.target.checked);
    showToast(e.target.checked ? "Görev çubuğu pil ikonları açıldı" : "Görev çubuğu pil ikonları kapatıldı");
  };

  document.getElementById("chk-osd").onchange = async (e) => {
    await window.pywebview.api.set_app_setting("osd_notifications", e.target.checked);
    showToast(e.target.checked ? "Profil/kısayol bildirimleri açıldı" : "Sessiz mod: bildirimler kapatıldı");
  };

  panel.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.onclick = async () => {
      const nextLang = btn.dataset.lang;
      applyLanguageToStaticDom(nextLang);
      await window.pywebview.api.set_app_setting("language", nextLang);
      renderSidebar();
      await openSettingsView();
      showToast(nextLang === "en" ? "Language: English" : "Dil: Türkçe");
    };
  });

  const btnManualUpd = document.getElementById("btn-manual-check-upd");
  const btnInstallUpd = document.getElementById("btn-install-upd");
  if (btnInstallUpd) {
    btnInstallUpd.onclick = () => startHybridUpdateFlow();
  }
  if (btnManualUpd) {
    btnManualUpd.onclick = async () => {
      const stEl = document.getElementById("lbl-manual-upd-status");
      btnManualUpd.disabled = true;
      if (stEl) stEl.textContent = t("settings_checking");
      const res = await checkRelease(true);
      btnManualUpd.disabled = false;
      if (res && res.ok && res.update_available) {
        showToast(`v${res.latest_version} mevcut!`);
      } else if (res && res.ok) {
        latestUpdateInfo = res;
        if (btnInstallUpd) btnInstallUpd.classList.add("hidden");
        if (stEl) stEl.textContent = `${t("settings_up_to_date")} (v${res.current_version})`;
        showToast(t("settings_up_to_date"));
      } else {
        if (stEl) stEl.textContent = (res && res.error) || "Kontrol edilemedi";
      }
    };
  }
  // If an update download is already in progress, re-attach the live progress bar
  syncUpdateProgressUi();

  function hotkeyFailed(result) {
    if (result?.ok) return false;
    showToast([t("hotkey_failed"), result?.error].filter(Boolean).join(" · "));
    return true;
  }
  document.getElementById("chk-hotkeys").onchange = async (e) => {
    if (hotkeyFailed(await window.pywebview.api.set_app_setting("hotkeys_enabled", e.target.checked))) {
      await openSettingsView();
      return;
    }
    showToast(e.target.checked ? "Global kısayollar açıldı" : "Global kısayollar kapatıldı");
    await openSettingsView();
  };

  panel.querySelectorAll(".hk-item-toggle").forEach((chk) => {
    chk.onchange = async (e) => {
      const action = chk.dataset.action;
      if (hotkeyFailed(await window.pywebview.api.set_hotkey_enabled(action, e.target.checked))) {
        e.target.checked = !e.target.checked;
        return;
      }
      const row = chk.closest(".rgb-row");
      if (row) row.style.opacity = e.target.checked ? "1" : "0.55";
      showToast(e.target.checked ? "Kısayol aktif" : "Kısayol kapatıldı");
    };
  });

  document.getElementById("btn-reset-hotkeys").onclick = async () => {
    if (hotkeyFailed(await window.pywebview.api.reset_hotkey_bindings())) return;
    showToast("Kısayollar varsayılana sıfırlandı");
    await openSettingsView();
  };

  activeRecorderCleanup = null;
  panel.querySelectorAll(".hk-bind-btn").forEach((btn) => {
    btn.onclick = () => {
      if (activeRecorderCleanup) activeRecorderCleanup();
      const origText = btn.textContent;
      const action = btn.dataset.action;
      btn.classList.add("active");
      btn.textContent = "Tuşlara bas...";

      const onKeyDown = async (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (ev.key === "Escape") {
          cleanup();
          btn.textContent = origText;
          return;
        }
        // Ignore pure modifier presses
        if (["Control", "Alt", "Shift", "Meta"].includes(ev.key)) return;

        const parts = [];
        if (ev.ctrlKey) parts.push("Ctrl");
        if (ev.altKey) parts.push("Alt");
        if (ev.shiftKey) parts.push("Shift");

        let keyName = ev.key.toUpperCase();
        if (ev.code && ev.code.startsWith("Digit")) keyName = ev.code.replace("Digit", "");
        else if (ev.code && ev.code.startsWith("Key")) keyName = ev.code.replace("Key", "");
        else if (ev.code && ev.code.startsWith("Numpad")) keyName = "NUM" + ev.code.replace("Numpad", "");
        else if (ev.key === " ") keyName = "SPACE";
        else if (ev.key.startsWith("Arrow")) keyName = ev.key.replace("Arrow", "").toUpperCase();

        parts.push(keyName);
        const combo = parts.join("+");
        cleanup();

        const res = await window.pywebview.api.set_hotkey_binding(action, combo);
        if (res.ok) {
          btn.textContent = combo;
          btn.closest(".rgb-row")?.querySelector(".muted")?.remove();
          showToast(`Kısayol güncellendi: ${combo}`);
        } else {
          btn.textContent = origText;
          hotkeyFailed(res);
        }
      };

      const cleanup = () => {
        window.removeEventListener("keydown", onKeyDown, true);
        btn.classList.remove("active");
        activeRecorderCleanup = null;
      };
      activeRecorderCleanup = cleanup;
      window.addEventListener("keydown", onKeyDown, true);
    };
  });

  const btnReapply = document.getElementById("btn-reapply-now");
  if (btnReapply) {
    btnReapply.onclick = async () => {
      const res = await window.pywebview.api.g733_reapply_saved();
      showToast(res.ok ? "Kayıtlı G733 ayarları uygulandı" : (res.error || "Uygulanamadı"));
    };
  }

  panel.querySelectorAll(".low-bat-btn").forEach((btn) => {
    btn.onclick = async () => {
      const val = Number(btn.dataset.val);
      await window.pywebview.api.set_app_setting("low_battery_threshold", val);
      panel.querySelectorAll(".low-bat-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      showToast(`Düşük pil eşiği: %${val}`);
    };
  });
}
