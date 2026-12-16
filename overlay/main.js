// Overlyric: a see-through window over the whole screen that shows the lyrics (clicks pass
// through it), and the settings panel, which Insert opens over the game. It starts the lyrics app
// itself when it isn't running. It never touches the game (no injection, no game files, no game
// memory), so it is safe in ranked. Deadlock must run borderless or windowed, not exclusive fullscreen.
const path = require('node:path')
const { spawn } = require('node:child_process')
const { app, BrowserWindow, Menu, Notification, Tray, globalShortcut, ipcMain, screen } = require('electron')

const BASE = process.env.OVERLYRIC_URL || 'http://127.0.0.1:8765'
let win
let panel
let tray
let companion
let quitting = false
let hotkey = 'Insert'
let powerKey = 'Home'

if (!app.requestSingleInstanceLock()) app.quit()
app.setAppUserModelId('Overlyric')

// The friend pack keeps python\ and companion\ next to the exe; from source it is py -3 and ..\companion.
function startCompanion() {
  fetch(`${BASE}/now`).catch(() => {
    const root = app.isPackaged ? path.dirname(process.execPath) : path.join(__dirname, '..')
    const python = app.isPackaged ? [path.join(root, 'python', 'python.exe')] : ['py', '-3']
    const args = [...python.slice(1), ...(app.isPackaged ? ['-s', '-E'] : []), 'lyrics_companion.py', '--offset-ms', '300']
    companion = spawn(python[0], args, { cwd: path.join(root, 'companion'), windowsHide: true, stdio: 'ignore' })
    companion.on('error', () => (companion = null))
  })
}

function createOverlay() {
  const { x, y, width, height } = screen.getPrimaryDisplay().bounds
  win = new BrowserWindow({
    x, y, width, height,
    transparent: true, backgroundColor: '#00000000', frame: false, hasShadow: false,
    resizable: false, movable: false, focusable: false, skipTaskbar: true, alwaysOnTop: true, show: false,
    webPreferences: { backgroundThrottling: false, preload: path.join(__dirname, 'preload.js') },
  })
  // Clicks pass through to the game; pointer moves still reach the page so it can tell when it's on the menu entry.
  win.setIgnoreMouseEvents(true, { forward: true })
  win.setAlwaysOnTop(true, 'screen-saver')
  win.once('ready-to-show', () => {
    win.showInactive()
    win.setBounds({ x, y, width, height }) // Windows trims new windows to above the taskbar; cover the whole screen
  })
  win.webContents.on('did-start-loading', () => win.setIgnoreMouseEvents(true, { forward: true }))
  load(win, '/overlay')
}

ipcMain.on('clickable', (event, on) => {
  if (event.sender === win?.webContents) win.setIgnoreMouseEvents(!on, { forward: true })
})
ipcMain.on('open-settings', (event) => {
  if (event.sender === win?.webContents && !panel?.isVisible()) togglePanel()
})

// The lyrics app may still be starting: keep trying until the page loads.
function load(w, page) {
  w.loadURL(`${BASE}${page}`).catch(() => setTimeout(() => load(w, page), 1500))
}

// The settings panel, over the game. Insert or Esc closes it and the game gets the keyboard back.
function togglePanel() {
  if (panel && panel.isVisible()) return panel.hide()
  if (!panel) {
    const { width, height } = screen.getPrimaryDisplay().workAreaSize
    panel = new BrowserWindow({
      width: Math.min(1440, width - 80), height: Math.min(900, height - 80), center: true,
      frame: false, skipTaskbar: true, alwaysOnTop: true, show: false, backgroundColor: '#0e0c14',
      title: 'Overlyric settings',
    })
    panel.setAlwaysOnTop(true, 'screen-saver')
    panel.webContents.on('before-input-event', (event, input) => {
      if (input.type === 'keyDown' && input.key === 'Escape') {
        event.preventDefault()
        panel.hide()
      }
    })
    panel.on('close', (event) => {
      if (!quitting) {
        event.preventDefault() // keep it ready for next time
        panel.hide()
      }
    })
    load(panel, `/?ingame=${encodeURIComponent(hotkey)}&power=${encodeURIComponent(powerKey)}`)
  }
  panel.show()
  panel.focus()
}

// Lyrics on/off: one saved setting, so the panel button, this key and the tray all agree.
async function toggleLyrics() {
  try {
    const { values } = await (await fetch(`${BASE}/settings`, { cache: 'no-store' })).json()
    await fetch(`${BASE}/settings`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ values: { on: !values.on } }),
    })
  } catch {} // lyrics app not up yet: nothing to switch
}

app.whenReady().then(() => {
  startCompanion()
  createOverlay()
  // Insert opens the settings; if another app owns Insert, Ctrl+Shift+L does.
  if (!globalShortcut.register(hotkey, togglePanel)) {
    hotkey = 'Ctrl+Shift+L'
    globalShortcut.register('CommandOrControl+Shift+L', togglePanel)
  }
  // Home (next to Insert) turns the lyrics off and on; Ctrl+Shift+K if another app owns Home.
  if (!globalShortcut.register(powerKey, toggleLyrics)) {
    powerKey = 'Ctrl+Shift+K'
    globalShortcut.register('CommandOrControl+Shift+K', toggleLyrics)
  }
  tray = new Tray(path.join(__dirname, 'icon.png'))
  tray.setToolTip(`Overlyric: ${hotkey} for settings, ${powerKey} for lyrics on/off`)
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: `Settings (${hotkey})`, click: togglePanel },
    { label: `Lyrics on/off (${powerKey})`, click: toggleLyrics },
    { type: 'separator' },
    { label: 'Quit Overlyric', click: () => app.quit() },
  ]))
  tray.on('click', togglePanel)
  new Notification({
    title: 'Overlyric is on',
    body: `Play a song on Spotify or YouTube Music. In game: ${hotkey} for settings, ${powerKey} to turn lyrics off and on.`,
  }).show()
})
app.on('before-quit', () => (quitting = true))
app.on('will-quit', () => {
  globalShortcut.unregisterAll()
  if (companion) companion.kill()
})
app.on('window-all-closed', () => app.quit())
