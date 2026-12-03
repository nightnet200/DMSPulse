param(
    [switch]$KeepInstallationAndData,
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$installDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$appExecutable = Join-Path $installDirectory 'DMSPulse.exe'
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\DMSPulse'
$defaultDataDirectory = Join-Path $env:LOCALAPPDATA 'DMSPulse'
Set-Location -LiteralPath $env:TEMP

$removeInstallationAndData = -not $KeepInstallationAndData
if (-not $KeepInstallationAndData) {
    $choice = [System.Windows.Forms.MessageBox]::Show(
        "¿Deseas eliminar la carpeta de instalación junto con los documentos y la configuración personal?`r`n`r`n" +
        "Sí: elimina la carpeta de instalación y los datos/configuración del usuario.`r`n" +
        "No: conserva la carpeta de instalación junto con los datos y la configuración.`r`n`r`n" +
        "En ambos casos se eliminan los accesos directos y el registro de desinstalación.",
        'Desinstalar DMSPulse',
        [System.Windows.Forms.MessageBoxButtons]::YesNoCancel,
        [System.Windows.Forms.MessageBoxIcon]::Question
    )
    if ($choice -eq [System.Windows.Forms.DialogResult]::Cancel) { exit 0 }
    $removeInstallationAndData = $choice -eq [System.Windows.Forms.DialogResult]::Yes
}

$settingsPath = Join-Path $defaultDataDirectory 'config\settings.json'
$customDataDirectory = $null
if (Test-Path $settingsPath) {
    try {
        $settings = Get-Content -Raw -Encoding UTF8 $settingsPath | ConvertFrom-Json
        if ($settings.data_directory) { $customDataDirectory = [string]$settings.data_directory }
    } catch {
        [System.Windows.Forms.MessageBox]::Show(
            "No se pudo leer settings.json. Se conservará la configuración por seguridad.",
            'Aviso de desinstalación',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        ) | Out-Null
        $removeInstallationAndData = $false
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
if (Test-Path $startMenu) {
    Remove-Item -LiteralPath $startMenu -Force -Recurse -ErrorAction SilentlyContinue
}

# Cierra únicamente los procesos iniciados desde esta carpeta de instalación.
try {
    Get-CimInstance Win32_Process -Filter "Name = 'DMSPulse.exe'" |
        Where-Object { $_.ExecutablePath -eq $appExecutable } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
} catch { }

if (Test-Path $uninstallKey) { Remove-Item -LiteralPath $uninstallKey -Recurse -Force }

if ($removeInstallationAndData) {
    if (Test-Path $defaultDataDirectory) {
        Remove-Item -LiteralPath $defaultDataDirectory -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($customDataDirectory -and (Test-Path $customDataDirectory)) {
        $customPath = [System.IO.Path]::GetFullPath($customDataDirectory)
        $driveRoot = [System.IO.Path]::GetPathRoot($customPath)
        if ($customPath -ne $driveRoot -and $customPath -ne $env:USERPROFILE) {
            Remove-Item -LiteralPath $customPath -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

# PowerShell se ejecuta desde la carpeta que puede retirarse; difiere el borrado hasta salir.
if ($removeInstallationAndData -and (Test-Path $installDirectory)) {
    $quotedDirectory = ConvertTo-Json -InputObject $installDirectory -Compress
    $uninstallerProcessId = $PID
    $cleanupScript = "`$directory = $quotedDirectory; " +
        "Wait-Process -Id $uninstallerProcessId -ErrorAction SilentlyContinue; " +
        "Remove-Item -LiteralPath `$directory -Recurse -Force -ErrorAction SilentlyContinue"
    $encodedCleanup = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($cleanupScript))
    Start-Process -FilePath 'powershell.exe' -WindowStyle Hidden -ArgumentList @(
        '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encodedCleanup
    ) -WorkingDirectory $env:TEMP | Out-Null
}

$message = if ($removeInstallationAndData) {
    'La carpeta de instalación y los datos de usuario se eliminarán.'
} else {
    'Se conservarán la carpeta de instalación, los documentos y la configuración personal.'
}
if (-not $Quiet) {
    [System.Windows.Forms.MessageBox]::Show(
        $message,
        'Desinstalación completada',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Information
    ) | Out-Null
}
