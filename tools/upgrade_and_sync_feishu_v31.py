# -*- coding: utf-8 -*-
"""
Lingxi Feishu Bitable Option-A Lossless Upgrade & v3.1 Live Sync Tool
Target Base: CYgDbspOKaEfw1sha97cXWrOn7e (URL unchanged, 100% historical feedback preserved)

What this script executes safely & idempotently:
1. Renames Base to "灵犀运营中台 · 每日行动卡与全景控制塔 v3.1".
2. Cleans legacy table (tbl20oAX4i6bb1n6):
   - Deletes ONLY verified empty non-ASIN dirty rows (4 rows).
   - Prunes ONLY unused polluted options on "14天可证伪目标KPI" (preserves 100% of existing cell values).
   - Fixes "主管验收红榜（宋萧帆）" filter to catch rejections & red alerts.
   - Renames legacy tables cleanly to 04_v2首轮反馈留存(2026-12-11) & 05_历史行动卡归档(2026-12-10).
3. Builds & populates 3 structured v3.1 tables with proper Primary Keys, User fields, DuplexLinks,
   numeric/percent/date columns, and fixed-enum SingleSelect/MultiSelect fields (zero enum pollution):
   - 01_父ASIN经营主台账_v3.1 (56 parent ASINs, strict USD/EUR/GBP separation)
   - 02_每日精准行动卡_v3.1 (high-value atomic action cards: OOS child handover, 4-placement/Off-Amazon, overall loss/SB, VOC spikes; zero clearance spam)
   - 03_退货陡升与VOC品控池 (29 high-risk ASINs, inheriting all prior operator VOC notes)
4. Creates clean role-filtered Grid & Kanban views across all 3 v3.1 tables.

Credentials are loaded strictly from ~/.gemini/config/feishu_lingxi.json. NEVER hardcodes secrets.
"""

import io
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
AUDIT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
BACKUP_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\feishu_backup_before_v31_20261214.json"

LEGACY_MAIN_TID = "tbl20oAX4i6bb1n6"
LEGACY_ARCH_TID = "tblX84QR9mFjNbdl"

# Verified Feishu open_ids discovered directly from Bitable automatic_fields
USERS = {
    "林倩芬": "ou_ccc8139103abc1c735c1c915418dabcf",
    "孙子琴": "ou_6b1a65d991a9f6f0edea95717405fc57",
    "肖雨": "ou_c565e7298ef072bd0aeaca7bc4e9180a",
    "宋萧帆": "ou_68cb34914ccf28fe63c53fa6e61a541d",
}

CST = timezone(timedelta(hours=8))


def ms_date(yyyy_mm_dd):
    dt = datetime.strptime(yyyy_mm_dd, "%Y-%m-%d").replace(tzinfo=CST)
    return int(dt.timestamp() * 1000)


def map_owner(raw_owner, shop_label):
    s = str(raw_owner or "")
    if "林倩芬" in s:
        return "林倩芬", USERS["林倩芬"]
    if "孙子琴" in s:
        return "孙子琴", USERS["孙子琴"]
    if "21-EU" in str(shop_label or "") or "公共" in s or "肖雨" in s:
        return "肖雨(21EU)", USERS["肖雨"]
    return "林倩芬", USERS["林倩芬"]


def cur_sym(currency):
    return {"$": "$", "USD": "$", "EUR": "€", "GBP": "£"}.get(currency, "$")


def fix_campaign_role(name, original_role):
    """Apply micro-fix #1: prioritize 广泛/词组 ahead of 四黄."""
    n = (name or "").lower()
    if any(k in n for k in ["广泛", "broad", "词组", "phrase", "拓词"]):
        return "SP广泛"
    return original_role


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
        time.sleep(0.12)  # gentle pacing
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

    def batch_create_records(self, tid, records_fields):
        created = []
        for i in range(0, len(records_fields), 50):
            chunk = [{"fields": f} for f in records_fields[i:i + 50]]
            res = self.api(f"/tables/{tid}/records/batch_create", "POST", {"records": chunk})
            assert res.get("code") == 0, f"batch_create failed on {tid}: {res}"
            created.extend(res["data"].get("records") or [])
        return created

    def batch_delete_records(self, tid, record_ids):
        if not record_ids:
            return
        for i in range(0, len(record_ids), 50):
            res = self.api(f"/tables/{tid}/records/batch_delete", "POST", {"records": record_ids[i:i + 50]})
            assert res.get("code") == 0, f"batch_delete failed on {tid}: {res}"


def opts(names_colors):
    return {"options": [{"name": n, "color": c} for n, c in names_colors]}


def field_option_map(fields):
    """Map field_name -> (field_id, field_type, {option_name: option_id})."""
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
        if res.get("code") != 0:
            print(f"  WARN create view '{view_name}' failed: {res.get('code')} {res.get('msg')}", flush=True)
            return None
        vid = res["data"]["view"]["view_id"]
    if prop:
        pres = client.api(f"/tables/{tid}/views/{vid}", "PATCH", {"view_name": view_name, "property": prop})
        if pres.get("code") != 0:
            print(f"  WARN patch view '{view_name}' prop failed: {pres.get('code')} {pres.get('msg')}", flush=True)
    return vid


