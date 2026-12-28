<#
.SYNOPSIS
    鼎丰 AI 中台 · 方案 A 一键双机同步脚本（Windows PowerShell 5.1 兼容）
.USAGE
    .\tools\sync_zhongtai.ps1 status
    .\tools\sync_zhongtai.ps1 pull
    .\tools\sync_zhongtai.ps1 push "2026-12-11 周复盘与选品更新"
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
                Write-Host "[ERROR] pull 失败，请检查网络或合并冲突。" -ForegroundColor Red
                exit $LASTEXITCODE
            }
            Write-Host "[OK] 已同步至最新版本。" -ForegroundColor Green
        }
        "push" {
            Write-Host "=== 检查敏感文件与待提交改动 ===" -ForegroundColor Cyan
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

            git commit -m $Message
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

            git push
            if ($LASTEXITCODE -ne 0) {
                Write-Host "[ERROR] push 失败，请检查远端认证或先执行 pull。" -ForegroundColor Red
                exit $LASTEXITCODE
            }
            Write-Host "[OK] 已提交并推送至私有仓库：$Message" -ForegroundColor Green
        }
    }
}
finally {
    Pop-Location
}
