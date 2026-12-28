"""Augura Agent Worlds: a small world of people who are played by an AI."""
import os
import sys
import threading
import time
import unicodedata

VERSION = os.environ.get("AW_VERSION") or "dev"
PYTHONS_OWN = os.path.dirname(os.__file__)

HIDDEN_SIGNS = ("Cc", "Cf", "Cs", "Zl", "Zp")
_hidden: set[str] = set()
_lock = threading.Lock()


def hide(secret: str | None) -> None:
    """From now on this text never shows up in the log, whoever writes it there."""
    if secret and len(secret) >= 6:
        with _lock:
            _hidden.add(secret)


def clean(words: str) -> str:
    """The same words with every hidden text covered."""
    with _lock:
        hidden = sorted(_hidden, key=len, reverse=True)
    for secret in hidden:
        words = words.replace(secret, "(hidden)")
    return words


def log(words: object) -> None:
    """One plain line for whoever reads the log. Few of them, please."""
    line = clean(str(words))[:1000]
    # Some of it comes from an AI or a stranger, and a terminal does what invisible signs tell it.
    line = "".join(" " if unicodedata.category(sign) in HIDDEN_SIGNS else sign for sign in line)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {line}", file=sys.stdout, flush=True)


def where(error: BaseException) -> str:
    """What broke and in which line, for the log. Without the error's own words, they can hold anything."""
    trace, place = error.__traceback__, ""
    while trace:
        file = trace.tb_frame.f_code.co_filename
        pythons = file.startswith(("<", PYTHONS_OWN)) and "site-packages" not in file
        if not place or "worlds" in file or not pythons:  # a module can lie anywhere
            place = f"{os.path.basename(file)} line {trace.tb_lineno}"
        trace = trace.tb_next
    return f"{type(error).__name__} in {place}" if place else type(error).__name__
