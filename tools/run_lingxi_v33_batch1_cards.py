# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) Operational Action-Card Engine — v3.3 Batch-1 (Read-Only Live Run)
Implements:
  - v3.2 confirmed thresholds (Healthy Net Margin >= 10%, transparent 3-Gate values,
    tiered DoS gating, 3-branch OOS child handling + post-OOS spend check,
    worst-efficiency placement cut, 3-condition AND return spike gate,
    3-branch 0%-10% low-margin routing, new-launch DoS>=14d & <=$150 controlled-loss).
  - v3.3 Multi-Card Parallel Architecture (NO if/elif swallowing):
    1) Base Ops Cards (v3.2 rules)
    2) Inventory Extension Cards (Restock PO / Overstock & LTSF / Stuck FBA Shipments)
    3) Promotion & Deal Cards (Expiring/Suppressed Coupons·Deals·VIP / BD·LD Opportunities)
    4) Review Change Cards (New 1-3★ negative reviews / Rating drop / Deleted reviews)
    5) FBA Fulfillment Fee Jump Cards (7d vs prior-month actual fee jump / sibling tier jump)
    6) Listing Anomaly Cards (Lost BuyBox / In-stock Inactive·Suppressed / Failed change logs)
  - Quota Control: Max 3 cards per Parent ASIN per day, Max 20 cards per Operator per day
    (remaining cards routed to Backlog Pool / 待办池).

