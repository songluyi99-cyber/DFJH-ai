# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.5 Batch-2 Action-Card Engine (Targeted Live Ad-State + 30d Protection + Product Profile Filtering):
  1) 广告否词·高耗0单否词 (Search-Term Bleed Negation):
     - Targeted per-campaign FULL pagination of `get_sp_negative_keyword_list` (no 7,500 cap!)
       AND `get_sp_campaign_ne_keyword_page` (`page_size=100` schema-compliant -> fixes `cp_neg=0` bug!)
     - Checks BOTH Negative Exact AND word-boundary Negative Phrase containment!
     - Cross-checks 30-day Search Term Report: protects terms with >=2 profitable orders in 30d from premature negation!
     - Respects `🧬 灵犀单品规格与核心词档案` `protected_no_neg_kws` / `pinned_core_kws`.
  2) 广告否词·词根词组否定 (Word-Root CVR Negative Phrase with anti-misfire core-root lock).
  3) 机会词加投·高转化词收割 (High-CVR Winning Search-Term Harvesting):
     - Targeted per-campaign FULL pagination of `get_sp_keyword_list` with `options.fields`
       (fixes US `RESULT_BUDGET_EXCEEDED` bug that left US `sp_kws=0`!)
     - Filters out non-existent colors/attributes via `lingxi_product_profiles_latest.json` (`excluded_attrs`).
     - Enforces v3.4 gates (DoS >= 15d/14d, rating >= 4.2★, CVR >= 5%, net margin >= 10%).

Strictly Read-Only, strictly isolated to Lingxi 8 whitelisted shops.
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
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

# ============================================================
# CONFIG & ISOLATION (Dynamic daily windows!)
# ============================================================
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
MCP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json")
CONTRACTS_PATH = os.path.join(LINGXI_DATA_DIR, "sellfox_contracts_v33.json")
ANCHOR_DATE = os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
ANCHOR_DT = date.fromisoformat(ANCHOR_DATE)

ST_START = (ANCHOR_DT - timedelta(days=15)).isoformat()
ST_END = (ANCHOR_DT - timedelta(days=2)).isoformat()
ST_TAG = f"{ST_START.replace('-', '')}_{ST_END.replace('-', '')[4:]}"
SEARCH_TERM_XLSX = os.path.join(LINGXI_DATA_DIR, f"lingxi_sp_search_terms_{ST_TAG}_part1.xlsx")

ST30_START = (ANCHOR_DT - timedelta(days=31)).isoformat()
ST30_TAG = f"{ST30_START.replace('-', '')}_{ST_END.replace('-', '')[4:]}"
SEARCH_TERM_30D_XLSX = os.path.join(LINGXI_DATA_DIR, f"lingxi_sp_search_terms_30d_{ST30_TAG}_part1.xlsx")

BATCH1_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
if not os.path.exists(BATCH1_JSON):
    BATCH1_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch1_cards_20261215.json")
ONLINE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_online_products_latest.json")
PROFILE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_product_profiles_latest.json")
BASELINE_CSV = os.path.join(LINGXI_DATA_DIR, "全四店56款运营分析_v2.0_20261201-1208", "01_灵犀四店经营总览与三道闸门.csv")
OUTPUT_JSON = os.path.join(LINGXI_DATA_DIR, f"lingxi_v33_batch2_search_cards_{ANCHOR_DT.strftime('%Y%m%d')}.json")
OUTPUT_JSON_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_batch2_search_cards_latest.json")
LIVE_EXACT_INDEX_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v35_live_exact_index_latest.json")
SP_META_CACHE = os.path.join(LINGXI_DATA_DIR, f"lingxi_v35_b2_sp_meta_cache_{ANCHOR_DT.strftime('%Y%m%d')}.json")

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
_CONTRACT_LOCK = threading.Lock()
_LAST_TS = defaultdict(float)


def norm_kw(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def tokenize_roots(text):
    """Extract lowercase alphabetic word roots (length >= 3, excluding pure numbers/ASINs)."""
    toks = re.findall(r"[a-zäöüßéèêàçñáíóú]{3,}", (text or "").lower())
    return [t for t in toks if not re.match(r"^b0[a-z0-9]{8}$", t)]


def matches_any_phrase(text, phrases):
    """Word-boundary phrase containment check (handles single words and multi-word phrases like 'rose gold')."""
    if not text or not phrases:
        return False
    tn = norm_kw(text)
    for ph in phrases:
        pn = norm_kw(ph)
        if not pn:
            continue
        if re.search(rf"(?<!\w){re.escape(pn)}(?!\w)", tn):
            return True
    return False


def fnum(v, d=0.0):
    if v is None or v == "" or v == "--":
        return d
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def cur_sym(c):
    return {"USD": "$", "EUR": "€", "GBP": "£"}.get(c, "$")


def sf_exec(tool_id, params, options=None, retries=3):
    if "shop_id" in params and params["shop_id"] is not None:
        assert str(params["shop_id"]) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {params['shop_id']}"
    if "shop_ids" in params and params["shop_ids"] is not None:
        for sid in params["shop_ids"]:
            assert str(sid) in ALLOWED_SHOP_IDS, f"ISOLATION VIOLATION: {sid}"

    def _refresh_contract(tid):
        with _CONTRACT_LOCK:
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

    res = {"status": "error", "message": "uninitialized"}
    for attempt in range(retries):
        if tool_id not in CONTRACTS or not CONTRACTS[tool_id].get("contract_version"):
            _refresh_contract(tool_id)
        cv = CONTRACTS[tool_id]["contract_version"]
        with _TOOL_LOCKS[tool_id]:
            dt = time.time() - _LAST_TS[tool_id]
            if dt < 0.29:
                time.sleep(0.29 - dt)
            _LAST_TS[tool_id] = time.time()
        call_args = {"tool_id": tool_id, "contract_version": cv, "params": params}
        if options is not None:
            call_args["options"] = options
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "sf_execute", "arguments": call_args
        }}
        try:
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
            if res.get("error_code") == "CONTRACT_VERSION_MISMATCH" and attempt < retries - 1:
                _refresh_contract(tool_id)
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
    return res


def ensure_search_term_xlsx(shop_ids, start_date, end_date, out_path, label="14d"):
    """Auto-export & download SP Customer Search Term Report via Sellfox if not already validly cached."""
    if os.path.exists(out_path) and os.path.getsize(out_path) > 10000:
        try:
            with zipfile.ZipFile(out_path) as z:
                if "xl/worksheets/sheet1.xml" in z.namelist():
                    print(f"  Using cached {label} Search Term XLSX: {os.path.basename(out_path)}", flush=True)
                    return out_path
        except Exception:
            try:
                os.remove(out_path)
            except Exception:
                pass
    print(f"  Exporting fresh {label} SP Search Term Report ({start_date} ~ {end_date}) for Lingxi 8 shops...", flush=True)
    r_cr = sf_exec("create_ad_download_task", {
        "shop_ids": shop_ids, "ad_type_code": "sp", "report_type_code": "adSearchTermReport",
        "time_unit": "summary", "report_start_date": start_date, "report_end_date": end_date,
        "state_list": ["enabled"]
    })
    tid = str((r_cr.get("data") or {}).get("id") or "")
    assert tid, f"create_ad_download_task ({label}) failed: {r_cr}"
    urls = []
    for _ in range(30):
        time.sleep(3)
        r_st = sf_exec("get_ad_download_task_page_list", {
            "task_ids": [tid], "shop_ids": shop_ids, "page_no": 1, "page_size": 20
        })
        rows = (r_st.get("data") or {}).get("rows") or []
        if rows and rows[0].get("reportState") == "已生成" and (rows[0].get("downloadUrl") or []):
            urls = rows[0]["downloadUrl"]
            break
    assert urls, f"Search Term report task {tid} ({label}) did not finish in time"
    parts = urllib.parse.urlsplit(urls[0])
    safe_u = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/"), parts.query, parts.fragment))
    tmp_p = out_path + ".tmp"
    urllib.request.urlretrieve(safe_u, tmp_p)
    os.replace(tmp_p, out_path)
    print(f"  Downloaded fresh {label} Search Term XLSX ({os.path.getsize(out_path):,} bytes)", flush=True)
    return out_path


