# -*- coding: utf-8 -*-
"""
鼎丰-灵犀双公司隔离 + 双机技能一致性 + 密钥防泄露 自动体检脚本
由 tools/sync_zhongtai.ps1 在每次 push 前自动调用，也可随时手动执行：
    python tools/check_isolation.py
"""
import io
import json
import os
import re
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENT_SKILLS = os.path.join(REPO_ROOT, ".agents", "skills")
BACKUP_SKILLS = os.path.join(REPO_ROOT, "skills-backup")
CORE_SKILLS = [
    "dingfeng-amazon-ops-review",
    "dingfeng-dev-radar",
    "dingfeng-jewelry-selection-v2",
    "six-info-ops-diagnostic",
]
PORTABLE_SCRIPTS = [
    "tools/build_skills.py",
    "tools/build_op01_upload_workbook.py",
    "tools/feishu_bitable.py",
    "tools/ss_mcp_client.py",
    "tools/ss_traffic_trend.py",
    "tools/product_profile_sync.py",
    "tools/run_lingxi_v33_batch1_cards.py",
    "tools/run_lingxi_v33_batch2_search_terms.py",
    "tools/run_lingxi_v33_batch3_ss_mcp.py",
    "tools/run_lingxi_v33_daily_auto.py",
    "tools/merge_lingxi_v33_all_cards.py",
    "tools/verify_lingxi_v33_actions.py",
    "tools/sync_feishu_v33_cards.py",
    "tools/push_feishu_v33_card.py",
    "tools/generate_manager_daily_brief.py",
    "tools/audit_21eu_vs_us_parity.py",
    "tools/build_21eu_parity_workbook.py",
    "tools/pull_lingxi_multiwindow_metrics.py",
    "tools/pull_lingxi_yishu_inventory.py",
    "workbench/server.py",
    "workbench/data_builder.py",
    "workbench/kw_library.py",
    "workbench/wb_actions.py",
    "workbench/start_workbench.bat",
]
# 明确归属单一公司的业务运行脚本前缀/特征（排除通用框架 build_skills / deep_parse / finalize）
EXEMPT_SHARED_TOOLS = {"build_skills.py", "deep_parse_workbooks.py", "finalize_integration.py", "organize_and_integrate_drive.py", "check_isolation.py"}


