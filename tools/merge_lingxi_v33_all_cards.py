# -*- coding: utf-8 -*-
"""
Merge Batch 1 + Batch 2 + Batch 3 into the Unified Lingxi v3.3 Action-Card Library.
Applies:
  - Per-Parent ASIN daily push cap: Max 3 cards (preferring distinct categories when possible)
  - Per-Operator daily push cap: Max 20 cards (17 P0/P1 urgent/repair + 3 reserved P2 growth/opportunity slots,
    with unused P2 slots auto-refilled by P0/P1 and vice versa)
  - Remaining cards preserved cleanly in `backlog_pool` (待办池)
"""
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import date

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from verify_lingxi_v33_actions import OWNER_OVERRIDES, make_silence_key

def _pick_latest(latest_p, fallback_p):
    return latest_p if os.path.exists(latest_p) else fallback_p

ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
B1_PATH = _pick_latest(os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_latest.json"), os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_20261215.json"))
B2_PATH = _pick_latest(os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch2_search_cards_latest.json"), os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch2_search_cards_20261215.json"))
B3_PATH = _pick_latest(os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch3_ss_cards_latest.json"), os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch3_ss_cards_20261215.json"))
REVIEW_BOUNCE_PATH = os.path.join(LINGXI_DATA_DIR, "lingxi_v37_review_cards_latest.json")
SILENCE_PATH = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_silence_registry_latest.json")
VERIFY_PATH = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_verification_report_latest.json")
OUT_PATH = os.path.join(LINGXI_DATA_DIR, f"lingxi_v33_full_cards_{ANCHOR_DATE.replace('-', '')}.json")
OUT_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_full_cards_latest.json")

MAX_PER_ASIN = 3
MAX_PER_OWNER = 20
MAX_PER_FAMILY_PER_OWNER = 4   # Prevent any single category (e.g. rank drops) from flooding an operator's 20-card queue!
RESERVED_GROWTH_FAMILIES = ("🔎 机会词加投", "🏷️ 价格/促销", "🚀 达标扩量")
RESERVED_NEG_FAMILY = "✂️ 广告否词"


def card_family(ct):
    if ct.startswith("广告否词"):
        return "✂️ 广告否词"
    if ct.startswith("机会词加投"):
        return "🔎 机会词加投"
    if ct.startswith("核心词自然位"):
        return "📉 自然位预警"
    if ct.startswith("价格策略"):
        return "🏷️ 价格/促销"
    if ct.startswith("库存预警"):
        return "📦 库存预警"
    if ct.startswith("评论变动"):
        return "⭐ 评论变动"
    if ct.startswith("配送费变动"):
        return "📏 配送费重测"
    if ct.startswith("复盘整改"):
        return "🔁 T+7恶化复盘"
    if ct.startswith("档案维护"):
        return "❓ 归属待认领"
    if ct.startswith("Listing异常"):
        return "🚨 Listing异常"
    if "扩量" in ct:
        return "🚀 达标扩量"
    if "VOC" in ct or "退货" in ct:
        return "🔄 退货VOC"
    return "🎯 广告/利润控效"


