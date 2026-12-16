#!/usr/bin/env python3
"""Build and install the Overlyric HUD mod for Deadlock (UI only, for normal matches).

    py -3 build_hud_mod.py --bridge-url https://YOUR-SITE.netlify.app/
    py -3 build_hud_mod.py                 (reuses the saved bridge URL)

Steps: decompile the game's current latest_news layout, add one include that loads
our lyrics layer, compile everything with `modlock panorama compile`, and copy the
archive to game/citadel/addons/pakNN_dir.vpk. It never overwrites an addon that is
not this mod. Re-run it after every Deadlock update.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
BUILD = HERE / "build"
CONFIG = HERE / "config.json"
DEFAULT_GAME = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Deadlock")
MARK = "panorama/scripts/deadlock_lyrics/"
INCLUDE = '<include src="file://{resources}/scripts/deadlock_lyrics/boot.js" />'


def find_deadlock() -> Path:
    if (DEFAULT_GAME / "game" / "citadel").is_dir():
        return DEFAULT_GAME
    vdf = Path(r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf")
    if vdf.exists():
        for lib in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "replace")):
            game = Path(lib.replace("\\\\", "\\")) / "steamapps" / "common" / "Deadlock"
            if (game / "game" / "citadel").is_dir():
                return game
    sys.exit("Could not find Deadlock. Pass --game \"<Deadlock folder>\".")


def vpk_names(path: Path):
    """The file names inside a VPK directory file."""
    with open(path, "rb") as f:
        sig, ver, tree = struct.unpack("<III", f.read(12))
        if sig != 0x55AA1234:
            return
        f.read(16 if ver == 2 else 0)
        data = f.read(tree)
    i = 0

    def s() -> str:
        nonlocal i
        j = data.index(b"\0", i)
        out = data[i:j].decode("utf-8", "replace")
        i = j + 1
        return out

    while ext := s():
        while folder := s():
            while name := s():
                preload = struct.unpack("<H", data[i + 4:i + 6])[0]
                i += 18 + preload
                yield f"{folder}/{name}.{ext}"


def patch_layout(xml: str) -> str:
    """Add our boot script to the layout's <scripts>, or add a <scripts> right after <root>."""
    if INCLUDE in xml:
        return xml
    if "<scripts>" in xml:
        return xml.replace("<scripts>", "<scripts>\n\t\t" + INCLUDE, 1)
    return re.sub(r"<root>", "<root>\n\t<scripts>\n\t\t" + INCLUDE + "\n\t</scripts>", xml, count=1)


def modlock(*args: str) -> str:
    exe = shutil.which("modlock") or str(Path.home() / "AppData/Local/Programs/modlock/modlock.exe")
    done = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        sys.exit(f"modlock {' '.join(args[:2])} failed:\n{done.stderr or done.stdout}")
    return done.stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bridge-url", help="the https address of web/index.html, e.g. https://my-site.netlify.app/")
    ap.add_argument("--game", type=Path, help="the Deadlock folder (found automatically)")
    ap.add_argument("--slot", type=int, default=32, help="addon slot: game/citadel/addons/pakNN_dir.vpk (32)")
    ap.add_argument("--no-install", action="store_true", help="build only")
    args = ap.parse_args()

    saved = json.loads(CONFIG.read_text("utf-8")) if CONFIG.exists() else {}
    url = args.bridge_url or saved.get("bridge_url")
    if not url or not url.startswith("https://"):
        sys.exit("Give the bridge page address: --bridge-url https://YOUR-SITE.netlify.app/ (Deadlock only opens https).")
    CONFIG.write_text(json.dumps({**saved, "bridge_url": url}, indent=1), "utf-8")

    game = args.game or find_deadlock()
    citadel = game / "game" / "citadel"

    # 1. The game's own latest_news layout, plus our include.
    xml = modlock("panorama", "decompile", "--archive", str(citadel / "pak01_dir.vpk"), "panorama/layout/latest_news.vxml_c")
    if "<root>" not in xml:
        sys.exit("latest_news did not decompile to a layout; the game may have changed.")

    # 2. Assemble the addon's sources.
    out = BUILD / "deadlock_lyrics"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(SRC, out)
    (out / "panorama/layout/latest_news.xml").write_text(patch_layout(xml), "utf-8")
    script = out / "panorama/scripts/deadlock_lyrics/lyrics.js"
    script.write_text(script.read_text("utf-8").replace("__BRIDGE_URL__", url), "utf-8")

    # 3. Compile.
    archive = BUILD / "deadlock_lyrics.vpk"
    archive.unlink(missing_ok=True)
    modlock("panorama", "compile", str(out), "--output", str(archive), "--addon", "deadlock_lyrics")
    names = list(vpk_names(archive))
    assert any(n.startswith(MARK) for n in names), "compiled archive is missing our scripts"
    print(f"built {archive} ({len(names)} files)")
    if args.no_install:
        return

    # 4. Install, never over someone else's addon.
    target = citadel / "addons" / f"pak{args.slot:02d}_dir.vpk"
    if target.exists() and not any(n.startswith(MARK) for n in vpk_names(target)):
        sys.exit(f"{target.name} is another mod. Pick a free slot with --slot NN.")
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(archive, target)
    print(f"installed {target}")
    print("Start Deadlock normally (not through modlock dev). Re-run this after every Deadlock update.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-check"]:
        assert INCLUDE in patch_layout("<root>\n\t<Panel />\n</root>")
        assert patch_layout("<root><scripts><include src='x' /></scripts></root>").count("<scripts>") == 1
        assert patch_layout(patch_layout("<root></root>")).count(INCLUDE) == 1
        print("patch ok")
    else:
        main()
