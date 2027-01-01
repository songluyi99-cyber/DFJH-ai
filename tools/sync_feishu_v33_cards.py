# -*- coding: utf-8 -*-
"""
Lingxi Feishu Bitable — v3.3 Clean Format, 3-Day Silence & Daily Sync Script
SAFETY DEFAULT: Runs in --dry-run mode unless --apply is explicitly passed!
Preserves ALL historical tables (tbl20oAX4i6bb1n6, tblX84QR9mFjNbdl, tblzDYyvU7IlASz3) 100% untouched.

Upgrades (2026-12-25):
  1) Structured cell formatting (`【触发原因】...\n【三门实测】...`) + clean `效果验真评级`.
  2) Bulletproof 3-day silence period keyed on `(shop_label, parent_asin, card_type)`
     (and promo ID for storewide `店铺促销(...)`) anchored to operator's TRUE `反馈日期`
     (from immutable `lingxi_v33_silence_registry_latest.json` + live `automatic_fields=true` fallback).
  3) NEVER deletes any row where `处理状态 != "待处理"` OR `运营反馈 / 驳回理由` is non-empty!
  4) Prunes the 3 orphan duplicate legacy views (`林倩芬全部待办` / `孙子琴全部待办` / `肖雨全部待办(21EU)`).
  5) Configures 9 crisp, compact, zero-overlap views with aggressive `hidden_fields`
     (8 columns on personal views, fixed `主管验收红榜` to show ONLY unhandled P0s,
     excludes already-commented rows via `isEmpty`, plus dedicated `🔬 T+3/T+7 效果复盘` view).
"""
import argparse
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, date, timedelta, timezone

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from verify_lingxi_v33_actions import (
    make_silence_key,
    map_card_category_group,
    ms_to_ymd,
    normalize_status,
    parse_product_field,
)

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
CARDS_JSON_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_full_cards_latest.json")
CARDS_JSON_FALLBACK = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_full_cards_20261215.json")
SILENCE_PATH = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_silence_registry_latest.json")
SNAPSHOT_DIR = os.path.join(LINGXI_DATA_DIR, "feishu_v33_snapshots")
PROTECTED_HISTORICAL_TIDS = {"tbl20oAX4i6bb1n6", "tblX84QR9mFjNbdl", "tblzDYyvU7IlASz3"}
LEGACY_DUPLICATE_VIEWS = {"📌 林倩芬全部待办", "📌 孙子琴全部待办", "📌 肖雨全部待办(21EU)"}

USERS = {
    "林倩芬": "ou_ccc8139103abc1c735c1c915418dabcf",
    "孙子琴": "ou_6b1a65d991a9f6f0edea95717405fc57",
    "肖雨(21EU)": "ou_c565e7298ef072bd0aeaca7bc4e9180a",
    "黄柳怡": "ou_cf84910c53a3d71a9dd39b59e3cfd8e6",
}
CST = timezone(timedelta(hours=8))


def ms_date(yyyy_mm_dd):
    return int(datetime.strptime(yyyy_mm_dd, "%Y-%m-%d").replace(tzinfo=CST).timestamp() * 1000)


def opts(names_colors):
    return {"options": [{"name": n, "color": c} for n, c in names_colors]}


def _is_real_asin(pa):
    s = str(pa or "").strip().upper()
    return len(s) == 10 and s.isalnum() and (s.startswith("B0") or s.startswith("B1"))


def _load_workbench_base_url():
    if not os.path.exists(CONFIG_PATH):
        return ""
    try:
        cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
        return str(cfg.get("workbench_base_url") or "").strip().rstrip("/")
    except Exception:
        return ""


