/* Perixis — Universal Device Colorways Registry & Hero Visual Helper */
window.deviceColorways = {};

const _CW_DEFAULT = { id: "black", label: "Siyah", labelEn: "Black", swatch: "#18181b", glow: "rgba(56, 189, 248, 0.22)", filter: "none" };

// Model aliases only affect artwork. Settings remain keyed by the full device ID.
function twoTone(id, label, labelEn, base, accent) {
  return {id, label, labelEn, swatch: `linear-gradient(135deg, ${base} 55%, ${accent} 55%)`};
}

const BODY_COLORS = [
  _CW_DEFAULT,
  { id: "white", label: "Beyaz", labelEn: "White", swatch: "#f4f4f5", glow: "rgba(226, 232, 240, 0.28)" },
  { id: "blue", label: "Mavi", labelEn: "Blue", swatch: "#3483cb" },
  { id: "red", label: "Kırmızı", labelEn: "Red", swatch: "#dc2626" },
  { id: "pink", label: "Pembe", labelEn: "Pink", swatch: "#f9a8d4" },
  { id: "yellow", label: "Sarı", labelEn: "Yellow", swatch: "#facc15" },
  { id: "lilac", label: "Lila", labelEn: "Lilac", swatch: "#c084fc" },
  { id: "mocha", label: "Moka", labelEn: "Mocha", swatch: "#977567" },
  { id: "silver", label: "Gümüş", labelEn: "Silver", swatch: "#c4c9ce" },
  { id: "smokey", label: "Füme", labelEn: "Smokey", swatch: "#535761" },
  { id: "ice", label: "Buz", labelEn: "Ice", swatch: "#c9edff" },
  { id: "gun-metal", label: "Metalik gri", labelEn: "Gun Metal", swatch: "#565f68" },
  twoTone("black-red", "Siyah / Kırmızı", "Black / Red", "#18181b", "#dc2626"),
  twoTone("black-neon-yellow", "Siyah / Neon sarı", "Black / Neon Yellow", "#18181b", "#dcff20"),
  twoTone("off-white-lilac", "Kırık beyaz / Lila", "Off-White / Lilac", "#faf6ea", "#b7a4ee"),
  twoTone("blue-raspberry", "Mavi / Ahududu", "Blue / Raspberry", "#3277cf", "#db2861"),
];

function productFamily(dev) {
  const id = String(dev?.id || "").toLowerCase();
  const name = String(dev?.name || "").toLowerCase();
  if (/^sony-dualsense(?:-[a-f0-9]{12})?$/.test(id)) return "dualsense";
  if (id === "ss-nova-7" || id === "ss-nova-7p") return "arctis-nova";
  if (id === "hx-cloud2-hp") return "hx-cloud2-w";
  if (id === "rz-blackshark-v2p-23") return "rz-blackshark-v2p";
  if (/^wraith-w1-se(?:-|$)/.test(id) || /\bwraith w1 se\b/.test(name)) return "wraith-w1-se";
  // Sense and Sense Pro share the IEM shell. Exact Pro assets still take priority.
  if (id === "wraith-sense-pro" || /\bwraith(?: esports)? sense\b/.test(name) ||
      (/^wraith(?: esports)?$/i.test(dev?.brand || "") && /^sense\b/.test(name))) return "wraith-sense";
  if (id === "mchose-v9-pro") return "mchose-v9";
  if (id.startsWith("logi-gpx-superlight") || id === "logitech-gpx-superlight" || name.includes("superlight")) return "gpx-superlight";
  if (id.startsWith("atk-n9") || name.includes("neptune") || /\batk n9\b/.test(name)) return "atk-n9";
  if (id.startsWith("vxe-r1") || id.startsWith("vxe-mad-r") || name.includes("vxe r1") || name.includes("mad r")) return "vxe-r1";
  if (id.startsWith("scyrox-v8") || name.includes("scyrox v8")) return "scyrox-v8";
  if (/\bwraith eva\b/.test(name)) return "wraith-eva";
  return id;
}

// Discover only shipped JPGs. A missing theme must never change the body color.
function productPhotos(stem) {
  const base = "assets/" + stem;
  const dark = base + "-dark.jpg", light = base + "-light.jpg";
  return {dark: productFiles[dark] ? dark : null, light: productFiles[light] ? light : null};
}

// The bridge replaces the manifest on settings load. Cache only for its lifetime.
let indexedFiles;
const bodyVariants = new Map();

function getColorwaysForDevice(dev) {
  const id = String(dev?.id || "").toLowerCase();
  if (!id || id === "logitech-g733" || typeof productFiles === "undefined") return [];
  const family = productFamily(dev);
  if (indexedFiles !== productFiles) {
    bodyVariants.clear();
    indexedFiles = productFiles;
  }
  for (const stem of new Set([id, family])) {
    if (!bodyVariants.has(stem)) bodyVariants.set(stem, discoverVariants(stem));
    const variants = bodyVariants.get(stem);
    if (variants.length) return variants;
    const exact = productPhotos(stem);
    if (exact.dark || exact.light) break;
  }
  return [];
}

function discoverVariants(stem) {
  const list = [];
  for (const color of BODY_COLORS) {
    const photos = productPhotos(stem + "-" + color.id);
    if (stem === "atk-n9" && color.id === "black") photos.dark ??= productPhotos(stem).dark;
    if (!photos.dark && !photos.light) continue;
    const variant = {...color, ...photos};
    if (stem === "dualsense" && color.id === "white") list.unshift(variant);
    else list.push(variant);
  }
  // Keep unfinished colors out of the picker while a full theme pair exists.
  const complete = list.filter(c => c.dark && c.light);
  return complete.length ? complete : list;
}

function getActiveColorwayObj(dev) {
  const list = getColorwaysForDevice(dev);
  if (!list.length) return _CW_DEFAULT;
  const saved = window.deviceColorways[dev.id];
  return list.find((c) => c.id === saved) || list[0];
}

function getColorwayLabel(cw) {
  return window.currentLang === "en" ? (cw.labelEn || cw.label) : cw.label;
}

function getColorwayAssetForDevice(dev, theme) {
  const list = getColorwaysForDevice(dev);
  if (!list.length) return null;
  const active = getActiveColorwayObj(dev);
  const t = theme === "light" ? "light" : "dark";
  return active[t] || active.dark || active.light || null;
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
          aria-pressed="${c.id === active.id}" aria-label="${getColorwayLabel(c)}"
          title="${getColorwayLabel(c)}"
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
  const buttons = [...panel.querySelectorAll(`.${prefix}-cw-btn`)];
  for (const btn of buttons) {
    btn.onclick = async () => {
      const selected = list.find(c => c.id === btn.dataset.cw);
      if (!selected || btn.disabled || btn.classList.contains("active")) return;
      buttons.forEach(b => b.disabled = true);
      try {
        const result = await window.pywebview.api.set_device_colorway(dev.id, selected.id);
        if (!result?.ok) throw new Error();
      } catch {
        showToast(t("colorway_save_error"));
        return;
      } finally {
        buttons.forEach(b => b.disabled = false);
      }
      window.deviceColorways[dev.id] = selected.id;
      buttons.forEach(b => {
        const active = b.dataset.cw === selected.id;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      refreshVisibleProductImages(dev.id);
      onColorChange?.(selected);
      showToast(`${dev.name}: ${getColorwayLabel(selected)}`);
    };
  }
}
