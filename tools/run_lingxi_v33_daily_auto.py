# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.3 Daily Automated End-to-End Orchestrator
Scheduled daily at 08:30 Asia/Shanghai starting 2026-12-17.

Pipeline:
  0. Start-Date Guard: Skips cleanly if today < 2026-12-17 (unless --force is passed).
  1. Batch 1 (`run_lingxi_v33_batch1_cards.py`): Live Sellfox 8-shop metrics, inventory ext,
     promos/BD, reviews, same-caliber FBA fee jump, BuyBox/Inactive Listing anomalies.
  2. Batch 2 (`run_lingxi_v33_batch2_search_terms.py`): Fresh 14d SP Customer Search Term export ->
     Exact Negation + Word-Root CVR Phrase Negation (with anti-misfire core-root lock) + Opportunity Harvesting.
  3. Batch 3 (`run_lingxi_v33_batch3_ss_mcp.py`): SellerSprite `ss_mcp` Core Keyword Rank Drop +
     Competitor-Anchored Pricing (0.80x/0.60x); auto-refreshes ss_mcp on Mondays (or >=7d old), 0 units Tue-Sun!
  4. Verify & Distill (`verify_lingxi_v33_actions.py`): Builds immutable 3-day silence registry (keyed on
     operator's TRUE feedback date + shop/parent_asin/card_type), runs T+3/T+7 effectiveness verification,
     and syncs verified winning actions to `🏆 灵犀有效改善动作沉淀库`.
  5. Merge (`merge_lingxi_v33_all_cards.py`): Filters 3-day silenced cards BEFORE applying Balanced Quota
     (Max 3/ASIN, Max 20/Owner, Max 4/Family/Owner) so every operator gets a fresh full Top-20.
  6. Feishu Bitable Sync (`sync_feishu_v33_cards.py --apply --daily-mode`):
     Preserves ALL operator-actioned & feedback rows, applies clean compact views & structured formatting.
  7. Feishu Group Card (`push_feishu_v33_card.py`): Delivers daily interactive morning card to Lingxi group.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import date, datetime

START_DATE = date(2026, 12, 17)
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LOG_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive", "daily_logs")


def run_step(label, cmd, env, logf):
    t0 = time.time()
    msg = f"\n[{datetime.now().strftime('%H:%M:%S')}] >>> STEP: {label} | {' '.join(cmd)}\n"
    print(msg, end="", flush=True)
    logf.write(msg)
    logf.flush()
    step_env = dict(env)
    step_env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(cmd, env=step_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lines = []
    for raw_line in iter(proc.stdout.readline, b""):
        line = raw_line.decode("utf-8", errors="replace")
        logf.write(line)
        logf.flush()
        lines.append(line.rstrip("\r\n"))
    proc.stdout.close()
    rc = proc.wait()
    tail = "\n".join(lines[-8:])
    if tail:
        print(tail, flush=True)
    dt = round(time.time() - t0, 1)
    if rc != 0:
        raise RuntimeError(f"Step '{label}' failed with exit code {rc} after {dt}s")
    print(f"<<< OK: {label} ({dt}s)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Skip live Feishu writes & group webhook push (validation mode).")
    ap.add_argument("--force", action="store_true", help="Bypass START_DATE (2026-12-17) guard.")
    ap.add_argument("--skip-pull", action="store_true", help="Skip live Sellfox/ss_mcp pulls and only dry-run merge+feishu (fast smoke test).")
    ap.add_argument("--anchor-date", default="", help="Override YYYY-MM-DD anchor date (default: today).")
    args = ap.parse_args()

    today = date.fromisoformat(args.anchor_date) if args.anchor_date else date.today()
    print(f"=== LINGXI v3.3 DAILY AUTO RUNNER | date={today.isoformat()} | start_date={START_DATE.isoformat()} | dry_run={args.dry_run} ===", flush=True)

    if today < START_DATE and not args.force:
        print(f"SKIP: Current date {today.isoformat()} is before scheduled start date {START_DATE.isoformat()}. Exiting cleanly (0).", flush=True)
        return

    os.makedirs(LOG_DIR, exist_ok=True)
    log_path = os.path.join(LOG_DIR, f"v33_daily_{today.strftime('%Y%m%d')}.log")
    env = dict(os.environ)
    env["LINGXI_ANCHOR_DATE"] = today.isoformat()
    py = sys.executable

    t_all = time.time()
    with open(log_path, "a", encoding="utf-8") as logf:
        logf.write(f"\n================ RUN START {datetime.now().isoformat()} (dry_run={args.dry_run}) ================\n")
        if not args.skip_pull:
            run_step("Batch 1 (Sellfox Live Metrics/Placements/FC-Transfer Inv/Promos/Reviews/Fees/Listing)", [py, os.path.join(TOOLS_DIR, "run_lingxi_v33_batch1_cards.py")], env, logf)
            yishu_script = os.path.join(TOOLS_DIR, "pull_lingxi_yishu_inventory.py")
            if os.path.exists(yishu_script):
                try:
                    run_step("Yishu-Zhongtai Supply-Chain BOM & Buyer-PO Pull (4 Lingxi Warehouses)", [py, yishu_script], env, logf)
                except Exception as _ye:
                    print(f"WARN: Yishu supply-chain pull failed (non-fatal, using cached snapshot): {_ye}", flush=True)
            prof_cmd = [py, os.path.join(TOOLS_DIR, "product_profile_sync.py"), "--anchor-date", today.isoformat()]
            if not args.dry_run:
                prof_cmd += ["--apply"]
            run_step("Product Profile Sync (Auto Variants/Specs + Bi-Directional Feishu Ontology)", prof_cmd, env, logf)
            run_step("Batch 2 (Sellfox 14d+30d Search Terms: Targeted Live Dedup + Phrase-Root + Opportunity)", [py, os.path.join(TOOLS_DIR, "run_lingxi_v33_batch2_search_terms.py")], env, logf)
            run_step("Batch 3 (SellerSprite ss_mcp Weekly-Cached Rank + Size-Parity Competitor Pricing)", [py, os.path.join(TOOLS_DIR, "run_lingxi_v33_batch3_ss_mcp.py")], env, logf)

        verify_cmd = [py, os.path.join(TOOLS_DIR, "verify_lingxi_v33_actions.py"), "--anchor-date", today.isoformat()]
        if not args.dry_run:
            verify_cmd += ["--apply"]
        run_step("Verify T+3/T+7 & Build 3-Day Silence Registry", verify_cmd, env, logf)

        run_step("Merge All 3 Batches (Balanced Quota 3/ASIN, 20/Owner, 4/Family)", [py, os.path.join(TOOLS_DIR, "merge_lingxi_v33_all_cards.py")], env, logf)

        sync_cmd = [py, os.path.join(TOOLS_DIR, "sync_feishu_v33_cards.py")]
        if not args.dry_run:
            sync_cmd += ["--apply", "--daily-mode"]
        run_step("Feishu Bitable Feedback-Preserving Sync", sync_cmd, env, logf)

        push_cmd = [py, os.path.join(TOOLS_DIR, "push_feishu_v33_card.py")]
        if args.dry_run:
            push_cmd += ["--dry-run"]
        run_step("Feishu Group Interactive Card Push", push_cmd, env, logf)

        brief_cmd = [py, os.path.join(TOOLS_DIR, "generate_manager_daily_brief.py"), "--anchor-date", today.isoformat()]
        if not args.dry_run:
            brief_cmd += ["--send"]
        run_step("Manager Daily Decision Brief (Executive Digest)", brief_cmd, env, logf)

        wb_builder = os.path.join(REPO_ROOT, "workbench", "data_builder.py")
        if os.path.exists(wb_builder):
            run_step("Workbench v4.0 Listing-360 Snapshot Rebuild", [py, wb_builder], env, logf)
            # Best-effort hot-reload of running local workbench server (never fails the pipeline if stopped)
            try:
                import urllib.request
                req = urllib.request.Request("http://127.0.0.1:8765/api/rebuild", data=b"{}", method="POST")
                with urllib.request.urlopen(req, timeout=8) as _r:
                    print("<<< OK: Hot-reloaded running Workbench server on :8765", flush=True)
            except Exception:
                pass

        logf.write(f"================ RUN COMPLETE in {round(time.time()-t_all, 1)}s ================\n")

    print(f"\n=== ALL STEPS SUCCEEDED in {round(time.time()-t_all, 1)}s | Log: {log_path} ===", flush=True)


if __name__ == "__main__":
    main()
