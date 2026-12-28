"""Folders and what is in them: names, copies, limits, archives.

Whatever lies in a room was made by somebody who may be trying something. So nothing in here follows a link, runs up a
path that was only looked at before, or trusts a size, a date or a name.
"""

import contextlib
import errno
import gzip
import os
import secrets
import stat
import tarfile
import time
import zlib
from dataclasses import dataclass

FILE, FOLDER, LINK, OTHER = "file", "folder", "link", "other"
LETTERS, BYTES, DEEP = 100, 255, 12  # the longest name, and how many folders deep a room can be
LINK_LETTERS = 1000
BLOCK = os.sysconf("SC_PAGE_SIZE")  # the least a file takes in memory, and more than it takes on most disks
CHUNK = 256 * 1024
NO_SPACE = (errno.ENOSPC, errno.EDQUOT)
OPEN_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
OPEN_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


class No(Exception):
    """It can't be done, and the words say why. They can be shown to the person."""


class Full(No):
    """There is no space left in the room."""


@dataclass(frozen=True)
class Limits:
    """How much a room can hold. Everything counts as a thing: files, folders and links."""

    size: int = 64 * 1024**2
    things: int = 5000


@dataclass(frozen=True)
class Thing:
    path: str
    kind: str
    mode: int = 0o600
    size: int = 0
    changed: int = 0  # nanoseconds since 1970
    target: str = ""  # of a link

    @property
    def weight(self):
        """What it takes on a disk, holes counted as if they were full."""
        return 0 if self.kind == FOLDER else BLOCK if self.kind == LINK else -(-self.size // BLOCK) * BLOCK


# == Names ==


def good_name(name):
    """Whether it is a name that can be shown, typed and kept: no line breaks, nothing invisible, not too long."""
    return (
        0 < len(name) <= LETTERS
        and name not in (".", "..")
        and "/" not in name
        and name.isprintable()
        and name == name.strip()
        and len(name.encode()) <= BYTES
    )


def good_path(path):
    parts = path.split("/")
    return len(parts) <= DEEP and all(map(good_name, parts))


def own_path(name, home):
    """The path inside a room for whatever a person calls their file. "~/diary.md" and the whole path of their home
    work too."""
    path = name.strip()
    for start in (home + "/", "~/", "./"):
        path = path.removeprefix(start)
    if path.startswith("/") or path == "~" or ".." in path.split("/"):
        raise No("You can only open files in your own room.")
    if not good_path(path):
        raise No("That isn't a name a file can have. Something like notes.md or plans/monday.md works.")
    return path


# == One folder ==


class Folder:
    """A folder that was opened once and is only used through that opening. `acting` says as which Linux user it is
    touched."""

    def __init__(self, path, acting=contextlib.nullcontext):
        self.path, self.acting = path, acting
        with acting():
            self.fd = os.open(path, OPEN_FOLDER)

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextlib.contextmanager
    def _above(self, path):
        """(the opened folder in which the last part of a path lies, that last part). Each folder is opened from the
        one before."""
        *folders, last = path.split("/")
        here = os.dup(self.fd)
        try:
            for name in folders:
                there = os.open(name, OPEN_FOLDER, dir_fd=here)
                os.close(here)
                here = there
            yield here, last
        finally:
            os.close(here)

    def look(self, path):
        """The thing with that path, or None."""
        with self.acting(), contextlib.suppress(FileNotFoundError, NotADirectoryError):
            with self._above(path) as (above, name):
                return _thing(path, name, above)
        return None

    def things(self):
        """(everything that can be kept, the paths of what can't). Folders come before what is in them."""
        found, odd = [], []
        with self.acting():
            self._gather(self.fd, "", found, odd)
        return found, odd

    def _gather(self, folder, start, found, odd):
        for name in sorted(os.listdir(folder)):
            path = start + name
            if not good_path(path):
                odd.append(path)
                continue
            thing = _thing(path, name, folder)
            if thing.kind == OTHER or thing.kind == LINK and not 0 < len(thing.target) <= LINK_LETTERS:
                odd.append(path)
                continue
            found.append(thing)
            if thing.kind == FOLDER:
                with _opened_folder(name, folder) as inner:
                    self._gather(inner, path + "/", found, odd)

    def open(self, path):
        """An opened file. Links, pipes and everything else that isn't a plain file are refused."""
        with self.acting():
            with self._above(path) as (above, name):
                try:
                    fd = os.open(name, OPEN_FILE, dir_fd=above)
                except PermissionError:  # their own file, with rights that keep themselves out
                    os.chmod(name, 0o600, dir_fd=above)
                    fd = os.open(name, OPEN_FILE, dir_fd=above)
        file = os.fdopen(fd, "rb", buffering=0)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            file.close()
            raise No("That isn't a file.")
        return file

    def make_folder(self, path):
        with self.acting(), self._above(path) as (above, name):
            os.mkdir(name, 0o700, dir_fd=above)

    def make_link(self, path, target):
        with self.acting(), self._above(path) as (above, name):
            os.symlink(target, name, dir_fd=above)

    def make_file(self, thing, blocks, lasting=False):
        """Writes a new file. `lasting` waits until it is really on the disk, for a laptop that goes off without a
        word."""
        with self.acting(), self._above(thing.path) as (above, name):
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=above)
            with os.fdopen(fd, "wb", buffering=0) as file:
                for block in blocks:
                    view = memoryview(block)
                    while view:
                        view = view[file.write(view) :]
                os.fchmod(fd, thing.mode)
                with contextlib.suppress(OSError, OverflowError):
                    os.utime(fd, ns=(thing.changed, thing.changed))
                if lasting:
                    os.fsync(fd)

    def take_file(self, path, other):
        """The same file under the same path as in another folder of this disk, without copying it."""
        with self.acting(), self._above(path) as (above, name), other._above(path) as (there, _):
            os.link(name, name, src_dir_fd=there, dst_dir_fd=above, follow_symlinks=False)

    def take_in(self, path, other, name):
        """Moves a finished file from another folder of this disk to a path in here. What had that path before is
        gone."""
        with self.acting(), self._above(path) as (above, last):
            os.rename(name, last, src_dir_fd=other.fd, dst_dir_fd=above)

    def empty(self):
        """Deletes everything in it. Deep towers of folders are taken apart from the top, so that no path gets too
        long."""
        with self.acting():
            while names := os.listdir(self.fd):
                for name in names:
                    if not _unlinked(name, self.fd):
                        with _opened_folder(name, self.fd) as inner:
                            for child in os.listdir(inner):
                                if not _unlinked(child, inner):
                                    os.chmod(child, 0o700, dir_fd=inner)
                                    os.rename(child, secrets.token_hex(8), src_dir_fd=inner, dst_dir_fd=self.fd)
                        os.rmdir(name, dir_fd=self.fd)


