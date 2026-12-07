{% autoescape off %}# Points RetroArch's achievements at RetroPlatinas, or, with -Undo, back at RetroAchievements.
#
# What it does, and nothing else:
#   1. Finds RetroArch's retroarch.cfg (or uses the path given with -Settings).
#   2. Stops if RetroArch is open, since RetroArch would overwrite the change when it closes.
#   3. Copies retroarch.cfg, and retroarch-keychain.cfg beside it when there is one, to
#      <file>.retroplatinas-backup-<date>.
#   4. In retroarch.cfg, sets cheevos_custom_host to this site and cheevos_enable to "true"
#      (with -Undo, empties cheevos_custom_host). In both files, empties the saved login
#      (cheevos_username, cheevos_password, cheevos_token): RetroArch sends that token to whatever
#      server cheevos_custom_host names, and one account's token means nothing to the other
#      server.
#   5. Offers to open RetroArch.
#
# Usage: right-click the file > Run with PowerShell, or
#        powershell -ExecutionPolicy Bypass -File retroplatinas-retroarch.ps1 [-Undo] [-Settings <path>]
param(
    [switch]$Undo,
    [string]$Settings = ''
)
$ErrorActionPreference = 'Stop'

$ServerUrl = {{ server_url }}
$LoginKeys = '{{ login_keys }}' -split ' '
# RetroArch keeps the login here, beside retroarch.cfg, from the release after 1.22.
$KeychainName = 'retroarch-keychain.cfg'
# Where the installer, Steam and a portable copy usually put RetroArch, and how deep to look in
# the last ones for the program.
$InstallFolders = @(
    'C:\RetroArch-Win64',
    'C:\RetroArch',
    # Interpolated rather than joined: Join-Path stops on the variable 32-bit Windows lacks.
    "$env:ProgramFiles\RetroArch",
    "${env:ProgramFiles(x86)}\Steam\steamapps\common\RetroArch"
)
$ProgramSearchDepth = 3
$ProgramFolders = @(
    [Environment]::GetFolderPath('Desktop'),
    (Join-Path $HOME 'Downloads'),
    [Environment]::GetFolderPath('MyDocuments'),
    (Join-Path $env:LOCALAPPDATA 'Programs')
)

$MsgNotFound = {{ messages.not_found }}
$MsgRunning = {{ messages.running }}
$MsgUsing = {{ messages.using }}
$MsgBackup = {{ messages.backup }}
$MsgDone = {{ messages.done }}
$MsgUndone = {{ messages.undone }}
$MsgOpenPrompt = {{ messages.open_prompt }}
$MsgYes = {{ messages.yes }}
$MsgOpenYourself = {{ messages.open_yourself }}
$MsgPressEnter = {{ messages.press_enter }}