def build_feishu_rows(data, workbench_base_url=""):
    today_ms = ms_date(data["meta"]["anchor_date"])
    wb_base = str(workbench_base_url or "").strip().rstrip("/")
    rows = []
    for c in (data["push_queue"] + data["backlog_pool"]):
        owner = c["owner"]
        uid = USERS.get(owner)
        prio_map = {"🔴 P0": "🔴 P0-立即止血", "🟡 P1": "🟡 P1-本周修复", "🟢 P2": "🟢 P2-机会扩量"}
        ev_full = f"【触发原因】{c['trigger_evidence']}"
        if c.get("gate_summary"):
            ev_full += f"\n【三门实测】{c['gate_summary']}"
        row_obj = {
            "产品与店铺": f"{c['shop_label']}｜{c['product_name']}｜{c['parent_asin']}",
            "推送队列": "🔥 今日主推" if c["queue"] == "主推送队列" else "📦 待办池",
            "责任运营": owner,
            "优先级": prio_map.get(c["priority"], "🟡 P1-本周修复"),
            "卡片类型": map_card_category_group(c["card_type"]),
            "细分场景": c["card_type"],
            "精确对象(活动/子体/货件)": c["target_object"],
            "触发证据(数值+阈值)": ev_full,
            "今日单一动作": c["single_action"],
            "7/14天验证目标": c["verify_kpi"],
            "处理状态": "待处理",
            "运营反馈 / 驳回理由": "",
            "推卡日期": today_ms,
            "效果验真评级": "⏳ 待T+3验真",
            "主管验收焦点": "🔴 未处理P0" if prio_map.get(c["priority"]) == "🔴 P0-立即止血" else "✅ 无需介入",
        }
        if wb_base and _is_real_asin(c.get("parent_asin")):
            pa = str(c["parent_asin"]).strip()
            sh = str(c["shop_label"]).strip()
            row_obj["🔍 单品360°看板"] = {
                "link": f"{wb_base}/?shop={urllib.parse.quote(sh)}&asin={urllib.parse.quote(pa)}",
                "text": f"🔍 {pa} 360°看板",
            }
        if uid:
            row_obj["提醒人"] = [{"id": uid}]
        rows.append(row_obj)
    return rows


