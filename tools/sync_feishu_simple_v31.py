# -*- coding: utf-8 -*-
"""
Lingxi Feishu Bitable — Ultra-Clean Single-Table Workbench (v3.1 Engine, Minimalist UI)
Target Base: CYgDbspOKaEfw1sha97cXWrOn7e (URL unchanged, historical tables 100% preserved)

Design philosophy:
- As simple & readable as the original 1-table workflow so operators love opening it every morning.
- ONLY 1 active table ("灵犀每日行动卡台账") + 10 visible columns in operator views (fits 1 screen).
- All v3.1 intelligence (Rule 0-8: dynamic Hero #1, promoted-but-OOS child handover, Off-Amazon bleed,
  Volume-Disparity Protection Lock, SBV alert, overall net profit, return-rate spikes, clearance filter,
  GBP/EUR/USD 3-currency purity) distilled into crisp 1-sentence diagnostics & 1-sentence actions.
- Zero enum pollution (14天目标 is plain Text; select fields strictly <= 4-8 options).
- Primary Key Column 1 = 产品与店铺 (locked on horizontal scroll!).

Credentials loaded strictly from ~/.gemini/config/feishu_lingxi.json.
"""

import io
import json
import os
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone, timedelta

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
AUDIT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
BACKUP_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\feishu_backup_before_v31_20261214.json"

# Historical tables (NEVER delete!)
PROTECTED_HISTORICAL_TIDS = {"tbl20oAX4i6bb1n6", "tblX84QR9mFjNbdl"}

# Complex 3 tables created in previous step (safe to remove and replace with 1 clean table)
COMPLEX_TABLES_TO_REMOVE = {
    "01_父ASIN经营主台账_v3.1",
    "02_每日精准行动卡_v3.1",
    "03_退货陡升与VOC品控池",
}

USERS = {
    "林倩芬": "ou_ccc8139103abc1c735c1c915418dabcf",
    "孙子琴": "ou_6b1a65d991a9f6f0edea95717405fc57",
    "肖雨": "ou_c565e7298ef072bd0aeaca7bc4e9180a",
}

CST = timezone(timedelta(hours=8))


def ms_date(yyyy_mm_dd):
    dt = datetime.strptime(yyyy_mm_dd, "%Y-%m-%d").replace(tzinfo=CST)
    return int(dt.timestamp() * 1000)


def cur_sym(currency):
    return {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, "$")


def map_owner(raw_owner, shop_label):
    s = str(raw_owner or "")
    if "林倩芬" in s:
        return "林倩芬", USERS["林倩芬"]
    if "孙子琴" in s:
        return "孙子琴", USERS["孙子琴"]
    if "21-EU" in str(shop_label or "") or "公共" in s or "肖雨" in s:
        return "肖雨(21EU)", USERS["肖雨"]
    return "林倩芬", USERS["林倩芬"]


def fix_campaign_role(name, original_role):
    n = (name or "").lower()
    if any(k in n for k in ["广泛", "broad", "词组", "phrase", "拓词"]):
        return "SP广泛"
    return original_role


def opts(names_colors):
    return {"options": [{"name": n, "color": c} for n, c in names_colors]}


