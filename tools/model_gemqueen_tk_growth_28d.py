# -*- coding: utf-8 -*-
"""
Quantitative Modeling for GEMQUEEN JEWELRY TikTok Shop 28-Day Growth Playbook:
1. Exact 28d US Moissanite Price-Band Matrix (from 25 live non-auction FastMoss Top 30 SKUs).
2. Conservative / Base / Aggressive Monthly GMV Forecast at Recommended $28.50 Blended Launch Price.
3. 5-Dimension Creator Scorecard across 13 verified live US Moissanite external creators.
"""

import json

OUT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\gemqueen_tk_28d_growth_models_20261216.json"

# 1. Verified 25 real non-auction Moissanite SKUs from FastMoss 28d Top 30 (2026-11-17 ~ 2026-12-14)
FASTMOSS_28D_REAL_25 = [
    {"rank": 1, "name": "Excook Studs Bundle", "price": 15.00, "units": 15300, "gmv": 314800, "comm": 35.0, "creators": 49, "videos": 70},
    {"rank": 2, "name": "Yunselect Round Halo", "price": 10.00, "units": 8156, "gmv": 104400, "comm": 20.0, "creators": 47, "videos": 34},
    {"rank": 4, "name": "Delzzad Solitaire Studs", "price": 14.20, "units": 7196, "gmv": 100400, "comm": 8.0, "creators": 563, "videos": 239},
    {"rank": 8, "name": "Delzzad 2mm Eternity Ring", "price": 16.00, "units": 5316, "gmv": 82000, "comm": 14.5, "creators": 84, "videos": 170},
    {"rank": 9, "name": "Delzzad Floral Studs", "price": 17.09, "units": 4011, "gmv": 70400, "comm": 10.0, "creators": 872, "videos": 155},
    {"rank": 11, "name": "Delzzad Pear Studs", "price": 17.09, "units": 3050, "gmv": 51000, "comm": 8.0, "creators": 96, "videos": 232},
    {"rank": 12, "name": "Pure Jewelry Studs Set", "price": 8.90, "units": 2760, "gmv": 20100, "comm": 15.0, "creators": 135, "videos": 247},
    {"rank": 13, "name": "ATTA Fancy Cut Studs E031", "price": 45.60, "units": 2676, "gmv": 120300, "comm": 12.0, "creators": 1131, "videos": 663},
    {"rank": 14, "name": "Delzzad Aura Arc Ring", "price": 33.24, "units": 2446, "gmv": 79800, "comm": 12.0, "creators": 71, "videos": 233},
    {"rank": 15, "name": "Tasiso Invisible Necklace", "price": 12.60, "units": 2394, "gmv": 28800, "comm": 10.0, "creators": 1002, "videos": 83},
    {"rank": 16, "name": "YSDD #452 Invisible Ring", "price": 19.60, "units": 2382, "gmv": 46100, "comm": 10.0, "creators": 711, "videos": 95},
    {"rank": 17, "name": "HELLOICE 1.05ct Full Pave", "price": 30.00, "units": 2319, "gmv": 68600, "comm": 10.0, "creators": 103, "videos": 77},
    {"rank": 18, "name": "Delzzad Cross Eternal Band", "price": 12.20, "units": 2079, "gmv": 24500, "comm": 14.5, "creators": 69, "videos": 86},
    {"rank": 19, "name": "Ucciyo Screw Back Halo E103", "price": 13.89, "units": 1952, "gmv": 25300, "comm": 8.0, "creators": 3423, "videos": 191},
    {"rank": 20, "name": "Delzzad Halo Studs", "price": 13.29, "units": 1841, "gmv": 24000, "comm": 10.0, "creators": 1468, "videos": 84},
    {"rank": 21, "name": "EOM Y2K Teardrop Dangle", "price": 23.99, "units": 1833, "gmv": 42400, "comm": 15.0, "creators": 54, "videos": 39},
    {"rank": 22, "name": "Delzzad Flat Back Studs", "price": 15.30, "units": 1619, "gmv": 24200, "comm": 8.0, "creators": 22, "videos": 99},
    {"rank": 23, "name": "HELLOICE Big & Thick Studs", "price": 19.00, "units": 1545, "gmv": 26600, "comm": 10.0, "creators": 22, "videos": 22},
    {"rank": 24, "name": "EOM Marquise Solitaire Ring", "price": 21.99, "units": 1493, "gmv": 31900, "comm": 15.0, "creators": 109, "videos": 47},
    {"rank": 25, "name": "EOM Chained Ring", "price": 12.60, "units": 1443, "gmv": 18300, "comm": 8.0, "creators": 174, "videos": 20},
    {"rank": 26, "name": "ForeverVast Bracelet & Chain Set", "price": 100.00, "units": 1408, "gmv": 133700, "comm": 16.5, "creators": 10, "videos": 5},
    {"rank": 27, "name": "Yunselect Cluster Studs", "price": 9.00, "units": 1316, "gmv": 11800, "comm": 20.0, "creators": 45, "videos": 10},
    {"rank": 28, "name": "Shining Bubur Studs", "price": 9.20, "units": 1272, "gmv": 11700, "comm": 15.0, "creators": 396, "videos": 54},
    {"rank": 29, "name": "Delzzad Double Halo Ring", "price": 35.10, "units": 1252, "gmv": 42600, "comm": 8.0, "creators": 58, "videos": 117},
    {"rank": 30, "name": "Senpeo Spinner Ring", "price": 9.80, "units": 1245, "gmv": 12300, "comm": 5.0, "creators": 14, "videos": 39},
]

