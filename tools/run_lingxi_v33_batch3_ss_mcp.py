# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.3 Batch-3 Action-Card Engine (Powered by new SellerSprite `ss_mcp`):
  1) 核心词自然位下降预警 (`keyword_asin_list` LAST_30_DAYS vs archived MONTH `202611`)
  2) 价格策略·竞品锚定调价 (`asin_detail` + `asin_related_list` normalized per-unit price vs 0.80x / 0.60x benchmark rule;
     NEVER hikes price solely due to >=15% profit margin; strictly respects >=10% post-discount net margin floor!)

Strictly Read-Only, strictly isolated to Lingxi 8 whitelisted shops, caches all ss_mcp responses to disk
so re-runs/calibrations consume 0 extra SellerSprite units.
"""

import csv
import json
import os
import re
import statistics
import sys
import time
from collections import defaultdict

import argparse
from datetime import date
sys.path.insert(0, r"G:\dingfeng-ai-zhongtai\tools")
from ss_mcp_client import SellerSpriteMCPClient
from ss_traffic_trend import ensure_trend_cache, get_product_trend

# ============================================================
# CONFIG (Dynamic dates + Weekly Monday auto-refresh for ss_mcp quota preservation!)
# ============================================================
ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
ANCHOR_DT = date.fromisoformat(ANCHOR_DATE)
BATCH1_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch1_cards_latest.json"
if not os.path.exists(BATCH1_JSON):
    BATCH1_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch1_cards_20261215.json"
V31_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
BENCHMARK_CSV = r"G:\dingfeng-ai-zhongtai\data\benchmarks\退货率与经营约束基准表_v1.0\01_二级品类经营约束基准总表.csv"
CACHE_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_ss_mcp_cache_20261215.json"
OUTPUT_JSON = rf"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch3_ss_cards_{ANCHOR_DT.strftime('%Y%m%d')}.json"
OUTPUT_JSON_LATEST = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch3_ss_cards_latest.json"

SHOP_TO_MP = {
    "48-US": "US", "28-US": "US", "29-US": "US",
    "21-EU-DE": "DE", "21-EU-UK": "UK", "21-EU-FR": "FR", "21-EU-ES": "ES", "21-EU-IT": "IT",
}
SHOP_CUR = {
    "48-US": ("USD", "$", 1.0), "28-US": ("USD", "$", 1.0), "29-US": ("USD", "$", 1.0),
    "21-EU-DE": ("EUR", "€", 1.08), "21-EU-UK": ("GBP", "£", 1.27),
    "21-EU-FR": ("EUR", "€", 1.08), "21-EU-ES": ("EUR", "€", 1.08), "21-EU-IT": ("EUR", "€", 1.08),
}
OWN_BRANDS = {"gemqueen", "musecloud", "bootmoon", "lingxi", "for"}
HEALTHY_NET_MARGIN = 0.10

# v3.4 Rank-Drop Noise Filters: exclude competitor brand terms & overly broad non-core generic terms
COMPETITOR_BRAND_TOKENS = {
    "lolias", "pavoi", "limerencia", "fine4u", "tigrade", "sllaiss", "mejuri", "pandora",
    "swarovski", "tiffany", "cartier", "bsmcxb", "kendra", "ana luisa", "hey harper",
    "jeulia", "charles colvard", "impala", "scholl", "scholls", "versa gripps", "cobra grips",
    "oura", "ringconn", "ultrahuman", "milacolato", "cassieca", "yadoca", "fibo steel",
}
BROAD_GENERIC_HEAD_KWS = {
    "earrings", "earings", "earrings for women", "womens earrings", "women's earrings",
    "stud earrings for women", "stud earrings", "gold earrings", "silver earrings",
    "sterling silver earrings", "jewelry", "jewelry for women",
    "necklace for women", "necklaces for women", "rings for women", "womens rings",
}


def is_irrelevant_rank_kw(kw, product_text):
    k = (kw or "").strip().lower()
    if not k:
        return True
    # 1. Exclude competitor brand keywords
    for br in COMPETITOR_BRAND_TOKENS:
        if re.search(rf"\b{re.escape(br)}\b", k):
            return True
    # 2. Exclude overly broad generic head terms on specialized jewelry/tools
    if k in BROAD_GENERIC_HEAD_KWS:
        return True
    # 3. Exclude non-tool generic piercing/jewelry terms for standalone ball-grabber/applicator tools
    pt = (product_text or "").lower()
    if any(w in pt for w in ("抓球", "grabber", "穿刺辅助")) and any(w in k for w in ("piercing kit", "nose ring", "earring")):
        return True
    return False


def fnum(v, d=0.0):
    if v is None or v == "" or v == "--":
        return d
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def load_cvr_benchmarks():
    out = []
    with open(BENCHMARK_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    for r in rows[6:]:
        if r and r[0].strip() and len(r) >= 10 and not r[0].startswith(("总计", "说明", "注")):
            out.append((r[0].strip(), fnum(r[9], 0.08)))
    return out


def map_cvr_p50(text, benches):
    t = (text or "").lower()
    rules = [
        (["平背", "平扣", "软骨", "flat back", "flatback", "labret", "tragus", "helix"], "平背/软骨穿刺耳钉"),
        (["耳圈", "耳扣", "hoop", "huggie"], "耳圈/小耳扣"),
        (["戒指套", "叠戴", "enhancer", "oura", "protector"], "戒指套/叠戴戒"),
        (["鼻钉", "鼻环", "nose", "septum"], "鼻钉/鼻环"),
        (["抓球", "穿刺辅助", "piercing tool", "taper", "ball grabber", "穿刺钳"], "穿刺工具"),
        (["脐环", "belly", "navel"], "脐环"),
        (["耳钉", "stud", "earring"], "耳钉"),
        (["项链", "necklace", "choker", "pendant", "十字架", "链", "chain"], "项链"),
        (["戒指", "ring", "band"], "戒指"),
        (["手链", "bracelet", "bangle", "anklet"], "手链"),
        (["耳夹", "cuff", "clip"], "耳夹"),
    ]
    for kws, tgt in rules:
        if any(k in t for k in kws):
            for nm, cv in benches:
                if tgt in nm:
                    return cv if cv > 0.01 else 0.08
    return 0.08


def extract_pack_count(title):
    """Extract normalized pack/pair/piece count from title across EN/DE/FR/ES/IT."""
    t = (title or "").lower()
    m = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pairs?|paare?|paires?|pares?|paia|对)\b", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 40:
            return n, "pair"
    m = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pcs|pieces?|pack|count|ct\s*set|stück|stueck|pièces?|piezas?|pezzi)\b", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 40:
            return n, "pc"
    m = re.search(r"(?:set\s+of|lot\s+de|pack\s+of)\s+(\d{1,2})\b", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 40:
            return n, "pc"
    return 1, "unit"


def parse_coupon_discount(price, coupon_str):
    """Return effective net price after coupon."""
    if not price or price <= 0 or not coupon_str:
        return price
    s = str(coupon_str).strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", s)
    if m:
        pct = float(m.group(1)) / 100.0
        if 0 < pct < 0.7:
            return round(price * (1.0 - pct), 2)
    m2 = re.search(r"[\$€£]?\s*(\d+(?:\.\d+)?)", s)
    if m2:
        amt = float(m2.group(1))
        if 0 < amt < price * 0.7:
            return round(price - amt, 2)
    return price


def detect_form_and_material(title):
    """Strict form + material taxonomy so bookends are never compared to bookmarks, nor moissanite to cheap CZ."""
    t = (title or "").lower()
    # Form (order matters: specific before generic!)
    if any(k in t for k in ["bookend", "book end", "buchstütz", "serre-livres"]):
        form = "bookend"
    elif any(k in t for k in ["insole", "shoe insert", "orthotic", "einlegesohle"]):
        form = "insole"
    elif any(k in t for k in ["loofah", "luffa", "back scrubber", "bath brush"]):
        form = "loofah"
    elif any(k in t for k in ["lifting grip", "weightlifting", "gym grip", "deadlift", "pull up grip", "workout grip"]):
        form = "gym_grip"
    elif any(k in t for k in ["baoding", "chinese health ball", "meditation ball", "stress ball"]):
        form = "baoding_ball"
    elif any(k in t for k in ["sand ceremony", "shadow box", "unity sand", "wedding frame"]):
        form = "sand_frame"
    elif any(k in t for k in ["ball grabber", "piercing taper", "piercing tool", "insertion pin", "piercing clamp", "forceps", "plier"]):
        form = "piercing_tool"
    elif any(k in t for k in ["belly", "navel", "bauchnabel"]):
        form = "belly_ring"
    elif any(k in t for k in ["nose", "septum", "nasen"]):
        form = "nose_ring"
    elif any(k in t for k in ["flat back", "flatback", "labret", "tragus", "helix", "conch", "cartilage"]):
        form = "flatback_earring"
    elif any(k in t for k in ["hoop", "huggie", "creole", "ohrring"]):
        form = "hoop_earring"
    elif any(k in t for k in ["earring", "stud", "ohrstecker", "boucles d'oreilles", "pendientes", "orecchini"]):
        form = "stud_earring"
    elif any(k in t for k in ["necklace", "pendant", "chain", "cross", "halskette", "collier", "collar", "collana"]):
        form = "necklace"
    elif any(k in t for k in ["ring", "band", "bague", "anillo", "anello"]):
        form = "ring"
    elif any(k in t for k in ["bracelet", "bangle", "anklet", "armband"]):
        form = "bracelet"
    else:
        form = "other"

    # Material tier
    if "moissanite" in t or "moissanit" in t:
        mat = "moissanite"
    elif any(k in t for k in ["g23", "f136", "implant grade titanium", "titanium", "titan"]):
        mat = "titanium"
    elif any(k in t for k in ["925", "sterling silver", "silber 925", "argent 925"]):
        mat = "silver925"
    else:
        mat = "general"
    return form, mat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-ss", action="store_true", help="Force refresh SellerSprite ss_mcp cache regardless of weekday")
    args = ap.parse_args()
    t0 = time.time()
    print(f"=== LINGXI v3.3 BATCH-3 ENGINE ({ANCHOR_DATE} | COMPETITOR PRICING + CORE KEYWORD RANK DROP) ===", flush=True)

    b1 = json.load(open(BATCH1_JSON, encoding="utf-8"))
    v31 = json.load(open(V31_JSON, encoding="utf-8"))
    cvr_benches = load_cvr_benchmarks()

    # Build enriched active ASIN list (non-clearance, active sales)
    v31_by_key = {(a["shop_label"], a["parent_asin"]): a for a in v31.get("asins") or []}
    targets = []
    for snap in b1.get("asin_gate_snapshots") or []:
        sh = snap["shop_label"]
        pa = snap["parent_asin"]
        if snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        v31_a = v31_by_key.get((sh, pa), {})
        hero = snap.get("hero_asin") or v31_a.get("dynamic_hero_1") or v31_a.get("legacy_hero_child") or pa
        u7 = int(snap.get("units_7d") if snap.get("units_7d") is not None else v31_a.get("units_7d", 0))
        sales7 = float(snap.get("sales_7d") if snap.get("sales_7d") is not None else v31_a.get("sales_net_7d", 0))
        # Focus quota on active selling ASINs (units_7d >= 5 or sales >= 50)
        if u7 < 5 and sales7 < 50:
            continue
        cvr_val = float(snap.get("order_cvr_7d") if snap.get("order_cvr_7d") is not None else v31_a.get("order_cvr_7d", 0))
        nat_val = float(snap.get("nat_share_7d") if snap.get("nat_share_7d") is not None else v31_a.get("nat_share_7d", 0))
        rat_val = float(snap.get("rating_curr") if (snap.get("rating_curr") or 0) > 0 else v31_a.get("rating", 4.5))
        targets.append({
            "shop_label": sh, "marketplace": SHOP_TO_MP[sh],
            "parent_asin": pa, "hero_asin": hero,
            "short_name": snap["short_name"], "owner": snap["owner"],
            "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
            "profit_7d": snap["profit_7d"], "profit_rate_7d": snap["profit_rate_7d"],
            "dos": snap["dos"], "dos_tot": snap["dos_tot"],
            "units_7d": u7, "sales_7d": sales7,
            "order_cvr_7d": cvr_val,
            "nat_share_7d": nat_val,
            "rating": rat_val,
            "live_title": snap.get("live_title") or v31_a.get("live_title") or snap["short_name"],
        })
    print(f"Active non-clearance target ASINs for SellerSprite ss_mcp: {len(targets)}", flush=True)

    # Weekly-Refresh Quota Saver: refresh ss_mcp automatically on Mondays OR when cache >= 7 days old OR --refresh-ss!
    cache = json.load(open(CACHE_JSON, encoding="utf-8")) if os.path.exists(CACHE_JSON) else {
        "refreshed_date": "2026-12-15", "asin_detail": {}, "kw_curr": {}, "kw_prev": {}, "related": {}
    }
    last_ref_str = cache.get("refreshed_date") or "2026-12-15"
    try:
        cache_age_days = (ANCHOR_DT - date.fromisoformat(last_ref_str)).days
    except Exception:
        cache_age_days = 99
    should_refresh_ss = bool(
        args.refresh_ss
        or (ANCHOR_DT.weekday() == 0 and last_ref_str != ANCHOR_DATE)  # Every Monday!
        or cache_age_days >= 7
    )
    if should_refresh_ss:
        print(f"Weekly ss_mcp refresh triggered (weekday={ANCHOR_DT.weekday()}, last={last_ref_str}, age={cache_age_days}d) -> clearing stale cache!", flush=True)
        cache = {"refreshed_date": ANCHOR_DATE, "asin_detail": {}, "kw_curr": {}, "kw_prev": {}, "related": {}}
    else:
        print(f"Reusing weekly ss_mcp cache from {last_ref_str} (age={cache_age_days}d < 7d, 0 SellerSprite units consumed!)", flush=True)

    cli = SellerSpriteMCPClient("ss_mcp") if should_refresh_ss else None
    q_start = cli.call_tool("quota_remaining", {}).get("remainingUnits") if cli else None
    if cli:
        print(f"ss_mcp start quota={q_start}", flush=True)

    # 1-3. Call ss_mcp ONLY when cache entries are missing (0 units on Tue-Sun!)
    if cli:
        by_mp = defaultdict(list)
        for t in targets:
            k = f"{t['marketplace']}|{t['hero_asin']}"
            if k not in cache["asin_detail"]:
                by_mp[t["marketplace"]].append(t["hero_asin"])
        for mp, alist in by_mp.items():
            uniq = sorted(set(alist))
            for i in range(0, len(uniq), 20):
                chunk = uniq[i:i + 20]
                res = cli.call_tool("asin_detail", {
                    "marketplace": mp, "asins": chunk,
                    "includeFields": ["asin", "title", "brand", "price", "currency", "rating", "reviewCount", "monthlySales", "coupon", "bsr"]
                })
                for it in res.get("items") or []:
                    ca = str(it.get("asin") or "").strip()
                    if ca:
                        cache["asin_detail"][f"{mp}|{ca}"] = it
        print(f"  [1/3] asin_detail done | cached={len(cache['asin_detail'])} | charged={cli.total_charged}", flush=True)

        for idx, t in enumerate(targets, 1):
            mp, ha = t["marketplace"], t["hero_asin"]
            k = f"{mp}|{ha}"
            if k not in cache["kw_curr"]:
                r_c = cli.call_tool("keyword_asin_list", {
                    "marketplace": mp, "asins": [ha], "dataRange": "LAST_30_DAYS",
                    "orderField": "trafficShare", "orderDesc": True,
                    "includeFields": ["keyword", "searchVolume", "trafficShare", "bestRank", "bestAdRank", "matchedAsins", "bid", "avgPrice"],
                    "page": {"cursor": 0, "size": 15}
                })
                cache["kw_curr"][k] = r_c.get("items") or []
            if k not in cache["kw_prev"]:
                r_p = cli.call_tool("keyword_asin_list", {
                    "marketplace": mp, "asins": [ha], "dataRange": "MONTH",
                    "orderField": "trafficShare", "orderDesc": True,
                    "includeFields": ["keyword", "searchVolume", "trafficShare", "bestRank", "bestAdRank", "matchedAsins"],
                    "page": {"cursor": 0, "size": 15}
                })
                cache["kw_prev"][k] = r_p.get("items") or []
            if idx % 15 == 0 or idx == len(targets):
                print(f"  [2/3] keyword_asin_list {idx}/{len(targets)} | charged={cli.total_charged}", flush=True)

        for idx, t in enumerate(targets, 1):
            mp, ha = t["marketplace"], t["hero_asin"]
            k = f"{mp}|{ha}"
            if k not in cache["related"]:
                r_r = cli.call_tool("asin_related_list", {
                    "marketplace": mp, "asin": ha,
                    "relations": ["CSI", "VAV", "BAV", "AVP", "SP"],
                    "includeFields": ["asin", "title", "brand", "price", "currency", "rating", "reviewCount", "monthlySales", "relations"],
                    "page": {"cursor": 0, "size": 15}
                })
                cache["related"][k] = r_r.get("items") or []
            if idx % 15 == 0 or idx == len(targets):
                print(f"  [3/3] asin_related_list {idx}/{len(targets)} | charged={cli.total_charged}", flush=True)

        cache["refreshed_date"] = ANCHOR_DATE
        json.dump(cache, open(CACHE_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        q_end = cli.call_tool("quota_remaining", {}).get("remainingUnits")
        charged_now = cli.total_charged
        print(f"ss_mcp end quota={q_end} | total_charged_this_run={charged_now}", flush=True)
    else:
        q_end, charged_now = None, 0

    # Load/refresh weekly SellerSprite traffic trend & seasonality radar (0 extra units Tue-Sun)
    trend_cache = ensure_trend_cache(anchor_date=ANCHOR_DATE)

    # ============================================================
    # EVALUATE BATCH-3 CARDS:
    #   Card 3A: 核心词自然位下降预警 (v3.4: 过滤竞品品牌词/泛词 + DoS<15d禁推加价)
    #   Card 3B: 价格策略·竞品锚定调价 (v3.4: 叠加卖家精灵流量趋势与淡季禁裸券护栏!)
    # ============================================================
    cards = []

    for t in targets:
        sh, mp, pa, ha = t["shop_label"], t["marketplace"], t["parent_asin"], t["hero_asin"]
        cur, sym, fx = SHOP_CUR[sh]
        k = f"{mp}|{ha}"
        det = cache["asin_detail"].get(k) or {}
        kw_curr_list = cache["kw_curr"].get(k) or []
        kw_prev_list = cache["kw_prev"].get(k) or []
        rel_list = cache["related"].get(k) or []
        tr_info = get_product_trend(f"{t['short_name']} {t['live_title']}", anchor_date=ANCHOR_DATE, cache=trend_cache)

        # ---------- CARD 3A: CORE KEYWORD ORGANIC RANK DROP ----------
        # v3.4 Inventory Gate: DO NOT push rank-recovery bid cards when FBA sellable DoS < 15d!
        curr_by_kw = {}
        for it in kw_curr_list:
            kw = str(it.get("keyword") or "").strip().lower()
            ma = (it.get("matchedAsins") or [{}])[0]
            rk = it.get("bestRank") or ma.get("rank")
            ad_rk = it.get("bestAdRank") or ma.get("adRank")
            if kw:
                curr_by_kw[kw] = {
                    "rank": int(rk) if rk else None,
                    "ad_rank": int(ad_rk) if ad_rk else None,
                    "vol": int(fnum(it.get("searchVolume") or ma.get("searchVolume"))),
                    "share": fnum(it.get("trafficShare")),
                }

        drops = []
        if t["dos"] >= 15.0:
            for it in kw_prev_list[:10]:
                kw = str(it.get("keyword") or "").strip().lower()
                if is_irrelevant_rank_kw(kw, f"{t['short_name']} {t['live_title']}"):
                    continue
                ma = (it.get("matchedAsins") or [{}])[0]
                prev_rk = it.get("bestRank") or ma.get("rank")
                if not kw or not prev_rk:
                    continue
                prev_rk = int(prev_rk)
                vol = int(fnum(it.get("searchVolume") or ma.get("searchVolume")))
                if prev_rk > 50 or vol < 800:
                    continue
                ci = curr_by_kw.get(kw)
                curr_rk = ci["rank"] if ci else None
                # Trigger: dropped out of Top 48 (Page 1) OR dropped >= 5 positions
                if curr_rk is None:
                    if prev_rk <= 35:  # Was strong Page-1 keyword and vanished from current Top-15 traffic list
                        drops.append({
                            "keyword": kw, "vol": vol, "prev_rank": prev_rk, "curr_rank": None,
                            "delta": 99, "out_of_p1": True, "ad_rank": ci["ad_rank"] if ci else None,
                        })
                else:
                    delta = curr_rk - prev_rk
                    out_of_p1 = (prev_rk <= 48 and curr_rk > 48)
                    if out_of_p1 or delta >= 5:
                        drops.append({
                            "keyword": kw, "vol": vol, "prev_rank": prev_rk, "curr_rank": curr_rk,
                            "delta": delta, "out_of_p1": out_of_p1, "ad_rank": ci["ad_rank"] if ci else None,
                        })

        if drops:
            drops.sort(key=lambda x: (-int(x["out_of_p1"]), -x["vol"], -x["delta"]))
            top_d = drops[:4]
            def _fmt_drop(d):
                cr = "跌出榜单" if d["curr_rank"] is None else f"#{d['curr_rank']}(-{d['delta']}位)"
                return f"「{d['keyword']}」(月搜{d['vol']:,}, 自然位 #{d['prev_rank']}→{cr})"
            d_str = "；".join(_fmt_drop(d) for d in top_d)
            # Cross-link probable root causes from live Batch-1 snapshot
            causes = []
            if t["dos"] < 15:
                causes.append(f"库存仅{t['dos']:.0f}d临断/断码")
            if t["rating"] < 4.2:
                causes.append(f"评分跌至{t['rating']:.1f}★")
            if t["nat_share_7d"] < 0.45:
                causes.append(f"自然单占比偏低({t['nat_share_7d']*100:.0f}%)")
            cause_tip = f"（关联诱因：{'/'.join(causes)}）" if causes else ""
            severe = any(d["out_of_p1"] or d["delta"] >= 15 for d in top_d) and (t["units_7d"] >= 25 or t["sales_7d"] >= 500)
            prio = "🔴 P0" if severe else "🟡 P1"
            cards.append({
                "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
                "owner": t["owner"], "priority": prio, "prio_rank": 1 if prio == "🔴 P0" else 2,
                "card_type": "核心词自然位·排名下降预警", "source_batch": "v3.3-B3(新)",
                "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
                "est_impact_usd": max(50.0, t["sales_7d"] * 0.20 * fx),
                "trigger_evidence": f"主推 {ha} 共{len(drops)}个核心流量词自然位明显下滑（对比2026-11月归档）：{d_str}{cause_tip}",
                "target_object": f"主推 {ha}｜核心词「{top_d[0]['keyword']}」等{len(top_d)}词",
                "single_action": (
                    f"先核查是否因断码/丢购物车/竞品降价导致自然位下滑；若页面与库存正常，对「{top_d[0]['keyword']}」等核心词在【SP精准】活动加码TOS溢价稳住首页卡位，并复核标题核心词埋词"
                ),
                "verify_kpi": f"14日内「{top_d[0]['keyword']}」自然排名回升至 ≤ #{max(1, top_d[0]['prev_rank'] + 3)}（保住首页）",
                "raw_drops": top_d,
            })

        # ---------- CARD 3B: COMPETITOR-ANCHORED PRICING (0.80x / 0.60x RULE) ----------
        our_price_raw = fnum(det.get("price"), 0.0)
        our_coupon = str(det.get("coupon") or "").strip()
        our_title = str(det.get("title") or t["live_title"])
        if our_price_raw <= 0 or not rel_list:
            continue
        our_eff_price = parse_coupon_discount(our_price_raw, our_coupon)
        our_pack, our_unit_kind = extract_pack_count(our_title)
        our_unit_price = round(our_eff_price / our_pack, 2)
        our_form, our_mat = detect_form_and_material(our_title)
        cvr_p50 = map_cvr_p50(f"{t['short_name']} {our_title}", cvr_benches)

        # Strictly filter to TRUE direct same-form & same-material competitors
        direct_comps = []
        for rc in rel_list:
            cb = str(rc.get("brand") or "").strip().lower()
            if cb in OWN_BRANDS:
                continue
            cp = fnum(rc.get("price"), 0.0)
            csales = int(fnum(rc.get("monthlySales"), 0))
            ctitle = str(rc.get("title") or "")
            if cp <= 0 or csales < 30:
                continue
            cform, cmat = detect_form_and_material(ctitle)
            if cform != our_form:
                continue
            # Strict material tier check for moissanite / titanium / 925 silver
            if our_mat == "moissanite" and cmat != "moissanite":
                continue
            if our_mat == "titanium" and cmat not in ("titanium", "silver925"):
                continue
            cpack, _ = extract_pack_count(ctitle)
            c_unit = round(cp / cpack, 2)
            # Sanity bound: ignore unit-price outliers (>3.5x or <0.25x) caused by weird pack wording
            if not (our_unit_price * 0.25 <= c_unit <= our_unit_price * 3.5):
                continue
            direct_comps.append({
                "asin": rc.get("asin"), "brand": rc.get("brand") or "",
                "price": cp, "pack": cpack, "unit_price": c_unit,
                "rating": fnum(rc.get("rating"), 0.0), "reviews": int(fnum(rc.get("reviewCount"), 0)),
                "monthly_sales": csales, "title": ctitle[:70],
            })

        if len(direct_comps) < 2:
            continue

        direct_comps.sort(key=lambda x: -x["monthly_sales"])
        top_comps = direct_comps[:5]
        comp_unit_med = round(statistics.median(x["unit_price"] for x in top_comps), 2)
        comp_rating_avg = statistics.mean(x["rating"] for x in top_comps if x["rating"] > 0) if any(x["rating"] > 0 for x in top_comps) else 4.3
        comp_rev_med = statistics.median(x["reviews"] for x in top_comps)
        comp_sales_avg = statistics.mean(x["monthly_sales"] for x in top_comps)

        # High-competition market (strong incumbents) -> 0.60x; Standard market -> 0.80x
        is_strong_comp = (comp_rating_avg >= 4.5 and comp_rev_med >= 300) or (comp_sales_avg >= 600 and comp_rating_avg >= 4.4)
        anchor_mult = 0.60 if is_strong_comp else 0.80
        comp_label = "强竞争(0.6×红线)" if is_strong_comp else "常规竞争(0.8×红线)"
        anchor_unit_cap = round(comp_unit_med * anchor_mult, 2)
        ratio_vs_comp = round(our_unit_price / comp_unit_med, 2) if comp_unit_med > 0 else 1.0
        comp_brief = "、".join(f"{c['asin']}({sym}{c['price']:.2f}/{c['pack']}件={sym}{c['unit_price']:.2f}/件,月销{c['monthly_sales']})" for c in top_comps[:3])

        # Branch 1: Overpriced vs 0.8x/0.6x anchor AND genuinely weak CVR (< 88% of category P50) -> Price Cut / Coupon (protect >=10% net margin!)
        if our_unit_price > anchor_unit_cap * 1.05 and t["order_cvr_7d"] > 0 and t["order_cvr_7d"] < cvr_p50 * 0.88:
            needed_cut_pct = min(0.15, max(0.05, (our_unit_price - anchor_unit_cap) / our_unit_price))
            max_safe_cut = (t["profit_rate_7d"] - HEALTHY_NET_MARGIN) / 0.85
            if tr_info["is_downturn"]:
                act = (
                    f"{tr_info['badge']} → 当前处于淡季/节后回落期，降价或叠加大额Coupon需求弹性弱、极易白损净利！"
                    f"暂缓降价/加券，优先稳价控广告并优化主图卖点，待旺季搜索回升再测试折扣"
                )
                kpi = "淡季/节后守住净利率≥10%不盲目打折，待类目搜量回升后再测CVR"
            elif max_safe_cut >= 0.05:
                use_cut = round(min(needed_cut_pct, max_safe_cut), 2)
                use_cut_pct = max(5, int(min(needed_cut_pct, max_safe_cut) * 100))
                est_post_margin = t["profit_rate_7d"] - (use_cut_pct / 100.0) * 0.85
                target_eff = round(our_eff_price * (1.0 - use_cut_pct / 100.0), 2)
                act = (
                    f"我方到手单件价{sym}{our_unit_price:.2f}高于{comp_label}{sym}{anchor_unit_cap:.2f}且CVR仅{t['order_cvr_7d']*100:.1f}%<类目P50({cvr_p50*100:.1f}%)，"
                    f"在不击穿10%净利底线内有安全折扣空间→建议叠加 {use_cut_pct}% 优惠券/会员折扣（到手约{sym}{target_eff:.2f}，折后净利约{est_post_margin*100:.1f}%≥10%，优先用券保划线价）测试14天转化"
                )
                kpi = f"14日内转化率从{t['order_cvr_7d']*100:.1f}%提至≥{cvr_p50*100:.1f}%，且折后净利率≥10%"
            else:
                act = (
                    f"我方单件价{sym}{our_unit_price:.2f}超{comp_label}{sym}{anchor_unit_cap:.2f}且CVR偏低({t['order_cvr_7d']*100:.1f}%)，"
                    f"但当前净利率仅{t['profit_rate_7d']*100:.1f}%，即使加5%券也会击穿10%净利底线→严禁裸降价！改为优化主图/A+卖点或下批补货加件数压低单件价"
                )
                kpi = "不破10%净利底线前提下，14日内通过主图/卖点优化把CVR提升≥+1.5pp"
            cards.append({
                "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
                "owner": t["owner"], "priority": "🟡 P1", "prio_rank": 2,
                "card_type": "价格策略·竞品锚定降价/加券", "source_batch": "v3.3-B3(新)",
                "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
                "est_impact_usd": max(45.0, t["sales_7d"] * 0.15 * fx),
                "trigger_evidence": f"我方{sym}{our_eff_price:.2f}({our_pack}件={sym}{our_unit_price:.2f}/件, 达竞品{ratio_vs_comp*100:.0f}%) > {comp_label}{sym}{anchor_unit_cap:.2f}，且CVR {t['order_cvr_7d']*100:.1f}%<类目P50({cvr_p50*100:.1f}%)｜对标竞品：{comp_brief}",
                "target_object": f"主推 {ha}（当前标价{sym}{our_price_raw:.2f}{f'/券{our_coupon}' if our_coupon else ''}）",
                "single_action": act,
                "verify_kpi": kpi,
            })

        # Branch 2: Clear headroom BELOW 0.8x/0.6x anchor + Strong CVR (>= P50) + DoS >= 30d + Rating >= 4.2★ -> Small Price Hike
        elif (our_unit_price <= anchor_unit_cap * 0.85
              and t["order_cvr_7d"] >= cvr_p50
              and t["dos"] >= 30.0
              and t["rating"] >= 4.2):
            # Hike 3%-5%, strictly keeping post-hike unit price <= 0.95 * anchor_unit_cap!
            max_safe_price = round(anchor_unit_cap * our_pack * 0.95, 2)
            target_price = min(round(our_price_raw * 1.05, 2), max_safe_price)
            if target_price >= our_price_raw + 0.30:
                new_unit = round(parse_coupon_discount(target_price, our_coupon) / our_pack, 2)
                hike_pct = (target_price - our_price_raw) / our_price_raw
                monthly_gain_usd = round((target_price - our_price_raw) * 0.85 * t["units_7d"] * 4.0 * fx, 1)
                cards.append({
                    "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
                    "owner": t["owner"], "priority": "🟢 P2", "prio_rank": 3,
                    "card_type": "价格策略·竞品锚定提价空间", "source_batch": "v3.3-B3(新)",
                    "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
                    "est_impact_usd": max(40.0, monthly_gain_usd / 4.0),
                    "trigger_evidence": f"我方到手单件价{sym}{our_unit_price:.2f}仅占竞品中位数({sym}{comp_unit_med:.2f}/件)的{ratio_vs_comp*100:.0f}%，显著低于{comp_label}{sym}{anchor_unit_cap:.2f}；且CVR {t['order_cvr_7d']*100:.1f}%≥类目P50({cvr_p50*100:.1f}%)、可售{t['dos']:.0f}天≥30天｜对标竞品：{comp_brief}",
                    "target_object": f"主推 {ha}（当前标价{sym}{our_price_raw:.2f}）",
                    "single_action": f"存在安全提价空间→小步测试提价+{hike_pct*100:.1f}%至 {sym}{target_price:.2f}（提价后单件价{sym}{new_unit:.2f}仍≤{comp_label}{sym}{anchor_unit_cap:.2f}），冻结广告单变量观察7天",
                    "verify_kpi": f"7日内日均销量跌幅≤5%且净利率抬升约+{hike_pct*85:.1f}pp（预计月增利≈${monthly_gain_usd:.0f}）",
                })

    cards.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    rk_cnt = sum(1 for c in cards if c["card_type"].startswith("核心词自然位"))
    pr_down = sum(1 for c in cards if "降价" in c["card_type"])
    pr_up = sum(1 for c in cards if "提价" in c["card_type"])

    out = {
        "meta": {
            "version": "v3.3-Batch3",
            "ss_mcp_quota_start": q_start,
            "ss_mcp_quota_end": q_end,
            "ss_mcp_charged": charged_now,
            "ss_cache_date": cache.get("refreshed_date", last_ref_str),
            "active_targets_scanned": len(targets),
            "rank_drop_cards": rk_cnt,
            "price_cut_coupon_cards": pr_down,
            "price_hike_cards": pr_up,
            "total_batch3_cards": len(cards),
            "elapsed_sec": round(time.time() - t0, 1),
        },
        "cards": cards,
    }
    json.dump(out, open(OUTPUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(out, open(OUTPUT_JSON_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n=== BATCH-3 DONE in {out['meta']['elapsed_sec']}s: {len(cards)} cards (自然位下降={rk_cnt}, 锚定降价/券={pr_down}, 锚定提价={pr_up}) ===", flush=True)
    for c in cards[:10]:
        print(f"  [{c['card_type']}|{c['priority']}|{c['owner']}] {c['shop_label']}｜{c['product_name']} -> {c['trigger_evidence'][:140]}", flush=True)


if __name__ == "__main__":
    main()