class FeishuClient:
    def __init__(self):
        cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
        self.app_token = cfg["bitable_app_token"]
        tok_res = self._raw(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            "POST",
            {"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]},
        )
        assert tok_res.get("code") == 0, f"Token error: {tok_res}"
        self.token = tok_res["tenant_access_token"]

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
        time.sleep(0.12)
        url = f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.app_token}{path}"
        return self._raw(url, method=method, data=data, token=self.token)

    def list_tables(self):
        res = self.api("/tables?page_size=50")
        assert res.get("code") == 0, f"list_tables failed: {res}"
        return res["data"]["items"]

    def list_fields(self, tid):
        res = self.api(f"/tables/{tid}/fields?page_size=100")
        assert res.get("code") == 0, f"list_fields failed: {res}"
        return res["data"]["items"]

    def list_views(self, tid):
        res = self.api(f"/tables/{tid}/views?page_size=50")
        assert res.get("code") == 0, f"list_views failed: {res}"
        return res["data"]["items"]

    def list_all_records(self, tid):
        out, pt = [], ""
        while True:
            q = f"/tables/{tid}/records?page_size=200" + (f"&page_token={pt}" if pt else "")
            res = self.api(q)
            assert res.get("code") == 0, f"list_records failed: {res}"
            out.extend(res["data"].get("items") or [])
            if not res["data"].get("has_more"):
                break
            pt = res["data"]["page_token"]
        return out

    def batch_create(self, tid, records_fields):
        created = []
        for i in range(0, len(records_fields), 50):
            chunk = [{"fields": f} for f in records_fields[i:i + 50]]
            res = self.api(f"/tables/{tid}/records/batch_create", "POST", {"records": chunk})
            assert res.get("code") == 0, f"batch_create failed: {res}"
            created.extend(res["data"].get("records") or [])
        return created

    def batch_delete(self, tid, record_ids):
        for i in range(0, len(record_ids), 50):
            res = self.api(f"/tables/{tid}/records/batch_delete", "POST", {"records": record_ids[i:i + 50]})
            assert res.get("code") == 0, f"batch_delete failed: {res}"


def field_option_map(fields):
    m = {}
    for f in fields:
        omap = {}
        prop = f.get("property") or {}
        if isinstance(prop, dict) and prop.get("options"):
            for o in prop["options"]:
                omap[o["name"]] = o["id"]
        m[f["field_name"]] = (f["field_id"], f["type"], omap)
    return m


def upsert_view(client, tid, existing_views, view_name, view_type="grid", prop=None):
    vmap = {v["view_name"]: v["view_id"] for v in existing_views}
    if view_name in vmap:
        vid = vmap[view_name]
    else:
        res = client.api(f"/tables/{tid}/views", "POST", {"view_name": view_name, "view_type": view_type})
        assert res.get("code") == 0, f"Create view '{view_name}' failed: {res}"
        vid = res["data"]["view"]["view_id"]
    if prop:
        pres = client.api(f"/tables/{tid}/views/{vid}", "PATCH", {"view_name": view_name, "property": prop})
        if pres.get("code") != 0:
            print(f"  WARN patch view '{view_name}': {pres.get('code')} {pres.get('msg')}", flush=True)
    return vid


