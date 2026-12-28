"""The way to an Ollama on 127.0.0.1, with a small server in the place of Ollama."""

import contextlib
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from worlds import way


class Ollama(BaseHTTPRequestHandler):
    """Answers at once, or word by word, and notices when nobody listens any more."""

    hung_up = threading.Event()

    def do_GET(self):
        self.answer(b'{"version":"0.40.0"}')

    def do_POST(self):
        said = self.rfile.read(int(self.headers["content-length"]))
        if self.path != "/slow":
            return self.answer(said[::-1])
        self.send_response(200)
        self.end_headers()
        with contextlib.suppress(OSError):
            for _ in range(200):
                self.wfile.write(b"word ")
                time.sleep(0.02)
            return
        Ollama.hung_up.set()

    def answer(self, words):
        self.send_response(200)
        self.send_header("content-length", str(len(words)))
        self.end_headers()
        self.wfile.write(words)

    def log_message(self, *_):
        pass


class Way(unittest.TestCase):
    def setUp(self):
        self.ollama = ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
        threading.Thread(target=self.ollama.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.ollama.server_close)
        self.addCleanup(self.ollama.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "ollama.sock")

    def open_way(self, port: int) -> subprocess.Popen:
        env = {**os.environ, "AW_WAY_TO": f"127.0.0.1:{port}"}
        command = [sys.executable, way.__file__, self.path]
        running = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(running.stdout.close)
        self.addCleanup(running.wait)
        self.addCleanup(running.kill)
        self.assertIn("is open", running.stdout.readline())
        return running

    def call(self, method="GET", path="/api/version", body=b"") -> socket.socket:
        line = socket.socket(socket.AF_UNIX)
        self.addCleanup(line.close)
        line.settimeout(10)
        line.connect(self.path)
        head = f"{method} {path} HTTP/1.1\r\nhost: localhost\r\ncontent-length: {len(body)}\r\n\r\n"
        line.sendall(head.encode() + body)
        return line

    def everything(self, line: socket.socket) -> bytes:
        return b"".join(iter(lambda: line.recv(65536), b""))

    def test_question_and_answer(self):
        self.open_way(self.ollama.server_port)
        self.assertTrue(self.everything(self.call()).endswith(b'{"version":"0.40.0"}'))

    def test_a_large_one_arrives_whole(self):
        self.open_way(self.ollama.server_port)
        body = os.urandom(3_000_000)
        self.assertTrue(self.everything(self.call("POST", "/", body)).endswith(body[::-1]))

    def test_many_at_once(self):
        self.open_way(self.ollama.server_port)
        lines = [self.call("POST", "/", str(n).encode() * 5) for n in range(1, 10) for _ in range(5)]
        for index, line in enumerate(lines):
            self.assertTrue(self.everything(line).endswith(str(index // 5 + 1).encode() * 5))

    def test_whoever_hangs_up_stops_ollama(self):
        Ollama.hung_up.clear()
        self.open_way(self.ollama.server_port)
        line = self.call("POST", "/slow", b"tell me a long story")
        self.assertIn(b"200", line.recv(100))
        line.close()
        self.assertTrue(Ollama.hung_up.wait(3), "Ollama would go on thinking for nobody")

    def test_without_ollama_it_hangs_up_and_lives_on(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            running = self.open_way(taken.getsockname()[1])
            for _ in range(3):
                line = self.call()
                with contextlib.suppress(ConnectionResetError):
                    self.assertEqual(b"", self.everything(line))
            self.assertIsNone(running.poll())

    def test_only_our_group_may_use_it(self):
        self.open_way(self.ollama.server_port)
        self.assertEqual(0o660, os.stat(self.path).st_mode & 0o777)

    def test_starts_again_after_it_was_killed(self):
        first = self.open_way(self.ollama.server_port)
        first.kill()
        first.wait()
        self.assertTrue(os.path.exists(self.path))
        second = self.open_way(self.ollama.server_port)
        self.assertIn(b"200", self.everything(self.call()))
        second.send_signal(signal.SIGTERM)
        self.assertEqual(0, second.wait(5))

    def test_a_bad_address_is_said_and_not_tried(self):
        os.environ["AW_WAY_TO"] = "nonsense"
        self.addCleanup(os.environ.pop, "AW_WAY_TO")
        with contextlib.redirect_stderr(open(os.devnull, "w")) as nowhere:
            self.assertEqual(2, way.main([self.path]))
        nowhere.close()


if __name__ == "__main__":
    unittest.main()
