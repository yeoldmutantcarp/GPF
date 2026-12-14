const { app, BrowserWindow, ipcMain, shell } = require("electron");
const fs = require("node:fs/promises");
const path = require("node:path");

const APP_ID = "com.yeoldmutantcarp.gpf";
const APP_NAME = "GPF — GitHub Pages Finder";

// Set the stable Windows application identity before creating any windows.
// This, the embedded executable icon, and setAppDetails keep the taskbar icon branded.
if (process.platform === "win32") {
  app.setAppUserModelId(APP_ID);
}
app.setName("GPF");

const iconPath = () => app.isPackaged
  ? path.join(process.resourcesPath, "build", "icon.ico")
  : path.join(__dirname, "..", "build", "icon.ico");

ipcMain.handle("gpf:load-catalogue", async () => {
  const cataloguePath = path.join(app.getAppPath(), "data", "sites.json");
  const contents = await fs.readFile(cataloguePath, "utf8");
  return JSON.parse(contents);
});

function openExternal(url) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      void shell.openExternal(parsed.href);
    }
  } catch {
    // Ignore malformed or non-web URLs.
  }
}

function createWindow() {
  const appIcon = iconPath();
  const win = new BrowserWindow({
    title: APP_NAME,
    width: 1440,
    height: 960,
    minWidth: 960,
    minHeight: 680,
    backgroundColor: "#080d19",
    autoHideMenuBar: true,
    show: false,
    icon: appIcon,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true
    }
  });

  // BrowserWindow icon = title bar/window icon. setAppDetails supplies the
  // explicit taskbar identity and the same GPF .ico as the relaunch icon.
  if (process.platform === "win32") {
    win.setIcon(appIcon);
    win.setAppDetails({
      appId: APP_ID,
      appIconPath: appIcon
    });
  }

  win.webContents.setWindowOpenHandler(({ url }) => {
    openExternal(url);
    return { action: "deny" };
  });

  win.webContents.on("will-navigate", (event, url) => {
    if (!url.startsWith("file://")) {
      event.preventDefault();
      openExternal(url);
    }
  });

  win.once("ready-to-show", () => win.show());
  win.on("page-title-updated", event => {
    event.preventDefault();
    win.setTitle(APP_NAME);
  });

  void win.loadFile(path.join(__dirname, "..", "index.html"));
}

app.whenReady().then(() => {
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
