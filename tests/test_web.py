"""The door: who gets in, who doesn't, and what happens with twenty tabs."""
import http.client
import json
from pathlib import Path
import select
import socket
import tempfile
import threading
import time
import unittest

from worlds import web


class App:
    """A world that only counts."""
    def __init__(self):
        self.count, self.done, self.broken = 0, [], False

    def state(self):
        if self.broken:
            raise RuntimeError("the secret sk-something")
        return {"stage": "setup", "count": self.count}

    def person(self, who):
        if who != "sharda":
            raise web.Refused(404, "Nobody by that name lives here")
        return {"id": who}

    def file(self, who, name):
        return {"name": name, "text": "chai"}

    def chat(self, id, before):
        return [{"id": id, "before": before}]

    def do(self, body):
        self.done.append(body)
        return {"ok": True, "words": "done"}


class Case(unittest.TestCase):
    PORT = 0

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.page = Path(folder.name) / "world", Path(folder.name) / "page"
        (self.page / "assets").mkdir(parents=True)
        (self.page / "index.html").write_text("<!doctype html><title>x</title>")
        (self.page / "assets" / "app-1.js").write_text("1")
        (self.page / ".env").write_text("secret")
        (Path(folder.name) / "outside.txt").write_text("secret")
        self.app, self.now = App(), 1_000_000.0
        self.door = web.Door(self.folder, now=lambda: self.now)
        self.site = self.open()
        self.port, self.home = self.site.port, f"http://127.0.0.1:{self.site.port}"
        self.site.start()
        self.addCleanup(self.site.stop)

    def open(self):
        while True:
            with socket.create_server(("127.0.0.1", 0)) as free:
                port = free.getsockname()[1]
            try:
                return web.Site(self.app, self.door, self.page, port=port, listen=("127.0.0.1", port))
            except OSError:                             # somebody else was quicker
                continue

    def ask(self, method, path, body=None, cookie=None, **headers):
        """(status, headers, bytes). Headers given as None are left out."""
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        send = {"host": f"127.0.0.1:{self.port}"}
        if raw is not None:
            send |= {"origin": self.home, "content-type": "application/json", "content-length": str(len(raw))}
        if cookie:
            send["cookie"] = cookie
        send |= {name.replace("_", "-"): value for name, value in headers.items()}
        link.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for name, value in send.items():
            if value is not None:
                link.putheader(name, value)
        link.endheaders(raw)
        reply = link.getresponse()
        data = reply.read()
        link.close()
        return reply.status, dict(reply.getheaders()), data

    def enter(self):
        status, headers, _ = self.ask("POST", "/api/enter", {"key": self.door.new_key()})
        self.assertEqual(status, 200)
        return headers["set-cookie"].split(";")[0]


class Entering(Case):
    def test_a_key_works_once_and_gives_a_strict_cookie(self):
        key = self.door.new_key()
        status, headers, _ = self.ask("POST", "/api/enter", {"key": key})
        self.assertEqual(status, 200)
        for part in ("HttpOnly", "SameSite=Strict", "Path=/", f"aw{self.port}="):
            self.assertIn(part, headers["set-cookie"])
        self.assertEqual(self.ask("POST", "/api/enter", {"key": key})[0], 401)
        cookie = headers["set-cookie"].split(";")[0]
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie)[0], 200)

    def test_the_same_link_again_in_the_same_browser_is_fine(self):
        key = self.door.new_key()
        cookie = self.ask("POST", "/api/enter", {"key": key})[1]["set-cookie"].split(";")[0]
        self.assertEqual(self.ask("POST", "/api/enter", {"key": key}, cookie=cookie)[0], 200)

    def test_and_then_it_is_used_up_for_everybody_else(self):
        cookie, key = self.enter(), self.door.new_key()
        self.assertEqual(self.ask("POST", "/api/enter", {"key": key}, cookie=cookie)[0], 200)
        self.assertEqual(self.ask("POST", "/api/enter", {"key": key})[0], 401)

    def test_several_keys_are_good_at_the_same_time(self):
        keys = [self.door.new_key() for _ in range(3)]
        self.assertEqual([self.ask("POST", "/api/enter", {"key": key})[0] for key in reversed(keys)], [200] * 3)

    def test_a_key_is_good_for_ten_minutes(self):
        old = self.door.new_key()
        self.now += 601
        self.assertEqual(self.ask("POST", "/api/enter", {"key": old})[0], 401)
        self.door.new_key()
        self.assertEqual(len(list((self.folder / "door").iterdir())), 1)

    def test_a_clock_that_was_set_back_makes_no_key_live_longer(self):
        key = self.door.new_key()
        self.now -= 86400
        self.assertEqual(self.ask("POST", "/api/enter", {"key": key})[0], 401)

    def test_two_at_once_with_one_key(self):
        key, got = self.door.new_key(), []
        threads = [threading.Thread(target=lambda: got.append(self.door.enter(key))) for _ in range(12)]
        [thread.start() for thread in threads], [thread.join() for thread in threads]
        self.assertEqual(sum(one is not None for one in got), 1)

    def test_nonsense_instead_of_a_key(self):
        for key in (None, 5, "", "../sessions.json", "x" * 5000, "\ud800", ["a"], {"a": 1}):
            self.assertEqual(self.ask("POST", "/api/enter", {"key": key})[0], 401, key)

    def test_sessions_survive_a_restart_and_only_hashes_lie_on_the_disk(self):
        cookie = self.enter()
        value = cookie.split("=", 1)[1]
        self.assertTrue(web.Door(self.folder, now=lambda: self.now).knows(value))
        self.assertNotIn(value, (self.folder / "sessions.json").read_text())
        self.assertEqual((self.folder / "sessions.json").stat().st_mode & 0o777, 0o600)

    def test_a_session_ends_after_half_a_year_without_a_visit(self):
        cookie = self.enter()
        self.now += 100 * 86400
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie)[0], 200)
        self.now += 100 * 86400
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie)[0], 200)
        self.now += 181 * 86400
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie)[0], 401)


