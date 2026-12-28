#!/bin/sh
# Augura Agent Worlds: starts a small world of AI people on this computer and opens its page.
#
#   worlds            start, or open the page again
#   worlds stop       everybody sleeps, nothing is lost
#   worlds status     what is running
#   worlds logs       what the programs say
#   worlds update     get the newest version
#   worlds claude     let the people think with your own Claude Code (worlds claude off: no longer)
#   worlds remove     take everything away again
#   worlds help       this list
#
# It needs Docker and nothing else. It installs nothing, never asks for a password, and writes to one folder:
# ~/.augura-worlds. From a clone, "./install/worlds.sh --build" builds the programs here instead of fetching them.

# Everything stands in main(), which is called in the very last line. So half a download does nothing at all.
main() {
set -eu
umask 077

# What belongs to this version. A release writes the exact sums of its images here, instead of the version.
VERSION=0.1.0
IMAGES=ghcr.io/joshiojas/augura-agent-worlds
WORLD=$IMAGES/world:$VERSION
OPENCLAW=$IMAGES/openclaw:$VERSION
ROOMS=$IMAGES/rooms:$VERSION
RELEASES=https://github.com/joshiojas/Augura-agent-worlds/releases

HERE=${AW_HOME:-$HOME/.augura-worlds}
NAME=${AW_NAME:-augura-worlds}
LIST=$HERE/compose.yaml
BUILD=
PATIENCE=90

say() { printf '%s\n' "$*" || :; }   # a window that was closed is no reason to stop halfway
die() { printf '\n%s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# A Mac's Docker keeps its commands in places which a terminal that was already open doesn't know yet.
PATH="$PATH:/usr/local/bin:/opt/homebrew/bin:$HOME/.docker/bin:$HOME/.orbstack/bin:$HOME/.rd/bin"
PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin"
export PATH COMPOSE_PROJECT_NAME="$NAME" COMPOSE_IGNORE_ORPHANS=1 DOCKER_CLI_HINTS=false

OS=$(uname -s)
case "$(uname -r)" in *[Mm]icrosoft*) OS=WSL ;; esac

# How this command is called from now on: "worlds" where the terminal knows it, else with its whole path.
command_name() {
  if [ "$(command -v worlds 2>/dev/null)" = "$HERE/bin/worlds" ]; then say worlds; return; fi
  case $HERE in
    "$HOME"/*) say "~/${HERE#"$HOME"/}/bin/worlds" ;;
    *) say "$HERE/bin/worlds" ;;
  esac
}
ME=$(command_name)

# == Docker ==

no_docker() {
  case $OS in
    Darwin) die "Docker isn't on this Mac yet, and it is the one thing the world needs.
Get Docker Desktop at https://docs.docker.com/desktop/setup/install/mac-install/ and open it once. It is free for
private use and for small companies. OrbStack and Colima work too. Then type the same line again." ;;
    WSL) die "Docker isn't here yet, and it is the one thing the world needs.
Get Docker Desktop for Windows at https://docs.docker.com/desktop/setup/install/windows-install/ and open it. This Linux
has to be switched on in its Settings, under Resources, WSL integration. Then type the same line again." ;;
    *) die "Docker isn't on this computer yet, and it is the one thing the world needs.
How to get it: https://docs.docker.com/engine/install/ Afterwards this lets you use it without sudo:
  sudo usermod -aG docker \$USER
Sign out of the computer and in again, then type the same line again." ;;
  esac
}

wake_docker() {   # $1: what Docker said
  say "Docker is on this computer but isn't running. Starting it..."
  case $OS in
    Darwin)
      case $(docker context show 2>/dev/null) in
        orbstack) open -a OrbStack 2>/dev/null || : ;;
        colima*) colima start >/dev/null 2>&1 || : ;;
        rancher*) open -a "Rancher Desktop" 2>/dev/null || : ;;
        *) open -a Docker 2>/dev/null || open -a OrbStack 2>/dev/null || colima start >/dev/null 2>&1 || : ;;
      esac ;;
    *) docker desktop start >/dev/null 2>&1 || systemctl --user start docker 2>/dev/null \
        || die "I can't start it without a password. Please type: sudo systemctl enable --now docker
Then type the same line again. What Docker said: $1" ;;
  esac
  waited=0
  until docker version >/dev/null 2>&1; do
    waited=$((waited + 1))
    [ $waited -ne 15 ] || say "Still waiting for it. If Docker shows a window with a question, please answer it there."
    [ $waited -lt "${AW_WAIT:-90}" ] || die "Docker doesn't answer. Open it yourself and wait until it says that it is
running. Then type the same line again. What Docker said: $1"
    sleep 2
  done
}

find_docker() {
  have docker || no_docker
  if ! server=$(docker version --format '{{.Server.Version}}' 2>&1); then
    case $server in
      *"permission denied"*) die "Docker runs, but your account may not use it yet. Please type:
  sudo usermod -aG docker $(id -un)
Sign out of the computer and in again, then type the same line again. Whoever is in that group can do anything on this
computer, so think twice on a shared one." ;;
      *"could not be found in this WSL"*) no_docker ;;
    esac
    wake_docker "$server"
    server=$(docker version --format '{{.Server.Version}}' 2>&1) || :
  fi
  case $(docker --version 2>/dev/null) in
    *odman*) die "This is Podman under Docker's name. The world needs Docker itself for now: it closes the people's
network towards your computer with something only Docker has." ;;
  esac
  major=${server%%.*}
  case $major in ''|*[!0-9]*) major=28 ;; esac
  [ "$major" -ge 28 ] || die "Your Docker is version $server. The world needs 28 or newer: older ones can't close the
people's network towards your computer. Please update Docker, then type the same line again."
  docker compose version >/dev/null 2>&1 || die "This Docker has no 'docker compose'. Please install the package
docker-compose-plugin, https://docs.docker.com/compose/install/linux/ and type the same line again."
}

dc() { docker compose --project-directory "$HERE" -f "$LIST" "$@"; }

# == The folder ==

setting() { sed -n "s/^$1=//p" "$HERE/.env" 2>/dev/null | tail -n 1; }

set_to() {
  { grep -v "^$1=" "$HERE/.env" 2>/dev/null || :; say "$1=$2"; } > "$HERE/.env.new"
  mv "$HERE/.env.new" "$HERE/.env"
}

lock() {   # two at once would trip over each other. The lock of one that died is taken over
  mkdir -p "$HERE"
  waited=0
  until (set -C; echo $$ > "$HERE/lock") 2>/dev/null; do
    owner=$(cat "$HERE/lock" 2>/dev/null || :)
    if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then rm -f "$HERE/lock"; continue; fi
    [ $waited -gt 0 ] || say "Another 'worlds' is at work here. Waiting for it..."
    waited=$((waited + 1))
    [ $waited -lt 300 ] || die "It takes very long. If no other 'worlds' is running, delete the file $HERE/lock"
    sleep 2
  done
  trap 'rm -f "$HERE/lock" "$HERE/bin/newest.sh"' EXIT
  trap 'exit 130' INT TERM HUP
  [ ! -f "$HERE/.env.before" ] || finish_update
}

clean_word() { printf '%s' "$1" | LC_ALL=C tr -cd 'A-Za-z0-9 ()@.,_+-' | cut -c1-80; }

look_around() {   # a container can't see the computer it runs on, and the page wants to say which AI fits
  memory='' chip='' graphics=''
  case $OS in
    Darwin)
      memory=$(($(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824))
      chip=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || :) ;;
    *)
      memory=$((($(sed -n 's/^MemTotal: *\([0-9]*\).*/\1/p' /proc/meminfo 2>/dev/null || echo 0) + 1048575) / 1048576))
      chip=$(sed -n 's/^model name[^:]*: *//p' /proc/cpuinfo 2>/dev/null | head -n 1) ;;
  esac
  if [ "$OS" = WSL ]; then   # this Linux sees only its own part of the memory
    memory=$(powershell.exe -NoProfile -Command \
      '[math]::Ceiling((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)' </dev/null 2>/dev/null |
      tr -cd '0-9')
  fi
  if have nvidia-smi; then
    graphics=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -n 1)
    case $graphics in ''|*[!0-9]*) graphics='' ;; *) graphics=$(((graphics + 512) / 1024)) ;; esac
  fi
  seen=no
  if curl -fsS -m 2 --noproxy '*' http://127.0.0.1:11434/api/version >/dev/null 2>&1; then seen=answers
  elif have ollama || [ -d /Applications/Ollama.app ]; then seen=installed; fi
  [ "$memory" != 0 ] || memory=''
  set_to AW_MEMORY_GB "$memory"
  set_to AW_GRAPHICS_GB "$graphics"
  set_to AW_CHIP "$(clean_word "${chip:-$(uname -m)}")"
  set_to AW_OLLAMA_SEEN "$seen"
  set_to AW_COMMAND "$ME"
}

