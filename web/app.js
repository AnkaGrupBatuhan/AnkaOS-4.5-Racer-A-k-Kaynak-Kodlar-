(() => {
  const APPS = [
    { key: "racer3d", title: "AnkaRacer 3D", icon: "🏎️", w: 780, h: 520 },
    { key: "browser", title: "AnkaBrowser", icon: "🌐", w: 940, h: 610 },
    { key: "code", title: "AnkaCode Studio", icon: "💻", w: 900, h: 580 },
    { key: "terminal", title: "AnkaTerm CLI", icon: "⌨️", w: 720, h: 460 },
    { key: "taskmanager", title: "Görev Yöneticisi", icon: "📊", w: 660, h: 460 },
    { key: "explorer", title: "Dosya Gezgini", icon: "📁", w: 760, h: 500 },
    { key: "notepad", title: "RacerPad", icon: "📝", w: 640, h: 460 },
    { key: "calculator", title: "TurboCalc", icon: "🧮", w: 360, h: 480 },
    { key: "media", title: "Medya Galerisi", icon: "🖼️", w: 740, h: 500 },
    { key: "audio", title: "AnkaAudio Synth", icon: "🎵", w: 560, h: 420 },
    { key: "paint", title: "RacerSketch", icon: "🎨", w: 740, h: 520 },
    { key: "settings", title: "Ayarlar", icon: "⚙️", w: 620, h: 460 },
  ];

  const WALLPAPERS = [
    { file: "wallpaper_racer_carbon.jpg", label: "Karbon Yarış" },
    { file: "wallpaper_night_highway.jpg", label: "Gece Otoyolu" },
    { file: "wallpaper_pit_garage.jpg", label: "Pit Garajı" },
    { file: "app_racer_cover.jpg", label: "AnkaRacer Kapak" },
  ];

  const state = {
    windows: [],
    nextId: 1,
    topZ: 20,
    turbo: false,
    wallpaper: "wallpaper_racer_carbon.jpg",
    accent: "#ef4444",
    telemetry: { cpu: 12, ramPct: 38, ramUsedMb: 4096, ramTotalMb: 16384 },
  };

  const $ = (sel, root = document) => root.querySelector(sel);

  async function apiGet(url) {
    const r = await fetch(url);
    return r.json();
  }

  async function apiPost(url, data) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data || {}),
    });
    return r.json();
  }

  function setWallpaper(file) {
    state.wallpaper = file;
    $("#wallpaper").style.backgroundImage = `url('/assets/${file}')`;
  }

  function setAccent(hex) {
    state.accent = hex;
    document.documentElement.style.setProperty("--accent", hex);
  }

  async function toggleTurbo(force) {
    const res = await apiPost("/api/turbo", force === undefined ? {} : { enabled: force });
    state.turbo = !!res.turbo;
    renderTelemetry();
  }

  function renderShortcutsAndStart() {
    const grid = $("#shortcut-grid");
    const smGrid = $("#start-apps");
    grid.innerHTML = "";
    smGrid.innerHTML = "";

    APPS.forEach((app) => {
      const sc = document.createElement("div");
      sc.className = "shortcut";
      sc.innerHTML = `<div class="shortcut-icon">${app.icon}</div><div class="shortcut-label">${app.title}</div>`;
      sc.addEventListener("dblclick", () => openApp(app.key));
      sc.addEventListener("click", (e) => { if (e.detail === 1) focusOrSelect(sc); });
      // Also allow single-click with quick open on touch/trackpad convenience if desired, or keep dblclick + Start Menu single-click
      grid.appendChild(sc);

      const sm = document.createElement("div");
      sm.className = "sm-app";
      sm.dataset.title = app.title.toLowerCase();
      sm.innerHTML = `<span>${app.icon}</span><strong>${app.title}</strong>`;
      sm.addEventListener("click", () => {
        $("#start-menu").classList.add("hidden");
        openApp(app.key);
      });
      smGrid.appendChild(sm);
    });
  }

  function focusOrSelect(el) {
    document.querySelectorAll(".shortcut").forEach((s) => (s.style.background = ""));
    el.style.background = "rgba(255,255,255,0.12)";
  }

  function focusWindow(id) {
    state.topZ += 1;
    state.windows.forEach((w) => {
      const isTarget = w.id === id;
      w.el.classList.toggle("focused", isTarget);
      if (isTarget) {
        w.minimized = false;
        w.el.classList.remove("minimized");
        w.el.style.zIndex = state.topZ;
      }
    });
    renderTaskbarWindows();
  }

  function closeWindow(id) {
    const idx = state.windows.findIndex((w) => w.id === id);
    if (idx === -1) return;
    const win = state.windows[idx];
    if (win.onClose) win.onClose();
    win.el.remove();
    state.windows.splice(idx, 1);
    renderTaskbarWindows();
    renderTelemetry();
  }

  function renderTaskbarWindows() {
    const host = $("#tb-windows");
    host.innerHTML = "";
    state.windows.forEach((w) => {
      const btn = document.createElement("button");
      btn.className = "tb-win-btn" + (w.el.classList.contains("focused") && !w.minimized ? " active" : "");
      btn.textContent = `${w.icon} ${w.title}`;
      btn.addEventListener("click", () => {
        if (w.minimized || !w.el.classList.contains("focused")) {
          focusWindow(w.id);
        } else {
          w.minimized = true;
          w.el.classList.add("minimized");
          w.el.classList.remove("focused");
          renderTaskbarWindows();
        }
      });
      host.appendChild(btn);
    });
  }

  function openApp(key, opts = {}) {
    const meta = APPS.find((a) => a.key === key);
    if (!meta) return;

    const id = state.nextId++;
    const el = document.createElement("div");
    el.className = "anka-win";
    const offset = ((state.windows.length % 6) * 26);
    const w = Math.min(meta.w, window.innerWidth - 40);
    const h = Math.min(meta.h, window.innerHeight - 90);
    el.style.width = `${w}px`;
    el.style.height = `${h}px`;
    el.style.left = `${Math.max(20, Math.min(window.innerWidth - w - 20, 120 + offset))}px`;
    el.style.top = `${Math.max(16, Math.min(window.innerHeight - h - 70, 48 + offset))}px`;

    el.innerHTML = `
      <div class="win-titlebar">
        <div class="win-title"><span>${meta.icon}</span><span>${meta.title}</span></div>
        <div class="win-controls">
          <button class="win-btn min" title="Küçült">—</button>
          <button class="win-btn max" title="Tam Ekran">□</button>
          <button class="win-btn close" title="Kapat">✕</button>
        </div>
      </div>
      <div class="win-body"></div>
      <div class="win-resize"></div>
    `;

    const winObj = { id, key, title: meta.title, icon: meta.icon, el, minimized: false, onClose: null };
    state.windows.push(winObj);
    $("#windows-layer").appendChild(el);

    el.addEventListener("mousedown", () => focusWindow(id));
    $(".min", el).addEventListener("click", (e) => {
      e.stopPropagation();
      winObj.minimized = true;
      el.classList.add("minimized");
      el.classList.remove("focused");
      renderTaskbarWindows();
    });
    $(".max", el).addEventListener("click", (e) => {
      e.stopPropagation();
      el.classList.toggle("maximized");
    });
    $(".close", el).addEventListener("click", (e) => {
      e.stopPropagation();
      closeWindow(id);
    });

    makeDraggable(el, $(".win-titlebar", el));
    makeResizable(el, $(".win-resize", el));

    const body = $(".win-body", el);
    buildAppContent(key, body, winObj, opts);
    focusWindow(id);
    renderTelemetry();
  }

  function makeDraggable(winEl, handle) {
    let dragging = false, sx = 0, sy = 0, ox = 0, oy = 0;
    handle.addEventListener("mousedown", (e) => {
      if (e.target.closest("button") || winEl.classList.contains("maximized")) return;
      dragging = true;
      sx = e.clientX; sy = e.clientY;
      ox = winEl.offsetLeft; oy = winEl.offsetTop;
      handle.style.cursor = "grabbing";
    });
    window.addEventListener("mousemove", (e) => {
      if (!dragging) return;
      winEl.style.left = `${Math.max(0, ox + (e.clientX - sx))}px`;
      winEl.style.top = `${Math.max(0, oy + (e.clientY - sy))}px`;
    });
    window.addEventListener("mouseup", () => {
      if (dragging) { dragging = false; handle.style.cursor = "grab"; }
    });
  }

  function makeResizable(winEl, handle) {
    let resizing = false, sx = 0, sy = 0, ow = 0, oh = 0;
    handle.addEventListener("mousedown", (e) => {
      if (winEl.classList.contains("maximized")) return;
      e.stopPropagation();
      resizing = true;
      sx = e.clientX; sy = e.clientY;
      ow = winEl.offsetWidth; oh = winEl.offsetHeight;
    });
    window.addEventListener("mousemove", (e) => {
      if (!resizing) return;
      winEl.style.width = `${Math.max(340, ow + (e.clientX - sx))}px`;
      winEl.style.height = `${Math.max(240, oh + (e.clientY - sy))}px`;
    });
    window.addEventListener("mouseup", () => { resizing = false; });
  }

  // ---------------- APP BUILDERS ----------------
  function buildAppContent(key, body, winObj, opts) {
    if (key === "browser") return buildBrowserApp(body, opts.url || "");
    if (key === "terminal") return buildTerminalApp(body);
    if (key === "explorer") return buildExplorerApp(body);
    if (key === "notepad") return buildNotepadApp(body, opts.path || "C:/Users/Racer/Documents/hosgeldiniz.txt");
    if (key === "code") return buildCodeApp(body, opts.path || "C:/Users/Racer/Documents/telemetry_notes.md");
    if (key === "calculator") return buildCalculatorApp(body);
    if (key === "taskmanager") return buildTaskManagerApp(body, winObj);
    if (key === "media") return buildMediaApp(body);
    if (key === "settings") return buildSettingsApp(body);
    if (key === "paint") return buildPaintApp(body);
    if (key === "audio") return buildAudioApp(body, winObj);
    if (key === "racer3d") return buildRacer3DApp(body, winObj);
  }

  // 1. AnkaBrowser: Electron uses Chromium webview; browser fallback uses the Python proxy.
  function buildBrowserApp(body, initial) {
    const isElectron = !!window.ankaElectron?.isElectron || new URLSearchParams(window.location.search).get("electron") === "1";
    let currentTargetUrl = "";
    const homeUrl = isElectron ? "https://www.google.com/" : window.location.origin + "/home";
    body.innerHTML = '<div class="app-toolbar">' +
      '<button class="app-btn" data-act="back" title="Geri">◀</button>' +
      '<button class="app-btn" data-act="fwd" title="İleri">▶</button>' +
      '<button class="app-btn" data-act="ref" title="Yenile">↻</button>' +
      '<button class="app-btn primary" data-act="home">Ana Sayfa</button>' +
      '<input class="app-input" type="text" placeholder="URL veya arama kelimesi yazın (örn: wikipedia, python.org)..." />' +
      '<button class="app-btn primary" data-act="go">Git</button>' +
      '<button class="app-btn" data-act="ext" title="Gerçek Tarayıcı Sekmesinde Aç">Dış Sekme ↗</button>' +
      '</div><div class="bm-bar">' +
      '<button class="bm-chip" data-url="">AnkaWeb Arama</button>' +
      '<button class="bm-chip" data-url="https://en.wikipedia.org/wiki/Formula_One">Wikipedia F1</button>' +
      '<button class="bm-chip" data-url="https://news.ycombinator.com">Hacker News</button>' +
      '<button class="bm-chip" data-url="https://www.python.org">Python.org</button>' +
      '<button class="bm-chip" data-url="https://example.com">Example.com</button>' +
      '<span style="margin-left:auto;font-size:11px;color:#4ade80" class="br-status">' +
      (isElectron ? "Chromium hazır" : "Python Proxy Aktif") +
      '</span></div>' +
      (isElectron
        ? '<webview class="browser-frame" allowpopups src="' + homeUrl + '"></webview>'
        : '<iframe class="browser-frame" sandbox="allow-forms allow-scripts allow-same-origin allow-popups"></iframe>');
    const input = $(".app-input", body);
    const frame = $(".browser-frame", body);
    const status = $(".br-status", body);
    let webviewReady = false;
    let pendingTargetUrl = "";

    const navigate = (raw) => {
      const q = (raw || "").trim();
      let target;
      let displayValue;
      if (!q) {
        target = homeUrl;
        displayValue = "";
        status.textContent = "Ana Sayfa";
      } else {
        const looksLikeUrl = /^https?:\/\//i.test(q) || (!q.includes(" ") && q.includes(".") && q.length > 3);
        if (looksLikeUrl) {
          target = /^https?:\/\//i.test(q) ? q : "https://" + q;
          displayValue = target;
        } else if (isElectron) {
          target = "https://www.google.com/search?q=" + encodeURIComponent(q);
          displayValue = q;
        } else {
          target = "/search?q=" + encodeURIComponent(q);
          displayValue = q;
        }
        status.textContent = "Yükleniyor...";
      }

      currentTargetUrl = isElectron ? target : (q ? (displayValue.startsWith("http") ? displayValue : "https://duckduckgo.com/?q=" + encodeURIComponent(q)) : "");
      input.value = displayValue;
      if (isElectron) {
        if (webviewReady) {
          frame.loadURL(target).catch(() => { status.textContent = "Sayfa açılamadı"; });
        } else {
          pendingTargetUrl = target;
        }
      } else if (!q) {
        frame.src = "/home";
      } else if (displayValue.startsWith("http")) {
        frame.src = "/browse?url=" + encodeURIComponent(displayValue);
      } else {
        frame.src = target;
      }
    };

    if (isElectron) {
      frame.addEventListener("dom-ready", () => {
        webviewReady = true;
        if (pendingTargetUrl) {
          const target = pendingTargetUrl;
          pendingTargetUrl = "";
          frame.loadURL(target).catch(() => { status.textContent = "Sayfa açılamadı"; });
        }
      });
      const syncWebviewUrl = (eventUrl) => {
        let url = typeof eventUrl === "string" ? eventUrl : "";
        if (!url) {
          try { url = frame.getURL(); } catch {}
        }
        if (!url) return;
        currentTargetUrl = url;
        input.value = url === homeUrl ? "" : url;
      };
      frame.addEventListener("did-navigate", (_event, url) => syncWebviewUrl(url));
      frame.addEventListener("did-navigate-in-page", (_event, url) => syncWebviewUrl(url));
      frame.addEventListener("did-start-loading", () => { status.textContent = "Yükleniyor..."; });
      frame.addEventListener("did-stop-loading", () => {
        syncWebviewUrl();
        status.textContent = "Hazır";
      });
      frame.addEventListener("did-fail-load", (_event, code, description, _url, isMainFrame) => {
        if (isMainFrame) status.textContent = description || ("Sayfa açılamadı (" + code + ")");
      });
    } else {
      frame.addEventListener("load", () => { status.textContent = "Hazır"; });
      window.addEventListener("message", (ev) => {
        if (ev.data && ev.data.type === "anka-browser-nav" && ev.source === frame.contentWindow && ev.data.url) {
          input.value = ev.data.url;
          if (/^https?:\/\//i.test(ev.data.url)) currentTargetUrl = ev.data.url;
        }
      });
    }

    $('[data-act="back"]', body).addEventListener("click", () => {
      if (isElectron) { if (frame.canGoBack()) frame.goBack(); }
      else { try { frame.contentWindow.history.back(); } catch {} }
    });
    $('[data-act="fwd"]', body).addEventListener("click", () => {
      if (isElectron) { if (frame.canGoForward()) frame.goForward(); }
      else { try { frame.contentWindow.history.forward(); } catch {} }
    });
    $('[data-act="ref"]', body).addEventListener("click", () => {
      if (isElectron) frame.reload();
      else { try { frame.contentWindow.location.reload(); } catch {} }
    });
    $('[data-act="home"]', body).addEventListener("click", () => navigate(""));
    $('[data-act="go"]', body).addEventListener("click", () => navigate(input.value));
    $('[data-act="ext"]', body).addEventListener("click", () => {
      window.open(currentTargetUrl || "https://www.google.com", "_blank", "noopener");
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") navigate(input.value); });
    body.querySelectorAll(".bm-chip").forEach((c) => c.addEventListener("click", () => navigate(c.dataset.url)));

    if (isElectron && !initial) {
      currentTargetUrl = homeUrl;
      input.value = "";
      status.textContent = "Yükleniyor...";
    } else {
      navigate(initial);
    }
  }

  // 2. AnkaTerm CLI
  function buildTerminalApp(body) {
    let cwd = "C:/Users/Racer";
    body.innerHTML = `
      <div class="term-out" style="overflow-y:auto;white-space:pre-wrap">AnkaTerm CLI v4.5 (Python VFS)\nYardım için 'help' yazın.\n\n</div>
      <div class="app-toolbar">
        <span class="term-cwd" style="font-family:monospace;font-size:12px;color:#4ade80">${cwd}&gt;</span>
        <input class="app-input" type="text" placeholder="Komut girin (help, dir, sysinfo, turbo-mode on, race-start)..." />
        <button class="app-btn primary">Çalıştır</button>
      </div>
    `;
    const out = $(".term-out", body);
    const inp = $(".app-input", body);
    const cwdEl = $(".term-cwd", body);

    const run = async () => {
      const cmd = inp.value.trim();
      if (!cmd) return;
      inp.value = "";
      out.textContent += `${cwd}> ${cmd}\n`;
      if (cmd.toLowerCase() === "cls" || cmd.toLowerCase() === "clear") {
        out.textContent = "";
        return;
      }
      const res = await apiPost("/api/cli", { cmd, cwd });
      if (res.cwd) { cwd = res.cwd; cwdEl.textContent = `${cwd}>`; }
      if (res.output) out.textContent += res.output + "\n\n";
      if (res.action === "open_racer") openApp("racer3d");
      if (res.action === "turbo_changed") toggleTurbo();
      out.scrollTop = out.scrollHeight;
    };
    $(".app-btn", body).addEventListener("click", run);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  }

  // 3. Dosya Gezgini
  function buildExplorerApp(body) {
    let cwd = "C:/Users/Racer";
    body.innerHTML = `
      <div class="app-toolbar">
        <button class="app-btn" data-d="C:">C:</button>
        <button class="app-btn" data-d="D:">D:</button>
        <button class="app-btn" data-act="up">↑ Üst</button>
        <input class="app-input" type="text" readonly value="${cwd}" />
        <button class="app-btn primary" data-act="newfile">+ Dosya</button>
        <button class="app-btn" data-act="newdir">+ Klasör</button>
      </div>
      <div style="flex:1;overflow-y:auto;padding:10px" class="vfs-list"></div>
    `;
    const pathInp = $(".app-input", body);
    const listEl = $(".vfs-list", body);

    const load = async (p) => {
      const res = await apiGet(`/api/vfs/list?path=${encodeURIComponent(p)}`);
      cwd = res.path || p;
      pathInp.value = cwd;
      listEl.innerHTML = "";
      (res.items || []).forEach((it) => {
        const row = document.createElement("div");
        row.className = "list-row";
        row.innerHTML = `<span>${it.type === "folder" ? "📁" : "📄"} ${it.name}</span><span style="color:#71717a;font-size:11px">${it.type === "folder" ? "Klasör" : it.size + " B"}</span>`;
        row.addEventListener("dblclick", () => {
          if (it.type === "folder") load(it.path);
          else openApp("notepad", { path: it.path });
        });
        listEl.appendChild(row);
      });
    };

    body.querySelectorAll("[data-d]").forEach((b) => b.addEventListener("click", () => load(b.dataset.d)));
    $('[data-act="up"]', body).addEventListener("click", () => {
      const parts = cwd.split("/");
      if (parts.length > 1) { parts.pop(); load(parts.join("/")); }
    });
    $('[data-act="newfile"]', body).addEventListener("click", async () => {
      const name = prompt("Yeni dosya adı:");
      if (name) { await apiPost("/api/vfs/write", { path: `${cwd}/${name}`, content: "" }); load(cwd); }
    });
    $('[data-act="newdir"]', body).addEventListener("click", async () => {
      const name = prompt("Yeni klasör adı:");
      if (name) { await apiPost("/api/vfs/mkdir", { path: `${cwd}/${name}` }); load(cwd); }
    });
    load(cwd);
  }

  // 4. RacerPad
  function buildNotepadApp(body, initialPath) {
    let curPath = initialPath;
    body.innerHTML = `
      <div class="app-toolbar">
        <input class="app-input" type="text" value="${curPath}" />
        <button class="app-btn" data-act="open">Aç</button>
        <button class="app-btn primary" data-act="save">Kaydet</button>
      </div>
      <textarea class="code-area" spellcheck="false"></textarea>
    `;
    const pInp = $(".app-input", body);
    const ta = $(".code-area", body);
    const loadFile = async (p) => {
      const r = await apiGet(`/api/vfs/read?path=${encodeURIComponent(p)}`);
      if (r.exists) { curPath = r.path; pInp.value = curPath; ta.value = r.content; }
    };
    $('[data-act="open"]', body).addEventListener("click", () => loadFile(pInp.value));
    $('[data-act="save"]', body).addEventListener("click", async () => {
      await apiPost("/api/vfs/write", { path: pInp.value, content: ta.value });
      alert("Kaydedildi: " + pInp.value);
    });
    loadFile(curPath);
  }

  // 5. AnkaCode Studio
  function buildCodeApp(body, initialPath) {
    body.innerHTML = `
      <div class="app-toolbar">
        <select class="app-btn lang-sel">
          <option value="python">Python</option>
          <option value="html">HTML</option>
          <option value="js">JavaScript</option>
          <option value="json">JSON</option>
        </select>
        <input class="app-input" type="text" value="${initialPath}" />
        <button class="app-btn" data-act="save">Kaydet</button>
        <button class="app-btn primary" data-act="run">▶ Çalıştır</button>
      </div>
      <div class="split-pane">
        <div class="sidebar-list"></div>
        <div style="flex:1;display:flex;flex-direction:column;overflow:hidden">
          <textarea class="code-area" style="flex:2" spellcheck="false">print("AnkaOS 4.5 Python IDE Hazir!")</textarea>
          <pre class="term-out" style="flex:1;margin:0;border-top:1px solid #27272a;overflow:auto">Çıktı burada görünecek...</pre>
        </div>
      </div>
    `;
    const side = $(".sidebar-list", body);
    const ta = $(".code-area", body);
    const out = $(".term-out", body);
    const pInp = $(".app-input", body);
    const langSel = $(".lang-sel", body);

    apiGet("/api/vfs/all").then((res) => {
      (res.files || []).forEach((f) => {
        const r = document.createElement("div");
        r.className = "list-row";
        r.textContent = f.name;
        r.title = f.path;
        r.addEventListener("click", async () => {
          const d = await apiGet(`/api/vfs/read?path=${encodeURIComponent(f.path)}`);
          pInp.value = f.path;
          ta.value = d.content || "";
        });
        side.appendChild(r);
      });
    });

    $('[data-act="save"]', body).addEventListener("click", async () => {
      await apiPost("/api/vfs/write", { path: pInp.value, content: ta.value });
      out.textContent = "Kaydedildi: " + pInp.value;
    });
    $('[data-act="run"]', body).addEventListener("click", async () => {
      const res = await apiPost("/api/run_code", { lang: langSel.value, code: ta.value });
      out.textContent = res.output || "";
    });
  }

  // 6. TurboCalc
  function buildCalculatorApp(body) {
    body.innerHTML = `
      <div style="padding:14px;display:flex;flex-direction:column;gap:10px;height:100%">
        <input class="app-input calc-disp" style="font-size:22px;text-align:right;padding:12px" value="0" readonly />
        <div class="calc-grid" style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;flex:1"></div>
      </div>
    `;
    const disp = $(".calc-disp", body);
    const grid = $(".calc-grid", body);
    const keys = ["C", "(", ")", "/", "7", "8", "9", "*", "4", "5", "6", "-", "1", "2", "3", "+", "0", ".", "←", "="];
    let expr = "";
    keys.forEach((k) => {
      const b = document.createElement("button");
      b.className = "app-btn" + (k === "=" ? " primary" : "");
      b.style.fontSize = "16px";
      b.textContent = k;
      b.addEventListener("click", () => {
        if (k === "C") expr = "";
        else if (k === "←") expr = expr.slice(0, -1);
        else if (k === "=") {
          try { expr = String(Function(`"use strict";return (${expr || "0"})`)()); }
          catch { expr = "Hata"; }
        } else expr += k;
        disp.value = expr || "0";
      });
      grid.appendChild(b);
    });
  }

  // 7. Görev Yöneticisi
  function buildTaskManagerApp(body, winObj) {
    body.innerHTML = `
      <div class="app-toolbar">
        <span style="font-size:12px;color:#a1a1aa">Canlı Sistem Telemetrisi</span>
        <button class="app-btn primary" style="margin-left:auto" data-act="turbo">⚡ Turbo Geçiş</button>
      </div>
      <div style="padding:14px;overflow-y:auto;flex:1" class="tm-body"></div>
    `;
    const tmBody = $(".tm-body", body);
    $('[data-act="turbo"]', body).addEventListener("click", () => toggleTurbo());
    const render = () => {
      const t = state.telemetry;
      tmBody.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px">
          <div class="glass-card" style="padding:12px"><small style="color:#a1a1aa">CPU</small><div style="font-size:22px;font-weight:700">${t.cpu}%</div></div>
          <div class="glass-card" style="padding:12px"><small style="color:#a1a1aa">RAM</small><div style="font-size:22px;font-weight:700">${t.ramPct}%</div></div>
          <div class="glass-card" style="padding:12px"><small style="color:#a1a1aa">Mod</small><div style="font-size:22px;font-weight:700;color:${state.turbo ? "#ef4444" : "#4ade80"}">${state.turbo ? "TURBO" : "NORMAL"}</div></div>
        </div>
        <div style="font-size:12px;color:#a1a1aa;margin-bottom:6px">Açık Pencereler (${state.windows.length})</div>
        ${state.windows.map((w) => `<div class="list-row"><span>${w.icon} ${w.title} (#${w.id})</span><button class="app-btn" data-kill="${w.id}">Sonlandır</button></div>`).join("")}
      `;
      tmBody.querySelectorAll("[data-kill]").forEach((b) => b.addEventListener("click", () => closeWindow(Number(b.dataset.kill))));
    };
    const timer = setInterval(render, 1000);
    winObj.onClose = () => clearInterval(timer);
    render();
  }

  // 8. Medya Galerisi
  function buildMediaApp(body) {
    body.innerHTML = `<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px;padding:14px;overflow-y:auto;flex:1">
      ${WALLPAPERS.map((w) => `
        <div class="glass-card" style="padding:10px;display:flex;flex-direction:column;gap:8px">
          <img src="/assets/${w.file}" style="width:100%;height:150px;object-fit:cover;border-radius:8px" />
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span style="font-size:12px">${w.label}</span>
            <button class="app-btn primary" data-wp="${w.file}">Duvar Kağıdı Yap</button>
          </div>
        </div>
      `).join("")}
    </div>`;
    body.querySelectorAll("[data-wp]").forEach((b) => b.addEventListener("click", () => setWallpaper(b.dataset.wp)));
  }

  // 9. Ayarlar
  function buildSettingsApp(body) {
    body.innerHTML = `<div style="padding:16px;overflow-y:auto;display:flex;flex-direction:column;gap:16px">
      <div>
        <div style="font-weight:700;margin-bottom:8px">Tema Vurgu Rengi</div>
        <div style="display:flex;gap:8px">
          ${[["Kırmızı", "#ef4444"], ["Turuncu", "#f97316"], ["Mavi", "#3b82f6"], ["Yeşil", "#22c55e"]].map(([n, c]) =>
            `<button class="app-btn" style="border-color:${c}" data-c="${c}">${n}</button>`
          ).join("")}
        </div>
      </div>
      <div>
        <div style="font-weight:700;margin-bottom:8px">Duvar Kağıdı</div>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          ${WALLPAPERS.map((w) => `<button class="app-btn" data-wp="${w.file}">${w.label}</button>`).join("")}
        </div>
      </div>
      <div>
        <div style="font-weight:700;margin-bottom:8px">Performans</div>
        <button class="app-btn primary" data-act="turbo">⚡ Turbo Modu Değiştir</button>
      </div>
    </div>`;
    body.querySelectorAll("[data-c]").forEach((b) => b.addEventListener("click", () => setAccent(b.dataset.c)));
    body.querySelectorAll("[data-wp]").forEach((b) => b.addEventListener("click", () => setWallpaper(b.dataset.wp)));
    $('[data-act="turbo"]', body).addEventListener("click", () => toggleTurbo());
  }

  // 10. RacerSketch (Paint)
  function buildPaintApp(body) {
    body.innerHTML = `
      <div class="app-toolbar">
        <input type="color" class="p-col" value="#ef4444" />
        <input type="range" class="p-size" min="2" max="24" value="5" />
        <button class="app-btn" data-act="clr">Temizle</button>
        <button class="app-btn primary" data-act="dl">PNG İndir</button>
      </div>
      <canvas style="flex:1;background:#0a0b10;cursor:crosshair"></canvas>
    `;
    const canvas = $("canvas", body);
    const ctx = canvas.getContext("2d");
    const col = $(".p-col", body);
    const sz = $(".p-size", body);
    setTimeout(() => { canvas.width = canvas.clientWidth; canvas.height = canvas.clientHeight; }, 30);
    let draw = false;
    canvas.addEventListener("mousedown", (e) => { draw = true; ctx.beginPath(); ctx.moveTo(e.offsetX, e.offsetY); });
    canvas.addEventListener("mousemove", (e) => {
      if (!draw) return;
      ctx.strokeStyle = col.value; ctx.lineWidth = sz.value; ctx.lineCap = "round";
      ctx.lineTo(e.offsetX, e.offsetY); ctx.stroke();
    });
    window.addEventListener("mouseup", () => { draw = false; });
    $('[data-act="clr"]', body).addEventListener("click", () => ctx.clearRect(0, 0, canvas.width, canvas.height));
    $('[data-act="dl"]', body).addEventListener("click", () => {
      const a = document.createElement("a"); a.download = "racer_sketch.png"; a.href = canvas.toDataURL(); a.click();
    });
  }

  // 11. AnkaAudio Synth
  function buildAudioApp(body, winObj) {
    body.innerHTML = `
      <div style="padding:18px;display:flex;flex-direction:column;gap:14px">
        <div style="font-weight:700">Synthwave Pad (Tuşlara tıklayın)</div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px">
          ${[130.8, 164.8, 196.0, 246.9, 261.6, 329.6, 392.0, 523.3].map((f, i) =>
            `<button class="app-btn primary" style="padding:18px 8px" data-f="${f}">Nota ${i + 1}<br><small>${f} Hz</small></button>`
          ).join("")}
        </div>
      </div>
    `;
    let ac = null;
    body.querySelectorAll("[data-f]").forEach((b) => {
      b.addEventListener("click", () => {
        if (!ac) ac = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ac.createOscillator();
        const gain = ac.createGain();
        osc.type = "sawtooth";
        osc.frequency.value = Number(b.dataset.f);
        gain.gain.setValueAtTime(0.15, ac.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + 0.45);
        osc.connect(gain); gain.connect(ac.destination);
        osc.start(); osc.stop(ac.currentTime + 0.45);
      });
    });
    winObj.onClose = () => { if (ac) ac.close(); };
  }

  // 12. AnkaRacer 3D
  function buildRacer3DApp(body, winObj) {
    body.innerHTML = `
      <div class="app-toolbar">
        <span style="font-size:12px">Kontrol: ◀ ▶ Yön Tuşları | Boşluk: Nitro</span>
        <span class="r-score" style="margin-left:auto;font-weight:700;color:#facc15">Skor: 0</span>
      </div>
      <canvas style="flex:1;background:#07080d"></canvas>
    `;
    const canvas = $("canvas", body);
    const ctx = canvas.getContext("2d");
    const scoreEl = $(".r-score", body);
    let px = 0, score = 0, speed = 6, zOff = 0, alive = true;
    const keys = {};
    const obstacles = [{ z: 1, lane: -0.4 }, { z: 0.55, lane: 0.45 }];

    const onKey = (e) => { keys[e.code] = e.type === "keydown"; };
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);

    let raf = 0;
    const loop = () => {
      if (canvas.width !== canvas.clientWidth || canvas.height !== canvas.clientHeight) {
        canvas.width = canvas.clientWidth; canvas.height = canvas.clientHeight;
      }
      const W = canvas.width, H = canvas.height;
      if (W > 0 && H > 0) {
        const nitro = keys["Space"] || state.turbo;
        const spd = nitro ? speed * 1.8 : speed;
        if (keys["ArrowLeft"] || keys["KeyA"]) px = Math.max(-0.85, px - 0.03);
        if (keys["ArrowRight"] || keys["KeyD"]) px = Math.min(0.85, px + 0.03);
        zOff = (zOff + spd * 0.004) % 1;

        ctx.fillStyle = "#070912";
        ctx.fillRect(0, 0, W, H);
        // Horizon & Road
        const hy = H * 0.36;
        ctx.fillStyle = "#161925";
        ctx.beginPath();
        ctx.moveTo(W * 0.45, hy); ctx.lineTo(W * 0.55, hy);
        ctx.lineTo(W * 0.95, H); ctx.lineTo(W * 0.05, H);
        ctx.closePath(); ctx.fill();

        // Center dashed lines
        ctx.strokeStyle = "#facc15"; ctx.lineWidth = 3;
        for (let i = 0; i < 8; i++) {
          const t1 = ((i / 8) + zOff) % 1;
          const y1 = hy + t1 * t1 * (H - hy);
          const y2 = hy + Math.min(1, (t1 + 0.05) * (t1 + 0.05)) * (H - hy);
          ctx.beginPath(); ctx.moveTo(W * 0.5, y1); ctx.lineTo(W * 0.5, y2); ctx.stroke();
        }

        // Obstacles
        obstacles.forEach((o) => {
          o.z += spd * 0.0025;
          if (o.z > 1.05) {
            o.z = 0.05;
            o.lane = (Math.random() * 1.4) - 0.7;
            if (alive) score += nitro ? 20 : 10;
          }
          const scale = o.z * o.z;
          const oy = hy + scale * (H - hy);
          const ox = W * 0.5 + o.lane * (W * 0.38 * scale);
          const ow = 54 * scale, oh = 32 * scale;
          ctx.fillStyle = "#3b82f6";
          ctx.fillRect(ox - ow / 2, oy - oh, ow, oh);
          if (o.z > 0.86 && o.z < 0.96 && Math.abs(o.lane - px) < 0.25) {
            score = Math.max(0, score - 5);
          }
        });

        // Player Car
        const carX = W * 0.5 + px * (W * 0.36);
        const carY = H - 54;
        ctx.fillStyle = nitro ? "#f97316" : "#ef4444";
        ctx.fillRect(carX - 32, carY, 64, 34);
        ctx.fillStyle = "#fef08a";
        ctx.fillRect(carX - 24, carY - 6, 12, 6);
        ctx.fillRect(carX + 12, carY - 6, 12, 6);
        scoreEl.textContent = `Skor: ${score}${nitro ? " (NITRO!)" : ""}`;
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    winObj.onClose = () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
    };
  }

  // ---------------- TELEMETRY & CLOCK ----------------
  function renderTelemetry() {
    const t = state.telemetry;
    $("#cpu-pct").textContent = `${Math.round(t.cpu)}%`;
    $("#ram-pct").textContent = `${Math.round(t.ramPct)}%`;
    $("#cpu-arc").style.strokeDashoffset = 201 - (201 * Math.min(100, t.cpu)) / 100;
    $("#ram-arc").style.strokeDashoffset = 201 - (201 * Math.min(100, t.ramPct)) / 100;
    $("#tw-fps").textContent = state.turbo ? "144 Hz" : "60 Hz";
    $("#tw-mem").textContent = `${t.ramUsedMb} MB`;
    $("#tw-procs").textContent = String(state.windows.length);
    $("#tw-mode").textContent = state.turbo ? "TURBO" : "STANDART";
    $("#tw-mode").classList.toggle("turbo", state.turbo);
    $("#tw-turbo-btn").classList.toggle("active", state.turbo);
    $("#tw-turbo-btn").textContent = state.turbo ? "⚡ Turbo Aktif" : "⚡ Turbo Modu Aç";
    $("#tb-turbo-btn").classList.toggle("active", state.turbo);
  }

  async function pollTelemetry() {
    try {
      const t = await apiGet("/api/telemetry");
      state.telemetry = t;
      state.turbo = !!t.turbo;
      renderTelemetry();
    } catch {}
  }

  function updateClock() {
    const now = new Date();
    $("#clock-time").textContent = now.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
    $("#clock-date").textContent = now.toLocaleDateString("tr-TR");
  }

  // ---------------- INIT ----------------
  renderShortcutsAndStart();
  updateClock();
  setInterval(updateClock, 1000);
  pollTelemetry();
  setInterval(pollTelemetry, 2000);

  $("#start-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    $("#start-menu").classList.toggle("hidden");
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest("#start-menu") && !e.target.closest("#start-btn")) {
      $("#start-menu").classList.add("hidden");
    }
  });
  $("#start-search").addEventListener("input", (e) => {
    const q = e.target.value.toLowerCase();
    document.querySelectorAll(".sm-app").forEach((el) => {
      el.style.display = el.dataset.title.includes(q) ? "" : "none";
    });
  });

  $("#tw-turbo-btn").addEventListener("click", () => toggleTurbo());
  $("#tb-turbo-btn").addEventListener("click", () => toggleTurbo());
  $("#start-turbo-btn").addEventListener("click", () => toggleTurbo());
})();