STRICTLY READ-ONLY: NEVER writes to Feishu, NEVER writes to Sellfox ads,
strictly isolated to Lingxi 8 whitelisted shop IDs.
"""

import csv
import json
import math
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from ss_traffic_trend import ensure_trend_cache, get_product_trend

# ============================================================
# 1. CONFIG & STRICT COMPANY ISOLATION
# ============================================================
MCP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json")
CONTRACTS_PATH = os.path.join(LINGXI_DATA_DIR, "sellfox_contracts_v33.json")
BASELINE_CSV = os.path.join(LINGXI_DATA_DIR, "全四店56款运营分析_v2.0_20261201-1208", "01_灵犀四店经营总览与三道闸门.csv")
BENCHMARK_CSV = os.path.join(REPO_ROOT, "data", "benchmarks", "退货率与经营约束基准表_v1.0", "01_二级品类经营约束基准总表.csv")
FEISHU_JSON = os.path.join(LINGXI_DATA_DIR, "feishu_feedback_latest.json")
ONLINE_PRODUCTS_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_online_products_latest.json")
PROFILE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_product_profiles_latest.json")
OUTPUT_JSON_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_latest.json")

LINGXI_SHOPS = {
    "56706": {"label": "48-US", "sf_name": "AMAZON-48-US", "region": "US", "currency": "USD"},
    "49440": {"label": "28-US", "sf_name": "AMAZON-28-US", "region": "US", "currency": "USD"},
    "56580": {"label": "29-US", "sf_name": "AMAZON-29-US", "region": "US", "currency": "USD"},
    "57143": {"label": "21-EU-DE", "sf_name": "Amazon-21-EU-DE", "region": "EU", "currency": "EUR"},
    "57140": {"label": "21-EU-UK", "sf_name": "Amazon-21-EU-UK", "region": "EU", "currency": "GBP"},
    "57141": {"label": "21-EU-FR", "sf_name": "Amazon-21-EU-FR", "region": "EU", "currency": "EUR"},
    "57139": {"label": "21-EU-ES", "sf_name": "Amazon-21-EU-ES", "region": "EU", "currency": "EUR"},
    "57142": {"label": "21-EU-IT", "sf_name": "Amazon-21-EU-IT", "region": "EU", "currency": "EUR"},
}
ALLOWED_SHOP_IDS = set(LINGXI_SHOPS.keys())
ALLOWED_SHOP_INTS = [int(x) for x in LINGXI_SHOPS.keys()]
LABEL_TO_SHOP_ID = {v["label"]: k for k, v in LINGXI_SHOPS.items()}
SFNAME_TO_SHOP_ID = {v["sf_name"].upper(): k for k, v in LINGXI_SHOPS.items()}
FX_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}

# Dynamic date anchor (override with env LINGXI_ANCHOR_DATE=YYYY-MM-DD; defaults to today)
ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
ANCHOR_DT = date.fromisoformat(ANCHOR_DATE)
OUTPUT_JSON = os.path.join(LINGXI_DATA_DIR, f"lingxi_v33_batch1_cards_{ANCHOR_DT.strftime('%Y%m%d')}.json")

# Mature windows excluding T-0 and T-1 attribution lag
WIN_7D = ((ANCHOR_DT - timedelta(days=8)).isoformat(), (ANCHOR_DT - timedelta(days=2)).isoformat())
WIN_7D_TAG = f"{WIN_7D[0].replace('-', '')}_{WIN_7D[1].replace('-', '')[4:]}"
PLACEMENT_XLSX = os.path.join(LINGXI_DATA_DIR, f"lingxi_sp_placements_{WIN_7D_TAG}.xlsx")
WIN_PREV_7D = ((ANCHOR_DT - timedelta(days=15)).isoformat(), (ANCHOR_DT - timedelta(days=9)).isoformat())
WIN_14D = ((ANCHOR_DT - timedelta(days=15)).isoformat(), (ANCHOR_DT - timedelta(days=2)).isoformat())
WIN_30D = ((ANCHOR_DT - timedelta(days=31)).isoformat(), (ANCHOR_DT - timedelta(days=2)).isoformat())
WIN_POST_OOS_2D = ((ANCHOR_DT - timedelta(days=2)).isoformat(), (ANCHOR_DT - timedelta(days=1)).isoformat())
PRIOR_MONTH_YYYYMM = (ANCHOR_DT.replace(day=1) - timedelta(days=1)).strftime("%Y%m")
WIN_7D_YYYYMMDD = (WIN_7D[0].replace("-", ""), WIN_7D[1].replace("-", ""))
PROMO_START = (ANCHOR_DT - timedelta(days=30)).isoformat()
PROMO_END = (ANCHOR_DT + timedelta(days=75)).isoformat()
LTSF_START = (ANCHOR_DT - timedelta(days=60)).isoformat()
SHIP_START = (ANCHOR_DT - timedelta(days=120)).isoformat()

# Confirmed v3.2 / v3.3 thresholds
HEALTHY_NET_MARGIN = 0.10        # >= 10% healthy, 0%-10% yellow, <0% red
MAX_CARDS_PER_ASIN = 3
MAX_CARDS_PER_OWNER = 20
FBA_FEE_JUMP_ABS = 0.25          # >= 0.25 local currency AND >= +8% (same-caliber actual vs actual)
FBA_FEE_JUMP_PCT = 0.08          # >= +8%
SIBLING_FEE_JUMP_ABS = 0.45      # >= 0.45 above parent median
SIBLING_FEE_JUMP_PCT = 0.15      # >= +15% above parent median
RAW_SNAPSHOT_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_raw_snapshot_20261215.json")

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
    "openDate", "saleNum", "salePrice", "salePriceNet", "orderNum",
    "profitPrice", "profitRate", "adTotalCost", "adOrderNum",
    "naturalOrderNum", "naturalOrderNumRate", "orderConversionRate",
    "returnSaleNumFba", "returnRateFba", "unsellableReturnNum", "rating", "ratingCount"
]
METRICS_CHILD_7D = [
    "sku", "threeSaleNum", "sevenSaleNum", "fourteenSaleNum", "thirtySaleNum",
    "saleNum", "salePriceNet", "adTotalCost", "profitPrice",
    "available", "inTransit", "inboundShipped", "inboundReceiving",
    "returnSaleNumFba", "returnRateFba"
]
METRICS_CHILD_2D = ["adTotalCost", "adClicks", "saleNum"]

# ============================================================
# 2. SELF-HEALING SELLFOX MCP CLIENT
# ============================================================
_LAST_CALL_TS = defaultdict(float)
_TOOL_LOCKS = defaultdict(threading.Lock)
_CONTRACT_LOCK = threading.Lock()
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
try:
    CONTRACTS_CACHE = json.load(open(CONTRACTS_PATH, encoding="utf-8"))
except Exception:
    CONTRACTS_CACHE = {}


def _http_mcp(name, arguments, timeout=60):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode("utf-8"), headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    for line in raw.splitlines():
        if line.startswith("data:"):
            obj = json.loads(line[5:].strip())
            txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
            return json.loads(txt) if txt else obj
    obj = json.loads(raw)
    txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
    return json.loads(txt) if txt else obj


def get_contract_version(tool_id, force_refresh=False):
    with _CONTRACT_LOCK:
        if not force_refresh and tool_id in CONTRACTS_CACHE and CONTRACTS_CACHE[tool_id].get("contract_version"):
            return CONTRACTS_CACHE[tool_id]["contract_version"]
        cursor, found, parts = None, None, []
        while True:
            time.sleep(0.28)
            args = {"tool_ids": [tool_id], "detail": False}
            if cursor:
                args["cursor"] = cursor
            res = _http_mcp("sf_describe", args)
            for t in res.get("tools") or []:
                if t.get("tool_id") == tool_id:
                    found = t
            for p in res.get("contract_parts") or []:
                if p.get("tool_id") == tool_id:
                    parts.append(p)
            cursor = res.get("next_cursor")
            if found or not cursor:
                break
        if not found and parts:
            parts.sort(key=lambda x: x.get("part_index", 0))
            found = json.loads("".join(p.get("json_fragment", "") for p in parts))
        if not found or not found.get("contract_version"):
            raise RuntimeError(f"Unable to fetch contract for {tool_id}")
        CONTRACTS_CACHE[tool_id] = found
        json.dump(CONTRACTS_CACHE, open(CONTRACTS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return found["contract_version"]


def assert_isolation(params):
    for key in ("shop_id",):
        if key in params and params[key] is not None:
            assert str(params[key]) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {params[key]}"
    for key in ("shop_id_list", "shop_ids"):
        if key in params and params[key] is not None:
            for sid in params[key]:
                assert str(sid) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {sid}"


def sf_exec(tool_id, params, options=None, retries=3):
    assert_isolation(params)
    cv = get_contract_version(tool_id, force_refresh=False)
    for attempt in range(retries):
        with _TOOL_LOCKS[tool_id]:
            now = time.time()
            elapsed = now - _LAST_CALL_TS[tool_id]
            if elapsed < 0.29:
                time.sleep(0.29 - elapsed)
            _LAST_CALL_TS[tool_id] = time.time()
        _CALL_STATS[tool_id] += 1
        args = {"tool_id": tool_id, "contract_version": cv, "params": params}
        if options is not None:
            args["options"] = options
        try:
            res = _http_mcp("sf_execute", args, timeout=60)
            if res.get("error_code") == "CONTRACT_VERSION_MISMATCH":
                cv = get_contract_version(tool_id, force_refresh=True)
                continue
            if res.get("status") == "failed" and res.get("retryable") and attempt < retries - 1:
                time.sleep(0.6 * (attempt + 1))
                continue
            return res
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(0.8 * (attempt + 1))
                continue
            return {"status": "error", "message": str(e), "data": None}
    return {"status": "error", "message": "retries exhausted", "data": None}


# ============================================================
# 3. UTILITY HELPERS
# ============================================================
def fnum(val, default=0.0):
    if val is None or val == "" or val == "--" or val == "-":
        return default
    try:
        s = str(val).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip()
        return float(s) if s else default
    except Exception:
        return default


def cur_sym(currency):
    return {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, "$")


def get_fm(row, key, default=0.0):
    cell = (row.get("fieldsMap") or {}).get(key)
    return fnum(cell.get("currValue"), default) if isinstance(cell, dict) else default


def get_fm_pct(row, key, default=0.0):
    return get_fm(row, key, default) / 100.0


def get_fm_raw(row, key, default=""):
    cell = (row.get("fieldsMap") or {}).get(key)
    if not isinstance(cell, dict):
        return default
    v = cell.get("currValue")
    return "" if v is None else str(v)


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


OWNER_OVERRIDES = {
    "B0H8CW9QTC": "林倩芬",
    "B0HN23HMQM": "黄柳怡",
    "B0HT3PPX63": "黄柳怡",
    "B0H4T7ZR1T": "黄柳怡",
    "B0H3C23JGL": "黄柳怡",
    "B0HQH9X9N3": "林倩芬",
    "B0HQH6FT1G": "林倩芬",
    "B0HTBGXML4": "林倩芬",
    "B0HQHYP1Y3": "林倩芬",
    "B0FR27RQHQ": "孙子琴",
    "B0HQJ12MDT": "孙子琴",
    "B0HQHVDGRX": "孙子琴",
    "B0G1Y2JJHC": "肖雨(21EU)",
}
UNCERTAIN_OWNER_LABEL = "待认领(归属待确认)"
EXCLUDED_OWNER_LABEL = "非灵犀/不纳管"


def load_confirmed_overrides_from_profile():
    """v3.7: Read operator/manager-confirmed `人工确认·责任运营` AND `人工标注·产品阶段(清库存打标)` live from Feishu profile table (with local cache fallback)."""
    owners_out = {}
    stages_out = {}
    if os.path.exists(PROFILE_JSON):
        try:
            data = json.load(open(PROFILE_JSON, encoding="utf-8"))
            for _k, p in (data.get("profiles") or {}).items():
                sh = str(p.get("shop_label") or "").strip()
                pa = str(p.get("parent_asin") or "").strip()
                co = str(p.get("confirmed_owner") or "").strip()
                ls = str(p.get("lifecycle_stage") or "").strip()
                if co and sh and pa:
                    owners_out[(sh, pa)] = co
                if ls and sh and pa:
                    stages_out[(sh, pa)] = ls
        except Exception:
            pass
    # Live read-only pull from Feishu profile table so any same-day manual claim or clearance tag takes effect IMMEDIATELY!
    try:
        fs_cfg_p = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
        if os.path.exists(fs_cfg_p):
            fcfg = json.load(open(fs_cfg_p, encoding="utf-8-sig"))
            prof_tid = fcfg.get("v33_profile_table_id")
            app_tok = fcfg.get("bitable_app_token")
            if prof_tid and app_tok and fcfg.get("app_id") and fcfg.get("app_secret"):
                treq = urllib.request.Request(
                    "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                    data=json.dumps({"app_id": fcfg["app_id"], "app_secret": fcfg["app_secret"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json; charset=utf-8"}, method="POST",
                )
                with urllib.request.urlopen(treq, timeout=12) as resp:
                    tok = json.loads(resp.read().decode("utf-8")).get("tenant_access_token")
                if tok:
                    pt = ""
                    while True:
                        q = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{app_tok}/tables/{prof_tid}/records?page_size=200"
                        if pt:
                            q += f"&page_token={pt}"
                        rreq = urllib.request.Request(q, headers={"Authorization": f"Bearer {tok}"})
                        with urllib.request.urlopen(rreq, timeout=15) as rresp:
                            rd = json.loads(rresp.read().decode("utf-8"))
                        if rd.get("code") != 0:
                            break
                        for rec in (rd.get("data") or {}).get("items") or []:
                            fd = rec.get("fields") or {}
                            prod_col = str(fd.get("产品与店铺") or "").strip()
                            sh = prod_col.split("｜")[0].strip() if "｜" in prod_col else ""
                            pa = str(fd.get("父ASIN") or "").strip() or (prod_col.split("｜")[-1].strip() if "｜" in prod_col else "")
                            if not (sh and pa):
                                continue
                            co = str(fd.get("人工确认·责任运营") or "").strip()
                            ls = str(fd.get("人工标注·产品阶段(清库存打标)") or "").strip()
                            if co:
                                owners_out[(sh, pa)] = co
                            if ls:
                                stages_out[(sh, pa)] = ls
                        if not (rd.get("data") or {}).get("has_more"):
                            break
                        pt = rd["data"].get("page_token") or ""
    except Exception:
        pass
    return owners_out, stages_out


def make_short_name_from_title(title, parent_asin):
    """Build a crisp <=26 char display short_name for dynamically auto-enrolled new launches."""
    t = re.sub(r"\s+", " ", str(title or "").strip())
    if not t:
        return f"新品 {parent_asin}"
    t = re.sub(r"^(?:GEMQUEEN|MUSECLOUD|BOOTMOON|SLLAISS|LINGXI|FOR)\s+", "", t, flags=re.I)
    t = re.split(r"[,|–—\-]{1,2}\s*", t)[0].strip() or t
    return (t[:24] + "…") if len(t) > 25 else t


def map_owner_group(raw_owner, shop_label, parent_asin="", live_dev_name="", confirmed_owner="", allow_uncertain=False):
    co = str(confirmed_owner or "").strip()
    if co in ("林倩芬", "孙子琴", "肖雨(21EU)", "黄柳怡"):
        return co, False
    pa = str(parent_asin or "").strip()
    if pa in OWNER_OVERRIDES:
        return OWNER_OVERRIDES[pa], False
    if "21-EU" in str(shop_label or ""):
        return "肖雨(21EU)", False
    ld = str(live_dev_name or "")
    if "黄柳怡" in ld:
        return "黄柳怡", False
    if "林倩芬" in ld:
        return "林倩芬", False
    if "孙子琴" in ld:
        return "孙子琴", False
    if "肖雨" in ld:
        return "肖雨(21EU)", False
    s = str(raw_owner or "")
    if "黄柳怡" in s:
        return "黄柳怡", False
    if "林倩芬" in s:
        return "林倩芬", False
    if "孙子琴" in s:
        return "孙子琴", False
    if "肖雨" in s or "公共" in s:
        return "肖雨(21EU)", False
    if allow_uncertain:
        return UNCERTAIN_OWNER_LABEL, True
    return "林倩芬", False


def parse_dt_safe(s):
    if not s:
        return None
    s = str(s).strip()[:10]
    try:
        return date.fromisoformat(s)
    except Exception:
        return None


def load_baseline():
    with open(BASELINE_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    headers = rows[4]
    out = []
    for r in rows[5:]:
        if r and r[0].strip().isdigit():
            d = dict(zip(headers, r))
            m = re.search(r"\((B0[A-Z0-9]{8})\)", d.get("主子ASIN & 产品简称", ""))
            d["legacy_hero_child"] = m.group(1) if m else ""
            d["shop_id"] = LABEL_TO_SHOP_ID.get(d["店铺/站点"], "")
            d["short_name"] = d.get("主子ASIN & 产品简称", "").split(" (B0")[0].strip()
            out.append(d)
    return out


def load_benchmarks():
    with open(BENCHMARK_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    benches = []
    for r in rows[6:]:
        if r and r[0].strip() and len(r) >= 6:
            name = r[0].strip()
            if name.startswith(("总计", "说明", "注")):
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


def map_subcategory(text, benches):
    t = (text or "").lower()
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
        if any(kw in t for kw in kws):
            for b in benches:
                if target in b["category"]:
                    return b
    return {"category": "饰品综合基准", "p50": 0.0538, "p80": 0.0850, "unsellable_ratio": 0.35, "nat_share_p50": 0.50, "cvr_p50": 0.08}


def load_feishu_notes():
    out = {}
    if os.path.exists(FEISHU_JSON):
        fj = json.load(open(FEISHU_JSON, encoding="utf-8"))
        for tbl_name in ("灵犀每日行动卡台账", "历史行动卡归档"):
            for rec in ((fj.get("tables") or {}).get(tbl_name) or {}).get("records") or []:
                fd = rec.get("fields") or {}
                pa = str(fd.get("父ASIN") or "").strip()
                sh = str(fd.get("店铺") or "").strip()
                fb = str(fd.get("运营执行明细或驳回理由") or "").strip()
                if pa and fb:
                    out.setdefault((sh, pa), fb)
                    out.setdefault(("*", pa), fb)
    # v3.7: Also aggregate live operator feedback from v3.3 action ledger (catches `清库存`/`弃置`/`停推` written in v3.3 Bitable!)
    ledger_p = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_action_ledger.json")
    if os.path.exists(ledger_p):
        try:
            ld = json.load(open(ledger_p, encoding="utf-8"))
            for rec in (ld.get("records") or {}).values():
                if not isinstance(rec, dict):
                    continue
                sh = str(rec.get("shop_label") or "").strip()
                pa = str(rec.get("parent_asin") or "").strip()
                fb = str(rec.get("feedback") or "").strip()
                if sh and pa and fb:
                    prev = out.get((sh, pa), "")
                    if fb not in prev:
                        out[(sh, pa)] = (prev + "；" + fb).strip("；")
        except Exception:
            pass
    return out


def classify_campaign_role(name, targeting_type=""):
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


def classify_mission_stage(open_date_str, units_7d, units_30d, ad_cost_7d, profit_7d, fb, title, rcnt_curr=0, is_auto_enrolled=False, manual_stage=""):
    fb = fb or ""
    t = (title or "").lower()
    ms_ov = str(manual_stage or "").strip()
    if ms_ov in ("清库存/停推", "清库存", "停推"):
        return "清库存", True
    if ms_ov == "新品冷启动":
        return "新品冷启动", False
    if ms_ov == "季节脉冲款":
        return "节日脉冲款", False
    if any(k in fb for k in ["清库存", "清仓", "清货", "停推", "尾货", "淘汰", "弃置"]):
        return "清库存", True
    if any(k in fb for k in ["节日", "圣诞", "万圣", "情人节"]) or any(k in t for k in ["christmas", "halloween", "valentine", "holiday", "xmas"]):
        return "节日脉冲款", False
    age_days = 999
    od = parse_dt_safe(open_date_str)
    if od:
        age_days = (ANCHOR_DT - od).days
    d7 = units_7d / 7.0
    d30 = units_30d / 30.0
    if age_days <= 45 or "新品" in fb or (is_auto_enrolled and rcnt_curr <= 10 and units_7d >= 1 and units_30d <= max(25, int(units_7d * 5.0))):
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


# ============================================================
# 4. DATA PULLERS (ALL READ-ONLY, LINGXI 8 SHOPS ONLY)
# ============================================================
def pull_product_analyze(shop_ids, dim_type, start_date, end_date, metrics, page_size=80, max_pages=10, label=""):
    opts = {"pagination": "normalized", "product_analysis": {"metrics": metrics}}

    def _pull_sid(sid):
        out = []
        for page_no in range(1, max_pages + 1):
            res = sf_exec("get_product_analyze_list", {
                "shop_id_list": [sid], "dim_type": dim_type, "sub_type": 0, "merge_asin": False,
                "start_date": start_date, "end_date": end_date,
                "page_no": page_no, "page_size": page_size, "field_modules": FIELD_MODULES,
            }, options=opts)
            if res.get("status") != "complete":
                print(f"    WARN product_analyze[{label}] sid={sid} p={page_no}: {res.get('error_code') or res.get('message')}", flush=True)
                break
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for r in rows:
                r["_queried_shop_id"] = sid
                out.append(r)
            if len(rows) < page_size or page_no >= int(data.get("total_pages") or 1):
                break
        return out

    all_rows = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_pull_sid, sid) for sid in shop_ids]
        for ft in as_completed(futs):
            all_rows.extend(ft.result())
    if label:
        print(f"  [W1] {label}: {len(all_rows)} rows", flush=True)
    return all_rows


def pull_paged(tool_id, params_base, page_size=50, max_pages=12, options=None):
    all_rows = []
    for p in range(1, max_pages + 1):
        pr = dict(params_base)
        pr["page_no"] = p
        pr["page_size"] = page_size
        res = sf_exec(tool_id, pr, options=options)
        if res.get("status") != "complete":
            break
        data = res.get("data") or {}
        rows = data.get("rows") or data.get("itemList") or []
        all_rows.extend(rows)
        tot_pages = int(data.get("total_pages") or 1)
        if len(rows) < page_size or p >= tot_pages:
            break
    return all_rows


def pull_token_list(tool_id, shop_ids, page_size=200, max_pages=20):
    def _pull_one(sid):
        rows_sid = []
        nt = None
        for _ in range(max_pages):
            pr = {"shop_id": sid, "state": "enabled", "page_size": page_size}
            if nt:
                pr["next_token"] = nt
            res = sf_exec(tool_id, pr)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for r in rows:
                r["_shop_id"] = sid
                rows_sid.append(r)
            nt = data.get("next_token") or data.get("nextToken")
            if not nt or len(rows) < page_size:
                break
        return rows_sid

    out = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_pull_one, sid) for sid in shop_ids]
        for ft in as_completed(futs):
            out.extend(ft.result())
    return out


def pull_all_online_products_fast(shop_ids):
    """v3.6.1 Fast shop-level parallel pull of ALL active+inActive online products across Lingxi 8 shops (~1-2 min total, covers 56 baseline + ALL dynamic new launches in ONE pass!)."""
    fields = [
        "shopId", "asin", "parentAsin", "sku", "title", "variationChildStr",
        "standardPrice", "listingPrice", "salePrices", "currency",
        "buyBoxWinner", "onlineStatus", "switchFulfillmentTo",
        "fbaFees", "referralFee", "totalFee", "feeCurrency", "itemDimensions",
        "rating", "ratingCount", "commoditySku", "inventoryManage", "bsrRank", "devList"
    ]

    def _pull_shop(sid):
        out = []
        seen_ca = set()
        ps = 50
        p = 1
        while p <= 40:
            res = sf_exec("get_online_product_page_list", {
                "shop_id_list": [sid], "online_status_list": ["active", "inActive"],
                "page_no": p, "page_size": ps,
            }, options={"fields": fields})
            if res.get("error_code") == "RESULT_BUDGET_EXCEEDED" and ps > 25:
                ps = 25
                p = 1
                out, seen_ca = [], set()
                continue
            if res.get("status") != "complete":
                print(f"    WARN online_products sid={sid} p={p}: {res.get('error_code') or res.get('message')}", flush=True)
                break
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for r in rows:
                ca = str(r.get("asin") or "").strip()
                if ca and ca not in seen_ca:
                    seen_ca.add(ca)
                    r["_shop_id"] = sid
                    out.append(r)
            tot_p = int(data.get("total_pages") or 1)
            if len(rows) < ps or p >= tot_p:
                break
            p += 1
        return sid, out

    rows_all = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_pull_shop, sid) for sid in sorted(shop_ids)]
        for ft in as_completed(futs):
            sid, srows = ft.result()
            rows_all.extend(srows)
    print(f"  [W3] online_products fast all-8-shops rows={len(rows_all)}", flush=True)
    return rows_all


def pull_online_products_for_core(core_parents_by_shop):
    """Pull get_online_product_page_list targeted ONLY at our 56 core parent ASINs via search_type=parentAsin."""
    fields = [
        "shopId", "asin", "parentAsin", "sku", "title", "variationChildStr",
        "standardPrice", "listingPrice", "salePrices", "currency",
        "buyBoxWinner", "onlineStatus", "switchFulfillmentTo",
        "fbaFees", "referralFee", "totalFee", "feeCurrency", "itemDimensions",
        "rating", "ratingCount", "commoditySku", "inventoryManage", "bsrRank", "devList"
    ]
    rows_core = []
    seen = set()
    for sid, pas in sorted(core_parents_by_shop.items()):
        for pa in sorted(pas):
            for p in range(1, 8):
                res = sf_exec("get_online_product_page_list", {
                    "shop_id_list": [sid], "search_type": "parentAsin", "search_content": pa,
                    "page_no": p, "page_size": 25
                }, options={"fields": fields})
                if res.get("status") != "complete":
                    break
                data = res.get("data") or {}
                rows = data.get("rows") or []
                for r in rows:
                    ca = str(r.get("asin") or "").strip()
                    if (sid, ca) not in seen:
                        seen.add((sid, ca))
                        r["_shop_id"] = sid
                        rows_core.append(r)
                if len(rows) < 25 or p >= int(data.get("total_pages") or 1):
                    break
            # Fallback for standalone ASINs (parentAsin empty in catalog, indexed as asin)
            if not any(r["_shop_id"] == sid and (str(r.get("parentAsin") or "").strip() == pa or str(r.get("asin") or "").strip() == pa) for r in rows_core):
                res2 = sf_exec("get_online_product_page_list", {
                    "shop_id_list": [sid], "search_type": "asin", "search_content": pa,
                    "page_no": 1, "page_size": 10
                }, options={"fields": fields})
                for r in (res2.get("data") or {}).get("rows") or []:
                    ca = str(r.get("asin") or "").strip()
                    if (sid, ca) not in seen:
                        seen.add((sid, ca))
                        r["_shop_id"] = sid
                        rows_core.append(r)
    print(f"  [W3] online_products targeted 56-core rows={len(rows_core)}", flush=True)
    return rows_core


EU_CONTINENTAL_SHOPS = {"57143", "57141", "57139", "57142"}
UK_SHOP_ID = "57140"


def detect_eu_uk_efn_mirrors(online_rows):
    """
    v3.5.1 EU/UK Physical Inventory & EFN Cross-Border Mirror Detector:
    Amazon's FBA Inventory Age (`invAge0to90Days..365PlusDays`) strictly reflects PHYSICAL FC country
    and NEVER mirrors EFN cross-border stock.
    For any EU-continental (DE/FR/ES/IT) child ASIN with `available > 0` and `age_sum <= unfulfillable`:
      - Cross-check UK (`57140`) live `available` via 1 fast `query_fba_inventory_list` call
      - Confirm EFN mirror if `(uk_avail > 0 and abs(eu_avail - uk_avail) <= 3)` OR `fbaFees >= 4.20` (EFN €4.96 tier)
    Returns dict keyed by `(shop_id, child_asin)` -> mirror metadata.
    """
    def _age_sum(im):
        return sum(
            int(fnum(im.get(k)))
            for k in ("invAge0to90Days", "invAge91To180Days", "invAge181To270Days", "invAge271To365Days", "invAge365PlusDays")
        )

    eu_cands = []
    uk_avail_local = {}
    for r in online_rows:
        sid = r["_shop_id"]
        ca = str(r.get("asin") or "").strip()
        im = r.get("inventoryManage") or {}
        av = int(fnum(im.get("available")))
        if sid == UK_SHOP_ID and ca:
            uk_avail_local[ca] = av
        elif sid in EU_CONTINENTAL_SHOPS and ca and av > 0:
            unful = int(fnum(im.get("unfulfillable")))
            age_s = _age_sum(im)
            if age_s <= unful:
                eu_cands.append((sid, ca, av, age_s, unful, fnum(r.get("fbaFees"), 0.0), r))

    # Cross-verify UK (57140) stock for EU candidate ASINs not already in our UK core online_rows (1 fast call!)
    need_uk_asins = sorted({ca for _, ca, *_ in eu_cands if ca not in uk_avail_local})
    if need_uk_asins:
        for i in range(0, len(need_uk_asins), 50):
            chunk = need_uk_asins[i:i + 50]
            res = sf_exec("query_fba_inventory_list", {
                "shop_id_list": [UK_SHOP_ID], "asins": chunk,
                "hide_zero": "false", "page_no": 1, "page_size": 100,
            })
            for row in (res.get("data") or {}).get("rows") or []:
                ca_u = str(row.get("asin") or "").strip()
                if ca_u:
                    uk_avail_local[ca_u] = int(fnum(row.get("available")))

    efn_map = {}
    for sid, ca, av, age_s, unful, fee, r in eu_cands:
        uk_av = uk_avail_local.get(ca, -1)
        is_uk_match = (uk_av > 0 and abs(av - uk_av) <= 3)
        is_efn_fee = (fee >= 4.20)
        if is_uk_match or is_efn_fee:
            efn_map[(sid, ca)] = {
                "direction": "UK→EU",
                "mirrored_qty": av,
                "uk_avail": uk_av if uk_av >= 0 else av,
                "eu_age": age_s,
                "unful": unful,
                "cat_fee": round(fee, 2),
                "sku": str(r.get("sku") or ""),
                "variation": str(r.get("variationChildStr") or ""),
                "buybox": r.get("buyBoxWinner"),
            }

    # Symmetrical guard for reverse EU→UK EFN if ever triggered
    for r in online_rows:
        if r["_shop_id"] == UK_SHOP_ID:
            ca = str(r.get("asin") or "").strip()
            im = r.get("inventoryManage") or {}
            av = int(fnum(im.get("available")))
            unful = int(fnum(im.get("unfulfillable")))
            age_s = _age_sum(im)
            fee = fnum(r.get("fbaFees"), 0.0)
            if ca and av > 0 and age_s <= unful and fee >= 3.80:
                efn_map[(UK_SHOP_ID, ca)] = {
                    "direction": "EU→UK",
                    "mirrored_qty": av,
                    "uk_avail": 0,
                    "eu_age": age_s,
                    "unful": unful,
                    "cat_fee": round(fee, 2),
                    "sku": str(r.get("sku") or ""),
                    "variation": str(r.get("variationChildStr") or ""),
                    "buybox": r.get("buyBoxWinner"),
                }

    print(f"  [W3-EFN] EU/UK EFN mirror check: candidates={len(eu_cands)} | confirmed_efn_mirrors={len(efn_map)}", flush=True)
    return efn_map


def pull_fba_ship_fee_compare(active_asins_by_shop):
    """
    Pull actual shipped per-unit FBA delivery fee from amz_profit_fields (dimension='asin', filtered by `asins`):
      - Baseline: PRIOR_MONTH_YYYYMM (date_type=1)
      - Recent 7d: WIN_7D_YYYYMMDD (date_type=2)
    """
    fields = ["fbaSalesQty", "fbaShipFee", "fbaWeightFee", "fbaShipAdj", "fbaWeightAdj", "longStorageFee", "coupon", "promoDiscount"]
    base_map = defaultdict(lambda: {"qty": 0, "fee": 0.0, "adj": 0.0})
    curr_map = defaultdict(lambda: {"qty": 0, "fee": 0.0, "adj": 0.0, "ltsf": 0.0, "coupon": 0.0})

    for sid, asins in sorted(active_asins_by_shop.items()):
        asin_list = sorted(set(asins))
        if not asin_list:
            continue
        for i in range(0, len(asin_list), 60):
            chunk = asin_list[i:i + 60]
            rows_b = pull_paged("amz_profit_fields", {
                "shop_ids": [int(sid)], "dimension": "asin", "profit_caliber_type": "shipment",
                "date_type": 1, "start_date": PRIOR_MONTH_YYYYMM, "end_date": PRIOR_MONTH_YYYYMM,
                "asins": chunk, "fields": fields,
            }, page_size=150, max_pages=3)
            for r in rows_b:
                al = r.get("asinList") or []
                if not al:
                    continue
                ca = str(al[0]).strip()
                b = base_map[(sid, ca)]
                b["qty"] += int(fnum(r.get("fbaSalesQty")))
                b["fee"] += abs(fnum(r.get("fbaShipFee"))) + abs(fnum(r.get("fbaWeightFee")))
                b["adj"] += abs(fnum(r.get("fbaShipAdj"))) + abs(fnum(r.get("fbaWeightAdj")))

            rows_c = pull_paged("amz_profit_fields", {
                "shop_ids": [int(sid)], "dimension": "asin", "profit_caliber_type": "shipment",
                "date_type": 2, "start_date": WIN_7D_YYYYMMDD[0], "end_date": WIN_7D_YYYYMMDD[1],
                "asins": chunk, "fields": fields,
            }, page_size=150, max_pages=5)
            for r in rows_c:
                al = r.get("asinList") or []
                if not al:
                    continue
                ca = str(al[0]).strip()
                c = curr_map[(sid, ca)]
                c["qty"] += int(fnum(r.get("fbaSalesQty")))
                c["fee"] += abs(fnum(r.get("fbaShipFee"))) + abs(fnum(r.get("fbaWeightFee")))
                c["adj"] += abs(fnum(r.get("fbaShipAdj"))) + abs(fnum(r.get("fbaWeightAdj")))
                c["ltsf"] += abs(fnum(r.get("longStorageFee")))
                c["coupon"] += abs(fnum(r.get("coupon")))

    print(f"  [W4] FBA fee base={len(base_map)} | recent7d={len(curr_map)}", flush=True)
    return dict(base_map), dict(curr_map)


def _read_sellfox_xlsx(path):
    """Pure-stdlib streaming parser for Sellfox ad download .xlsx (supports inlineStr & sharedStrings)."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    t_tag = f"{{{ns_main}}}t"
    si_tag = f"{{{ns_main}}}si"
    row_tag = f"{{{ns_main}}}row"
    c_tag = f"{{{ns_main}}}c"
    v_tag = f"{{{ns_main}}}v"
    is_tag = f"{{{ns_main}}}is"

    with zipfile.ZipFile(path) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                for _ev, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == si_tag:
                        ss.append("".join(t.text or "" for t in elem.iter(t_tag)))
                        elem.clear()

        def col_idx(ref):
            letters = "".join(ch for ch in ref if ch.isalpha())
            n = 0
            for ch in letters:
                n = n * 26 + (ord(ch.upper()) - 64)
            return n - 1

        headers, rows = None, []
        with z.open("xl/worksheets/sheet1.xml") as f:
            for _ev, elem in ET.iterparse(f, events=("end",)):
                if elem.tag == row_tag:
                    vals = {}
                    max_i = -1
                    for c in elem.findall(c_tag):
                        ref = c.attrib.get("r", "")
                        ci = col_idx(ref) if ref else (max_i + 1)
                        max_i = max(max_i, ci)
                        ct = c.attrib.get("t")
                        v = c.find(v_tag)
                        if ct == "s" and v is not None and v.text is not None:
                            vals[ci] = ss[int(v.text)]
                        elif ct == "inlineStr":
                            iel = c.find(is_tag)
                            vals[ci] = "".join(t.text or "" for t in iel.iter(t_tag)) if iel is not None else ""
                        elif v is not None and v.text is not None:
                            vals[ci] = v.text
                        else:
                            vals[ci] = ""
                    arr = [vals.get(i, "") for i in range(max_i + 1)]
                    if headers is None:
                        headers = arr
                    else:
                        rows.append(arr)
                    elem.clear()
    return headers or [], rows


