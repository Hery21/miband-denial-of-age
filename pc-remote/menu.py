"""The menu on the band: one line at a time, with previous, play and next.

An item is a dictionary with a "name" and one of:
  "keys":   keys to press together, such as ["ctrl", "s"]
  "run":    a program to start, such as ["firefox", "https://claude.ai"]
  "system": "lock", "sleep", "restart" or "shutdown"
  "menu":   a list of more items
  "direct": keys for the band's buttons, such as {"previous": ["pageup"], "next": ["pagedown"]}. Without "play", play
            goes back to the menu. With it, closing the band's music screen does.
"confirm": true asks first.
"""
KINDS = ("keys", "run", "system", "menu", "direct")

DEFAULT = [
    {"name": "Media", "direct": {"previous": ["previoussong"], "play": ["playpause"], "next": ["nextsong"]}},
    {"name": "Slides", "direct": {"previous": ["pageup"], "next": ["pagedown"]}},
    {"name": "Lock", "system": "lock"},
    {"name": "Mute", "keys": ["mute"]},
    {"name": "Power", "menu": [
        {"name": "Sleep", "system": "sleep", "confirm": True},
        {"name": "Restart", "system": "restart", "confirm": True},
        {"name": "Shut down", "system": "shutdown", "confirm": True},
    ]},
]


def check(items, known_keys):
    """Raises ValueError with a helpful text if the menu has a mistake."""
    if not isinstance(items, list) or not items:
        raise ValueError("The menu needs a list of items.")
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"]:
            raise ValueError(f"This item needs a name: {item}")
        kinds = [kind for kind in KINDS if kind in item]
        if len(kinds) != 1:
            raise ValueError(f'"{item["name"]}" needs exactly one of: {", ".join(KINDS)}')
        kind, value = kinds[0], item[kinds[0]]
        if kind == "menu":
            check(value, known_keys)
        elif kind == "system":
            if value not in ("lock", "sleep", "restart", "shutdown"):
                raise ValueError(f'"{item["name"]}": unknown system action {value}')
        elif kind == "direct" and (not isinstance(value, dict) or not value or set(value) - {"previous", "play", "next"}):
            raise ValueError(f'"{item["name"]}": direct takes previous, play and next')
        else:
            for words in value.values() if kind == "direct" else [value]:
                if not isinstance(words, list) or not words or not all(isinstance(word, str) for word in words):
                    raise ValueError(f'"{item["name"]}" needs a list of words, such as ["ctrl", "s"]')
                unknown = [word for word in words if word not in known_keys] if kind != "run" else []
                if unknown:
                    raise ValueError(f'"{item["name"]}": unknown keys {", ".join(unknown)}')


class Menu:
    def __init__(self, items):
        self.items = items
        self.reset()

    def reset(self):
        self.path = [(self.items, 0)]
        self.direct = None
        self.asking = False
        self.note = ""

    @property
    def item(self):
        """The item shown. None is the way back, which comes before a submenu's first item."""
        items, index = self.path[-1]
        return items[index] if index >= 0 else None

    def screen(self):
        """(title, detail)"""
        if self.direct:
            return self.direct["name"], "Close: menu" if "play" in self.direct["direct"] else "Play: menu"
        if self.item is None:
            return "< Back", ""
        if self.asking:
            return self.item["name"] + "?", "Play: yes"
        items, index = self.path[-1]
        if self.note or len(items) == 1:
            return self.item["name"], self.note
        # The band shows one item at a time, so say what "next" leads to.
        following = items[index + 1]["name"] if index + 1 < len(items) else "< Back" if len(self.path) > 1 else items[0]["name"]
        return self.item["name"], f"{index + 1}/{len(items)}, next: {following}"

    def press(self, button):
        """Returns what to do now, as (kind, value), or None."""
        self.note = ""
        if button in ("volumeup", "volumedown"):
            return "keys", [button]
        if button == "open":
            # The band's screen also goes dark by itself, so only a mode without another way out ends here.
            if self.direct and "play" in self.direct["direct"]:
                self.reset()
            self.asking = False
            return None
        if self.direct:
            keys = self.direct["direct"].get(button)
            if keys:
                return "keys", keys
            if button == "play":
                self.direct = None
            return None
        if button in ("previous", "next"):
            if self.asking:
                self.asking = False
                return None
            items, index = self.path[-1]
            first = 0 if len(self.path) == 1 else -1
            count = len(items) - first
            step = 1 if button == "next" else -1
            self.path[-1] = (items, (index - first + step) % count + first)
            return None
        return self.choose() if button == "play" else None

    def choose(self):
        item = self.item
        if item is None:
            self.path.pop()
        elif "menu" in item:
            self.path.append((item["menu"], 0))
        elif "direct" in item:
            self.direct = item
        elif item.get("confirm") and not self.asking:
            self.asking = True
        else:
            self.asking = False
            kind = next(kind for kind in KINDS if kind in item)
            return kind, item[kind]
        return None
