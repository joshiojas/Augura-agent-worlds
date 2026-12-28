"""Getting a model over a line that breaks, with an Ollama made of a few lines."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import socket
import socketserver
import tempfile
import threading
import time
import unittest

from worlds import ollama

BIG, SMALL = 4_000_000_000, 1000


class Pretend(ThreadingHTTPServer):
    """An Ollama. `plan` holds what each pull does: "ok", "break" after a third, "stall", or the words of an error."""
    daemon_threads = True

    def __init__(self, plan=(), models=(), address=("127.0.0.1", 0)):
        super().__init__(address, Answers)
        self.plan, self.models, self.here, self.pulls, self.hosts = list(plan), list(models), 0, 0, []
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def handle_error(self, *args):
        pass

    def server_close(self):
        self.shutdown()                                 # or its thread runs in circles
        super().server_close()


class Answers(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def say(self, status, message):
        data = json.dumps(message).encode()
        self.send_response(status)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.hosts.append(self.headers["host"])
        if self.path == "/api/version":
            return self.say(200, {"version": "0.40.0"})
        self.say(200, {"models": self.server.models})

    def do_POST(self):
        self.server.pulls += 1
        asked = json.loads(self.rfile.read(int(self.headers["content-length"])))
        does = self.server.plan.pop(0) if self.server.plan else "ok"
        self.send_response(200)
        self.end_headers()
        line = lambda **message: (self.wfile.write(json.dumps(message).encode() + b"\n"), self.wfile.flush())
        line(status="pulling manifest")
        if does not in ("ok", "break", "stall", "slow"):
            return line(error=does)
        end = self.server.here + BIG // 3 if does == "break" else BIG
        while self.server.here < end:
            line(status="pulling abc", digest="sha256:abc", total=BIG, completed=self.server.here)
            self.server.here = min(end, self.server.here + BIG // 12)
            time.sleep(0.3 if does == "slow" else 0.005)
        if does == "break":
            return
        while does == "stall":
            time.sleep(0.05)
            line(status="pulling abc", digest="sha256:abc", total=BIG, completed=self.server.here)
        line(status="pulling def", digest="sha256:def", total=SMALL, completed=SMALL)
        line(status="verifying sha256 digest")
        self.server.models.append({"name": asked["model"], "size": BIG + SMALL, "capabilities": ["completion"]})
        line(status="success")


class Asking(unittest.TestCase):
    def test_what_is_there(self):
        there = Pretend(
            models=[
                {"name": "big:9b", "size": 6_600_000_000, "capabilities": ["completion", "vision"]},
                {"name": "old:1b", "size": 900_000_000},
                {"name": "embed:latest", "size": 270_000_000, "capabilities": ["embedding"]},
                {"name": "huge:cloud", "size": 300},
                {"name": "far", "size": 300, "remote_host": "https://ollama.com"},
            ]
        )
        self.addCleanup(there.server_close)
        one = ollama.Ollama(there.url)
        self.assertEqual(one.version(), "0.40.0")
        self.assertEqual(one.models(), [{"name": "old:1b", "gb": 0.9}, {"name": "big:9b", "gb": 6.6}])

    def test_nobody_is_there(self):
        with socket.create_server(("127.0.0.1", 0)) as free:
            port = free.getsockname()[1]
        for address in (f"http://127.0.0.1:{port}", "unix:/nowhere/ollama.sock", "http://nowhere.invalid:11434"):
            with self.assertRaises(ollama.Gone):
                ollama.Ollama(address).version()

    def test_somebody_who_hangs_up_or_talks_nonsense(self):
        for words in (
            b"",
            b"SSH-2.0-x\r\n",
            b"HTTP/1.1 200 OK\r\ncontent-length: 5\r\n\r\nhello",
            b"HTTP/1.1 200 OK\r\ncontent-length: 2\r\n\r\n{}",
        ):
            class Odd(socketserver.BaseRequestHandler):
                def handle(self, words=words):
                    self.request.recv(1000)
                    self.request.sendall(words)
            with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Odd) as odd:
                threading.Thread(target=odd.serve_forever, args=(0.05,), daemon=True).start()
                with self.assertRaises((ollama.Gone, ollama.Said)):
                    ollama.Ollama(f"http://127.0.0.1:{odd.server_address[1]}").version()
                odd.shutdown()

    def test_through_a_socket_file(self):
        class OnFile(Pretend):
            address_family = socket.AF_UNIX

            def server_bind(self):
                self.socket.bind(self.server_address)

            def get_request(self):
                request, _ = self.socket.accept()
                return request, ("file", 0)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "o.sock")
            there = OnFile(models=[{"name": "a:1b", "size": 10**9}], address=path)
            self.addCleanup(there.server_close)
            self.assertEqual(ollama.Ollama("unix:" + path).models(), [{"name": "a:1b", "gb": 1.0}])
            self.assertEqual(there.hosts, ["localhost"])

    def test_the_host_line_is_one_ollama_accepts(self):
        for address, host in (
            ("http://host.docker.internal:11434", "host.docker.internal:11434"),
            ("http://ollama:11434", "localhost"),
            ("http://192.0.2.7:11434", "192.0.2.7:11434"),
            ("127.0.0.1", "127.0.0.1:11434"),
        ):
            self.assertEqual(ollama.Ollama(address).open(1)[2], host)


class Getting(unittest.TestCase):
    def pull(self, *plan, model="gemma4:12b", stop_after=None, seconds=10):
        self.there = Pretend(plan)
        self.addCleanup(self.there.server_close)
        self.kept, self.got, self.seen = [], [], []
        pulling = ollama.Pulling(
            ollama.Ollama(self.there.url),
            expected=lambda name: 4.0,
            keep=self.kept.append,
            done=self.got.append,
            changed=lambda: self.seen.append(pulling.state),
            waits=(0.05,),
        )
        pulling.start(model)
        until = time.monotonic() + seconds
        while time.monotonic() < until and pulling.job and pulling.job.thread.is_alive():
            if stop_after and self.there.here >= stop_after:
                return pulling
            time.sleep(0.01)
        return pulling

    def test_from_nothing_to_there(self):
        pulling = self.pull("ok")
        self.assertEqual((self.got, self.kept), (["gemma4:12b"], ["gemma4:12b", None]))
        self.assertEqual((pulling.state["percent"], pulling.state["words"]), (100, "gemma4:12b is here"))
        percents = [state["percent"] for state in self.seen if state and state["percent"] is not None]
        self.assertEqual(percents, sorted(percents))
        self.assertTrue(any("of 4.0 GB" in state["words"] for state in self.seen if state))

    def test_a_broken_line_goes_on_where_it_was(self):
        self.pull("break", "dial tcp: lookup registry.ollama.ai: no such host", "break", "ok")
        self.assertEqual((self.got, self.there.pulls), (["gemma4:12b"], 4))
        self.assertTrue(
            any("internet can't be reached. Trying again" in state["words"] for state in self.seen if state)
        )
        percents = [state["percent"] for state in self.seen if state and state["percent"] is not None]
        self.assertEqual(percents, sorted(percents))

    def test_what_trying_again_can_not_help(self):
        for error, words in (
            ("write /models/blobs/sha256-1-partial: no space left on device", "disk of this computer is full"),
            ("pull model manifest: file does not exist", "has no model called"),
            ("pull model manifest: 412: this model requires a newer version of Ollama", "too old"),
        ):
            pulling = self.pull(error, "ok")
            self.assertTrue(pulling.state["failed"])
            self.assertIn(words, pulling.state["words"])
            self.assertEqual((self.got, self.kept[-1], self.there.pulls), ([], None, 1))

    def test_stopping(self):
        pulling = self.pull("slow", stop_after=BIG // 4)
        job, began = pulling.job, time.monotonic()
        self.assertEqual(pulling.stop(), "gemma4:12b")
        job.thread.join(3)
        self.assertFalse(job.thread.is_alive())
        self.assertLess(time.monotonic() - began, 1)
        self.assertEqual((pulling.state, self.kept[-1], self.got), (None, None, []))

    def test_closing_the_program_forgets_nothing(self):
        pulling = self.pull("slow", stop_after=BIG // 4)
        pulling.close()
        pulling.job.thread.join(3)
        self.assertEqual(self.kept, ["gemma4:12b"])

    def test_another_one_instead(self):
        pulling = self.pull("slow", stop_after=BIG // 4)
        pulling.start("qwen3.5:9b")
        pulling.start("qwen3.5:9b")
        pulling.job.thread.join(8)
        self.assertEqual(self.got, ["qwen3.5:9b"])
        self.assertEqual(self.there.pulls, 2)

    def test_nothing_moves(self):
        quiet, ollama.QUIET_SECONDS = ollama.QUIET_SECONDS, 0.3
        self.addCleanup(setattr, ollama, "QUIET_SECONDS", quiet)
        self.pull("stall", "ok")
        self.assertEqual(self.got, ["gemma4:12b"])
        self.assertTrue(any("Nothing has arrived for a while" in state["words"] for state in self.seen if state))

    def test_names(self):
        for name in ("gemma4", "gemma4:12b", "hf.co/bartowski/Llama-3.2-3B-GGUF:Q4_K_M", "library/x:latest"):
            self.assertTrue(ollama.NAME.fullmatch(name), name)
        for name in ("", "../x", "a b", "a:b:c", "x\n", "-x", "http://a/b", "a" * 300):
            self.assertFalse(ollama.NAME.fullmatch(name), name)
        self.assertTrue(ollama.same("gemma4", "gemma4:latest"))
        self.assertFalse(ollama.same("gemma4:12b", "gemma4"))


if __name__ == "__main__":
    unittest.main()
