"""Prints the list of containers for Docker Compose.

The image brings its own list along, so the script on the computer and the programs in the image always fit together:

    docker run --rm IMAGE compose [--claude] [--way]

Only the standard library is used here, and nothing else of the engine.
"""

import argparse

DESKTOP_OLLAMA = "http://host.docker.internal:11434"
SOCKET_OLLAMA = "unix:/wire/ollama.sock"

HEAD = """\
# Augura Agent Worlds. The program writes this file itself, so changes made here get lost.
# What can be set stands in the file .env beside it.

x-locked: &locked
  read_only: true
  cap_drop: [ALL]
  security_opt: ["no-new-privileges:true"]
  init: true
  restart: unless-stopped
  logging: { driver: json-file, options: { max-size: 5m, max-file: "2" } }

services:
"""

# The page is published on 127.0.0.1 only: nobody else in the network can open it.
WORLD = """\
  # The engine, the page, and the meter every thought goes through.
  world:
    <<: *locked
    image: ${AW_IMAGE_WORLD:?}
    user: "1000:1000"
    networks: [front, think]
    ports: ["127.0.0.1:${AW_PORT:-8717}:8717"]
    volumes: ["world:/world", "claw:/claw", "wire:/wire"]
    tmpfs: ["/tmp:size=64m,mode=1777,nosuid,nodev"]
    environment:
      AW_PORT: ${AW_PORT:-8717}
      AW_OLLAMA: ${AW_OLLAMA:-OLLAMA}
      AW_OLLAMA_SEEN: ${AW_OLLAMA_SEEN:-}
      AW_MEMORY_GB: ${AW_MEMORY_GB:-}
      AW_GRAPHICS_GB: ${AW_GRAPHICS_GB:-}
      AW_CHIP: ${AW_CHIP:-}
      AW_CLAUDE: ${AW_CLAUDE:-}
      AW_COMMAND: ${AW_COMMAND:-worlds}
    depends_on: DEPENDS
    mem_limit: 768m
    pids_limit: 256
    stop_grace_period: 20s
"""

# Its tools are off and it reaches only `world`. Only somebody's own Claude Code needs the internet from in here.
OPENCLAW = """\

  # One OpenClaw gateway in which every person is an agent of their own. It thinks and does nothing else.
  openclaw:
    <<: *locked
    image: ${AW_IMAGE_OPENCLAW:?}
    user: "1000:1000"
    networks: NETWORKS
    volumes: ["claw:/claw"]
    tmpfs: ["/tmp:size=256m,mode=1777,nosuid,nodev"]
    mem_limit: 3g
    pids_limit: 512
    stop_grace_period: 10s
"""

# Root in here only sorts out users and rights. What the people run, runs as a Linux user of their own.
ROOMS = """\

  # Everybody's own room: a folder and a Linux user for each person. It has no network at all.
  rooms:
    <<: *locked
    image: ${AW_IMAGE_ROOMS:?}
    hostname: home
    network_mode: none
    cap_add: [SETGID, SETUID]
    volumes: ["rooms:/rooms", "wire:/wire"]
    tmpfs:
      - /home:size=64m,nr_inodes=2k,mode=0755,exec,nosuid,nodev
      - /tmp:size=64m,nr_inodes=2k,mode=1777,exec,nosuid,nodev
      - /run:size=1m,mode=0755,nosuid,nodev,noexec
    shm_size: 16m
    mem_limit: 640m
    memswap_limit: 640m
    cpus: 1.0
    pids_limit: 200
    stop_grace_period: 5s
"""

# An Ollama on Linux listens on 127.0.0.1, which no container can reach. This one shares the computer's network and
# offers the others a socket file.
WAY = """\

  # Carries calls to the Ollama on this computer. Nothing is opened to the network for it.
  way:
    <<: *locked
    image: ${AW_IMAGE_WORLD:?}
    command: [way]
    user: "1000:1000"
    network_mode: host
    volumes: ["wire:/wire"]
    environment: { AW_WAY_TO: "${AW_WAY_TO:-127.0.0.1:11434}" }
    healthcheck: { test: ["CMD", "test", "-S", "/wire/ollama.sock"], interval: 60s }
    mem_limit: 96m
    pids_limit: 128
    stop_grace_period: 2s
"""

# `internal` keeps the internet out. Without `isolated` a container could still open services of the computer itself.
FOOT = """\

networks:
  front:
  think:
    internal: true
    driver_opts: { com.docker.network.bridge.gateway_mode_ipv4: isolated }

volumes:
  world:
  claw:
  rooms:
  wire:
"""


def text(claude: bool = False, way: bool = False) -> str:
    """The whole file. With `claude` OpenClaw may reach the internet, with `way` the relay for Linux is there too."""
    world = WORLD.replace(":-OLLAMA}", f":-{SOCKET_OLLAMA if way else DESKTOP_OLLAMA}}}")
    openclaw = OPENCLAW.replace("NETWORKS", "[front, think]" if claude else "[think]")
    world = world.replace("    depends_on: DEPENDS\n", "    depends_on: [way]\n" if way else "")
    return HEAD + world + openclaw + ROOMS + (WAY if way else "") + FOOT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="worlds compose", description="Print the containers for Docker Compose.")
    parser.add_argument("--claude", action="store_true", help="let OpenClaw reach the internet, for Claude Code")
    parser.add_argument("--way", action="store_true", help="add the relay to an Ollama on 127.0.0.1, for Linux")
    chosen = parser.parse_args(argv)
    print(text(claude=chosen.claude, way=chosen.way), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
