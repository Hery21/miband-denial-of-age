#!/usr/bin/env python3
"""Buzz your Mi Band when Claude Code needs you or finishes a long task.

Claude Code hook -> ntfy -> iPhone notification -> band.

  claude_alerts.py install [--show-project] [--min-seconds N] [--server URL]
  claude_alerts.py test
  claude_alerts.py uninstall
"""
import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
import time
import urllib.request
from pathlib import Path

HOME = Path.home() / ".claude-band-alerts"
CONFIG = HOME / "config.json"
SETTINGS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"
SCRIPT = Path(__file__).resolve()
# Event -> matcher. Without a matcher the hook always runs.
EVENTS = {
    "UserPromptSubmit": None,
    "Notification": "permission_prompt|elicitation_dialog",
    "Stop": None,
}


def write_private(path, text):
    """Replace a file in one step, readable only by you."""
    path = path.resolve()  # keep a symlinked settings file a symlink
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.unlink(missing_ok=True)
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(temp, path)


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def send(config, title, message):
    body = json.dumps({"topic": config["topic"], "title": title, "message": message}).encode()
    request = urllib.request.Request(config["server"], body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as response:
        response.read()


def handle(event, config, now):
    """Return (title, message) for a hook event, or None to stay quiet."""
    started = HOME / "sessions" / hashlib.sha256(str(event.get("session_id")).encode()).hexdigest()
    where = Path(event.get("cwd") or "").name if config["show_project"] else ""
    name = event.get("hook_event_name")
    if name == "UserPromptSubmit":
        write_private(started, str(now))
    elif name == "Notification":
        return "Claude needs you", where or "Waiting for your answer"
    elif name == "Stop" and started.exists():
        seconds = now - float(started.read_text())
        started.unlink()
        if seconds >= config["min_seconds"]:
            minutes = max(1, round(seconds / 60))
            return "Claude is done", f"{where}, {minutes} min" if where else f"Took {minutes} min"
    return None


def hook():
    # A failed alert must never disturb Claude, and stdout can end up in its context.
    try:
        alert = handle(json.load(sys.stdin), load_config(), time.time())
        if alert:
            send(load_config(), *alert)
    except Exception as error:
        print(f"claude_alerts: {error}", file=sys.stderr)


def is_ours(entry):
    return any(SCRIPT.name in h.get("command", "") for h in entry.get("hooks", []))


def update_settings(add):
    settings = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}
    hooks = settings.setdefault("hooks", {})
    for event, matcher in EVENTS.items():
        entries = [e for e in hooks.get(event, []) if not is_ours(e)]
        if add:
            command = f'"{Path(sys.executable).as_posix()}" "{SCRIPT.as_posix()}" hook'
            entry = {"hooks": [{"type": "command", "command": command, "timeout": 10}]}
            entries.append({"matcher": matcher, **entry} if matcher else entry)
        if entries:
            hooks[event] = entries
        else:
            hooks.pop(event, None)
    if not hooks:
        del settings["hooks"]
    if SETTINGS.exists():
        shutil.copy2(SETTINGS, SETTINGS.with_name("settings.json.before-band-alerts"))
    write_private(SETTINGS, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def install(args):
    # Anyone who knows the topic can read the alerts, so it has to be unguessable. Keep it on reinstall.
    topic = load_config()["topic"] if CONFIG.exists() else "claude-" + secrets.token_hex(12)
    update_settings(add=True)
    write_private(CONFIG, json.dumps({
        "server": args.server, "topic": topic,
        "min_seconds": args.min_seconds, "show_project": args.show_project,
    }, indent=2))
    print(f"Installed. In the ntfy app on your iPhone, subscribe to this topic:\n\n  {topic}\n\n"
          "Keep it private, then run this script with: test")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("install")
    setup.add_argument("--server", default="https://ntfy.sh")
    setup.add_argument("--min-seconds", type=int, default=60, help="only report tasks at least this long")
    setup.add_argument("--show-project", action="store_true", help="include the project folder's name")
    for name in ("test", "uninstall", "hook"):
        commands.add_parser(name)
    args = parser.parse_args()
    if args.command == "hook":
        hook()
    elif args.command == "install":
        install(args)
    elif args.command == "uninstall":
        update_settings(add=False)
        print("Removed the hooks. Your topic is still in", CONFIG)
    elif not CONFIG.exists():
        sys.exit("Run install first.")
    else:
        send(load_config(), "Claude alerts work", "Did your band buzz?")
        print("Sent.")


if __name__ == "__main__":
    main()
