async function openDiscoveryView() {
  activeView = "__discovery__";
  renderSidebar();

  document.getElementById("active-device-name").textContent = t("discovery_title");
  document.getElementById("active-device-meta").textContent = "";

  const panel = document.getElementById("device-panel");
  panel.innerHTML = `<div class="empty-state">USB portları taranıyor...</div>`;

  let unknown = [], hidden = [];
  try {
    [unknown, hidden] = await Promise.all([
      window.pywebview.api.discover_unknown_devices(),
      window.pywebview.api.get_hidden_devices(),
    ]);
  } catch (err) {
    panel.innerHTML = `<div class="card"><div class="card-title">Tarama Hatası</div><p class="muted">${escapeHtml(String(err))}</p></div>`;
    return;
  }
  if (activeView !== "__discovery__") return;

  panel.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("disc_card_title")}</div>
          <div class="muted">${t("disc_card_desc")}</div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button id="btn-disc-diag" class="btn-ghost">${t("disc_copy_diag")}</button>
          <button id="btn-disc-refresh" class="btn-secondary">${t("disc_rescan")}</button>
        </div>
      </div>
    </div>

    ${hidden.length ? `
      <div class="card">
        <div class="card-header"><div class="card-title">${t("disc_hidden")}</div></div>
        ${hidden.map((item, idx) => `
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            <div style="flex:1;overflow-wrap:anywhere">
              <strong>${escapeHtml(item.name)}</strong>
              ${item.name !== item.key ? `<div class="muted">${escapeHtml(item.key)}</div>` : ""}
            </div>
            ${item.native ? `<span class="badge green">${t(item.new_driver ? "disc_new_driver" : "disc_native")}</span>` : ""}
            <button class="btn-secondary disc-restore" data-idx="${idx}">${t("disc_restore")}</button>
          </div>
        `).join("")}
      </div>
    ` : ""}

    ${!unknown.length && !hidden.length ? `
      <div class="card">
        <div class="card-title">${t("disc_all_known_title")}</div>
        <p class="muted">${t("disc_all_known_desc")}</p>
      </div>
    ` : unknown.length ? `
      <div class="grid-2">
        ${unknown.map((u, idx) => `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">${escapeHtml(u.product)}</div>
                <div class="muted">${escapeHtml(u.manufacturer)} · <code>${escapeHtml(u.vid)}:${escapeHtml(u.pid)}</code> · ${escapeHtml(u.interface_count)} ${t("disc_channels")}</div>
              </div>
              <span class="badge">${categoryLabel(u.category_guess)}</span>
            </div>
            <div class="muted" style="font-size: 12px;">
              ${t("disc_proto_guess")}: <strong style="color: var(--text);">${escapeHtml(u.protocol_label)}</strong>
            </div>
            <div class="grid-2" style="gap: 8px;">
              <input id="man-name-${idx}" class="field-input" type="text" value="${escapeHtml(u.product)}" />
              <select id="man-cat-${idx}" class="field-input">
                <option value="headset" ${u.category_guess === "headset" ? "selected" : ""}>${t("cat_headset")}</option>
                <option value="mouse" ${u.category_guess === "mouse" ? "selected" : ""}>${t("cat_mouse")}</option>
                <option value="keyboard" ${u.category_guess === "keyboard" ? "selected" : ""}>${t("cat_keyboard")}</option>
                <option value="other" ${u.category_guess === "other" ? "selected" : ""}>${t("cat_other")}</option>
              </select>
            </div>
            <div style="display: flex; gap: 8px;">
              <button class="btn-primary disc-add-btn" data-idx="${idx}" style="flex: 1;">${t("disc_add_btn")}</button>
              <button class="btn-secondary disc-copy-btn" data-idx="${idx}">${t("disc_copy_btn")}</button>
            </div>
          </div>
        `).join("")}
      </div>
    ` : ""}
  `;

  const btnDiag = document.getElementById("btn-disc-diag");
  if (btnDiag) {
    btnDiag.onclick = async () => {
      try {
        const rep = await window.pywebview.api.get_diagnostics_report();
        await navigator.clipboard.writeText(JSON.stringify(rep, null, 2));
        showToast(t("toast_diag_copied"));
      } catch (_) {
        showToast("Rapor kopyalanamadı");
      }
    };
  }

  document.getElementById("btn-disc-refresh").onclick = async () => {
    devices = await window.pywebview.api.scan_devices();
    cachedBatteries = Object.create(null);
    refreshVisibleProductImages();
    await refreshAllBatteries();
    showToast(t("toast_rescanned"));
    await openDiscoveryView();
  };

  panel.querySelectorAll(".disc-restore").forEach(btn => {
    btn.onclick = async () => {
      const item = hidden[Number(btn.dataset.idx)];
      btn.disabled = true;
      try {
        devices = await window.pywebview.api.restore_hidden_device(item.vid, item.pid);
        cachedBatteries = Object.create(null);
        renderSidebar();
        await refreshAllBatteries();
        showToast(t("disc_restored"));
        if (activeView === "__discovery__") await openDiscoveryView();
      } catch (_) {
        btn.disabled = false;
        showToast(t("device_failed"));
      }
    };
  });

  panel.querySelectorAll(".disc-add-btn").forEach((btn) => {
    btn.onclick = async () => {
      const idx = Number(btn.dataset.idx);
      const u = unknown[idx];
      const name = document.getElementById(`man-name-${idx}`).value;
      const cat = document.getElementById(`man-cat-${idx}`).value;
      const res = await window.pywebview.api.add_manual_device(u.vid, u.pid, name, u.manufacturer, cat, u.protocol_guess || "generic");
      if (res.ok) {
        showToast(`${res.device.name} eklendi`);
        await loadDevices();
        await openDiscoveryView();
      }
    };
  });

  panel.querySelectorAll(".disc-copy-btn").forEach((btn) => {
    btn.onclick = async () => {
      const u = unknown[Number(btn.dataset.idx)];
      const report = JSON.stringify(u, null, 2);
      try {
        await navigator.clipboard.writeText(report);
        showToast("HID geliştirici raporu panoya kopyalandı");
      } catch (_) {
        showToast(`${u.vid}:${u.pid} (${u.interface_count} kanal)`);
      }
    };
  });
}
