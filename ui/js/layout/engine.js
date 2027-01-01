// Card bodies come from a panel renderer. Absence of a body always wins over
// a capability, so a new driver flag cannot expose a control without handlers.
function collectLayoutCards(category, state, parts) {
  const rules = layoutRegistry.get(category);
  if (!rules) throw new Error("Unknown layout category: " + category);
  const cards = new Map();
  const inline = [];
  for (const rule of rules.values()) {
    if (rule.requires && !supports(state, rule.requires)) continue;
    if (rule.requiresAny && !rule.requiresAny.some(key => supports(state, key))) continue;
    if (!Object.hasOwn(parts, rule.id)) continue;
    const part = parts[rule.id];
    const body = typeof part === "function" ? part() : part;
    if (typeof body !== "string" || !body.trim()) continue;
    const item = {...rule, body};
    if (rule.size === "XS") inline.push(item);
    else cards.set(rule.id, item);
  }

  const byPriority = (a, b) => a.priority - b.priority;
  for (const item of inline.sort(byPriority)) {
    const parent = cards.get(item.group);
    if (parent) parent.body += item.body;
    else cards.set(item.id, {...item, size: "S"});
  }
  return [...cards.values()].sort(byPriority);
}

// Keep the primary pair fixed. Only use a third column for an actual side
// feature. CSS collapses the same nodes on narrow windows, preserving focus.
function planDeviceLayout(cards) {
  const rows = [];
  const pending = [];
  function flush() {
    if (!pending.length) return;
    const primary = pending[0];
    const lower = pending.find(c => c.stackUnder === primary.id);
    const large = pending.filter(c => c !== primary && c !== lower && c.size === "L");
    const focus = large.find(c => c.preferredPosition === "center") || large[0];
    if (lower && focus) {
      const remaining = pending.filter(c => c !== focus && c !== primary && c !== lower);
      const side = remaining.find(c => c.preferredPosition === "right") ||
        remaining.find(c => c.preferredPosition === "auto");
      const group = [primary, focus, side, lower].filter(Boolean);
      rows.push({kind: "focus", cards: group});
      for (const card of group) pending.splice(pending.indexOf(card), 1);
    }
    while (pending.length) {
      // Three remaining compact cards can share one line on wide screens.
      const count = pending.length === 3 && pending.every(c => c.size !== "L") ? 3 : 2;
      const group = pending.splice(0, count);
      const [first, second] = group;
      if (second && ((first.preferredPosition === "right" && second.preferredPosition !== "right") ||
                     (first.preferredPosition === "auto" && second.preferredPosition === "left"))) {
        [group[0], group[1]] = [second, first];
      }
      rows.push({kind: group.length === 3 ? "trio" : "pair", cards: group});
    }
  }

  for (const card of cards) {
    if (card.deferred) continue;
    if (card.size === "Full") {
      flush();
      rows.push({kind: "full", cards: [card]});
    } else pending.push(card);
  }
  flush();
  // Lazy editors are mounted only at the end, even when a model adds late cards.
  for (const card of cards) {
    if (card.deferred) rows.push({kind: "full", cards: [card]});
  }
  return rows;
}

function renderDeviceLayout(category, state, parts) {
  const rows = planDeviceLayout(collectLayoutCards(category, state, parts));
  return rows.map(({kind, cards}) => {
    if (kind === "full" && cards[0].deferred) return cards[0].body;
    const roles = cards.length === 4 ? ["primary", "focus", "side", "lower"] : ["primary", "focus", "lower"];
    const content = cards.map(({id, size, body}, i) => {
      const role = kind === "focus" ? " layout-" + roles[i] : "";

      return `<div class="card${role}" data-control="${id}" data-size="${size}">${body}</div>`;
    }).join("");

    return `<div class="device-grid layout-${kind}-grid" data-category="${category}">${content}</div>`;
  }).join("");
}
