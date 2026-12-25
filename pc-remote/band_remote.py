#!/usr/bin/env python3
"""Control this computer from the music screen of a Mi Band 5.

  band_remote.py try      try the menu here, without the band
  band_remote.py menu     write the menu to a file, to change it
  band_remote.py setup    save the band's key
  band_remote.py          connect and go
"""
import argparse
import asyncio
import getpass
import json
import os
import re
import sys
from pathlib import Path

import band_protocol as protocol
from computer import KEYS, Computer
from menu import DEFAULT, Menu, check

HOME = Path.home() / ".miband-remote"
CONFIG = HOME / "config.json"
MENU = HOME / "menu.json"
NAME = "Mi Smart Band 5"


class WrongKey(Exception):
    pass


async def serve(client, key, menu, computer, say=print):
    """Logs in to a connected band, then follows its buttons until it disconnects."""
    messages = asyncio.Queue()
    await client.start_notify(protocol.AUTH, lambda _, data: messages.put_nowait(bytes(data)))
    await client.write_gatt_char(protocol.AUTH, protocol.ASK_FOR_CHALLENGE)
    while True:
        reply = await asyncio.wait_for(messages.get(), 10)
        challenge, result = protocol.challenge_from(reply), protocol.login_result(reply)
        if challenge:
            await client.write_gatt_char(protocol.AUTH, protocol.answer_to(challenge, key))
        elif result is False:
            raise WrongKey
        elif result:
            break

    buttons = asyncio.Queue()
    await client.start_notify(protocol.EVENTS, lambda _, data: buttons.put_nowait(protocol.button_from(bytes(data))))
    say("Ready. Open the music screen on the band.")
    while client.is_connected:
        try:
            button = await asyncio.wait_for(buttons.get(), 2)
        except asyncio.TimeoutError:
            continue  # Only to look whether the band is still there.
        if button is None or button == "close":
            continue
        action = menu.press(button)
        if action:
            menu.note = await asyncio.to_thread(computer.do, *action)
        if button == "open":
            await asyncio.sleep(0.15)  # The band ignores what comes sooner.
        title, detail = menu.screen()
        say(f"{button}: {title} ({detail})")
        for chunk in protocol.chunks(protocol.music_screen(title, detail)):
            await client.write_gatt_char(protocol.CHUNKED, chunk)


async def find(address):
    from bleak import BleakScanner
    from bleak.backends.device import BLEDevice
    if sys.platform == "linux" and address:
        # A band that is connected to this computer already does not show up in a scan. BlueZ knows it by its path.
        adapters = sorted(path.name for path in Path("/sys/class/bluetooth").glob("hci?"))
        path = f"/org/bluez/{(adapters or ['hci0'])[0]}/dev_{address.replace(':', '_')}"
        return BLEDevice(address, NAME, {"path": path})
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=15)
    return await BleakScanner.find_device_by_name(NAME, timeout=15)


async def run(config, items):
    from bleak import BleakClient
    from bleak.exc import BleakError
    computer = Computer()
    problem = None
    while True:
        try:
            device = await find(config["address"])
            if device:
                async with BleakClient(device) as client:
                    problem = None
                    print("Connected. Logging in.")
                    await serve(client, bytes.fromhex(config["key"]), Menu(items), computer)
                print("The band disconnected.")
            text = "Looking for the band. If it is connected to a phone, turn off Bluetooth there."
        except WrongKey:
            sys.exit("The band refused the key. Get it again and run setup.")
        except (BleakError, OSError, asyncio.TimeoutError) as error:
            text = f"Can't reach the band, trying again: {error or type(error).__name__}"
        if text != problem:
            print(text)
            problem = text
        await asyncio.sleep(5)


def load_menu():
    if not MENU.exists():
        return DEFAULT
    try:
        items = json.loads(MENU.read_text(encoding="utf-8"))
        check(items, KEYS)
        return items
    except ValueError as error:
        sys.exit(f"{MENU}: {error}")


def save_private(path, text):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(text)


def setup():
    address = input("The band's Bluetooth address, or Enter to find it by name: ").strip().upper().replace("-", ":")
    if address and not re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", address):
        sys.exit("An address looks like AA:BB:CC:DD:EE:FF.")
    if sys.platform == "linux" and not address:
        sys.exit("On Linux the address is needed. This shows it: bluetoothctl devices")
    key = getpass.getpass("The band's key, 32 characters (it stays hidden): ").strip().lower().removeprefix("0x")
    if not re.fullmatch(r"[0-9a-f]{32}", key):
        sys.exit("A key has 32 characters, 0 to 9 and a to f. Nothing was saved.")
    save_private(CONFIG, json.dumps({"address": address, "key": key}))
    print("Saved.")


def write_menu():
    if not MENU.exists():
        save_private(MENU, json.dumps(DEFAULT, indent=2))
    print(f"Edit {MENU}, then start the remote again.")


def try_out():
    """The same menu in the terminal. It shows what would be done, but does nothing."""
    menu = Menu(load_menu())
    names = {"p": "previous", "": "play", "n": "next", "+": "volumeup", "-": "volumedown", "o": "open"}
    print("p previous, Enter play, n next, + and - volume, o reopen the screen, q quit. Nothing is really done.")
    while True:
        title, detail = menu.screen()
        print(f"\n  [ {title} ]  {detail}")
        try:
            typed = input("> ").strip().lower()
        except EOFError:
            return
        if typed == "q":
            return
        action = menu.press(names[typed]) if typed in names else None
        if action:
            print(f"  Would do: {action[0]} {action[1]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["run", "setup", "menu", "try"], default="run")
    command = parser.parse_args().command
    if command == "setup":
        setup()
    elif command == "menu":
        write_menu()
    elif command == "try":
        try_out()
    elif not CONFIG.exists():
        sys.exit("Run setup first, or try to see the menu without the band.")
    else:
        try:
            asyncio.run(run(json.loads(CONFIG.read_text(encoding="utf-8")), load_menu()))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
