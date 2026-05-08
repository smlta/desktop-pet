const { app, BrowserWindow, Tray, ipcMain, Menu, screen } = require('electron');
const path = require('path');
const { spawn } = require('child_process');

let petWindow;
let tray;
let inputLocked = false;
let ignoreMouseEvents = false;
let mousePollTimer = null;

let petSettings = {
  walking: true,
  specialEvents: true,
  bubbles: true,
  alwaysOnTop: true
};

const PET_SIZE = {
  width: 260,
  height: 320
};

const INTERACTIVE_REGION = {
  x: 18,
  y: 34,
  width: 224,
  height: 282
};

const ICON_PATH = path.join(__dirname, 'renderer', 'assets', 'aima-icon.ico');

function createPetWindow() {
  const display = screen.getPrimaryDisplay();
  const area = display.workArea;

  petWindow = new BrowserWindow({
    width: PET_SIZE.width,
    height: PET_SIZE.height,
    x: area.x + area.width - PET_SIZE.width - 80,
    y: area.y + area.height - PET_SIZE.height - 40,
    frame: false,
    transparent: true,
    resizable: false,
    skipTaskbar: false,
    alwaysOnTop: true,
    hasShadow: false,
    title: '艾玛桌宠',
    icon: ICON_PATH,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  petWindow.setAlwaysOnTop(true, 'screen-saver');
  petWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));
  petWindow.webContents.once('did-finish-load', () => {
    sendSettings();
  });
  petWindow.on('closed', () => {
    petWindow = null;
  });
  startMousePassthroughPolling();
}

function createTray() {
  if (tray) return;

  tray = new Tray(ICON_PATH);
  tray.setToolTip('艾玛桌宠');
  tray.setContextMenu(Menu.buildFromTemplate([
    {
      label: '显示桌宠',
      click: () => {
        if (!petWindow) {
          createPetWindow();
          return;
        }
        petWindow.show();
        petWindow.focus();
      }
    },
    {
      label: '隐藏桌宠',
      click: () => {
        if (petWindow) petWindow.hide();
      }
    },
    { type: 'separator' },
    {
      label: '退出桌宠',
      click: () => app.quit()
    }
  ]));

  tray.on('click', () => {
    if (!petWindow) return;
    if (petWindow.isVisible()) {
      petWindow.hide();
    } else {
      petWindow.show();
      petWindow.focus();
    }
  });
}

function isCursorOverPet() {
  if (!petWindow || !petWindow.isVisible()) return false;
  const bounds = petWindow.getBounds();
  const cursor = screen.getCursorScreenPoint();
  const localX = cursor.x - bounds.x;
  const localY = cursor.y - bounds.y;

  return (
    localX >= INTERACTIVE_REGION.x &&
    localX <= INTERACTIVE_REGION.x + INTERACTIVE_REGION.width &&
    localY >= INTERACTIVE_REGION.y &&
    localY <= INTERACTIVE_REGION.y + INTERACTIVE_REGION.height
  );
}

function setMousePassthrough(shouldIgnore) {
  if (!petWindow || ignoreMouseEvents === shouldIgnore) return;
  ignoreMouseEvents = shouldIgnore;
  petWindow.setIgnoreMouseEvents(shouldIgnore, { forward: true });
}

function startMousePassthroughPolling() {
  if (mousePollTimer) return;
  mousePollTimer = setInterval(() => {
    if (!petWindow || petWindow.isDestroyed()) return;
    setMousePassthrough(!(inputLocked || isCursorOverPet()));
  }, 70);
}

function sendSettings() {
  if (!petWindow) return;
  petWindow.webContents.send('pet:settings', petSettings);
}

function setAlwaysOnTop(enabled) {
  if (!petWindow) return;
  petWindow.setAlwaysOnTop(enabled, enabled ? 'screen-saver' : 'normal');
}

function showPetMenu() {
  inputLocked = true;
  setMousePassthrough(false);

  const menu = Menu.buildFromTemplate([
    {
      label: '随机走动',
      type: 'checkbox',
      checked: petSettings.walking,
      click: (item) => {
        petSettings.walking = item.checked;
        sendSettings();
      }
    },
    {
      label: '特殊事件',
      type: 'checkbox',
      checked: petSettings.specialEvents,
      click: (item) => {
        petSettings.specialEvents = item.checked;
        sendSettings();
      }
    },
    {
      label: '立即触发特殊事件',
      click: () => {
        if (petWindow) petWindow.webContents.send('pet:run-special-now');
      }
    },
    {
      label: '显示对话',
      type: 'checkbox',
      checked: petSettings.bubbles,
      click: (item) => {
        petSettings.bubbles = item.checked;
        sendSettings();
      }
    },
    {
      label: '窗口置顶',
      type: 'checkbox',
      checked: petSettings.alwaysOnTop,
      click: (item) => {
        petSettings.alwaysOnTop = item.checked;
        setAlwaysOnTop(item.checked);
        sendSettings();
      }
    },
    { type: 'separator' },
    {
      label: '退出桌宠',
      click: () => app.quit()
    }
  ]);

  menu.popup({
    window: petWindow,
    callback: () => {
      inputLocked = false;
    }
  });
}