BANDS = [
    ("低价血海带 (<$15)", 0.0, 14.999),
    ("走量主战带 ($15–$24.99)", 15.0, 24.999),
    ("品牌利润黄金带 ($25–$40)", 25.0, 40.0),
    ("高客单轻奢带 (>$40)", 40.001, 9999.0),
]

price_band_summary = []
for label, lo, hi in BANDS:
    sub = [x for x in FASTMOSS_28D_REAL_25 if lo <= x["price"] <= hi]
    n = len(sub)
    avg_u = round(sum(x["units"] for x in sub) / n, 1) if n else 0
    avg_gmv = round(sum(x["gmv"] for x in sub) / n, 0) if n else 0
    avg_cr = round(sum(x["creators"] for x in sub) / n, 1) if n else 0
    avg_comm = round(sum(x["comm"] for x in sub) / n, 1) if n else 0
    tot_gmv = sum(x["gmv"] for x in sub)
    if avg_cr >= 400 or n >= 10:
        crowd = "🔴 极度拥挤(红海价格战)"
    elif avg_cr >= 150:
        crowd = "🟠 中高拥挤(需痛点/套装差异化)"
    elif avg_cr <= 100 and avg_gmv >= 60000:
        crowd = "🟢 低拥挤高产出(黄金甜点区)"
    else:
        crowd = "🟡 结构分化(高客单需强视觉/口碑背书)"
    price_band_summary.append({
        "band": label, "sku_count": n, "avg_28d_units": avg_u, "avg_28d_gmv": avg_gmv,
        "total_28d_gmv": tot_gmv, "avg_creators": avg_cr, "avg_comm_pct": avg_comm, "crowding": crowd,
    })

# 2. Conservative / Base / Aggressive Monthly GMV Forecast for GEMQUEEN Recommended Pricing Tier
# Blended AOV = $28.50 across Wave-1 Moissanite portfolio ($19.99–$34.99: Flat-Back $21.99-$24.99, Halo $31.99, Classic $26.99, Layered $29.99, Belly $22.99)
SCENARIOS = [
    {
        "scenario": "保守情景 (Conservative)",
        "aov": 28.50,
        "self_matrix_videos_mo": 60,
        "avg_views_self": 3500,
        "ad_spend_mo": 4500,
        "ad_cpm": 12.0,
        "aff_active_creators": 20,
        "aff_videos_mo": 50,
        "avg_views_aff": 4000,
        "video_ctr": 0.015,
        "landing_cvr": 0.022,
        "shop_card_multiplier": 0.45,  # Shop-Card captures 45% additional search/retargeting GMV (conservative vs market 45-74%)
    },
    {
        "scenario": "基准情景 (Base · 目标执行)",
        "aov": 28.50,
        "self_matrix_videos_mo": 120,
        "avg_views_self": 5000,
        "ad_spend_mo": 15000,
        "ad_cpm": 10.5,
        "aff_active_creators": 60,
        "aff_videos_mo": 180,
        "avg_views_aff": 5500,
        "video_ctr": 0.018,
        "landing_cvr": 0.028,
        "shop_card_multiplier": 0.55,
    },
    {
        "scenario": "激进情景 (Aggressive · 跑出百万爆款)",
        "aov": 29.50,
        "self_matrix_videos_mo": 200,
        "avg_views_self": 8000,
        "ad_spend_mo": 32000,
        "ad_cpm": 9.5,
        "aff_active_creators": 150,
        "aff_videos_mo": 450,
        "avg_views_aff": 7500,
        "video_ctr": 0.021,
        "landing_cvr": 0.032,
        "shop_card_multiplier": 0.65,
    },
]

