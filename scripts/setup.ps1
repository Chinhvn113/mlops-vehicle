# Idempotent workstation setup for Windows (winget). Safe to run repeatedly.
$ErrorActionPreference = 'Stop'

$tools = @(
    @{ Cmd = 'git';                    Id = 'Git.Git' },
    @{ Cmd = 'py';                     Id = 'Python.Python.3.11'; Check = { (py -3.11 --version 2>$null) -match '3\.11' } },
    @{ Cmd = 'docker';                 Id = 'Docker.DockerDesktop' },
    @{ Cmd = 'aws';                    Id = 'Amazon.AWSCLI' },
    @{ Cmd = 'session-manager-plugin'; Id = 'Amazon.SessionManagerPlugin' },
    @{ Cmd = 'terraform';              Id = 'Hashicorp.Terraform' },
    @{ Cmd = 'gh';                     Id = 'GitHub.cli' },
    @{ Cmd = 'make';                   Id = 'ezwinports.make' }
)

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

foreach ($t in $tools) {
    $present = if ($t.Check) { & $t.Check } else { [bool](Get-Command $t.Cmd -ErrorAction SilentlyContinue) }
    if ($present) {
        Write-Host "[ok]      $($t.Cmd)"
        continue
    }
    Write-Host "[install] $($t.Cmd) ($($t.Id))"
    winget install --id $t.Id -e --silent --accept-source-agreements --accept-package-agreements --disable-interactivity
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) {  # 0x8A15002B = already installed
        throw "winget failed for $($t.Id) (exit $LASTEXITCODE)"
    }
    Update-SessionPath
}

Update-SessionPath
git --version
py -3.11 --version
docker --version
aws --version
terraform version
gh --version | Select-Object -First 1
make --version | Select-Object -First 1

# Python virtualenv + pinned dependencies
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not (Test-Path .venv\Scripts\python.exe)) { py -3.11 -m venv .venv }
    .\.venv\Scripts\python -m pip install -q --upgrade pip
    .\.venv\Scripts\python -m pip install -q -r requirements/torch-cpu.txt
    .\.venv\Scripts\python -m pip install -q -r requirements/dev.txt
    Write-Host 'setup complete'
} finally {
    Pop-Location
}
