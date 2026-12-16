# Overlyric

**Song lyrics in neon, word by word, over your desktop or any game.**

![Overlyric lyrics on screen](docs/lyrics.png)

Play a song in Spotify or YouTube Music and Overlyric shows its lyrics as animated neon words on top of everything:
your desktop, your browser, or any game that runs in borderless or windowed mode. Each word comes in as it is sung.
It's a see-through window, so your clicks go straight through to whatever is underneath.

Lyrics are shown exactly as the song has them, never translated or rewritten.

## Features

- **Words in time with the singer.** It uses real word timings when the lyrics have them and smart syllable timing
  when they don't. **Earlier / Later** fixes any song that runs a little off.
- **16 styles, one click each:** Like the video, Neon party, Zombie, Blood moon, Inferno, Vaporwave, Matrix, Sakura,
  Galaxy, Arcade, Graffiti, Jumpy, Ice cold, Karaoke, Chaos and Clean. Or press **Surprise me**.
- **17 color sets, or your own colors**, plus a separate color for the other words.
- **13 fonts and lots of motion**: how words come in (pop, drop, spin, glitch, drip...), how they move while they
  show (float, bounce, wave, shake, flicker...), how they leave, plus tilt, curve, glow and size.
- **One key to turn lyrics off** when you just want to hear the song.
- **A settings panel over your game.** Everything fits on one screen, with a live preview.
- **Free.** The lyrics come from [LRCLIB](https://lrclib.net), with no account and no API key.

![The settings panel](docs/panel.png)

## Get it

For Windows 10 and 11.

1. Download **Overlyric.zip** from [Releases](../../releases/latest).
2. Unzip it anywhere and double-click **Overlyric.exe**. If Windows says "Windows protected your PC", click
   **More info**, then **Run anyway** (the app isn't signed, that's all).
3. Play a song in the Spotify app or YouTube Music in your browser. The lyrics appear.

For games, pick **Borderless window** or **Windowed** in the game's video settings. No window can draw over
exclusive fullscreen.

## Keys

| Key | What it does |
|---|---|
| **Insert** | Open or close the settings (Ctrl+Shift+L if another app uses Insert) |
| **Home** | Lyrics off / on (Ctrl+Shift+K if another app uses Home) |
| Tray icon | Settings, Lyrics on/off, Quit |

The settings are also at http://127.0.0.1:8765/ in your browser while Overlyric runs.

## Extras for Deadlock

Overlyric started as lyrics for Valve's Deadlock, so that game gets a few extras:

- **SONG LYRICS in the Esc menu**, under EXIT GAME. Overlyric draws it on top; the game isn't changed.
- **3D words** that hang in the world and stay put while you turn and walk. The game can't tell the overlay where you
  are, so it follows your own mouse and W/A/S/D, using your Deadlock sensitivity and FOV, only while Deadlock is in
  front. Anywhere else the words simply float in place. Switch to flat words in the Deadlock tab.
- **Lyrics only in Deadlock**, if you want them hidden everywhere else.
- An optional **HUD mod** that draws the words with the game's own UI. It's for advanced users; see
  [hud-mod](#hud-mod-optional).

## Safe to use

- It's a normal see-through window. It never touches any game's files or memory and injects nothing, so it stays
  away from anti-cheat.
- To time the words it can listen to your speakers' sound, in memory only. Nothing is recorded, saved or sent.
- The only website it talks to is lrclib.net, for the lyrics. Your settings stay on your PC in
  `%LOCALAPPDATA%\overlyric`.

## Run from source

You need Windows, [Python 3](https://www.python.org/downloads/) (tested with 3.14) and [Node.js](https://nodejs.org/).

```powershell
cd companion
py -3 -m pip install -r requirements.txt
cd ..\overlay
npm install
npm start
```

The overlay starts the lyrics app (`companion\lyrics_companion.py`) by itself. To build the zip for Releases, run
`py -3 build_share.py`. It makes `share\Overlyric.zip` (about 170 MB) with its own Python and Electron inside, so
nothing has to be installed.

| Folder | What's in it |
|---|---|
| `companion` | The lyrics app (Python): finds the song, gets timed lyrics, serves the settings and the stage |
| `companion/web` | The stage that draws the words, and the settings panel |
| `overlay` | The see-through window (Electron) |
| `hud-mod`, `web` | The optional Deadlock HUD mod and its bridge page |

### HUD mod (optional)

Deadlock's UI can only open https pages, so the small bridge page in `web` has to be online first, for example by
dragging the folder onto https://app.netlify.com/drop. Then run, once:

```powershell
py -3 hud-mod\build_hud_mod.py --bridge-url https://YOUR-SITE.netlify.app/
```

It installs `game\citadel\addons\pak32_dir.vpk` and never overwrites someone else's addon (pick another number with
`--slot NN`). Run it again after every Deadlock update; delete the file to remove the mod. The build uses the Modlock
command-line tool to pack the UI files.

## Credits

Lyrics from [LRCLIB](https://lrclib.net). Built with [Electron](https://www.electronjs.org/) and Python
([winrt](https://github.com/pywinrt/pywinrt), [SoundCard](https://github.com/bastibe/SoundCard), NumPy).
Not affiliated with Valve, Spotify or YouTube.

## License

[MIT](LICENSE)
