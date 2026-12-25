# Mi Band 5 add-ons

New features for a Mi Band 5 without touching its firmware. The iPhone or the computer does the work, and the band
is its small screen, buzzer and remote.

- **Band Maps**: an iPhone app that buzzes your wrist before each turn, such as "In 200 m / Turn left onto Jl. Sudirman".
- **Claude alerts**: a buzz when Claude Code needs an answer or finishes a long task, with
  suggested replies to tap on the iPhone.
- **PC remote**: control Ubuntu or Windows 10 from the iPhone, with album covers, or from the band. See [pc-remote](pc-remote/README.md).

## First, check the band

Pair the band with the iPhone and turn on app notifications for it in Zepp Life. Send yourself any
notification with the phone locked. If the band doesn't show it, fix that first, because both features depend on it.

## Band Maps

Install from Linux with [xtool](https://github.com/xtool-org/xtool) and the iPhone plugged in:

```bash
xtool dev
```

With a free Apple ID the app stops opening after 7 days; run the command again to renew it.

1. Allow notifications and location.
2. Tap **Test band** and lock the phone. The band should buzz after 5 seconds.
3. Choose Walk or Drive, search for a place and tap it. You can lock the phone during the trip.

You get two alerts per turn (one early, one close), plus alerts for arriving and for leaving the route,
which also finds a new one. Directions come from Apple Maps and need a connection to find a route.
There is no motorbike or public transport mode.

## Claude alerts

Needs Python 3.8+ on each computer where you run Claude Code, and the free **ntfy** app on the iPhone.

```bash
python3 claude-alerts/claude_alerts.py install --replies   # adds hooks to ~/.claude/settings.json
python3 claude-alerts/claude_alerts.py test
```

`install` prints a private topic. Subscribe to it in the ntfy app before running `test`.
Restart any open Claude Code session afterwards. Keep this folder where it is, as the hooks run the script from here.

The band shows the alert. To answer, long-press the notification on the iPhone and tap a button:

- **Claude asks**: the choices from Claude's own question. It also stays open on the computer, and the first
  answer wins. If there are more than three choices, the rest arrive in a second notification. Questions that
  allow several answers have to be answered on the computer.
- **Claude is done**: up to three replies, suggested by a small Claude model from Claude's last message (this
  uses a little of your Claude usage). Claude carries on with the one you tap.

Buttons work for an hour, or until you type something new in that session. The computer has to stay awake.
Requests to approve a command only send an alert; approve those on the computer.

- **Privacy:** alerts go through ntfy.sh, and anyone who knows the topic can read them. With `--replies` they
  include Claude's questions and the start of its last message, and **anyone who can read the topic can also
  answer Claude**, so never share it. Without `--replies` they contain no text from your session.
  `--show-project` adds the project folder's name.
- **Timing:** only tasks of 60 seconds or more report that they're done. Change it with `--min-seconds 120`.
- **Several computers:** each gets its own topic; subscribe to each one.
- **Change options:** run `install` again with all the options you want. The topic stays the same.
- **Remove:** `python3 claude-alerts/claude_alerts.py uninstall`

## Development

```bash
swift test                                      # navigation logic, works on Linux
python3 -m unittest discover -s claude-alerts
```

CI also builds the iPhone app and drives a simulated trip through it with real Apple Maps directions.
Never commit the band's auth key or `gatt-dump.json`, which contains its serial number. This repo is public.
