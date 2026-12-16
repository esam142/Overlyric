// The two things the lyrics page may ask of the overlay app: catch clicks while the pointer is on the
// SONG LYRICS menu entry, and open the settings.
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('lyricsOverlay', {
  clickable: (on) => ipcRenderer.send('clickable', Boolean(on)),
  openSettings: () => ipcRenderer.send('open-settings'),
})