def build_concise_row(a, oos_by_parent, camps_by_parent, old_fb_by_key, today_ms):
    """Distill ALL v3.1 rules (Rule 0-8) into 1 crisp, ultra-readable row that an operator finishes in 5 seconds."""
    sh = a["shop_label"]
    pa = a["parent_asin"]
    sym = cur_sym(a["currency"])
    short_name = a["legacy_title"].split(" (B0")[0].strip()
    team, uid = map_owner(a["owner"], sh)

    # Clean 4-level priority badge
    v31p = a["v31_priority"]
    if a["is_clearance_or_paused"]:
        prio = "⚪ 清库存/暂免"
        prio_rank = 4
    elif v31p.startswith("P0-"):
        prio = "🔴 P0-立即止血"
        prio_rank = 1
    elif v31p.startswith("P1-"):
        prio = "🟡 P1-本周修复"
        prio_rank = 2
    else:
        prio = "🟢 P2-稳步扩量"
        prio_rank = 3

    # Column 4: Current true hero child ASIN (fixes Operator Pain #1 & #2 in 1 glance!)
    t1 = a["top3_heroes"][0] if a["top3_heroes"] else {}
    hero_avail = t1.get("available", a["available"])
    hero_dos = t1.get("dos", a["dos"])
    hero_str = a["dynamic_hero_1"]
    if hero_avail == 0:
        hero_str += " (🔴可售0)"
    elif hero_dos < 7 and a["eff_daily"] >= 0.5:
        hero_str += f" (🟠仅剩{hero_avail}件/{hero_dos:.0f}d)"
    elif a["hero_deviated"]:
        hero_str += " (🔄已更新)"

    # Column 6: Concise 1-line diagnosis (same familiar pipe style as before, upgraded with net profit, GBP, return spike!)
    ret_part = f"退{a['ret_rate_30d']*100:.1f}%"
    if a["return_spike_flag"]:
        ret_part = f"🔴近7d退{a['ret_rate_7d']*100:.1f}%↑(30d {a['ret_rate_30d']*100:.1f}%)"
    elif a["return_over_p80"]:
        ret_part = f"⚠30d退{a['ret_rate_30d']*100:.1f}%(红线{a['ret_p80']*100:.1f}%)"

    inv_part = f"可售{a['available']}({a['dos']:.0f}d)"
    if a["in_transit"] > 0:
        inv_part += f"+在途{a['in_transit']}"
    oos_list = oos_by_parent.get((sh, pa), [])
    zero_oos = [x for x in oos_list if x["available"] == 0 and x["ad_cost_7d"] >= 15]
    if zero_oos:
        inv_part = f"🔴{len(zero_oos)}个在投子体零库存 | " + inv_part

    diag = (
        f"[{a['mission_stage']}] 7d销{a['units_7d']}件 | "
        f"净利{sym}{a['profit_7d']:.0f}({a['profit_rate_7d']*100:.1f}%) | "
        f"CPA {sym}{a['cpa_7d']:.2f} vs 毛利{sym}{a['pre_ad_gp']:.2f} | "
        f"自然{a['nat_share_7d']*100:.0f}% | {inv_part} | {a['rating']:.1f}★/{ret_part}"
    )

    # Column 7 & 8: Single highest-ROI surgical action (concrete campaign / concrete child ASIN!) + 14-day plain-text KPI
    c_list = camps_by_parent.get((sh, pa), [])
    off_bleed_c = next((c for c in c_list if c["off_bleed_flag"]), None)
    vol_lock_c = next((c for c in c_list if c["volume_lock_triggered"]), None)
    top_c = max(c_list, key=lambda x: x["curr_7d_total"]["cost"]) if c_list else None

    if a["is_clearance_or_paused"]:
        action = f"【清库存隔离】保持清货回款节奏，不参与常规扩量与广告熔断（7d广告{sym}{a['ad_cost_7d']:.0f}）"
        kpi = "按清货节奏推进，不新增预算"
    elif off_bleed_c:
        oc = off_bleed_c
        off_b = oc["placements_curr_7d"]["Off-Amazon"]
        action = (
            f"【关站外失血】活动「{oc['name']}」站外7d烧{sym}{off_b['cost']:.0f}(占{oc['off_spend_share']*100:.0f}%)仅出{off_b['orders']}单(CPA {sym}{off_b['cpa']:.1f})，"
            f"而PP仅{sym}{oc['placements_curr_7d']['PP']['cpa']:.1f} → 立即将站外策略切为 MINIMIZE_SPEND"
        )
        kpi = "48h内切MINIMIZE_SPEND，站外花费占比压至<5%"
    elif zero_oos:
        z = zero_oos[0]
        ho = f"交接给有货尺码 {z['sibling_handover'][0]}" if z["sibling_handover"] else "待在途入库后重启"
        action = (
            f"【停零库存在投子体】子体 {z['child_asin']} 可售0却仍在{z['active_campaign_count']}个活动7d烧{sym}{z['ad_cost_7d']:.0f}"
            f"（如「{z['sample_campaigns'][0][:22]}」）→ 立即暂停该子体广告并{ho}"
        )
        kpi = f"48h内零库存子体 {z['child_asin']} 广告花费归0"
    elif a["overall_loss_flag"]:
        if a["mission_stage"] == "新品冷启动":
            action = (
                f"【新品控损+防断货】7d整体净亏{sym}{a['profit_7d']:.0f}(-11%)且主推仅剩{hero_avail}件 → "
                f"快递入库前先压低自动/广泛出价控损不断货，关掉高点击0单词"
            )
            kpi = "快递入库前不断货，周亏收窄至≤$80"
        else:
            action = (
                f"【整体亏损止血】7d仅销{a['units_7d']}件却烧广{sym}{a['ad_cost_7d']:.0f}(TACOS {a['tacos_7d']*100:.0f}%)，净亏{sym}{a['profit_7d']:.0f} → "
                f"立即暂停高ACOS活动或转入清库存止损"
            )
            kpi = "7日内TACOS压至<25%或停投止损，净利转正"
    elif a["hero_oos_lock"]:
        action = (
            f"【断货控速锁死】{a['hero_oos_reason']} → 严禁加预算/提价扩量；在途({a['in_transit']})入库前小幅降Bid稳住不断货"
        )
        kpi = "在途入库前不断货，不新增无效广告费"
    elif a["return_spike_flag"]:
        action = (
            f"【退货陡升查VOC】近7d退货率飙至{a['ret_rate_7d']*100:.1f}%({a['ret_7d']}件，30d仅{a['ret_rate_30d']*100:.1f}%，超P80红线{a['ret_p80']*100:.1f}%) → "
            f"立即去后台VOC导出近14日退因，先排查问题子体/批次再动广告"
        )
        kpi = f"48h内定位VOC主因，14日退货率回落至≤{a['ret_p80']*100:.1f}%"
    elif top_c and top_c["curr_7d_total"]["cpa"] > a["pre_ad_gp"] * 1.15 and top_c["curr_7d_total"]["clicks"] >= 25:
        tc = top_c
        tot = tc["curr_7d_total"]
        role = fix_campaign_role(tc["name"], tc["role"])
        lock_tip = "（⚠️量级防误杀：次位版位样本过小，严禁盲目切流压死主版位）" if tc["volume_lock_triggered"] else ""
        action = (
            f"【活动精准控CPA】[{role}]「{tc['name']}」7d花{sym}{tot['cost']:.0f}(利用率{tot['budget_util']*100:.0f}%)、CPA {sym}{tot['cpa']:.2f}>毛利{sym}{a['pre_ad_gp']:.2f} → "
            f"小幅下调主耗费版位({tc['primary_placement']})出价10%-15%并否掉高点击0单词{lock_tip}"
        )
        kpi = f"14日内该活动CPA压降至≤{sym}{a['pre_ad_gp']:.2f}"
    elif a["sb_alert"]:
        action = (
            f"【SBV独立止血】SP大盘健康，但SBV视频广告7d花{sym}{a['ad_cost_sbv']:.0f}、ACOS高达{a['acos_sbv']*100:.0f}% → "
            f"拆出该款低效SBV活动单独降Bid 20%或关停低效词"
        )
        kpi = "14日内SBV ACOS压降至≤35%"
    elif a["low_margin_flag"] or a["purity_alert"]:
        pur_txt = f"、直接归因纯度仅{a['direct_purity']*100:.0f}%" if a["purity_alert"] else ""
        action = (
            f"【低利/归因修复】整体净利率仅{a['profit_rate_7d']*100:.1f}%{pur_txt} → "
            f"收口泛流量广撒网词，把预算聚焦在动态主推 {a['dynamic_hero_1']}"
        )
        kpi = "14日内整体净利率提至≥8%，直接归因纯度≥50%"
    elif a["v31_priority"] == "P0-单单广告止血":
        action = (
            f"【单单止血】7d CPA {sym}{a['cpa_7d']:.2f}>毛利{sym}{a['pre_ad_gp']:.2f} → "
            f"排查花费最高活动的高点击0单词精准否词，底Bid下调10%-15%"
        )
        kpi = f"14日内CPA压降至≤{sym}{a['pre_ad_gp']:.2f}"
    elif a["return_over_p80"] or a["low_rating_flag"]:
        old_clue = old_fb_by_key.get((sh, pa), "")
        clue_tip = f"（上轮已定位:{old_clue[:28]}）" if old_clue else ""
        action = (
            f"【品控/星级维护】{a['rating']:.1f}★ / 30d退{a['ret_rate_30d']*100:.1f}%{clue_tip} → "
            f"核查后台VOC退因，优先改主图尺码对照/防误导或排查问题批次，暂不盲目加广告"
        )
        kpi = "14日内完成主图/批次复核，退货率环比下降≥2pp"
    elif top_c:
        tc = top_c
        tot = tc["curr_7d_total"]
        role = fix_campaign_role(tc["name"], tc["role"])
        if tot["budget_util"] >= 0.80:
            action = (
                f"【达标扩量】[{role}]「{tc['name']}」预算利用率{tot['budget_util']*100:.0f}%≥80%且CPA {sym}{tot['cpa']:.2f}达标 → "
                f"日预算小步+20%(至{sym}{tc['budget']*1.2:.0f})，保持单变量放量"
            )
            kpi = f"7日订单+15%，保持CPA≤{sym}{a['pre_ad_gp']:.2f}"
        else:
            lock_tip = "（⚠️防误杀锁：次位版位样本少不切流）" if tc["volume_lock_triggered"] else ""
            action = (
                f"【花不满改调价】[{role}]「{tc['name']}」预算利用率仅{tot['budget_util']*100:.0f}%<70% → "
                f"不提预算，小幅提{tc['primary_placement']}加价(+10%)或扩精准词拿量{lock_tip}"
            )
            kpi = f"预算利用率提至≥75%，保持CPA≤{sym}{a['pre_ad_gp']:.2f}"
    else:
        action = f"【稳态扩量】三门全绿且净利率{a['profit_rate_7d']*100:.1f}% → 预算利用率≥80%的活动小步+20%预算，<70%则拓精准词"
        kpi = f"14日销量稳增+15%，保持三门全绿"

    # Keep operator's historical note gently as reference only if clearance or VOC clue, else leave feedback blank for today!
    row = {
        "产品与店铺": f"{sh}｜{short_name}｜{pa}",
        "责任运营": team,
        "优先级": prio,
        "当前真实主推": hero_str,
        "7日净利": a["profit_7d"],
        "核心诊断(一句看懂)": diag,
        "今日建议动作(精确到活动/子体)": action,
        "14天目标": kpi,
        "处理状态": "⚪ 清仓暂免" if a["is_clearance_or_paused"] else "待处理",
        "运营反馈 / 驳回理由": "",
        "推卡日期": today_ms,
        "次日验真与预警": "⏳ 暂免观察" if a["is_clearance_or_paused"] else "待验真",
        "提醒人": [{"id": uid}],
    }
    return (prio_rank, a["profit_7d"] if a["profit_7d"] < 0 else -a["ad_cost_7d"]), row


