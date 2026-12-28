"""Copies of a world: one a day, the last seven of them, and one whenever somebody starts over."""
from collections.abc import Iterable
from pathlib import Path
import shutil
import time

from . import log, where

KEPT = 7


def make(target: Path, store, rooms, who: Iterable[str]) -> None:
    """The ledger and the rooms, whole or not at all. Raises what went wrong."""
    making = target.with_name(f".{target.name}.making")
    shutil.rmtree(making, ignore_errors=True)
    making.mkdir(parents=True, mode=0o700)
    try:
        store.backup(making / "ledger.db")
        for one in who:
            (making / "rooms").mkdir(exist_ok=True, mode=0o700)
            rooms.pack(one, making / "rooms" / f"{one}.tar.gz")
        if target.exists():
            shutil.rmtree(target)
        making.rename(target)
    finally:
        shutil.rmtree(making, ignore_errors=True)


def today() -> str:
    return time.strftime("%Y-%m-%d")


def daily(folder: Path, store, rooms, who: Iterable[str]) -> bool:
    """True when there is a copy of today. A copy without the rooms is better than none."""
    target = folder / today()
    if target.exists():
        return True
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        make(target, store, rooms, who)
    except Exception as error:
        try:
            make(target, store, rooms, ())
            log(f"Today's copy of the world is without the rooms, they couldn't be read ({where(error)})")
        except Exception as again:
            log(f"Today's copy of the world didn't work ({where(again)}). Is the disk full?")
            return False
    for old in sorted(kept for kept in folder.iterdir() if kept.is_dir() and not kept.name.startswith("."))[:-KEPT]:
        shutil.rmtree(old, ignore_errors=True)
    return True
