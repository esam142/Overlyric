"""Build the friend pack: share/Overlyric/, share/Overlyric.zip and the one-click share/Overlyric.exe.

Friends unzip it and double-click "Overlyric.exe". Nothing to install: it carries
its own copy of the overlay (Electron) and of Python with the few packages the lyrics
app uses. None of your settings, lyrics cache or logs go in.

Run with the Python that runs the lyrics app:  py -3 build_share.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SHARE = ROOT / "share"
OUT = SHARE / "Overlyric"
VERSION = "1.1.1"
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
ELECTRON = ROOT / "overlay" / "node_modules" / "electron" / "dist"
PY = Path(sys.base_prefix)
# What the lyrics app imports from outside the standard library; their own needs are added below.
PACKAGES = ["winrt-runtime", "winrt-Windows.Foundation", "winrt-Windows.Foundation.Collections",
            "winrt-Windows.Media.Control", "winrt-Windows.Storage.Streams", "SoundCard", "numpy"]
COMPANION = ["lyrics_companion.py", "lyrics_settings.py", "voice_gate.py"]
LIB_SKIP = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "__pycache__"}

README = """Overlyric
=========

The song you play (Spotify app, or YouTube Music in a browser) shows up as animated
neon lyrics, word by word in time with the singer, over your desktop or any game.

Start
1. Unzip this folder anywhere you like.
2. Double-click "Overlyric.exe". If Windows says "Windows protected your PC",
   click "More info" then "Run anyway" (the app isn't signed, that's all).
3. Play a song. The lyrics show over whatever you're doing.
4. For games: pick Borderless window (or Windowed) in the game's video settings.
   Nothing can draw over exclusive fullscreen.

Keys
  Insert  open or close the settings: 16 styles (Neon party, Zombie, Vaporwave...),
          17 color sets or your own, fonts, motion, size, timing
  Home    lyrics off / on, when you just want to hear the song
  If another app already uses a key: Ctrl+Shift+L for settings, Ctrl+Shift+K for on/off.
  The tray icon by the clock has the same, plus Quit.

Safe for online games
  It is a normal see-through window on top. It never touches any game's files or
  memory and injects nothing.
  To time words it listens to your speakers' sound in memory.
  Nothing is saved or sent anywhere. The only website it talks to is lrclib.net, for
  the lyrics. Your settings are saved in %LOCALAPPDATA%\\overlyric.