def step1_clean_legacy(client):
    print("[1/5] Renaming App & cleaning legacy table losslessly...", flush=True)
    # Rename Base App (same URL, upgraded title)
    r_app = client.api("", "PUT", {"name": "灵犀运营中台 · 每日行动卡与全景控制塔 v3.1"})
    print("  App rename:", r_app.get("code"), (r_app.get("data") or {}).get("app", {}).get("name"), flush=True)

    # Clean ONLY verified empty non-ASIN dirty rows in LEGACY_MAIN_TID
    legacy_recs = client.list_all_records(LEGACY_MAIN_TID)
    dirty_ids = []
    used_kpi_opts = set()
    for r in legacy_recs:
        fd = r.get("fields") or {}
        pasin = str(fd.get("父ASIN") or "").strip()
        fb = str(fd.get("运营执行明细或驳回理由") or "").strip()
        if not pasin and not fb:
            dirty_ids.append(r["record_id"])
        else:
            kval = fd.get("14天可证伪目标KPI")
            if isinstance(kval, list):
                for x in kval:
                    used_kpi_opts.add(str(x))
    if dirty_ids:
        client.batch_delete_records(LEGACY_MAIN_TID, dirty_ids)
        print(f"  Deleted {len(dirty_ids)} blank dirty rows from legacy table (0 ASIN rows touched).", flush=True)
    else:
        print("  Legacy table already has 0 blank dirty rows.", flush=True)

    # Prune ONLY unused polluted options on 14天可证伪目标KPI (preserving 100% of active cell values)
    legacy_fields = client.list_fields(LEGACY_MAIN_TID)
    fmap = field_option_map(legacy_fields)
    for f in legacy_fields:
        if f["field_name"] == "14天可证伪目标KPI":
            all_opts = (f.get("property") or {}).get("options") or []
            kept = [o for o in all_opts if o["name"] in used_kpi_opts]
            if len(kept) < len(all_opts) and len(kept) > 0:
                upd = client.api(
                    f"/tables/{LEGACY_MAIN_TID}/fields/{f['field_id']}",
                    "PUT",
                    {"field_name": f["field_name"], "type": f["type"], "property": {"options": kept}},
                )
                print(f"  Pruned unused KPI options: {len(all_opts)} -> {len(kept)} (code={upd.get('code')})", flush=True)

    # Fix legacy '主管验收红榜（宋萧帆）' filter so rejections & red alerts are visible too!
    l_views = client.list_views(LEGACY_MAIN_TID)
    st_id, _, st_opts = fmap["处理状态"]
    al_id, _, al_opts = fmap["主管复核预警"]
    for v in l_views:
        if "主管验收红榜" in v["view_name"]:
            red_conds = [
                {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["驳回"]])},
                {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
                {"field_id": al_id, "operator": "isNot", "value": json.dumps([al_opts["正常"]])},
            ]
            pres = client.api(
                f"/tables/{LEGACY_MAIN_TID}/views/{v['view_id']}",
                "PATCH",
                {"property": {"filter_info": {"conjunction": "or", "conditions": red_conds}}},
            )
            print(f"  Fixed legacy manager red-alert view filter (code={pres.get('code')})", flush=True)

    # Rename legacy tables cleanly so historical 12-11 & 12-10 records stay 100% preserved
    for tid, new_name in (
        (LEGACY_MAIN_TID, "04_v2首轮反馈留存(2026-12-11)"),
        (LEGACY_ARCH_TID, "05_历史行动卡归档(2026-12-10)"),
    ):
        rn = client.api(f"/tables/{tid}", "PATCH", {"name": new_name})
        print(f"  Renamed {tid} -> {new_name} (code={rn.get('code')})", flush=True)


def build_or_get_table(client, existing_by_name, name, default_view_name, fields_def):
    if name in existing_by_name:
        tid = existing_by_name[name]
        print(f"  Table '{name}' already exists ({tid}); clearing records for clean idempotent refresh...", flush=True)
        old_recs = client.list_all_records(tid)
        if old_recs:
            client.batch_delete_records(tid, [r["record_id"] for r in old_recs])
        return tid
    res = client.api(
        "/tables",
        "POST",
        {"table": {"name": name, "default_view_name": default_view_name, "fields": fields_def}},
    )
    if res.get("code") == 0:
        tid = res["data"]["table_id"]
        print(f"  Created table '{name}' -> {tid}", flush=True)
        return tid
    print(f"  Bulk create returned {res.get('code')} ({res.get('msg')}); creating '{name}' field-by-field...", flush=True)
    res0 = client.api(
        "/tables",
        "POST",
        {"table": {"name": name, "default_view_name": default_view_name, "fields": [fields_def[0]]}},
    )
    assert res0.get("code") == 0, f"Create primary table '{name}' failed: {res0}"
    tid = res0["data"]["table_id"]
    for fdef in fields_def[1:]:
        fr = client.api(f"/tables/{tid}/fields", "POST", fdef)
        if fr.get("code") != 0:
            fdef_min = {"field_name": fdef["field_name"], "type": fdef["type"]}
            if fdef["type"] in (3, 4, 21) and "property" in fdef:
                fdef_min["property"] = fdef["property"]
            fr2 = client.api(f"/tables/{tid}/fields", "POST", fdef_min)
            assert fr2.get("code") == 0, f"Add field {fdef['field_name']} failed: {fr} / {fr2}"
            print(f"    Added field '{fdef['field_name']}' with default property (orig err: {fr.get('code')})", flush=True)
    print(f"  Created table '{name}' (field-by-field) -> {tid}", flush=True)
    return tid