def pull_live_placements_7d(shop_ids):
    """v3.5 Live 7d 4-Placement (TOS/ROS/PP/Off-Amazon) pull via Sellfox adSpaceReport (replaces stale PREV_AUDIT_JSON)."""
    valid_cache = False
    if os.path.exists(PLACEMENT_XLSX) and os.path.getsize(PLACEMENT_XLSX) > 5000:
        try:
            with zipfile.ZipFile(PLACEMENT_XLSX) as z:
                if "xl/worksheets/sheet1.xml" in z.namelist():
                    valid_cache = True
        except Exception:
            try:
                os.remove(PLACEMENT_XLSX)
            except Exception:
                pass
    if not valid_cache:
        r_cr = sf_exec("create_ad_download_task", {
            "shop_ids": shop_ids, "ad_type_code": "sp", "report_type_code": "adSpaceReport",
            "time_unit": "summary", "report_start_date": WIN_7D[0], "report_end_date": WIN_7D[1],
            "state_list": ["enabled"],
        })
        tid = str((r_cr.get("data") or {}).get("id") or "")
        if not tid:
            print(f"  [W7] WARN create adSpaceReport failed: {r_cr}", flush=True)
            return {}
        urls = []
        for _ in range(24):
            time.sleep(3)
            r_st = sf_exec("get_ad_download_task_page_list", {
                "task_ids": [tid], "shop_ids": shop_ids, "page_no": 1, "page_size": 20,
            })
            rows = (r_st.get("data") or {}).get("rows") or []
            if rows and rows[0].get("reportState") == "已生成" and (rows[0].get("downloadUrl") or []):
                urls = rows[0]["downloadUrl"]
                break
        if not urls:
            print(f"  [W7] WARN adSpaceReport task {tid} did not finish in time", flush=True)
            return {}
        parts = urllib.parse.urlsplit(urls[0])
        safe_u = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/"), parts.query, parts.fragment))
        tmp_path = PLACEMENT_XLSX + ".tmp"
        urllib.request.urlretrieve(safe_u, tmp_path)
        os.replace(tmp_path, PLACEMENT_XLSX)

    headers, rows = _read_sellfox_xlsx(PLACEMENT_XLSX)
    hidx = {h.strip(): i for i, h in enumerate(headers)}
    def g(r, name):
        i = hidx.get(name)
        return r[i] if (i is not None and i < len(r)) else ""

    pl_map = {
        "搜索结果顶部（首页）": "TOS", "搜索结果顶部(首页)": "TOS", "top of search": "TOS",
        "商品详情页": "PP", "product pages": "PP",
        "搜索结果其余位置": "ROS", "rest of search": "ROS",
        "off amazon": "Off-Amazon", "站外": "Off-Amazon",
    }

    by_camp = {}
    for r in rows:
        sid = SFNAME_TO_SHOP_ID.get(g(r, "店铺").strip().upper())
        if not sid or sid not in ALLOWED_SHOP_IDS:
            continue
        run_state = g(r, "广告活动运行状态").strip()
        if run_state and run_state not in ("已开启", "enabled", "ENABLED"):
            continue
        cid = g(r, "广告活动ID").strip()
        cname = g(r, "广告活动").strip()
        raw_pl = g(r, "广告位").strip()
        pkey = pl_map.get(raw_pl) or pl_map.get(raw_pl.lower())
        if not cid or not pkey:
            continue
        rec = by_camp.setdefault((sid, cid), {
            "shop_id": sid, "shop_label": LINGXI_SHOPS[sid]["label"],
            "campaign_id": cid, "name": cname,
            "targeting_type": g(r, "定位类型").strip(),
            "placements": {p: {"cost": 0.0, "impr": 0, "clicks": 0, "orders": 0, "sales": 0.0} for p in ("TOS", "ROS", "PP", "Off-Amazon")},
        })
        pm = rec["placements"][pkey]
        pm["cost"] += fnum(g(r, "广告花费"))
        pm["impr"] += int(fnum(g(r, "广告曝光量")))
        pm["clicks"] += int(fnum(g(r, "广告点击量")))
        pm["orders"] += int(fnum(g(r, "广告订单量")))
        pm["sales"] += fnum(g(r, "广告销售额"))

    print(f"  [W7] live 7d adSpaceReport ({WIN_7D[0]}~{WIN_7D[1]}): {len(rows)} rows -> {len(by_camp)} enabled campaigns", flush=True)
    return by_camp


# ============================================================
# 5. CARD FACTORY & PROMO MATCHING
# ============================================================
def make_card(shop_label, parent_asin, product_name, owner, priority, card_type,
              est_impact_usd, trigger_evidence, target_object, single_action, verify_kpi,
              gate_summary="", mission_stage="", source_batch="v3.3-B1"):
    prio_rank = {"🔴 P0": 1, "🟡 P1": 2, "🟢 P2": 3, "⚪ 暂免": 4}.get(priority, 3)
    return {
        "shop_label": shop_label,
        "parent_asin": parent_asin,
        "product_name": product_name,
        "owner": owner,
        "priority": priority,
        "prio_rank": prio_rank,
        "card_type": card_type,
        "source_batch": source_batch,
        "mission_stage": mission_stage,
        "gate_summary": gate_summary,
        "est_impact_usd": round(max(0.0, est_impact_usd), 2),
        "trigger_evidence": trigger_evidence,
        "target_object": target_object,
        "single_action": single_action,
        "verify_kpi": verify_kpi,
    }


def match_promo_to_parent(shop_id, promo_text, core_asins_in_shop):
    """Best-effort token overlap match between Coupon/Deal title and our core ASINs in the same shop."""
    txt = (promo_text or "").lower()
    if not txt or txt in ("折扣", "discount", "coupon", "promo"):
        return None
    # Direct ASIN mention
    m = re.search(r"(b0[a-z0-9]{8})", txt)
    if m:
        code = m.group(1).upper()
        for a in core_asins_in_shop:
            if a["parent_asin"] == code or code in a["child_asins"]:
                return a
    # Keyword token overlap
    stop = {"for", "with", "and", "the", "off", "save", "on", "women", "men", "pairs", "pack", "set", "pcs", "jewelry", "gemqueen", "musecloud"}
    ptoks = {w for w in re.findall(r"[a-z0-9]{3,}", txt) if w not in stop}
    if len(ptoks) < 2:
        return None
    best, best_sc = None, 0.0
    for a in core_asins_in_shop:
        ltoks = {w for w in re.findall(r"[a-z0-9]{3,}", (a["live_title"] + " " + a["short_name"]).lower()) if w not in stop}
        if not ltoks:
            continue
        ov = len(ptoks & ltoks)
        sc = ov / max(1, min(len(ptoks), 8))
        if ov >= 3 and sc > best_sc:
            best_sc, best = sc, a
    return best if best_sc >= 0.40 else None


def is_different_pack_variant(var_str_a, var_str_b):
    """Avoid flagging sibling FBA fee difference if variant labels indicate different pack/kit/size structures."""
    sa, sb = (var_str_a or "").lower(), (var_str_b or "").lower()
    # Different multi-component combo (e.g. "2 Pairs Bookends&6 Pcs Bookmarks" vs "1 Pair Bookends")
    if ("&" in sa or "+" in sa or "with" in sa or "kit" in sa or "set" in sa) != ("&" in sb or "+" in sb or "with" in sb or "kit" in sb or "set" in sb):
        return True
    def pack_nums(s):
        return tuple(int(x) for x in re.findall(r"(\d+)\s*(?:pairs?|packs?|pcs|pc|sets?|pieces?|ct|对|件|套)", s))
    pa, pb = pack_nums(sa), pack_nums(sb)
    if (pa or pb) and pa != pb:
        return True
    # Heavy size-tier keywords (e.g. XL/Large vs Small)
    sz = lambda s: next((k for k in ("xxl", "xl", "large", "medium", "small", "mini", "jumbo") if re.search(r"\b" + k + r"\b", s)), "")
    sza, szb = sz(sa), sz(sb)
    if sza and szb and sza != szb:
        return True
    return False