forecast = []
for sc in SCENARIOS:
    org_views = sc["self_matrix_videos_mo"] * sc["avg_views_self"] + sc["aff_videos_mo"] * sc["avg_views_aff"]
    ad_views = int(sc["ad_spend_mo"] / sc["ad_cpm"] * 1000)
    tot_views = org_views + ad_views
    clicks = int(tot_views * sc["video_ctr"])
    video_orders = int(clicks * sc["landing_cvr"])
    video_gmv = round(video_orders * sc["aov"], 0)
    # Shop-Card + Search spillover GMV (conservative 45% to 65% of total, i.e. video_gmv / (1 - mult) * mult? Wait: cleaner = video_gmv * multiplier incremental!)
    shop_card_gmv = round(video_gmv * sc["shop_card_multiplier"], 0)
    total_tk_gmv = video_gmv + shop_card_gmv
    total_orders = int(round(total_tk_gmv / sc["aov"]))
    blended_roas_on_ad = round(total_tk_gmv / sc["ad_spend_mo"], 2)
    # Est pre-ad gross margin on TK Shop ~ 38% of GMV (Amazon ~29-31% + 9% platform fee savings) minus avg 6% blended affiliate comm across total GMV => ~32% contribution margin before ads
    est_contrib_before_ads = round(total_tk_gmv * 0.32, 0)
    est_net_profit = round(est_contrib_before_ads - sc["ad_spend_mo"], 0)
    forecast.append({
        "scenario": sc["scenario"],
        "aov": sc["aov"],
        "org_views": org_views,
        "ad_views": ad_views,
        "total_views": tot_views,
        "ctr_pct": round(sc["video_ctr"] * 100, 2),
        "cvr_pct": round(sc["landing_cvr"] * 100, 2),
        "video_orders": video_orders,
        "video_gmv": video_gmv,
        "shop_card_gmv": shop_card_gmv,
        "total_tk_gmv": total_tk_gmv,
        "total_orders": total_orders,
        "ad_spend_mo": sc["ad_spend_mo"],
        "blended_roas": blended_roas_on_ad,
        "est_net_profit_tk": est_net_profit,
        "assumptions": sc,
    })

