@echo off
rem Disinstalla Battlefield Stats: chiude il programma, toglie l'icona e la cartella del programma.
rem Chiede se tenere la cartella degli screenshot e Python. La parte in PowerShell e' in fondo,
rem dopo :powershell. Prima si esce dalla cartella, altrimenti Windows non la lascia cancellare;
rem alla fine "(goto)" chiude il .bat senza rileggerlo, perche' non esiste piu'.
title Battlefield Stats - disinstallazione
set "BF_SELF=%~f0"
cd /d "%TEMP%"
powershell -NoProfile -Command "$text = [IO.File]::ReadAllText($env:BF_SELF); Invoke-Expression ($text -split '(?m)^:powershell\r?$', 2)[1]" & (goto) 2>nul
:powershell
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $env:BF_SELF
Set-Location -LiteralPath $env:TEMP

function Finish($message) {
    Write-Host ''
    Write-Host $message
    Read-Host 'Premi Invio per chiudere' | Out-Null
    exit
}
trap { Finish "Errore imprevisto, non è stato completato tutto: $($_.Exception.Message)" }

function Ask($question) {
    while ($true) {
        $answer = Read-Host "$question [s/n]"
        if ($null -eq $answer) { return $false }
        switch ($answer.Trim().ToLower()) {
            { $_ -in 's', 'si', 'sì' } { return $true }
            { $_ -in 'n', 'no' } { return $false }
        }
    }
}

