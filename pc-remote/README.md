# PC remote

Control Ubuntu or Windows 10 in two ways, with the same menu. They can run at the same time.

- [From the iPhone](#from-the-iphone): the album cover, and every feature in a list. Needs no key for the band.
- [From the band](#from-the-band): its music screen, over Bluetooth.

## Install

Needs Python 3.10 or newer, on Windows 3.11.

```bash
cd pc-remote
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

On Windows, and use `.venv\Scripts\python` for `.venv/bin/python` everywhere below:

```powershell
cd pc-remote
py -m venv .venv; .venv\Scripts\pip install -r requirements.txt
```

### Let it press keys (Ubuntu only, once)

```bash
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/70-miband-remote.rules
echo uinput | sudo tee /etc/modules-load.d/miband-remote.conf
```

Then restart the computer. This lets every program that you start press keys, not only this one. To undo it, delete both files.

## From the iPhone

**Status:** tested in an emulated iPhone, with a stand-in music player on Linux. Not yet tried with a real iPhone, or with
music playing on Windows.

```bash
.venv/bin/python phone_remote.py
```

Scan the code that it shows with the iPhone's camera, on the same Wi-Fi. In Safari, Share and Add to Home Screen makes it an
app. If the page does not open, allow Python in the firewall: on Windows for private networks, on Ubuntu with
`sudo ufw allow from 192.168.0.0/16 to any port 8790 proto tcp` if you use ufw.

- **Whoever has the code can control the computer.** `phone_remote.py --new-code` locks out every phone that has the old one.
- The page can only do what is in the menu. It cannot run anything else.
- The connection is not encrypted, so use it on your own Wi-Fi only, never on a public one. Over a VPN such as Tailscale it is
  encrypted: start it with `--address` and the computer's address there.
- The cover and title come from any player that tells the system about them, such as Spotify and most browsers.

## From the band

**Status:** tested against a pretend band, and with real key presses on Ubuntu and Windows. Not yet tried with a real band.

| Button on the band | Does |
|---|---|
| Previous, next | Move through the menu, one item at a time. The second line says what comes next |
| Play | Choose |
| Volume | Always changes the computer's volume |

| Menu | Then |
|---|---|
| Media | Previous, play/pause, next. Close the music screen and open it again for the menu |
| Slides | Previous and next slide. Play goes back to the menu |
| Lock, Mute | At once |
| Power | Sleep, Restart, Shut down. Each asks first: play means yes |

The band's music screen takes text only: no pictures, and no list to swipe through.

The band talks to one device at a time. While it is connected to the computer, the iPhone's alerts, Band Maps and Deck do not
reach it.

### Try it without the band

```bash
.venv/bin/python band_remote.py try
```

### 1. Get the band's key

The band only obeys a computer that knows its key. The key belongs to the account that you use in the band's app.
[huami-token](https://codeberg.org/argrento/huami-token) reads it. On Ubuntu, with a Xiaomi account:

```bash
.venv/bin/pip install huami-token
read -rsp "Password: " P; .venv/bin/huami-token --method xiaomi --email YOUR_EMAIL --password "$P" --bt_keys; unset P
```

Use `--method amazfit` for a Zepp account. **Do not unpair or reset the band afterwards**, because that changes the key.
Do not share the key, and do not put it in this repository, which is public.

### 2. Save it

```bash
.venv/bin/python band_remote.py setup
```

It asks for the band's address (`bluetoothctl devices` shows it; Windows can find the band by name) and the key.

### 3. Go

Turn off Bluetooth on the iPhone, so that the band is free, and run:

```bash
.venv/bin/python band_remote.py
```

When it says "Ready", open the music screen on the band.

## Your own menu

The menu is in `.miband-remote/menu.json` in your home folder. `band_remote.py menu` writes it there. Add items such as:

```json
{"name": "Claude", "run": ["xdg-open", "https://claude.ai"]},
{"name": "Save", "keys": ["ctrl", "s"]},
{"name": "Next tab", "keys": ["ctrl", "tab"]}
```

Add `"confirm": true` to be asked first. `menu.py` explains every kind of item. From Ubuntu, an item can also control another
computer that accepts SSH: `{"name": "Lock laptop", "run": ["ssh", "laptop", "loginctl lock-sessions"]}`.
