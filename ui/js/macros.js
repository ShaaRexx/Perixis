/* Perixis — Mouse Macro Studio Module (with Live Key Recording) */
const MACRO_TRIGGER_LABELS = {
  mouse_x1: "Mouse 4 (Geri / Back)",
  mouse_x2: "Mouse 5 (İleri / Forward)",
  mouse_middle: "Orta Tuş / Middle",
};

const MACRO_TEMPLATES = {
  double_click: {
    name: "Hızlı Çift Tık",
    steps: [
      { type: "click", value: "left" },
      { type: "delay", value: 40 },
      { type: "click", value: "left" },
    ],
  },
  copy_paste: {
    name: "Kopyala (Ctrl+C)",
    steps: [{ type: "key", value: "CTRL+C" }],
  },
  paste: {
    name: "Yapıştır (Ctrl+V)",
    steps: [{ type: "key", value: "CTRL+V" }],
  },
  discord_mute: {
    name: "Discord Mute",
    steps: [{ type: "key", value: "CTRL+SHIFT+M" }],
  },
};

function formatMacroSteps(steps) {
  return (steps || [])
    .map((s) => {
      if (s.type === "delay") return `${s.value}ms`;
      if (s.type === "click") return s.value === "right" ? "Right Click" : s.value === "middle" ? "Middle Click" : "Left Click";
      return String(s.value || "").toUpperCase();
    })
    .join(" → ");
}

function _eventToKeyCombo(ev) {
  if (["Control", "Alt", "Shift", "Meta"].includes(ev.key)) return null;
  const parts = [];
  if (ev.ctrlKey) parts.push("CTRL");
  if (ev.altKey) parts.push("ALT");
  if (ev.shiftKey) parts.push("SHIFT");

  let keyName = ev.key.toUpperCase();
  if (ev.code && ev.code.startsWith("Digit")) keyName = ev.code.replace("Digit", "");
  else if (ev.code && ev.code.startsWith("Key")) keyName = ev.code.replace("Key", "");
  else if (ev.key === " ") keyName = "SPACE";
  else if (ev.key === "Enter") keyName = "ENTER";
  else if (ev.key === "Tab") keyName = "TAB";
  else if (ev.key === "Backspace") keyName = "BACKSPACE";
  else if (ev.key === "Delete") keyName = "DELETE";
  else if (ev.key.startsWith("Arrow")) keyName = ev.key.replace("Arrow", "").toUpperCase();

  parts.push(keyName);
  return parts.join("+");
}

let _activeMacroRecorderCleanup = null;

function stopMacroRecording() {
  _activeMacroRecorderCleanup?.();
  _activeMacroRecorderCleanup = null;
}

window.addEventListener("pagehide", stopMacroRecording);
window.addEventListener("blur", stopMacroRecording);
window.addEventListener("close", stopMacroRecording, true);