# == The programs ==

image_of() { setting "AW_IMAGE_$(say "$1" | tr '[:lower:]' '[:upper:]')"; }
here_already() { docker image inspect "$(image_of "$1")" >/dev/null 2>&1; }

use_my_images() {   # writes down which images belong to the version of this script
  if [ -n "$BUILD" ]; then
    stamp=$(date +%Y%m%d-%H%M%S)
    WORLD=augura-agent-worlds/world:$stamp OPENCLAW=augura-agent-worlds/openclaw:$stamp
    ROOMS=augura-agent-worlds/rooms:$stamp
  fi
  set_to AW_IMAGE_WORLD "$WORLD"
  set_to AW_IMAGE_OPENCLAW "$OPENCLAW"
  set_to AW_IMAGE_ROOMS "$ROOMS"
  set_to AW_BUILT "${BUILD:+yes}"
  set_to AW_INSTALLED "$VERSION"
}

disk_full() {
  die "The disk is full, or the part of it that Docker may use. 'docker system df' shows what lies there, and
'docker image prune' offers to delete images nobody uses. Nothing of your world is lost."
}

get() {   # $1: world, openclaw or rooms
  if here_already "$1"; then return 0; fi
  if [ -n "$BUILD" ]; then build "$1"; return 0; fi
  [ "$(setting AW_BUILT)" != yes ] || die "The program '$1' was built on this computer and is gone now.
Please build it again from your clone: ./install/worlds.sh --build"
  fetch "$(image_of "$1")"
}