Some songs have no timed lyrics on lrclib.net: then nothing shows for that song.
"""


def copy_electron() -> None:
    def skip(folder: str, names: list[str]) -> set[str]:
        here = Path(folder)
        if here.name == "locales":
            return {n for n in names if n != "en-US.pak"}
        if here == ELECTRON / "resources":
            return {"default_app.asar"}  # Electron's demo app; ours goes in resources/app
        return set()

    shutil.copytree(ELECTRON, OUT, ignore=skip)
    (OUT / "electron.exe").rename(OUT / "Overlyric.exe")  # not named electron.exe = runs as a packaged app
    app = OUT / "resources" / "app"
    app.mkdir()
    for name in ("main.js", "icon.png"):
        shutil.copy2(ROOT / "overlay" / name, app / name)
    (app / "package.json").write_text(json.dumps(
        {"name": "overlyric", "productName": "Overlyric", "version": VERSION, "main": "main.js"}, indent=1))


def make_icon() -> Path:
    """icon.ico (16 to 256 px) for the shortcuts, the Apps list, the app exe and the one-click exe."""
    ico = OUT / "icon.ico"
    shutil.copy2(ROOT / "overlay" / "icon.ico", ico)
    set_exe_icon(OUT / "Overlyric.exe", ico)
    return ico


def set_exe_icon(exe: Path, ico: Path) -> None:
    """Swap Electron's atom icon in the app exe for ours (what rcedit does), with Windows' own resource API."""
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    RT_ICON, RT_GROUP_ICON = 3, 14
    k.LoadLibraryExW.restype = ctypes.c_void_p
    k.BeginUpdateResourceW.restype = ctypes.c_void_p
    name_of = lambda p: p if p >> 16 == 0 else ctypes.wstring_at(p)  # a number id, or a text name
    names_cb = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    lang_cb = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ushort,
                                 ctypes.c_void_p)
    as_res = lambda v: ctypes.c_void_p(v) if isinstance(v, int) else ctypes.c_wchar_p(v)

    mod = k.LoadLibraryExW(str(exe), None, 0x2)  # as data only, nothing runs
    if not mod:
        raise ctypes.WinError(ctypes.get_last_error())
    found: dict[int, list] = {RT_ICON: [], RT_GROUP_ICON: []}
    for kind in found:
        k.EnumResourceNamesW(ctypes.c_void_p(mod), ctypes.c_void_p(kind),
                             names_cb(lambda m, t, n, _, kind=kind: found[kind].append(name_of(n)) or 1), None)
    group, langs = found[RT_GROUP_ICON][0], []
    k.EnumResourceLanguagesW(ctypes.c_void_p(mod), ctypes.c_void_p(RT_GROUP_ICON), as_res(group),
                             lang_cb(lambda m, t, n, lang, _: langs.append(lang) or 1), None)
    k.FreeLibrary(ctypes.c_void_p(mod))

    data = ico.read_bytes()
    count = struct.unpack("<HHH", data[:6])[2]
    entries = [struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i]) for i in range(count)]
    h = k.BeginUpdateResourceW(str(exe), False)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())

    def put(kind, name, blob):
        buf = ctypes.create_string_buffer(blob, len(blob)) if blob else None
        if not k.UpdateResourceW(ctypes.c_void_p(h), ctypes.c_void_p(kind), as_res(name), ctypes.c_ushort(langs[0]),
                                 buf, len(blob or b"")):
            raise ctypes.WinError(ctypes.get_last_error())

    for old in found[RT_ICON]:
        put(RT_ICON, old, None)  # drop the atom images
    group_dir = struct.pack("<HHH", 0, 1, count)
    for i, (w, ht, colors, _, planes, bits, size, offset) in enumerate(entries, start=1):
        put(RT_ICON, i, data[offset:offset + size])
        group_dir += struct.pack("<BBBBHHIH", w, ht, colors, 0, planes or 1, bits or 32, size, i)
    put(RT_GROUP_ICON, group, group_dir)
    if not k.EndUpdateResourceW(ctypes.c_void_p(h), False):
        raise ctypes.WinError(ctypes.get_last_error())


def make_launcher(zip_path: Path) -> Path:
    """Overlyric.exe: the zip inside installer/Overlyric.cs, built with the C# compiler every Windows has."""
    build_id = hashlib.sha256(zip_path.read_bytes()).hexdigest()[:16]
    stamp = SHARE / "build_id.cs"
    stamp.write_text(f'static class Build {{ public const string Id = "{build_id}"; public const string Version = "{VERSION}"; }}\n')
    exe = SHARE / "Overlyric.exe"
    refs = ["System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll", "System.Windows.Forms.dll",
            "System.Core.dll", "Microsoft.CSharp.dll"]
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/optimize+", "/platform:x64", f"/out:{exe}",
                    f"/win32icon:{OUT / 'icon.ico'}", f"/resource:{zip_path},app.zip", *[f"/r:{r}" for r in refs],
                    str(ROOT / "installer" / "Overlyric.cs"), str(stamp)], check=True)
    return exe


def copy_companion() -> None:
    dest = OUT / "companion"
    dest.mkdir()
    for name in COMPANION:
        shutil.copy2(ROOT / "companion" / name, dest / name)
    shutil.copytree(ROOT / "companion" / "web", dest / "web")