def _thing(path, name, folder):
    about = os.stat(name, dir_fd=folder, follow_symlinks=False)
    kind = {stat.S_IFREG: FILE, stat.S_IFDIR: FOLDER, stat.S_IFLNK: LINK}.get(stat.S_IFMT(about.st_mode), OTHER)
    target = os.readlink(name, dir_fd=folder) if kind == LINK else ""
    if target and not target.isprintable():
        kind = OTHER
    # Only whether it can be run is kept of the rights. A room is closed to everybody else anyway.
    mode = 0o700 if kind == FOLDER or about.st_mode & 0o100 else 0o600
    changed = min(max(about.st_mtime_ns, 0), time.time_ns())
    return Thing(path, kind, mode, about.st_size if kind == FILE else 0, changed, target)


@contextlib.contextmanager
def _opened_folder(name, folder):
    """Opens a folder in a folder, also one whose rights keep its own owner out."""
    mode = os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode
    if stat.S_ISDIR(mode) and mode & 0o700 != 0o700:
        os.chmod(name, 0o700, dir_fd=folder)
    fd = os.open(name, OPEN_FOLDER, dir_fd=folder)
    try:
        yield fd
    finally:
        os.close(fd)


def _unlinked(name, folder):
    try:
        os.unlink(name, dir_fd=folder)
        return True
    except IsADirectoryError:
        return False


# == Copies ==