def pull_enabled_campaigns(shop_ids):
    """Fast pull of all enabled SP campaigns (~552 across 8 shops; page_size=50 per Sellfox schema)."""
    out = {}
    for sid in shop_ids:
        nt = None
        for _ in range(30):
            pr = {"shop_id": sid, "state": "enabled", "page_size": 50}
            if nt:
                pr["next_token"] = nt
            res = sf_exec("get_sp_campaign_list", pr)
            if res.get("status") != "complete":
                print(f"    WARN get_sp_campaign_list sid={sid}: {res.get('error_code') or res.get('message')}", flush=True)
                break
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for x in rows:
                cid = str(x.get("campaignId") or "")
                if cid:
                    out[f"{sid}|{cid}"] = {
                        "name": str(x.get("name") or ""),
                        "targetingType": str(x.get("targetingType") or ""),
                    }
            nt = data.get("next_token") or data.get("nextToken")
            if not nt or len(rows) < 50:
                break
    return out


def pull_shop_keywords_compact(sid):
    """
    Pull 100% of enabled SP keywords for ONE shop in compact mode (only 3 fields: campaignId, keywordText, matchType).
    Avoids both RESULT_BUDGET_EXCEEDED and Sellfox's slow 39s/campaign full-table scan!
    """
    out = []
    nt = None
    ps = 500
    opts = {"fields": ["campaignId", "keywordText", "matchType"]}
    for p in range(1, 80):
        pr = {"shop_id": sid, "state": "enabled", "page_size": ps}
        if nt:
            pr["next_token"] = nt
        res = sf_exec("get_sp_keyword_list", pr, options=opts)
        if res.get("status") != "complete":
            if ps > 200:
                ps = 200
                pr["page_size"] = ps
                res = sf_exec("get_sp_keyword_list", pr, options=opts)
            if res.get("status") != "complete":
                print(f"    WARN get_sp_keyword_list sid={sid} p={p}: {res.get('error_code') or res.get('message')}", flush=True)
                break
        data = res.get("data") or {}
        rows = data.get("rows") or []
        for x in rows:
            mt = str(x.get("matchType") or "").lower()
            # Keep only exact keywords to keep cache tiny & fast!
            if "exact" in mt:
                out.append({
                    "_shop_id": sid,
                    "campaignId": str(x.get("campaignId") or ""),
                    "keywordText": str(x.get("keywordText") or ""),
                    "matchType": mt,
                })
        nt = data.get("next_token") or data.get("nextToken")
        if p % 3 == 0 or not nt:
            print(f"    [kw] sid={sid} ({LINGXI_SHOPS[sid]['label']}) p={p} page_rows={len(rows)} exact_acc={len(out)} more={bool(nt)}", flush=True)
        if not nt or not rows:
            break
    return out


def pull_sp_ads_all(shop_ids):
    out = []
    for sid in shop_ids:
        nt = None
        for _ in range(20):
            pr = {"shop_id": sid, "state": "enabled", "page_size": 500}
            if nt:
                pr["next_token"] = nt
            res = sf_exec("get_sp_ad_product_list", pr)
            data = res.get("data") or {}
            rows = data.get("rows") or []
            for x in rows:
                x["_shop_id"] = sid
                out.append(x)
            nt = data.get("next_token") or data.get("nextToken")
            if not nt or len(rows) < 500:
                break
    return out


def pull_campaign_keywords(sid, cid):
    """v3.7: Pull 100% of enabled + paused + archived keywords for ONE campaign (omitting state returns all states in 1 pass!)
    so we simultaneously: (a) dedup live Exact, (b) exclude previously paused/killed Exact from Opportunity recs, and
    (c) ignore 14d historical bleed clicks from targeting keywords that were ALREADY paused!"""
    out = []
    nt = None
    opts = {"fields": ["campaignId", "groupId", "keywordText", "matchType", "state"]}
    for _ in range(50):
        pr = {"shop_id": sid, "campaign_id": cid, "page_size": 200}
        if nt:
            pr["next_token"] = nt
        res = sf_exec("get_sp_keyword_list", pr, options=opts)
        if res.get("status") != "complete":
            pr["page_size"] = 100
            res = sf_exec("get_sp_keyword_list", pr, options=opts)
            if res.get("status") != "complete":
                print(f"    WARN get_sp_keyword_list sid={sid} cid={cid}: {res.get('error_code') or res.get('message')}", flush=True)
                break
        data = res.get("data") or {}
        rows = data.get("rows") or []
        for x in rows:
            out.append({
                "_shop_id": sid,
                "campaignId": str(x.get("campaignId") or cid),
                "groupId": str(x.get("groupId") or ""),
                "keywordText": str(x.get("keywordText") or ""),
                "matchType": str(x.get("matchType") or ""),
                "state": str(x.get("state") or "enabled").lower(),
            })
        nt = data.get("next_token") or data.get("nextToken")
        if not nt or not rows:
            break
    return out


def pull_campaign_ag_negatives(sid, cid):
    """Pull 100% of enabled AdGroup-level negatives for ONE campaign (NO 7,500 shop-level truncation!)."""
    out = []
    nt = None
    opts = {"fields": ["campaignId", "groupId", "keywordText", "matchType", "state"]}
    for _ in range(80):
        pr = {"shop_id": sid, "campaign_id": cid, "state": "enabled", "page_size": 200}
        if nt:
            pr["next_token"] = nt
        res = sf_exec("get_sp_negative_keyword_list", pr, options=opts)
        if res.get("status") != "complete":
            pr["page_size"] = 100
            res = sf_exec("get_sp_negative_keyword_list", pr, options=opts)
            if res.get("status") != "complete":
                print(f"    WARN get_sp_negative_keyword_list sid={sid} cid={cid}: {res.get('error_code') or res.get('message')}", flush=True)
                break
        data = res.get("data") or {}
        rows = data.get("rows") or []
        for x in rows:
            out.append({
                "_shop_id": sid,
                "campaignId": str(x.get("campaignId") or cid),
                "groupId": str(x.get("groupId") or ""),
                "keywordText": str(x.get("keywordText") or ""),
                "matchType": str(x.get("matchType") or ""),
            })
        nt = data.get("next_token") or data.get("nextToken")
        if not nt or not rows:
            break
    return out


def pull_campaign_cp_negatives(sid, cid):
    """Pull 100% of enabled Campaign-level negatives for ONE campaign (page_size=100 respects Sellfox schema max=100!)."""
    out = []
    for p in range(1, 100):
        res = sf_exec("get_sp_campaign_ne_keyword_page", {
            "shop_id": sid, "campaign_id": cid, "state": "enabled", "page_no": p, "page_size": 100
        })
        if res.get("status") != "complete":
            print(f"    WARN get_sp_campaign_ne_keyword_page sid={sid} cid={cid} p={p}: {res.get('error_code') or res.get('message')}", flush=True)
            break
        data = res.get("data") or {}
        rows = data.get("rows") or []
        for x in rows:
            out.append({
                "_shop_id": sid,
                "campaignId": str(x.get("campaignId") or cid),
                "keywordText": str(x.get("keywordText") or ""),
                "matchType": str(x.get("matchType") or ""),
            })
        tot_pages = int(data.get("total_pages") or 1)
        if len(rows) < 100 or p >= tot_pages:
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

        headers = None
        rows = []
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
    return headers, rows


def classify_role(camp_name, targeting_type=""):
    n = (camp_name or "").lower()
    tt = (targeting_type or "").lower()
    if "自动" in n or tt == "自动":
        if any(k in n for k in ["低价", "捡漏", "0.1", "0.15", "0.2", "0.25", "low"]):
            return "SP低价捡漏自动"
        return "SP高价自动"
    if any(k in n for k in ["广泛", "broad", "词组", "phrase", "拓词"]):
        return "SP广泛"
    if any(k in n for k in ["定投", "asin", "商品", "类目", "竞品", "关联"]):
        return "SP商品定位"
    if any(k in n for k in ["精准", "exact", "核心词", "四黄", "单关键词"]):
        return "SP精准"
    return "SP手动其他"


def is_asin_term(s):
    return bool(re.match(r"^b0[a-z0-9]{8}$", (s or "").strip().lower()))