get_others() {   # $1: the list. The two large ones, and in a window Docker draws how far it is
  if [ -z "$BUILD" ] && [ -t 1 ] && ! { here_already openclaw && here_already rooms; }; then
    docker compose --project-directory "$HERE" -f "$1" pull openclaw rooms || say "That broke off. Trying once more..."
  fi
  get openclaw
  get rooms
}

build() {
  folder=$(cd "$(dirname "$0")/.." && pwd)
  [ -f "$folder/Dockerfile" ] || die "--build works only in a clone of the repository: ./install/worlds.sh --build"
  image=$(image_of "$1")
  recipe=$folder/$1/Dockerfile
  [ "$1" != world ] || recipe=$folder/Dockerfile
  say "Building '$1'..."
  # AW_BUILD_ARGS is for more arguments, behind a company's proxy for example
  # shellcheck disable=SC2086
  docker build ${AW_BUILD_ARGS:-} --build-arg "AW_VERSION=$VERSION" -t "$image" -f "$recipe" "$folder" \
    || die "Building '$1' didn't work. The reason stands above."
}

fetch() {
  if said=$(docker pull -q "$1" 2>&1); then return 0; fi
  case $said in
    *"no space left"*) disk_full ;;
    *"no matching manifest"*) die "There are programs for amd64 and arm64 only, and this processor is $(uname -m)." ;;
    *denied*|*unauthorized*) why="GitHub didn't hand it out.
If this computer was signed in there once, an old key can be the reason, and this helps: docker logout ghcr.io" ;;
    *x509*|*certificate*) why="Something between you and the internet signs for itself.