def main():
    client = FeishuClient()
    print("=== SIMPLIFYING FEISHU BITABLE TO ULTRA-CLEAN 1-TABLE WORKBENCH ===", flush=True)

    # 1) Rename App cleanly
    r_app = client.api("", "PUT", {"name": "灵犀每日行动卡台账"})
    print("App name:", r_app.get("code"), (r_app.get("data") or {}).get("app", {}).get("name"), flush=True)

    # 2) Remove ONLY the 3 complex tables created earlier (NEVER touch historical tables!)
    tables = client.list_tables()
    existing_simple_tid = None
    for t in tables:
        tid, tname = t["table_id"], t["name"]
        if tid in PROTECTED_HISTORICAL_TIDS:
            print(f"  Preserved historical table: {tname} ({tid})", flush=True)
            continue
        if tname in COMPLEX_TABLES_TO_REMOVE:
            dr = client.api(f"/tables/{tid}", "DELETE")
            print(f"  Removed complex table '{tname}' ({tid}) -> code={dr.get('code')}", flush=True)
        elif tname == "灵犀每日行动卡台账":
            existing_simple_tid = tid

    # 3) Create (or refresh) the ONE ultra-clean active table: 灵犀每日行动卡台账 (ONLY 13 fields total, 9-10 visible to ops!)
    fields_def = [
        {"field_name": "产品与店铺", "type": 1},  # Primary Key (Column 1 locked on horizontal scroll!)
        {"field_name": "责任运营", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2)])},
        {"field_name": "优先级", "type": 3, "property": opts([
            ("🔴 P0-立即止血", 6), ("🟡 P1-本周修复", 1), ("🟢 P2-稳步扩量", 3), ("⚪ 清库存/暂免", 7),
        ])},
        {"field_name": "当前真实主推", "type": 1},
        {"field_name": "7日净利", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "核心诊断(一句看懂)", "type": 1},
        {"field_name": "今日建议动作(精确到活动/子体)", "type": 1},
        {"field_name": "14天目标", "type": 1},  # Pure Text: ZERO enum pollution!
        {"field_name": "处理状态", "type": 3, "property": opts([
            ("待处理", 1), ("✅ 已执行", 3), ("🔧 微调执行", 0), ("❌ 驳回", 6), ("⚪ 清仓暂免", 7),
        ])},
        {"field_name": "运营反馈 / 驳回理由", "type": 1},
        {"field_name": "推卡日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "次日验真与预警", "type": 3, "property": opts([
            ("待验真", 7), ("✅ 验真通过", 3), ("🔴 未执行(主管复核)", 6), ("⏳ 暂免观察", 0),
        ])},
        {"field_name": "提醒人", "type": 11, "property": {"multiple": False}},
    ]

    if existing_simple_tid:
        tid = existing_simple_tid
        old_recs = client.list_all_records(tid)
        if old_recs:
            client.batch_delete(tid, [r["record_id"] for r in old_recs])
        print(f"  Reusing clean table '{tid}'", flush=True)
    else:
        cr = client.api(
            "/tables",
            "POST",
            {"table": {"name": "灵犀每日行动卡台账", "default_view_name": "📋 全部56款(按紧急度)", "fields": fields_def}},
        )
        assert cr.get("code") == 0, f"Create clean table failed: {cr}"
        tid = cr["data"]["table_id"]
        print(f"  Created ultra-clean table '灵犀每日行动卡台账' -> {tid}", flush=True)

    # 4) Build & write all 56 concise rows sorted P0 -> P1 -> P2 -> Clearance
    audit = json.load(open(AUDIT_JSON, encoding="utf-8"))
    bkp = json.load(open(BACKUP_JSON, encoding="utf-8"))
    old_fb_by_key = {}
    for r in bkp["tables"][0]["records"]:
        fd = r.get("fields") or {}
        pa = str(fd.get("父ASIN") or "").strip()
        sh = str(fd.get("店铺") or "").strip()
        fb = str(fd.get("运营执行明细或驳回理由") or "").strip()
        if pa and fb:
            old_fb_by_key[(sh, pa)] = fb

    oos_by_parent = defaultdict(list)
    for x in audit["promoted_oos_radar"]:
        oos_by_parent[(x["shop_label"], x["parent_asin"])].append(x)
    camps_by_parent = defaultdict(list)
    for c in audit["campaign_diagnostics"]:
        camps_by_parent[(c["shop_label"], c["parent_asin"])].append(c)

    today_ms = ms_date("2026-12-14")
    built = [build_concise_row(a, oos_by_parent, camps_by_parent, old_fb_by_key, today_ms) for a in audit["asins"]]
    built.sort(key=lambda z: z[0])
    rows_payload = [z[1] for z in built]

    created = client.batch_create(tid, rows_payload)
    print(f"  Populated {len(created)} concise rows into '灵犀每日行动卡台账'.", flush=True)

    # 5) Configure the 5 familiar, ultra-clean views (hiding backend columns in operator tabs so ONLY 9-10 cols show!)
    fmap = field_option_map(client.list_fields(tid))
    vlist = client.list_views(tid)
    op_id, _, op_opts = fmap["责任运营"]
    pr_id, _, pr_opts = fmap["优先级"]
    st_id, _, st_opts = fmap["处理状态"]
    vf_id, _, vf_opts = fmap["次日验真与预警"]

    hide_for_ops = [fmap["推卡日期"][0], fmap["次日验真与预警"][0], fmap["提醒人"][0]]

    # Hide Remind/Date on default view too for max cleanliness
    def_vid = vlist[0]["view_id"]
    client.api(f"/tables/{tid}/views/{def_vid}", "PATCH", {
        "view_name": "📋 全部56款(按紧急度)",
        "property": {"hidden_fields": [fmap["提醒人"][0]]},
    })

    # Operator Daily Todo views: ONLY 待处理 + non-clearance (super clean 10-col focus!)
    for vname, owner_val in (
        ("📌 林倩芬今日待办", "林倩芬"),
        ("📌 孙子琴今日待办", "孙子琴"),
        ("📌 肖雨今日待办(21EU)", "肖雨(21EU)"),
    ):
        upsert_view(client, tid, vlist, vname, "grid", {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": op_id, "operator": "is", "value": json.dumps([op_opts[owner_val]])},
                {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
                {"field_id": pr_id, "operator": "isNot", "value": json.dumps([pr_opts["⚪ 清库存/暂免"]])},
            ]},
            "hidden_fields": hide_for_ops,
        })

    # Manager Red-Alert View (FIXED: P0 urgent OR Rejected OR Failed Verification!)
    upsert_view(client, tid, vlist, "🚨 主管验收红榜（宋萧帆）", "grid", {
        "filter_info": {"conjunction": "or", "conditions": [
            {"field_id": pr_id, "operator": "is", "value": json.dumps([pr_opts["🔴 P0-立即止血"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["❌ 驳回"]])},
            {"field_id": vf_id, "operator": "is", "value": json.dumps([vf_opts["🔴 未执行(主管复核)"]])},
        ]},
        "hidden_fields": [fmap["提醒人"][0]],
    })

    # Clearance isolation tab
    upsert_view(client, tid, vlist, "⚪ 清库存暂免(7款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": pr_id, "operator": "is", "value": json.dumps([pr_opts["⚪ 清库存/暂免"]])}
        ]},
        "hidden_fields": hide_for_ops,
    })

    # 6) Verify live final state & print per-operator actionable counts
    final_tables = client.list_tables()
    out = []
    for t in final_tables:
        flds = client.list_fields(t["table_id"])
        vws = client.list_views(t["table_id"])
        recs = client.list_all_records(t["table_id"])
        out.append({
            "table": t["name"], "id": t["table_id"],
            "primary_key": next((f["field_name"] for f in flds if f.get("is_primary")), "?"),
            "fields": len(flds), "records": len(recs),
            "views": [v["view_name"] for v in vws],
        })
    print("\nFINAL_TABLES_STATE:", json.dumps(out, ensure_ascii=False, indent=2), flush=True)

    # Count actionable rows per operator (non-clearance)
    from collections import Counter
    todo_by_op = Counter()
    prio_cnt = Counter()
    for _, r in built:
        prio_cnt[r["优先级"]] += 1
        if r["处理状态"] == "待处理":
            todo_by_op[r["责任运营"]] += 1
    print("PRIO_DIST:", dict(prio_cnt), flush=True)
    print("TODO_BY_OP (non-clearance):", dict(todo_by_op), flush=True)
    print("=== SIMPLIFICATION COMPLETE ===", flush=True)


if __name__ == "__main__":
    main()
