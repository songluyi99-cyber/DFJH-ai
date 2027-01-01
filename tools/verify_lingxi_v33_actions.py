# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.3 — Action Effectiveness Verifier (T+3 / T+7),
3-Day Post-Feedback Silence Registry & Winning Playbook Distiller.

Responsibilities:
  1. Reads live Feishu Bitable `灵犀每日行动卡台账_v3.3` with `automatic_fields=true`.
  2. Maintains an immutable local ledger (`lingxi_v33_action_ledger.json`) capturing:
     - Operator's TRUE `feedback_date` (from Feishu `反馈日期` or first-seen `last_modified_time`
       or `推卡日期`; NEVER overwritten by our own verification write-backs!)
     - `silence_until` = `feedback_date + 3 days` (strict 3-day post-feedback silence period)
     - T0 quantitative baseline snapshot (matched to closest archived Batch-1/v3.1 JSON <= push_date
       plus regex extraction from `触发证据` / `三门实测`)
  3. Writes `lingxi_v33_silence_registry_latest.json` keyed by `(shop, parent_asin, card_type)`
     (and promo ID for storewide pseudo-ASIN `店铺促销(...)` / `泛欧促销(...)`) so
     `merge_lingxi_v33_all_cards.py` excludes silenced cards BEFORE selecting each owner's Top-20.
  4. Grades every `✅ 已执行` / `🔧 微调执行` record at T+3 (`3 <= days < 7`) and T+7 (`days >= 7`,
     finalized once graded) against the latest Batch-1 / Batch-2 / Batch-3 / ss_mcp cache data.
  5. Distills every verified `🟢 T+7显著有效(已沉淀)` action into:
     - Feishu Bitable table `🏆 灵犀有效改善动作沉淀库` (in the same Base, strictly idempotent via `来源记录ID`)
     - Local JSON `lingxi_effective_playbooks_latest.json`
     - Local Markdown `灵犀有效改善动作沉淀库.md`

SAFETY:
  - Default mode is dry-run (reads Feishu, writes local files only, zero Feishu mutations).
  - Pass `--apply` to migrate fields, unify stray `"已执行"`, stamp dates/ratings/metrics,
    and create/update `🏆 灵犀有效改善动作沉淀库`.
  - Never touches protected historical tables (`tbl20oAX4i6bb1n6`, `tblX84QR9mFjNbdl`, `tblzDYyvU7IlASz3`).
  - Zero hardcoded secrets (reads `~/.gemini/config/feishu_lingxi.json`).
