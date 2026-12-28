"""The way to an Ollama that listens on 127.0.0.1 of a Linux computer.

A container can't reach that address, and opening Ollama to the whole network would be worse than the problem. So this
small program runs in a container that shares the computer's network, listens on a socket file only our own containers
have, and passes every connection on. If no Ollama is there it hangs up, which looks to the caller like any other server
that isn't running.

Only the standard library is used here, and nothing else of the engine.
"""

import asyncio
import contextlib
import os
import signal
import sys

SOCKET = "/wire/ollama.sock"
OLLAMA = "127.0.0.1:11434"
CHUNK = 64 * 1024


async def carry(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
    """Everything one side says goes to the other. When it has finished, the other side is told so."""
    with contextlib.suppress(OSError):
        while data := await source.read(CHUNK):
            target.write(data)
            await target.drain()
        if target.can_write_eof():
            target.write_eof()


async def hang_up(line: asyncio.StreamWriter) -> None:
    line.close()
    with contextlib.suppress(OSError):
        await line.wait_closed()


def way_to(host: str, port: int):
    async def connect(asks: asyncio.StreamReader, answers: asyncio.StreamWriter) -> None:
        try:
            there, back = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=5)
        except (OSError, TimeoutError):
            await hang_up(answers)
            return
        question = asyncio.create_task(carry(asks, back))
        answer = asyncio.create_task(carry(there, answers))
        # The answer decides when it's over. If the caller hangs up early, Ollama hears that and stops thinking.
        await answer
        question.cancel()
        await hang_up(back)
        await hang_up(answers)

    return connect


async def serve(path: str, host: str, port: int) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)  # left over from a container that was killed
    server = await asyncio.start_unix_server(way_to(host, port), path)
    os.chmod(path, 0o660)
    print(f"The way to {host}:{port} is open at {path}", flush=True)
    done = asyncio.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(name, done.set)
    await done.wait()
    server.close()


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    path = given[0] if given else os.environ.get("AW_WAY", SOCKET)
    host, _, port = (os.environ.get("AW_WAY_TO") or OLLAMA).rpartition(":")
    if not host or not port.isdigit():
        print(f"AW_WAY_TO has to look like {OLLAMA}", file=sys.stderr)
        return 2
    asyncio.run(serve(path, host, int(port)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
