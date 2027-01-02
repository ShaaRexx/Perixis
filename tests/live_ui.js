// Run the real scripts in index.html order with a minimal instrumented DOM.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
let textWrites = 0;
class Element {
  options = [];
  children = [];
  style = {};
  parts = new Map();
  classList = {toggle(){}, add(){}, remove(){}};
  set textContent(v) { this.value = v; textWrites++; }
  get textContent() { return this.value; }
  isConnected = true;
  querySelectorAll() { return []; }
  querySelector(key) {
    if (!this.parts.has(key)) this.parts.set(key, new Element());
    return this.parts.get(key);
  }
  insertBefore(node, before) {
    node.remove();
    node.parent = this;
    this.children.splice(before ? this.children.indexOf(before) : this.children.length, 0, node);
  }
  remove() {
    if (this.parent) this.parent.children = this.parent.children.filter(el => el !== this);
  }
  getAttribute(key) { return this[key]; }
  setAttribute(key, value) { this[key] = value; }
}
const root = new Element(), images = [], cards = [];
const get = id => root.querySelector(id);
let checks = 0, delay;
const api = {check_app_update: async () => {checks++; return {ok:true};}};
const ctx = vm.createContext({
  document: {getElementById:get, createElement:()=>new Element(),
    querySelectorAll:sel=>sel.startsWith("img") ? images : cards},
  window: {pywebview:{api}, addEventListener(){}},
  t:k=>k, setTimeout(fn,ms){delay=ms;}, clearTimeout(){}
});
const run = code => vm.runInContext(code, ctx);
for (const [,file] of fs.readFileSync("ui/index.html","utf8").matchAll(/<script src="([^"]+)"/g))
  if (file !== "js/i18n.js") run(fs.readFileSync("ui/"+file, "utf8"));