def main():
    errors = []

    # 1. 双机技能一致性与去硬编码检查
    for sk in CORE_SKILLS:
        ag_p = os.path.join(AGENT_SKILLS, sk, "SKILL.md")
        bk_p = os.path.join(BACKUP_SKILLS, sk, "SKILL.md")
        if not os.path.isfile(ag_p):
            errors.append(f"[SKILL] 缺少工作区技能文件: .agents/skills/{sk}/SKILL.md")
            continue
        ag_txt = io.open(ag_p, encoding="utf-8").read()
        if re.search(r"G:\\|G:/|C:\\Users\\Administrator", ag_txt):
            errors.append(f"[SKILL] 检测到硬编码路径: .agents/skills/{sk}/SKILL.md")
        if os.path.isfile(bk_p):
            bk_txt = io.open(bk_p, encoding="utf-8").read()
            if ag_txt != bk_txt:
                errors.append(f"[SKILL] .agents/skills/{sk} 与 skills-backup/{sk} 不一致，请先运行 python tools/build_skills.py")

    # 2. 两家独立公司（鼎丰 vs 灵犀）脚本与目录硬隔离检查
    tools_dir = os.path.join(REPO_ROOT, "tools")
    for fn in sorted(os.listdir(tools_dir)):
        if not fn.endswith(".py") or fn in EXEMPT_SHARED_TOOLS:
            continue
        p = os.path.join(tools_dir, fn)
        txt = io.open(p, encoding="utf-8", errors="ignore").read()
        low = fn.lower()
        is_lingxi_script = any(k in low for k in ("lingxi", "feishu", "product_profile", "tk_", "gemqueen", "moissanite"))
        is_dingfeng_script = any(k in low for k in ("dingfeng", "op01"))
        if is_lingxi_script:
            if "sellfox-dingfeng" in txt or "dingfeng_exclusive" in txt:
                errors.append(f"[ISOLATION] 灵犀脚本 tools/{fn} 严禁引用鼎丰 MCP 或 data/dingfeng_exclusive/")
        if is_dingfeng_script:
            if "sellfox-lingxi" in txt or "lingxi_exclusive" in txt or "feishu_lingxi.json" in txt:
                errors.append(f"[ISOLATION] 鼎丰脚本 tools/{fn} 严禁引用灵犀 MCP、data/lingxi_exclusive/ 或灵犀飞书配置")

    # 目录文件名交叉污染检查
    df_dir = os.path.join(REPO_ROOT, "data", "dingfeng_exclusive")
    lx_dir = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
    if os.path.isdir(df_dir):
        for dp, _, fns in os.walk(df_dir):
            for fn in fns:
                if "lingxi" in fn.lower() or "灵犀" in fn:
                    errors.append(f"[ISOLATION] 鼎丰目录出现灵犀文件: {os.path.relpath(os.path.join(dp, fn), REPO_ROOT)}")
    if os.path.isdir(lx_dir):
        for dp, _, fns in os.walk(lx_dir):
            for fn in fns:
                if "dingfeng" in fn.lower() or "鼎丰" in fn:
                    errors.append(f"[ISOLATION] 灵犀目录出现鼎丰文件: {os.path.relpath(os.path.join(dp, fn), REPO_ROOT)}")

    # 3. 活跃运行脚本跨机便携性检查
    for rel in PORTABLE_SCRIPTS:
        p = os.path.join(REPO_ROOT, rel)
        if not os.path.isfile(p):
            continue
        txt = io.open(p, encoding="utf-8", errors="ignore").read()
        if re.search(r"G:\\|G:/|C:\\Users\\Administrator", txt):
            errors.append(f"[PORTABLE] 活跃脚本仍含盘符或本机用户硬编码: {rel}")

    # 4. 本机密钥防泄露扫描（扫描 Git 追踪与待提交文本文件）
    secrets = []
    cfg_dir = os.path.join(os.path.expanduser("~"), ".gemini", "config")
    mcp_p = os.path.join(cfg_dir, "mcp_config.json")
    if os.path.isfile(mcp_p):
        try:
            mcp = json.load(io.open(mcp_p, encoding="utf-8-sig"))
            for k, v in mcp.get("mcpServers", {}).items():
                for hk, hv in v.get("headers", {}).items():
                    if isinstance(hv, str) and len(hv) >= 10:
                        secrets.append((f"mcp:{k}:{hk}", hv))
        except Exception:
            pass
    feishu_p = os.path.join(cfg_dir, "feishu_lingxi.json")
    if os.path.isfile(feishu_p):
        try:
            fc = json.load(io.open(feishu_p, encoding="utf-8-sig"))
            for fk in ("app_secret", "webhook_url", "manager_webhook_url"):
                if fc.get(fk) and len(str(fc[fk])) >= 10:
                    secrets.append((f"feishu:{fk}", str(fc[fk])))
        except Exception:
            pass

    if secrets:
        env = os.environ.copy()
        git_bin = r"C:\Program Files\Git\cmd"
        if os.path.isdir(git_bin) and git_bin not in env.get("PATH", ""):
            env["PATH"] = git_bin + ";" + env.get("PATH", "")
        try:
            out = subprocess.check_output(
                ["git", "-C", REPO_ROOT, "ls-files", "--cached", "--others", "--exclude-standard"],
                text=True, encoding="utf-8", errors="ignore", env=env,
            )
            candidates = [line.strip() for line in out.splitlines() if line.strip()]
        except Exception:
            candidates = []
        for rel in candidates:
            full = os.path.join(REPO_ROOT, rel)
            if not os.path.isfile(full) or os.path.getsize(full) > 5 * 1024 * 1024:
                continue
            txt = io.open(full, encoding="utf-8", errors="ignore").read()
            for label, val in secrets:
                if val in txt:
                    errors.append(f"[SECRET] 检测到本机敏感凭证({label})出现在仓库文件: {rel}")

    if errors:
        print("=== [FAIL] 隔离与双机安全校验未通过 ===")
        for e in errors:
            print("  -", e)
        sys.exit(1)

    print("=== [PASS] 双机技能一致 / 鼎丰-灵犀双公司零交叉 / 活跃脚本全便携 / 零密钥泄露 ===")


if __name__ == "__main__":
    main()
