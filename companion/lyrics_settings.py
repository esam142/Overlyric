"""Look and motion settings shared by the control panel, the screen overlay
and the HUD mod. One list of fields: the panel builds its
controls from it, and every value that comes back is checked against it."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

# (key, label, kind, default, options or (lo, hi), group, help)
# Choice options are (value, label). "where" says which outputs use it.
FIELDS: list[dict] = [
    # The panel draws this one as the big ON/OFF button at the top, not in a group.
    dict(key="on", label="Lyrics on", kind="bool", default=True, group="Look"),
    # Look
    dict(key="palette", label="Colors", kind="choice", default="neon", group="Look", options=[
        ("neon", "Neon pop"), ("candy", "Candy"), ("sunset", "Sunset"), ("ice", "Ice"), ("toxic", "Toxic"),
        ("zombie", "Zombie"), ("blood", "Blood moon"), ("fire", "Inferno"), ("vapor", "Vaporwave"),
        ("matrix", "Matrix"), ("sakura", "Sakura"), ("galaxy", "Galaxy"), ("ocean", "Deep sea"),
        ("arcade", "Arcade"), ("pastel", "Pastel"), ("rainbow", "Rainbow"), ("mono", "White only"),
        ("custom", "My colors")]),
    dict(key="colors", label="My colors", kind="colors",
         default=["#FF2E97", "#00E5FF", "#B8FF1F", "#FFE135", "#A259FF"], group="Look"),
    dict(key="plain_color", label="Other words", kind="color", default="#FFFFFF", group="Look"),
    dict(key="accent", label="Colored words", kind="choice", default="last", group="Look", options=[
        ("last", "Last word"), ("all", "Every word"), ("random", "Random words"), ("none", "None, all white")]),
    dict(key="accent_size", label="Colored word size", kind="range", default=160, range=(100, 250),
         unit="%", group="Look"),
    dict(key="glow", label="Glow", kind="range", default=55, range=(0, 100), unit="%", group="Look",
         where=["overlay", "hud"]),
    dict(key="shadow", label="Solid shadow", kind="bool", default=True, group="Look"),
    dict(key="font", label="Font", kind="choice", default="bold", group="Look", where=["overlay"], options=[
        ("bold", "Bold"), ("wide", "Wide"), ("impact", "Poster"), ("sport", "Sport"), ("serif", "Serif"),
        ("rounded", "Rounded"), ("comic", "Comic"), ("mono", "Typewriter"), ("marker", "Marker"),
        ("script", "Script"), ("horror", "Horror"), ("retro", "Retro"), ("stencil", "Stencil")]),
    dict(key="opacity", label="Word opacity", kind="range", default=100, range=(30, 100), unit="%", group="Look",
         where=["overlay"]),
    dict(key="size", label="Size", kind="range", default=100, range=(50, 200), unit="%", group="Look"),
    dict(key="case", label="Letters", kind="choice", default="as_is", group="Look", where=["overlay", "hud"],
         options=[("as_is", "As sung"), ("upper", "CAPITALS"), ("lower", "lowercase")]),
    # Motion
    dict(key="reveal", label="Words appear", kind="choice", default="sung", group="Motion", options=[
        ("sung", "In time with the singer"), ("word", "Word by word, fast"), ("letter", "Letter by letter"),
        ("line", "Whole line at once")]),
    dict(key="enter", label="Coming in", kind="choice", default="twist", group="Motion", options=[
        ("twist", "Twist in"), ("pop", "Pop"), ("drop", "Drop and bounce"), ("rise", "Rise up"),
        ("slide", "Slide"), ("spin", "Spin"), ("zoom", "Slam"), ("glitch", "Glitch"), ("drip", "Drip")]),
    dict(key="drift", label="Lines move", kind="choice", default="toward", group="Motion", where=["overlay"], options=[
        ("toward", "Come toward me"), ("past", "Rush past me"), ("away", "Drift away"), ("swirl", "Swirl"),
        ("none", "Stay still")]),
    dict(key="drift_power", label="Movement strength", kind="range", default=100, range=(20, 200), unit="%",
         group="Motion", where=["overlay"]),
    dict(key="idle", label="While showing", kind="choice", default="float", group="Motion", options=[
        ("float", "Float"), ("bounce", "Jump"), ("wave", "Wave"), ("sway", "Sway"), ("pulse", "Pulse"),
        ("jelly", "Jelly"), ("shake", "Shake"), ("flicker", "Flicker"), ("none", "Still")]),
    dict(key="exit", label="Going out", kind="choice", default="twist", group="Motion", options=[
        ("twist", "Twist out"), ("fade", "Fade"), ("fall", "Fall"), ("rise", "Fly up"),
        ("scatter", "Scatter"), ("shrink", "Shrink"), ("blur", "Blur away")]),
    dict(key="leave", label="Leaving", kind="choice", default="word", group="Motion", options=[
        ("word", "Word by word"), ("line", "Whole line at once")]),
    dict(key="voice_gate", label="Wait for the singer (listens to the music)", kind="bool", default=True,
         group="Motion", where=["overlay"]),
    dict(key="adapt", label="Speed up for fast lyrics", kind="bool", default=True, group="Motion", where=["overlay"]),
    dict(key="sync", label="Lyrics timing (+ shows earlier)", kind="range", default=0, range=(-1500, 1500),
         unit=" ms", group="Motion"),
    dict(key="speed", label="Animation speed", kind="range", default=100, range=(50, 200), unit="%",
         group="Motion"),
    # Layout
    dict(key="place", label="Where", kind="choice", default="scatter", group="Layout", options=[
        ("scatter", "All around"), ("hero", "Around my hero"), ("top", "Top"), ("center", "Middle"),
        ("bottom", "Bottom, karaoke")]),
    dict(key="tilt", label="Sideways tilt", kind="range", default=50, range=(0, 100), unit="%", group="Layout"),
    dict(key="curve", label="Curve", kind="range", default=50, range=(0, 100), unit="%", group="Layout"),
    dict(key="next_line", label="When the next line comes", kind="choice", default="replace", group="Layout",
         where=["overlay"], options=[("replace", "Old line leaves right away"), ("stack", "Old lines stay a while")]),
    dict(key="lines", label="Lines on screen", kind="range", default=3, range=(1, 4), group="Layout"),
    dict(key="stay", label="Line stays", kind="range", default=8, range=(2, 15), unit="s", group="Layout"),
    dict(key="clear_center", label="Keep the crosshair clear", kind="bool", default=True, group="Layout",
         where=["overlay", "hud"]),
    dict(key="pill", label="Now playing bar", kind="bool", default=True, group="Layout"),
    # Outputs
    dict(key="only_in_game", label="Show lyrics only while Deadlock is in front", kind="bool", default=False,
         group="Screen overlay", where=["overlay"]),
    dict(key="space", label="Overlay words", kind="choice", default="world", group="Screen overlay",
         where=["overlay"], options=[("world", "3D, stay put in the world"), ("flat", "Flat on the screen")]),
    dict(key="ahead", label="3D: how far ahead words appear", kind="range", default=1100, range=(400, 2500),
         unit=" units", group="Screen overlay", where=["overlay"]),
    dict(key="walk_speed", label="3D: walk speed", kind="range", default=300, range=(100, 800), unit=" units/s",
         group="Screen overlay", where=["overlay"]),
    dict(key="turn_match", label="3D: turn match", kind="range", default=100, range=(50, 200), unit="%",
         group="Screen overlay", where=["overlay"]),
]

PALETTES = {
    "neon": ["#FF2E97", "#00E5FF", "#B8FF1F", "#FFE135", "#A259FF"],
    "candy": ["#FF7AC6", "#7AF5FF", "#FFD36E", "#B79CFF", "#7CFFB2"],
    "sunset": ["#FF5E3A", "#FF9F1C", "#FFD23F", "#EE4266", "#C86BFA"],
    "ice": ["#7DF9FF", "#4D9DE0", "#E0FBFC", "#9381FF", "#3BCEAC"],
    "toxic": ["#B8FF1F", "#39FF14", "#E4FF1A", "#00F5D4", "#9EF01A"],
    "zombie": ["#7CFF4F", "#C6FF3D", "#3DFF9A", "#E0182D", "#9EF01A"],
    "blood": ["#FF1E1E", "#B00020", "#FF5A5F", "#FF8A00", "#D1003F"],
    "fire": ["#FF3D00", "#FF9100", "#FFD600", "#FF1744", "#FF6D00"],
    "vapor": ["#FF71CE", "#01CDFE", "#05FFA1", "#B967FF", "#FFFB96"],
    "matrix": ["#00FF41", "#39FF14", "#A6FFB0", "#00C853", "#CCFF90"],
    "sakura": ["#FFB7C5", "#FF8FAB", "#FFC8DD", "#C77DFF", "#F7AEF8"],
    "galaxy": ["#7B2FF7", "#F107A3", "#00D4FF", "#C77DFF", "#4D6BFF"],
    "ocean": ["#00B4D8", "#48CAE4", "#0077B6", "#90E0EF", "#00F5D4"],
    "arcade": ["#FFE135", "#FF2E97", "#00E5FF", "#39FF14", "#FF7A00"],
    "pastel": ["#FFADAD", "#FFD6A5", "#FDFFB6", "#CAFFBF", "#A0C4FF", "#BDB2FF"],
    "rainbow": ["#FF3B3B", "#FF9F1C", "#FFE135", "#3BFF6B", "#00E5FF", "#4D6BFF", "#C04DFF"],
    "mono": ["#FFFFFF"],
}

# Styles: one click sets the whole look and motion; size, opacity, timing and placement extras stay yours.
# Every style keeps "In time with the singer", so the words always come with the song.
_STYLE = dict(palette="neon", accent="last", accent_size=160, glow=55, shadow=True, font="bold", case="as_is",
              plain_color="#FFFFFF", reveal="sung", enter="twist", idle="float", exit="twist", leave="word",
              drift="toward", place="scatter", tilt=50, curve=50, speed=100)
PRESETS = {name: {**_STYLE, **look} for name, look in {
    "Like the video": dict(glow=35),
    "Neon party": dict(accent="all", accent_size=120, glow=90, shadow=False, enter="pop", idle="pulse",
                       exit="shrink", tilt=40, curve=60),
    "Zombie": dict(palette="zombie", font="horror", case="upper", accent="all", accent_size=130, glow=70,
                   plain_color="#E3F5D0", enter="drip", idle="shake", exit="fall", tilt=90, curve=35),
    "Blood moon": dict(palette="blood", font="serif", accent_size=170, glow=65, plain_color="#F2E6E6",
                       enter="drip", idle="flicker", exit="blur", drift="away"),
    "Inferno": dict(palette="fire", font="impact", case="upper", accent="all", accent_size=125, glow=85,
                    enter="zoom", idle="pulse", exit="rise", drift="past"),
    "Vaporwave": dict(palette="vapor", font="wide", case="upper", accent="random", glow=60, enter="slide",
                      idle="wave", exit="blur", tilt=30, curve=70, drift="swirl"),
    "Matrix": dict(palette="matrix", font="mono", case="lower", accent="all", accent_size=110, glow=50,
                   shadow=False, plain_color="#C8FFD4", enter="glitch", idle="flicker", exit="blur", tilt=20,
                   curve=0, drift="none"),
    "Sakura": dict(palette="sakura", font="script", accent_size=150, glow=45, enter="pop", exit="scatter",
                   drift="away", curve=70),
    "Galaxy": dict(palette="galaxy", font="sport", case="upper", accent="all", accent_size=120, glow=80,
                   enter="spin", exit="blur", drift="swirl"),
    "Arcade": dict(palette="arcade", font="retro", case="upper", accent="random", glow=40, enter="pop",
                   idle="bounce", exit="shrink", tilt=25, curve=20),
    "Graffiti": dict(palette="rainbow", font="marker", accent="all", accent_size=120, glow=30, enter="slide",
                     idle="sway", exit="scatter", tilt=70, curve=60),
    "Jumpy": dict(palette="candy", font="rounded", enter="drop", idle="bounce", exit="fall", tilt=30, curve=40),
    "Ice cold": dict(palette="ice", font="sport", case="upper", glow=70, enter="rise", idle="sway", exit="blur",
                     drift="away"),
    "Karaoke": dict(palette="ice", glow=40, enter="rise", idle="none", exit="fade", leave="line", place="bottom",
                    tilt=0, curve=0, drift="none"),
    "Chaos": dict(palette="rainbow", font="impact", accent="all", accent_size=130, glow=70, enter="glitch",
                  idle="shake", exit="scatter", tilt=100, curve=100, drift="swirl", speed=130),
    "Clean": dict(palette="mono", accent="none", glow=0, font="serif", enter="rise", idle="none", exit="fade",
                  leave="line", place="top", tilt=0, curve=0, drift="none"),
}.items()}

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
BY_KEY = {f["key"]: f for f in FIELDS}
DEFAULTS = {f["key"]: f["default"] for f in FIELDS}


def clean(raw: dict, base: dict | None = None) -> dict:
    """Return base (defaults if None) updated with every valid value in raw; others are ignored."""
    out = dict(DEFAULTS if base is None else base)
    for key, value in (raw or {}).items():
        field = BY_KEY.get(key)
        if field is None:
            continue
        kind = field["kind"]
        if kind == "choice" and value in [v for v, _ in field["options"]]:
            out[key] = value
        elif kind == "range" and isinstance(value, (int, float)) and not isinstance(value, bool):
            lo, hi = field["range"]
            out[key] = max(lo, min(hi, round(value)))
        elif kind == "bool" and isinstance(value, bool):
            out[key] = value
        elif kind == "colors" and isinstance(value, list) and 1 <= len(value) <= 8 \
                and all(isinstance(c, str) and _HEX.match(c) for c in value):
            out[key] = [c.upper() for c in value]
        elif kind == "color" and isinstance(value, str) and _HEX.match(value):
            out[key] = value.upper()
    return out


def colors_for(settings: dict) -> list[str]:
    """The line colors the outputs cycle through."""
    if settings["palette"] == "custom":
        return settings["colors"]
    return PALETTES[settings["palette"]]


def schema() -> dict:
    """What the control panel needs to draw itself."""
    fields = []
    for f in FIELDS:
        item = {k: v for k, v in f.items() if k != "options"}
        if "options" in f:
            item["options"] = [{"value": v, "label": label} for v, label in f["options"]]
        fields.append(item)
    return {"fields": fields, "palettes": PALETTES, "defaults": DEFAULTS, "presets": PRESETS}


class Store:
    """Settings saved as JSON, with a revision number the outputs watch."""

    def __init__(self, path: Path):
        self.path = path
        self.rev = int(time.time())  # new on every start, so open pages reload the look after a restart
        try:
            self.values = clean(json.loads(path.read_text("utf-8")))
        except (OSError, ValueError):
            self.values = dict(DEFAULTS)

    def update(self, raw: dict, reset: bool = False) -> dict:
        self.values = clean(raw, None if reset else self.values)
        self.rev += 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.values, indent=1), "utf-8")
        os.replace(temp, self.path)
        return self.values

    def feed(self) -> dict:
        """The part of every /now answer that carries the look."""
        return {"srev": self.rev, "settings": self.values, "colors": colors_for(self.values)}


if __name__ == "__main__":  # self-check: python lyrics_settings.py
    assert clean({})["palette"] == "neon"
    assert clean({"size": 999, "enter": "nope", "shadow": "yes"})["size"] == 200
    assert clean({"enter": "nope"})["enter"] == "twist" and clean({"shadow": "yes"})["shadow"] is True
    assert clean({"colors": ["#ff0000", "#00ff00"]})["colors"] == ["#FF0000", "#00FF00"]
    assert clean({"colors": ["red"]})["colors"] == DEFAULTS["colors"]
    assert clean({"bogus": 1}) == DEFAULTS
    assert clean({"on": False})["on"] is False and clean({"on": 0})["on"] is True
    assert clean({"plain_color": "#abcdef"})["plain_color"] == "#ABCDEF" and clean({"plain_color": "red"}) == DEFAULTS
    for name, style in PRESETS.items():  # every style value must be a real option, or the click would half-apply
        assert clean(style) == {**DEFAULTS, **{k: v.upper() if k == "plain_color" else v for k, v in style.items()}}, name
    choices = [v for v, _ in BY_KEY["palette"]["options"]]
    assert set(choices) - {"custom"} == set(PALETTES), "every palette needs its colors"
    assert colors_for(clean({"palette": "custom", "colors": ["#123456"]})) == ["#123456"]
    print("settings ok")
