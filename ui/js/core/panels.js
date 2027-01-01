// Panel scripts live in inert templates in index.html. Only trusted, local entries
// below may select a template. Never build a script URL from USB metadata.
const modelPanels = new Map([
  ["logitech-g733", {module: "g733", render: () => (panel, dev, state) => renderG733Panel(panel, state, dev)}],
  ["wraith-w1", {module: "w1", render: () => renderWraithW1Panel}],
  ["gamepower-kb", {module: "gamepower", render: () => renderGamepowerPanel}],
]);
const categoryPanels = new Map([
  ["headset", {module: "headset", render: () => renderFamilyHeadsetPanel}],
  ["mouse", {module: "mouse", render: () => renderFamilyMousePanel}],
  ["gamepad", {module: "gamepad", render: () => renderGamepadPanel}],
]);
const genericPanel = {module: "generic", render: () => renderGenericDevicePanel};

function devicePanelEntry(dev, state) {
  if (supports(state, "generic")) return genericPanel;
  if (modelPanels.has(dev.id)) return modelPanels.get(dev.id);
  const category = state.family === "gamepad" ? "gamepad" : dev.category;
  return (state.family && categoryPanels.get(category)) || genericPanel;
}

const loadedScripts = new Map();
function loadPanelScript(name) {
  if (!loadedScripts.has(name)) {
    const request = new Promise((resolve, reject) => {
      const source = document.getElementById("module-" + name).content.querySelector("script");
      const script = document.createElement("script");
      script.src = source.getAttribute("src");
      script.onload = () => resolve();
      script.onerror = () => {
        script.remove();
        reject(new Error(name));
      };
      document.head.appendChild(script);
    });
    loadedScripts.set(name, request.catch(error => {
      loadedScripts.delete(name);
      throw error;
    }));
  }
  return loadedScripts.get(name);
}

function needsSonyControls(state) {
  return ["lightbar", "player_leds", "triggers"].some(key => supports(state, key));
}

async function loadDevicePanel(dev, state) {
  const entry = devicePanelEntry(dev, state);
  const modules = [entry.module];
  if (entry.module === "gamepad" && needsSonyControls(state)) modules.push("sony");
  await Promise.all(modules.map(loadPanelScript));
  return entry.render();
}

// Defer both the macro editor and its bridge request until near the viewport.
let macroObserver;
function prepareMacroStudio(containerId) {
  const root = document.getElementById(containerId);
  if (!root) return;
  macroObserver?.disconnect();
  async function mount() {
    if (!root.isConnected) return;
    try {
      await loadPanelScript("macro-studio");
      if (root.isConnected) await mountMouseMacroStudio(containerId);
    } catch (error) {
      console.error(error);
      if (root.isConnected) root.textContent = t("panel_load_failed");
    }
  }
  if (typeof IntersectionObserver === "undefined") return mount();
  macroObserver = new IntersectionObserver((entries, observer) => {
    if (!entries.some(entry => entry.isIntersecting)) return;
    observer.disconnect();
    mount();
  }, {rootMargin: "120px"});
  macroObserver.observe(root);
}