That is usual in companies. Docker needs their certificate in its settings." ;;
    *) why="Is there internet?
Behind a company's proxy Docker needs the proxy in its own settings." ;;
  esac
  die "I couldn't fetch a program. $why
Type the same line again to go on where it stopped. If fetching never works here, build it yourself:
  git clone https://github.com/joshiojas/Augura-agent-worlds && ./Augura-agent-worlds/install/worlds.sh --build
What Docker said: $said"
}

write_list() {   # $1: the file. Every version brings its own list of containers along, so the two always fit
  flags=
  [ "$(setting AW_CLAUDE)" != on ] || flags="--claude"
  if [ "$OS" != Darwin ] && [ "$(docker info --format '{{.OperatingSystem}}' 2>/dev/null)" != "Docker Desktop" ]; then
    flags="$flags --way"   # no Docker Desktop, so an Ollama on 127.0.0.1 is out of reach for a container
  fi
  # shellcheck disable=SC2086
  if ! said=$(docker run --rm --network none "$(image_of world)" compose $flags 2>&1 > "$1.new"); then
    rm -f "$1.new"
    return 1
  fi
  mv "$1.new" "$1"
}

up() {   # starts the services named, or all. If the port belongs to somebody else, the next one is taken
  tries=0
  while ! said=$(dc up -d "$@" 2>&1); do
    case $said in
      *"already allocated"*|*"address already in use"*|*"ports are not available"*|*"access permissions"*)
        tries=$((tries + 1))
        [ $tries -le 20 ] || die "I found no free port. Choose one yourself: AW_PORT=9000 $ME"
        port=$(setting AW_PORT)
        set_to AW_PORT $((port + 1))
        say "Another program has the port $port. Taking $((port + 1))." ;;
      *"no space left"*) disk_full ;;
      *) return 1 ;;
    esac
  done
}

restarts() { docker inspect -f '{{.RestartCount}}' "$(dc ps --all -q world)" 2>/dev/null || echo 0; }
answers() { dc exec -T world python -m worlds healthz </dev/null >/dev/null 2>&1; }

wait_for_page() {   # a program that falls over three times won't come back by waiting
  deadline=$(($(date +%s) + PATIENCE)) before=$(restarts)
  until answers; do
    if [ "$(date +%s)" -ge $deadline ] || [ $(($(restarts) - before)) -ge 3 ]; then
      said=$(dc logs --no-log-prefix --tail 8 world 2>&1)
      return 1
    fi
    sleep 1
  done
}

bring() { up "$@" && wait_for_page; }

all_running() {
  [ -f "$LIST" ] || return 1
  wanted=$(dc config --services 2>/dev/null | sort)
  [ "$wanted" = "$(dc ps --services --status running 2>/dev/null | sort)" ] && answers
}

didnt_start() { die "It didn't start. '$ME' tries again, '$ME logs' shows more. What it said:
$(say "$said" | tail -n 8)"; }

# == The page ==

open_page() {
  link=$(dc exec -T world python -m worlds link </dev/null 2>/dev/null) || link=
  case $link in "http://127.0.0.1:"*) ;; *) die "The page doesn't answer. '$ME logs' says why." ;; esac
  say ""
  say "  The page of your world: $link"
  say "  The link is for one browser and ten minutes. A new one: $ME"
  say ""
  [ -z "${AW_NO_OPEN:-}" ] || return 0
  if [ -n "${SSH_CONNECTION:-}" ]; then
    port=$(setting AW_PORT)
    say "  You are on another computer. Type this on the one in front of you, then open the link there:"
    say "    ssh -L $port:127.0.0.1:$port $(id -un)@$(uname -n)"
    return 0
  fi
  case $OS in
    Darwin) open "$link" || : ;;
    WSL) powershell.exe -NoProfile -Command "Start-Process '$link'" </dev/null >/dev/null 2>&1 || : ;;
    *) [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || ! have xdg-open || xdg-open "$link" </dev/null >/dev/null 2>&1 & ;;
  esac
}

whole() { [ "$(tail -n 1 "$1" 2>/dev/null)" = 'main "$@"' ]; }

