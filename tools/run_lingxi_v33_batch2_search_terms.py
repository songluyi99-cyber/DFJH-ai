# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.3 Batch-2 Action-Card Engine:
  1) 广告优化·高耗0单否词 (Search-Term Bleed Negation — role-aware, deduped against existing negatives)
  2) 广告优化·机会词加投 (High-CVR Winning Search-Term Harvesting — deduped against existing EXACT keywords & gated by DoS >= 15d)

Data Sources (100% Real, Read-Only, Strictly Lingxi 8 Whitelisted Shops):
  - Sellfox 14d SP Customer Search Term Report (`lingxi_sp_search_terms_20261130_1213_part1.xlsx`, 50,450 rows)
  - Sellfox live `get_sp_ad_product_list`, `get_sp_keyword_list`, `get_sp_negative_keyword_list`, `get_sp_campaign_ne_keyword_page`
  - Lingxi v3.3 Batch-1 ASIN gate snapshots (`lingxi_v33_batch1_cards_20261215.json` + baseline CSV)
"""

import csv
import json
import os
import re
import time
import threading
import urllib.parse
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

# ============================================================
# CONFIG & ISOLATION (Dynamic daily windows!)
# ============================================================
MCP_CONFIG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"
CONTRACTS_PATH = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\sellfox_contracts_v33.json"
ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
ANCHOR_DT = date.fromisoformat(ANCHOR_DATE)
ST_START = (ANCHOR_DT - timedelta(days=15)).isoformat()
ST_END = (ANCHOR_DT - timedelta(days=2)).isoformat()
ST_TAG = f"{ST_START.replace('-', '')}_{ST_END.replace('-', '')[4:]}"
SEARCH_TERM_XLSX = rf"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_sp_search_terms_{ST_TAG}_part1.xlsx"
BATCH1_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch1_cards_latest.json"
if not os.path.exists(BATCH1_JSON):
    BATCH1_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch1_cards_20261215.json"
BASELINE_CSV = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\全四店56款运营分析_v2.0_20261201-1208\01_灵犀四店经营总览与三道闸门.csv"
OUTPUT_JSON = rf"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch2_search_cards_{ANCHOR_DT.strftime('%Y%m%d')}.json"
OUTPUT_JSON_LATEST = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_batch2_search_cards_latest.json"
SP_META_CACHE = rf"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v33_b2_sp_meta_cache_{ANCHOR_DT.strftime('%Y%m%d')}.json"

# Global stop/generic roots NEVER allowed for Negative Phrase (protects core traffic!)
PROTECTED_GLOBAL_ROOTS = {
    "the", "and", "for", "with", "from", "that", "this", "your", "our", "you", "all", "new", "best", "top",
    "set", "pack", "pair", "pairs", "pcs", "piece", "pieces", "kit", "box", "gift", "gifts", "mini", "cute",
    "small", "tiny", "big", "large", "medium", "long", "short", "thin", "thick", "wide", "real", "fine",
    "women", "woman", "womens", "men", "mens", "man", "girl", "girls", "lady", "ladies", "adult", "unisex",
    "gold", "silver", "white", "black", "rose", "pink", "blue", "green", "clear", "color", "colors", "plated",
    "sterling", "925", "14k", "18k", "24k", "titanium", "g23", "f136", "steel", "stainless", "surgical", "metal",
    "jewelry", "jewellery", "schmuck", "bijoux", "joyas", "gioielli", "earring", "earrings", "stud", "studs",
    "necklace", "necklaces", "chain", "chains", "pendant", "pendants", "ring", "rings", "bracelet", "bracelets",
    "piercing", "piercings", "moissanite", "diamond", "diamonds", "crystal", "pearl", "zirconia", "cubic",
    "hypoallergenic", "sensitive", "ears", "ear", "nose", "belly", "navel", "cartilage", "helix", "tragus",
    "flat", "back", "backs", "flatback", "screw", "post", "posts", "hoop", "hoops", "huggie", "huggies",
    "cross", "tool", "tools", "grabber", "taper", "insole", "insoles", "shoe", "shoes", "height", "lift",
    "bookend", "bookends", "book", "books", "cat", "loofah", "luffa", "bath", "shower", "brush", "back",
    "grip", "grips", "strap", "straps", "gym", "lifting", "weight", "workout", "frame", "sand", "wedding",
    "ball", "balls", "baoding", "hand", "der", "die", "das", "für", "fur", "mit", "und", "von", "aus",
    "pour", "avec", "femme", "homme", "para", "con", "mujer", "hombre", "per", "donna", "uomo", "dopo",
    "gemqueen", "musecloud", "bootmoon", "sllaiss", "inch", "mm", "16g", "18g", "20g", "14g",
}


def tokenize_roots(text):
    """Extract lowercase alphabetic word roots (length >= 3, excluding pure numbers/ASINs)."""
    toks = re.findall(r"[a-zäöüßéèêàçñáíóú]{3,}", (text or "").lower())
    return [t for t in toks if not re.match(r"^b0[a-z0-9]{8}$", t)]

LINGXI_SHOPS = {
    "56706": {"label": "48-US", "sf_name": "AMAZON-48-US", "currency": "USD"},
    "49440": {"label": "28-US", "sf_name": "AMAZON-28-US", "currency": "USD"},
    "56580": {"label": "29-US", "sf_name": "AMAZON-29-US", "currency": "USD"},
    "57143": {"label": "21-EU-DE", "sf_name": "Amazon-21-EU-DE", "currency": "EUR"},
    "57140": {"label": "21-EU-UK", "sf_name": "Amazon-21-EU-UK", "currency": "GBP"},
    "57141": {"label": "21-EU-FR", "sf_name": "Amazon-21-EU-FR", "currency": "EUR"},
    "57139": {"label": "21-EU-ES", "sf_name": "Amazon-21-EU-ES", "currency": "EUR"},
    "57142": {"label": "21-EU-IT", "sf_name": "Amazon-21-EU-IT", "currency": "EUR"},
}
ALLOWED_SHOP_IDS = set(LINGXI_SHOPS.keys())
SFNAME_TO_SID = {v["sf_name"].upper(): k for k, v in LINGXI_SHOPS.items()}
LABEL_TO_SID = {v["label"]: k for k, v in LINGXI_SHOPS.items()}
FX_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}

cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8"))["mcpServers"]["sellfox-lingxi"]
URL = cfg.get("serverUrl") or cfg.get("url")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
HEADERS.update(cfg["headers"])
CONTRACTS = json.load(open(CONTRACTS_PATH, encoding="utf-8"))
_TOOL_LOCKS = defaultdict(threading.Lock)
_LAST_TS = defaultdict(float)


def fnum(v, d=0.0):
    if v is None or v == "" or v == "--":
        return d
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def cur_sym(c):
    return {"USD": "$", "EUR": "€", "GBP": "£"}.get(c, "$")


def sf_exec(tool_id, params):
    if "shop_id" in params:
        assert str(params["shop_id"]) in ALLOWED_SHOP_IDS
    if "shop_ids" in params:
        for sid in params["shop_ids"]:
            assert str(sid) in ALLOWED_SHOP_IDS
    def _refresh_contract(tid):
        dpay = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "sf_describe", "arguments": {"tool_ids": [tid], "detail": False}
        }}
        dreq = urllib.request.Request(URL, data=json.dumps(dpay).encode("utf-8"), headers=HEADERS, method="POST")
        with urllib.request.urlopen(dreq, timeout=60) as dr:
            draw = dr.read().decode("utf-8")
        dres = None
        for line in draw.splitlines():
            if line.startswith("data:"):
                dres = json.loads(json.loads(line[5:].strip())["result"]["content"][0]["text"])
                break
        if dres is None:
            dres = json.loads(json.loads(draw)["result"]["content"][0]["text"])
        for t in dres.get("tools") or []:
            if t.get("tool_id") == tid:
                CONTRACTS[tid] = t
                json.dump(CONTRACTS, open(CONTRACTS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    for attempt in range(2):
        if tool_id not in CONTRACTS or not CONTRACTS[tool_id].get("contract_version"):
            _refresh_contract(tool_id)
        cv = CONTRACTS[tool_id]["contract_version"]
        with _TOOL_LOCKS[tool_id]:
            dt = time.time() - _LAST_TS[tool_id]
            if dt < 0.29:
                time.sleep(0.29 - dt)
            _LAST_TS[tool_id] = time.time()
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "sf_execute", "arguments": {"tool_id": tool_id, "contract_version": cv, "params": params}
        }}
        req = urllib.request.Request(URL, data=json.dumps(payload).encode("utf-8"), headers=HEADERS, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8")
        res = None
        for line in raw.splitlines():
            if line.startswith("data:"):
                res = json.loads(json.loads(line[5:].strip())["result"]["content"][0]["text"])
                break
        if res is None:
            res = json.loads(json.loads(raw)["result"]["content"][0]["text"])
        if res.get("error_code") == "CONTRACT_VERSION_MISMATCH" and attempt == 0:
            _refresh_contract(tool_id)
            continue
        return res
    return res


def ensure_search_term_xlsx(shop_ids):
    """Auto-export & download fresh 14-day Lingxi SP Customer Search Term Report via Sellfox if not already downloaded today."""
    if os.path.exists(SEARCH_TERM_XLSX) and os.path.getsize(SEARCH_TERM_XLSX) > 10000:
        print(f"  Using today's Search Term XLSX: {os.path.basename(SEARCH_TERM_XLSX)}", flush=True)
        return SEARCH_TERM_XLSX
    print(f"  Exporting fresh 14d SP Search Term Report ({ST_START} ~ {ST_END}) for Lingxi 8 shops...", flush=True)
    r_cr = sf_exec("create_ad_download_task", {
        "shop_ids": shop_ids, "ad_type_code": "sp", "report_type_code": "adSearchTermReport",
        "time_unit": "summary", "report_start_date": ST_START, "report_end_date": ST_END,
        "state_list": ["enabled"]
    })
    tid = str((r_cr.get("data") or {}).get("id") or "")
    assert tid, f"create_ad_download_task failed: {r_cr}"
    urls = []
    for _ in range(24):
        time.sleep(3)
        r_st = sf_exec("get_ad_download_task_page_list", {
            "task_ids": [tid], "shop_ids": shop_ids, "page_no": 1, "page_size": 20
        })
        rows = (r_st.get("data") or {}).get("rows") or []
        if rows and rows[0].get("reportState") == "已生成" and (rows[0].get("downloadUrl") or []):
            urls = rows[0]["downloadUrl"]
            break
    assert urls, f"Search Term report task {tid} did not finish in time"
    parts = urllib.parse.urlsplit(urls[0])
    safe_u = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/"), parts.query, parts.fragment))
    urllib.request.urlretrieve(safe_u, SEARCH_TERM_XLSX)
    print(f"  Downloaded fresh Search Term XLSX ({os.path.getsize(SEARCH_TERM_XLSX):,} bytes): {SEARCH_TERM_XLSX}", flush=True)
    return SEARCH_TERM_XLSX


def pull_token(tool_id, shop_ids, state="enabled", page_size=500, max_pages=20):
    out = []
    for sid in shop_ids:
        nt = None
        for _ in range(max_pages):
            pr = {"shop_id": sid, "page_size": page_size}
            if state:
                pr["state"] = state
            if nt:
                pr["next_token"] = nt
            res = sf_exec(tool_id, pr)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for x in rows:
                x["_shop_id"] = sid
                out.append(x)
            nt = data.get("next_token") or data.get("nextToken")
            if not nt or len(rows) < page_size:
                break
    return out


def pull_camp_ne_kw(shop_ids):
    out = []
    for sid in shop_ids:
        for p in range(1, 20):
            res = sf_exec("get_sp_campaign_ne_keyword_page", {
                "shop_id": sid, "state": "enabled", "page_no": p, "page_size": 200
            })
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for x in rows:
                x["_shop_id"] = sid
                out.append(x)
            if len(rows) < 200 or p >= int(data.get("total_pages") or 1):
                break
    return out


def read_search_term_xlsx(path):
    """Fast pure-stdlib streaming parser for large Sellfox Search Term .xlsx (50k+ rows in ~3s)."""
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
                for ev, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == si_tag:
                        ss.append("".join(t.text or "" for t in elem.iter(t_tag)))
                        elem.clear()

        def col_idx(ref):
            letters = "".join(ch for ch in ref if ch.isalpha())
            n = 0
            for ch in letters:
                n = n * 26 + (ord(ch.upper()) - 64)
            return n - 1

        headers = None
        rows = []
        with z.open("xl/worksheets/sheet1.xml") as f:
            for ev, elem in ET.iterparse(f, events=("end",)):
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
    return headers, rows


def classify_role(camp_name, targeting_type=""):
    n = (camp_name or "").lower()
    tt = (targeting_type or "").lower()
    if "自动" in n or tt == "自动":
        if any(k in n for k in ["低价", "捡漏", "0.1", "0.15", "0.2", "0.25", "low"]):
            return "SP低价捡漏自动"
        return "SP高价自动"
    if any(k in n for k in ["精准", "exact", "核心词", "四黄", "单关键词"]):
        return "SP精准"
    if any(k in n for k in ["广泛", "broad", "词组", "phrase", "拓词"]):
        return "SP广泛"
    if any(k in n for k in ["定投", "asin", "商品", "类目", "竞品", "关联"]):
        return "SP商品定位"
    return "SP手动其他"


def is_asin_term(s):
    return bool(re.match(r"^b0[a-z0-9]{8}$", (s or "").strip().lower()))


def main():
    t0 = time.time()
    print("=== LINGXI v3.3 BATCH-2 SEARCH-TERM ENGINE (NEGATION + OPPORTUNITY HARVESTING) ===", flush=True)

    # 1. Load Batch-1 ASIN gate snapshots & baseline pre-ad GP
    b1 = json.load(open(BATCH1_JSON, encoding="utf-8"))
    snap_by_key = {}
    for x in b1.get("asin_gate_snapshots") or []:
        sid = LABEL_TO_SID.get(x["shop_label"])
        if sid:
            snap_by_key[(sid, x["parent_asin"])] = x

    gp_by_key = {}
    code_to_parent = defaultdict(list)  # e.g. (sid, "E0004") -> parent_asin
    with open(BASELINE_CSV, encoding="utf-8-sig") as f:
        brows = list(csv.reader(f))
    bhdr = brows[4]
    for r in brows[5:]:
        if r and r[0].strip().isdigit():
            d = dict(zip(bhdr, r))
            sid = LABEL_TO_SID.get(d["店铺/站点"])
            pa = d["父ASIN"].strip()
            if sid and pa:
                gp_by_key[(sid, pa)] = fnum(d.get("模拟广告前毛利"), 5.5)
                # Extract product code like E0004, N001, D0005, P0001, B0003, EF0002
                m = re.search(r"\(([A-Z]{1,3}\d{3,4})\)", d.get("主子ASIN & 产品简称", ""))
                if m:
                    code_to_parent[(sid, m.group(1).upper())].append(pa)

    # Also build child->parent map from previous v3.1 audit JSON (fast local map) + online products via Sellfox
    v31_path = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
    child_to_parent = {}
    if os.path.exists(v31_path):
        v31 = json.load(open(v31_path, encoding="utf-8"))
        for a in v31.get("asins") or []:
            sid = a["shop_id"]
            pa = a["parent_asin"]
            if a.get("dynamic_hero_1"):
                child_to_parent[(sid, a["dynamic_hero_1"])] = pa
            if a.get("legacy_hero_child"):
                child_to_parent[(sid, a["legacy_hero_child"])] = pa
            for h in a.get("top3_heroes") or []:
                child_to_parent[(sid, h["child_asin"])] = pa
        for r in v31.get("promoted_oos_radar") or []:
            child_to_parent[(r["shop_id"], r["child_asin"])] = r["parent_asin"]

    # 2. Auto-export today's 14d Search-Term XLSX + pull (or load today's cached) live SP keywords/negatives/ad-products
    shop_ids = list(LINGXI_SHOPS.keys())
    print(f"[1/3] Ensuring fresh 14d SP Search Term XLSX ({ST_START}~{ST_END}) & loading live SP metadata...", flush=True)
    xlsx_path = ensure_search_term_xlsx(shop_ids)
    headers, st_rows = read_search_term_xlsx(xlsx_path)
    if os.path.exists(SP_META_CACHE):
        meta_c = json.load(open(SP_META_CACHE, encoding="utf-8"))
        sp_ads, sp_kws, ag_neg, cp_neg = meta_c["sp_ads"], meta_c["sp_kws"], meta_c["ag_neg"], meta_c["cp_neg"]
        print("  Loaded SP meta from local today-cache.", flush=True)
    else:
        with ThreadPoolExecutor(max_workers=4) as ex:
            f_ads = ex.submit(pull_token, "get_sp_ad_product_list", shop_ids, "enabled", 500, 15)
            f_kws = ex.submit(pull_token, "get_sp_keyword_list", shop_ids, "enabled", 500, 20)
            f_ag_ne = ex.submit(pull_token, "get_sp_negative_keyword_list", shop_ids, "enabled", 500, 15)
            f_cp_ne = ex.submit(pull_camp_ne_kw, shop_ids)
            sp_ads = f_ads.result()
            sp_kws = f_kws.result()
            ag_neg = f_ag_ne.result()
            cp_neg = f_cp_ne.result()
        json.dump({"sp_ads": sp_ads, "sp_kws": sp_kws, "ag_neg": ag_neg, "cp_neg": cp_neg},
                  open(SP_META_CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    print(f"  SearchTermRows={len(st_rows)} | SPAds={len(sp_ads)} | LiveKWs={len(sp_kws)} | AgNeg={len(ag_neg)} | CampNeg={len(cp_neg)}", flush=True)

    # Build campaign->parent map from SP ad products (distinguishing focused <=2-parent campaigns vs multi-product Bulk campaigns!)
    camp_to_asins = defaultdict(set)
    for a in sp_ads:
        sid = a["_shop_id"]
        cid = str(a.get("campaignId") or "")
        ca = str(a.get("asin") or "").strip()
        if cid and ca:
            camp_to_asins[(sid, cid)].add(ca)

    camp_to_parent = {}
    bulk_multi_parent_camps = set()
    for (sid, cid), cas in camp_to_asins.items():
        parents = set()
        for ca in cas:
            if (sid, ca) in snap_by_key:
                parents.add(ca)
            elif (sid, ca) in child_to_parent and (sid, child_to_parent[(sid, ca)]) in snap_by_key:
                parents.add(child_to_parent[(sid, ca)])
        if len(parents) == 1:
            camp_to_parent[(sid, cid)] = next(iter(parents))
        elif len(parents) == 2:
            camp_to_parent[(sid, cid)] = max(parents, key=lambda p: abs(snap_by_key[(sid, p)].get("profit_7d", 0)))
        elif len(parents) >= 3:
            bulk_multi_parent_camps.add((sid, cid))

    # Existing negated keywords per (shop_id, campaign_id) and (shop_id, adgroup_id)
    neg_by_camp = defaultdict(set)
    neg_by_ag = defaultdict(set)
    for x in cp_neg:
        kw = str(x.get("keywordText") or "").strip().lower()
        if kw:
            neg_by_camp[(x["_shop_id"], str(x.get("campaignId") or ""))].add(kw)
    for x in ag_neg:
        kw = str(x.get("keywordText") or "").strip().lower()
        if kw:
            neg_by_ag[(x["_shop_id"], str(x.get("groupId") or ""))].add(kw)
            neg_by_camp[(x["_shop_id"], str(x.get("campaignId") or ""))].add(kw)

    # Existing enabled EXACT keywords per (shop_id, parent_asin)
    exact_kw_by_parent = defaultdict(set)
    exact_kw_by_shop = defaultdict(set)
    for x in sp_kws:
        sid = x["_shop_id"]
        mt = str(x.get("matchType") or "").lower()
        kw = str(x.get("keywordText") or "").strip().lower()
        cid = str(x.get("campaignId") or "")
        if kw and "exact" in mt:
            exact_kw_by_shop[sid].add(kw)
            pa = camp_to_parent.get((sid, cid))
            if pa:
                exact_kw_by_parent[(sid, pa)].add(kw)

    # 3. Parse Search-Term rows & aggregate by (sid, camp_id, adgroup_id, search_term)
    print("[2/3] Aggregating 14d Search Terms & evaluating Negation + Opportunity Harvest rules...", flush=True)
    hidx = {h: i for i, h in enumerate(headers)}
    def col(r, name):
        i = hidx.get(name)
        return r[i] if (i is not None and i < len(r)) else ""

    # Fallback map using portfolio/campaign product code (E0004, N001, D0005...)
    def resolve_parent(sid, cid, cname, portfolio):
        if (sid, cid) in bulk_multi_parent_camps:
            return None
        if (sid, cid) in camp_to_parent:
            return camp_to_parent[(sid, cid)]
        txt = f"{portfolio} {cname}".upper()
        for (s2, code), plist in code_to_parent.items():
            if s2 == sid and re.search(rf"(?<![A-Z0-9]){re.escape(code)}(?![A-Z0-9])", txt):
                return plist[0]
        return None

    # Pre-scan ALL 精确匹配 (Exact Match) targets directly from the 50k Search Term report so dedup is 100% complete!
    for r in st_rows:
        sf_shop = col(r, "店铺").strip().upper()
        sid = SFNAME_TO_SID.get(sf_shop)
        if not sid:
            continue
        mt = col(r, "匹配类型").strip().lower()
        if any(k in mt for k in ("精确", "精准", "exact")):
            cid = col(r, "广告活动ID").strip()
            cname = col(r, "广告活动").strip()
            pf = col(r, "广告组合名称").strip()
            tgt = col(r, "投放").strip().lower()
            term_e = col(r, "用户搜索词").strip().lower()
            pa_e = resolve_parent(sid, cid, cname, pf)
            if pa_e:
                if tgt:
                    exact_kw_by_parent[(sid, pa_e)].add(tgt)
                if term_e:
                    exact_kw_by_parent[(sid, pa_e)].add(term_e)

    # Load live titles from v31 audit so we protect every product's own title roots from Negative Phrase!
    title_by_key = {}
    if os.path.exists(v31_path):
        v31_t = json.load(open(v31_path, encoding="utf-8"))
        for a in v31_t.get("asins") or []:
            title_by_key[(a["shop_id"], a["parent_asin"])] = f"{a.get('live_title') or ''} {a.get('legacy_title') or ''}"

    protected_roots_by_parent = defaultdict(lambda: set(PROTECTED_GLOBAL_ROOTS))
    for k, tit in title_by_key.items():
        protected_roots_by_parent[k].update(tokenize_roots(tit))

    bleed_by_parent_camp = defaultdict(list)
    opp_by_parent = defaultdict(list)
    # Root (词根) aggregation per (sid, pa, cid, cname, role, root) for Negative Phrase recommendations
    root_stats = defaultdict(lambda: {
        "clicks": 0, "orders": 0, "same_orders": 0, "cost": 0.0, "sales": 0.0, "terms": {}
    })
    camp_tot_stats = defaultdict(lambda: {"clicks": 0, "orders": 0})
    matched_rows = 0
    unmatched_high_spend = 0

    for r in st_rows:
        sf_shop = col(r, "店铺").strip().upper()
        sid = SFNAME_TO_SID.get(sf_shop)
        if not sid or sid not in ALLOWED_SHOP_IDS:
            continue
        term = col(r, "用户搜索词").strip().lower()
        if not term:
            continue
        cid = col(r, "广告活动ID").strip()
        agid = col(r, "广告组ID").strip()
        cname = col(r, "广告活动").strip()
        pf = col(r, "广告组合名称").strip()
        mtype = col(r, "匹配类型").strip()
        ttype = col(r, "定位类型").strip()

        cost = fnum(col(r, "广告花费"))
        clicks = int(fnum(col(r, "广告点击量")))
        impr = int(fnum(col(r, "广告曝光量")))
        orders = int(fnum(col(r, "广告订单量")))
        same_orders = int(fnum(col(r, "本广告产品订单量")))
        sales = fnum(col(r, "广告销售额"))
        if clicks == 0 and cost == 0:
            continue

        pa = resolve_parent(sid, cid, cname, pf)
        if not pa or (sid, pa) not in snap_by_key:
            if cost >= 15 and orders == 0:
                unmatched_high_spend += 1
            continue
        matched_rows += 1
        snap = snap_by_key[(sid, pa)]
        gp = gp_by_key.get((sid, pa), 5.5)
        if gp <= 0:
            gp = 5.5
        role = classify_role(cname, ttype)
        cpc = round(cost / clicks, 2) if clicks > 0 else 0.0
        cvr = round(orders / clicks, 4) if clicks > 0 else 0.0
        cpa = round(cost / orders, 2) if orders > 0 else cost
        acos = round(cost / sales, 4) if sales > 0 else (9.99 if cost > 0 else 0.0)

        is_exact_row = any(k in mtype.lower() for k in ("精确", "精准", "exact"))

        # Track protected roots from ANY profitable converting search term on this parent (anti-misfire lock!)
        if not is_asin_term(term):
            camp_tot_stats[(sid, cid)]["clicks"] += clicks
            camp_tot_stats[(sid, cid)]["orders"] += orders
            if orders >= 2 and cpa <= gp * 1.0 and cvr >= 0.08:
                protected_roots_by_parent[(sid, pa)].update(tokenize_roots(term))
            # Accumulate 1-gram word-root metrics for non-exact discovery campaigns (Broad/Phrase/Auto)
            if not is_exact_row:
                uniq_roots = set(tokenize_roots(term))
                for rt in uniq_roots:
                    rs = root_stats[(sid, pa, cid, cname, role, rt)]
                    rs["clicks"] += clicks
                    rs["orders"] += orders
                    rs["same_orders"] += same_orders
                    rs["cost"] += cost
                    rs["sales"] += sales
                    prev_t = rs["terms"].get(term)
                    if prev_t is None or cost > prev_t[1]:
                        rs["terms"][term] = (clicks, round(cost, 2), orders)

        # ---- RULE B2-1: NEGATION CANDIDATE (0-order bleed) ----
        if orders == 0:
            # Skip already-negated terms
            if term in neg_by_camp.get((sid, cid), set()) or term in neg_by_ag.get((sid, agid), set()):
                continue
            # Skip exact-match own-keyword target (for exact match, lower bid rather than negating!)
            if is_exact_row:
                continue
            # Catch-all low-CPC auto has relaxed tolerance (Rule 4!)
            if role == "SP低价捡漏自动":
                hit_neg = (clicks >= 25) or (cost >= max(10.0, gp * 2.0) and clicks >= 12)
            else:
                hit_neg = (clicks >= 12) or (cost >= max(8.0, gp * 1.5) and clicks >= 8)
            if hit_neg:
                bleed_by_parent_camp[(sid, pa, cid, cname, role)].append({
                    "term": term, "is_asin": is_asin_term(term), "match_type": mtype,
                    "clicks": clicks, "cost": round(cost, 2), "cpc": cpc, "impr": impr
                })

        # ---- RULE B2-2: OPPORTUNITY KEYWORD HARVESTING (High-CVR unharvested winners) ----
        elif orders >= 2 and not is_asin_term(term) and len(term) >= 4:
            # Only harvest from discovery campaigns (Broad/Phrase/Auto), NOT already Exact!
            if is_exact_row:
                continue
            # Skip if already targeted as enabled EXACT keyword for this parent
            if term in exact_kw_by_parent.get((sid, pa), set()):
                continue
            # Must clear efficiency & conversion bars + genuine advertised-ASIN conversion (>=50% same-ASIN orders!)
            same_ratio = (same_orders / orders) if orders > 0 else 0.0
            if cpa <= gp * 0.85 and cvr >= 0.10 and same_orders >= 2 and same_ratio >= 0.50:
                opp_by_parent[(sid, pa)].append({
                    "term": term, "source_camp": cname, "source_cid": cid, "match_type": mtype,
                    "orders": orders, "same_orders": same_orders, "clicks": clicks,
                    "cost": round(cost, 2), "sales": round(sales, 2),
                    "cvr": cvr, "cpa": cpa, "cpc": cpc, "acos": acos,
                })

    print(f"  Core-matched SearchTerm rows={matched_rows} | BleedCampaignGroups={len(bleed_by_parent_camp)} | OppParents={len(opp_by_parent)} | UnmatchedNonCoreBleed={unmatched_high_spend}", flush=True)

    # 4. Build standardized v3.3 Action Cards (Negation + Opportunity Harvesting)
    print("[3/3] Generating standardized Batch-2 Action Cards...", flush=True)
    cards = []

    # Negation Cards: group per Parent ASIN -> Top 2 worst bleeding campaigns
    neg_by_parent = defaultdict(list)
    for (sid, pa, cid, cname, role), tlist in bleed_by_parent_camp.items():
        tlist.sort(key=lambda x: (-x["cost"], -x["clicks"]))
        tot_cost = round(sum(x["cost"] for x in tlist), 2)
        tot_clicks = sum(x["clicks"] for x in tlist)
        neg_by_parent[(sid, pa)].append((tot_cost, tot_clicks, cid, cname, role, tlist))

    for (sid, pa), clist in neg_by_parent.items():
        snap = snap_by_key[(sid, pa)]
        if snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        sh = LINGXI_SHOPS[sid]["label"]
        cur = LINGXI_SHOPS[sid]["currency"]
        sym, fx = cur_sym(cur), FX_TO_USD[cur]
        clist.sort(key=lambda x: (-x[0], -x[1]))
        # Emit up to 2 highest-bleed campaign negation cards per parent ASIN
        for tot_cost, tot_clicks, cid, cname, role, tlist in clist[:2]:
            if tot_cost < 6.0 and tot_clicks < 15:
                continue
            kw_terms = [x for x in tlist if not x["is_asin"]]
            asin_terms = [x for x in tlist if x["is_asin"]]
            top_items = tlist[:5]
            term_str = "；".join(
                f"「{x['term']}」({x['clicks']}点/{sym}{x['cost']:.1f}/0单)"
                for x in top_items
            )
            more = f" 等共{len(tlist)}个0单烧钱词" if len(tlist) > 5 else ""
            neg_kind = (
                "精准否定关键词(Negative Exact) + 否定商品(ASIN)"
                if (kw_terms and asin_terms) else
                ("活动/组级否定商品投放(ASIN)" if asin_terms else "活动/组级精准否定关键词(Negative Exact)")
            )
            prio = "🔴 P0" if (tot_cost * fx >= 25.0 or top_items[0]["clicks"] >= 25) else "🟡 P1"
            weekly_save_usd = round((tot_cost / 2.0) * fx, 2)
            cards.append({
                "shop_label": sh, "parent_asin": pa, "product_name": snap["short_name"],
                "owner": snap["owner"], "priority": prio, "prio_rank": 1 if prio == "🔴 P0" else 2,
                "card_type": "广告否词·高耗0单否词", "source_batch": "v3.3-B2(新)",
                "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
                "est_impact_usd": max(25.0, weekly_save_usd * 2.0),
                "trigger_evidence": f"近14天[{role}]存在{len(tlist)}个0单高耗词共浪费{sym}{tot_cost:.1f}({tot_clicks}点，未在已否名单)：{term_str}{more}",
                "target_object": f"SP活动「{cname[:32]}」(ID:{cid})",
                "single_action": f"在活动「{cname[:26]}」内对上述 {len(top_items)} 个高耗0单词执行{neg_kind}（单变量否词，不混改其他出价）",
                "verify_kpi": f"7日内该活动无效0单花费减少约{sym}{tot_cost/2:.0f}/周，整体ACOS下降",
                "raw_terms": top_items,
            })

    # Opportunity Keyword Harvesting Cards: 1 consolidated high-value card per Parent ASIN
    for (sid, pa), olist in opp_by_parent.items():
        snap = snap_by_key[(sid, pa)]
        if snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        # STRICT v3.2 Inventory Gate: NEVER recommend adding/scaling keywords if FBA sellable DoS < 15d (14d new launch)!
        min_dos = 14.0 if snap.get("mission_stage") == "新品冷启动" else 15.0
        if snap.get("dos", 0) < min_dos:
            continue
        # STRICT v3.4 Quality, Conversion & Margin Gate: NEVER push opportunity keywords on <4.2★, <5% CVR, or <10% net-margin listings!
        rat_v = snap.get("rating_curr")
        cvr_v = snap.get("order_cvr_7d")
        pr_v = snap.get("profit_rate_7d")
        if (rat_v is not None and 0 < rat_v < 4.2) or (cvr_v is not None and 0 < cvr_v < 0.05) or (pr_v is not None and pr_v < 0.10):
            continue
        sh = LINGXI_SHOPS[sid]["label"]
        cur = LINGXI_SHOPS[sid]["currency"]
        sym, fx = cur_sym(cur), FX_TO_USD[cur]
        gp = gp_by_key.get((sid, pa), 5.5)

        # Merge duplicate search terms across multiple discovery campaigns for the same parent
        merged = defaultdict(lambda: {"orders": 0, "same_orders": 0, "clicks": 0, "cost": 0.0, "sales": 0.0, "sources": set()})
        for x in olist:
            m = merged[x["term"]]
            m["orders"] += x["orders"]
            m["same_orders"] += x["same_orders"]
            m["clicks"] += x["clicks"]
            m["cost"] += x["cost"]
            m["sales"] += x["sales"]
            m["sources"].add(x["source_camp"][:20])

        winners = []
        for term, m in merged.items():
            cpa = round(m["cost"] / m["orders"], 2) if m["orders"] > 0 else 999
            cvr = round(m["orders"] / m["clicks"], 4) if m["clicks"] > 0 else 0
            cpc = round(m["cost"] / m["clicks"], 2) if m["clicks"] > 0 else 0
            if m["orders"] >= 2 and cpa <= gp * 0.85 and cvr >= 0.10:
                winners.append({
                    "term": term, "orders": m["orders"], "same_orders": m["same_orders"],
                    "clicks": m["clicks"], "cost": round(m["cost"], 2), "sales": round(m["sales"], 2),
                    "cpa": cpa, "cvr": cvr, "cpc": cpc, "suggest_bid": round(cpc * 1.05, 2),
                    "sources": sorted(m["sources"])[:2],
                })
        if not winners:
            continue
        winners.sort(key=lambda x: (-x["orders"], x["cpa"]))
        top_w = winners[:5]
        tot_ord = sum(x["orders"] for x in top_w)
        tot_sales = sum(x["sales"] for x in top_w)
        w_str = "；".join(
            f"「{x['term']}」({x['orders']}单/CVR {x['cvr']*100:.0f}%/CPA {sym}{x['cpa']:.2f}, 建议Bid {sym}{x['suggest_bid']:.2f})"
            for x in top_w
        )
        more = f" 等共{len(winners)}个未精准词" if len(winners) > 5 else ""
        # P1 if super-strong opportunity (>=5 orders on top term & DoS>=21d), else P2
        prio = "🟡 P1" if (top_w[0]["orders"] >= 5 and snap.get("dos", 0) >= 21.0 and snap.get("profit_rate_7d", 0) >= 0.10) else "🟢 P2"
        cards.append({
            "shop_label": sh, "parent_asin": pa, "product_name": snap["short_name"],
            "owner": snap["owner"], "priority": prio, "prio_rank": 2 if prio == "🟡 P1" else 3,
            "card_type": "机会词加投·高转化词收割", "source_batch": "v3.3-B2(新)",
            "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
            "est_impact_usd": max(30.0, (tot_sales / 2.0) * 0.25 * fx),
            "trigger_evidence": f"近14天从广泛/自动词挖出{len(winners)}个未建精准的高转化词（均≥2单且CPA≤0.85×毛利{sym}{gp:.1f}、CVR≥10%，可售{snap['dos']:.0f}天充足）：{w_str}{more}",
            "target_object": f"父ASIN {pa}｜新建/加入SP精准活动（来源:{','.join(top_w[0]['sources'])}）",
            "single_action": f"将上述 Top {len(top_w)} 个出单机会词加入【SP精准】活动单独卡位，初始 Bid 按各词实测 CPC×1.05 起投（保持单变量观察14天）",
            "verify_kpi": f"14日内精准活动承接该批词出单≥{max(4, tot_ord)}单且CPA≤{sym}{gp*0.85:.2f}",
            "raw_terms": top_w,
        })

    # ---- RULE B2-3: PHRASE-NEGATION WORD-ROOT CARDS (词根转化率统计 → 词组否定 Negative Phrase) ----
    # Evaluate all roots across non-exact campaigns with strict anti-misfire core-root lock!
    phrase_by_parent_camp = defaultdict(list)
    for (sid, pa, cid, cname, role, rt), rs in root_stats.items():
        snap = snap_by_key.get((sid, pa))
        if not snap or snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        if rt in protected_roots_by_parent[(sid, pa)]:
            continue
        if rt in neg_by_camp.get((sid, cid), set()):
            continue
        # Must span >= 2 distinct search terms (single term belongs in Negative Exact, not Negative Phrase!)
        if len(rs["terms"]) < 2:
            continue
        gp = gp_by_key.get((sid, pa), 5.5)
        if gp <= 0:
            gp = 5.5
        cl, od, co = rs["clicks"], rs["orders"], round(rs["cost"], 2)
        rt_cvr = (od / cl) if cl > 0 else 0.0
        rt_cpa = (co / od) if od > 0 else co
        ctot = camp_tot_stats.get((sid, cid), {"clicks": 0, "orders": 0})
        camp_cvr = (ctot["orders"] / ctot["clicks"]) if ctot["clicks"] >= 20 else 0.10

        is_catchall = (role == "SP低价捡漏自动")
        zero_hit = (od == 0 and cl >= (25 if is_catchall else 15) and co >= max(6.0, gp * 1.2))
        low_cvr_hit = (
            od >= 1 and cl >= (35 if is_catchall else 25)
            and rt_cvr < 0.035 and rt_cvr < camp_cvr * 0.45
            and rt_cpa > gp * 1.5
        )
        if zero_hit or low_cvr_hit:
            sample_t = sorted(rs["terms"].items(), key=lambda kv: (-kv[1][1], -kv[1][0]))[:3]
            phrase_by_parent_camp[(sid, pa, cid, cname, role)].append({
                "root": rt, "term_count": len(rs["terms"]), "clicks": cl, "orders": od,
                "cost": co, "cvr": round(rt_cvr, 4), "cpa": round(rt_cpa, 2),
                "camp_cvr": round(camp_cvr, 4),
                "reason": "0单失血词根" if od == 0 else f"低转化词根(CVR {rt_cvr*100:.1f}% vs 活动均值{camp_cvr*100:.1f}%)",
                "samples": [f"「{t}」({v[0]}点/{v[2]}单)" for t, v in sample_t],
            })

    phrase_by_parent = defaultdict(list)
    for (sid, pa, cid, cname, role), rlist in phrase_by_parent_camp.items():
        rlist.sort(key=lambda x: (-x["cost"], -x["clicks"]))
        tot_cost = round(sum(x["cost"] for x in rlist), 2)
        phrase_by_parent[(sid, pa)].append((tot_cost, cid, cname, role, rlist))

    for (sid, pa), clist in phrase_by_parent.items():
        snap = snap_by_key[(sid, pa)]
        sh = LINGXI_SHOPS[sid]["label"]
        cur = LINGXI_SHOPS[sid]["currency"]
        sym, fx = cur_sym(cur), FX_TO_USD[cur]
        clist.sort(key=lambda x: -x[0])
        # Emit Top 1-2 highest-impact phrase-root negation cards per parent ASIN
        for tot_cost, cid, cname, role, rlist in clist[:2]:
            top_r = rlist[:4]
            r_str = "；".join(
                f"词根「{x['root']}」(跨{x['term_count']}词/{x['clicks']}点/{x['orders']}单/CVR {x['cvr']*100:.1f}%/{sym}{x['cost']:.1f}, 例:{'·'.join(x['samples'][:2])})"
                for x in top_r
            )
            prio = "🔴 P0" if (tot_cost * fx >= 25.0 or top_r[0]["clicks"] >= 30) else "🟡 P1"
            cards.append({
                "shop_label": sh, "parent_asin": pa, "product_name": snap["short_name"],
                "owner": snap["owner"], "priority": prio, "prio_rank": 1 if prio == "🔴 P0" else 2,
                "card_type": "广告否词·词根词组否定", "source_batch": "v3.3-B2(词根)",
                "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
                "est_impact_usd": max(30.0, tot_cost * fx),
                "trigger_evidence": f"近14天[{role}]搜索词根统计发现{len(rlist)}个低转化/0单词根（已剔除本品标题词与高转化出单词根防误杀）：{r_str}",
                "target_object": f"SP活动「{cname[:32]}」(ID:{cid}) · 词组否定词根",
                "single_action": f"在活动「{cname[:26]}」内对上述 {len(top_r)} 个失血词根（{', '.join(x['root'] for x in top_r)}）添加【词组否定 (Negative Phrase)】，批量拦截同类不相关长尾词",
                "verify_kpi": f"7日内上述词根衍生搜索词花费归0（预计周省约{sym}{tot_cost/2:.0f}），活动整体CVR提升",
                "raw_roots": top_r,
            })

    cards.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    neg_exact_cnt = sum(1 for c in cards if c["card_type"] == "广告否词·高耗0单否词")
    neg_phrase_cnt = sum(1 for c in cards if c["card_type"] == "广告否词·词根词组否定")
    opp_cnt = sum(1 for c in cards if c["card_type"].startswith("机会词加投"))

    out = {
        "meta": {
            "version": "v3.3-Batch2 (+PhraseRootCVR)",
            "search_term_window": f"{ST_START} ~ {ST_END} (14d mature)",
            "total_search_term_rows": len(st_rows),
            "core_matched_rows": matched_rows,
            "negation_exact_cards": neg_exact_cnt,
            "negation_phrase_root_cards": neg_phrase_cnt,
            "opportunity_cards": opp_cnt,
            "total_batch2_cards": len(cards),
            "elapsed_sec": round(time.time() - t0, 1),
        },
        "cards": cards,
    }
    json.dump(out, open(OUTPUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(out, open(OUTPUT_JSON_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n=== BATCH-2 DONE in {out['meta']['elapsed_sec']}s: {len(cards)} cards (精准否词={neg_exact_cnt}, 词根词组否定={neg_phrase_cnt}, 机会词={opp_cnt}) ===", flush=True)
    for c in [x for x in cards if x["card_type"] == "广告否词·词根词组否定"][:10]:
        print(f"  [词组否定|{c['priority']}|{c['owner']}] {c['shop_label']}｜{c['product_name']} -> {c['trigger_evidence'][:180]}", flush=True)


if __name__ == "__main__":
    main()
