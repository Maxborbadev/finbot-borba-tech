param([switch]$SemWhatsApp)

$ErrorActionPreference = "Stop"
$base = $PSScriptRoot
$backend = Join-Path $base "backend"
$bot = Join-Path $base "whatsapp_bot"
$python = @(
    (Join-Path $base ".venv\Scripts\python.exe"),
    (Join-Path $base "venv\Scripts\python.exe")
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

if (-not $python) { throw "Crie o ambiente virtual e instale requirements.txt primeiro." }
if (-not $SemWhatsApp) {
    $node = (Get-Command node -ErrorAction Stop).Source
    if (-not (Test-Path -LiteralPath (Join-Path $bot "node_modules"))) {
        throw "Instale as dependências com npm ci --prefix whatsapp_bot."
    }
}

$env:ENV = "development"
$processos = @()
try {
    $processos += Start-Process -FilePath $python -ArgumentList "app.py" -WorkingDirectory $backend -NoNewWindow -PassThru
    $processos += Start-Process -FilePath $python -ArgumentList "-m admin_painel.app" -WorkingDirectory $backend -NoNewWindow -PassThru
    $processos += Start-Process -FilePath $python -ArgumentList "scheduler.py" -WorkingDirectory $backend -NoNewWindow -PassThru
    if (-not $SemWhatsApp) {
        $processos += Start-Process -FilePath $node -ArgumentList "baileys_bot.js" -WorkingDirectory $bot -NoNewWindow -PassThru
    }
    Write-Host "API http://127.0.0.1:5000 | Painel http://127.0.0.1:5001"
    Write-Host "Pressione Ctrl+C para encerrar os processos iniciados."
    while ($true) {
        foreach ($processo in $processos) {
            $processo.Refresh()
            if ($processo.HasExited) { throw "Um serviço encerrou com código $($processo.ExitCode). Consulte a saída acima." }
        }
        Start-Sleep -Seconds 2
    }
}
finally {
    foreach ($processo in $processos) {
        if (-not $processo.HasExited) { Stop-Process -Id $processo.Id -ErrorAction SilentlyContinue }
        $processo.Dispose()
    }
}