function clampToWorkArea(x, y) {
  const bounds = petWindow ? petWindow.getBounds() : PET_SIZE;
  const width = bounds.width || PET_SIZE.width;
  const height = bounds.height || PET_SIZE.height;
  const display = screen.getDisplayNearestPoint({
    x: Math.round(x + width / 2),
    y: Math.round(y + height / 2)
  });
  const area = display.workArea;
  const margin = 4;

  return {
    x: Math.max(area.x + margin, Math.min(x, area.x + area.width - width - margin)),
    y: Math.max(area.y + margin, Math.min(y, area.y + area.height - height - margin))
  };
}

function movePetTo(x, y) {
  if (!petWindow) return;
  const next = clampToWorkArea(Math.round(x), Math.round(y));
  petWindow.setPosition(next.x, next.y, true);
}

function runWindowTool(action, args = {}) {
  return new Promise((resolve) => {
    const script = path.join(app.getAppPath(), 'scripts', 'window-tools.ps1');
    const psArgs = ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script, '-Action', action];

    for (const [key, value] of Object.entries(args)) {
      psArgs.push(`-${key}`, String(value));
    }

    const child = spawn('powershell.exe', psArgs, {
      windowsHide: true
    });

    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (chunk) => {
      stdout += chunk.toString();
    });
    child.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
    });
    child.on('close', (code) => {
      if (code !== 0) {
        resolve({ ok: false, error: stderr.trim() || `PowerShell exited with ${code}` });
        return;
      }

      try {
        resolve(JSON.parse(stdout.trim()));
      } catch {
        resolve({ ok: false, error: stdout.trim() || 'No JSON returned' });
      }
    });
    child.on('error', (error) => {
      resolve({ ok: false, error: error.message });
    });
  });
}

ipcMain.handle('pet:move-by', (_event, delta) => {
  if (!petWindow) return false;
  const [x, y] = petWindow.getPosition();
  movePetTo(x + Number(delta.dx || 0), y + Number(delta.dy || 0));
  return true;
});

ipcMain.handle('pet:move-to', (_event, point) => {
  movePetTo(Number(point.x || 0), Number(point.y || 0));
  return true;
});

ipcMain.handle('pet:drag-to-cursor', (_event, offset) => {
  const cursor = screen.getCursorScreenPoint();
  movePetTo(cursor.x - Number(offset.x || 0), cursor.y - Number(offset.y || 0));
  return true;
});

ipcMain.handle('pet:get-bounds', () => {
  if (!petWindow) return null;
  return petWindow.getBounds();
});

ipcMain.handle('pet:set-input-lock', (_event, locked) => {
  inputLocked = Boolean(locked);
  setMousePassthrough(!inputLocked && !isCursorOverPet());
  return true;
});

ipcMain.handle('pet:show-menu', () => {
  showPetMenu();
  return true;
});

ipcMain.handle('system:get-browser-window', async () => {
  return runWindowTool('get-browser');
});

ipcMain.handle('system:nudge-browser', async (_event, payload) => {
  return runWindowTool('nudge-browser', {
    Handle: payload.handle,
    Dx: payload.dx,
    Dy: payload.dy
  });
});

ipcMain.handle('system:tug-browser', async (_event, payload) => {
  return runWindowTool('tug-browser', {
    Handle: payload.handle,
    Distance: payload.distance || 90
  });
});

ipcMain.handle('system:push-browser', async (_event, payload) => {
  return runWindowTool('push-browser', {
    Handle: payload.handle,
    Distance: payload.distance || 180,
    Steps: payload.steps || 28
  });
});

app.whenReady().then(() => {
  app.setAppUserModelId('desktop-pet.aima');
  createPetWindow();
  createTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createPetWindow();
    }
  });
});

app.on('before-quit', () => {
  if (mousePollTimer) {
    clearInterval(mousePollTimer);
    mousePollTimer = null;
  }
  tray = null;
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
