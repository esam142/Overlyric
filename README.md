# Overlyric

**Song lyrics in neon, word by word, over your desktop or any game.**

![Overlyric lyrics on screen](docs/lyrics.png)

Play a song in Spotify or YouTube Music and Overlyric shows its lyrics as animated neon words on top of everything:
your desktop, your browser, or any game that runs in borderless or windowed mode. Each word comes in as it is sung.
It's a see-through window, so your clicks go straight through to whatever is underneath.

Lyrics are shown exactly as the song has them, never translated or rewritten.

![Overlyric over Phantom Blade Zero](docs/game.jpg)
*Over Phantom Blade Zero in borderless window, with the demo song.*

## Features

- **Words in time with the singer.** It uses real word timings when the lyrics have them and smart syllable timing
  when they don't. **Earlier / Later** fixes any song that runs a little off.
- **16 styles, one click each:** Like the video, Neon party, Zombie, Blood moon, Inferno, Vaporwave, Matrix, Sakura,
  Galaxy, Arcade, Graffiti, Jumpy, Ice cold, Karaoke, Chaos and Clean. Or press **Surprise me**.
- **17 color sets, or your own colors**, plus a separate color for the other words.
- **13 fonts and lots of motion**: how words come in (pop, drop, spin, glitch, drip...), how they move while they
  show (float, bounce, wave, shake, flicker...), how they leave, plus tilt, curve, glow and size.
- **3D or flat.** In 3D the lines have depth and fly toward you; flat keeps them on the screen.
- **One key to turn lyrics off** when you just want to hear the song.
- **A settings panel over your game.** Everything fits on one screen, with a live preview.
- **Free.** The lyrics come from [LRCLIB](https://lrclib.net), with no account and no API key.

![The settings panel](docs/panel.png)

## Get it

For Windows 10 and 11.

1. Download **Overlyric.exe** from [Releases](../../releases/latest).
2. Double-click it. If Windows says "Windows protected your PC", click **More info**, then **Run anyway** (the app
   isn't signed, that's all). The first time, it sets itself up in about 20 seconds and puts Overlyric on your
   desktop and in the Start menu.
3. Play a song in the Spotify app or YouTube Music in your browser. The lyrics appear. Press **Insert** for the
   settings.

To remove it: Windows Settings > Apps > Installed apps > Overlyric > Uninstall.

For games, pick **Borderless window** or **Windowed** in the game's video settings. No window can draw over
exclusive fullscreen.

## Keys

| Key | What it does |
|---|---|
| **Insert** | Open or close the settings (Ctrl+Shift+L if another app uses Insert) |
| **Home** | Lyrics off / on (Ctrl+Shift+K if another app uses Home) |
| Tray icon | Settings, Lyrics on/off, Quit |

The settings are also at http://127.0.0.1:8765/ in your browser while Overlyric runs.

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

The overlay starts the lyrics app (`companion\lyrics_companion.py`) by itself. To build the release files, run
`py -3 build_share.py`. It makes `share\Overlyric.zip` (about 170 MB, with its own Python and Electron inside) and
`share\Overlyric.exe`, the one-click download: that zip wrapped in a small setup program (`installer\Overlyric.cs`)
built with the C# compiler that comes with Windows.

| Folder | What's in it |
|---|---|
| `companion` | The lyrics app (Python): finds the song, gets timed lyrics, serves the settings and the stage |
| `companion/web` | The stage that draws the words, and the settings panel |
| `overlay` | The see-through window (Electron) |
| `installer` | The one-click Overlyric.exe: unpacks the app, adds shortcuts and an uninstall entry |

## Credits

Lyrics from [LRCLIB](https://lrclib.net). Built with [Electron](https://www.electronjs.org/) and Python
([winrt](https://github.com/pywinrt/pywinrt), [SoundCard](https://github.com/bastibe/SoundCard), NumPy).
Not affiliated with Spotify, YouTube or any game.

## License

[MIT](LICENSE)
