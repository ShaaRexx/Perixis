/* Perixis — Universal Device Colorways Registry & Hero Visual Helper */
window.deviceColorways = {};

const _CW_DEFAULT = { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.22)", filter: "none" };

// Option A: Only models with dedicated per-colorway studio renders show a Colorway picker.
// Logitech G733 renders its own 4-photo colorway bar (white/black/blue/lilac) directly in app.js.
const MODEL_COLORWAY_PRESETS = {};

function getColorwaysForDevice(dev) {
  const id = (dev && dev.id ? dev.id : "").toLowerCase();
  return MODEL_COLORWAY_PRESETS[id] || [];
}

function getActiveColorwayObj(dev) {
  const list = getColorwaysForDevice(dev);
  if (!list.length) return _CW_DEFAULT;
  const saved = window.deviceColorways[dev.id];
  return list.find((c) => c.id === saved) || list[0];
}

function renderColorwayPickerHtml(dev, prefix) {
  const list = getColorwaysForDevice(dev);
  if (list.length <= 1) return "";
  const active = getActiveColorwayObj(dev);
  const label = window.currentLang === "en" ? "Colorway" : "Gövde Rengi";
  return `
    <div class="colorway-bar">
      <span class="colorway-label">${label}</span>
      ${list.map((c) => `
        <button
          class="colorway-dot ${prefix}-cw-btn ${c.id === active.id ? "active" : ""}"
          data-cw="${c.id}"
          title="${c.label}"
          style="background: ${c.swatch};"
        ></button>
      `).join("")}
    </div>
  `;
}

function renderCategoryHardwareSvg(category, fillHex) {
  const fill = fillHex || "#18181b";
  const stroke = fill.toLowerCase() === "#f8fafc" || fill.toLowerCase() === "#f4f4f5" || fill.toLowerCase() === "#facc15"
    ? "rgba(15, 23, 42, 0.45)"
    : "rgba(255, 255, 255, 0.35)";

  if (category === "headset") {
    return `
      <svg width="136" height="110" viewBox="0 0 136 110" fill="none">
        <path d="M28 60 C28 22, 108 22, 108 60" stroke="${fill}" stroke-width="10" stroke-linecap="round"/>
        <path d="M28 60 C28 22, 108 22, 108 60" stroke="${stroke}" stroke-width="2" stroke-linecap="round"/>
        <rect x="18" y="54" width="22" height="36" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="2"/>
        <rect x="96" y="54" width="22" height="36" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="2"/>
        <path d="M32 88 Q42 98 62 96" stroke="${stroke}" stroke-width="3" stroke-linecap="round"/>
      </svg>
    `;
  }
  if (category === "mouse") {
    return `
      <svg width="110" height="120" viewBox="0 0 110 120" fill="none">
        <rect x="26" y="14" width="58" height="92" rx="29" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
        <line x1="55" y1="16" x2="55" y2="50" stroke="${stroke}" stroke-width="2"/>
        <rect x="51" y="28" width="8" height="16" rx="4" fill="${stroke}"/>
        <line x1="26" y1="50" x2="84" y2="50" stroke="${stroke}" stroke-width="1.5" stroke-opacity="0.5"/>
      </svg>
    `;
  }
  if (category === "gamepad") {
    return `
      <svg width="150" height="104" viewBox="0 0 150 104" fill="none">
        <rect x="18" y="22" width="114" height="60" rx="28" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
        <line x1="38" y1="52" x2="56" y2="52" stroke="${stroke}" stroke-width="4" stroke-linecap="round"/>
        <line x1="47" y1="43" x2="47" y2="61" stroke="${stroke}" stroke-width="4" stroke-linecap="round"/>
        <circle cx="102" cy="44" r="4.5" fill="${stroke}"/>
        <circle cx="112" cy="52" r="4.5" fill="${stroke}"/>
        <circle cx="102" cy="60" r="4.5" fill="${stroke}"/>
        <circle cx="92" cy="52" r="4.5" fill="${stroke}"/>
      </svg>
    `;
  }
  return `
    <svg width="150" height="96" viewBox="0 0 150 96" fill="none">
      <rect x="12" y="22" width="126" height="54" rx="10" fill="${fill}" stroke="${stroke}" stroke-width="2.5"/>
      <rect x="24" y="34" width="12" height="8" rx="2" fill="${stroke}"/>
      <rect x="40" y="34" width="12" height="8" rx="2" fill="${stroke}"/>
      <rect x="56" y="34" width="12" height="8" rx="2" fill="${stroke}"/>
      <rect x="72" y="34" width="12" height="8" rx="2" fill="${stroke}"/>
      <rect x="88" y="34" width="12" height="8" rx="2" fill="${stroke}"/>
      <rect x="104" y="34" width="22" height="8" rx="2" fill="${stroke}"/>
      <rect x="44" y="54" width="62" height="8" rx="3" fill="${stroke}"/>
    </svg>
  `;
}

function wireColorwayPicker(panel, dev, prefix, onColorChange) {
  const list = getColorwaysForDevice(dev);
  panel.querySelectorAll(`.${prefix}-cw-btn`).forEach((btn) => {
    btn.onclick = async () => {
      const cwId = btn.dataset.cw;
      const cwObj = list.find((c) => c.id === cwId) || list[0];
      window.deviceColorways[dev.id] = cwId;
      panel.querySelectorAll(`.${prefix}-cw-btn`).forEach((b) => b.classList.toggle("active", b.dataset.cw === cwId));
      await window.pywebview.api.set_device_colorway(dev.id, cwId);
      if (typeof onColorChange === "function") onColorChange(cwObj);
      showToast(`${dev.name}: ${cwObj.label}`);
    };
  });
}
