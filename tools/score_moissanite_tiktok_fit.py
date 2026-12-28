# -*- coding: utf-8 -*-
"""
Lingxi (GEMQUEEN) US Moissanite x FastMoss Live TikTok Fit Cross-Scoring Engine
Combines live Sellfox 30d/7d unit economics & quality metrics with live FastMoss Top 30 / Top 15 AD video / Top 11 shop benchmarks.
"""

import json

TOP20_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_moissanite_top20_tiktok_econ_20261215.json"
ALL_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_us_all_moissanite_20261215.json"
OUT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_moissanite_top5_strategy_20261215.json"


def classify_form(title):
    t = title.lower()
    if "flat back" in t or "flatback" in t:
        return "Flat Back Studs (平背耳钉)"
    if "halo" in t:
        return "Halo Studs (光环耳钉)"
    if "belly" in t:
        return "Belly Button Ring (肚脐环)"
    if "nose" in t:
        return "Nose Studs (鼻钉)"
    if "tennis bracelet" in t:
        return "Tennis Bracelet (网球手链)"
    if "tennis necklace" in t:
        return "Tennis Necklace (网球项链)"
    if "layered" in t and "necklace" in t:
        return "Layered Necklace (叠戴项链)"
    if "cross" in t and "necklace" in t:
        return "Cross Necklace (十字架项链)"
    if "leverback" in t:
        return "Leverback Earrings (杠杆扣耳钉)"
    if "hoop" in t:
        return "Half Hoop Earrings (半圈耳环)"
    if "3 pairs" in t or "5 pairs" in t:
        return "Multi-Pair Stud Set (多对套装)"
    if "clip on" in t or "magnetic" in t:
        return "Non-Pierced Clip/Mag (无耳洞)"
    if "earring" in t or "stud" in t:
        return "Classic Studs (经典耳钉)"
    if "ring" in t:
        return "Ring / Ring Set (戒指)"
    return "Classic Studs (经典耳钉)"


# FastMoss live demand & competition score (0..25) derived from 2026-12-15 Top 30 + Top 15 AD Videos + Top 11 Shops
FASTMOSS_FIT = {
    "Halo Studs (光环耳钉)": (24, "Top 30占4席累计GMV超$424万(Ucciyo $189万/Delzzad $215万/Yunselect +188%)"),
    "Flat Back Studs (平背耳钉)": (25, "Delzzad #22近28天暴涨+195.4%且仅22达人蓝海；视频7713415894281555214达54.6万播"),
    "Classic Studs (经典耳钉)": (23, "Top 30占40%(#1 Excook $31.5万/28d、#4 Delzzad $114万总销、#13 ATTA $45.6卖$12万)"),
    "Multi-Pair Stud Set (多对套装)": (22, "对标#1 Excook多款组合($31.5万/28d)与#12 Pure Jewelry(+308%)，礼赠客单稳"),
    "Layered Necklace (叠戴项链)": (21, "Top 30仅1款低价鱼线项链，中高端S925叠戴礼赠区无价格战内卷"),
    "Belly Button Ring (肚脐环)": (22, "Top 30直接莫桑石肚脐环=0款，Z世代穿刺话题互动高且无红海竞品"),
    "Tennis Bracelet (网球手链)": (24, "对标#26 ForeverVast +1,554%暴涨($13.4万/28d)及爆款视频7715326000401255694(240单)"),
    "Tennis Necklace (网球项链)": (22, "高客单$100+品牌光环锚点，对标ForeverVast $100单品"),
    "Ring / Ring Set (戒指)": (23, "Top 30占8席且视频#1/#2/#3全为戒指，但对尺码品控要求极高"),
    "Nose Studs (鼻钉)": (18, "穿刺细分配套款，适合与平背/肚脐环做跨品捆绑"),
    "Half Hoop Earrings (半圈耳环)": (16, "Top 30中非主力耳环形态，视觉冲击弱于Halo/平背"),
    "Leverback Earrings (杠杆扣耳钉)": (17, "类似#21 EOM垂坠耳环(+248%)，但需控制耳扣松动退货"),
    "Non-Pierced Clip/Mag (无耳洞)": (19, "痛点明确(无耳洞人群)，适合副线矩阵测素材"),
    "Cross Necklace (十字架项链)": (17, "礼品属性强但当前库存与动销深度不足"),
}

