#!/usr/bin/env python3
"""Plays `docker` for the tests of the script. What it has stands in the folder $FAKE:

    said.json    the wrong things it should say: [[pattern, text, how many times], ...]
    has.json     its images and what is running
    calls.log    one line for each call
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

FAKE = Path(os.environ["FAKE"])
ENGINE = Path(__file__).resolve().parents[2] / "engine" / "worlds" / "compose.py"


def load(name: str, otherwise):
    file = FAKE / name
    return json.loads(file.read_text()) if file.exists() else otherwise


def refuse(call: str) -> None:
    """Ends here if the test wants this call to go wrong."""
    wrong = load("said.json", [])
    for entry in wrong:
        if entry[2] and re.search(entry[0], call):
            entry[2] -= 1
            (FAKE / "said.json").write_text(json.dumps(wrong))
            print(entry[1], file=sys.stderr)
            sys.exit(1)


def compose(words: list[str], has: dict) -> str:
    file = Path(words[words.index("-f") + 1])
    services = re.findall(r"(?m)^  (\w+):\n    <<", file.read_text()) if file.exists() else []
    setting = dict(line.split("=", 1) for line in (file.parent / ".env").read_text().splitlines())
    job, more = words[words.index("-f") + 2], words[words.index("-f") + 3:]
    if job in ("up", "start"):
        for service in [word for word in more if not word.startswith("-")] or services:
            has["running"][service] = setting[f"AW_IMAGE_{'WORLD' if service == 'way' else service.upper()}"]
    elif job in ("stop", "down"):
        has["running"] = {}
    elif job == "pull":
        has["images"] += [setting[f"AW_IMAGE_{service.upper()}"] for service in more]
    elif job == "config":
        return "\n".join(services)
    elif job == "ps":
        if "paused" in more:
            return ""
        return "\n".join(more[-1:] if more[-1] in services else has["running"])
    elif job == "exec":
        if "world" not in has["running"]:
            sys.exit(1)
        return f"http://127.0.0.1:{setting['AW_PORT']}/#key" if more[-1] == "link" else ""
    return ""


def main() -> None:
    words = sys.argv[1:]
    call = " ".join(words)
    with (FAKE / "calls.log").open("a") as log:
        log.write(call + "\n")
    refuse(call)
    has = load("has.json", {"images": [], "running": {}})
    said = ""
    if words[0] == "--version":
        said = "Docker version 29.1.0, build abc"
    elif words[0] == "version":
        said = os.environ.get("FAKE_ENGINE", "Engine containerd runc ") if "Components" in call else "29.1.0"
    elif words[0] == "info":
        said = "linux" if "OSType" in call else os.environ.get("FAKE_SYSTEM", "Ubuntu 24.04 LTS")
    elif words[:2] == ["compose", "version"]:
        said = "Docker Compose version v5.0.0"
    elif words[0] == "compose":
        said = compose(words, has)
    elif words[0] == "pull":
        has["images"].append(words[-1])
    elif words[0] == "build":
        has["images"].append(words[words.index("-t") + 1])
    elif words[:2] == ["image", "inspect"]:
        if words[2] not in has["images"]:
            sys.exit(1)
    elif words[:2] == ["image", "rm"]:
        has["images"] = [image for image in has["images"] if image not in words]
    elif words[0] == "run" and "compose" in words:
        command = [sys.executable, str(ENGINE), *words[words.index("compose") + 1:]]
        said = subprocess.run(command, capture_output=True, text=True, check=True).stdout.rstrip("\n")
    elif words[1:2] == ["ls"] and any(
        not word.startswith("-") and before != "--filter" for before, word in zip(words[1:], words[2:])
    ):
        sys.exit(f"'docker {words[0]} ls' accepts no arguments")
    elif words[:2] == ["container", "ls"]:
        said = "\n".join(has["running"].values() if "{{.Image}}" in call else has["running"])
    elif words[:2] == ["container", "rm"]:
        has["running"] = {}
    elif words[0] == "inspect":
        said = "0" if "RestartCount}}" in words[2] and "Status" not in words[2] else "running 0 healthy"
    (FAKE / "has.json").write_text(json.dumps(has))
    if said:
        print(said)


if __name__ == "__main__":
    main()