save_command() {   # for next time. Through a pipe there is no file to copy, so it is fetched again
  mkdir -p "$HERE/bin"
  if [ -f "$0" ] && grep -q '^# Augura Agent Worlds' "$0" 2>/dev/null; then cat "$0" > "$HERE/bin/worlds.new"
  else curl -fsSL -m 60 "$RELEASES/download/v$VERSION/worlds.sh" -o "$HERE/bin/worlds.new" 2>/dev/null || :; fi
  if whole "$HERE/bin/worlds.new"; then
    chmod 700 "$HERE/bin/worlds.new"
    mv "$HERE/bin/worlds.new" "$HERE/bin/worlds"
  else
    rm -f "$HERE/bin/worlds.new"
    say "I couldn't save the command $ME. The line you just typed works again as well."
  fi
}

what_now() {
  say "Everybody has moved in. You can close this window, the world goes on without it."
  say ""
  say "  $ME          open the page again"
  say "  $ME stop     everybody sleeps, nothing is lost"
  say "  $ME help     everything else"
  [ "$ME" != worlds ] || return 0
  say ""
  say "To type only 'worlds' from now on, paste this once:"
  # shellcheck disable=SC2016
  case ${SHELL:-} in
    */fish) say "  fish_add_path '$HERE/bin'" ; return 0 ;;
    */zsh) file='~/.zshrc' ;;
    */bash) file='~/.bashrc'; [ "$OS" != Darwin ] || file='~/.bash_profile' ;;
    *) file='~/.profile' ;;
  esac
  say "  echo 'export PATH=\"$HERE/bin:\$PATH\"' >> $file && . $file"
}

# == The commands ==

take_wishes() {   # what somebody writes in front of the command stays: AW_PORT=9000 worlds
  wishes=
  for wish in AW_PORT AW_OLLAMA AW_WAY_TO; do
    eval "value=\${$wish:-}"
    if [ -n "$value" ] && [ "$value" != "$(setting $wish)" ]; then set_to $wish "$value"; wishes=yes; fi
  done
  [ -n "$(setting AW_PORT)" ] || set_to AW_PORT 8717
  case $(setting AW_PORT) in *[!0-9]*) set_to AW_PORT 8717; die "A port is a number, like AW_PORT=9000" ;; esac
  # A variable of the terminal would win over the file, also an old one somebody has forgotten
  unset AW_PORT AW_OLLAMA AW_WAY_TO AW_CLAUDE AW_COMMAND AW_MEMORY_GB AW_GRAPHICS_GB AW_CHIP AW_OLLAMA_SEEN
  unset AW_IMAGE_WORLD AW_IMAGE_OPENCLAW AW_IMAGE_ROOMS
}

newer() {   # is $1 newer than $2? 0.10.0 is newer than 0.9.3
  [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -t. -k1,1n -k2,2n -k3,3n | tail -n 1)" = "$1" ]
}

start() {
  find_docker
  lock
  take_wishes
  installed=$(setting AW_INSTALLED)
  if [ -z "$installed" ] || [ ! -f "$LIST" ]; then       # without a list the first time broke off early
    say "Augura Agent Worlds $VERSION"
    use_my_images
    bring_up
    save_command
    what_now
  elif [ -n "$BUILD" ] || { [ "$(setting AW_BUILT)" != yes ] && newer "$VERSION" "$installed"; }; then
    change_version
  elif [ -z "$wishes" ] && all_running; then
    open_page
  else
    bring_up
    [ -f "$HERE/bin/worlds" ] || save_command
    say "Everybody is awake."
  fi
}

