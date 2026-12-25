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
from unittest import mock

import claude_alerts

SCRIPT = Path(__file__).with_name("claude_alerts.py")


class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.received = received = []
        # What the phone does with each alert that has buttons: the label to tap, or None.
        self.taps = taps = []
        replies = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                if self.path != "/":
                    return
                alert = json.loads(body)
                received.append(alert)
                for button in alert["actions"]:
                    if button["label"] in taps:
                        replies.append({"message": "0000 0"})  # someone else's tap
                        replies.append({"message": button["body"]})

            def do_GET(self):
                # ntfy ends the stream here, but the real one stays open; the script handles both.
                self.send_response(200)
                self.end_headers()
                for message in [{"event": "open"}, *replies]:
                    self.wfile.write(json.dumps(message).encode() + b"\n")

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

    def run_script(self, *args, stdin="", check=True, **extra_env):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and "proxy" not in k.lower()}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PATH=str(self.home), **extra_env)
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
        started.write_text(json.dumps({"at": time.time() - 300, "from_phone": False}))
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

    def ask_question(self, **question):
        tool_input = {"questions": [{"question": "Colour?", "header": "Colour", "multiSelect": False, "options": [
            {"label": c, "description": ""} for c in ("Red", "Green", "Blue", "Teal")], **question}]}
        return self.run_script("hook", stdin=json.dumps({
            "hook_event_name": "PermissionRequest", "tool_name": "AskUserQuestion",
            "session_id": "s1", "tool_input": tool_input}))

    def test_question_is_answered_from_the_phone(self):
        self.install("--replies")
        self.taps.append("Teal")
        decision = json.loads(self.ask_question().stdout)["hookSpecificOutput"]["decision"]
        self.assertEqual(decision["behavior"], "allow")
        self.assertEqual(decision["updatedInput"]["answers"], {"Colour?": "Teal"})
        self.assertEqual(decision["updatedInput"]["questions"][0]["header"], "Colour")
        self.assertEqual([len(r["actions"]) for r in self.received], [3, 1])
        # Claude Code also announces the question; the phone has it already.
        self.event("Notification")
        self.assertEqual(len(self.received), 2)

    def test_multi_select_is_left_to_the_computer(self):
        self.install("--replies")
        self.assertEqual(self.ask_question(multiSelect=True).stdout, "")
        self.assertEqual(self.received[0]["message"], "Answer on your computer")

    def stop(self, **env):
        self.event("UserPromptSubmit")
        return self.run_script("hook", check=False, stdin=json.dumps({
            "hook_event_name": "Stop", "session_id": "s1", "last_assistant_message": "Shall I push?"}), **env)

    def test_suggested_reply_wakes_claude_and_the_next_result_is_reported(self):
        self.install("--replies", "--min-seconds", "0")
        self.taps.append("Yes, go ahead")
        result = self.stop()
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.endswith("next message: Yes, go ahead"))
        self.assertIn("Shall I push?", self.received[0]["message"])
        self.install("--min-seconds", "60")
        self.event("Stop")
        self.assertEqual(len(self.received), 2)

    def test_one_off_runs_never_wait(self):
        self.install("--replies", "--min-seconds", "0")
        self.assertEqual(self.stop(CLAUDE_CODE_ENTRYPOINT="sdk-cli").returncode, 0)
        self.assertEqual(self.received[0]["actions"], [])

    def test_new_prompt_retires_the_buttons(self):
        self.install("--replies", "--min-seconds", "0")
        self.event("UserPromptSubmit")
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and "proxy" not in k.lower()},
               "HOME": str(self.home), "USERPROFILE": str(self.home), "PATH": str(self.home)}
        waiting = subprocess.Popen([sys.executable, SCRIPT, "hook"], stdin=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=env)
        self.addCleanup(waiting.stderr.close)
        self.addCleanup(waiting.kill)
        waiting.stdin.write(json.dumps({"hook_event_name": "Stop", "session_id": "s1",
                                        "last_assistant_message": "Done"}).encode())
        waiting.stdin.close()
        while not self.received:
            time.sleep(0.05)
        self.event("UserPromptSubmit")
        self.assertEqual(waiting.wait(timeout=20), 0)

    def test_suggestions_come_from_claude_with_a_fallback(self):
        for output, expected in [
            ('Sure:\n```json\n["Push it", "Run tests first", "", "Stop", "Extra"]\n```', ["Push it", "Run tests first", "Stop"]),
            ("I can't", ["Yes, go ahead", "No, stop here"]),
        ]:
            with mock.patch("subprocess.run", return_value=mock.Mock(stdout=output)):
                self.assertEqual(claude_alerts.suggest_replies("Shall I push?"), expected)

    def test_turning_replies_off_removes_the_question_hook(self):
        self.install("--replies")
        self.install()
        self.assertNotIn("PermissionRequest", json.loads(self.settings.read_text())["hooks"])

    def test_test_command(self):
        self.assertNotEqual(self.run_script("test", check=False).returncode, 0)
        self.install()
        self.run_script("test")
        self.assertTrue(self.received[0]["topic"].startswith("claude-"))


if __name__ == "__main__":
    unittest.main()
