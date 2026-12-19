const { BrowserWindow, ipcMain, screen } = require('electron');
const path = require('path');

function bindMatchOverlay(main, getOverlayIndexPath) {
  let panel = null;
  let latest = null;
  let ready = false;
  let height = 0;
  let stopRect = null;
  let pointerTimer = null;
  let interactive = false;
  let expiry = null;

  // A transparent Electron window still consumes clicks. Only the physical
  // rectangle of the Ant Design stop button should ever receive them.
  function hitTest() {
    if (!panel || panel.isDestroyed()) return;
    const cursor = screen.getCursorScreenPoint();
    const { x: left, y: top } = panel.getContentBounds();
    const x = cursor.x - left;
    const y = cursor.y - top;
    const pad = 4;
    const overStop = Boolean(
      stopRect &&
      x >= stopRect.left - pad &&
      x <= stopRect.right + pad &&
      y >= stopRect.top - pad &&
      y <= stopRect.bottom + pad
    );
    if (interactive !== overStop) {
      if (overStop) {
        panel.setIgnoreMouseEvents(false);
      } else {
        panel.setIgnoreMouseEvents(true, { forward: true });
      }
      interactive = overStop;
    }
  }

  function ensureOverlayLevel(win) {
    if (!win || win.isDestroyed()) return;
    if (process.platform === 'darwin') {
      win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true, skipTransformProcessType: true });
      win.setAlwaysOnTop(true, 'screen-saver', 1);
    } else {
      win.setAlwaysOnTop(true, 'screen-saver');
    }
  }

  function hide() {
    clearTimeout(expiry);
    clearInterval(pointerTimer);
    pointerTimer = null;
    latest = null;
    interactive = false;
    stopRect = null;
    if (panel && !panel.isDestroyed()) {
      panel.setIgnoreMouseEvents(true, { forward: true });
      if (process.platform === 'darwin') {
        // macOS NSPanel detached via hide() often strands on the Desktop Space and
        // fails to re-attach over Fullscreen Hearthstone on subsequent showInactive().
        // Destroying on hide guarantees a fresh Space-attached panel on next show.
        const old = panel;
        panel = null;
        ready = false;
        height = 0;
        old.destroy();
      } else {
        if (ready && !panel.webContents.isDestroyed()) {
          panel.webContents.send('hs:match-data', null);
        }
        panel.hide();
      }
    }
  }

  function destroy() {
    hide();
    panel?.destroy();
    panel = null;
  }

  function position() {
    const game = latest?.window;
    if (!game || !height || !ready || !panel || panel.isDestroyed()) return;
    const rawRect = {
      x: Math.round(Number(game.x) || 0),
      y: Math.round(Number(game.y) || 0),
      width: Math.max(1, Math.round(Number(game.width) || 0)),
      height: Math.max(1, Math.round(Number(game.height) || 0)),
    };
    const rect =
      process.platform === 'win32'
        ? screen.screenToDipRect(null, rawRect)
        : rawRect;
    if (!rect || rect.width < 320 || rect.height < 240) return;
    const inset = Math.round(Math.min(8, rect.width * 0.006));
    // Stay strictly inside the far-left (HearthPilot) or far-right (Windows Box mode,
    // avoiding Hearthstone Box's left-side OCR panel x=7..278) dark table margin.
    const scale = Math.min(rect.height / 1080, rect.width / 1440);
    const logicalOriginX = (rect.width - 1920 * scale) * 0.5;
    const safeRight = Math.floor(logicalOriginX + 365 * scale) - 6;
    const maxSafeWidth = Math.max(212, safeRight - inset);
    const width = Math.round(Math.min(maxSafeWidth, Math.max(216, Math.min(244, rect.width * 0.16))));
    const dockRight = Boolean(latest?.dockRight);
    const x = dockRight
      ? Math.round(rect.x + rect.width - width - inset)
      : Math.round(rect.x) + inset;
    const bounds = {
      x,
      y: Math.round(rect.y) + inset,
      width,
      height: Math.max(80, Math.min(Math.round(height), Math.round(rect.height) - 2 * inset)),
    };
    const current = panel.getBounds();
    if (Object.keys(bounds).some(key => current[key] !== bounds[key])) panel.setBounds(bounds);
    if (!panel.isVisible()) {
      ensureOverlayLevel(panel);
      panel.showInactive();
      ensureOverlayLevel(panel);
      if (typeof panel.moveTop === 'function') panel.moveTop();
    } else if (process.platform === 'win32') {
      panel.setAlwaysOnTop(true, 'screen-saver');
    }
    if (stopRect && latest.automatic) {
      hitTest();
      if (!pointerTimer) {
        pointerTimer = setInterval(hitTest, 32);
      }
    } else if (pointerTimer) {
      clearInterval(pointerTimer);
      pointerTimer = null;
      if (interactive) {
        panel.setIgnoreMouseEvents(true, { forward: true });
        interactive = false;
      }
    }
  }

  function create(indexHtmlPath) {
    ready = false;
    height = 0;
    stopRect = null;
    const win = new BrowserWindow({
      title: '炉石星舵 · 对局',
      width: 370, height: 500, show: false, frame: false,
      transparent: true, backgroundColor: '#00000000',
      focusable: false, skipTaskbar: true, resizable: false,
      acceptFirstMouse: true,
      maximizable: false, minimizable: false, fullscreenable: false,
      ...(process.platform === 'darwin' ? { type: 'panel' } : {}),
      webPreferences: {
        preload: path.join(__dirname, 'preload.cjs'),
        additionalArguments: ['--hs-match-overlay'],
        contextIsolation: true, nodeIntegration: false, backgroundThrottling: false,
      },
    });
    panel = win;
    win.setIgnoreMouseEvents(true, { forward: true });
    ensureOverlayLevel(win);
    win.on('closed', () => {
      if (panel !== win) return;
      panel = null;
      hide();
    });
    win.webContents.on('render-process-gone', () => win.destroy());
    win.loadFile(indexHtmlPath).catch(err => {
      console.error('对局浮窗加载失败', err);
      if (!win.isDestroyed()) win.destroy();
    });
  }

  function update(event, data) {
    if (event.sender !== main.webContents) return;
    const indexHtmlPath = getOverlayIndexPath();
    if (!indexHtmlPath || !data?.window) {
      if (latest || panel) hide();
      return;
    }
    if (latest && latest.id !== data.id) {
      stopRect = null;
      if (pointerTimer) {
        clearInterval(pointerTimer);
        pointerTimer = null;
      }
      if (interactive && panel && !panel.isDestroyed()) {
        panel.setIgnoreMouseEvents(true, { forward: true });
        interactive = false;
      }
    }
    latest = data;
    clearTimeout(expiry);
    expiry = setTimeout(hide, 5000);
    if (!panel || panel.isDestroyed()) create(indexHtmlPath);
    if (ready && panel && !panel.isDestroyed()) {
      panel.webContents.send('hs:match-data', data);
      position();
    }
  }

  function onReady(event) {
    if (event.sender !== panel?.webContents) return;
    ready = true;
    if (latest) panel.webContents.send('hs:match-data', latest);
  }

  function onLayout(event, measuredHeight, button) {
    if (event.sender !== panel?.webContents) return;
    height = measuredHeight;
    stopRect = button;
    position();
  }

  ipcMain.on('hs:match-update', update);
  ipcMain.on('hs:match-ready', onReady);
  ipcMain.on('hs:match-layout', onLayout);
  main.webContents.on('did-start-loading', destroy);
  main.webContents.on('render-process-gone', destroy);
  main.once('closed', () => {
    destroy();
    ipcMain.off('hs:match-update', update);
    ipcMain.off('hs:match-ready', onReady);
    ipcMain.off('hs:match-layout', onLayout);
  });
}

module.exports = { bindMatchOverlay };
