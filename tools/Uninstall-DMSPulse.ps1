param(
    [switch]$KeepData,
    [switch]$KeepConfiguration,
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

function Get-InstallationCleanupScript([string]$Directory, [int]$UninstallerProcessId) {
    $escapedDirectory = $Directory.Replace("'", "''")
    return @"
`$ErrorActionPreference = 'Stop'
`$directory = '$escapedDirectory'
Wait-Process -Id $UninstallerProcessId -ErrorAction SilentlyContinue
try {
    foreach (`$name in @('DMSPulse.exe', 'Uninstall-DMSPulse.ps1')) {
        `$file = Join-Path `$directory `$name
        if (Test-Path -LiteralPath `$file) {
            Remove-Item -LiteralPath `$file -Force
        }
    }
    if ((Test-Path -LiteralPath `$directory -PathType Container) -and
        -not (Get-ChildItem -LiteralPath `$directory -Force | Select-Object -First 1)) {
        Remove-Item -LiteralPath `$directory -Force
    }
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        "No se pudieron eliminar todos los archivos de la aplicación: `$(`$_.Exception.Message)",
        'Aviso de desinstalación',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Warning
    ) | Out-Null
    exit 1
}
"@
}

$installDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$appExecutable = Join-Path $installDirectory 'DMSPulse.exe'
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\DMSPulse'
$defaultDataDirectory = Join-Path $env:LOCALAPPDATA 'DMSPulse'
$configurationDirectory = Join-Path $env:APPDATA 'DMSPulse\config'
$legacyConfigurationDirectory = Join-Path $defaultDataDirectory 'config'
Set-Location -LiteralPath $env:TEMP

$removeData = -not $KeepData
$removeConfiguration = -not $KeepConfiguration
if (-not $Quiet -and -not $KeepData) {
    $choice = [System.Windows.Forms.MessageBox]::Show(
        "¿Deseas eliminar los documentos, la base de datos y las copias de seguridad de DMSPulse?`r`n`r`n" +
        "Sí: elimina los datos de usuario.`r`n" +
        "No: conserva los datos de usuario.",
        'Desinstalar DMSPulse',
        [System.Windows.Forms.MessageBoxButtons]::YesNoCancel,
        [System.Windows.Forms.MessageBoxIcon]::Question
    )
    if ($choice -eq [System.Windows.Forms.DialogResult]::Cancel) { exit 0 }
    $removeData = $choice -eq [System.Windows.Forms.DialogResult]::Yes
}
if (-not $Quiet -and -not $KeepConfiguration) {
    $choice = [System.Windows.Forms.MessageBox]::Show(
        "¿Deseas eliminar los archivos de configuración de DMSPulse?`r`n`r`n" +
        "Sí: elimina preferencias, categorías y reglas personalizadas.`r`n" +
        "No: conserva los archivos de configuración para una instalación futura.",
        'Desinstalar DMSPulse',
        [System.Windows.Forms.MessageBoxButtons]::YesNoCancel,
        [System.Windows.Forms.MessageBoxIcon]::Question
    )
    if ($choice -eq [System.Windows.Forms.DialogResult]::Cancel) { exit 0 }
    $removeConfiguration = $choice -eq [System.Windows.Forms.DialogResult]::Yes
}

$settingsPath = Join-Path $configurationDirectory 'settings.json'
if (-not (Test-Path $settingsPath)) {
    $settingsPath = Join-Path $legacyConfigurationDirectory 'settings.json'
}
$customDataDirectory = $null
if (Test-Path $settingsPath) {
    try {
        $settings = Get-Content -Raw -Encoding UTF8 $settingsPath | ConvertFrom-Json
        if ($settings.data_directory) { $customDataDirectory = [string]$settings.data_directory }
    } catch {
        [System.Windows.Forms.MessageBox]::Show(
            "No se pudo leer settings.json. Se conservarán los datos por seguridad.",
            'Aviso de desinstalación',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        ) | Out-Null
        $removeData = $false
    }
}

$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\DMSPulse'
$desktop = [Environment]::GetFolderPath('Desktop')
$taskbarPins = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
$automaticDestinations = Join-Path $env:APPDATA 'Microsoft\Windows\Recent\AutomaticDestinations'
$customDestinations = Join-Path $env:APPDATA 'Microsoft\Windows\Recent\CustomDestinations'
$shortcuts = @(
    (Join-Path $startMenu 'DMSPulse.lnk'),
    (Join-Path $desktop 'DMSPulse.lnk'),
    (Join-Path $taskbarPins 'DMSPulse.lnk')
)

# Windows no expone una API soportada para eliminar todos los taskbar pins.
try {
    $shell = New-Object -ComObject Shell.Application
    $taskbarFolder = $shell.Namespace($taskbarPins)
    $pinnedLink = $taskbarFolder.ParseName('DMSPulse.lnk')
    if ($pinnedLink) {
        foreach ($verb in $pinnedLink.Verbs()) {
            $verbName = $verb.Name.Replace('&', '')
            if ($verbName -match '(?i)unpin|desanclar|quitar.*barra de tareas') {
                $verb.DoIt()
                break
            }
        }
    }
} catch { }
foreach ($destinationsPath in @($automaticDestinations, $customDestinations)) {
    if (Test-Path $destinationsPath) {
        Get-ChildItem -LiteralPath $destinationsPath -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match 'DMSPulse' } |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }
}
foreach ($shortcut in $shortcuts) {
    if (Test-Path $shortcut) { Remove-Item -LiteralPath $shortcut -Force -ErrorAction SilentlyContinue }
}
if ((Test-Path $startMenu) -and -not (Get-ChildItem -LiteralPath $startMenu -Force | Select-Object -First 1)) {
    Remove-Item -LiteralPath $startMenu -Force -ErrorAction SilentlyContinue
}

# Cierra únicamente los procesos iniciados desde esta carpeta de instalación.
try {
    Get-CimInstance Win32_Process -Filter "Name = 'DMSPulse.exe'" |
        Where-Object { $_.ExecutablePath -eq $appExecutable } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
} catch { }

if (Test-Path $uninstallKey) { Remove-Item -LiteralPath $uninstallKey -Recurse -Force }

if ($removeData -and -not $removeConfiguration -and (Test-Path $legacyConfigurationDirectory)) {
    New-Item -ItemType Directory -Force -Path $configurationDirectory | Out-Null
    foreach ($name in @('settings.json', 'categories.json', 'classification_rules.json')) {
        $source = Join-Path $legacyConfigurationDirectory $name
        $target = Join-Path $configurationDirectory $name
        if ((Test-Path $source) -and -not (Test-Path $target)) {
            Copy-Item -LiteralPath $source -Destination $target
        }
    }
}

if ($removeConfiguration) {
    foreach ($directory in @($configurationDirectory, $legacyConfigurationDirectory)) {
        foreach ($name in @('settings.json', 'categories.json', 'classification_rules.json')) {
            $configFile = Join-Path $directory $name
            if (Test-Path $configFile) { Remove-Item -LiteralPath $configFile -Force -ErrorAction SilentlyContinue }
        }
        if ((Test-Path $directory) -and -not (Get-ChildItem -LiteralPath $directory -Force | Select-Object -First 1)) {
            Remove-Item -LiteralPath $directory -Force -ErrorAction SilentlyContinue
        }
    }
}

if ($removeData) {
    if (Test-Path $defaultDataDirectory) {
        Remove-Item -LiteralPath $defaultDataDirectory -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($customDataDirectory -and (Test-Path $customDataDirectory)) {
        $customPath = [System.IO.Path]::GetFullPath($customDataDirectory)
        $driveRoot = [System.IO.Path]::GetPathRoot($customPath)
        if ($customPath -ne $driveRoot -and $customPath -ne $env:USERPROFILE -and
            $customPath -ne [System.IO.Path]::GetFullPath($defaultDataDirectory)) {
            Remove-Item -LiteralPath (Join-Path $customPath 'dmspulse.db') -Force -ErrorAction SilentlyContinue
            Remove-Item -LiteralPath (Join-Path $customPath 'backups') -Recurse -Force -ErrorAction SilentlyContinue
            if ((Test-Path $customPath) -and -not (Get-ChildItem -LiteralPath $customPath -Force | Select-Object -First 1)) {
                Remove-Item -LiteralPath $customPath -Force -ErrorAction SilentlyContinue
            }
        }
    }
}

# Difiere el borrado del desinstalador hasta que el proceso termine.
if (Test-Path $installDirectory) {
    $cleanupScript = Get-InstallationCleanupScript $installDirectory $PID
    $encodedCleanup = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($cleanupScript))
    Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @(
        '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encodedCleanup
    ) -WorkingDirectory $env:TEMP | Out-Null
}

$dataMessage = if ($removeData) { 'Se eliminarán los datos de usuario.' } else { 'Se conservarán los datos de usuario.' }
$configurationMessage = if ($removeConfiguration) { 'Se eliminará la configuración.' } else { 'Se conservará la configuración.' }
$message = "La aplicación se desinstaló. $dataMessage $configurationMessage Los accesos directos se eliminaron."
if (-not $Quiet) {
    [System.Windows.Forms.MessageBox]::Show(
        $message,
        'Desinstalación completada',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Information
    ) | Out-Null
}
