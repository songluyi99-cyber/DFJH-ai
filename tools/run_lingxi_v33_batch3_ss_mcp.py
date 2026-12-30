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
from datetime import date, timedelta
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from ss_mcp_client import SellerSpriteMCPClient
from ss_traffic_trend import ensure_trend_cache, get_product_trend
from product_profile_sync import extract_spec_numbers

# ============================================================
# CONFIG (Dynamic dates + Weekly Monday auto-refresh for ss_mcp quota preservation!)
# ============================================================
ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
ANCHOR_DT = date.fromisoformat(ANCHOR_DATE)
BATCH1_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
if not os.path.exists(BATCH1_JSON):
    BATCH1_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_20261215.json")
V31_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v31_audit_20261206_1212.json")
PROFILE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_product_profiles_latest.json")
BENCHMARK_CSV = os.path.join(REPO_ROOT, "data", "benchmarks", "退货率与经营约束基准表_v1.0", "01_二级品类经营约束基准总表.csv")
CACHE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_ss_mcp_cache_20261215.json")
RANK_ATTR_CACHE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v35_rank_attribution_cache.json")
COMP_OPP_CACHE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v36_comp_opp_cache.json")
LIVE_EXACT_INDEX_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v35_live_exact_index_latest.json")
OUTPUT_JSON = os.path.join(LINGXI_DATA_DIR, f"lingxi_v33_batch3_ss_cards_{ANCHOR_DT.strftime('%Y%m%d')}.json")
OUTPUT_JSON_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch3_ss_cards_latest.json")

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
    "women earrings", "earrings women", "earrings for men", "mens earrings", "men earrings",
    "girls earrings", "kids earrings", "stud earrings for women", "studs earrings for women",
    "stud earrings", "gold earrings", "silver earrings", "sterling silver earrings",
    "jewelry", "jewelry for women", "moissanite", "earring",
    "necklace for women", "necklaces for women", "women necklace", "rings for women", "womens rings",
}
CELEBRITY_NOISE_TOKENS = {
    "hailey bieber", "taylor swift", "kardashian", "kendall jenner", "selena gomez",
    "celebrity", "tiktok", "bottega", "van cleef", "vca", "dupe",
}


def matches_any_phrase(text, phrases):
    if not text or not phrases:
        return False
    tn = re.sub(r"\s+", " ", (text or "").strip().lower())
    for ph in phrases:
        pn = re.sub(r"\s+", " ", (ph or "").strip().lower())
        if pn and re.search(rf"(?<!\w){re.escape(pn)}(?!\w)", tn):
            return True
    return False


def is_irrelevant_rank_kw(kw, product_text, excluded_attrs=None):
    k = (kw or "").strip().lower()
    if not k:
        return True
    # 0. v3.5 Product Profile auto+manual excluded attributes (e.g. 'chime', 'rose gold')
    if excluded_attrs and matches_any_phrase(k, excluded_attrs):
        return True
    # 1. Exclude competitor brand keywords
    for br in COMPETITOR_BRAND_TOKENS:
        if re.search(rf"\b{re.escape(br)}\b", k):
            return True
    # 2. Exclude overly broad generic head terms & celebrity/trend noise on specialized jewelry/tools
    if k in BROAD_GENERIC_HEAD_KWS:
        return True
    for cn in CELEBRITY_NOISE_TOKENS:
        if cn in k:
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


# ============================================================
# v3.5.2 RANK-DROP ROOT-CAUSE ATTRIBUTION ENGINE
#   Pulls & caches weekly:
#     1) `asin_list(keyword=core_kw)` -> Top 12 competing products' pricing, averagePrice/discounts, launch dates & salesGrowth
#     2) `keyword_trend(keyword=core_kw)` -> Exact keyword MoM/YoY search volume & purchaseRate change
#     3) `keyword_batch_info(keywords=...)` -> Exact keyword avgPrice, exactPpc, monopolyClickRate, supplyDemandRatio
# ============================================================
def _parse_iso_date(s):
    if not s:
        return None
    try:
        return date.fromisoformat(str(s).strip()[:10])
    except Exception:
        return None


