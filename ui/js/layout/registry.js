// Only application code registers controls. USB metadata supplies capabilities,
// never module paths, markup, priorities or layout rules.
const layoutRegistry = new Map();

function registerLayoutControls(category, definitions) {
  if (!/^[a-z][a-z0-9_]*$/.test(category)) throw new Error("Invalid layout category");
  const entries = new Map(layoutRegistry.get(category));
  for (const definition of definitions) {
    const rule = {size: "M", preferredPosition: "auto", ...definition};
    if (typeof rule.id !== "string" || !/^[a-z][a-z0-9_]*$/.test(rule.id) || entries.has(rule.id) ||
        !Number.isFinite(rule.priority) || !["XS", "S", "M", "L", "Full"].includes(rule.size) ||
        !["left", "center", "right", "auto"].includes(rule.preferredPosition) ||
        (rule.requiresAny && !Array.isArray(rule.requiresAny)) ||
        (rule.stackUnder && rule.size !== "S") || (rule.deferred && rule.size !== "Full") ||
        (rule.size === "XS" && !rule.group)) {
      throw new Error("Invalid or duplicate layout control: " + category + "/" + rule.id);
    }
    entries.set(rule.id, Object.freeze(rule));
  }
  for (const rule of entries.values()) {
    if (rule.stackUnder && (!entries.has(rule.stackUnder) || rule.stackUnder === rule.id)) {
      throw new Error("Missing layout anchor: " + rule.stackUnder);
    }
    if (rule.size === "XS" && (!entries.has(rule.group) || entries.get(rule.group).size === "XS")) {
      throw new Error("Missing layout group: " + rule.group);
    }
  }
  layoutRegistry.set(category, entries);
}

registerLayoutControls("generic", [{id: "info", priority: 10}]);
