# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.7 — Executive Manager Daily Decision Brief (主管每日决策简报 · 宋萧帆专属)
========================================================================================
Replaces raw 763-row Bitable / complex red-list hunting with ONE 60-second daily executive brief
built on Management-by-Exception:
  1) Team Execution Pulse (Yesterday & Today completion rate per operator, unhandled P0s, perfunctory count)
  2) Manager Decisions Needed Today (<= 5 actionable items: uncertain-owner claims, clearance/sunset tags,
     >48h overdue unreviewed T+7 deteriorations, Top-3 biggest cash-bleed / stockout risks)
  3) T+7 Verification & Auto-Bounce-Back Loop Status (Top 3 verified wins + status of T+7 deteriorations
     automatically routed back into each operator's own `今日待办` — manager only steps in on >48h overdue!)
  4) Aggregated Operator Rejections / System Accuracy Feedback (auto-clustered for weekly AI self-iteration)

Outputs:
  - `data/lingxi_exclusive/主管每日决策简报_YYYYMMDD.md` & `_latest.md`
  - `data/lingxi_exclusive/lingxi_manager_brief_latest.json`
  - Optional Feishu interactive card delivery (`--send` to `manager_webhook_url` if configured, or `--send-to-group`)
"""
import argparse
import io
import json
import os
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from verify_lingxi_v33_actions import (
    CLEARANCE_RE,
    FeishuClient,
    is_perfunctory_feedback,
    ms_to_ymd,
    normalize_status,
    parse_product_field,
)

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
B1_PATH = os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_latest.json")
FULL_PATH = os.path.join(DATA_DIR, "lingxi_v33_full_cards_latest.json")
LEDGER_PATH = os.path.join(DATA_DIR, "lingxi_v33_action_ledger.json")
PROFILE_PATH = os.path.join(DATA_DIR, "lingxi_product_profiles_latest.json")
PLAYBOOK_PATH = os.path.join(DATA_DIR, "lingxi_effective_playbooks_latest.json")
REVIEW_BOUNCE_PATH = os.path.join(DATA_DIR, "lingxi_v37_review_cards_latest.json")
VERIFY_PATH = os.path.join(DATA_DIR, "lingxi_v33_verification_report_latest.json")
OUT_JSON_LATEST = os.path.join(DATA_DIR, "lingxi_manager_brief_latest.json")
OUT_MD_LATEST = os.path.join(DATA_DIR, "主管每日决策简报_latest.md")
INSP_HISTORY_PATH = os.path.join(DATA_DIR, "lingxi_manager_inspirations_history.json")
BASE_URL = "https://zvg57n9f64h.feishu.cn/base/CYgDbspOKaEfw1sha97cXWrOn7e"
CST = timezone(timedelta(hours=8))
OPS_OWNERS = ("林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)")


def _load_json(path, default=None):
    if not os.path.exists(path):
        return default if default is not None else {}
    try:
        return json.load(open(path, encoding="utf-8-sig"))
    except Exception:
        return default if default is not None else {}


def _classify_rejection_theme(fb):
    s = str(fb or "")
    if any(k in s for k in ("已关", "关掉", "早已关", "已暂停", "已停", "已换", "早已换")):
        return "广告/活动已关闭或已更换"
    if any(k in s for k in ("coupon", "券", "促销", "降价", "折扣")):
        return "促销/Coupon已调整或冲突"
    if any(k in s for k in ("清库存", "清仓", "弃置", "停推", "尾货")):
        return "清库存/停推品待打标"
    if any(k in s for k in ("自然位", "排名", "不相关", "不是核心", "无关词", "竞品")):
        return "关键词/竞品/自然位校准"
    if any(k in s for k in ("欧盟", "英国", "efn", "库存", "转运", "在途")):
        return "库存/EFN跨区口径"
    return "其他业务判断/人工驳回"


def generate_top3_inspirations(
    anchor_date, snaps, full, live_recs, recent_rejections, clearance_candidates,
    top_cash_risks, pos_pbs, review_cards, exec_pulse,
):
    """
    v3.7.1 Data-Driven Daily Top-3 Strategic Inspirations for Manager (宋萧帆):
    Mines 7 live business + operator-feedback signal dimensions, scores by weekly $ leverage
    and systemic AI-Zhongtai ROI, applies 2-day freshness decay so ideas stay fresh & non-repetitive,
    and returns the Top 3 concrete, evidence-backed inspirations!
    """
    fx_map = {"48-US": 1.0, "28-US": 1.0, "29-US": 1.0, "21-EU-UK": 1.27}
    hist = _load_json(INSP_HISTORY_PATH, {"by_date": {}})
    by_date = hist.get("by_date") or {}
    # Find lens IDs shown in the last 2 days (excluding today so re-runs today stay deterministic!)
    recent_ids = set()
    anchor_dt = date.fromisoformat(anchor_date)
    for d_str, ids in by_date.items():
        if d_str == anchor_date:
            continue
        try:
            if 1 <= (anchor_dt - date.fromisoformat(d_str)).days <= 2:
                recent_ids.update(ids or [])
        except Exception:
            pass

    candidates = []
    all_cards = (full.get("push_queue") or []) + (full.get("backlog_pool") or [])
    fam_cnt = (full.get("meta") or {}).get("all_by_family") or {}

    # 1. ERP Supply-Chain Bridge (`yishu-zhongtai` BOM parent-child stock + buyer PO)
    yishu_p = os.path.join(DATA_DIR, "lingxi_yishu_inventory_latest.json")
    erp_rej = [r for r in recent_rejections if any(k in str(r.get("feedback") or "") for k in ("中台", "采购", "补货", "断货", "无货"))]
    zero_inb_stars = [
        s for s in snaps
        if not s.get("is_clearance") and float(s.get("sales_7d") or 0) * fx_map.get(s["shop_label"], 1.08) >= 400
        and float(s.get("dos") or 999) < 15.0 and int(s.get("in_transit") or 0) == 0 and int(s.get("avail") or 0) > 0
    ]
    zero_inb_stars.sort(key=lambda x: -float(x.get("sales_7d") or 0) * fx_map.get(x["shop_label"], 1.08))
    if os.path.exists(yishu_p) and zero_inb_stars:
        rev_risk = sum(float(s.get("sales_7d") or 0) * fx_map.get(s["shop_label"], 1.08) for s in zero_inb_stars[:3])
        star_ex = f"`{zero_inb_stars[0]['shop_label']}` {zero_inb_stars[0]['parent_asin']}（周销${float(zero_inb_stars[0]['sales_7d'])*fx_map.get(zero_inb_stars[0]['shop_label'],1.08):.0f}/仅剩{zero_inb_stars[0]['dos']:.1f}d/在途0）"
        candidates.append({
            "id": "erp_bom_auto_dispatch",
            "tag": "🏭 易数父子件联动已上线",
            "title": "易数中台父子件与采购员已打通：下一步把「催货话术 / 组装单」一键导出给采购与仓库",
            "evidence": f"当前 {len(zero_inb_stars)} 款主力临断且FBA在途为0（如 {star_ex}），工作台独立 Tab「🏭中台父子件&催货」已自动定位可组装套数与瓶颈子件采购员。",
            "proposal": "建议后续把「卡脖子子件清单」按采购员分组生成飞书催货单，并把「子件齐套可组装」SKU 一键推给计划员提加工单，跨部门协同提速 5×。",
            "score": 89.0 + min(35.0, rev_risk / 150.0),
        })
    elif erp_rej or zero_inb_stars:
        rev_risk = sum(float(s.get("sales_7d") or 0) * fx_map.get(s["shop_label"], 1.08) for s in zero_inb_stars[:3])
        star_ex = f"`{zero_inb_stars[0]['shop_label']}` {zero_inb_stars[0]['parent_asin']}（周销${float(zero_inb_stars[0]['sales_7d'])*fx_map.get(zero_inb_stars[0]['shop_label'],1.08):.0f}/仅剩{zero_inb_stars[0]['dos']:.1f}d/在途0）" if zero_inb_stars else ""
        rej_ex = f"运营驳回 {len(erp_rej)} 条提及“中台无货/在采/断货已停广”（如 `{erp_rej[0]['parent_asin']}`：{erp_rej[0]['feedback'][:28]}）" if erp_rej else ""
        ev_bits = "；".join(x for x in (star_ex, rej_ex) if x)
        candidates.append({
            "id": "erp_supply_bridge",
            "tag": "🔗 供应链×中台直连",
            "title": "把「易数中台国内父子件库存 + 采购员」直接接入工作台，变被动补货为智能组装与催货",
            "evidence": ev_bits,
            "proposal": "按店隔离拉取易数中台父子件BOM库存：子件齐套→提示提交组装；子件缺口但已在采→直出采购员与PO号催货；无货无采→预警下采。",
            "score": 92.0 + min(40.0, rev_risk / 150.0) + len(erp_rej) * 6.0,
        })

    # 2. High-Margin Near-Stockout Coupon-First & Competition-Gated Price-Stretch Lever (v4.1 refined)
    high_margin_oos = [
        s for s in snaps
        if not s.get("is_clearance") and float(s.get("profit_rate_7d") or 0) >= 0.20
        and float(s.get("sales_7d") or 0) * fx_map.get(s["shop_label"], 1.08) >= 500
        and 0 < float(s.get("dos") or 999) < 12.0
    ]
    high_margin_oos.sort(key=lambda x: -float(x.get("profit_7d") or 0) * fx_map.get(x["shop_label"], 1.08))
    if high_margin_oos:
        tot_pf = sum(float(s.get("profit_7d") or 0) * fx_map.get(s["shop_label"], 1.08) for s in high_margin_oos[:3])
        with_coup = [s for s in high_margin_oos if s.get("active_coupons")]
        ex_str = "、".join(
            f"`{s['shop_label']}` {s['parent_asin']}(周利${float(s['profit_7d'])*fx_map.get(s['shop_label'],1.08):.0f}/净利{s['profit_rate_7d']*100:.0f}%/仅{s['dos']:.1f}d"
            + (f"/在跑券{'/'.join(s['active_coupons'][:1])}" if s.get("active_coupons") else "") + ")"
            for s in high_margin_oos[:2]
        )
        candidates.append({
            "id": "stockout_price_stretch",
            "tag": "💎 临断先收券×竞争度门禁",
            "title": "高净利临断款执行「先收紧高额Coupon → 低竞争才小步提价，强竞争保自然位禁止硬涨」",
            "evidence": f"当前 {len(high_margin_oos)} 款高净利(≥20%)主力处于12天临断线内（其中 {len(with_coup)} 款仍挂在跑优惠券，合计周净利 ${tot_pf:.0f}）：{ex_str}",
            "proposal": "v4.1 已固化两道门禁：① 挂有大额 Coupon（如20%）的临断款优先收紧/关闭优惠券而非硬涨原价；② 仅强竞品少且竞争力强时才小步提价+5%~8%，强竞争赛道坚决保自然位不乱动原价。",
            "score": 88.0 + min(45.0, tot_pf / 80.0),
        })

    # 3. 1-Click Amazon SP Bulksheet Automation for 4-Track Opportunities & Negations
    ppc_kw_cards = int(fam_cnt.get("✂️ 广告否词", 0)) + int(fam_cnt.get("🔎 机会词加投", 0))
    if ppc_kw_cards >= 25:
        neg_n = int(fam_cnt.get("✂️ 广告否词", 0))
        opp_n = int(fam_cnt.get("🔎 机会词加投", 0))
        opp_top = [c for c in all_cards if c.get("card_type", "").startswith("机会词加投")][:2]
        opp_ex = "、".join(f"`{c['shop_label']}` {c['parent_asin']}({c['card_type'].split('·')[-1]})" for c in opp_top)
        candidates.append({
            "id": "bulksheet_automation",
            "tag": "⚡ AI 运营人效跃迁",
            "title": "从“推文字卡让运营手工敲词”升级为「一键输出亚马逊 SP Bulksheet 上传表」",
            "evidence": f"今日中台共挖出 {ppc_kw_cards} 张关键词精准动作（否词 {neg_n} 张 + 四轨机会词 {opp_n} 张，如 {opp_ex}），运营逐条进后台手填耗时且易拼错词（历史曾现 boading balls 笔误）",
            "proposal": "在中台增加「每日待审 Bulksheet 导出」：运营在飞书点 ✅ 已执行后，系统按站点自动打包符合亚马逊 Bulk 格式的 Excel（含精准加词/建议Bid/活动级否词），运营 3 分钟复核一键导入，广告执行效率提升 5×。",
            "score": 86.0 + min(30.0, ppc_kw_cards * 0.5),
        })

    # 4. 20/80 Bleed Concentration + Automated Sunset/Clearance Approval Flow
    bleed_mature = [
        s for s in snaps
        if not s.get("is_clearance") and s.get("mission_stage") != "新品冷启动"
        and float(s.get("profit_7d") or 0) < -20.0
    ]
    bleed_mature.sort(key=lambda x: float(x.get("profit_7d") or 0) * fx_map.get(x["shop_label"], 1.08))
    if len(bleed_mature) >= 3:
        tot_loss = sum(abs(float(s.get("profit_7d") or 0)) * fx_map.get(s["shop_label"], 1.08) for s in bleed_mature)
        top3_loss = sum(abs(float(s.get("profit_7d") or 0)) * fx_map.get(s["shop_label"], 1.08) for s in bleed_mature[:3])
        share_pct = (top3_loss / tot_loss * 100.0) if tot_loss > 0 else 0.0
        b_ex = "、".join(
            f"`{s['shop_label']}` {s['parent_asin']}(-${abs(float(s['profit_7d']))*fx_map.get(s['shop_label'],1.08):.0f})"
            for s in bleed_mature[:3]
        )
        candidates.append({
            "id": "bleed_killswitch",
            "tag": "🩸 20/80 亏损集中熔断",
            "title": "设立「连续 14 天负利自动清仓决策单」，把 80% 现金失血前置止住",
            "evidence": f"全盘 {len(bleed_mature)} 款成熟亏损品 7d 合计净亏 ${tot_loss:.0f}，其中 Top 3（{b_ex}）占总亏损 {share_pct:.0f}%；另有 {len(clearance_candidates)} 款疑似清仓品未在档案打标",
            "proposal": "让中台追踪连续两周净利 < -10% 的成熟品，自动测算「继续推流月亏 vs 停广自然清货/Outlet回款」，每周一在你的主管简报生成 1 键清仓审批清单，拍板后自动写入档案表永久停投止血。",
            "score": 84.0 + min(35.0, tot_loss / 120.0) + len(clearance_candidates) * 1.5,
        })

    # 5. Cross-Site / Twin-ASIN Playbook Cloning Radar (Turn Verified S-Tier Wins into Scalable Repeats)
    s_wins = [p for p in pos_pbs if str(p.get("tier") or "").startswith("🏆")]
    healthy_unscaled = [
        s for s in snaps
        if not s.get("is_clearance") and float(s.get("profit_rate_7d") or 0) >= 0.15
        and float(s.get("dos") or 0) >= 30.0 and float(s.get("rating_curr") or 0) >= 4.4
        and int(s.get("units_7d") or 0) >= 15
    ]
    if s_wins and healthy_unscaled:
        w0 = s_wins[0]
        tw0 = sorted(healthy_unscaled, key=lambda x: -float(x.get("profit_7d") or 0))[0]
        candidates.append({
            "id": "playbook_clone_radar",
            "tag": "🧬 赢家打法跨款克隆",
            "title": "把沉淀库里已验真的「S 级爆改打法」自动匹配克隆到同品系健康款与欧洲站",
            "evidence": f"沉淀库已有 {len(s_wins)} 条 T+7 验证 S 级爆改案例（如 {w0.get('title')} → {str(w0.get('delta_text') or '')[:45]}），同时全盘还有 {len(healthy_unscaled)} 款净利≥15%/可售≥30d 健康主力（如 `{tw0['shop_label']}` {tw0['parent_asin']}）具备放大空间",
            "proposal": "升级中台为「赢家打法复制引擎」：某款产品一旦通过 T+7 验真确认（如某词根收割/主图换图/券档位跑通），系统自动检索同二级类目、高毛利、足库存的姐妹款与跨站同款，直接生成「复制已验证动作」机会卡。",
            "score": 80.0 + min(25.0, len(s_wins) * 0.6),
        })

    # 6. VOC Quality Failure -> Reverse-Feed Selection 2.1 Kill List & Factory QC SOP
    voc_cards = [c for c in all_cards if c.get("card_family") in ("🔄 退货VOC", "⭐ 评论变动")]
    voc_snaps = [s for s in snaps if not s.get("is_clearance") and float(s.get("ret_rate_30d") or 0) >= 0.08 and int(s.get("ret_30d") or 0) >= 8]
    if voc_cards or voc_snaps:
        v_ex = "、".join(f"`{s['shop_label']}` {s['parent_asin']}(退{s['ret_rate_30d']*100:.1f}%)" for s in sorted(voc_snaps, key=lambda x: -float(x.get("ret_rate_30d") or 0))[:2])
        candidates.append({
            "id": "voc_to_selection_loop",
            "tag": "🛡️ 品控 VOC 反哺选品",
            "title": "打通「运营高频 VOC 退因 → 选品 2.1 红线与工厂首检单」，从源头砍退货",
            "evidence": f"今日仍有 {len(voc_cards)} 张 VOC/评分预警（高退货代表：{v_ex or '多款饰品尺寸/掉钻/弯针差评'}），且 T+7 回流复盘中近半数系实物/材质/尺寸认知差拖累",
            "proposal": "每月由 AI 自动聚类全盘 1–3★ 差评与 VOC 词根，反向追加到选品 2.1 Skill 的材质/包装检查项（如银针默认加棉塞、平背耳钉必配佩戴图+抓球工具、健身锁扣查兼容杆径），让开发团队不再踩运营踩过的坑。",
            "score": 78.0 + min(25.0, len(voc_cards) * 0.8),
        })

    # 7. EU 5-Site Pan-EU Consolidation & EFN Physical Stock Dashboard
    efn_snaps = [s for s in snaps if int(s.get("efn_mirrored_qty") or 0) > 0]
    eu_cards_n = sum(1 for c in all_cards if "21-EU" in str(c.get("shop_label") or ""))
    if efn_snaps or eu_cards_n >= 35:
        tot_efn = sum(int(s.get("efn_mirrored_qty") or 0) for s in efn_snaps)
        candidates.append({
            "id": "eu_paneu_consolidation",
            "tag": "🇪🇺 欧洲 5 站降噪提效",
            "title": "把欧洲 5 站同父体动作升级为「泛欧一张卡 + 英欧物理仓独立水位表」",
            "evidence": f"肖雨 1 人承接欧洲 5 站共 {eu_cards_n} 张池内卡，且今日查出 {len(efn_snaps)} 个欧盟父体存在英国仓 EFN 假镜像库存共 {tot_efn} 件（易导致丢购物车+€4.96高运费）",
            "proposal": "在现有泛欧促销合并基础上，把同父体在 DE/FR/ES/IT 的同类动作（如调价/VOC改图/欧盟直发补货）自动折叠为 1 张「泛欧联动卡」，并在档案表分列显示「UK物理可售 / 欧盟物理可售」，帮欧洲运营减负 50%。",
            "score": 79.0 + min(25.0, len(efn_snaps) * 3.5),
        })

    # Apply freshness decay (-18 pts) for ideas already surfaced in the last 2 days so daily inspiration stays fresh!
    for c in candidates:
        c["final_score"] = round(c["score"] - (18.0 if c["id"] in recent_ids else 0.0), 1)
    candidates.sort(key=lambda x: -x["final_score"])
    top3 = candidates[:3]

    # Save rolling 14-day history
    by_date[anchor_date] = [c["id"] for c in top3]
    trimmed = {k: by_date[k] for k in sorted(by_date.keys())[-14:]}
    json.dump({"by_date": trimmed, "updated_at": datetime.now(CST).isoformat()}, open(INSP_HISTORY_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return top3


def build_manager_brief(anchor_date):
    anchor_dt = date.fromisoformat(anchor_date)
    yest_str = (anchor_dt - timedelta(days=1)).isoformat()

    cfg = _load_json(CONFIG_PATH, {})
    b1 = _load_json(B1_PATH, {})
    full = _load_json(FULL_PATH, {})
    ledger = _load_json(LEDGER_PATH, {})
    prof_data = _load_json(PROFILE_PATH, {})
    pb_data = _load_json(PLAYBOOK_PATH, {})
    rb_data = _load_json(REVIEW_BOUNCE_PATH, {})
    vrep = _load_json(VERIFY_PATH, {})

    snaps = b1.get("asin_gate_snapshots") or []
    profiles = prof_data.get("profiles") or {}
    lrecs = ledger.get("records") or {}
    review_cards = rb_data.get("cards") or []
    playbooks = pb_data.get("playbooks") or []

    # Read live Feishu Bitable records so Yesterday & Today execution status is 100% real-time!
    live_recs = []
    try:
        client = FeishuClient()
        tid = client.cfg.get("v33_table_id")
        if tid:
            live_recs = client.list_all_records(tid, automatic_fields=True)
    except Exception as e:
        print(f"  WARN live Feishu fetch in brief failed (falling back to local ledger): {e}", flush=True)

    # ---- 1. TEAM EXECUTION PULSE (Yesterday & Today) ----
    # Find the most recent active workday before today if yesterday had 0 pushes (e.g. weekend/holiday)
    push_dates_seen = sorted({ms_to_ymd((r.get("fields") or {}).get("推卡日期")) for r in live_recs} - {None, ""})
    prev_dates = [d for d in push_dates_seen if d < anchor_date]
    last_prev_date = yest_str if yest_str in push_dates_seen else (prev_dates[-1] if prev_dates else yest_str)

    exec_pulse = {}
    unhandled_p0_recent = []
    overdue_review_48h = []
    recent_rejections = []
    clearance_candidates = {}

    for ow in OPS_OWNERS:
        exec_pulse[ow] = {
            "today_pushed": 0, "today_done": 0, "today_pending": 0,
            "prev_pushed": 0, "prev_done": 0, "prev_exec": 0, "prev_tune": 0, "prev_rej": 0,
            "recent_perf": 0, "unhandled_p0_prev": 0,
        }

    for rec in live_recs:
        fd = rec.get("fields") or {}
        ow = str(fd.get("责任运营") or "").strip()
        q = str(fd.get("推送队列") or "").strip()
        st = normalize_status(fd.get("处理状态")) or "待处理"
        fb = str(fd.get("运营反馈 / 驳回理由") or "").strip()
        pd = ms_to_ymd(fd.get("推卡日期")) or ""
        fbd = ms_to_ymd(fd.get("反馈日期")) or ""
        prio = str(fd.get("优先级") or "")
        ct = str(fd.get("细分场景") or "")
        prod_full = str(fd.get("产品与店铺") or "")
        sh, pname, pa = parse_product_field(prod_full)
        is_done = (st != "待处理") or bool(fb)

        # Detect operator-flagged clearance items not yet tagged `清库存/停推` in Feishu Profile!
        if fb and CLEARANCE_RE.search(fb) and sh and pa:
            p_stage = str((profiles.get(f"{sh}|{pa}") or {}).get("lifecycle_stage") or "")
            if p_stage != "清库存/停推":
                clearance_candidates[(sh, pa)] = {
                    "shop_label": sh, "parent_asin": pa, "product_name": pname, "owner": ow,
                    "reason": f"运营反馈提到清库存/弃置（「{fb[:32]}」），档案表尚未打标",
                }

        # Detect overdue (>48h) unreviewed T+7 bounce-back cards!
        if ct.startswith("复盘整改") and (not is_done) and pd:
            try:
                wait_d = (anchor_dt - date.fromisoformat(pd)).days
            except Exception:
                wait_d = 0
            if wait_d >= 2:
                overdue_review_48h.append({
                    "owner": ow, "shop_label": sh, "parent_asin": pa, "product_name": pname,
                    "push_date": pd, "days_overdue": wait_d, "target": str(fd.get("精确对象(活动/子体/货件)") or "")[:45],
                })

        # Recent rejections (within last 2 days) for AI iteration summary
        if st == "❌ 驳回" and (fbd in (anchor_date, yest_str, last_prev_date) or pd in (anchor_date, last_prev_date)):
            recent_rejections.append({
                "owner": ow, "shop_label": sh, "parent_asin": pa, "product_name": pname,
                "card_type": ct, "feedback": fb or "(未填驳回理由)", "theme": _classify_rejection_theme(fb),
                "date": fbd or pd,
            })

        if ow not in exec_pulse:
            continue
        ep = exec_pulse[ow]
        if pd == anchor_date and q == "🔥 今日主推":
            ep["today_pushed"] += 1
            if is_done:
                ep["today_done"] += 1
            else:
                ep["today_pending"] += 1
        elif pd == anchor_date and is_done:
            ep["today_done"] += 1

        if pd == last_prev_date and (q == "🔥 今日主推" or is_done):
            ep["prev_pushed"] += 1
            if is_done:
                ep["prev_done"] += 1
                if st == "✅ 已执行":
                    ep["prev_exec"] += 1
                elif st == "🔧 微调执行":
                    ep["prev_tune"] += 1
                elif st == "❌ 驳回":
                    ep["prev_rej"] += 1
            elif prio.startswith("🔴 P0"):
                ep["unhandled_p0_prev"] += 1
                unhandled_p0_recent.append({
                    "owner": ow, "shop_label": sh, "parent_asin": pa, "product_name": pname,
                    "card_type": ct, "push_date": pd,
                })

        if fbd in (anchor_date, yest_str, last_prev_date) and is_perfunctory_feedback(st, fb):
            ep["recent_perf"] += 1

    # Also detect mature deeply-losing products (profit_rate_7d < -25% and not marked clearance) as clearance-tag confirmation candidates
    fx_map = {"48-US": 1.0, "28-US": 1.0, "29-US": 1.0, "21-EU-UK": 1.27}
    top_cash_risks = []
    uncertain_owners = []
    for s in snaps:
        sh, pa = s["shop_label"], s["parent_asin"]
        fx = fx_map.get(sh, 1.08)
        if s.get("owner_uncertain"):
            uncertain_owners.append({
                "shop_label": sh, "parent_asin": pa, "short_name": s["short_name"],
                "units_7d": s.get("units_7d", 0), "ad_cost_7d": s.get("ad_cost_7d", 0.0),
                "avail": s.get("avail", 0),
            })
        if s.get("is_clearance") or s.get("mission_stage") in ("清库存", "停推/清仓观察"):
            continue
        pr = float(s.get("profit_rate_7d") or 0.0)
        pf_usd = float(s.get("profit_7d") or 0.0) * fx
        sales_usd = float(s.get("sales_7d") or 0.0) * fx
        dos = float(s.get("dos") or 999.0)
        if (s.get("mission_stage") != "新品冷启动") and pr <= -0.25 and sales_usd >= 80 and (sh, pa) not in clearance_candidates:
            p_stage = str((profiles.get(f"{sh}|{pa}") or {}).get("lifecycle_stage") or "")
            if p_stage != "清库存/停推":
                clearance_candidates[(sh, pa)] = {
                    "shop_label": sh, "parent_asin": pa, "product_name": s["short_name"], "owner": s["owner"],
                    "reason": f"成熟品7d净利率 {pr*100:.1f}%（周亏约${abs(pf_usd):.0f}），请确认是否改标「清库存/停推」",
                }
        # Top cash-bleed or high-revenue imminent stockout bottom-line alerts
        if pf_usd <= -150.0:
            top_cash_risks.append({
                "kind": "大额周亏", "score": abs(pf_usd), "owner": s["owner"],
                "shop_label": sh, "parent_asin": pa, "short_name": s["short_name"],
                "detail": f"7d净亏 ${abs(pf_usd):.0f}（净利率 {pr*100:.1f}%，广告 ${float(s.get('ad_cost_7d') or 0)*fx:.0f}）",
            })
        elif dos < 10.0 and sales_usd >= 500.0 and int(s.get("avail") or 0) > 0:
            top_cash_risks.append({
                "kind": "大单品临断", "score": sales_usd * 0.45, "owner": s["owner"],
                "shop_label": sh, "parent_asin": pa, "short_name": s["short_name"],
                "detail": f"周销 ${sales_usd:.0f}（净利率 {pr*100:.1f}%），可售仅 {s['avail']} 件({dos:.1f}天)/在途 {s.get('in_transit', 0)}",
            })

    top_cash_risks.sort(key=lambda x: -x["score"])
    top_cash_risks = top_cash_risks[:4]

    # Top 3 verified positive playbooks (prefer pure attribution S-tier)
    pos_pbs = [p for p in playbooks if p.get("playbook_type") == "✅ 正向有效动作"]
    top_wins = pos_pbs[:3]

    # Rejection theme counts
    rej_themes = Counter(r["theme"] for r in recent_rejections)

    # v3.7.1 Daily Top-3 Data-Driven Strategic Inspirations (live business results + operator feedback -> AI Zhongtai evolution!)
    top3_inspirations = generate_top3_inspirations(
        anchor_date, snaps, full, live_recs, recent_rejections, clearance_candidates,
        top_cash_risks, pos_pbs, review_cards, exec_pulse,
    )

    # URLs
    tid = cfg.get("v33_table_id", "")
    vmap = cfg.get("v33_views") or {}
    prof_tid = cfg.get("v33_profile_table_id", "")
    prof_vmap = cfg.get("v33_profile_views") or {}
    pb_tid = cfg.get("v33_playbook_table_id", "")

    wb_base = str(cfg.get("workbench_base_url") or "").rstrip("/")
    claim_vid = prof_vmap.get("❓ 待确认责任运营(请填写)", "")
    prof_url = f"{BASE_URL}?table={prof_tid}" if prof_tid else f"{BASE_URL}?table={tid}"
    claim_url = f"{BASE_URL}?table={prof_tid}&view={claim_vid}" if (prof_tid and claim_vid) else prof_url
    done_vid = vmap.get("✅ 今日已完成反馈") or vmap.get("✅ 已处理与反馈留存", "")
    done_url = f"{BASE_URL}?table={tid}&view={done_vid}" if (tid and done_vid) else f"{BASE_URL}?table={tid}"
    pb_url = f"{BASE_URL}?table={pb_tid}" if pb_tid else f"{BASE_URL}?table={tid}"

    # ---- BUILD EXECUTIVE MARKDOWN BRIEF ----
    lines = [
        f"# 📋 灵犀主管每日决策简报（{anchor_date} · 宋萧帆专属）",
        "",
        f"> **定位**：替代翻看 700+ 行验收红榜，**60 秒只看“团队节奏 + 需主管拍板项 + 恶化回流进度 + 驳回汇总”**。",
        f"> 基准对比日：`{last_prev_date}`｜实时采集时间：`{datetime.now(CST).strftime('%Y-%m-%d %H:%M')}`｜纳管范围：灵犀 8 店全量 **{len(snaps)}** 款活跃父体",
        "",
        "---",
        "",
        "## 一、团队执行节奏（昨日/今日完成度）",
        "",
        "| 责任运营 | 最近完整推卡日（" + last_prev_date + "）完成度 | 今日（" + anchor_date + "）已完成 / 待处理 | 近2日敷衍待补(<4字) | 漏掉未处理P0 |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    for ow in OPS_OWNERS:
        ep = exec_pulse[ow]
        prev_rate = f"{ep['prev_done']}/{ep['prev_pushed']}（执行{ep['prev_exec']}·微调{ep['prev_tune']}·驳回{ep['prev_rej']}）" if ep["prev_pushed"] else "—（暂无昨日待办）"
        lines.append(
            f"| **{ow}** | {prev_rate} | **{ep['today_done']}** 已填 / **{ep['today_pending']}** 待办 | {ep['recent_perf']} | {'🔴 ' + str(ep['unhandled_p0_prev']) if ep['unhandled_p0_prev'] else '✅ 0'} |"
        )
    lines.append("")

    # Section 2: Decisions Needed Today
    lines.extend([
        "---",
        "",
        "## 二、今日需主管拍板确认（仅列核心事项）",
        "",
    ])
    dec_no = 0
    if uncertain_owners:
        dec_no += 1
        lines.append(f"### {dec_no}. ❓ 新品归属待认领（{len(uncertain_owners)} 款）")
        for u in uncertain_owners:
            lines.append(f"- **`{u['shop_label']}` {u['parent_asin']}**（{u['short_name']}）：7d销 {u['units_7d']} 件 / 广告 \${u['ad_cost_7d']:.1f} / 可售 {u['avail']} 件")
        lines.append(f"- 👉 **一键认领**：打开 [🧬 单品规格档案 · 待确认责任运营视图]({claim_url})，在 `人工确认·责任运营` 列勾选归属（或选 `非灵犀/不纳管`）。\n")

    if clearance_candidates:
        dec_no += 1
        cc_list = list(clearance_candidates.values())[:6]
        lines.append(f"### {dec_no}. 🏷️ 疑似清库存/停推品待打标确认（{len(clearance_candidates)} 款，打标后彻底停推补货与亏损噪音）")
        for cc in cc_list:
            lines.append(f"- **`{cc['shop_label']}` {cc['parent_asin']}**（{cc['product_name']}｜{cc['owner']}）：{cc['reason']}")
        lines.append(f"- 👉 **一键打标**：在 [🧬 单品规格档案]({prof_url}) 的 **`人工标注·产品阶段(清库存打标)`** 列选 `清库存/停推`，系统次日即刻永久静默该品。\n")

    if overdue_review_48h:
        dec_no += 1
        lines.append(f"### {dec_no}. 🚨 超 48h 未提交 T+7 恶化复盘（需主管点名督办：{len(overdue_review_48h)} 项）")
        for ov in overdue_review_48h[:5]:
            lines.append(f"- **[{ov['owner']}] `{ov['shop_label']}` {ov['parent_asin']}**（{ov['product_name']}）：{ov['push_date']} 派发已超 **{ov['days_overdue']} 天** 未填复盘结论")
        lines.append("")

    if top_cash_risks:
        dec_no += 1
        lines.append(f"### {dec_no}. 💰 全盘资金/断货底线 Top {len(top_cash_risks)} 红灯（知情即可，已派发 P0 卡）")
        for cr in top_cash_risks:
            lines.append(f"- **[{cr['kind']}｜{cr['owner']}] `{cr['shop_label']}` {cr['parent_asin']}**（{cr['short_name']}）：{cr['detail']}")
        lines.append("")

    if dec_no == 0:
        lines.append("- ✅ 今日无待拍板升级异常，团队自主闭环运行正常。\n")

    # Section 3: T+7 Auto-Bounce-Back & Wins
    lines.extend([
        "---",
        "",
        "## 三、T+7 效果验真与恶化自动回流闭环（主管无需再盯红榜）",
        "",
        f"- **🔁 T+7 恶化已自动派发给对应运营复盘（共 {len(review_cards)} 项，每人每日最多领 2 张，48h 未写才升级给主管）**：",
    ])
    if review_cards:
        for rc in review_cards[:6]:
            lines.append(f"  - **[{rc['owner']}] `{rc['shop_label']}` {rc['parent_asin']}**（{rc['product_name']}）→ 已推送《`复盘整改·T+7效果恶化复盘`》至其今日待办（{rc['trigger_evidence'][:95]}…）")
    else:
        lines.append("  - ✅ 当前无新增待复盘 T+7 恶化项。")

    lines.append(f"- **🏆 有效动作沉淀库累计 {len(pos_pbs)} 条（S级 {vrep.get('s_tier_count', 0)} · A级 {vrep.get('a_tier_count', 0)}）**，最新标杆 Top 3：")
    for w in top_wins:
        lines.append(f"  - **[{w.get('tier')}|{w.get('owner')}]** {w.get('title')} → {str(w.get('delta_text') or '')[:90]}")
    lines.append("")

    # Section 4: Operator Rejections / System Feedback
    lines.extend([
        "---",
        "",
        "## 四、近 2 日运营驳回 / 系统口径反馈自动汇总（供周度 AI 迭代）",
        "",
    ])
    if recent_rejections:
        theme_str = "｜".join(f"{k}: **{v}** 条" for k, v in rej_themes.most_common())
        lines.append(f"- 共收集 **{len(recent_rejections)}** 条驳回反馈：{theme_str}")
        for rj in recent_rejections[:6]:
            lines.append(f"  - `[{rj['owner']}|{rj['theme']}]` {rj['shop_label']} {rj['parent_asin']}（{rj['card_type']}）：{rj['feedback'][:70]}")
    else:
        lines.append("- 近 2 日无新增运营驳回报错。")

    lines.extend([
        "",
        "---",
        "",
        "## 五、💡 今日 3 个高价值灵感（基于实盘经营结果 + 运营反馈，直指 AI 中台进化）",
        "",
    ])
    for idx_i, ins in enumerate(top3_inspirations, 1):
        lines.append(f"### 灵感 {idx_i}｜{ins['tag']}：{ins['title']}")
        lines.append(f"- **📌 今日实盘依据**：{ins['evidence']}")
        lines.append(f"- **🚀 中台升级 / 经营打法**：{ins['proposal']}")
        lines.append("")

    lines.extend([
        "---",
        f"**直达入口**：[❓ 认领新品/清仓打标(单品档案)]({claim_url}) ｜ [✅ 今日已完成反馈]({done_url}) ｜ [🏆 有效动作沉淀库]({pb_url})",
        "",
    ])

    md_text = "\n".join(lines)
    dated_md = os.path.join(DATA_DIR, f"主管每日决策简报_{anchor_date.replace('-', '')}.md")
    with open(dated_md, "w", encoding="utf-8") as f:
        f.write(md_text)
    with open(OUT_MD_LATEST, "w", encoding="utf-8") as f:
        f.write(md_text)

    brief_json = {
        "anchor_date": anchor_date,
        "last_prev_date": last_prev_date,
        "generated_at": datetime.now(CST).isoformat(),
        "total_active_asins": len(snaps),
        "exec_pulse": exec_pulse,
        "uncertain_owners": uncertain_owners,
        "clearance_candidates": list(clearance_candidates.values()),
        "overdue_review_48h": overdue_review_48h,
        "top_cash_risks": top_cash_risks,
        "review_bounce_cards_count": len(review_cards),
        "review_bounce_preview": [{"owner": c["owner"], "shop_label": c["shop_label"], "parent_asin": c["parent_asin"], "product_name": c["product_name"]} for c in review_cards[:6]],
        "recent_rejections_count": len(recent_rejections),
        "rejection_themes": dict(rej_themes),
        "top3_inspirations": top3_inspirations,
        "urls": {"claim_url": claim_url, "prof_url": prof_url, "done_url": done_url, "pb_url": pb_url, "workbench_url": wb_base},
        "md_path": dated_md,
    }
    json.dump(brief_json, open(OUT_JSON_LATEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return brief_json, md_text


def build_feishu_executive_card(brief):
    ep = brief["exec_pulse"]
    pulse_lines = []
    for ow in OPS_OWNERS:
        x = ep[ow]
        p_txt = f"{x['prev_done']}/{x['prev_pushed']}" if x["prev_pushed"] else "—"
        pulse_lines.append(
            f"• **{ow}**：今日 **{x['today_done']}** 已填 / **{x['today_pending']}** 待办｜上日 {p_txt}｜敷衍 {x['recent_perf']}｜漏P0 {x['unhandled_p0_prev']}"
        )

    dec_lines = []
    if brief["uncertain_owners"]:
        u_s = "、".join(f"`{u['shop_label']}` {u['parent_asin']}" for u in brief["uncertain_owners"][:4])
        dec_lines.append(f"• ❓ **新品归属待认领（{len(brief['uncertain_owners'])}款）**：{u_s}")
    if brief["clearance_candidates"]:
        c_s = "、".join(f"`{c['shop_label']}` {c['parent_asin']}({c['owner']})" for c in brief["clearance_candidates"][:4])
        dec_lines.append(f"• 🏷️ **清库存/停推待打标（{len(brief['clearance_candidates'])}款）**：{c_s}")
    if brief["overdue_review_48h"]:
        o_s = "、".join(f"{o['owner']}:{o['parent_asin']}({o['days_overdue']}天)" for o in brief["overdue_review_48h"][:3])
        dec_lines.append(f"• 🚨 **超48h未写T+7复盘（{len(brief['overdue_review_48h'])}项）**：{o_s}")
    for cr in brief["top_cash_risks"][:3]:
        dec_lines.append(f"• 💰 **{cr['kind']}({cr['owner']})**：`{cr['shop_label']}` {cr['parent_asin']} — {cr['detail']}")
    if not dec_lines:
        dec_lines.append("• ✅ 今日无待拍板升级异常。")

    rb_n = brief["review_bounce_cards_count"]
    rb_line = (
        f"🔁 **{rb_n} 项 T+7 恶化已自动派回对应运营的今日待办**（要求48h内填3点复盘结论，超时才升级主管）"
        if rb_n else "✅ 当前无新增 T+7 恶化需回流复盘"
    )
    rej_n = brief["recent_rejections_count"]
    rej_line = (
        f"🛠️ 近2日驳回报错 **{rej_n}** 条（" + " / ".join(f"{k}:{v}" for k, v in list((brief["rejection_themes"] or {}).items())[:3]) + "）"
        if rej_n else "🛠️ 近2日无新增系统驳回报错"
    )
    insp_lines = []
    for idx_i, ins in enumerate(brief.get("top3_inspirations") or [], 1):
        insp_lines.append(
            f"**{idx_i}. [{ins['tag']}] {ins['title']}**\n"
            f"   • 依据：{ins['evidence'][:110]}\n"
            f"   • 方向：{ins['proposal'][:125]}"
        )
    urls = brief["urls"]
    exec_actions = [
        {"tag": "button", "text": {"tag": "plain_text", "content": "❓ 认领新品 / 清仓打标"}, "type": "primary", "url": urls["claim_url"]},
        {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 查看今日已完成反馈"}, "type": "default", "url": urls["done_url"]},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🏆 有效动作沉淀库"}, "type": "default", "url": urls["pb_url"]},
    ]
    if urls.get("workbench_url"):
        exec_actions.insert(0, {"tag": "button", "text": {"tag": "plain_text", "content": "🖥️ 打开单品360°工作台"}, "type": "primary", "url": urls["workbench_url"]})
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": f"📋 灵犀主管每日决策简报（{brief['anchor_date']} · 宋萧帆专属）",
                },
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": "**一、团队执行节奏（无需翻红榜）**\n" + "\n".join(pulse_lines)}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": "**二、今日需拍板确认（仅核心事项）**\n" + "\n".join(dec_lines)}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"**三、T+7 闭环与驳回信号**\n• {rb_line}\n• {rej_line}"}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": "**四、💡 今日 3 个高价值灵感（优化 AI 运营中台）**\n" + ("\n".join(insp_lines) if insp_lines else "• 暂无新增灵感")}},
                {
                    "tag": "action",
                    "actions": exec_actions,
                },
            ],
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchor-date", default="", help="Override YYYY-MM-DD anchor date.")
    ap.add_argument("--send", action="store_true", help="Send Feishu card to `manager_webhook_url` (if configured in feishu_lingxi.json).")
    ap.add_argument("--send-to-group", action="store_true", help="Explicitly send manager brief to main group `webhook_url`.")
    args = ap.parse_args()

    anchor = args.anchor_date or os.environ.get("LINGXI_ANCHOR_DATE") or date.today().isoformat()
    brief, _md = build_manager_brief(anchor)
    card = build_feishu_executive_card(brief)
    print(f"MANAGER_BRIEF_READY: {brief['md_path']}", flush=True)
    print(f"  uncertain={len(brief['uncertain_owners'])} | clearance_cands={len(brief['clearance_candidates'])} | overdue48h={len(brief['overdue_review_48h'])} | bounce_back={brief['review_bounce_cards_count']} | rej={brief['recent_rejections_count']}", flush=True)

    cfg = _load_json(CONFIG_PATH, {})
    target_hook = None
    if args.send and cfg.get("manager_webhook_url"):
        target_hook = cfg["manager_webhook_url"]
    elif args.send_to_group and cfg.get("webhook_url"):
        target_hook = cfg["webhook_url"]

    if target_hook:
        req = urllib.request.Request(
            target_hook,
            data=json.dumps(card, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        print("MANAGER_BRIEF_PUSH_RESULT:", json.dumps(res, ensure_ascii=False), flush=True)
    else:
        print("MANAGER_BRIEF_CARD_DRYRUN_OK:", card["card"]["header"]["title"]["content"], flush=True)


if __name__ == "__main__":
    main()
