import http.client
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

import now_playing
import phone_remote
from menu import DEFAULT

PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)


class PhoneTest(unittest.TestCase):
    def setUp(self):
        self.pc = mock.Mock()
        self.pc.do.return_value = "Done"
        self.song = {**now_playing.nothing(), "title": "Blue Hour", "cover": PNG}
        handler = type("Handler", (phone_remote.Handler,), {
            "remote": phone_remote.Remote("right", DEFAULT + [{"name": "Site", "run": ["firefox", "secret"]}], self.pc, lambda: self.song)})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, code="right"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("POST" if body is not None else "GET", path, body, {"Authorization": f"Bearer {code}"})
        reply = connection.getresponse()
        return reply.status, reply.read(), reply.headers

    def do(self, **request):
        self.pc.do.reset_mock()
        status = self.ask("/do", json.dumps(request))[0]
        return status, self.pc.do.call_args and self.pc.do.call_args.args

    def test_everything_but_the_page_needs_the_code(self):
        self.assertEqual(self.ask("/", code="")[0], 200)
        for code in ("", "wrong", "righ", "rightt", "r\u00edght".encode().decode("latin-1")):
            self.assertEqual(self.ask("/state", code=code)[0], 401)
            self.assertEqual(self.ask("/cover", code=code)[0], 401)
            self.assertEqual(self.ask("/do", '{"media": "play"}', code=code)[0], 401)
        self.pc.do.assert_not_called()
        self.assertNotIn(b"right\"", self.ask("/")[1])

    def test_song_cover_and_menu(self):
        status, body, _ = self.ask("/state")
        state = json.loads(body)
        self.assertEqual((status, state["song"]["title"], len(state["song"]["cover_id"])), (200, "Blue Hour", 16))
        self.assertNotIn("secret", body.decode())  # What an item runs stays on the computer.
        status, body, headers = self.ask("/cover")
        self.assertEqual((status, body, headers["Content-Type"]), (200, PNG, "image/png"))

    def test_actions(self):
        self.assertEqual(self.do(media="volumeup"), (200, ("keys", ["volumeup"])))
        self.assertEqual(self.do(path=[2]), (200, ("system", "lock")))
        self.assertEqual(self.do(path=[4, 0]), (200, ("system", "sleep")))
        self.assertEqual(self.do(path=[1], button="next"), (200, ("keys", ["pagedown"])))

    def test_only_what_is_in_the_menu(self):
        for request in ({}, {"path": []}, {"path": [99]}, {"path": [-1]}, {"path": [4]}, {"path": [2, 0]}, {"path": [1]}, {"path": [True]},
                        {"path": [1], "button": "play"}, {"path": "2"}, {"media": "f1"}, {"media": ["play"]}, {"run": ["x"]}):
            self.assertEqual(self.do(**request), (400, None), request)
        for body in ("", "no", "[]", "5", " " * 2000):
            self.assertEqual(self.ask("/do", body)[0], 400, body[:5])
        self.assertEqual(self.ask("/../computer.py")[0], 404)

    def test_only_pictures_count_as_covers(self):
        self.assertEqual(now_playing.image_type(PNG), "image/png")
        self.assertEqual(now_playing.image_type(b"RIFF0000WEBP"), "image/webp")
        self.assertIsNone(now_playing.image_type(b"root:x:0:0:root"))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsTest(unittest.TestCase):
    def test_asks_windows(self):
        self.assertNotIn("problem", now_playing.now_playing())

    def test_reads_a_cover(self):
        import asyncio
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream, RandomAccessStreamReference

        async def read():
            stream = InMemoryRandomAccessStream()
            writer = DataWriter(stream)
            writer.write_bytes(PNG)
            await writer.store_async()
            return await now_playing.read_stream(RandomAccessStreamReference.create_from_stream(stream))
        self.assertEqual(asyncio.run(read()), PNG)


if __name__ == "__main__":
    unittest.main()
