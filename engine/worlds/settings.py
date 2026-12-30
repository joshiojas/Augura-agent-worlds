"""What the person chose, and their keys. Two files in the folder of the engine that nobody else can read."""
from collections.abc import Callable
import json
import os
from pathlib import Path
import threading
import time

from . import hide, log
from .web import write_private

HERE = Path(__file__).resolve().parents[2]              # the folder with engine/, page/ and worlds/
LIMITS = {
    "ollama": {"thoughts_a_day": 3000, "tokens_a_day": None, "pace": "lively"},     # costs nothing but warmth
    "key": {"thoughts_a_day": 1000, "tokens_a_day": 3_000_000, "pace": "lively"},   # nobody should wake up to a bill
    "claude": {"thoughts_a_day": 400, "tokens_a_day": 1_500_000, "pace": "calm"},
}
START = {"ai": None, "limits": None, "trial": None, "pull": None, "unfinished": None, "models": {}, "regions": {}}


def in_container() -> bool:
    return any(Path(sign).exists() for sign in ("/.dockerenv", "/run/.containerenv"))


def folder_of(env=os.environ) -> Path:
    """Where the engine keeps everything it writes."""
    return Path(env.get("AW_FOLDER") or ("/world" if in_container() else HERE / ".world"))


def _hide(key: str) -> None:
    """An access key of Amazon has two parts, and neither of them may be read anywhere."""
    for part in (key, *key.split(":")):
        hide(part)


class Settings:
    """Safe from every thread. What it hands out are copies."""

    def __init__(self, folder: Path | str, ollama: str = ""):
        self.folder, self.ollama = Path(folder), ollama
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._lock, self._listeners = threading.RLock(), []
        self._sweep()
        self._kept = START | self._read("settings.json")
        self._keys = {str(name): str(key) for name, key in self._read("keys.json").items()}
        for key in self._keys.values():
            _hide(key)

    def _read(self, name: str) -> dict:
        file = self.folder / name
        try:
            kept = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(kept, dict):
                raise ValueError
            return kept
        except FileNotFoundError:
            return {}
        except ValueError:
            aside = file.with_name(f"{name}.broken-{int(time.time())}")
            file.rename(aside)
            log(f"{name} can't be read, so it begins empty. The old one is kept as {aside.name}")
            return {}

    def _copy(self, name: str):
        with self._lock:
            return json.loads(json.dumps(self._kept[name]))

    # == what the other parts read ==

    @property
    def ai(self) -> dict | None:
        """{"kind": "ollama" | "key" | "claude", "provider": str | None, "model": str}"""
        return self._copy("ai")

    @property
    def limits(self) -> dict:
        """{"thoughts_a_day", "tokens_a_day", "pace"}, as somebody set them for this kind of AI. What is right for one
        that costs nothing would be a bill with a key."""
        kind = (self.ai or {}).get("kind", "ollama")
        return (self._copy("limits") or {}).get(kind) or dict(LIMITS[kind])

    def key(self, provider: str) -> str | None:
        """Only for the call to that company. Never for a log, an error or the page."""
        with self._lock:
            return self._keys.get(provider)

    def changed(self, function: Callable[[], None]) -> None:
        """function() is called after every change, by whoever made it."""
        self._listeners.append(function)

    # == what the setup keeps ==

    def get(self, name: str):
        return self._copy(name)

    def put(self, **changes) -> None:
        with self._lock:
            unknown = set(changes) - set(START)
            if unknown:
                raise KeyError(f"no such setting: {', '.join(sorted(unknown))}")
            new = self._kept | changes
            if changes.get("limits"):
                kind = (new["ai"] or {}).get("kind", "ollama")
                new["limits"] = (self._kept["limits"] or {}) | {kind: changes["limits"]}
            write_private(self.folder / "settings.json", json.dumps(new, ensure_ascii=False, indent=1))
            self._kept = new
        self._tell()

    def keep_key(self, provider: str, key: str | None) -> None:
        """None forgets it."""
        if key:
            _hide(key)
        with self._lock:
            new = {name: old for name, old in self._keys.items() if name != provider} | ({provider: key} if key else {})
            write_private(self.folder / "keys.json", json.dumps(new))
            self._keys = new
            if not key:                                 # one that was put aside can hold it too
                self._sweep("keys.json.broken-*")
        self._tell()

    def _sweep(self, *more: str) -> None:
        """Whoever is killed while a key is written leaves half of the work behind, with the key in it."""
        for pattern in (".keys.json.*", *more):
            for old in self.folder.glob(pattern):
                try:
                    old.unlink(missing_ok=True)
                except OSError:
                    log(f"{old.name} can't be deleted, and there may be a key in it")

    def _tell(self) -> None:
        for function in list(self._listeners):
            function()
