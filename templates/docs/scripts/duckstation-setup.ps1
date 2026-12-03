{% autoescape off %}# Points DuckStation's achievements at RetroPlatinas, or, with -Undo, back at RetroAchievements.
#
# What it does, and nothing else:
#   1. Finds DuckStation's settings.ini (or uses the path given with -Settings).
#   2. Stops if DuckStation is open, since DuckStation would overwrite the change.
#   3. Copies settings.ini to settings.ini.retroplatinas-backup-<date> beside it.
#   4. In the [Cheevos] section, sets "Host = <this site>" (or, with -Undo, removes Host) and
#      removes the saved login (Username, Token, AvatarURL, LoginTimestamp): DuckStation sends
#      that token to whatever server Host names, and one account's token means nothing to the
#      other server.
#   5. Offers to open DuckStation.
#
# Usage: right-click the file > Run with PowerShell, or
#        powershell -ExecutionPolicy Bypass -File retroplatinas-duckstation.ps1 [-Undo] [-Settings <path>]
param(
    [switch]$Undo,
    [string]$Settings = ''
)
$ErrorActionPreference = 'Stop'

$ServerUrl = {{ server_url }}
$RemovedKeys = 'Host {{ login_keys }}' -split ' '
# Where a DuckStation folder usually ends up, and how deep to look in each for the program.
$ProgramSearchDepth = 3
$ProgramFolders = @(
    [Environment]::GetFolderPath('Desktop'),
    (Join-Path $HOME 'Downloads'),
    [Environment]::GetFolderPath('MyDocuments'),
    $env:ProgramFiles,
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

# The DuckStation program in one of the usual folders, if there is one.
function Find-DuckStation {
    foreach ($folder in $ProgramFolders) {
        if ($folder -and (Test-Path -LiteralPath $folder -PathType Container)) {
            $program = Get-ChildItem -LiteralPath $folder -Filter 'duckstation-qt*.exe' -File `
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

# DuckStation's own order: a settings.ini or portable.txt beside the program makes it portable;
# otherwise Documents\DuckStation when that folder already exists, else %LOCALAPPDATA%\DuckStation.
function Find-Settings([string]$Program) {
    # Empty when the Documents folder does not exist.
    $myDocuments = [Environment]::GetFolderPath('MyDocuments')
    if ($myDocuments) {
        $documents = Join-Path $myDocuments 'DuckStation'
    } else {
        $documents = $null
    }
    if ($Program) {
        $beside = Split-Path -Parent $Program
    } else {
        $beside = $null
    }
    if ($beside -and ((Test-Path -LiteralPath (Join-Path $beside 'settings.ini')) -or
            (Test-Path -LiteralPath (Join-Path $beside 'portable.txt')))) {
        return Join-Path $beside 'settings.ini'
    } elseif ($documents -and (Test-Path -LiteralPath $documents -PathType Container)) {
        return Join-Path $documents 'settings.ini'
    } else {
        return Join-Path (Join-Path $env:LOCALAPPDATA 'DuckStation') 'settings.ini'
    }
}

# Rewrites [Cheevos] without Host and the login, then adds the new Host at the end of the
# section, or a new [Cheevos] section when the file has none.
function Edit-Settings([string[]]$Lines) {
    $output = New-Object System.Collections.Generic.List[string]
    # Blank lines in [Cheevos] wait for the next key, so Host lands before the gap between
    # sections.
    $held = New-Object System.Collections.Generic.List[string]
    $inCheevos = $false
    $found = $false
    $added = $false
    foreach ($line in $Lines) {
        if ($line -match '^\s*\[(.*)\]\s*$') {
            if ($inCheevos -and -not $Undo -and -not $added) {
                $output.Add("Host = $ServerUrl")
                $added = $true
            } else {
                # Not leaving [Cheevos], or Host already written or not wanted.
            }
            $output.AddRange($held)
            $held.Clear()
            $inCheevos = ($Matches[1].Trim() -eq 'Cheevos')
            if ($inCheevos) {
                $found = $true
            } else {
                # Another section.
            }
            $output.Add($line)
        } elseif ($inCheevos -and $line.Trim() -eq '') {
            $held.Add($line)
        } elseif ($inCheevos -and ($RemovedKeys -contains ($line -split '=', 2)[0].Trim())) {
            # Dropped: Host or a login key.
        } else {
            $output.AddRange($held)
            $held.Clear()
            $output.Add($line)
        }
    }
    if ($inCheevos -and -not $Undo -and -not $added) {
        $output.Add("Host = $ServerUrl")
    } elseif (-not $found -and -not $Undo) {
        $output.Add('')
        $output.Add('[Cheevos]')
        $output.Add("Host = $ServerUrl")
    } else {
        # Host already written, or removed by -Undo.
    }
    $output.AddRange($held)
    return $output.ToArray()
}

$program = Find-DuckStation
if (-not $Settings) {
    $Settings = Find-Settings $program
} else {
    # The path given on the command line.
}
if (-not (Test-Path -LiteralPath $Settings -PathType Leaf)) {
    Stop-WithMessage $MsgNotFound
} elseif (Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'duckstation*' }) {
    Stop-WithMessage $MsgRunning
} else {
    # .NET resolves a relative path against the process folder, not PowerShell's current one.
    $Settings = (Resolve-Path -LiteralPath $Settings).ProviderPath
    Write-Host "$MsgUsing $Settings"
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = "$Settings.retroplatinas-backup-$stamp"
# Two runs in the same second must not overwrite the first backup.
$copy = 1
while (Test-Path -LiteralPath $backup) {
    $copy++
    $backup = "$Settings.retroplatinas-backup-$stamp-$copy"
}
Copy-Item -LiteralPath $Settings -Destination $backup
Write-Host "$MsgBackup $backup"

$lines = [System.IO.File]::ReadAllLines($Settings)
$edited = "$Settings.retroplatinas-new"
# UTF-8 without a byte order mark, as DuckStation writes it.
[System.IO.File]::WriteAllLines($edited, (Edit-Settings $lines), (New-Object System.Text.UTF8Encoding $false))
Move-Item -LiteralPath $edited -Destination $Settings -Force

if ($Undo) {
    Write-Host $MsgUndone -ForegroundColor Green
} else {
    Write-Host $MsgDone -ForegroundColor Green
}

$answer = Read-Host $MsgOpenPrompt
if ($answer.Trim().ToLower() -eq $MsgYes -and $program) {
    Start-Process -FilePath $program
} elseif ($answer.Trim().ToLower() -eq $MsgYes) {
    Write-Host $MsgOpenYourself
    [void](Read-Host $MsgPressEnter)
} else {
    # Not opening it.
}
{% endautoescape %}