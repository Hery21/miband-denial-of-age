"""Presses keys, starts programs, and locks or turns off this computer, on Linux and Windows."""
import ctypes
import struct
import subprocess
import sys
import time

WINDOWS = sys.platform == "win32"

# Name: (Linux key code, Windows virtual key)
KEYS = {
    "playpause": (164, 0xB3), "nextsong": (163, 0xB0), "previoussong": (165, 0xB1),
    "mute": (113, 0xAD), "volumedown": (114, 0xAE), "volumeup": (115, 0xAF),
    "pageup": (104, 0x21), "pagedown": (109, 0x22), "home": (102, 0x24), "end": (107, 0x23),
    "left": (105, 0x25), "up": (103, 0x26), "right": (106, 0x27), "down": (108, 0x28),
    "enter": (28, 0x0D), "esc": (1, 0x1B), "space": (57, 0x20), "tab": (15, 0x09),
    "ctrl": (29, 0x11), "shift": (42, 0x10), "alt": (56, 0x12), "super": (125, 0x5B),
}
KEYS.update({f"f{n}": (58 + n if n <= 10 else 76 + n, 0x6F + n) for n in range(1, 13)})
KEYS.update({str(n): (n + 1 if n else 11, 0x30 + n) for n in range(10)})
for first, row in ((16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm")):
    KEYS.update({letter: (first + i, ord(letter.upper())) for i, letter in enumerate(row)})

EXTENDED = {"pageup", "pagedown", "home", "end", "left", "up", "right", "down", "super"}

SYSTEM = {
    "lock": ["rundll32.exe", "user32.dll,LockWorkStation"] if WINDOWS else ["loginctl", "lock-session"],
    "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"] if WINDOWS else ["systemctl", "suspend"],
    "restart": ["shutdown", "/r", "/t", "0"] if WINDOWS else ["systemctl", "reboot"],
    "shutdown": ["shutdown", "/s", "/t", "0"] if WINDOWS else ["systemctl", "poweroff"],
}


class LinuxKeyboard:
    """A keyboard made with the kernel's uinput, so it works on X11 and Wayland alike."""

    def __init__(self):
        import fcntl
        try:
            self.device = open("/dev/uinput", "wb", buffering=0)
        except OSError as error:
            raise SystemExit(f"Can't press keys: {error}\nSee \"Let it press keys\" in pc-remote/README.md.") from None
        set_event_type, set_key, create = 0x40045564, 0x40045565, 0x5501
        fcntl.ioctl(self.device, set_event_type, 1)
        for code, _ in KEYS.values():
            fcntl.ioctl(self.device, set_key, code)
        self.device.write(struct.pack("80sHHHHI256i", b"Mi Band remote", 3, 0x1, 0x1, 1, 0, *[0] * 256))
        fcntl.ioctl(self.device, create)
        time.sleep(0.5)  # The desktop needs a moment to notice it.

    def send(self, name, down):
        for kind, code, value in ((1, KEYS[name][0], int(down)), (0, 0, 0)):
            self.device.write(struct.pack("llHHi", 0, 0, kind, code, value))


class WindowsKeyboard:
    def send(self, name, down):
        flags = (1 if name in EXTENDED else 0) | (0 if down else 2)
        ctypes.windll.user32.keybd_event(KEYS[name][1], 0, flags, 0)


class Computer:
    def __init__(self):
        self.keyboard = WindowsKeyboard() if WINDOWS else LinuxKeyboard()

    def do(self, kind, value):
        """Returns a short note for the band."""
        try:
            if kind == "keys":
                for name in value:
                    self.keyboard.send(name, True)
                time.sleep(0.03)
                for name in reversed(value):
                    self.keyboard.send(name, False)
            else:
                subprocess.Popen(SYSTEM[value] if kind == "system" else value, stdin=subprocess.DEVNULL)
            return "Done"
        except OSError as error:
            print(f"Failed: {error}")
            return "Failed"