def main():
    t0 = time.time()
    print("=== LINGXI v3.5 BATCH-2 SEARCH-TERM ENGINE (TARGETED LIVE DEDUP + 30D PROTECTION + PROFILE FILTER) ===", flush=True)

    # 1. Load Batch-1 ASIN gate snapshots, Product Profiles & baseline pre-ad GP
    b1 = json.load(open(BATCH1_JSON, encoding="utf-8"))
    snap_by_key = {}
    for x in b1.get("asin_gate_snapshots") or []:
        sid = LABEL_TO_SID.get(x["shop_label"])
        if sid:
            snap_by_key[(sid, x["parent_asin"])] = x

    profiles_by_key = {}
    if os.path.exists(PROFILE_JSON):
        pf_data = json.load(open(PROFILE_JSON, encoding="utf-8"))
        for _k, p in (pf_data.get("profiles") or {}).items():
            sid = LABEL_TO_SID.get(p.get("shop_label"))
            if sid and p.get("parent_asin"):
                profiles_by_key[(sid, p["parent_asin"])] = p
    print(f"  Loaded {len(snap_by_key)} snapshots | {len(profiles_by_key)} product profiles", flush=True)

    gp_by_key = {}
    code_to_parent = defaultdict(list)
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
                m = re.search(r"\(([A-Z]{1,3}\d{3,4})\)", d.get("主子ASIN & 产品简称", ""))
                if m:
                    code_to_parent[(sid, m.group(1).upper())].append(pa)

    # v3.6.1: Populate live pre_ad_gp & product codes for ALL dynamically auto-enrolled parents from Batch-1 snapshots!
    for (sid, pa), s in snap_by_key.items():
        live_gp = fnum(s.get("pre_ad_gp"), 0.0)
        if (sid, pa) not in gp_by_key or gp_by_key[(sid, pa)] <= 0:
            if live_gp > 0:
                gp_by_key[(sid, pa)] = live_gp
        for txt_c in (s.get("short_name") or "", s.get("live_title") or ""):
            m = re.search(r"\(([A-Z]{1,3}\d{3,4})\)", txt_c)
            if m and pa not in code_to_parent[(sid, m.group(1).upper())]:
                code_to_parent[(sid, m.group(1).upper())].append(pa)

    # Build child->parent map from live online catalog snapshot FIRST + v31 fallback
    child_to_parent = {}
    if os.path.exists(ONLINE_JSON):
        on_data = json.load(open(ONLINE_JSON, encoding="utf-8"))
        for r in on_data.get("rows") or []:
            sid = str(r.get("shop_id") or "")
            pa = str(r.get("parentAsin") or "").strip()
            ca = str(r.get("asin") or "").strip()
            if sid and ca and pa:
                child_to_parent[(sid, ca)] = pa
    v31_path = os.path.join(LINGXI_DATA_DIR, "lingxi_v31_audit_20261206_1212.json")
    title_by_key = {}
    for (sid, pa), s in snap_by_key.items():
        title_by_key[(sid, pa)] = f"{s.get('live_title') or ''} {s.get('short_name') or ''}"
    if os.path.exists(v31_path):
        v31 = json.load(open(v31_path, encoding="utf-8"))
        for a in v31.get("asins") or []:
            sid, pa = a["shop_id"], a["parent_asin"]
            title_by_key[(sid, pa)] = f"{title_by_key.get((sid, pa), '')} {a.get('live_title') or ''} {a.get('legacy_title') or ''}"
            for h_ca in [a.get("dynamic_hero_1"), a.get("legacy_hero_child")] + [h["child_asin"] for h in (a.get("top3_heroes") or [])]:
                if h_ca and (sid, h_ca) not in child_to_parent:
                    child_to_parent[(sid, h_ca)] = pa

    # 2. Export/Load 14d AND 30d Search Term Reports + SP Ad Products
    shop_ids = list(LINGXI_SHOPS.keys())
    print(f"[1/4] Ensuring 14d ({ST_START}~{ST_END}) & 30d ({ST30_START}~{ST_END}) SP Search Term reports...", flush=True)
    xlsx_14d = ensure_search_term_xlsx(shop_ids, ST_START, ST_END, SEARCH_TERM_XLSX, label="14d")
    xlsx_30d = ensure_search_term_xlsx(shop_ids, ST30_START, ST_END, SEARCH_TERM_30D_XLSX, label="30d")
    headers, st_rows = read_search_term_xlsx(xlsx_14d)
    headers_30, st30_rows = read_search_term_xlsx(xlsx_30d)
    print(f"  Parsed 14d rows={len(st_rows):,} | 30d rows={len(st30_rows):,}", flush=True)

    meta_cache = json.load(open(SP_META_CACHE, encoding="utf-8")) if os.path.exists(SP_META_CACHE) else {}
    cache_dirty = False
    if meta_cache.get("sp_ads"):
        sp_ads = meta_cache["sp_ads"]
        print(f"  Loaded sp_ads ({len(sp_ads)}) from v3.5 today-cache.", flush=True)
    else:
        sp_ads = pull_sp_ads_all(shop_ids)
        meta_cache["sp_ads"] = sp_ads
        cache_dirty = True
        print(f"  Pulled live sp_ads={len(sp_ads)}", flush=True)

    if meta_cache.get("enabled_camps"):
        enabled_camps = meta_cache["enabled_camps"]
        print(f"  Loaded enabled_camps ({len(enabled_camps)}) from v3.5 today-cache.", flush=True)
    else:
        enabled_camps = pull_enabled_campaigns(shop_ids)
        meta_cache["enabled_camps"] = enabled_camps
        cache_dirty = True
        print(f"  Pulled live enabled_camps={len(enabled_camps)}", flush=True)

    meta_cache.setdefault("kws_by_camp", {})
    meta_cache.setdefault("ag_neg_by_camp", {})
    meta_cache.setdefault("cp_neg_by_camp", {})
    if cache_dirty:
        json.dump(meta_cache, open(SP_META_CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    # Build campaign->parent map ONLY from enabled campaigns (distinguishing focused <=2-parent vs multi-product Bulk!)
    INACTIVE_SS = {"CAMPAIGN_PAUSED", "AD_POLICING_SUSPENDED", "ARCHIVED", "AD_GROUP_PAUSED", "CAMPAIGN_ARCHIVED", "AD_PAUSED"}
    camp_to_asins = defaultdict(set)
    for a in sp_ads:
        sid = a["_shop_id"]
        cid = str(a.get("campaignId") or "")
        if f"{sid}|{cid}" not in enabled_camps:
            continue
        if str(a.get("servingStatus") or "") in INACTIVE_SS:
            continue
        ca = str(a.get("asin") or "").strip()
        if cid and ca:
            camp_to_asins[(sid, cid)].add(ca)

    camp_to_parent = {}
    parent_to_camps = defaultdict(set)
    bulk_multi_parent_camps = set()
    for (sid, cid), cas in camp_to_asins.items():
        parents = set()
        for ca in cas:
            if (sid, ca) in snap_by_key:
                parents.add(ca)
            elif (sid, ca) in child_to_parent and (sid, child_to_parent[(sid, ca)]) in snap_by_key:
                parents.add(child_to_parent[(sid, ca)])
        if len(parents) == 1:
            pa_one = next(iter(parents))
            camp_to_parent[(sid, cid)] = pa_one
            parent_to_camps[(sid, pa_one)].add(cid)
        elif len(parents) == 2:
            pa_dom = max(parents, key=lambda p: abs(snap_by_key[(sid, p)].get("profit_7d", 0)))
            camp_to_parent[(sid, cid)] = pa_dom
            for p_x in parents:
                parent_to_camps[(sid, p_x)].add(cid)
        elif len(parents) >= 3:
            bulk_multi_parent_camps.add((sid, cid))

    hidx = {h: i for i, h in enumerate(headers)}
    hidx30 = {h: i for i, h in enumerate(headers_30)}

    def col(r, name):
        i = hidx.get(name)
        return r[i] if (i is not None and i < len(r)) else ""

    def col30(r, name):
        i = hidx30.get(name)
        return r[i] if (i is not None and i < len(r)) else ""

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

    # 3. Build 30-day Converting-Term Protection Map (prevents negating terms that convert over 30 days!)
    print("[2/4] Building 30d converting-term protection lock & identifying candidate campaigns...", flush=True)
    term_30d_agg = defaultdict(lambda: {"orders": 0, "cost": 0.0, "clicks": 0})
    for r in st30_rows:
        sid = SFNAME_TO_SID.get(col30(r, "店铺").strip().upper())
        if not sid or sid not in ALLOWED_SHOP_IDS:
            continue
        term = norm_kw(col30(r, "用户搜索词"))
        if not term:
            continue
        orders30 = int(fnum(col30(r, "广告订单量")))
        cost30 = fnum(col30(r, "广告花费"))
        clicks30 = int(fnum(col30(r, "广告点击量")))
        if orders30 == 0 and cost30 == 0:
            continue
        cid = col30(r, "广告活动ID").strip()
        pa = resolve_parent(sid, cid, col30(r, "广告活动").strip(), col30(r, "广告组合名称").strip())
        if not pa or (sid, pa) not in snap_by_key:
            continue
        ag = term_30d_agg[(sid, pa, term)]
        ag["orders"] += orders30
        ag["cost"] += cost30
        ag["clicks"] += clicks30

    protected_30d_terms = defaultdict(set)
    for (sid, pa, term), ag in term_30d_agg.items():
        if ag["orders"] >= 2:
            gp = gp_by_key.get((sid, pa), 5.5)
            if gp <= 0:
                gp = 5.5
            cpa30 = ag["cost"] / ag["orders"]
            if cpa30 <= gp * 1.15 or (ag["orders"] >= 3 and cpa30 <= gp * 1.35):
                protected_30d_terms[(sid, pa)].add(term)

    # Build protected word roots EARLY so candidate bleed-campaign detection skips global/title/30d/profile roots!
    protected_roots_by_parent = defaultdict(lambda: set(PROTECTED_GLOBAL_ROOTS))
    for k, tit in title_by_key.items():
        protected_roots_by_parent[k].update(tokenize_roots(tit))
    for k, tset in protected_30d_terms.items():
        for tm in tset:
            protected_roots_by_parent[k].update(tokenize_roots(tm))
    for k, prof in profiles_by_key.items():
        for tm in (prof.get("pinned_core_kws") or []) + (prof.get("protected_no_neg_kws") or []):
            protected_roots_by_parent[k].update(tokenize_roots(tm))

    # First lightweight scan of 14d rows to find ONLY genuinely qualifying candidate shops & bleeding campaigns
    cand_bleed_camps = set()   # (sid, cid)
    cand_opp_shops = set()     # sid
    cand_opp_parents = set()   # (sid, pa)
    exact_kw_by_parent = defaultdict(set)
    root_pre = defaultdict(lambda: {"clicks": 0, "orders": 0, "cost": 0.0, "terms": set()})
    camp_pre_meta = {}

    for r in st_rows:
        sid = SFNAME_TO_SID.get(col(r, "店铺").strip().upper())
        if not sid or sid not in ALLOWED_SHOP_IDS:
            continue
        term = norm_kw(col(r, "用户搜索词"))
        if not term:
            continue
        cid = col(r, "广告活动ID").strip()
        cname = col(r, "广告活动").strip()
        pf = col(r, "广告组合名称").strip()
        mtype = col(r, "匹配类型").strip()
        ttype = col(r, "定位类型").strip()
        cost = fnum(col(r, "广告花费"))
        clicks = int(fnum(col(r, "广告点击量")))
        orders = int(fnum(col(r, "广告订单量")))
        same_orders = int(fnum(col(r, "本广告产品订单量")))
        pa = resolve_parent(sid, cid, cname, pf)
        if not pa or (sid, pa) not in snap_by_key:
            continue
        if cid and (sid, cid) not in camp_to_parent:
            camp_to_parent[(sid, cid)] = pa
        if cid:
            parent_to_camps[(sid, pa)].add(cid)

        is_exact_row = any(k in mtype.lower() for k in ("精确", "精准", "exact"))
        if is_exact_row:
            tgt = norm_kw(col(r, "投放"))
            if tgt:
                exact_kw_by_parent[(sid, pa)].add(tgt)
            exact_kw_by_parent[(sid, pa)].add(term)
            continue

        snap = snap_by_key[(sid, pa)]
        if snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        if f"{sid}|{cid}" not in enabled_camps:
            continue

        gp = gp_by_key.get((sid, pa), 5.5)
        if gp <= 0:
            gp = 5.5
        prof = profiles_by_key.get((sid, pa)) or {}
        role = classify_role(cname, ttype)

        if orders == 0:
            hit_neg = (clicks >= 25 or (cost >= max(10.0, gp * 2.0) and clicks >= 12)) if role == "SP低价捡漏自动" else (clicks >= 12 or (cost >= max(8.0, gp * 1.5) and clicks >= 8))
            if hit_neg and cid and (term not in protected_30d_terms.get((sid, pa), set())) and (term not in set(prof.get("protected_no_neg_kws") or [])):
                cand_bleed_camps.add((sid, cid))
        elif orders >= 2 and not is_asin_term(term) and len(term) >= 4:
            # Pre-check v3.4 opportunity quality/inventory gate so we skip unqualified parents
            min_dos = 14.0 if snap.get("mission_stage") == "新品冷启动" else 15.0
            rat_v, cvr_v, pr_v = snap.get("rating_curr"), snap.get("order_cvr_7d"), snap.get("profit_rate_7d")
            gate_ok = (
                snap.get("dos", 0) >= min_dos
                and not (rat_v is not None and 0 < rat_v < 4.2)
                and not (cvr_v is not None and 0 < cvr_v < 0.05)
                and not (pr_v is not None and pr_v < 0.10)
            )
            cvr = orders / clicks if clicks > 0 else 0.0
            cpa = cost / orders
            same_ratio = same_orders / orders
            if gate_ok and cpa <= gp * 0.85 and cvr >= 0.10 and same_orders >= 2 and same_ratio >= 0.50:
                if not matches_any_phrase(term, prof.get("excluded_attrs") or []):
                    cand_opp_parents.add((sid, pa))
                    cand_opp_shops.add(sid)

        # Pre-track ONLY genuinely unprotected word roots for phrase-root bleed campaign detection
        if not is_asin_term(term) and clicks > 0 and cid:
            prot_r = protected_roots_by_parent[(sid, pa)]
            camp_pre_meta[(sid, cid)] = (pa, role, gp)
            for rt in set(tokenize_roots(term)):
                if rt in prot_r:
                    continue
                rp = root_pre[(sid, cid, rt)]
                rp["clicks"] += clicks
                rp["orders"] += orders
                rp["cost"] += cost
                rp["terms"].add(term)

    for (sid, cid, rt), rp in root_pre.items():
        if len(rp["terms"]) < 2:
            continue
        pa, role, gp = camp_pre_meta[(sid, cid)]
        is_ca = (role == "SP低价捡漏自动")
        cl, od, co = rp["clicks"], rp["orders"], rp["cost"]
        rt_cvr = (od / cl) if cl > 0 else 0.0
        rt_cpa = (co / od) if od > 0 else co
        if (od == 0 and cl >= (25 if is_ca else 15) and co >= max(6.0, gp * 1.2)) or (
            od >= 1 and cl >= (35 if is_ca else 25) and rt_cvr < 0.035 and rt_cpa > gp * 1.5
        ):
            cand_bleed_camps.add((sid, cid))

    # 4. High-Speed Parallel Targeted Live Sellfox Metadata Pull:
    #    - Include ALL opportunity-gate-qualified parents so Batch 3 Track 1 & Track 3 get 100% live Exact dedup too!
    for (sid_s, pa_s), sn_s in snap_by_key.items():
        if sn_s.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        min_d_s = 14.0 if sn_s.get("mission_stage") == "新品冷启动" else 15.0
        if (sn_s.get("dos") or 0) >= min_d_s and (sn_s.get("rating_curr") or 0) >= 4.2 and (sn_s.get("order_cvr_7d") or 0) >= 0.05 and (sn_s.get("profit_rate_7d") or 0) >= 0.10:
            cand_opp_parents.add((sid_s, pa_s))

    cand_opp_manual_camps = set()
    for (sid, pa) in cand_opp_parents:
        for cid in parent_to_camps.get((sid, pa), set()):
            info = enabled_camps.get(f"{sid}|{cid}")
            if not info:
                continue
            nm_l = (info.get("name") or "").lower()
            if str(info.get("targetingType") or "").lower() == "manual" and not any(w in nm_l for w in ("asin", "定投", "商品", "类目", "pat")):
                cand_opp_manual_camps.add((sid, cid))

    # Also include manual bleeding campaigns so we detect targeting keywords that were ALREADY paused!
    cand_kw_manual_camps = set(cand_opp_manual_camps)
    for (sid, cid) in cand_bleed_camps:
        info = enabled_camps.get(f"{sid}|{cid}")
        if not info:
            continue
        nm_l = (info.get("name") or "").lower()
        if str(info.get("targetingType") or "").lower() == "manual" and not any(w in nm_l for w in ("asin", "定投", "商品", "类目", "pat")):
            cand_kw_manual_camps.add((sid, cid))

    kws_by_camp = meta_cache.setdefault("kws_all_by_camp", {})
    ag_neg_by_camp = meta_cache.setdefault("ag_neg_by_camp", {})
    cp_neg_by_camp = meta_cache.setdefault("cp_neg_by_camp", {})

    need_kw_camps = [(sid, cid) for (sid, cid) in sorted(cand_kw_manual_camps) if f"{sid}|{cid}" not in kws_by_camp]
    need_ag_neg = [(sid, cid) for (sid, cid) in sorted(cand_bleed_camps) if f"{sid}|{cid}" not in ag_neg_by_camp]
    need_cp_neg = [(sid, cid) for (sid, cid) in sorted(cand_bleed_camps) if f"{sid}|{cid}" not in cp_neg_by_camp]

    print(
        f"[3/4] Fast parallel targeted Sellfox queries: kw_manual_camps={len(cand_kw_manual_camps)} (fetch {len(need_kw_camps)}) | "
        f"bleed_camps={len(cand_bleed_camps)} (fetch ag={len(need_ag_neg)}, cp={len(need_cp_neg)})...",
        flush=True
    )

    if need_kw_camps or need_ag_neg or need_cp_neg:
        done_cnt = {"kw": 0, "ag": 0, "cp": 0}
        cnt_lock = threading.Lock()

        def _do_kw(item):
            sid, cid = item
            rows = pull_campaign_keywords(sid, cid)
            with cnt_lock:
                done_cnt["kw"] += 1
                if done_cnt["kw"] % 15 == 0 or done_cnt["kw"] == len(need_kw_camps):
                    print(f"    [kw] {done_cnt['kw']}/{len(need_kw_camps)} manual campaigns done", flush=True)
            return f"{sid}|{cid}", rows

        def _do_ag(item):
            sid, cid = item
            rows = pull_campaign_ag_negatives(sid, cid)
            with cnt_lock:
                done_cnt["ag"] += 1
                if done_cnt["ag"] % 10 == 0 or done_cnt["ag"] == len(need_ag_neg):
                    print(f"    [ag_neg] {done_cnt['ag']}/{len(need_ag_neg)} campaigns done", flush=True)
            return f"{sid}|{cid}", rows

        def _do_cp(item):
            sid, cid = item
            rows = pull_campaign_cp_negatives(sid, cid)
            with cnt_lock:
                done_cnt["cp"] += 1
                if done_cnt["cp"] % 10 == 0 or done_cnt["cp"] == len(need_cp_neg):
                    print(f"    [cp_neg] {done_cnt['cp']}/{len(need_cp_neg)} campaigns done", flush=True)
            return f"{sid}|{cid}", rows

        with ThreadPoolExecutor(max_workers=8) as ex:
            f_kw = [ex.submit(_do_kw, it) for it in need_kw_camps]
            f_ag = [ex.submit(_do_ag, it) for it in need_ag_neg]
            f_cp = [ex.submit(_do_cp, it) for it in need_cp_neg]
            for ft in as_completed(f_kw):
                k_sc, rows = ft.result()
                kws_by_camp[k_sc] = rows
            for ft in as_completed(f_ag):
                k_sc, rows = ft.result()
                ag_neg_by_camp[k_sc] = rows
            for ft in as_completed(f_cp):
                k_sc, rows = ft.result()
                cp_neg_by_camp[k_sc] = rows

        json.dump(meta_cache, open(SP_META_CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    # v3.7 Index BOTH live enabled Exact AND historically paused/archived keywords (per parent & per campaign!)
    total_live_kws = 0
    us_live_kws = 0
    paused_exact_by_parent = defaultdict(set)
    enabled_targets_by_camp = defaultdict(set)
    paused_only_targets_by_camp = defaultdict(set)
    for (sid, cid) in cand_kw_manual_camps:
        rows_k = kws_by_camp.get(f"{sid}|{cid}") or []
        cname_k = (enabled_camps.get(f"{sid}|{cid}") or {}).get("name", "")
        pa = resolve_parent(sid, cid, cname_k, "")
        c_en, c_pa = set(), set()
        for x in rows_k:
            mt = str(x.get("matchType") or "").lower()
            st_k = str(x.get("state") or "enabled").lower()
            kw = norm_kw(x.get("keywordText"))
            if not kw:
                continue
            if st_k == "enabled":
                c_en.add(kw)
                if "exact" in mt:
                    total_live_kws += 1
                    if LINGXI_SHOPS[sid]["currency"] == "USD":
                        us_live_kws += 1
                    if pa:
                        exact_kw_by_parent[(sid, pa)].add(kw)
            else:
                c_pa.add(kw)
                if pa and "exact" in mt:
                    paused_exact_by_parent[(sid, pa)].add(kw)
        enabled_targets_by_camp[(sid, cid)] = c_en
        paused_only_targets_by_camp[(sid, cid)] = c_pa - c_en

    # Keep only genuinely paused exact keywords (remove if currently re-enabled in another exact campaign!)
    for k_sp in list(paused_exact_by_parent.keys()):
        paused_exact_by_parent[k_sp] -= exact_kw_by_parent.get(k_sp, set())

    # v3.7 Pre-scan 14d cross-campaign profitable converting terms so a term converting well in one campaign
    # is NEVER flagged for blind 0-order negation due to a paused legacy target elsewhere!
    term_14d_parent_agg = defaultdict(lambda: {"orders": 0, "cost": 0.0})
    for r in st_rows:
        sid_p = SFNAME_TO_SID.get(col(r, "店铺").strip().upper())
        if not sid_p or sid_p not in ALLOWED_SHOP_IDS:
            continue
        tm_p = norm_kw(col(r, "用户搜索词"))
        od_p = int(fnum(col(r, "广告订单量")))
        co_p = fnum(col(r, "广告花费"))
        if not tm_p or (od_p == 0 and co_p == 0):
            continue
        cid_p = col(r, "广告活动ID").strip()
        pa_p = resolve_parent(sid_p, cid_p, col(r, "广告活动").strip(), col(r, "广告组合名称").strip())
        if pa_p and (sid_p, pa_p) in snap_by_key:
            ag_p = term_14d_parent_agg[(sid_p, pa_p, tm_p)]
            ag_p["orders"] += od_p
            ag_p["cost"] += co_p
    converting_14d_terms = defaultdict(set)
    for (sid_p, pa_p, tm_p), ag_p in term_14d_parent_agg.items():
        if ag_p["orders"] >= 1:
            gp_p = gp_by_key.get((sid_p, pa_p), 5.5) or 5.5
            if (ag_p["cost"] / ag_p["orders"]) <= gp_p * 1.15:
                converting_14d_terms[(sid_p, pa_p)].add(tm_p)

    neg_exact_by_camp = defaultdict(set)
    neg_phrase_by_camp = defaultdict(set)
    neg_exact_by_ag = defaultdict(set)
    neg_phrase_by_ag = defaultdict(set)
    total_ag_neg = 0
    total_cp_neg = 0

    for (sid, cid) in cand_bleed_camps:
        k_sc = f"{sid}|{cid}"
        c_rows = cp_neg_by_camp.get(k_sc) or []
        a_rows = ag_neg_by_camp.get(k_sc) or []
        total_cp_neg += len(c_rows)
        total_ag_neg += len(a_rows)
        for x in c_rows:
            kw = norm_kw(x.get("keywordText"))
            mt = str(x.get("matchType") or "").lower()
            if not kw:
                continue
            if "phrase" in mt:
                neg_phrase_by_camp[(sid, cid)].add(kw)
            else:
                neg_exact_by_camp[(sid, cid)].add(kw)
        for x in a_rows:
            kw = norm_kw(x.get("keywordText"))
            mt = str(x.get("matchType") or "").lower()
            agid = str(x.get("groupId") or "")
            if not kw:
                continue
            if "phrase" in mt:
                neg_phrase_by_camp[(sid, cid)].add(kw)
                if agid:
                    neg_phrase_by_ag[(sid, agid)].add(kw)
            else:
                neg_exact_by_camp[(sid, cid)].add(kw)
                if agid:
                    neg_exact_by_ag[(sid, agid)].add(kw)

    print(f"  Targeted Live Meta: LiveExactKWs={total_live_kws} (US={us_live_kws}) | AgNeg={total_ag_neg} | CampNeg={total_cp_neg} | 30dProtectedParents={len(protected_30d_terms)}", flush=True)

    def is_already_negated(sid, cid, agid, term):
        tn = norm_kw(term)
        if tn in neg_exact_by_camp.get((sid, cid), set()) or tn in neg_exact_by_ag.get((sid, agid), set()):
            return True
        phrases = neg_phrase_by_camp.get((sid, cid), set()) | neg_phrase_by_ag.get((sid, agid), set())
        if phrases and matches_any_phrase(tn, phrases):
            return True
        return False

    # 5. Full Evaluation Pass over 14d Search Terms with ALL v3.5/v3.6 Guards Active!
    print("[4/4] Evaluating Negation + Phrase-Root + Track 2 Harvest + Track 4 Starved-Winner rules...", flush=True)
    bleed_by_parent_camp = defaultdict(list)
    opp_by_parent = defaultdict(list)
    camp_spend_14d = defaultdict(float)
    camp_term_spend_14d = defaultdict(lambda: defaultdict(float))
    exact_perf = defaultdict(lambda: {"impr": 0, "clicks": 0, "orders": 0, "same_orders": 0, "cost": 0.0, "sales": 0.0})
    ad_impr_by_parent_term = defaultdict(lambda: defaultdict(int))
    root_stats = defaultdict(lambda: {
        "clicks": 0, "orders": 0, "same_orders": 0, "cost": 0.0, "sales": 0.0, "terms": {}
    })
    camp_tot_stats = defaultdict(lambda: {"clicks": 0, "orders": 0})
    matched_rows = 0
    unmatched_high_spend = 0
    stats_skip = defaultdict(int)

    for r in st_rows:
        sid = SFNAME_TO_SID.get(col(r, "店铺").strip().upper())
        if not sid or sid not in ALLOWED_SHOP_IDS:
            continue
        term = norm_kw(col(r, "用户搜索词"))
        if not term:
            continue
        cid = col(r, "广告活动ID").strip()
        agid = col(r, "广告组ID").strip()
        cname = col(r, "广告活动").strip()
        pf = col(r, "广告组合名称").strip()
        mtype = col(r, "匹配类型").strip()
        ttype = col(r, "定位类型").strip()
        tgt = norm_kw(col(r, "投放"))

        cost = fnum(col(r, "广告花费"))
        clicks = int(fnum(col(r, "广告点击量")))
        impr = int(fnum(col(r, "广告曝光量")))
        orders = int(fnum(col(r, "广告订单量")))
        same_orders = int(fnum(col(r, "本广告产品订单量")))
        sales = fnum(col(r, "广告销售额"))
        if clicks == 0 and cost == 0 and impr == 0:
            continue

        pa = resolve_parent(sid, cid, cname, pf)
        if not pa or (sid, pa) not in snap_by_key:
            if cost >= 15 and orders == 0:
                unmatched_high_spend += 1
            continue
        if f"{sid}|{cid}" not in enabled_camps:
            continue
        if impr > 0 and not is_asin_term(term):
            ad_impr_by_parent_term[(sid, pa)][term] += impr
        if cost > 0:
            camp_spend_14d[(sid, cid)] += cost
            camp_term_spend_14d[(sid, cid)][tgt or term] += cost
        if clicks == 0 and cost == 0:
            continue
        matched_rows += 1
        gp = gp_by_key.get((sid, pa), 5.5)
        if gp <= 0:
            gp = 5.5
        prof = profiles_by_key.get((sid, pa)) or {}
        role = classify_role(cname, ttype)
        cpc = round(cost / clicks, 2) if clicks > 0 else 0.0
        cvr = round(orders / clicks, 4) if clicks > 0 else 0.0
        cpa = round(cost / orders, 2) if orders > 0 else cost
        acos = round(cost / sales, 4) if sales > 0 else (9.99 if cost > 0 else 0.0)
        is_exact_row = any(k in mtype.lower() for k in ("精确", "精准", "exact"))

        if is_exact_row and tgt and not is_asin_term(tgt):
            ep = exact_perf[(sid, pa, cid, cname, tgt)]
            ep["impr"] += impr
            ep["clicks"] += clicks
            ep["orders"] += orders
            ep["same_orders"] += same_orders
            ep["cost"] += cost
            ep["sales"] += sales

        if not is_asin_term(term):
            camp_tot_stats[(sid, cid)]["clicks"] += clicks
            camp_tot_stats[(sid, cid)]["orders"] += orders
            if orders >= 2 and cpa <= gp * 1.0 and cvr >= 0.08:
                protected_roots_by_parent[(sid, pa)].update(tokenize_roots(term))
            if not is_exact_row:
                # Exclude already-negated terms from inflating phrase-root bleed stats too!
                if not is_already_negated(sid, cid, agid, term):
                    for rt in set(tokenize_roots(term)):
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
            if is_exact_row:
                continue
            # v3.7 Guard 0: Skip historical 14d bleed rows whose targeting keyword (`投放`) is ALREADY PAUSED!
            if tgt and tgt in paused_only_targets_by_camp.get((sid, cid), set()):
                stats_skip["paused_target_excluded"] += 1
                continue
            if role == "SP低价捡漏自动":
                hit_neg = (clicks >= 25) or (cost >= max(10.0, gp * 2.0) and clicks >= 12)
            else:
                hit_neg = (clicks >= 12) or (cost >= max(8.0, gp * 1.5) and clicks >= 8)
            if not hit_neg:
                continue
            # v3.5 Guard 1: Check BOTH AdGroup & Campaign Exact + Phrase Negatives!
            if is_already_negated(sid, cid, agid, term):
                stats_skip["already_negated"] += 1
                continue
            # v3.5/v3.7 Guard 2: 30-day & 14-day Cross-Campaign Converting-Term Protection!
            if term in protected_30d_terms.get((sid, pa), set()) or term in converting_14d_terms.get((sid, pa), set()):
                stats_skip["protected_converting_term"] += 1
                continue
            # v3.5 Guard 3: Product Profile Protected Core Keywords!
            if term in set(prof.get("protected_no_neg_kws") or []):
                stats_skip["protected_profile_core"] += 1
                continue
            bleed_by_parent_camp[(sid, pa, cid, cname, role)].append({
                "term": term, "is_asin": is_asin_term(term), "match_type": mtype,
                "clicks": clicks, "cost": round(cost, 2), "cpc": cpc, "impr": impr
            })

        # ---- RULE B2-2: OPPORTUNITY KEYWORD HARVESTING (High-CVR unharvested winners) ----
        elif orders >= 2 and not is_asin_term(term) and len(term) >= 4:
            if is_exact_row:
                continue
            same_ratio = (same_orders / orders) if orders > 0 else 0.0
            if not (cpa <= gp * 0.85 and cvr >= 0.10 and same_orders >= 2 and same_ratio >= 0.50):
                continue
            # v3.5 Guard 4: Full Live US+EU Exact Keyword Dedup!
            if term in exact_kw_by_parent.get((sid, pa), set()):
                stats_skip["already_exact_live"] += 1
                continue
            # v3.7 Guard 4b: Exclude keywords previously tested as Exact and PAUSED/KILLED by operator!
            if term in paused_exact_by_parent.get((sid, pa), set()):
                stats_skip["previously_paused_exact"] += 1
                continue
            # v3.5 Guard 5: Product Profile Excluded Attribute Filter (e.g., blocks 'rose gold' on silver/gold-only B0DBR3248W!)
            if matches_any_phrase(term, prof.get("excluded_attrs") or []):
                stats_skip["attr_mismatch_excluded"] += 1
                continue
            opp_by_parent[(sid, pa)].append({
                "term": term, "source_camp": cname, "source_cid": cid, "match_type": mtype,
                "orders": orders, "same_orders": same_orders, "clicks": clicks,
                "cost": round(cost, 2), "sales": round(sales, 2),
                "cvr": cvr, "cpa": cpa, "cpc": cpc, "acos": acos,
            })

    print(f"  Guards filtered: {dict(stats_skip)}", flush=True)

    # 6. Build standardized v3.5 Action Cards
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
                "card_type": "广告否词·高耗0单否词", "source_batch": "v3.5-B2",
                "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
                "est_impact_usd": max(25.0, weekly_save_usd * 2.0),
                "trigger_evidence": f"近14天[{role}]存在{len(tlist)}个0单高耗词共浪费{sym}{tot_cost:.1f}({tot_clicks}点，已全量核对活动级+组级精准/词组已否名单并保护30天出单词)：{term_str}{more}",
                "target_object": f"SP活动「{cname[:32]}」(ID:{cid})",
                "single_action": f"在活动「{cname[:26]}」内对上述 {len(top_items)} 个高耗0单词执行{neg_kind}（单变量否词，不混改其他出价）",
                "verify_kpi": f"7日内该活动无效0单花费减少约{sym}{tot_cost/2:.0f}/周，整体ACOS下降",
                "raw_terms": top_items,
            })

    # Opportunity Keyword Harvesting Cards
    for (sid, pa), olist in opp_by_parent.items():
        snap = snap_by_key[(sid, pa)]
        if snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        min_dos = 14.0 if snap.get("mission_stage") == "新品冷启动" else 15.0
        if snap.get("dos", 0) < min_dos:
            continue
        rat_v = snap.get("rating_curr")
        cvr_v = snap.get("order_cvr_7d")
        pr_v = snap.get("profit_rate_7d")
        if (rat_v is not None and 0 < rat_v < 4.2) or (cvr_v is not None and 0 < cvr_v < 0.05) or (pr_v is not None and pr_v < 0.10):
            continue
        sh = LINGXI_SHOPS[sid]["label"]
        cur = LINGXI_SHOPS[sid]["currency"]
        sym, fx = cur_sym(cur), FX_TO_USD[cur]
        gp = gp_by_key.get((sid, pa), 5.5)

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
        prio = "🟡 P1" if (top_w[0]["orders"] >= 5 and snap.get("dos", 0) >= 21.0 and snap.get("profit_rate_7d", 0) >= 0.10) else "🟢 P2"
        cards.append({
            "shop_label": sh, "parent_asin": pa, "product_name": snap["short_name"],
            "owner": snap["owner"], "priority": prio, "prio_rank": 2 if prio == "🟡 P1" else 3,
            "card_type": "机会词加投·高转化词收割", "source_batch": "v3.5-B2",
            "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
            "est_impact_usd": max(30.0, (tot_sales / 2.0) * 0.25 * fx),
            "trigger_evidence": f"近14天从广泛/自动词挖出{len(winners)}个未建精准且匹配本品在售属性的高转化词（已全量核对在投精准词并剔除无售色系/属性，均≥2单且CPA≤0.85×毛利{sym}{gp:.1f}、CVR≥10%，可售{snap['dos']:.0f}天充足）：{w_str}{more}",
            "target_object": f"父ASIN {pa}｜新建/加入SP精准活动（来源:{','.join(top_w[0]['sources'])}）",
            "single_action": f"将上述 Top {len(top_w)} 个出单机会词加入【SP精准】活动单独卡位，初始 Bid 按各词实测 CPC×1.05 起投（保持单变量观察14天）",
            "verify_kpi": f"14日内精准活动承接该批词出单≥{max(4, tot_ord)}单且CPA≤{sym}{gp*0.85:.2f}",
            "raw_terms": top_w,
        })

    # ---- RULE B2-4 (v3.6 TRACK 4): STARVED HIGH-CVR EXACT WINNERS (BUDGET CANNIBALIZATION / LOW BID) ----
    starved_by_parent = defaultdict(list)
    for (sid, pa, cid, cname, tgt), ep in exact_perf.items():
        snap = snap_by_key.get((sid, pa))
        if not snap or snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        min_dos = 14.0 if snap.get("mission_stage") == "新品冷启动" else 15.0
        rat_v, cvr_v, pr_v = snap.get("rating_curr"), snap.get("order_cvr_7d"), snap.get("profit_rate_7d")
        if snap.get("dos", 0) < min_dos or (rat_v is not None and 0 < rat_v < 4.2) or (cvr_v is not None and 0 < cvr_v < 0.05) or (pr_v is not None and pr_v < 0.10):
            continue
        if ep["orders"] < 2 or ep["same_orders"] < 2 or ep["clicks"] < 3 or ep["impr"] >= 450:
            continue
        prof = profiles_by_key.get((sid, pa)) or {}
        if matches_any_phrase(tgt, prof.get("excluded_attrs") or []):
            continue
        gp = gp_by_key.get((sid, pa), 5.5)
        if gp <= 0:
            gp = 5.5
        cvr_e = ep["orders"] / ep["clicks"]
        cpa_e = ep["cost"] / ep["orders"]
        cpc_e = ep["cost"] / ep["clicks"]
        if cvr_e < 0.12 or cpa_e > gp * 0.75:
            continue

        tot_c = camp_spend_14d.get((sid, cid), 0.0)
        t_spends = camp_term_spend_14d.get((sid, cid), {})
        top_t, top_cost = max(t_spends.items(), key=lambda kv: kv[1]) if t_spends else ("", 0.0)
        top_share = (top_cost / tot_c) if tot_c > 0 else 0.0

        if top_t and top_t != tgt and top_share >= 0.50 and tot_c >= 25.0:
            starved_by_parent[(sid, pa)].append({
                "mode": "4A_CANNIBALIZED", "term": tgt, "cid": cid, "cname": cname,
                "impr": ep["impr"], "clicks": ep["clicks"], "orders": ep["orders"],
                "sales": round(ep["sales"], 2), "cvr": round(cvr_e, 4),
                "cpa": round(cpa_e, 2), "cpc": round(cpc_e, 2), "suggest_bid": round(cpc_e * 1.15, 2),
                "hog_term": top_t, "hog_share": round(top_share, 3), "camp_spend": round(tot_c, 2),
            })
        elif ep["impr"] < 350 and cpa_e <= gp * 0.65:
            starved_by_parent[(sid, pa)].append({
                "mode": "4B_LOW_BID", "term": tgt, "cid": cid, "cname": cname,
                "impr": ep["impr"], "clicks": ep["clicks"], "orders": ep["orders"],
                "sales": round(ep["sales"], 2), "cvr": round(cvr_e, 4),
                "cpa": round(cpa_e, 2), "cpc": round(cpc_e, 2), "suggest_bid": round(cpc_e * 1.18, 2),
                "hog_term": "", "hog_share": 0.0, "camp_spend": round(tot_c, 2),
            })

    for (sid, pa), slist in starved_by_parent.items():
        snap = snap_by_key[(sid, pa)]
        sh = LINGXI_SHOPS[sid]["label"]
        cur = LINGXI_SHOPS[sid]["currency"]
        sym, fx = cur_sym(cur), FX_TO_USD[cur]
        gp = gp_by_key.get((sid, pa), 5.5)
        slist.sort(key=lambda x: (0 if x["mode"] == "4A_CANNIBALIZED" else 1, -x["orders"], x["impr"]))
        top_s = slist[:3]
        lead = top_s[0]
        is_4a = (lead["mode"] == "4A_CANNIBALIZED")
        if is_4a:
            desc = "；".join(
                f"「{x['term']}」(14d仅曝光{x['impr']}次/{x['clicks']}点/{x['orders']}单/CVR {x['cvr']*100:.0f}%/CPA {sym}{x['cpa']:.2f}，同活动大词「{x['hog_term']}」占{x['hog_share']*100:.0f}%预算)"
                if x["mode"] == "4A_CANNIBALIZED" else
                f"「{x['term']}」(14d仅曝光{x['impr']}次/{x['orders']}单/CVR {x['cvr']*100:.0f}%/CPA {sym}{x['cpa']:.2f})"
                for x in top_s
            )
            ev_s = f"【轨④·大词侵占预算】已投精准活动存在{len(slist)}个高转化却曝光严重不足的好词（CVR≥12%且CPA≤0.75×毛利{sym}{gp:.1f}，但14d曝光<450次）：{desc}"
            act_s = f"将「{lead['term']}」等 {len(top_s)} 个被大词吸干预算的高转化词从「{lead['cname'][:24]}」拆出，新建独立【小词/单关键词SP精准】活动（建议初始Bid {sym}{lead['suggest_bid']:.2f}），释放首页曝光"
            kpi_s = f"14日内「{lead['term']}」曝光量提升≥3倍、周单量放大且CPA保持≤{sym}{gp*0.75:.2f}"
        else:
            desc = "；".join(
                f"「{x['term']}」(14d仅曝光{x['impr']}次/{x['clicks']}点/{x['orders']}单/CVR {x['cvr']*100:.0f}%/CPA {sym}{x['cpa']:.2f}/CPC {sym}{x['cpc']:.2f}, 建议提Bid至{sym}{x['suggest_bid']:.2f})"
                for x in top_s
            )
            ev_s = f"【轨④·出价偏低曝光不足】已投精准词中发现{len(slist)}个超高性价比好词（CVR≥12%、CPA≤0.65×毛利{sym}{gp:.1f}，但14d曝光仅{lead['impr']}次）：{desc}"
            act_s = f"在精准活动「{lead['cname'][:24]}」内对「{lead['term']}」等 {len(top_s)} 个低曝光好词小步提Bid +15%–20%（至约{sym}{lead['suggest_bid']:.2f}）或补+15% TOS溢价抢首页流量（单变量观察7天）"
            kpi_s = f"7–14日内「{lead['term']}」曝光翻倍、订单增量且CPA维持≤{sym}{gp*0.75:.2f}"
        prio_s = "🟡 P1" if (lead["orders"] >= 4 or is_4a) else "🟢 P2"
        tot_sales_s = sum(x["sales"] for x in top_s)
        cards.append({
            "shop_label": sh, "parent_asin": pa, "product_name": snap["short_name"],
            "owner": snap["owner"], "priority": prio_s, "prio_rank": 2 if prio_s == "🟡 P1" else 3,
            "card_type": "机会词加投·低曝光高转化放量", "source_batch": "v3.6-B2(轨4)",
            "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
            "est_impact_usd": max(35.0, (tot_sales_s / 2.0) * 0.40 * fx),
            "trigger_evidence": ev_s,
            "target_object": f"SP精准活动「{lead['cname'][:28]}」(ID:{lead['cid']})｜词「{lead['term']}」等{len(top_s)}词",
            "single_action": act_s,
            "verify_kpi": kpi_s,
            "raw_terms": top_s,
        })

    # ---- RULE B2-3: PHRASE-NEGATION WORD-ROOT CARDS ----
    phrase_by_parent_camp = defaultdict(list)
    for (sid, pa, cid, cname, role, rt), rs in root_stats.items():
        snap = snap_by_key.get((sid, pa))
        if not snap or snap.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        if rt in protected_roots_by_parent[(sid, pa)]:
            continue
        if rt in neg_phrase_by_camp.get((sid, cid), set()) or rt in neg_exact_by_camp.get((sid, cid), set()):
            continue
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
                "card_type": "广告否词·词根词组否定", "source_batch": "v3.5-B2(词根)",
                "mission_stage": snap["mission_stage"], "gate_summary": snap["gate_summary"],
                "est_impact_usd": max(30.0, tot_cost * fx),
                "trigger_evidence": f"近14天[{role}]搜索词根统计发现{len(rlist)}个低转化/0单词根（已剔除已否词、本品标题词、30天出单词根及档案核心词防误杀）：{r_str}",
                "target_object": f"SP活动「{cname[:32]}」(ID:{cid}) · 词组否定词根",
                "single_action": f"在活动「{cname[:26]}」内对上述 {len(top_r)} 个失血词根（{', '.join(x['root'] for x in top_r)}）添加【词组否定 (Negative Phrase)】，批量拦截同类不相关长尾词",
                "verify_kpi": f"7日内上述词根衍生搜索词花费归0（预计周省约{sym}{tot_cost/2:.0f}），活动整体CVR提升",
                "raw_roots": top_r,
            })

    cards.sort(key=lambda c: (c["prio_rank"], -c["est_impact_usd"]))
    neg_exact_cnt = sum(1 for c in cards if c["card_type"] == "广告否词·高耗0单否词")
    neg_phrase_cnt = sum(1 for c in cards if c["card_type"] == "广告否词·词根词组否定")
    opp_t2_cnt = sum(1 for c in cards if c["card_type"] == "机会词加投·高转化词收割")
    opp_t4_cnt = sum(1 for c in cards if c["card_type"] == "机会词加投·低曝光高转化放量")
    opp_cnt = opp_t2_cnt + opp_t4_cnt

    # Export lightweight live-Exact + paused-Exact + 14d-ad-impressions index for Batch 3 (Track 1 & Track 3 zero-duplicate dedup!)
    exact_idx_export = {
        "anchor_date": ANCHOR_DATE,
        "exact_kws_by_parent": {
            f"{LINGXI_SHOPS[sid]['label']}|{pa}": sorted(kws)
            for (sid, pa), kws in exact_kw_by_parent.items()
            if sid in LINGXI_SHOPS
        },
        "paused_exact_kws_by_parent": {
            f"{LINGXI_SHOPS[sid]['label']}|{pa}": sorted(kws)
            for (sid, pa), kws in paused_exact_by_parent.items()
            if sid in LINGXI_SHOPS and kws
        },
        "ad_impr_by_parent": {
            f"{LINGXI_SHOPS[sid]['label']}|{pa}": dict(tmap)
            for (sid, pa), tmap in ad_impr_by_parent_term.items()
            if sid in LINGXI_SHOPS
        },
    }
    json.dump(exact_idx_export, open(LIVE_EXACT_INDEX_LATEST, "w", encoding="utf-8"), ensure_ascii=False)

    out = {
        "meta": {
            "version": "v3.6-Batch2 (Track2Harvest+Track4StarvedExact+TargetedLiveDedup)",
            "search_term_window": f"{ST_START} ~ {ST_END} (14d mature)",
            "protection_window_30d": f"{ST30_START} ~ {ST_END} (30d mature)",
            "total_search_term_rows": len(st_rows),
            "total_search_term_30d_rows": len(st30_rows),
            "core_matched_rows": matched_rows,
            "targeted_opp_manual_camps": len(cand_opp_manual_camps),
            "targeted_bleed_camps": len(cand_bleed_camps),
            "live_exact_kws_pulled": total_live_kws,
            "us_live_exact_kws_pulled": us_live_kws,
            "ag_neg_pulled": total_ag_neg,
            "cp_neg_pulled": total_cp_neg,
            "skipped_by_guards": dict(stats_skip),
            "negation_exact_cards": neg_exact_cnt,
            "negation_phrase_root_cards": neg_phrase_cnt,
            "opportunity_track2_cards": opp_t2_cnt,
            "opportunity_track4_starved_cards": opp_t4_cnt,
            "opportunity_cards": opp_cnt,
            "total_batch2_cards": len(cards),
            "elapsed_sec": round(time.time() - t0, 1),
        },
        "cards": cards,
    }
    json.dump(out, open(OUTPUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(out, open(OUTPUT_JSON_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n=== BATCH-2 DONE in {out['meta']['elapsed_sec']}s: {len(cards)} cards (精准否词={neg_exact_cnt}, 词根词组否定={neg_phrase_cnt}, 轨2机会词={opp_t2_cnt}, 轨4低曝光放量={opp_t4_cnt}) ===", flush=True)
    for c in cards[:8]:
        print(f"  [{c['card_type']}|{c['priority']}|{c['owner']}] {c['shop_label']}｜{c['product_name']} -> {c['trigger_evidence'][:120]}", flush=True)


if __name__ == "__main__":
    main()