def ensure_rank_attr_cache(kw_pairs, force_refresh=False):
    """
    Ensure weekly-cached SellerSprite market intelligence for every dropped core keyword `(mp, kw)`.
    Only fetches missing entries (or clears cache on Mondays / >=7d old / --refresh-ss), so Tue-Sun = 0 extra units!
    """
    if os.path.exists(RANK_ATTR_CACHE_JSON):
        rcache = json.load(open(RANK_ATTR_CACHE_JSON, encoding="utf-8"))
    else:
        rcache = {"refreshed_date": ANCHOR_DATE, "kw_info": {}, "kw_trend": {}, "kw_asins": {}}

    last_ref = rcache.get("refreshed_date") or "2026-12-01"
    try:
        age_d = (ANCHOR_DT - date.fromisoformat(last_ref)).days
    except Exception:
        age_d = 99
    if force_refresh or (ANCHOR_DT.weekday() == 0 and last_ref != ANCHOR_DATE) or age_d >= 7:
        print(f"  [RankAttr] Weekly refresh triggered (last={last_ref}, age={age_d}d) -> refreshing cache...", flush=True)
        rcache = {"refreshed_date": ANCHOR_DATE, "kw_info": {}, "kw_trend": {}, "kw_asins": {}}

    uniq_pairs = sorted({(mp, kw) for mp, kw in kw_pairs if mp and kw})
    need_info_by_mp = defaultdict(list)
    need_trend = []
    need_asins = []
    for mp, kw in uniq_pairs:
        k = f"{mp}|{kw}"
        if k not in rcache["kw_info"]:
            need_info_by_mp[mp].append(kw)
        if k not in rcache["kw_trend"]:
            need_trend.append((mp, kw))
        if k not in rcache["kw_asins"]:
            need_asins.append((mp, kw))

    charged = 0
    if need_info_by_mp or need_trend or need_asins:
        cli = SellerSpriteMCPClient("ss_mcp")
        print(
            f"  [RankAttr] Fetching live ss_mcp attribution for {len(uniq_pairs)} dropped core keywords "
            f"(batch_info_mps={len(need_info_by_mp)}, trend={len(need_trend)}, asin_list={len(need_asins)})...",
            flush=True
        )
        # 1. Batch keyword info (1 unit per 20 keywords per marketplace!)
        for mp, kws in need_info_by_mp.items():
            for i in range(0, len(kws), 20):
                chunk = kws[i:i + 20]
                try:
                    res = cli.call_tool("keyword_batch_info", {"marketplace": mp, "keywords": chunk})
                    seen_k = set()
                    for it in res.get("items") or []:
                        kw_r = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
                        if kw_r:
                            seen_k.add(kw_r)
                            rcache["kw_info"][f"{mp}|{kw_r}"] = it
                    for kw_orig in chunk:
                        if kw_orig not in seen_k and f"{mp}|{kw_orig}" not in rcache["kw_info"]:
                            rcache["kw_info"][f"{mp}|{kw_orig}"] = {"resultStatus": "no_data"}
                except Exception as e:
                    print(f"    WARN keyword_batch_info[{mp}]: {e}", flush=True)

        # 2. Exact keyword monthly search-volume & purchase-rate trend (1 unit per keyword)
        for mp, kw in need_trend:
            k = f"{mp}|{kw}"
            try:
                res = cli.call_tool("keyword_trend", {
                    "marketplace": mp, "keyword": kw,
                    "metrics": ["searchVolume", "purchaseVolume", "purchaseRate", "chainGrowth", "yearlyGrowth"]
                })
                rcache["kw_trend"][k] = {
                    "dateRange": res.get("dateRange"),
                    "series": res.get("series") or {},
                }
            except Exception as e:
                rcache["kw_trend"][k] = {"error": str(e)[:120], "series": {}}

        # 3. Top 12 competing ASINs under that exact core keyword (1 unit per keyword)
        for mp, kw in need_asins:
            k = f"{mp}|{kw}"
            try:
                res = cli.call_tool("asin_list", {
                    "marketplace": mp, "keyword": kw, "bestSellingVariant": True,
                    "orderField": "total_units", "desc": True,
                    "page": {"cursor": 0, "size": 12},
                    "includeFields": [
                        "asin", "title", "brand", "price", "averagePrice", "coupon",
                        "rating", "reviewCount", "monthlySales", "salesGrowth",
                        "availableDate", "badges", "bsr"
                    ]
                })
                rcache["kw_asins"][k] = res.get("items") or []
            except Exception as e:
                print(f"    WARN asin_list[{mp}|{kw}]: {e}", flush=True)
                rcache["kw_asins"][k] = []

        charged = cli.total_charged
        rcache["refreshed_date"] = ANCHOR_DATE
        json.dump(rcache, open(RANK_ATTR_CACHE_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"  [RankAttr] Cached {len(uniq_pairs)} keywords | charged={charged} ss_mcp units", flush=True)
    else:
        print(f"  [RankAttr] Reusing cached attribution ({rcache.get('refreshed_date')}) for all {len(uniq_pairs)} dropped keywords (0 ss_mcp units!)", flush=True)
    return rcache, charged


def _extract_last_metric_val(series_dict, metric_name):
    """Extract valid (date, float) points from SellerSprite keyword_trend series."""
    pts = (series_dict or {}).get(metric_name) or []
    return [(str(p.get("date") or ""), float(p["value"])) for p in pts if isinstance(p, dict) and p.get("value") is not None]


def diagnose_rank_drop_root_cause(t, top_d, det, rcache, tr_info, cvr_p50, sym):
    """
    Synthesize 4 dimensions into an exact root-cause verdict & precision action:
      1) Internal health (Stock/EFN, Rating, Return rate, CVR vs category P50, Organic share)
      2) Exact Core Keyword Traffic Trend (MoM / YoY search volume + seasonal/post-event regime)
      3) Top Keyword Competitors' Pricing & Active Price Cuts (vs our effective unit price)
      4) Strong New Entrants / Surging Black Horses under that exact core keyword (launch <= 6-9m & strong sales/growth)
    """
    mp = t["marketplace"]
    kw = top_d[0]["keyword"]
    k = f"{mp}|{kw}"
    is_eu = (mp != "US")
    kw_info = rcache.get("kw_info", {}).get(k) or {}
    kw_tr = rcache.get("kw_trend", {}).get(k) or {}
    kw_asins = rcache.get("kw_asins", {}).get(k) or []

    # ---- Dimension 1: Internal Causes ----
    internal_issues = []
    if t["dos"] < 18.0:
        internal_issues.append(f"库存偏紧({t['dos']:.0f}d)")
    if (t.get("efn_mirrored_qty") or 0) > 0:
        internal_issues.append(f"欧盟局部断货(含UK-EFN假镜像{t['efn_mirrored_qty']}件)")
    if t["rating"] > 0 and t["rating"] < 4.2:
        internal_issues.append(f"评分跌至{t['rating']:.1f}★")
    if (t.get("ret_rate_30d") or 0) > 0.085:
        internal_issues.append(f"30d退货高({t['ret_rate_30d']*100:.1f}%)")
    if t["order_cvr_7d"] > 0 and t["order_cvr_7d"] < cvr_p50 * 0.80:
        internal_issues.append(f"转化偏弱(CVR {t['order_cvr_7d']*100:.1f}%<类目P50 {cvr_p50*100:.1f}%)")
    if t["nat_share_7d"] > 0 and t["nat_share_7d"] < 0.40:
        internal_issues.append(f"自然单占比偏低({t['nat_share_7d']*100:.0f}%)")
    has_hard_internal = (
        t["dos"] < 18.0 or (t.get("efn_mirrored_qty") or 0) > 0
        or (t["rating"] > 0 and t["rating"] < 4.2)
        or (t["order_cvr_7d"] > 0 and t["order_cvr_7d"] < cvr_p50 * 0.75)
    )

    # ---- Dimension 2: Exact Core Keyword Search Volume Trend ----
    ser = kw_tr.get("series") or {}
    sv_pts = _extract_last_metric_val(ser, "searchVolume")
    pr_pts = _extract_last_metric_val(ser, "purchaseRate")
    mom_pct = None
    yoy_pct = None
    latest_vol = top_d[0]["vol"]
    if len(sv_pts) >= 2:
        _latest_mo, v_now = sv_pts[-1]
        latest_vol = int(v_now)
        v_prev = sv_pts[-2][1]
        if v_prev > 0:
            mom_pct = round((v_now - v_prev) / v_prev, 3)
    if len(sv_pts) >= 13 and sv_pts[-13][1] > 0:
        yoy_pct = round((sv_pts[-1][1] - sv_pts[-13][1]) / sv_pts[-13][1], 3)

    exact_ppc = fnum(kw_info.get("exactPpc") or kw_info.get("bid"), 0.0)
    purch_rate = fnum(kw_info.get("purchaseRate"), 0.0)
    if purch_rate <= 0 and pr_pts:
        purch_rate = pr_pts[-1][1]
    kw_avg_price = fnum(kw_info.get("avgPrice"), 0.0)

    kw_vol_dropping = (
        (mom_pct is not None and mom_pct <= -0.15)
        or (yoy_pct is not None and yoy_pct <= -0.20)
        or bool(tr_info.get("is_downturn"))
    )
    kw_vol_surging = (mom_pct is not None and mom_pct >= 0.20 and not tr_info.get("is_downturn"))

    tr_bits = [f"月搜{latest_vol:,}"]
    if mom_pct is not None:
        tr_bits.append(f"环比{mom_pct*100:+.0f}%")
    if yoy_pct is not None:
        tr_bits.append(f"同比{yoy_pct*100:+.0f}%")
    if exact_ppc > 0:
        tr_bits.append(f"Exact CPC {sym}{exact_ppc:.2f}")
    if purch_rate > 0:
        tr_bits.append(f"词购买率{purch_rate*100:.1f}%")
    traffic_line = f"「{kw}」{'/'.join(tr_bits)}" + (f"｜{tr_info['badge']}" if tr_info.get("is_downturn") else "")

    # ---- Dimension 3 & 4: Core Keyword Competitor Pricing & Strong New Entrants ----
    our_price_raw = fnum(det.get("price"), 0.0)
    our_coupon = str(det.get("coupon") or "").strip()
    our_title = str(det.get("title") or t["live_title"])
    our_eff_price = parse_coupon_discount(our_price_raw, our_coupon) if our_price_raw > 0 else 0.0
    our_pack, _ = extract_pack_count(our_title)
    our_unit_price = round(our_eff_price / our_pack, 2) if our_eff_price > 0 else 0.0
    our_form, our_mat = detect_form_and_material(our_title)

    comp_rows = []
    for rc in kw_asins:
        casin = str(rc.get("asin") or "").strip().upper()
        cb = str(rc.get("brand") or "").strip()
        if not casin or cb.lower() in OWN_BRANDS or casin == t["hero_asin"] or casin == t["parent_asin"]:
            continue
        cp = fnum(rc.get("price"), 0.0)
        if cp <= 0:
            continue
        c_avg_p = fnum(rc.get("averagePrice"), 0.0)
        c_coup = str(rc.get("coupon") or "").strip()
        c_eff = parse_coupon_discount(cp, c_coup)
        ctitle = str(rc.get("title") or "")
        cpack, _ = extract_pack_count(ctitle)
        c_unit = round(c_eff / cpack, 2)
        cform, cmat = detect_form_and_material(ctitle)
        pack_ratio = (max(cpack, our_pack) / min(cpack, our_pack)) if (cpack > 0 and our_pack > 0) else 1.0
        # v3.7: Strict form + material + pack-size parity so mega-sets & cheap stainless steel aren't matched as G23 titanium direct competitors!
        mat_ok = (
            (our_mat == "moissanite" and cmat == "moissanite")
            or (our_mat == "titanium" and cmat in ("titanium", "silver925"))
            or (our_mat not in ("moissanite", "titanium"))
        )
        same_fm = (cform == our_form) and mat_ok and (pack_ratio <= 2.2)
        msales = int(fnum(rc.get("monthlySales"), 0))
        sgrowth = fnum(rc.get("salesGrowth"), 0.0)
        rat = fnum(rc.get("rating"), 0.0)
        revs = int(fnum(rc.get("reviewCount"), 0))
        av_dt = _parse_iso_date(rc.get("availableDate"))
        age_days = (ANCHOR_DT - av_dt).days if av_dt else 9999
        badges = rc.get("badges") or []
        is_price_cut = (c_avg_p > 0 and c_eff <= c_avg_p * 0.90) or (c_eff < cp * 0.88)
        comp_rows.append({
            "asin": casin, "brand": cb[:14] or "竞品", "price": cp, "eff_price": c_eff,
            "avg_price": c_avg_p, "coupon": c_coup, "pack": cpack, "unit_price": c_unit,
            "monthly_sales": msales, "sales_growth": sgrowth, "rating": rat, "reviews": revs,
            "avail_date": str(rc.get("availableDate") or "")[:10], "age_days": age_days,
            "badges": badges, "is_price_cut": is_price_cut, "same_fm": same_fm,
        })

    fm_comps = [c for c in comp_rows if c["same_fm"]]
    use_comps = fm_comps if len(fm_comps) >= 2 else comp_rows
    top_comps = use_comps[:8]

    comp_unit_med = round(statistics.median(c["unit_price"] for c in top_comps), 2) if top_comps else kw_avg_price
    comp_price_med = round(statistics.median(c["eff_price"] for c in top_comps), 2) if top_comps else kw_avg_price
    price_cut_comps = [c for c in top_comps if c["is_price_cut"]]
    undercut_ratio = (our_unit_price / comp_unit_med) if (our_unit_price > 0 and comp_unit_med > 0) else 1.0
    has_price_pressure = (
        (our_unit_price > 0 and comp_unit_med > 0 and undercut_ratio >= 1.15)
        or (len(price_cut_comps) >= 2 and any(c["unit_price"] < our_unit_price for c in price_cut_comps))
    )

    min_new_sales = 80 if is_eu else 200
    min_surge_sales = 120 if is_eu else 400
    strong_new = [
        c for c in use_comps
        if (
            (c["age_days"] <= 180 and c["monthly_sales"] >= min_new_sales)
            or (c["age_days"] <= 270 and (
                "NewRelease" in (c["badges"] or [])
                or c["sales_growth"] >= 30.0
                or c["monthly_sales"] >= min_surge_sales
            ))
        )
    ]
    strong_new.sort(key=lambda x: (-x["monthly_sales"], x["age_days"]))
    surging_old = [
        c for c in use_comps
        if c not in strong_new and c["sales_growth"] >= 45.0 and c["monthly_sales"] >= min_surge_sales
    ]
    surging_old.sort(key=lambda x: (-x["sales_growth"], -x["monthly_sales"]))
    has_strong_new = len(strong_new) >= 1

    if top_comps:
        p_diff_txt = f"我方{sym}{our_unit_price:.2f}/件 vs Top{len(top_comps)}中位{sym}{comp_unit_med:.2f}/件(比竞品{'高' if undercut_ratio>=1 else '低'}{abs(undercut_ratio-1)*100:.0f}%)" if our_unit_price > 0 else f"Top{len(top_comps)}均价{sym}{comp_price_med:.2f}"
        if price_cut_comps:
            cut_str = "、".join(
                f"{c['asin']}({c['brand']} {sym}{c['avg_price']:.2f}→{sym}{c['eff_price']:.2f}" + (f"/券{c['coupon']}" if c['coupon'] else "") + ")"
                for c in price_cut_comps[:2]
            )
            pricing_line = f"{p_diff_txt}；有{len(price_cut_comps)}款头部竞品降价/大券({cut_str})"
        else:
            lead_str = "、".join(f"{c['asin']}({sym}{c['eff_price']:.2f}/月销{c['monthly_sales']})" for c in top_comps[:2])
            pricing_line = f"{p_diff_txt}；头部标杆 {lead_str}"
    else:
        pricing_line = f"词均价{sym}{kw_avg_price:.2f}" if kw_avg_price > 0 else "暂无同词头部竞品样本"

    if strong_new:
        nw_str = "；".join(
            f"{c['asin']}({c['brand']}, {c['avail_date'][:7]}上架, {sym}{c['eff_price']:.2f}, 月销{c['monthly_sales']:,}/{c['sales_growth']:+.0f}%, {c['reviews']}评)"
            for c in strong_new[:2]
        )
        new_line = f"发现{len(strong_new)}款强力新品抢坑：{nw_str}"
    elif surging_old:
        sg_str = "、".join(f"{c['asin']}({c['brand']}, {sym}{c['eff_price']:.2f}, 月销{c['monthly_sales']:,}/{c['sales_growth']:+.0f}%)" for c in surging_old[:2])
        new_line = f"无近半年强新品，但有{len(surging_old)}款老竞品急飙({sg_str})"
    else:
        new_line = "近6–9个月无强力新品搅局"

    cause_tags = []
    if has_hard_internal:
        cause_tags.append("内因滑坡(" + "/".join(internal_issues[:2]) + ")")
    if has_price_pressure:
        cause_tags.append("核心竞品低价/降价压制")
    if has_strong_new:
        cause_tags.append(f"强力新品抢坑({len(strong_new)}款)")
    if kw_vol_dropping:
        cause_tags.append("大词流量/季节性回落")
    elif kw_vol_surging:
        cause_tags.append("大词流量走高但承接不足")

    if not cause_tags:
        if internal_issues:
            cause_tags.append("自然权重偏弱(" + "/".join(internal_issues[:2]) + ")")
        else:
            cause_tags.append("自然权重掉队(盘面平稳且无强新品/低价压制)")

    verdict = " + ".join(cause_tags[:2])

    if has_hard_internal:
        action = (
            f"【先止内因·禁盲加TOS】衰退主因在自身({'/'.join(internal_issues[:2])})→优先修复差评/补齐断码或优化主图拉回CVR，"
            f"内因企稳后再对「{kw}」加码精准卡位"
        )
    elif has_price_pressure and has_strong_new:
        nw0 = strong_new[0]
        action = (
            f"【竞品降价+新品双压】我方单件价高于该词中位且新品 {nw0['asin']}({sym}{nw0['eff_price']:.2f}/月销{nw0['monthly_sales']}) 强势抢坑→"
            f"先拆解其主图/卖点与价格带；净利允许时用5%–10% Coupon测试守转化，勿盲目硬抬「{kw}」TOS竞价烧高CPA"
        )
    elif has_price_pressure:
        action = (
            f"【竞品低价压制】我方单件价高于该词Top竞品中位({sym}{comp_unit_med:.2f})→"
            f"核对净利底线(≥10%)评估加5%–10%优惠券或强化主图差异化卖点，先稳住点击转化率再考虑精准词卡位"
        )
    elif has_strong_new:
        nw0 = strong_new[0]
        action = (
            f"【强力新品搅局】立即拆解黑马新品 {nw0['asin']}({nw0['brand']}, {nw0['avail_date'][:7]}上架, {sym}{nw0['eff_price']:.2f}, 月销{nw0['monthly_sales']}) 的主图/款式/促销打法；"
            f"短期在【SP精准】稳住「{kw}」首页卡位防继续流失，并可考虑ASIN定投拦截"
        )
    elif kw_vol_dropping:
        action = (
            f"【大词盘面收缩·稳价控广】「{kw}」处于搜索量回落/节后淡季期，且无低价/强新品抢坑→"
            f"严禁盲目抬高TOS溢价抢缩量流量！保持现有精准活动控好ACOS与净利率，待流量回升再加码"
        )
    else:
        ppc_hint = f"（参考该词Exact CPC约{sym}{exact_ppc:.2f}）" if exact_ppc > 0 else ""
        action = (
            f"【纯权重掉队·精准抢回】大词盘面{'走高' if kw_vol_surging else '平稳'}且无低价/强新品压制→"
            f"对「{kw}」等核心词在【SP精准】小步加码TOS溢价抢回首页前排{ppc_hint}，同步复核标题埋词与主图点击率"
        )

    return {
        "verdict": verdict,
        "traffic_line": traffic_line,
        "pricing_line": pricing_line,
        "new_line": new_line,
        "internal_line": "、".join(internal_issues) if internal_issues else "库存/评分/转化无明显硬伤",
        "action": action,
        "meta_summary": {
            "primary_kw": kw,
            "verdict": verdict,
            "kw_mom_pct": mom_pct,
            "kw_yoy_pct": yoy_pct,
            "comp_unit_med": comp_unit_med,
            "our_unit_price": our_unit_price,
            "price_cut_cnt": len(price_cut_comps),
            "strong_new_cnt": len(strong_new),
            "strong_new_top": [c["asin"] for c in strong_new[:2]],
        },
    }


def ensure_comp_opp_cache(comp_pairs, force_refresh=False):
    """
    v3.6 Track-1 Weekly Cache: reverse-lookup `keyword_asin_list(LAST_30_DAYS)` for Top advantaged direct competitors.
    Refreshes Mondays / >=7d old / --refresh-ss; 0 SellerSprite units Tue-Sun!
    """
    if os.path.exists(COMP_OPP_CACHE_JSON):
        ccache = json.load(open(COMP_OPP_CACHE_JSON, encoding="utf-8"))
    else:
        ccache = {"refreshed_date": ANCHOR_DATE, "comp_kws": {}}

    last_ref = ccache.get("refreshed_date") or "2026-12-01"
    try:
        age_d = (ANCHOR_DT - date.fromisoformat(last_ref)).days
    except Exception:
        age_d = 99
    if force_refresh or (ANCHOR_DT.weekday() == 0 and last_ref != ANCHOR_DATE) or age_d >= 7:
        print(f"  [CompOpp] Weekly refresh triggered (last={last_ref}, age={age_d}d) -> refreshing cache...", flush=True)
        ccache = {"refreshed_date": ANCHOR_DATE, "comp_kws": {}}

    uniq = sorted({(mp, ca) for mp, ca in comp_pairs if mp and ca})
    missing = [(mp, ca) for mp, ca in uniq if f"{mp}|{ca}" not in ccache["comp_kws"]]
    charged = 0
    if missing:
        cli = SellerSpriteMCPClient("ss_mcp")
        print(f"  [CompOpp] Reverse-checking {len(missing)} advantaged competitor ASINs via keyword_asin_list...", flush=True)
        for mp, ca in missing:
            k = f"{mp}|{ca}"
            try:
                res = cli.call_tool("keyword_asin_list", {
                    "marketplace": mp, "asins": [ca], "dataRange": "LAST_30_DAYS",
                    "orderField": "trafficShare", "orderDesc": True,
                    "includeFields": ["keyword", "searchVolume", "trafficShare", "bestRank", "bestAdRank", "matchedAsins", "bid"],
                    "page": {"cursor": 0, "size": 15}
                })
                ccache["comp_kws"][k] = res.get("items") or []
            except Exception as e:
                print(f"    WARN comp keyword_asin_list[{k}]: {e}", flush=True)
                ccache["comp_kws"][k] = []
        charged = cli.total_charged
        ccache["refreshed_date"] = ANCHOR_DATE
        json.dump(ccache, open(COMP_OPP_CACHE_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"  [CompOpp] Cached {len(uniq)} competitor ASINs | charged={charged} ss_mcp units", flush=True)
    else:
        print(f"  [CompOpp] Reusing cached competitor keywords ({ccache.get('refreshed_date')}) for {len(uniq)} ASINs (0 ss_mcp units!)", flush=True)
    return ccache, charged


def _has_topic_overlap(kw, prod_text):
    """Ensure competitor keyword actually shares at least 1 meaningful product/category token with our listing."""
    stop = {"for", "with", "and", "the", "women", "womens", "men", "mens", "girls", "boys", "set", "pack", "pair", "pairs", "pcs", "gift", "gifts", "jewelry", "jewellery", "gold", "silver", "black", "white", "rose", "small", "cute", "mini", "real", "best", "top", "new"}
    ktoks = {w for w in re.findall(r"[a-z]{3,}", (kw or "").lower()) if w not in stop}
    ptoks = {w for w in re.findall(r"[a-z]{3,}", (prod_text or "").lower()) if w not in stop}
    if not ktoks or not ptoks:
        return True
    # Match exact token or simple singular/plural stem (e.g. earring/earrings, insole/insoles, ball/balls)
    for w in ktoks:
        if w in ptoks or (w.endswith("s") and w[:-1] in ptoks) or (w + "s") in ptoks:
            return True
    return False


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
        is_auto_enr = bool(snap.get("auto_enrolled"))
        is_new_launch = (snap.get("mission_stage") == "新品冷启动")
        # Quota discipline: keep all 56 baseline active ASINs + all new launches + high-velocity auto-enrolled (>=25u/wk or >=$400/wk)
        if u7 < 5 and sales7 < 50:
            continue
        if is_auto_enr and (not is_new_launch) and u7 < 25 and sales7 < 400:
            continue
        cvr_val = float(snap.get("order_cvr_7d") if snap.get("order_cvr_7d") is not None else v31_a.get("order_cvr_7d", 0))
        nat_val = float(snap.get("nat_share_7d") if snap.get("nat_share_7d") is not None else v31_a.get("nat_share_7d", 0))
        rat_val = float(snap.get("rating_curr") if (snap.get("rating_curr") or 0) > 0 else v31_a.get("rating", 4.5))
        targets.append({
            "shop_label": sh, "marketplace": SHOP_TO_MP[sh],
            "parent_asin": pa, "hero_asin": hero,
            "short_name": snap["short_name"], "owner": snap["owner"],
            "auto_enrolled": is_auto_enr,
            "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
            "profit_7d": snap["profit_7d"], "profit_rate_7d": snap["profit_rate_7d"],
            "dos": snap["dos"], "dos_tot": snap["dos_tot"],
            "units_7d": u7, "units_prev7d": int(snap.get("units_prev7d") or 0),
            "sales_7d": sales7,
            "active_coupons": snap.get("active_coupons") or [],
            "order_cvr_7d": cvr_val,
            "nat_share_7d": nat_val,
            "rating": rat_val,
            "ret_rate_30d": float(snap.get("ret_rate_30d") or 0.0),
            "efn_mirrored_qty": int(snap.get("efn_mirrored_qty") or 0),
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
        fetch_targets = targets
    else:
        # v3.6.1 Incremental Auto-Fetch for newly enrolled launches missing from weekly cache (quota-capped at 12 ASINs/day!)
        missing_targets = [
            t for t in targets
            if f"{t['marketplace']}|{t['hero_asin']}" not in cache["asin_detail"]
            or f"{t['marketplace']}|{t['hero_asin']}" not in cache["kw_curr"]
            or f"{t['marketplace']}|{t['hero_asin']}" not in cache["related"]
        ]
        # Prioritize brand-new launches (`新品冷启动`) FIRST, then highest 7d sales!
        missing_targets.sort(key=lambda x: (0 if x["mission_stage"] == "新品冷启动" else 1, -x["sales_7d"]))
        fetch_targets = missing_targets[:12]
        if fetch_targets:
            print(f"Reusing weekly ss_mcp cache ({last_ref_str}, age={cache_age_days}d) + incremental fetch for {len(fetch_targets)}/{len(missing_targets)} newly enrolled ASINs!", flush=True)
        else:
            print(f"Reusing weekly ss_mcp cache from {last_ref_str} (age={cache_age_days}d < 7d, 0 SellerSprite units consumed!)", flush=True)

    cli = SellerSpriteMCPClient("ss_mcp") if (should_refresh_ss or fetch_targets) else None
    q_start = cli.call_tool("quota_remaining", {}).get("remainingUnits") if cli else None
    if cli:
        print(f"ss_mcp start quota={q_start}", flush=True)

    # 1-3. Call ss_mcp ONLY when cache entries are missing (0 units on Tue-Sun unless brand-new launches enrolled!)
    if cli:
        by_mp = defaultdict(list)
        for t in fetch_targets:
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

        for idx, t in enumerate(fetch_targets, 1):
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
            if idx % 15 == 0 or idx == len(fetch_targets):
                print(f"  [2/3] keyword_asin_list {idx}/{len(fetch_targets)} | charged={cli.total_charged}", flush=True)

        for idx, t in enumerate(fetch_targets, 1):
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
            if idx % 15 == 0 or idx == len(fetch_targets):
                print(f"  [3/3] asin_related_list {idx}/{len(fetch_targets)} | charged={cli.total_charged}", flush=True)

        if should_refresh_ss:
            cache["refreshed_date"] = ANCHOR_DATE
        json.dump(cache, open(CACHE_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        q_end = cli.call_tool("quota_remaining", {}).get("remainingUnits")
        charged_now = cli.total_charged
        print(f"ss_mcp end quota={q_end} | total_charged_this_run={charged_now}", flush=True)
    else:
        q_end, charged_now = None, 0

    # Load/refresh weekly SellerSprite traffic trend & seasonality radar (0 extra units Tue-Sun)
    trend_cache = ensure_trend_cache(anchor_date=ANCHOR_DATE)
    profiles_by_key = {}
    if os.path.exists(PROFILE_JSON):
        profiles_by_key = (json.load(open(PROFILE_JSON, encoding="utf-8")).get("profiles") or {})
    live_exact_by_key = {}
    paused_exact_by_key = {}
    ad_impr_by_key = {}
    if os.path.exists(LIVE_EXACT_INDEX_JSON):
        lei = json.load(open(LIVE_EXACT_INDEX_JSON, encoding="utf-8"))
        live_exact_by_key = {k: set(v) for k, v in (lei.get("exact_kws_by_parent") or {}).items()}
        paused_exact_by_key = {k: set(v) for k, v in (lei.get("paused_exact_kws_by_parent") or {}).items()}
        ad_impr_by_key = lei.get("ad_impr_by_parent") or {}
    print(f"Loaded {len(profiles_by_key)} v3.5 product profiles | {len(live_exact_by_key)} live-exact | {len(paused_exact_by_key)} paused-exact parent sets.", flush=True)

    # ============================================================
    # EVALUATE BATCH-3 CARDS:
    #   Pass 1: Detect Card 3A rank drops, Card 3B pricing, Track 3 own-organic gaps & Track 1 advantaged competitor candidates
    #   Pass 2: Weekly-cached ss_mcp pulls (Rank Attribution + Track 1 Competitor Reverse-Lookup)
    #   Pass 3: Emit Root-Cause-Attributed Card 3A + Track 1 Competitor Gap Opportunity Cards
    # ============================================================
    cards = []
    v35_stats = defaultdict(int)
    pending_rank_drops = []
    pending_t1_opp = []  # (t, adv_comps_top2, curr_by_kw, live_exact_set, prof, our_title, sym, fx)

    for t in targets:
        sh, mp, pa, ha = t["shop_label"], t["marketplace"], t["parent_asin"], t["hero_asin"]
        cur, sym, fx = SHOP_CUR[sh]
        k = f"{mp}|{ha}"
        det = cache["asin_detail"].get(k) or {}
        kw_curr_list = cache["kw_curr"].get(k) or []
        kw_prev_list = cache["kw_prev"].get(k) or []
        rel_list = cache["related"].get(k) or []
        tr_info = get_product_trend(f"{t['short_name']} {t['live_title']}", anchor_date=ANCHOR_DATE, cache=trend_cache)
        prof = profiles_by_key.get(f"{sh}|{pa}") or {}
        excl_attrs = prof.get("excluded_attrs") or []
        pinned_core = {re.sub(r"\s+", " ", x.strip().lower()) for x in (prof.get("pinned_core_kws") or []) if x}
        pinned_comps = set(prof.get("pinned_comp_asins") or [])
        cvr_p50_t = map_cvr_p50(f"{t['short_name']} {str(det.get('title') or t['live_title'])}", cvr_benches)

        # ---------- CARD 3A: CORE KEYWORD ORGANIC RANK DROP (Collect candidates first!) ----------
        curr_by_kw = {}
        for it in kw_curr_list:
            kw = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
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
        prod_text_3a = f"{t['short_name']} {str(det.get('title') or t['live_title'])}"
        units_stable_or_up = (t.get("units_prev7d", 0) > 0 and t["units_7d"] >= t["units_prev7d"] * 0.95)
        if t["dos"] >= 15.0:
            for it in kw_prev_list[:10]:
                kw = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
                if pinned_core and kw not in pinned_core:
                    continue
                if matches_any_phrase(kw, excl_attrs):
                    v35_stats["rank_excl_by_profile"] += 1
                    continue
                if is_irrelevant_rank_kw(kw, prod_text_3a, excluded_attrs=excl_attrs):
                    continue
                # v3.7: Enforce product-core topic overlap on Card 3A too (kills irrelevant celebrity/generic terms like `hailey bieber earrings`!)
                if (not pinned_core) and (not _has_topic_overlap(kw, prod_text_3a)):
                    v35_stats["rank_excl_no_topic_overlap"] += 1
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
                if curr_rk is None:
                    if prev_rk <= 20 and vol >= 5000:
                        drops.append({
                            "keyword": kw, "vol": vol, "prev_rank": prev_rk, "curr_rank": None,
                            "delta": 99, "out_of_p1": False, "exited_top15": True,
                            "ad_rank": ci["ad_rank"] if ci else None,
                        })
                    else:
                        v35_stats["rank_exited_top15_filtered"] += 1
                else:
                    delta = curr_rk - prev_rk
                    out_of_p1 = (prev_rk <= 36 and curr_rk > 48)
                    # v3.7: Suppress noisy 30d-average rank wobbles when still Top-20 AND 7d units are stable/growing!
                    if curr_rk <= 20 and delta < 12 and units_stable_or_up:
                        v35_stats["rank_top20_stable_sales_filtered"] += 1
                        continue
                    if out_of_p1 or delta >= 10:
                        drops.append({
                            "keyword": kw, "vol": vol, "prev_rank": prev_rk, "curr_rank": curr_rk,
                            "delta": delta, "out_of_p1": out_of_p1, "exited_top15": False,
                            "ad_rank": ci["ad_rank"] if ci else None,
                        })

        if drops:
            drops.sort(key=lambda x: (-int(x["out_of_p1"]), int(x.get("exited_top15", False)), -x["vol"], -x["delta"]))
            pending_rank_drops.append((t, drops[:4], drops, det, tr_info, cvr_p50_t, sym, fx))

        # ---------- v3.6 OPPORTUNITY PRE-GATE (Shared for Track 1 & Track 3!) ----------
        min_dos_opp = 14.0 if t["mission_stage"] == "新品冷启动" else 15.0
        opp_gate_ok = (
            t["dos"] >= min_dos_opp
            and t["rating"] >= 4.2
            and t["order_cvr_7d"] >= 0.05
            and t["profit_rate_7d"] >= HEALTHY_NET_MARGIN
        )
        # v3.7: Exclude BOTH currently live Exact AND historically paused/killed Exact keywords!
        live_exact_set = live_exact_by_key.get(f"{sh}|{pa}", set()) | paused_exact_by_key.get(f"{sh}|{pa}", set())
        ad_impr_map = ad_impr_by_key.get(f"{sh}|{pa}", {})

        # ---------- v3.6 TRACK 3: OWN ORGANIC PAGE-1 KEYWORDS WITH ZERO PAID EXPOSURE (0 ss_mcp units!) ----------
        if opp_gate_ok and kw_curr_list:
            min_vol_t3 = 400 if mp != "US" else 1000
            t3_cands = []
            for it in kw_curr_list:
                kw = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
                if not kw or kw in live_exact_set:
                    continue
                if is_irrelevant_rank_kw(kw, f"{t['short_name']} {t['live_title']}", excluded_attrs=excl_attrs):
                    continue
                ma = (it.get("matchedAsins") or [{}])[0]
                rk = it.get("bestRank") or ma.get("rank")
                ad_rk = it.get("bestAdRank") or ma.get("adRank")
                vol = int(fnum(it.get("searchVolume") or ma.get("searchVolume")))
                bid_ref = fnum(it.get("bid"), 0.0)
                if not rk or int(rk) > 48 or ad_rk is not None or vol < min_vol_t3:
                    continue
                if int(ad_impr_map.get(kw, 0)) >= 50:
                    continue
                t3_cands.append({
                    "keyword": kw, "rank": int(rk), "vol": vol,
                    "share": round(fnum(it.get("trafficShare")), 3),
                    "bid": round(bid_ref, 2), "ad_impr_14d": int(ad_impr_map.get(kw, 0)),
                })
            if t3_cands:
                t3_cands.sort(key=lambda x: (x["rank"] > 24, -x["vol"], x["rank"]))
                top_t3 = t3_cands[:4]
                lead3 = top_t3[0]
                t3_str = "；".join(
                    f"「{x['keyword']}」(自然位#{x['rank']}, 月搜{x['vol']:,}, 广告位无/14d曝光{x['ad_impr_14d']}"
                    + (f", 参考CPC {sym}{x['bid']:.2f}" if x["bid"] > 0 else "") + ")"
                    for x in top_t3
                )
                prio_t3 = "🟡 P1" if (lead3["rank"] <= 24 and lead3["vol"] >= 3000 and t["dos"] >= 21.0) else "🟢 P2"
                cards.append({
                    "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
                    "owner": t["owner"], "priority": prio_t3, "prio_rank": 2 if prio_t3 == "🟡 P1" else 3,
                    "card_type": "机会词加投·自身自然词补投", "source_batch": "v3.6-B3(轨3)",
                    "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
                    "est_impact_usd": max(35.0, t["sales_7d"] * 0.15 * fx),
                    "trigger_evidence": f"【轨③·自身自然词曝光不足】反查主推 {ha} 发现{len(t3_cands)}个已有首页自然位但未建SP精准且几乎无广告曝光的词（已核对实时精准词库与产品属性，可售{t['dos']:.0f}d/净利{t['profit_rate_7d']*100:.1f}%达标）：{t3_str}",
                    "target_object": f"主推 {ha}｜新建/加入SP精准活动（词「{lead3['keyword']}」等{len(top_t3)}词）",
                    "single_action": f"自然相关性已获平台认可但缺乏广告推力→将上述 Top {len(top_t3)} 个已有自然位词加入【SP精准】活动补足首页付费曝光，助推自然位冲刺Top 10（单变量观察14天）",
                    "verify_kpi": f"14日内「{lead3['keyword']}」获得稳定精准曝光且自然位较当前#{lead3['rank']}进一步前移，CPA≤毛利",
                    "raw_terms": top_t3,
                })

        # ---------- CARD 3B: COMPETITOR-ANCHORED PRICING (0.80x / 0.60x + v3.5 SIZE/CARAT PARITY!) ----------
        our_price_raw = fnum(det.get("price"), 0.0)
        our_coupon = str(det.get("coupon") or "").strip()
        our_title = str(det.get("title") or t["live_title"])
        if our_price_raw <= 0 or not rel_list:
            continue
        our_eff_price = parse_coupon_discount(our_price_raw, our_coupon)
        our_pack, our_unit_kind = extract_pack_count(our_title)
        our_unit_price = round(our_eff_price / our_pack, 2)
        our_form, our_mat = detect_form_and_material(our_title)
        our_spec = dict(extract_spec_numbers(our_title))
        for sk_k, sk_v in (prof.get("hero_spec") or {}).items():
            if sk_k in ("carat_ctw", "size_mm", "gauge_g", "length_in") and sk_v:
                our_spec[sk_k] = sk_v
        cvr_p50 = map_cvr_p50(f"{t['short_name']} {our_title}", cvr_benches)

        # Strictly filter to TRUE direct same-form, same-material AND same-size/carat competitors!
        direct_comps = []
        for rc in rel_list:
            casin = str(rc.get("asin") or "").strip().upper()
            cb = str(rc.get("brand") or "").strip().lower()
            if cb in OWN_BRANDS:
                continue
            cp = fnum(rc.get("price"), 0.0)
            csales = int(fnum(rc.get("monthlySales"), 0))
            ctitle = str(rc.get("title") or "")
            is_pinned = casin in pinned_comps
            if cp <= 0 or (not is_pinned and csales < 30):
                continue
            cform, cmat = detect_form_and_material(ctitle)
            if not is_pinned:
                if cform != our_form:
                    continue
                if our_mat == "moissanite" and cmat != "moissanite":
                    continue
                if our_mat == "titanium" and cmat not in ("titanium", "silver925"):
                    continue
            cpack, _ = extract_pack_count(ctitle)
            c_unit = round(cp / cpack, 2)
            if not is_pinned and not (our_unit_price * 0.25 <= c_unit <= our_unit_price * 3.5):
                continue

            # v3.5 Physical Size / Carat / Length Parity Check (stops 1ctw vs 4ctw Halo stud mismatches!)
            c_spec = extract_spec_numbers(ctitle)
            if not is_pinned:
                our_ct, c_ct = our_spec.get("carat_ctw"), c_spec.get("carat_ctw")
                our_mm, c_mm = our_spec.get("size_mm"), c_spec.get("size_mm")
                our_in, c_in = our_spec.get("length_in"), c_spec.get("length_in")
                if our_ct and c_ct and abs(c_ct - our_ct) / max(our_ct, 0.1) > 0.30:
                    v35_stats["comp_rejected_carat_mismatch"] += 1
                    continue
                if our_mm and c_mm and abs(c_mm - our_mm) / max(our_mm, 1.0) > 0.25:
                    v35_stats["comp_rejected_mm_mismatch"] += 1
                    continue
                if our_in and c_in and abs(c_in - our_in) / max(our_in, 1.0) > 0.20:
                    v35_stats["comp_rejected_length_mismatch"] += 1
                    continue
                if our_mat == "moissanite" and our_ct and not c_ct and not (our_unit_price * 0.55 <= c_unit <= our_unit_price * 1.85):
                    v35_stats["comp_rejected_unverified_carat"] += 1
                    continue

            direct_comps.append({
                "asin": casin, "brand": rc.get("brand") or "", "is_pinned": is_pinned,
                "price": cp, "pack": cpack, "unit_price": c_unit,
                "rating": fnum(rc.get("rating"), 0.0), "reviews": int(fnum(rc.get("reviewCount"), 0)),
                "monthly_sales": csales, "title": ctitle[:70],
            })

        if len(direct_comps) < 2:
            # Still collect advantaged competitor for Track 1 even if only 1 size-matched direct competitor exists!
            if opp_gate_ok and direct_comps:
                adv_only1 = []
                for c in direct_comps:
                    if c["monthly_sales"] < (40 if mp != "US" else 80):
                        continue
                    adv_reasons = []
                    if our_unit_price > 0 and c["unit_price"] > 0 and our_unit_price <= c["unit_price"] * 0.85:
                        adv_reasons.append(f"单件价低{(1 - our_unit_price / c['unit_price'])*100:.0f}%")
                    if t["rating"] >= 4.3 and c["rating"] > 0 and t["rating"] >= c["rating"] + 0.2:
                        adv_reasons.append(f"评分高+{t['rating'] - c['rating']:.1f}★")
                    if our_pack > c["pack"] and our_unit_price <= c["unit_price"] * 0.90:
                        adv_reasons.append(f"多件装优势({our_pack}vs{c['pack']})")
                    if adv_reasons:
                        c_copy = dict(c)
                        c_copy["adv_label"] = " + ".join(adv_reasons)
                        adv_only1.append(c_copy)
                if adv_only1:
                    pending_t1_opp.append((t, adv_only1[:2], curr_by_kw, live_exact_set, prof, our_title, sym, fx))
            continue

        # Collect Track-1 advantaged direct competitors (same form + material + size/carat parity + verifiable price/rating/pack edge!)
        if opp_gate_ok:
            adv_comps = []
            for c in direct_comps:
                if c["monthly_sales"] < (40 if mp != "US" else 80):
                    continue
                adv_reasons = []
                if our_unit_price > 0 and c["unit_price"] > 0 and our_unit_price <= c["unit_price"] * 0.85:
                    adv_reasons.append(f"单件价低{(1 - our_unit_price / c['unit_price'])*100:.0f}%")
                if t["rating"] >= 4.3 and c["rating"] > 0 and t["rating"] >= c["rating"] + 0.2:
                    adv_reasons.append(f"评分高+{t['rating'] - c['rating']:.1f}★")
                if our_pack > c["pack"] and our_unit_price <= c["unit_price"] * 0.90:
                    adv_reasons.append(f"多件装优势({our_pack}vs{c['pack']})")
                if adv_reasons:
                    c_copy = dict(c)
                    c_copy["adv_label"] = " + ".join(adv_reasons)
                    adv_comps.append(c_copy)
            if adv_comps:
                adv_comps.sort(key=lambda x: (-int(x["is_pinned"]), -x["monthly_sales"]))
                pending_t1_opp.append((t, adv_comps[:2], curr_by_kw, live_exact_set, prof, our_title, sym, fx))

        direct_comps.sort(key=lambda x: (-int(x["is_pinned"]), -x["monthly_sales"]))
        top_comps = direct_comps[:5]
        spec_bits = []
        if our_spec.get("carat_ctw"):
            spec_bits.append(f"{our_spec['carat_ctw']}ctw")
        if our_spec.get("size_mm"):
            spec_bits.append(f"{our_spec['size_mm']}mm")
        if our_spec.get("length_in"):
            spec_bits.append(f"{our_spec['length_in']}in")
        spec_tag = f"（已按同规格{'/'.join(spec_bits)}对齐）" if spec_bits else ""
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

        # Branch 1: Overpriced vs 0.8x/0.6x anchor AND genuinely weak CVR (< 88% of category P50) -> Price Cut / Coupon
        # v3.7 Guard: Skip duplicate coupon suggestions if an active coupon is ALREADY running on this ASIN!
        has_active_coupon = bool(our_coupon) or bool(t.get("active_coupons"))
        if (not has_active_coupon) and our_unit_price > anchor_unit_cap * 1.05 and t["order_cvr_7d"] > 0 and t["order_cvr_7d"] < cvr_p50 * 0.88:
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
                "trigger_evidence": f"我方{sym}{our_eff_price:.2f}({our_pack}件={sym}{our_unit_price:.2f}/件, 达竞品{ratio_vs_comp*100:.0f}%) > {comp_label}{sym}{anchor_unit_cap:.2f}{spec_tag}，且CVR {t['order_cvr_7d']*100:.1f}%<类目P50({cvr_p50*100:.1f}%)｜对标竞品：{comp_brief}",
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
                    "trigger_evidence": f"我方到手单件价{sym}{our_unit_price:.2f}仅占竞品中位数({sym}{comp_unit_med:.2f}/件)的{ratio_vs_comp*100:.0f}%{spec_tag}，显著低于{comp_label}{sym}{anchor_unit_cap:.2f}；且CVR {t['order_cvr_7d']*100:.1f}%≥类目P50({cvr_p50*100:.1f}%)、可售{t['dos']:.0f}天≥30天｜对标竞品：{comp_brief}",
                    "target_object": f"主推 {ha}（当前标价{sym}{our_price_raw:.2f}）",
                    "single_action": f"存在安全提价空间→小步测试提价+{hike_pct*100:.1f}%至 {sym}{target_price:.2f}（提价后单件价{sym}{new_unit:.2f}仍≤{comp_label}{sym}{anchor_unit_cap:.2f}），冻结广告单变量观察7天",
                    "verify_kpi": f"7日内日均销量跌幅≤5%且净利率抬升约+{hike_pct*85:.1f}pp（预计月增利≈${monthly_gain_usd:.0f}）",
                })

    # ---- PASS 2 & 3: FETCH WEEKLY RANK-DROP ATTRIBUTION + TRACK-1 COMPETITOR OPPORTUNITY HARVESTING ----
    attr_kw_pairs = [(item[0]["marketplace"], item[1][0]["keyword"]) for item in pending_rank_drops]
    rcache, attr_charged = ensure_rank_attr_cache(attr_kw_pairs, force_refresh=args.refresh_ss)
    t1_comp_pairs = [(item[0]["marketplace"], c["asin"]) for item in pending_t1_opp for c in item[1]]
    ccache, comp_opp_charged = ensure_comp_opp_cache(t1_comp_pairs, force_refresh=args.refresh_ss)
    charged_now = (charged_now or 0) + attr_charged + comp_opp_charged

    # Emit v3.6 Track-1 Competitor High-Organic-Rank Gap Opportunity Cards
    for t, adv_comps, curr_by_kw, live_exact_set, prof, our_title, sym, fx in pending_t1_opp:
        sh, mp, pa, ha = t["shop_label"], t["marketplace"], t["parent_asin"], t["hero_asin"]
        excl_attrs = prof.get("excluded_attrs") or []
        prod_text = f"{t['short_name']} {our_title} {t['live_title']}"
        min_vol_t1 = 400 if mp != "US" else 1000
        kw_best = {}
        for comp in adv_comps:
            ck = f"{mp}|{comp['asin']}"
            for it in ccache.get("comp_kws", {}).get(ck) or []:
                kw = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
                if not kw or kw in live_exact_set:
                    continue
                if is_irrelevant_rank_kw(kw, prod_text, excluded_attrs=excl_attrs):
                    continue
                if not _has_topic_overlap(kw, prod_text) and kw not in curr_by_kw:
                    continue
                ma = (it.get("matchedAsins") or [{}])[0]
                c_rk = it.get("bestRank") or ma.get("rank")
                vol = int(fnum(it.get("searchVolume") or ma.get("searchVolume")))
                bid_ref = fnum(it.get("bid"), 0.0)
                if not c_rk or int(c_rk) > 24 or vol < min_vol_t1:
                    continue
                c_rk = int(c_rk)
                our_ci = curr_by_kw.get(kw)
                our_rk = our_ci["rank"] if our_ci else None
                # Skip if we ALREADY rank in Top 12 or ahead of competitor!
                if our_rk is not None and our_rk <= min(12, c_rk + 6):
                    continue
                prev = kw_best.get(kw)
                if prev is None or c_rk < prev["comp_rank"] or (c_rk == prev["comp_rank"] and vol > prev["vol"]):
                    kw_best[kw] = {
                        "keyword": kw, "vol": vol, "comp_asin": comp["asin"], "comp_brand": comp["brand"],
                        "comp_rank": c_rk, "comp_price": comp["price"], "comp_sales": comp["monthly_sales"],
                        "adv_label": comp["adv_label"], "our_rank": our_rk, "bid": round(bid_ref, 2),
                    }
        if not kw_best:
            continue
        t1_list = sorted(kw_best.values(), key=lambda x: (x["comp_rank"] > 12, -x["vol"], x["comp_rank"]))[:4]
        lead1 = t1_list[0]
        t1_str = "；".join(
            f"「{x['keyword']}」(月搜{x['vol']:,}, 竞品{x['comp_asin']}自然位#{x['comp_rank']}/我方{'#'+str(x['our_rank']) if x['our_rank'] else '无位'}, 我方优势:{x['adv_label']}"
            + (f", 参考CPC {sym}{x['bid']:.2f}" if x["bid"] > 0 else "") + ")"
            for x in t1_list
        )
        prio_t1 = "🟡 P1" if (lead1["vol"] >= 5000 and lead1["comp_rank"] <= 12 and t["dos"] >= 21.0) else "🟢 P2"
        cards.append({
            "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
            "owner": t["owner"], "priority": prio_t1, "prio_rank": 2 if prio_t1 == "🟡 P1" else 3,
            "card_type": "机会词加投·竞品高自然位反查", "source_batch": "v3.6-B3(轨1)",
            "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
            "est_impact_usd": max(40.0, t["sales_7d"] * 0.18 * fx),
            "trigger_evidence": f"【轨①·竞品高自然位抢流】反查我方具备显著优势的同规格竞品（{lead1['comp_asin']} 月销{lead1['comp_sales']:,}｜我方{lead1['adv_label']}），挖出{len(kw_best)}个竞品稳居首页前排而我方未投精准的高潜词：{t1_str}",
            "target_object": f"主推 {ha}｜对标竞品 {lead1['comp_asin']}｜新建SP精准词「{lead1['keyword']}」等{len(t1_list)}词",
            "single_action": f"借我方【{lead1['adv_label']}】差异化优势，将上述 Top {len(t1_list)} 个竞品高自然位词加入【SP精准】活动抢占首页流量（优先配图突出性价比/口碑优势，单变量测试14天）",
            "verify_kpi": f"14日内「{lead1['keyword']}」等竞品词出单跑通且CPA≤毛利，逐步切入自然首页",
            "raw_terms": t1_list,
        })

    for t, top_d, drops, det, tr_info, cvr_p50_t, sym, fx in pending_rank_drops:
        sh, pa, ha = t["shop_label"], t["parent_asin"], t["hero_asin"]
        def _fmt_drop(d):
            cr = "退出Top15月均词(请核对日级前台位)" if d["curr_rank"] is None else f"#{d['curr_rank']}(-{d['delta']}位)"
            return f"「{d['keyword']}」(月搜{d['vol']:,}, 近30d月均自然位 #{d['prev_rank']}→{cr})"
        d_str = "；".join(_fmt_drop(d) for d in top_d)
        diag = diagnose_rank_drop_root_cause(t, top_d, det, rcache, tr_info, cvr_p50_t, sym)
        severe = any((d["out_of_p1"] and not d.get("exited_top15")) or (d["curr_rank"] is not None and d["delta"] >= 15) for d in top_d) and (t["units_7d"] >= 25 or t["sales_7d"] >= 500)
        prio = "🔴 P0" if severe else "🟡 P1"
        ev_txt = (
            f"【衰退主因】{diag['verdict']}｜"
            f"【下滑词】{d_str}｜"
            f"【大词流量】{diag['traffic_line']}｜"
            f"【核心竞品定价】{diag['pricing_line']}｜"
            f"【强力新品监测】{diag['new_line']}｜"
            f"【自身诊断】{diag['internal_line']}"
        )
        cards.append({
            "shop_label": sh, "parent_asin": pa, "product_name": t["short_name"],
            "owner": t["owner"], "priority": prio, "prio_rank": 1 if prio == "🔴 P0" else 2,
            "card_type": "核心词自然位·排名下降预警", "source_batch": "v3.5.2-B3(归因)",
            "mission_stage": t["mission_stage"], "gate_summary": t["gate_summary"],
            "est_impact_usd": max(50.0, t["sales_7d"] * 0.20 * fx),
            "trigger_evidence": ev_txt,
            "target_object": f"主推 {ha}｜核心词「{top_d[0]['keyword']}」等{len(top_d)}词",
            "single_action": diag["action"],
            "verify_kpi": f"14日内「{top_d[0]['keyword']}」自然排名止跌回升（目标 ≤ #{max(1, top_d[0]['prev_rank'] + 3)}）且不盲烧高CPA",
            "raw_drops": top_d,
            "root_cause_attribution": diag["meta_summary"],
        })

    cards.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    rk_cnt = sum(1 for c in cards if c["card_type"].startswith("核心词自然位"))
    pr_down = sum(1 for c in cards if "降价" in c["card_type"])
    pr_up = sum(1 for c in cards if "提价" in c["card_type"])
    opp_t1 = sum(1 for c in cards if c["card_type"] == "机会词加投·竞品高自然位反查")
    opp_t3 = sum(1 for c in cards if c["card_type"] == "机会词加投·自身自然词补投")

    out = {
        "meta": {
            "version": "v3.6-Batch3 (4TrackOppT1T3+RankRootCauseAttribution+ProfileFilter+SizeParity)",
            "ss_mcp_quota_start": q_start,
            "ss_mcp_quota_end": q_end,
            "ss_mcp_charged": charged_now,
            "rank_attr_charged": attr_charged,
            "comp_opp_charged": comp_opp_charged,
            "rank_attr_keywords_analyzed": len(set(attr_kw_pairs)),
            "comp_opp_asins_analyzed": len(set(t1_comp_pairs)),
            "ss_cache_date": cache.get("refreshed_date", last_ref_str),
            "active_targets_scanned": len(targets),
            "v35_filter_stats": dict(v35_stats),
            "rank_drop_cards": rk_cnt,
            "opp_track1_comp_gap_cards": opp_t1,
            "opp_track3_own_organic_cards": opp_t3,
            "price_cut_coupon_cards": pr_down,
            "price_hike_cards": pr_up,
            "total_batch3_cards": len(cards),
            "elapsed_sec": round(time.time() - t0, 1),
        },
        "cards": cards,
    }
    json.dump(out, open(OUTPUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(out, open(OUTPUT_JSON_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n=== BATCH-3 DONE in {out['meta']['elapsed_sec']}s: {len(cards)} cards (自然位下降={rk_cnt}, 轨1竞品抢词={opp_t1}, 轨3自身自然词补投={opp_t3}, 锚定降价/券={pr_down}, 锚定提价={pr_up}) ===", flush=True)
    for c in cards[:10]:
        print(f"  [{c['card_type']}|{c['priority']}|{c['owner']}] {c['shop_label']}｜{c['product_name']} -> {c['trigger_evidence'][:140]}", flush=True)


if __name__ == "__main__":
    main()
