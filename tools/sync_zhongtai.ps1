<#
.SYNOPSIS
    鼎丰-灵犀 AI 中台 · 方案 A 一键双机同步脚本（Windows PowerShell 5.1 兼容）
.USAGE
    .\tools\sync.cmd status
    .\tools\sync.cmd pull
    .\tools\sync.cmd push "2026-12-29 收工同步"
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("status", "pull", "push")]
    [string]$Action = "status",

    [Parameter(Position = 1)]
    [string]$Message = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    $gitCmd = Join-Path $env:ProgramFiles "Git\cmd"
    if (Test-Path (Join-Path $gitCmd "git.exe")) {
        $env:Path = "$gitCmd;$env:Path"
    }
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] 未检测到 git 命令。请先安装 Git for Windows：https://git-scm.com/download/win" -ForegroundColor Red
    Write-Host "        安装后重启终端/Antigravity，再运行本脚本。" -ForegroundColor Yellow
    exit 1
}

# 自动继承 Windows 系统代理（若未显式设置 HTTPS_PROXY/HTTP_PROXY 且系统已开启代理）
if (-not $env:HTTPS_PROXY -and -not $env:HTTP_PROXY) {
    $winProxy = Get-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction SilentlyContinue
    if ($winProxy -and $winProxy.ProxyEnable -eq 1 -and $winProxy.ProxyServer) {
        $srv = $winProxy.ProxyServer.Trim()
        if ($srv -notmatch "=") {
            $proxyUrl = if ($srv -match "^https?://") { $srv } else { "http://$srv" }
            $env:HTTPS_PROXY = $proxyUrl
            $env:HTTP_PROXY = $proxyUrl
            Write-Host "[INFO] 已自动继承 Windows 系统代理: $proxyUrl" -ForegroundColor DarkGray
        }
    }
}

function Sync-WorkspaceSkillsToGlobal {
    $srcDir = Join-Path $RepoRoot ".agents\skills"
    $dstDir = Join-Path $env:USERPROFILE ".gemini\config\skills"
    if (Test-Path $srcDir) {
        New-Item -ItemType Directory -Force -Path $dstDir | Out-Null
        Get-ChildItem -Directory $srcDir | ForEach-Object {
            $target = Join-Path $dstDir $_.Name
            if (Test-Path $target) { Remove-Item -Recurse -Force $target }
            Copy-Item -Recurse -Force $_.FullName $target
        }
        Write-Host "[OK] 已将最新 .agents/skills/ 镜像同步至本机全局技能目录 ($dstDir)。" -ForegroundColor Green
    }
}

Push-Location $RepoRoot
try {
    if (-not (Test-Path (Join-Path $RepoRoot ".git"))) {
        Write-Host "[WARN] 当前目录尚未初始化 Git 仓库。请先参照 README.md 完成首次初始化与远程仓库绑定。" -ForegroundColor Yellow
        exit 1
    }

    switch ($Action) {
        "status" {
            Write-Host "=== 中台 Git 同步状态 ($RepoRoot) ===" -ForegroundColor Cyan
            git status -sb
            git remote -v
        }
        "pull" {
            Write-Host "=== 拉取远端最新中台变更 ===" -ForegroundColor Cyan
            git pull --rebase --autostash
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[ERROR] pull 失败，请检查网络/代理或合并冲突。" -ForegroundColor Red
                exit $LASTEXITCODE
            }
            Sync-WorkspaceSkillsToGlobal
            Write-Host "[OK] 已同步至最新版本。" -ForegroundColor Green
        }
        "push" {
            Write-Host "=== 1/3 运行双公司隔离、技能一致性与密钥防泄露校验 ===" -ForegroundColor Cyan
            $guardScript = Join-Path $PSScriptRoot "check_isolation.py"
            if ((Test-Path $guardScript) -and (Get-Command python -ErrorAction SilentlyContinue)) {
                python $guardScript
                if ($LASTEXITCODE -ne 0) {
                    Write-Host "[BLOCKED] 校验未通过，已中止推送。请先修复上述问题。" -ForegroundColor Red
                    exit $LASTEXITCODE
                }
            }

            Write-Host "=== 2/3 检查敏感文件与待提交改动 ===" -ForegroundColor Cyan
            git add -A

            $staged = git diff --cached --name-only
            if (-not $staged) {
                Write-Host "[INFO] 没有需要提交的新改动。" -ForegroundColor Yellow
                exit 0
            }

            $blocked = $staged | Where-Object {
                $_ -match '(^|/)mcp_config\.json$' -or
                $_ -match '(^|/)feishu_lingxi\.json$' -or
                $_ -match '(^|/)\.env(\.|$)' -or
                $_ -match '~\$' -or
                $_ -match '^data/drive/' -or
                $_ -match '^output/' -or
                $_ -match '_cache_.*\.json$' -or
                $_ -match '^data/lingxi_exclusive/feishu_v33_snapshots/'
            }
            if ($blocked) {
                Write-Host "[BLOCKED] 检测到敏感配置、锁文件或云盘大表目录被暂存，已中止推送：" -ForegroundColor Red
                $blocked | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
                git reset
                exit 1
            }

            if ([string]::IsNullOrWhiteSpace($Message)) {
                $ts = Get-Date -Format "yyyy-MM-dd HH:mm"
                $Message = "sync: 中台数据与文档同步 ($ts)"
            }

            Write-Host "=== 3/3 提交并推送至私有仓库 ===" -ForegroundColor Cyan
            git commit -m $Message
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            git push
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[ERROR] push 失败，请检查远端认证/代理或先执行 pull。" -ForegroundColor Red
                exit $LASTEXITCODE
            }
            Write-Host "[OK] 已提交并推送至私有仓库：$Message" -ForegroundColor Green
        }
    }
}
finally {
    Pop-Location
}
