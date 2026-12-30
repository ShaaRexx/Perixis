/* Perixis — Universal Device Colorways Registry & Hero Visual Helper */
window.deviceColorways = {};

const MODEL_COLORWAY_PRESETS = {
  "wraith-w1": [
    { id: "black", label: "Freestyle Siyah", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.24)", filter: "none" },
    { id: "white-gray", label: "Beyaz - Gri", swatch: "#f4f4f5", glow: "rgba(226, 232, 240, 0.34)", filter: "brightness(1.75) contrast(0.92)" },
    { id: "black-gray", label: "Siyah - Gri", swatch: "#52525b", glow: "rgba(148, 163, 184, 0.28)", filter: "brightness(1.22) contrast(0.96)" },
    { id: "blue-white", label: "Mavi - Beyaz", swatch: "#38bdf8", glow: "rgba(56, 189, 248, 0.42)", filter: "brightness(1.45) sepia(0.25) hue-rotate(175deg) saturate(1.8)" },
  ],
  "gamepower-kb": [
    { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(148, 163, 184, 0.22)", filter: "none" },
    { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)", filter: "brightness(1.75) contrast(0.9)" },
    { id: "gray", label: "Gri", swatch: "#52525b", glow: "rgba(148, 163, 184, 0.28)", filter: "brightness(1.25)" },
    { id: "purple", label: "Mor - Beyaz", swatch: "#a855f7", glow: "rgba(168, 85, 247, 0.36)", filter: "brightness(1.3) sepia(0.25) hue-rotate(245deg) saturate(1.7)" },
  ],
  "sony-dualsense": [
    { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.32)" },
    { id: "midnight-black", label: "Midnight Black", swatch: "#18181b", glow: "rgba(148, 163, 184, 0.22)" },
    { id: "cosmic-red", label: "Cosmic Red", swatch: "#dc2626", glow: "rgba(220, 38, 38, 0.36)" },
    { id: "galactic-purple", label: "Galactic Purple", swatch: "#7c3aed", glow: "rgba(124, 58, 237, 0.36)" },
    { id: "starlight-blue", label: "Starlight Blue", swatch: "#38bdf8", glow: "rgba(56, 189, 248, 0.36)" },
    { id: "cobalt-blue", label: "Cobalt Blue", swatch: "#2563eb", glow: "rgba(37, 99, 235, 0.36)" },
  ],
  "sony-ds4": [
    { id: "black", label: "Jet Black", swatch: "#18181b", glow: "rgba(148, 163, 184, 0.22)" },
    { id: "white", label: "Glacier White", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.32)" },
    { id: "red", label: "Magma Red", swatch: "#dc2626", glow: "rgba(220, 38, 38, 0.36)" },
    { id: "blue", label: "Wave Blue", swatch: "#2563eb", glow: "rgba(37, 99, 235, 0.36)" },
  ],
};

function getColorwaysForDevice(dev) {
  const id = (dev && dev.id ? dev.id : "").toLowerCase();
  const name = (dev && dev.name ? dev.name : "").toLowerCase();
  const brand = (dev && dev.brand ? dev.brand : "").toLowerCase();
  const cat = (dev && dev.category ? dev.category : "").toLowerCase();

  if (MODEL_COLORWAY_PRESETS[id]) return MODEL_COLORWAY_PRESETS[id];
  if (id.includes("dualsense")) return MODEL_COLORWAY_PRESETS["sony-dualsense"];
  if (id.includes("ds4")) return MODEL_COLORWAY_PRESETS["sony-ds4"];

  // Logitech G Superlight / G305 / G502 X
  if (brand.includes("logitech") && cat === "mouse") {
    return [
      { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.24)" },
      { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)" },
      { id: "magenta", label: "Magenta", swatch: "#ec4899", glow: "rgba(236, 72, 153, 0.38)" },
      { id: "red", label: "Kırmızı", swatch: "#ef4444", glow: "rgba(239, 68, 68, 0.36)" },
      { id: "lilac", label: "Lila", swatch: "#c084fc", glow: "rgba(192, 132, 252, 0.34)" },
    ];
  }

  // Wraith / Esports Mice (Scyrox, ATK, VXE, Lamzu, WLmouse, Ninjutso, Pulsar)
  if (cat === "mouse") {
    return [
      { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.24)" },
      { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)" },
      { id: "yellow", label: "Sarı", swatch: "#facc15", glow: "rgba(250, 204, 21, 0.34)" },
      { id: "red", label: "Kırmızı", swatch: "#ef4444", glow: "rgba(239, 68, 68, 0.36)" },
      { id: "orange", label: "Turuncu", swatch: "#f97316", glow: "rgba(249, 115, 22, 0.36)" },
      { id: "pink", label: "Pembe", swatch: "#f472b6", glow: "rgba(244, 114, 182, 0.36)" },
      { id: "teal", label: "Turkuaz", swatch: "#14b8a6", glow: "rgba(20, 184, 166, 0.36)" },
    ];
  }

  // Xbox & Other Gamepads (Flydigi, 8BitDo, GameSir)
  if (cat === "gamepad") {
    return [
      { id: "carbon-black", label: "Carbon Black", swatch: "#18181b", glow: "rgba(34, 197, 94, 0.28)" },
      { id: "robot-white", label: "Robot White", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)" },
      { id: "shock-blue", label: "Shock Blue", swatch: "#2563eb", glow: "rgba(37, 99, 235, 0.36)" },
      { id: "pulse-red", label: "Pulse Red", swatch: "#dc2626", glow: "rgba(220, 38, 38, 0.36)" },
      { id: "velocity-green", label: "Velocity Green", swatch: "#22c55e", glow: "rgba(34, 197, 94, 0.36)" },
      { id: "purple", label: "Mor", swatch: "#a855f7", glow: "rgba(168, 85, 247, 0.36)" },
    ];
  }

  // Headsets (SteelSeries, HyperX, Corsair, Razer)
  if (cat === "headset") {
    return [
      { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.24)" },
      { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)" },
      { id: "red", label: "Kırmızı - Siyah", swatch: "#ef4444", glow: "rgba(239, 68, 68, 0.34)" },
      { id: "pink", label: "Pembe (Quartz)", swatch: "#f472b6", glow: "rgba(244, 114, 182, 0.34)" },
      { id: "green", label: "Yeşil", swatch: "#22c55e", glow: "rgba(34, 197, 94, 0.34)" },
      { id: "blue", label: "Mavi", swatch: "#3b82f6", glow: "rgba(59, 130, 246, 0.34)" },
    ];
  }

  // Keyboards & Other
  return [
    { id: "black", label: "Siyah", swatch: "#18181b", glow: "rgba(148, 163, 184, 0.24)" },
    { id: "white", label: "Beyaz", swatch: "#f8fafc", glow: "rgba(226, 232, 240, 0.34)" },
    { id: "gray", label: "Gri", swatch: "#52525b", glow: "rgba(148, 163, 184, 0.28)" },
    { id: "purple", label: "Mor", swatch: "#a855f7", glow: "rgba(168, 85, 247, 0.34)" },
    { id: "blue", label: "Mavi", swatch: "#3b82f6", glow: "rgba(59, 130, 246, 0.34)" },
    { id: "red", label: "Kırmızı", swatch: "#ef4444", glow: "rgba(239, 68, 68, 0.34)" },
  ];
}

function getActiveColorwayObj(dev) {
  const list = getColorwaysForDevice(dev);
  const saved = window.deviceColorways[dev.id];
  return list.find((c) => c.id === saved) || list[0];
}

function renderColorwayPickerHtml(dev, prefix) {
  const list = getColorwaysForDevice(dev);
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
