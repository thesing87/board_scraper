# PC와 NAS를 짝지음: 이 PC의 주소·MAC·서명 키를 NAS의 웹서버에 넣음 (install.ps1 뒤에 한 번, 키를 바꿨으면 다시)
#
#   powershell -ExecutionPolicy Bypass -File pc_agent\pair.ps1
#
# ssh nas로 들어갈 수 있어야 함. 키는 화면에 나오지 않고 ssh의 표준 입력으로만 감
param([string]$Root = "$env:USERPROFILE\LocalAI", [string]$Ssh = 'nas', [string]$Docker = 'sudo -n /usr/local/bin/docker')
$ErrorActionPreference = 'Stop'
$conf = Get-Content "$Root\agent\config.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$route = Find-NetRoute -RemoteIPAddress $conf.allow[0] | Where-Object { $_.IPAddress } | Select-Object -First 1
$mac = (Get-NetAdapter -InterfaceIndex $route.InterfaceIndex).MacAddress
$OutputEncoding = New-Object Text.UTF8Encoding $false
@{ host = $route.IPAddress; port = $conf.port; mac = $mac; key = $conf.key } | ConvertTo-Json -Compress |
    ssh -o BatchMode=yes $Ssh "$Docker exec -i fmkorea-web python /app/app/localai.py pair"
exit $LASTEXITCODE
