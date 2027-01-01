# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.2 — Fast Multi-Window (14d / 30d) Parent Metrics Puller
========================================================================
Pulls full 14-day (`WIN_14D`) and 30-day (`WIN_30D`) Sellfox parent-ASIN KPIs
(units, orders, sales, profit, profit_rate, ad_cost, ad_orders, cpa, tacos, cvr, nat_share)
strictly isolated to Lingxi's 8 whitelisted shops in ~8 seconds!
Saves `lingxi_multiwindow_metrics_latest.json` consumed by `workbench/data_builder.py`.
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
OUT_PATH = os.path.join(DATA_DIR, "lingxi_multiwindow_metrics_latest.json")

if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from run_lingxi_v33_batch1_cards import (
    ANCHOR_DATE,
    LINGXI_SHOPS,
    METRICS_PARENT_HIST,
    WIN_7D,
    WIN_14D,
    WIN_30D,
    extract_parent_asin,
    get_fm,
    get_fm_pct,
    pull_product_analyze,
)


def _extract_kpis(r_win):
    if not r_win:
        return None
    w_u = int(get_fm(r_win, "saleNum"))
    w_ord = int(get_fm(r_win, "orderNum"))
    w_sal = round(get_fm(r_win, "salePriceNet") or get_fm(r_win, "salePrice"), 2)
    w_pf = round(get_fm(r_win, "profitPrice"), 2)
    w_pr = round(get_fm_pct(r_win, "profitRate"), 4)
    w_ad = round(get_fm(r_win, "adTotalCost"), 2)
    w_aord = int(get_fm(r_win, "adOrderNum"))
    w_cpa = round(w_ad / w_aord, 2) if w_aord > 0 else (w_ad if w_ad > 0 else 0.0)
    w_tacos = round(w_ad / w_sal, 4) if w_sal > 0 else 0.0
    w_nord = int(get_fm(r_win, "naturalOrderNum")) or max(0, w_ord - w_aord)
    w_nshr = (
        round(get_fm_pct(r_win, "naturalOrderNumRate"), 4)
        if get_fm(r_win, "naturalOrderNumRate") > 0
        else (round(w_nord / w_ord, 4) if w_ord > 0 else 0.0)
    )
    w_cvr = round(get_fm_pct(r_win, "orderConversionRate"), 4)
    return {
        "units": w_u, "orders": w_ord, "sales": w_sal, "profit": w_pf,
        "profit_rate": w_pr, "ad_cost": w_ad, "ad_orders": w_aord,
        "cpa": w_cpa, "tacos": w_tacos, "cvr": w_cvr, "nat_share": w_nshr,
    }


def main():
    t0 = time.time()
    shop_ids = list(LINGXI_SHOPS.keys())
    with ThreadPoolExecutor(max_workers=2) as ex:
        f14 = ex.submit(pull_product_analyze, shop_ids, 2, WIN_14D[0], WIN_14D[1], METRICS_PARENT_HIST, 80, 4, "p14")
        f30 = ex.submit(pull_product_analyze, shop_ids, 2, WIN_30D[0], WIN_30D[1], METRICS_PARENT_HIST, 80, 4, "p30")
        p14_rows = f14.result()
        p30_rows = f30.result()

    out_14 = {}
    for r in p14_rows:
        sid = str(r.get("_queried_shop_id") or r.get("shopId") or "")
        sh = (LINGXI_SHOPS.get(sid) or {}).get("label")
        pa = extract_parent_asin(r)
        if sh and pa:
            out_14[f"{sh}|{pa}"] = _extract_kpis(r)

    out_30 = {}
    for r in p30_rows:
        sid = str(r.get("_queried_shop_id") or r.get("shopId") or "")
        sh = (LINGXI_SHOPS.get(sid) or {}).get("label")
        pa = extract_parent_asin(r)
        if sh and pa:
            out_30[f"{sh}|{pa}"] = _extract_kpis(r)

    doc = {
        "meta": {
            "anchor_date": ANCHOR_DATE,
            "win_7d": list(WIN_7D),
            "win_14d": list(WIN_14D),
            "win_30d": list(WIN_30D),
            "count_14d": len(out_14),
            "count_30d": len(out_30),
            "elapsed_sec": round(time.time() - t0, 2),
        },
        "m14": out_14,
        "m30": out_30,
    }
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    print(f"MULTIWINDOW_PULL_DONE in {time.time()-t0:.2f}s | 14d={len(out_14)} | 30d={len(out_30)} -> {OUT_PATH}", flush=True)
    sample = "48-US|B0DY1RN3CW"
    print(f"  Sample {sample} 14d={out_14.get(sample)}")
    print(f"  Sample {sample} 30d={out_30.get(sample)}")


if __name__ == "__main__":
    main()
