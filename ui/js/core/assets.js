const G733_COLORWAYS = [
  { id: "white", label: "Beyaz", swatch: "#f8fafc" },
  { id: "black", label: "Siyah", swatch: "#18181b" },
  { id: "blue", label: "Mavi", swatch: "#2563eb" },
  { id: "lilac", label: "Lila", swatch: "#c084fc" },
];

let currentG733Colorway = "white";
let productFiles = {};

function getDeviceAsset(deviceId, category) {
  const path = resolveProductImage(deviceId, category);
  const revision = productFiles[path];
  return revision ? path + "?v=" + encodeURIComponent(revision) : path;
}

function resolveProductImage(deviceId, category) {
  const t = currentTheme === "light" ? "light" : "dark";
  const id = String(deviceId || "").toLowerCase();
  const devObj = devices.find((d) => d.id === deviceId) || {};
  const nameLow = String(devObj.name || "").toLowerCase();

  if (id === "logitech-g733") {
    const color = G733_COLORWAYS.find(c => c.id === currentG733Colorway)?.id || "white";
    return `assets/g733-${color}-${t}.jpg`;
  }
  const model = devObj.id ? devObj : {id};
  const family = productFamily(model);
  if (family !== "wraith-w1-se" && (id === "wraith-w1" || id.startsWith("wraith-w1-"))) {
    return `assets/wraith-w1-${t}.jpg`;
  }
  if (id === "gamepower-kb") {
    return `assets/gamepower-kb-${t}.jpg`;
  }
  if (id === "asus-fusion-300") {
    return `assets/asus-fusion-300-${t}.jpg`;
  }
  // Multi-colorway studio 3D models (ATK Neptune N9, VXE R1/Mad R, Logitech G PRO X Superlight)
  if (typeof getColorwayAssetForDevice === "function") {
    const cwAsset = getColorwayAssetForDevice(model, t);
    if (cwAsset) return cwAsset;
  }
  // Dedicated single-colorway Wraith / Esports studio 3D renders
  if (id.startsWith("atk-f1") || id === "atk-8k-wireless" || nameLow.includes("atk f1")) {
    return `assets/atk-f1-${t}.jpg`;
  }
  if (id.startsWith("wlmouse-beastx") || nameLow.includes("beast x")) {
    return `assets/wlmouse-beastx-${t}.jpg`;
  }

  // A new model only needs <device-id>-dark.jpg / -light.jpg in the bundle.
  for (const stem of new Set([id, family])) {
    const photos = productPhotos(stem);
    const path = photos[t] || photos.dark || photos.light;
    if (path) return path;
  }
  const cat = category || devObj.category || "";
  if (cat === "headset") return `assets/studio-headset-${t}.jpg`;
  if (cat === "mouse") return `assets/studio-mouse-${t}.jpg`;
  if (cat === "keyboard") return `assets/studio-keyboard-${t}.jpg`;
  if (cat === "gamepad") return `assets/studio-gamepad-${t}.jpg`;
  return `assets/studio-headset-${t}.jpg`;
}

function refreshVisibleProductImages(deviceId = null) {
  if (!deviceId) renderSidebar();
  document.querySelectorAll("img[data-device-img]").forEach((img) => {
    if (deviceId && img.dataset.deviceImg !== deviceId) return;
    const src = getDeviceAsset(img.dataset.deviceImg, img.dataset.deviceCat || "");
    if (img.getAttribute("src") === src && img.style.display !== "none") return;
    if (img.nextElementSibling?.matches("span")) img.nextElementSibling.style.display = "none";
    img.src = src;
    img.style.display = "";
  });
}
