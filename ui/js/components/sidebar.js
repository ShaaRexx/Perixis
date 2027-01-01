function categorySvg(cat) {
  if (cat === "headset") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/></svg>`;
  }
  if (cat === "mouse") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="3" width="12" height="18" rx="6"/><line x1="12" y1="7" x2="12" y2="11"/></svg>`;
  }
  if (cat === "keyboard") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="6" y1="9" x2="6" y2="9"/><line x1="10" y1="9" x2="10" y2="9"/><line x1="14" y1="9" x2="14" y2="9"/><line x1="18" y1="9" x2="18" y2="9"/><line x1="7" y1="15" x2="17" y2="15"/></svg>`;
  }
  if (cat === "gamepad") {
    return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="6" width="20" height="12" rx="4"/><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="15.5" cy="11" r="1"/><circle cx="17.5" cy="13" r="1"/></svg>`;
  }
  return `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/></svg>`;
}

function categoryLabel(cat) {
  if (cat === "headset") return t("cat_headset");
  if (cat === "mouse") return t("cat_mouse");
  if (cat === "keyboard") return t("cat_keyboard");
  if (cat === "gamepad") return t("cat_gamepad");
  return t("cat_other");
}

// Sidebar rows keep their identity across readings, navigation and reordering.
const sidebarRows = new Map();

function updateRow(row, dev) {
  const bat = cachedBatteries[dev.id];
  const fallback = dev.id === "wraith-w1" ? "8K Wireless" : categoryLabel(dev.category);
  // A silent radio is not evidence that its USB receiver was unplugged.
  const waiting = bat && !bat.available && ["logitech-g733", "wraith-w1"].includes(dev.id);
  setText(row.status, batteryLabel(bat, waiting ? t("receiver_waiting") : fallback));
  row.status.classList.toggle("has-battery", !!bat?.available && bat.percent != null);
}

function renderSidebar() {
  if (activeView !== recorderView) stopRecorders();
  recorderView = activeView;
  const list = document.getElementById("device-list");
  const ids = new Set(devices.map(d => d.id));
  for (const [id, row] of sidebarRows) {
    if (!ids.has(id)) {
      row.btn.remove();
      sidebarRows.delete(id);
      delete cachedBatteries[id];
    }
  }
  if (devices.length && !sidebarRows.size && list.firstChild) list.replaceChildren();
  devices.forEach((dev, i) => {
    let row = sidebarRows.get(dev.id);
    if (!row || row.category !== dev.category) {
      row?.btn.remove();
      const btn = document.createElement("button");
      btn.className = "device-item";
      btn.innerHTML = `
        <div class="device-thumb-wrap">
          <img class="device-thumb" data-device-img="${escapeHtml(dev.id)}" data-device-cat="${escapeHtml(dev.category)}"
            src="${escapeHtml(getDeviceAsset(dev.id, dev.category))}" alt="${escapeHtml(dev.name)}"
            onerror="this.style.display='none'; this.nextElementSibling.style.display='grid';" />
          <span style="display:none;place-items:center;color:var(--muted)">${categorySvg(dev.category)}</span>
        </div>
        <div class="device-info-col">
          <div class="device-name">${escapeHtml(dev.name)}</div>
          <div class="device-sub-row"><span></span><span class="active-pill"></span></div>
        </div>`;
      btn.onclick = () => selectDevice(dev.id);
      row = {btn, category: dev.category, name: btn.querySelector(".device-name"),
        img: btn.querySelector("img"), status: btn.querySelector(".device-sub-row span"),
        pill: btn.querySelector(".active-pill")};
      sidebarRows.set(dev.id, row);
    }
    if (list.children[i] !== row.btn) list.insertBefore(row.btn, list.children[i] || null);
    setText(row.name, dev.name);
    if (row.img.alt !== dev.name) row.img.alt = dev.name;
    const active = activeView === dev.id;
    row.btn.classList.toggle("active", active);
    row.pill.classList.toggle("hidden", !active);
    setText(row.pill, t("badge_active").toLocaleUpperCase(window.currentLang === "en" ? "en" : "tr"));
    updateRow(row, dev);
  });
  updateNavActiveStates();
}
