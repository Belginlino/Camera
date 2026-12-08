const { app, BrowserWindow, Menu, ipcMain, shell, dialog } = require('electron');
const { spawn } = require('child_process');
const http = require('http');
const fs = require('fs');
const path = require('path');

const BACKEND_HOST = '127.0.0.1';
const BACKEND_PORT = 8000;
const HEALTH_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/api/health`;

let mainWindow = null;
let backendProcess = null;
let isQuitting = false;

// 1. Single-instance lock
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
}

function getDataDir() {
  const dir = path.join(app.getPath('appData'), 'SentinelNVR');
  for (const sub of ['database', 'models', 'snapshots', 'recordings', 'logs', 'config', 'backups']) {
    fs.mkdirSync(path.join(dir, sub), { recursive: true });
  }
  return dir;
}

function logDesktop(msg) {
  const line = `[${new Date().toISOString()}] ${msg}\n`;
  try {
    fs.appendFileSync(path.join(getDataDir(), 'logs', 'desktop.log'), line, 'utf8');
  } catch (_) {}
}

function resolveBackendCommand() {
  if (app.isPackaged) {
    const exePath = path.join(process.resourcesPath, 'sentinel-backend', 'sentinel-backend.exe');
    return { cmd: exePath, args: [], cwd: path.dirname(exePath) };
  }
  const rootDir = path.resolve(__dirname, '..');
  const pyExe = path.join(rootDir, '.venv', 'Scripts', 'python.exe');
  const entry = path.join(rootDir, 'backend', 'run_server.py');
  return { cmd: pyExe, args: [entry], cwd: rootDir };
}

function startBackend() {
  if (backendProcess) return;
  const dataDir = getDataDir();
  const { cmd, args, cwd } = resolveBackendCommand();

  const env = {
    ...process.env,
    SENTINEL_DATA_DIR: dataDir,
    SENTINEL_HOST: BACKEND_HOST,
    SENTINEL_PORT: String(BACKEND_PORT),
    SENTINEL_DISABLE_LOGIN: '1',
  };

  if (app.isPackaged) {
    env.SENTINEL_FRONTEND_DIST = path.join(process.resourcesPath, 'frontend-dist');
    env.AI_MODEL_PATH = path.join(process.resourcesPath, 'models', 'yolo11s.pt');
  }

  logDesktop(`Starting backend: ${cmd} ${args.join(' ')}`);
  backendProcess = spawn(cmd, args, { cwd, env, windowsHide: true });

  backendProcess.stdout.on('data', (d) => logDesktop(`[backend] ${d.toString().trim()}`));
  backendProcess.stderr.on('data', (d) => logDesktop(`[backend:err] ${d.toString().trim()}`));
  backendProcess.on('exit', (code) => {
    logDesktop(`Backend exited with code ${code}`);
    backendProcess = null;
    if (!isQuitting && mainWindow) {
      mainWindow.loadURL(
        `data:text/html;charset=utf-8,${encodeURIComponent(errorHtml(`Backend exited unexpectedly (code ${code}).`))}`
      );
    }
  });
}

function stopBackend() {
  if (!backendProcess) return;
  logDesktop('Stopping backend process...');
  try {
    if (process.platform === 'win32') {
      spawn('taskkill', ['/pid', String(backendProcess.pid), '/f', '/t'], { windowsHide: true });
    } else {
      backendProcess.kill('SIGTERM');
    }
  } catch (e) {
    logDesktop(`Error stopping backend: ${e.message}`);
  }
  backendProcess = null;
}

function checkHealth() {
  return new Promise((resolve) => {
    const req = http.get(HEALTH_URL, { timeout: 1500 }, (res) => {
      resolve(res.statusCode === 200);
      res.resume();
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackend(timeoutMs = 60000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (await checkHealth()) return true;
    await new Promise((r) => setTimeout(r, 800));
  }
  return false;
}

function loadingHtml() {
  return `<!doctype html><html><body style="margin:0;background:#090a0c;color:#e5e7eb;font-family:system-ui;display:flex;align-items:center;justify-content:center;height:100vh;">
    <div style="text-align:center;">
      <div style="font-size:18px;font-weight:600;margin-bottom:8px;">Sentinel NVR</div>
      <div style="font-size:13px;color:#9ca3af;">Starting local AI surveillance engine &amp; connecting cameras...</div>
    </div>
  </body></html>`;
}

function errorHtml(msg) {
  return `<!doctype html><html><body style="margin:0;background:#090a0c;color:#e5e7eb;font-family:system-ui;display:flex;align-items:center;justify-content:center;height:100vh;">
    <div style="max-width:440px;background:#111317;border:1px solid #262a33;padding:24px;border-radius:6px;">
      <div style="font-size:16px;font-weight:600;color:#f87171;margin-bottom:8px;">Backend Startup Issue</div>
      <div style="font-size:13px;color:#9ca3af;margin-bottom:16px;">${msg}</div>
      <button onclick="window.sentinelDesktop && window.sentinelDesktop.restartBackend()" style="background:#f4f4f5;color:#090a0c;border:none;padding:8px 14px;border-radius:4px;font-weight:600;cursor:pointer;">Retry</button>
    </div>
  </body></html>`;
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 960,
    minHeight: 640,
    backgroundColor: '#090a0c',
    title: 'Sentinel NVR',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  const menu = Menu.buildFromTemplate([
    {
      label: 'Sentinel',
      submenu: [
        { label: 'Open Data Folder', click: () => shell.openPath(getDataDir()) },
        { type: 'separator' },
        { role: 'quit' },
      ],
    },
    { role: 'viewMenu' },
    { role: 'windowMenu' },
  ]);
  Menu.setApplicationMenu(menu);

  mainWindow.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(loadingHtml())}`);
}

async function boot() {
  createWindow();
  startBackend();
  const ready = await waitForBackend(60000);
  if (ready && mainWindow) {
    mainWindow.loadURL(`http://${BACKEND_HOST}:${BACKEND_PORT}/`);
  } else if (mainWindow) {
    mainWindow.loadURL(
      `data:text/html;charset=utf-8,${encodeURIComponent(errorHtml('Timed out waiting for local backend health check.'))}`
    );
  }
}

ipcMain.handle('sentinel:get-app-info', () => ({
  version: app.getVersion(),
  isPackaged: app.isPackaged,
  dataDir: getDataDir(),
}));

ipcMain.handle('sentinel:open-data-folder', () => shell.openPath(getDataDir()));

ipcMain.handle('sentinel:restart-backend', async () => {
  stopBackend();
  if (mainWindow) {
    mainWindow.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(loadingHtml())}`);
  }
  startBackend();
  const ready = await waitForBackend(60000);
  if (ready && mainWindow) {
    mainWindow.loadURL(`http://${BACKEND_HOST}:${BACKEND_PORT}/`);
  }
});

app.whenReady().then(boot);

app.on('before-quit', () => {
  isQuitting = true;
  stopBackend();
});

app.on('window-all-closed', () => {
  isQuitting = true;
  stopBackend();
  app.quit();
});
