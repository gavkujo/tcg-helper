/**
 * Electron main process for Pokemon Agent.
 *
 * Responsibilities:
 *   1. Spawn the Python backend (FastAPI + scheduler) as a child process and
 *      keep it alive across window open/close.
 *   2. Show a real desktop window pointed at the React UI (Vite dev server in
 *      development; built dist in production).
 *   3. Maintain a tray icon so the app keeps running in the background when
 *      the window is closed — this is what lets scheduled scrapers and news
 *      ingestion keep ticking even when you're not looking at the UI.
 *   4. Reap the Python child cleanly on real quit.
 */

const { app, BrowserWindow, Tray, Menu, nativeImage, shell } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");
const http = require("http");

// ---------- Paths ----------
const APP_DIR = path.resolve(__dirname, "..");          // .../pokemon_agent/app
const PROJECT_ROOT = path.resolve(APP_DIR, "..");       // .../pokemon_agent
const BACKEND_DIR = path.join(PROJECT_ROOT, "backend");
const VENV_PYTHON = path.join(BACKEND_DIR, ".venv", "bin", "python");

const BACKEND_URL = "http://127.0.0.1:8765";
const FRONTEND_DEV_URL = "http://localhost:1420";
const IS_DEV = !app.isPackaged;

// ---------- State ----------
let mainWindow = null;
let tray = null;
let backendProc = null;
/** Set true only when the user truly wants to quit (tray > Quit, or Cmd-Q
 *  via the explicit menu item). Closing the window otherwise just hides it. */
let quitting = false;

// ---------- Backend lifecycle ----------

function spawnBackend() {
  if (!fs.existsSync(VENV_PYTHON)) {
    console.error(`[backend] venv python missing at ${VENV_PYTHON}`);
    return null;
  }
  const child = spawn(VENV_PYTHON, ["-m", "pokemon_agent"], {
    cwd: BACKEND_DIR,
    stdio: ["ignore", "inherit", "inherit"],
  });
  child.on("exit", (code, signal) => {
    console.error(`[backend] exited code=${code} signal=${signal}`);
    backendProc = null;
  });
  console.error(`[backend] started pid=${child.pid}`);
  return child;
}

function killBackend() {
  if (backendProc && !backendProc.killed) {
    try {
      backendProc.kill("SIGTERM");
    } catch (e) {
      console.error("[backend] kill error:", e);
    }
    backendProc = null;
  }
}

function waitForBackend(timeoutMs = 15000) {
  return new Promise((resolve) => {
    const start = Date.now();
    const tick = () => {
      const req = http.get(`${BACKEND_URL}/health`, (res) => {
        res.resume();
        if (res.statusCode === 200) return resolve(true);
        retry();
      });
      req.on("error", retry);
      req.setTimeout(800, () => {
        req.destroy();
        retry();
      });
    };
    const retry = () => {
      if (Date.now() - start > timeoutMs) return resolve(false);
      setTimeout(tick, 300);
    };
    tick();
  });
}

// ---------- Window ----------

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1100,
    minHeight: 700,
    title: "Pokemon Agent",
    backgroundColor: "#0b0d10",
    titleBarStyle: "hiddenInset",
    trafficLightPosition: { x: 14, y: 16 },
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (IS_DEV) {
    mainWindow.loadURL(FRONTEND_DEV_URL);
  } else {
    mainWindow.loadFile(path.join(APP_DIR, "dist", "index.html"));
  }

  // External links open in the user's browser, not inside the app.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });

  // Hide instead of close so the backend (and scheduled jobs) keep running.
  mainWindow.on("close", (e) => {
    if (!quitting) {
      e.preventDefault();
      mainWindow.hide();
      if (process.platform === "darwin") app.dock?.hide();
    }
  });

  mainWindow.on("show", () => {
    if (process.platform === "darwin") app.dock?.show();
  });
}

function showWindow() {
  if (!mainWindow) {
    createWindow();
    return;
  }
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

// ---------- Tray ----------

function buildTrayIcon() {
  // 16x16 monochrome PNG so macOS treats it as a template icon (auto-tints
  // for light/dark menubar). Generated inline so we don't need an asset.
  // Simple filled circle.
  const size = 16;
  const img = nativeImage.createEmpty();
  // Fall back to default icon if the canvas trick isn't available — Electron
  // ships a built-in placeholder.
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}">
    <circle cx="8" cy="8" r="5" fill="black"/>
    <circle cx="8" cy="8" r="2" fill="white"/>
  </svg>`;
  const buffer = Buffer.from(svg);
  const fromBuf = nativeImage.createFromBuffer(buffer);
  if (!fromBuf.isEmpty()) {
    fromBuf.setTemplateImage(true);
    return fromBuf;
  }
  return img;
}

function buildTrayMenu() {
  return Menu.buildFromTemplate([
    {
      label: "Pokemon Agent",
      enabled: false,
    },
    { type: "separator" },
    {
      label: "Open window",
      click: () => showWindow(),
    },
    {
      label: "Backend status",
      click: () => shell.openExternal(`${BACKEND_URL}/system/status`),
    },
    { type: "separator" },
    {
      label: "Quit",
      click: () => {
        quitting = true;
        app.quit();
      },
    },
  ]);
}

function createTray() {
  tray = new Tray(buildTrayIcon());
  tray.setToolTip("Pokemon Agent — running in background");
  tray.setContextMenu(buildTrayMenu());
  tray.on("click", () => showWindow());
}

// ---------- App menu (Cmd-Q quits properly, etc.) ----------

function buildAppMenu() {
  const isMac = process.platform === "darwin";
  const template = [
    ...(isMac
      ? [
          {
            label: app.name,
            submenu: [
              { role: "about" },
              { type: "separator" },
              {
                label: "Hide window (keep running)",
                accelerator: "CmdOrCtrl+W",
                click: () => mainWindow?.hide(),
              },
              {
                label: "Quit Pokemon Agent",
                accelerator: "CmdOrCtrl+Q",
                click: () => {
                  quitting = true;
                  app.quit();
                },
              },
            ],
          },
        ]
      : []),
    {
      label: "View",
      submenu: [
        { role: "reload" },
        { role: "toggleDevTools" },
        { type: "separator" },
        { role: "togglefullscreen" },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

// ---------- App boot ----------

app.whenReady().then(async () => {
  buildAppMenu();
  createTray();

  backendProc = spawnBackend();
  const backendUp = await waitForBackend(15000);
  if (!backendUp) {
    console.error("[backend] did not respond within 15s — opening window anyway");
  }

  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
    else showWindow();
  });
});

// On macOS, we keep the app alive when all windows are closed (background
// scheduling). Quit only happens via the tray "Quit" item or Cmd-Q.
app.on("window-all-closed", () => {
  // Intentionally do nothing — tray keeps us alive.
});

app.on("before-quit", () => {
  quitting = true;
});

app.on("will-quit", () => {
  killBackend();
});
