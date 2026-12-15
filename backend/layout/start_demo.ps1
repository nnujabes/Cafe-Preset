$ErrorActionPreference = 'Stop'
$demoRoot = 'D:\cafe-preset'
$modelPath = Join-Path $demoRoot 'models\ax_run8a_1210\model\ax-run8a-Q4_K_M.gguf'
$serverPath = Join-Path $demoRoot 'models\ax_run8a_1210\llama\llama-server.exe'
$logRoot = Join-Path $demoRoot 'tmp\pc4_demo'

function Test-DemoUrl([string] $Url) {
    try { $response = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing; return $response.StatusCode -eq 200 }
    catch { return $false }
}

New-Item -ItemType Directory -Force -Path $logRoot | Out-Null
if (-not (Test-DemoUrl 'http://127.0.0.1:8080/health')) {
    if (-not (Test-Path -LiteralPath $modelPath) -or -not (Test-Path -LiteralPath $serverPath)) {
        throw 'D: SSD의 run8a 모델과 llama 실행 파일을 확인해 주세요.'
    }
    $savedCuda = [Environment]::GetEnvironmentVariable('CUDA_VISIBLE_DEVICES', 'Process')
    try {
        [Environment]::SetEnvironmentVariable('CUDA_VISIBLE_DEVICES', '-1', 'Process')
        Start-Process -FilePath $serverPath -ArgumentList @('-m', $modelPath, '--device', 'none', '-ngl', '0', '-c', '4096', '-np', '1', '-t', '6', '-tb', '6', '--host', '127.0.0.1', '--port', '8080') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logRoot 'ax.stdout.log') -RedirectStandardError (Join-Path $logRoot 'ax.stderr.log')
    } finally {
        [Environment]::SetEnvironmentVariable('CUDA_VISIBLE_DEVICES', $savedCuda, 'Process')
    }
}
if (-not (Test-DemoUrl 'http://127.0.0.1:8765/viewer/')) {
    $env:PYTHONUTF8 = '1'
    $env:OPENBLAS_NUM_THREADS = '1'
    Start-Process -FilePath (Get-Command python).Source -ArgumentList @('serve.py') -WorkingDirectory $PSScriptRoot  # serve.py 는 이 폴더(backend/layout) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logRoot 'viewer.stdout.log') -RedirectStandardError (Join-Path $logRoot 'viewer.stderr.log')
}
Write-Output 'A.X는 CPU 전용으로 실행합니다. 로딩 뒤 아래 주소를 열어 주세요.'
Write-Output 'http://127.0.0.1:8765/viewer/?scene=c1:demo_start_a&style=white_minimal'
