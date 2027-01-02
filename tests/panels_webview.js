// Executed only by the UI-only WebView2 benchmark, never by the production app.
(async () => {
  const panel = document.getElementById("device-panel");
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const initial = [...loadedScripts.keys()];
  assert(initial.length === (window.panelCheckWarm ? 9 : 1) && panel.querySelector(".device-grid"), "Initial panel: " + initial);
  const audio = {matched_endpoint:true, mic_matched_endpoint:true, output_volume:45, mic_volume:75};
  const mouse = {hw:{max_dpi:30000},polling_rates:[125,500,1000], polling_hz:1000, dpi_slots:[{slot:0,dpi:800},{slot:1,dpi:1600}]};
  const fixtures = [
    ["logitech-g733","headset","audio battery eq rgb sidetone",{audio},"#rng-out-vol",".eq-slider","#rgb-color-1"],
    ["wraith-sense-pro","headset","audio",{audio,wired:true},".fh-cw-btn","#fh-open-win-sound"],
    ["ss-nova-7","headset","audio battery",{audio},".fh-cw-btn"],
    ["mchose-v9-pro","headset","audio battery",{audio},"#fh-out-vol"],
    ["sony-dualsense-ab0123456789","gamepad","lightbar",{},"#gp-lightbar-color"],
    ["logitech-gpx-superlight","mouse","pointer_speed",{},".fm-cw-btn"],
    ["scyrox-v8","mouse","pointer_speed",{},"#fm-spd"],
    ["other-headset","headset","audio battery eq lighting",{audio},"#fh-out-vol",".eq-slider","#fh-rgb-color"],
    ["no-rgb","headset","audio eq battery",{audio},"#fh-out-vol",".eq-slider","[data-battery-percent]"],
    ["minimal","headset","audio battery",{audio:{matched_endpoint:true}},"#fh-out-vol","[data-battery-percent]"],
    ["mic-only","headset","generic audio",{audio:{mic_matched_endpoint:true}},"#gen-mic-vol"],
    ["wired","headset","audio",{audio,wired:true},"#fh-out-vol","#fh-open-win-sound"],
    ["wraith-w1","mouse","battery dpi dpi_slot polling_rate lod debounce pointer_speed enhance_precision sleep",mouse,".fm-slot-sl",".w1-poll-btn","#rng-w1-speed"],
    ["hidpp-mouse","mouse","dpi polling_rate pointer_speed",
      {dpi_choices:[400,750,1600,3150],dpi:750,polling_rates:[1000,2000,8000],polling_hz:2000},"#fm-dpi",".fm-poll-btn"],
    ["other-mouse","mouse","dpi dpi_slot polling_rate pointer_speed enhance_precision",mouse,".fm-slot-sl",".fm-poll-btn","#fm-spd"],
    ["gamepower-kb","keyboard","game_mode media_keys",{},"#chk-kb-winlock",".kb-media-btn"],
    ["generic-kb","keyboard","generic game_mode media_keys",{},"#gen-winlock",".kb-media-btn"],
    ["media-only","keyboard","generic media_keys",{},".kb-media-btn"],
    ["sensor-only","mouse","motion_sync",{},"#fm-motion"],
    ["read-only","mouse","pointer_speed dpi_read",{dpi:750},"#fm-dpi-pill","#fm-spd"],
    ["triggers-only","gamepad","triggers",{},".gp-trig-btn"],
    ["xinput-live","gamepad","vibration battery input_test",{battery:{available:true,level:"low",percent:null}},"#gp-test-vib","#gp-start"],
    ["xbox","gamepad","vibration",{},"#gp-test-vib"],
    ["sony","gamepad","lightbar triggers player_leds",{},"#gp-lightbar-color",".gp-pled-btn",".gp-trig-btn"]
  ];
  let checks = 0;
  for (const [lang,theme] of [["tr","dark"],["en","light"]]) {
    applyLanguageToStaticDom(lang);
    applyThemeToDom(theme,"neutral");
    await openDiscoveryView();
    const preview = panel.querySelector("#diag-preview");
    const toggle = panel.querySelector("#btn-diag-preview");
    await toggle.onclick();
    assert(!preview.hidden && !preview.querySelector("img") && preview.textContent.includes("data-injected"), "Diagnostic preview");
    const scope = panel.querySelector("#diag-device"), issue = panel.querySelector("#diag-issue");
    scope.value = "0";
    scope.onchange();
    issue.value = "battery";
    issue.onchange();
    const partial = JSON.parse(preview.textContent);
    assert(partial.issue === "battery" && partial.device.vid === "0xAAAA" &&
           !/private|data-injected/.test(preview.textContent), "Single-device feedback");
    scope.value = "1";
    scope.onchange();
    assert(JSON.parse(preview.textContent).device.vid === 11, "Unrecognized USB feedback");
    await toggle.onclick();
    assert(preview.hidden && !preview.textContent, "Diagnostic cleanup");
    const catalog = panel.querySelector("#support-search");
    assert(catalog?.hidden, "Support catalog should open on demand");
    await panel.querySelector("#support-panel button").onclick();
    const results = () => catalog.querySelectorAll("details");
    assert(results().length === 12, "Support catalog pagination " + catalog.innerText.slice(0,150));
    catalog.querySelector("button").click();
    assert(results().length === 24, "Support catalog page two");
    const query = catalog.querySelector("input");
    query.value = "wraith w1 freestyle";
    query.oninput();
    assert(results().length === 1 && ["522C","622C"].every(id => results()[0].textContent.includes(id)), "Grouped W1");
    query.value = "0x046d:0x0ab5";
    query.oninput();
    assert(results().length === 1 && results()[0].innerText.includes("G733"), "USB support query");
    const [category,feature] = catalog.querySelectorAll("select");
    category.value = "mouse";
    category.onchange();
    assert(results().length === 0, "Category filter");
    query.value = "";
    feature.value = "dpi";
    feature.onchange();
    assert(results().length && !results()[0].textContent.includes("cap_"), "Support filter labels");
    results()[0].open = true;
    assert(panel.scrollWidth <= panel.clientWidth + 1, "Support overflow");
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
    await openProfilesView();
    assert(panel.querySelector("#chk-prefer-focus").disabled, "Focus preference requires automation");
    assert(panel.querySelector(".profile-conflict")?.textContent.includes("game.exe"), "Rule conflict");
    const badge = panel.querySelector(".profile-card .badge");
    window.onGameChange({detected_game:"game.exe",active_id:"match"});
    assert(badge.classList.contains("accent") && panel.querySelector("#profile-detection").textContent.includes("game.exe"),"Game switch");
    window.onGameChange({detected_game:null,active_id:"default"});
    assert(badge.isConnected && !badge.classList.contains("accent"),"Game restore");
    const plan = panel.querySelector(".profile-preview");
    assert(plan && !plan.open && !plan.querySelector(".preview-line"), "Preview on demand");
    plan.open = true;
    for (let n=0; n<40 && !plan.querySelector(".preview-line"); n++) await pause(25);
    assert(plan.querySelectorAll(".preview-line").length === 3 && !plan.querySelector("img"), "Profile preview");
    assert(plan.textContent.includes("1000 Hz") && plan.textContent.includes("0%") &&
           plan.textContent.includes(t("preview_skip")) && plan.textContent.includes(t("preview_pending")), "Preview statuses");
    assert(plan.scrollWidth <= plan.clientWidth + 1, "Preview overflow");
    plan.open = false;
    await pause(50);
    assert(!plan.querySelector(".preview-line"), "Profile preview cleanup");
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
      const stem = {"wraith-sense-pro":"wraith-sense","ss-nova-7":"arctis-nova", "mchose-v9-pro":"mchose-v9",
        "sony-dualsense-ab0123456789":"dualsense", "logitech-gpx-superlight":"gpx-superlight",
        "scyrox-v8":"scyrox-v8"}[id];
      if (stem) {
        const image = panel.querySelector("img[data-device-img]");
        const dots = [...panel.querySelectorAll("[data-cw]")];
        const multi = stem === "dualsense" ? !!productFiles["assets/dualsense-black-light.jpg"] :
          !["mchose-v9","scyrox-v8"].includes(stem);
        assert(dots.length === (multi ? (stem === "wraith-sense" ? getColorwaysForDevice(dev).length : 2) : 0), id + " swatches");
        if (multi) {
          const next = dots.find(b => !b.classList.contains("active"));
          await next.onclick();
          assert(next.getAttribute("aria-pressed") === "true", id + " color persistence");
        }
        await image.decode();
        const color = multi ? "-" + window.deviceColorways[id] : stem === "dualsense" ? "-white" : "";
        assert(image.src.includes(stem + color + "-" + theme + ".jpg?v="), image.src);
      }
      if (id === "no-rgb" || id === "minimal") assert(!has("[data-control=lighting]"),"Phantom lighting");
      if (id === "minimal") assert(!has(".eq-slider, #fh-mic-vol"),"Unexpected headset controls");
      if (id === "other-headset" || id === "logitech-g733") {
        const store = panel.querySelector(".eq-store"), recall = panel.querySelector(".eq-recall");
        const select = panel.querySelector(".eq-memory select"), band = panel.querySelector("#eq-band-0");
        assert(recall.disabled, "Empty EQ slot");
        band.value = "5";
        band.oninput();
        await store.onclick();
        assert(!recall.disabled && select.value === "A", "EQ saved");
        select.value = "B"; select.onchange();
        assert(recall.disabled, "Independent EQ slots");
        select.value = "A"; select.onchange();
        band.value = "0"; band.oninput();
        await recall.onclick();
        assert(band.value === "5" && (state.eq.gains || state.eq)[0] === 5, "EQ recall");
        if (id === "logitech-g733") {
          await panel.querySelector(".eq-preset-btn").onclick();
          assert(state.eq.gains.every(x => x === 0), "G733 flat preset");
        }
      }
      if (id === "mic-only") assert(!has("#gen-out-vol"),"Unmatched speaker");
      if (id === "media-only") assert(!has("#gen-winlock, [data-control=info]"),"Unexpected keyboard card");
      if (category === "keyboard") {
        const test = panel.querySelector("#kb-test");
        test.click();
        const key = (type,code) => test.dispatchEvent(new KeyboardEvent(type,{code,cancelable:true}));
        key("keydown","ShiftLeft");
        key("keydown","KeyA");
        key("keydown","KeyA");
        assert(test.textContent === "ShiftLeft + KeyA" && panel.querySelector("#kb-count").textContent === "2", "Held keys");
        key("keyup","KeyA");
        assert(panel.querySelector("#kb-peak").textContent === "2", "Peak simultaneous keys");
        assert(test.textContent === "ShiftLeft", "Key release");
        window.dispatchEvent(new Event("blur"));
        key("keydown","KeyS");
        assert(!activeRecorderCleanup && test.textContent === t("pad_start") && !test.onkeydown, "Keyboard focus cleanup");
      }
      if (id === "hidpp-mouse") {
        const dpi = panel.querySelector("#fm-dpi");
        assert(dpi.value === "1" && dpi.max === "3", "DPI choices");
        dpi.value = 3;
        dpi.dispatchEvent(new Event("input"));
        assert(panel.querySelector("#fm-dpi-lbl").textContent === "3150 DPI", "DPI mapping");
        await dpi.onchange({target:dpi});
        assert(state.dpi === 3150, "DPI write");
        assert(has('[data-hz="8000"]') && !has('[data-hz="4000"]'), "Rate mask");
      }
      if (id === "sensor-only") assert(!has(".fm-slot-sl,.fm-poll-btn"),"Sensor required unrelated controls");
      if (id === "read-only") assert(!has("#fm-epp, #fm-dpi, .fm-poll-btn"),"Unsupported mouse controls");
      if (id === "triggers-only") assert(!has("#gp-lightbar-color, .gp-pled-btn"),"Unexpected Sony controls");
      if (id !== "xinput-live") assert(!has("#gp-start"), "Unexpected input test");
      if (id === "xinput-live") {
        assert(panel.querySelector("[data-battery-label]").textContent === t("battery_low"), "Battery level");
        const start = panel.querySelector("#gp-start");
        start.click();
        for (let i=0; i<40 && !has("[data-bit='4096'].active"); i++) await pause(25);
        assert(has("[data-bit='4096'].active") && has("[data-bit='2'].active"), "XInput buttons");
        assert(panel.querySelector(".gp-axes output").textContent.includes("-32768"), "XInput axes");
        assert(panel.querySelector(".gp-radius b").textContent === "100%", "Stick distance");
        assert(panel.querySelector(".gp-trigger progress").value === 255, "XInput trigger");
        const rest = panel.querySelector("#gp-rest");
        rest.click();
        assert(rest.disabled && !rest.hidden, "Sampling started");
        window.dispatchEvent(new Event("blur"));
        await pause(80);
        assert(!has(".gp-keys .active") && !activeRecorderCleanup, "Input cleanup");
        assert(rest.hidden && !rest.offsetWidth && !panel.querySelector("#gp-result").textContent, "Incomplete sample cancelled");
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
        const dpi = panel.querySelector(".fm-slot-sl");
        panel.querySelector("#w1-bat-badge").onW1Stage(1);
        assert(panel.querySelector(".dpi-activate.active")?.dataset.slot === "1" &&
               panel.querySelector("[data-active-dpi]").textContent === panel.querySelector('.fm-slot-sl[data-slot="1"]').value,
               "Physical W1 stage change");
        assert(dpi.min === "50" && dpi.max === "30000" && dpi.step === "50", "W1 sensor limits");
        panel.scrollTop = panel.scrollHeight;
        for (let i=0;i<50 && !panel.querySelector("#w1-macro-studio .card");i++) await pause(40);
        const studio = panel.querySelector("#w1-macro-studio");
        assert(studio.querySelector(".card"),"Macro editor");
        studio.querySelector("#w1-macro-studio-key-inp").value = "ctrl+c";
        studio.querySelector("#w1-macro-studio-assign").click();
        assert(studio.querySelector("#w1-macro-studio-steps-view").textContent === "CTRL+C", "Single shortcut");
        assert(studio.querySelector(".mc-binding").textContent === t("macro_scope"), "Shortcut scope");
        studio.querySelector("#w1-macro-studio-add-delay").click();
        studio.querySelector("summary").click();
        await pause(60);
        const delay = studio.querySelector(".mc-step input");
        delay.value = "125";
        delay.dispatchEvent(new Event("change"));
        studio.querySelector(".mc-step:last-child button").click();
        assert(studio.querySelector(".mc-step:first-child input").value === "125", "Reorder delay");
        studio.querySelector(".mc-step button:last-child").click();
        assert(studio.querySelector("#w1-macro-studio-steps-view").textContent === "CTRL+C", "Remove delay");
        studio.querySelector(".mc-edit-btn").click();
        assert(studio.querySelector("#w1-macro-studio-repeat").value === "6", "Macro repeat");
        studio.querySelector(".mc-cancel").click();
        studio.querySelector(".mc-edit-btn").click();
        studio.querySelector("#w1-macro-studio-name").value = "Changed";
        await studio.querySelector("#w1-macro-studio-save").onclick();
        assert(!studio.querySelector(".mc-cancel") && studio.textContent.includes("Changed"), "Macro update");
      }
      checks++;
    }
  }
  const loaded = [...document.head.querySelectorAll("script[src]")].map(s=>s.src);
  assert(new Set(loaded).size === loaded.length,"Duplicate script");
  window.panelCheckWarm = true;
  return {checks, initial, width:window.innerWidth, modules:loadedScripts.size};
})().then(result => { window.panelCheck = result; }, error => { window.panelCheck = {error:String(error), stack:error.stack}; });