def step2_create_v31_tables(client):
    print("[2/5] Creating structured v3.1 tables (Primary Key + Numeric/Date/User/DuplexLink)...", flush=True)
    existing_by_name = {t["name"]: t["table_id"] for t in client.list_tables()}

    # --- TABLE 1: 01_父ASIN经营主台账_v3.1 ---
    t1_fields = [
        {"field_name": "链接主标识", "type": 1},  # Primary Key (Column 1 locked!)
        {"field_name": "店铺", "type": 3, "property": opts([
            ("48-US", 0), ("28-US", 1), ("29-US", 2),
            ("21-EU-DE", 3), ("21-EU-UK", 4), ("21-EU-FR", 5), ("21-EU-ES", 6), ("21-EU-IT", 7),
        ])},
        {"field_name": "币种", "type": 3, "property": opts([("USD", 0), ("EUR", 3), ("GBP", 5)])},
        {"field_name": "责任人", "type": 11, "property": {"multiple": False}},
        {"field_name": "责任团队", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2)])},
        {"field_name": "父ASIN", "type": 1},
        {"field_name": "使命阶段(Rule0)", "type": 3, "property": opts([
            ("爆款主推", 2), ("增长款", 0), ("稳定现金牛", 3), ("长尾利润款", 4),
            ("新品冷启动", 1), ("节日脉冲款", 5), ("衰退老品", 6), ("清库存", 7),
        ])},
        {"field_name": "v3.1动态主推#1", "type": 1},
        {"field_name": "主推纠偏状态", "type": 3, "property": opts([("已纠偏(偏离旧表)", 1), ("与旧表一致", 3)])},
        {"field_name": "7日销量", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "7日净销售额", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "7日总广告费", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "SB/SBV花费", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "TACOS", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "7日整体净利", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "7日净利率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "7日CPA", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "广告前毛利", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "直接归因纯度", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "自然单占比", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "自然CVR", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "广告CVR", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "父体可售库存", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "在途库存", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "加权可售DoS(天)", "type": 2, "property": {"formatter": "0.0"}},
        {"field_name": "在投断货子体数", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "7日退货率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "30日退货率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "类目P80红线", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "星级", "type": 2, "property": {"formatter": "0.0"}},
        {"field_name": "v3.1风险标签", "type": 4, "property": opts([
            ("整体亏损", 6), ("低利(<8%)", 1), ("主推断货锁死", 6), ("含在投断货子体", 1),
            ("退货率陡升", 6), ("超P80或<4.2★", 1), ("SB高ACOS", 5), ("归因纯度<50%", 4), ("自然CVR<5%", 7),
        ])},
        {"field_name": "v3.1综合优先级", "type": 3, "property": opts([
            ("P0-整体亏损止血", 6), ("P0-断货防失血", 6), ("P0-单单广告止血", 6),
            ("P1-闸门/低利/退货修复", 1), ("P2-新品冷启测词", 0), ("P2-稳步扩量", 3), ("清库存/停投观察", 7),
        ])},
        {"field_name": "v3.1核心诊断摘要", "type": 1},
        {"field_name": "历史运营备注留存", "type": 1},
        {"field_name": "数据同步日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
    ]
    t1_id = build_or_get_table(client, existing_by_name, "01_父ASIN经营主台账_v3.1", "📊 56款全景主台账(三币种)", t1_fields)

    # --- TABLE 2: 02_每日精准行动卡_v3.1 ---
    t2_fields = [
        {"field_name": "行动卡标题", "type": 1},  # Primary Key (Kanban & Drawer Title!)
        {"field_name": "卡片类型", "type": 3, "property": opts([
            ("🛑在投断货子体交接", 6), ("🎯活动级4版位&站外调优", 0),
            ("💰整体亏损&SB止血", 5), ("🔍退货陡升VOC复核", 1),
        ])},
        {"field_name": "优先级", "type": 3, "property": opts([
            ("P0-48h必处", 6), ("P1-本周修复", 1), ("P2-达标扩量", 3),
        ])},
        {"field_name": "店铺", "type": 3, "property": opts([
            ("48-US", 0), ("28-US", 1), ("29-US", 2),
            ("21-EU-DE", 3), ("21-EU-UK", 4), ("21-EU-FR", 5), ("21-EU-ES", 6), ("21-EU-IT", 7),
        ])},
        {"field_name": "币种", "type": 3, "property": opts([("USD", 0), ("EUR", 3), ("GBP", 5)])},
        {"field_name": "责任人", "type": 11, "property": {"multiple": False}},
        {"field_name": "责任团队", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2)])},
        {"field_name": "关联父ASIN台账", "type": 21, "property": {"table_id": t1_id, "multiple": True, "back_field_name": "关联精准行动卡"}},
        {"field_name": "操作靶点(具体子ASIN或活动)", "type": 1},
        {"field_name": "涉及7日耗费/亏损额", "type": 2, "property": {"formatter": "0.00"}},
        {"field_name": "实盘证据与防误杀提示", "type": 1},
        {"field_name": "单一变量执行指令", "type": 1},
        {"field_name": "目标类型(固定枚举)", "type": 4, "property": opts([
            ("停断货空烧", 6), ("关站外溢流", 5), ("压降CPA", 1),
            ("整体扭亏", 6), ("达标扩量", 3), ("查VOC防退货", 2),
        ])},
        {"field_name": "14天量化目标值", "type": 1},  # Pure text: ZERO enum explosion!
        {"field_name": "处理状态", "type": 3, "property": opts([
            ("待处理", 1), ("已按建议执行", 3), ("微调幅度执行", 0), ("驳回", 6),
        ])},
        {"field_name": "反馈快捷标签(3秒点选)", "type": 4, "property": opts([
            ("已停断货子体", 3), ("已切尺码交接", 3), ("已改MINIMIZE_SPEND", 3), ("已调版位/Bid", 0),
            ("本地已发货在途", 1), ("清库存免调", 7), ("样本少暂观察", 4), ("节日/新品特性", 5),
        ])},
        {"field_name": "运营补充说明", "type": 1},
        {"field_name": "推卡日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "冷却到期日", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "次日验真状态", "type": 3, "property": opts([
            ("待验真", 7), ("✅赛狐已验真", 3), ("🔴标已执行但赛狐无改动", 6),
            ("⏳冷却观察中", 0), ("🏆14天达标结案", 2),
        ])},
        {"field_name": "赛狐验真比对日志", "type": 1},  # Pure text: ZERO enum explosion!
    ]
    t2_id = build_or_get_table(client, existing_by_name, "02_每日精准行动卡_v3.1", "📋 全部精准行动卡(原子级)", t2_fields)

    # --- TABLE 3: 03_退货陡升与VOC品控池 ---
    t3_fields = [
        {"field_name": "品控跟踪标识", "type": 1},  # Primary Key
        {"field_name": "触发等级", "type": 3, "property": opts([
            ("🔴退货率陡升", 6), ("🟠超类目P80且低星", 1), ("🟡超P80或<4.2★", 2),
        ])},
        {"field_name": "店铺", "type": 3, "property": opts([
            ("48-US", 0), ("28-US", 1), ("29-US", 2),
            ("21-EU-DE", 3), ("21-EU-UK", 4), ("21-EU-FR", 5), ("21-EU-ES", 6), ("21-EU-IT", 7),
        ])},
        {"field_name": "责任人", "type": 11, "property": {"multiple": False}},
        {"field_name": "关联父ASIN台账", "type": 21, "property": {"table_id": t1_id, "multiple": True, "back_field_name": "关联VOC品控池"}},
        {"field_name": "动态主推#1", "type": 1},
        {"field_name": "星级", "type": 2, "property": {"formatter": "0.0"}},
        {"field_name": "7日退货率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "14日退货率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "30日退货率", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "类目P80红线", "type": 2, "property": {"formatter": "0.00%"}},
        {"field_name": "30日退货件数", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "30日不可售件数", "type": 2, "property": {"formatter": "0"}},
        {"field_name": "触发原因", "type": 1},
        {"field_name": "VOC核心退因标签", "type": 4, "property": opts([
            ("尺码不符/偏大偏小", 1), ("掉钻/断裂/质量缺陷", 6), ("色差/材质预期落差", 2),
            ("发错货/漏配件", 5), ("穿戴不适/过敏", 4), ("待后台VOC复核", 7),
        ])},
        {"field_name": "差评原声与已沉淀线索", "type": 1},
        {"field_name": "整改闭环状态", "type": 3, "property": opts([
            ("待查后台VOC", 1), ("改主图/尺码表进行中", 0), ("仓库全检/换包装/换厂中", 5),
            ("已停售问题子体", 3), ("已验证退货率回落", 2),
        ])},
        {"field_name": "更新日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
    ]
    t3_id = build_or_get_table(client, existing_by_name, "03_退货陡升与VOC品控池", "📋 全部29款VOC品控池", t3_fields)

    return t1_id, t2_id, t3_id


def infer_voc_tags(feedback_text):
    t = str(feedback_text or "")
    tags = []
    if any(k in t for k in ["太短", "太小", "尺码", "尺寸"]):
        tags.append("尺码不符/偏大偏小")
    if any(k in t for k in ["掉落", "质量", "漏沙", "无法固定", "品控", "断裂"]):
        tags.append("掉钻/断裂/质量缺陷")
    if any(k in t for k in ["发错货", "漏发", "包装"]):
        tags.append("发错货/漏配件")
    if not tags:
        tags.append("待后台VOC复核")
    return tags


def step3_populate_data(client, t1_id, t2_id, t3_id):
    print("[3/5] Populating live v3.1 data into all 3 tables with bidirectional links...", flush=True)
    audit = json.load(open(AUDIT_JSON, encoding="utf-8"))
    asins = audit["asins"]
    radar = audit["promoted_oos_radar"]
    camps = audit["campaign_diagnostics"]
    rev_q = audit["review_backfill_queue"]

    # Also build lookup of ALL legacy feedback notes from backup (100% preservation!)
    bkp = json.load(open(BACKUP_JSON, encoding="utf-8"))
    fb_by_key = {}
    for r in bkp["tables"][0]["records"]:
        fd = r.get("fields") or {}
        pa = str(fd.get("父ASIN") or "").strip()
        sh = str(fd.get("店铺") or "").strip()
        fb = str(fd.get("运营执行明细或驳回理由") or "").strip()
        if pa and fb:
            fb_by_key[(sh, pa)] = fb

    today_ms = ms_date("2026-12-14")
    cool_7d_ms = ms_date("2026-12-21")
    cool_14d_ms = ms_date("2026-12-28")

    # ---- Populate Table 1 (56 Core Parent ASINs) ----
    t1_payloads = []
    t1_keys_order = []
    for a in asins:
        short_name = a["legacy_title"].split(" (B0")[0].strip()
        pk_label = f"{a['shop_label']}｜{short_name}｜{a['parent_asin']}"
        team_label, uid = map_owner(a["owner"], a["shop_label"])
        risks = []
        if a["overall_loss_flag"]:
            risks.append("整体亏损")
        elif a["low_margin_flag"]:
            risks.append("低利(<8%)")
        if a["hero_oos_lock"]:
            risks.append("主推断货锁死")
        elif a["promoted_oos_child_count"] > 0:
            risks.append("含在投断货子体")
        if a["return_spike_flag"]:
            risks.append("退货率陡升")
        elif a["return_over_p80"] or a["low_rating_flag"]:
            risks.append("超P80或<4.2★")
        if a["sb_alert"]:
            risks.append("SB高ACOS")
        if a["purity_alert"]:
            risks.append("归因纯度<50%")
        if a["sessions_7d"] >= 50 and 0 < a["nat_cvr_7d"] < 0.05:
            risks.append("自然CVR<5%")

        sym = cur_sym(a["currency"])
        diag_summary = (
            f"7日销{a['units_7d']}件 | 净利{sym}{a['profit_7d']:.2f}({a['profit_rate_7d']*100:.1f}%) | "
            f"CPA {sym}{a['cpa_7d']:.2f} vs 毛利{sym}{a['pre_ad_gp']:.2f} | "
            f"自然CVR {a['nat_cvr_7d']*100:.1f}%/广告CVR {a['ad_cvr_7d']*100:.1f}% | "
            f"可售{a['available']}(DoS {a['dos']}d) | {a['v31_action'][:120]}"
        )
        fb_note = fb_by_key.get((a["shop_label"], a["parent_asin"])) or a.get("feishu_feedback") or ""

        rec = {
            "链接主标识": pk_label,
            "店铺": a["shop_label"],
            "币种": a["currency"],
            "责任人": [{"id": uid}],
            "责任团队": team_label,
            "父ASIN": a["parent_asin"],
            "使命阶段(Rule0)": a["mission_stage"],
            "v3.1动态主推#1": a["dynamic_hero_1"] + (f" (旧:{a['legacy_hero_child']})" if a["hero_deviated"] else ""),
            "主推纠偏状态": "已纠偏(偏离旧表)" if a["hero_deviated"] else "与旧表一致",
            "7日销量": a["units_7d"],
            "7日净销售额": a["sales_net_7d"],
            "7日总广告费": a["ad_cost_7d"],
            "SB/SBV花费": round(a["ad_cost_sb"] + a["ad_cost_sbv"], 2),
            "TACOS": a["tacos_7d"],
            "7日整体净利": a["profit_7d"],
            "7日净利率": a["profit_rate_7d"],
            "7日CPA": a["cpa_7d"],
            "广告前毛利": a["pre_ad_gp"],
            "自然单占比": a["nat_share_7d"],
            "自然CVR": a["nat_cvr_7d"],
            "广告CVR": a["ad_cvr_7d"],
            "父体可售库存": a["available"],
            "在途库存": a["in_transit"],
            "加权可售DoS(天)": a["dos"],
            "在投断货子体数": a["promoted_oos_child_count"],
            "7日退货率": a["ret_rate_7d"],
            "30日退货率": a["ret_rate_30d"],
            "类目P80红线": a["ret_p80"],
            "星级": a["rating"],
            "v3.1综合优先级": a["v31_priority"],
            "v3.1核心诊断摘要": diag_summary,
            "历史运营备注留存": fb_note,
            "数据同步日期": today_ms,
        }
        if a["direct_purity"] is not None:
            rec["直接归因纯度"] = a["direct_purity"]
        if risks:
            rec["v3.1风险标签"] = risks

        t1_payloads.append(rec)
        t1_keys_order.append((a["shop_label"], a["parent_asin"]))

    t1_created = client.batch_create_records(t1_id, t1_payloads)
    parent_rec_id_map = {k: rec["record_id"] for k, rec in zip(t1_keys_order, t1_created)}
    asin_by_key = {(a["shop_label"], a["parent_asin"]): a for a in asins}
    print(f"  Table 1 populated: {len(t1_created)} parent ASIN rows.", flush=True)

    # ---- Build Precision Atomic Action Cards for Table 2 (~24 high-value cards, ZERO clearance noise!) ----
    t2_payloads = []

    # (A) Top 6 Zero-Stock / Imminent-OOS Promoted Child Handover Cards (burning real ad money!)
    oos_top = [x for x in radar if x["ad_cost_7d"] >= 25.0 and (x["shop_label"], x["parent_asin"]) in asin_by_key][:6]
    for x in oos_top:
        pa = x["parent_asin"]
        sh = x["shop_label"]
        pobj = asin_by_key[(sh, pa)]
        if pobj["is_clearance_or_paused"]:
            continue
        short_name = pobj["legacy_title"].split(" (B0")[0].strip()
        team_label, uid = map_owner(pobj["owner"], sh)
        sym = cur_sym(pobj["currency"])
        handover_str = " / ".join(x["sibling_handover"]) if x["sibling_handover"] else "无充裕同父尺码(等在途入库)"
        t2_payloads.append({
            "行动卡标题": f"[P0断货止血] {sh}｜{short_name} → 停零库存子体 {x['child_asin']}({sym}{x['ad_cost_7d']:.0f}/周)",
            "卡片类型": "🛑在投断货子体交接",
            "优先级": "P0-48h必处",
            "店铺": sh,
            "币种": pobj["currency"],
            "责任人": [{"id": uid}],
            "责任团队": team_label,
            "关联父ASIN台账": [parent_rec_id_map[(sh, pa)]],
            "操作靶点(具体子ASIN或活动)": f"子ASIN: {x['child_asin']} (SKU: {x['sku']}) | 涉及{x['active_campaign_count']}个活跃SP活动: {' ; '.join(x['sample_campaigns'][:2])}",
            "涉及7日耗费/亏损额": x["ad_cost_7d"],
            "实盘证据与防误杀提示": f"{x['severity']}｜可售={x['available']}、在途={x['in_transit']}、30日销{x['units_30d']}件、近7日仍在烧广告{sym}{x['ad_cost_7d']:.2f}｜同父可交接有货尺码: {handover_str}",
            "单一变量执行指令": x["action"],
            "目标类型(固定枚举)": ["停断货空烧"],
            "14天量化目标值": f"48h内零库存子体 {x['child_asin']} 广告花费归0，预算平滑交接至同父有货尺码",
            "处理状态": "待处理",
            "推卡日期": today_ms,
            "冷却到期日": cool_7d_ms,
            "次日验真状态": "待验真",
            "赛狐验真比对日志": "待次日(T+1)自动核验赛狐该子体在投广告状态",
        })

    # (B) Top 10 Actionable SP Campaign 4-Placement / Off-Amazon / Budget Utilization Cards
    # Pick high-impact campaigns: Off-Amazon bleed, over-GP CPA cut, budget >=80% scale, budget <70% bid/keyword fix
    picked_camps = []
    for c in camps:
        tot = c["curr_7d_total"]
        if tot["cost"] < 80:
            continue
        # Prioritize off-bleed, high spend, or volume-lock protection examples
        prio_score = tot["cost"] + (1000 if c["off_bleed_flag"] else 0) + (200 if c["volume_lock_triggered"] else 0)
        picked_camps.append((prio_score, c))
    picked_camps.sort(key=lambda z: -z[0])

    for _, c in picked_camps[:10]:
        sh = c["shop_label"]
        pa = c["parent_asin"]
        pobj = asin_by_key[(sh, pa)]
        if pobj["is_clearance_or_paused"]:
            continue
        short_name = pobj["legacy_title"].split(" (B0")[0].strip()
        team_label, uid = map_owner(pobj["owner"], sh)
        role_fixed = fix_campaign_role(c["name"], c["role"])
        tot = c["curr_7d_total"]
        pl = c["placements_curr_7d"]
        sym = cur_sym(c["currency"])

        if c["off_bleed_flag"]:
            prio = "P0-48h必处"
            tag_prefix = "[P0站外失血]"
            goals = ["关站外溢流", "压降CPA"]
            kpi_txt = f"48h内切为MINIMIZE_SPEND，Off-Amazon花费占比从{c['off_spend_share']*100:.1f}%压降至<5%"
        elif tot["cpa"] > c["parent_pre_ad_gp"] * 1.15:
            prio = "P0-48h必处"
            tag_prefix = "[P0活动止血]"
            goals = ["压降CPA"]
            kpi_txt = f"14天内该活动CPA从{sym}{tot['cpa']:.2f}压降至≤广告前毛利{sym}{c['parent_pre_ad_gp']:.2f}"
        elif tot["budget_util"] >= 0.80 and tot["cpa"] <= c["parent_pre_ad_gp"]:
            prio = "P2-达标扩量"
            tag_prefix = "[P2达标扩量]"
            goals = ["达标扩量"]
            kpi_txt = f"预算+20%(至{sym}{c['budget']*1.2:.0f})，7日订单提升≥15%且保持CPA≤{sym}{c['parent_pre_ad_gp']:.2f}"
        else:
            prio = "P1-本周修复"
            tag_prefix = "[P1花不满调价]"
            goals = ["压降CPA"] if tot["cpa"] > c["parent_pre_ad_gp"] else ["达标扩量"]
            kpi_txt = f"不盲目提预算；通过提Bid/拓精准词将预算利用率从{tot['budget_util']*100:.0f}%提至≥75%"

        lock_note = "｜⚠️" + "；".join(c["volume_lock_events"]) if c["volume_lock_triggered"] else ""
        evidence = (
            f"[{role_fixed}] 日预算{sym}{c['budget']:.0f}｜7日花费{sym}{tot['cost']:.2f}(利用率{tot['budget_util']*100:.0f}%)｜"
            f"CPA {sym}{tot['cpa']:.2f} vs 毛利{sym}{c['parent_pre_ad_gp']:.2f}｜站外策略:{c['off_amazon_strategy']}｜"
            f"TOS({pl['TOS']['clicks']}c/{pl['TOS']['orders']}o/{sym}{pl['TOS']['cpa']:.2f}) / "
            f"ROS({pl['ROS']['clicks']}c/{pl['ROS']['orders']}o/{sym}{pl['ROS']['cpa']:.2f}) / "
            f"PP({pl['PP']['clicks']}c/{pl['PP']['orders']}o/{sym}{pl['PP']['cpa']:.2f}) / "
            f"站外({sym}{pl['Off-Amazon']['cost']:.2f}/{pl['Off-Amazon']['orders']}o)"
            + lock_note
        )
        t2_payloads.append({
            "行动卡标题": f"{tag_prefix} {sh}｜{short_name}｜{c['name'][:26]}",
            "卡片类型": "🎯活动级4版位&站外调优",
            "优先级": prio,
            "店铺": sh,
            "币种": c["currency"],
            "责任人": [{"id": uid}],
            "责任团队": team_label,
            "关联父ASIN台账": [parent_rec_id_map[(sh, pa)]],
            "操作靶点(具体子ASIN或活动)": f"SP活动: {c['name']} (ID: {c['campaign_id']}) | 角色: {role_fixed}",
            "涉及7日耗费/亏损额": tot["cost"],
            "实盘证据与防误杀提示": evidence,
            "单一变量执行指令": "；".join(c["actions"]),
            "目标类型(固定枚举)": goals,
            "14天量化目标值": kpi_txt,
            "处理状态": "待处理",
            "推卡日期": today_ms,
            "冷却到期日": cool_14d_ms,
            "次日验真状态": "待验真",
            "赛狐验真比对日志": "待次日(T+1)自动核验该活动预算/站外策略/版位加价变动",
        })

    # (C) Overall Loss (2 non-clearance) + Top SB/SBV High-ACOS + Low-Margin US & 21-EU GBP Cards (6 cards)
    special_targets = [
        # 2 Non-clearance overall loss ASINs
        ("29-US", "B0HC5MQCS9", "P0-48h必处", "[P0整体亏损]", "💰整体亏损&SB止血", ["整体扭亏"],
         "7日仅4单却烧广告$112.76(TACOS 94%)，整体净亏-$232.13(-193.5%)；立即暂停低效广告或转入清仓止损泳道",
         "7天内将TACOS压降至<25%或停投止损，净利由-$232止血转正"),
        ("28-US", "B0HP8ZDZPC", "P0-48h必处", "[P0新品亏+临断]", "💰整体亏损&SB止血", ["整体扭亏", "停断货空烧"],
         "新品冷启7日净亏-$153.38(-11.0%)且主推B0HLDQTS1G仅剩7件(DoS 1.1d)；快递未入库前先压低自动/广泛出价控损保不断货",
         "快递入库前不断货，7日周亏收窄至≤$80内"),
        # Top SBV high-ACOS alert on #1 cash cow
        ("48-US", "B0DY1RN3CW", "P1-本周修复", "[P1 SBV止血]", "💰整体亏损&SB止血", ["压降CPA"],
         "美区1号现金牛整体健康，但SBV视频广告7日花费$42.60、ACOS高达83.9%(而SB仅23.5%)；拆出该链接低效SBV词降Bid 20%或暂停",
         "14天内SBV ACOS由83.9%压降至≤35%"),
        # Low-margin & low-purity large seller
        ("28-US", "B0FH5MJFHC", "P1-本周修复", "[P1低利+归因虚]", "💰整体亏损&SB止血", ["压降CPA", "整体扭亏"],
         "古巴链115变体7日销162件但整体净利率仅2.8%($103.37)，直接归因纯度仅42.4%(28/66)；停投非主力慢动变体，预算聚焦Top3主力尺码",
         "14天内整体净利率从2.8%提至≥8%，直接归因纯度≥55%"),
        # 21-EU-UK GBP dedicated cards for 肖雨 (Micro-fix #2 EU coverage!)
        ("21-EU-UK", "B0HBVH6BQK", "P1-本周修复", "[P1英镑低利]", "💰整体亏损&SB止血", ["压降CPA"],
         "英国站GBP独立核算：7日TACOS达23.9%(£37.99)、净利率仅5.8%(£9.22)；按运营上轮复核思路，继续清理高点击0单词并将低效SBV停投",
         "14天内英国站TACOS由23.9%压降至≤16%，净利率≥10%"),
        ("21-EU-UK", "B0H48TJLMN", "P1-本周修复", "[P1归因虚+低利]", "💰整体亏损&SB止血", ["压降CPA"],
         "英国站GBP：7日净利率仅2.2%(£4.50)，直接归因纯度仅22.2%(2/9单为本品出单)；暂停跨变体泛流量投放，聚焦单一核心尺码精准词",
         "14天内直接归因纯度由22.2%提至≥50%，净利率≥8%"),
    ]
    for sh, pa, prio, prefix, ctype, goals, instr, kpi_txt in special_targets:
        if (sh, pa) not in asin_by_key:
            continue
        pobj = asin_by_key[(sh, pa)]
        short_name = pobj["legacy_title"].split(" (B0")[0].strip()
        team_label, uid = map_owner(pobj["owner"], sh)
        sym = cur_sym(pobj["currency"])
        amt = abs(pobj["profit_7d"]) if pobj["profit_7d"] < 0 else pobj["ad_cost_7d"]
        t2_payloads.append({
            "行动卡标题": f"{prefix} {sh}｜{short_name}｜{pa}",
            "卡片类型": ctype,
            "优先级": prio,
            "店铺": sh,
            "币种": pobj["currency"],
            "责任人": [{"id": uid}],
            "责任团队": team_label,
            "关联父ASIN台账": [parent_rec_id_map[(sh, pa)]],
            "操作靶点(具体子ASIN或活动)": f"父ASIN: {pa} / 动态主推: {pobj['dynamic_hero_1']}",
            "涉及7日耗费/亏损额": round(amt, 2),
            "实盘证据与防误杀提示": f"7日净销{sym}{pobj['sales_net_7d']:.2f}｜广告{sym}{pobj['ad_cost_7d']:.2f}(SB/SBV {sym}{pobj['ad_cost_sb']+pobj['ad_cost_sbv']:.2f})｜净利{sym}{pobj['profit_7d']:.2f}({pobj['profit_rate_7d']*100:.1f}%)｜直接归因纯度{(pobj['direct_purity']*100 if pobj['direct_purity'] is not None else 0):.1f}%",
            "单一变量执行指令": instr,
            "目标类型(固定枚举)": goals,
            "14天量化目标值": kpi_txt,
            "处理状态": "待处理",
            "推卡日期": today_ms,
            "冷却到期日": cool_14d_ms,
            "次日验真状态": "待验真",
            "赛狐验真比对日志": "待次日(T+1)自动核验赛狐广告与净利率变化",
        })

    # (D) Top 4 Acute Return-Rate Spike VOC Emergency Cards (covering 48-US, 29-US, 21-EU-DE)
    voc_cards = [
        ("48-US", "B0FC2977KX", "P0-48h必处"),
        ("48-US", "B0H11RGSLX", "P0-48h必处"),
        ("29-US", "B0H3ZY61FH", "P1-本周修复"),
        ("21-EU-DE", "B0GD788ZJ2", "P1-本周修复"),
    ]
    for sh, pa, prio in voc_cards:
        if (sh, pa) not in asin_by_key:
            continue
        pobj = asin_by_key[(sh, pa)]
        short_name = pobj["legacy_title"].split(" (B0")[0].strip()
        team_label, uid = map_owner(pobj["owner"], sh)
        old_fb = fb_by_key.get((sh, pa), "")
        t2_payloads.append({
            "行动卡标题": f"[{prio[:2]}退货VOC] {sh}｜{short_name}｜7d退{pobj['ret_rate_7d']*100:.1f}% vs 30d {pobj['ret_rate_30d']*100:.1f}%",
            "卡片类型": "🔍退货陡升VOC复核",
            "优先级": prio,
            "店铺": sh,
            "币种": pobj["currency"],
            "责任人": [{"id": uid}],
            "责任团队": team_label,
            "关联父ASIN台账": [parent_rec_id_map[(sh, pa)]],
            "操作靶点(具体子ASIN或活动)": f"主推子体: {pobj['dynamic_hero_1']} (30日退货{pobj['ret_30d']}件 / 不可售{pobj['unsellable_30d']}件)",
            "涉及7日耗费/亏损额": pobj["ad_cost_7d"],
            "实盘证据与防误杀提示": f"7日退货率{pobj['ret_rate_7d']*100:.1f}%({pobj['ret_7d']}件) vs 30日{pobj['ret_rate_30d']*100:.1f}%｜类目P80红线{pobj['ret_p80']*100:.1f}%｜星级{pobj['rating']}★" + (f"｜已有运营线索:{old_fb}" if old_fb else ""),
            "单一变量执行指令": "立即在亚马逊后台 Voice of the Customer 导出近14日退货原声并更新至《03_退货陡升与VOC品控池》，定位问题子体/批次(注:卖家精灵TLS证书过期后将自动补抓1-3★评论)",
            "目标类型(固定枚举)": ["查VOC防退货"],
            "14天量化目标值": f"48h内完成VOC退因定性；14天内退货率回落至≤类目P80({pobj['ret_p80']*100:.1f}%)",
            "处理状态": "待处理",
            "推卡日期": today_ms,
            "冷却到期日": cool_14d_ms,
            "次日验真状态": "待验真",
            "赛狐验真比对日志": "待运营填写VOC定性结果后进入14天退货率回落跟踪",
        })

    t2_created = client.batch_create_records(t2_id, t2_payloads)
    print(f"  Table 2 populated: {len(t2_created)} precision atomic action cards (0 clearance spam!).", flush=True)

    # ---- Populate Table 3 (29 High-Return / Over-P80 / <4.2★ VOC Pool) ----
    t3_payloads = []
    for x in rev_q:
        sh = x["shop_label"]
        pa = x["parent_asin"]
        pobj = asin_by_key[(sh, pa)]
        short_name = x["product_short"].split(" (B0")[0].strip()
        _, uid = map_owner(x["owner"], sh)
        old_fb = fb_by_key.get((sh, pa), "")
        trig = x["trigger_reason"]
        if "陡升" in trig:
            lvl = "🔴退货率陡升"
        elif "P80" in trig and "<4.2" in trig:
            lvl = "🟠超类目P80且低星"
        else:
            lvl = "🟡超P80或<4.2★"

        clue_text = (f"【已沉淀运营线索】{old_fb}\n" if old_fb else "") + f"【系统状态】{x['backfill_status']}"
        t3_payloads.append({
            "品控跟踪标识": f"{sh}｜{short_name}｜{pa}",
            "触发等级": lvl,
            "店铺": sh,
            "责任人": [{"id": uid}],
            "关联父ASIN台账": [parent_rec_id_map[(sh, pa)]],
            "动态主推#1": x["dynamic_hero_1"],
            "星级": x["rating"],
            "7日退货率": x["ret_rate_7d"],
            "14日退货率": x["ret_rate_14d"],
            "30日退货率": x["ret_rate_30d"],
            "类目P80红线": x["ret_p80"],
            "30日退货件数": x["ret_30d_cnt"],
            "30日不可售件数": x["unsellable_30d"],
            "触发原因": trig,
            "VOC核心退因标签": infer_voc_tags(old_fb),
            "差评原声与已沉淀线索": clue_text,
            "整改闭环状态": "待查后台VOC",
            "更新日期": today_ms,
        })
    t3_created = client.batch_create_records(t3_id, t3_payloads)
    print(f"  Table 3 populated: {len(t3_created)} VOC quality tracking rows.", flush=True)


def step4_configure_views(client, t1_id, t2_id, t3_id):
    print("[4/5] Configuring precision role-filtered Grid & Kanban views...", flush=True)

    # ---- Table 1 Views ----
    f1 = field_option_map(client.list_fields(t1_id))
    v1 = client.list_views(t1_id)
    cur_id, _, cur_opts = f1["币种"]
    stg_id, _, stg_opts = f1["使命阶段(Rule0)"]
    p_id, _, p_opts = f1["v3.1综合优先级"]

    upsert_view(client, t1_id, v1, "🛑 P0紧急止血红榜", "grid", {
        "filter_info": {"conjunction": "or", "conditions": [
            {"field_id": p_id, "operator": "is", "value": json.dumps([p_opts["P0-整体亏损止血"]])},
            {"field_id": p_id, "operator": "is", "value": json.dumps([p_opts["P0-断货防失血"]])},
            {"field_id": p_id, "operator": "is", "value": json.dumps([p_opts["P0-单单广告止血"]])},
        ]}
    })
    upsert_view(client, t1_id, v1, "🇺🇸 美区三店(USD·36款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": cur_id, "operator": "is", "value": json.dumps([cur_opts["USD"]])}
        ]}
    })
    upsert_view(client, t1_id, v1, "🇪🇺 欧元区(EUR·10款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": cur_id, "operator": "is", "value": json.dumps([cur_opts["EUR"]])}
        ]}
    })
    upsert_view(client, t1_id, v1, "🇬🇧 英国站(GBP·10款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": cur_id, "operator": "is", "value": json.dumps([cur_opts["GBP"]])}
        ]}
    })
    upsert_view(client, t1_id, v1, "🧹 清库存隔离池(7款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": stg_id, "operator": "is", "value": json.dumps([stg_opts["清库存"]])}
        ]}
    })

    # ---- Table 2 Views ----
    f2 = field_option_map(client.list_fields(t2_id))
    v2 = client.list_views(t2_id)
    tm_id, _, tm_opts = f2["责任团队"]
    st_id, _, st_opts = f2["处理状态"]
    pr_id, _, pr_opts = f2["优先级"]
    vf_id, _, vf_opts = f2["次日验真状态"]
    hide_for_ops = [f2["冷却到期日"][0], f2["次日验真状态"][0], f2["赛狐验真比对日志"][0]]

    upsert_view(client, t2_id, v2, "🗂️ 状态推进看板(拖拽结案)", "kanban")
    for vtitle, team_name in (
        ("📌 林倩芬今日必处(48-US)", "林倩芬"),
        ("📌 孙子琴今日必处(28/29-US)", "孙子琴"),
        ("📌 肖雨今日必处(21-EU)", "肖雨(21EU)"),
    ):
        upsert_view(client, t2_id, v2, vtitle, "grid", {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": tm_id, "operator": "is", "value": json.dumps([tm_opts[team_name]])},
                {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            ]},
            "hidden_fields": hide_for_ops,
        })
    # Manager Red-Alert View (FIXED: catches failed verification + rejections + P0 urgent!)
    upsert_view(client, t2_id, v2, "🚨 主管裁决与红警台(宋萧帆)", "grid", {
        "filter_info": {"conjunction": "or", "conditions": [
            {"field_id": vf_id, "operator": "is", "value": json.dumps([vf_opts["🔴标已执行但赛狐无改动"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["驳回"]])},
            {"field_id": pr_id, "operator": "is", "value": json.dumps([pr_opts["P0-48h必处"]])},
        ]}
    })

    # ---- Table 3 Views ----
    f3 = field_option_map(client.list_fields(t3_id))
    v3 = client.list_views(t3_id)
    lv_id, _, lv_opts = f3["触发等级"]
    upsert_view(client, t3_id, v3, "🔥 近期退货陡升紧急复核(9款)", "grid", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": lv_id, "operator": "is", "value": json.dumps([lv_opts["🔴退货率陡升"]])}
        ]}
    })
    upsert_view(client, t3_id, v3, "🗂️ VOC整改看板", "kanban")


