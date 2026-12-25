import asyncio
import json
import struct
import unittest
from unittest import mock

import band_protocol as protocol
import band_remote
import computer
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from menu import DEFAULT, Menu, check

KEY = bytes(range(16))


class FakeBand:
    """Behaves as the band does: checks the login, sends presses, and puts the chunks of its screen together."""

    def __init__(self, presses, key=KEY):
        self.presses, self.key = presses, key
        self.is_connected = True
        self.listeners, self.screens, self.data = {}, [], b""

    async def start_notify(self, uuid, listener):
        self.listeners[uuid] = listener
        if uuid == protocol.EVENTS:
            asyncio.create_task(self.press_all())

    async def press_all(self):
        self.listeners[protocol.EVENTS](None, bytearray([0x0E]))  # Something else, now and then.
        for press in self.presses:
            self.listeners[protocol.EVENTS](None, bytearray([0xFE, press]))
        await asyncio.sleep(0.4)
        self.is_connected = False

    async def write_gatt_char(self, uuid, data):
        if uuid == protocol.AUTH:
            challenge = b"0123456789abcdef"
            if data == bytes.fromhex("8200020100"):
                reply = bytes([0x10, 0x82, 0x01]) + challenge
            else:
                encryptor = Cipher(algorithms.AES(self.key), modes.ECB()).encryptor()
                reply = bytes([0x10, 0x83, 0x01 if data == b"\x83\0" + encryptor.update(challenge) else 0x08])
            self.listeners[uuid](None, bytearray(reply))
        else:
            assert len(data) <= 20 and data[1] & 0x0F == 3
            self.data += data[3:]
            if data[1] & 0x80:
                flags, *_ = struct.unpack("<BBBH", self.data[:5])
                texts = self.data[5:].decode().split("\0")
                self.screens.append((texts[1] if flags & 2 else texts[0], texts[0] if flags & 2 else ""))
                self.data = b""


class RemoteTest(unittest.TestCase):
    def serve(self, presses, items=DEFAULT, key=KEY):
        band, pc = FakeBand(presses), mock.Mock()
        pc.do.return_value = "Done"
        asyncio.run(band_remote.serve(band, key, Menu(items), pc, say=lambda text: None))
        return band.screens, [call.args for call in pc.do.call_args_list]

    def test_from_login_to_locking(self):
        screens, done = self.serve([0xE0, 3, 3, 0])
        self.assertEqual(screens, [("Media", "1/5, next: Slides"), ("Slides", "2/5, next: Lock"),
                                   ("Lock", "3/5, next: Mute"), ("Lock", "Done")])
        self.assertEqual(done, [("system", "lock")])

    def test_wrong_key_is_refused(self):
        with self.assertRaises(band_remote.WrongKey):
            self.serve([], key=bytes(16))

    def test_aes_as_in_the_standard(self):
        # FIPS 197, appendix C.1
        answer = protocol.answer_to(bytes.fromhex("00112233445566778899aabbccddeeff"), KEY)
        self.assertEqual(answer.hex(), "8300" + "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_chunk_marks(self):
        self.assertEqual([c[:3].hex() for c in protocol.chunks(bytes(10))], ["00c300"])
        self.assertEqual([c[:3].hex() for c in protocol.chunks(bytes(40))], ["000300", "004301", "008302"])
        self.assertEqual(b"".join(c[3:] for c in protocol.chunks(bytes(range(40)))), bytes(range(40)))

    def test_long_words_are_cut_between_characters(self):
        self.assertEqual(protocol.shorten("月" * 40, 80), "月" * 26)


class MenuTest(unittest.TestCase):
    def press(self, menu, *buttons):
        return [action for action in map(menu.press, buttons) if action]

    def test_submenu_confirmation_and_way_back(self):
        menu = Menu(DEFAULT)
        self.press(menu, "previous", "play")
        self.assertEqual(menu.screen(), ("Sleep", "1/3, next: Restart"))
        self.assertEqual(self.press(menu, "play"), [])
        self.assertEqual(menu.screen(), ("Sleep?", "Play: yes"))
        self.press(menu, "next")  # No.
        self.assertEqual(menu.screen()[0], "Sleep")
        self.assertEqual(self.press(menu, "play", "play"), [("system", "sleep")])
        self.press(menu, "previous")
        self.assertEqual(menu.screen()[0], "< Back")
        self.press(menu, "previous")
        self.assertEqual(menu.screen(), ("Shut down", "3/3, next: < Back"))
        self.press(menu, "next", "play")
        self.assertEqual(menu.screen()[0], "Power")

    def test_reopening_the_screen_never_confirms(self):
        menu = Menu(DEFAULT)
        self.press(menu, "previous", "play", "play", "open")
        self.assertEqual(menu.screen()[0], "Sleep")

    def test_slides_stay_when_the_screen_goes_dark(self):
        menu = Menu(DEFAULT)
        self.press(menu, "next", "play")
        self.assertEqual(self.press(menu, "next", "open", "previous"), [("keys", ["pagedown"]), ("keys", ["pageup"])])
        self.press(menu, "play")
        self.assertEqual(menu.screen()[0], "Slides")
        self.assertEqual(self.press(menu, "next"), [])

    def test_media_ends_when_the_screen_is_reopened(self):
        menu = Menu(DEFAULT)
        self.press(menu, "play")
        self.assertEqual(self.press(menu, "play", "volumeup"), [("keys", ["playpause"]), ("keys", ["volumeup"])])
        self.press(menu, "open")
        self.assertEqual(self.press(menu, "next"), [])

    def test_mistakes_in_the_menu_are_explained(self):
        check(json.loads(json.dumps(DEFAULT)), computer.KEYS)
        for items, text in [
            ([], "list of items"), ([{"keys": ["a"]}], "needs a name"), ([{"name": "A"}], "exactly one"),
            ([{"name": "A", "keys": ["hyper"]}], "unknown keys hyper"), ([{"name": "A", "run": "firefox"}], "list of words"),
            ([{"name": "A", "system": "explode"}], "unknown system"), ([{"name": "A", "direct": {"up": ["a"]}}], "direct takes"),
            ([{"name": "A", "menu": [{"name": "B"}]}], '"B"'),
        ]:
            with self.assertRaisesRegex(ValueError, text):
                check(items, computer.KEYS)


class ComputerTest(unittest.TestCase):
    def test_keys_go_down_and_up_in_order(self):
        pc = computer.Computer.__new__(computer.Computer)
        pc.keyboard = mock.Mock()
        self.assertEqual(pc.do("keys", ["ctrl", "s"]), "Done")
        self.assertEqual([c.args for c in pc.keyboard.send.call_args_list],
                         [("ctrl", True), ("s", True), ("s", False), ("ctrl", False)])

    def test_a_missing_program_is_reported(self):
        pc = computer.Computer.__new__(computer.Computer)
        with mock.patch("builtins.print"):
            self.assertEqual(pc.do("run", ["no-such-program-here"]), "Failed")

    def test_key_codes(self):
        # Against linux/input-event-codes.h and Microsoft's list.
        for name, codes in {"f10": (68, 0x79), "f11": (87, 0x7A), "f12": (88, 0x7B), "0": (11, 0x30), "1": (2, 0x31),
                            "9": (10, 0x39), "p": (25, 0x50), "l": (38, 0x4C), "m": (50, 0x4D)}.items():
            self.assertEqual(computer.KEYS[name], codes, name)


if __name__ == "__main__":
    unittest.main()
