"""Writes OpenClaw's settings: one gateway, and in it one agent for each person.

OpenClaw can do many things, and here it does one: it asks an AI in somebody's name. Everything else is switched off,
because nobody here may touch the computer, and because a gateway that only thinks needs half the memory.

OpenClaw reads the file again by itself when it changes, so people can move in and out while it runs.
"""

import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets

from .web import write_private

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
OPENCLAW = "2026.12.22"  # the version these settings were written for, see openclaw/package.json
METER = "http://world:8718/v1"
GATEWAY = 18789
# Asks the trial questions of the setup, NOBODY[with Claude Code]. Each way of thinking has its own name, so that one
# can tell from outside which settings OpenClaw has read.
NOBODY = {False: "0-trial", True: "0-trial-claude"}
PATIENCE = 3600  # seconds. The mind decides what takes too long, not OpenClaw
CLAUDE = "anthropic/haiku"  # OpenClaw's short name for the smallest one. It uses the least of somebody's plan


class Brain:
    """claw: the folder OpenClaw reads. keep: a folder of our own, for the one secret all others are made of."""

    def __init__(self, claw: Path | str, keep: Path | str, meter: str = METER, port: int = GATEWAY):
        self.file, self.meter, self.port = Path(claw) / "openclaw.json", meter, port
        self.root = self._root(Path(keep) / "openclaw.secret")

    @staticmethod
    def _root(file: Path) -> bytes:
        try:
            kept = file.read_text().strip()
        except FileNotFoundError:
            kept = ""
        if len(kept) != 64:
            kept = secrets.token_hex(32)
            write_private(file, kept)
        return kept.encode()

    def secret(self, name: str) -> str:
        """The word with which somebody shows the meter who they are. `gateway` is the one the mind shows OpenClaw."""
        return hmac.new(self.root, name.encode(), hashlib.sha256).hexdigest()

    def whose(self, secret: str, people: list[str]) -> str | None:
        return next((who for who in people if hmac.compare_digest(self.secret(who).encode(), secret.encode())), None)

    def write(self, people: list[str], claude: bool = False) -> bool:
        """True when there was something new to write."""
        text = json.dumps(self.settings(people, claude), indent=1)
        try:
            if self.file.read_text() == text:
                return False
        except OSError:
            pass
        write_private(self.file, text)
        return True

    def settings(self, people: list[str], claude: bool = False) -> dict:
        """Everything OpenClaw has to know. With `claude` they think with the watcher's own Claude Code instead."""
        nobody = NOBODY[claude]
        everybody = [nobody, *people]
        for who in everybody:
            if not NAME.fullmatch(who):
                raise ValueError(f"{who!r} can't be the name of an agent")
        plugins = {
            "only-their-words": {"enabled": True, "hooks": {"allowConversationAccess": True, "allowModelRequest": True}}
        }
        defaults = {
            "skipBootstrap": True,
            "contextInjection": "never",
            "skills": [],
            "systemAgent": {"agentId": nobody},
            "timeoutSeconds": PATIENCE,
            "maxConcurrent": 8,
            "compaction": {"enabled": False, "idle": False},
        }
        if claude:
            plugins["anthropic"] = {"enabled": True, "config": {"managedNativeTools": {"default": []}}}
            # It keeps up to 16 Claude Codes warm, and closes some when the computer has less memory left than this.
            defaults |= {
                "models": {"anthropic/*": {"agentRuntime": {"id": "claude-cli"}}},
                "cliLiveSessionMinFreeMiB": 300,
                "thinkingDefault": "low",
            }
        return {
            # Says that these settings are of today, otherwise OpenClaw rewrites them for its newest version first.
            "meta": {
                "lastTouchedVersion": OPENCLAW,
                "migrations": {
                    "skillWorkshopPlugin": True,
                    "modelPolicyAllowlist": True,
                    "skillLibraryToolSplit": True,
                },
            },
            "gateway": {
                "mode": "local",
                "port": self.port,
                "bind": "lan",
                "auth": {"mode": "token", "token": self.secret("gateway")},
                "http": {"endpoints": {"chatCompletions": {"enabled": True}}},
                "controlUi": {"enabled": False},
                "terminal": {"enabled": False},
                "cliAgents": {"enabled": False},
                "resources": {"profile": "lean", "memoryBudgetMiB": 1024},
            },
            "agents": {
                "ownership": "explicit",
                "defaults": defaults,
                "entries": {who: self._agent(who, claude) for who in everybody},
            },
            "models": {
                "mode": "replace",
                "catalogRefresh": {"enabled": False},
                "providers": {} if claude else {f"p-{who}": self._provider(who) for who in everybody},
            },
            "plugins": {
                "allow": list(plugins),
                "deny": ["skill-workshop"],
                "slots": {"memory": "none"},
                "load": {"paths": ["/app/only-their-words"]},
                "entries": plugins,
            },
            "tools": {"allow": [], "deny": ["*"], "toolSearch": False},
            "session": {"notifyOnCreate": False},
            "logging": {"level": "silent", "consoleLevel": "warn", "audit": {"enabled": False}},
            **{name: {"enabled": False} for name in ("browser", "cron", "telemetry", "diagnostics")},
            "discovery": {"mdns": {"mode": "off"}},
            "update": {"checkOnStart": False},
        }

    def _agent(self, who: str, claude: bool) -> dict:
        return {
            "name": who,
            "workspace": f"/tmp/openclaw/rooms/{who}",
            "model": {"primary": CLAUDE if claude else f"p-{who}/mind"},
        }

    def _provider(self, who: str) -> dict:
        """The meter, as if it were the AI. Everybody comes with a secret of their own, so it knows who is asking."""
        nothing = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
        return {
            "baseUrl": self.meter,
            "apiKey": self.secret(who),
            "api": "openai-completions",
            "timeoutSeconds": PATIENCE,
            "models": [
                {
                    "id": "mind",
                    "name": "mind",
                    "reasoning": False,
                    "input": ["text"],
                    "contextWindow": 1_000_000,
                    "maxTokens": 4000,
                    "cost": nothing,
                }
            ],
        }