bring_up() {
  if ! here_already world; then
    [ -n "$BUILD" ] || say "Fetching the first program, about 50 MB..."
    get world
  fi
  look_around
  write_list "$LIST" || die "Docker can't run the program. 'docker run --rm hello-world' shows whether Docker works.
What it said: $said"
  # Docker Desktop has a button for a pause, and a start doesn't end one
  [ -z "$(dc ps -q --status paused 2>/dev/null)" ] || dc unpause >/dev/null 2>&1 || :
  say "Starting..."
  if here_already openclaw && here_already rooms; then
    bring || didnt_start
    open_page
    return 0
  fi
  bring world || didnt_start
  open_page
  # The large ones take a minute or more, and the page is good for the setup already
  if [ -z "$BUILD" ]; then
    say "You can begin there now. Two more programs are still on their way, about 140 MB."
    say "Please leave this window open until they are here."
  fi
  get_others "$LIST"
  { up && everybody_stands; } || didnt_start
}

all_volumes() {   # $1: the place in the container. Only those that exist, `docker run` would make new ones
  for volume in world claw rooms; do
    ! docker volume inspect "${NAME}_$volume" >/dev/null 2>&1 || printf ' -v %s:%s' "${NAME}_$volume" "$1/$volume"
  done
}

copy_all() {   # $1: from, $2: to, $3: the image that does it. One of the two is /copy
  [ -n "$(all_volumes /now)" ] || return 0
  # shellcheck disable=SC2046
  docker run --rm --network none --user 0 --entrypoint sh -v "${NAME}_before:/copy" $(all_volumes /now) "$3" -c \
    'cd $0 && for v in *; do mkdir -p $1/$v && find $1/$v -mindepth 1 -delete && cp -a $v/. $1/$v/ || exit 1; done' \
    "$1" "$2" >/dev/null 2>&1
}

forget_copy() { docker volume rm "${NAME}_before" >/dev/null 2>&1 || :; }   # the keys are in it too

change_version() {   # the old one runs on until everything new is here, and every way back stays open
  old=$(setting AW_IMAGE_WORLD) old_openclaw=$(setting AW_IMAGE_OPENCLAW) old_rooms=$(setting AW_IMAGE_ROOMS)
  PATIENCE=40
  if [ "$installed" = "$VERSION" ]; then say "This is another build of version $VERSION."
  else say "You have version $installed, this is $VERSION."; fi
  say "The world runs on until everything is here."
  trap 'cancel; exit 130' INT TERM HUP
  trap 'cancel; rm -f "$HERE/lock" "$HERE/bin/newest.sh"' EXIT
  cp "$HERE/.env" "$HERE/.env.before"
  use_my_images
  get world
  look_around
  if ! write_list "$LIST.next"; then
    forget_new
    die "The new version doesn't run on this computer. Nothing has changed. What it said: $said"
  fi
  get_others "$LIST.next"
  say "Everybody sleeps for a moment..."
  dc stop >/dev/null 2>&1 || :
  if ! copy_all /now /copy "$old"; then
    forget_new
    forget_copy
    cancel
    dc start >/dev/null 2>&1 || :
    die "I couldn't make a copy of your world, so I didn't update it. Is the disk full? The old version runs again."
  fi
  cp "$LIST" "$LIST.before"
  mv "$LIST.next" "$LIST"
  if bring && everybody_stands; then
    rm -f "$LIST.before" "$HERE/.env.before"
    docker image rm "$old" "$old_openclaw" "$old_rooms" >/dev/null 2>&1 || :
    forget_copy
    save_command
    say "This is version $VERSION now, and everybody is still there."
    open_page
  else
    why=$(say "$said" | tail -n 8)
    cancel
    die "The new version didn't start, so the old one runs again with everything as it was before.
What the new one said:
${why:-nothing at all}"
  fi
}

cancel() {   # goes back to the old version, as far as something has changed
  [ -f "$HERE/.env.before" ] || return 0
  trap '' INT TERM HUP
  rm -f "$LIST.next" "$LIST.next.new"
  if [ ! -f "$LIST.before" ]; then
    mv -f "$HERE/.env.before" "$HERE/.env"
    return 0
  fi
  say "Going back to version $installed..."
  dc down --remove-orphans >/dev/null 2>&1 || :
  mv -f "$LIST.before" "$LIST"
  mv -f "$HERE/.env.before" "$HERE/.env"
  # Twice, because a second Ctrl+C reaches Docker although this script doesn't listen to it any more
  if copy_all /copy /now "$old" || copy_all /copy /now "$old"; then forget_copy
  else say "The copy from before couldn't be put back. It lies in the volume ${NAME}_before."; fi
  bring || bring || say "The old version doesn't answer either. '$ME logs' says why."
  forget_new
}

