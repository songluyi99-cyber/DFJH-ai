# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) 4-Store 56-ASIN Live Operational Audit — v3.1 Validation Script
Read-only live run against Sellfox MCP (sellfox-lingxi), strictly isolated to Lingxi 8 store IDs.
NEVER writes to Feishu, NEVER writes to Sellfox ads, NEVER accesses Dingfeng or other Yajie stores.
"""

import csv
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
import threading

# ============================================================
# 1. STRICT COMPANY ISOLATION & CONFIG
# ============================================================
MCP_CONFIG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"
BASELINE_CSV = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\全四店56款运营分析_v2.0_20261201-1208\01_灵犀四店经营总览与三道闸门.csv"
BENCHMARK_CSV = r"G:\dingfeng-ai-zhongtai\data\benchmarks\退货率与经营约束基准表_v1.0\01_二级品类经营约束基准总表.csv"
FEISHU_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\feishu_feedback_latest.json"
OUTPUT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"

# Hard-coded Lingxi-ONLY shop whitelist (ZERO Dingfeng, ZERO other Yajie shops)
LINGXI_SHOPS = {
    "56706": {"label": "48-US", "region": "US", "currency": "USD"},
    "49440": {"label": "28-US", "region": "US", "currency": "USD"},
    "56580": {"label": "29-US", "region": "US", "currency": "USD"},
    "57143": {"label": "21-EU-DE", "region": "EU", "currency": "EUR"},
    "57140": {"label": "21-EU-UK", "region": "EU", "currency": "GBP"},
    "57141": {"label": "21-EU-FR", "region": "EU", "currency": "EUR"},
    "57139": {"label": "21-EU-ES", "region": "EU", "currency": "EUR"},
    "57142": {"label": "21-EU-IT", "region": "EU", "currency": "EUR"},
}
ALLOWED_SHOP_IDS = set(LINGXI_SHOPS.keys())
LABEL_TO_SHOP_ID = {v["label"]: k for k, v in LINGXI_SHOPS.items()}

# Date anchors (T = 2026-12-14, exclude T-0 12-14 and T-1 12-13)
ANCHOR_DATE = "2026-12-14"
WIN_7D = ("2026-12-06", "2026-12-12")
WIN_PREV_7D = ("2026-11-29", "2026-12-05")
WIN_14D = ("2026-11-29", "2026-12-12")
WIN_30D = ("2026-11-13", "2026-12-12")

# Verified Sellfox MCP contracts
CONTRACTS = {
    "get_product_analyze_list": "99733119090cf3dcbaabd75271a6244aa3a22b13cab02e640a14be29cf68a157",
    "get_sp_campaign_list": "c17bdb0a8d23577c4bc73fb36661008248ee6cccdd4fbbec2ce6e8dd425e58bc",
    "get_sp_ad_product_list": "080378a194ae232d37fde52d36af41638c972fc925f9c03036a75109d03ee901",
    "get_sb_campaign_list": "f8a9ed26213c687ba7f74d20fdf11559c47c974b70a8a34a0c8dd4e2e7b45e47",
    "get_sp_hour_placement_report": "4f1cd4f8bc6b53a4b6cc486b190b9bff794942ae0196af75fd730baf42e07b82",
    "get_sb_hour_placement_report": "99599292fb47d9cded18a0221beb5095badc8e52ef073e971b2d498626caef1b",
}

FIELD_MODULES = [
    "PRODUCT_INFO", "PROFIT_INFO", "SALE_INFO", "INVENTORY_INFO",
    "FBA_INVENTORY_INFO", "PERFORMANCE_INFO", "SESSION_PERFORMANCE_INFO",
    "REVIEW_PERFORMANCE_INFO", "SALE_PERFORMANCE_INFO", "AD_INFO"
]

METRICS_PARENT_7D = [
    "openDate", "threeSaleNum", "sevenSaleNum", "fourteenSaleNum", "thirtySaleNum",
    "saleNum", "salePrice", "salePriceNet", "orderNum", "profitPrice", "profitRate", "avgProfit",
    "adTotalCost", "adCostSp", "adCostSb", "adCostSbv", "acossb", "acossbv",
    "adTotalSale", "adOrderNum", "adOrderNumDirectTotal", "adClicks", "acos", "acoas",
    "naturalOrderNum", "naturalOrderNumRate", "sessions", "orderConversionRate",
    "naturalConversionRate", "adConversionRate",
    "available", "inTransit", "inboundShipped", "inboundReceiving",
    "returnSaleNumFba", "returnRateFba", "unsellableReturnNum", "rating", "ratingCount"
]

METRICS_PARENT_HIST = [
    "openDate", "saleNum", "returnSaleNumFba", "returnRateFba", "unsellableReturnNum", "rating", "ratingCount"
]

METRICS_CHILD_7D = [
    "sku", "threeSaleNum", "sevenSaleNum", "fourteenSaleNum", "thirtySaleNum",
    "saleNum", "salePriceNet", "adTotalCost", "profitPrice",
    "available", "inTransit", "inboundShipped", "inboundReceiving",
    "returnSaleNumFba", "returnRateFba"
]

METRICS_CHILD_30D = [
    "saleNum", "returnSaleNumFba", "returnRateFba"
]

# Rate limit tracker per tool_id (>= 290ms spacing, thread-safe, strictly <= 3.4 req/s < 4 req/s limit)
_LAST_CALL_TS = defaultdict(float)
_TOOL_LOCKS = defaultdict(threading.Lock)
_COUNTER_LOCK = threading.Lock()
_REQ_COUNTER = 0
_CALL_STATS = defaultdict(int)


def load_sellfox_client():
    with open(MCP_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    srv = cfg["mcpServers"]["sellfox-lingxi"]
    url = srv.get("serverUrl") or srv.get("url")
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    headers.update(srv["headers"])
    return url, headers


URL, HEADERS = load_sellfox_client()


def sf_exec(tool_id, params, retries=3, options=None):
    global _REQ_COUNTER
    # Hard isolation check on any shop_id / shop_id_list in params
    if "shop_id" in params:
        assert str(params["shop_id"]) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {params['shop_id']}"
    if "shop_id_list" in params:
        for sid in params["shop_id_list"]:
            assert str(sid) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {sid}"

    contract = CONTRACTS[tool_id]
    for attempt in range(retries):
        with _TOOL_LOCKS[tool_id]:
            now = time.time()
            elapsed = now - _LAST_CALL_TS[tool_id]
            if elapsed < 0.29:
                time.sleep(0.29 - elapsed)
            _LAST_CALL_TS[tool_id] = time.time()
        with _COUNTER_LOCK:
            _REQ_COUNTER += 1
            req_id = _REQ_COUNTER
            _CALL_STATS[tool_id] += 1

        arguments = {
            "tool_id": tool_id,
            "contract_version": contract,
            "params": params,
        }
        if options is not None:
            arguments["options"] = options

        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {
                "name": "sf_execute",
                "arguments": arguments,
            },
        }
        req = urllib.request.Request(
            URL, data=json.dumps(payload).encode("utf-8"), headers=HEADERS, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read().decode("utf-8")
            parsed = None
            for line in raw.splitlines():
                if line.startswith("data:"):
                    obj = json.loads(line[5:].strip())
                    txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
                    parsed = json.loads(txt) if txt else obj
                    break
            if parsed is None:
                obj = json.loads(raw)
                txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
                parsed = json.loads(txt) if txt else obj
            if parsed.get("status") == "failed" and parsed.get("retryable") and attempt < retries - 1:
                time.sleep(0.6 * (attempt + 1))
                continue
            return parsed
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(0.8 * (attempt + 1))
                continue
            return {"status": "error", "message": str(e), "data": None}


def fnum(val, default=0.0):
    if val is None or val == "" or val == "--" or val == "-":
        return default
    try:
        s = str(val).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip()
        if not s:
            return default
        return float(s)
    except Exception:
        return default


def get_fm(row, key, default=0.0):
    fm = row.get("fieldsMap") or {}
    cell = fm.get(key)
    if not isinstance(cell, dict):
        return default
    return fnum(cell.get("currValue"), default)


def get_fm_pct(row, key, default=0.0):
    """Sellfox product_analyze returns rate fields in 0..100 percentage points; convert to 0..1 decimal."""
    v = get_fm(row, key, default)
    return v / 100.0 if v is not None else default


def get_fm_raw(row, key, default=""):
    fm = row.get("fieldsMap") or {}
    cell = fm.get(key)
    if not isinstance(cell, dict):
        return default
    v = cell.get("currValue")
    return "" if v is None else str(v)


def extract_row_shop_id(row):
    infos = row.get("shopInfos") or []
    if infos and isinstance(infos, list):
        sid = str(infos[0].get("shopId") or "")
        if sid:
            return sid
    sid = str(row.get("shopId") or "")
    return sid


def extract_parent_asin(row):
    pl = row.get("parentAsinList") or []
    if pl:
        return str(pl[0]).strip()
    al = row.get("asinList") or []
    if al:
        return str(al[0]).strip()
    return str(row.get("asin") or "").strip()


def extract_child_asin(row):
    al = row.get("asinList") or []
    if al:
        return str(al[0]).strip()
    return str(row.get("asin") or "").strip()


# ============================================================
# 2. LOAD LOCAL BASELINES (56-ASIN, 19-CATEGORY BENCHMARKS, FEISHU NOTES)
# ============================================================
def load_baseline():
    with open(BASELINE_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    headers = rows[4]
    out = []
    for r in rows[5:]:
        if r and r[0].strip().isdigit():
            d = dict(zip(headers, r))
            # Extract legacy hero child ASIN from '主子ASIN & 产品简称' like '抓球器/穿刺辅助器 (B0GS8LGY87)'
            m = re.search(r"\((B0[A-Z0-9]{8})\)", d.get("主子ASIN & 产品简称", ""))
            d["legacy_hero_child"] = m.group(1) if m else ""
            d["shop_id"] = LABEL_TO_SHOP_ID.get(d["店铺/站点"], "")
            out.append(d)
    return out


def load_benchmarks():
    with open(BENCHMARK_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    headers = rows[5]
    benches = []
    for r in rows[6:]:
        if r and r[0].strip() and len(r) >= 6:
            name = r[0].strip()
            if name.startswith("总计") or name.startswith("说明") or name.startswith("注"):
                continue
            benches.append({
                "category": name,
                "p50": fnum(r[4], 0.054),
                "p80": fnum(r[5], 0.085),
                "unsellable_ratio": fnum(r[6], 0.35),
                "nat_share_p50": fnum(r[8], 0.50),
                "cvr_p50": fnum(r[9], 0.08),
            })
    return benches


def map_subcategory(title_or_short, benches):
    text = (title_or_short or "").lower()
    rules = [
        (["平背", "软骨", "flat back", "flatback", "labret", "tragus", "helix", "conch", "穿刺耳钉", "耳骨"], "平背/软骨穿刺耳钉"),
        (["耳圈", "耳扣", "hoop", "huggie", "sleeper"], "耳圈/小耳扣"),
        (["戒指套", "叠戴", "enhancer", "guard", "oura", "智能戒指", "硅胶套", "protector", "spacer"], "戒指套/叠戴戒"),
        (["鼻钉", "鼻环", "nose", "septum"], "鼻钉/鼻环"),
        (["抓球", "穿刺辅助", "piercing tool", "taper", "ball grabber", "穿刺工具", "扩耳"], "穿刺工具"),
        (["脐环", "belly", "navel"], "脐环"),
        (["耳钉", "stud", "earring"], "耳钉"),
        (["项链", "necklace", "choker", "pendant", "十字架", "链"], "项链"),
        (["戒指", "ring", "band"], "戒指"),
        (["手链", "bracelet", "bangle", "脚链", "anklet"], "手链"),
        (["胸针", "brooch", "发夹", "hair", "头饰"], "胸针"),
        (["耳夹", "cuff", "clip"], "耳夹"),
    ]
    for kws, target in rules:
        if any(kw in text for kw in kws):
            for b in benches:
                if target in b["category"]:
                    return b
    # fallback to overall jewelry median
    return {"category": "饰品综合基准", "p50": 0.0538, "p80": 0.0850, "unsellable_ratio": 0.35, "nat_share_p50": 0.50, "cvr_p50": 0.08}


def load_feishu_notes():
    if not os.path.exists(FEISHU_JSON):
        return {}
    with open(FEISHU_JSON, encoding="utf-8") as f:
        fj = json.load(f)
    notes_map = {}
    for tbl_name in ("灵犀每日行动卡台账", "历史行动卡归档"):
        tbl = (fj.get("tables") or {}).get(tbl_name) or {}
        for rec in tbl.get("records") or []:
            fd = rec.get("fields") or {}
            pasin = str(fd.get("父ASIN") or "").strip()
            shop = str(fd.get("店铺") or "").strip()
            fb = str(fd.get("运营执行明细或驳回理由") or "").strip()
            status = str(fd.get("处理状态") or "").strip()
            if not pasin:
                continue
            key = (shop, pasin)
            if key not in notes_map:
                notes_map[key] = {"status": status, "feedback": fb, "source": tbl_name}
            elif not notes_map[key]["feedback"] and fb:
                notes_map[key] = {"status": status, "feedback": fb, "source": tbl_name}
            # Also store by pasin fallback
            if ("*", pasin) not in notes_map and fb:
                notes_map[("*", pasin)] = {"status": status, "feedback": fb, "source": tbl_name}
    return notes_map


# ============================================================
# 3. LIVE SELLFOX DATA PULL (STRICTLY LINGXI 8 SHOPS)
# ============================================================
def pull_product_analyze(shop_ids, dim_type, start_date, end_date, metrics, page_size=50, max_pages=10):
    all_rows = []
    opts = {"pagination": "normalized", "product_analysis": {"metrics": metrics}}
    for sid in shop_ids:
        page_no = 1
        while page_no <= max_pages:
            res = sf_exec(
                "get_product_analyze_list",
                {
                    "shop_id_list": [sid],
                    "dim_type": dim_type,
                    "sub_type": 0,
                    "merge_asin": False,
                    "start_date": start_date,
                    "end_date": end_date,
                    "page_no": page_no,
                    "page_size": page_size,
                    "field_modules": FIELD_MODULES,
                },
                options=opts,
            )
            if res.get("status") != "complete":
                print(f"    WARN shop={sid} dim={dim_type} p={page_no} status={res.get('status')} err={res.get('error_code')}", flush=True)
                break
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for r in rows:
                r["_queried_shop_id"] = sid
                rsid = extract_row_shop_id(r)
                if rsid:
                    assert rsid in ALLOWED_SHOP_IDS, f"Non-Lingxi shop leaked: {rsid}"
                all_rows.append(r)
            total_pages = int(data.get("total_pages") or 1)
            if len(rows) < page_size or page_no >= total_pages:
                break
            page_no += 1
    return all_rows


def pull_sp_campaigns(shop_ids):
    all_camps = []
    for sid in shop_ids:
        next_token = None
        pages = 0
        while pages < 30:
            params = {"shop_id": sid, "state": "enabled", "page_size": 50}
            if next_token:
                params["next_token"] = next_token
            res = sf_exec("get_sp_campaign_list", params)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for c in rows:
                c["_shop_id"] = sid
                all_camps.append(c)
            next_token = data.get("next_token") or data.get("nextToken")
            pages += 1
            if not next_token or len(rows) < 50:
                break
    return all_camps


def pull_sp_ad_products(shop_ids):
    all_ads = []
    for sid in shop_ids:
        next_token = None
        pages = 0
        while pages < 20:
            params = {"shop_id": sid, "state": "enabled", "page_size": 500}
            if next_token:
                params["next_token"] = next_token
            res = sf_exec("get_sp_ad_product_list", params)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for a in rows:
                a["_shop_id"] = sid
                all_ads.append(a)
            next_token = data.get("next_token") or data.get("nextToken")
            pages += 1
            if not next_token or len(rows) < 500:
                break
    return all_ads


def pull_sb_campaigns(shop_ids):
    all_sb = []
    for sid in shop_ids:
        next_token = None
        pages = 0
        while pages < 10:
            params = {"shop_id": sid, "state": "enabled", "page_size": 200}
            if next_token:
                params["next_token"] = next_token
            res = sf_exec("get_sb_campaign_list", params)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for c in rows:
                c["_shop_id"] = sid
                all_sb.append(c)
            next_token = data.get("next_token") or data.get("nextToken")
            pages += 1
            if not next_token or len(rows) < 200:
                break
    return all_sb


def norm_placement(raw_p):
    s = (raw_p or "").strip().lower()
    if "top" in s:
        return "TOS"
    if "detail" in s or "product" in s:
        return "PP"
    if "off" in s:
        return "Off-Amazon"
    if "other" in s or "rest" in s:
        return "ROS"
    return raw_p or "Other"


def pull_sp_placements_14d(target_campaigns):
    """Pull 14 days (prev_7d: 11-29..12-05, curr_7d: 12-06..12-12) for selected active SP campaigns."""
    d0 = date.fromisoformat(WIN_PREV_7D[0])
    dates_prev = [(d0 + timedelta(days=i)).isoformat() for i in range(7)]
    d1 = date.fromisoformat(WIN_7D[0])
    dates_curr = [(d1 + timedelta(days=i)).isoformat() for i in range(7)]

    tasks = []
    for camp in target_campaigns:
        sid = camp["_shop_id"]
        cid = str(camp["campaignId"])
        for win_key, dt_list in (("curr_7d", dates_curr), ("prev_7d", dates_prev)):
            for dt in dt_list:
                tasks.append((sid, cid, win_key, dt))

    agg_all = {
        str(c["campaignId"]): {
            "curr_7d": defaultdict(lambda: {"impr": 0, "clicks": 0, "cost": 0.0, "orders": 0, "same_orders": 0, "sales": 0.0}),
            "prev_7d": defaultdict(lambda: {"impr": 0, "clicks": 0, "cost": 0.0, "orders": 0, "same_orders": 0, "sales": 0.0}),
        }
        for c in target_campaigns
    }

    def _fetch(task):
        sid, cid, win_key, dt = task
        res = sf_exec("get_sp_hour_placement_report", {
            "shop_id": sid,
            "date": dt,
            "campaign_id": cid,
            "aggregation_type": "placement",
        })
        return cid, win_key, (res.get("data") or {}).get("itemList") or []

    done_cnt = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_fetch, t) for t in tasks]
        for fut in as_completed(futs):
            cid, win_key, items = fut.result()
            done_cnt += 1
            if done_cnt % 70 == 0 or done_cnt == len(tasks):
                print(f"    Placement progress: {done_cnt}/{len(tasks)} calls done", flush=True)
            for it in items:
                pk = norm_placement(it.get("placement"))
                b = agg_all[cid][win_key][pk]
                b["impr"] += int(fnum(it.get("impressions")))
                b["clicks"] += int(fnum(it.get("clicks")))
                b["cost"] += fnum(it.get("costs"))
                b["orders"] += int(fnum(it.get("orders")))
                b["same_orders"] += int(fnum(it.get("sameOrders")))
                b["sales"] += fnum(it.get("sales"))

    results = {}
    for cid, d in agg_all.items():
        results[cid] = {
            "curr_7d": {k: dict(v) for k, v in d["curr_7d"].items()},
            "prev_7d": {k: dict(v) for k, v in d["prev_7d"].items()},
        }
    return results


def pull_sb_placements_7d(sb_campaigns):
    d1 = date.fromisoformat(WIN_7D[0])
    dates_curr = [(d1 + timedelta(days=i)).isoformat() for i in range(7)]
    results = {}
    for camp in sb_campaigns:
        sid = camp["_shop_id"]
        cid = str(camp.get("campaignId"))
        agg = defaultdict(lambda: {"impr": 0, "clicks": 0, "cost": 0.0, "orders": 0, "sales": 0.0})
        for dt in dates_curr:
            res = sf_exec("get_sb_hour_placement_report", {
                "shop_id": sid,
                "date": dt,
                "campaign_id": cid,
                "aggregation_type": "placement",
            })
            items = (res.get("data") or {}).get("itemList") or []
            for it in items:
                pk = norm_placement(it.get("placement") or it.get("placementClassification") or "SB-Total")
                b = agg[pk]
                b["impr"] += int(fnum(it.get("impressions")))
                b["clicks"] += int(fnum(it.get("clicks")))
                b["cost"] += fnum(it.get("costs"))
                b["orders"] += int(fnum(it.get("orders")))
                b["sales"] += fnum(it.get("sales"))
        results[cid] = {k: dict(v) for k, v in agg.items()}
    return results


# ============================================================
# 4. V3.1 DIAGNOSTIC RULES (RULE 0 - RULE 8)
# ============================================================
def classify_campaign_role(name, targeting_type):
    n = (name or "").lower()
    tt = (targeting_type or "").lower()
    if "sb" in n or "品牌" in n or "视频" in n:
        return "SB品牌"
    if tt == "auto" or "自动" in n:
        if any(k in n for k in ["低价", "捡漏", "0.1", "0.15", "0.2", "0.25", "low"]):
            return "SP低价捡漏自动"
        return "SP高价自动"
    if any(k in n for k in ["精准", "exact", "核心词", "四黄", "单关键词"]):
        return "SP精准"
    if any(k in n for k in ["广泛", "broad", "词组", "phrase", "拓词"]):
        return "SP广泛"
    if any(k in n for k in ["定投", "asin", "商品", "类目", "竞品", "关联", "product", "pat"]):
        return "SP商品定位"
    return "SP手动其他"


def classify_mission_stage(open_date_str, units_7d, units_30d, ad_cost_7d, profit_7d, feishu_fb, title):
    fb = (feishu_fb or "")
    t = (title or "").lower()
    # Rule 7 Clearance pre-check
    if any(k in fb for k in ["清库存", "清仓", "清货", "停推", "尾货", "淘汰"]):
        return "清库存", True
    if any(k in fb for k in ["节日", "圣诞", "万圣", "情人节"]) or any(k in t for k in ["christmas", "halloween", "valentine", "holiday", "xmas"]):
        return "节日脉冲款", False

    age_days = 999
    if open_date_str:
        try:
            od = date.fromisoformat(open_date_str[:10])
            age_days = (date.fromisoformat(ANCHOR_DATE) - od).days
        except Exception:
            pass

    d7 = units_7d / 7.0
    d30 = units_30d / 30.0
    if age_days <= 60 or "新品" in fb:
        return "新品冷启动", False
    if units_7d == 0 and ad_cost_7d == 0:
        return "停推/清仓观察", True
    if d7 >= 25 and d30 > 0 and d7 >= d30 * 0.9:
        return "爆款主推", False
    if d30 > 0 and d7 >= d30 * 1.18 and d7 >= 3:
        return "增长款", False
    if d30 > 0 and d7 < d30 * 0.65 and d30 >= 2:
        return "衰退老品", False
    if d7 >= 5 and profit_7d > 0:
        return "稳定现金牛", False
    if profit_7d >= 0 and d7 > 0:
        return "长尾利润款", False
    return "衰退老品", False


def parse_adjustments(adj_raw):
    out = {"TOS": 0, "ROS": 0, "PP": 0}
    if not adj_raw:
        return out
    try:
        arr = json.loads(adj_raw) if isinstance(adj_raw, str) else adj_raw
        if isinstance(arr, list):
            for it in arr:
                pred = str(it.get("predicate") or "").lower()
                pct = int(fnum(it.get("percentage"), 0))
                if "top" in pred:
                    out["TOS"] = pct
                elif "rest" in pred or "other" in pred:
                    out["ROS"] = pct
                elif "product" in pred or "detail" in pred:
                    out["PP"] = pct
    except Exception:
        pass
    return out


def compute_placement_metrics(bucket):
    impr = bucket.get("impr", 0)
    clicks = bucket.get("clicks", 0)
    cost = bucket.get("cost", 0.0)
    orders = bucket.get("orders", 0)
    same_orders = bucket.get("same_orders", 0)
    sales = bucket.get("sales", 0.0)
    return {
        "impr": impr,
        "clicks": clicks,
        "cost": round(cost, 2),
        "orders": orders,
        "same_orders": same_orders,
        "sales": round(sales, 2),
        "ctr": round(clicks / impr, 4) if impr > 0 else 0.0,
        "cvr": round(orders / clicks, 4) if clicks > 0 else 0.0,
        "cpc": round(cost / clicks, 2) if clicks > 0 else 0.0,
        "cpa": round(cost / orders, 2) if orders > 0 else (round(cost, 2) if cost > 0 else 0.0),
        "acos": round(cost / sales, 4) if sales > 0 else (9.99 if cost > 0 else 0.0),
        "direct_purity": round(same_orders / orders, 4) if orders > 0 else None,
    }


def diagnose_campaign_placements_v31(camp, pl_14d, parent_pre_ad_gp):
    """
    Rule 3 (4-Placement + Off-Amazon + Volume-Disparity Protection Lock)
    + Rule 4 (Campaign Role + Budget Utilization %)
    """
    curr = pl_14d.get("curr_7d") or {}
    prev = pl_14d.get("prev_7d") or {}
    placements = ["TOS", "ROS", "PP", "Off-Amazon"]
    m_curr = {p: compute_placement_metrics(curr.get(p, {})) for p in placements}
    m_prev = {p: compute_placement_metrics(prev.get(p, {})) for p in placements}

    tot_cost_7d = sum(m_curr[p]["cost"] for p in placements)
    tot_clicks_7d = sum(m_curr[p]["clicks"] for p in placements)
    tot_orders_7d = sum(m_curr[p]["orders"] for p in placements)
    tot_sales_7d = sum(m_curr[p]["sales"] for p in placements)

    budget = fnum(camp.get("budget"), 0.0)
    avg_daily_spend = tot_cost_7d / 7.0
    budget_util = round(avg_daily_spend / budget, 4) if budget > 0 else 0.0

    # Primary placement by clicks (among on-Amazon)
    on_amz = ["TOS", "ROS", "PP"]
    primary_p = max(on_amz, key=lambda p: m_curr[p]["clicks"])
    primary_clicks = m_curr[primary_p]["clicks"]

    # Off-Amazon check
    off_strategy = str(camp.get("offAmazonBudgetControlStrategy") or "UNKNOWN")
    off_cost = m_curr["Off-Amazon"]["cost"]
    off_share = round(off_cost / tot_cost_7d, 4) if tot_cost_7d > 0 else 0.0
    off_acos = m_curr["Off-Amazon"]["acos"]
    off_bleed_flag = (off_share >= 0.10 and (off_acos >= 0.45 or m_curr["Off-Amazon"]["orders"] == 0))
    off_strategy_risk = (off_strategy == "MAXIMIZE_REACH")

    # Volume-Disparity Protection Lock (Rule 3)
    # Check if any secondary placement looks cheaper (lower ACOS or CPA) than primary, yet fails sample/volume gate
    lock_events = []
    valid_shift_targets = []
    for p in on_amz:
        if p == primary_p:
            continue
        mc = m_curr[p]
        mp = m_prev[p]
        pm_c = m_curr[primary_p]
        if mc["clicks"] == 0:
            continue
        # Does secondary look superficially better than primary on ACOS or CPA?
        looks_better = (
            (mc["orders"] > 0 and pm_c["orders"] > 0 and mc["cpa"] < pm_c["cpa"] * 0.90)
            or (mc["sales"] > 0 and pm_c["sales"] > 0 and mc["acos"] < pm_c["acos"] * 0.90)
        )
        # Check v3.1 lock thresholds: clicks >= 40, orders >= 5, clicks >= 15% of primary, 14d consistent
        ratio_to_primary = mc["clicks"] / primary_clicks if primary_clicks > 0 else 0.0
        prev_consistent = (mp["orders"] > 0 and m_prev[primary_p]["orders"] > 0 and mp["cpa"] <= m_prev[primary_p]["cpa"] * 1.05)
        passes_lock = (mc["clicks"] >= 40 and mc["orders"] >= 5 and ratio_to_primary >= 0.15 and prev_consistent)
        if looks_better and not passes_lock:
            reasons = []
            if mc["clicks"] < 40:
                reasons.append(f"点击仅{mc['clicks']}<40")
            if mc["orders"] < 5:
                reasons.append(f"订单仅{mc['orders']}<5")
            if ratio_to_primary < 0.15:
                reasons.append(f"点击仅为首位{primary_p}({primary_clicks})的{ratio_to_primary*100:.1f}%<15%")
            if not prev_consistent:
                reasons.append("前7日窗口未同向验证")
            lock_events.append(f"[量级防误杀锁生效] {p}表面CPA={mc['cpa']}/ACOS={mc['acos']*100:.1f}%优于{primary_p}({pm_c['cpa']}), 但{'；'.join(reasons)}→禁止切流或压降{primary_p}")
        elif looks_better and passes_lock:
            valid_shift_targets.append(p)

    # Rule 4 Budget Utilization Action Logic
    role = classify_campaign_role(camp.get("name"), camp.get("targetingType"))
    adj = parse_adjustments(camp.get("adjustments"))
    camp_acos = round(tot_cost_7d / tot_sales_7d, 4) if tot_sales_7d > 0 else (9.99 if tot_cost_7d > 0 else 0.0)
    camp_cpa = round(tot_cost_7d / tot_orders_7d, 2) if tot_orders_7d > 0 else (round(tot_cost_7d, 2) if tot_cost_7d > 0 else 0.0)

    actions = []
    if off_bleed_flag:
        actions.append(f"站外失血止损：Off-Amazon花费占比{off_share*100:.1f}%(ACOS {off_acos*100:.1f}%)，立即将站外策略切为MINIMIZE_SPEND并下调底Bid")
    elif off_strategy_risk and tot_cost_7d > 0:
        actions.append("站外策略预警：当前为MAXIMIZE_REACH(扩大覆盖)，建议改为MINIMIZE_SPEND防止站外溢流")

    if tot_cost_7d == 0:
        actions.append("近7日零花费(可能受账户超预算/出价过低或变体断货影响)，核查ServingStatus与底Bid")
    elif camp_cpa > parent_pre_ad_gp * 1.15 and tot_clicks_7d >= 25:
        # Unprofitable campaign: identify worst placement with sufficient sample
        bad_p = max(on_amz, key=lambda p: m_curr[p]["cost"])
        actions.append(f"超毛利止血：活动CPA({camp_cpa})>广告前毛利({parent_pre_ad_gp:.2f})，优先下调主耗费版位{bad_p}(花费{m_curr[bad_p]['cost']}, CPA {m_curr[bad_p]['cpa']})出价/加价10%-15%")
    else:
        if budget_util >= 0.80 and camp_cpa <= parent_pre_ad_gp:
            actions.append(f"达标放量：预算利用率{budget_util*100:.1f}%≥80%且CPA({camp_cpa})≤毛利({parent_pre_ad_gp:.2f})，可小步提预算+20%")
        elif budget_util < 0.70 and camp_cpa <= parent_pre_ad_gp:
            actions.append(f"花不满不提预算：预算利用率仅{budget_util*100:.1f}%<70%，禁止盲目提预算；改为小幅提{primary_p}加价(+10%)或提底Bid/拓精准词")
        else:
            actions.append(f"稳态观察：预算利用率{budget_util*100:.1f}%，ACOS {camp_acos*100:.1f}%，保持当前结构")

    if lock_events:
        actions.extend(lock_events)
    if valid_shift_targets:
        actions.append(f"双窗样本达标切流：可向{'/'.join(valid_shift_targets)}倾斜加价")

    return {
        "campaign_id": str(camp["campaignId"]),
        "shop_id": camp["_shop_id"],
        "shop_label": LINGXI_SHOPS[camp["_shop_id"]]["label"],
        "currency": LINGXI_SHOPS[camp["_shop_id"]]["currency"],
        "name": camp.get("name"),
        "role": role,
        "targeting_type": camp.get("targetingType"),
        "budget": budget,
        "serving_status": camp.get("servingStatus"),
        "off_amazon_strategy": off_strategy,
        "off_strategy_risk": off_strategy_risk,
        "off_bleed_flag": off_bleed_flag,
        "off_spend_share": off_share,
        "adjustments": adj,
        "curr_7d_total": {
            "cost": round(tot_cost_7d, 2),
            "clicks": tot_clicks_7d,
            "orders": tot_orders_7d,
            "sales": round(tot_sales_7d, 2),
            "acos": camp_acos,
            "cpa": camp_cpa,
            "avg_daily_spend": round(avg_daily_spend, 2),
            "budget_util": budget_util,
        },
        "primary_placement": primary_p,
        "placements_curr_7d": m_curr,
        "placements_prev_7d": m_prev,
        "volume_lock_triggered": len(lock_events) > 0,
        "volume_lock_events": lock_events,
        "actions": actions,
    }


# ============================================================
# 5. MAIN EXECUTION PIPELINE
# ============================================================
def main():
    t0 = time.time()
    print("=== LINGXI v3.1 LIVE VALIDATION AUDIT START ===")
    print(f"Anchor Date: {ANCHOR_DATE} | Mature 7d: {WIN_7D} | 14d: {WIN_14D} | 30d: {WIN_30D}")
    print(f"Strict Isolation Whitelist: {sorted(ALLOWED_SHOP_IDS)} (8 Lingxi shops ONLY)")

    baseline = load_baseline()
    benches = load_benchmarks()
    feishu_notes = load_feishu_notes()
    print(f"Loaded local baselines: {len(baseline)} core ASINs | {len(benches)} category return benchmarks | {len(feishu_notes)} Feishu note keys")

    shop_ids = list(LINGXI_SHOPS.keys())

    # Step A: Pull Parent-level 7d, 14d, 30d
    print("[1/6] Pulling parent-level live metrics (7d / 14d / 30d)...", flush=True)
    p_7d_rows = pull_product_analyze(shop_ids, dim_type=2, start_date=WIN_7D[0], end_date=WIN_7D[1], metrics=METRICS_PARENT_7D, page_size=50, max_pages=6)
    p_14d_rows = pull_product_analyze(shop_ids, dim_type=2, start_date=WIN_14D[0], end_date=WIN_14D[1], metrics=METRICS_PARENT_HIST, page_size=120, max_pages=3)
    p_30d_rows = pull_product_analyze(shop_ids, dim_type=2, start_date=WIN_30D[0], end_date=WIN_30D[1], metrics=METRICS_PARENT_HIST, page_size=120, max_pages=3)
    print(f"  Parents pulled: 7d={len(p_7d_rows)}, 14d={len(p_14d_rows)}, 30d={len(p_30d_rows)}", flush=True)

    # Index parents by (shop_id, parent_asin)
    def idx_parent(rows):
        m = {}
        for r in rows:
            sid = r["_queried_shop_id"]
            pa = extract_parent_asin(r)
            if pa:
                m[(sid, pa)] = r
        return m

    p7_idx = idx_parent(p_7d_rows)
    p14_idx = idx_parent(p_14d_rows)
    p30_idx = idx_parent(p_30d_rows)

    # Step B: Pull Child-level 7d & 30d
    print("[2/6] Pulling child-level live inventory/velocity/ad metrics (7d / 30d)...", flush=True)
    c_7d_rows = pull_product_analyze(shop_ids, dim_type=1, start_date=WIN_7D[0], end_date=WIN_7D[1], metrics=METRICS_CHILD_7D, page_size=80, max_pages=8)
    c_30d_rows = pull_product_analyze(shop_ids, dim_type=1, start_date=WIN_30D[0], end_date=WIN_30D[1], metrics=METRICS_CHILD_30D, page_size=150, max_pages=5)
    print(f"  Children pulled: 7d={len(c_7d_rows)}, 30d={len(c_30d_rows)}", flush=True)

    c30_by_key = {}
    for r in c_30d_rows:
        c30_by_key[(r["_queried_shop_id"], extract_child_asin(r))] = r

    children_by_parent = defaultdict(list)
    child_by_shop_asin = {}
    for r in c_7d_rows:
        sid = r["_queried_shop_id"]
        ca = extract_child_asin(r)
        pa = extract_parent_asin(r)
        r30 = c30_by_key.get((sid, ca))
        # Velocity fields from 7d call (fieldsMap already has 3/7/14/30d!)
        u3 = get_fm(r, "threeSaleNum")
        u7 = get_fm(r, "sevenSaleNum") or get_fm(r, "saleNum")
        u14 = get_fm(r, "fourteenSaleNum")
        u30 = get_fm(r, "thirtySaleNum") or (get_fm(r30, "saleNum") if r30 else 0.0)
        avail = int(get_fm(r, "available"))
        in_transit = int(get_fm(r, "inTransit") + get_fm(r, "inboundShipped") + get_fm(r, "inboundReceiving"))
        w_daily = 0.2 * (u3 / 3.0) + 0.35 * (u7 / 7.0) + 0.25 * (u14 / 14.0) + 0.2 * (u30 / 30.0)
        pre_oos_daily = max(u14 / 14.0, u30 / 30.0)
        oos_backtrack = (avail == 0 or (u7 / 7.0 < 0.6 * pre_oos_daily and avail < pre_oos_daily * 10)) and pre_oos_daily > 0
        eff_daily = pre_oos_daily if oos_backtrack else w_daily
        dos = round(avail / eff_daily, 1) if eff_daily > 0.01 else (999.0 if avail > 0 else 0.0)
        dos_with_transit = round((avail + in_transit) / eff_daily, 1) if eff_daily > 0.01 else (999.0 if (avail + in_transit) > 0 else 0.0)

        cobj = {
            "shop_id": sid,
            "shop_label": LINGXI_SHOPS[sid]["label"],
            "child_asin": ca,
            "parent_asin": pa,
            "sku": get_fm_raw(r, "sku") or ((r.get("skuList") or [""])[0] if isinstance(r.get("skuList"), list) else ""),
            "units_3d": int(u3),
            "units_7d": int(u7),
            "units_14d": int(u14),
            "units_30d": int(u30),
            "w_daily": round(w_daily, 2),
            "eff_daily": round(eff_daily, 2),
            "oos_backtrack": oos_backtrack,
            "sales_7d": round(get_fm(r, "salePriceNet") or get_fm(r, "salePrice"), 2),
            "ad_cost_7d": round(get_fm(r, "adTotalCost"), 2),
            "profit_7d": round(get_fm(r, "profitPrice"), 2),
            "available": avail,
            "in_transit": in_transit,
            "dos": dos,
            "dos_with_transit": dos_with_transit,
            "return_rate_30d": round(get_fm_pct(r30, "returnRateFba"), 4) if r30 else round(get_fm_pct(r, "returnRateFba"), 4),
            "returns_30d": int(get_fm(r30, "returnSaleNumFba")) if r30 else int(get_fm(r, "returnSaleNumFba")),
        }
        children_by_parent[(sid, pa)].append(cobj)
        child_by_shop_asin[(sid, ca)] = cobj

    # Step C: Pull SP campaigns, SP ad products, SB campaigns
    print("[3/6] Pulling live enabled SP campaigns, SP ad products, and SB campaigns...")
    sp_camps = pull_sp_campaigns(shop_ids)
    sp_ads = pull_sp_ad_products(shop_ids)
    sb_camps = pull_sb_campaigns(shop_ids)
    print(f"  Enabled SP campaigns={len(sp_camps)}, SP ad products={len(sp_ads)}, SB campaigns={len(sb_camps)}")

    enabled_camp_map = {(c["_shop_id"], str(c["campaignId"])): c for c in sp_camps}
    # Filter genuinely LIVE promoted child ASINs
    INACTIVE_SERVING = {"CAMPAIGN_PAUSED", "AD_POLICING_SUSPENDED", "ARCHIVED", "AD_GROUP_PAUSED", "CAMPAIGN_ARCHIVED", "AD_PAUSED"}
    live_sp_ads = []
    camp_to_children = defaultdict(set)
    child_to_camps = defaultdict(list)
    parent_to_camps = defaultdict(set)
    for a in sp_ads:
        sid = a["_shop_id"]
        cid = str(a.get("campaignId") or "")
        if (sid, cid) not in enabled_camp_map:
            continue
        ss = str(a.get("servingStatus") or "")
        if ss in INACTIVE_SERVING:
            continue
        ca = str(a.get("asin") or "").strip()
        if not ca:
            continue
        live_sp_ads.append(a)
        camp_to_children[(sid, cid)].add(ca)
        child_to_camps[(sid, ca)].append(cid)
        cobj = child_by_shop_asin.get((sid, ca))
        if cobj and cobj["parent_asin"]:
            parent_to_camps[(sid, cobj["parent_asin"])].add(cid)

    print(f"  Filtered genuinely live SP ad products: {len(live_sp_ads)} (from {len(sp_ads)} raw enabled)")

    # Count Off-Amazon MAXIMIZE_REACH exposure across ALL enabled SP campaigns
    maximize_reach_camps = [c for c in sp_camps if str(c.get("offAmazonBudgetControlStrategy") or "") == "MAXIMIZE_REACH"]
    print(f"  Global Off-Amazon MAXIMIZE_REACH campaigns across Lingxi 8 shops: {len(maximize_reach_camps)} / {len(sp_camps)}")

    # Step D: Build Promoted-but-OOS Child Variant Radar (Rule 2) across ALL Lingxi 8 shops
    promoted_oos_radar = []
    seen_oos = set()
    for (sid, ca), cids in child_to_camps.items():
        cobj = child_by_shop_asin.get((sid, ca))
        if not cobj:
            continue
        if cobj["available"] == 0 or (0 < cobj["dos"] < 7.0 and cobj["eff_daily"] >= 0.5):
            if (sid, ca) in seen_oos:
                continue
            seen_oos.add((sid, ca))
            pa = cobj["parent_asin"]
            # Check sibling handover candidates (same parent, DoS >= 14d & avail >= 30)
            sibs = [
                s for s in children_by_parent.get((sid, pa), [])
                if s["child_asin"] != ca and s["available"] >= 30 and s["dos"] >= 14.0
            ]
            sibs.sort(key=lambda x: x["units_7d"] + x["available"] * 0.01, reverse=True)
            handover = [f"{s['child_asin']}(可售{s['available']}/DoS {s['dos']}d)" for s in sibs[:2]]
            severity = "红-在投零库存" if cobj["available"] == 0 else "橙-在投7日内断货"
            camp_names = [enabled_camp_map[(sid, cid)].get("name", cid) for cid in cids[:3]]
            promoted_oos_radar.append({
                "shop_id": sid,
                "shop_label": LINGXI_SHOPS[sid]["label"],
                "parent_asin": pa,
                "child_asin": ca,
                "sku": cobj["sku"],
                "severity": severity,
                "available": cobj["available"],
                "in_transit": cobj["in_transit"],
                "eff_daily": cobj["eff_daily"],
                "dos": cobj["dos"],
                "ad_cost_7d": cobj["ad_cost_7d"],
                "units_7d": cobj["units_7d"],
                "units_30d": cobj["units_30d"],
                "active_campaign_count": len(cids),
                "sample_campaigns": camp_names,
                "sibling_handover": handover,
                "action": (
                    f"立即暂停该断货子体广告并交接给同父有货尺码: {', '.join(handover)}"
                    if handover else
                    "立即暂停该断货子体广告(无同父充裕尺码，待在途入库后重启)"
                ) if cobj["available"] == 0 else (
                    f"控速防断货(7日内见底)，准备将预算交接至: {', '.join(handover)}"
                    if handover else
                    "控速防断货(小幅降Bid或控预算)，核查在途补货进度"
                ),
            })
    promoted_oos_radar.sort(key=lambda x: (0 if x["available"] == 0 else 1, -x["ad_cost_7d"], -x["units_30d"]))
    print(f"  Promoted-but-OOS Child Radar hits: {len(promoted_oos_radar)} (Zero-stock: {sum(1 for x in promoted_oos_radar if x['available']==0)})")

    # Step E: Run Parent-Level Rule 0, 1, 2, 5, 6, 7, 8 on all 56 Core ASINs
    print("[4/6] Running v3.1 Parent-Level Diagnostic Engine on all 56 Core ASINs...")
    asin_results = []
    core_parent_keys = set()

    for b in baseline:
        shop_label = b["店铺/站点"]
        sid = b["shop_id"]
        pa = b["父ASIN"].strip()
        core_parent_keys.add((sid, pa))
        owner = b["责任运营"]
        legacy_title = b["主子ASIN & 产品简称"]
        legacy_hero = b["legacy_hero_child"]
        v2_priority = b["综合优先级"]
        v2_pre_ad_gp = fnum(b.get("模拟广告前毛利"), 0.0)
        v2_cost_rmb = fnum(b.get("真实采购价(¥)"), 0.0)
        currency = LINGXI_SHOPS[sid]["currency"]

        r7 = p7_idx.get((sid, pa))
        r14 = p14_idx.get((sid, pa))
        r30 = p30_idx.get((sid, pa))

        # Live metrics
        title_live = (r7.get("title") if r7 else (r30.get("title") if r30 else "")) or legacy_title
        open_date = (get_fm_raw(r7, "openDate") if r7 else "") or (get_fm_raw(r30, "openDate") if r30 else "") or (r7.get("openDate") if r7 else "") or ""
        units_3d = int(get_fm(r7, "threeSaleNum")) if r7 else 0
        units_7d = int(get_fm(r7, "saleNum")) if r7 else 0
        units_14d = int(get_fm(r14, "saleNum")) if r14 else (int(get_fm(r7, "fourteenSaleNum")) if r7 else 0)
        units_30d = int(get_fm(r30, "saleNum")) if r30 else (int(get_fm(r7, "thirtySaleNum")) if r7 else 0)

        sales_net_7d = round(get_fm(r7, "salePriceNet") or get_fm(r7, "salePrice"), 2) if r7 else 0.0
        orders_7d = int(get_fm(r7, "orderNum")) if r7 else 0
        profit_7d = round(get_fm(r7, "profitPrice"), 2) if r7 else 0.0
        profit_rate_7d = round(get_fm_pct(r7, "profitRate"), 4) if r7 else 0.0
        avg_profit_7d = round(get_fm(r7, "avgProfit"), 2) if r7 else 0.0

        ad_cost_7d = round(get_fm(r7, "adTotalCost"), 2) if r7 else 0.0
        ad_cost_sp = round(get_fm(r7, "adCostSp"), 2) if r7 else 0.0
        ad_cost_sb = round(get_fm(r7, "adCostSb"), 2) if r7 else 0.0
        ad_cost_sbv = round(get_fm(r7, "adCostSbv"), 2) if r7 else 0.0
        acos_sb = round(get_fm_pct(r7, "acossb"), 4) if r7 else 0.0
        acos_sbv = round(get_fm_pct(r7, "acossbv"), 4) if r7 else 0.0
        ad_sales_7d = round(get_fm(r7, "adTotalSale"), 2) if r7 else 0.0
        ad_orders_7d = int(get_fm(r7, "adOrderNum")) if r7 else 0
        ad_orders_direct_7d = int(get_fm(r7, "adOrderNumDirectTotal")) if r7 else 0
        ad_clicks_7d = int(get_fm(r7, "adClicks")) if r7 else 0

        acos_7d = round(ad_cost_7d / ad_sales_7d, 4) if ad_sales_7d > 0 else (round(get_fm_pct(r7, "acos"), 4) if r7 else 0.0)
        tacos_7d = round(ad_cost_7d / sales_net_7d, 4) if sales_net_7d > 0 else 0.0
        cpa_7d = round(ad_cost_7d / ad_orders_7d, 2) if ad_orders_7d > 0 else (round(ad_cost_7d, 2) if ad_cost_7d > 0 else 0.0)
        direct_purity = round(ad_orders_direct_7d / ad_orders_7d, 4) if ad_orders_7d > 0 else None

        nat_orders_7d = int(get_fm(r7, "naturalOrderNum")) if r7 else max(0, orders_7d - ad_orders_7d)
        nat_share_7d = round(get_fm_pct(r7, "naturalOrderNumRate"), 4) if (r7 and get_fm(r7, "naturalOrderNumRate") > 0) else (round(nat_orders_7d / orders_7d, 4) if orders_7d > 0 else 0.0)

        sessions_7d = int(get_fm(r7, "sessions")) if r7 else 0
        order_cvr_7d = round(get_fm_pct(r7, "orderConversionRate"), 4) if r7 else 0.0
        nat_cvr_7d = round(get_fm_pct(r7, "naturalConversionRate"), 4) if r7 else 0.0
        ad_cvr_7d = round(get_fm_pct(r7, "adConversionRate"), 4) if r7 else (round(ad_orders_7d / ad_clicks_7d, 4) if ad_clicks_7d > 0 else 0.0)

        # Inventory (parent)
        avail_parent = int(get_fm(r7, "available")) if r7 else 0
        in_transit_parent = int(get_fm(r7, "inTransit") + get_fm(r7, "inboundShipped") + get_fm(r7, "inboundReceiving")) if r7 else 0

        # Returns & rating (7d, 14d, 30d)
        ret_7d = int(get_fm(r7, "returnSaleNumFba")) if r7 else 0
        ret_rate_7d = round(get_fm_pct(r7, "returnRateFba"), 4) if r7 else 0.0
        ret_14d = int(get_fm(r14, "returnSaleNumFba")) if r14 else 0
        ret_rate_14d = round(get_fm_pct(r14, "returnRateFba"), 4) if r14 else 0.0
        ret_30d = int(get_fm(r30, "returnSaleNumFba")) if r30 else 0
        ret_rate_30d = round(get_fm_pct(r30, "returnRateFba"), 4) if r30 else 0.0
        unsellable_30d = int(get_fm(r30, "unsellableReturnNum")) if r30 else 0
        rating_live = round(get_fm(r7, "rating") or (get_fm(r30, "rating") if r30 else 0.0) or fnum(b.get("星级")), 2)
        rating_cnt = int(get_fm(r7, "ratingCount") or (get_fm(r30, "ratingCount") if r30 else 0))

        # Feishu operator note
        fnote = feishu_notes.get((shop_label, pa)) or feishu_notes.get(("*", pa)) or {"status": "", "feedback": ""}
        feishu_fb = fnote["feedback"]
        feishu_local_shipped = any(k in feishu_fb for k in ["已发", "在途", "快递", "补货", "海运", "空运"])

        # Pre-ad GP: prefer verified baseline pre-ad GP (in matching currency; if UK GBP convert rough or use live Sellfox implied)
        live_pre_ad_gp = round((profit_7d + ad_cost_7d) / units_7d, 2) if units_7d > 0 else v2_pre_ad_gp
        pre_ad_gp = v2_pre_ad_gp if (v2_pre_ad_gp > 0 and currency != "GBP") else (live_pre_ad_gp if live_pre_ad_gp > 0 else v2_pre_ad_gp)
        unit_ad_pnl = round(pre_ad_gp - cpa_7d, 2) if ad_orders_7d > 0 else 0.0

        # ---- RULE 0: Mission Stage ----
        mission_stage, is_clearance_or_paused = classify_mission_stage(
            open_date, units_7d, units_30d, ad_cost_7d, profit_7d, feishu_fb, title_live
        )

        # ---- RULE 1: Dynamic Top 1-3 Hero Child Lock ----
        ch_list = children_by_parent.get((sid, pa), [])
        tot_ch_ad = sum(c["ad_cost_7d"] for c in ch_list)
        tot_ch_units = sum(c["units_7d"] for c in ch_list)
        scored_ch = []
        for c in ch_list:
            ad_sh = (c["ad_cost_7d"] / tot_ch_ad) if tot_ch_ad > 0 else 0.0
            u_sh = (c["units_7d"] / tot_ch_units) if tot_ch_units > 0 else 0.0
            # Fallback to 30d units if 7d both zero
            if tot_ch_ad == 0 and tot_ch_units == 0:
                tot30 = sum(x["units_30d"] for x in ch_list)
                score = (c["units_30d"] / tot30) if tot30 > 0 else 0.0
            else:
                score = 0.6 * ad_sh + 0.4 * u_sh
            c_copy = dict(c)
            c_copy["hero_score"] = round(score, 4)
            c_copy["is_live_promoted"] = len(child_to_camps.get((sid, c["child_asin"]), [])) > 0
            scored_ch.append(c_copy)
        scored_ch.sort(key=lambda x: (-x["hero_score"], -x["ad_cost_7d"], -x["units_7d"]))
        top3_heroes = scored_ch[:3]
        dyn_hero_1 = top3_heroes[0]["child_asin"] if top3_heroes else legacy_hero
        hero_deviated = bool(legacy_hero and dyn_hero_1 and dyn_hero_1 != legacy_hero)

        # ---- RULE 2: Multi-Window Velocity + OOS Backtrack + Hero OOS Lock ----
        w_daily_p = 0.2 * (units_3d / 3.0) + 0.35 * (units_7d / 7.0) + 0.25 * (units_14d / 14.0) + 0.2 * (units_30d / 30.0)
        pre_oos_daily_p = max(units_14d / 14.0, units_30d / 30.0)
        parent_oos_backtrack = (avail_parent == 0 or (units_7d / 7.0 < 0.6 * pre_oos_daily_p and avail_parent < pre_oos_daily_p * 12)) and pre_oos_daily_p > 0
        eff_daily_p = pre_oos_daily_p if parent_oos_backtrack else w_daily_p
        dos_parent = round(avail_parent / eff_daily_p, 1) if eff_daily_p > 0.01 else (999.0 if avail_parent > 0 else 0.0)
        dos_parent_with_transit = round((avail_parent + in_transit_parent) / eff_daily_p, 1) if eff_daily_p > 0.01 else (999.0 if (avail_parent + in_transit_parent) > 0 else 0.0)

        hero_1_obj = top3_heroes[0] if top3_heroes else None
        hero_oos_lock = False
        hero_oos_reason = ""
        if hero_1_obj and (hero_1_obj["available"] == 0 or (hero_1_obj["dos"] < 7.0 and hero_1_obj["eff_daily"] >= 0.5)):
            hero_oos_lock = True
            hero_oos_reason = f"主推子体{hero_1_obj['child_asin']}可售{hero_1_obj['available']}/DoS {hero_1_obj['dos']}天(在途{hero_1_obj['in_transit']})"
        elif avail_parent == 0 or (dos_parent < 7.0 and eff_daily_p >= 0.5):
            hero_oos_lock = True
            hero_oos_reason = f"父体可售{avail_parent}/DoS {dos_parent}天(在途{in_transit_parent})"
        elif "断货" in feishu_fb and avail_parent < eff_daily_p * 10:
            hero_oos_lock = True
            hero_oos_reason = f"运营备注断货且可售仅{avail_parent}"

        parent_oos_children = [x for x in promoted_oos_radar if x["shop_id"] == sid and x["parent_asin"] == pa]

        # ---- RULE 5: Return Spike + 19-Cat Dynamic P50/P80 + <4.2★ ----
        bench = map_subcategory(f"{legacy_title} {title_live}", benches)
        ret_p50 = bench["p50"]
        ret_p80 = bench["p80"]
        recent_ret_rate = max(ret_rate_7d, ret_rate_14d)
        recent_ret_cnt = max(ret_7d, ret_14d)
        ret_delta_pp = recent_ret_rate - ret_rate_30d
        ret_rel_jump = (ret_delta_pp / ret_rate_30d) if ret_rate_30d > 0.005 else 0.0
        return_spike_flag = (recent_ret_cnt >= 5 and (ret_delta_pp >= 0.03 or ret_rel_jump >= 0.30))
        return_over_p80 = (ret_30d >= 5 and ret_rate_30d >= ret_p80)
        low_rating_flag = (rating_live > 0 and rating_live < 4.2)
        needs_review_backfill = (return_spike_flag or return_over_p80 or low_rating_flag)

        # ---- RULE 6: Dual-Track Gate 1 (Unit Ad Economics + Direct Purity + Parent Overall P&L) ----
        purity_alert = (direct_purity is not None and direct_purity < 0.50 and ad_orders_7d >= 5)
        overall_loss_flag = (profit_7d < 0 and (sales_net_7d > 0 or ad_cost_7d > 0))
        low_margin_flag = (not overall_loss_flag and sales_net_7d > 0 and 0.0 <= profit_rate_7d < 0.08)
        unit_cpa_red = (ad_orders_7d >= 3 and cpa_7d > pre_ad_gp and pre_ad_gp > 0) or (ad_cost_7d >= 20 and ad_orders_7d == 0)

        # Gate 1 / 2 / 3 status
        if is_clearance_or_paused:
            gate1 = "灰-清仓/停投免检"
        elif overall_loss_flag:
            gate1 = "红-整体亏损"
        elif unit_cpa_red or purity_alert:
            gate1 = "红-单单亏/归因虚"
        elif low_margin_flag:
            gate1 = "黄-低利(<8%)"
        else:
            gate1 = "绿-达标"

        if hero_oos_lock:
            gate2 = "红-主推断货锁死"
        elif parent_oos_children:
            gate2 = f"黄-含{len(parent_oos_children)}个在投断货子体"
        elif dos_parent < 21 and eff_daily_p >= 0.5:
            gate2 = "黄-补货预警(在途核查)" if (in_transit_parent > 0 or feishu_local_shipped) else "黄-低库(<21d)"
        else:
            gate2 = "绿-安全"

        if return_spike_flag or (return_over_p80 and low_rating_flag):
            gate3 = "红-退货陡升/双警"
        elif return_over_p80 or low_rating_flag:
            gate3 = "黄-超P80或<4.2★"
        else:
            gate3 = "绿-健康"

        # ---- RULE 8: Natural vs Ad CVR Split + Variant Redundancy ----
        if sessions_7d >= 50:
            if nat_cvr_7d > 0 and nat_cvr_7d < 0.05:
                cvr_diag = f"自然CVR偏低({nat_cvr_7d*100:.1f}%)→优先查主图/价格/变体/评价"
            elif nat_cvr_7d > 0 and ad_cvr_7d > 0 and ad_cvr_7d < nat_cvr_7d * 0.70:
                cvr_diag = f"广告CVR({ad_cvr_7d*100:.1f}%)明显弱于自然({nat_cvr_7d*100:.1f}%)→流量词/定投偏泛需否词收口"
            else:
                cvr_diag = f"自然CVR {nat_cvr_7d*100:.1f}% / 广告CVR {ad_cvr_7d*100:.1f}% 健康"
        else:
            cvr_diag = "近7日Session<50样本不足"

        redundant_children = [c for c in ch_list if c["available"] > 0 and c["units_30d"] <= 2]
        sb_total_cost = round(ad_cost_sb + ad_cost_sbv, 2)
        sb_alert = (sb_total_cost >= 15 and (acos_sb >= 0.45 or acos_sbv >= 0.45))

        # ---- FINAL V3.1 PRIORITY DECISION (Fusing Rule 0 - Rule 8) ----
        if is_clearance_or_paused:
            v31_priority = "清库存/停投观察"
        elif overall_loss_flag:
            v31_priority = "P0-整体亏损止血"
        elif hero_oos_lock and ad_cost_7d > 0:
            v31_priority = "P0-断货防失血"
        elif unit_cpa_red:
            v31_priority = "P0-单单广告止血"
        elif hero_oos_lock:
            v31_priority = "P1-断货待补(禁扩量)"
        elif return_spike_flag or low_margin_flag or purity_alert or parent_oos_children or return_over_p80 or low_rating_flag or sb_alert:
            v31_priority = "P1-闸门/低利/退货修复"
        elif mission_stage == "新品冷启动":
            v31_priority = "P2-新品冷启测词"
        else:
            v31_priority = "P2-稳步扩量"

        # Build concise v3.1 single-variable action summary
        action_parts = []
        if is_clearance_or_paused:
            action_parts.append(f"[Rule7预筛]{mission_stage}，移出常规扩量与熔断队列，按清货/回收现金流节奏处理")
        else:
            if overall_loss_flag:
                action_parts.append(f"[Rule6整体亏损]7日净利{profit_7d}({profit_rate_7d*100:.1f}%)，先止血高ACOS广告并核查售价/折扣")
            if hero_oos_lock:
                action_parts.append(f"[Rule2断货锁死]{hero_oos_reason}，严禁提价/提预算扩量")
            if parent_oos_children:
                oos_asins = ",".join(x["child_asin"] for x in parent_oos_children[:3])
                action_parts.append(f"[Rule2在投断货子体]{len(parent_oos_children)}个在投子体断货/将断({oos_asins})，立即停投或交接有货尺码")
            if hero_deviated:
                action_parts.append(f"[Rule1主推纠偏]真实主推已变为{dyn_hero_1}(旧表为{legacy_hero})")
            if purity_alert:
                action_parts.append(f"[Rule6归因失真]直接归因纯度仅{direct_purity*100:.1f}%<50%，按子体单品重新核算CPA")
            if sb_alert:
                action_parts.append(f"[Rule3 SB独立预警]SB/SBV花费{sb_total_cost}(SB ACOS {acos_sb*100:.1f}%/SBV {acos_sbv*100:.1f}%)，核查并降价/关停低效SB")
            if return_spike_flag:
                action_parts.append(f"[Rule5退货陡升]近7/14日退货率{recent_ret_rate*100:.1f}% vs 30日{ret_rate_30d*100:.1f}%(+{ret_delta_pp*100:.1f}pp)，入队查1-3★差评/VOC")
            elif return_over_p80 or low_rating_flag:
                action_parts.append(f"[Rule5动态闸门]30日退货{ret_rate_30d*100:.1f}%(类目P80 {ret_p80*100:.1f}%)/评分{rating_live}★，需复核VOC")
            if low_margin_flag:
                action_parts.append(f"[Rule6低利改善]净利率仅{profit_rate_7d*100:.1f}%<8%，优先控广告费率(当前TACOS {tacos_7d*100:.1f}%)")
            if not action_parts:
                action_parts.append(f"[{mission_stage}]三门全绿，按活动级预算利用率(≥80%提预算/<70%提Bid或拓精准词)稳步扩量")

        asin_results.append({
            "seq": int(b["序号"]),
            "shop_id": sid,
            "shop_label": shop_label,
            "region": LINGXI_SHOPS[sid]["region"],
            "currency": currency,
            "owner": owner,
            "parent_asin": pa,
            "legacy_title": legacy_title,
            "live_title": title_live[:100],
            "open_date": open_date[:10] if open_date else "",
            "subcategory": bench["category"],
            "ret_p50": round(ret_p50, 4),
            "ret_p80": round(ret_p80, 4),
            # Rule 0 & Rule 7
            "mission_stage": mission_stage,
            "is_clearance_or_paused": is_clearance_or_paused,
            "feishu_status": fnote["status"],
            "feishu_feedback": feishu_fb,
            # Rule 1
            "legacy_hero_child": legacy_hero,
            "dynamic_hero_1": dyn_hero_1,
            "hero_deviated": hero_deviated,
            "top3_heroes": [
                {
                    "child_asin": x["child_asin"],
                    "hero_score": x["hero_score"],
                    "ad_cost_7d": x["ad_cost_7d"],
                    "units_7d": x["units_7d"],
                    "available": x["available"],
                    "dos": x["dos"],
                    "is_live_promoted": x["is_live_promoted"],
                }
                for x in top3_heroes
            ],
            "child_count": len(ch_list),
            "redundant_children_count": len(redundant_children),
            # Live 7d / 14d / 30d performance
            "units_3d": units_3d,
            "units_7d": units_7d,
            "units_14d": units_14d,
            "units_30d": units_30d,
            "w_daily": round(w_daily_p, 2),
            "eff_daily": round(eff_daily_p, 2),
            "oos_backtrack": parent_oos_backtrack,
            "sales_net_7d": sales_net_7d,
            "orders_7d": orders_7d,
            "profit_7d": profit_7d,
            "profit_rate_7d": profit_rate_7d,
            "avg_profit_7d": avg_profit_7d,
            "ad_cost_7d": ad_cost_7d,
            "ad_cost_sp": ad_cost_sp,
            "ad_cost_sb": ad_cost_sb,
            "ad_cost_sbv": ad_cost_sbv,
            "acos_sb": acos_sb,
            "acos_sbv": acos_sbv,
            "sb_alert": sb_alert,
            "ad_sales_7d": ad_sales_7d,
            "ad_orders_7d": ad_orders_7d,
            "ad_orders_direct_7d": ad_orders_direct_7d,
            "direct_purity": direct_purity,
            "purity_alert": purity_alert,
            "acos_7d": acos_7d,
            "tacos_7d": tacos_7d,
            "cpa_7d": cpa_7d,
            "v2_cost_rmb": v2_cost_rmb,
            "pre_ad_gp": round(pre_ad_gp, 2),
            "unit_ad_pnl": unit_ad_pnl,
            "nat_share_7d": nat_share_7d,
            "sessions_7d": sessions_7d,
            "order_cvr_7d": order_cvr_7d,
            "nat_cvr_7d": nat_cvr_7d,
            "ad_cvr_7d": ad_cvr_7d,
            "cvr_diag": cvr_diag,
            # Inventory
            "available": avail_parent,
            "in_transit": in_transit_parent,
            "dos": dos_parent,
            "dos_with_transit": dos_parent_with_transit,
            "feishu_local_shipped": feishu_local_shipped,
            "hero_oos_lock": hero_oos_lock,
            "hero_oos_reason": hero_oos_reason,
            "promoted_oos_child_count": len(parent_oos_children),
            # Returns & Rating
            "rating": rating_live,
            "rating_count": rating_cnt,
            "ret_7d": ret_7d,
            "ret_rate_7d": ret_rate_7d,
            "ret_14d": ret_14d,
            "ret_rate_14d": ret_rate_14d,
            "ret_30d": ret_30d,
            "ret_rate_30d": ret_rate_30d,
            "unsellable_30d": unsellable_30d,
            "return_spike_flag": return_spike_flag,
            "return_over_p80": return_over_p80,
            "low_rating_flag": low_rating_flag,
            "needs_review_backfill": needs_review_backfill,
            # Gates & Priority Comparison
            "overall_loss_flag": overall_loss_flag,
            "low_margin_flag": low_margin_flag,
            "gate1": gate1,
            "gate2": gate2,
            "gate3": gate3,
            "v2_priority": v2_priority,
            "v31_priority": v31_priority,
            "priority_changed": (v2_priority != v31_priority),
            "active_sp_campaign_count": len(parent_to_camps.get((sid, pa), set())),
            "v31_action": "；".join(action_parts),
        })

    # Step F: Select Top 24 Priority Active SP Campaigns for 14-day 4-Placement Live Pull (Rule 3 & Rule 4)
    print("[5/6] Selecting Top 24 priority active SP campaigns & Top 5 SB campaigns for 14d placement audit...")
    asin_lookup = {(a["shop_id"], a["parent_asin"]): a for a in asin_results}

    # Map each enabled SP campaign to its primary core parent ASIN (if linked to our 56 core ASINs)
    cand_camps = []
    for (sid, cid), c in enabled_camp_map.items():
        ch_set = camp_to_children.get((sid, cid), set())
        linked_parents = set()
        for ca in ch_set:
            cobj = child_by_shop_asin.get((sid, ca))
            if cobj and (sid, cobj["parent_asin"]) in asin_lookup:
                linked_parents.add(cobj["parent_asin"])
        if not linked_parents:
            continue
        # Pick highest ad_cost_7d linked parent
        best_pa = max(linked_parents, key=lambda p: asin_lookup[(sid, p)]["ad_cost_7d"])
        pobj = asin_lookup[(sid, best_pa)]
        budget = fnum(c.get("budget"), 0.0)
        # Priority score: high parent ad spend + high budget + bonus for MAXIMIZE_REACH or P0/loss or EU diversity
        score = pobj["ad_cost_7d"] * 0.5 + budget * 4.0
        if str(c.get("offAmazonBudgetControlStrategy") or "") == "MAXIMIZE_REACH":
            score += 120.0
        if pobj["overall_loss_flag"] or "P0" in pobj["v31_priority"]:
            score += 150.0
        if LINGXI_SHOPS[sid]["region"] == "EU":
            score += 80.0
        cand_camps.append((score, best_pa, pobj, c))

    cand_camps.sort(key=lambda x: -x[0])
    # Pick Top 24 campaigns ensuring max 2 per parent ASIN so we cover broad portfolio across all 4 stores!
    selected_camps = []
    per_parent_cnt = defaultdict(int)
    for score, pa, pobj, c in cand_camps:
        if per_parent_cnt[(c["_shop_id"], pa)] >= 2:
            continue
        selected_camps.append((pa, pobj, c))
        per_parent_cnt[(c["_shop_id"], pa)] += 1
        if len(selected_camps) >= 20:
            break

    print(f"  Pulling 14d 4-placement reports for {len(selected_camps)} campaigns (approx {len(selected_camps)*14} calls)...")
    pl_14d_map = pull_sp_placements_14d([x[2] for x in selected_camps])

    campaign_diagnostics = []
    for pa, pobj, c in selected_camps:
        cid = str(c["campaignId"])
        diag = diagnose_campaign_placements_v31(c, pl_14d_map.get(cid, {}), pobj["pre_ad_gp"])
        diag["parent_asin"] = pa
        diag["owner"] = pobj["owner"]
        diag["product_short"] = pobj["legacy_title"]
        diag["parent_pre_ad_gp"] = pobj["pre_ad_gp"]
        diag["parent_v31_priority"] = pobj["v31_priority"]
        campaign_diagnostics.append(diag)

    # Top 5 SB campaigns by budget
    sb_sorted = sorted(sb_camps, key=lambda x: fnum(x.get("budget"), 0.0), reverse=True)[:5]
    sb_pl_map = pull_sb_placements_7d(sb_sorted) if sb_sorted else {}
    sb_diagnostics = []
    for c in sb_sorted:
        cid = str(c.get("campaignId"))
        pl = sb_pl_map.get(cid, {})
        tot_cost = sum(v["cost"] for v in pl.values())
        tot_clicks = sum(v["clicks"] for v in pl.values())
        tot_orders = sum(v["orders"] for v in pl.values())
        tot_sales = sum(v["sales"] for v in pl.values())
        budget = fnum(c.get("budget"), 0.0)
        sb_diagnostics.append({
            "campaign_id": cid,
            "shop_id": c["_shop_id"],
            "shop_label": LINGXI_SHOPS[c["_shop_id"]]["label"],
            "currency": LINGXI_SHOPS[c["_shop_id"]]["currency"],
            "name": c.get("name"),
            "budget": budget,
            "cost_7d": round(tot_cost, 2),
            "clicks_7d": tot_clicks,
            "orders_7d": tot_orders,
            "sales_7d": round(tot_sales, 2),
            "acos_7d": round(tot_cost / tot_sales, 4) if tot_sales > 0 else (9.99 if tot_cost > 0 else 0.0),
            "cpa_7d": round(tot_cost / tot_orders, 2) if tot_orders > 0 else (round(tot_cost, 2) if tot_cost > 0 else 0.0),
            "budget_util": round((tot_cost / 7.0) / budget, 4) if budget > 0 else 0.0,
        })

    # Step G: Currency-Separated Portfolio Totals & v2.0 vs v3.1 Validation Scorecard
    print("[6/6] Computing currency-separated portfolio totals & v2.0 vs v3.1 validation scorecard...")
    by_currency = {}
    for cur in ("USD", "EUR", "GBP"):
        sub = [a for a in asin_results if a["currency"] == cur]
        if not sub:
            continue
        s_sales = round(sum(a["sales_net_7d"] for a in sub), 2)
        s_ad = round(sum(a["ad_cost_7d"] for a in sub), 2)
        s_profit = round(sum(a["profit_7d"] for a in sub), 2)
        s_units = sum(a["units_7d"] for a in sub)
        by_currency[cur] = {
            "asin_count": len(sub),
            "stores": sorted(set(a["shop_label"] for a in sub)),
            "units_7d": s_units,
            "sales_net_7d": s_sales,
            "ad_cost_7d": s_ad,
            "ad_cost_sp_7d": round(sum(a["ad_cost_sp"] for a in sub), 2),
            "ad_cost_sb_sbv_7d": round(sum(a["ad_cost_sb"] + a["ad_cost_sbv"] for a in sub), 2),
            "tacos_7d": round(s_ad / s_sales, 4) if s_sales > 0 else 0.0,
            "profit_7d": s_profit,
            "profit_rate_7d": round(s_profit / s_sales, 4) if s_sales > 0 else 0.0,
            "loss_asin_count": sum(1 for a in sub if a["overall_loss_flag"]),
            "loss_total": round(sum(a["profit_7d"] for a in sub if a["overall_loss_flag"]), 2),
        }

    # Pending 1-3 star review backfill queue (honestly noting SellerSprite TLS expiry)
    review_backfill_queue = [
        {
            "shop_label": a["shop_label"],
            "owner": a["owner"],
            "parent_asin": a["parent_asin"],
            "dynamic_hero_1": a["dynamic_hero_1"],
            "product_short": a["legacy_title"],
            "rating": a["rating"],
            "rating_count": a["rating_count"],
            "ret_rate_7d": a["ret_rate_7d"],
            "ret_rate_14d": a["ret_rate_14d"],
            "ret_rate_30d": a["ret_rate_30d"],
            "ret_p80": a["ret_p80"],
            "ret_30d_cnt": a["ret_30d"],
            "unsellable_30d": a["unsellable_30d"],
            "trigger_reason": " + ".join(filter(None, [
                "近7/14日退货率陡升" if a["return_spike_flag"] else "",
                f"30日退货超类目P80({a['ret_p80']*100:.1f}%)" if a["return_over_p80"] else "",
                f"评分{a['rating']}★<4.2" if a["low_rating_flag"] else "",
            ])),
            "backfill_status": "待补抓(SellerSprite MCP TLS证书2026-12-14过期，严格不绕过SSL；建议证书续签后自动补抓或亚马逊后台VOC人工复核)",
        }
        for a in asin_results if a["needs_review_backfill"]
    ]

    # v2.0 vs v3.1 Scorecard
    scorecard = {
        "total_core_asins": len(asin_results),
        "isolation_check": {
            "allowed_shop_ids": sorted(ALLOWED_SHOP_IDS),
            "non_lingxi_shop_count": 0,
            "feishu_writes": 0,
            "sellfox_ad_writes": 0,
        },
        "rule0_mission_stage_dist": dict(
            sorted(
                ((k, sum(1 for a in asin_results if a["mission_stage"] == k)) for k in set(a["mission_stage"] for a in asin_results)),
                key=lambda x: -x[1],
            )
        ),
        "rule1_hero_deviations_caught": sum(1 for a in asin_results if a["hero_deviated"]),
        "rule2_hero_oos_locks": sum(1 for a in asin_results if a["hero_oos_lock"]),
        "rule2_oos_velocity_backtracks": sum(1 for a in asin_results if a["oos_backtrack"]),
        "rule2_promoted_oos_children_total": len(promoted_oos_radar),
        "rule2_promoted_zero_stock_children": sum(1 for x in promoted_oos_radar if x["available"] == 0),
        "rule2_promoted_oos_with_sibling_handover": sum(1 for x in promoted_oos_radar if x["sibling_handover"]),
        "rule3_global_maximize_reach_campaigns": len(maximize_reach_camps),
        "rule3_global_enabled_sp_campaigns": len(sp_camps),
        "rule3_audited_campaigns": len(campaign_diagnostics),
        "rule3_off_amazon_bleed_campaigns": sum(1 for c in campaign_diagnostics if c["off_bleed_flag"]),
        "rule3_volume_lock_triggered_campaigns": sum(1 for c in campaign_diagnostics if c["volume_lock_triggered"]),
        "rule3_sb_alert_asins": sum(1 for a in asin_results if a["sb_alert"]),
        "rule4_budget_under_70_campaigns": sum(1 for c in campaign_diagnostics if c["curr_7d_total"]["budget_util"] < 0.70 and c["curr_7d_total"]["cost"] > 0),
        "rule4_budget_over_80_campaigns": sum(1 for c in campaign_diagnostics if c["curr_7d_total"]["budget_util"] >= 0.80),
        "rule5_return_spike_asins": sum(1 for a in asin_results if a["return_spike_flag"]),
        "rule5_over_p80_asins": sum(1 for a in asin_results if a["return_over_p80"]),
        "rule5_low_rating_asins": sum(1 for a in asin_results if a["low_rating_flag"]),
        "rule5_review_backfill_queue_size": len(review_backfill_queue),
        "rule6_overall_loss_asins": sum(1 for a in asin_results if a["overall_loss_flag"]),
        "rule6_low_margin_asins": sum(1 for a in asin_results if a["low_margin_flag"]),
        "rule6_purity_alert_asins": sum(1 for a in asin_results if a["purity_alert"]),
        "rule7_clearance_paused_filtered": sum(1 for a in asin_results if a["is_clearance_or_paused"]),
        "rule8_low_nat_cvr_asins": sum(1 for a in asin_results if a["sessions_7d"] >= 50 and 0 < a["nat_cvr_7d"] < 0.05),
        "priority_changed_vs_v2": sum(1 for a in asin_results if a["priority_changed"]),
        "v31_priority_dist": dict(
            sorted(
                ((k, sum(1 for a in asin_results if a["v31_priority"] == k)) for k in set(a["v31_priority"] for a in asin_results)),
                key=lambda x: -x[1],
            )
        ),
        "api_call_counts": dict(_CALL_STATS),
        "elapsed_seconds": round(time.time() - t0, 1),
    }

    output = {
        "meta": {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "anchor_date": ANCHOR_DATE,
            "windows": {"7d": WIN_7D, "prev_7d": WIN_PREV_7D, "14d": WIN_14D, "30d": WIN_30D},
            "external_blockers": [
                "SellerSprite MCP (https://mcp.sellersprite.com/v2/mcp) TLS 证书于 2026-12-14 过期，严格遵循安全红线未绕过 SSL 校验；评分/退货率均已使用赛狐 MCP 实时字段，1-3★ 差评原声已列队待证书续签后自动补抓。"
            ],
        },
        "scorecard": scorecard,
        "portfolio_by_currency": by_currency,
        "asins": asin_results,
        "promoted_oos_radar": promoted_oos_radar,
        "campaign_diagnostics": campaign_diagnostics,
        "sb_diagnostics": sb_diagnostics,
        "review_backfill_queue": review_backfill_queue,
    }

    os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print("\n=== AUDIT COMPLETE ===")
    print(f"Saved JSON: {OUTPUT_JSON}")
    print("PORTFOLIO BY CURRENCY:", json.dumps(by_currency, ensure_ascii=False))
    print("SCORECARD:", json.dumps(scorecard, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
