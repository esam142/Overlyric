"""Guess where Deadlock's camera looks and where your hero walks, from your own
mouse movement and W/A/S/D, so the screen overlay can pin words in the world.

Reads only: raw mouse movement (as counts), whether W/A/S/D are held, whether the
cursor is showing, and Deadlock's mouse sensitivity and field of view from its
settings files. Only while Deadlock is the window in front. Never touches the
game, its memory or its files beyond reading those settings. Nothing is stored or
sent anywhere but the overlay on this PC.
"""
from __future__ import annotations

import ctypes
import math
import re
import threading
import time
from ctypes import wintypes
from pathlib import Path

KEYS = {"w": 0x57, "a": 0x41, "s": 0x53, "d": 0x44}  # shortcut: default binds only; read user_keys if someone remaps
WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x00000100
HWND_MESSAGE = -3


def steam_dir() -> Path:
    """Steam's folder as Steam itself registers it (not everyone installs it in the default place)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return Path(r"C:\Program Files (x86)\Steam")


def deadlock_mouse(steam: Path | None = None) -> dict:
    """Turn per mouse count, pitch direction and FOV from the newest Steam account's Deadlock settings."""
    out = {"yaw": 0.044, "pitch": 0.044, "inverted": False, "fov": 90.0}
    steam = steam or steam_dir()
    files = sorted(steam.glob("userdata/*/1422450/remote/user_convars.vcfg"), key=lambda p: p.stat().st_mtime)
    if not files:
        return out
    text = files[-1].read_text("utf-8", "replace")

    def num(name: str, default: float) -> float:
        m = re.search(rf'"{name}"\s+"([-0-9.]+)"', text)
        return float(m.group(1)) if m else default

    sens = num("sensitivity", 1.0)
    # Deadlock turns twice as far per count as CS2: 0.044 degrees at sensitivity 1 (m_yaw 0.022 x 2).
    out["yaw"] = 2 * num("m_yaw", 0.022) * sens
    out["pitch"] = 2 * num("m_pitch", 0.022) * sens
    out["inverted"] = bool(re.search(r'"citadel_camera_pitch_inverted"\s+"(true|1)"', text))
    out["fov"] = num("citadel_camera_hero_fov", 90.0)
    return out


class View:
    """The guessed camera: yaw (right +), pitch (up +), hero x/z on the ground, in game units."""

    def __init__(self):
        self.yaw = 0.0
        self.pitch = 0.0
        self.x = 0.0
        self.z = 0.0

    def step(self, dx: int, dy: int, keys: set, dt: float, mouse: dict, speed: float, turn: float) -> None:
        self.yaw = (self.yaw + dx * mouse["yaw"] * turn) % 360
        flip = 1 if mouse["inverted"] else -1
        self.pitch = max(-89.0, min(89.0, self.pitch + flip * dy * mouse["pitch"] * turn))
        fwd = ("w" in keys) - ("s" in keys)
        side = ("d" in keys) - ("a" in keys)
        if fwd or side:
            n = math.hypot(fwd, side)
            y = math.radians(self.yaw)
            # Forward at yaw 0 is -z, right is +x (the overlay's 3D axes).
            self.x += (fwd * math.sin(y) + side * math.cos(y)) / n * speed * dt
            self.z += (-fwd * math.cos(y) + side * math.sin(y)) / n * speed * dt


