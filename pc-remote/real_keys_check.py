"""Presses real keys on this computer and checks that the system sees them. For CI: on Linux it needs root."""
import ctypes
import os
import struct
import sys
import time
from pathlib import Path

from computer import KEYS, WINDOWS, Computer

pc = Computer()
if WINDOWS:
    state = ctypes.windll.user32.GetAsyncKeyState
    for name in ("shift", "pagedown", "volumeup"):
        state(KEYS[name][1])
        pc.keyboard.send(name, True)
        time.sleep(0.1)
        down = bool(state(KEYS[name][1]) & 0x8000)
        pc.keyboard.send(name, False)
        time.sleep(0.1)
        up = not state(KEYS[name][1]) & 0x8000
        print(name, down, up)
        if not (down and up):
            sys.exit(f"{name} was not seen")
else:
    name_file = next(p for p in Path("/sys/class/input").glob("event*/device/name") if "Mi Band remote" in p.read_text())
    events = os.open(f"/dev/input/{name_file.parts[4]}", os.O_RDONLY | os.O_NONBLOCK)
    for keys in (["pagedown"], ["ctrl", "s"], ["playpause"]):
        assert pc.do("keys", keys) == "Done"
        time.sleep(0.1)
        data = os.read(events, 24 * 64)
        seen = [(code, value) for _, _, kind, code, value in struct.iter_unpack("llHHi", data) if kind == 1]
        codes = [KEYS[key][0] for key in keys]
        print(keys, seen)
        assert seen == [(c, 1) for c in codes] + [(c, 0) for c in reversed(codes)]
print("Real keys work")
