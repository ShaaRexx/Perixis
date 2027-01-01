// Run without a DOM. Use the same registration order as the packaged window.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ctx = vm.createContext({});
const html = fs.readFileSync("ui/index.html", "utf8");
for (const [, src] of html.matchAll(/<script src="(js\/(?:layout\/[^"]+|core\/devices)\.js)"/g)) {
  vm.runInContext(fs.readFileSync("ui/" + src, "utf8"), ctx, {filename:src});
}

const {registerLayoutControls, collectLayoutCards, planDeviceLayout, renderDeviceLayout} = ctx;
const plan = (category, capabilities, parts) =>
  planDeviceLayout(collectLayoutCards(category, {capabilities}, parts));
const ids = rows => Array.from(rows.flatMap(row => row.cards), card => card.id);

// Future features are simulated only in this test, with no device bridge.
registerLayoutControls("headset", [
  {id:"chatmix", size:"XS", priority:15, group:"audio", requires:"chatmix"},
  {id:"anc", size:"M", priority:35, preferredPosition:"right", requires:"anc"},
  {id:"editor", size:"Full", priority:80, requires:"editor"}
]);
const features = ["eq","rgb","battery","sidetone","chatmix","anc","editor"];
const parts = Object.fromEntries(["audio", ...features].map(id => [id,() => "[" + id + "]"]));
for (let mask=0; mask < 2 ** features.length; mask++) {
  const caps = features.filter((_,i) => mask & (1 << i));
  const rows = plan("headset", ["audio", ...caps], parts);
  const names = ids(rows);
  assert.equal(names[0], "audio");
  assert.equal(names.length, new Set(names).size);
  for (const key of features) {
    const inline = key === "chatmix" || key === "sidetone";
    assert.equal(inline ? rows[0].cards[0].body.includes("[" + key + "]") : names.includes(key),
      caps.includes(key), key + " mask=" + mask);
  }
  if (caps.includes("editor")) assert.equal(rows.at(-1).kind,"full");
  if (caps.includes("eq") && caps.includes("battery")) {
    assert.equal(rows[0].kind,"focus");
    assert.equal(rows[0].cards[1].id,"eq");
    assert.equal(rows[0].cards.at(-1).id,"battery");
    const side = caps.includes("rgb") ? "rgb" : caps.includes("anc") ? "anc" : null;
    if (side) assert.equal(rows[0].cards[2].id,side);
  }
}
assert.equal(renderDeviceLayout("headset",{capabilities:["rgb"]},{}),"");
assert.equal(renderDeviceLayout("headset",{capabilities:[]},{rgb:()=>assert.fail("unsupported renderer ran")}),"");
assert.throws(() => registerLayoutControls("mouse",[{id:"dpi",priority:1}]),/duplicate/);
assert.throws(() => registerLayoutControls("mouse",[{id:"x",size:"XS",group:"absent",priority:1}]),/group/);
registerLayoutControls("mouse", [{id:"late",priority:200,requires:"late"}]);
assert.deepEqual(ids(plan("mouse",["late"],{dpi:"a",sensor:"b",macros:"c",late:"d"})),
  ["dpi","sensor","late","macros"]);
registerLayoutControls("keyboard", [{id:"hall",size:"Full",priority:60,requires:"hall"}]);
const keyboard = plan("keyboard",["media_keys","hall"],{media:"media",game_mode:"gaming",hall:"hall",info:"info"});
assert.deepEqual(ids(keyboard),["media","hall","info"]);
assert.equal(keyboard[1].kind,"full");
assert.deepEqual(ids(plan("gamepad",["triggers"],{triggers:"trigger",vibration:"test"})),["triggers"]);
