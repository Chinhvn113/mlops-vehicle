# Run Ansible tools on Windows through the pinned controller image (tools/ansible/Dockerfile).
#   scripts/ansible.ps1 ansible --version
#   scripts/ansible.ps1 ansible-playbook -i ansible/inventory/aws_ec2.yml ansible/site.yml
# Mounts the repo at /work and %USERPROFILE%\.aws read-only (Learner Lab session credentials).
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$inputs = @('tools/ansible/Dockerfile', 'requirements/ansible.txt', 'ansible/requirements.yml') |
    ForEach-Object { Get-Content -Raw (Join-Path $root $_) }
$sha = [Security.Cryptography.SHA256]::Create()
$hash = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($inputs -join "`n"))) | Select-Object -First 6 | ForEach-Object { $_.ToString('x2') })
$image = "mlops-ansible:$hash"

if (-not (docker images -q $image)) {
    Write-Host "building $image ..."
    docker build -q -t $image -f (Join-Path $root 'tools/ansible/Dockerfile') $root | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "docker build failed" }
}
$aws = Join-Path $env:USERPROFILE '.aws'
$kube = Join-Path $env:USERPROFILE '.kube'
New-Item -ItemType Directory -Force $kube | Out-Null
# Windows PowerShell 5.1 turns any stderr line of a native command into an error under 'Stop'
# (Ansible prints harmless deprecation warnings there): rely on the exit code instead.
$ErrorActionPreference = 'Continue'
$tty = if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) { '-i' } else { '-it' }
docker run --rm $tty `
    -v "${root}:/work" -v "${aws}:/root/.aws:ro" -v "${kube}:/root/.kube" `
    -e AWS_PROFILE -e ANSIBLE_CONFIG=/work/ansible/ansible.cfg -w /work/ansible -e "PYTHONWARNINGS=ignore:DSA is deprecated" -e AWS_REGION=us-east-1 -e AWS_DEFAULT_REGION=us-east-1 `
    $image @args
exit $LASTEXITCODE