VISUAL_BRAND_SCORE = {
    "Halo Studs (光环耳钉)": 19,
    "Flat Back Studs (平背耳钉)": 20,  # Silicone ear model + sleep-pain upgrade demo
    "Classic Studs (经典耳钉)": 18,
    "Multi-Pair Stud Set (多对套装)": 18,
    "Layered Necklace (叠戴项链)": 19,  # 4.8★ luxury neckline gift look
    "Belly Button Ring (肚脐环)": 18,  # Strong Gen-Z visual body-jewelry try-on
    "Tennis Bracelet (网球手链)": 20,  # Ultimate diamond-tester & wrist flash hook
    "Tennis Necklace (网球项链)": 20,
    "Ring / Ring Set (戒指)": 19,
    "Nose Studs (鼻钉)": 15,
    "Half Hoop Earrings (半圈耳环)": 14,
    "Leverback Earrings (杠杆扣耳钉)": 16,
    "Non-Pierced Clip/Mag (无耳洞)": 17,
    "Cross Necklace (十字架项链)": 16,
}


def score_item(m):
    form = classify_form(m["title"])
    fm_score, fm_note = FASTMOSS_FIT.get(form, (15, "常规赛道"))

    # 2) Profit headroom & break-even ROAS (0..20)
    roas = m["tt_to_amz_be_roas"]
    max_cpa = m["tt_to_amz_max_cpa"]
    if roas <= 2.2:
        econ = 20
    elif roas <= 2.55:
        econ = 18
    elif roas <= 2.75:
        econ = 16
    elif roas <= 3.05:
        econ = 14
    elif roas <= 3.5:
        econ = 10
    else:
        econ = 6
    if max_cpa >= 11.0:
        econ = min(20, econ + 1)

    # 3) Brand & visual hook score (0..20)
    vis = VISUAL_BRAND_SCORE.get(form, 15)
    if m["rating"] >= 4.7:
        vis = min(20, vis + 1)

    # 4) Amazon conversion & quality moat (0..20) — strict penalty on <4.2★ or >10% return spike!
    conv_q = 0.0
    # CVR component (0..7)
    cvr = m["cvr_30d"]
    conv_q += 7 if cvr >= 9.0 else (6 if cvr >= 6.5 else (5 if cvr >= 5.0 else (3 if cvr >= 3.5 else 1)))
    # Rating component (0..7)
    rt = m["rating"]
    conv_q += 7 if rt >= 4.7 else (6 if rt >= 4.4 else (5 if rt >= 4.3 else (3 if rt >= 4.1 else 0)))
    # Return rate health component (0..6)
    worst_ret = max(m["ret_30d_rate"], m["ret7_live"])
    if worst_ret <= 5.5:
        conv_q += 6
    elif worst_ret <= 8.5:
        conv_q += 4.5
    elif worst_ret <= 12.0:
        conv_q += 2.5
    else:
        conv_q += 0.0  # hard penalty for >12% return risk!

    # 5) Inventory spike readiness (0..15)
    tot_stock = m["available"] + m["in_transit"]
    h1_avail = m["top3_children"][0]["avail"] if m.get("top3_children") else 0
    if m["available"] >= 3000 and h1_avail >= 300:
        inv = 15
    elif m["available"] >= 1500 and h1_avail >= 200:
        inv = 14
    elif m["available"] >= 700 and h1_avail >= 150:
        inv = 12
    elif m["available"] >= 300 and tot_stock >= 600 and h1_avail >= 100:
        inv = 10
    elif h1_avail == 0 or m["available"] < 100:
        inv = 3  # Severe stockout risk on viral spike!
    else:
        inv = 7

    total = round(fm_score + econ + vis + conv_q + inv, 1)

    # Wave classification gates
    gates = []
    if m["rating"] < 4.2:
        gates.append(f"评分低({m['rating']}★)")
    if worst_ret >= 12.0:
        gates.append(f"退货过高(30d {m['ret_30d_rate']}%/7d {m['ret7_live']}%)")
    if h1_avail == 0 or m["available"] < 250:
        gates.append(f"主推/可用库存不足(主推可售{h1_avail}/父体{m['available']})")

    wave = "Wave 1 可直接首投" if not gates else ("Wave 2 整改补货储备" if m["asp"] >= 45 or m["pre_ad_gp"] >= 10 else "暂缓/先修品控")
    return {
        "parent_asin": m["parent_asin"],
        "shop": m["shop"],
        "form": form,
        "hero_child": m["top3_children"][0]["child_asin"] if m.get("top3_children") else "",
        "hero_avail": h1_avail,
        "asp": m["asp"],
        "u30": m["u30"],
        "sales_30d": m["sales_30d"],
        "profit_30d": m["profit_30d"],
        "profit_rate_30d": m["profit_rate_30d"],
        "pre_ad_gp": m["pre_ad_gp"],
        "tt_to_amz_max_cpa": m["tt_to_amz_max_cpa"],
        "tt_to_amz_be_roas": m["tt_to_amz_be_roas"],
        "tts_direct_est_max_cpa": m["tts_direct_est_max_cpa"],
        "tts_direct_est_be_roas": m["tts_direct_est_be_roas"],
        "cvr_30d": m["cvr_30d"],
        "rating": m["rating"],
        "ret_30d": m["ret_30d_rate"],
        "ret_7d": m["ret7_live"],
        "available": m["available"],
        "in_transit": m["in_transit"],
        "scores": {"fastmoss_25": fm_score, "econ_20": econ, "brand_visual_20": vis, "conv_quality_20": conv_q, "inventory_15": inv, "total_100": total},
        "wave": wave,
        "risk_gates": gates,
        "fastmoss_evidence": fm_note,
        "title": m["title"],
    }