# ============================================================
# 6. MAIN PIPELINE
# ============================================================
def main():
    t0 = time.time()
    print("=== LINGXI v3.3 BATCH-1 MULTI-CARD ENGINE (READ-ONLY) ===", flush=True)
    print(f"Anchor={ANCHOR_DATE} | Mature 7d={WIN_7D} | Prev 7d={WIN_PREV_7D} | 30d={WIN_30D} | Healthy Margin>={HEALTHY_NET_MARGIN*100:.0f}%", flush=True)

    baseline = load_baseline()
    benches = load_benchmarks()
    feishu_notes = load_feishu_notes()
    confirmed_owners, confirmed_stages = load_confirmed_overrides_from_profile()

    core_parents_by_shop = defaultdict(set)
    core_lookup = {}
    for b in baseline:
        b["_auto_enrolled"] = False
        sid = b["shop_id"]
        pa = b["父ASIN"].strip()
        core_parents_by_shop[sid].add(pa)
        core_lookup[(sid, pa)] = b
    shop_ids = list(LINGXI_SHOPS.keys())

    # ---- PARALLEL MULTI-ENDPOINT PULL (6 independent Sellfox OpenAPI paths concurrently!) ----
    print("[PARALLEL PULL] Launching 6 independent Sellfox endpoint workers concurrently...", flush=True)

    def w1_product_analyze():
        p7 = pull_product_analyze(shop_ids, 2, WIN_7D[0], WIN_7D[1], METRICS_PARENT_7D, page_size=50, max_pages=5, label="p7")
        pp7 = pull_product_analyze(shop_ids, 2, WIN_PREV_7D[0], WIN_PREV_7D[1], METRICS_PARENT_HIST, page_size=150, max_pages=2, label="p_prev7")
        p14 = pull_product_analyze(shop_ids, 2, WIN_14D[0], WIN_14D[1], METRICS_PARENT_HIST, page_size=80, max_pages=4, label="p14")
        p30 = pull_product_analyze(shop_ids, 2, WIN_30D[0], WIN_30D[1], METRICS_PARENT_HIST, page_size=80, max_pages=4, label="p30")
        c7 = pull_product_analyze(shop_ids, 1, WIN_7D[0], WIN_7D[1], METRICS_CHILD_7D, page_size=100, max_pages=6, label="c7")
        c2 = pull_product_analyze(shop_ids, 1, WIN_POST_OOS_2D[0], WIN_POST_OOS_2D[1], METRICS_CHILD_2D, page_size=200, max_pages=4, label="c2")
        return p7, pp7, p14, p30, c7, c2

    def w2_sp_ads():
        sc = pull_token_list("get_sp_campaign_list", shop_ids, page_size=50, max_pages=25)
        b2_meta_p = os.path.join(LINGXI_DATA_DIR, f"lingxi_v35_b2_sp_meta_cache_{ANCHOR_DT.strftime('%Y%m%d')}.json")
        sa = None
        if os.path.exists(b2_meta_p):
            try:
                mc = json.load(open(b2_meta_p, encoding="utf-8"))
                if mc.get("sp_ads"):
                    sa = mc["sp_ads"]
                    for a in sa:
                        if not a.get("adGroupId") and a.get("groupId"):
                            a["adGroupId"] = a["groupId"]
                    print(f"  [W2] SP campaigns={len(sc)} | SP ad products={len(sa)} (reused same-day cache!)", flush=True)
            except Exception:
                sa = None
        if sa is None:
            sa = pull_token_list("get_sp_ad_product_list", shop_ids, page_size=500, max_pages=15)
            print(f"  [W2] SP campaigns={len(sc)} | SP ad products={len(sa)}", flush=True)
        return sc, sa

    def w3_online_then_fees():
        on_rows = pull_all_online_products_fast(shop_ids)
        efn_map = detect_eu_uk_efn_mirrors(on_rows)
        return on_rows, efn_map

    def w5_reviews_logs():
        ra = pull_paged("get_review_detail_page_list", {
            "shop_id_list": shop_ids, "start_date": WIN_7D[0], "end_date": ANCHOR_DATE, "date_type": "reviewDate"
        }, page_size=100, max_pages=5)
        rd = pull_paged("get_review_detail_page_list", {
            "shop_id_list": shop_ids, "start_date": WIN_7D[0], "end_date": ANCHOR_DATE,
            "date_type": "updateTime", "review_status_list": ["2"]
        }, page_size=100, max_pages=3)
        cl = pull_paged("get_product_change_record_list", {
            "shop_id_list": shop_ids, "date_type": "createTime",
            "start_date": f"{WIN_7D[0]} 00:00:00", "end_date": f"{ANCHOR_DATE} 23:59:59"
        }, page_size=50, max_pages=3)
        print(f"  [W5] reviews7d={len(ra)} | del7d={len(rd)} | changeLogs={len(cl)}", flush=True)
        return ra, rd, cl

    def w6_promos_ltsf_ships():
        cp = pull_paged("query_promotion_coupon_page_list", {
            "shop_id_list": shop_ids, "start_time": PROMO_START, "end_time": PROMO_END
        }, page_size=100, max_pages=5)
        sk = pull_paged("query_promotion_seckill_page_list", {
            "shop_id_list": shop_ids, "start_time": PROMO_START, "end_time": PROMO_END
        }, page_size=100, max_pages=5)
        vp = pull_paged("query_promotion_vip_discount_page_list", {
            "shop_id_list": shop_ids, "start_time": PROMO_START, "end_time": PROMO_END
        }, page_size=100, max_pages=5)
        lt = pull_paged("get_amazon_long_term_storage_fee_page_list", {
            "shop_id_list": shop_ids, "start_time": LTSF_START, "end_time": ANCHOR_DATE
        }, page_size=30, max_pages=10)
        ship_fields = ["shopId", "shopName", "amazonShipmentId", "shipmentId", "name", "status", "transitStatus", "shippedDate", "createTime", "updateTime", "cartonNum", "fulfillmentCenterId"]
        ash = pull_paged("get_fba_shipment_page_list", {
            "shop_ids": ALLOWED_SHOP_INTS,
            "status": ["DELIVERED", "CHECKED_IN", "RECEIVING"],
            "create_time_start": f"{SHIP_START} 00:00:00", "create_time_end": f"{ANCHOR_DATE} 23:59:59"
        }, page_size=25, max_pages=10, options={"fields": ship_fields})
        scands = []
        for sh in ash:
            upd = parse_dt_safe(sh.get("updateTime") or sh.get("createTime"))
            if upd and (ANCHOR_DT - upd).days >= 8:
                sh["_days_stuck"] = (ANCHOR_DT - upd).days
                scands.append(sh)
        scands.sort(key=lambda x: (-x["_days_stuck"], -(x.get("cartonNum") or 0)))
        sdet = []
        for sh in scands[:18]:
            sid_str = str(sh.get("shopId"))
            amz_id = sh.get("amazonShipmentId")
            if sid_str not in ALLOWED_SHOP_IDS or not amz_id:
                continue
            dres = sf_exec("get_inbound_shipment_detail", {"amazon_shipment_id": amz_id})
            det = dres.get("data") or {}
            if not isinstance(det, dict):
                continue
            qs = int(fnum(det.get("quantity")))
            qr = int(fnum(det.get("quantityReceived")))
            qd = max(0, qs - qr)
            items = det.get("itemList") or []
            item_asins = [str(it.get("asin") or "").strip() for it in items if it.get("asin")]
            if qd > 0 or (qs == 0 and (sh.get("cartonNum") or 0) > 0):
                sdet.append({
                    "shop_id": sid_str, "shop_label": LINGXI_SHOPS[sid_str]["label"],
                    "amazon_shipment_id": amz_id, "name": sh.get("name") or det.get("name") or amz_id,
                    "fc": sh.get("fulfillmentCenterId") or "", "status": sh.get("status"),
                    "days_stuck": sh["_days_stuck"], "update_time": str(sh.get("updateTime") or "")[:10],
                    "cartons": int(fnum(sh.get("cartonNum"))),
                    "qty_shipped": qs, "qty_received": qr, "qty_unreceived": qd,
                    "asins": item_asins,
                })
        print(f"  [W6] coupons={len(cp)} | seckills={len(sk)} | vips={len(vp)} | ltsf={len(lt)} | stuckShips={len(sdet)}/{len(scands)}", flush=True)
        return cp, sk, vp, lt, sdet

    def w7_live_placements():
        return pull_live_placements_7d(shop_ids)

    with ThreadPoolExecutor(max_workers=6) as ex:
        f1 = ex.submit(w1_product_analyze)
        f2 = ex.submit(w2_sp_ads)
        f34 = ex.submit(w3_online_then_fees)
        f5 = ex.submit(w5_reviews_logs)
        f6 = ex.submit(w6_promos_ltsf_ships)
        f7 = ex.submit(w7_live_placements)
        p7_rows, p_prev7_rows, p14_rows, p30_rows, c7_rows, c2_rows = f1.result()
        sp_camps, sp_ads = f2.result()
        online_rows, efn_mirror_map = f34.result()
        rev_all, rev_del, change_logs = f5.result()
        coupons, seckills, vips, ltsf_rows, stuck_details = f6.result()
        live_placements_by_camp = f7.result()

    def idx_p(rows):
        return {(r["_queried_shop_id"], extract_parent_asin(r)): r for r in rows if extract_parent_asin(r)}

    p7_idx, pprev7_idx, p14_idx, p30_idx = idx_p(p7_rows), idx_p(p_prev7_rows), idx_p(p14_rows), idx_p(p30_rows)
    c2_idx = {(r["_queried_shop_id"], extract_child_asin(r)): r for r in c2_rows if extract_child_asin(r)}

    # v3.6.1 Dynamic Active New-Launch Auto-Enrollment across ALL 8 Lingxi shops!
    # All active+inActive online_rows across all 8 shops are ALREADY pulled in W3 — zero extra catalog queries needed!
    extra_parents_by_shop = defaultdict(set)
    extra_meta = {}
    for k in sorted(set(p7_idx.keys()) | set(p30_idx.keys())):
        sid_e, pa_e = k
        if not pa_e or sid_e not in ALLOWED_SHOP_IDS or (sid_e, pa_e) in core_lookup:
            continue
        sh_e = LINGXI_SHOPS[sid_e]["label"]
        if confirmed_owners.get((sh_e, pa_e)) == EXCLUDED_OWNER_LABEL:
            continue
        r7_e = p7_idx.get(k)
        r30_e = p30_idx.get(k)
        u7_e = int(get_fm(r7_e, "saleNum")) if r7_e else 0
        ad7_e = abs(get_fm(r7_e, "adTotalCost")) if r7_e else 0.0
        u30_e = int(get_fm(r30_e, "saleNum")) if r30_e else 0
        if u7_e >= 3 or ad7_e >= 10.0 or u30_e >= 10 or pa_e in OWNER_OVERRIDES:
            extra_parents_by_shop[sid_e].add(pa_e)
            extra_meta[k] = (r7_e or r30_e or {})

    auto_enrolled_count = sum(len(v) for v in extra_parents_by_shop.values())
    if auto_enrolled_count > 0:
        print(f"  [v3.6.1 AUTO-ENROLL] Enrolled {auto_enrolled_count} active non-baseline parents across Lingxi 8 shops (using pre-pulled W3 catalog!)", flush=True)
        pre_on_by_parent = defaultdict(list)
        for r in online_rows:
            sid_r = r["_shop_id"]
            pa_r = str(r.get("parentAsin") or "").strip()
            ca_r = str(r.get("asin") or "").strip()
            if pa_r:
                pre_on_by_parent[(sid_r, pa_r)].append(r)
            if ca_r:
                pre_on_by_parent[(sid_r, ca_r)].append(r)
        for sid_e, pas_e in sorted(extra_parents_by_shop.items()):
            sh_e = LINGXI_SHOPS[sid_e]["label"]
            for pa_e in sorted(pas_e):
                on_for_pa = pre_on_by_parent.get((sid_e, pa_e), [])
                t_cand = (extra_meta.get((sid_e, pa_e), {}).get("title") or (on_for_pa[0].get("title") if on_for_pa else "") or "")
                b_new = {
                    "店铺/站点": sh_e,
                    "shop_id": sid_e,
                    "父ASIN": pa_e,
                    "责任运营": "",
                    "short_name": make_short_name_from_title(t_cand, pa_e),
                    "legacy_hero_child": str(on_for_pa[0].get("asin") or pa_e).strip() if on_for_pa else pa_e,
                    "模拟广告前毛利": "0",
                    "星级": "0",
                    "_auto_enrolled": True,
                }
                baseline.append(b_new)
                core_lookup[(sid_e, pa_e)] = b_new

    # Filter online_rows to enrolled parents & run ONE fast FBA fee compare pass ONLY for children with 7d units >= 5!
    # (Family E requires fb_c["qty"] >= 5 anyway -> reduces amz_profit_fields from ~2,500 SKUs to ~250 SKUs, 10x faster!)
    c7_selling_keys = set()
    for r in c7_rows:
        sid_c = r["_queried_shop_id"]
        ca_c = extract_child_asin(r)
        if ca_c and (get_fm(r, "sevenSaleNum") or get_fm(r, "saleNum")) >= 5:
            c7_selling_keys.add((sid_c, ca_c))

    enrolled_online = []
    active_by_shop = defaultdict(list)
    for r in online_rows:
        sid_r = r["_shop_id"]
        pa_r = str(r.get("parentAsin") or "").strip()
        ca_r = str(r.get("asin") or "").strip()
        if (sid_r, pa_r) in core_lookup or (sid_r, ca_r) in core_lookup:
            enrolled_online.append(r)
            if ca_r and (sid_r, ca_r) in c7_selling_keys and (sid_r, ca_r) not in efn_mirror_map:
                active_by_shop[sid_r].append(ca_r)
    online_rows = enrolled_online
    tot_fee_skus = sum(len(set(v)) for v in active_by_shop.values())
    print(f"  [W4] Querying FBA ship fee compare for {tot_fee_skus} selling child SKUs (u7>=5, excl EFN)...", flush=True)
    fee_base_map, fee_curr_map = pull_fba_ship_fee_compare(active_by_shop)

    # Build online catalog maps FIRST so FC-transfer/processing inventory & parent mappings are available everywhere!
    online_by_parent = defaultdict(list)
    online_by_child = {}
    for r in online_rows:
        sid = r["_shop_id"]
        pa = str(r.get("parentAsin") or "").strip()
        ca = str(r.get("asin") or "").strip()
        if not pa and (sid, ca) in core_lookup:
            pa = ca
        online_by_parent[(sid, pa)].append(r)
        online_by_child[(sid, ca)] = r

    children_by_parent = defaultdict(list)
    child_by_key = {}
    for r in c7_rows:
        sid = r["_queried_shop_id"]
        ca = extract_child_asin(r)
        pa = extract_parent_asin(r)
        if not ca:
            continue
        u3 = get_fm(r, "threeSaleNum")
        u7 = get_fm(r, "sevenSaleNum") or get_fm(r, "saleNum")
        u14 = get_fm(r, "fourteenSaleNum")
        u30 = get_fm(r, "thirtySaleNum")
        avail_raw = int(get_fm(r, "available"))
        efn_c = efn_mirror_map.get((sid, ca))
        # v3.5.1: Strip EFN cross-border mirrored stock so local physical available = 0!
        avail = 0 if efn_c else avail_raw
        in_transit = int(get_fm(r, "inTransit") + get_fm(r, "inboundShipped") + get_fm(r, "inboundReceiving"))
        im_c = (online_by_child.get((sid, ca)) or {}).get("inventoryManage") or {}
        fc_transfer_c = 0 if efn_c else (int(fnum(im_c.get("reservedTransfer"))) + int(fnum(im_c.get("reservedProcessing"))))
        fba_onhand_c = avail + fc_transfer_c
        w_daily = 0.15 * (u3 / 3.0) + 0.35 * (u7 / 7.0) + 0.30 * (u14 / 14.0) + 0.20 * (u30 / 30.0)
        pre_oos = max(u14 / 14.0, u30 / 30.0)
        backtrack = (avail == 0 or (u7 / 7.0 < 0.6 * pre_oos and avail < pre_oos * 10)) and pre_oos > 0
        eff_daily = pre_oos if backtrack else w_daily
        dos = round(avail / eff_daily, 1) if eff_daily > 0.01 else (999.0 if avail > 0 else 0.0)
        dos_tot = round((fba_onhand_c + in_transit) / eff_daily, 1) if eff_daily > 0.01 else (999.0 if (fba_onhand_c + in_transit) > 0 else 0.0)
        r2 = c2_idx.get((sid, ca))
        cobj = {
            "shop_id": sid, "shop_label": LINGXI_SHOPS[sid]["label"],
            "child_asin": ca, "parent_asin": pa,
            "sku": get_fm_raw(r, "sku"),
            "units_7d": int(u7), "units_30d": int(u30),
            "eff_daily": round(eff_daily, 2), "available": avail, "available_raw": avail_raw,
            "is_efn_mirror": bool(efn_c), "efn_mirrored_qty": efn_c["mirrored_qty"] if efn_c else 0,
            "fc_transfer": fc_transfer_c,
            "fba_onhand": fba_onhand_c, "in_transit": in_transit,
            "dos": dos, "dos_with_transit": dos_tot,
            "ad_cost_7d": round(get_fm(r, "adTotalCost"), 2),
            "ad_cost_2d": round(get_fm(r2, "adTotalCost"), 2) if r2 else 0.0,
            "ad_clicks_2d": int(get_fm(r2, "adClicks")) if r2 else 0,
            "sales_7d": round(get_fm(r, "salePriceNet") or get_fm(r, "salePrice"), 2),
        }
        children_by_parent[(sid, pa)].append(cobj)
        child_by_key[(sid, ca)] = cobj

    enabled_camps = {(c["_shop_id"], str(c["campaignId"])): c for c in sp_camps}
    INACTIVE_SS = {"CAMPAIGN_PAUSED", "AD_POLICING_SUSPENDED", "ARCHIVED", "AD_GROUP_PAUSED", "CAMPAIGN_ARCHIVED", "AD_PAUSED"}
    adgroup_children = defaultdict(set)
    child_adgroups = defaultdict(list)
    camp_parents_map = defaultdict(set)
    for a in sp_ads:
        sid, cid = a["_shop_id"], str(a.get("campaignId") or "")
        if (sid, cid) not in enabled_camps or str(a.get("servingStatus") or "") in INACTIVE_SS:
            continue
        ca = str(a.get("asin") or "").strip()
        agid = str(a.get("adGroupId") or cid)
        if ca:
            adgroup_children[(sid, cid, agid)].add(ca)
            child_adgroups[(sid, ca)].append((cid, agid, enabled_camps[(sid, cid)].get("name", cid)))
            pa_m = (
                child_by_key.get((sid, ca), {}).get("parent_asin")
                or str((online_by_child.get((sid, ca)) or {}).get("parentAsin") or "").strip()
                or (ca if (sid, ca) in core_lookup else "")
            )
            if pa_m and (sid, pa_m) in core_lookup:
                camp_parents_map[(sid, cid)].add(pa_m)

    # Map live 7d 4-placement diagnostics to focused (<=2-parent) core campaigns — ZERO stale Dec 6-12 cache!
    live_camps_by_parent = defaultdict(list)
    for (sid, cid), pl_rec in live_placements_by_camp.items():
        if (sid, cid) not in enabled_camps:
            continue
        parents = camp_parents_map.get((sid, cid), set())
        if not parents or len(parents) > 2:
            continue
        camp_meta = enabled_camps[(sid, cid)]
        budget = fnum(camp_meta.get("budget"), 0.0)
        pls_fmt = {}
        tot_cost = tot_impr = tot_clicks = tot_orders = tot_sales = 0.0
        for pkey in ("TOS", "ROS", "PP", "Off-Amazon"):
            pm = pl_rec["placements"][pkey]
            c_v, cl_v, o_v, s_v, im_v = pm["cost"], pm["clicks"], pm["orders"], pm["sales"], pm["impr"]
            tot_cost += c_v
            tot_impr += im_v
            tot_clicks += cl_v
            tot_orders += o_v
            tot_sales += s_v
            pls_fmt[pkey] = {
                "cost": round(c_v, 2), "impr": int(im_v), "clicks": int(cl_v),
                "orders": int(o_v), "sales": round(s_v, 2),
                "cpa": round(c_v / o_v, 2) if o_v > 0 else round(c_v, 2),
                "cvr": round(o_v / cl_v, 4) if cl_v > 0 else 0.0,
            }
        tot_cpa = round(tot_cost / tot_orders, 2) if tot_orders > 0 else round(tot_cost, 2)
        bud_util = round(tot_cost / (budget * 7.0), 4) if budget > 0 else 0.0
        off_cost = pls_fmt["Off-Amazon"]["cost"]
        off_share = round(off_cost / tot_cost, 4) if tot_cost > 0 else 0.0
        for pa_m in parents:
            live_camps_by_parent[(LINGXI_SHOPS[sid]["label"], pa_m)].append({
                "shop_label": LINGXI_SHOPS[sid]["label"],
                "parent_asin": pa_m,
                "campaign_id": cid,
                "name": camp_meta.get("name") or pl_rec["name"],
                "budget": round(budget, 2),
                "placements_curr_7d": pls_fmt,
                "curr_7d_total": {
                    "cost": round(tot_cost, 2), "impr": int(tot_impr), "clicks": int(tot_clicks),
                    "orders": int(tot_orders), "sales": round(tot_sales, 2),
                    "cpa": tot_cpa, "budget_util": bud_util,
                },
                "off_spend_share": off_share,
            })

    # ============================================================
    # 7. BUILD CORE 56-ASIN CONTEXT & RUN ALL PARALLEL EVALUATORS
    # ============================================================
    print("\n=== RUNNING PARALLEL MULTI-CARD EVALUATORS (v3.2 BASE + v3.3 BATCH-1) ===", flush=True)

    # Index reviews by (shop_id, parent_asin) and child_asin
    rev_by_parent = defaultdict(list)
    rev_del_by_parent = defaultdict(list)
    for rv in rev_all:
        slist = rv.get("shopList") or []
        sid = str(slist[0].get("shopId")) if slist and isinstance(slist[0], dict) else ""
        pa = str(rv.get("parentAsin") or "").strip()
        ca = str(rv.get("asin") or "").strip()
        if not pa and (sid, ca) in child_by_key:
            pa = child_by_key[(sid, ca)]["parent_asin"]
        if sid in ALLOWED_SHOP_IDS and pa:
            rev_by_parent[(sid, pa)].append(rv)
    for rv in rev_del:
        slist = rv.get("shopList") or []
        sid = str(slist[0].get("shopId")) if slist and isinstance(slist[0], dict) else ""
        pa = str(rv.get("parentAsin") or "").strip()
        if sid in ALLOWED_SHOP_IDS and pa:
            rev_del_by_parent[(sid, pa)].append(rv)

    # Index LTSF by (shop_id, parent_asin)
    ltsf_by_parent = defaultdict(list)
    for lr in ltsf_rows:
        sid = str(lr.get("shopId") or "")
        ca = str(lr.get("asin") or "").strip()
        pa = child_by_key.get((sid, ca), {}).get("parent_asin") or online_by_child.get((sid, ca), {}).get("parentAsin") or ""
        if sid in ALLOWED_SHOP_IDS and pa:
            ltsf_by_parent[(sid, pa)].append(lr)

    # Build enriched parent records first
    asin_contexts = []
    ctx_by_shop = defaultdict(list)
    ctx_by_key = {}
    for b in baseline:
        sid = b["shop_id"]
        sh = b["店铺/站点"]
        pa = b["父ASIN"].strip()
        is_auto_enrolled = bool(b.get("_auto_enrolled"))
        co_owner = confirmed_owners.get((sh, pa), "")
        if co_owner == EXCLUDED_OWNER_LABEL:
            continue
        live_devs = [
            d.get("devName", "")
            for r in online_by_parent.get((sid, pa), [])
            for d in (r.get("devList") or [])
            if isinstance(d, dict) and d.get("devName")
        ]
        owner, owner_uncertain = map_owner_group(
            b["责任运营"], sh, parent_asin=pa,
            live_dev_name=(live_devs[0] if live_devs else ""),
            confirmed_owner=co_owner,
            allow_uncertain=is_auto_enrolled,
        )
        currency = LINGXI_SHOPS[sid]["currency"]
        fx = FX_TO_USD[currency]
        sym = cur_sym(currency)
        short_name = b["short_name"]
        v2_pre_ad_gp = fnum(b.get("模拟广告前毛利"), 0.0)

        r7 = p7_idx.get((sid, pa))
        rp7 = pprev7_idx.get((sid, pa))
        r14 = p14_idx.get((sid, pa))
        r30 = p30_idx.get((sid, pa))
        on_title_fb = next((str(r.get("title") or "").strip() for r in online_by_parent.get((sid, pa), []) if r.get("title")), "")
        live_title = (r7.get("title") if r7 else (r30.get("title") if r30 else "")) or on_title_fb or short_name
        if is_auto_enrolled and short_name.startswith("新品 ") and live_title and live_title != short_name:
            short_name = make_short_name_from_title(live_title, pa)
        open_date = (get_fm_raw(r7, "openDate") if r7 else "") or (get_fm_raw(r30, "openDate") if r30 else "")

        u3 = int(get_fm(r7, "threeSaleNum")) if r7 else 0
        u7 = int(get_fm(r7, "saleNum")) if r7 else 0
        u14 = int(get_fm(r14, "saleNum")) if r14 else (int(get_fm(r7, "fourteenSaleNum")) if r7 else 0)
        u30 = int(get_fm(r30, "saleNum")) if r30 else (int(get_fm(r7, "thirtySaleNum")) if r7 else 0)

        sales_7d = round(get_fm(r7, "salePriceNet") or get_fm(r7, "salePrice"), 2) if r7 else 0.0
        orders_7d = int(get_fm(r7, "orderNum")) if r7 else 0
        profit_7d = round(get_fm(r7, "profitPrice"), 2) if r7 else 0.0
        profit_rate_7d = round(get_fm_pct(r7, "profitRate"), 4) if r7 else 0.0
        ad_cost_7d = round(get_fm(r7, "adTotalCost"), 2) if r7 else 0.0
        ad_cost_sbv = round(get_fm(r7, "adCostSbv"), 2) if r7 else 0.0
        acos_sbv = round(get_fm_pct(r7, "acossbv"), 4) if r7 else 0.0
        ad_orders_7d = int(get_fm(r7, "adOrderNum")) if r7 else 0
        ad_orders_direct_7d = int(get_fm(r7, "adOrderNumDirectTotal")) if r7 else 0
        cpa_7d = round(ad_cost_7d / ad_orders_7d, 2) if ad_orders_7d > 0 else (ad_cost_7d if ad_cost_7d > 0 else 0.0)
        tacos_7d = round(ad_cost_7d / sales_7d, 4) if sales_7d > 0 else 0.0
        direct_purity = round(ad_orders_direct_7d / ad_orders_7d, 4) if ad_orders_7d > 0 else None
        nat_orders_7d = int(get_fm(r7, "naturalOrderNum")) if r7 else max(0, orders_7d - ad_orders_7d)
        nat_share_7d = round(get_fm_pct(r7, "naturalOrderNumRate"), 4) if (r7 and get_fm(r7, "naturalOrderNumRate") > 0) else (round(nat_orders_7d / orders_7d, 4) if orders_7d > 0 else 0.0)
        order_cvr_7d = round(get_fm_pct(r7, "orderConversionRate"), 4) if r7 else 0.0

        def _extract_win_kpis(r_win, fallback_units=0):
            if not r_win:
                return {
                    "units": fallback_units, "orders": 0, "sales": 0.0, "profit": 0.0,
                    "profit_rate": 0.0, "ad_cost": 0.0, "ad_orders": 0, "cpa": 0.0,
                    "tacos": 0.0, "cvr": 0.0, "nat_share": 0.0,
                }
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
            w_nshr = round(get_fm_pct(r_win, "naturalOrderNumRate"), 4) if get_fm(r_win, "naturalOrderNumRate") > 0 else (round(w_nord / w_ord, 4) if w_ord > 0 else 0.0)
            w_cvr = round(get_fm_pct(r_win, "orderConversionRate"), 4)
            return {
                "units": w_u, "orders": w_ord, "sales": w_sal, "profit": w_pf,
                "profit_rate": w_pr, "ad_cost": w_ad, "ad_orders": w_aord,
                "cpa": w_cpa, "tacos": w_tacos, "cvr": w_cvr, "nat_share": w_nshr,
            }

        metrics_14d = _extract_win_kpis(r14, fallback_units=u14)
        metrics_30d = _extract_win_kpis(r30, fallback_units=u30)

        live_gp = round((profit_7d + ad_cost_7d) / u7, 2) if u7 > 0 else v2_pre_ad_gp
        pre_ad_gp = v2_pre_ad_gp if (v2_pre_ad_gp > 0 and currency != "GBP") else (live_gp if live_gp > 0 else v2_pre_ad_gp)
        if pre_ad_gp <= 0 and sales_7d > 0 and u7 > 0:
            # Conservative 35% pre-ad GP floor for heavy-coupon/loss new launches so CPA/GP never divides by 0
            pre_ad_gp = round((sales_7d / u7) * 0.35, 2)

        avail_raw = int(get_fm(r7, "available")) if r7 else 0
        efn_children = []
        efn_mirrored_qty = 0
        for r_on in online_by_parent.get((sid, pa), []):
            ca_on = str(r_on.get("asin") or "").strip()
            if (sid, ca_on) in efn_mirror_map:
                em = efn_mirror_map[(sid, ca_on)]
                efn_mirrored_qty += em["mirrored_qty"]
                efn_children.append((ca_on, em))
        # v3.5.1: Deduct UK/EU EFN cross-border mirrored qty so local EU stock reflects physical reality!
        avail = max(0, avail_raw - efn_mirrored_qty)
        in_transit = int(get_fm(r7, "inTransit") + get_fm(r7, "inboundShipped") + get_fm(r7, "inboundReceiving")) if r7 else 0
        fc_transfer = sum(
            0 if (sid, str(r_on.get("asin") or "").strip()) in efn_mirror_map else (
                int(fnum((r_on.get("inventoryManage") or {}).get("reservedTransfer")))
                + int(fnum((r_on.get("inventoryManage") or {}).get("reservedProcessing")))
            )
            for r_on in online_by_parent.get((sid, pa), [])
        )
        fba_onhand = avail + fc_transfer
        w_daily = 0.15 * (u3 / 3.0) + 0.35 * (u7 / 7.0) + 0.30 * (u14 / 14.0) + 0.20 * (u30 / 30.0)
        pre_oos = max(u14 / 14.0, u30 / 30.0)
        backtrack = (avail == 0 or (u7 / 7.0 < 0.6 * pre_oos and avail < pre_oos * 12)) and pre_oos > 0
        eff_daily = pre_oos if backtrack else w_daily
        dos = round(avail / eff_daily, 1) if eff_daily > 0.01 else (999.0 if avail > 0 else 0.0)
        dos_onhand = round(fba_onhand / eff_daily, 1) if eff_daily > 0.01 else (999.0 if fba_onhand > 0 else 0.0)
        dos_tot = round((fba_onhand + in_transit) / eff_daily, 1) if eff_daily > 0.01 else (999.0 if (fba_onhand + in_transit) > 0 else 0.0)

        ret_7d = int(get_fm(r7, "returnSaleNumFba")) if r7 else 0
        ret_rate_7d = round(get_fm_pct(r7, "returnRateFba"), 4) if r7 else 0.0
        ret_14d = int(get_fm(r14, "returnSaleNumFba")) if r14 else 0
        ret_rate_14d = round(get_fm_pct(r14, "returnRateFba"), 4) if r14 else 0.0
        ret_30d = int(get_fm(r30, "returnSaleNumFba")) if r30 else 0
        ret_rate_30d = round(get_fm_pct(r30, "returnRateFba"), 4) if r30 else 0.0
        unsellable_30d = int(get_fm(r30, "unsellableReturnNum")) if r30 else 0
        rating_curr = round(get_fm(r7, "rating") or (get_fm(r30, "rating") if r30 else 0.0) or fnum(b.get("星级")), 2)
        rating_prev = round(get_fm(rp7, "rating"), 2) if rp7 else 0.0
        rcnt_curr = int(get_fm(r7, "ratingCount") or (get_fm(r30, "ratingCount") if r30 else 0))
        rcnt_prev = int(get_fm(rp7, "ratingCount")) if rp7 else 0

        fb = feishu_notes.get((sh, pa)) or feishu_notes.get(("*", pa)) or ""
        manual_st = confirmed_stages.get((sh, pa), "")
        mission_stage, is_clearance = classify_mission_stage(
            open_date, u7, u30, ad_cost_7d, profit_7d, fb, live_title,
            rcnt_curr=rcnt_curr, is_auto_enrolled=is_auto_enrolled, manual_stage=manual_st,
        )
        bench = map_subcategory(f"{short_name} {live_title}", benches)
        ret_red = max(bench["p80"], bench["p50"] + 0.03)
        ret_yellow = bench["p50"] * 1.3

        # Dynamic Hero #1 (v3.7: prefer IN-STOCK children with active sales/spend over OOS children whose ads were ALREADY paused!)
        ch_list = children_by_parent.get((sid, pa), [])
        tot_cad = sum(c["ad_cost_7d"] for c in ch_list)
        tot_cu = sum(c["units_7d"] for c in ch_list)
        for c in ch_list:
            base_sc = (0.6 * (c["ad_cost_7d"] / tot_cad if tot_cad > 0 else 0) +
                       0.4 * (c["units_7d"] / tot_cu if tot_cu > 0 else 0)) if (tot_cad > 0 or tot_cu > 0) else c["units_30d"]
            # If a child is OOS AND has no active 2d spend/enabled ad, demote so switched in-stock hero takes over!
            is_dead_oos = (c["available"] == 0 and c["ad_cost_2d"] < 0.5 and not child_adgroups.get((sid, c["child_asin"])))
            c["hero_score"] = base_sc * (0.05 if is_dead_oos else 1.0)
        ch_list.sort(key=lambda x: (-x["hero_score"], -x["ad_cost_7d"], -x["units_7d"]))
        hero = ch_list[0] if ch_list else None
        hero_asin = hero["child_asin"] if hero else b["legacy_hero_child"]

        # Transparent 3-Gate String (ZERO bare "三门全绿"!)
        is_new = (mission_stage == "新品冷启动")
        if is_clearance:
            g1_icon = "⚪"
        elif profit_7d < 0 and not (is_new and dos >= 14 and abs(profit_7d) * fx <= 150 and (pre_ad_gp <= 0 or cpa_7d <= pre_ad_gp * 1.3)):
            g1_icon = "🔴"
        elif ad_orders_7d >= 3 and pre_ad_gp > 0 and cpa_7d > pre_ad_gp and not is_new:
            g1_icon = "🔴"
        elif profit_rate_7d < HEALTHY_NET_MARGIN or (pre_ad_gp > 0 and cpa_7d > pre_ad_gp * 0.85) or profit_7d < 0:
            g1_icon = "🟡"
        else:
            g1_icon = "🟢"

        low_dos_red = 14.0 if is_new else 15.0
        scale_dos_green = 30.0 if mission_stage == "爆款主推" else 21.0
        hero_avail = hero["available"] if hero else avail
        hero_dos = hero["dos"] if hero else dos
        if hero_avail == 0 or avail == 0 or (dos < low_dos_red and eff_daily >= 0.5):
            g2_icon = "🔴"
        elif dos < scale_dos_green and eff_daily >= 0.5:
            g2_icon = "🟡"
        elif dos > 120 and avail >= 50:
            g2_icon = "🟡"
        else:
            g2_icon = "🟢"

        # v3.2 3-Condition AND Return Spike Gate
        win_sales_for_spike = u7 if u7 >= 50 else (u14 if u14 >= 50 else u30)
        win_ret_for_spike = ret_7d if u7 >= 50 else (ret_14d if u14 >= 50 else ret_30d)
        win_rate_for_spike = ret_rate_7d if u7 >= 50 else (ret_rate_14d if u14 >= 50 else ret_rate_30d)
        ret_spike_ok = (
            win_sales_for_spike >= 50
            and win_ret_for_spike >= 8
            and win_rate_for_spike > bench["p50"]
            and win_rate_for_spike >= 0.05
            and (win_rate_for_spike - ret_rate_30d) >= 0.03
        )
        ret_over_red = (ret_30d >= 8 and ret_rate_30d > ret_red)
        low_rating = (rating_curr > 0 and rating_curr < 4.2)
        unsellable_share = (unsellable_30d / ret_30d) if ret_30d >= 5 else 0.0
        if low_rating or ret_over_red or ret_spike_ok:
            g3_icon = "🔴"
        elif (0 < rating_curr < 4.3) or (ret_30d >= 5 and ret_rate_30d > ret_yellow) or unsellable_share > 0.55:
            g3_icon = "🟡"
        else:
            g3_icon = "🟢"

        efn_note = f",已剔UK-EFN假镜像{efn_mirrored_qty}" if efn_mirrored_qty > 0 else ""
        inv_gate_txt = (
            f"库存{g2_icon}(可售{dos:.0f}d/现货含转运{dos_onhand:.0f}d[转运{fc_transfer}]{efn_note},在途{in_transit})"
            if fc_transfer > 0 else
            f"库存{g2_icon}(可售{dos:.0f}d/绿线{scale_dos_green:.0f}d{efn_note},在途{in_transit})"
        )
        gate_summary = (
            f"利润{g1_icon}(净利{profit_rate_7d*100:.1f}%/线10%,CPA {sym}{cpa_7d:.1f}/毛利{sym}{pre_ad_gp:.1f})｜"
            f"{inv_gate_txt}｜"
            f"口碑{g3_icon}({rating_curr:.1f}★,30d退{ret_rate_30d*100:.1f}%/红线{ret_red*100:.1f}%)"
        )

        ctx = {
            "shop_id": sid, "shop_label": sh, "currency": currency, "fx": fx, "sym": sym,
            "parent_asin": pa, "short_name": short_name, "live_title": live_title, "owner": owner,
            "auto_enrolled": is_auto_enrolled, "owner_uncertain": owner_uncertain,
            "mission_stage": mission_stage, "is_clearance": is_clearance, "is_new": is_new,
            "hero_asin": hero_asin, "hero": hero, "children": ch_list,
            "efn_children": efn_children, "efn_mirrored_qty": efn_mirrored_qty,
            "child_asins": {c["child_asin"] for c in ch_list} | {str(r.get("asin") or "") for r in online_by_parent.get((sid, pa), [])},
            "units_7d": u7, "units_14d": u14, "units_30d": u30, "eff_daily": round(eff_daily, 2),
            "sales_7d": sales_7d, "profit_7d": profit_7d, "profit_rate_7d": profit_rate_7d,
            "metrics_14d": metrics_14d, "metrics_30d": metrics_30d,
            "ad_cost_7d": ad_cost_7d, "ad_cost_sbv": ad_cost_sbv, "acos_sbv": acos_sbv,
            "ad_orders_7d": ad_orders_7d, "cpa_7d": cpa_7d, "tacos_7d": tacos_7d,
            "pre_ad_gp": round(pre_ad_gp, 2), "direct_purity": direct_purity, "nat_share_7d": nat_share_7d, "order_cvr_7d": order_cvr_7d,
            "avail": avail, "fc_transfer": fc_transfer, "fba_onhand": fba_onhand, "in_transit": in_transit,
            "dos": dos, "dos_onhand": dos_onhand, "dos_tot": dos_tot,
            "low_dos_red": low_dos_red, "scale_dos_green": scale_dos_green,
            "rating_curr": rating_curr, "rating_prev": rating_prev, "rcnt_curr": rcnt_curr, "rcnt_prev": rcnt_prev,
            "ret_7d": ret_7d, "ret_rate_7d": ret_rate_7d, "ret_30d": ret_30d, "ret_rate_30d": ret_rate_30d,
            "unsellable_share": round(unsellable_share, 3), "ret_p50": bench["p50"], "ret_red": ret_red, "ret_yellow": ret_yellow,
            "ret_spike_ok": ret_spike_ok, "ret_over_red": ret_over_red, "low_rating": low_rating,
            "g1_icon": g1_icon, "g2_icon": g2_icon, "g3_icon": g3_icon, "gate_summary": gate_summary,
        }
        asin_contexts.append(ctx)
        ctx_by_shop[sid].append(ctx)
        ctx_by_key[(sid, pa)] = ctx

    all_cards = []
    active_seckill_parents = set()
    active_coupons_by_parent = defaultdict(list)
    trend_cache = ensure_trend_cache(anchor_date=ANCHOR_DATE)

    # Merge identical Pan-EU multi-site storewide expiring coupons into 1 crisp card (avoid 5x spam for EU ops)
    paneu_groups = defaultdict(list)
    promo_cards_tmp = []
    for ptype, plist in (("优惠券Coupon", coupons), ("秒杀BD/LD", seckills), ("会员折扣VIP", vips)):
        for pr in plist:
            sid = str(pr.get("shopId") or "")
            if sid not in ALLOWED_SHOP_IDS:
                continue
            sh = LINGXI_SHOPS[sid]["label"]
            st = str(pr.get("activityStatus") or "").upper()
            end_dt = parse_dt_safe(pr.get("siteActivityTimeEnd") or pr.get("activityTimeEnd"))
            days_left = (end_dt - ANCHOR_DT).days if end_dt else 999
            pname = str(pr.get("name") or pr.get("title") or pr.get("amazonActivityId") or "")[:60]
            aid = str(pr.get("activityId") or "")
            matched = match_promo_to_parent(sid, f"{pr.get('name') or ''} {pr.get('title') or ''}", ctx_by_shop[sid])
            if ptype == "秒杀BD/LD" and st in ("ACTIVE", "RUNNING", "APPROVED", "UPCOMING") and matched:
                active_seckill_parents.add((sid, matched["parent_asin"]))
            if ptype == "优惠券Coupon" and st in ("ACTIVE", "RUNNING", "SCHEDULED", "EXPIRING_SOON") and days_left >= 0 and matched:
                dv = pr.get("discountValue")
                dt_c = "%" if pr.get("discountType") == "percentOff" else ""
                active_coupons_by_parent[(sid, matched["parent_asin"])].append(f"{dv}{dt_c}" if dv else pname[:18])

            is_suppressed = st in ("NEEDS_ATTENTION", "SUPPRESSED")
            is_expiring = (st in ("RUNNING", "ACTIVE", "EXPIRING_SOON", "SCHEDULED") and 0 <= days_left <= 7)
            if not (is_suppressed or is_expiring):
                continue

            end_str = str(pr.get("siteActivityTimeEnd") or "")[:10]
            disc_val = pr.get("discountValue")
            disc_txt = f"折扣{disc_val}{'%' if pr.get('discountType')=='percentOff' else ''}" if disc_val else ""
            if is_expiring and not matched and "21-EU" in sh:
                paneu_groups[(ptype, end_str, disc_txt)].append((sh, pname, aid, fnum(pr.get("saleAmount"), 0.0)))
                continue

            pa = matched["parent_asin"] if matched else f"店铺促销({sh})"
            prod = matched["short_name"] if matched else f"{sh}店铺促销"
            owner = matched["owner"] if matched else ("肖雨(21EU)" if "21-EU" in sh else ("孙子琴" if sh in ("28-US", "29-US") else "林倩芬"))
            gs = matched["gate_summary"] if matched else ""
            ms = matched["mission_stage"] if matched else "促销运维"
            sale_amt = fnum(pr.get("saleAmount"), 0.0)

            if is_suppressed:
                all_cards.append(make_card(
                    sh, pa, prod, owner, "🔴 P0", "价格策略·促销异常",
                    max(120.0, sale_amt),
                    f"{ptype} 状态异常({st})，活动时间至 {end_str}",
                    f"{ptype}「{pname}」(ID:{aid})",
                    f"立即进入后台促销页修复 {st} 异常（检查参考价/库存门槛），避免活动被踢出丧失流量",
                    "24h内恢复促销为 ACTIVE/RUNNING 状态",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
                ))
            elif is_expiring:
                prio = "🟡 P1" if days_left <= 3 else "🟢 P2"
                all_cards.append(make_card(
                    sh, pa, prod, owner, prio, "价格策略·促销到期续期",
                    max(60.0, sale_amt * 0.5),
                    f"{ptype} 将在 {days_left} 天后到期({end_str})，当前状态 {st} {disc_txt}",
                    f"{ptype}「{pname}」(ID:{aid})",
                    f"评估折后净利率是否 ≥10%：达标则提前续建下一期 {ptype} 防断档转化滑坡，不达标则到期自然下线",
                    f"到期日({end_str})前完成续期或下线决策，稳住转化率",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
                ))
    for (ptype, end_str, disc_txt), items in paneu_groups.items():
        sites = "/".join(sorted({x[0].replace("21-EU-", "") for x in items}))
        dleft = (parse_dt_safe(end_str) - ANCHOR_DT).days if parse_dt_safe(end_str) else 5
        tot_s = sum(x[3] for x in items)
        all_cards.append(make_card(
            f"21-EU({sites})", f"泛欧促销({len(items)}站)", f"泛欧{len(items)}站{ptype}同步到期", "肖雨(21EU)",
            "🟡 P1" if dleft <= 3 else "🟢 P2", "价格策略·促销到期续期",
            max(80.0, tot_s * 0.5),
            f"欧洲 {len(items)} 站({sites}) {ptype}({disc_txt}) 将在 {dleft} 天后({end_str})同步到期（如「{items[0][1][:32]}」）",
            f"泛欧{len(items)}站 {ptype}（IDs:{','.join(x[2] for x in items[:3])}等）",
            "统一核查折后净利率是否 ≥10%：达标则在到期前一次性续建欧洲各站下一期优惠券防断档",
            f"{end_str}前完成欧洲{len(items)}站续期或下线决策",
            gate_summary="", mission_stage="泛欧促销运维", source_batch="v3.3-B1(新)"
        ))

    # ============================================================
    # 8. PER-ASIN PARALLEL EVALUATORS (ALL 6 FAMILIES INDEPENDENT!)
    # ============================================================
    for ctx in asin_contexts:
        sid, sh, pa = ctx["shop_id"], ctx["shop_label"], ctx["parent_asin"]
        prod, owner, sym, fx = ctx["short_name"], ctx["owner"], ctx["sym"], ctx["fx"]
        gs, ms = ctx["gate_summary"], ctx["mission_stage"]
        tr_info = get_product_trend(f"{prod} {ctx['live_title']}", anchor_date=ANCHOR_DATE, cache=trend_cache)

        # Collect live SP campaigns that ACTUALLY SPENT in 7d (v3.7: prevents citing campaigns whose keywords are ALL paused!)
        parent_live_camps = []
        seen_cids = set()
        for lc in live_camps_by_parent.get((sh, pa), []):
            cid = lc["campaign_id"]
            c7_cost = lc["curr_7d_total"]["cost"]
            if cid not in seen_cids and c7_cost >= 5.0:
                seen_cids.add(cid)
                parent_live_camps.append((lc["name"], c7_cost))
        parent_live_camps.sort(key=lambda x: -x[1])
        top_live_camp_str = "、".join(f"「{n[:24]}」(7d花{sym}{co:.0f})" for n, co in parent_live_camps[:2])
        ctx["active_coupons"] = active_coupons_by_parent.get((sid, pa), [])

        # ---------- FAMILY A: BASE v3.2 OPS CARDS (upgraded >=10% net margin) ----------
        if not ctx["is_clearance"]:
            # A1. Zero-stock promoted children (v3.7: STRICTLY require live enabled ad product AND recent 2d spend >= 1.0 -> kills already-paused false alerts!)
            oos_promoted = []
            for ch in ctx["children"]:
                ca = ch["child_asin"]
                ags = child_adgroups.get((sid, ca), [])
                if ch["available"] == 0 and ags and ch["ad_cost_2d"] >= 1.0:
                    # Check whether ad groups already contain other in-stock children
                    has_instock_sibling_in_ag = False
                    sample_camp = ags[0][2]
                    for cid, agid, cname in ags:
                        peers = adgroup_children.get((sid, cid, agid), set()) - {ca}
                        if any(child_by_key.get((sid, p), {}).get("available", 0) > 0 for p in peers):
                            has_instock_sibling_in_ag = True
                            break
                    # Check SKU-specific keyword campaign naming
                    is_sku_specific = any(k in sample_camp.lower() for k in ["尺码", "颜色", "size", "color", "gold", "silver", "black", "rose", "精准", "exact"])
                    oos_promoted.append((ch, len(ags), sample_camp, has_instock_sibling_in_ag, is_sku_specific))
            if oos_promoted:
                oos_promoted.sort(key=lambda x: (-x[0]["ad_cost_2d"], -x[0]["ad_cost_7d"]))
                ch, n_ag, cname, has_sib, is_spec = oos_promoted[0]
                efn_ch_note = f"（欧盟本地物理可售=0，后台显示{ch['efn_mirrored_qty']}件系UK仓EFN镜像）" if ch.get("is_efn_mirror") else ""
                post_txt = f"断货后近2日仍在实烧{sym}{ch['ad_cost_2d']:.1f}({ch['ad_clicks_2d']}点，7d累计{sym}{ch['ad_cost_7d']:.0f})"
                if has_sib:
                    act = f"同广告组已含其他在售子体→仅在组内暂停零库存子体 {ch['child_asin']}（无需新建交接），防到货前复烧"
                elif is_spec:
                    act = f"该活动疑为断货子体专属词根→直接暂停活动「{cname[:26]}」待在途({ch['in_transit']})入库后重开，勿塞不匹配变体"
                else:
                    in_sibs = [s for s in ctx["children"] if s["child_asin"] != ch["child_asin"] and s["dos"] >= 21 and s["available"] >= 30]
                    ho = f"将通用词承接至有货主力 {in_sibs[0]['child_asin']}(可售{in_sibs[0]['available']}/{in_sibs[0]['dos']:.0f}d)" if in_sibs else "待在途入库后重启"
                    act = f"暂停零库存子体 {ch['child_asin']} 投放，{ho}"
                prio = "🔴 P0" if ch["ad_cost_2d"] >= 3.0 else "🟡 P1"
                all_cards.append(make_card(
                    sh, pa, prod, owner, prio, "基础·零库存在投停投",
                    max(40.0, ch["ad_cost_2d"] * 3.5 * fx, ch["ad_cost_7d"] * 0.5 * fx),
                    f"子体 {ch['child_asin']} FBA可售=0{efn_ch_note} 却仍在{n_ag}个启用活动里持续烧费；{post_txt}",
                    f"子体 {ch['child_asin']}｜活动「{cname[:28]}」等{n_ag}个",
                    act,
                    f"24h内核实子体 {ch['child_asin']} 在广告组已暂停，断货期广告花费=0",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.7基础"
                ))

            # A2. Hero / Parent Stockout OR Low-DoS Expansion Veto
            # v3.7: STRICTLY require hero child STILL has an enabled SP ad AND spent >= 1.0 in last 2 days! (Fixes B0HQH6FT1G / B0HC25HK66 / B0G1Y2JJHC / B0HBVH6BQK!)
            hero_ags = child_adgroups.get((sid, ctx["hero_asin"]), []) if ctx["hero"] else []
            hero_burning_2d = bool(ctx["hero"] and ctx["hero"]["available"] == 0 and hero_ags and ctx["hero"]["ad_cost_2d"] >= 1.0)
            if hero_burning_2d:
                h_efn_note = f"（欧盟本地物理可售=0，后台显示{ctx['hero']['efn_mirrored_qty']}件系UK仓EFN镜像）" if ctx["hero"].get("is_efn_mirror") else ""
                all_cards.append(make_card(
                    sh, pa, prod, owner, "🔴 P0", "库存预警·主推断货关停",
                    max(100.0, ctx["hero"]["ad_cost_2d"] * 3.5 * fx, ctx["ad_cost_7d"] * fx),
                    f"主推子体 {ctx['hero_asin']} FBA可售=0{h_efn_note}（在途{ctx['hero']['in_transit']}），且近2日仍在实烧{sym}{ctx['hero']['ad_cost_2d']:.1f}（仍在{len(hero_ags)}个启用广告组）",
                    f"主推子体 {ctx['hero_asin']}｜活动「{hero_ags[0][2][:26]}」等{len(hero_ags)}个",
                    "主推已0库存且近2日仍在产生花费→立即关闭/暂停该断货子体广告（严禁写“降Bid稳不断货”），待在途上架再重开",
                    "24h内断货主推广告花费归0，追踪在途入库节点",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.7基础"
                ))
            elif ctx["avail"] > 0 and ctx["dos"] < ctx["low_dos_red"] and ctx["eff_daily"] >= 0.5:
                if ctx["fc_transfer"] > 0 and ctx["dos_onhand"] >= 15.0:
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🟡 P1", "库存预警·临断禁扩控流",
                        max(50.0, ctx["sales_7d"] * 0.25 * fx),
                        f"父体当前可售{ctx['avail']}件({ctx['dos']:.1f}d) < 红线{ctx['low_dos_red']:.0f}天，但FBA库间转运/处理中已有{ctx['fc_transfer']}件（现货合计{ctx['fba_onhand']}件/{ctx['dos_onhand']:.0f}d，在途{ctx['in_transit']}）",
                        f"父ASIN {pa}｜主推 {ctx['hero_asin']}",
                        "转运入仓前暂不扩量/不提预算→小幅稳速控流防止可售瞬间归0（无需恐慌加急补货），同步盯紧库间转运释放节点",
                        f"库间转运({ctx['fc_transfer']}件)上架前保持可售>0，上架后恢复正常推流",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.5基础"
                    ))
                else:
                    tr_note = f"，转运{ctx['fc_transfer']}件" if ctx["fc_transfer"] > 0 else ""
                    # v4.1 Near-stockout coupon-first & competition-intensity gate (林倩芬 & 宋萧帆 confirmed)
                    live_coups = ctx.get("active_coupons") or []
                    ss_comp_cnt = 0
                    try:
                        if not hasattr(main, "_ss_comp_cache"):
                            _sp = os.path.join(OUT_DIR, "lingxi_v33_ss_mcp_cache_latest.json")
                            main._ss_comp_cache = json.load(open(_sp, encoding="utf-8")).get("asins", {}) if os.path.exists(_sp) else {}
                        _sc = main._ss_comp_cache.get(f"{sh}|{pa}") or main._ss_comp_cache.get(pa) or {}
                        _comps = _sc.get("competitors") or []
                        ss_comp_cnt = sum(1 for c in _comps if float(c.get("monthly_sales") or c.get("units") or 0) >= 150)
                        if ss_comp_cnt == 0 and len(_comps) >= 6:
                            ss_comp_cnt = len(_comps)
                    except Exception:
                        ss_comp_cnt = 0
                    high_comp = ss_comp_cnt >= 5
                    if live_coups:
                        coup_str = "/".join(live_coups[:2])
                        oos_act = (
                            f"一票否决扩量/提预算→【先收券】当前挂有在跑优惠券({coup_str})，优先调低或暂停高额Coupon控速保利，"
                            f"再压低广泛与自动出价15%-20%（{'强竞争赛道保自然位禁止硬涨原价/降价' if high_comp else '收券后视增速再决定是否小步提价'}），"
                            f"同步在中台「🏭中台父子件&催货」核对子件是否可组装或找采购催货"
                        )
                    elif ctx["profit_rate_7d"] >= 0.20 and not high_comp:
                        oos_act = (
                            f"一票否决扩量/提预算→压低广泛与自动出价15%-20%；因净利{ctx['profit_rate_7d']*100:.0f}%≥20%且同规格强竞品较少({ss_comp_cnt}款)，"
                            f"可小步试探提价+5%~8%拉长可售天数保利；同步在中台「🏭中台父子件&催货」核对子件组装/催货"
                        )
                    else:
                        comp_warn = f"（强竞争赛道/竞品{ss_comp_cnt}款，需保自然位，禁止硬涨原价或降价打乱权重）" if high_comp else "（竞争度待复核，保自然位优先）"
                        oos_act = (
                            f"一票否决扩量/提预算→压低广泛与自动出价15%-20%控速防断货{comp_warn}，"
                            f"同步在中台「🏭中台父子件&催货」核对子件是否可提交组装或找对应采购催货"
                        )
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🔴 P0", "库存预警·临断禁扩控流",
                        max(80.0, ctx["sales_7d"] * 0.4 * fx),
                        f"父体FBA可售仅{ctx['avail']}件/DoS {ctx['dos']:.1f}天 < 红线{ctx['low_dos_red']:.0f}天（现货含转运{ctx['fba_onhand']}件{tr_note}，在途{ctx['in_transit']}"
                        + (f"，在跑券{'/'.join(live_coups[:2])}" if live_coups else "") + "）",
                        f"父ASIN {pa}｜主推 {ctx['hero_asin']}",
                        oos_act,
                        f"在途入库前不断货（保持可售>0），优先收紧大额券并保住核心词自然位",
                        gate_summary=gs, mission_stage=ms, source_batch="v4.1基础"
                    ))

            # A3. Profit Loss / Low Margin (<10%!) 3-Branch / New Launch Controlled Loss / Post-Restock Grace
            if ctx["profit_7d"] < 0 and (ctx["sales_7d"] > 0 or ctx["ad_cost_7d"] > 0):
                just_restocked = (
                    ctx["avail"] > 0 and ctx["units_7d"] > 0 and ctx["units_7d"] <= 12
                    and ctx["units_14d"] <= ctx["units_7d"] * 1.15
                    and ctx["units_30d"] <= ctx["units_7d"] * 1.35
                )
                if ctx["is_new"] and ctx["dos"] >= 14 and abs(ctx["profit_7d"]) * fx <= 150 and (ctx["pre_ad_gp"] <= 0 or ctx["cpa_7d"] <= ctx["pre_ad_gp"] * 1.3):
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🟡 P1", "基础·新品控损测词",
                        abs(ctx["profit_7d"]) * fx,
                        f"新品冷启7d净亏{sym}{ctx['profit_7d']:.0f}(≤$150容忍线)，可售{ctx['dos']:.0f}天≥14天，CPA {sym}{ctx['cpa_7d']:.2f}",
                        f"新品父体 {pa}｜主推 {ctx['hero_asin']}",
                        "维持控损测词节奏，每周否掉高点击0单词，守住45天累计广告费$1,500硬熔断线",
                        "14日内自然单占比提至≥35%，单周净亏维持≤$150",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.2基础"
                    ))
                elif just_restocked:
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🟡 P1", "基础·低净利(<10%)修复",
                        max(40.0, abs(ctx["profit_7d"]) * fx),
                        f"断货刚补回冷启观察（近7d占近14d销量≥87%，刚恢复上架≤5天），7d净亏{sym}{ctx['profit_7d']:.0f}，暂不按成熟款强停广告",
                        f"父ASIN {pa} 复产重启活动组",
                        "复产冷启5天内免于一刀切关停→仅否掉高点击0单词并把预算控在稳态水平，满7天后再按净利10%线复核",
                        "复产满7–14日后净利率恢复至≥10%",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.4基础"
                    ))
                else:
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🔴 P0", "基础·整体亏损止血",
                        max(120.0, abs(ctx["profit_7d"]) * 2.0 * fx),
                        f"成熟款7d整体净亏{sym}{ctx['profit_7d']:.0f}(净利率{ctx['profit_rate_7d']*100:.1f}%<0%)，广告{sym}{ctx['ad_cost_7d']:.0f}(TACOS {ctx['tacos_7d']*100:.0f}%)",
                        f"父ASIN {pa} 高ACOS活动组",
                        "立即暂停亏损最严重的广泛/自动活动，核查是否叠加过多Coupon或低转化高退货拖累",
                        "7日内TACOS压降≥8pp，整体净利转正",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.2基础"
                    ))
            elif ctx["sales_7d"] > 0 and 0.0 <= ctx["profit_rate_7d"] < HEALTHY_NET_MARGIN:
                # 3-Branch Low Margin (<10%) Diagnosis (using live 7d adSpaceReport campaigns!)
                c_list = live_camps_by_parent.get((sh, pa), [])
                bleed_c = [c for c in c_list if c["curr_7d_total"]["cpa"] > ctx["pre_ad_gp"] and c["curr_7d_total"]["cost"] >= 20]
                bleed_c.sort(key=lambda x: -x["curr_7d_total"]["cost"])
                if ctx["ad_orders_7d"] >= 3 and ctx["pre_ad_gp"] > 0 and ctx["cpa_7d"] > ctx["pre_ad_gp"]:
                    if bleed_c:
                        target_c = f"SP活动「{bleed_c[0]['name']}」等高CPA活动"
                    elif top_live_camp_str:
                        target_c = f"高预算在投活动 {top_live_camp_str} 等共{len(parent_live_camps)}个"
                    else:
                        target_c = f"父体 {pa} CPA超毛利活动"
                    act = f"分支①广告超毛利(CPA {sym}{ctx['cpa_7d']:.2f}>毛利{sym}{ctx['pre_ad_gp']:.2f})→对{target_c}定位最差效率版位降价15%并否0单词"
                elif ctx["direct_purity"] is not None and ctx["direct_purity"] < 0.50 and ctx["ad_orders_7d"] >= 5:
                    if c_list:
                        target_c = f"混投活动「{c_list[0]['name']}」"
                    elif top_live_camp_str:
                        target_c = f"在投混投活动 {top_live_camp_str}"
                    else:
                        target_c = f"父体 {pa} 多变体混投活动"
                    act = f"分支②归因错配(本品纯度仅{ctx['direct_purity']*100:.0f}%<50%)→核查{target_c}中慢动子体并暂停，把预算收回主推 {ctx['hero_asin']}"
                else:
                    # Profitable ads + budget on hero -> DO NOT cut profitable ads!
                    target_c = f"父体 {pa} 主图/自然转化与促销结构"
                    act = (
                        f"分支③广告本身达标(CPA {sym}{ctx['cpa_7d']:.2f}≤毛利{sym}{ctx['pre_ad_gp']:.2f})，严禁误砍盈利广告！"
                        f"低利根因在自然单占比仅{ctx['nat_share_7d']*100:.0f}%/TACOS {ctx['tacos_7d']*100:.1f}%或促销挤压→测新主图提自然CTR/CVR并校准Coupon梯度"
                    )
                all_cards.append(make_card(
                    sh, pa, prod, owner, "🟡 P1", "基础·低净利(<10%)修复",
                    max(50.0, ctx["sales_7d"] * (HEALTHY_NET_MARGIN - ctx["profit_rate_7d"]) * fx),
                    f"父体7d整体净利率{ctx['profit_rate_7d']*100:.1f}% < 健康线10%（净利{sym}{ctx['profit_7d']:.0f}，自然占比{ctx['nat_share_7d']*100:.0f}%）",
                    target_c, act,
                    "14日内父体整体净利率提升至≥10%",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.2基础"
                ))

            # A4. Worst-Efficiency Placement / Off-Amazon Bleed (v3.5 LIVE 7d adSpaceReport, ZERO frozen cache!)
            live_camps_sorted = sorted(live_camps_by_parent.get((sh, pa), []), key=lambda x: -x["curr_7d_total"]["cost"])
            a4_non_off_emitted = 0
            for c in live_camps_sorted:
                tot = c["curr_7d_total"]
                ob = c["placements_curr_7d"]["Off-Amazon"]
                off_bleed_live = (
                    ob["cost"] >= 15.0
                    and c["off_spend_share"] >= 0.15
                    and (ob["orders"] == 0 or (ctx["pre_ad_gp"] > 0 and ob["cpa"] > ctx["pre_ad_gp"] * 1.15))
                )
                if off_bleed_live:
                    all_cards.append(make_card(
                        sh, pa, prod, owner, "🔴 P0", "基础·站外版位止血",
                        ob["cost"] * fx,
                        f"活动「{c['name']}」近7d({WIN_7D[0][5:]}~{WIN_7D[1][5:]})站外实烧{sym}{ob['cost']:.0f}(占{c['off_spend_share']*100:.0f}%)出{ob['orders']}单，CPA {sym}{ob['cpa']:.1f}",
                        f"SP活动「{c['name']}」(ID:{c['campaign_id']})",
                        "立即将该活动站外策略切为 MINIMIZE_SPEND 并小幅下调底Bid",
                        "48h内切MINIMIZE_SPEND，站外花费占比压至<5%",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.5实盘"
                    ))
                elif a4_non_off_emitted < 2 and ctx["pre_ad_gp"] > 0 and tot["cost"] >= 20.0 and tot["cpa"] > ctx["pre_ad_gp"] * 1.15 and tot["clicks"] >= 25:
                    # v3.2: Target WORST-EFFICIENCY placement (clicks>=15 or spend>=15% & highest CPA), NOT highest-spend!
                    pls = c["placements_curr_7d"]
                    cand_pls = [
                        (p, pls[p]) for p in ("TOS", "ROS", "PP", "Off-Amazon")
                        if pls[p]["clicks"] >= 15 or (tot["cost"] > 0 and pls[p]["cost"] / tot["cost"] >= 0.15)
                    ]
                    if cand_pls:
                        worst_p, wm = max(cand_pls, key=lambda kv: kv[1]["cpa"])
                        other_summary = " / ".join(f"{p} CPA {sym}{pls[p]['cpa']:.1f}({pls[p]['clicks']}点/{pls[p]['orders']}单)" for p in ("TOS", "ROS", "PP") if pls[p]["clicks"] > 0)
                        if worst_p in ("ROS", "Off-Amazon"):
                            act = f"最差效率失血版位为 {worst_p}（CPA {sym}{wm['cpa']:.1f}，远差于他位）→ 下调活动底Bid 15%-20%，并给达标TOS/PP补+20%溢价以精准压降{worst_p}"
                        else:
                            act = f"最差效率失血版位为 {worst_p}（CPA {sym}{wm['cpa']:.1f}）→ 下调 {worst_p} 版位溢价15%-20%并否掉高点击0单词"
                        all_cards.append(make_card(
                            sh, pa, prod, owner, "🟡 P1", "基础·最差版位精准控CPA",
                            max(35.0, wm["cost"] * 0.5 * fx),
                            f"近7d({WIN_7D[0][5:]}~{WIN_7D[1][5:]})活动CPA {sym}{tot['cpa']:.2f}>毛利{sym}{ctx['pre_ad_gp']:.2f}；分版位：{other_summary}",
                            f"SP活动「{c['name']}」·{worst_p}版位",
                            act,
                            f"14日内该活动CPA压降至≤{sym}{ctx['pre_ad_gp']:.2f}",
                            gate_summary=gs, mission_stage=ms, source_batch="v3.5实盘"
                        ))
                        a4_non_off_emitted += 1
                elif a4_non_off_emitted < 2 and ctx["g1_icon"] == "🟢" and ctx["g2_icon"] == "🟢" and ctx["g3_icon"] == "🟢":
                    # Triple-lock scaling ONLY when all 3 gates Green AND SellerSprite traffic is NOT in post-event/off-season downturn!
                    if (not tr_info["is_downturn"]) and c["budget"] > 0 and tot["cost"] >= 20.0 and tot["orders"] >= 3 and tot["budget_util"] >= 0.80 and ctx["pre_ad_gp"] > 0 and tot["cpa"] <= ctx["pre_ad_gp"]:
                        all_cards.append(make_card(
                            sh, pa, prod, owner, "🟢 P2", "基础·达标扩量",
                            max(45.0, tot["cost"] * 0.25 * fx),
                            f"{gs}；近7d({WIN_7D[0][5:]}~{WIN_7D[1][5:]})预算利用率{tot['budget_util']*100:.0f}%≥80%且CPA {sym}{tot['cpa']:.2f}≤毛利｜{tr_info['badge']}",
                            f"SP活动「{c['name']}」(当前日预算{sym}{c['budget']:.0f})",
                            f"三门实测达标、可售{ctx['dos']:.0f}天充裕且类目流量平稳/上行→日预算小步+20%(至{sym}{c['budget']*1.2:.0f})，单变量放量",
                            f"7日订单+15%，保持CPA≤{sym}{ctx['pre_ad_gp']:.2f}与净利率≥10%",
                            gate_summary=gs, mission_stage=ms, source_batch="v3.5实盘"
                        ))
                        a4_non_off_emitted += 1

            # A5. Return Spike (3-Condition AND) / Dynamic Red-Line Breach
            if ctx["ret_spike_ok"] or ctx["ret_over_red"]:
                reason = (
                    f"通过退货陡升三重门控（当期退货{ctx['ret_rate_7d']*100:.1f}%>类目P50 {ctx['ret_p50']*100:.1f}%且≥5%，销量分母≥50，绝对升幅≥+3pp）"
                    if ctx["ret_spike_ok"] else
                    f"30d退货率{ctx['ret_rate_30d']*100:.1f}%({ctx['ret_30d']}件) > 类目动态红线{ctx['ret_red']*100:.1f}%"
                )
                all_cards.append(make_card(
                    sh, pa, prod, owner, "🔴 P0" if ctx["ret_spike_ok"] else "🟡 P1", "基础·退货VOC排雷",
                    max(60.0, ctx["ret_30d"] * 4.0 * fx),
                    reason,
                    f"父ASIN {pa}（子体退货钻取）",
                    "导出近14日后台VOC退因并核对1-3★差评，区分图文认知差(改图)与工厂品控硬伤(追批次)",
                    f"48h内定位VOC主因，14日退货率压回≤{ctx['ret_red']*100:.1f}%",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.2基础"
                ))

        # ---------- FAMILY B (NEW #1): INVENTORY EXTENSION (Restock PO / Overstock·LTSF) ----------
        # B1. Restock PO Alert (v3.7: NEVER recommend restocking a mature deeply-negative-margin product <-15% like clearance B0FR8WTBR4!)
        if (not ctx["is_clearance"]) and ctx["eff_daily"] >= 1.0 and (ctx["is_new"] or ctx["profit_rate_7d"] >= -0.15):
            lead_plus_buf = 60.0 if ctx["mission_stage"] == "爆款主推" else 50.0
            if ctx["dos_tot"] < lead_plus_buf and ctx["dos_onhand"] < 35.0:
                target_days = 75 if ctx["mission_stage"] == "爆款主推" else 60
                po_qty = int(math.ceil(ctx["eff_daily"] * target_days - ctx["avail"] - ctx["fc_transfer"] - ctx["in_transit"]))
                if po_qty >= 30:
                    prio = "🔴 P0" if ctx["dos_tot"] < 30 else "🟡 P1"
                    tr_part = f"+转运{ctx['fc_transfer']}" if ctx["fc_transfer"] > 0 else ""
                    all_cards.append(make_card(
                        sh, pa, prod, owner, prio, "库存预警·补货下单提醒",
                        max(70.0, ctx["eff_daily"] * 14 * max(2.0, ctx["pre_ad_gp"]) * fx),
                        f"加权日销{ctx['eff_daily']:.1f}件/天，当前可售{ctx['avail']}({ctx['dos']:.0f}d){tr_part}+在途{ctx['in_transit']}，含转运在途总DoS仅{ctx['dos_tot']:.0f}天 < 补货线{lead_plus_buf:.0f}天",
                        f"父ASIN {pa}｜主推 {ctx['hero_asin']}",
                        f"核对易数中台国内仓现货与在采数量，尽快安排约 {po_qty} 件发货/补单（优先保障Top2主力子体不断码）",
                        f"3日内完成发货计划/采购下单确认，使含在途总DoS回到≥{target_days}天",
                        gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
                    ))

        # B2. Overstock (>120d) & Aging(>180d) / Long-Term Storage Fee Alert
        on_rows = online_by_parent.get((sid, pa), [])
        age180_qty = 0
        age180_asins = []
        for r in on_rows:
            im = r.get("inventoryManage") or {}
            q180 = int(fnum(im.get("invAge181To270Days"))) + int(fnum(im.get("invAge271To365Days"))) + int(fnum(im.get("invAge365PlusDays")))
            if q180 > 0:
                age180_qty += q180
                age180_asins.append((str(r.get("asin") or ""), q180))
        age180_asins.sort(key=lambda x: -x[1])
        ltsf_list = ltsf_by_parent.get((sid, pa), [])
        ltsf_fee = sum(fnum(x.get("mo6longTermsStorageFee")) + fnum(x.get("mo12LongTermsStorageFee")) for x in ltsf_list)
        ltsf_qty = int(sum(fnum(x.get("qtyCharged6moLongTermStorageFee")) + fnum(x.get("qtyCharged12MoLongTermStorageFee")) for x in ltsf_list))

        if (not ctx["is_clearance"]) and (age180_qty >= 20 or ltsf_fee >= 5.0 or (ctx["dos"] > 120 and ctx["avail"] >= 80)):
            top_aged = ", ".join(f"{a}({q}件)" for a, q in age180_asins[:3])
            ev_parts = []
            if ctx["dos"] > 120:
                ev_parts.append(f"父体可售{ctx['avail']}件/DoS {ctx['dos']:.0f}天>120天")
            if age180_qty > 0:
                ev_parts.append(f"库龄>180天共{age180_qty}件({top_aged})")
            if ltsf_fee > 0:
                ev_parts.append(f"近60d已扣长仓费{sym}{ltsf_fee:.1f}({ltsf_qty}件)")
            prio = "🟡 P1" if (ltsf_fee >= 15.0 or age180_qty >= 100) else "🟢 P2"
            has_live_coup = bool(ctx.get("active_coupons"))
            coup_note = f"（当前已有在跑优惠券 {'/'.join(ctx['active_coupons'][:2])}，请直接调优现有券档位勿重复叠券）" if has_live_coup else ""
            overstock_act = (
                f"{tr_info['badge']} → 当前处于淡季/节后低需求期，优先冻结该冗余SKU补货；对超龄子体申请Outlet/站外清仓或调至5%–10%温和券档位（避免大额裸券击穿净利）{coup_note}"
                if tr_info["is_downturn"]
                else f"对超180天滞销子体单独开Outlet/5%–10%Coupon梯级清货或创建移除订单（守住净利底线），严禁继续对该冗余SKU补货{coup_note}"
            )
            all_cards.append(make_card(
                sh, pa, prod, owner, prio, "库存预警·冗余与长仓费",
                max(30.0, ltsf_fee * 4.0 * fx, age180_qty * 0.8),
                "；".join(ev_parts) + (f"｜{tr_info['badge']}" if tr_info["is_downturn"] else ""),
                f"父ASIN {pa}" + (f"｜超龄子体 {age180_asins[0][0]}" if age180_asins else ""),
                overstock_act,
                "14日内清理/降耗超龄库存≥30%，下月长期仓储费归零或降半且不因盲目大券击穿净利",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))

        # ---------- FAMILY C (NEW #2): BD / LD OPPORTUNITY ----------
        if (not ctx["is_clearance"] and not ctx["is_new"]
                and tr_info["regime"] != "OFF_SEASON"
                and (sid, pa) not in active_seckill_parents
                and ctx["dos"] >= 60 and ctx["avail"] >= 150
                and ctx["profit_rate_7d"] >= 0.12
                and ctx["rating_curr"] >= 4.2
                and ctx["units_7d"] >= 10):
            # Check post-15%-discount net margin (assuming 15% off price reduces net margin by ~12.5pp after referral fee savings)
            est_post_bd_margin = ctx["profit_rate_7d"] - 0.125
            if est_post_bd_margin >= HEALTHY_NET_MARGIN or (ctx["profit_rate_7d"] >= 0.18 and ctx["dos"] >= 80):
                all_cards.append(make_card(
                    sh, pa, prod, owner, "🟢 P2", "价格策略·BD/LD提报机会",
                    max(55.0, ctx["sales_7d"] * 0.35 * fx),
                    f"可售{ctx['avail']}件/DoS {ctx['dos']:.0f}天≥60天，净利率{ctx['profit_rate_7d']*100:.1f}%≥12%，星级{ctx['rating_curr']:.1f}★，当前无在跑秒杀",
                    f"父ASIN {pa}｜主推 {ctx['hero_asin']}",
                    f"去后台秒杀推荐页核查7天BD/LD资格，按折后净利率仍≥10%原则（建议折扣10%-15%）提报一期冲量去库",
                    "7日内确认BD/LD提报排期，活动期周销拉升≥40%且折后净利率≥10%",
                    gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
                ))

        # ---------- FAMILY D (NEW #3): REVIEW CHANGE ALERTS ----------
        rvs = rev_by_parent.get((sid, pa), [])
        neg_rvs = [r for r in rvs if int(fnum(r.get("star"), 5)) <= 3]
        del_rvs = rev_del_by_parent.get((sid, pa), [])
        rating_drop = round(ctx["rating_prev"] - ctx["rating_curr"], 2) if (ctx["rating_prev"] > 0 and ctx["rating_curr"] > 0) else 0.0
        rcnt_drop = (ctx["rcnt_prev"] - ctx["rcnt_curr"]) if (ctx["rcnt_prev"] > 0 and ctx["rcnt_curr"] > 0) else 0

        if len(neg_rvs) >= 2 or (ctx["is_new"] and len(neg_rvs) >= 1 and min(int(fnum(r.get("star"), 5)) for r in neg_rvs) <= 2):
            snippets = []
            for nr in neg_rvs[:3]:
                st_i = int(fnum(nr.get("star"), 1))
                tit = str(nr.get("title") or nr.get("content") or "")[:45].replace("\n", " ")
                snippets.append(f"{st_i}★({nr.get('asin')}):{tit}")
            prio = "🔴 P0" if (ctx["rating_curr"] < 4.3 or len(neg_rvs) >= 3) else "🟡 P1"
            all_cards.append(make_card(
                sh, pa, prod, owner, prio, "评论变动·新增差评预警",
                max(65.0, ctx["sales_7d"] * 0.15 * fx),
                f"近7天新增1-3★差评 {len(neg_rvs)} 条（当前星级{ctx['rating_curr']:.1f}★/{ctx['rcnt_curr']}评）：" + "；".join(snippets),
                f"父ASIN {pa}｜差评子体 {neg_rvs[0].get('asin')}",
                "逐条复核新增差评原文，区分图文认知差(补尺寸/佩戴说明图)与实物品控缺陷(追批次)，合规范围内通过后台买家沟通安抚",
                "48h内完成差评归因登记，阻止星级跌破4.2★红线",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))
        elif rating_drop >= 0.10 or len(del_rvs) >= 1 or rcnt_drop >= 3:
            parts = []
            if rating_drop >= 0.10:
                parts.append(f"星级较上周下降{rating_drop:.1f}★({ctx['rating_prev']:.1f}→{ctx['rating_curr']:.1f}★)")
            if rcnt_drop >= 3:
                parts.append(f"总评分数减少{rcnt_drop}条({ctx['rcnt_prev']}→{ctx['rcnt_curr']})")
            if del_rvs:
                parts.append(f"赛狐监控到近7d被删评论{len(del_rvs)}条")
            prio = "🔴 P0" if (ctx["rating_curr"] < 4.2 or rcnt_drop >= 10) else "🟡 P1"
            all_cards.append(make_card(
                sh, pa, prod, owner, prio, "评论变动·星级/评数异动",
                max(55.0, ctx["sales_7d"] * 0.12 * fx),
                "；".join(parts),
                f"父ASIN {pa}",
                "排查是否发生变体被拆分、近期差评拉低均分或直评被平台清理，及时核对前台展示星级",
                "48h内查明评数/星级变动原因并恢复变体绑定（若被拆）",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))

        # ---------- FAMILY E (NEW #4): FBA FULFILLMENT FEE JUMP -> RE-MEASURE ----------
        # Strictly SAME-CALIBER comparisons ONLY + Low-Inventory-Level Fee & Peak-Surcharge Guard:
        #   E1: Recent 7d ACTUAL per-unit FBA ship fee vs Prior Month ACTUAL per-unit FBA ship fee
        #       (AND gate: >=0.25 AND >=+8%, EXCLUDING US <28d Low-Inventory-Level Fee and cases where
        #        catalog standard `fbaFees` did NOT jump above baseline!)
        #   E2: Same-parent same-pack sibling catalog `fbaFees` tier jump (>=+0.45 AND >=+15% above parent median)
        on_by_child = {str(r.get("asin") or "").strip(): r for r in on_rows}
        is_us_shop = (LINGXI_SHOPS[sid]["region"] == "US")
        fee_hits = []
        for ch in ctx["children"]:
            ca = ch["child_asin"]
            # v3.5.1 Guard: Skip EU/UK EFN cross-border mirrored SKUs (€4.96 is EFN fee, NOT a Cubiscan dimension error!)
            if (sid, ca) in efn_mirror_map:
                continue
            fb_b = fee_base_map.get((sid, ca))
            fb_c = fee_curr_map.get((sid, ca))
            if not fb_b or fb_b["qty"] < 5 or fb_b["fee"] <= 0:
                continue
            unit_base = fb_b["fee"] / fb_b["qty"]
            if fb_c and fb_c["qty"] >= 5 and fb_c["fee"] > 0:
                unit_curr = fb_c["fee"] / fb_c["qty"]
                diff = unit_curr - unit_base
                pct = diff / unit_base if unit_base > 0 else 0.0
                if diff >= FBA_FEE_JUMP_ABS and pct >= FBA_FEE_JUMP_PCT:
                    # Guard 1: US Low-Inventory-Level Fee applies whenever historical/current supply < 28d -> NOT a dimension error!
                    ch_u7 = ch.get("units_7d", 0) or fb_c["qty"]
                    ch_dos = (ch.get("available", 0) / (ch_u7 / 7.0)) if ch_u7 > 0 else ctx["dos"]
                    if is_us_shop and (ctx["dos"] < 28.0 or ch_dos < 28.0):
                        continue
                    # Guard 2: Cross-check catalog standard `fbaFees` — if catalog fee didn't jump above baseline,
                    # the actual fee delta is a surcharge (low-inventory / peak), NOT a Cubiscan tier re-measurement issue!
                    cat_fee = fnum((on_by_child.get(ca) or {}).get("fbaFees"), 0.0)
                    if cat_fee > 0 and cat_fee <= unit_base + 0.15:
                        continue
                    fee_hits.append((
                        diff * max(fb_c["qty"], ch["units_7d"]) * 4.0 * fx,
                        ca, "实扣配送费跳涨", unit_base, unit_curr, diff, pct, fb_c["qty"],
                        f"近7d实扣单件配送费{sym}{unit_curr:.2f} vs 上月基线{sym}{unit_base:.2f}(+{sym}{diff:.2f}/+{pct*100:.1f}%, 目录标准费{sym}{cat_fee:.2f}, 7d销{fb_c['qty']}件)"
                    ))

        # Check E2: Sibling Tier Jump inside the same parent (strictly same-pack variants, EXCLUDING EFN €4.96 mirrors!)
        if not fee_hits and len(on_rows) >= 3:
            instock_fees = []
            for r in on_rows:
                lf = fnum(r.get("fbaFees"), 0.0)
                ca = str(r.get("asin") or "")
                if (sid, ca) in efn_mirror_map:
                    continue
                av = int(fnum((r.get("inventoryManage") or {}).get("available"))) or child_by_key.get((sid, ca), {}).get("available", 0)
                if lf > 0 and av > 0:
                    instock_fees.append((ca, lf, str(r.get("variationChildStr") or ""), av))
            if len(instock_fees) >= 3:
                med = statistics.median(x[1] for x in instock_fees)
                med_var = next((x[2] for x in instock_fees if abs(x[1] - med) < 0.05), "")
                for ca, lf, vstr, av in instock_fees:
                    if is_different_pack_variant(vstr, med_var):
                        continue
                    # Secondary EFN guard: EU local low-price FBA (~€1.6-€2.5) vs €4.2+ cross-border EFN
                    if sid in EU_CONTINENTAL_SHOPS and med <= 2.50 and lf >= 4.20:
                        continue
                    diff = lf - med
                    pct = diff / med if med > 0 else 0.0
                    if diff >= SIBLING_FEE_JUMP_ABS and pct >= SIBLING_FEE_JUMP_PCT:
                        u7_c = child_by_key.get((sid, ca), {}).get("units_7d", 0)
                        if u7_c >= 3 or av >= 30:
                            fee_hits.append((
                                diff * max(10, u7_c * 4) * fx,
                                ca, "同父体异档跳费", med, lf, diff, pct, u7_c,
                                f"子体 {ca}{vstr} FBA配送费{sym}{lf:.2f} 高于同父体中位数{sym}{med:.2f}(+{sym}{diff:.2f}/+{pct*100:.0f}%)"
                            ))

        if fee_hits:
            fee_hits.sort(key=lambda x: -x[0])
            imp, ca, kind, u_b, u_c, df, pc, q7, ev = fee_hits[0]
            more = f"（同父另有{len(fee_hits)-1}个子体异常）" if len(fee_hits) > 1 else ""
            prio = "🔴 P0" if (imp >= 100.0 or df >= 0.70) else "🟡 P1"
            all_cards.append(make_card(
                sh, pa, prod, owner, prio, "配送费变动·申请重测",
                max(40.0, imp),
                ev + more,
                f"子体 {ca}（FNSKU尺寸重量复测）",
                f"核对包装实测长宽高/重量，后台开Case申请FBA重新测量（Cubiscan），并追索多扣配送费赔偿",
                f"7日内完成重测，单件FBA配送费回落至约{sym}{u_b:.2f}（月省约${imp:.0f}）",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))

        # ---------- FAMILY F (NEW #5): LISTING ANOMALY ALERTS + v3.5.1 EU/UK EFN MIRROR ALERT ----------
        bb_lost = []
        inactive_instock = []
        for r in on_rows:
            ca = str(r.get("asin") or "")
            if (sid, ca) in efn_mirror_map:
                # EFN-mirrored SKUs lose BuyBox due to cross-border EFN, NOT hijackers -> handled by dedicated EFN card below!
                continue
            im = r.get("inventoryManage") or {}
            av = int(fnum(im.get("available"))) or child_by_key.get((sid, ca), {}).get("available", 0)
            st = str(r.get("onlineStatus") or "").strip()
            bb = r.get("buyBoxWinner")
            if av >= 5 and st and st.lower() != "active":
                inactive_instock.append((ca, av, st, str(r.get("variationChildStr") or "")))
            elif av >= 3 and (not st or st.lower() == "active") and bb is False:
                bb_lost.append((ca, av, fnum(r.get("listingPrice") or r.get("standardPrice")), str(r.get("variationChildStr") or "")))

        if ctx["efn_children"]:
            efn_list = sorted(ctx["efn_children"], key=lambda x: -x[1]["mirrored_qty"])
            efn_desc = "；".join(
                f"{ca}({em['sku'] or em['variation'] or '子体'}: 后台假可售{em['mirrored_qty']}实为UK仓{em['uk_avail']}, 欧盟库龄{em['eu_age']}/不可售{em['unful']}, 跨境费{sym}{em['cat_fee']:.2f})"
                for ca, em in efn_list[:3]
            )
            more_e = f" 等共{len(efn_list)}个子体" if len(efn_list) > 3 else ""
            has_hero_or_bb = any(ca == ctx["hero_asin"] or em.get("buybox") is False for ca, em in efn_list)
            prio_e = "🔴 P0" if (has_hero_or_bb or len(efn_list) >= 2) else "🟡 P1"
            all_cards.append(make_card(
                sh, pa, prod, owner, prio_e, "库存预警·英欧EFN假库存(欧盟断货)",
                max(75.0, ctx["sales_7d"] * 0.35 * fx, ctx["efn_mirrored_qty"] * 3.0),
                f"确诊欧盟本地物理可售=0，后台显示库存系英国仓通过EFN跨境镜像（会导致丢购物车+配送费跳至€4.96，严禁误查跟卖或开Case重测尺寸）：{efn_desc}{more_e}",
                f"子体 {', '.join(ca for ca, _ in efn_list[:3])}" + ("（含主推!）" if has_hero_or_bb else ""),
                "① 若该SKU继续主推欧盟：立即安排头程直发德国/欧盟仓补货（入库后BuyBox自动恢复、配送费回落至约€1.64–€1.87）；② 若不打算再做欧盟：后台关闭对应SKU的UK↔EU远程配送(EFN)防高运费亏单",
                "48h内确认直发欧盟补货计划或关闭EFN；欧盟仓上架后BuyBox恢复且配送费回落至本地低价档",
                gate_summary=gs, mission_stage=ms, source_batch="v3.5.1-EFN"
            ))

        if ctx.get("owner_uncertain"):
            all_cards.append(make_card(
                sh, pa, prod, owner, "🟡 P1", "档案维护·新品归属待认领",
                max(55.0, ctx["sales_7d"] * 0.15 * fx, ctx["ad_cost_7d"] * fx),
                f"系统动态纳管到活跃产品（近7d销{ctx['units_7d']}件/30d销{ctx['units_30d']}件/广告{sym}{ctx['ad_cost_7d']:.1f}/可售{ctx['avail']}件），但赛狐开发归属(devList)为空，无法自动判定责任运营",
                f"父ASIN {pa}｜主推 {ctx['hero_asin']}（{ctx['live_title'][:42]}）",
                "请打开飞书《🧬 灵犀单品规格与核心词档案》→「❓ 待确认责任运营(请填写)」视图，在【人工确认·责任运营】列下拉选择 林倩芬 / 孙子琴 / 黄柳怡 / 肖雨(21EU)（或 非灵犀/不纳管），保存后次日起自动归入对应运营待办",
                "24h内在飞书单品档案表完成归属认领，次日生效不再推送待认领提醒",
                gate_summary=gs, mission_stage=ms, source_batch="v3.6.1-AutoEnroll"
            ))

        if inactive_instock:
            inactive_instock.sort(key=lambda x: -x[1])
            ca, av, st, vstr = inactive_instock[0]
            all_cards.append(make_card(
                sh, pa, prod, owner, "🔴 P0", "Listing异常·有货不可售",
                max(100.0, ctx["sales_7d"] * 0.5 * fx),
                f"子体 {ca}{vstr} FBA可售{av}件，但在线状态为 {st}（共{len(inactive_instock)}个有货子体非Active）",
                f"子体 {ca}｜状态={st}",
                "立即登录后台库存管理排查是否被禁售/变狗/缺合规资料/图片违规，优先恢复在售状态",
                "24h内查明原因并提交申诉/修复，恢复为 Active",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))
        if bb_lost:
            bb_lost.sort(key=lambda x: -x[1])
            ca, av, lp, vstr = bb_lost[0]
            is_hero_bb = (ca == ctx["hero_asin"])
            all_cards.append(make_card(
                sh, pa, prod, owner, "🔴 P0" if (is_hero_bb or len(bb_lost) >= 3) else "🟡 P1", "Listing异常·丢失购物车",
                max(80.0, ctx["sales_7d"] * (0.6 if is_hero_bb else 0.25) * fx),
                f"子体 {ca}{vstr} 有可售库存{av}件(标价{sym}{lp:.2f})却丢失BuyBox（同父共{len(bb_lost)}个子体丢购物车）",
                f"子体 {ca}" + ("（当前主推!）" if is_hero_bb else ""),
                "立即打开前台排查是否被恶意跟卖（透明计划/品牌投诉赶跟卖）或因近期涨价触发亚马逊站外比价抑制购物车",
                "24h内夺回 BuyBox（buyBoxWinner 恢复 True）",
                gate_summary=gs, mission_stage=ms, source_batch="v3.3-B1(新)"
            ))

    # ---------- FAMILY B3 (NEW #1c): STUCK FBA SHIPMENTS (>7d UNCHANGED WITH MATERIAL UNRECEIVED QTY) ----------
    for sd in stuck_details:
        unrec = sd["qty_unreceived"]
        shipped = sd["qty_shipped"]
        unrec_ratio = (unrec / shipped) if shipped > 0 else 1.0
        # Filter out trivial 1-9 unit rounding discrepancies (<3% unreceived)!
        if not (unrec >= 10 and (unrec_ratio >= 0.03 or unrec >= 30)):
            continue
        sid = sd["shop_id"]
        sh = sd["shop_label"]
        matched_ctx = None
        for it_a in sd["asins"]:
            pa_m = child_by_key.get((sid, it_a), {}).get("parent_asin") or online_by_child.get((sid, it_a), {}).get("parentAsin")
            if pa_m and (sid, pa_m) in ctx_by_key:
                matched_ctx = ctx_by_key[(sid, pa_m)]
                break
        pa = matched_ctx["parent_asin"] if matched_ctx else f"FBA货件({sd['amazon_shipment_id']})"
        prod = matched_ctx["short_name"] if matched_ctx else f"货件 {sd['name'][:26]}"
        owner = matched_ctx["owner"] if matched_ctx else ("肖雨(21EU)" if "21-EU" in sh else ("孙子琴" if sh in ("28-US", "29-US") else "林倩芬"))
        prio = "🔴 P0" if (sd["days_stuck"] >= 20 and unrec >= 20) or unrec >= 100 else "🟡 P1"
        all_cards.append(make_card(
            sh, pa, prod, owner, prio, "库存预警·货件卡收货",
            max(75.0, unrec * 2.5),
            f"货件 {sd['amazon_shipment_id']}({sd['fc']}) 状态 {sd['status']} 已卡 {sd['days_stuck']} 天无更新(最后更新{sd['update_time']})，发{shipped}件/已收{sd['qty_received']}件/未收{unrec}件({unrec_ratio*100:.1f}%, {sd['cartons']}箱)",
            f"FBA货件 {sd['amazon_shipment_id']}「{sd['name'][:26]}」",
            "向物流商索取签收单POD与发票，核对后台货件差异调查开放日期，到期立即开Case发起丢件索赔",
            "48h内取齐POD签收凭证并跟进仓库上架或提交差异索赔",
            gate_summary=matched_ctx["gate_summary"] if matched_ctx else "",
            mission_stage=matched_ctx["mission_stage"] if matched_ctx else "货件运维",
            source_batch="v3.3-B1(新)"
        ))

    # ============================================================
    # 9. QUOTA CONTROL: MAX 3 / PARENT ASIN, MAX 20 / OWNER
    # ============================================================
    all_cards.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"], c["shop_label"], c["parent_asin"]))

    asin_cnt = defaultdict(int)
    owner_cnt = defaultdict(int)
    push_queue = []
    backlog_pool = []

    for idx, c in enumerate(all_cards, 1):
        c["card_id"] = f"C{idx:03d}"
        ak = (c["shop_label"], c["parent_asin"])
        ow = c["owner"]
        if asin_cnt[ak] < MAX_CARDS_PER_ASIN and owner_cnt[ow] < MAX_CARDS_PER_OWNER:
            c["queue"] = "主推送队列"
            c["quota_reason"] = ""
            asin_cnt[ak] += 1
            owner_cnt[ow] += 1
            push_queue.append(c)
        else:
            c["queue"] = "待办池"
            c["quota_reason"] = (
                f"该ASIN当日已达{MAX_CARDS_PER_ASIN}张上限"
                if asin_cnt[ak] >= MAX_CARDS_PER_ASIN else
                f"{ow}当日已达{MAX_CARDS_PER_OWNER}张上限"
            )
            backlog_pool.append(c)

    # Summary stats
    by_type_all = defaultdict(int)
    by_type_push = defaultdict(int)
    by_owner_push = defaultdict(int)
    by_owner_backlog = defaultdict(int)
    by_prio_push = defaultdict(int)
    for c in all_cards:
        by_type_all[c["card_type"]] += 1
        if c["queue"] == "主推送队列":
            by_type_push[c["card_type"]] += 1
            by_owner_push[c["owner"]] += 1
            by_prio_push[c["priority"]] += 1
        else:
            by_owner_backlog[c["owner"]] += 1

    output = {
        "meta": {
            "version": "v3.3-Batch1",
            "anchor_date": ANCHOR_DATE,
            "win_7d": WIN_7D,
            "win_14d": WIN_14D,
            "win_30d": WIN_30D,
            "healthy_net_margin": HEALTHY_NET_MARGIN,
            "max_cards_per_asin": MAX_CARDS_PER_ASIN,
            "max_cards_per_owner": MAX_CARDS_PER_OWNER,
            "elapsed_sec": round(time.time() - t0, 1),
            "api_calls": dict(_CALL_STATS),
            "total_cards_generated": len(all_cards),
            "push_queue_count": len(push_queue),
            "backlog_pool_count": len(backlog_pool),
            "by_type_all": dict(sorted(by_type_all.items(), key=lambda x: -x[1])),
            "by_type_push": dict(sorted(by_type_push.items(), key=lambda x: -x[1])),
            "by_owner_push": dict(by_owner_push),
            "by_owner_backlog": dict(by_owner_backlog),
            "by_prio_push": dict(by_prio_push),
        },
        "push_queue": push_queue,
        "backlog_pool": backlog_pool,
        "asin_gate_snapshots": [
            {
                "shop_label": x["shop_label"], "parent_asin": x["parent_asin"],
                "hero_asin": x["hero_asin"], "short_name": x["short_name"],
                "live_title": x["live_title"], "owner": x["owner"],
                "auto_enrolled": bool(x.get("auto_enrolled")),
                "owner_uncertain": bool(x.get("owner_uncertain")),
                "mission_stage": x["mission_stage"], "units_7d": x["units_7d"],
                "sales_7d": x["sales_7d"], "profit_7d": x["profit_7d"],
                "profit_rate_7d": x["profit_rate_7d"], "order_cvr_7d": x["order_cvr_7d"],
                "nat_share_7d": x["nat_share_7d"], "rating_curr": x["rating_curr"],
                "dos": x["dos"], "dos_onhand": x["dos_onhand"], "dos_tot": x["dos_tot"],
                "ad_cost_7d": x["ad_cost_7d"], "cpa_7d": x["cpa_7d"],
                "tacos_7d": x["tacos_7d"], "pre_ad_gp": x["pre_ad_gp"],
                "avail": x["avail"], "fc_transfer": x["fc_transfer"], "fba_onhand": x["fba_onhand"],
                "efn_mirrored_qty": x["efn_mirrored_qty"],
                "efn_mirror_asins": [ca for ca, _ in x["efn_children"]],
                "in_transit": x["in_transit"],
                "rcnt_curr": x["rcnt_curr"], "ret_30d": x["ret_30d"],
                "ret_rate_30d": x["ret_rate_30d"], "gate_summary": x["gate_summary"],
                "active_coupons": x.get("active_coupons") or [],
                "is_clearance": bool(x.get("is_clearance")),
                "metrics_14d": x.get("metrics_14d") or {},
                "metrics_30d": x.get("metrics_30d") or {},
                "units_prev7d": int(get_fm(pprev7_idx.get((x["shop_id"], x["parent_asin"])), "saleNum")) if pprev7_idx.get((x["shop_id"], x["parent_asin"])) else 0,
            }
            for x in asin_contexts
        ],
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    with open(OUTPUT_JSON_LATEST, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    # Export lightweight catalog snapshot for v3.5 Product Profile Sync & Batch-2 child->parent mapping
    light_online = []
    for r in online_rows:
        sid = r["_shop_id"]
        light_online.append({
            "shop_id": sid,
            "shop_label": LINGXI_SHOPS[sid]["label"],
            "parentAsin": str(r.get("parentAsin") or "").strip(),
            "asin": str(r.get("asin") or "").strip(),
            "sku": str(r.get("sku") or "").strip(),
            "title": str(r.get("title") or "").strip(),
            "variationChildStr": str(r.get("variationChildStr") or "").strip(),
            "onlineStatus": str(r.get("onlineStatus") or "").strip(),
            "listingPrice": r.get("listingPrice") or r.get("standardPrice"),
            "fbaFees": r.get("fbaFees"),
            "buyBoxWinner": r.get("buyBoxWinner"),
            "inventoryManage": r.get("inventoryManage") or {},
        })
    with open(ONLINE_PRODUCTS_LATEST, "w", encoding="utf-8") as f:
        json.dump({"anchor_date": ANCHOR_DATE, "rows": light_online}, f, ensure_ascii=False, indent=1)

    print(f"\n=== DONE in {output['meta']['elapsed_sec']}s ===", flush=True)
    print(f"Total Cards={len(all_cards)} | Main Push={len(push_queue)} | Backlog={len(backlog_pool)}", flush=True)
    print("Push by Owner:", dict(by_owner_push), "| Backlog by Owner:", dict(by_owner_backlog), flush=True)
    print("Push by Priority:", dict(by_prio_push), flush=True)
    print("All Cards by Type:", json.dumps(output["meta"]["by_type_all"], ensure_ascii=False), flush=True)
    print("Push Cards by Type:", json.dumps(output["meta"]["by_type_push"], ensure_ascii=False), flush=True)
    print("Saved:", OUTPUT_JSON, flush=True)


if __name__ == "__main__":
    main()
