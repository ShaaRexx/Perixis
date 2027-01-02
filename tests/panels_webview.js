// Executed only by the UI-only WebView2 benchmark, never by the production app.
(async () => {
  const panel = document.getElementById("device-panel");
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const initial = [...loadedScripts.keys()];
  assert(initial.length === (window.panelCheckWarm ? 9 : 1) && panel.querySelector(".device-grid"), "Initial panel: " + initial);
  const audio = {matched_endpoint:true, mic_matched_endpoint:true, output_volume:45, mic_volume:75};
  const mouse = {polling_rates:[125,500,1000], polling_hz:1000, dpi_slots:[{slot:0,dpi:800},{slot:1,dpi:1600}]};
  const fixtures = [
    ["logitech-g733","headset","audio battery eq rgb sidetone",{audio},"#rng-out-vol",".eq-slider","#rgb-color-1"],
    ["other-headset","headset","audio battery eq lighting",{audio},"#fh-out-vol",".eq-slider","#fh-rgb-color"],
    ["no-rgb","headset","audio eq battery",{audio},"#fh-out-vol",".eq-slider","[data-battery-percent]"],
    ["minimal","headset","audio battery",{audio:{matched_endpoint:true}},"#fh-out-vol","[data-battery-percent]"],
    ["mic-only","headset","generic audio",{audio:{mic_matched_endpoint:true}},"#gen-mic-vol"],
    ["wired","headset","audio",{audio,wired:true},"#fh-out-vol","#fh-open-win-sound"],
    ["wraith-w1","mouse","battery dpi dpi_slot polling_rate lod debounce pointer_speed enhance_precision sleep",mouse,".fm-slot-sl",".w1-poll-btn","#rng-w1-speed"],
    ["other-mouse","mouse","dpi dpi_slot polling_rate pointer_speed enhance_precision",mouse,".fm-slot-sl",".fm-poll-btn","#fm-spd"],
    ["gamepower-kb","keyboard","game_mode media_keys",{},"#chk-kb-winlock",".kb-media-btn"],
    ["generic-kb","keyboard","generic game_mode media_keys",{},"#gen-winlock",".kb-media-btn"],
    ["media-only","keyboard","generic media_keys",{},".kb-media-btn"],
    ["sensor-only","mouse","motion_sync",{},"#fm-motion"],
    ["read-only","mouse","pointer_speed",{},"#fm-spd"],
    ["triggers-only","gamepad","triggers",{},".gp-trig-btn"],
    ["xinput-live","gamepad","vibration battery input_test",{},"#gp-test-vib","#gp-start"],
    ["xbox","gamepad","vibration",{},"#gp-test-vib"],
    ["sony","gamepad","lightbar triggers player_leds",{},"#gp-lightbar-color",".gp-pled-btn",".gp-trig-btn"]
  ];
  let checks = 0;
  for (const [lang,theme] of [["tr","dark"],["en","light"]]) {
    applyLanguageToStaticDom(lang);
    applyThemeToDom(theme,"neutral");
    await openOverviewView();
    const sync = panel.querySelector("#lighting-sync");
    const cycle = sync.querySelector('[data-effect="cycle"]');
    const pad = sync.querySelector('[data-lamp="1"]');
    assert(cycle.hidden && sync.scrollWidth <= sync.clientWidth + 1, "Lighting layout");
    pad.click();
    assert(!cycle.hidden, "Hardware effect hidden");
    cycle.click();
    pad.click();
    assert(cycle.hidden && sync.querySelector('[data-effect="fixed"].active'), "Unsupported mode");
    sync.querySelector("#sync-sleep").click();
    await sync.querySelector(".btn-primary").onclick();
    assert(sync.querySelector("[role=status]").textContent.trim() === t("sync_done"), "Apply lighting");
    await openSettingsView();
    assert(panel.querySelectorAll(".history-bars span").length === 2, "Missing battery samples");
    assert(panel.querySelector("#backup-export") && panel.querySelector("#backup-import"), "Backup controls");
    assert(panel.scrollWidth <= panel.clientWidth + 1, "Settings overflow");
    assert(panel.querySelector(".history-device").innerText.includes("45"), "Battery duration");
    openProfileEditor({id:"test",name:"Profile",disabled_controls:["eq","rgb"],
                       app_volumes:{"Music.exe":20,"Chat.exe":80},output_volume:70});
    assert(panel.querySelectorAll(".ed-eq-slider:disabled").length === 10, "Disabled EQ");
    assert(panel.querySelector("#ed-bright").disabled, "Disabled RGB");
    panel.querySelector("[data-control-key=eq]").click();
    assert(!panel.querySelector(".ed-eq-slider").disabled, "Re-enabled EQ");
    assert(panel.querySelectorAll("[data-volume]").length === 3, "Volume controls");
    assert(panel.scrollWidth <= panel.clientWidth + 1, "Profile editor overflow");
    for (const [id,category,caps,extra,...selectors] of fixtures) {
      stopRecorders();
      const dev = {id,category,brand:"Test",name:id, vendor_id:1,product_id:2};
      const state = {id,family:category,capabilities:caps.split(" "),...extra};
      const render = await loadDevicePanel(dev,state);
      panel.scrollTop = 0;
      render(panel,dev,state);
      await pause(35);
      const nodes = selectors.map(selector => panel.querySelector(selector));
      nodes.forEach((node,i) => {
        const visible = node?.matches(".toggle input") ? node.nextElementSibling : node;
        assert(visible?.offsetWidth, id + " missing " + selectors[i]);
        if (i) assert(nodes[i-1].compareDocumentPosition(node) & 4, id + " order");
      });
      const has = selector => Boolean(panel.querySelector(selector));
      if (id === "no-rgb" || id === "minimal") assert(!has("[data-control=lighting]"),"Phantom lighting");
      if (id === "minimal") assert(!has(".eq-slider, #fh-mic-vol"),"Unexpected headset controls");
      if (id === "mic-only") assert(!has("#gen-out-vol"),"Unmatched speaker");
      if (id === "media-only") assert(!has("#gen-winlock, [data-control=info]"),"Unexpected keyboard card");
      if (id === "sensor-only") assert(!has(".fm-slot-sl,.fm-poll-btn"),"Sensor required unrelated controls");
      if (id === "read-only") assert(!has("#fm-epp, #fm-dpi, .fm-poll-btn"),"Unsupported mouse controls");
      if (id === "triggers-only") assert(!has("#gp-lightbar-color, .gp-pled-btn"),"Unexpected Sony controls");
      if (id !== "xinput-live") assert(!has("#gp-start"), "Unexpected input test");
      if (id === "xinput-live") {
        const start = panel.querySelector("#gp-start");
        start.click();
        for (let i=0; i<40 && !has("[data-bit='4096'].active"); i++) await pause(25);
        assert(has("[data-bit='4096'].active") && has("[data-bit='2'].active"), "XInput buttons");
        assert(panel.querySelector(".gp-axes output").textContent.includes("-32768"), "XInput axes");
        assert(panel.querySelector(".gp-trigger progress").value === 255, "XInput trigger");
        window.dispatchEvent(new Event("blur"));
        await pause(80);
        assert(!has(".gp-keys .active") && !activeRecorderCleanup, "Input cleanup");
        start.click();
        stopRecorders();
        await pause(80);
        assert(!has(".gp-keys .active") && start.textContent === t("pad_start"), "Late input");
      }
      if (id === "xbox") assert(!panel.querySelector("#gp-lightbar-color"),"Xbox lighting");
      if (id === "wired") assert(!panel.querySelector(".eq-slider"),"Unexpected equalizer");
      assert(panel.scrollWidth <= panel.clientWidth + 1,id + " horizontal overflow");
      for (const card of panel.querySelectorAll(".device-grid > .card")) {
        assert(card.scrollWidth <= card.clientWidth + 1,id + " card overflow: " + card.querySelector(".card-title")?.textContent);
      }
      if (id === "gamepower-kb") {
        assert(/Kapalı|Off/.test(panel.querySelector("#kb-hero-lock").textContent), "Game mode incorrectly enabled");
      }
      if (CSS.supports("max-height", "calc-size(max-content, size + 1px)")) {
        for (const grid of panel.querySelectorAll(".layout-pair-grid")) {
          const cards = [...grid.children];
          if (cards.length !== 2 || cards[0].offsetTop !== cards[1].offsetTop) continue;
          const actual = cards.map(c => c.offsetHeight);
          cards.forEach(c => c.style.alignSelf = "start");
          const natural = cards.map(c => c.offsetHeight);
          cards.forEach(c => c.style.removeProperty("align-self"));
          const delta = Math.abs(natural[0] - natural[1]);
          if (delta <= 63) assert(actual[0] === actual[1], id + " uneven cards");
          if (delta >= 66) assert(actual.every((h,i) => h === natural[i]), id + " excess whitespace");
        }
      }
      if (id === "logitech-g733") {
        const previousView = activeView;
        activeView = id;
        const controls = [...panel.querySelectorAll("[data-control]")];
        const slider = panel.querySelector("#rng-out-vol");
        slider.focus({preventScroll:true});
        patchBattery(id,{available:true,percent:49});
        patchBattery(id,{available:true,percent:48});
        assert(controls.every(c => c.isConnected) && document.activeElement === slider,"Battery rebuilt controls");
        assert(panel.querySelector("[data-battery-percent]").textContent.includes("48"),"Stale battery");
        activeView = previousView;
        const rect = selector => panel.querySelector(selector).getBoundingClientRect();
        const sound = rect('[data-control="audio"]'), battery = rect('[data-control="battery"]');
        const eq = rect(".card:has(.eq-grid)"), lights = rect('[data-control="rgb"]');
        const width = rect(".layout-focus-grid").width;
        if (width > 720) {
          assert(Math.abs(battery.top - sound.bottom - 16) < 2, "Battery must sit under audio");
          assert(Math.abs(battery.bottom - eq.bottom) < 2, `Unbalanced: ${width}, audio ${sound.height}, battery ${battery.height}, EQ ${eq.height}, delta ${battery.bottom-eq.bottom}`);
          assert(width >= 1190 ? lights.left > eq.right : lights.top > eq.bottom, "Lighting placement");
        }
        for (const card of panel.querySelectorAll(".layout-focus-grid > .card")) {
          const gap = card.getBoundingClientRect().bottom - card.lastElementChild.getBoundingClientRect().bottom;
          assert(gap < 32, "Unused space under " + card.className + ": " + gap);
        }
      }
      if (id === "wraith-w1") {
        panel.scrollTop = panel.scrollHeight;
        for (let i=0;i<50 && !panel.querySelector("#w1-macro-studio .card");i++) await pause(40);
        assert(panel.querySelector("#w1-macro-studio .card"),"Macro editor");
      }
      checks++;
    }
  }
  const loaded = [...document.head.querySelectorAll("script[src]")].map(s=>s.src);
  assert(new Set(loaded).size === loaded.length,"Duplicate script");
  window.panelCheckWarm = true;
  return {checks, initial, width:window.innerWidth, modules:loadedScripts.size};
})().then(result => { window.panelCheck = result; }, error => { window.panelCheck = {error:String(error), stack:error.stack}; });