# "Run with PowerShell" closes the window as soon as the script ends.
function Stop-WithMessage([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    [void](Read-Host $MsgPressEnter)
    exit 1
}

# retroarch.exe in an install folder, else in one of the usual folders, if there is one.
function Find-RetroArch {
    foreach ($folder in $InstallFolders) {
        $program = Join-Path $folder 'retroarch.exe'
        if (Test-Path -LiteralPath $program -PathType Leaf) {
            return $program
        } else {
            continue
        }
    }
    foreach ($folder in $ProgramFolders) {
        if ($folder -and (Test-Path -LiteralPath $folder -PathType Container)) {
            $program = Get-ChildItem -LiteralPath $folder -Filter 'retroarch.exe' -File `
                -Recurse -Depth $ProgramSearchDepth -ErrorAction SilentlyContinue |
                Select-Object -First 1
            if ($program) {
                return $program.FullName
            } else {
                continue
            }
        } else {
            continue
        }
    }
    return $null
}

# RetroArch's own order on Windows: retroarch.cfg beside the program, else %APPDATA%\retroarch.cfg.
function Find-Settings([string]$Program) {
    if ($Program) {
        $beside = Join-Path (Split-Path -Parent $Program) 'retroarch.cfg'
    } else {
        $beside = $null
    }
    if ($beside -and (Test-Path -LiteralPath $beside -PathType Leaf)) {
        return $beside
    } else {
        return Join-Path $env:APPDATA 'retroarch.cfg'
    }
}

function Backup-File([string]$Path) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = "$Path.retroplatinas-backup-$stamp"
    # Two runs in the same second must not overwrite the first backup.
    $copy = 1
    while (Test-Path -LiteralPath $backup) {
        $copy++
        $backup = "$Path.retroplatinas-backup-$stamp-$copy"
    }
    Copy-Item -LiteralPath $Path -Destination $backup
    Write-Host "$MsgBackup $backup"
}

# Empties the login keys the lines hold. With $Main (retroarch.cfg) also sets the host and turns
# achievements on, adding those lines at the end when there are none.
function Edit-Lines([string[]]$Lines, [bool]$Main) {
    $wanted = [ordered]@{}
    if ($Main -and $Undo) {
        $wanted['cheevos_custom_host'] = ''
    } elseif ($Main) {
        $wanted['cheevos_custom_host'] = $ServerUrl
        $wanted['cheevos_enable'] = 'true'
    } else {
        # The keychain: only its login is emptied.
    }
    $written = @{}
    $output = New-Object System.Collections.Generic.List[string]
    foreach ($line in $Lines) {
        $key = ($line -split '=', 2)[0].Trim()
        if (-not $line.Contains('=')) {
            $output.Add($line)
        } elseif ($wanted.Contains($key)) {
            $output.Add("$key = `"$($wanted[$key])`"")
            $written[$key] = $true
        } elseif ($LoginKeys -contains $key) {
            $output.Add("$key = `"`"")
        } else {
            $output.Add($line)
        }
    }
    foreach ($key in $wanted.Keys) {
        if ($written.Contains($key)) {
            continue
        } else {
            $output.Add("$key = `"$($wanted[$key])`"")
        }
    }
    return $output.ToArray()
}

# RetroArch writes its files with LF line endings and UTF-8 without a byte order mark.
function Edit-File([string]$Path, [bool]$Main) {
    $lines = [System.IO.File]::ReadAllText($Path) -split "\r?\n"
    if ($lines.Count -gt 0 -and $lines[-1] -eq '') {
        # The final newline, written back below.
        $lines = @($lines | Select-Object -SkipLast 1)
    } else {
        # No final newline.
    }
    $text = ((Edit-Lines $lines $Main) -join "`n") + "`n"
    $edited = "$Path.retroplatinas-new"
    [System.IO.File]::WriteAllText($edited, $text, (New-Object System.Text.UTF8Encoding $false))
    Move-Item -LiteralPath $edited -Destination $Path -Force
}

$program = Find-RetroArch
if (-not $Settings) {
    $Settings = Find-Settings $program
} else {
    # The path given on the command line.
}
if (-not (Test-Path -LiteralPath $Settings -PathType Leaf)) {
    Stop-WithMessage $MsgNotFound
} elseif (Get-Process -Name 'retroarch' -ErrorAction SilentlyContinue) {
    Stop-WithMessage $MsgRunning
} else {
    # .NET resolves a relative path against the process folder, not PowerShell's current one.
    $Settings = (Resolve-Path -LiteralPath $Settings).ProviderPath
    Write-Host "$MsgUsing $Settings"
}
$keychain = Join-Path (Split-Path -Parent $Settings) $KeychainName

Backup-File $Settings
Edit-File $Settings $true
if (Test-Path -LiteralPath $keychain -PathType Leaf) {
    Backup-File $keychain
    Edit-File $keychain $false
} else {
    # RetroArch 1.22 and earlier keep the login in retroarch.cfg.
}

if ($Undo) {
    Write-Host $MsgUndone -ForegroundColor Green
} else {
    Write-Host $MsgDone -ForegroundColor Green
}

$answer = Read-Host $MsgOpenPrompt
if ($answer.Trim().ToLower() -eq $MsgYes -and $program) {
    Start-Process -FilePath $program -WorkingDirectory (Split-Path -Parent $program)
} elseif ($answer.Trim().ToLower() -eq $MsgYes) {
    Write-Host $MsgOpenYourself
    [void](Read-Host $MsgPressEnter)
} else {
    # Not opening it.
}
{% endautoescape %}
