/* ============================================================
   Profiles & Auto Game Detection View
   ============================================================ */
let _cachedInstalledApps = null;

async function openInstalledAppPickerModal(initialExes, onConfirm) {
  const selected = new Set((initialExes || []).map((x) => x.trim()).filter(Boolean));

  const backdrop = document.createElement("div");
  backdrop.className = "app-modal-backdrop";
  backdrop.innerHTML = `
    <div class="app-modal">
      <div class="app-modal-header">
        <div class="card-title">${t("modal_pick_title")}</div>
        <button id="btn-close-app-modal" class="btn-ghost" style="padding: 4px 9px;">✕</button>
      </div>
      <div class="app-modal-search">
        <input id="inp-app-modal-search" class="field-input" type="text" placeholder="${t("modal_search_placeholder")}" autocomplete="off" />
      </div>
      <div id="app-modal-list" class="app-modal-list">
        <div class="empty-state" style="padding: 28px 0;">${t("modal_scanning")}</div>
      </div>
      <div class="app-modal-footer">
        <span id="lbl-app-modal-count" class="muted" style="font-size: 12px;">${selected.size} ${t("modal_selected_count")}</span>
        <div style="display: flex; gap: 8px;">
          <button id="btn-cancel-app-modal" class="btn-ghost">${t("modal_cancel")}</button>
          <button id="btn-done-app-modal" class="btn-primary">${t("modal_done")}</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const close = () => { stopRecorders(); backdrop.remove(); };
  backdrop.addEventListener("click", (ev) => {
    if (ev.target === backdrop) close();
  });
  backdrop.querySelector("#btn-close-app-modal").onclick = close;
  backdrop.querySelector("#btn-cancel-app-modal").onclick = close;
  backdrop.querySelector("#btn-done-app-modal").onclick = () => {
    onConfirm(Array.from(selected));
    close();
  };

  if (!_cachedInstalledApps) {
    try {
      _cachedInstalledApps = await window.pywebview.api.list_installed_apps(false);
    } catch (_) {
      _cachedInstalledApps = [];
    }
  }
  const apps = _cachedInstalledApps || [];

  const listEl = backdrop.querySelector("#app-modal-list");
  const countEl = backdrop.querySelector("#lbl-app-modal-count");
  const searchEl = backdrop.querySelector("#inp-app-modal-search");

  const renderList = (query) => {
    const q = (query || "").trim().toLowerCase();
    const filtered = q
      ? apps.filter((a) => a.name.toLowerCase().includes(q) || a.exe.toLowerCase().includes(q))
      : apps;
    if (filtered.length === 0) {
      listEl.innerHTML = `<div class="empty-state" style="padding: 24px 0;">${t("modal_empty")}</div>`;
      return;
    }
    listEl.innerHTML = filtered.map((a) => {
      const isSel = selected.has(a.exe);
      const initial = (a.name || a.exe || "?").charAt(0).toUpperCase();
      return `
        <button type="button" class="app-picker-item ${isSel ? "selected" : ""}" data-exe="${escapeHtml(a.exe)}">
          ${/^data:image\/png;base64,[A-Za-z0-9+/]+=*$/.test(a.icon)
            ? `<img class="app-picker-icon" src="${escapeHtml(a.icon)}" alt="" />`
            : `<span class="app-picker-icon-fallback">${escapeHtml(initial)}</span>`}
          <div class="app-picker-info">
            <div class="app-picker-name">${escapeHtml(a.name)}</div>
            <div class="app-picker-exe">${escapeHtml(a.exe)}</div>
          </div>
          <span class="app-picker-check">${isSel ? "✓ Seçili" : ""}</span>
        </button>
      `;
    }).join("");

    listEl.querySelectorAll(".app-picker-item").forEach((item) => {
      item.onclick = () => {
        const exe = item.dataset.exe;
        if (selected.has(exe)) selected.delete(exe);
        else selected.add(exe);
        countEl.textContent = `${selected.size} ${t("modal_selected_count")}`;
        renderList(searchEl.value);
      };
    });
  };

  searchEl.oninput = () => renderList(searchEl.value);
  renderList("");
  searchEl.focus();
}

function renderSelectedAppChips(containerEl, exeList, onRemove) {
  if (!containerEl) return;
  if (!exeList || exeList.length === 0) {
    containerEl.innerHTML = `<span class="muted" style="font-size: 12px;">${t("prof_no_apps")}</span>`;
    return;
  }
  containerEl.innerHTML = exeList.map((exe) => `
    <span class="app-chip">
      <span>${escapeHtml(exe)}</span>
      <button type="button" class="app-chip-x" data-exe="${escapeHtml(exe)}" title="Kaldır">×</button>
    </span>
  `).join("");
  containerEl.querySelectorAll(".app-chip-x").forEach((b) => {
    b.onclick = () => onRemove(b.dataset.exe);
  });
}

function profilePreviewLine({name, control, status, value}) {
  const label = control === "output" ? t("preview_volume") : t("cap_" + control);
  let detail = "";
  if (value != null && status !== "skip") {
    if (control === "game_mode") detail = t(value ? "stat_open" : "stat_closed");
    else if (control === "dpi_slot") detail = t("prof_stage") + " " + value;
    else detail = value + (control === "polling_rate" ? " Hz" : "%");
  }
  return `<div class="preview-line">
    <span><strong>${escapeHtml(name)}</strong> · ${escapeHtml(label)}${detail ? " · " + escapeHtml(detail) : ""}</span>
    <span class="badge ${status === "planned" ? "green" : ""}">${t("preview_" + status)}</span>
  </div>`;
}

async function refreshProfilePreview(box) {
  const request = Symbol();
  box.previewRequest = request;
  const body = box.querySelector(".preview-body");
  if (!box.open) {
    body.replaceChildren();
    return;
  }
  const current = () => box.isConnected && box.open && box.previewRequest === request;
  try {
    const result = await window.pywebview.api.preview_profile(box.dataset.id);
    if (!current()) return;
    if (!result?.ok) throw new Error();
    if (!result.rows.length) {
      body.textContent = t("preview_empty");
      return;
    }
    body.innerHTML = result.rows.map(profilePreviewLine).join("");
  } catch {
    if (current()) body.textContent = t("device_failed");
  }
}

window.onGameChange = ({detected_game, active_id}) => {
  if (activeView !== "__profiles__") return;
  const status = document.getElementById("profile-detection");
  if (!status) return; // Do not interrupt the editor or discard drafts.
  setText(status, detected_game ? t("detected_game") + ": " + detected_game : t("prof_auto_desc"));
  document.querySelectorAll(".profile-card").forEach(card => {
    const button = card.querySelector(".profile-apply-btn");
    const badge = card.querySelector(".card-header .badge");
    const active = button.dataset.id === active_id;
    card.style.borderColor = active ? "var(--accent)" : "var(--border)";
    badge.classList.toggle("accent", active);
    setText(badge, t(active ? "badge_active" : card.dataset.kind));
    button.classList.toggle("btn-secondary", active);
    button.classList.toggle("btn-primary", !active);
    setText(button, t(active ? "prof_reapply" : "prof_activate"));
  });
};

async function openProfilesView() {
  activeView = "__profiles__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("profiles_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  const data = await window.pywebview.api.get_profiles_state();
  const profiles = data.profiles || [];
  const activeId = data.active_profile_id || "default";
  const autoGame = Boolean(data.auto_game_profiles);
  const gameStatus = data.game_status || {};
  let newProfileApps = [];

  panel.innerHTML = `
    <div class="card">
      <div class="switch-row">
        <div>
          <div class="card-title">${t("prof_auto_title")}</div>
          <div id="profile-detection" class="muted" style="margin-top: 2px;">
            ${gameStatus.detected_game
              ? `${t("detected_game")}: <strong style="color: var(--success);">${escapeHtml(gameStatus.detected_game)}</strong>`
              : t("prof_auto_desc")}
          </div>
        </div>
        ${renderToggle("chk-auto-game", autoGame)}
      </div>
      <div class="switch-row">
        <div>
          <div class="control-label">${t("prof_focus")}</div>
          <div class="muted">${t("prof_focus_help")}</div>
        </div>
        ${renderToggle("chk-prefer-focus", data.prefer_foreground === true)}
      </div>
      ${Object.entries(data.trigger_conflicts || {}).map(([exe, owner]) => {
        const profile = profiles.find(p => p.id === owner);
        if (!profile) return "";
        return `<div class="muted profile-conflict">${t("prof_conflict")} · ${escapeHtml(exe)} → <strong>${escapeHtml(localizeProfileName(profile))}</strong></div>`;
      }).join("")}
    </div>

    <div class="grid-2 profile-grid">
      ${profiles.map((p) => {
        const isActive = p.id === activeId;
        const g = p.g733 || {};
        const w = p.w1 || {};
        const kb = p.keyboard || {};
        const disabled = new Set(p.disabled_controls || []);
        const label = (key, value) => disabled.has(key) ? t("prof_keep_current") : value;
        const triggers = (p.exe_triggers || []).join(", ");
        return `
        <div class="card profile-card" data-kind="${p.builtin ? "badge_builtin" : "badge_custom"}" style="border-color: ${isActive ? "var(--accent)" : "var(--border)"};">
          <div class="card-header">
            <div class="card-title">${escapeHtml(localizeProfileName(p))}</div>
            ${isActive ? `<span class="badge accent">${t("badge_active")}</span>` : `<span class="badge">${p.builtin ? t("badge_builtin") : t("badge_custom")}</span>`}
          </div>
          <div class="muted" style="font-size: 12px; line-height: 1.7;">
            ${t("cat_headset")}: RGB <strong>${escapeHtml(label("rgb", g.rgb_mode || "fixed"))}</strong> · Sidetone <strong>${label("sidetone", "%" + escapeHtml(g.sidetone ?? 0))}</strong><br/>
            ${t("cat_mouse")}: <strong>${escapeHtml(!disabled.has("polling_hz") && w.polling_hz ? w.polling_hz + " Hz" : t("prof_keep_current"))}</strong>${!disabled.has("dpi_slot") && w.dpi_slot != null ? ` · <strong>${t("prof_stage")} ${escapeHtml(w.dpi_slot + 1)}</strong>` : ""}<br/>
            ${t("cat_keyboard")}: ${t("prof_win_lock")} <strong>${label("win_key_lock", kb.win_key_lock ? t("stat_open") : t("stat_closed"))}</strong>
            ${triggers ? `<br/>${t("prof_auto_label")}: <code>${escapeHtml(triggers)}</code>` : ""}
          </div>
          <details class="profile-preview" data-id="${escapeHtml(p.id)}">
            <summary>${t("preview_title")}</summary>
            <div class="preview-body" aria-live="polite"></div>
          </details>
          <div class="profile-card-actions">
            <button class="${isActive ? "btn-secondary" : "btn-primary"} profile-apply-btn" data-id="${escapeHtml(p.id)}" style="flex: 1;">
              ${isActive ? t("prof_reapply") : t("prof_activate")}
            </button>
            <button class="btn-secondary profile-edit-btn" data-id="${escapeHtml(p.id)}">${t("prof_edit")}</button>
            <button class="btn-ghost profile-exp-btn" data-id="${escapeHtml(p.id)}">${t("prof_share")}</button>
            ${!p.builtin ? `<button class="btn-ghost profile-del-btn" data-id="${escapeHtml(p.id)}">${t("prof_delete")}</button>` : ""}
          </div>
        </div>
        `;
      }).join("")}
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_new_title")}</div>
      </div>
      <div class="grid-2">
        <div class="control-row">
          <label class="muted">${t("prof_name_label")}</label>
          <input id="inp-prof-name" class="field-input" type="text" placeholder="${t("prof_name_placeholder")}" />
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_apps_label")}</label>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-pick-new-apps" type="button" class="btn-secondary" style="white-space: nowrap;">${t("prof_pick_apps")}</button>
            <div id="new-prof-app-chips" class="app-chips-row"></div>
          </div>
        </div>
      </div>
      <button id="btn-create-profile" class="btn-primary">${t("prof_save")}</button>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_import_title")}</div>
        <span class="badge">JSON</span>
      </div>
      <textarea id="inp-import-json" class="field-input" rows="3" placeholder="${t("prof_import_placeholder")}"></textarea>
      <button id="btn-import-profile" class="btn-secondary">${t("prof_import_btn")}</button>
    </div>
  `;

  const syncNewChips = () => {
    renderSelectedAppChips(document.getElementById("new-prof-app-chips"), newProfileApps, (exe) => {
      newProfileApps = newProfileApps.filter((x) => x !== exe);
      syncNewChips();
    });
  };
  syncNewChips();

  document.getElementById("btn-pick-new-apps").onclick = () => {
    openInstalledAppPickerModal(newProfileApps, (picked) => {
      newProfileApps = picked;
      syncNewChips();
    });
  };

  const auto = panel.querySelector("#chk-auto-game");
  const focus = panel.querySelector("#chk-prefer-focus");
  focus.disabled = !auto.checked;
  for (const [control, key] of [[auto, "auto_game_profiles"], [focus, "prefer_foreground"]]) {
    control.onchange = async () => {
      auto.disabled = focus.disabled = true;
      try {
        const saved = await window.pywebview.api.set_app_setting(key, control.checked);
        if (!saved?.ok) throw new Error();
        if (control === auto) showToast(auto.checked ? "Otomatik uygulama algılama açıldı" : "Otomatik uygulama algılama kapatıldı");
      } catch {
        control.checked = !control.checked;
        showToast(t("device_failed"));
      } finally {
        auto.disabled = false;
        focus.disabled = !auto.checked;
      }
    };
  }

  panel.querySelectorAll(".profile-preview").forEach(box => {
    box.ontoggle = () => refreshProfilePreview(box);
  });
  panel.querySelectorAll(".profile-apply-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.apply_profile(btn.dataset.id);
      if (res.ok) {
        const skipped = res.skipped?.length || 0;
        showToast(res.profile.name + " · " + t("preview_applied") +
          (skipped ? " · " + t("preview_skipped_count").replace("{n}", skipped) : ""));
        await openProfilesView();
      } else {
        showToast(res.error === "PROFILE_RESTORE_FAILED" ? t("prof_restore_failed") : res.error || t("device_failed"));
      }
    };
  });

  panel.querySelectorAll(".profile-edit-btn").forEach((btn) => {
    btn.onclick = () => {
      const target = profiles.find((p) => p.id === btn.dataset.id);
      if (target) openProfileEditor(target);
    };
  });

  panel.querySelectorAll(".profile-del-btn").forEach((btn) => {
    btn.onclick = async () => {
      await window.pywebview.api.delete_profile(btn.dataset.id);
      showToast("Profil silindi");
      await openProfilesView();
    };
  });

  panel.querySelectorAll(".profile-exp-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await window.pywebview.api.export_profile_json(btn.dataset.id);
      if (res.ok) {
        try {
          await navigator.clipboard.writeText(res.json);
          showToast("Profil JSON olarak panoya kopyalandı!");
        } catch (_) {
          showToast("Profil dışa aktarıldı");
        }
      }
    };
  });

  document.getElementById("btn-import-profile").onclick = async () => {
    const raw = document.getElementById("inp-import-json").value;
    const res = await window.pywebview.api.import_profile_json(raw);
    if (res.ok) {
      showToast(`'${res.profile.name}' içe aktarıldı!`);
      await openProfilesView();
    } else {
      showToast(res.error || "İçe aktarılamadı");
    }
  };

  document.getElementById("btn-create-profile").onclick = async () => {
    const name = document.getElementById("inp-prof-name").value;
    const exes = newProfileApps.join(", ");
    // Created cleanly with default settings; user can customize inside Edit
    const res = await window.pywebview.api.create_profile(name, "", exes, 1000, false);
    if (res.ok) {
      showToast(`'${res.profile.name}' oluşturuldu`);
      await openProfilesView();
    } else {
      showToast(res.error || "Profil oluşturulamadı");
    }
  };
}

function profileControls(profile) {
  const labels = [
    ["rgb", "RGB", ".ed-rgb-mode, #ed-c-top, #ed-c-bot, #ed-bright"],
    ["eq", "EQ", ".ed-eq-preset, .ed-eq-slider"],
    ["sidetone", "Sidetone", "#ed-side"],
    ["polling_hz", "Polling Rate", "#ed-w1-poll"],
    ["dpi_slot", t("prof_active_dpi"), "#ed-w1-slot"],
    ["win_key_lock", t("prof_win_lock"), "#ed-winlock"]
  ];
  const disabled = new Set(profile.disabled_controls || []);
  const levels = new Map(Object.entries(profile.app_volumes || {}));
  const volumeRow = (key, title, level, enabled = true) => `
    <div class="control-row">
      <div class="control-label">
        <label><input type="checkbox" class="ed-volume-on" ${enabled ? "checked" : ""} /> ${escapeHtml(title)}</label>
        <strong>${level}%</strong>
      </div>
      <input type="range" min="0" max="100" value="${level}" data-volume="${escapeHtml(key)}"
        aria-label="${escapeHtml(title)}" ${enabled ? "" : "disabled"} />
    </div>`;
  const markup = `
    <div class="card">
      <div class="card-title">${t("prof_include")}</div>
      <div class="pill-group">
        ${labels.map(([key, label]) => `<label class="pill">
          <input class="ed-include" data-control-key="${key}" type="checkbox" ${disabled.has(key) ? "" : "checked"} />
          ${label}</label>`).join("")}
      </div>
    </div>
    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_mix")}</div>
        <button type="button" class="btn-secondary" id="ed-mix-apps">${t("prof_pick_apps")}</button>
      </div>
      ${volumeRow("", t("prof_output"), profile.output_volume ?? 50, profile.output_volume != null)}
      <div class="grid-2" id="ed-mix-list"></div>
    </div>`;

  function bind(panel) {
    panel.querySelectorAll(".ed-include").forEach(box => {
      const [key, , selector] = labels.find(([id]) => id === box.dataset.controlKey);
      box.onchange = () => {
        if (box.checked) disabled.delete(key); else disabled.add(key);
        panel.querySelectorAll(selector).forEach(field => { field.disabled = !box.checked; });
      };
      box.onchange();
    });
    const list = panel.querySelector("#ed-mix-list");
    function renderLevels() {
      list.innerHTML = [...levels].map(([exe, value]) => volumeRow(exe, exe, value)).join("");
      list.hidden = !levels.size;
      panel.querySelectorAll("[data-volume]").forEach(input => {
        const row = input.closest(".control-row");
        row.querySelector(".ed-volume-on").onchange = e => { input.disabled = !e.target.checked; };
        input.oninput = () => { row.querySelector("strong").textContent = input.value + "%"; };
      });
    }
    renderLevels();
    panel.querySelector("#ed-mix-apps").onclick = () => {
      const saved = read(panel).app_volumes;
      openInstalledAppPickerModal(Object.keys(saved), apps => {
        if (apps.length > 32) return showToast(t("prof_mix_limit"));
        levels.clear();
        for (const exe of apps) levels.set(exe, saved[exe] ?? 50);
        renderLevels();
      });
    };
  }
  function read(panel) {
    const result = {disabled_controls:[...disabled], output_volume:null, app_volumes:{}};
    for (const input of panel.querySelectorAll("[data-volume]")) {
      if (input.disabled) continue;
      if (input.dataset.volume) result.app_volumes[input.dataset.volume] = Number(input.value);
      else result.output_volume = Number(input.value);
    }
    return result;
  }
  return {markup, bind, read};
}

function openProfileEditor(profile) {
  const options = profileControls(profile);
  const g = profile.g733 || {};
  const w = profile.w1 || {};
  const kb = profile.keyboard || {};
  const gains = Array.isArray(g.eq) && g.eq.length === 10 ? [...g.eq] : new Array(10).fill(0);
  let rgbMode = g.rgb_mode || "fixed";
  let editorApps = [...(profile.exe_triggers || [])];

  document.getElementById("active-device-name").textContent = `${t("prof_edit_title")} · ${localizeProfileName(profile)}`;
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `
    <div style="display: flex; justify-content: space-between; align-items: center;">
      <button id="btn-back-profiles" class="btn-ghost">${t("prof_back")}</button>
      <button id="btn-save-profile" class="btn-primary">${t("prof_save_changes")}</button>
    </div>

    ${options.markup}
    <!-- General & Mouse/Keyboard -->
    <div class="grid-2">
      <div class="card">
        <div class="card-title">${t("prof_general_card")}</div>
        <div class="control-row">
          <label class="muted">${t("prof_name_label")}</label>
          <input id="ed-name" class="field-input" type="text" value="${escapeHtml(profile.name || "")}" />
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_linked_apps")}</label>
          <div style="display: flex; align-items: center; gap: 8px;">
            <button id="btn-pick-ed-apps" type="button" class="btn-secondary" style="white-space: nowrap;">${t("prof_pick_apps")}</button>
            <div id="ed-app-chips" class="app-chips-row"></div>
          </div>
          <input id="ed-exes" type="hidden" value="${escapeHtml(editorApps.join(", "))}" />
        </div>
        <hr class="divider" />
        <div class="switch-row">
          <div>
            <div style="font-size: 13px; font-weight: 600;">${t("prof_win_lock")}</div>
            <div class="muted" style="font-size: 11.5px;">${t("prof_win_lock_desc")}</div>
          </div>
          ${renderToggle("ed-winlock", Boolean(kb.win_key_lock))}
        </div>
      </div>

      <div class="card">
        <div class="card-title">${t("prof_mouse_card")}</div>
        <div class="control-row">
          <label class="muted">Polling Rate</label>
          <select id="ed-w1-poll" class="field-input">
            <option value="none" ${w.polling_hz == null ? "selected" : ""}>${t("prof_keep_current_long")}</option>
            ${[125, 250, 500, 1000, 2000, 4000, 8000].map((hz) => `
              <option value="${escapeHtml(hz)}" ${Number(w.polling_hz) === hz ? "selected" : ""}>${hz >= 1000 ? `${hz / 1000}K Hz (${escapeHtml(hz)})` : `${escapeHtml(hz)} Hz`}</option>
            `).join("")}
          </select>
        </div>
        <div class="control-row">
          <label class="muted">${t("prof_active_dpi")}</label>
          <select id="ed-w1-slot" class="field-input">
            <option value="none" ${w.dpi_slot == null ? "selected" : ""}>${t("prof_keep_current_long")}</option>
            ${[0, 1, 2, 3].map((s) => `
              <option value="${s}" ${w.dpi_slot != null && Number(w.dpi_slot) === s ? "selected" : ""}>${t("prof_stage")} ${s + 1}</option>
            `).join("")}
          </select>
        </div>
      </div>
    </div>

    <!-- Headset Lighting & Sidetone -->
    <div class="card">
      <div class="card-title">${t("prof_headset_card")}</div>
      <div class="grid-2">
        <div class="control-row">
          <span class="muted">${t("prof_rgb_mode")}</span>
          <div class="pill-group">
            ${[
              ["fixed", t("prof_rgb_fixed")],
              ["breathing", t("prof_rgb_breathing")],
              ["cycle", t("prof_rgb_cycle")],
              ["off", t("prof_rgb_off")],
            ].map(([m, label]) => `
              <button class="pill ed-rgb-mode ${rgbMode === m ? "active" : ""}" data-mode="${m}">${label}</button>
            `).join("")}
          </div>
        </div>
        <div class="grid-2" style="gap: 10px;">
          <div class="rgb-row sub-box" style="flex-direction: row;">
            <span style="font-size: 12.5px; font-weight: 600;">${t("prof_top_color")}</span>
            <input id="ed-c-top" type="color" value="${escapeHtml(g.color_top || "#00e5ff")}" />
          </div>
          <div class="rgb-row sub-box" style="flex-direction: row;">
            <span style="font-size: 12.5px; font-weight: 600;">${t("prof_bot_color")}</span>
            <input id="ed-c-bot" type="color" value="${escapeHtml(g.color_bottom || "#7c3aed")}" />
          </div>
        </div>
      </div>
      <div class="grid-2" style="margin-top: 4px;">
        <div class="control-row">
          <div class="control-label"><span>${t("prof_brightness")}</span><strong id="lbl-ed-bright">${escapeHtml(g.brightness ?? 100)}%</strong></div>
          <input id="ed-bright" type="range" min="5" max="100" value="${escapeHtml(g.brightness ?? 100)}" />
        </div>
        <div class="control-row">
          <div class="control-label"><span>${t("prof_sidetone")}</span><strong id="lbl-ed-side">${escapeHtml(g.sidetone ?? 0)}%</strong></div>
          <input id="ed-side" type="range" min="0" max="100" value="${escapeHtml(g.sidetone ?? 0)}" />
        </div>
      </div>
    </div>

    <!-- G733 10-Band EQ -->
    <div class="card">
      <div class="card-header">
        <div class="card-title">${t("prof_eq_title")}</div>
        <div class="pill-group">
          ${Object.keys(EQ_PRESETS).map((name) => `<button class="pill ed-eq-preset" data-preset="${name}">${name}</button>`).join("")}
        </div>
      </div>
      <div class="eq-grid">
        ${EQ_FREQS.map((freq, idx) => `
          <div class="eq-band">
            <span class="eq-val" id="ed-eq-val-${idx}">${gains[idx] > 0 ? "+" : ""}${escapeHtml(gains[idx])} dB</span>
            <div class="eq-slider-wrap">
              <input class="eq-slider ed-eq-slider" id="ed-eq-band-${idx}" type="range" min="-12" max="12" step="1" value="${escapeHtml(gains[idx])}" data-idx="${idx}" />
            </div>
            <span class="eq-freq">${freq}</span>
          </div>
        `).join("")}
      </div>
    </div>
  `;

  options.bind(panel);
  document.getElementById("btn-back-profiles").onclick = openProfilesView;

  const syncEditorChips = () => {
    const hiddenEl = document.getElementById("ed-exes");
    if (hiddenEl) hiddenEl.value = editorApps.join(", ");
    renderSelectedAppChips(document.getElementById("ed-app-chips"), editorApps, (exe) => {
      editorApps = editorApps.filter((x) => x !== exe);
      syncEditorChips();
    });
  };
  syncEditorChips();

  const btnPickEdApps = document.getElementById("btn-pick-ed-apps");
  if (btnPickEdApps) {
    btnPickEdApps.onclick = () => {
      openInstalledAppPickerModal(editorApps, (picked) => {
        editorApps = picked;
        syncEditorChips();
      });
    };
  }

  panel.querySelectorAll(".ed-rgb-mode").forEach((btn) => {
    btn.onclick = () => {
      rgbMode = btn.dataset.mode;
      panel.querySelectorAll(".ed-rgb-mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === rgbMode));
    };
  });

  document.getElementById("ed-bright").oninput = (e) => (document.getElementById("lbl-ed-bright").textContent = `${e.target.value}%`);
  document.getElementById("ed-side").oninput = (e) => (document.getElementById("lbl-ed-side").textContent = `${e.target.value}%`);

  panel.querySelectorAll(".ed-eq-slider").forEach((s) => {
    s.oninput = (e) => {
      const idx = Number(e.target.dataset.idx);
      const val = Number(e.target.value);
      gains[idx] = val;
      document.getElementById(`ed-eq-val-${idx}`).textContent = `${val > 0 ? "+" : ""}${val} dB`;
    };
  });

  panel.querySelectorAll(".ed-eq-preset").forEach((btn) => {
    btn.onclick = () => {
      const preset = EQ_PRESETS[btn.dataset.preset];
      preset.forEach((v, i) => {
        gains[i] = v;
        document.getElementById(`ed-eq-band-${i}`).value = v;
        document.getElementById(`ed-eq-val-${i}`).textContent = `${v > 0 ? "+" : ""}${v} dB`;
      });
    };
  });

  document.getElementById("btn-save-profile").onclick = async () => {
    const pollVal = document.getElementById("ed-w1-poll").value;
    const slotVal = document.getElementById("ed-w1-slot").value;
    const payload = {
      ...options.read(panel),
      name: document.getElementById("ed-name").value,
      exe_triggers: document.getElementById("ed-exes").value,
      g733: {
        rgb_mode: rgbMode,
        color_top: document.getElementById("ed-c-top").value,
        color_bottom: document.getElementById("ed-c-bot").value,
        brightness: Number(document.getElementById("ed-bright").value),
        speed: g.speed ?? 2000,
        sidetone: Number(document.getElementById("ed-side").value),
        eq: gains,
      },
      w1: {
        polling_hz: pollVal === "none" ? null : Number(pollVal),
        dpi_slot: slotVal === "none" ? null : Number(slotVal),
      },
      keyboard: {
        win_key_lock: document.getElementById("ed-winlock").checked,
      },
    };
    const res = await window.pywebview.api.update_profile(profile.id, payload);
    if (res.ok) {
      showToast(`'${res.profile.name}' kaydedildi`);
      await openProfilesView();
    } else {
      showToast(res.error === "INVALID_PROFILE" ? t("prof_invalid") : res.error || "Kaydedilemedi");
    }
  };
}
