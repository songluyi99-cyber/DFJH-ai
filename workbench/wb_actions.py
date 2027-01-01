# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.1 — Workbench Direct Action Feedback, Proactive Adjustment & Profile Editor
=============================================================================================
Single-Source-of-Truth write-back engine for the Workbench:
  1) `submit_card_feedback`: Records action card execution/tuning/rejection directly on the
     Workbench (with structured Action Tags + Before->After detail + T+0 KPI snapshot),
     appends to immutable `lingxi_v40_action_audit_log.jsonl`, immediately updates
     `lingxi_v33_silence_registry_latest.json`, AND syncs live to Feishu Bitable
     `tblji86W0IFI9K6X` (so Feishu remains a real-time supervision/backup mirror and
     `verify_lingxi_v33_actions.py` auto-grades every adjustment at T+3/T+7!).
  2) `submit_proactive_adjustment`: Records proactive operator adjustments made outside
     system cards (with T+0 KPI snapshot) to JSONL audit log + Feishu Bitable so they
     also enter the T+3/T+7 backtest loop!
  3) `update_product_profile`: Updates operator-editable fields of a Listing's Product
     Profile (`人工确认·责任运营`, `人工标注·产品阶段(清库存打标)`, `人工确认·核心词`,
     `人工补充·排除属性/无关词`, `人工锚定·同尺寸主竞品ASIN`, `核心词保护(30天禁否词)`)
     directly into local `lingxi_product_profiles_latest.json` AND live Feishu Bitable
     `tbl4meLq0Qq8koaz` (NEVER touching auto-extracted columns!).