# 3. 5-Dimension Creator Scoring (Category 25 | Sales Power GMV/GPM 25 | Audience Fit 20 | Cooperation 15 | Cost-Efficiency 15)
CREATORS_LIVE = [
    {"handle": "@mkmoissaniteking", "name": "Miles", "followers": 44500, "gmv28": 54400, "units28": 1673, "gpm": "$57.71–$77.04", "avg_views": 3344, "vids28": 206, "shops": 493, "recent": "HELLOICE Moissanite Studs ($2.91万/28d)", "cat": 25, "pow": 24, "aud": 18, "coop": 14, "roi": 15, "fit_note": "专攻莫桑石耳钉(59%饰品)，GPM高达$58-$77且与493家店合作(极易建联)，最契合B0FJMB6LZ1/B0CT52MPGD/B0FSDW1ZYB"},
    {"handle": "@fng.limited", "name": "Allthedeals2024", "followers": 2721, "gmv28": 15000, "units28": 560, "gpm": "$37.12–$43.05", "avg_views": 2788, "vids28": 58, "shops": 44, "recent": "HELLOICE 1.05ct Round Moissanite ($1.50万/28d)", "cat": 24, "pow": 20, "aud": 18, "coop": 15, "roi": 15, "fit_note": "仅2,721粉却在HELLOICE单店28天卖出$1.50万(75%饰品)，超高性价比纯佣宝藏达人，首推平背与Halo"},
    {"handle": "@miss.mia099", "name": "Mia", "followers": 11300, "gmv28": 11300, "units28": 231, "gpm": "$55.16–$74.96", "avg_views": 1045, "vids28": 96, "shops": 15, "recent": "ATTA $45.6 Fancy Studs & Rings ($1.13万/28d)", "cat": 25, "pow": 20, "aud": 20, "coop": 13, "roi": 14, "fit_note": "专推$45+高客单女性莫桑石(#moissanite占19.7%)，GPM高达$55-$75，最适配B0FJMB6LZ1 Halo、B0G43SWYCN 4.8★项链与B0DL44G9ZV"},
    {"handle": "@kaylinhw", "name": "JEWELRYPLUG💎✝️", "followers": 26400, "gmv28": 69800, "units28": 3197, "gpm": "$19.43–$29.62", "avg_views": 8570, "vids28": 165, "shops": 80, "recent": "YSDD/EOM/HELLOICE/ATTA 多店莫桑石 ($6.98万/28d)", "cat": 24, "pow": 25, "aud": 19, "coop": 14, "roi": 13, "fit_note": "多品牌莫桑石收割王(82%女性35-44岁)，同时推YSDD/EOM/HELLOICE/ATTA，给20%佣金+B0GL244R9P/B0FJMB6LZ1极易成爆"},
    {"handle": "@onpointproducts", "name": "OnPointProducts", "followers": 39900, "gmv28": 59600, "units28": 2051, "gpm": "$44.33–$57.67", "avg_views": 1568, "vids28": 354, "shops": 553, "recent": "Ucciyo Jewelry-USA ($1.22万/28d) 等553店", "cat": 22, "pow": 24, "aud": 17, "coop": 15, "roi": 14, "fit_note": "月产354条带货视频的铁人号，合作553家店极开放，GPM $44-$58，适合推B0CT52MPGD/B0H11RGSLX与二期网球手链"},
    {"handle": "@aaliyahenjoli", "name": "YT: Aaliyah Enjoli", "followers": 332400, "gmv28": 11100, "units28": 249, "gpm": "$77.02–$100.84", "avg_views": 4972, "vids28": 219, "shops": 544, "recent": "ATTA E031 ($1.11万/单条$6,055) & PAVOI", "cat": 23, "pow": 24, "aud": 20, "coop": 12, "roi": 11, "fit_note": "高客单女性时尚顶流GPM($77-$101)，单条视频可卖$6,000+，极适合给B0G43SWYCN叠戴项链与B0FJMB6LZ1建立品牌背书"},
    {"handle": "@lunastxrm", "name": "lunastxrm", "followers": 17400, "gmv28": 37500, "units28": 1192, "gpm": "$31.62–$45.65", "avg_views": 2255, "vids28": 30, "shops": 40, "recent": "EOM.Jewelry 莫桑石 ($7,245/380单)", "cat": 22, "pow": 22, "aud": 19, "coop": 12, "roi": 14, "fit_note": "年轻女性时尚风，推EOM仅3条视频即出380单，非常适合平背耳钉B0GL244R9P/B0HQH6FT1G与肚脐环B0H8CW9QTC"},
    {"handle": "@yudealz", "name": "Yudealz | TTS", "followers": 54600, "gmv28": 10400, "units28": 226, "gpm": "$36.40–$46.92", "avg_views": 2409, "vids28": 67, "shops": 29, "recent": "Ucciyo Jewelry-USA ($8,232/115单)", "cat": 22, "pow": 19, "aud": 17, "coop": 13, "roi": 13, "fit_note": "54%销售额来自饰品，客单转化稳($71均价)，适合高客单Halo/14K金4CT与二期网球链"},
    {"handle": "@daven8850", "name": "Dave", "followers": 3073, "gmv28": 33700, "units28": 548, "gpm": "$55.52–$68.08 (Live $1.5K+)", "avg_views": 1571, "vids28": 222, "shops": 322, "recent": "Moissanite Pendants/Watches ($3.37万/28d)", "cat": 20, "pow": 23, "aud": 14, "coop": 14, "roi": 14, "fit_note": "3千粉却月卖$3.37万(含超强直播GPM $1,523+)，偏男性iced-out风，适合推中性大克拉耳钉B0FSDW1ZYB与二期网球链"},
    {"handle": "@theyluvwxlly", "name": "GuttaManWilly🐍", "followers": 14300, "gmv28": 20100, "units28": 938, "gpm": "$16.54–$21.35", "avg_views": 3591, "vids28": 183, "shops": 618, "recent": "HELLOICE & Iced Out Square Studs (287单视频)", "cat": 20, "pow": 20, "aud": 15, "coop": 15, "roi": 14, "fit_note": "合作618店极好建联，方形满钻耳钉单视频卖287单，直接对口B0FJMB6LZ1方形Halo款与B0CT52MPGD"},
    {"handle": "@nofacefynds", "name": "nofacefynds", "followers": 36600, "gmv28": 13800, "units28": 172, "gpm": "$38.24–$58.54 (Live $838+)", "avg_views": 2398, "vids28": 43, "shops": 152, "recent": "UCCIYO VVS1 GRA测试视频/古巴链", "cat": 20, "pow": 19, "aud": 14, "coop": 13, "roi": 13, "fit_note": "擅长GRA证书+测钻笔硬核验证风，适合为二期网球手链B0H4YXS48D/网球项链B0HTTCCP2R打信任背书"},
    {"handle": "@iisabellafusco", "name": "isabella fusco", "followers": 69600, "gmv28": 5864, "units28": 429, "gpm": "$13.00–$81.31", "avg_views": 47700, "vids28": 1, "shops": 5, "recent": "Delzzad Solitaire Studs (单条44.3万播/415单)", "cat": 21, "pow": 17, "aud": 20, "coop": 9, "roi": 11, "fit_note": "年轻网红单条视频爆发力极强(+4,211%)，但非专职高产带货号，建议寄样邀约+定向Spark Ads授权"},
]

