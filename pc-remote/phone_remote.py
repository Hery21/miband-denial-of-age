#!/usr/bin/env python3
"""A remote for this computer, on the phone: the album cover, and every feature in one list.

  phone_remote.py             start, and show a code to scan
  phone_remote.py --new-code  lock out every phone that has the old code
"""
import argparse
import hashlib
import hmac
import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from band_remote import HOME, load_menu, save_private
from computer import Computer
from menu import KINDS
from now_playing import image_type, now_playing

CODE = HOME / "phone-code"
PAGE = Path(__file__).with_name("phone.html")
MEDIA = {"previous": "previoussong", "play": "playpause", "next": "nextsong",
         "mute": "mute", "volumedown": "volumedown", "volumeup": "volumeup"}
POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src blob: https:; "
          "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def outline(items):
    """The menu for the phone: names and kinds only, not what they run."""
    result = []
    for item in items:
        kind = next(kind for kind in KINDS if kind in item)
        entry = {"name": item["name"], "kind": kind, "confirm": bool(item.get("confirm"))}
        if kind == "menu":
            entry["items"] = outline(item["menu"])
        if kind == "direct":
            entry["buttons"] = [button for button in ("previous", "play", "next") if button in item["direct"]]
            # These are the big buttons already.
            entry["is_media"] = item["direct"].get("play") == ["playpause"]
        result.append(entry)
    return result


def action_for(request, items):
    """(kind, value) for a request from the phone. It can only name what is in the menu. Raises LookupError or TypeError."""
    if "media" in request:
        return "keys", [MEDIA[request["media"]]]
    path = request["path"]
    if not path or not all(type(place) is int and place >= 0 for place in path):
        raise LookupError
    for place in path[:-1]:
        items = items[place]["menu"]
    item = items[path[-1]]
    if "direct" in item:
        return "keys", item["direct"][request["button"]]
    kind = next(kind for kind in KINDS if kind in item)
    if kind == "menu":
        raise LookupError
    return kind, item[kind]


class Remote:
    """What all requests share."""

    def __init__(self, code, items, computer, ask=now_playing):
        self.code, self.items, self.computer, self.ask = code, items, computer, ask
        self.lock = threading.Lock()
        self.asked, self.song = 0.0, None

    def playing(self):
        with self.lock:
            if self.song is None or time.monotonic() - self.asked > 1:
                self.song, self.asked = self.ask(), time.monotonic()
            return self.song

    def state(self):
        song = dict(self.playing())
        cover = song.pop("cover")
        song["cover_id"] = hashlib.sha256(cover).hexdigest()[:16] if cover else None
        return {"computer": socket.gethostname(), "song": song, "menu": outline(self.items)}

    def do(self, request):
        kind, value = action_for(request, self.items)
        with self.lock:
            self.asked = 0.0  # Ask again, because the song may change.
            return self.computer.do(kind, value)


class Handler(BaseHTTPRequestHandler):
    remote = None
    timeout = 15

    def reply(self, status, kind="application/json", body=b"{}"):
        self.send_response(status)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Content-Security-Policy", POLICY)):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def may(self):
        """A header, not a cookie or an address, so that no other web page can send it."""
        given = self.headers.get("Authorization", "")
        if hmac.compare_digest(given.encode(), f"Bearer {self.remote.code}".encode()):
            return True
        self.reply(401)
        return False

    def do_GET(self):
        if self.path == "/":
            return self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
        if self.path not in ("/state", "/cover"):
            return self.reply(404)
        if not self.may():
            return None
        if self.path == "/state":
            return self.reply(200, body=json.dumps(self.remote.state()).encode())
        cover = self.remote.playing()["cover"]
        return self.reply(200, image_type(cover), cover) if cover else self.reply(404)

    def do_POST(self):
        if self.path != "/do":
            return self.reply(404)
        if not self.may():
            return None
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1000:
                raise ValueError
            note = self.remote.do(json.loads(self.rfile.read(length)))
        except (LookupError, TypeError, ValueError):
            return self.reply(400)
        return self.reply(200, body=json.dumps({"note": note}).encode())

    def log_message(self, *args):
        pass


def code(new=False):
    if new or not CODE.exists():
        save_private(CODE, secrets.token_urlsafe(18))
    return CODE.read_text(encoding="utf-8")


def own_address():
    """This computer's address in the home network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--address", default=own_address(), help="this computer's address, if the one found is wrong")
    parser.add_argument("--new-code", action="store_true")
    args = parser.parse_args()
    Handler.remote = Remote(code(args.new_code), load_menu(), Computer())
    server = ThreadingHTTPServer((args.address, args.port), Handler)
    # After the "#", so that the code is never sent as part of an address.
    link = f"http://{args.address}:{args.port}/#{Handler.remote.code}"
    try:
        import segno
        segno.make(link).terminal(compact=True)
    except ImportError:
        pass
    print(f"Scan this with the iPhone's camera, on the same Wi-Fi, or open:\n{link}\n"
          "Whoever has this code can control this computer. Stop with Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
