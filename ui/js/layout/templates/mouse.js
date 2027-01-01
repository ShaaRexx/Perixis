registerLayoutControls("mouse", [
  {id: "dpi", priority: 10, preferredPosition: "left"},
  {id: "sensor", priority: 20, preferredPosition: "right"},
  {id: "motion_sync", priority: 21, size: "XS", group: "sensor", requires: "motion_sync"},
  {id: "ripple", priority: 22, size: "XS", group: "sensor", requires: "ripple"},
  {id: "angle_snap", priority: 23, size: "XS", group: "sensor", requires: "angle_snap"},
  {id: "debounce", priority: 24, size: "XS", group: "sensor", requires: "debounce"},
  {id: "sleep", priority: 60, size: "S", preferredPosition: "left", requires: "sleep"},
  {id: "windows", priority: 70, size: "S", preferredPosition: "right"},
  {id: "info", priority: 90, size: "S"},
  {id: "macros", priority: 100, size: "Full", deferred: true}
]);