class RawMouse(threading.Thread):
    """Adds up raw mouse counts from every mouse, even while another window has focus."""

    def __init__(self):
        super().__init__(daemon=True)
        self.dx = 0
        self.dy = 0
        self.lock = threading.Lock()
        self.ok = False

    def take(self) -> tuple[int, int]:
        with self.lock:
            out = (self.dx, self.dy)
            self.dx = self.dy = 0
        return out

    def run(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
                                           ctypes.POINTER(wintypes.UINT), wintypes.UINT]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                        ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]

        class RAWINPUTHEADER(ctypes.Structure):
            _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                        ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]

        class RAWMOUSE(ctypes.Structure):  # the button union is a ULONG, so ctypes pads after usFlags like C does
            _fields_ = [("usFlags", wintypes.USHORT), ("ulButtons", wintypes.ULONG), ("ulRawButtons", wintypes.ULONG),
                        ("lLastX", wintypes.LONG), ("lLastY", wintypes.LONG), ("ulExtraInformation", wintypes.ULONG)]

        class RAWINPUT(ctypes.Structure):
            _fields_ = [("header", RAWINPUTHEADER), ("mouse", RAWMOUSE)]

        # A hidden message-only window receives the movement; the built-in STATIC class needs no window procedure.
        hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, wintypes.HWND(HWND_MESSAGE), None, None, None)
        device = RAWINPUTDEVICE(1, 2, RIDEV_INPUTSINK, hwnd)  # generic desktop, mouse
        if not hwnd or not user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)):
            return
        self.ok = True
        msg = wintypes.MSG()
        data = RAWINPUT()
        header = ctypes.sizeof(RAWINPUTHEADER)
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_INPUT:
                size = wintypes.UINT(ctypes.sizeof(data))
                got = user32.GetRawInputData(msg.lParam, RID_INPUT, ctypes.byref(data), ctypes.byref(size), header)
                if got not in (0, 0xFFFFFFFF) and data.header.dwType == 0 and not data.mouse.usFlags & 1:  # relative only
                    with self.lock:
                        self.dx += data.mouse.lLastX
                        self.dy += data.mouse.lLastY
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))  # default handling frees the raw input


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", wintypes.HANDLE),
                ("ptScreenPos", wintypes.POINT)]


def cursor_hidden() -> bool:
    info = CURSORINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetCursorInfo(ctypes.byref(info)):
        return False
    return not info.flags & 1 or not info.hCursor


class MenuWatch:
    """Guesses whether Deadlock's Esc menu is open, for the overlay's SONG LYRICS entry in it. Opens when Esc is
    pressed while you play (cursor hidden) and the cursor shows right after. Closes on Esc, a click outside the entry,
    the cursor hiding or leaving the game, and comes back if you left from the menu (to the lyrics settings, say).
    Reads Esc, the left button and the cursor only while Deadlock is in front."""

    # Where the entry sits, as screen fractions (x0, y0, x1, y1): clicks here keep the menu open. See stage.css #menu.
    ZONE = (0.0, 0.87, 0.3, 0.95)

    def __init__(self, focus):
        self.focus = focus
        self.open = False
        self._esc = self._click = self._away = False
        self._armed: float | None = None  # when Esc was pressed while playing

    def step(self, esc: bool, click: bool, at: tuple[float, float], hidden: bool, focus: bool, now: float) -> None:
        esc_edge, click_edge = esc and not self._esc, click and not self._click
        self._esc, self._click = esc, click
        if not focus:
            self._away |= self.open
            self.open, self._armed = False, None
        elif self._away:
            self._away, self.open = False, not hidden
        elif self.open:
            x0, y0, x1, y1 = self.ZONE
            outside = not (x0 <= at[0] <= x1 and y0 <= at[1] <= y1)
            self.open = not (esc_edge or hidden or (click_edge and outside))
        elif esc_edge and hidden:
            self._armed = now
        elif self._armed is not None and not hidden:
            self.open, self._armed = now - self._armed < 0.6, None

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        user32 = ctypes.windll.user32
        point = wintypes.POINT()
        while True:
            time.sleep(1 / 60)
            if not self.focus():
                self.step(False, False, (0, 0), False, False, time.monotonic())
                continue
            user32.GetCursorPos(ctypes.byref(point))
            at = (point.x / user32.GetSystemMetrics(0), point.y / user32.GetSystemMetrics(1))
            self.step(bool(user32.GetAsyncKeyState(0x1B) & 0x8000), bool(user32.GetAsyncKeyState(0x01) & 0x8000),
                      at, cursor_hidden(), True, time.monotonic())