"""

import argparse
import glob
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from ss_traffic_trend import ensure_trend_cache, get_product_trend

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
SNAPSHOT_DIR = os.path.join(DATA_DIR, "feishu_v33_snapshots")
LEDGER_PATH = os.path.join(DATA_DIR, "lingxi_v33_action_ledger.json")
SILENCE_PATH = os.path.join(DATA_DIR, "lingxi_v33_silence_registry_latest.json")
REVIEW_BOUNCE_PATH = os.path.join(DATA_DIR, "lingxi_v37_review_cards_latest.json")
VERIFY_LATEST_PATH = os.path.join(DATA_DIR, "lingxi_v33_verification_report_latest.json")
PLAYBOOK_JSON_PATH = os.path.join(DATA_DIR, "lingxi_effective_playbooks_latest.json")
PLAYBOOK_MD_PATH = os.path.join(DATA_DIR, "灵犀有效改善动作沉淀库.md")
V31_FALLBACK_PATH = os.path.join(DATA_DIR, "lingxi_v31_audit_20261206_1212.json")
SS_CACHE_PATH = os.path.join(DATA_DIR, "lingxi_v33_ss_mcp_cache_20261215.json")
BASE_URL = "https://zvg57n9f64h.feishu.cn/base/CYgDbspOKaEfw1sha97cXWrOn7e"

PROTECTED_HISTORICAL_TIDS = {"tbl20oAX4i6bb1n6", "tblX84QR9mFjNbdl", "tblzDYyvU7IlASz3"}
PLAYBOOK_TABLE_NAME = "🏆 灵犀有效改善动作沉淀库"
CST = timezone(timedelta(hours=8))

SHOP_TO_MP = {
    "48-US": "US", "28-US": "US", "29-US": "US",
    "21-EU-DE": "DE", "21-EU-UK": "UK", "21-EU-FR": "FR", "21-EU-ES": "ES", "21-EU-IT": "IT",
}
SHOP_FX = {
    "48-US": ("$", 1.0), "28-US": ("$", 1.0), "29-US": ("$", 1.0),
    "21-EU-DE": ("€", 1.08), "21-EU-UK": ("£", 1.27),
    "21-EU-FR": ("€", 1.08), "21-EU-ES": ("€", 1.08), "21-EU-IT": ("€", 1.08),
}

STATUS_OPTIONS_CLEAN = [
    ("待处理", 1),
    ("✅ 已执行", 3),
    ("🔧 微调执行", 0),
    ("❌ 驳回", 6),
]

VERIFY_OPTIONS_NEW = [
    ("⏳ 待T+3验真", 7),
    ("⏳ 长周期质量观察(T+14/T+30)", 1),
    ("🟢 T+7显著有效(已沉淀)", 3),
    ("🟢 T+3显著有效", 3),
    ("🟡 初步改善(待T+7复核)", 1),
    ("⚪ 策略观望(非失效)", 7),
    ("⚪ 效果中性/持平", 7),
    ("🔴 无效/恶化(需复盘)", 6),
    ("🚫 已驳回/免验真", 7),
]
OBSOLETE_VERIFY_OPTIONS = {"待验真", "✅ 验真通过", "🔴 未执行(主管复核)"}

STRATEGIC_HOLD_RE = re.compile(r"暂不调整|暂不增加|暂缓|旺季已过|先观察|先看|观望|不加预算|暂不加预算|暂不降价")
CLEARANCE_RE = re.compile(r"清库存|清仓|清货|停推|尾货|淘汰|弃置")
CLOSED_ACTION_RE = re.compile(r"已关|关掉|已暂停|已停投|已更换|已换|早已")


def get_silence_days(card_type, feedback=""):
    """v3.7 Tiered post-feedback silence windows (stops premature 3d re-pushes on coupons/VOC/clearance/paused ads!)."""
    ct = str(card_type or "")
    fb = str(feedback or "")
    if CLEARANCE_RE.search(fb):
        return 30
    if "VOC" in ct or ct.startswith("评论变动") or ct.startswith("配送费变动"):
        return 14
    if ct.startswith(("价格策略", "核心词自然位", "复盘整改")) or ct in ("库存预警·冗余与长仓费", "库存预警·补货下单提醒"):
        return 7
    if CLOSED_ACTION_RE.search(fb) and ("断货" in ct or "零库存" in ct):
        return 5
    return 3


def is_strategic_hold(status, feedback):
    if status not in ("✅ 已执行", "🔧 微调执行"):
        return False
    return bool(STRATEGIC_HOLD_RE.search(str(feedback or "")))

MANAGER_FOCUS_OPTIONS = [
    ("🔴 未处理P0", 6),
    ("⚠️ 敷衍待补动作", 1),
    ("🔴 T+7恶化需复盘", 6),
    ("✅ 无需介入", 3),
]

PLAYBOOK_TYPE_OPTIONS = [
    ("✅ 正向有效动作", 3),
    ("⛔ 反面避坑教训", 6),
]

ATTR_PURITY_OPTIONS = [
    ("🎯 单动作纯归因", 3),
    ("🔀 同ASIN多动作并发(共因)", 1),
]

PLAYBOOK_TIER_OPTIONS = [
    ("🏆 S级-标杆爆改", 6),
    ("🟢 A级-显著有效", 3),
    ("⛔ 避坑-副作用/无效复盘", 6),
]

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


def is_perfunctory_feedback(status, feedback):
    """Flag executed/tweaked actions whose written feedback has < 4 meaningful characters."""
    if status not in ("✅ 已执行", "🔧 微调执行"):
        return False
    cleaned = re.sub(r"[\s，。、；：！？,.;:!?\-_~`'\"()（）【】\[\]]+", "", str(feedback or ""))
    return len(cleaned) < 4


# ============================================================
# SHARED HELPERS (also imported by merge & sync scripts!)
# ============================================================
def normalize_status(raw_st):
    s = str(raw_st or "").strip()
    if s == "已执行":
        return "✅ 已执行"
    return s


def parse_product_field(prod_str):
    parts = [p.strip() for p in str(prod_str or "").split("｜")]
    if len(parts) >= 3:
        return parts[0], parts[1], parts[2]
    if len(parts) == 2:
        return parts[0], parts[1], ""
    return "", str(prod_str or ""), ""


def make_silence_key(shop_label, parent_asin, card_type, target_object=""):
    """
    Canonical 3-day silence key:
      - Normal ASIN cards: (shop_label, parent_asin, card_type)
        so changing campaign/keyword wording or counts does NOT bypass silence!
      - Storewide pseudo-ASINs (`店铺促销(...)` / `泛欧促销(...)`):
        add extracted promo ID(s) so one renewed coupon doesn't mute unrelated expiring promos.
    """
    sh = str(shop_label or "").strip()
    pa = str(parent_asin or "").strip()
    ct = str(card_type or "").strip()
    if pa.startswith("店铺促销") or "泛欧促销" in pa:
        m = re.search(r"IDs?:([0-9,]+)", str(target_object or ""))
        if m:
            return f"{sh}|{pa}|{ct}|ID:{m.group(1)}"
        return f"{sh}|{pa}|{ct}|{str(target_object or '')[:35]}"
    return f"{sh}|{pa}|{ct}"


def map_card_category_group(card_type):
    ct = str(card_type or "")
    if ct.startswith("广告否词"):
        return "✂️ 广告否词"
    if ct.startswith("机会词加投"):
        return "🔎 机会词加投"
    if ct.startswith("核心词自然位"):
        return "📉 自然位预警"
    if ct.startswith("库存预警"):
        return "📦 库存预警"
    if ct.startswith("价格策略"):
        return "🏷️ 价格/促销"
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


def ms_to_ymd(ms):
    if isinstance(ms, (int, float)) and ms > 1000000000:
        return datetime.fromtimestamp(ms / 1000.0, CST).strftime("%Y-%m-%d")
    return ""


def ymd_to_ms(ymd):
    return int(datetime.strptime(ymd, "%Y-%m-%d").replace(tzinfo=CST).timestamp() * 1000)


def fnum(v, default=None):
    if v is None or v == "" or v == "--":
        return default
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return default


def extract_campaign_id(target_object):
    m = re.search(r"ID:(\d+)", str(target_object or ""))
    return m.group(1) if m else ""


def extract_primary_kw(target_object):
    m = re.search(r"「([^」]+)」", str(target_object or ""))
    return m.group(1).strip().lower() if m else ""


def extract_t0_rank_info(evidence):
    """Parse rank from evidence text like '自然位 #18→#62' or '自然位 #22→跌出榜单'."""
    m = re.search(r"自然位\s*#(\d+)\s*→\s*(?:#(\d+)|跌出榜单)", str(evidence or ""))
    if not m:
        return None
    before_rk = int(m.group(1))
    after_rk = int(m.group(2)) if m.group(2) else 999
    return {"prev_rank": before_rk, "t0_rank": after_rk}


def parse_gate_summary(text):
    """Fallback regex parser for older Batch-1 snapshots missing numeric columns."""
    out = {}
    s = str(text or "")
    m = re.search(r"净利([\-0-9.]+)%", s)
    if m:
        out["profit_rate_7d"] = float(m.group(1)) / 100.0
    m = re.search(r"CPA\s*[\$€£]([0-9.]+)/毛利\s*[\$€£]([0-9.]+)", s)
    if m:
        out["cpa_7d"] = float(m.group(1))
        out["pre_ad_gp"] = float(m.group(2))
    m = re.search(r"可售([0-9.]+)d", s)
    if m:
        out["dos"] = float(m.group(1))
    m = re.search(r"在途(\d+)", s)
    if m:
        out["in_transit"] = int(m.group(1))
    m = re.search(r"([0-9.]+)★", s)
    if m:
        out["rating_curr"] = float(m.group(1))
    m = re.search(r"30d退([0-9.]+)%", s)
    if m:
        out["ret_rate_30d"] = float(m.group(1)) / 100.0
    return out


# ============================================================
# FEISHU API CLIENT
# ============================================================
class FeishuClient:
    def __init__(self):
        self.cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
        self.app_token = self.cfg["bitable_app_token"]
        tok = self._raw(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            "POST",
            {"app_id": self.cfg["app_id"], "app_secret": self.cfg["app_secret"]},
        )
        assert tok.get("code") == 0, f"Token error: {tok}"
        self.token = tok["tenant_access_token"]

    def _raw(self, url, method="GET", data=None, token=None):
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", errors="ignore")
            try:
                return json.loads(txt)
            except Exception:
                return {"code": e.code, "msg": txt}

    def api(self, path, method="GET", data=None):
        time.sleep(0.14)
        return self._raw(f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.app_token}{path}", method, data, self.token)

    def list_all_records(self, tid, automatic_fields=True):
        out, pt = [], ""
        while True:
            q = f"/tables/{tid}/records?page_size=200"
            if automatic_fields:
                q += "&automatic_fields=true"
            if pt:
                q += f"&page_token={pt}"
            res = self.api(q)
            assert res.get("code") == 0, f"list_records failed: {res}"
            out.extend(res["data"].get("items") or [])
            if not res["data"].get("has_more"):
                break
            pt = res["data"]["page_token"]
        return out

    def batch_create(self, tid, rows):
        out = []
        for i in range(0, len(rows), 50):
            res = self.api(f"/tables/{tid}/records/batch_create", "POST", {"records": [{"fields": r} for r in rows[i:i + 50]]})
            assert res.get("code") == 0, f"batch_create failed: {res}"
            out.extend(res["data"].get("records") or [])
        return out

    def batch_update(self, tid, updates):
        """updates: list of {'record_id': ..., 'fields': {...}}"""
        for i in range(0, len(updates), 50):
            res = self.api(f"/tables/{tid}/records/batch_update", "POST", {"records": updates[i:i + 50]})
            assert res.get("code") == 0, f"batch_update failed: {res}"

    def batch_delete(self, tid, rids):
        for i in range(0, len(rids), 50):
            res = self.api(f"/tables/{tid}/records/batch_delete", "POST", {"records": rids[i:i + 50]})
            assert res.get("code") == 0, f"batch_delete failed: {res}"


def opts_def(names_colors):
    return {"options": [{"name": n, "color": c} for n, c in names_colors]}


def merge_select_options(existing_field, desired_names_colors, drop_names=None):
    """Preserve existing option IDs so no existing record loses its selected value."""
    drop = set(drop_names or [])
    cur_opts = ((existing_field.get("property") or {}).get("options") or [])
    by_name = {o["name"]: o for o in cur_opts}
    out = []
    seen = set()
    for name, color in desired_names_colors:
        if name in by_name:
            out.append({"id": by_name[name]["id"], "name": name, "color": color})
        else:
            out.append({"name": name, "color": color})
        seen.add(name)
    for o in cur_opts:
        if o["name"] not in seen and o["name"] not in drop:
            out.append({"id": o["id"], "name": o["name"], "color": o.get("color", 7)})
    return out


# ============================================================
# LOCAL SNAPSHOT & OUTCOME LOADERS
# ============================================================
_B1_CACHE = {}
_V31_CACHE = None


def load_v31_map():
    global _V31_CACHE
    if _V31_CACHE is not None:
        return _V31_CACHE
    _V31_CACHE = {}
    if os.path.exists(V31_FALLBACK_PATH):
        d = json.load(open(V31_FALLBACK_PATH, encoding="utf-8"))
        for a in d.get("asins") or []:
            _V31_CACHE[(a.get("shop_label", ""), a.get("parent_asin", ""))] = a
    return _V31_CACHE


def list_archived_b1_dates():
    out = []
    for p in glob.glob(os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_????????.json")):
        m = re.search(r"_(\d{8})\.json$", p)
        if m:
            ds = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:8]}"
            out.append((ds, p))
    out.sort()
    return out


def load_b1_snapshot_by_path(path):
    if path in _B1_CACHE:
        return _B1_CACHE[path]
    d = json.load(open(path, encoding="utf-8"))
    snaps = {}
    for s in d.get("asin_gate_snapshots") or []:
        parsed = parse_gate_summary(s.get("gate_summary", ""))
        merged = dict(parsed)
        for k, v in s.items():
            if v is not None:
                merged[k] = v
        snaps[(s["shop_label"], s["parent_asin"])] = merged
    trig_keys = set()
    trig_promo_keys = set()
    for c in (d.get("push_queue") or []) + (d.get("backlog_pool") or []):
        sk = make_silence_key(c["shop_label"], c["parent_asin"], c["card_type"], c.get("target_object", ""))
        trig_keys.add((c["shop_label"], c["parent_asin"], c["card_type"]))
        trig_promo_keys.add(sk)
    res = {"meta": d.get("meta") or {}, "snaps": snaps, "trig_keys": trig_keys, "trig_promo_keys": trig_promo_keys}
    _B1_CACHE[path] = res
    return res


def load_closest_b1_for_date(target_ymd):
    archived = list_archived_b1_dates()
    chosen = None
    for ds, p in archived:
        if ds <= target_ymd:
            chosen = p
    if not chosen and archived:
        chosen = archived[0][1]
    if not chosen:
        lp = os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
        chosen = lp if os.path.exists(lp) else None
    return load_b1_snapshot_by_path(chosen) if chosen else None


def extract_t0_metrics(shop_label, parent_asin, push_date, evidence_text):
    m = {}
    b1 = load_closest_b1_for_date(push_date or "2026-12-15")
    if b1 and (shop_label, parent_asin) in b1["snaps"]:
        m.update(b1["snaps"][(shop_label, parent_asin)])
    # Also parse card's own embedded 三门实测 text so card-level values override if fresher
    m.update({k: v for k, v in parse_gate_summary(evidence_text).items() if k not in m})
    # Enrich older 2026-12-15 snapshots missing units/sales/cvr/nat_share from v3.1 audit JSON
    v31 = load_v31_map().get((shop_label, parent_asin))
    if v31:
        for dst_k, src_k in (
            ("hero_asin", "dynamic_hero_1"),
            ("units_7d", "units_7d"),
            ("sales_7d", "sales_net_7d"),
            ("order_cvr_7d", "order_cvr_7d"),
            ("nat_share_7d", "nat_share_7d"),
        ):
            if m.get(dst_k) is None and v31.get(src_k) is not None:
                m[dst_k] = v31[src_k]
    rk = extract_t0_rank_info(evidence_text)
    if rk:
        m["rank_prev"] = rk["prev_rank"]
        m["rank_t0"] = rk["t0_rank"]
    m["baseline_source_date"] = (b1["meta"].get("anchor_date") if b1 else "")
    return m


def load_latest_outcomes(anchor_date):
    b1_dated = os.path.join(DATA_DIR, f"lingxi_v33_batch1_cards_{anchor_date.replace('-', '')}.json")
    b1_latest = b1_dated if os.path.exists(b1_dated) else os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
    b1 = load_b1_snapshot_by_path(b1_latest) if os.path.exists(b1_latest) else {"snaps": {}, "trig_keys": set(), "trig_promo_keys": set(), "meta": {}}

    b2_latest = os.path.join(DATA_DIR, "lingxi_v33_batch2_search_cards_latest.json")
    b2_cards = json.load(open(b2_latest, encoding="utf-8")).get("cards") or [] if os.path.exists(b2_latest) else []
    b2_trig_keys = {(c["shop_label"], c["parent_asin"], c["card_type"]) for c in b2_cards}
    b2_bleed_camp_ids = {extract_campaign_id(c.get("target_object", "")) for c in b2_cards if c["card_type"].startswith("广告否词")}
    b2_bleed_camp_ids.discard("")

    b3_latest = os.path.join(DATA_DIR, "lingxi_v33_batch3_ss_cards_latest.json")
    b3_cards = json.load(open(b3_latest, encoding="utf-8")).get("cards") or [] if os.path.exists(b3_latest) else []
    b3_trig_keys = {(c["shop_label"], c["parent_asin"], c["card_type"]) for c in b3_cards}

    ss_ranks = {}
    ss_ref_date = ""
    if os.path.exists(SS_CACHE_PATH):
        sc = json.load(open(SS_CACHE_PATH, encoding="utf-8"))
        ss_ref_date = sc.get("refreshed_date", "")
        for mp_ha, items in (sc.get("kw_curr") or {}).items():
            for it in items or []:
                kw = str(it.get("keyword") or "").strip().lower()
                ma = (it.get("matchedAsins") or [{}])[0]
                rk = it.get("bestRank") or ma.get("rank")
                if kw and rk:
                    ss_ranks[(mp_ha, kw)] = int(rk)

    # Compute per-shop portfolio median 7d units change against each archived baseline date
    shop_medians = {}
    for ds, p in list_archived_b1_dates():
        base_b1 = load_b1_snapshot_by_path(p)
        by_sh = defaultdict(list)
        for (sh, pa), cur_s in b1["snaps"].items():
            b_s = base_b1["snaps"].get((sh, pa))
            if not b_s:
                continue
            u0 = b_s.get("units_7d")
            if u0 is None:
                v31 = load_v31_map().get((sh, pa))
                u0 = v31.get("units_7d") if v31 else None
            u1 = cur_s.get("units_7d")
            if u0 and u0 >= 10 and u1 is not None:
                by_sh[sh].append((u1 - u0) / float(u0))
        shop_medians[ds] = {sh: round(statistics.median(vs), 3) for sh, vs in by_sh.items() if len(vs) >= 3}

    trend_cache = ensure_trend_cache(anchor_date=anchor_date)
    return {
        "b1": b1,
        "b2_trig_keys": b2_trig_keys,
        "b2_bleed_camp_ids": b2_bleed_camp_ids,
        "b3_trig_keys": b3_trig_keys,
        "ss_ranks": ss_ranks,
        "ss_ref_date": ss_ref_date,
        "shop_medians": shop_medians,
        "trend_cache": trend_cache,
    }


# ============================================================
# EFFECTIVENESS EVALUATOR & SOP DISTILLER
# ============================================================
def _fmt_delta_parts(sym, t0, cur, card_type="", camp_note="", rank_note=""):
    by_k = {}
    if t0.get("profit_rate_7d") is not None and cur.get("profit_rate_7d") is not None:
        by_k["margin"] = f"净利 {t0['profit_rate_7d']*100:.1f}%→{cur['profit_rate_7d']*100:.1f}%({(cur['profit_rate_7d']-t0['profit_rate_7d'])*100:+.1f}pp)"
    if t0.get("profit_7d") is not None and cur.get("profit_7d") is not None:
        by_k["profit"] = f"7d利润 {sym}{t0['profit_7d']:.0f}→{sym}{cur['profit_7d']:.0f}({cur['profit_7d']-t0['profit_7d']:+.0f})"
    if t0.get("cpa_7d") and cur.get("cpa_7d") is not None and t0["cpa_7d"] > 0:
        pct = (cur["cpa_7d"] - t0["cpa_7d"]) / t0["cpa_7d"] * 100
        by_k["cpa"] = f"CPA {sym}{t0['cpa_7d']:.2f}→{sym}{cur['cpa_7d']:.2f}({pct:+.0f}%)"
    if t0.get("units_7d") and cur.get("units_7d") is not None and t0["units_7d"] > 0:
        pct = (cur["units_7d"] - t0["units_7d"]) / t0["units_7d"] * 100
        by_k["units"] = f"7d销量 {int(t0['units_7d'])}→{int(cur['units_7d'])}({pct:+.0f}%)"
    if t0.get("order_cvr_7d") and cur.get("order_cvr_7d"):
        by_k["cvr"] = f"CVR {t0['order_cvr_7d']*100:.1f}%→{cur['order_cvr_7d']*100:.1f}%"
    if t0.get("nat_share_7d") and cur.get("nat_share_7d"):
        by_k["nat"] = f"自然单 {t0['nat_share_7d']*100:.0f}%→{cur['nat_share_7d']*100:.0f}%"
    if t0.get("dos") is not None and cur.get("dos") is not None:
        by_k["dos"] = f"可售 {t0['dos']:.0f}d→{cur['dos']:.0f}d"
    if t0.get("in_transit") is not None and cur.get("in_transit") is not None and t0["in_transit"] != cur["in_transit"]:
        by_k["transit"] = f"在途 {int(t0['in_transit'])}→{int(cur['in_transit'])}"
    if t0.get("rating_curr") and cur.get("rating_curr"):
        if abs(cur["rating_curr"] - t0["rating_curr"]) >= 0.05 or ("评论" in card_type or "VOC" in card_type):
            by_k["rating"] = f"评分 {t0['rating_curr']:.1f}→{cur['rating_curr']:.1f}★"
    if t0.get("ret_rate_30d") is not None and cur.get("ret_rate_30d") is not None:
        if abs(cur["ret_rate_30d"] - t0["ret_rate_30d"]) >= 0.002 or ("VOC" in card_type or "评论" in card_type):
            by_k["ret"] = f"退货率 {t0['ret_rate_30d']*100:.1f}%→{cur['ret_rate_30d']*100:.1f}%"
    if rank_note:
        by_k["rank"] = rank_note
    if camp_note:
        by_k["camp"] = camp_note

    ct = str(card_type or "")
    if ct.startswith("广告否词"):
        order = ["camp", "cpa", "margin", "profit", "units", "cvr"]
    elif ct.startswith("核心词自然位"):
        order = ["rank", "nat", "units", "cvr", "margin", "profit"]
    elif "VOC" in ct or ct.startswith("评论变动"):
        order = ["rating", "ret", "margin", "profit", "units", "cvr"]
    elif ct.startswith("库存预警"):
        order = ["dos", "transit", "units", "margin", "profit", "cpa"]
    elif ct.startswith("机会词加投") or "达标扩量" in ct:
        order = ["units", "cvr", "profit", "margin", "cpa", "nat"]
    else:
        order = ["margin", "profit", "cpa", "units", "cvr", "dos", "rating", "ret"]

    ordered = [by_k[k] for k in order if k in by_k]
    return "｜".join(ordered[:5]) if ordered else "指标已对比（待下轮更多数据沉淀）"


def distill_sop_text(ct, fb, delta_txt):
    fb_clean = (fb or "按建议执行").strip()
    if ct.startswith("广告否词·词根"):
        return f"当广泛/自动活动出现跨词低转化词根时，先排除本品核心词与高转化出单词根，再执行「{fb_clean}」→ 复盘验证：{delta_txt}。"
    if ct.startswith("广告否词"):
        return f"高耗0单客搜词及时精准否词止血（实操：{fb_clean}），3–7天后复查同活动是否退出高耗榜单 → 实证：{delta_txt}。"
    if ct.startswith("机会词加投"):
        return f"筛选高转化客搜词精准独立承接并控库存闸门（实操：{fb_clean}），保净利≥10%放量 → 实证：{delta_txt}。"
    if ct.startswith("核心词自然位"):
        return f"核心流量词自然位滑坡时先查库存/购物车/差评诱因，再精准补竞价或TOS加权（实操：{fb_clean}）→ 实证：{delta_txt}。"
    if ct.startswith("库存预警·冗余"):
        return f"高DoS冗余/长仓费链接通过控价促动销或减补货加速周转（实操：{fb_clean}）→ 实证：{delta_txt}。"
    if ct.startswith("库存预警"):
        return f"库存红黄灯严格联动广告节奏与补货周期（实操：{fb_clean}），优先保不超卖/不断货 → 实证：{delta_txt}。"
    if ct.startswith("价格策略"):
        return f"锚定竞品单件价0.8×/0.6×与10%净利底线动态调券/续期/提价（实操：{fb_clean}）→ 实证：{delta_txt}。"
    if ct.startswith("配送费变动"):
        return f"同口径FBA配送费跳涨≥8%且≥0.25时第一时间申诉复测（实操：{fb_clean}）→ 实证：{delta_txt}。"
    if ct.startswith("Listing异常"):
        return f"丢失购物车/有货不可售当即排查跟卖、瑕疵或价格匹配（实操：{fb_clean}）→ 实证：{delta_txt}。"
    if "退货VOC" in ct or ct.startswith("评论变动"):
        return f"退货/评分异动直钻子体VOC与批次品质，配套包材/说明书/借样改进（实操：{fb_clean}）→ 实证：{delta_txt}。"
    return f"围绕净利10%健康线执行单变量动作「{fb_clean}」，T+7复盘验证净利与CPA同步改善 → 实证：{delta_txt}。"


def distill_pitfall_sop(ct, fb, delta_txt):
    fb_clean = (fb or "未填写具体参数").strip()
    if ct.startswith("价格策略") or "冗余" in ct:
        return f"【避坑红线】降价/高额Coupon叠加前必须校验折后净利≥10%与淡季弹性；本案「{fb_clean}」导致恶化（{delta_txt}），严禁盲目加券或裸降价。"
    if ct.startswith("机会词加投") or "达标扩量" in ct:
        return f"【避坑红线】拓词/扩量后3天内必须复查CPC与净利底线；本案「{fb_clean}」后出现利润/销量下滑（{delta_txt}），须及时回调竞价或排查库存/评分诱因。"
    if "VOC" in ct or ct.startswith("评论变动"):
        return f"【避坑红线】质量/差评型恶化不可仅停留在「{fb_clean}」，T+7已恶化（{delta_txt}）→ 必须立即升级采购/开发查批次或限期清仓止血。"
    if ct.startswith("库存预警") or "零库存" in ct:
        return f"【避坑红线】断货或临断阶段广告/库存联动未彻底闭环（「{fb_clean}」），T+7恶化（{delta_txt}）→ 断货必全停在投活动并跟踪在途入库。"
    return f"【避坑红线】执行「{fb_clean}」后T+7指标恶化（{delta_txt}）→ 周会重点复盘是动作方向错误还是外部变量干扰，避免同类误操作复发。"


def evaluate_entry(entry, outcomes, anchor_dt, recalibrate=False):
    st = entry["status"]
    fb = entry.get("feedback", "")
    fb_date = entry["feedback_date"]
    days = (anchor_dt - date.fromisoformat(fb_date)).days
    ct = entry["card_type"]
    is_quality_long = ("VOC" in ct or ct.startswith("评论变动"))

    if st == "❌ 驳回":
        return {
            "grade": "🚫 已驳回/免验真",
            "verdict": "rejected",
            "stage": "REJECTED",
            "tier": "",
            "summary": f"已驳回（{(fb or '无备注')[:55]}）｜静默至 {entry['silence_until']}",
            "delta_text": "",
            "sop": "",
            "eligible_playbook": False,
        }

    if st not in ("✅ 已执行", "🔧 微调执行"):
        return {
            "grade": "⏳ 待T+3验真",
            "verdict": "pending_status",
            "stage": "WAIT",
            "tier": "",
            "summary": f"已有反馈待改状态｜静默至 {entry['silence_until']}",
            "delta_text": "",
            "sop": "",
            "eligible_playbook": False,
        }

    # v3.7 Rule #0: Clearance / Sunset items (`清库存/弃置/停推`) -> NEVER misgrade as operator failure!
    sh_pre, pa_pre = entry["shop_label"], entry["parent_asin"]
    cur_pre = (outcomes["b1"]["snaps"].get((sh_pre, pa_pre)) or {})
    if CLEARANCE_RE.search(fb) or cur_pre.get("is_clearance") or cur_pre.get("mission_stage") in ("清库存", "停推/清仓观察"):
        return {
            "grade": "⚪ 策略观望(非失效)",
            "verdict": "clearance",
            "stage": "HOLD",
            "tier": "",
            "summary": f"[清仓/停推免验真｜反馈{fb_date}] 已标注清库存/停推（{(fb or '清仓状态')[:45]}）｜静默至 {entry['silence_until']}",
            "delta_text": "",
            "sop": "",
            "eligible_playbook": False,
        }

    # v3.7 Rule #0b: Review-bounce follow-up cards close out cleanly once operator writes concrete remediation!
    if ct.startswith("复盘整改"):
        return {
            "grade": "🟢 T+3显著有效" if days < 7 else "🟢 T+7显著有效(已沉淀)",
            "verdict": "reviewed",
            "stage": "T+7" if days >= 7 else "T+3",
            "tier": "",
            "summary": f"[复盘闭环｜反馈{fb_date}] 运营已提交复盘整改结论：{(fb or '')[:70]}",
            "delta_text": f"已提交复盘结论({fb_date})",
            "sop": "",
            "eligible_playbook": False,
        }

    # v3.4 Rule #1: Intentional strategic hold/deferral (e.g. "旺季已过暂不加预算", "暂不调整") -> NEVER misgrade as failure!
    if is_strategic_hold(st, fb):
        tr_hold = get_product_trend(entry.get("product_name", ""), anchor_date=anchor_dt.isoformat(), cache=outcomes.get("trend_cache"))
        return {
            "grade": "⚪ 策略观望(非失效)",
            "verdict": "hold",
            "stage": "HOLD",
            "tier": "",
            "summary": f"[策略观望｜反馈{fb_date}] 运营主动暂缓/观望（{fb[:50]}）｜{tr_hold['badge']}",
            "delta_text": "",
            "sop": "",
            "eligible_playbook": False,
        }

    if days < 3:
        t3_dt = (date.fromisoformat(fb_date) + timedelta(days=3)).isoformat()
        return {
            "grade": "⏳ 待T+3验真",
            "verdict": "waiting",
            "stage": "WAIT",
            "tier": "",
            "summary": f"反馈于 {fb_date}（第{days}天），{t3_dt} 启动T+3验真｜静默至 {entry['silence_until']}",
            "delta_text": "",
            "sop": "",
            "eligible_playbook": False,
        }

    if is_quality_long:
        stage = "T+30" if days >= 30 else ("T+14" if days >= 14 else "T+7观察")
    else:
        stage = "T+7" if days >= 7 else "T+3"

    # Keep finalized T+7 / T+30 verdict immutable; during --recalibrate ONLY re-evaluate non-positive/quality/hold entries
    # so previously proven T+7 winners are NEVER wiped out by later post-holiday downturns!
    final_stages = ("T+30",) if is_quality_long else ("T+7",)
    already_won = entry.get("verified_grade") == "🟢 T+7显著有效(已沉淀)"
    should_keep_locked = (
        entry.get("verified_stage") in final_stages
        and entry.get("verified_grade")
        and (not recalibrate or (already_won and not is_quality_long and not is_strategic_hold(st, fb)))
    )
    if should_keep_locked:
        return {
            "grade": entry["verified_grade"],
            "verdict": entry.get("verified_verdict", "neutral"),
            "stage": entry["verified_stage"],
            "tier": entry.get("playbook_tier", ""),
            "summary": entry.get("verified_summary", ""),
            "delta_text": entry.get("verified_delta_text", ""),
            "sop": entry.get("verified_sop", ""),
            "eligible_playbook": entry["verified_grade"] == "🟢 T+7显著有效(已沉淀)",
        }

    sh = entry["shop_label"]
    pa = entry["parent_asin"]
    obj = entry.get("target_object", "")
    sym, fx = SHOP_FX.get(sh, ("$", 1.0))
    t0 = entry.get("t0_metrics") or {}
    cur = (outcomes["b1"]["snaps"].get((sh, pa)) or {})

    # v3.4 SellerSprite Traffic Trend + Same-Shop Portfolio Median Context
    tr_info = get_product_trend(f"{entry.get('product_name', '')} {cur.get('live_title', '')}", anchor_date=anchor_dt.isoformat(), cache=outcomes.get("trend_cache"))
    base_ds = t0.get("baseline_source_date") or ""
    shop_med = (outcomes.get("shop_medians") or {}).get(base_ds, {}).get(sh, 0.0)
    is_downturn = bool(tr_info["is_downturn"] or shop_med <= -0.15)
    bench_drop = min(shop_med, tr_info["expected_delta_pct"]) if is_downturn else 0.0

    is_store_promo = pa.startswith("店铺促销") or "泛欧促销" in pa
    sk = make_silence_key(sh, pa, ct, obj)
    if is_store_promo:
        still_trig = sk in outcomes["b1"]["trig_promo_keys"]
    elif ct.startswith("广告否词") or ct.startswith("机会词加投"):
        still_trig = (sh, pa, ct) in outcomes["b2_trig_keys"]
    elif ct.startswith("核心词自然位") or ct.startswith("价格策略·竞品锚定"):
        still_trig = (sh, pa, ct) in outcomes["b3_trig_keys"]
    else:
        still_trig = (sh, pa, ct) in outcomes["b1"]["trig_keys"]

    # Special campaign-level check for PPC negation
    camp_id = extract_campaign_id(obj)
    camp_still_bleeding = (camp_id in outcomes["b2_bleed_camp_ids"]) if (camp_id and ct.startswith("广告否词")) else still_trig
    camp_note = ""
    if ct.startswith("广告否词") and camp_id:
        camp_note = "该活动仍在高耗榜" if camp_still_bleeding else "该活动已退出高耗榜✓"

    # Special keyword rank check for Rank Drop cards
    rank_note = ""
    rank_improved = False
    if ct.startswith("核心词自然位"):
        kw = extract_primary_kw(obj)
        mp = SHOP_TO_MP.get(sh, "US")
        ha = cur.get("hero_asin") or t0.get("hero_asin") or ""
        cur_rk = outcomes["ss_ranks"].get((f"{mp}|{ha}", kw)) if (kw and ha) else None
        t0_rk = t0.get("rank_t0")
        if cur_rk and t0_rk:
            if t0_rk >= 999 and cur_rk <= 60:
                rank_improved = True
                rank_note = f"「{kw}」重返#{cur_rk}✓"
            elif t0_rk < 999 and (t0_rk - cur_rk) >= 5:
                rank_improved = True
                rank_note = f"「{kw}」#{t0_rk}→#{cur_rk}(↑{t0_rk-cur_rk}位)✓"
            elif t0_rk < 999:
                rank_note = f"「{kw}」#{t0_rk}→#{cur_rk}"

    # Safe deltas
    t0_pr = t0.get("profit_rate_7d")
    cur_pr = cur.get("profit_rate_7d")
    d_margin_pp = (cur_pr - t0_pr) * 100.0 if (t0_pr is not None and cur_pr is not None) else 0.0

    t0_pf = t0.get("profit_7d")
    cur_pf = cur.get("profit_7d")
    d_profit = (cur_pf - t0_pf) if (t0_pf is not None and cur_pf is not None) else 0.0
    d_profit_usd = d_profit * fx

    t0_cpa = t0.get("cpa_7d")
    cur_cpa = cur.get("cpa_7d")
    d_cpa_pct = ((cur_cpa - t0_cpa) / t0_cpa) if (t0_cpa and t0_cpa > 0 and cur_cpa is not None) else 0.0

    t0_u = t0.get("units_7d")
    cur_u = cur.get("units_7d")
    d_units_pct = ((cur_u - t0_u) / t0_u) if (t0_u and t0_u > 0 and cur_u is not None) else 0.0

    t0_cvr = t0.get("order_cvr_7d")
    cur_cvr = cur.get("order_cvr_7d")
    d_cvr_pp = (cur_cvr - t0_cvr) * 100.0 if (t0_cvr is not None and cur_cvr is not None) else 0.0

    t0_nat = t0.get("nat_share_7d")
    cur_nat = cur.get("nat_share_7d")
    d_nat_pp = (cur_nat - t0_nat) * 100.0 if (t0_nat is not None and cur_nat is not None) else 0.0

    t0_dos = t0.get("dos")
    cur_dos = cur.get("dos")
    d_dos = (cur_dos - t0_dos) if (t0_dos is not None and cur_dos is not None) else 0.0

    t0_tr = t0.get("in_transit")
    cur_tr = cur.get("in_transit")
    d_in_transit = (cur_tr - t0_tr) if (t0_tr is not None and cur_tr is not None) else 0

    t0_rat = t0.get("rating_curr")
    cur_rat = cur.get("rating_curr")
    d_rating = (cur_rat - t0_rat) if (t0_rat and cur_rat) else 0.0

    t0_ret = t0.get("ret_rate_30d")
    cur_ret = cur.get("ret_rate_30d")
    d_ret_pp = (cur_ret - t0_ret) * 100.0 if (t0_ret is not None and cur_ret is not None) else 0.0

    # Deterministic scenario grading
    verdict = "neutral"
    if is_store_promo:
        verdict = "effective" if not still_trig else "improving"
    elif ct.startswith("广告否词"):
        # Behavior-first: prioritize exiting bleed list & CPA efficiency; NEVER penalize solely for seasonal volume drop!
        if ((not camp_still_bleeding) and (d_cpa_pct <= -0.05 or d_margin_pp >= 1.0 or d_profit_usd >= 15)) or (d_cpa_pct <= -0.15 and d_margin_pp >= 0):
            verdict = "effective"
        elif (not camp_still_bleeding) or d_cpa_pct <= -0.08 or d_margin_pp >= 0.5:
            verdict = "improving"
        elif camp_still_bleeding and (
            (is_downturn and d_cpa_pct >= 0.30 and d_margin_pp <= -5.0)
            or ((not is_downturn) and (d_cpa_pct >= 0.15 or d_margin_pp <= -3.0))
        ):
            verdict = "worse"
    elif ct.startswith("机会词加投") or "达标扩量" in ct:
        if (d_units_pct >= 0.10 or d_profit_usd >= 30) and ((cur_pr is not None and cur_pr >= 0.10) or d_margin_pp >= 0):
            verdict = "effective"
        elif d_units_pct >= 0.03 or d_profit_usd > 0 or not still_trig:
            verdict = "improving"
        elif d_profit_usd <= -40 or (cur_pr is not None and cur_pr < 0.08 and d_margin_pp <= -3.0):
            verdict = "worse"
    elif ct in ("基础·整体亏损止血", "基础·低净利(<10%)修复", "基础·最差版位精准控CPA", "基础·站外版位止血"):
        if (
            d_margin_pp >= 2.0
            or (t0_pr is not None and cur_pr is not None and t0_pr < 0 and cur_pr >= 0)
            or (t0_pr is not None and cur_pr is not None and t0_pr < 0.10 and cur_pr >= 0.10)
            or (d_profit_usd >= 40 and d_margin_pp >= 0.5)
            or (d_cpa_pct <= -0.15 and d_margin_pp >= 0.5)
        ):
            verdict = "effective"
        elif d_margin_pp >= 0.5 or d_profit_usd >= 15 or d_cpa_pct <= -0.08 or not still_trig:
            verdict = "improving"
        elif d_margin_pp <= -2.5 or d_profit_usd <= -50:
            verdict = "worse"
    elif ct in ("库存预警·主推断货关停", "基础·零库存在投停投", "Listing异常·丢失购物车", "Listing异常·有货不可售", "配送费变动·申请重测", "库存预警·货件卡收货"):
        if (not still_trig) and (d_margin_pp >= 0 or d_profit_usd >= 0 or (cur_dos is not None and cur_dos > 0)):
            verdict = "effective"
        elif (not still_trig) or d_profit_usd > 0:
            verdict = "improving"
        elif still_trig and (d_profit_usd <= -30 or d_margin_pp <= -2.0):
            verdict = "worse"
    elif ct in ("库存预警·临断禁扩控流", "库存预警·补货下单提醒"):
        if cur_dos is not None and cur_dos == 0:
            verdict = "worse"
        elif (cur_dos is not None and cur_dos > 0) and (d_in_transit > 0 or d_dos >= 5.0) and d_margin_pp >= -2.0:
            verdict = "effective"
        elif (cur_dos is not None and cur_dos > 0) and (d_in_transit >= 0 or not still_trig):
            verdict = "improving"
    elif ct == "库存预警·冗余与长仓费":
        if (d_dos <= -5.0 or d_units_pct >= 0.15) and d_margin_pp >= -3.0:
            verdict = "effective"
        elif d_dos < 0 or d_units_pct > 0 or not still_trig:
            verdict = "improving"
        elif d_dos >= 15.0 and d_units_pct <= -0.15:
            verdict = "worse"
    elif ct.startswith("核心词自然位"):
        if (rank_improved and d_units_pct >= 0) or (d_nat_pp >= 3.0 and d_units_pct >= 0.05) or (d_units_pct >= 0.15 and d_profit_usd >= 0 and d_margin_pp >= 0):
            verdict = "effective"
        elif (not still_trig) or d_nat_pp >= 1.0 or d_units_pct >= 0.05 or d_profit_usd >= 20:
            verdict = "improving"
        elif d_nat_pp <= -5.0 and d_units_pct <= -0.15:
            verdict = "worse"
    elif ct.startswith("价格策略"):
        if (d_profit_usd >= 25 and (cur_pr is None or cur_pr >= 0.10)) or (d_cvr_pp >= 1.5 and (cur_pr is None or cur_pr >= 0.10)) or (d_margin_pp >= 2.0 and d_units_pct >= -0.05):
            verdict = "effective"
        elif d_profit_usd > 0 or d_cvr_pp >= 0.5 or not still_trig:
            verdict = "improving"
        elif (cur_pr is not None and cur_pr < 0.08) or d_profit_usd <= -40:
            verdict = "worse"
    elif "退货VOC" in ct or ct.startswith("评论变动"):
        acute_collapse = (d_rating <= -0.2) or (d_profit_usd <= -200 and d_units_pct <= -0.40) or (d_ret_pp >= 2.5 and d_profit_usd <= -100)
        if acute_collapse:
            verdict = "worse"
        elif (d_rating >= 0.1 or d_ret_pp <= -1.0) and d_margin_pp >= -5.0 and d_profit_usd >= -80:
            verdict = "effective"
        elif days < 14:
            # Long-cycle quality/VOC track: wait for T+14 / T+30 unless acute collapse or early win!
            verdict = "long_watch"
        elif d_rating <= -0.15 or d_ret_pp >= 1.5:
            verdict = "worse"
        elif d_rating >= 0 and d_ret_pp <= 0.2:
            verdict = "improving"

    # v3.7 Calibration: Never mark a strong rank jump (+20 ranks) or strong profit+unit surge as `worse`;
    # and NEVER escalate noisy T+3 (days < 7) into `🔴 无效/恶化(需复盘)` unless acute collapse!
    if verdict == "worse":
        if ct.startswith("核心词自然位") and rank_improved:
            verdict = "improving"
        elif d_profit_usd > 0 and d_units_pct >= 0.15:
            verdict = "improving"
        elif stage == "T+3" and not (d_profit_usd <= -200 and d_units_pct <= -0.40):
            verdict = "neutral"

    # v3.4 SellerSprite Seasonal / Post-Event Downturn Calibration (prevents false "worse" during post-holiday cliffs!)
    seasonal_calibrated = False
    if verdict == "worse" and is_downturn and (not is_quality_long):
        rel_units_pct = d_units_pct - bench_drop
        # If net margin stays healthy (>=10%) AND sales drop is within or better than the shop/category seasonal cliff -> calibrate!
        if (cur_pr is not None and cur_pr >= 0.10) and rel_units_pct >= -0.12:
            verdict = "improving" if rel_units_pct >= 0.05 else "neutral"
            seasonal_calibrated = True

    delta_txt = (
        f"店铺促销已续期闭环✓（当前未重复触发到期预警）"
        if (is_store_promo and not still_trig)
        else ("店铺促销仍在到期队列，请确认续期生效" if is_store_promo else _fmt_delta_parts(sym, t0, cur, ct, camp_note, rank_note))
    )
    if is_downturn and (seasonal_calibrated or verdict in ("worse", "neutral")):
        sh_note = f", 同店中位{shop_med*100:+.0f}%" if shop_med <= -0.10 else ""
        delta_txt += f"｜{tr_info['badge']}{sh_note}"

    # Strict scenario-specific S-tier grading (NO cross-metric inflation, NO profit-dropping S-tier!)
    def _is_s_tier():
        if is_store_promo:
            return False
        if ct.startswith("广告否词"):
            return (not camp_still_bleeding) and d_margin_pp >= -1.0 and (d_cpa_pct <= -0.20 or d_margin_pp >= 3.0 or d_profit_usd >= 80)
        if ct.startswith("机会词加投") or "达标扩量" in ct:
            return d_units_pct >= 0.25 and d_profit_usd >= 50 and (cur_pr is None or cur_pr >= 0.10)
        if ct.startswith("核心词自然位"):
            return rank_improved and d_units_pct >= 0.10 and d_profit_usd >= 0
        if ct in ("库存预警·临断禁扩控流", "库存预警·补货下单提醒"):
            return (cur_dos is not None and cur_dos >= 15) and d_dos >= 10 and d_profit_usd >= 0
        if ct == "库存预警·冗余与长仓费":
            return d_dos <= -15.0 or (d_units_pct >= 0.25 and d_profit_usd >= 0)
        if ct in ("基础·整体亏损止血", "基础·低净利(<10%)修复", "基础·最差版位精准控CPA", "基础·站外版位止血"):
            return d_margin_pp >= 4.0 or (t0_pr is not None and cur_pr is not None and t0_pr < 0 and cur_pr >= 0.05) or d_profit_usd >= 100
        if "退货VOC" in ct or ct.startswith("评论变动"):
            return (d_rating >= 0.2 or d_ret_pp <= -2.0) and d_margin_pp >= -2.0
        if ct.startswith("价格策略"):
            return d_profit_usd >= 80 and (cur_pr is None or cur_pr >= 0.10)
        return (not still_trig) and (d_profit_usd >= 50 or d_margin_pp >= 3.0)

    if verdict == "long_watch":
        grade = "⏳ 长周期质量观察(T+14/T+30)"
        tier = ""
        sop = ""
        eligible = False
    elif verdict == "effective" and stage in ("T+7", "T+14", "T+30", "T+7观察"):
        grade = "🟢 T+7显著有效(已沉淀)"
        tier = "🏆 S级-标杆爆改" if _is_s_tier() else "🟢 A级-显著有效"
        sop = distill_sop_text(ct, fb, delta_txt)
        eligible = True
    elif verdict == "effective" and stage == "T+3":
        grade = "🟢 T+3显著有效"
        tier = ""
        sop = distill_sop_text(ct, fb, delta_txt)
        eligible = False
    elif verdict == "improving":
        grade = "🟡 初步改善(待T+7复核)"
        tier = ""
        sop = ""
        eligible = False
    elif verdict == "worse":
        grade = "🔴 无效/恶化(需复盘)"
        tier = ""
        sop = ""
        eligible = False
    else:
        grade = "⚪ 效果中性/持平"
        tier = ""
        sop = ""
        eligible = False

    cal_tag = "·已做季节/大盘回落校准" if seasonal_calibrated else ""
    summary = f"[{stage}{cal_tag}｜反馈{fb_date}→第{days}天] {delta_txt}"
    if eligible:
        summary += f" → 已沉淀至《{PLAYBOOK_TABLE_NAME}》({tier})"
    return {
        "grade": grade,
        "verdict": verdict,
        "stage": stage,
        "tier": tier,
        "summary": summary,
        "delta_text": delta_txt,
        "sop": sop,
        "eligible_playbook": eligible,
    }


# ============================================================
# FEISHU SCHEMA MIGRATION & PLAYBOOK TABLE SYNC
# ============================================================
def ensure_v33_schema(client, tid, live_recs):
    """Safely normalize `处理状态`, add `反馈日期`/`静默截止日`/`T+3/T+7 复盘数据(前→后)`, upgrade `效果验真评级`."""
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    snap_p = os.path.join(SNAPSHOT_DIR, f"snapshot_verify_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.json")
    json.dump(live_recs, open(snap_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  Saved pre-migration backup snapshot: {snap_p}", flush=True)

    fields = client.api(f"/tables/{tid}/fields?page_size=100")["data"]["items"]
    by_name = {f["field_name"]: f for f in fields}

    # 1. Normalize any stray 处理状态="已执行" -> "✅ 已执行" BEFORE pruning the stray option
    st_f = by_name["处理状态"]
    stray_updates = []
    for r in live_recs:
        if str((r.get("fields") or {}).get("处理状态") or "").strip() == "已执行":
            stray_updates.append({"record_id": r["record_id"], "fields": {"处理状态": "✅ 已执行"}})
    if stray_updates:
        client.batch_update(tid, stray_updates)
        print(f"  Normalized {len(stray_updates)} stray '已执行' rows -> '✅ 已执行'.", flush=True)
    cur_st_opts = [o["name"] for o in ((st_f.get("property") or {}).get("options") or [])]
    if "已执行" in cur_st_opts:
        new_opts = merge_select_options(st_f, STATUS_OPTIONS_CLEAN, drop_names={"已执行"})
        r = client.api(f"/tables/{tid}/fields/{st_f['field_id']}", "PUT", {
            "field_name": "处理状态", "type": 3, "property": {"options": new_opts}
        })
        assert r.get("code") == 0, f"Update 处理状态 failed: {r}"
        print("  Cleaned 处理状态 options -> 4 canonical options.", flush=True)

    # 2. Add 反馈日期 / 静默截止日 / T+3/T+7 复盘数据(前→后) / 主管验收焦点 if absent
    for fname, ftype, fprop in (
        ("反馈日期", 5, {"date_formatter": "yyyy/MM/dd", "auto_fill": False}),
        ("静默截止日", 5, {"date_formatter": "yyyy/MM/dd", "auto_fill": False}),
        ("T+3/T+7 复盘数据(前→后)", 1, None),
        ("主管验收焦点", 3, opts_def(MANAGER_FOCUS_OPTIONS)),
    ):
        if fname not in by_name:
            payload = {"field_name": fname, "type": ftype}
            if fprop:
                payload["property"] = fprop
            r = client.api(f"/tables/{tid}/fields", "POST", payload)
            assert r.get("code") == 0, f"Create field '{fname}' failed: {r}"
            print(f"  Added field: {fname}", flush=True)
        elif fname == "主管验收焦点":
            mf = by_name[fname]
            merged = merge_select_options(mf, MANAGER_FOCUS_OPTIONS)
            if len(merged) != len((mf.get("property") or {}).get("options") or []):
                r = client.api(f"/tables/{tid}/fields/{mf['field_id']}", "PUT", {
                    "field_name": fname, "type": 3, "property": {"options": merged}
                })
                assert r.get("code") == 0, f"Update 主管验收焦点 failed: {r}"

    # 3. Upgrade 次日验真与预警 -> 效果验真评级 (preserving old option IDs temporarily during migration)
    vf_f = by_name.get("效果验真评级") or by_name.get("次日验真与预警")
    if vf_f:
        new_vf_opts = merge_select_options(vf_f, VERIFY_OPTIONS_NEW)
        if vf_f["field_name"] != "效果验真评级" or len(new_vf_opts) != len((vf_f.get("property") or {}).get("options") or []):
            r = client.api(f"/tables/{tid}/fields/{vf_f['field_id']}", "PUT", {
                "field_name": "效果验真评级", "type": 3, "property": {"options": new_vf_opts}
            })
            assert r.get("code") == 0, f"Upgrade 效果验真评级 failed: {r}"
            print(f"  Upgraded field '{vf_f['field_name']}' -> '效果验真评级' (new options merged safely).", flush=True)


def finalize_verify_field_options(client, tid):
    """After all rows have migrated to new option names, prune obsolete legacy options if 0 refs remain."""
    fields = client.api(f"/tables/{tid}/fields?page_size=100")["data"]["items"]
    vf_f = next((f for f in fields if f["field_name"] == "效果验真评级"), None)
    if not vf_f:
        return
    cur_opts = [o["name"] for o in ((vf_f.get("property") or {}).get("options") or [])]
    if not any(o in OBSOLETE_VERIFY_OPTIONS for o in cur_opts):
        return
    recs = client.list_all_records(tid, automatic_fields=False)
    used = {str((r.get("fields") or {}).get("效果验真评级") or "").strip() for r in recs}
    if used & OBSOLETE_VERIFY_OPTIONS:
        print(f"  Skipped pruning obsolete options (still referenced): {used & OBSOLETE_VERIFY_OPTIONS}", flush=True)
        return
    clean_opts = merge_select_options(vf_f, VERIFY_OPTIONS_NEW, drop_names=OBSOLETE_VERIFY_OPTIONS)
    r = client.api(f"/tables/{tid}/fields/{vf_f['field_id']}", "PUT", {
        "field_name": "效果验真评级", "type": 3, "property": {"options": clean_opts}
    })
    if r.get("code") == 0:
        print("  Pruned obsolete legacy verify options cleanly.", flush=True)


def ensure_and_sync_playbook_table(client, playbooks):
    tables = client.api("/tables?page_size=50")["data"]["items"]
    existing_pb = next((t["table_id"] for t in tables if t["name"] == PLAYBOOK_TABLE_NAME), None)

    pb_fields = [
        {"field_name": "沉淀动作标题", "type": 1},
        {"field_name": "沉淀类型", "type": 3, "property": opts_def(PLAYBOOK_TYPE_OPTIONS)},
        {"field_name": "归因纯净度", "type": 3, "property": opts_def(ATTR_PURITY_OPTIONS)},
        {"field_name": "适用场景大类", "type": 3, "property": opts_def([
            ("✂️ 广告否词", 6), ("🔎 机会词加投", 3), ("📉 自然位预警", 5),
            ("📦 库存预警", 1), ("🏷️ 价格/促销", 4), ("⭐ 评论变动", 5), ("📏 配送费重测", 2),
            ("🚨 Listing异常", 6), ("🎯 广告/利润控效", 0), ("🔄 退货VOC", 7), ("🚀 达标扩量", 3),
        ])},
        {"field_name": "细分场景", "type": 1},
        {"field_name": "店铺与产品", "type": 1},
        {"field_name": "执行运营", "type": 3, "property": opts_def([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4)])},
        {"field_name": "验证周期", "type": 3, "property": opts_def([("T+3快验有效", 1), ("T+7深度有效", 3), ("T+3&T+7双达标", 3), ("T+7复盘避坑", 6)])},
        {"field_name": "效果等级", "type": 3, "property": opts_def(PLAYBOOK_TIER_OPTIONS)},
        {"field_name": "触发前症状(T0基线)", "type": 1},
        {"field_name": "运营实操动作(含微调经验)", "type": 1},
        {"field_name": "量化改善成果(T0→复盘)", "type": 1},
        {"field_name": "可复用SOP提炼", "type": 1},
        {"field_name": "反馈日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "验真日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "来源记录ID", "type": 1},
    ]

    if existing_pb:
        assert existing_pb not in PROTECTED_HISTORICAL_TIDS
        pb_tid = existing_pb
        # Safely migrate existing playbook table with new fields/options
        cur_flds = client.api(f"/tables/{pb_tid}/fields?page_size=100")["data"]["items"]
        cur_by_name = {f["field_name"]: f for f in cur_flds}
        for fname, ftype, fprop in (
            ("沉淀类型", 3, opts_def(PLAYBOOK_TYPE_OPTIONS)),
            ("归因纯净度", 3, opts_def(ATTR_PURITY_OPTIONS)),
        ):
            if fname not in cur_by_name:
                r = client.api(f"/tables/{pb_tid}/fields", "POST", {"field_name": fname, "type": ftype, "property": fprop})
                assert r.get("code") == 0, f"Add playbook field '{fname}' failed: {r}"
                print(f"  Added playbook field: {fname}", flush=True)
        for fname, desired in (
            ("效果等级", PLAYBOOK_TIER_OPTIONS),
            ("验证周期", [("T+3快验有效", 1), ("T+7深度有效", 3), ("T+3&T+7双达标", 3), ("T+7复盘避坑", 6)]),
            ("执行运营", [("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4)]),
        ):
            if fname in cur_by_name:
                ef = cur_by_name[fname]
                merged = merge_select_options(ef, desired)
                if len(merged) != len((ef.get("property") or {}).get("options") or []):
                    r = client.api(f"/tables/{pb_tid}/fields/{ef['field_id']}", "PUT", {
                        "field_name": fname, "type": 3, "property": {"options": merged}
                    })
                    assert r.get("code") == 0, f"Update playbook field '{fname}' failed: {r}"
    else:
        cr = client.api("/tables", "POST", {
            "table": {"name": PLAYBOOK_TABLE_NAME, "default_view_name": "🏆 正向有效动作总库", "fields": pb_fields}
        })
        assert cr.get("code") == 0, f"Create playbook table failed: {cr}"
        pb_tid = cr["data"]["table_id"]
        print(f"  Created new Playbook table '{PLAYBOOK_TABLE_NAME}' ({pb_tid}).", flush=True)

    # Idempotent upsert keyed by 来源记录ID + prune stale pitfalls reclassified after seasonal/strategy calibration
    old_pb_recs = client.list_all_records(pb_tid, automatic_fields=False)
    existing_by_src = {}
    existing_type_by_src = {}
    for r in old_pb_recs:
        s_id = str((r.get("fields") or {}).get("来源记录ID") or "").strip()
        if s_id:
            existing_by_src[s_id] = r["record_id"]
            existing_type_by_src[s_id] = str((r.get("fields") or {}).get("沉淀类型") or "").strip()

    cur_src_set = {pb["source_record_id"] for pb in playbooks}
    stale_pitfall_rids = [
        rid for s_id, rid in existing_by_src.items()
        if s_id not in cur_src_set and existing_type_by_src.get(s_id) == "⛔ 反面避坑教训"
    ]
    if stale_pitfall_rids:
        client.batch_delete(pb_tid, stale_pitfall_rids)
        print(f"  Pruned {len(stale_pitfall_rids)} false seasonal/hold pitfall rows from Playbook table.", flush=True)

    new_rows = []
    update_rows = []
    for pb in playbooks:
        payload = {
            "沉淀动作标题": pb["title"],
            "沉淀类型": pb["playbook_type"],
            "归因纯净度": pb["attribution_purity"],
            "适用场景大类": pb["category_group"],
            "细分场景": pb["card_type"],
            "店铺与产品": pb["product_full"],
            "执行运营": pb["owner"],
            "验证周期": pb["verify_cycle"],
            "效果等级": pb["tier"],
            "触发前症状(T0基线)": pb["t0_symptom"],
            "运营实操动作(含微调经验)": pb["operator_action"],
            "量化改善成果(T0→复盘)": pb["delta_text"],
            "可复用SOP提炼": pb["sop"],
            "反馈日期": ymd_to_ms(pb["feedback_date"]),
            "验真日期": ymd_to_ms(pb["verified_date"]),
            "来源记录ID": pb["source_record_id"],
        }
        if pb["source_record_id"] in existing_by_src:
            update_rows.append({"record_id": existing_by_src[pb["source_record_id"]], "fields": {
                "沉淀类型": pb["playbook_type"],
                "归因纯净度": pb["attribution_purity"],
                "可复用SOP提炼": pb["sop"],
                "效果等级": pb["tier"],
                "量化改善成果(T0→复盘)": pb["delta_text"],
            }})
        else:
            new_rows.append(payload)
    if update_rows:
        client.batch_update(pb_tid, update_rows)
    if new_rows:
        client.batch_create(pb_tid, new_rows)
    final_tot = len(existing_by_src) - len(stale_pitfall_rids) + len(new_rows)
    print(f"  Playbook table {pb_tid}: updated={len(update_rows)}, pruned={len(stale_pitfall_rids)}, newly_inserted={len(new_rows)}, total={final_tot}.", flush=True)

    # Configure 4 clean views (Positive Master, S-Tier, Pure-Attribution SOP, Negative Pitfalls)
    flds = client.api(f"/tables/{pb_tid}/fields?page_size=100")["data"]["items"]
    fmap = {f["field_name"]: f for f in flds}
    src_fid = fmap["来源记录ID"]["field_id"]
    tier_f = fmap["效果等级"]
    tier_opts = {o["name"]: o["id"] for o in ((tier_f.get("property") or {}).get("options") or [])}
    pt_f = fmap["沉淀类型"]
    pt_opts = {o["name"]: o["id"] for o in ((pt_f.get("property") or {}).get("options") or [])}
    ap_f = fmap["归因纯净度"]
    ap_opts = {o["name"]: o["id"] for o in ((ap_f.get("property") or {}).get("options") or [])}

    vlist = client.api(f"/tables/{pb_tid}/views?page_size=50")["data"]["items"]
    for v in vlist:
        if v["view_name"] == "🎯 广告与利润提效SOP":
            client.api(f"/tables/{pb_tid}/views/{v['view_id']}", "DELETE")
    vlist = client.api(f"/tables/{pb_tid}/views?page_size=50")["data"]["items"]
    vmap = {v["view_name"]: v["view_id"] for v in vlist}
    view_ids = {}

    def _upsert(vname, prop, vid_override=None):
        vid = vid_override or vmap.get(vname)
        if not vid:
            res = client.api(f"/tables/{pb_tid}/views", "POST", {"view_name": vname, "view_type": "grid"})
            assert res.get("code") == 0, f"Create playbook view '{vname}' failed: {res}"
            vid = res["data"]["view"]["view_id"]
        pr = client.api(f"/tables/{pb_tid}/views/{vid}", "PATCH", {"view_name": vname, "property": prop})
        if pr.get("code") != 0:
            print(f"  WARN patch playbook view '{vname}': {pr.get('code')} {pr.get('msg')}", flush=True)
        return vid

    view_ids["🏆 正向有效动作总库"] = _upsert(
        "🏆 正向有效动作总库",
        {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": pt_f["field_id"], "operator": "is", "value": json.dumps([pt_opts["✅ 正向有效动作"]])},
            ]},
            "hidden_fields": [src_fid],
        },
        vid_override=vlist[0]["view_id"],
    )
    view_ids["⭐ S级标杆改善案例"] = _upsert(
        "⭐ S级标杆改善案例",
        {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": tier_f["field_id"], "operator": "is", "value": json.dumps([tier_opts["🏆 S级-标杆爆改"]])},
            ]},
            "hidden_fields": [src_fid],
        },
    )
    view_ids["🎯 纯归因高信度SOP"] = _upsert(
        "🎯 纯归因高信度SOP",
        {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": pt_f["field_id"], "operator": "is", "value": json.dumps([pt_opts["✅ 正向有效动作"]])},
                {"field_id": ap_f["field_id"], "operator": "is", "value": json.dumps([ap_opts["🎯 单动作纯归因"]])},
            ]},
            "hidden_fields": [src_fid],
        },
    )
    view_ids["⛔ 反面避坑案例(周会复盘)"] = _upsert(
        "⛔ 反面避坑案例(周会复盘)",
        {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": pt_f["field_id"], "operator": "is", "value": json.dumps([pt_opts["⛔ 反面避坑教训"]])},
            ]},
            "hidden_fields": [src_fid],
        },
    )

    client.cfg["v33_playbook_table_id"] = pb_tid
    client.cfg["v33_playbook_views"] = view_ids
    io.open(CONFIG_PATH, "w", encoding="utf-8").write(json.dumps(client.cfg, ensure_ascii=False, indent=2))
    return pb_tid, view_ids


def write_playbook_markdown(anchor_date, grade_counts, playbooks, pb_tid="", focus_counts=None):
    pos_list = [p for p in playbooks if p["playbook_type"] == "✅ 正向有效动作"]
    pit_list = [p for p in playbooks if p["playbook_type"] == "⛔ 反面避坑教训"]
    pure_pos = sum(1 for p in pos_list if p["attribution_purity"].startswith("🎯"))
    lines = [
        f"# 🏆 灵犀运营有效改善动作沉淀库 & 避坑库（更新至 {anchor_date}）",
        "",
        f"> **数据来源**：飞书多维表格 `灵犀每日行动卡台账_v3.3` → 实盘 T+3 / T+7 赛狐 + 卖家精灵复盘验真。",
        f"> **归因防虚胖**：正向有效 **{len(pos_list)}** 条（其中单动作纯归因 **{pure_pos}** 条，同 ASIN 多动作并发 **{len(pos_list)-pure_pos}** 条，严禁重复累加同 ASIN 利润）；反面避坑 **{len(pit_list)}** 条。",
    ]
    if pb_tid:
        lines.append(f"> **飞书直达**：[{PLAYBOOK_TABLE_NAME}]({BASE_URL}?table={pb_tid})")
    lines.extend([
        "",
        "## 一、本次验真与主管验收焦点看板",
        "",
        "| 效果验真评级 | 卡片数 |",
        "|---|---:|",
    ])
    for k, v in sorted(grade_counts.items(), key=lambda x: -x[1]):
        lines.append(f"| {k} | **{v}** |")
    if focus_counts:
        lines.extend(["", "| 主管验收焦点 | 卡片数 |", "|---|---:|"])
        for k, v in sorted(focus_counts.items(), key=lambda x: -x[1]):
            lines.append(f"| {k} | **{v}** |")

    s_list = [p for p in pos_list if p["tier"] == "🏆 S级-标杆爆改"]
    a_list = [p for p in pos_list if p["tier"] != "🏆 S级-标杆爆改"]
    lines.extend([
        "",
        f"## 二、⭐ S级标杆爆改案例（{len(s_list)} 条）",
        "",
    ])
    for i, p in enumerate(s_list, 1):
        lines.extend([
            f"### {i}. {p['title']}（{p['attribution_purity']}）",
            f"- **执行运营**：{p['owner']} ｜ **反馈日期**：{p['feedback_date']} ｜ **验真日期**：{p['verified_date']}",
            f"- **触发症状(T0)**：{p['t0_symptom']}",
            f"- **实操动作**：{p['operator_action']}",
            f"- **量化成果**：**{p['delta_text']}**",
            f"- **可复用 SOP**：{p['sop']}",
            "",
        ])

    lines.extend([
        f"## 三、🟢 A级显著有效动作汇总（{len(a_list)} 条）",
        "",
        "| 产品与店铺 | 细分场景 | 归因纯净度 | 执行运营 | 运营实操 | T0→T+7 量化成果 |",
        "|---|---|---|---|---|---|",
    ])
    for p in a_list:
        op_act = p["operator_action"].replace("\n", " ").replace("|", "/")[:40]
        dt_txt = p["delta_text"].replace("|", "/")[:80]
        lines.append(f"| {p['product_full']} | {p['card_type']} | {p['attribution_purity']} | {p['owner']} | {op_act} | {dt_txt} |")

    lines.extend([
        "",
        f"## 四、⛔ 反面避坑教训（周会必复盘 · {len(pit_list)} 条）",
        "",
        "| 产品与店铺 | 细分场景 | 执行运营 | 运营实操 | T0→T+7 恶化数据 | 避坑红线 |",
        "|---|---|---|---|---|---|",
    ])
    for p in pit_list:
        op_act = p["operator_action"].replace("\n", " ").replace("|", "/")[:38]
        dt_txt = p["delta_text"].replace("|", "/")[:75]
        sop_txt = p["sop"].replace("|", "/")[:85]
        lines.append(f"| {p['product_full']} | {p['card_type']} | {p['owner']} | {op_act} | {dt_txt} | {sop_txt} |")

    io.open(PLAYBOOK_MD_PATH, "w", encoding="utf-8").write("\n".join(lines) + "\n")


# ============================================================
# MAIN ORCHESTRATION
# ============================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Write schema cleanup, ratings & playbooks to Feishu.")
    ap.add_argument("--recalibrate", action="store_true", help="Re-evaluate finalized T+7 entries under updated v3.4 seasonal/VOC rules.")
    ap.add_argument("--anchor-date", default="", help="Override YYYY-MM-DD anchor date (default: today).")
    args = ap.parse_args()

    anchor_date = args.anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    anchor_dt = date.fromisoformat(anchor_date)
    print(f"=== LINGXI v3.3 VERIFIER & PLAYBOOK ENGINE | anchor={anchor_date} | apply={args.apply} ===", flush=True)

    client = FeishuClient()
    tid = client.cfg["v33_table_id"]
    assert tid not in PROTECTED_HISTORICAL_TIDS, "Refusing to touch historical table!"

    live_recs = client.list_all_records(tid, automatic_fields=True)
    print(f"Loaded {len(live_recs)} live records from {tid} (with automatic_fields=true).", flush=True)

    if args.apply:
        ensure_v33_schema(client, tid, live_recs)

    # Load immutable ledger
    if os.path.exists(LEDGER_PATH):
        ledger = json.load(open(LEDGER_PATH, encoding="utf-8"))
    else:
        ledger = {"records": {}}
    lrecs = ledger.setdefault("records", {})

    outcomes = load_latest_outcomes(anchor_date)
    grade_counts = Counter()
    focus_counts = Counter()
    silenced_keys = {}
    record_updates = []
    playbooks = []

    for rec in live_recs:
        rid = rec["record_id"]
        fd = rec.get("fields") or {}
        st = normalize_status(fd.get("处理状态"))
        fb = str(fd.get("运营反馈 / 驳回理由") or "").strip()
        is_actioned = (bool(st) and st != "待处理") or bool(fb)

        if not is_actioned:
            prio_val = str(fd.get("优先级") or "").strip()
            focus_val = "🔴 未处理P0" if prio_val == "🔴 P0-立即止血" else "✅ 无需介入"
            focus_counts[focus_val] += 1
            cur_vf = str(fd.get("效果验真评级") or fd.get("次日验真与预警") or "").strip()
            cur_mf = str(fd.get("主管验收焦点") or "").strip()
            if args.apply and (cur_vf in ("待验真", "") or cur_mf != focus_val):
                record_updates.append({
                    "record_id": rid,
                    "fields": {"效果验真评级": "⏳ 待T+3验真", "主管验收焦点": focus_val},
                })
            continue

        prod_full = str(fd.get("产品与店铺") or "").strip()
        shop_label, prod_name, parent_asin = parse_product_field(prod_full)
        ct = str(fd.get("细分场景") or "").strip()
        obj = str(fd.get("精确对象(活动/子体/货件)") or "").strip()
        ev = str(fd.get("触发证据(数值+阈值)") or "").strip()
        owner = str(fd.get("责任运营") or "").strip()
        push_date = ms_to_ymd(fd.get("推卡日期")) or anchor_date
        mod_date = ms_to_ymd(rec.get("last_modified_time"))
        existing_fb_date = ms_to_ymd(fd.get("反馈日期"))

        entry = lrecs.get(rid)
        if not entry:
            # First time capturing this operator action -> lock immutable feedback_date & T0 baseline!
            if existing_fb_date:
                fb_date = existing_fb_date
            elif mod_date and mod_date >= push_date:
                fb_date = mod_date
            else:
                fb_date = push_date
            s_days = get_silence_days(ct, fb)
            silence_until = (date.fromisoformat(fb_date) + timedelta(days=s_days)).isoformat()
            t0_metrics = extract_t0_metrics(shop_label, parent_asin, push_date, ev)
            entry = {
                "record_id": rid,
                "shop_label": shop_label,
                "parent_asin": parent_asin,
                "product_name": prod_name,
                "product_full": prod_full,
                "owner": owner,
                "card_type": ct,
                "card_family": map_card_category_group(ct),
                "target_object": obj,
                "trigger_evidence": ev,
                "push_date": push_date,
                "feedback_date": fb_date,
                "silence_until": silence_until,
                "status": st,
                "feedback": fb,
                "silence_key": make_silence_key(shop_label, parent_asin, ct, obj),
                "t0_metrics": t0_metrics,
            }
            lrecs[rid] = entry
        else:
            # Update status/feedback only if operator actually changed them; NEVER let our own write-backs reset feedback_date!
            status_newly_acted = (entry.get("status") == "待处理" and st != "待处理")
            fb_newly_filled = (not entry.get("feedback") and bool(fb))
            entry["status"] = st
            entry["feedback"] = fb
            if status_newly_acted or fb_newly_filled:
                new_fb = mod_date if (mod_date and mod_date >= push_date) else anchor_date
                entry["feedback_date"] = new_fb
                if status_newly_acted:
                    entry.pop("verified_stage", None)
            # v3.7: Upgrade silence_until using tiered silence days (never shortens an existing silence!)
            s_days = get_silence_days(ct, entry.get("feedback", ""))
            tiered_until = (date.fromisoformat(entry["feedback_date"]) + timedelta(days=s_days)).isoformat()
            if tiered_until > str(entry.get("silence_until") or ""):
                entry["silence_until"] = tiered_until

        # Register 3-day silence period (strict: anchor_date < feedback_date + 3d)
        if anchor_date < entry["silence_until"]:
            sk = entry["silence_key"]
            silenced_keys[sk] = {
                "record_id": rid,
                "owner": entry["owner"],
                "product_name": entry["product_name"],
                "card_type": entry["card_type"],
                "status": entry["status"],
                "feedback_date": entry["feedback_date"],
                "silence_until": entry["silence_until"],
            }

        # Run T+3 / T+7 / T+14 / T+30 effectiveness verification + anti-perfunctory check
        res = evaluate_entry(entry, outcomes, anchor_dt, recalibrate=args.recalibrate)
        grade_counts[res["grade"]] += 1

        perf = is_perfunctory_feedback(entry["status"], entry["feedback"])
        if res["grade"] == "🔴 无效/恶化(需复盘)":
            focus_val = "🔴 T+7恶化需复盘"
        elif perf:
            focus_val = "⚠️ 敷衍待补动作"
        else:
            focus_val = "✅ 无需介入"
        focus_counts[focus_val] += 1

        summary_txt = res["summary"]
        if perf:
            summary_txt = f"⚠️ 反馈过短(<4字)请补填具体参数｜{summary_txt}"

        if res["stage"] in ("T+7", "T+14", "T+30") and (args.recalibrate or entry.get("verified_stage") != res["stage"]):
            entry["verified_stage"] = res["stage"]
            entry["verified_date"] = anchor_date
            entry["verified_grade"] = res["grade"]
            entry["verified_verdict"] = res["verdict"]
            entry["verified_summary"] = res["summary"]
            entry["verified_delta_text"] = res["delta_text"]
            entry["verified_sop"] = res["sop"]
            entry["playbook_tier"] = res["tier"]
        elif res["stage"] in ("T+3", "HOLD", "T+7观察"):
            entry["verified_stage"] = res["stage"]
            entry["verified_date"] = anchor_date
            entry["verified_grade"] = res["grade"]
            entry["verified_verdict"] = res["verdict"]
            entry["verified_summary"] = res["summary"]
            entry["verified_delta_text"] = res["delta_text"]

        t0_short = (entry.get("trigger_evidence") or "").replace("\n", " ")[:180]
        op_act = f"【{entry['status']}】{entry['feedback'] or '未填具体操作参数(待补)'}"
        if res["eligible_playbook"]:
            playbooks.append({
                "source_record_id": rid,
                "playbook_type": "✅ 正向有效动作",
                "verify_cycle": "T+7深度有效",
                "title": f"[{entry['card_family']}] {entry['product_name']}｜{entry['card_type']}",
                "category_group": entry["card_family"],
                "card_type": entry["card_type"],
                "product_full": entry["product_full"],
                "owner": entry["owner"],
                "tier": res["tier"],
                "t0_symptom": t0_short,
                "operator_action": op_act,
                "delta_text": res["delta_text"],
                "sop": res["sop"],
                "feedback_date": entry["feedback_date"],
                "verified_date": entry.get("verified_date") or anchor_date,
            })
        elif res["grade"] == "🔴 无效/恶化(需复盘)":
            pit_sop = distill_pitfall_sop(entry["card_type"], entry["feedback"], res["delta_text"])
            playbooks.append({
                "source_record_id": rid,
                "playbook_type": "⛔ 反面避坑教训",
                "verify_cycle": "T+7复盘避坑",
                "title": f"[⛔避坑·{entry['card_family']}] {entry['product_name']}｜{entry['card_type']}",
                "category_group": entry["card_family"],
                "card_type": entry["card_type"],
                "product_full": entry["product_full"],
                "owner": entry["owner"],
                "tier": "⛔ 避坑-副作用/无效复盘",
                "t0_symptom": t0_short,
                "operator_action": op_act,
                "delta_text": res["delta_text"],
                "sop": pit_sop,
                "feedback_date": entry["feedback_date"],
                "verified_date": entry.get("verified_date") or anchor_date,
            })

        if args.apply:
            record_updates.append({
                "record_id": rid,
                "fields": {
                    "反馈日期": ymd_to_ms(entry["feedback_date"]),
                    "静默截止日": ymd_to_ms(entry["silence_until"]),
                    "效果验真评级": res["grade"],
                    "T+3/T+7 复盘数据(前→后)": summary_txt,
                    "主管验收焦点": focus_val,
                },
            })

    # Tag Attribution Purity: flag multi-action co-occurring ASINs to prevent double-counting profit!
    asin_type_cnt = Counter((p["product_full"], p["playbook_type"]) for p in playbooks)
    for p in playbooks:
        n_co = asin_type_cnt[(p["product_full"], p["playbook_type"])]
        if n_co >= 2:
            p["attribution_purity"] = "🔀 同ASIN多动作并发(共因)"
            if not p["sop"].startswith("【同ASIN并发"):
                p["sop"] = f"【同ASIN并发×{n_co}，勿重复累加利润】" + p["sop"]
        else:
            p["attribution_purity"] = "🎯 单动作纯归因"

    # Sort playbooks: Positive S-tier -> Positive A-tier -> Negative Pitfalls
    tier_ord = {"🏆 S级-标杆爆改": 0, "🟢 A级-显著有效": 1, "⛔ 避坑-副作用/无效复盘": 2}
    playbooks.sort(key=lambda p: (tier_ord.get(p["tier"], 9), 0 if p["attribution_purity"].startswith("🎯") else 1, p["verified_date"], p["product_full"]))

    # v3.7: Track same-day & prior-day operator completion counts (fixes mid-day duplicate Top-20 re-push!)
    # AND generate Closed-Loop T+7 Deterioration Bounce-Back Review Cards routed directly to each operator!
    yesterday_str = (anchor_dt - timedelta(days=1)).isoformat()
    completed_today_by_owner = Counter()
    completed_yesterday_by_owner = Counter()
    reviewed_recent_parents = set()  # (shop, parent_asin) already reviewed via `复盘整改` within 14d
    for e in lrecs.values():
        if not isinstance(e, dict):
            continue
        ow_e = e.get("owner") or ""
        fbd_e = str(e.get("feedback_date") or "")
        st_e = e.get("status") or ""
        fb_e = str(e.get("feedback") or "").strip()
        if st_e in ("✅ 已执行", "🔧 微调执行", "❌ 驳回") or fb_e:
            if (fbd_e == anchor_date or str(e.get("push_date") or "") == anchor_date) and ow_e:
                completed_today_by_owner[ow_e] += 1
            if fbd_e == yesterday_str and ow_e:
                completed_yesterday_by_owner[ow_e] += 1
            if str(e.get("card_type") or "").startswith("复盘整改") and fbd_e:
                try:
                    if (anchor_dt - date.fromisoformat(fbd_e)).days <= 14:
                        reviewed_recent_parents.add((e.get("shop_label"), e.get("parent_asin")))
                except Exception:
                    pass

    # Build T+7 Deterioration Bounce-Back cards (1 per deteriorated (shop, parent_asin), skipping clearance & already-reviewed!)
    review_bounce_by_parent = {}
    for e in lrecs.values():
        if not isinstance(e, dict):
            continue
        if e.get("verified_grade") != "🔴 无效/恶化(需复盘)":
            continue
        sh_e, pa_e, ow_e = e.get("shop_label") or "", e.get("parent_asin") or "", e.get("owner") or ""
        if not (sh_e and pa_e and ow_e) or (sh_e, pa_e) in reviewed_recent_parents:
            continue
        if CLEARANCE_RE.search(str(e.get("feedback") or "")):
            continue
        snap_e = (outcomes["b1"]["snaps"].get((sh_e, pa_e)) or {})
        if snap_e.get("is_clearance") or snap_e.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        # Only bounce back recent T+7 deteriorations (within 21 days of feedback_date) with real delta text!
        try:
            age_d = (anchor_dt - date.fromisoformat(e.get("feedback_date") or anchor_date)).days
        except Exception:
            age_d = 99
        if age_d < 7 or age_d > 25:
            continue
        dt_txt = str(e.get("verified_delta_text") or e.get("verified_summary") or "").strip()
        if not dt_txt:
            continue
        prev = review_bounce_by_parent.get((sh_e, pa_e))
        if prev is None or str(e.get("feedback_date") or "") > prev["_fb_date"]:
            review_bounce_by_parent[(sh_e, pa_e)] = {
                "_fb_date": str(e.get("feedback_date") or ""),
                "shop_label": sh_e,
                "parent_asin": pa_e,
                "product_name": e.get("product_name") or snap_e.get("short_name") or pa_e,
                "owner": ow_e,
                "priority": "🟡 P1",
                "prio_rank": 2,
                "card_type": "复盘整改·T+7效果恶化复盘",
                "source_batch": "v3.7-T7回流",
                "mission_stage": snap_e.get("mission_stage") or "T+7复盘闭环",
                "gate_summary": snap_e.get("gate_summary") or "",
                "est_impact_usd": max(85.0, abs(float(snap_e.get("profit_7d") or 0)) * 1.2),
                "trigger_evidence": (
                    f"【T+7恶化自动回流】你在 {e.get('feedback_date')} 处理了「{e.get('card_type')}」"
                    f"（原反馈：{str(e.get('feedback') or '无')[:40]}），但 T+7 实测指标未改善反恶化：{dt_txt[:180]}"
                ),
                "target_object": f"原动作回溯：{e.get('card_type')}｜{str(e.get('target_object') or pa_e)[:45]}",
                "single_action": (
                    "请在本卡【运营反馈】栏按 3 项简明复盘（完成后自动关闭恶化提醒，超48h未写升级主管简报）："
                    "①恶化归因（动作力度不足 / 选错词或版位 / 断货或大盘干扰 / 系统误判）；"
                    "②是否撤回原动作或加码；③下一步具体整改动作及预期生效日"
                ),
                "verify_kpi": "48h内提交3点复盘结论并落实二次整改，下个T+7周期净利/核心指标止跌回升",
                "source_deteriorated_record_id": e.get("record_id"),
            }
    review_bounce_cards = []
    for v in review_bounce_by_parent.values():
        v.pop("_fb_date", None)
        review_bounce_cards.append(v)
    review_bounce_cards.sort(key=lambda x: -x["est_impact_usd"])
    json.dump({"anchor_date": anchor_date, "cards": review_bounce_cards}, open(REVIEW_BOUNCE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"  [v3.7 T+7 Bounce-Back] Generated {len(review_bounce_cards)} operator review cards -> {REVIEW_BOUNCE_PATH}", flush=True)

    # Persist local ledger, silence registry, report & Markdown playbook
    ledger["updated_at"] = datetime.now(CST).isoformat()
    json.dump(ledger, open(LEDGER_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    silence_obj = {
        "anchor_date": anchor_date,
        "updated_at": datetime.now(CST).isoformat(),
        "total_silenced_keys": len(silenced_keys),
        "completed_today_by_owner": dict(completed_today_by_owner),
        "completed_yesterday_by_owner": dict(completed_yesterday_by_owner),
        "silenced_keys": silenced_keys,
    }
    json.dump(silence_obj, open(SILENCE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    pos_pbs = [p for p in playbooks if p["playbook_type"] == "✅ 正向有效动作"]
    pit_pbs = [p for p in playbooks if p["playbook_type"] == "⛔ 反面避坑教训"]
    report = {
        "anchor_date": anchor_date,
        "actioned_total": len([v for v in lrecs.values()]),
        "completed_today_by_owner": dict(completed_today_by_owner),
        "completed_yesterday_by_owner": dict(completed_yesterday_by_owner),
        "review_bounce_count": len(review_bounce_cards),
        "silenced_3d_keys": len(silenced_keys),
        "grade_counts": dict(grade_counts),
        "manager_focus_counts": dict(focus_counts),
        "playbook_count": len(pos_pbs),
        "playbook_pure_count": sum(1 for p in pos_pbs if p["attribution_purity"].startswith("🎯")),
        "playbook_multi_action_count": sum(1 for p in pos_pbs if p["attribution_purity"].startswith("🔀")),
        "pitfall_count": len(pit_pbs),
        "s_tier_count": sum(1 for p in pos_pbs if p["tier"].startswith("🏆")),
        "a_tier_count": sum(1 for p in pos_pbs if not p["tier"].startswith("🏆")),
        "ss_cache_date": outcomes["ss_ref_date"],
    }
    rep_dated = os.path.join(DATA_DIR, f"lingxi_v33_verification_report_{anchor_date.replace('-', '')}.json")
    json.dump(report, open(rep_dated, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(report, open(VERIFY_LATEST_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump({"anchor_date": anchor_date, "playbooks": playbooks}, open(PLAYBOOK_JSON_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    pb_tid = client.cfg.get("v33_playbook_table_id", "")
    if args.apply:
        if record_updates:
            client.batch_update(tid, record_updates)
            print(f"  Updated {len(record_updates)} records in {tid} with 反馈日期 / 静默截止日 / 效果验真评级 / T+3·T+7 复盘数据 / 主管验收焦点.", flush=True)
        finalize_verify_field_options(client, tid)
        pb_tid, _ = ensure_and_sync_playbook_table(client, playbooks)

    write_playbook_markdown(anchor_date, grade_counts, playbooks, pb_tid=pb_tid, focus_counts=focus_counts)

    print("\n=== VERIFICATION SUMMARY ===", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    print("\nTop 5 Pure-Attribution Positive Playbooks:", flush=True)
    for p in [x for x in pos_pbs if x["attribution_purity"].startswith("🎯")][:5]:
        print(f"  [{p['tier']}|{p['owner']}] {p['title']} -> {p['delta_text'][:110]}", flush=True)
    print("\nTop 5 Negative Pitfall Cases:", flush=True)
    for p in pit_pbs[:5]:
        print(f"  [{p['owner']}] {p['title']} -> {p['delta_text'][:110]}", flush=True)


if __name__ == "__main__":
    main()