class Checks(Case):
    def test_a_foreign_name_gets_nothing_not_even_the_page(self):
        for host in (
            "evil.example",
            f"evil.example:{self.port}",
            "127.0.0.1",
            "127.0.0.1:1",
            f"127.0.0.1.evil.example:{self.port}",
            "",
            None,
        ):
            for path in ("/", "/healthz", "/api/state", "/assets/app-1.js"):
                self.assertEqual(self.ask("GET", path, host=host)[0], 403, (host, path))

    def test_our_own_names(self):
        for host in (
            f"127.0.0.1:{self.port}",
            f"localhost:{self.port}",
            f"LOCALHOST:{self.port}",
            f"worlds.localhost:{self.port}",
        ):
            self.assertEqual(self.ask("GET", "/", host=host)[0], 200, host)

    def test_two_host_lines(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
            raw.sendall(f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nHost: evil.example\r\n\r\n".encode())
            self.assertIn(b" 403 ", raw.recv(4000).split(b"\r\n")[0])

    def test_what_changes_something_needs_our_origin(self):
        cookie = self.enter()
        for origin in (
            None,
            "null",
            "http://evil.example",
            "http://127.0.0.1:9000",
            "http://127.0.0.1",
            f"https://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
        ):
            self.assertEqual(self.ask("POST", "/api/do", {"do": "pause"}, cookie=cookie, origin=origin)[0], 403, origin)
        self.assertEqual(self.app.done, [])
        self.assertEqual(self.ask("POST", "/api/do", {"do": "pause"}, cookie=cookie)[0], 200)

    def test_reading_from_another_port_of_this_computer(self):
        cookie = self.enter()  # SameSite doesn't look at the port, so the browser would send it along
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie, origin="http://127.0.0.1:9000")[0], 403)
        for path in ("/api/state", "/api/live"):
            for site in ("same-site", "cross-site"):
                self.assertEqual(self.ask("GET", path, cookie=cookie, sec_fetch_site=site)[0], 403)
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie, sec_fetch_site="same-origin")[0], 200)
        self.assertEqual(self.ask("GET", "/", sec_fetch_site="cross-site")[0], 200)

    def test_no_answer_ever_invites_another_site(self):
        cookie = self.enter()
        for method, path in (("GET", "/api/state"), ("OPTIONS", "/api/do")):
            headers = self.ask(method, path, cookie=cookie)[1]
            self.assertFalse([name for name in headers if name.lower().startswith("access-control")])

    def test_the_content_type(self):
        cookie = self.enter()
        for kind in (None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
            self.assertEqual(self.ask("POST", "/api/do", {"do": "pause"}, cookie=cookie, content_type=kind)[0], 415)

    def test_without_a_session(self):
        for path in (
            "/api/state",
            "/api/live",
            "/api/person?who=sharda",
            "/api/file?who=sharda&name=a",
            "/api/chat?id=1",
            "/api/nothing",
        ):
            status, _, data = self.ask("GET", path)
            self.assertEqual((status, json.loads(data)["ok"]), (401, False), path)
        self.assertEqual(self.ask("POST", "/api/do", {"do": "pause"})[0], 401)
        self.assertEqual(self.ask("GET", "/api/state", cookie=f"aw{self.port}=wrong; aw1=x")[0], 401)
        self.assertEqual(self.app.done, [])

    def test_bodies(self):
        cookie = self.enter()
        send = lambda raw, **more: self.ask("POST", "/api/do", raw, cookie=cookie, **more)[0]
        self.assertEqual(send(b"{"), 400)
        self.assertEqual(send(b"[1]"), 400)
        self.assertEqual(send(b"[" * 60_000), 400)
        self.assertEqual(send(b"\xff\xfe"), 400)
        self.assertEqual(send(json.dumps({"do": "x" * 70_000}).encode()), 413)
        self.assertEqual(send(b"{}", content_length="-1"), 411)
        self.assertEqual(send(b"{}", content_length=None), 411)
        self.assertEqual(send(b"{}", content_length=None, transfer_encoding="chunked"), 411)
        self.assertEqual(self.app.done, [])

    def test_a_refused_body_never_becomes_the_next_request(self):
        inner = f"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n\r\n".encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
            raw.sendall(f"POST /api/do HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nOrigin: http://evil.example\r\n"
                        f"Content-Length: {len(inner)}\r\n\r\n".encode() + inner)
            got = b""
            while piece := raw.recv(4000):
                got += piece
        self.assertEqual(got.count(b"HTTP/1.1"), 1)

    def test_strange_requests(self):
        for line in ("GET http://evil.example/ HTTP/1.1", "BREW / HTTP/1.1", "GET / HTTP/9.9", "x"):
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
                raw.sendall(f"{line}\r\nHost: 127.0.0.1:{self.port}\r\n\r\n".encode())
                got = raw.recv(4000)
                self.assertNotIn(b" 200 ", got.split(b"\r\n")[0], line)
        self.assertEqual(self.ask("GET", "/")[0], 200)

    def test_nobody_gets_us_to_keep_megabytes_of_lines(self):
        for lines in (b"x: " + b"a" * 60_000 + b"\r\n", b"x: y\r\n" * 50):
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
                raw.sendall(f"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n".encode())
                taken = 0
                try:
                    while taken < 5_000_000:
                        taken += raw.send(lines)
                        if select.select([raw], [], [], 0)[0]:
                            break
                    got = raw.recv(4000)
                except ConnectionError:                 # it hung up while we were still talking
                    got = b"HTTP/1.1 431 "
            self.assertIn(b" 431 ", got.split(b"\r\n")[0])
        many = "; ".join(f"other{n}={'c' * 1000}" for n in range(40))       # of other programs on this computer
        self.assertEqual(self.ask("GET", "/", cookie=many)[0], 200)

    def test_a_request_without_any_lines(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw:
            raw.sendall(b"GET /api/state\r\n\r\n")
            self.assertIn(b"isn't a request", raw.recv(4000))

    def test_health(self):
        status, _, data = self.ask("GET", "/healthz")
        self.assertEqual((status, json.loads(data)["ok"]), (200, True))


class Reading(Case):
    def test_the_page_and_its_policy(self):
        status, headers, data = self.ask("GET", "/")
        self.assertEqual(
            (status, headers["content-type"], headers["cache-control"]), (200, "text/html; charset=utf-8", "no-cache")
        )
        policy = headers["content-security-policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertNotIn("Python", headers["Server"])
        self.assertEqual(self.ask("GET", "/", if_none_match=headers["etag"])[0], 304)

    def test_files(self):
        self.assertIn("immutable", self.ask("GET", "/assets/app-1.js")[1]["cache-control"])
        self.assertEqual(self.ask("GET", "/people/sharda")[2], self.ask("GET", "/")[2])
        for path in (
            "/.env",
            "/../outside.txt",
            "/%2e%2e/outside.txt",
            "/assets/../../outside.txt",
            "/nothing.js",
            "/assets",
        ):
            self.assertNotIn(b"secret", self.ask("GET", path)[2], path)
        self.assertEqual(self.ask("GET", "/nothing.js")[0], 404)
        self.assertEqual(self.ask("HEAD", "/")[2], b"")

    def test_a_new_build_is_seen(self):
        time.sleep(0.02)
        (self.page / "index.html").write_text("new")
        self.assertEqual(self.ask("GET", "/")[2], b"new")

    def test_no_page_yet(self):
        site = web.Site(self.app, self.door, self.folder / "nothing", port=self.port, listen=("127.0.0.1", 0))
        self.addCleanup(site.server_close)
        self.assertIn(b"isn't built", site.files.find("/index.html")[0])

    def test_people_files_and_chats(self):
        cookie = self.enter()
        read = lambda path: json.loads(self.ask("GET", path, cookie=cookie)[2])
        self.assertEqual(read("/api/person?who=sharda"), {"id": "sharda"})
        self.assertEqual(self.ask("GET", "/api/person?who=x", cookie=cookie)[0], 404)
        self.assertEqual(read("/api/file?who=sharda&name=notes%2Fa.md")["name"], "notes/a.md")
        self.assertEqual(read("/api/chat?id=lane&before=12"), [{"id": "lane", "before": 12}])
        self.assertEqual(read("/api/chat?id=lane&before=-1"), [{"id": "lane", "before": None}])
        self.assertEqual(self.ask("GET", "/api/chat?" + "a=1&" * 50, cookie=cookie)[0], 400)

    def test_something_breaks_inside(self):
        cookie = self.enter()
        self.app.broken = True
        status, _, data = self.ask("GET", "/api/state", cookie=cookie)
        self.assertEqual(status, 500)
        self.assertNotIn(b"sk-", data)


class Live(Case):
    def listen(self, cookie):
        raw = socket.create_connection(("127.0.0.1", self.port), timeout=8)
        self.addCleanup(raw.close)
        raw.sendall(f"GET /api/live HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {cookie}\r\n\r\n".encode())
        return raw.makefile("rb")

    @staticmethod
    def event(stream):
        while line := stream.readline():
            if line.startswith(b"data: "):
                return json.loads(line[6:])
        return None

    def test_news_come_by_themselves_and_only_when_there_are_any(self):
        stream = self.listen(self.enter())
        self.assertEqual(self.event(stream)["count"], 0)
        self.app.count = 1
        self.site.feed.nudge()
        self.assertEqual(self.event(stream)["count"], 1)
        self.app.count = 2                              # nobody says so, and it is seen all the same
        self.assertEqual(self.event(stream)["count"], 2)

    def test_at_most_two_a_second(self):
        stream, got, until = self.listen(self.enter()), 0, time.monotonic() + 2.2
        self.event(stream)
        stop = threading.Event()

        def busy():
            while not stop.is_set():
                self.app.count += 1
                self.site.feed.nudge()
                time.sleep(0.01)
        threading.Thread(target=busy, daemon=True).start()
        while time.monotonic() < until:
            self.event(stream)
            got += 1
        stop.set()
        self.assertLessEqual(got, 6)
        self.assertGreaterEqual(got, 3)

    def test_twenty_tabs(self):
        cookie = self.enter()
        streams = []
        for _ in range(20):
            streams.append(self.listen(cookie))
            self.assertIsNotNone(self.event(streams[-1]))
        self.assertEqual(len(self.site.feed.streams), web.STREAMS_OF_ONE)
        self.assertIn(b"retry: 20000", streams[0].read())          # ended cleanly, with the wish to come back later
        self.assertEqual(self.ask("GET", "/api/state", cookie=cookie)[0], 200)

    def test_tabs_that_vanish_leave_no_threads_behind(self):
        cookie, before = self.enter(), threading.active_count()
        for _ in range(4):
            raw = socket.create_connection(("127.0.0.1", self.port))
            raw.sendall(f"GET /api/live HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {cookie}\r\n\r\n".encode())
            raw.recv(100)
            raw.close()
        until = time.monotonic() + 8
        while time.monotonic() < until and (self.site.feed.streams or threading.active_count() > before + 3):
            time.sleep(0.1)
        self.assertEqual(self.site.feed.streams, [])
        self.assertLessEqual(threading.active_count(), before + 3)  # the painter and two workers

    def test_nobody_looks_so_nothing_is_drawn(self):
        self.enter()
        drawn = []
        self.site.feed.draw = lambda: drawn.append(1) or {}
        time.sleep(0.8)
        self.assertEqual(drawn, [])

    def test_the_end(self):
        stream = self.listen(self.enter())
        self.event(stream)
        self.site.feed.stop()
        self.assertIsNone(self.event(stream))

    def test_too_many_connections_are_turned_away(self):
        idle = [socket.create_connection(("127.0.0.1", self.port)) for _ in range(web.MOST_CONNECTIONS)]
        time.sleep(0.3)
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as one:
            try:
                self.assertEqual(one.recv(10), b"")
            except ConnectionResetError:
                pass
        [raw.close() for raw in idle]
        time.sleep(0.3)
        self.assertEqual(self.ask("GET", "/")[0], 200)


if __name__ == "__main__":
    unittest.main()
