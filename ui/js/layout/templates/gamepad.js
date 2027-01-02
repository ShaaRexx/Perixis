registerLayoutControls("gamepad", [
  {id: "vibration", priority: 10, preferredPosition: "left", requires: "vibration"},
  {id: "input_test", priority: 15, preferredPosition: "right", requires: "input_test"},
  {id: "lighting", priority: 20, preferredPosition: "right"},
  {id: "player_leds", priority: 21, size: "XS", group: "lighting", requires: "player_leds"},
  {id: "triggers", priority: 40, preferredPosition: "right", requires: "triggers"},
  {id: "info", priority: 90, size: "S"}
]);