const resolve = (dev, state) => ctx.devicePanelEntry(dev, state).render();
(async () => {
  assert.equal(resolve({id:"wraith-w1"}, {capabilities:["generic"]}), ctx.renderGenericDevicePanel);
  assert.equal(resolve({category:"gamepad"}, {family:"gamepad"}), ctx.renderGamepadPanel);
  assert.equal(resolve({category:"mouse"}, {}), ctx.renderGenericDevicePanel);
  assert.equal(resolve({id:"gamepower-kb"}, {}), ctx.renderGamepowerPanel);

  // A failed script should be retryable. Concurrent requests share the retry.
  const scripts = [];
  get("module-mouse").content = {querySelector:()=>({getAttribute:()=>"js/categories/mouse.js"})};
  ctx.document.head = {appendChild:script=>scripts.push(script)};
  const failed = ctx.loadPanelScript("mouse");
  scripts[0].onerror();
  await assert.rejects(failed,/mouse/);
  const retry = ctx.loadPanelScript("mouse");
  assert.equal(ctx.loadPanelScript("mouse"), retry);
  scripts[1].onload();
  await retry;
  await ctx.loadPanelScript("mouse");
  assert.equal(scripts.length,2);

  // Render the actual model and family panels with a mock bridge.
  const calls = [];
  for (const method of ["g733_set_eq","g733_set_volume","g733_set_mute","g733_set_mic_volume","g733_set_mic_mute","generic_set_audio","family_headset_set","w1_set_dpi","w1_set_polling_rate","family_mouse_set"]) {
    api[method] = async (...args) => { calls.push([method,...args]); return {ok:true}; };
  }
  ctx.prepareMacroStudio = () => {};
  function render(id, category, state, controls) {
    const dev = {id,category,name:id,brand:"Test"};
    const panel = new Element();
    panel.querySelectorAll = selector => controls[selector] ? [controls[selector]] : [];
    resolve(dev,state)(panel,dev,state);
    return panel.innerHTML;
  }
  for (const id of ["logitech-g733","other-headset","generic-headset"]) {
    const generic = id === "generic-headset";
    const method = generic ? "generic_set_audio" : "family_headset_set";
    for (const channel of ["out","mic"]) {
      const row = new Element();
      row.dataset = {channel};
      const state = {family:"headset",capabilities:generic ? ["generic","audio"] : ["audio"],
        audio:{matched_endpoint:true,mic_matched_endpoint:true}};
      render(id,"headset",state,{"[data-channel]":row});
      const slider = row.querySelector("input");
      slider.value = "55";
      slider.oninput();
      await slider.onchange();
      await row.querySelector("button").onclick();
      const prefix = channel === "mic" ? "g733_set_mic_" : "g733_set_";
      assert.deepEqual(calls.splice(0), id === "logitech-g733" ?
        [[prefix+"volume",55],[prefix+"mute",true]] :
        [[method,id,channel+"_vol",55],[method,id,channel+"_mute",true]]);
    }
  }
  const minimalW1 = render("wraith-w1","mouse",{capabilities:["motion_sync"]},{});
  assert(minimalW1.includes("chk-w1-motion"));
  for (const id of ["w1-lod-btn","w1-poll-btn","w1-sleep-btn","rng-w1-speed","fm-slot-sl"]) {
    assert(!minimalW1.includes(id));
  }
  const minimalKb = render("gamepower-kb","keyboard",{capabilities:["game_mode"]},{});
  assert(!minimalKb.includes("kb-media-btn"));
  const limitedMouse = render("other-mouse","mouse",{family:"mouse",capabilities:["pointer_speed"]},{});
  assert(limitedMouse.includes("fm-spd") && !limitedMouse.includes("fm-epp"));
  const keyboard = render("gamepower-kb","keyboard",{capabilities:["game_mode","media_keys"]},{});
  assert(keyboard.includes('data-action="mute"'));
  assert(!ctx.renderKeyboardMedia().includes('data-action="mute"'));
  const ds4 = render("sony-ds4","gamepad",{family:"gamepad",capabilities:["lightbar"]},{});
  assert(ds4.includes("gp-lightbar-color") && !ds4.includes("gp-trig-btn"));
  const dualSense = render("sony-dualsense","gamepad",{family:"gamepad",capabilities:["lightbar","triggers"]},{});
  assert(dualSense.includes("gp-trig-btn"));
  const xbox = render("xbox","gamepad",{family:"gamepad",capabilities:[]},{});
  assert(!xbox.includes("gp-lightbar-color"));
  for (const id of ["logitech-g733","other-headset"]) {
    const band = {dataset:{idx:"2"},value:"4"};
    const html = render(id,"headset",{family:"headset",capabilities:["eq"]},{".eq-slider":band});
    assert.equal(html.match(/class="eq-slider"/g).length,10);
    band.oninput();
    await band.onchange();
    const call = calls.shift();
    assert.equal(call.pop()[2],4);
    assert.deepEqual(call,id === "logitech-g733" ? ["g733_set_eq"] : ["family_headset_set",id,"eq"]);
  }
  for (const id of ["wraith-w1","other-mouse"]) {
    const w1 = id === "wraith-w1";
    const slider = {dataset:{slot:"0"},value:"900"};
    const rate = Object.assign(new Element(),{dataset:{hz:"500"}});
    const html = render(id,"mouse",{family:"mouse",capabilities:["dpi","dpi_slot","polling_rate"],
      dpi_slots:[{slot:0,dpi:800}],max_dpi:16000,polling_rates:[500,1000],polling_hz:1000},
      {".fm-slot-sl":slider,[w1 ? ".w1-poll-btn" : ".fm-poll-btn"]:rate});
    assert(html.includes('max="16000"') && html.includes('min="50"'));
    assert(html.includes('data-hz="500"'));
    slider.oninput();
    await slider.onchange();
    await rate.onclick();
    assert.deepEqual(JSON.parse(JSON.stringify(calls.splice(0))),w1 ?
      [["w1_set_dpi",0,900],["w1_set_polling_rate",500]] :
      [["family_mouse_set",id,"dpi_slot",{slot:0,dpi:900}],["family_mouse_set",id,"polling",500]]);
  }

  run('devices=[{id:"eva",name:"EVA",category:"headset"},{id:"b",name:"B",category:"mouse"}]; renderSidebar()');
  const list = get("device-list");
  const [a,b] = list.children;
  const status = a.querySelector(".device-sub-row span");
  const card = new Element();
  card.dataset = {devId:"eva"};
  cards.push(card);
  run('activeView="__overview__"; renderSidebar()');
  ctx.window.onBatterySnapshot({eva:{available:true,percent:70}});
  assert.equal(status.textContent,"%70");
  assert.equal(card.querySelector(".badge").textContent,"%70");
  textWrites = 0;
  ctx.window.onBatterySnapshot({eva:{available:true,percent:70}});
  assert.equal(textWrites,0);
  ctx.window.onBatterySnapshot({eva:{available:true,percent:0,charging:true}});
  assert.equal(status.textContent,"%0 ⚡");
  assert.equal(textWrites,2);
  ctx.window.onBatterySnapshot({});
  assert.equal(status.textContent,"cat_headset");
  assert.equal(card.querySelector(".badge").textContent,"connected");
  run("devices.reverse(); renderSidebar()");
  assert.equal(list.children[1],a);
  assert.equal(list.children[0],b);
  for (const img of [a.querySelector("img"),card.querySelector("img"),new Element()]) {
    img.dataset = {deviceImg:"eva",deviceCat:"headset"};
    images.push(img);
  }
  ctx.refreshVisibleProductImages();
  assert(images.every(img=>img.src==="assets/studio-headset-dark.jpg"));
  run('productFiles={"assets/eva-dark.jpg":"2.5"};refreshVisibleProductImages()');
  assert(images.every(img=>img.src==="assets/eva-dark.jpg?v=2.5"));
  run('productFiles["assets/eva-dark.jpg"]="2.6"; refreshVisibleProductImages()');
  assert(images.every(img=>img.src.endsWith("?v=2.6")));
  const otherImg = new Element();
  otherImg.dataset = {deviceImg:"other",deviceCat:"mouse"};
  otherImg.src = "unchanged";
  images.push(otherImg);
  run('productFiles={"assets/eva-white-light.jpg":"3"}; refreshVisibleProductImages("eva")');
  assert.equal(images.pop().src,"unchanged");
  assert(images.every(img=>img.src==="assets/eva-white-light.jpg?v=3"));
  run("devices.shift(); renderSidebar()");
  assert.equal(list.children.length,1);
  assert.equal(list.children[0],a);
  run('activeView="eva"; renderSidebar()');
  ctx.window.onBatterySnapshot({eva:{available:true,percent:42}});
  assert.equal(get("device-panel").querySelector("[data-battery-label]").textContent,"%42");
  assert.equal(get("device-panel").querySelector(".battery-bar-fill").style.width,"42%");

  const unchanged = run("devices[0]");
  const peripheral = {id:"new-kb",name:"Keyboard",category:"keyboard"};
  await ctx.onConnectionsChanged({changed:[peripheral.id], devices:[unchanged, peripheral]});
  assert.equal(list.children[0], a);
  assert.equal(list.children.length, 2);
  assert.equal(run("activeView"), "eva");
  assert.equal(status.textContent, "%42");
  await ctx.onConnectionsChanged({changed:[peripheral.id], devices:[unchanged]});
  assert.equal(list.children.length, 1);
  assert.equal(list.children[0], a);

  let overviews = 0;
  api.get_overview_state = () => {overviews++; return {devices_summary:[]};};
  api.set_master_mic_mute = async muted => ({mic_muted:muted});
  api.headset_mic_status = () => ({});
  api.set_any_win_key_lock = async locked => ({ok:true,win_key_lock:locked});
  await ctx.openOverviewView();
  for (const [id,first,second] of [["qa-winlock","qa_winlock_on","qa_winlock_off"],
                                   ["qa-mic-mute","qa_mic_muted","qa_mic_open"]]) {
    const btn = get(id);
    await btn.onclick();
    assert.equal(btn.querySelector(".quick-action-sub").textContent, first);
    await btn.onclick();
    assert.equal(btn.querySelector(".quick-action-sub").textContent, second);
  }
  assert.equal(overviews,1);

  await Promise.all([ctx.checkRelease(),ctx.checkRelease(true)]);
  assert.equal(checks,1);
  assert.equal(delay,6*3600000);
  await ctx.checkRelease();
  assert.equal(checks,1);
  await ctx.checkRelease(true);
  assert.equal(checks,2);
  api.check_app_update = async () => {throw Error("offline");};
  await ctx.checkRelease(true);
  assert.equal(delay,15*60000);
})().catch(err=>{console.error(err);process.exitCode=1;});
