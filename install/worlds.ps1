<#
Augura Agent Worlds, for Windows: starts a small world of AI people on this computer and opens its page.

  worlds            start, or open the page again
  worlds stop       everybody sleeps, nothing is lost
  worlds status     what is running
  worlds logs       what the programs say
  worlds update     get the newest version
  worlds claude     let the people think with your own Claude Code (worlds claude off: no longer)
  worlds remove     take everything away again
  worlds help       this list

It needs Docker and nothing else. It installs nothing, never asks for administrator rights, and writes to one folder:
.augura-worlds in your own folder. It works in the PowerShell 5.1 that comes with Windows. In the files of the project
"powershell -ExecutionPolicy Bypass -File install\worlds.ps1 build" builds the programs instead of fetching them.
#>
param([string]$Do = 'start', [string]$With = '')

# Everything stands in one block, so that half a download does nothing. And no "exit" in here: with "irm ... | iex" that
# would close the person's window.
$Augura = {
param([string]$Do, [string]$With, [string]$Me)

# What belongs to this version. A release writes the exact sums of its images here, instead of the version.
$Version = '0.1.0'
$Images = 'ghcr.io/joshiojas/augura-agent-worlds'
$World = "$Images/world:$Version"
$OpenClaw = "$Images/openclaw:$Version"
$Rooms = "$Images/rooms:$Version"
$Releases = 'https://github.com/joshiojas/Augura-agent-worlds/releases'

$ErrorActionPreference = 'Continue'       # in 5.1 'Stop' makes an error of every line Docker writes about its progress
$ProgressPreference = 'SilentlyContinue'  # and there the progress bar makes a download ten times slower
$Here = if ($env:AW_HOME) { $env:AW_HOME } else { Join-Path $HOME '.augura-worlds' }
$Name = if ($env:AW_NAME) { $env:AW_NAME } else { 'augura-worlds' }
$Bin = Join-Path $Here 'bin'
$Settings = Join-Path $Here '.env'
$List = Join-Path $Here 'compose.yaml'
$Windows = $env:OS -eq 'Windows_NT'
$script:Said = ''
$script:Lock = $null
$script:Patience = 90
$env:DOCKER_CLI_HINTS = 'false'
Remove-Item env:DOCKER_DEFAULT_PLATFORM -ErrorAction SilentlyContinue   # it would bring programs for another processor

function Stop-With([string]$Text) { throw [OperationCanceledException]::new($Text) }

# Windows' own way of writing files adds a mark at the beginning and other line ends, and Docker reads both as letters
function Write-Plain([string]$Path, [string]$Text) {
    [IO.File]::WriteAllText($Path, $Text.Replace("`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
}

# And 5.1 takes a file without that mark for an old one, and makes two letters of every accented one in a name
function Get-Lines([string]$Path) { [IO.File]::ReadAllLines($Path) }

function Get-CommandName {
    if ($env:Path -split [IO.Path]::PathSeparator -contains $Bin) { return 'worlds' }
    $path = Join-Path $Bin 'worlds'
    if ($path -match ' ') { "& `"$path`"" } else { $path }
}
$Call = Get-CommandName

# == Docker ==

function Invoke-Docker {
    $script:Said = (& docker @args 2>&1 | ForEach-Object { "$_" }) -join "`n"
    $LASTEXITCODE -eq 0
}
function Invoke-Compose {
    $all = @('compose', '-p', $Name, '--project-directory', $Here, '-f', $List) + $args
    Invoke-Docker @all
}
# With the window itself as its output Docker can draw how far it is, and ask questions
function Show-Docker([string[]]$Words) {
    $quoted = $Words | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }
    (Start-Process docker -ArgumentList $quoted -NoNewWindow -Wait -PassThru).ExitCode -eq 0
}
function Get-Tail([string]$Text) { (($Text -split "`n") | Select-Object -Last 8) -join "`n" }

function Stop-Podman { Stop-With "This is Podman under Docker's name. The world needs Docker itself for now." }

function Find-Docker {
    if ($Windows) {       # a window that was open before the installation doesn't know the new folder yet
        $env:Path += ";$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin"
        $env:Path += ";$env:ProgramFiles\Docker\Docker\resources\bin"
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Stop-With @'
Docker isn't on this computer yet, and it is the one thing the world needs.
Get Docker Desktop at https://docs.docker.com/desktop/setup/install/windows-install/ or type:
  winget install Docker.DockerDesktop
It is free for private use and for small companies. If it asks for WSL, an administrator types once: wsl --install
Open Docker Desktop once, then type the same line here again.
'@
    }
    if ((Invoke-Docker --version) -and $script:Said -match 'podman') { Stop-Podman }
    if (-not (Invoke-Docker version --format '{{.Server.Version}}')) { Start-Docker $script:Said }
    [void](Invoke-Docker version --format '{{.Server.Version}}')
    $server = $script:Said.Trim()
    [void](Invoke-Docker version --format '{{range .Server.Components}}{{.Name}} {{end}}')
    if ($script:Said -match 'podman') { Stop-Podman }
    if ($server -match '^(\d+)\.' -and [int]$Matches[1] -lt 28) {
        Stop-With ("Your Docker is version $server. The world needs 28 or newer: older ones can't close the`n" +
            "people's network towards your computer. Please update Docker, then type the same line again.")
    }
    if ((Invoke-Docker info --format '{{.OSType}}') -and $script:Said.Trim() -ne 'linux') {
        Stop-With ("Docker is set to Windows containers, and the world needs the usual ones. Right-click the whale`n" +
            "beside the clock and choose 'Switch to Linux containers'. Then type the same line again.")
    }
    if (-not (Invoke-Docker compose version)) {
        Stop-With "This Docker has no 'docker compose'. Please update Docker, then type the same line again."
    }
}

function Start-Docker([string]$Why) {
    Write-Host "Docker is on this computer but isn't running. Starting it..."
    $program = "$env:LOCALAPPDATA\Programs\DockerDesktop", "$env:ProgramFiles\Docker\Docker" |
        ForEach-Object { "$_\Docker Desktop.exe" } |
        Where-Object { $Windows -and (Test-Path $_) } | Select-Object -First 1
    if ($program) { Start-Process $program } else { [void](Invoke-Docker desktop start) }
    $most = if ($env:AW_WAIT) { [int]$env:AW_WAIT } else { 90 }
    for ($waited = 1; -not (Invoke-Docker version); $waited++) {
        if ($waited -eq 15) {
            Write-Host 'Still waiting for it. If Docker shows a window with a question, please answer it there.'
        }
        if ($waited -ge $most) {
            Stop-With ("Docker doesn't answer. Open it yourself and wait until it says that it is running.`n" +
                "Then type the same line again. What Docker said: $Why")
        }
        Start-Sleep 2
    }
}

# == The folder ==

function Get-Setting([string]$Key) {
    if (-not (Test-Path $Settings)) { return '' }
    $line = Get-Lines $Settings | Where-Object { $_.StartsWith("$Key=") } | Select-Object -Last 1
    if ($line) { $line.Substring($Key.Length + 1) } else { '' }
}
function Set-Setting([string]$Key, [string]$Value) {
    $others = @(if (Test-Path $Settings) { Get-Lines $Settings | Where-Object { -not $_.StartsWith("$Key=") } })
    Write-Plain $Settings ((($others + "$Key=$Value") -join "`n") + "`n")
}

function Enter-Lock {     # two at once would trip over each other
    New-Item -ItemType Directory -Force $Here | Out-Null
    for ($waited = 0; $waited -lt 300; $waited++) {
        try { $script:Lock = [IO.File]::Open((Join-Path $Here 'lock'), 'OpenOrCreate', 'ReadWrite', 'None'); return }
        catch { if ($waited -eq 0) { Write-Host "Another 'worlds' is at work here. Waiting for it..." } }
        Start-Sleep 2
    }
    Stop-With "It takes very long. Is another 'worlds' still running in a window?"
}
function Exit-Lock { if ($script:Lock) { $script:Lock.Close(); $script:Lock = $null } }

function Set-Seen {       # a container can't see the computer it runs on, and the page wants to say which AI fits
    $memory = $chip = $graphics = ''
    try {
        $memory = [math]::Ceiling((Get-CimInstance Win32_ComputerSystem -ErrorAction Stop).TotalPhysicalMemory / 1GB)
        $chip = (Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1).Name
    } catch { $chip = "$env:PROCESSOR_ARCHITECTURE" }
    if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
        $most = & nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>$null |
            Where-Object { $_ -match '^\s*\d+\s*$' } | ForEach-Object { [int]$_ } | Measure-Object -Maximum
        if ($most.Maximum) { $graphics = [math]::Round($most.Maximum / 1024) }
    }
    $seen = 'no'
    $web = New-Object Net.WebClient
    $web.Proxy = $null
    try { [void]$web.DownloadString('http://127.0.0.1:11434/api/version'); $seen = 'answers' }
    catch {
        $app = $Windows -and (Test-Path "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe")
        if ($app -or (Get-Command ollama -ErrorAction SilentlyContinue)) { $seen = 'installed' }
    }
    Set-Setting AW_MEMORY_GB $memory
    Set-Setting AW_GRAPHICS_GB $graphics
    Set-Setting AW_CHIP (($chip -replace '[^A-Za-z0-9 ()@.,_+-]', '').Trim())
    Set-Setting AW_OLLAMA_SEEN $seen
    Set-Setting AW_COMMAND $Call
}

# == The programs ==

function Get-Image([string]$Program) { Get-Setting "AW_IMAGE_$($Program.ToUpperInvariant())" }
function Test-Here([string]$Program) { Invoke-Docker image inspect (Get-Image $Program) }

function Set-MyImages {   # writes down which images belong to the version of this script
    if ($Do -eq 'build') {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $script:New = @('world', 'openclaw', 'rooms' | ForEach-Object { "augura-agent-worlds/${_}:$stamp" })
    }
    else { $script:New = @($World, $OpenClaw, $Rooms) }
    Set-Setting AW_IMAGE_WORLD $script:New[0]
    Set-Setting AW_IMAGE_OPENCLAW $script:New[1]
    Set-Setting AW_IMAGE_ROOMS $script:New[2]
    Set-Setting AW_BUILT $(if ($Do -eq 'build') { 'yes' } else { '' })
    Set-Setting AW_INSTALLED $Version
}

function Stop-Full {
    Stop-With ("The disk is full, or the part of it that Docker may use. 'docker system df' shows what lies there,`n" +
        "and 'docker image prune' offers to delete images nobody uses. Nothing of your world is lost.")
}

function Get-Program([string]$Program) {
    if (Test-Here $Program) { return }
    if ($Do -eq 'build') { Build-Program $Program; return }
    if ((Get-Setting AW_BUILT) -eq 'yes') {
        Stop-With "The program '$Program' was built on this computer and is gone now. Please build it again."
    }
    Receive-Program (Get-Image $Program)
}

# The two large ones, and in a window Docker draws how far it is
function Get-OtherPrograms([string]$From) {
    $there = (Test-Here openclaw) -and (Test-Here rooms)
    if (-not $there -and $Do -ne 'build' -and -not [Console]::IsOutputRedirected) {
        $words = 'compose', '-p', $Name, '--project-directory', $Here, '-f', $From, 'pull', 'openclaw', 'rooms'
        if (-not (Show-Docker $words)) { Write-Host 'That broke off. Trying once more...' }
    }
    Get-Program openclaw
    Get-Program rooms
}

function Build-Program([string]$Program) {
    $folder = if ($PSCommandPath) { Split-Path (Split-Path $PSCommandPath) } else { '' }
    if (-not $folder -or -not (Test-Path (Join-Path $folder 'Dockerfile'))) {
        Stop-With "'build' needs the files of the project. In their folder type: install\worlds.ps1 build"
    }
    $recipe = if ($Program -eq 'world') { 'Dockerfile' } else { Join-Path $Program 'Dockerfile' }
    Write-Host "Building '$Program'..."
    # AW_BUILD_ARGS is for more arguments, behind a company's proxy for example
    $more = @("$env:AW_BUILD_ARGS" -split '\s+' | Where-Object { $_ })
    $words = @('build') + $more + @('--build-arg', "AW_VERSION=$Version", '-t', (Get-Image $Program),
        '-f', (Join-Path $folder $recipe), $folder)
    if (-not (Show-Docker $words)) { Stop-With "Building '$Program' didn't work. The reason stands above." }
}

function Receive-Program([string]$Image) {
    if (Invoke-Docker pull -q $Image) { return }
    $why = switch -Regex ($script:Said) {
        'no space left' { Stop-Full }
        'no matching manifest' {
            'There are programs for amd64 and arm64 only, and this computer has another processor.'
            break
        }
        'denied|unauthorized' {
            "GitHub didn't hand it out.`nIf this computer was signed in there once, an old key can be the reason, " +
            'and this helps: docker logout ghcr.io'
            break
        }
        'getting credentials' {
            "Docker asks another program for your sign-in there, and that one doesn't answer.`n" +
            'Open Docker Desktop. If that is no help, take the line with "credsStore" out of ~\.docker\config.json.'
            break
        }
        'x509|certificate' {
            "Something between you and the internet signs for itself.`n" +
            'That is usual in companies. Docker needs their certificate in its settings.'
            break
        }
        default {
            "Is there internet?`nBehind a company's proxy Docker needs the proxy under Settings, Resources, Proxies."
        }
    }
    Stop-With ("I couldn't fetch a program. $why`n" +
        "Type the same line again to go on where it stopped. If fetching never works here, build it yourself:`n" +
        "  irm https://github.com/joshiojas/Augura-agent-worlds/archive/refs/heads/main.zip -OutFile worlds.zip`n" +
        "  Expand-Archive worlds.zip . -Force`n" +
        "  powershell -ExecutionPolicy Bypass -File Augura-agent-worlds-main\install\worlds.ps1 build`n" +
        "What Docker said: $script:Said")
}

function Write-List([string]$Path) {      # every version brings its own list of containers along, so the two always fit
    $flags = @()
    if ((Get-Setting AW_CLAUDE) -eq 'on') { $flags += '--claude' }
    [void](Invoke-Docker info --format '{{.OperatingSystem}}')
    if (-not $Windows -and $script:Said.Trim() -ne 'Docker Desktop') { $flags += '--way' }
    if (-not (Invoke-Docker run --rm --network none (Get-Image world) compose @flags)) { return $false }
    Write-Plain $Path ($script:Said + "`n")
    $true
}

function Start-Containers {    # the services named, or all. If the port belongs to somebody else, the next one is taken
    for ($try = 0; $try -le 20; $try++) {
        if (Invoke-Compose up -d @args) { return $true }
        if ($script:Said -match 'already allocated|address already in use|ports are not available|access permissions') {
            $port = [int](Get-Setting AW_PORT)
            Set-Setting AW_PORT ($port + 1)
            Write-Host "Another program has the port $port. Taking $($port + 1)."
        }
        elseif ($script:Said -match 'no space left') { Stop-Full }
        else { return $false }
    }
    Stop-With 'I found no free port. Choose one yourself: $env:AW_PORT = 9000, then the same line again.'
}

function Test-Page { Invoke-Compose exec -T world python -m worlds healthz }
function Get-Restarts {
    if ((Invoke-Compose ps --all -q world) -and (Invoke-Docker inspect -f '{{.RestartCount}}' $script:Said.Trim())) {
        [int]$script:Said
    }
    else { 0 }
}
function Wait-Page {           # a program that falls over three times won't come back by waiting
    $until = (Get-Date).AddSeconds($script:Patience)
    $before = Get-Restarts
    while (-not (Test-Page)) {
        if ((Get-Date) -ge $until -or ((Get-Restarts) - $before) -ge 3) {
            [void](Invoke-Compose logs --no-log-prefix --tail 8 world)
            return $false
        }
        Start-Sleep 1
    }
    $true
}
function Start-World { (Start-Containers @args) -and (Wait-Page) }

function Test-AllRunning {
    if (-not (Test-Path $List) -or -not (Invoke-Compose config --services)) { return $false }
    $wanted = ($script:Said.Trim() -split "`n" | Sort-Object) -join ' '
    if (-not (Invoke-Compose ps --services --status running)) { return $false }
    (($script:Said.Trim() -split "`n" | Sort-Object) -join ' ') -eq $wanted -and (Test-Page)
}
function Stop-Broken {
    Stop-With "It didn't start. '$Call' tries again, '$Call logs' shows more. What it said:`n$(Get-Tail $script:Said)"
}

# == The page ==

function Show-Link {
    $link = if (Invoke-Compose exec -T world python -m worlds link) { $script:Said.Trim() } else { '' }
    if ($link -notlike 'http://127.0.0.1:*') { Stop-With "The page doesn't answer. '$Call logs' says why." }
    Write-Host "`n  The page of your world: $link"
    Write-Host "  The link is for one browser and ten minutes. A new one: $Call`n"
    $script:Link = $link
}
function Open-Page {
    Show-Link
    if (-not $env:AW_NO_OPEN) { try { Start-Process $script:Link } catch { Write-Host '  Please open it yourself.' } }
}

function Save-Url([string]$Url, [string]$Path) {
    $old = [Net.ServicePointManager]::SecurityProtocol       # an old Windows offers less than GitHub wants
    [Net.ServicePointManager]::SecurityProtocol = $old -bor [Net.SecurityProtocolType]::Tls12
    try {
        Invoke-WebRequest $Url -OutFile $Path -UseBasicParsing -TimeoutSec 60 -ErrorAction Stop
        $true
    }
    catch { $script:Refused = [bool]$_.Exception.Response; $false }
}
function Test-Whole([string]$Path) {
    (Test-Path $Path) -and (Get-Content $Path | Select-Object -Last 1) -eq '# the end'
}

# For next time. Windows doesn't run scripts from files unless it is told to, and worlds.cmd does that. The script has
# another name, because of two files called worlds PowerShell would take the one it then refuses to run
function Save-Command {
    New-Item -ItemType Directory -Force $Bin | Out-Null
    $new = Join-Path $Bin 'worlds.new'
    if ($Me) { Write-Plain $new $Me } else { [void](Save-Url "$Releases/download/v$Version/worlds.ps1" $new) }
    if (Test-Whole $new) {
        Move-Item -Force $new (Join-Path $Bin 'script.ps1')
        # The goto fails, and that ends the .cmd before its work begins: "remove" may delete it, and Ctrl+C asks nothing
        $cmd = '@goto #_undefined_# 2>nul || powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0script.ps1" %*'
        [IO.File]::WriteAllText((Join-Path $Bin 'worlds.cmd'), $cmd)
    }
    else {
        Remove-Item -Force $new -ErrorAction SilentlyContinue
        Write-Host "I couldn't save the command $Call. The line you just typed works again as well."
    }
}

function Show-WhatNow {
    Write-Host "Everybody has moved in. You can close this window, the world goes on without it.`n"
    Write-Host "  $Call          open the page again"
    Write-Host "  $Call stop     everybody sleeps, nothing is lost"
    Write-Host "  $Call help     everything else"
    if ($Call -eq 'worlds') { return }
    Write-Host "`nTo type only 'worlds' in every new window from now on, paste this once:"
    Write-Host "  `$old = [Environment]::GetEnvironmentVariable('Path', 'User')"
    Write-Host "  [Environment]::SetEnvironmentVariable('Path', `"`$old;$Bin`", 'User')"
}

# == The commands ==

function Set-Wishes {     # what somebody sets before the command stays: $env:AW_PORT = 9000
    $script:Wishes = $false
    $port = 0
    if ($env:AW_PORT -and -not ([int]::TryParse($env:AW_PORT, [ref]$port) -and $port -ge 1 -and $port -le 65535)) {
        Stop-With 'A port is a number from 1 to 65535, like 9000.'
    }
    foreach ($wish in 'AW_PORT', 'AW_OLLAMA', 'AW_WAY_TO') {
        $value = [Environment]::GetEnvironmentVariable($wish)
        if ($value -and $value -ne (Get-Setting $wish)) { Set-Setting $wish $value; $script:Wishes = $true }
    }
    if (-not (Get-Setting AW_PORT)) { Set-Setting AW_PORT 8717 }
    # A variable of the window would win over the file, also an old one somebody has forgotten
    $known = '^AW_(PORT|OLLAMA|WAY_TO|CLAUDE|COMMAND|MEMORY_GB|GRAPHICS_GB|CHIP|OLLAMA_SEEN|IMAGE_\w+)$'
    Get-ChildItem env: | Where-Object { $_.Name -match $known } | ForEach-Object { Remove-Item "env:$($_.Name)" }
}

# Does this script bring something newer? A release also follows what was built here under the same number
function Test-GoesOn([string]$Installed) {
    try { if ([version]$Version -gt [version]$Installed) { return $true } } catch { return $false }
    (Get-Setting AW_BUILT) -eq 'yes' -and $World -match '@sha256:' -and $Version -eq $Installed
}

function Test-Busy {       # another window may still be fetching programs, and the page is good without them
    $file = Join-Path $Here 'lock'
    if ($env:AW_PORT -or $env:AW_OLLAMA -or $env:AW_WAY_TO -or -not (Test-Path $file)) { return $false }
    try { [IO.File]::Open($file, 'Open', 'ReadWrite', 'None').Close(); $false } catch { Test-Page }
}

function Start-Everything {
    Enter-Lock
    Set-Wishes
    Repair-Update
    $installed = Get-Setting AW_INSTALLED
    if (-not $installed -or -not (Test-Path $List)) {      # without a list the first time broke off early
        Write-Host "Augura Agent Worlds $Version"
        Set-MyImages
        Save-Command          # first, because the page and the link name it, also when the rest breaks off
        Start-Programs
        Show-WhatNow
    }
    elseif ($Do -eq 'build' -or (Test-GoesOn $installed)) {
        Update-Version $installed
    }
    elseif (-not $script:Wishes -and (Test-AllRunning)) { Open-Page }
    else {
        Start-Programs
        if (-not (Test-Path (Join-Path $Bin 'worlds.cmd'))) { Save-Command }
        Write-Host 'Everybody is awake.'
    }
}

function Start-Programs {
    if (-not (Test-Here world)) {
        if ($Do -ne 'build') { Write-Host 'Fetching the first program, about 50 MB...' }
        Get-Program world
    }
    Set-Seen
    if (-not (Write-List $List)) {
        Stop-With ("Docker can't run the program. 'docker run --rm hello-world' shows whether Docker works.`n" +
            "What it said: $script:Said")
    }
    # Docker Desktop has a button for a pause, and a start doesn't end one
    if ((Invoke-Compose ps -q --status paused) -and $script:Said.Trim()) { [void](Invoke-Compose unpause) }
    Write-Host 'Starting...'
    if ((Test-Here openclaw) -and (Test-Here rooms)) {
        if (-not (Start-World)) { Stop-Broken }
        Open-Page
        return
    }
    if (-not (Start-World world)) { Stop-Broken }
    Open-Page
    # The large ones take a minute or more, and the page is good for the setup already
    if ($Do -ne 'build') {
        Write-Host 'You can begin there now. Two more programs are still on their way, about 140 MB.'
        Write-Host 'Please leave this window open until they are here.'
    }
    Get-OtherPrograms $List
    if (-not (Start-Containers) -or -not (Test-Standing)) { Stop-Broken }
    Show-Link       # the first one may be older than ten minutes by now
}

function Copy-All([string]$From, [string]$To, [string]$Image) {     # one of the two is /copy, a volume of its own
    $places = @('-v', "${Name}_before:/copy")
    foreach ($volume in 'world', 'claw', 'rooms') {      # only those that exist, 'docker run' would make new ones
        if (Invoke-Docker volume inspect "${Name}_$volume") { $places += '-v', "${Name}_${volume}:/now/$volume" }
    }
    if ($places.Count -eq 2) { return $true }
    # no double quotes in here: PowerShell 5.1 loses them on the way to a program
    $work = 'cd $0 && for v in *; do ' +
        'mkdir -p $1/$v && find $1/$v -mindepth 1 -delete && cp -a $v/. $1/$v/ || exit 1; done'
    Invoke-Docker run --rm --network none --user 0 --entrypoint sh @places $Image -c $work $From $To
}

function Remove-Copy { [void](Invoke-Docker volume rm "${Name}_before") }       # the keys are in it too

# The old one runs on until everything new is here, and every way back stays open
function Update-Version([string]$Installed) {
    $script:Patience = 40
    if ($Installed -eq $Version) { Write-Host "You have version $Version, this is another build of it." }
    else { Write-Host "You have version $Installed, this is $Version." }
    Write-Host 'The world runs on until everything is here.'
    Copy-Item $Settings "$Settings.before" -Force
    try {
        Set-MyImages
        Get-Program world
        Set-Seen
        if (-not (Write-List "$List.next")) {
            $why = $script:Said
            Remove-Images { Get-Setting $args[0] } { Get-Before $args[0] }
            Stop-With "The new version doesn't run on this computer. Nothing has changed.`nWhat it said: $why"
        }
        Get-OtherPrograms "$List.next"
        Write-Host 'Everybody sleeps for a moment...'
        [void](Invoke-Compose stop)
        if (-not (Copy-All /now /copy (Get-Image world))) {
            Copy-Item "$Settings.before" $Settings -Force
            Remove-Copy
            [void](Invoke-Compose start)
            Stop-With "I couldn't make a copy of your world, so nothing was updated. Is the disk full? It runs again."
        }
        Copy-Item $List "$List.before" -Force
        Move-Item "$List.next" $List -Force
        if (-not (Start-World) -or -not (Test-Standing)) {
            $last = Get-Tail $script:Said
            if (-not $last) { $last = 'nothing at all' }
            Stop-With ("The new version didn't start, so the old one runs again with everything as it was before.`n" +
                "What the new one said:`n$last")
        }
        Complete-Update
    }
    finally { Undo-Update }       # also after Ctrl+C. Without anything to undo it does nothing
    Save-Command
    Write-Host "This is version $Version now, and everybody is still there."
    Open-Page
}

function Get-Before([string]$Key) {
    $line = Get-Lines "$Settings.before" | Where-Object { $_.StartsWith("$Key=") } | Select-Object -Last 1
    "$line".Substring([math]::Min("$line".Length, $Key.Length + 1))
}
function Remove-Images([scriptblock]$These, [scriptblock]$Those) {      # the ones of These that aren't in Those
    $keys = 'AW_IMAGE_WORLD', 'AW_IMAGE_OPENCLAW', 'AW_IMAGE_ROOMS'
    $keep = $keys | ForEach-Object { & $Those $_ }
    $keys | ForEach-Object { & $These $_ } | Where-Object { $keep -notcontains $_ } |
        ForEach-Object { [void](Invoke-Docker image rm $_) }
}

function Complete-Update {
    Remove-Images { Get-Before $args[0] } { Get-Setting $args[0] }
    Remove-Item -Force "$List.before", "$Settings.before"
    Remove-Copy
}

function Undo-Update {
    Remove-Item -Force "$List.next" -ErrorAction SilentlyContinue
    if (-not (Test-Path "$Settings.before")) { return }
    if (-not (Test-Path "$List.before")) { Move-Item -Force "$Settings.before" $Settings; return }
    Write-Host "Going back to version $(Get-Before AW_INSTALLED)..."
    [void](Invoke-Compose down --remove-orphans)
    Remove-Images { Get-Setting $args[0] } { Get-Before $args[0] }
    Move-Item -Force "$List.before" $List
    Move-Item -Force "$Settings.before" $Settings
    if (Copy-All /copy /now (Get-Image world)) { Remove-Copy }
    else { Write-Host "The copy from before couldn't be put back. It lies in the volume ${Name}_before." }
    if (-not (Start-World)) { Write-Host "The old version doesn't answer either. '$Call logs' says why." }
}

function Repair-Update {          # an update was cut off, by a closed window perhaps
    if (-not (Test-Path "$Settings.before")) { return }
    if (Test-Path "$List.before") {
        Write-Host 'The last update was cut off. Finishing it...'
        $script:Patience = 40
        if ((Start-World) -and (Test-Standing)) { Complete-Update; return }
    }
    Undo-Update
}

# The page is there. The others have to be well too, and each image knows how to check itself
function Test-Standing {
    Start-Sleep 2
    $until = (Get-Date).AddSeconds($script:Patience)
    $look = '{{.State.Status}} {{.RestartCount}} {{if .State.Health}}{{.State.Health.Status}}{{end}}'
    while ($true) {
        $waiting = $false
        [void](Invoke-Compose ps --all -q)
        foreach ($id in $script:Said.Trim() -split "`n") {
            [void](Invoke-Docker inspect -f $look $id)
            if ($script:Said -notmatch '^running [012] ' -or $script:Said -match 'unhealthy') {
                [void](Invoke-Docker inspect -f '{{.Name}}' $id)
                $who = $script:Said.Trim('/', ' ')
                [void](Invoke-Docker logs --tail 7 $id)
                $script:Said = "$who doesn't stay on its feet`n$script:Said"
                return $false
            }
            if ($script:Said -match 'starting') { $waiting = $true }
        }
        if (-not $waiting -or (Get-Date) -ge $until) { return $true }
        Start-Sleep 1
    }
}

function Update-Me {      # the newest script knows what belongs to it, so it does the rest
    New-Item -ItemType Directory -Force $Bin | Out-Null
    $file = Join-Path $Bin 'newest.ps1'
    if (-not (Save-Url "$Releases/latest/download/worlds.ps1" $file)) {
        $yours = if ((Get-Setting AW_BUILT) -eq 'yes') {
            "`nYou built yours yourself. For a newer one get the newest files, and build in their folder again."
        }
        if ($script:Refused) {
            Stop-With "GitHub has no newer version to hand out right now. Nothing has changed.$yours"
        }
        Stop-With "I couldn't get the newest version from GitHub. Is there internet? Nothing has changed.$yours"
    }
    if (-not (Test-Whole $file)) { Stop-With 'Only a part of the newest version arrived. Nothing has changed.' }
    & (Get-Process -Id $PID).Path -NoProfile -ExecutionPolicy Bypass -File $file newest
    $global:LASTEXITCODE = $LASTEXITCODE
    Remove-Item -Force $file -ErrorAction SilentlyContinue
}

function Start-Claude {
    Enter-Lock
    Set-Wishes
    if ($With -eq 'off') {
        # while it still reaches the internet, so that Anthropic hears of it
        if (-not (Start-Containers openclaw) -or -not (Invoke-Compose exec -T openclaw claude-sign-in --out)) {
            Write-Host "The sign-in couldn't be deleted. '$Call claude off' tries again."
        }
        Set-Setting AW_CLAUDE ''
        if (-not (Write-List $List) -or -not (Start-World)) { Stop-Broken }
        Write-Host 'OpenClaw has no way to the internet any more.'
        Write-Host 'If your people thought with Claude Code, choose another AI on the page.'
        return
    }
    Get-Program openclaw
    if ((Get-Setting AW_CLAUDE) -ne 'on' -or -not (Test-AllRunning)) {
        Write-Host 'Letting OpenClaw reach the internet, only Claude Code needs that...'
        Set-Setting AW_CLAUDE on
        if (-not (Write-List $List) -or -not (Start-World)) { Stop-Broken }
    }
    Exit-Lock             # signing in can take long, and nothing changes here meanwhile
    Write-Host 'Now Claude Code asks you to sign in with your own account.'
    $words = 'compose', '-p', $Name, '--project-directory', $Here, '-f', $List, 'exec', 'openclaw', 'claude-sign-in'
    if (-not (Show-Docker $words)) {
        Stop-With "Nobody was signed in. '$Call claude' tries again, '$Call claude off' forgets about it."
    }
    Open-Page
}

# $Kind is container, network or volume. Docker knows by itself what is ours, also when somebody deleted our folder
function Get-Belonging([string]$Kind, [string]$What = '-q') {
    $all = @(if ($Kind -eq 'container') { '--all' })      # without @() it is a word, and @all would spell it out
    [void](Invoke-Docker $Kind ls @all $What --filter "label=com.docker.compose.project=$Name")
    $script:Said -split "`n" | Where-Object { $_.Trim() }
}

function Remove-Everything {
    if (-not (Test-Path $Here) -and -not (Get-Belonging container) -and -not (Get-Belonging volume)) {
        Stop-With 'There is nothing to remove.'
    }
    if ($With -notin '--yes', 'yes') {
        Write-Host 'This deletes everything for good: the people, their rooms and diaries, and the worlds you made.'
        $answer = Read-Host 'Type "yes"'
        if ($answer -ne 'yes') { Stop-With 'Nothing was deleted.' }
    }
    Enter-Lock
    $used = @(Get-Belonging container '--format={{.Image}}')
    foreach ($kind in 'container', 'network', 'volume') {
        $these = @(Get-Belonging $kind)
        if ($these -and -not (Invoke-Docker $kind rm -f @these)) {
            Stop-With "Not everything went away. What Docker said: $script:Said"
        }
    }
    Remove-Copy
    $built = Get-Setting AW_BUILT
    $used + @('world', 'openclaw', 'rooms' | ForEach-Object { Get-Image $_ }) + $World, $OpenClaw, $Rooms |
        Where-Object { $_ } | ForEach-Object { [void](Invoke-Docker image rm $_) }
    Exit-Lock
    # Only what this script made, whatever AW_HOME may be
    $made = '.env', 'compose.yaml', '.env.before', 'compose.yaml.before', 'compose.yaml.next', 'lock',
        'bin/script.ps1', 'bin/worlds.cmd', 'bin/newest.ps1' | ForEach-Object { Join-Path $Here $_ }
    try {
        $made | Where-Object { Test-Path $_ } | ForEach-Object { Remove-Item -Force $_ -ErrorAction Stop }
        foreach ($folder in $Bin, $Here) {
            $empty = (Test-Path $folder) -and -not (Get-ChildItem -Force $folder)
            if ($empty) { Remove-Item -Force $folder -ErrorAction Stop }
        }
    }
    catch { Stop-With "Docker is clean. Only this folder couldn't be deleted, please do it yourself: $Here" }
    Write-Host 'Everything is gone. Docker itself is still there, that one is yours.'
    if ($built -eq 'yes') {
        Write-Host "It also keeps what it needed for building. 'docker builder prune' offers to delete that."
    }
}

function Show-Help {
    Write-Host @"
Augura Agent Worlds $Version, a small world of AI people on your own computer

  $Call            start, or open the page again
  $Call stop       everybody sleeps, nothing is lost
  $Call status     what is running
  $Call logs       what the programs say
  $Call update     get the newest version
  $Call claude     let the people think with your own Claude Code ('claude off': no longer)
  $Call remove     take everything away again

Set before the command, these stay: `$env:AW_PORT = 9000 for another port, and
`$env:AW_OLLAMA = 'http://other-computer:11434' for an Ollama on another computer.
Everything lies in $Here and in Docker.
"@
}

$Do = $Do.TrimStart('-')
try {
    if ($Do -in 'help', 'h', '?') { Show-Help; return }
    if ($Do -eq 'version') { Write-Host $Version; return }
    if ($Do -notin 'start', 'open', 'build', 'newest', 'stop', 'status', 'logs', 'update', 'claude', 'remove') {
        Show-Help; $global:LASTEXITCODE = 2; return
    }
    Find-Docker
    if ($Do -in 'stop', 'status', 'logs', 'update', 'claude' -and -not (Test-Path $List)) {
        if (Test-Path (Join-Path $Bin 'worlds.cmd')) { Stop-With "There is no world here yet. '$Call' makes one." }
        Stop-With "There is no world here. The line that makes one stands at $($Releases -replace '/releases$')"
    }
    switch ($Do) {
        { $_ -in 'start', 'open', 'build' } {
            if ($Do -ne 'build' -and (Test-Busy)) { Open-Page } else { Start-Everything }
        }
        'newest' {        # only 'update' calls this, in the script it has just fetched
            $installed = Get-Setting AW_INSTALLED
            if (Test-GoesOn $installed) { Start-Everything }
            else { Write-Host "You have the newest version, $installed." }
        }
        'stop' {
            Enter-Lock
            if (-not (Invoke-Compose stop)) { Stop-With "It didn't stop. What Docker said: $script:Said" }
            Write-Host "Everybody sleeps. '$Call' wakes them."
        }
        'status' {
            Write-Host "Augura Agent Worlds $(Get-Setting AW_INSTALLED), port $(Get-Setting AW_PORT), folder $Here"
            [void](Invoke-Compose ps --all --format 'table {{.Service}}\t{{.Status}}')
            Write-Host $script:Said
            if (Test-Page) { Write-Host "The page answers. '$Call' opens it." }
            else { Write-Host "The page doesn't answer. '$Call' starts it." }
        }
        'logs' {
            if ($With) { [void](Invoke-Compose logs --tail 300 $With) } else { [void](Invoke-Compose logs --tail 300) }
            # OpenClaw tells a hundred steps of every start, and nobody can use them
            $script:Said -split "`n" | Where-Object { $_ -notmatch 'gateway\] startup phase: ' } | Write-Host
        }
        'update' { Update-Me; return }
        'claude' { Start-Claude }
        'remove' { Remove-Everything }
    }
    $global:LASTEXITCODE = 0
}
catch [OperationCanceledException] {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Yellow
    $global:LASTEXITCODE = 1
}
finally { Exit-Lock }
}
$text = if ($PSCommandPath) { [IO.File]::ReadAllText($PSCommandPath) } else { '' }
if ($args) {      # PowerShell takes --build and --yes for names of parameters it doesn't know
    if ($Do -eq 'start') { $Do = [string]$args[0] } else { $With = [string]$args[0] }
}
& $Augura $Do $With $text
if ($PSCommandPath) { exit $global:LASTEXITCODE }
# the end