for c in CREATORS_LIVE:
    g = c["gmv28"]
    c["level"] = "L5 (>$10万)" if g >= 100000 else ("L4 ($5万–$10万)" if g >= 50000 else ("L3 ($1.5万–$5万)" if g >= 15000 else ("L2 ($5K–$1.5万)" if g >= 5000 else "L1 (<$5K)")))
    c["total_score"] = c["cat"] + c["pow"] + c["aud"] + c["coop"] + c["roi"]

CREATORS_LIVE.sort(key=lambda x: (-x["total_score"], -x["gmv28"]))

out = {
    "price_bands_28d": price_band_summary,
    "gmv_forecast_monthly": forecast,
    "creators_scored": CREATORS_LIVE,
}
json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

print("=== 28D PRICE BAND MATRIX ===")
for b in price_band_summary:
    print(f"  {b['band']:24s} | SKUs={b['sku_count']:2d} | avgU={b['avg_28d_units']:7.1f} | avgGMV=${b['avg_28d_gmv']:8,.0f} | avgCreators={b['avg_creators']:6.1f} | avgComm={b['avg_comm_pct']:4.1f}% | {b['crowding']}")

print("\n=== MONTHLY GMV SCENARIOS (Blended AOV $28.50-$29.50) ===")
for f in forecast:
    print(f"  {f['scenario']:28s} | Views={f['total_views']:9,d} | VidGMV=${f['video_gmv']:8,.0f} | CardGMV=${f['shop_card_gmv']:8,.0f} | TotGMV=${f['total_tk_gmv']:9,.0f} | Ad=${f['ad_spend_mo']:6,d} | ROAS={f['blended_roas']:.2f}x | EstNet=${f['est_net_profit_tk']:8,.0f}")

print("\n=== TOP 12 SCORED EXTERNAL MOISSANITE CREATORS ===")
for i, c in enumerate(CREATORS_LIVE, 1):
    print(f"  {i:02d}. [{c['total_score']:2d}] {c['handle']:18s} | {c['level']:14s} | 28dGMV=${c['gmv28']:6,d} | GPM={c['gpm']:24s} | Foll={c['followers']:7,d} | Vids={c['vids28']:3d}")
