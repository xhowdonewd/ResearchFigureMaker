param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path -LiteralPath 'packaging_dependencies') {
    $env:PYTHONPATH = Join-Path $PSScriptRoot 'packaging_dependencies'
}
& $Python -m PyInstaller --noconfirm --clean ResearchFigureMaker-Lite.spec
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
Compress-Archive -LiteralPath 'dist\ResearchFigureMaker-Lite' -DestinationPath 'dist\ResearchFigureMaker-Lite-win64.zip' -Force -CompressionLevel Optimal
