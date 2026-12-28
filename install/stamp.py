#!/usr/bin/env python3
"""Makes the files of a release: the two scripts with the exact sum of every image in them, and a list of their sums.

    install/stamp.py --out dist --world sha256:... --openclaw sha256:... --rooms sha256:...

An image that is named by its sum can't be exchanged for another one later, not even by us.
"""

import argparse
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROGRAMS = ("world", "openclaw", "rooms")


def version() -> str:
    return (HERE.parent / "VERSION").read_text(encoding="ascii").strip()


def put(text: str, name: str, value: str) -> str:
    """Replaces the one line `NAME=...` (sh) or `$Name = '...'` (PowerShell)."""
    shell = rf"(?m)^{name}=.*$"
    power = rf"(?mi)^(\s*\${name}) = .*$"
    text, in_shell = re.subn(shell, lambda _: f"{name}={value}", text)
    text, in_power = re.subn(power, lambda found: f"{found[1]} = '{value}'", text)
    if in_shell + in_power != 1:
        raise SystemExit(f"{name} stands {in_shell + in_power} times in the script, and has to stand there once")
    return text


def stamp(text: str, images: str, tags: dict[str, str], release: str, releases: str | None = None) -> str:
    """`tags` holds what comes after the name of each image: "@sha256:..." or ":0.1.0"."""
    text = put(text, "VERSION", release)
    text = put(text, "IMAGES", images)
    for program in PROGRAMS:
        text = put(text, program.upper(), f"{images}/{program}{tags[program]}")
    return put(text, "RELEASES", releases) if releases else text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="the folder for the files")
    parser.add_argument("--images", default="ghcr.io/joshiojas/augura-agent-worlds", help="where the images lie")
    parser.add_argument("--version", default=version(), help="if it isn't the one in the file VERSION, for tests")
    parser.add_argument("--releases", help="where the releases lie, for tests")
    for program in PROGRAMS:
        parser.add_argument(f"--{program}", required=True, help="sha256:... of the image, or a tag, for tests")
    given = parser.parse_args()

    tags = {}
    for program in PROGRAMS:
        tag = getattr(given, program)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}|[\w][\w.-]*", tag):
            raise SystemExit(f"--{program} has to be sha256: and 64 letters, not {tag!r}")
        tags[program] = ("@" if tag.startswith("sha256:") else ":") + tag

    given.out.mkdir(parents=True, exist_ok=True)
    sums = []
    for name in ("worlds.sh", "worlds.ps1"):
        text = stamp((HERE / name).read_text(encoding="ascii"), given.images, tags, given.version, given.releases)
        (given.out / name).write_bytes(text.encode("ascii"))
        sums.append(f"{hashlib.sha256(text.encode('ascii')).hexdigest()}  {name}\n")
    (given.out / "SHA256SUMS").write_text("".join(sums), encoding="ascii")


if __name__ == "__main__":
    main()
