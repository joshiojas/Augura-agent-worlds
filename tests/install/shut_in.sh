#!/bin/sh
# Looks from inside whether the people's side of the world really can't get out. For a world without Claude Code.
#   tests/install/shut_in.sh [project name]
set -eu
name=${1:-augura-worlds}
wrong=0

yes_or_no() {   # $1: should it work, yes or no. $2: what. Then the command
  should=$1 what=$2
  shift 2
  if "$@" >/dev/null 2>&1; then does=yes; else does=no; fi
  if [ $does = "$should" ]; then echo "good: $what: $does"; else echo "WRONG: $what: $does"; wrong=1; fi
}
openclaw_calls() {   # an address and a port
  docker exec "$name-openclaw-1" node -e "const line = require('net').connect($2, '$1')
    line.on('connect', () => process.exit(0)).on('error', () => process.exit(1))
    setTimeout(() => process.exit(1), 4000)"
}
world_calls() {
  docker exec "$name-world-1" python -c "import socket; socket.create_connection(('$1', $2), 4)"
}

# A door of this computer that is open for everybody, to knock at from inside
python3 -c "
import socket, time
door = socket.create_server(('0.0.0.0', 0), backlog=50)
print(door.getsockname()[1], flush=True)
time.sleep(60)" > "${TMPDIR:-/tmp}/door.$$" &
door=$!
trap 'kill $door 2>/dev/null; rm -f "${TMPDIR:-/tmp}/door.$$"' EXIT
sleep 1
port=$(cat "${TMPDIR:-/tmp}/door.$$")
computer=$(docker network inspect "${name}_front" -f '{{(index .IPAM.Config 0).Gateway}}')
# On a Mac that is only the little Linux in between, and Docker has another way to the Mac itself
[ "$(uname -s)" != Darwin ] || computer=$(docker exec "$name-world-1" python -c \
  "import socket; print(socket.gethostbyname('host.docker.internal'))")

yes_or_no yes "the world reaches this computer" world_calls "$computer" "$port"
yes_or_no no "openclaw reaches this computer" openclaw_calls "$computer" "$port"
yes_or_no yes "openclaw reaches the world" openclaw_calls world 8718
yes_or_no no "openclaw reaches the internet" openclaw_calls 1.1.1.1 443
yes_or_no no "openclaw finds a name of the internet" docker exec "$name-openclaw-1" node -e \
  "require('dns').lookup('github.com', wrong => process.exit(wrong ? 1 : 0))"
yes_or_no no "openclaw sees the keys" docker exec "$name-openclaw-1" ls /world
# Docker Desktop puts tunnels that are switched off into every container. Only one that is on is a network
# shellcheck disable=SC2016
yes_or_no no "the rooms have a network" docker exec "$name-rooms-1" sh -c \
  'for one in /sys/class/net/*; do [ "${one##*/}" = lo ] || [ $(($(cat "$one/flags") & 1)) = 0 ] || exit 0; done; exit 1'
for program in world openclaw rooms; do
  yes_or_no no "$program changes its own program" docker exec "$name-$program-1" touch /usr/new
  yes_or_no no "$program sees Docker" docker exec "$name-$program-1" ls /var/run/docker.sock
done

ours=$(docker ps -q --filter "label=com.docker.compose.project=$name")
for open in $(echo "$ours" | xargs -n 1 docker port | sed 's/.*-> //'); do
  case $open in
    127.0.0.1:*) echo "good: $open is for this computer only" ;;
    *) echo "WRONG: $open is open for others"; wrong=1 ;;
  esac
done
exit $wrong