def step5_verify(client):
    print("[5/5] Running post-upgrade live verification...", flush=True)
    app_info = client.api("")
    print("  APP NAME:", (app_info.get("data") or {}).get("app", {}).get("name"))
    tables = client.list_tables()
    summary = []
    for t in tables:
        tid, tname = t["table_id"], t["name"]
        flds = client.list_fields(tid)
        vws = client.list_views(tid)
        recs = client.list_all_records(tid)
        primary = next((f["field_name"] for f in flds if f.get("is_primary")), "?")
        max_opts = max((len(((f.get("property") or {}).get("options") or [])) for f in flds), default=0)
        summary.append({
            "table": tname, "id": tid, "primary_key": primary,
            "fields": len(flds), "views": [v["view_name"] for v in vws],
            "records": len(recs), "max_select_options": max_opts,
        })
    print("  LIVE_VERIFICATION:", json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


def main():
    client = FeishuClient()
    step1_clean_legacy(client)
    t1_id, t2_id, t3_id = step2_create_v31_tables(client)
    step3_populate_data(client, t1_id, t2_id, t3_id)
    step4_configure_views(client, t1_id, t2_id, t3_id)
    step5_verify(client)
    print("\n=== OPTION-A FEISHU BITABLE v3.1 LOSSLESS UPGRADE COMPLETE ===", flush=True)


if __name__ == "__main__":
    main()