def choose(things, limits):
    """(what fits, the paths of what doesn't). Small things go first, so that one giant can't push a diary out."""
    fits, left, size = {"": None}, [], 0
    for thing in sorted(things, key=lambda thing: (thing.kind != FOLDER, thing.weight, thing.path)):
        inside = thing.path.rpartition("/")[0] in fits
        if inside and len(fits) <= limits.things and size + thing.weight <= limits.size:
            fits[thing.path] = thing
            size += thing.weight
        else:
            left.append(thing.path)
    return [thing for thing in fits.values() if thing], left


def copy(source, target, limits, before=None, lasting=False):
    """Copies a folder into an empty one and returns the paths of what stayed behind.

    What is still the same in `before`, an older copy on the target's disk, is taken from there instead of written
    again.
    """
    things, odd = source.things()
    fits, left = choose(things, limits)
    for thing in fits:
        if thing.kind == FOLDER:
            target.make_folder(thing.path)
        elif thing.kind == LINK:
            target.make_link(thing.path, thing.target)
        elif before and before.look(thing.path) == thing and _same(source, before, thing.path):
            target.take_file(thing.path, before)
        else:
            with source.open(thing.path) as file:
                target.make_file(thing, _blocks(file, thing.size), lasting)
    return odd + left


def _blocks(file, size):
    """What is in a file, but never more than it was going to be."""
    while size > 0 and (block := file.read(min(size, CHUNK))):
        size -= len(block)
        yield block


def _same(one, other, path):
    with one.open(path) as first, other.open(path) as second:
        while True:
            block = first.read(CHUNK)
            if block != second.read(CHUNK):
                return False
            if not block:
                return True


# == Archives ==


def pack(folder, file):
    """Writes everything in a folder into one .tar.gz."""
    things, _ = folder.things()
    with tarfile.open(fileobj=file, mode="w:gz", compresslevel=3, format=tarfile.PAX_FORMAT) as archive:
        for thing in things:
            entry = tarfile.TarInfo(thing.path)
            entry.mode, entry.mtime = thing.mode, thing.changed // 10**9
            if thing.kind == FILE:
                entry.size = thing.size
                with folder.open(thing.path) as content:
                    archive.addfile(entry, content)
            else:
                entry.type = tarfile.DIRTYPE if thing.kind == FOLDER else tarfile.SYMTYPE
                entry.linkname = thing.target
                archive.addfile(entry)


def unpack(file, folder, limits):
    """Fills an empty folder from an archive. It is read as if a stranger had made it: only plain things with good
    names, up to the limits, and nothing outside the folder. Anything else means that this isn't a copy of a room."""
    things, size = 0, 0
    try:
        whole = _Measured(gzip.GzipFile(fileobj=file), limits.size + 4 * BLOCK * limits.things)
        with tarfile.open(fileobj=whole, mode="r|") as archive:
            for entry in archive:
                kind = FILE if entry.isreg() else FOLDER if entry.isdir() else LINK if entry.issym() else OTHER
                thing = Thing(
                    entry.name,
                    kind,
                    0o700 if entry.mode & 0o100 else 0o600,
                    entry.size if kind == FILE else 0,
                    min(max(int(entry.mtime * 10**9), 0), time.time_ns()),
                    entry.linkname if kind == LINK else "",
                )
                things, size = things + 1, size + thing.weight
                if things > limits.things or size > limits.size:
                    raise Full("The copy holds more than a room can.")
                if not good_path(thing.path) or kind == OTHER or len(thing.target) > LINK_LETTERS:
                    raise No("This isn't a copy of a room.")
                if kind == FOLDER:
                    folder.make_folder(thing.path)
                elif kind == LINK:
                    folder.make_link(thing.path, thing.target)
                else:
                    content = archive.extractfile(entry)
                    folder.make_file(thing, _blocks(content, thing.size), lasting=True)
    except (tarfile.TarError, zlib.error, EOFError, OSError, ValueError, OverflowError) as error:
        if isinstance(error, OSError) and error.errno in NO_SPACE:
            raise
        raise No("This isn't a copy of a room.") from error


class _Measured:
    """A few bytes can unfold into gigabytes. This one stops before."""

    def __init__(self, file, most):
        self.file, self.left = file, most

    def read(self, size):
        data = self.file.read(size)
        self.left -= len(data)
        if self.left < 0:
            raise Full("The copy holds more than a room can.")
        return data
