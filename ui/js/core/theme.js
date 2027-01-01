const ACCENT_OPTIONS = [
  { id: "neutral", label: "Varsayılan (Siyah / Beyaz)", dot: "linear-gradient(135deg, #111113 50%, #ffffff 50%)" },
  { id: "blue", label: "Mavi", dot: "#3b82f6" },
  { id: "purple", label: "Mor", dot: "#a855f7" },
  { id: "red", label: "Kırmızı", dot: "#ef4444" },
  { id: "green", label: "Yeşil", dot: "#22c55e" },
  { id: "orange", label: "Turuncu", dot: "#f97316" },
  { id: "teal", label: "Turkuaz", dot: "#14b8a6" },
];

let currentTheme = "dark";
let currentAccent = "neutral";
function applyThemeToDom(theme, accent) {
  currentTheme = theme === "light" ? "light" : "dark";
  currentAccent = ACCENT_OPTIONS.some((a) => a.id === accent) ? accent : "neutral";
  document.documentElement.setAttribute("data-theme", currentTheme);
  document.documentElement.setAttribute("data-accent", currentAccent);
  const moon = document.getElementById("icon-theme-moon");
  const sun = document.getElementById("icon-theme-sun");
  if (moon && sun) {
    moon.classList.toggle("hidden", currentTheme === "light");
    sun.classList.toggle("hidden", currentTheme === "dark");
  }
  refreshVisibleProductImages();
}

async function initThemeFromConfig() {
  try {
    const cfg = await window.pywebview.api.get_settings();
    const appCfg = cfg.app || {};
    const gCfg = cfg.g733 || {};
    productFiles = cfg.product_files || {};
    currentG733Colorway = gCfg.colorway || "white";
    window.deviceColorways = cfg.device_colorways || {};
    applyLanguageToStaticDom(appCfg.language || "tr");
    applyThemeToDom(appCfg.theme || "dark", appCfg.accent || "neutral");
  } catch (_) {
    applyLanguageToStaticDom("tr");
    applyThemeToDom("dark", "neutral");
  }
}