function Normalize($path) { [IO.Path]::GetFullPath($path).TrimEnd('\') }

# Vero se $path è $folder o sta dentro $folder
function Inside($path, $folder) {
    if (-not $path) { return $false }
    $path = (Normalize $path) + '\'
    return $path.StartsWith((Normalize $folder) + '\', [StringComparison]::OrdinalIgnoreCase)
}

# Le cartelle di Windows e quelle che contengono il programma non si cancellano mai intere
function Is-Protected($folder) {
    $windows = 'Desktop', 'MyDocuments', 'MyPictures', 'MyVideos', 'UserProfile' |
        ForEach-Object { [Environment]::GetFolderPath($_) }
    $windows += (Join-Path $env:USERPROFILE 'Downloads'), $env:OneDrive, [IO.Path]::GetPathRoot($folder)
    foreach ($path in $windows) {
        if ($path -and (Normalize $path) -eq (Normalize $folder)) { return $true }
    }
    return Inside $root $folder
}

# Python usato dal programma, se è stato installato con il programma di installazione ufficiale
function Find-Python {
    $venv = Join-Path $root '.venv\pyvenv.cfg'
    if (-not (Test-Path -LiteralPath $venv)) { return $null }
    $line = Get-Content -LiteralPath $venv | Where-Object { $_ -match '^\s*home\s*=' } | Select-Object -First 1
    if (-not $line) { return $null }
    $home_ = ($line -split '=', 2)[1].Trim()
    $python = [pscustomobject]@{ Folder = $home_; Name = "Python ($home_)"; Uninstall = $null }
    $cores = 'HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore', 'HKLM:\Software\WOW6432Node\Python\PythonCore'
    $tag = Get-ChildItem $cores -ErrorAction SilentlyContinue | Where-Object {
        $installed = (Get-ItemProperty -LiteralPath "$($_.PSPath)\InstallPath" -ErrorAction SilentlyContinue).'(default)'
        $installed -and (Normalize $installed) -eq (Normalize $home_)
    } | Select-Object -First 1 -ExpandProperty PSChildName
    if ($tag) {
        $entry = Get-ItemProperty $uninstallKeys -ErrorAction SilentlyContinue |
            Where-Object { $_.BundleProviderKey -eq "CPython-$tag" -and $_.QuietUninstallString } | Select-Object -First 1
        if ($entry) { $python.Name = $entry.DisplayName; $python.Uninstall = $entry.QuietUninstallString }
    }
    return $python
}

function Run-Command($command) {
    if ($command -notmatch '^\s*"([^"]+)"\s*(.*)$' -and $command -notmatch '^\s*(\S+)\s*(.*)$') { return $false }
    $process = Start-Process -FilePath $Matches[1] -ArgumentList $Matches[2] -Wait -PassThru
    return $process.ExitCode -eq 0
}

function Stop-Program {
    # Il pythonw di .venv avvia a sua volta il Python installato: si fermano entrambi
    $all = Get-CimInstance Win32_Process
    $own = @($all | Where-Object { Inside $_.ExecutablePath $root })
    $ids = @($own | ForEach-Object { $_.ProcessId })
    $own += @($all | Where-Object { $ids -contains $_.ParentProcessId })
    foreach ($process in $own) { Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($own) { Start-Sleep -Seconds 2 }
}

function Remove-Shortcuts {
    $shell = New-Object -ComObject WScript.Shell
    Get-ChildItem -LiteralPath ([Environment]::GetFolderPath('Desktop')) -Filter *.lnk | ForEach-Object {
        $link = $shell.CreateShortcut($_.FullName)
        if ((Inside $link.TargetPath $root) -or ($link.WorkingDirectory -and (Inside $link.WorkingDirectory $root))) {
            Remove-Item -LiteralPath $_.FullName -Force
            Write-Host "Icona tolta: $($_.Name)"
        }
    }
}

# Cancella $folder tranne $keep, se $keep è al suo interno. Riprova: un file può restare in uso qualche secondo.
function Remove-Folder($folder, $keep) {
    for ($attempt = 1; ; $attempt++) {
        try {
            if ($keep -and (Inside $keep $folder)) {
                Get-ChildItem -LiteralPath $folder -Force | Where-Object { -not (Inside $keep $_.FullName) } |
                    Remove-Item -Recurse -Force
                Get-ChildItem -LiteralPath $folder -Directory -Force |
                    Where-Object { (Inside $keep $_.FullName) -and (Normalize $_.FullName) -ne (Normalize $keep) } |
                    ForEach-Object { Remove-Folder $_.FullName $keep }
            } else {
                Remove-Item -LiteralPath $folder -Recurse -Force
            }
            return
        } catch {
            if ($attempt -ge 5) { throw }
            Start-Sleep -Seconds 2
        }
    }
}

$uninstallKeys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'

if (-not (Test-Path -LiteralPath (Join-Path $root 'bfstats\__main__.py'))) {
    Finish 'Questo file funziona solo nella cartella del programma.'
}
$development = Join-Path $root '.dev'
if ((Test-Path -LiteralPath $development) -and
        (Get-Content -LiteralPath $development -Raw).Trim() -eq [Net.Dns]::GetHostName()) {
    Finish 'Su questo PC si modifica il programma: non si disinstalla.'
}

$config = $null
$configPath = Join-Path $root 'data\config.json'
if (Test-Path -LiteralPath $configPath) {
    $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
}
$screenshots = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Battlefield6_Stats'
if ($config -and $config.screenshots_dir) { $screenshots = $config.screenshots_dir }

Write-Host 'Disinstallazione di Battlefield Stats'
Write-Host ''
Write-Host "Programma: $root"
Write-Host 'Si cancellano il programma, l''icona sul desktop e i dati salvati su questo PC (partite e impostazioni).'
if ($config -and $config.sheet_id) {
    Write-Host 'Le partite restano nel foglio Google: dopo una nuova installazione si recuperano con'
    Write-Host '"Ripristina le partite dal foglio" nelle Impostazioni.'
} else {
    Write-Host 'ATTENZIONE: il foglio Google non è collegato, quindi le partite salvate su questo PC andranno perse.'
}
Write-Host ''
if (-not (Ask 'Vuoi disinstallare il programma?')) { Finish 'Disinstallazione annullata: non è stato cancellato niente.' }

$keepScreenshots = $true
if (Test-Path -LiteralPath $screenshots -PathType Container) {
    $files = @(Get-ChildItem -LiteralPath $screenshots -Recurse -File -Force -ErrorAction SilentlyContinue)
    $megabytes = [math]::Round(($files | Measure-Object Length -Sum).Sum / 1MB)
    Write-Host ''
    Write-Host "Cartella degli screenshot: $screenshots ($($files.Count) file, $megabytes MB)"
    if (Is-Protected $screenshots) {
        Write-Host 'È una cartella di Windows o contiene il programma, quindi resta: gli screenshot si cancellano a mano.'
    } else {
        $keepScreenshots = Ask 'Vuoi tenere la cartella degli screenshot?'
    }
}

$python = Find-Python
$removePython = $false
if ($python -and (Test-Path -LiteralPath $python.Folder)) {
    Write-Host ''
    Write-Host "Il programma usa $($python.Name)."
    Write-Host 'Può servire anche ad altri programmi: se non sai a cosa serve, tienilo.'
    $removePython = -not (Ask 'Vuoi tenere Python?')
    if ($removePython -and -not $python.Uninstall) {
        Write-Host 'Questo Python non si può togliere da qui: si toglie da Impostazioni > App > App installate.'
        $removePython = $false
    }
}

Write-Host ''
try {
    Stop-Program
    Remove-Shortcuts
    if (-not $keepScreenshots) {
        # Nel Cestino: se ci si è sbagliati, si recuperano
        Add-Type -AssemblyName Microsoft.VisualBasic
        [Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($screenshots, 'OnlyErrorDialogs', 'SendToRecycleBin')
        Write-Host 'Screenshot spostati nel Cestino.'
    }
    if ($keepScreenshots -and (Inside $screenshots $root)) {
        Remove-Folder $root $screenshots
        Write-Host "Programma cancellato. Nella sua cartella restano solo gli screenshot: $screenshots"
    } else {
        Remove-Folder $root $null
        Write-Host 'Programma cancellato.'
    }
} catch {
    Finish "Non è stato possibile completare la disinstallazione: $($_.Exception.Message)"
}

if ($removePython) {
    Write-Host "Disinstallo $($python.Name), ci vuole qualche minuto..."
    if (Run-Command $python.Uninstall) { Write-Host 'Python disinstallato.' }
    else { Write-Host 'Python non è stato disinstallato: si toglie da Impostazioni > App > App installate.' }
    # Il Python Launcher (il comando "py") serve a tutte le versioni: si toglie solo se non ne resta nessuna
    $others = Get-ChildItem 'HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore',
        'HKLM:\Software\WOW6432Node\Python\PythonCore' -ErrorAction SilentlyContinue
    $launcher = Get-ItemProperty $uninstallKeys -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -eq 'Python Launcher' -and $_.UninstallString } | Select-Object -First 1
    if (-not $others -and $launcher) {
        if (Run-Command "$($launcher.UninstallString) /passive") { Write-Host 'Python Launcher disinstallato.' }
    }
}

Finish 'Disinstallazione completata.'
