# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v3.3 Dynamic Daily Interactive Feishu Group Card Pusher
- 100% dynamic: zero hardcoded dates or product highlights!
- Reads latest merged cards (`lingxi_v33_full_cards_latest.json`) and Bitable view links from ~/.gemini/config/feishu_lingxi.json.
- Enforces Lingxi-ONLY 8-shop isolation before pushing.
- Supports `--dry-run` (prints card summary without posting to webhook).
"""
import argparse
import io
import json
import os
import urllib.request

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
CARDS_JSON_LATEST = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_full_cards_latest.json")
CARDS_JSON_FALLBACK = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_full_cards_20261215.json")
BASE_URL = "https://zvg57n9f64h.feishu.cn/base/CYgDbspOKaEfw1sha97cXWrOn7e"
ALLOWED_SHOPS = {"48-US", "28-US", "29-US", "21-EU-DE", "21-EU-UK", "21-EU-FR", "21-EU-ES", "21-EU-IT"}


def post_json(url, payload):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def pick_view(vmap, candidates):
    for name in candidates:
        if name in vmap:
            return vmap[name]
    return next(iter(vmap.values()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Build & validate card without posting to Feishu webhook.")
    args = ap.parse_args()

    cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
    cards_path = CARDS_JSON_LATEST if os.path.exists(CARDS_JSON_LATEST) else CARDS_JSON_FALLBACK
    data = json.load(open(cards_path, encoding="utf-8"))
    meta = data["meta"]
    push_cards = data.get("push_queue") or []
    backlog_cards = data.get("backlog_pool") or []
    all_cards = push_cards + backlog_cards

    # Hard Lingxi-only isolation check
    for c in all_cards:
        sh = c["shop_label"]
        assert (sh in ALLOWED_SHOPS) or sh.startswith("21-EU("), f"ISOLATION VIOLATION: {sh}"

    tid = cfg["v33_table_id"]
    vmap = cfg["v33_views"]
    vurl = lambda cands: f"{BASE_URL}?table={tid}&view={pick_view(vmap, cands)}"

    op_stats = {}
    for op in ("林倩芬", "孙子琴", "黄柳怡", "肖雨(21EU)"):
        p_sub = [c for c in push_cards if c["owner"] == op]
        a_sub = [c for c in all_cards if c["owner"] == op]
        op_stats[op] = {
            "push": len(p_sub), "all": len(a_sub),
            "p0": sum(1 for c in p_sub if c["priority"] == "🔴 P0"),
            "p1": sum(1 for c in p_sub if c["priority"] == "🟡 P1"),
            "p2": sum(1 for c in p_sub if c["priority"] == "🟢 P2"),
            "neg": sum(1 for c in a_sub if c["card_type"].startswith("广告否词")),
            "opp": sum(1 for c in a_sub if c["card_type"].startswith("机会词")),
        }

    t_all = meta.get("all_by_type") or {}
    f_all = meta.get("all_by_family") or {}
    neg_exact = t_all.get("广告否词·高耗0单否词", 0)
    neg_phrase = t_all.get("广告否词·词根词组否定", 0)
    opp_cnt = f_all.get("🔎 机会词加投", 0)
    rank_cnt = t_all.get("核心词自然位·排名下降预警", 0)
    fee_cnt = t_all.get("配送费变动·申请重测", 0)
    price_cnt = f_all.get("🏷️ 价格/促销", 0)
    inv_cnt = f_all.get("📦 库存预警", 0)
    rev_cnt = f_all.get("⭐ 评论变动", 0)
    list_cnt = f_all.get("🚨 Listing异常", 0)

    # Dynamic Top-5 daily highlights across distinct high-value card types
    highlights = []
    for icon, label, pred in (
        ("🚨", "Listing异常", lambda c: c["card_type"].startswith("Listing异常")),
        ("📏", "配送费重测", lambda c: c["card_type"] == "配送费变动·申请重测"),
        ("✂️", "精准否词止血", lambda c: c["card_type"] == "广告否词·高耗0单否词"),
        ("🧩", "词根词组否定", lambda c: c["card_type"] == "广告否词·词根词组否定"),
        ("🏷️", "竞品锚定调价", lambda c: c["card_type"].startswith("价格策略·竞品锚定")),
    ):
        hit = next((c for c in all_cards if pred(c)), None)
        if hit:
            highlights.append(f"• {icon} **{label}**：`{hit['shop_label']}` **{hit['product_name']}** — {hit['trigger_evidence'][:78]}")

    anchor = meta.get("anchor_date", "")
    silenced_cnt = meta.get("silenced_3d_count", 0)
    vs = meta.get("verification_summary") or {}
    vg = vs.get("grade_counts") or {}
    eff_cnt = vg.get("🟢 T+7显著有效(已沉淀)", 0)
    t3_eff = vg.get("🟢 T+3显著有效", 0)
    imp_cnt = vg.get("🟡 初步改善(待T+7复核)", 0)
    bad_cnt = vg.get("🔴 无效/恶化(需复盘)", 0)
    mfc = vs.get("manager_focus_counts") or {}
    perf_cnt = mfc.get("⚠️ 敷衍待补动作", 0)
    pit_cnt = vs.get("pitfall_count", bad_cnt)
    pb_tid = cfg.get("v33_playbook_table_id", "")
    pb_url = f"{BASE_URL}?table={pb_tid}" if pb_tid else f"{BASE_URL}?table={tid}"
    prof_tid = cfg.get("v33_profile_table_id", "")
    prof_vmap = cfg.get("v33_profile_views") or {}
    prof_url = f"{BASE_URL}?table={prof_tid}" if prof_tid else f"{BASE_URL}?table={tid}"
    claim_vid = prof_vmap.get("❓ 待确认责任运营(请填写)")
    claim_url = f"{BASE_URL}?table={prof_tid}&view={claim_vid}" if (prof_tid and claim_vid) else prof_url
    uncertain_list = meta.get("uncertain_owner_asins") or []
    uncertain_block = ""
    if uncertain_list:
        u_items = "、".join(f"`{u['shop_label']}` **{u['parent_asin']}**(7d销{u['units_7d']}件)" for u in uncertain_list[:6])
        if len(uncertain_list) > 6:
            u_items += f" 等共{len(uncertain_list)}款"
        uncertain_block = f"\n❓ **归属待认领新品（{len(uncertain_list)} 款，请点下方按钮填写责任运营）**：{u_items}"
    rb_cnt = int(meta.get("review_bounce_cards_count") or 0)
    verify_line = (
        f"\n🔇 分级静默跳过 **{silenced_cnt}** 张｜🔬 T+3/T+7 复盘：🟢 有效沉淀 **{eff_cnt}**"
        + (f"（T+3有效 **{t3_eff}**）" if t3_eff else "")
        + f" · 🟡 改善 **{imp_cnt}** · 🔁 T+7恶化已回流运营复盘 **{rb_cnt}** 项"
        + (f" · ⚠️ 敷衍待补 **{perf_cnt}**" if perf_cnt else "")
        + uncertain_block
    )
    wb_base = str(cfg.get("workbench_base_url") or "").rstrip("/")
    card_actions = [
        {"tag": "button", "text": {"tag": "plain_text", "content": "📌 林倩芬飞书备份表"}, "type": "default", "url": vurl(["📌 林倩芬今日待办(Top20)", "📌 林倩芬全部待办"])},
        {"tag": "button", "text": {"tag": "plain_text", "content": "📌 孙子琴飞书备份表"}, "type": "default", "url": vurl(["📌 孙子琴今日待办(Top20)", "📌 孙子琴全部待办"])},
        {"tag": "button", "text": {"tag": "plain_text", "content": "📌 黄柳怡飞书备份表"}, "type": "default", "url": vurl(["📌 黄柳怡今日待办(Top20)"])},
        {"tag": "button", "text": {"tag": "plain_text", "content": "📌 肖雨飞书备份表(21EU)"}, "type": "default", "url": vurl(["📌 肖雨今日待办(21EU·Top20)", "📌 肖雨全部待办(21EU)"])},
        {"tag": "button", "text": {"tag": "plain_text", "content": "✅ 今日已完成反馈"}, "type": "default", "url": vurl(["✅ 今日已完成反馈", "✅ 已处理与反馈留存"])},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🧬 单品规格档案(飞书备份)"}, "type": "default", "url": prof_url},
        {"tag": "button", "text": {"tag": "plain_text", "content": "🏆 有效动作沉淀库"}, "type": "default", "url": pb_url},
    ]
    if wb_base:
        card_actions.insert(0, {"tag": "button", "text": {"tag": "plain_text", "content": "🖥️ 进入AI中台工作台处理待办(自动同步飞书)"}, "type": "primary", "url": wb_base})
    if uncertain_list:
        card_actions.insert(1 if wb_base else 0, {
            "tag": "button",
            "text": {"tag": "plain_text", "content": f"❓ 认领待分配新品({len(uncertain_list)})"},
            "type": "danger",
            "url": claim_url,
        })
    card = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "indigo",
                "title": {
                    "tag": "plain_text",
                    "content": f"📊 灵犀AI中台 v4.1 每日行动提醒（{anchor} · 主推 {len(push_cards)} 张 / 池内 {len(all_cards)} 张）",
                },
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "**一、今日 11 大类行动卡全景（健康净利线 ≥10%｜已保留昨日已填运营反馈）**\n"
                            f"📦 库存 **{inv_cnt}**｜✂️ 否词 **{neg_exact+neg_phrase}**（精准 {neg_exact} + 词根词组否定 {neg_phrase}）｜🔎 机会词 **{opp_cnt}**｜📉 自然位 **{rank_cnt}**｜🏷️ 价格/促销 **{price_cnt}**｜📏 配送费重测 **{fee_cnt}**｜⭐ 评论 **{rev_cnt}**｜🚨 Listing异常 **{list_cnt}**"
                            + verify_line
                        ),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": "**二、今日高价值优先靶点**\n" + ("\n".join(highlights) if highlights else "• 今日无新增 P0 突发异常"),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "**三、今日分人精选主推（每人 20 张均衡配额 · 单 ASIN ≤3 · 单类 ≤4）**\n"
                            f"• **林倩芬（48-US 等）**：今日主推 **{op_stats['林倩芬']['push']}** 张（🔴P0 {op_stats['林倩芬']['p0']} / 🟡P1 {op_stats['林倩芬']['p1']} / 🟢P2 {op_stats['林倩芬']['p2']}｜池内共 {op_stats['林倩芬']['all']} 张，含否词 {op_stats['林倩芬']['neg']} · 机会词 {op_stats['林倩芬']['opp']}）\n"
                            f"• **孙子琴（28/29-US）**：今日主推 **{op_stats['孙子琴']['push']}** 张（🔴P0 {op_stats['孙子琴']['p0']} / 🟡P1 {op_stats['孙子琴']['p1']} / 🟢P2 {op_stats['孙子琴']['p2']}｜池内共 {op_stats['孙子琴']['all']} 张，含否词 {op_stats['孙子琴']['neg']} · 机会词 {op_stats['孙子琴']['opp']}）\n"
                            f"• **黄柳怡（28-US 等）**：今日主推 **{op_stats['黄柳怡']['push']}** 张（🔴P0 {op_stats['黄柳怡']['p0']} / 🟡P1 {op_stats['黄柳怡']['p1']} / 🟢P2 {op_stats['黄柳怡']['p2']}｜池内共 {op_stats['黄柳怡']['all']} 张，含否词 {op_stats['黄柳怡']['neg']} · 机会词 {op_stats['黄柳怡']['opp']}）\n"
                            f"• **肖雨（21-EU 五站）**：今日主推 **{op_stats['肖雨(21EU)']['push']}** 张（🔴P0 {op_stats['肖雨(21EU)']['p0']} / 🟡P1 {op_stats['肖雨(21EU)']['p1']} / 🟢P2 {op_stats['肖雨(21EU)']['p2']}｜池内共 {op_stats['肖雨(21EU)']['all']} 张，含否词 {op_stats['肖雨(21EU)']['neg']} · 机会词 {op_stats['肖雨(21EU)']['opp']}）"
                        ),
                    },
                },
                {
                    "tag": "action",
                    "actions": card_actions,
                },
                {
                    "tag": "note",
                    "elements": [
                        {
                            "tag": "plain_text",
                            "content": f"操作路径：推荐直接点击「🖥️ 进入AI中台工作台」按单品看全盘+填执行动作/完善单品档案（提交后实时回写飞书台账与T+3/T+7回测库）｜飞书推送保留提醒与监督作用",
                        }
                    ],
                },
            ],
        },
    }

    if args.dry_run:
        print("DRY-RUN CARD OK:", card["card"]["header"]["title"]["content"])
        return

    res = post_json(cfg["webhook_url"], card)
    print("WEBHOOK_PUSH_RESULT:", json.dumps(res, ensure_ascii=False))
    assert res.get("code", res.get("StatusCode", -1)) == 0, f"Push failed: {res}"
    print("SUCCESS: v3.3 daily interactive card delivered to Lingxi Feishu group!")


if __name__ == "__main__":
    main()
