const { app, BrowserWindow, session } = require("electron");
const { spawn } = require("child_process");
const path = require("path");

let pyProc = null;
let mainWindow = null;

function startPythonServer() {
  return new Promise((resolve, reject) => {
    const serverRoot = app.isPackaged
      ? path.join(process.resourcesPath, "app.asar.unpacked")
      : path.join(__dirname, "..");
    const serverScript = path.join(serverRoot, "anka_server.py");
    const bundledPython = process.platform === "win32" && app.isPackaged
      ? path.join(process.resourcesPath, "python-runtime", "python.exe")
      : null;
    const candidates = bundledPython && require("fs").existsSync(bundledPython)
      ? [bundledPython]
      : process.platform === "win32" ? ["python", "py", "python3"] : ["python3", "python"];

    let tried = 0;
    function tryNext() {
      if (tried >= candidates.length) {
        reject(new Error("Python 3 bulunamadi."));
        return;
      }
      const cmd = candidates[tried++];
      const args = cmd === "py" ? ["-3", serverScript, "--no-browser", "--port", "0"] : [serverScript, "--no-browser", "--port", "0"];
      const proc = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"] });

      let resolved = false;
      proc.stdout.on("data", (chunk) => {
        const text = chunk.toString();
        const m = text.match(/http:\/\/127\.0\.0\.1:\d+\//);
        if (m && !resolved) {
          resolved = true;
          pyProc = proc;
          resolve(m[0]);
        }
      });

      proc.on("error", () => {
        if (!resolved) tryNext();
      });

      proc.stderr.on("data", (chunk) => {
        console.error(`[Python ${cmd}] ${chunk.toString().trimEnd()}`);
      });

      proc.on("exit", (code) => {
        if (!resolved && code !== 0) tryNext();
      });
    }

    tryNext();
  });
}

function createWindow(url) {
  mainWindow = new BrowserWindow({
    width: 1366,
    height: 820,
    minWidth: 960,
    minHeight: 600,
    backgroundColor: "#090a0e",
    title: "AnkaOS 4.5 Racer Edition",
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      webviewTag: true,
      preload: path.join(__dirname, "preload.js"),
    },
  });

  mainWindow.setMenuBarVisibility(false);
  const appUrl = new URL(url);
  appUrl.searchParams.set("electron", "1");
  mainWindow.loadURL(appUrl.toString());

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

app.whenReady().then(async () => {
  // Strip restrictive headers if any site blocks embedding inside webview
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    const headers = Object.assign({}, details.responseHeaders);
    delete headers["x-frame-options"];
    delete headers["X-Frame-Options"];
    callback({ responseHeaders: headers });
  });

  try {
    const url = await startPythonServer();
    createWindow(url);
  } catch (err) {
    console.error(err);
    const { dialog } = require("electron");
    dialog.showErrorBox(
      "AnkaOS başlatılamadı",
      `AnkaOS'un yerel sunucusu başlatılamadı.\n\n${err.message}\n\nUygulamayı yeniden indirin veya destek ekibine bu hata mesajını iletin.`,
    );
    app.quit();
  }
});

app.on("window-all-closed", () => {
  if (pyProc) {
    try { pyProc.kill(); } catch {}
    pyProc = null;
  }
  app.quit();
});