def main():
    top20 = json.load(open(TOP20_JSON, encoding="utf-8"))
    # Also pull B0HQH6FT1G (28-US high-margin F136 Titanium Moissanite Studs) as bonus dark horse if not in top20
    all_m = json.load(open(ALL_JSON, encoding="utf-8"))
    have = set(x["parent_asin"] for x in top20)
    for m in all_m:
        if m["parent_asin"] == "B0HQH6FT1G" and m["parent_asin"] not in have:
            m2 = dict(m)
            asp, gp = m["asp"], m["pre_ad_gp"]
            m2.update({
                "u7_live": m["u7"], "prof7_live": 0, "prate7_live": 0, "ret7_live": 0.0,
                "tt_to_amz_max_cpa": round(gp + asp * 0.10, 2),
                "tt_to_amz_be_roas": round(asp / (gp + asp * 0.10), 2),
                "tts_direct_est_max_cpa": round(gp + asp * 0.08, 2),
                "tts_direct_est_be_roas": round(asp / (gp + asp * 0.08), 2),
                "top3_children": [{"child_asin": "B0HQHDF3CT", "avail": m["available"]}],
            })
            top20.append(m2)

    scored = [score_item(m) for m in top20]
    scored.sort(key=lambda x: (-x["scores"]["total_100"], -x["sales_30d"]))

    json.dump({"scored_all": scored}, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"SCORED {len(scored)} MOISSANITE CANDIDATES -> {OUT_JSON}\n")
    for i, s in enumerate(scored, 1):
        sc = s["scores"]
        gtxt = " | ".join(s["risk_gates"]) if s["risk_gates"] else "全绿通过"
        print(f"{i:02d}. [{sc['total_100']:5.1f}] {s['shop']}|{s['parent_asin']} | {s['form'][:16]:16s} | ASP=${s['asp']:5.2f} | ROAS={s['tt_to_amz_be_roas']:.2f}x | ★={s['rating']} | ret={s['ret_30d']}%/{s['ret_7d']}% | st={s['available']}+{s['in_transit']} | {s['wave']} | {gtxt}")


if __name__ == "__main__":
    main()
