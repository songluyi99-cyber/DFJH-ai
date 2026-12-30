# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.4 — SellerSprite Traffic Trend & Seasonality Radar (`ss_mcp`)
Automatically fetches & caches:
  1) 36-month Amazon monthly `keyword_trend` (refreshed every 30 days, ~12 units/month) ->
     computes historical seasonality amplitude (peak/trough) and month-by-month index + next-month transition!
  2) Weekly `keyword_google_trend` (refreshed weekly on Mondays or when >=7d old, ~12 units/week, 0 Tue-Sun) ->
     detects sharp intra-month event-day spikes and post-holiday cliffs (Christmas, BFCM, Prime Day, Valentine's).

Used by:
  - Batch 1 / Batch 3 card generators (prevent off-season 20% bare coupon traps & post-peak aggressive scaling)
  - `verify_lingxi_v33_actions.py` (prevent post-event seasonal traffic drops from being misgraded as operator failure!)
"""
import argparse
import json
import os
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from ss_mcp_client import SellerSpriteMCPClient

CACHE_PATH = os.path.join(REPO_ROOT, "data", "lingxi_exclusive", "lingxi_v34_traffic_trend_cache.json")

# Representative US benchmark keyword per product sub-category (12 keywords cover all 56 Lingxi active listings!)
CATEGORY_KEYWORDS = {
    "moissanite_earrings": ("US", "moissanite earrings", "莫桑石耳钉/耳环"),
    "flatback_earrings": ("US", "flat back earrings", "平背/软骨钛耳钉"),
    "hoop_earrings": ("US", "huggie hoop earrings", "耳圈/半圈耳环"),
    "cross_necklace": ("US", "cross necklace for men", "十字架/男士项链"),
    "belly_ring": ("US", "belly button rings", "肚脐环"),
    "piercing_tool": ("US", "piercing taper", "抓球器/穿刺工具"),
    "wedding_sand": ("US", "sand ceremony set for wedding", "婚礼流沙画框(强季节)"),
    "baoding_balls": ("US", "baoding balls", "保定球/健身球"),
    "cat_bookends": ("US", "cat bookends", "猫咪书立/家居摆件"),
    "lifting_grips": ("US", "lifting grips", "健身助力带"),
    "shoe_insoles": ("US", "height increase insoles", "鞋垫"),
    "loofah_scrubber": ("US", "loofah back scrubber", "丝瓜络浴刷"),
    "storage_box": ("US", "clear storage bins", "透明收纳盒"),
}

FALLBACK_KEYWORDS = {
    "wedding_sand": "unity sand",
    "cat_bookends": "bookends",
    "loofah_scrubber": "back scrubber",
    "piercing_tool": "ear piercing kit",
    "storage_box": "plastic storage box",
}


def map_product_to_trend_cat(text):
    t = (text or "").lower()
    if any(k in t for k in ("流沙", "画框", "sand ceremony", "unity sand", "wedding", "d0001")):
        return "wedding_sand"
    if any(k in t for k in ("保定球", "健身球", "baoding", "h0001")):
        return "baoding_balls"
    if any(k in t for k in ("书立", "bookend", "d0005")):
        return "cat_bookends"
    if any(k in t for k in ("助力带", "lifting grip", "ef0002", "workout grip")):
        return "lifting_grips"
    if any(k in t for k in ("鞋垫", "insole", "b0003")):
        return "shoe_insoles"
    if any(k in t for k in ("丝瓜络", "loofah", "b0005")):
        return "loofah_scrubber"
    if any(k in t for k in ("收纳盒", "storage", "bc0001")):
        return "storage_box"
    if any(k in t for k in ("抓球", "穿刺辅助", "穿刺钳", "piercing tool", "grabber", "taper", "p0001", "e0018")):
        return "piercing_tool"
    if any(k in t for k in ("肚脐", "脐环", "belly", "navel")):
        return "belly_ring"
    if any(k in t for k in ("十字架", "古巴链", "项链", "necklace", "chain", "christopher", "chunky", "n001", "n002", "n004", "n008", "j0007")):
        return "cross_necklace"
    if any(k in t for k in ("平背", "平扣", "软骨", "穿刺耳钉", "flat back", "flatback", "labret", "titanium", "g23", "f136", "e0015", "e0017")):
        return "flatback_earrings"
    if any(k in t for k in ("耳圈", "半圈", "耳环套装", "hoop", "huggie", "e0004")):
        return "hoop_earrings"
    if any(k in t for k in ("莫桑", "moissanite", "耳钉", "stud", "earring", "e0001", "e0003", "e0005", "e0019", "e0027")):
        return "moissanite_earrings"
    return None


def detect_calendar_event(anchor_dt):
    """Detect Amazon major promotional/holiday surge or post-event cliff windows."""
    m, d = anchor_dt.month, anchor_dt.day
    md = (m, d)
    if (12, 24) <= md <= (12, 31) or (1, 1) <= md <= (1, 5):
        return "POST_EVENT_DROP", "🎄 圣诞节后流量回落期"
    if (11, 20) <= md <= (12, 23):
        return "UP_PEAK", "🔥 黑五网一~圣诞礼赠旺季"
    if (2, 1) <= md <= (2, 14):
        return "UP_PEAK", "💘 情人节礼赠旺季"
    if (2, 15) <= md <= (2, 22):
        return "POST_EVENT_DROP", "💘 情人节后流量回落期"
    if (5, 1) <= md <= (5, 11):
        return "UP_PEAK", "💐 母亲节礼赠旺季"
    if (5, 12) <= md <= (5, 19):
        return "POST_EVENT_DROP", "💐 母亲节后流量回落期"
    if (7, 8) <= md <= (7, 17):
        return "UP_PEAK", "⚡ Prime Day 大促旺季"
    if (7, 18) <= md <= (7, 25):
        return "POST_EVENT_DROP", "⚡ Prime Day 节后回落期"
    if (10, 6) <= md <= (10, 12):
        return "UP_PEAK", "⚡ 秋季大促旺季"
    if (10, 13) <= md <= (10, 19):
        return "POST_EVENT_DROP", "⚡ 秋季大促节后回落期"
    return "", ""


def _analyze_series(amz_series, ggl_series, anchor_dt):
    """Derive seasonality amplitude, current month index, Dec->Jan / MoM transition, and Google weekly slope."""
    by_month = defaultdict(list)
    valid_pts = []
    for pt in (amz_series or []):
        v = pt.get("value")
        ds = str(pt.get("date") or "")
        if v is not None and v > 0 and len(ds) >= 7:
            mo = int(ds[5:7])
            by_month[mo].append(float(v))
            valid_pts.append((ds, float(v)))

    month_avgs = {mo: statistics.mean(vs) for mo, vs in by_month.items() if vs}
    overall_avg = statistics.mean(month_avgs.values()) if month_avgs else 0.0
    amp = (max(month_avgs.values()) / min(month_avgs.values())) if (len(month_avgs) >= 6 and min(month_avgs.values()) > 0) else 1.0
    cur_mo = anchor_dt.month
    next_mo = 1 if cur_mo == 12 else cur_mo + 1
    prev_mo = 12 if cur_mo == 1 else cur_mo - 1

    cur_idx = (month_avgs[cur_mo] / overall_avg) if (overall_avg > 0 and cur_mo in month_avgs) else 1.0
    next_idx = (month_avgs[next_mo] / overall_avg) if (overall_avg > 0 and next_mo in month_avgs) else 1.0
    prev_idx = (month_avgs[prev_mo] / overall_avg) if (overall_avg > 0 and prev_mo in month_avgs) else 1.0
    next_trans_pct = ((next_idx - cur_idx) / cur_idx) if cur_idx > 0 else 0.0
    prev_trans_pct = ((cur_idx - prev_idx) / prev_idx) if prev_idx > 0 else 0.0

    # Latest available Amazon YoY
    yoy_pct = None
    if len(valid_pts) >= 13:
        last_v = valid_pts[-1][1]
        yoy_v = valid_pts[-13][1]
        if yoy_v > 0:
            yoy_pct = round((last_v - yoy_v) / yoy_v, 3)

    # Weekly Google Trends slope (last 2 pts vs prior 4 pts)
    g_vals = [float(p["value"]) for p in (ggl_series or []) if p.get("value") is not None]
    g_delta_pct = None
    if len(g_vals) >= 4:
        recent = statistics.mean(g_vals[-2:])
        prior = statistics.mean(g_vals[-6:-2]) if len(g_vals) >= 6 else statistics.mean(g_vals[:-2])
        if prior > 0:
            g_delta_pct = round((recent - prior) / prior, 3)

    return {
        "seasonal_amplitude": round(amp, 2),
        "is_strong_seasonal": amp >= 1.55,
        "curr_month_idx": round(cur_idx, 2),
        "next_month_trans_pct": round(next_trans_pct, 3),
        "prev_month_trans_pct": round(prev_trans_pct, 3),
        "yoy_growth_pct": yoy_pct,
        "google_recent_delta_pct": g_delta_pct,
        "latest_amz_month": valid_pts[-1][0] if valid_pts else "",
        "latest_amz_vol": int(valid_pts[-1][1]) if valid_pts else 0,
    }


def ensure_trend_cache(anchor_date=None, force_refresh=False):
    anchor_str = anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    anchor_dt = date.fromisoformat(anchor_str)
    cache = json.load(open(CACHE_PATH, encoding="utf-8")) if os.path.exists(CACHE_PATH) else {
        "amz_refreshed_date": "", "google_refreshed_date": "", "categories": {}
    }

    amz_ref = cache.get("amz_refreshed_date") or ""
    ggl_ref = cache.get("google_refreshed_date") or ""
    amz_age = (anchor_dt - date.fromisoformat(amz_ref)).days if amz_ref else 999
    ggl_age = (anchor_dt - date.fromisoformat(ggl_ref)).days if ggl_ref else 999

    ev_code, _ = detect_calendar_event(anchor_dt)
    need_amz = force_refresh or amz_age >= 30 or len(cache.get("categories") or {}) < len(CATEGORY_KEYWORDS)
    # Refresh weekly Google Trends on Mondays (or >=7d old or entering event cliff if >=4d old)
    need_ggl = force_refresh or (anchor_dt.weekday() == 0 and ggl_ref != anchor_str) or ggl_age >= 7 or (ev_code and ggl_age >= 4)

    if not need_amz and not need_ggl:
        return cache

    cli = SellerSpriteMCPClient("ss_mcp")
    start_q = cli.call_tool("quota_remaining", {}).get("remainingUnits")
    cats = cache.setdefault("categories", {})

    g_start = (anchor_dt - timedelta(days=90)).isoformat()
    for cid, (mp, kw, cn_label) in CATEGORY_KEYWORDS.items():
        rec = cats.setdefault(cid, {"marketplace": mp, "keyword": kw, "cn_label": cn_label})
        if need_amz or not rec.get("amz_series"):
            use_kw = kw
            r = cli.call_tool("keyword_trend", {
                "marketplace": mp, "keyword": use_kw,
                "metrics": ["searchVolume", "chainGrowth", "yearlyGrowth"],
            })
            sv = (r.get("series") or {}).get("searchVolume") if isinstance(r, dict) else None
            if not sv and cid in FALLBACK_KEYWORDS:
                use_kw = FALLBACK_KEYWORDS[cid]
                r = cli.call_tool("keyword_trend", {
                    "marketplace": mp, "keyword": use_kw,
                    "metrics": ["searchVolume", "chainGrowth", "yearlyGrowth"],
                })
                sv = (r.get("series") or {}).get("searchVolume") if isinstance(r, dict) else None
            rec["keyword_used"] = use_kw
            rec["amz_series"] = sv or []
        if need_ggl or not rec.get("google_series"):
            use_kw = rec.get("keyword_used") or kw
            rg = cli.call_tool("keyword_google_trend", {
                "marketplace": mp, "keyword": use_kw,
                "dateRange": {"startDate": g_start, "endDate": anchor_str},
            })
            rec["google_series"] = ((rg.get("series") or {}).get("interest") or []) if isinstance(rg, dict) else []

    if need_amz:
        cache["amz_refreshed_date"] = anchor_str
    if need_ggl:
        cache["google_refreshed_date"] = anchor_str
    end_q = cli.call_tool("quota_remaining", {}).get("remainingUnits")
    cache["last_charged"] = cli.total_charged
    cache["last_quota_end"] = end_q
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    json.dump(cache, open(CACHE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ss_traffic_trend refreshed (amz={need_amz}, ggl={need_ggl}) | quota {start_q}->{end_q} (charged={cli.total_charged})", flush=True)
    return cache


def get_product_trend(product_text, anchor_date=None, cache=None):
    """Return structured traffic trend & seasonality verdict for any Lingxi product."""
    anchor_str = anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    anchor_dt = date.fromisoformat(anchor_str)
    if cache is None:
        cache = json.load(open(CACHE_PATH, encoding="utf-8")) if os.path.exists(CACHE_PATH) else {"categories": {}}

    cid = map_product_to_trend_cat(product_text)
    ev_code, ev_label = detect_calendar_event(anchor_dt)
    if cid is None:
        # v3.7: Never mis-tag unrelated non-jewelry products (e.g. Baby Shower Games) as `moissanite earrings`!
        return {
            "category_id": "unmatched",
            "keyword": "",
            "cn_label": "未匹配细分品类",
            "regime": "STEADY",
            "is_downturn": False,
            "is_strong_seasonal": False,
            "expected_delta_pct": 0.0,
            "event_label": ev_label,
            "badge": f"➡️ 通用日历({ev_label})" if ev_label else "➡️ 未匹配细分品类趋势",
            "stats": {
                "seasonal_amplitude": 1.0, "is_strong_seasonal": False, "curr_month_idx": 1.0,
                "next_month_trans_pct": 0.0, "prev_month_trans_pct": 0.0,
                "yoy_growth_pct": None, "google_recent_delta_pct": None,
                "latest_amz_month": "", "latest_amz_vol": 0,
            },
        }
    rec = (cache.get("categories") or {}).get(cid) or {}
    stats = _analyze_series(rec.get("amz_series"), rec.get("google_series"), anchor_dt)

    # Determine unified traffic regime
    cur_idx = stats["curr_month_idx"]
    amp = stats["seasonal_amplitude"]
    next_tr = stats["next_month_trans_pct"]
    prev_tr = stats["prev_month_trans_pct"]
    g_del = stats["google_recent_delta_pct"]

    regime = "STEADY"
    expected_delta_pct = 0.0
    reasons = []

    if cur_idx <= 0.80:
        regime = "OFF_SEASON"
        expected_delta_pct = min(-0.15, cur_idx - 1.0)
        reasons.append(f"历史{anchor_dt.month}月淡季(指数{cur_idx:.2f}×, 峰谷{amp:.1f}×)")
    elif ev_code == "POST_EVENT_DROP":
        regime = "POST_EVENT_DROP"
        raw_tr = next_tr if anchor_dt.month == 12 else prev_tr
        expected_delta_pct = min(-0.12, raw_tr)
        reasons.append(f"{ev_label}(历史换月搜量{raw_tr*100:+.0f}%)")
    elif ev_code == "UP_PEAK" and (cur_idx >= 1.15 or (g_del is not None and g_del >= 0.15)):
        regime = "UP_PEAK"
        expected_delta_pct = max(0.15, cur_idx - 1.0)
        reasons.append(f"{ev_label}(月指数{cur_idx:.2f}×)")
    elif cur_idx >= 1.25:
        regime = "UP_PEAK"
        expected_delta_pct = cur_idx - 1.0
        reasons.append(f"历史{anchor_dt.month}月旺季(指数{cur_idx:.2f}×)")
    elif g_del is not None and g_del <= -0.18:
        regime = "POST_EVENT_DROP"
        expected_delta_pct = g_del
        reasons.append(f"Google近期热度下行{g_del*100:+.0f}%")

    if not reasons:
        if ev_label:
            reasons.append(f"{ev_label}·月指数{cur_idx:.2f}×")
        else:
            reasons.append(f"大盘平稳(月指数{cur_idx:.2f}×, 峰谷{amp:.1f}×)")
    if stats["is_strong_seasonal"] and "强季节" not in "".join(reasons):
        reasons.append(f"强季节品({amp:.1f}×)")

    icon = {"OFF_SEASON": "❄️", "POST_EVENT_DROP": "📉", "UP_PEAK": "🔥", "STEADY": "➡️"}[regime]
    kw_used = rec.get("keyword_used") or rec.get("keyword") or cid
    badge = f"{icon} 卖家精灵趋势[{kw_used}]：{'｜'.join(reasons)}"

    return {
        "category_id": cid,
        "keyword": kw_used,
        "cn_label": rec.get("cn_label", cid),
        "regime": regime,
        "is_downturn": regime in ("OFF_SEASON", "POST_EVENT_DROP"),
        "is_strong_seasonal": stats["is_strong_seasonal"],
        "expected_delta_pct": round(expected_delta_pct, 3),
        "event_label": ev_label,
        "badge": badge,
        "stats": stats,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="Force refresh SellerSprite traffic trend cache.")
    ap.add_argument("--anchor-date", default="", help="Override YYYY-MM-DD anchor date.")
    args = ap.parse_args()
    anchor = args.anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    cache = ensure_trend_cache(anchor_date=anchor, force_refresh=args.refresh)
    print(f"=== LINGXI v3.4 SELLERSPRITE TRAFFIC TREND RADAR ({anchor}) ===", flush=True)
    for cid, (_, _, cn) in CATEGORY_KEYWORDS.items():
        tr = get_product_trend(cn, anchor_date=anchor, cache=cache)
        print(f"  [{tr['regime']:15s}] {cn:18s} | {tr['badge']} | amz_vol={tr['stats']['latest_amz_vol']:,} | yoy={tr['stats']['yoy_growth_pct']} | ggl={tr['stats']['google_recent_delta_pct']}")


if __name__ == "__main__":
    main()
