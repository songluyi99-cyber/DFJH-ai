# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) 21-EU vs US Full-Catalog 7-Dimension Parity Audit
Anchor: 2026-12-30 | Mature 7d: 2026-12-22 ~ 2026-12-28 | Mature 30d: 2026-11-29 ~ 2026-12-28
Strictly Read-Only | Strictly Lingxi 8 Whitelisted Shops ONLY.

Pulls & cross-joins:
  1) Sellfox 30d + 7d full-catalog parent performance across ALL 3 US shops + ALL 5 EU shops
  2) Sellfox live online product child matrices across ALL 8 shops (variant richness, active/OOS, BuyBox, prices, titles)
  3) Sellfox live SP + SB campaign inventory & role structure per parent ASIN (ad completeness)
  4) Today's Batch-1 2026-12-30 snapshot + EFN phantom stock alerts
  5) SellerSprite `ss_mcp` live `asin_detail` (browse node / categoryPath / BSR / LQS / localized title & bullets / variationList / rating & reviewCount / coupon) across US, DE, UK, FR, ES, IT
  6) SellerSprite `ss_mcp` live `asin_review_list` (1-3 star reviews) on flagship P0001 (DE/UK vs US) + worst-rated EU listings
"""
import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date, timedelta

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from ss_mcp_client import SellerSpriteMCPClient

DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
MCP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json")
CONTRACTS_PATH = os.path.join(DATA_DIR, "sellfox_contracts_v33.json")
OUT_JSON = os.path.join(DATA_DIR, "lingxi_21eu_vs_us_parity_audit_20261230.json")

LINGXI_SHOPS = {
    "56706": {"label": "48-US", "region": "US", "mp": "US", "currency": "USD", "fx": 1.0},
    "49440": {"label": "28-US", "region": "US", "mp": "US", "currency": "USD", "fx": 1.0},
    "56580": {"label": "29-US", "region": "US", "mp": "US", "currency": "USD", "fx": 1.0},
    "57143": {"label": "21-EU-DE", "region": "EU", "mp": "DE", "currency": "EUR", "fx": 1.08},
    "57140": {"label": "21-EU-UK", "region": "EU", "mp": "UK", "currency": "GBP", "fx": 1.27},
    "57141": {"label": "21-EU-FR", "region": "EU", "mp": "FR", "currency": "EUR", "fx": 1.08},
    "57139": {"label": "21-EU-ES", "region": "EU", "mp": "ES", "currency": "EUR", "fx": 1.08},
    "57142": {"label": "21-EU-IT", "region": "EU", "mp": "IT", "currency": "EUR", "fx": 1.08},
}
ALLOWED_SHOP_IDS = set(LINGXI_SHOPS.keys())

WIN_7D = ("2026-12-22", "2026-12-28")
WIN_30D = ("2026-11-29", "2026-12-28")

cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8"))["mcpServers"]["sellfox-lingxi"]
SF_URL = cfg.get("serverUrl") or cfg.get("url")
SF_HDR = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
SF_HDR.update(cfg["headers"])
CONTRACTS = json.load(open(CONTRACTS_PATH, encoding="utf-8")) if os.path.exists(CONTRACTS_PATH) else {}


def fnum(v, d=0.0):
    if v is None or v == "" or v == "--" or v == "-":
        return d
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def _sf_raw(name, arguments):
    pay = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    req = urllib.request.Request(SF_URL, data=json.dumps(pay).encode("utf-8"), headers=SF_HDR, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8")
    for ln in raw.splitlines():
        if ln.startswith("data:"):
            obj = json.loads(ln[5:].strip())
            txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
            return json.loads(txt) if txt else obj
    obj = json.loads(raw)
    txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
    return json.loads(txt) if txt else obj


def get_cv(tool_id, force=False):
    if not force and tool_id in CONTRACTS and CONTRACTS[tool_id].get("contract_version"):
        return CONTRACTS[tool_id]["contract_version"]
    time.sleep(0.28)
    res = _sf_raw("sf_describe", {"tool_ids": [tool_id], "detail": False})
    for t in res.get("tools") or []:
        if t.get("tool_id") == tool_id:
            CONTRACTS[tool_id] = t
            json.dump(CONTRACTS, open(CONTRACTS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return t["contract_version"]
    raise RuntimeError(f"No contract for {tool_id}")


def sf_exec(tool_id, params, options=None):
    for k in ("shop_id",):
        if k in params and params[k] is not None:
            assert str(params[k]) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {params[k]}"
    for k in ("shop_id_list", "shop_ids"):
        if k in params and params[k] is not None:
            for sid in params[k]:
                assert str(sid) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {sid}"
    cv = get_cv(tool_id)
    for att in range(3):
        time.sleep(0.29)
        args = {"tool_id": tool_id, "contract_version": cv, "params": params}
        if options is not None:
            args["options"] = options
        res = _sf_raw("sf_execute", args)
        if res.get("error_code") == "CONTRACT_VERSION_MISMATCH":
            cv = get_cv(tool_id, force=True)
            continue
        if res.get("status") == "failed" and res.get("retryable") and att < 2:
            time.sleep(0.8)
            continue
        return res
    return res


def get_fm(row, key, default=0.0):
    cell = (row.get("fieldsMap") or {}).get(key)
    return fnum(cell.get("currValue"), default) if isinstance(cell, dict) else default


def get_fm_pct(row, key, default=0.0):
    cell = (row.get("fieldsMap") or {}).get(key)
    if not isinstance(cell, dict):
        return default
    raw = str(cell.get("currValue") or "")
    v = fnum(raw, default)
    return v / 100.0 if ("%" in raw or abs(v) > 1.5) else v


def extract_pa(row):
    return str(row.get("parentAsin") or (row.get("asinList") or [""])[0] or row.get("asin") or "").strip()


def pull_parent_analyze(shop_ids, start_date, end_date):
    metrics = [
        "openDate", "saleNum", "salePriceNet", "orderNum", "profitPrice", "profitRate", "avgProfit",
        "adTotalCost", "adCostSp", "adCostSb", "adCostSbv", "adTotalSale", "adOrderNum",
        "adOrderNumDirectTotal", "adClicks", "acos", "acoas",
        "naturalOrderNum", "naturalOrderNumRate", "sessions", "orderConversionRate",
        "naturalConversionRate", "adConversionRate",
        "available", "inTransit", "inboundShipped", "inboundReceiving",
        "returnSaleNumFba", "returnRateFba", "unsellableReturnNum", "rating", "ratingCount"
    ]
    modules = [
        "PRODUCT_INFO", "PROFIT_INFO", "SALE_INFO", "INVENTORY_INFO",
        "FBA_INVENTORY_INFO", "PERFORMANCE_INFO", "SESSION_PERFORMANCE_INFO",
        "REVIEW_PERFORMANCE_INFO", "SALE_PERFORMANCE_INFO", "AD_INFO"
    ]
    opts = {"pagination": "normalized", "product_analysis": {"metrics": metrics}}
    out = {}
    for sid in shop_ids:
        for p in range(1, 10):
            res = sf_exec("get_product_analyze_list", {
                "shop_id_list": [sid], "dim_type": 2, "sub_type": 0, "merge_asin": False,
                "start_date": start_date, "end_date": end_date,
                "page_no": p, "page_size": 80, "field_modules": modules
            }, options=opts)
            rows = (res.get("data") or {}).get("rows") or []
            for r in rows:
                pa = extract_pa(r)
                if not pa:
                    continue
                sh = LINGXI_SHOPS[sid]
                u = int(get_fm(r, "saleNum"))
                s_net = round(get_fm(r, "salePriceNet"), 2)
                pf = round(get_fm(r, "profitPrice"), 2)
                ad_c = round(get_fm(r, "adTotalCost"), 2)
                ad_s = round(get_fm(r, "adTotalSale"), 2)
                avail = int(get_fm(r, "available"))
                trans = int(get_fm(r, "inTransit")) + int(get_fm(r, "inboundShipped")) + int(get_fm(r, "inboundReceiving"))
                out[(sid, pa)] = {
                    "shop_id": sid, "shop_label": sh["label"], "region": sh["region"],
                    "mp": sh["mp"], "currency": sh["currency"], "fx": sh["fx"],
                    "parent_asin": pa,
                    "title": str(r.get("itemName") or r.get("title") or "").strip(),
                    "units": u, "sales_net": s_net, "sales_usd": round(s_net * sh["fx"], 2),
                    "profit": pf, "profit_usd": round(pf * sh["fx"], 2),
                    "profit_rate": round(get_fm_pct(r, "profitRate"), 4),
                    "ad_cost": ad_c, "ad_cost_usd": round(ad_c * sh["fx"], 2),
                    "ad_cost_sp": round(get_fm(r, "adCostSp"), 2),
                    "ad_cost_sb": round(get_fm(r, "adCostSb") + get_fm(r, "adCostSbv"), 2),
                    "ad_sales": ad_s, "ad_orders": int(get_fm(r, "adOrderNum")),
                    "ad_orders_direct": int(get_fm(r, "adOrderNumDirectTotal")),
                    "ad_clicks": int(get_fm(r, "adClicks")),
                    "acos": round(get_fm_pct(r, "acos"), 4),
                    "tacos": round(get_fm_pct(r, "acoas"), 4),
                    "nat_orders": int(get_fm(r, "naturalOrderNum")),
                    "nat_share": round(get_fm_pct(r, "naturalOrderNumRate"), 4),
                    "sessions": int(get_fm(r, "sessions")),
                    "cvr": round(get_fm_pct(r, "orderConversionRate"), 4),
                    "nat_cvr": round(get_fm_pct(r, "naturalConversionRate"), 4),
                    "ad_cvr": round(get_fm_pct(r, "adConversionRate"), 4),
                    "available": avail, "in_transit": trans,
                    "ret_units": int(get_fm(r, "returnSaleNumFba")),
                    "ret_rate": round(get_fm_pct(r, "returnRateFba"), 4),
                    "unsell_ret": int(get_fm(r, "unsellableReturnNum")),
                    "rating": round(get_fm(r, "rating"), 2),
                    "rating_count": int(get_fm(r, "ratingCount")),
                }
            if len(rows) < 80 or p >= int((res.get("data") or {}).get("total_pages") or 1):
                break
    return out


def pull_all_eu_online_products():
    """Pull ALL online child listings across all 5 EU shops so no EU listing (incl. FR/ES/IT) is missed."""
    fields = [
        "shopId", "asin", "parentAsin", "sku", "title", "variationChildStr",
        "standardPrice", "listingPrice", "salePrices", "currency",
        "buyBoxWinner", "onlineStatus", "switchFulfillmentTo",
        "fbaFees", "referralFee", "totalFee", "feeCurrency", "itemDimensions",
        "rating", "ratingCount", "commoditySku", "inventoryManage", "bsrRank"
    ]
    out = []
    for sid in ("57143", "57140", "57141", "57139", "57142"):
        for p in range(1, 20):
            res = sf_exec("get_online_product_page_list", {
                "shop_id_list": [sid], "page_no": p, "page_size": 100
            }, options={"fields": fields})
            if res.get("status") != "complete":
                print(f"  WARN online sid={sid} p={p}: {res.get('error_code')} {res.get('message')}", flush=True)
                break
            rows = (res.get("data") or {}).get("rows") or []
            for r in rows:
                im = r.get("inventoryManage") or {}
                out.append({
                    "shop_id": sid,
                    "shop_label": LINGXI_SHOPS[sid]["label"],
                    "mp": LINGXI_SHOPS[sid]["mp"],
                    "parentAsin": str(r.get("parentAsin") or "").strip(),
                    "asin": str(r.get("asin") or "").strip(),
                    "sku": str(r.get("sku") or r.get("sellerSku") or "").strip(),
                    "commoditySku": str(r.get("commoditySku") or "").strip(),
                    "title": str(r.get("title") or r.get("itemName") or "").strip(),
                    "variation": str(r.get("variationChildStr") or "").strip(),
                    "onlineStatus": str(r.get("onlineStatus") or "").strip(),
                    "listingPrice": fnum(r.get("listingPrice") or r.get("standardPrice")),
                    "fbaFees": fnum(r.get("fbaFees")),
                    "bsrRank": r.get("bsrRank"),
                    "rating": fnum(r.get("rating")),
                    "ratingCount": int(fnum(r.get("ratingCount"))),
                    "buyBoxWinner": r.get("buyBoxWinner"),
                    "available": int(fnum(im.get("available"))),
                    "inTransit": int(fnum(im.get("inTransit"))) + int(fnum(im.get("inboundShipped"))) + int(fnum(im.get("inboundReceiving"))),
                })
            if len(rows) < 100 or p >= int((res.get("data") or {}).get("total_pages") or 1):
                break
    return out


def pull_eu_negative_reviews():
    """Pull real Seller Central 1-3 star reviews across all 5 EU shops (last 90d) via Sellfox."""
    out = []
    for p in range(1, 8):
        res = sf_exec("get_review_detail_page_list", {
            "shop_id_list": ["57143", "57140", "57141", "57139", "57142"],
            "star_list": [1, 2, 3],
            "date_type": 1,
            "start_date": "2026-10-01",
            "end_date": "2026-12-30",
            "page_no": p, "page_size": 50
        })
        if res.get("status") != "complete":
            print(f"  WARN eu_reviews p={p}: {res.get('error_code')} {res.get('message')}", flush=True)
            break
        rows = (res.get("data") or {}).get("rows") or []
        out.extend(rows)
        if len(rows) < 50 or p >= int((res.get("data") or {}).get("total_pages") or 1):
            break
    return out


def pull_child_30d_for_p0001():
    """Pull 30d child-level performance for P0001 flagship across US (48-US) and EU (DE/UK/FR/ES/IT)."""
    metrics = ["saleNum", "salePriceNet", "profitPrice", "profitRate", "adTotalCost", "adOrderNum", "available", "inTransit", "inboundShipped", "inboundReceiving", "returnSaleNumFba", "returnRateFba", "rating", "ratingCount"]
    modules = ["PRODUCT_INFO", "PROFIT_INFO", "SALE_INFO", "INVENTORY_INFO", "FBA_INVENTORY_INFO", "REVIEW_PERFORMANCE_INFO", "AD_INFO"]
    opts = {"pagination": "normalized", "product_analysis": {"metrics": metrics}}
    targets = [
        ("56706", "B0DY1RN3CW"), ("56706", "B0FSXQJ9C7"),
        ("57143", "B0HBC6JHZT"), ("57140", "B0HBVH6BQK"),
        ("57141", "B0FV3675Q6"), ("57139", "B0G4M4SX2W"), ("57142", "B0G4MCK37D"),
    ]
    rows_out = []
    for sid, pa in targets:
        res = sf_exec("get_product_analyze_list", {
            "shop_id_list": [sid], "dim_type": 1, "sub_type": 0, "merge_asin": False,
            "start_date": WIN_30D[0], "end_date": WIN_30D[1],
            "search_type": "parentAsin", "search_contents": [pa],
            "page_no": 1, "page_size": 80, "field_modules": modules
        }, options=opts)
        rows = (res.get("data") or {}).get("rows") or []
        if not rows:
            res = sf_exec("get_product_analyze_list", {
                "shop_id_list": [sid], "dim_type": 1, "sub_type": 0, "merge_asin": False,
                "start_date": WIN_30D[0], "end_date": WIN_30D[1],
                "search_type": "asin", "search_contents": [pa],
                "page_no": 1, "page_size": 80, "field_modules": modules
            }, options=opts)
            rows = (res.get("data") or {}).get("rows") or []
        for r in rows:
            sh = LINGXI_SHOPS[sid]
            rows_out.append({
                "shop_id": sid, "shop_label": sh["label"], "currency": sh["currency"], "fx": sh["fx"],
                "parent_asin": pa, "asin": str((r.get("asinList") or [r.get("asin") or ""])[0]).strip(),
                "title": str(r.get("itemName") or r.get("title") or "").strip()[:90],
                "units_30d": int(get_fm(r, "saleNum")),
                "sales_30d": round(get_fm(r, "salePriceNet"), 2),
                "profit_30d": round(get_fm(r, "profitPrice"), 2),
                "profit_rate_30d": round(get_fm_pct(r, "profitRate"), 4),
                "ad_cost_30d": round(get_fm(r, "adTotalCost"), 2),
                "ad_orders_30d": int(get_fm(r, "adOrderNum")),
                "available": int(get_fm(r, "available")),
                "in_transit": int(get_fm(r, "inTransit")) + int(get_fm(r, "inboundShipped")) + int(get_fm(r, "inboundReceiving")),
                "ret_units_30d": int(get_fm(r, "returnSaleNumFba")),
                "ret_rate_30d": round(get_fm_pct(r, "returnRateFba"), 4),
                "rating": round(get_fm(r, "rating"), 2),
                "rating_count": int(get_fm(r, "ratingCount")),
            })
    return rows_out


def pull_sb_campaigns():
    """Pull enabled SB campaigns across all 8 shops to audit SB coverage gap (US vs EU)."""
    out = []
    for sid in ALLOWED_SHOP_IDS:
        try:
            res = sf_exec("get_sb_campaign_list", {"shop_id": sid, "state": "enabled", "page_size": 200})
            rows = (res.get("data") or {}).get("rows") or []
            for r in rows:
                r["_shop_id"] = sid
                r["_shop_label"] = LINGXI_SHOPS[sid]["label"]
                out.append(r)
        except Exception as e:
            print(f"  WARN SB sid={sid}: {e}", flush=True)
    return out


def classify_sp_role(name, targeting_type=""):
    n = (name or "").lower()
    tt = (targeting_type or "").lower()
    if "自动" in n or "auto" in n or tt == "auto":
        if any(k in n for k in ("低价", "捡漏", "low", "0.1", "0.15", "0.2")):
            return "SP低价捡漏"
        return "SP自动"
    if any(k in n for k in ("精准", "exact", "核心词", "四黄", "单关键词", "卡位")):
        return "SP精准"
    if any(k in n for k in ("广泛", "broad", "拓词")):
        return "SP广泛"
    if any(k in n for k in ("词组", "phrase")):
        return "SP词组"
    if any(k in n for k in ("定投", "商品", "asin", "竞品", "类目", "category", "pat")):
        return "SP商品/类目定投"
    return "SP手动其他"


def main():
    t0 = time.time()
    print("=== LINGXI 21-EU vs US FULL-CATALOG 7-DIM PARITY AUDIT (2026-12-30) ===", flush=True)

    # 1. Pull full 30d & 7d parent performance across ALL 8 Lingxi shops
    all_sids = list(LINGXI_SHOPS.keys())
    print("[1/5] Pulling 30d (11-29~12-28) & 7d (12-22~12-28) parent metrics across 8 Lingxi shops...", flush=True)
    p30 = pull_parent_analyze(all_sids, WIN_30D[0], WIN_30D[1])
    p7 = pull_parent_analyze(all_sids, WIN_7D[0], WIN_7D[1])
    print(f"  30d parents={len(p30)} | 7d parents={len(p7)}", flush=True)

    # 2. Pull ALL EU online child listings + load US online products from today's fresh cache
    print("[2/5] Pulling ALL 21-EU 5-site online products & loading US online products...", flush=True)
    eu_online = pull_all_eu_online_products()
    op_cache = json.load(open(os.path.join(DATA_DIR, "lingxi_v33_online_products_latest.json"), encoding="utf-8"))
    us_online = [r for r in (op_cache.get("rows") or []) if str(r.get("shop_label") or "").endswith("-US")]
    print(f"  EU online child rows={len(eu_online)} | US online child rows={len(us_online)}", flush=True)

    # Build child-to-parent and parent-matrix summaries across all 8 shops
    child_to_parent = {}
    parent_matrix = defaultdict(lambda: {
        "total_children": 0, "active_children": 0, "instock_children": 0, "oos_children": 0,
        "bb_lost_instock": 0, "total_avail": 0, "total_transit": 0,
        "prices": [], "fba_fees": [], "children": []
    })
    def _ingest_online(rows, is_eu):
        for r in rows:
            sid = str(r.get("shop_id") or "")
            if not sid:
                lbl = str(r.get("shop_label") or "")
                sid = next((k for k, v in LINGXI_SHOPS.items() if v["label"] == lbl), "")
            if not sid:
                continue
            pa = str(r.get("parentAsin") or "").strip()
            ca = str(r.get("asin") or "").strip()
            if not pa:
                pa = ca
            if not ca:
                continue
            child_to_parent[(sid, ca)] = pa
            im = r.get("inventoryManage") or {}
            avail = int(r["available"]) if is_eu else int(fnum(im.get("available")))
            trans = int(r["inTransit"]) if is_eu else (int(fnum(im.get("inTransit"))) + int(fnum(im.get("inboundShipped"))) + int(fnum(im.get("inboundReceiving"))))
            st = str(r.get("onlineStatus") or "").strip()
            bb = r.get("buyBoxWinner")
            pr = fnum(r.get("listingPrice"))
            ff = fnum(r.get("fbaFees"))
            m = parent_matrix[(sid, pa)]
            m["total_children"] += 1
            if st.lower() == "active":
                m["active_children"] += 1
            if avail > 0:
                m["instock_children"] += 1
                if bb is False:
                    m["bb_lost_instock"] += 1
            else:
                m["oos_children"] += 1
            m["total_avail"] += avail
            m["total_transit"] += trans
            if pr > 0:
                m["prices"].append(pr)
            if ff > 0:
                m["fba_fees"].append(ff)
            m["children"].append({
                "asin": ca, "sku": r.get("sku", ""), "variation": r.get("variation") or r.get("variationChildStr") or "",
                "status": st, "buyBox": bb, "price": pr, "fbaFees": ff,
                "available": avail, "inTransit": trans, "title": str(r.get("title") or "")[:120],
            })

    _ingest_online(eu_online, True)
    _ingest_online(us_online, False)

    # 3. Map SP + SB campaign completeness per (shop_id, parent_asin)
    print("[3/5] Computing SP + SB ad structure completeness across all 8 shops...", flush=True)
    sp_meta = json.load(open(os.path.join(DATA_DIR, "lingxi_v35_b2_sp_meta_cache_20261230.json"), encoding="utf-8"))
    enabled_camps = sp_meta.get("enabled_camps") or {}
    sp_ads = sp_meta.get("sp_ads") or []
    sb_camps = pull_sb_campaigns()
    print(f"  SP enabled_camps={len(enabled_camps)} | sp_ads={len(sp_ads)} | SB enabled={len(sb_camps)}", flush=True)

    ad_struct = defaultdict(lambda: {
        "sp_camp_ids": set(), "sp_roles": Counter(), "sp_budget_sum": 0.0,
        "promoted_children": set(), "promoted_oos_children": set(), "camp_names": []
    })
    child_avail_lookup = {}
    for (sid, pa), m in parent_matrix.items():
        for ch in m["children"]:
            child_avail_lookup[(sid, ch["asin"])] = ch["available"]

    # Map camp_id -> camp info
    camp_info = {}
    for k, v in enabled_camps.items():
        # key format may be "sid|cid" or cid
        if isinstance(v, dict):
            sid = str(v.get("_shop_id") or v.get("shopId") or (k.split("|")[0] if "|" in str(k) else ""))
            cid = str(v.get("campaignId") or v.get("id") or (k.split("|")[1] if "|" in str(k) else k))
            camp_info[(sid, cid)] = v

    for a in sp_ads:
        if str(a.get("state") or "").lower() != "enabled":
            continue
        sid = str(a.get("_shop_id") or a.get("shopId") or "")
        cid = str(a.get("campaignId") or "")
        ca = str(a.get("asin") or "").strip()
        if not sid or not ca or sid not in ALLOWED_SHOP_IDS:
            continue
        pa = child_to_parent.get((sid, ca))
        if not pa:
            continue
        cinf = camp_info.get((sid, cid))
        if not cinf:
            continue
        st = ad_struct[(sid, pa)]
        st["promoted_children"].add(ca)
        if child_avail_lookup.get((sid, ca), -1) == 0:
            st["promoted_oos_children"].add(ca)
        if cid not in st["sp_camp_ids"]:
            st["sp_camp_ids"].add(cid)
            cname = str(cinf.get("name") or cinf.get("campaignName") or "")
            tt = str(cinf.get("targetingType") or "")
            role = classify_sp_role(cname, tt)
            st["sp_roles"][role] += 1
            st["sp_budget_sum"] += fnum(cinf.get("dailyBudget") or cinf.get("budget"))
            st["camp_names"].append({"id": cid, "name": cname, "role": role, "budget": fnum(cinf.get("dailyBudget") or cinf.get("budget"))})

    sb_by_shop = Counter(r["_shop_label"] for r in sb_camps)

    # 4. Pull SellerSprite `ss_mcp` live `asin_detail` (Browse Nodes, BSR, LQS, Titles, Bullets, Reviews, Coupons)
    print("[4/5] Pulling SellerSprite ss_mcp asin_detail (Browse Nodes, BSR, LQS, Reviews, Titles) across US + EU 5 sites...", flush=True)
    b1 = json.load(open(os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_20261230.json"), encoding="utf-8"))
    b1_snaps = {(s["shop_label"], s["parent_asin"]): s for s in (b1.get("asin_gate_snapshots") or [])}

    # Build marketplace -> hero ASINs to query via ss_mcp (keep batch calls super lean!)
    ss_targets = defaultdict(set)
    # Include all 20 EU core hero ASINs + all active EU 30d parents' top in-stock child + US top 20 parents' hero ASINs
    for (sid, pa), rec in p30.items():
        sh = LINGXI_SHOPS[sid]
        if sh["region"] == "EU" and (rec["units"] >= 5 or rec["sales_usd"] >= 50 or (sh["label"], pa) in b1_snaps):
            snap = b1_snaps.get((sh["label"], pa)) or {}
            ha = snap.get("hero_asin")
            if not ha:
                ch_list = parent_matrix[(sid, pa)]["children"]
                if ch_list:
                    ch_list_s = sorted(ch_list, key=lambda x: (-x["available"], x["asin"]))
                    ha = ch_list_s[0]["asin"]
                else:
                    ha = pa
            ss_targets[sh["mp"]].add(ha)
        elif sh["region"] == "US" and (rec["sales_usd"] >= 2000 or (sh["label"], pa) in b1_snaps):
            snap = b1_snaps.get((sh["label"], pa)) or {}
            ha = snap.get("hero_asin")
            if not ha:
                ch_list = parent_matrix[(sid, pa)]["children"]
                if ch_list:
                    ha = sorted(ch_list, key=lambda x: (-x["available"], x["asin"]))[0]["asin"]
                else:
                    ha = pa
            ss_targets["US"].add(ha)

    # Explicitly ensure flagship P0001 across US + ALL 5 EU sites!
    for mp in ("DE", "UK", "FR", "ES", "IT"):
        ss_targets[mp].add("B0FV3675Q6")
    ss_targets["UK"].add("B0FV37D2HP")
    ss_targets["US"].update(["B0DY1P8PB2", "B0FSXQJ9C7", "B0CT5G4YRH", "B0FJMCCJFS", "B0FC2FP4TN", "B0FC2C8GNS", "B0DYYPB8RN", "B0GL2SF1WV"])

    # Reuse already-fetched SellerSprite details/reviews from prior run to save quota!
    prior = json.load(open(OUT_JSON, encoding="utf-8")) if os.path.exists(OUT_JSON) else {}
    ss_details = dict(prior.get("ss_details") or {})
    ss_reviews = dict(prior.get("ss_reviews") or {})

    ss_cli = SellerSpriteMCPClient("ss_mcp")
    q_start = ss_cli.call_tool("quota_remaining", {}).get("remainingUnits")
    inc_fields = [
        "asin", "parentAsin", "marketplace", "title", "brand",
        "categoryId", "categoryPath", "subcategories", "bsr", "bsrId", "bsrLabel",
        "price", "currency", "coupon", "rating", "reviewCount", "totalReview",
        "monthlySales", "lqs", "bullets", "variationList", "availableDate", "badges"
    ]
    for mp, aset in sorted(ss_targets.items()):
        alist = sorted(a for a in aset if a and a.startswith("B0") and f"{mp}|{a}" not in ss_details)[:40]
        for i in range(0, len(alist), 20):
            chunk = alist[i:i + 20]
            res = ss_cli.call_tool("asin_detail", {"marketplace": mp, "asins": chunk, "includeFields": inc_fields})
            for it in (res.get("items") or []):
                if it.get("asin"):
                    ss_details[f"{mp}|{it['asin']}"] = it
    print(f"  ss_mcp asin_detail total={len(ss_details)} (new charged={ss_cli.total_charged})", flush=True)

    # 5. Pull live EU Seller Central 1-3★ reviews via Sellfox + P0001 30d child-level matrix!
    print("[5/5] Pulling live Sellfox EU 1-3 star reviews + P0001 30d child breakdown...", flush=True)
    eu_sf_reviews = pull_eu_negative_reviews()
    p0001_children_30d = pull_child_30d_for_p0001()
    q_end = ss_cli.call_tool("quota_remaining", {}).get("remainingUnits")
    print(f"  EU Sellfox 1-3★ reviews={len(eu_sf_reviews)} | P0001 children 30d={len(p0001_children_30d)} | ss_mcp quota {q_start}->{q_end} (charged={ss_cli.total_charged})", flush=True)

    # Assemble clean JSON output
    ad_struct_ser = {}
    for (sid, pa), v in ad_struct.items():
        ad_struct_ser[f"{sid}|{pa}"] = {
            "sp_camp_count": len(v["sp_camp_ids"]),
            "sp_roles": dict(v["sp_roles"]),
            "sp_budget_sum": round(v["sp_budget_sum"], 2),
            "promoted_children_count": len(v["promoted_children"]),
            "promoted_oos_count": len(v["promoted_oos_children"]),
            "promoted_children": sorted(v["promoted_children"]),
            "promoted_oos_children": sorted(v["promoted_oos_children"]),
            "camp_names": v["camp_names"],
        }

    pm_ser = {f"{sid}|{pa}": m for (sid, pa), m in parent_matrix.items()}
    p30_ser = {f"{sid}|{pa}": v for (sid, pa), v in p30.items()}
    p7_ser = {f"{sid}|{pa}": v for (sid, pa), v in p7.items()}

    out = {
        "meta": {
            "anchor_date": "2026-12-30",
            "win_7d": list(WIN_7D),
            "win_30d": list(WIN_30D),
            "ss_quota_start": q_start,
            "ss_quota_end": q_end,
            "ss_charged": ss_cli.total_charged,
            "sb_enabled_by_shop": dict(sb_by_shop),
            "elapsed_sec": round(time.time() - t0, 1),
        },
        "p30": p30_ser,
        "p7": p7_ser,
        "parent_matrix": pm_ser,
        "ad_struct": ad_struct_ser,
        "sb_campaigns": sb_camps,
        "ss_details": ss_details,
        "ss_reviews": ss_reviews,
        "eu_sf_reviews": eu_sf_reviews,
        "p0001_children_30d": p0001_children_30d,
        "b1_eu_cards": [c for c in ((b1.get("push_queue") or []) + (b1.get("backlog_pool") or [])) if "21-EU" in str(c.get("shop_label", ""))],
    }
    json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"SAVED FULL PARITY AUDIT: {OUT_JSON} ({os.path.getsize(OUT_JSON):,} bytes) in {out['meta']['elapsed_sec']}s", flush=True)


if __name__ == "__main__":
    main()
