"""What the Mi Band 5 says and understands over Bluetooth. No Bluetooth in here, only bytes.

The facts come from Gadgetbridge (https://codeberg.org/Freeyourgadget/Gadgetbridge); none of its code is used.
"""
import struct

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

UUID = "{:08x}-0000-3512-2118-0009af100700"
AUTH = UUID.format(0x09)
EVENTS = UUID.format(0x10)
CHUNKED = UUID.format(0x20)

ASK_FOR_CHALLENGE = bytes([0x82, 0x00, 0x02, 0x01, 0x00])

BUTTONS = {0: "play", 1: "play", 3: "next", 4: "previous", 5: "volumeup", 6: "volumedown", 0xE0: "open", 0xE1: "close"}


def challenge_from(reply):
    """The 16 random bytes to encrypt, or None if this is another message."""
    if len(reply) >= 19 and reply[0] == 0x10 and reply[1] & 0x0F == 2 and reply[2] == 1:
        return bytes(reply[3:19])
    return None


def answer_to(challenge, key):
    # The band's protocol asks for ECB. It is one block of random bytes.
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return bytes([0x83, 0x00]) + encryptor.update(challenge) + encryptor.finalize()


def login_result(reply):
    """True or False, or None if this is another message."""
    if len(reply) >= 3 and reply[0] == 0x10 and reply[1] & 0x0F == 3:
        return reply[2] == 1
    return None


def button_from(event):
    """One of BUTTONS' names, or None for other events."""
    return BUTTONS.get(event[1]) if len(event) >= 2 and event[0] == 0xFE else None


def shorten(text, size):
    """At most `size` bytes of UTF-8, without cutting a character in two."""
    return text.replace("\0", "").encode()[:size].decode(errors="ignore")


def music_screen(title, detail, playing=False):
    """Fills the band's music screen with our own words."""
    flags, texts = 0x01, b""  # State is always sent.
    for flag, text in ((0x02, detail), (0x08, title)):
        if text:
            flags |= flag
            texts += shorten(text, 80).encode() + b"\0"
    return struct.pack("<BBBH", flags, playing, 0, 0) + texts


def chunks(data, kind=3):
    """Splits a message for CHUNKED. 17 bytes at a time fit every connection."""
    parts = [data[i:i + 17] for i in range(0, len(data), 17)]
    result = []
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        flags = (0x80 if last else 0) | (0x40 if (last and i == 0) or (not last and i > 0) else 0)
        result.append(bytes([0, flags | kind, i & 0xFF]) + part)
    return result