class FeishuClient:
    def __init__(self):
        self.cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
        self.app_token = self.cfg["bitable_app_token"]
        tok = self._raw(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal", "POST",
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

    def batch_delete(self, tid, rids):
        for i in range(0, len(rids), 50):
            res = self.api(f"/tables/{tid}/records/batch_delete", "POST", {"records": rids[i:i + 50]})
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


def _patch_view_with_empty_fallback(client, tid, vid, view_name, prop):
    """Feishu endpoints accept either value:'[]' or omitted value for isEmpty/isNotEmpty."""
    pres = client.api(f"/tables/{tid}/views/{vid}", "PATCH", {"view_name": view_name, "property": prop})
    if pres.get("code") == 0:
        return pres
    # Retry removing `value` on isEmpty/isNotEmpty conditions
    fi = (prop or {}).get("filter_info")
    if fi and fi.get("conditions"):
        alt_conds = []
        for c in fi["conditions"]:
            if c.get("operator") in ("isEmpty", "isNotEmpty"):
                alt_conds.append({"field_id": c["field_id"], "operator": c["operator"]})
            else:
                alt_conds.append(c)
        alt_prop = dict(prop)
        alt_prop["filter_info"] = {"conjunction": fi["conjunction"], "conditions": alt_conds}
        pres2 = client.api(f"/tables/{tid}/views/{vid}", "PATCH", {"view_name": view_name, "property": alt_prop})
        if pres2.get("code") == 0:
            return pres2
        return pres2
    return pres


def upsert_view(client, tid, existing_views, view_name, prop=None):
    vmap = {v["view_name"]: v["view_id"] for v in existing_views}
    if view_name in vmap:
        vid = vmap[view_name]
    else:
        res = client.api(f"/tables/{tid}/views", "POST", {"view_name": view_name, "view_type": "grid"})
        assert res.get("code") == 0, f"Create view '{view_name}' failed: {res}"
        vid = res["data"]["view"]["view_id"]
    if prop:
        pres = _patch_view_with_empty_fallback(client, tid, vid, view_name, prop)
        if pres.get("code") != 0:
            print(f"  WARN patch view '{view_name}': {pres.get('code')} {pres.get('msg')}", flush=True)
    return vid


def _hidden_ids(fmap, names):
    return [fmap[n][0] for n in names if n in fmap]


def apply_to_feishu(rows, anchor_date, daily_mode=True):
    client = FeishuClient()
    fields_def = [
        {"field_name": "产品与店铺", "type": 1},
        {"field_name": "推送队列", "type": 3, "property": opts([("🔥 今日主推", 6), ("📦 待办池", 7)])},
        {"field_name": "责任运营", "type": 3, "property": opts([("林倩芬", 0), ("孙子琴", 1), ("肖雨(21EU)", 2), ("黄柳怡", 4), ("待认领(归属待确认)", 6)])},
        {"field_name": "优先级", "type": 3, "property": opts([("🔴 P0-立即止血", 6), ("🟡 P1-本周修复", 1), ("🟢 P2-机会扩量", 3)])},
        {"field_name": "卡片类型", "type": 3, "property": opts([
            ("✂️ 广告否词", 6), ("🔎 机会词加投", 3), ("📉 自然位预警", 5),
            ("📦 库存预警", 1), ("🏷️ 价格/促销", 4), ("⭐ 评论变动", 5), ("📏 配送费重测", 2),
            ("🚨 Listing异常", 6), ("🎯 广告/利润控效", 0), ("🔄 退货VOC", 7), ("🚀 达标扩量", 3),
            ("❓ 归属待认领", 1), ("🔁 T+7恶化复盘", 6),
        ])},
        {"field_name": "细分场景", "type": 1},
        {"field_name": "精确对象(活动/子体/货件)", "type": 1},
        {"field_name": "触发证据(数值+阈值)", "type": 1},
        {"field_name": "今日单一动作", "type": 1},
        {"field_name": "7/14天验证目标", "type": 1},
        {"field_name": "处理状态", "type": 3, "property": opts([("待处理", 1), ("✅ 已执行", 3), ("🔧 微调执行", 0), ("❌ 驳回", 6)])},
        {"field_name": "运营反馈 / 驳回理由", "type": 1},
        {"field_name": "推卡日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "反馈日期", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "静默截止日", "type": 5, "property": {"date_formatter": "yyyy/MM/dd", "auto_fill": False}},
        {"field_name": "效果验真评级", "type": 3, "property": opts([
            ("⏳ 待T+3验真", 7), ("🟢 T+7显著有效(已沉淀)", 3), ("🟢 T+3显著有效", 3),
            ("🟡 初步改善(待T+7复核)", 1), ("⚪ 效果中性/持平", 7), ("🔴 无效/恶化(需复盘)", 6), ("🚫 已驳回/免验真", 7),
        ])},
        {"field_name": "T+3/T+7 复盘数据(前→后)", "type": 1},
        {"field_name": "🔍 单品360°看板", "type": 15},
        {"field_name": "提醒人", "type": 11, "property": {"multiple": False}},
    ]

    # Load immutable silence registry if available
    silenced_keys = set()
    if os.path.exists(SILENCE_PATH):
        try:
            sreg = json.load(open(SILENCE_PATH, encoding="utf-8"))
            for sk, info in (sreg.get("silenced_keys") or {}).items():
                if anchor_date < str(info.get("silence_until") or ""):
                    silenced_keys.add(sk)
        except Exception as e:
            print(f"WARN: failed loading silence registry: {e}", flush=True)

    tables = client.api("/tables?page_size=50")["data"]["items"]
    existing_v33 = next((t["table_id"] for t in tables if t["name"] == "灵犀每日行动卡台账_v3.3"), None)
    preserved_cnt = 0
    deleted_stale_cnt = 0

    if existing_v33:
        assert existing_v33 not in PROTECTED_HISTORICAL_TIDS
        tid = existing_v33
        old_recs = client.list_all_records(tid, automatic_fields=True)
        os.makedirs(SNAPSHOT_DIR, exist_ok=True)
        snap_p = os.path.join(SNAPSHOT_DIR, f"snapshot_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.json")
        json.dump(old_recs, open(snap_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

        to_delete = []
        for rec in old_recs:
            fd = rec.get("fields") or {}
            st = normalize_status(fd.get("处理状态"))
            fb = str(fd.get("运营反馈 / 驳回理由") or "").strip()
            # PRESERVE every row with operator status update OR operator feedback!
            if (st and st != "待处理") or fb:
                preserved_cnt += 1
                # Belt-and-suspenders: also compute silence key directly from live row
                fb_date = ms_to_ymd(fd.get("反馈日期")) or ms_to_ymd(rec.get("last_modified_time")) or ms_to_ymd(fd.get("推卡日期"))
                if fb_date:
                    s_until = (date.fromisoformat(fb_date) + timedelta(days=3)).isoformat()
                    if anchor_date < s_until:
                        sh, _, pa = parse_product_field(fd.get("产品与店铺"))
                        sk = make_silence_key(sh, pa, fd.get("细分场景"), fd.get("精确对象(活动/子体/货件)"))
                        silenced_keys.add(sk)
            else:
                to_delete.append(rec["record_id"])
        if to_delete:
            client.batch_delete(tid, to_delete)
            deleted_stale_cnt = len(to_delete)
        print(f"Table {tid}: preserved {preserved_cnt} actioned/feedback rows, cleared {deleted_stale_cnt} stale pending rows, active_silence_keys={len(silenced_keys)}.", flush=True)
    else:
        cr = client.api("/tables", "POST", {
            "table": {"name": "灵犀每日行动卡台账_v3.3", "default_view_name": "📋 全部行动卡(按紧急度)", "fields": fields_def}
        })
        assert cr.get("code") == 0, f"create table failed: {cr}"
        tid = cr["data"]["table_id"]
        print(f"Created table 灵犀每日行动卡台账_v3.3 ({tid}).", flush=True)

    # Adapt to field name in case running before verifier migration + ensure v3.6.1 SingleSelect options exist!
    flds = client.api(f"/tables/{tid}/fields?page_size=100")["data"]["items"]
    flds_by_name = {f["field_name"]: f for f in flds}
    schema_changed = False
    for fname, req_opt, req_color in (("责任运营", "待认领(归属待确认)", 6), ("责任运营", "黄柳怡", 4), ("卡片类型", "❓ 归属待认领", 1), ("卡片类型", "🔁 T+7恶化复盘", 6)):
        fobj = flds_by_name.get(fname)
        if fobj:
            cur_opts = list((fobj.get("property") or {}).get("options") or [])
            if not any(o.get("name") == req_opt for o in cur_opts):
                cur_opts.append({"name": req_opt, "color": req_color})
                ures = client.api(f"/tables/{tid}/fields/{fobj['field_id']}", "PUT", {
                    "field_name": fname, "type": 3, "property": {"options": cur_opts}
                })
                assert ures.get("code") == 0, f"Add option '{req_opt}' to '{fname}' failed: {ures}"
                print(f"Migrated field `{fname}`: added option `{req_opt}`.", flush=True)
                schema_changed = True
    wb_base = str(client.cfg.get("workbench_base_url") or "").strip().rstrip("/")
    if wb_base and "🔍 单品360°看板" not in flds_by_name:
        cres = client.api(f"/tables/{tid}/fields", "POST", {"field_name": "🔍 单品360°看板", "type": 15})
        if cres.get("code") == 0:
            print("Migrated table: added URL field `🔍 单品360°看板`.", flush=True)
            schema_changed = True
        else:
            print(f"WARN: failed adding URL field `🔍 单品360°看板`: {cres.get('code')} {cres.get('msg')}", flush=True)
    if schema_changed:
        flds = client.api(f"/tables/{tid}/fields?page_size=100")["data"]["items"]
    fmap = field_option_map(flds)
    has_new_vf = "效果验真评级" in fmap
    has_mf = "主管验收焦点" in fmap
    has_wb = "🔍 单品360°看板" in fmap

    filtered_rows = []
    skipped_silenced = 0
    for r in rows:
        sh, _, pa = parse_product_field(r["产品与店铺"])
        sk = make_silence_key(sh, pa, r["细分场景"], r["精确对象(活动/子体/货件)"])
        if sk in silenced_keys:
            skipped_silenced += 1
            continue
        rr = dict(r)
        if not has_new_vf and "次日验真与预警" in fmap:
            rr.pop("效果验真评级", None)
            rr["次日验真与预警"] = "待验真"
        if not has_mf:
            rr.pop("主管验收焦点", None)
        if not has_wb:
            rr.pop("🔍 单品360°看板", None)
        filtered_rows.append(rr)

    created = client.batch_create(tid, filtered_rows) if filtered_rows else []
    print(f"Inserted {len(created)} fresh rows into {tid} (skipped {skipped_silenced} in 3d silence).", flush=True)

    # Prune the 3 orphan duplicate legacy views
    vlist = client.api(f"/tables/{tid}/views?page_size=50")["data"]["items"]
    pruned_views = []
    for v in vlist:
        if v["view_name"] in LEGACY_DUPLICATE_VIEWS:
            dr = client.api(f"/tables/{tid}/views/{v['view_id']}", "DELETE")
            if dr.get("code") == 0:
                pruned_views.append(v["view_name"])
            else:
                print(f"  WARN delete legacy view '{v['view_name']}': {dr.get('code')} {dr.get('msg')}", flush=True)
    if pruned_views:
        print(f"Deleted {len(pruned_views)} duplicate legacy views: {pruned_views}", flush=True)

    # Refresh view list after deletions
    vlist = client.api(f"/tables/{tid}/views?page_size=50")["data"]["items"]

    q_id, _, q_opts = fmap["推送队列"]
    op_id, _, op_opts = fmap["责任运营"]
    pr_id, _, pr_opts = fmap["优先级"]
    ct_id, _, ct_opts = fmap["卡片类型"]
    st_id, _, st_opts = fmap["处理状态"]
    fb_id = fmap["运营反馈 / 驳回理由"][0]
    vf_name = "效果验真评级" if "效果验真评级" in fmap else "次日验真与预警"

    # Aggressive hidden_fields -> ultra-clean 9-column personal views (v3.5: ALWAYS show 推卡日期 for chronological auditability!)
    hide_personal = _hidden_ids(fmap, [
        "推送队列", "责任运营", "细分场景", "7/14天验证目标",
        "反馈日期", "静默截止日", vf_name,
        "T+3/T+7 复盘数据(前→后)", "主管验收焦点", "提醒人",
    ])
    hide_team_pending = _hidden_ids(fmap, [
        "推送队列", "细分场景", "7/14天验证目标",
        "反馈日期", "静默截止日", vf_name,
        "T+3/T+7 复盘数据(前→后)", "主管验收焦点", "提醒人",
    ])
    hide_neg = _hidden_ids(fmap, [
        "推送队列", "卡片类型", "7/14天验证目标",
        "反馈日期", "静默截止日", vf_name,
        "T+3/T+7 复盘数据(前→后)", "主管验收焦点", "提醒人",
    ])
    hide_review = _hidden_ids(fmap, [
        "推送队列", "精确对象(活动/子体/货件)", "触发证据(数值+阈值)", "提醒人",
    ])
    hide_history = _hidden_ids(fmap, [
        "推送队列", "触发证据(数值+阈值)", "7/14天验证目标", "提醒人",
    ])
    hide_red = _hidden_ids(fmap, [
        "推送队列", "细分场景", "精确对象(活动/子体/货件)", "触发证据(数值+阈值)",
        "7/14天验证目标", "推卡日期", "静默截止日", "提醒人",
    ])

    empty_fb_cond = {"field_id": fb_id, "operator": "isEmpty", "value": "[]"}
    not_empty_fb_cond = {"field_id": fb_id, "operator": "isNotEmpty", "value": "[]"}

    view_ids = {}

    # 1. Default view: All cards
    def_vid = vlist[0]["view_id"]
    client.api(f"/tables/{tid}/views/{def_vid}", "PATCH", {
        "view_name": "📋 全部行动卡(按紧急度)",
        "property": {"hidden_fields": _hidden_ids(fmap, ["提醒人"])},
    })
    view_ids["📋 全部行动卡(按紧急度)"] = def_vid

    # 2-4. Per-operator daily views (ONLY 8 crisp columns, excludes commented rows!)
    for vname, owner_val in (
        ("📌 林倩芬今日待办(Top20)", "林倩芬"),
        ("📌 孙子琴今日待办(Top20)", "孙子琴"),
        ("📌 黄柳怡今日待办(Top20)", "黄柳怡"),
        ("📌 肖雨今日待办(21EU·Top20)", "肖雨(21EU)"),
    ):
        conds = [
            {"field_id": op_id, "operator": "is", "value": json.dumps([op_opts[owner_val]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            empty_fb_cond,
        ]
        if daily_mode:
            conds.append({"field_id": q_id, "operator": "is", "value": json.dumps([q_opts["🔥 今日主推"]])})
        view_ids[vname] = upsert_view(client, tid, vlist, vname, {
            "filter_info": {"conjunction": "and", "conditions": conds},
            "hidden_fields": hide_personal,
        })

    # 5. Balanced Top-20 all owners (9 crisp columns)
    view_ids["🔥 今日均衡精选(Top20/人)"] = upsert_view(client, tid, vlist, "🔥 今日均衡精选(Top20/人)", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": q_id, "operator": "is", "value": json.dumps([q_opts["🔥 今日主推"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            empty_fb_cond,
        ]},
        "hidden_fields": hide_team_pending,
    })

    # 5b. v3.6.1 Uncertain-Owner Claim View (surface unassigned active launches cleanly for manager/ops!)
    if "待认领(归属待确认)" in op_opts:
        view_ids["❓ 新品归属待认领(请填写)"] = upsert_view(client, tid, vlist, "❓ 新品归属待认领(请填写)", {
            "filter_info": {"conjunction": "and", "conditions": [
                {"field_id": op_id, "operator": "is", "value": json.dumps([op_opts["待认领(归属待确认)"]])},
                {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            ]},
            "hidden_fields": hide_team_pending,
        })

    # 5c. v3.7 Today's Completed Feedback View (dynamic ["Today"] so operator submissions appear INSTANTLY!)
    view_ids["✅ 今日已完成反馈"] = upsert_view(client, tid, vlist, "✅ 今日已完成反馈", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": st_id, "operator": "isNot", "value": json.dumps([st_opts["待处理"]])},
            {"field_id": fmap["推卡日期"][0], "operator": "is", "value": json.dumps(["Today"])},
        ]},
        "hidden_fields": hide_history,
    })

    # 6. PPC Negation (Exact + Phrase-Root) Dedicated View
    view_ids["✂️ 广告否词与词根否词专项"] = upsert_view(client, tid, vlist, "✂️ 广告否词与词根否词专项", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": ct_id, "operator": "is", "value": json.dumps([ct_opts["✂️ 广告否词"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            empty_fb_cond,
        ]},
        "hidden_fields": hide_neg,
    })

    # 7. Backlog Pool view
    view_ids["📦 待办池(备选)"] = upsert_view(client, tid, vlist, "📦 待办池(备选)", {
        "filter_info": {"conjunction": "and", "conditions": [
            {"field_id": q_id, "operator": "is", "value": json.dumps([q_opts["📦 待办池"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            empty_fb_cond,
        ]},
        "hidden_fields": hide_team_pending,
    })

    # 8. NEW: T+3 / T+7 Effectiveness Review View
    view_ids["🔬 T+3/T+7 效果复盘"] = upsert_view(client, tid, vlist, "🔬 T+3/T+7 效果复盘", {
        "filter_info": {"conjunction": "or", "conditions": [
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["✅ 已执行"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["🔧 微调执行"]])},
        ]},
        "hidden_fields": hide_review,
    })

    # 9. Preserved Feedback / Actioned History View (includes feedback-filled rows!)
    view_ids["✅ 已处理与反馈留存"] = upsert_view(client, tid, vlist, "✅ 已处理与反馈留存", {
        "filter_info": {"conjunction": "or", "conditions": [
            {"field_id": st_id, "operator": "isNot", "value": json.dumps([st_opts["待处理"]])},
            not_empty_fb_cond,
        ]},
        "hidden_fields": hide_history,
    })

    # 10. UPGRADED Manager Red-Alert View: surfaces Unhandled P0 + Perfunctory <4-char feedback + T+7 Worsened in ONE clean view!
    if "主管验收焦点" in fmap and "✅ 无需介入" in fmap["主管验收焦点"][2]:
        mf_id, _, mf_opts = fmap["主管验收焦点"]
        red_filter = {"conjunction": "and", "conditions": [
            {"field_id": mf_id, "operator": "isNot", "value": json.dumps([mf_opts["✅ 无需介入"]])},
        ]}
    else:
        red_filter = {"conjunction": "and", "conditions": [
            {"field_id": pr_id, "operator": "is", "value": json.dumps([pr_opts["🔴 P0-立即止血"]])},
            {"field_id": st_id, "operator": "is", "value": json.dumps([st_opts["待处理"]])},
            empty_fb_cond,
        ]}
    view_ids["🚨 主管验收红榜（宋萧帆）"] = upsert_view(client, tid, vlist, "🚨 主管验收红榜（宋萧帆）", {
        "filter_info": red_filter,
        "hidden_fields": hide_red,
    })

    client.cfg["v33_table_id"] = tid
    client.cfg["v33_views"] = view_ids
    io.open(CONFIG_PATH, "w", encoding="utf-8").write(json.dumps(client.cfg, ensure_ascii=False, indent=2))
    print("LIVE_V33_TABLE:", tid, "VIEWS_COUNT:", len(view_ids), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="Write cards to Feishu Bitable (default is dry-run).")
    ap.add_argument("--daily-mode", action="store_true", default=True, help="Filter operator personal views to Top-20 balanced queue.")
    ap.add_argument("--full-views", action="store_true", help="Show all cards in operator views instead of Top-20.")
    args = ap.parse_args()
    cards_path = CARDS_JSON_LATEST if os.path.exists(CARDS_JSON_LATEST) else CARDS_JSON_FALLBACK
    data = json.load(open(cards_path, encoding="utf-8"))
    wb_base = _load_workbench_base_url()
    rows = build_feishu_rows(data, workbench_base_url=wb_base)
    q_cnt = Counter(r["推送队列"] for r in rows)
    op_all = Counter(r["责任运营"] for r in rows)
    op_push = Counter(r["责任运营"] for r in rows if r["推送队列"] == "🔥 今日主推")
    wb_linked = sum(1 for r in rows if "🔍 单品360°看板" in r)
    print(f"READY ({data['meta']['anchor_date']}): total_rows={len(rows)} | wb_linked={wb_linked} | queues={dict(q_cnt)} | all_by_owner={dict(op_all)} | top20_by_owner={dict(op_push)}")
    if args.apply:
        apply_to_feishu(rows, data["meta"]["anchor_date"], daily_mode=(not args.full_views))
    else:
        print("(--apply not set; ZERO changes made to Feishu Bitable.)")


if __name__ == "__main__":
    main()
