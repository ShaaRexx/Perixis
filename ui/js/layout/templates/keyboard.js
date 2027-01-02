registerLayoutControls("keyboard", [
  {id: "game_mode", priority: 10, preferredPosition: "left", requires: "game_mode"},
  {id: "media", priority: 20, preferredPosition: "right", requires: "media_keys"},
  {id: "keyboard_test", priority: 70, size: "Full"},
  {id: "info", priority: 90, size: "Full"}
]);