def main():
    b1 = json.load(open(B1_PATH, encoding="utf-8"))
    b2 = json.load(open(B2_PATH, encoding="utf-8"))
    b3 = json.load(open(B3_PATH, encoding="utf-8"))

    review_cards = []
    if os.path.exists(REVIEW_BOUNCE_PATH):
        try:
            review_cards = (json.load(open(REVIEW_BOUNCE_PATH, encoding="utf-8")).get("cards") or [])
        except Exception:
            review_cards = []

    raw_candidates = (b1.get("push_queue") or []) + (b1.get("backlog_pool") or []) + (b2.get("cards") or []) + (b3.get("cards") or []) + review_cards

    # Pre-merge tiered silence filter + v3.7 Same-Day Completed Quota Deduction (NEVER re-push another 20 cards mid-day!)
    silenced_keys = {}
    completed_today_by_owner = {}
    if os.path.exists(SILENCE_PATH):
        try:
            sreg = json.load(open(SILENCE_PATH, encoding="utf-8"))
            for sk, info in (sreg.get("silenced_keys") or {}).items():
                if ANCHOR_DATE < str(info.get("silence_until") or ""):
                    silenced_keys[sk] = info
            if str(sreg.get("anchor_date") or "") == ANCHOR_DATE:
                completed_today_by_owner = sreg.get("completed_today_by_owner") or {}
        except Exception as e:
            print(f"WARN: Could not read silence registry: {e}")

    # Build US <28d DoS & v3.4 quality/CVR/margin map from Batch-1 snapshots
    snap_by_key = {
        (s["shop_label"], s["parent_asin"]): s
        for s in (b1.get("asin_gate_snapshots") or [])
    }
    us_low_dos_parents = {
        k for k, s in snap_by_key.items()
        if str(k[0]).endswith("-US") and float(s.get("dos") or 999) < 28.0
    }

    raw_all = []
    silenced_cards = []
    fee_guard_dropped = 0
    v34_gate_dropped = 0
    for c in raw_candidates:
        # Enforce corrected ASIN owner mapping & EU precedence across all 3 batches
        if c.get("parent_asin") in OWNER_OVERRIDES:
            c["owner"] = OWNER_OVERRIDES[c["parent_asin"]]
        elif "21-EU" in str(c.get("shop_label") or ""):
            c["owner"] = "肖雨(21EU)"
        # Drop stale owner-claim card if owner is already assigned/overridden
        if c.get("card_type") == "档案维护·新品归属待认领" and c.get("owner") != "待认领(归属待确认)":
            continue
        # Exclude US <28d low-inventory-level fee false positives on actual-fee jump cards
        if (
            c.get("card_type") == "配送费变动·申请重测"
            and (c["shop_label"], c["parent_asin"]) in us_low_dos_parents
            and "近7d实扣单件配送费" in str(c.get("trigger_evidence") or "")
            and "目录标准费" not in str(c.get("trigger_evidence") or "")
        ):
            fee_guard_dropped += 1
            continue
        # v3.4 Opportunity Keyword Quality/CVR/Margin Pre-Gate safety net
        if c.get("card_type") == "机会词加投·高转化词收割":
            s = snap_by_key.get((c["shop_label"], c["parent_asin"])) or {}
            rat_v = s.get("rating_curr")
            cvr_v = s.get("order_cvr_7d")
            pr_v = s.get("profit_rate_7d")
            if (rat_v is not None and 0 < rat_v < 4.2) or (cvr_v is not None and 0 < cvr_v < 0.05) or (pr_v is not None and pr_v < 0.10):
                v34_gate_dropped += 1
                continue
        c["card_family"] = card_family(c["card_type"])
        c.pop("queue", None)
        c.pop("quota_reason", None)
        c.pop("card_id", None)
        sk = make_silence_key(c["shop_label"], c["parent_asin"], c["card_type"], c.get("target_object", ""))
        if sk in silenced_keys:
            c["silenced_until"] = silenced_keys[sk].get("silence_until", "")
            silenced_cards.append(c)
        else:
            raw_all.append(c)

    if fee_guard_dropped or v34_gate_dropped:
        print(f"v3.4 PRE-GATES: dropped {fee_guard_dropped} low-inv fee + {v34_gate_dropped} low-quality/CVR opp-kw cards.")

    if silenced_cards:
        print(f"PRE-MERGE 3-DAY SILENCE: excluded {len(silenced_cards)} silenced cards before Top-20 selection ({dict(Counter(c['owner'] for c in silenced_cards))}).")

    # Sort globally: P0 > P1 > P2, then estimated weekly impact USD desc
    raw_all.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"], c["shop_label"], c["parent_asin"]))

    # Three-pass balanced quota selection per owner (Max 3/ASIN, Max 20/Owner, Max 4/Family/Owner):
    #   Pass 1: Guarantee top 2 highest-waste `✂️ 广告否词` + top 2 highest-order `🔎 机会词加投` + top 2 `🏷️ 价格/促销` (or `🚀 达标扩量`)
    #           per owner when available so operators get a balanced daily action mix (defense + PPC + pricing/growth).
    #   Pass 2: Fill remaining slots up to MAX_PER_OWNER (20) by strict P0 -> P1 -> P2 & impact desc,
    #           respecting MAX_PER_ASIN (3) and MAX_PER_FAMILY_PER_OWNER (4).
    #   Pass 3: If an owner still has < 20 slots filled (rare), relax family cap to fill up to 20.
    asin_cnt = defaultdict(int)
    owner_cnt = defaultdict(int)
    fam_cnt = defaultdict(int)  # (owner, card_family) -> count
    selected_ids = set()

    # v3.7 Same-Day Idempotent Quota Cap: subtract cards ALREADY completed today by each operator so a mid-day
    # sync NEVER refills another 20 cards on top of work the operator already finished today!
    owner_remaining_cap = {}
    for ow_c in ("林倩芬", "孙子琴", "肖雨(21EU)", "黄柳怡"):
        done_td = int(completed_today_by_owner.get(ow_c) or 0)
        owner_remaining_cap[ow_c] = max(0, MAX_PER_OWNER - done_td)
    if any(completed_today_by_owner.values()):
        print(f"SAME-DAY QUOTA DEDUCTION ({ANCHOR_DATE}): completed_today={completed_today_by_owner} -> remaining_push_cap={owner_remaining_cap}")

    def try_pick(idx, c, enforce_fam_cap=True):
        if idx in selected_ids:
            return False
        ak = (c["shop_label"], c["parent_asin"])
        ow = c["owner"]
        fk = (ow, c["card_family"])
        ow_cap = owner_remaining_cap.get(ow, MAX_PER_OWNER)
        if asin_cnt[ak] >= MAX_PER_ASIN or owner_cnt[ow] >= ow_cap:
            return False
        if enforce_fam_cap and fam_cnt[fk] >= MAX_PER_FAMILY_PER_OWNER:
            return False
        selected_ids.add(idx)
        asin_cnt[ak] += 1
        owner_cnt[ow] += 1
        fam_cnt[fk] += 1
        return True

    # Pass 0: Always surface `待认领(归属待确认)` owner-claim cards in push_queue so manager/ops see them immediately!
    for idx, c in enumerate(raw_all):
        if c.get("owner") == "待认领(归属待确认)" and c.get("card_type") == "档案维护·新品归属待认领":
            selected_ids.add(idx)

    # Pass 0b: Closed-Loop T+7 Deterioration Bounce-Back (max 2 review cards per operator per day inside their own queue!)
    owners = sorted({c["owner"] for c in raw_all if c["owner"] != "待认领(归属待确认)"})
    for ow in owners:
        rev_cands = [(i, c) for i, c in enumerate(raw_all) if c["owner"] == ow and c["card_family"] == "🔁 T+7恶化复盘"]
        rev_cands.sort(key=lambda x: -x[1]["est_impact_usd"])
        got_r = 0
        for i, c in rev_cands:
            if got_r >= 2:
                break
            if try_pick(i, c, enforce_fam_cap=True):
                got_r += 1

    # Pass 1: Reserved operational balance slots per owner
    for ow in owners:
        for fam, quota_f in ((RESERVED_NEG_FAMILY, 2), ("🔎 机会词加投", 2), ("🏷️ 价格/促销", 2), ("🚀 达标扩量", 1)):
            cands = [(i, c) for i, c in enumerate(raw_all) if c["owner"] == ow and c["card_family"] == fam]
            cands.sort(key=lambda x: (x[1]["prio_rank"], -x[1]["est_impact_usd"]))
            got = 0
            for i, c in cands:
                if got >= quota_f:
                    break
                if try_pick(i, c, enforce_fam_cap=True):
                    got += 1

    # Pass 2: Strict P0 -> P1 -> P2 with family cap (<=4/family/owner)
    for idx, c in enumerate(raw_all):
        try_pick(idx, c, enforce_fam_cap=True)

    # Pass 3: Backfill any unused owner slots if < 20
    for idx, c in enumerate(raw_all):
        try_pick(idx, c, enforce_fam_cap=False)

    push_queue, backlog_pool = [], []
    for idx, c in enumerate(raw_all):
        if idx in selected_ids:
            c["queue"] = "主推送队列"
            c["quota_reason"] = ""
            push_queue.append(c)
        else:
            c["queue"] = "待办池"
            ak = (c["shop_label"], c["parent_asin"])
            c["quota_reason"] = (
                f"该ASIN当日已达{MAX_PER_ASIN}张上限"
                if asin_cnt[ak] >= MAX_PER_ASIN else
                f"{c['owner']}当日已达{MAX_PER_OWNER}张上限"
            )
            backlog_pool.append(c)

    push_queue.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    backlog_pool.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    for i, c in enumerate(push_queue + backlog_pool, 1):
        c["card_id"] = f"V33-{i:03d}"

    uncertain_owner_asins = [
        {
            "shop_label": s["shop_label"],
            "parent_asin": s["parent_asin"],
            "short_name": s["short_name"],
            "units_7d": s.get("units_7d", 0),
            "ad_cost_7d": s.get("ad_cost_7d", 0.0),
            "avail": s.get("avail", 0),
        }
        for s in (b1.get("asin_gate_snapshots") or [])
        if s.get("owner_uncertain")
    ]
    meta = {
        "version": "v3.7-Full (ManagerBrief + T7BounceBack + SameDayQuotaDeduct + DynamicAutoEnroll)",
        "anchor_date": b1["meta"]["anchor_date"],
        "healthy_net_margin": b1["meta"]["healthy_net_margin"],
        "completed_today_by_owner": completed_today_by_owner,
        "remaining_push_cap_by_owner": owner_remaining_cap,
        "review_bounce_cards_count": len(review_cards),
        "uncertain_owner_count": len(uncertain_owner_asins),
        "uncertain_owner_asins": uncertain_owner_asins,
        "quota_rule": f"Max {MAX_PER_ASIN}/ASIN, Max {MAX_PER_OWNER}/Owner, Max {MAX_PER_FAMILY_PER_OWNER}/Family/Owner (reserved: 2 否词 + 2 机会词 + 2 价格促销 + 1 扩量)",
        "batch_counts": {
            "Batch1": len((b1.get("push_queue") or []) + (b1.get("backlog_pool") or [])),
            "Batch2": len(b2.get("cards") or []),
            "Batch3": len(b3.get("cards") or []),
        },
        "total_cards": len(raw_all),
        "silenced_3d_count": len(silenced_cards),
        "silenced_by_owner": dict(Counter(c["owner"] for c in silenced_cards)),
        "push_queue_count": len(push_queue),
        "backlog_pool_count": len(backlog_pool),
        "push_by_owner": dict(Counter(c["owner"] for c in push_queue)),
        "backlog_by_owner": dict(Counter(c["owner"] for c in backlog_pool)),
        "push_by_priority": dict(Counter(c["priority"] for c in push_queue)),
        "all_by_family": dict(Counter(c["card_family"] for c in raw_all).most_common()),
        "push_by_family": dict(Counter(c["card_family"] for c in push_queue).most_common()),
        "all_by_type": dict(Counter(c["card_type"] for c in raw_all).most_common()),
        "push_by_type": dict(Counter(c["card_type"] for c in push_queue).most_common()),
        "ss_mcp_quota_end": b3["meta"].get("ss_mcp_quota_end"),
        "ss_mcp_charged": b3["meta"].get("ss_mcp_charged"),
        "verification_summary": json.load(open(VERIFY_PATH, encoding="utf-8")) if os.path.exists(VERIFY_PATH) else {},
    }

    out = {"meta": meta, "push_queue": push_queue, "backlog_pool": backlog_pool}
    json.dump(out, open(OUT_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(out, open(OUT_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("=== MERGED v3.3 FULL CARD LIBRARY ===")
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
