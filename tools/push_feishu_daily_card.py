# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) Daily Executive Action Card Pusher (Feishu Group Interactive Card v3.1)
- Strictly asserts company data isolation (non_lingxi_shop_count == 0; ZERO Dingfeng or other Yajie stores).
- Loads webhook_url & Bitable tokens strictly from ~/.gemini/config/feishu_lingxi.json (ZERO hardcoded secrets).
- Links directly to each operator's minimalist 10-column view in the active Feishu Bitable.
"""

import io
import json
import os
import urllib.request
from collections import Counter

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
AUDIT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
BASE_URL = "https://zvg57n9f64h.feishu.cn/base/CYgDbspOKaEfw1sha97cXWrOn7e"


def post_json(url, payload, headers=None):
    hdrs = {"Content-Type": "application/json; charset=utf-8"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=hdrs,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_card(cfg, audit, live_rows):
    # Hard company data isolation assertion
    iso = audit["scorecard"]["isolation_check"]
    assert iso["non_lingxi_shop_count"] == 0, "ISOLATION VIOLATION: non-Lingxi shop detected!"
    allowed_shops = {"48-US", "28-US", "29-US", "21-EU-DE", "21-EU-UK", "21-EU-FR", "21-EU-ES", "21-EU-IT"}
    for a in audit["asins"]:
        assert a["shop_label"] in allowed_shops, f"ISOLATION VIOLATION: {a['shop_label']}"

    pbc = audit["portfolio_by_currency"]
    usd = pbc["USD"]
    eur = pbc["EUR"]
    gbp = pbc["GBP"]
    sc = audit["scorecard"]
    win7 = audit["meta"]["windows"]["7d"]

    # Live per-operator counts from tblzDYyvU7IlASz3
    op_stats = {}
    for op in ("林倩芬", "孙子琴", "肖雨(21EU)"):
        sub = [r["fields"] for r in live_rows if r["fields"].get("责任运营") == op and r["fields"].get("处理状态") == "待处理"]
        p0 = sum(1 for x in sub if "P0" in str(x.get("优先级", "")))
        p1 = sum(1 for x in sub if "P1" in str(x.get("优先级", "")))
        p2 = sum(1 for x in sub if "P2" in str(x.get("优先级", "")))
        op_stats[op] = {"total": len(sub), "p0": p0, "p1": p1, "p2": p2}

    tid = cfg["active_table_id"]
    vmap = cfg["active_views"]
    vurl = lambda vname: f"{BASE_URL}?table={tid}&view={vmap[vname]}"

    # Top 3 zero-stock promoted bleeders
    top_oos = [x for x in audit["promoted_oos_radar"] if x["available"] == 0][:3]
    oos_lines = []
    for x in top_oos:
        ho = x["sibling_handover"][0].split("(")[0] if x["sibling_handover"] else "等在途"
        oos_lines.append(
            f"• `{x['shop_label']}` **{x['parent_asin']}** → 零库存子体 `{x['child_asin']}` 仍在 {x['active_campaign_count']} 个活动7日空烧 **${x['ad_cost_7d']:.0f}**（交接给 `{ho}`）"
        )

    card = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": f"📊 灵犀运营中台 v3.1 每日行动早报（成熟7日 {win7[0][5:]}~{win7[1][5:]}）",
                },
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "**一、三币种独立经营大盘（已剥离 UK 英镑口径，严禁跨币种混加）**\n"
                            f"🇺🇸 **美区三店 (USD·36款)**：销 **{usd['units_7d']:,}** 件｜净销 **${usd['sales_net_7d']:,.0f}**｜广告 **${usd['ad_cost_7d']:,.0f}** (TACOS {usd['tacos_7d']*100:.1f}%，SB/SBV占{usd['ad_cost_sb_sbv_7d']/usd['ad_cost_7d']*100:.0f}%)｜净利 **${usd['profit_7d']:,.0f}** ({usd['profit_rate_7d']*100:.1f}%)｜亏损 **{usd['loss_asin_count']}** 款\n"
                            f"🇪🇺 **欧元区 DE/FR/ES (EUR·10款)**：销 **{eur['units_7d']:,}** 件｜净销 **€{eur['sales_net_7d']:,.0f}**｜广告 **€{eur['ad_cost_7d']:,.0f}** (TACOS {eur['tacos_7d']*100:.1f}%)｜净利 **€{eur['profit_7d']:,.0f}** (**{eur['profit_rate_7d']*100:.1f}%**)\n"
                            f"🇬🇧 **英国站 UK (GBP·10款)**：销 **{gbp['units_7d']:,}** 件｜净销 **£{gbp['sales_net_7d']:,.0f}**｜广告 **£{gbp['ad_cost_7d']:,.0f}** (TACOS {gbp['tacos_7d']*100:.1f}%)｜净利 **£{gbp['profit_7d']:,.0f}** ({gbp['profit_rate_7d']*100:.1f}%)"
                        ),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "**二、今日最值钱止血靶点（精准到具体子体 / 具体活动）**\n"
                            + "\n".join(oos_lines)
                            + "\n• 🎯 **站外失血止损**：`48-US` **B0FJMB6LZ1**「E0032-增加曝光量」站外7日烧 **$234** 仅出 8 单（CPA $29.3）→ 立即切 `MINIMIZE_SPEND`\n"
                            + "• 💰 **整体亏损止血**：`29-US` **B0HC5MQCS9** 7日净亏 **-$232**（TACOS 94%）；`28-US` **B0HP8ZDZPC** 新品亏 **-$153** 且主推仅剩 7 件\n"
                            + "• 🔍 **退货陡升查VOC**：`48-US` **B0FC2977KX**（7日退 **7.4%**↑/79件）与 **B0H11RGSLX**（7日退 **13.7%**↑/51件）"
                        ),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "**三、今日分人待办清单（新版极简 10 列台账 · 已自动屏蔽 7 款清库存）**\n"
                            f"• **林倩芬（48-US 等）**：待办 **{op_stats['林倩芬']['total']}** 款（🔴P0 **{op_stats['林倩芬']['p0']}** / 🟡P1 {op_stats['林倩芬']['p1']} / 🟢P2 {op_stats['林倩芬']['p2']}）— 优先停 `B0H1LR2M4Z` / `B0H2JBWG4L` 零库存子体、关 `B0FJMB6LZ1` 站外、止血 `B0HC5MQCS9`\n"
                            f"• **孙子琴（28/29-US）**：待办 **{op_stats['孙子琴']['total']}** 款（🔴P0 **{op_stats['孙子琴']['p0']}** / 🟡P1 {op_stats['孙子琴']['p1']} / 🟢P2 {op_stats['孙子琴']['p2']}）— 优先停 `B0FNMPQKCD` 零库存子体、控损 `B0HP8ZDZPC`、`B0F1YC356J` 已加量级防误杀锁\n"
                            f"• **肖雨（21-EU）**：待办 **{op_stats['肖雨(21EU)']['total']}** 款（🔴P0 **{op_stats['肖雨(21EU)']['p0']}** / 🟡P1 {op_stats['肖雨(21EU)']['p1']} / 🟢P2 {op_stats['肖雨(21EU)']['p2']}）— 优先修复英国站低利款 `B0HBVH6BQK` / `B0H48TJLMN` 与 DE 品控 `B0GD788ZJ2`"
                        ),
                    },
                },
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "📌 林倩芬今日待办"},
                            "type": "primary",
                            "url": vurl("📌 林倩芬今日待办"),
                        },
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "📌 孙子琴今日待办"},
                            "type": "primary",
                            "url": vurl("📌 孙子琴今日待办"),
                        },
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "📌 肖雨今日待办(21EU)"},
                            "type": "primary",
                            "url": vurl("📌 肖雨今日待办(21EU)"),
                        },
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "🚨 主管红榜(宋萧帆)"},
                            "type": "danger",
                            "url": vurl("🚨 主管验收红榜（宋萧帆）"),
                        },
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "📋 全部56款全景"},
                            "type": "default",
                            "url": vurl("📋 全部56款(按紧急度)"),
                        },
                    ],
                },
                {
                    "tag": "note",
                    "elements": [
                        {
                            "tag": "plain_text",
                            "content": (
                                f"隔离验真：非灵犀店铺=0｜v3.1升级生效：主推动态纠偏{sc['rule1_hero_deviations_caught']}款 · "
                                f"拦截小样本防误杀{sc['rule3_volume_lock_triggered_campaigns']}个活动 · 隔离清库存{sc['rule7_clearance_paused_filtered']}款｜"
                                "注：卖家精灵证书到期，1-3★差评请暂以亚马逊后台VOC复核"
                            ),
                        }
                    ],
                },
            ],
        },
    }
    return card


def main():
    cfg = json.loads(io.open(CONFIG_PATH, encoding="utf-8-sig").read())
    audit = json.load(open(AUDIT_JSON, encoding="utf-8"))

    # Fetch live rows from active minimalist table for exact count alignment
    tok = post_json(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]},
    )["tenant_access_token"]
    live_rows = get_json(
        f"https://open.feishu.cn/open-apis/bitable/v1/apps/{cfg['bitable_app_token']}/tables/{cfg['active_table_id']}/records?page_size=200",
        tok,
    )["data"]["items"]

    card = build_card(cfg, audit, live_rows)
    res = post_json(cfg["webhook_url"], card)
    print("WEBHOOK_PUSH_RESULT:", json.dumps(res, ensure_ascii=False))
    assert res.get("code", res.get("StatusCode", -1)) == 0, f"Feishu card push failed: {res}"
    print("SUCCESS: Interactive v3.1 card delivered to Lingxi Feishu group!")


if __name__ == "__main__":
    main()