finish_update() {   # an update was cut off, by a power cut perhaps
  PATIENCE=40
  before() { sed -n "s/^$1=//p" "$HERE/.env.before" | tail -n 1; }
  if [ -f "$LIST.before" ]; then
    say "The last update was cut off. Finishing it..."
    WORLD=$(setting AW_IMAGE_WORLD) OPENCLAW=$(setting AW_IMAGE_OPENCLAW) ROOMS=$(setting AW_IMAGE_ROOMS)
    if bring && everybody_stands; then rm -f "$LIST.before" "$HERE/.env.before"; forget_copy; return 0; fi
  fi
  installed=$(before AW_INSTALLED) old=$(before AW_IMAGE_WORLD)
  old_openclaw=$(before AW_IMAGE_OPENCLAW) old_rooms=$(before AW_IMAGE_ROOMS)
  cancel
}

everybody_stands() {   # the page is there. The others have to be well too, and each image knows how to check itself
  sleep 2
  deadline=$(($(date +%s) + PATIENCE))
  look='{{.State.Status}} {{.RestartCount}} {{if .State.Health}}{{.State.Health.Status}}{{end}}'
  while :; do
    waiting=
    for id in $(dc ps --all -q); do
      case $(docker inspect -f "$look" "$id") in
        "running "[012]" unhealthy") fallen "$id"; return 1 ;;
        "running "[012]" starting") waiting=yes ;;
        "running "[012]" "*) ;;
        *) fallen "$id"; return 1 ;;
      esac
    done
    if [ -z "$waiting" ] || [ "$(date +%s)" -ge $deadline ]; then return 0; fi
    sleep 1
  done
}
fallen() {
  said="$(docker inspect -f '{{.Name}}' "$1" | tr -d /) doesn't stay on its feet
$(docker logs --tail 7 "$1" 2>&1 || :)"
}

forget_new() {   # deletes the images of the new version, except those the old one uses too
  for image in "$WORLD" "$OPENCLAW" "$ROOMS"; do
    case " $old $old_openclaw $old_rooms " in *" $image "*) ;; *) docker image rm "$image" >/dev/null 2>&1 || : ;; esac
  done
}

update() {   # the newest script knows what belongs to it, so it does the rest
  find_docker
  [ -f "$LIST" ] || die "There is no world here yet. '$ME' makes one."
  [ "$(setting AW_BUILT)" != yes ] || die "You built this version yourself. In your clone, type:
  git pull && ./install/worlds.sh --build"
  mkdir -p "$HERE/bin"
  curl -fsSL -m 60 "$RELEASES/latest/download/worlds.sh" -o "$HERE/bin/newest.sh" \
    || die "I couldn't ask GitHub for the newest version. Is there internet? Nothing has changed."
  whole "$HERE/bin/newest.sh" || die "Only a part of the newest version arrived. Nothing has changed."
  exec sh "$HERE/bin/newest.sh" newest
}

newest() {   # only `update` calls this, in the script it has just fetched
  installed=$(setting AW_INSTALLED)
  if newer "$VERSION" "$installed"; then start; return; fi
  rm -f "$HERE/bin/newest.sh"
  say "You have the newest version, $installed."
}

need_world() {
  [ -f "$LIST" ] || die "There is no world here yet. '$ME' makes one."
}

stop() {
  find_docker
  need_world
  lock
  said=$(dc stop 2>&1) || die "It didn't stop. What Docker said: $said"
  say "Everybody sleeps. '$ME' wakes them."
}

status() {
  find_docker
  need_world
  say "Augura Agent Worlds $(setting AW_INSTALLED), port $(setting AW_PORT), folder $HERE"
  dc ps --all --format 'table {{.Service}}\t{{.Status}}'
  if answers; then say "The page answers. '$ME' opens it."; else say "The page doesn't answer. '$ME' starts it."; fi
}