Zero hardcoded secrets: reads credentials dynamically from `~/.gemini/config/feishu_lingxi.json`.
"""
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone

WORKBENCH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(WORKBENCH_DIR)
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
FEISHU_CFG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")

AUDIT_LOG_PATH = os.path.join(DATA_DIR, "lingxi_v40_action_audit_log.jsonl")
SILENCE_PATH = os.path.join(DATA_DIR, "lingxi_v33_silence_registry_latest.json")
PROFILE_PATH = os.path.join(DATA_DIR, "lingxi_product_profiles_latest.json")

if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from verify_lingxi_v33_actions import (
    get_silence_days,
    make_silence_key,
    map_card_category_group,
    normalize_status,
    parse_product_field,
)

CST = timezone(timedelta(hours=8))
_FILE_LOCK = threading.RLock()

VALID_CARD_STATUSES = {"✅ 已执行", "🔧 微调执行", "❌ 驳回"}
VALID_OWNERS = {"", "林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)", "非灵犀/不纳管"}
VALID_STAGES = {"", "正常运营", "新品冷启动", "清库存/停推", "季节脉冲款"}
USERS_UID = {
    "林倩芬": "ou_ccc8139103abc1c735c1c915418dabcf",
    "孙子琴": "ou_6b1a65d991a9f6f0edea95717405fc57",
    "黄柳怡": "ou_cf84910c53a3d71a9dd39b59e3cfd8e6",
    "肖雨(21EU)": "ou_c565e7298ef072bd0aeaca7bc4e9180a",
}


def _ymd_to_ms(yyyy_mm_dd):
    return int(datetime.strptime(yyyy_mm_dd, "%Y-%m-%d").replace(tzinfo=CST).timestamp() * 1000)


def _split_user_list(val):
    if not val:
        return []
    if isinstance(val, list):
        raw = ",".join(str(x) for x in val)
    else:
        raw = str(val)
    out, seen = [], set()
    for p in re.split(r"[,，;；\n\r]+", raw):
        s = re.sub(r"\s+", " ", p.strip())
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


class FeishuSyncClient:
    def __init__(self):
        self.cfg = json.loads(io.open(FEISHU_CFG_PATH, encoding="utf-8-sig").read())
        self.app_token = self.cfg["bitable_app_token"]
        tok = self._raw(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            "POST",
            {"app_id": self.cfg["app_id"], "app_secret": self.cfg["app_secret"]},
        )
        if tok.get("code") != 0:
            raise RuntimeError(f"Feishu token error: {tok.get('code')} {tok.get('msg')}")
        self.token = tok["tenant_access_token"]

    def _raw(self, url, method="GET", data=None, token=None):
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", errors="ignore")
            try:
                return json.loads(txt)
            except Exception:
                return {"code": e.code, "msg": txt}

    def api(self, path, method="GET", data=None):
        return self._raw(
            f"https://open.feishu.cn/open-apis/bitable/v1/apps/{self.app_token}{path}",
            method, data, self.token,
        )

    def list_all_records(self, tid):
        out, pt = [], ""
        while True:
            q = f"/tables/{tid}/records?page_size=200"
            if pt:
                q += f"&page_token={pt}"
            res = self.api(q)
            if res.get("code") != 0:
                raise RuntimeError(f"Feishu list_records error: {res.get('code')} {res.get('msg')}")
            out.extend(res["data"].get("items") or [])
            if not res["data"].get("has_more"):
                break
            pt = res["data"]["page_token"]
        return out


def _append_audit_log(entry):
    os.makedirs(DATA_DIR, exist_ok=True)
    with _FILE_LOCK:
        with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_audit_log(limit=400):
    if not os.path.exists(AUDIT_LOG_PATH):
        return []
    rows = []
    with _FILE_LOCK:
        try:
            with open(AUDIT_LOG_PATH, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
        except Exception:
            return []
    rows.reverse()
    return rows[:limit] if limit else rows


def _extract_t0_snapshot(listing_detail):
    s = (listing_detail or {}).get("summary") or {}
    return {
        "units_7d": s.get("units_7d", 0),
        "sales_7d": s.get("sales_7d", 0.0),
        "profit_7d": s.get("profit_7d", 0.0),
        "profit_rate_7d": s.get("profit_rate_7d", 0.0),
        "ad_cost_7d": s.get("ad_cost_7d", 0.0),
        "tacos_7d": s.get("tacos_7d", 0.0),
        "cpa_7d": s.get("cpa_7d", 0.0),
        "avail": s.get("avail", 0),
        "dos": s.get("dos", 0.0),
        "rating": s.get("rating_curr", 0.0),
        "ret_rate_30d": s.get("ret_rate_30d", 0.0),
    }


def _update_silence_registry(silence_key, info):
    with _FILE_LOCK:
        reg = {"silenced_keys": {}}
        if os.path.exists(SILENCE_PATH):
            try:
                reg = json.load(open(SILENCE_PATH, encoding="utf-8"))
            except Exception:
                reg = {"silenced_keys": {}}
        sks = reg.setdefault("silenced_keys", {})
        sks[silence_key] = info
        reg["total_silenced_keys"] = len(sks)
        reg["updated_at"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
        with open(SILENCE_PATH, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, indent=1)


def _sync_card_to_feishu(entry, listing_detail, card_obj=None):
    """Best-effort live sync to Feishu Bitable `tblji86W0IFI9K6X`. Returns (synced_bool, record_id, err_msg)."""
    try:
        client = FeishuSyncClient()
        tid = client.cfg.get("v33_table_id")
        if not tid:
            return False, "", "v33_table_id not configured"

        sh = entry["shop_label"]
        pa = entry["parent_asin"]
        ct = entry["card_type"]
        obj = entry.get("target_object") or ""
        target_sk = make_silence_key(sh, pa, ct, obj)

        # Match existing pending record in Feishu Bitable
        matched_rid = entry.get("feishu_record_id") or ""
        if not matched_rid:
            recs = client.list_all_records(tid)
            # Prefer matching pending record with exact silence key; fallback to matching same (sh, pa, ct)
            best_fallback = ""
            for rec in recs:
                fd = rec.get("fields") or {}
                r_sh, _, r_pa = parse_product_field(fd.get("产品与店铺"))
                if r_sh != sh or r_pa != pa:
                    continue
                r_ct = str(fd.get("细分场景") or "").strip()
                r_obj = str(fd.get("精确对象(活动/子体/货件)") or "").strip()
                r_st = normalize_status(fd.get("处理状态"))
                if r_st != "待处理":
                    continue
                if make_silence_key(r_sh, r_pa, r_ct, r_obj) == target_sk:
                    matched_rid = rec["record_id"]
                    break
                if r_ct == ct and not best_fallback:
                    best_fallback = rec["record_id"]
            if not matched_rid:
                matched_rid = best_fallback

        upd_fields = {
            "处理状态": entry["status"],
            "运营反馈 / 驳回理由": entry["formatted_feedback"],
            "反馈日期": _ymd_to_ms(entry["date"]),
            "静默截止日": _ymd_to_ms(entry["silence_until"]),
        }

        if matched_rid:
            res = client.api(f"/tables/{tid}/records/{matched_rid}", "PUT", {"fields": upd_fields})
            if res.get("code") == 0:
                return True, matched_rid, ""
            return False, matched_rid, f"PUT failed: {res.get('code')} {res.get('msg')}"

        # No existing pending row in Feishu (e.g., backlog card or proactive adjustment) -> create cleanly!
        s = (listing_detail or {}).get("summary") or {}
        prod_name = s.get("short_name") or pa
        owner = entry.get("operator") or s.get("owner") or "林倩芬"
        prio_map = {"🔴 P0": "🔴 P0-立即止血", "🟡 P1": "🟡 P1-本周修复", "🟢 P2": "🟢 P2-机会扩量"}
        prio = prio_map.get((card_obj or {}).get("priority"), "🟡 P1-本周修复")
        create_fields = {
            "产品与店铺": f"{sh}｜{prod_name}｜{pa}",
            "推送队列": "🔥 今日主推" if (card_obj or {}).get("queue") == "主推送队列" else "📦 待办池",
            "责任运营": owner if owner in ("林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)") else "林倩芬",
            "优先级": prio,
            "卡片类型": map_card_category_group(ct),
            "细分场景": ct,
            "精确对象(活动/子体/货件)": obj or f"父ASIN {pa}",
            "触发证据(数值+阈值)": (card_obj or {}).get("trigger_evidence") or f"【中台主动记录】{entry.get('before_after') or entry.get('feedback')}",
            "今日单一动作": (card_obj or {}).get("single_action") or entry.get("before_after") or entry.get("feedback"),
            "7/14天验证目标": (card_obj or {}).get("verify_kpi") or "T+3/T+7 自动回测净利/销量/ACOS变化",
            "推卡日期": _ymd_to_ms(entry["date"]),
            "效果验真评级": "⏳ 待T+3验真",
            **upd_fields,
        }
        uid = USERS_UID.get(owner)
        if uid:
            create_fields["提醒人"] = [{"id": uid}]
        res = client.api(f"/tables/{tid}/records", "POST", {"fields": create_fields})
        if res.get("code") == 0:
            new_rid = (res.get("data") or {}).get("record", {}).get("record_id", "")
            return True, new_rid, ""
        return False, "", f"POST failed: {res.get('code')} {res.get('msg')}"
    except Exception as e:
        return False, "", str(e)


def submit_card_feedback(payload, listing_detail, anchor_date):
    sh = str(payload.get("shop_label") or "").strip()
    pa = str(payload.get("parent_asin") or "").strip()
    ct = str(payload.get("card_type") or "").strip()
    obj = str(payload.get("target_object") or "").strip()
    status = str(payload.get("status") or "").strip()
    operator = str(payload.get("operator") or "").strip()
    action_tags = [str(x).strip() for x in (payload.get("action_tags") or []) if str(x).strip()]
    before_after = str(payload.get("before_after") or "").strip()
    feedback = str(payload.get("feedback") or "").strip()
    card_obj = payload.get("card_obj") or {}

    if not sh or not pa or not ct:
        raise ValueError("缺少 shop_label / parent_asin / card_type")
    if status not in VALID_CARD_STATUSES:
        raise ValueError(f"无效处理状态：{status}（需为 ✅ 已执行 / 🔧 微调执行 / ❌ 驳回）")

    # Anti-perfunctory validation: require concrete parameter or >=4 chars explanation
    combined_len = len(before_after) + len(feedback) + len("".join(action_tags))
    if combined_len < 4:
        raise ValueError("请至少填写具体调整参数（如 Bid/券档位/否词数）或不少于 4 字的执行/驳回说明")

    now = datetime.now(CST)
    today_str = now.strftime("%Y-%m-%d")
    s_days = get_silence_days(ct, f"{before_after} {feedback}")
    silence_until = (date.fromisoformat(today_str) + timedelta(days=s_days)).isoformat()
    sk = make_silence_key(sh, pa, ct, obj)

    parts = [f"中台直填·{operator or '运营'}"]
    if action_tags:
        parts.append("动作:" + "/".join(action_tags))
    if before_after:
        parts.append("调前→调后:" + before_after)
    formatted_fb = f"[{'｜'.join(parts)}] {feedback}".strip()

    s = (listing_detail or {}).get("summary") or {}
    entry = {
        "id": f"wb_{now.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "kind": "card_feedback",
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": today_str,
        "shop_label": sh,
        "parent_asin": pa,
        "short_name": s.get("short_name") or pa,
        "operator": operator or s.get("owner") or "运营",
        "card_type": ct,
        "target_object": obj,
        "status": status,
        "action_tags": action_tags,
        "before_after": before_after,
        "feedback": feedback,
        "formatted_feedback": formatted_fb,
        "silence_key": sk,
        "silence_days": s_days,
        "silence_until": silence_until,
        "t0_metrics": _extract_t0_snapshot(listing_detail),
        "feishu_record_id": str(payload.get("feishu_record_id") or ""),
    }

    synced, rid, ferr = _sync_card_to_feishu(entry, listing_detail, card_obj=card_obj)
    entry["feishu_synced"] = synced
    entry["feishu_record_id"] = rid
    entry["feishu_error"] = ferr

    _append_audit_log(entry)
    _update_silence_registry(sk, {
        "record_id": rid or entry["id"],
        "owner": entry["operator"],
        "product_name": entry["short_name"],
        "card_type": ct,
        "status": status,
        "feedback_date": today_str,
        "silence_until": silence_until,
        "source": "workbench",
    })
    return entry


def submit_proactive_adjustment(payload, listing_detail, anchor_date):
    sh = str(payload.get("shop_label") or "").strip()
    pa = str(payload.get("parent_asin") or "").strip()
    operator = str(payload.get("operator") or "").strip()
    action_type = str(payload.get("action_type") or "").strip() or "主动调优"
    target_object = str(payload.get("target_object") or "").strip() or f"父ASIN {pa}"
    before_after = str(payload.get("before_after") or "").strip()
    feedback = str(payload.get("feedback") or "").strip()

    if not sh or not pa:
        raise ValueError("缺少 shop_label / parent_asin")
    if len(before_after) + len(feedback) < 4:
        raise ValueError("请填写具体的调前→调后动作或说明（不少于 4 字）")

    now = datetime.now(CST)
    today_str = now.strftime("%Y-%m-%d")
    ct = f"主动调整·{action_type}"
    silence_until = (date.fromisoformat(today_str) + timedelta(days=3)).isoformat()
    formatted_fb = f"[中台主动记录·{operator or '运营'}｜{action_type}｜{before_after}] {feedback}".strip()
    s = (listing_detail or {}).get("summary") or {}

    entry = {
        "id": f"adj_{now.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "kind": "proactive_adjustment",
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": today_str,
        "shop_label": sh,
        "parent_asin": pa,
        "short_name": s.get("short_name") or pa,
        "operator": operator or s.get("owner") or "运营",
        "card_type": ct,
        "target_object": target_object,
        "status": "✅ 已执行",
        "action_tags": [action_type],
        "before_after": before_after,
        "feedback": feedback,
        "formatted_feedback": formatted_fb,
        "silence_key": make_silence_key(sh, pa, ct, target_object),
        "silence_days": 3,
        "silence_until": silence_until,
        "t0_metrics": _extract_t0_snapshot(listing_detail),
        "feishu_record_id": "",
    }
    synced, rid, ferr = _sync_card_to_feishu(entry, listing_detail, card_obj={"queue": "待办池", "priority": "🟡 P1"})
    entry["feishu_synced"] = synced
    entry["feishu_record_id"] = rid
    entry["feishu_error"] = ferr
    _append_audit_log(entry)
    return entry


def update_product_profile(payload, listing_detail, anchor_date):
    sh = str(payload.get("shop_label") or "").strip()
    pa = str(payload.get("parent_asin") or "").strip()
    operator = str(payload.get("operator") or "").strip() or "中台用户"
    if not sh or not pa:
        raise ValueError("缺少 shop_label / parent_asin")

    confirmed_owner = str(payload.get("confirmed_owner") or "").strip()
    lifecycle_stage = str(payload.get("lifecycle_stage") or "").strip()
    if confirmed_owner not in VALID_OWNERS:
        raise ValueError(f"无效责任运营选项：{confirmed_owner}")
    if lifecycle_stage not in VALID_STAGES:
        raise ValueError(f"无效产品阶段选项：{lifecycle_stage}")

    pinned_core_kws = [x.lower() for x in _split_user_list(payload.get("pinned_core_kws"))]
    manual_excl = [x.lower() for x in _split_user_list(payload.get("manual_excluded_attrs"))]
    pinned_comps = [x.upper() for x in _split_user_list(payload.get("pinned_comp_asins")) if re.match(r"^B[01][A-Z0-9]{8}$", x.upper())]
    prot_raw = [x.lower() for x in _split_user_list(payload.get("protected_no_neg_kws"))]
    protected_kws = list(dict.fromkeys(prot_raw + pinned_core_kws))

    key_str = f"{sh}|{pa}"
    s = (listing_detail or {}).get("summary") or {}

    # 1. Update local `lingxi_product_profiles_latest.json` atomically
    with _FILE_LOCK:
        prof_doc = {"meta": {}, "profiles": {}}
        if os.path.exists(PROFILE_PATH):
            try:
                prof_doc = json.load(open(PROFILE_PATH, encoding="utf-8"))
            except Exception:
                prof_doc = {"meta": {}, "profiles": {}}
        profs = prof_doc.setdefault("profiles", {})
        cur = profs.get(key_str) or {
            "shop_label": sh, "parent_asin": pa,
            "hero_asin": s.get("hero_asin") or pa,
            "short_name": s.get("short_name") or pa,
            "owner": s.get("owner") or "",
            "active_colors": [], "materials": [], "spec_display": "",
            "auto_excluded_attrs": [],
        }
        cur["confirmed_owner"] = confirmed_owner
        if confirmed_owner:
            cur["owner"] = confirmed_owner
            cur["owner_uncertain"] = False
        cur["lifecycle_stage"] = lifecycle_stage
        cur["pinned_core_kws"] = pinned_core_kws
        cur["manual_excluded_attrs"] = manual_excl
        cur["excluded_attrs"] = list(dict.fromkeys((cur.get("auto_excluded_attrs") or []) + manual_excl))
        cur["pinned_comp_asins"] = pinned_comps
        cur["protected_no_neg_kws"] = protected_kws
        profs[key_str] = cur
        with open(PROFILE_PATH, "w", encoding="utf-8") as f:
            json.dump(prof_doc, f, ensure_ascii=False, indent=2)

    # 2. Sync ONLY operator-editable fields live to Feishu Profile Table (`tbl4meLq0Qq8koaz`)
    feishu_synced = False
    feishu_err = ""
    feishu_rid = ""
    try:
        client = FeishuSyncClient()
        ptid = client.cfg.get("v33_profile_table_id")
        if not ptid:
            feishu_err = "v33_profile_table_id not configured"
        else:
            recs = client.list_all_records(ptid)
            matched_rid = ""
            for rec in recs:
                fd = rec.get("fields") or {}
                r_sh, _, r_pa = parse_product_field(fd.get("产品与店铺"))
                if not r_pa:
                    r_pa = str(fd.get("父ASIN") or "").strip()
                if r_sh == sh and r_pa == pa:
                    matched_rid = rec["record_id"]
                    break

            upd = {
                "人工确认·核心词(逗号分隔,3-5词)": ", ".join(pinned_core_kws),
                "人工补充·排除属性/无关词(逗号分隔)": ", ".join(manual_excl),
                "人工锚定·同尺寸主竞品ASIN(逗号分隔)": ", ".join(pinned_comps),
                "核心词保护(30天禁否词)": ", ".join(prot_raw),
            }
            # Feishu SingleSelect clears with None when empty string
            upd["人工确认·责任运营"] = confirmed_owner if confirmed_owner else None
            upd["人工标注·产品阶段(清库存打标)"] = lifecycle_stage if lifecycle_stage else None
            if confirmed_owner in ("林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)"):
                upd["责任运营"] = confirmed_owner

            if matched_rid:
                res = client.api(f"/tables/{ptid}/records/{matched_rid}", "PUT", {"fields": upd})
                if res.get("code") == 0:
                    feishu_synced = True
                    feishu_rid = matched_rid
                else:
                    feishu_err = f"PUT failed: {res.get('code')} {res.get('msg')}"
            else:
                create_f = {
                    "产品与店铺": f"{sh}｜{s.get('short_name') or pa}｜{pa}",
                    "主推子ASIN": s.get("hero_asin") or pa,
                    "父ASIN": pa,
                    "档案同步日期": anchor_date,
                    **{k: v for k, v in upd.items() if v is not None},
                }
                res = client.api(f"/tables/{ptid}/records", "POST", {"fields": create_f})
                if res.get("code") == 0:
                    feishu_synced = True
                    feishu_rid = (res.get("data") or {}).get("record", {}).get("record_id", "")
                else:
                    feishu_err = f"POST failed: {res.get('code')} {res.get('msg')}"
    except Exception as e:
        feishu_err = str(e)

    # 3. Record profile edit into audit log
    now = datetime.now(CST)
    summary_changes = []
    if confirmed_owner:
        summary_changes.append(f"责任运营={confirmed_owner}")
    if lifecycle_stage:
        summary_changes.append(f"阶段={lifecycle_stage}")
    if pinned_core_kws:
        summary_changes.append(f"核心词({len(pinned_core_kws)}个)")
    if manual_excl:
        summary_changes.append(f"排除词({len(manual_excl)}个)")
    if pinned_comps:
        summary_changes.append(f"锚定竞品({len(pinned_comps)}个)")
    if prot_raw:
        summary_changes.append(f"禁否保护({len(prot_raw)}个)")
    _append_audit_log({
        "id": f"prof_{now.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}",
        "kind": "profile_edit",
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": now.strftime("%Y-%m-%d"),
        "shop_label": sh,
        "parent_asin": pa,
        "short_name": s.get("short_name") or pa,
        "operator": operator,
        "card_type": "单品档案完善",
        "target_object": f"父ASIN {pa}",
        "status": "✅ 已更新",
        "action_tags": ["完善单品档案"],
        "before_after": "｜".join(summary_changes) or "清空/重置人工字段",
        "feedback": f"中台直接完善单品档案（{'、'.join(summary_changes) or '重置'}）",
        "formatted_feedback": f"[中台档案维护·{operator}] {'｜'.join(summary_changes) or '重置'}",
        "feishu_synced": feishu_synced,
        "feishu_record_id": feishu_rid,
        "feishu_error": feishu_err,
    })

    return {
        "profile": {
            "active_colors": cur.get("active_colors") or [],
            "materials": cur.get("materials") or [],
            "spec_display": cur.get("spec_display") or "",
            "auto_excluded_attrs": cur.get("auto_excluded_attrs") or [],
            "manual_excluded_attrs": cur.get("manual_excluded_attrs") or [],
            "pinned_core_kws": cur.get("pinned_core_kws") or [],
            "pinned_comp_asins": cur.get("pinned_comp_asins") or [],
            "protected_no_neg_kws": cur.get("protected_no_neg_kws") or [],
            "lifecycle_stage": cur.get("lifecycle_stage") or "",
            "confirmed_owner": cur.get("confirmed_owner") or "",
        },
        "effective_owner": cur.get("owner") or s.get("owner") or "",
        "is_clearance": lifecycle_stage == "清库存/停推",
        "feishu_synced": feishu_synced,
        "feishu_record_id": feishu_rid,
        "feishu_error": feishu_err,
    }
