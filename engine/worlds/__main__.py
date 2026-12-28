"""python -m worlds: the engine and its page. With a word behind it, one of a few small jobs."""
import sys

HELP = """python -m worlds                              the engine and the page
python -m worlds link                         a link that opens the page, good once and for ten minutes
python -m worlds check FOLDER                 does a world folder fit?
python -m worlds healthz                      ends with 0 when the engine answers
python -m worlds compose [--claude] [--way]   the list of containers
python -m worlds way                          the small container that carries calls to an Ollama on Linux"""


def main(argv: list[str]) -> int:
    job, more = (argv[0] if argv else "serve"), argv[1:]
    if job == "compose":                    # these two need nothing else of the engine
        from worlds.compose import main as compose
        return compose(more) or 0
    if job == "way":
        from worlds.way import main as way
        return way(more) or 0
    if job == "healthz":
        return healthz()
    if job == "serve" and not more:
        from worlds.main import run
        return run()
    if job == "link" and not more:
        return link()
    if job == "check" and len(more) == 1:
        return check(more[0])
    print(HELP, file=sys.stdout if job in ("help", "-h", "--help") else sys.stderr)
    return 0 if job in ("help", "-h", "--help") else 2


def link() -> int:
    """Whoever can type this command could read everything in here anyway, so it needs no password."""
    import os
    from worlds.settings import folder_of
    from worlds.web import Door, host_port
    os.umask(0o077)
    print(f"http://127.0.0.1:{host_port()}/#{Door(folder_of()).new_key()}", flush=True)
    return 0


def check(folder: str) -> int:
    from pathlib import Path
    from worlds import world
    found, problems = world.read(Path(folder))
    for sentence in problems:
        print(sentence)
    if not problems:
        print("Nothing is wrong with it.")
        for hint in found.hints:
            print(f"Only a hint: {hint}")
    return 1 if problems else 0


def healthz() -> int:
    import http.client
    import os

    port = (
        8717
        if os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")
        else int(os.environ.get("AW_PORT") or 8717)
    )
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        link.request("GET", "/healthz")
        return 0 if link.getresponse().status == 200 else 1
    except (OSError, http.client.HTTPException):
        return 1
    finally:
        link.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