claude() {
  find_docker
  need_world
  lock
  take_wishes
  if [ "${1:-}" = off ]; then
    set_to AW_CLAUDE ""
    { write_list "$LIST" && bring; } || didnt_start
    say "OpenClaw has no way to the internet any more. Choose another AI on the page."
    return 0
  fi
  if ! here_already openclaw; then get openclaw; fi
  if [ "$(setting AW_CLAUDE)" != on ] || ! all_running; then
    say "Letting OpenClaw reach the internet, only Claude Code needs that..."
    set_to AW_CLAUDE on
    { write_list "$LIST" && bring; } || didnt_start
  fi
  rm -f "$HERE/lock"   # signing in can take long, and nothing changes here meanwhile
  say "Now Claude Code asks you to sign in with your own account."
  if [ -t 0 ]; then dc exec openclaw claude-sign-in || nobody_signed_in
  elif (: < /dev/tty) 2>/dev/null; then dc exec openclaw claude-sign-in < /dev/tty || nobody_signed_in
  else die "For this I need a terminal window. Please open one and type: $ME claude"; fi
  open_page
}
nobody_signed_in() { die "Nobody was signed in. '$ME claude' tries again, '$ME claude off' forgets about it."; }

remove() {
  find_docker
  [ -d "$HERE" ] || die "There is nothing to remove."
  if [ "${1:-}" != --yes ]; then
    printf 'This deletes your world for good: everybody in it, their rooms and their diaries. Type "yes": '
    if [ -t 0 ]; then read -r answer || answer=; else { read -r answer < /dev/tty; } 2>/dev/null || answer=; fi
    [ "$answer" = yes ] || die "Nothing was deleted."
  fi
  lock
  if [ -f "$LIST" ]; then
    said=$(dc down -v --remove-orphans --timeout 5 2>&1) || die "Not everything went away. What Docker said: $said"
  fi
  forget_copy
  for program in world openclaw rooms; do docker image rm "$(image_of $program)" >/dev/null 2>&1 || :; done
  mine="label=com.docker.compose.project=$NAME"
  left=$(docker ps -aq --filter "$mine")$(docker volume ls -q --filter "$mine")
  [ -z "$left" ] || die "Some of it is still there. 'docker ps -a' and 'docker volume ls' show it."
  # Only what this script made, whatever AW_HOME may be
  for file in .env .env.new .env.before compose.yaml compose.yaml.new compose.yaml.next compose.yaml.next.new \
    compose.yaml.before lock bin/worlds bin/worlds.new bin/newest.sh; do rm -f "$HERE/$file"; done
  rmdir "$HERE/bin" "$HERE" 2>/dev/null || :
  say "Everything is gone. Docker itself is still there, that one is yours."
}

help() {
  cat <<EOF
Augura Agent Worlds $VERSION, a small world of AI people on your own computer

  $ME            start, or open the page again
  $ME stop       everybody sleeps, nothing is lost
  $ME status     what is running
  $ME logs       what the programs say
  $ME update     get the newest version
  $ME claude     let the people think with your own Claude Code ('claude off': no longer)
  $ME remove     take everything away again

Written in front of it, these stay: AW_PORT=9000 for another port, AW_OLLAMA=http://other-computer:11434 for an Ollama
on another computer. Everything lies in $HERE and in Docker.
EOF
}

case ${1:-start} in
  start|open) start ;;
  --build|build) BUILD=yes; start ;;
  newest) newest ;;
  stop) stop ;;
  status) status ;;
  logs)   # OpenClaw tells a hundred steps of every start, and nobody can use them
    find_docker; need_world; shift
    dc logs --tail 300 "$@" 2>&1 | grep -v 'gateway\] startup phase: ' || : ;;
  update) update ;;
  claude) shift; claude "$@" ;;
  remove) shift; remove "$@" ;;
  version|--version) say "$VERSION" ;;
  help|-h|--help) help ;;
  *) help; exit 2 ;;
esac
}
main "$@"
