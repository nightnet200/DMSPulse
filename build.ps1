$projectRoot = $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$appSpec = Join-Path $projectRoot 'DMSPulse.spec'
$installerSpec = Join-Path $projectRoot 'DMSPulseInstaller.spec'
$iconGenerator = Join-Path $projectRoot 'tools\create_icon.py'
$outputDirectory = Join-Path $projectRoot 'output'
$buildDirectory = Join-Path $projectRoot 'build'

New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null

if (-not (Test-Path $python)) {
    throw "No se encontró el entorno virtual del proyecto: $python"
}

# PyInstaller escribe su progreso en stderr; solo se valida el código de salida.
& $python -m PyInstaller --version
if ($LASTEXITCODE -ne 0) {
    throw 'PyInstaller no está instalado. Instala el extra packaging en .venv antes del build.'
}

& $python $iconGenerator
if ($LASTEXITCODE -ne 0) {
    throw 'No se pudo generar el icono transparente de DMSPulse.'
}

$distributionVersion = (& $python -c "import tomllib; from pathlib import Path; print(tomllib.loads(Path(r'$projectRoot\pyproject.toml').read_text(encoding='utf-8'))['tool']['dmspulse']['distribution-version'])").Trim()
if ($LASTEXITCODE -ne 0 -or -not $distributionVersion) {
    throw 'No se pudo leer la versión de distribución desde pyproject.toml.'
}

$appExecutable = Join-Path $outputDirectory "DMSPulse_$distributionVersion.exe"
$setupExecutable = Join-Path $outputDirectory "DMSPulse-Setup_$distributionVersion.exe"
$appLog = Join-Path $buildDirectory 'pyinstaller-app.log'
$installerLog = Join-Path $buildDirectory 'pyinstaller-installer.log'

foreach ($artifact in @(
    (Get-ChildItem -LiteralPath $outputDirectory -Filter 'DMSPulse_*.exe' -File -ErrorAction SilentlyContinue),
    (Get-ChildItem -LiteralPath $outputDirectory -Filter 'DMSPulse-Setup_*.exe' -File -ErrorAction SilentlyContinue)
)) {
    if ($artifact -and ($artifact.FullName -ne $appExecutable) -and ($artifact.FullName -ne $setupExecutable)) {
        Remove-Item -LiteralPath $artifact.FullName -Force
    }
}
foreach ($artifact in @($appExecutable, $setupExecutable)) {
    if (Test-Path $artifact) { Remove-Item -LiteralPath $artifact -Force }
}

& $python -m PyInstaller --noconfirm --clean --distpath $outputDirectory --workpath (Join-Path $buildDirectory 'pyinstaller-app') $appSpec *> $appLog
if ($LASTEXITCODE -ne 0) {
    Get-Content $appLog -Tail 30
    throw "PyInstaller falló al generar la aplicación con el código $LASTEXITCODE."
}
if (-not (Test-Path $appExecutable)) {
    throw "PyInstaller no generó el ejecutable esperado: $appExecutable"
}

$installerResources = Join-Path $buildDirectory 'installer-resources'
New-Item -ItemType Directory -Force -Path $installerResources | Out-Null
$uninstallerSource = Join-Path $projectRoot 'tools\Uninstall-DMSPulse.ps1'
$uninstallerStaged = Join-Path $installerResources 'Uninstall-DMSPulse.ps1'
$uninstallerText = [System.IO.File]::ReadAllText($uninstallerSource, [System.Text.Encoding]::UTF8)
$utf8WithBom = [System.Text.UTF8Encoding]::new($true)
[System.IO.File]::WriteAllText($uninstallerStaged, $uninstallerText, $utf8WithBom)

& $python -m PyInstaller --noconfirm --clean --distpath $outputDirectory --workpath (Join-Path $buildDirectory 'pyinstaller-installer') $installerSpec *> $installerLog
if ($LASTEXITCODE -ne 0) {
    Get-Content $installerLog -Tail 30
    throw "PyInstaller falló al generar el instalador (código $LASTEXITCODE)."
}
if (-not (Test-Path $setupExecutable)) {
    throw "PyInstaller no generó el instalador esperado: $setupExecutable"
}

Write-Output "Ejecutable generado: $appExecutable"
Write-Output "Instalador generado: $setupExecutable"