def closure(names: list[str]) -> list[metadata.Distribution]:
    """The packages and everything they need (extras left out)."""
    seen: dict[str, metadata.Distribution] = {}
    todo = list(names)
    while todo:
        try:
            dist = metadata.distribution(todo.pop())
        except metadata.PackageNotFoundError:
            continue  # optional need that isn't installed here, so the app runs without it
        key = dist.metadata["Name"].lower().replace("_", "-").replace(".", "-")
        if key in seen:
            continue
        seen[key] = dist
        for req in dist.requires or []:
            if "extra ==" not in req:
                todo.append(re.match(r"[A-Za-z0-9._-]+", req).group())
    return list(seen.values())


def copy_python() -> None:
    dest = OUT / "python"
    dest.mkdir()
    for f in PY.glob("*"):
        if f.is_file() and f.suffix in {".exe", ".dll"} or f.name == "LICENSE.txt":
            shutil.copy2(f, dest / f.name)
    shutil.copytree(PY / "DLLs", dest / "DLLs", ignore=shutil.ignore_patterns("tk*", "tcl*", "_tkinter*"))
    shutil.copytree(PY / "Lib", dest / "Lib", ignore=lambda folder, names: LIB_SKIP & set(names))
    site = dest / "Lib" / "site-packages"
    for dist in closure(PACKAGES):
        base = Path(dist.locate_file("")).resolve()
        for f in dist.files or []:
            src = Path(dist.locate_file(f)).resolve()
            if "__pycache__" in src.parts or not src.is_file() or not src.is_relative_to(base):
                continue  # scripts outside site-packages aren't needed
            out = site / src.relative_to(base)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, out)
        print(f"  {dist.metadata['Name']} {dist.version}")


def check() -> None:
    """Nothing of yours in the pack, and the packed Python can run the lyrics app on its own."""
    home = str(Path.home())
    marks = [home, home.replace("\\", "/"), home.replace("\\", "\\\\")]
    for f in OUT.rglob("*"):
        assert f.name not in {"settings.json", "config.json", "companion.log"} and "lyrics-cache" not in f.parts, f
        text_file = f.suffix in {".py", ".js", ".html", ".css", ".json", ".txt"} or f.parent.name.endswith(".dist-info")
        if f.is_file() and text_file and "Lib" not in f.relative_to(OUT).parts[:2]:
            body = f.read_text("utf-8", "replace")
            assert not any(m in body for m in marks), f"personal path in {f}"
    for f in (OUT / "python" / "Lib" / "site-packages").glob("*.dist-info/**/*"):
        assert f.is_dir() or not any(m in f.read_text("utf-8", "replace") for m in marks), f"personal path in {f}"
    python = OUT / "python" / "python.exe"
    probe = ("import sys, lyrics_companion, soundcard, numpy;"
             "from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager;"
             "assert all(p.startswith(sys.prefix) for p in sys.path[1:] if p), sys.path; print('pack python ok')")
    subprocess.run([str(python), "-s", "-E", "-c", probe], cwd=OUT / "companion", check=True)
    subprocess.run([str(python), "-s", "-E", "lyrics_companion.py", "--self-check"], cwd=OUT / "companion", check=True)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)  # only ever this script's own output
    SHARE.mkdir(exist_ok=True)
    print("overlay..."); copy_electron()
    print("lyrics app..."); copy_companion()
    print("python and packages..."); copy_python()
    (OUT / "README.txt").write_text(README, "utf-8")
    make_icon()
    check()
    zip_path = shutil.make_archive(str(SHARE / "Overlyric"), "zip", SHARE, OUT.name)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print("one-click exe..."); exe = make_launcher(Path(zip_path))
    print(f"done: {OUT} ({size / 2**20:.0f} MB), zip {Path(zip_path).stat().st_size / 2**20:.0f} MB, "
          f"{exe.name} {exe.stat().st_size / 2**20:.0f} MB")


if __name__ == "__main__":
    main()
