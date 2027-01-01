registerLayoutControls("headset", [
  {id: "audio", priority: 10, preferredPosition: "left", requiresAny: ["audio", "sidetone", "surround_71", "mic_led"]},
  {id: "sidetone", priority: 11, size: "XS", group: "audio", requires: "sidetone"},
  {id: "surround", priority: 12, size: "XS", group: "audio", requires: "surround_71"},
  {id: "mic_led", priority: 13, size: "XS", group: "audio", requires: "mic_led"},
  {id: "eq", priority: 20, size: "L", preferredPosition: "center", requires: "eq"},
  {id: "lighting", priority: 30, preferredPosition: "right", requires: "lighting"},
  {id: "rgb", priority: 30, size: "L", preferredPosition: "right", requires: "rgb"},
  {id: "battery", priority: 40, size: "S", stackUnder: "audio", requires: "battery"},
  {id: "sleep", priority: 41, size: "XS", group: "battery", requires: "inactive_min"},
  {id: "info", priority: 90, size: "S", stackUnder: "audio"}
]);
