"""Stand-ins for the tests of the thinking: an AI that answers what the test says, and an OpenClaw that passes on."""

from base64 import b64decode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
import threading
import time

SHAPE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["feeling", "thought", "do"],
    "properties": {
        "feeling": {"enum": ["calm", "sad"]},
        "thought": {"type": "string", "maxLength": 160},
        "do": {
            "type": "array",
            "minItems": 1,
            "maxItems": 3,
            "items": {
                "anyOf": [
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["op", "hours"],
                        "properties": {
                            "op": {"enum": ["sleep"]},
                            "hours": {"type": "integer", "minimum": 1, "maximum": 9},
                        },
                    }
                ]
            },
        },
    },
}


class Server:
    """answer(path, body, headers, send) is called for every request. send(status, body or list of lines, headers)."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []
        me = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                self.go(None)

            def do_POST(self):
                self.go(json.loads(self.rfile.read(int(self.headers["content-length"]))))

            def go(self, body):
                headers = {name.lower(): value for name, value in self.headers.items()}
                me.asked.append((self.path, body, headers))
                try:
                    me.answer(self.path, body, headers, self.send)
                except OSError:
                    pass
                self.close_connection = True

            def send(self, status, body=b"", headers=None):
                self.send_response(status)
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.send_header("connection", "close")
                self.end_headers()
                for part in [body] if isinstance(body, (bytes, str, dict)) else body:
                    data = json.dumps(part) if isinstance(part, dict) else part
                    self.wfile.write(data.encode() if isinstance(data, str) else data)
                    self.wfile.flush()

        class Quiet(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *args):
                pass

        self.http = Quiet(("127.0.0.1", 0), Handler)
        self.port = self.http.server_port
        self.address = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.http.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()


def events(*all, done=True):
    return [f"data: {json.dumps(event)}\n\n" for event in all] + ["data: [DONE]\n\n"] * done


def ollama_says(text, tokens_in=100, tokens_out=20, why="stop"):
    half = len(text) // 2
    return [
        json.dumps(line) + "\n"
        for line in (
            {"message": {"content": text[:half]}, "done": False},
            {"message": {"content": text[half:]}, "done": False},
            {
                "message": {"content": ""},
                "done": True,
                "done_reason": why,
                "prompt_eval_count": tokens_in,
                "eval_count": tokens_out,
            },
        )
    ]


class OpenClaw:
    """Does what the real one does with our plugin: unpacks the question and asks the meter in that person's name."""

    def __init__(self, brain, meter_port):
        self.brain, self.meter_port = brain, meter_port
        self.extra: dict = {}  # added to what the meter gets
        self.said = None  # answers this instead of asking the meter
        self.broken = False  # hangs up in the middle
        self.plugin = True  # is ours loaded? The very slow ones come up without it
        self.stuck = None  # an event: takes the question and only goes on when it is set
        self.server = Server(self.answer)
        self.address = f"127.0.0.1:{self.server.port}"

    def people(self):
        return list(json.loads(self.brain.file.read_text())["agents"]["entries"])

    def answer(self, path, body, headers, send):
        if headers["authorization"] != f"Bearer {self.brain.secret('gateway')}":
            return send(401, {"error": {"message": "Unauthorized"}})
        if path == "/only-their-words":
            return send(200, {"ready": True}) if self.plugin else send(404, {"error": {"message": "Not found"}})
        if path == "/v1/models":
            return send(200, {"data": [{"id": f"openclaw/{who}"} for who in self.people()]})
        if self.stuck:
            self.stuck.wait(20)
        if self.said:
            return send(*self.said)
        who = body["model"].removeprefix("openclaw/")
        question = json.loads(b64decode(body["messages"][0]["content"].removeprefix("look:").removesuffix(":look")))
        link = http.client.HTTPConnection("127.0.0.1", self.meter_port, timeout=60)
        passed = {
            "model": "mind",
            "stream": True,
            "messages": [
                {"role": "system", "content": question["system"]},
                {"role": "user", "content": question["user"]},
            ],
            **self.extra,
        }
        link.request(
            "POST", "/v1/chat/completions", json.dumps(passed), {"authorization": f"Bearer {self.brain.secret(who)}"}
        )
        reply = link.getresponse()
        if self.broken:
            raise OSError
        try:
            text = reply.read().decode()
        except http.client.HTTPException:
            text = ""
        if reply.status != 200 or "[DONE]" not in text:
            return send(500, {"error": {"message": "internal error"}})
        pieces = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: {")]
        said = "".join(choice["delta"].get("content", "") for piece in pieces for choice in piece["choices"])
        send(
            200,
            {"choices": [{"message": {"content": said}, "finish_reason": "stop"}], "usage": pieces[-1].get("usage")},
        )


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while not true():
        if time.monotonic() > end:
            raise AssertionError("it never happened")
        time.sleep(0.01)
