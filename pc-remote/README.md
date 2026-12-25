# Mi Band PC remote

Control Ubuntu or Windows 10 from the band's music screen, over Bluetooth.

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

## Try it without the band

Needs Python 3.10 or newer.

```bash
cd pc-remote
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python band_remote.py try
```

On Windows:

```powershell
cd pc-remote
py -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python band_remote.py try
```

## Set it up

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

### 3. Let it press keys (Ubuntu only, once)

```bash
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/70-miband-remote.rules
echo uinput | sudo tee /etc/modules-load.d/miband-remote.conf
```

Then restart the computer. This lets every program that you start press keys, not only this one. To undo it, delete both files.

### 4. Go

Turn off Bluetooth on the iPhone, so that the band is free, and run:

```bash
.venv/bin/python band_remote.py
```

When it says "Ready", open the music screen on the band. The same steps work on Windows with `.venv\Scripts\python`.

## Your own menu

`setup` writes the menu to `.miband-remote/menu.json` in your home folder. Add items such as:

```json
{"name": "Claude", "run": ["xdg-open", "https://claude.ai"]},
{"name": "Save", "keys": ["ctrl", "s"]},
{"name": "Next tab", "keys": ["ctrl", "tab"]}
```

Add `"confirm": true` to be asked first. `menu.py` explains every kind of item. From Ubuntu, an item can also control another
computer that accepts SSH: `{"name": "Lock laptop", "run": ["ssh", "laptop", "loginctl lock-sessions"]}`.
