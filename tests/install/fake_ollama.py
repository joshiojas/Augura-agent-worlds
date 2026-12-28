#!/usr/bin/env python3
"""A pretend Ollama. It has one model, can fetch another, and answers every question in the asked shape by dice.

    python3 tests/install/fake_ollama.py 11434
"""

import json
import random
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = "pretend:1b"
WORDS = "I will bring tea and the blue umbrella before the rain comes, if the scooter starts today".split()


def fits(shape: dict, depth: int = 0):
    """Something small that this JSON schema allows."""
    if "const" in shape:
        return shape["const"]
    if "enum" in shape:
        return random.choice(shape["enum"])
    for many in ("anyOf", "oneOf"):
        if many in shape:
            return fits(random.choice(shape[many]), depth + 1)
    kind = shape.get("type", "string")
    if isinstance(kind, list):
        kind = kind[0]
    if kind == "object":
        return {name: fits(part, depth + 1) for name, part in shape.get("properties", {}).items()}
    if kind == "array":
        return [fits(shape["items"], depth + 1) for _ in range(max(1, shape.get("minItems", 1)))]
    if kind in ("integer", "number"):
        low = shape.get("minimum", 1)
        return random.randint(low, min(shape.get("maximum", low + 9), low + 9))
    if kind == "boolean":
        return True
    return " ".join(random.sample(WORDS, 6))[: shape.get("maxLength", 200)]


class Ollama(BaseHTTPRequestHandler):
    models = [HERE]

    def do_GET(self):
        if self.path == "/api/version":
            self.answer({"version": "0.40.0"})
        elif self.path == "/api/tags":
            about = {"size": 1_300_000_000, "capabilities": ["completion"]}
            self.answer({"models": [{"name": name} | about for name in self.models]})
        elif self.path == "/api/ps":
            self.answer({"models": []})
        else:
            self.answer({"error": "not found"}, status=404)

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if self.path == "/api/chat":
            said = json.dumps(fits(asked["format"])) if asked.get("format") else "Hello, I am here."
            middle = len(said) // 2
            halves = said[:middle], said[middle:]
            parts = [{"message": {"role": "assistant", "content": half}, "done": False} for half in halves]
            counted = {"done_reason": "stop", "prompt_eval_count": 900, "eval_count": 40}
            if asked.get("stream") is False:
                parts = [{"message": {"role": "assistant", "content": said}, "done": True} | counted]
            else:
                parts.append({"message": {"content": ""}, "done": True} | counted)
            self.answer(*parts)
        elif self.path == "/api/pull":
            half = {"status": "pulling 0123", "digest": "sha256:0123", "total": 100, "completed": 50}
            whole = half | {"completed": 100}
            self.answer({"status": "pulling manifest"}, half, whole, wait=0.3)
            self.models.append(asked["model"])      # the real one has it too before it says so
            self.wfile.write(b'{"status": "success"}\n')
        else:
            self.answer({"done": True})

    def answer(self, *lines, status: int = 200, wait: float = 0):
        self.send_response(status)
        self.send_header("content-type", "application/x-ndjson")
        self.end_headers()
        for line in lines:
            self.wfile.write(json.dumps(line).encode() + b"\n")
            self.wfile.flush()
            time.sleep(wait)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Ollama).serve_forever()