class Tracker:
    """Runs the guess 120 times a second. focus() says whether Deadlock is in front;
    tune() gives (walk speed in units/s, turn match as a factor)."""

    def __init__(self, focus, tune):
        self.focus = focus
        self.tune = tune
        self.view = View()
        self.mouse = deadlock_mouse()
        self.raw = RawMouse()
        self.seq = 0
        self.active = False
        self.menus_hide_cursor = False  # learned: once the game hides the cursor, a showing cursor means a menu

    def start(self) -> None:
        self.raw.start()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        last = time.perf_counter()
        user32 = ctypes.windll.user32
        while True:
            time.sleep(1 / 120)
            now = time.perf_counter()
            dt, last = min(now - last, 0.1), now
            dx, dy = self.raw.take()
            hidden = cursor_hidden()
            self.menus_hide_cursor |= hidden and self.focus()
            self.active = self.focus() and (hidden or not self.menus_hide_cursor)
            if not self.active:
                continue
            keys = {k for k, vk in KEYS.items() if user32.GetAsyncKeyState(vk) & 0x8000}
            speed, turn = self.tune()
            self.view.step(dx, dy, keys, dt, self.mouse, speed, turn)
            self.seq += 1

    def snapshot(self) -> dict:
        v = self.view
        return {"seq": self.seq, "on": self.active, "yaw": round(v.yaw, 3), "pitch": round(v.pitch, 3),
                "x": round(v.x, 2), "z": round(v.z, 2), "fov": self.mouse["fov"]}


if __name__ == "__main__":
    # Self-check of the guess: a quarter turn right, then walking forward goes +x.
    m = {"yaw": 0.044, "pitch": 0.044, "inverted": False}
    v = View()
    v.step(round(90 / 0.044), 0, set(), 0, m, 300, 1)
    assert abs(v.yaw - 90) < 0.05, v.yaw
    v.step(0, 0, {"w"}, 1, m, 300, 1)
    assert abs(v.x - 300) < 1 and abs(v.z) < 1, (v.x, v.z)
    v.step(0, 10_000, set(), 0, m, 300, 1)
    assert v.pitch == -89.0, v.pitch  # mouse toward you looks down, stops at the limit
    v2 = View()
    v2.step(0, 0, {"w", "d"}, 1, m, 300, 1)
    assert abs(math.hypot(v2.x, v2.z) - 300) < 1, (v2.x, v2.z)  # diagonal is not faster

    # Esc menu guess: (esc, click, cursor at, cursor hidden, Deadlock in front, time) per tick.
    w = MenuWatch(focus=None)
    mid, entry = (0.5, 0.5), (0.1, 0.91)
    w.step(True, False, mid, True, True, 0.0)
    w.step(False, False, mid, False, True, 0.1)
    assert w.open  # Esc while playing, then the cursor showed
    w.step(False, True, entry, False, True, 0.2)
    assert w.open  # a click on our entry keeps it
    w.step(False, False, entry, False, False, 0.3)
    w.step(False, False, entry, False, True, 5.0)
    assert w.open  # back from the lyrics settings to the still-open menu
    w.step(False, True, mid, False, True, 5.1)
    assert not w.open  # a click on the game's own SETTINGS etc. leaves the menu
    w.step(False, False, mid, True, True, 6.0)
    w.step(True, False, mid, True, True, 7.0)
    w.step(True, False, mid, True, True, 8.0)
    w.step(False, False, mid, False, True, 8.1)
    assert not w.open  # cursor showed too long after Esc (the shop, not the menu)
    w.step(True, False, mid, False, True, 9.0)
    assert not w.open  # Esc while a menu already shows the cursor (closing the shop)
    w.step(False, False, mid, True, True, 9.1)
    w.step(True, False, mid, True, True, 9.2)
    w.step(True, False, mid, False, True, 9.25)
    w.step(True, False, mid, False, True, 9.3)
    assert w.open  # holding Esc doesn't flip it back
    w.step(False, False, mid, False, True, 9.4)
    w.step(True, False, mid, False, True, 9.5)
    assert not w.open  # Esc again closes it
    print("view ok", deadlock_mouse())
