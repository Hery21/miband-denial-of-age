"""Runs the real script against a throwaway home folder and a local stand-in for ntfy."""
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("claude_alerts.py")


class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.received = received = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.settings = self.home / ".claude" / "settings.json"

    def run_script(self, *args, stdin="", check=True):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR" and "proxy" not in k.lower()}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home))
        return subprocess.run([sys.executable, SCRIPT, *args], input=stdin, text=True,
                              capture_output=True, env=env, check=check)

    def install(self, *args):
        return self.run_script("install", "--server", self.url, *args)

    def event(self, name, session="s1", **extra):
        result = self.run_script("hook", stdin=json.dumps(
            {"hook_event_name": name, "session_id": session, "cwd": "/work/secret-project", **extra}))
        self.assertEqual(result.stdout, "")

    def test_question_alerts_without_leaking_details(self):
        self.install()
        self.event("Notification", message="run rm x?", notification_type="permission_prompt")
        self.assertEqual(self.received[0]["title"], "Claude needs you")
        self.assertNotIn("secret-project", json.dumps(self.received))
        self.assertNotIn("rm x", json.dumps(self.received))

    def test_project_name_is_opt_in(self):
        self.install("--show-project")
        self.event("Notification")
        self.assertEqual(self.received[0]["message"], "secret-project")

    def test_short_task_is_quiet(self):
        self.install()
        self.event("UserPromptSubmit")
        self.event("Stop")
        self.assertEqual(self.received, [])

    def test_long_task_alerts_once(self):
        self.install()
        self.event("UserPromptSubmit")
        started, = (self.home / ".claude-band-alerts" / "sessions").iterdir()
        started.write_text(str(time.time() - 300))
        self.event("Stop", session="other")
        self.event("Stop")
        self.event("Stop")
        self.assertEqual([(r["title"], r["message"]) for r in self.received], [("Claude is done", "Took 5 min")])

    def test_install_keeps_other_settings_and_is_repeatable(self):
        self.settings.parent.mkdir()
        original = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
        self.settings.write_text(json.dumps(original))
        first, second = self.install().stdout, self.install().stdout
        self.assertEqual(first, second)  # same topic
        hooks = json.loads(self.settings.read_text())["hooks"]
        self.assertEqual([len(hooks[e]) for e in ("Stop", "Notification", "UserPromptSubmit")], [2, 1, 1])
        self.run_script("uninstall")
        self.assertEqual(json.loads(self.settings.read_text()), original)

    def test_broken_settings_are_left_alone(self):
        self.settings.parent.mkdir()
        self.settings.write_text("{oops")
        self.assertNotEqual(self.run_script("install", check=False).returncode, 0)
        self.assertEqual(self.settings.read_text(), "{oops")

    def test_unreachable_server_does_not_fail_the_hook(self):
        self.run_script("install", "--server", "http://127.0.0.1:9")
        self.event("Notification")

    def test_test_command(self):
        self.assertNotEqual(self.run_script("test", check=False).returncode, 0)
        self.install()
        self.run_script("test")
        self.assertTrue(self.received[0]["topic"].startswith("claude-"))


if __name__ == "__main__":
    unittest.main()
