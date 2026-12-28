# -*- coding: utf-8 -*-
"""
Build TK Business Line Lead (尹垂安) Moissanite Stock Dispatch & Strategy Excel Workbook (.xlsx)
- Strictly deduplicates physical Yishu SKUs (0 double-counting across shared/seed ASINs).
- Strictly excludes defective/sample/borrow warehouses (次品/样品/借样/借出/报废).
- Splits Lingxi US primary warehouses (a-us-xy / a-us-qj) vs cross-warehouse transferable good stock.
- Native Excel COM recalculation with 0 formula errors.
"""

import json
import os
import re
import win32com.client as win32

IN_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\tk_15parents_yishu_inventory_20261215.json"
OUT_XLSX = r"G:\dingfeng-ai-zhongtai\output\灵犀莫桑石_TK首批发回调拨库存清单_给尹垂安_20261215.xlsx"

LINGXI_PRIMARY_WH = {"a-us-xy", "a-us-qj"}
EXCLUDE_WH_KW = ["次品", "样品", "借样", "借出", "报废", "残次", "待检"]


def rgb(r, g, b):
    return r + (g << 8) + (b << 16)


C_NAVY = rgb(31, 78, 120)
C_SLATE = rgb(47, 85, 151)
C_SUB = rgb(217, 225, 242)
C_WHITE = rgb(255, 255, 255)
C_ZEBRA = rgb(249, 250, 252)
C_GREEN_BG = rgb(226, 239, 218)
C_GREEN_TXT = rgb(0, 97, 0)
C_AMBER_BG = rgb(255, 242, 204)
C_AMBER_TXT = rgb(156, 101, 0)
C_RED_BG = rgb(248, 203, 173)
C_RED_TXT = rgb(156, 0, 6)
C_GRAY_BG = rgb(237, 237, 237)
C_GRAY_TXT = rgb(89, 89, 89)
C_BORDER = rgb(208, 215, 222)


def parse_warehouses(wh_str):
    """Parse 'a-us-xy:378可用(锁20) ; a-eu-lj:5可用(锁0)' -> split Lingxi primary vs other good vs excluded."""
    lingxi_avail = 0
    other_good_avail = 0
    clean_parts = []
    for part in str(wh_str or "").split(" ; "):
        part = part.strip()
        if not part or ":" not in part:
            continue
        wh, rest = part.split(":", 1)
        wh = wh.strip()
        if any(k in wh for k in EXCLUDE_WH_KW):
            continue
        m = re.search(r"(\d+)可用", rest)
        av = int(m.group(1)) if m else 0
        if av <= 0:
            continue
        if wh in LINGXI_PRIMARY_WH:
            lingxi_avail += av
        else:
            other_good_avail += av
        clean_parts.append(f"{wh}:{av}")
    return lingxi_avail, other_good_avail, " ; ".join(clean_parts)


# Curated TK positioning, recommended TK price, commission & dispatch priority for all 15 parents
TK_VERDICTS = {
    "B0FJMB6LZ1": ("T1-一期核心主炮", "$29.99–$34.99", "15%–20%", "FastMoss 4款Halo累计$424万！易数良品现货充裕(3,771件)，4.4★/退5.0%，TK保本ROAS 2.67×，直接首批发FBT/美区海外仓打头阵"),
    "B0CT52MPGD": ("T1-一期核心主炮", "$24.99–$29.99", "15%–20%", "亚马逊月销$18.6万大底座！易数良品1.3万+现货随时调拨，聚焦5mm/6.5mm/8mm主力尺码先发，承接短视频种草后45%-74%商品卡搜索溢流"),
    "B0GL244R9P": ("T1-一期现货奇兵(加测升格)", "$19.99–$24.99", "18%–20%", "【用户加测大惊喜】8件装平背鼻钉/耳骨钉(18G无螺纹)，易数良品1,517件现货立即可发！完美吃掉#1套装+#22平背(+195%)双红利，4.4★/退5.9%"),
    "B0FSDW1ZYB": ("T1-一期现货奇兵(加测升格)", "$25.99–$29.99", "15%–20%", "【用户加测大惊喜】14K金4CT莫桑石耳钉，易数良品2,146件立即可发！与B0CT52MPGD白金款组“金+银双色旗舰”，发货前抽检耳扣松紧防退货"),
    "B0H8CW9QTC": ("T1-一期穿刺蓝海", "$19.99–$24.99", "15%–20%", "FastMoss Top 30莫桑石肚脐环=0款！站内CVR 10.75%全店第一、退货仅4.0%、易数现货588件+740在采，最快30天拿下细分站外第一"),
    "B0HQH6FT1G": ("T1-一期利润黑马(加测升格)", "$21.99–$26.99", "20%", "【用户加测利润王】F136植入级钛平背耳钉，4.5★/0%退货、TK保本ROAS仅1.63×全店最抗烧！易数现货424件立即可发(顺手修复标题Moissaite拼写)"),
    "B0F9WJ5YW6": ("T1-一期平背并测", "$22.99–$25.99", "18%–20%", "单对S925平背耳钉，易数现货1,016件立即可发，TK保本ROAS仅2.06×；因退货11.7%，视频中必须植入3秒旋钮拧紧演示降退货"),
    "B0H11RGSLX": ("T1-一期重仓在途(加测入选)", "$26.99–$29.99", "15%–18%", "【用户加测重仓款】杠杆扣垂坠耳钉(4.5★/月销$5.9万)，易数现货1,151件且公司正在重押采购14,699件！对标EOM垂坠+248%，发前全检耳扣回弹"),
    "B0HQH9X9N3": ("T1-一期低价引流(加测改价)", "$19.99–$24.99", "20%–25%", "【用户加测引流款】5对装F136钛莫桑耳钉，4.4★/0%退货/CVR 10.3%，易数去重现货~222套；切勿照搬亚马逊$12.7亏本价，TK定价$19.99+对标Excook跑正毛利"),
    "B0G43SWYCN": ("T1-品牌礼赠门面(先小批+补采)", "$29.99–$34.99", "15%–20%", "全店最高4.8★+净利率24.5%+TK保本2.50×，FastMoss中高端项链零价格战！但易数现货仅183件且无在采，先调80-95件测爆同时立即下采补货"),
    "B0DL44G9ZV": ("T1-平背套装(等在途放量)", "$29.99–$34.99", "15%–20%", "3对装14K金平背耳钉，退货仅3.64%全店最低！但易数本地现货仅115件(在采571件)，先调50-60套搭样品/首测，571件到仓后切主力放量"),
    "B0H4YXS48D": ("T2-二期网球链主炮(加测预约)", "$49.99–$59.99", "15%–20%", "【用户加测高客单王】3mm网球手链(对标ForeverVast +1,554%)！易数现货仅11件但有1,542件在采！先调5-8条拍素材+寄样，到货全检卡扣后立即放量"),
    "B0HTTCCP2R": ("T2-二期高端光环", "$119–$139", "15%", "3mm网球项链($126.5)，易数现货82件+951在采；因亚马逊退货25.8%，建议先调10-20条做直播间/高端品牌视觉道具，修好扣具再投流"),
    "B0HJKH8W92": ("T2-搭配配色测试(加测)", "$26.99–$29.99", "15%", "【用户加测】G23钛灰钻肚脐环，易数仅63件且无在采(4.0★/退10.8%)；建议调30件与B0H8CW9QTC白钻肚脐环挂同一TK链接作高溢价暗黑配色"),
    "B0G912B9YP": ("T3-暂缓/与B0CT52重叠", "$26.99+", "15%", "【用户加测排雷】经典耳钉(现货590件)，但亚马逊毛利偏薄(TTS保本4.62×)且与1.3万现货的B0CT52MPGD高度重叠，建议优先集中火力打B0CT52MPGD"),
}


def style_banner(ws, max_col, title, sub):
    ws.Range(ws.Cells(1, 1), ws.Cells(1, max_col)).Merge()
    ws.Cells(1, 1).Value = title
    ws.Cells(1, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(1, 1).Font.Size = 13.5
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Color = C_WHITE
    ws.Range(ws.Cells(1, 1), ws.Cells(1, max_col)).Interior.Color = C_NAVY
    ws.Rows(1).RowHeight = 28
    ws.Cells(1, 1).VerticalAlignment = -4108

    ws.Range(ws.Cells(2, 1), ws.Cells(2, max_col)).Merge()
    ws.Cells(2, 1).Value = sub
    ws.Cells(2, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(2, 1).Font.Size = 9.5
    ws.Cells(2, 1).Font.Color = rgb(50, 50, 50)
    ws.Range(ws.Cells(2, 1), ws.Cells(2, max_col)).Interior.Color = C_SUB
    ws.Rows(2).RowHeight = 22
    ws.Cells(2, 1).VerticalAlignment = -4108


def style_hdr(ws, r, headers):
    n = len(headers)
    ws.Range(ws.Cells(r, 1), ws.Cells(r, n)).Value = [headers]
    rng = ws.Range(ws.Cells(r, 1), ws.Cells(r, n))
    rng.Font.Name = "Microsoft YaHei"
    rng.Font.Size = 9.5
    rng.Font.Bold = True
    rng.Font.Color = C_WHITE
    rng.Interior.Color = C_NAVY
    rng.HorizontalAlignment = -4108
    rng.VerticalAlignment = -4108
    rng.WrapText = True
    ws.Rows(r).RowHeight = 30


def style_sec(ws, r, max_col, txt):
    ws.Range(ws.Cells(r, 1), ws.Cells(r, max_col)).Merge()
    ws.Cells(r, 1).Value = txt
    ws.Cells(r, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(r, 1).Font.Size = 10.5
    ws.Cells(r, 1).Font.Bold = True
    ws.Cells(r, 1).Font.Color = C_WHITE
    ws.Range(ws.Cells(r, 1), ws.Cells(r, max_col)).Interior.Color = C_SLATE
    ws.Rows(r).RowHeight = 24
    ws.Cells(r, 1).VerticalAlignment = -4108


def apply_borders(rng):
    for edge in (7, 8, 9, 10, 11, 12):
        try:
            b = rng.Borders(edge)
            b.LineStyle = 1
            b.Color = C_BORDER
            b.Weight = 2
        except Exception:
            pass


def bulk_write(ws, r0, rows):
    if not rows:
        return
    nr, nc = len(rows), len(rows[0])
    rng = ws.Range(ws.Cells(r0, 1), ws.Cells(r0 + nr - 1, nc))
    rng.Value = rows
    rng.Font.Name = "Microsoft YaHei"
    rng.Font.Size = 9
    rng.VerticalAlignment = -4108
    apply_borders(rng)
    for i in range(nr):
        if i % 2 == 1:
            ws.Range(ws.Cells(r0 + i, 1), ws.Cells(r0 + i, nc)).Interior.Color = C_ZEBRA


def badge(cell, txt):
    s = str(txt or "")
    if "T1-一期核心" in s or "升格" in s or "利润王" in s:
        cell.Interior.Color = C_GREEN_BG
        cell.Font.Color = C_GREEN_TXT
        cell.Font.Bold = True
    elif "T1-" in s:
        cell.Interior.Color = C_AMBER_BG
        cell.Font.Color = C_AMBER_TXT
        cell.Font.Bold = True
    elif "T2-" in s:
        cell.Interior.Color = C_SUB
        cell.Font.Color = C_NAVY
        cell.Font.Bold = True
    elif "T3-" in s or "暂缓" in s:
        cell.Interior.Color = C_GRAY_BG
        cell.Font.Color = C_GRAY_TXT


def freeze(ws, row_idx):
    ws.Activate()
    ws.Application.ActiveWindow.SplitRow = row_idx
    ws.Application.ActiveWindow.FreezePanes = True


def main():
    raw = json.load(open(IN_JSON, encoding="utf-8"))
    snap_hr = raw["snapshot_hour"]
    parents_raw = raw["parents"]
    children_raw = raw["children"]

    # 1) Strictly deduplicate physical Yishu SKUs globally (keep highest 30d sales parent attribution if shared like 1532928 or 1849307)
    # Sort children by T1 priority then 30d sales desc so primary parent owns shared SKU cleanly
    tier_order = {"T1-一期核心主炮": 1, "T1-一期现货奇兵(加测升格)": 2, "T1-一期利润黑马(加测升格)": 3, "T1-一期穿刺蓝海": 4, "T1-一期重仓在途(加测入选)": 5, "T1-一期平背并测": 6, "T1-一期低价引流(加测改价)": 7, "T1-品牌礼赠门面(先小批+补采)": 8, "T1-平背套装(等在途放量)": 9, "T2-二期网球链主炮(加测预约)": 10, "T2-二期高端光环": 11, "T2-搭配配色测试(加测)": 12, "T3-暂缓/与B0CT52重叠": 13}

    children_sorted = sorted(
        children_raw,
        key=lambda c: (tier_order.get(TK_VERDICTS.get(c["parent_asin"], ("T3",))[0], 99), -c["u30"], -c["yishu_good_avail"]),
    )

    dedup_skus = []
    seen_sku = {}
    per_parent_agg = {}

    for c in children_sorted:
        sku = str(c["sku"] or "").strip()
        if not sku:
            continue
        pa = c["parent_asin"]
        lx_av, oth_av, wh_clean = parse_warehouses(c["yishu_warehouses"])
        tot_av = lx_av + oth_av

        if sku in seen_sku:
            # Shared SKU already counted under primary parent (e.g., seed ASIN or merged variation)
            continue
        seen_sku[sku] = pa

        # Clean batch-1 allocation rule per deduplicated physical SKU (prefer Lingxi primary warehouse a-us-xy/qj first!)
        t_tier = TK_VERDICTS.get(pa, ("T3",))[0]
        if t_tier.startswith("T3"):
            sugg = 0
            note = "与B0CT52MPGD重叠且毛利偏薄，暂不调拨"
        elif pa == "B0H4YXS48D":
            sugg = min(tot_av, 2) if tot_av > 0 else 0
            note = "先调样品拍素材/寄达人，等1,542件在采大货到仓全检后批量发TK"
        elif pa == "B0HTTCCP2R":
            sugg = min(tot_av, 10) if tot_av > 0 else 0
            note = "先调少量做直播间/高奢道具，修好扣具后再批采放量"
        elif tot_av == 0:
            sugg = 0
            note = f"本地良品0库存(在采{c['yishu_purchasing']}件)" if c["yishu_purchasing"] > 0 else "本地无货，暂不发"
        else:
            # Cap per-SKU Batch-1 at sensible warehouse dispatch quantity (keep >=50% for Amazon if FBA tight)
            base_pool = lx_av if lx_av > 0 else tot_av
            if base_pool >= 400:
                sugg = min(250, int(base_pool * 0.45))
            elif base_pool >= 100:
                sugg = int(base_pool * 0.50)
            elif base_pool >= 20:
                sugg = int(base_pool * 0.50)
            else:
                sugg = base_pool if base_pool <= 10 else int(base_pool * 0.5)
            note = "灵犀本仓现货可立即拣货" if lx_av >= sugg else "本仓+跨店良品仓协调拣货"
            if pa in ("B0H11RGSLX", "B0FSDW1ZYB"):
                note += "（发前必抽检耳扣松紧）"
            elif pa == "B0F9WJ5YW6":
                note += "（配平背旋钮教学卡防退货）"

        row_sku = dict(c)
        row_sku.update({
            "tier": t_tier,
            "lx_good_avail": lx_av,
            "other_good_avail": oth_av,
            "clean_good_avail": tot_av,
            "clean_warehouses": wh_clean,
            "clean_suggest_qty": sugg,
            "clean_note": note,
        })
        dedup_skus.append(row_sku)

        agg = per_parent_agg.setdefault(pa, {"skus": 0, "in_stock_skus": 0, "lx_av": 0, "oth_av": 0, "tot_av": 0, "locked": 0, "purch": 0, "sugg": 0})
        agg["skus"] += 1
        if tot_av > 0:
            agg["in_stock_skus"] += 1
        agg["lx_av"] += lx_av
        agg["oth_av"] += oth_av
        agg["tot_av"] += tot_av
        agg["locked"] += c["yishu_good_locked"]
        agg["purch"] += c["yishu_purchasing"]
        agg["sugg"] += sugg

    # Save cleaned deduplicated summary JSON for 100% consistent reporting
    clean_json_path = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\tk_15parents_yishu_dedup_20261215.json"
    json.dump({"snapshot_hour": snap_hr, "per_parent_agg": per_parent_agg, "dedup_sku_count": len(dedup_skus), "dedup_skus": dedup_skus}, open(clean_json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # Sort parents by TK verdict tier
    parents_sorted = sorted(parents_raw, key=lambda p: (tier_order.get(TK_VERDICTS.get(p["parent_asin"], ("T3",))[0], 99), -per_parent_agg.get(p["parent_asin"], {}).get("tot_av", 0)))

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    if os.path.exists(OUT_XLSX):
        os.remove(OUT_XLSX)

    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.ScreenUpdating = False

    try:
        wb = xl.Workbooks.Add()
        while wb.Worksheets.Count < 4:
            wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        while wb.Worksheets.Count > 4:
            wb.Worksheets(wb.Worksheets.Count).Delete()

        s1, s2, s3, s4 = wb.Worksheets(1), wb.Worksheets(2), wb.Worksheets(3), wb.Worksheets(4)
        s1.Name = "15款莫桑石TK总评与可调库存"
        s2.Name = "仓库拣货调拨明细(去重SKU级)"
        s3.Name = "加测8款专项评估与排雷"
        s4.Name = "FastMoss爆款素材与投流预算"

        # ================= SHEET 1 =================
        h1 = [
            "TK推进批次", "店铺", "父ASIN", "款式简称与定位", "亚马逊客单($)", "TK建议零售价",
            "TK达人佣金", "30日销量", "评分", "30日退货率", "TK直卖保本ROAS", "TT→AMZ(含BRB)保本ROAS",
            "去重SKU数", "有货SKU数", "灵犀本仓可用(a-us-xy/qj)", "跨店良品仓可协调",
            "易数良品总可用", "易数采购在途", "建议TK首批调拨量", "TK投放定位与发货注意事项"
        ]
        n1 = len(h1)
        style_banner(
            s1, n1,
            "灵犀 GEMQUEEN 莫桑石 · 给 TK 业务线负责人（尹垂安）首批发回调拨与选品总控表",
            f"易数中台数据快照小时：{snap_hr}（2026-12-15 15:00，严格剔除次品仓/借样仓/样品仓，按实体SKU严格去重防重复计算）| 赛狐30日窗：2026-11-14~12-13 | FastMoss美区28日窗：2026-11-17~12-14"
        )

        # KPI Strip (Row 4-5) driven by formulas over Rows 8..22
        r1_s = 8
        r1_e = r1_s + len(parents_sorted) - 1
        kpi1_h = ["评估莫桑石父ASIN数", "一期推荐首发款数(T1)", "去重实体SKU总数", "灵犀本仓可用总件数", "跨店良品仓可协调总件数", "易数良品总可用(已除次品/借样)", "易数采购在途总件数", "建议TK首批调拨总件数"]
        style_hdr(s1, 4, kpi1_h)
        bulk_write(s1, 5, [[
            f"=COUNTA(C{r1_s}:C{r1_e})",
            f'=COUNTIF(A{r1_s}:A{r1_e},"T1-*")',
            f"=SUM(M{r1_s}:M{r1_e})",
            f"=SUM(O{r1_s}:O{r1_e})",
            f"=SUM(P{r1_s}:P{r1_e})",
            f"=SUM(Q{r1_s}:Q{r1_e})",
            f"=SUM(R{r1_s}:R{r1_e})",
            f"=SUM(S{r1_s}:S{r1_e})",
        ]])
        for ci in range(1, 9):
            s1.Cells(5, ci).NumberFormat = "#,##0"
            s1.Cells(5, ci).Font.Bold = True

        style_sec(s1, 6, n1, "一、15 款莫桑石全量候选池（一期 Top 5 旗舰 + 点名加测 8 款 + 平背/网球储备）TK 适配度与易数现货调拨总表")
        style_hdr(s1, 7, h1)

        s1_rows = []
        for idx, p in enumerate(parents_sorted):
            r = r1_s + idx
            pa = p["parent_asin"]
            tier, tk_price, comm, note = TK_VERDICTS.get(pa, ("T3", "-", "15%", ""))
            ag = per_parent_agg.get(pa, {"skus": 0, "in_stock_skus": 0, "lx_av": 0, "oth_av": 0, "tot_av": 0, "purch": 0, "sugg": 0})
            tts_roas = p["tts_be_roas"] if p["tts_be_roas"] < 50 else "重定价($19.99+)"
            amz_roas = p["amz_be_roas"] if p["amz_be_roas"] < 50 else "重定价"
            s1_rows.append([
                tier, p["shop"], pa, p["role"], p["asp"], tk_price, comm, p["u30"],
                p["rating"], p["ret_30d"] / 100.0, tts_roas, amz_roas,
                ag["skus"], ag["in_stock_skus"], ag["lx_av"], ag["oth_av"],
                f"=O{r}+P{r}", ag["purch"], ag["sugg"], note,
            ])
        bulk_write(s1, r1_s, s1_rows)

        # Total row
        r1_tot = r1_e + 1
        bulk_write(s1, r1_tot, [[
            "合计（实体SKU去重）", "", "", "", "", "", "", f"=SUM(H{r1_s}:H{r1_e})",
            "", "", "", "", f"=SUM(M{r1_s}:M{r1_e})", f"=SUM(N{r1_s}:N{r1_e})",
            f"=SUM(O{r1_s}:O{r1_e})", f"=SUM(P{r1_s}:P{r1_e})", f"=SUM(Q{r1_s}:Q{r1_e})",
            f"=SUM(R{r1_s}:R{r1_e})", f"=SUM(S{r1_s}:S{r1_e})", "建议优先从灵犀本仓(a-us-xy/a-us-qj)拣货发TK海外仓/FBT"
        ]])
        s1.Range(s1.Cells(r1_tot, 1), s1.Cells(r1_tot, n1)).Font.Bold = True
        s1.Range(s1.Cells(r1_tot, 1), s1.Cells(r1_tot, n1)).Interior.Color = C_SUB

        for idx in range(len(parents_sorted)):
            r = r1_s + idx
            s1.Rows(r).RowHeight = 32
            s1.Cells(r, 5).NumberFormat = '"$"#,##0.00'
            s1.Cells(r, 8).NumberFormat = "#,##0"
            s1.Cells(r, 9).NumberFormat = "0.0"
            s1.Cells(r, 10).NumberFormat = "0.0%"
            if isinstance(s1.Cells(r, 11).Value, (int, float)):
                s1.Cells(r, 11).NumberFormat = '0.00"x"'
            if isinstance(s1.Cells(r, 12).Value, (int, float)):
                s1.Cells(r, 12).NumberFormat = '0.00"x"'
            for ci in (13, 14, 15, 16, 17, 18, 19):
                s1.Cells(r, ci).NumberFormat = "#,##0"
            badge(s1.Cells(r, 1), s1.Cells(r, 1).Value)
            s1.Cells(r, 20).WrapText = True
        for ci in (8, 13, 14, 15, 16, 17, 18, 19):
            s1.Cells(r1_tot, ci).NumberFormat = "#,##0"

        w1 = [22, 8, 13, 22, 11, 13, 10, 9, 6, 9, 12, 14, 9, 9, 13, 12, 12, 11, 13, 52]
        for ci, w in enumerate(w1, 1):
            s1.Columns(ci).ColumnWidth = w
        freeze(s1, 7)

        # ================= SHEET 2: WAREHOUSE PICK & DISPATCH (DEDUP PHYSICAL SKUs) =================
        h2 = [
            "TK推进批次", "款式角色", "父ASIN", "代表子ASIN", "MSKU(规格/尺寸/颜色)", "易数实体SKU",
            "首选供应商", "灵犀本仓可用(a-us-xy/qj)", "其他良品仓可用", "良品总可用",
            "已锁定库存", "采购在途", "建议TK首批调拨量", "仓库明细(已除次品/借样)",
            "货位号(position_code)", "FBA可售+在途", "30日销量", "中文产品规格(材质/尺寸/电镀)", "调拨与品控备注"
        ]
        n2 = len(h2)
        style_banner(
            s2, n2,
            f"易数中台仓库可直接拣货明细（去重实体 SKU 共 {len(dedup_skus)} 个 · 快照小时 {snap_hr}）",
            "操作指引：筛选「建议TK首批调拨量 > 0」即可直接交付仓库按「易数实体SKU + 货位号」拣货打包发往美区 TK 海外仓 / FBT；共享实体 SKU 已去重，绝无重复计库"
        )
        style_hdr(s2, 4, h2)

        # Sort Sheet 2: actionable dispatch qty > 0 first, then tier, then clean_good_avail desc
        dedup_sorted = sorted(
            dedup_skus,
            key=lambda x: (0 if x["clean_suggest_qty"] > 0 else 1, tier_order.get(x["tier"], 99), -x["clean_suggest_qty"], -x["clean_good_avail"]),
        )
        r2_s = 5
        s2_rows = []
        for idx, x in enumerate(dedup_sorted):
            r = r2_s + idx
            s2_rows.append([
                x["tier"], x["role"], x["parent_asin"], x["child_asin"], x["msku"], "'" + x["sku"],
                x["supplier_code"], x["lx_good_avail"], x["other_good_avail"], f"=H{r}+I{r}",
                x["yishu_good_locked"], x["yishu_purchasing"], x["clean_suggest_qty"],
                x["clean_warehouses"] or "无良品现货", x["yishu_positions"] or "-",
                x["fba_avail"] + x["fba_transit"], x["u30"], x["product_spec_cn"], x["clean_note"],
            ])
        bulk_write(s2, r2_s, s2_rows)
        r2_e = r2_s + len(dedup_sorted) - 1
        r2_tot = r2_e + 1
        bulk_write(s2, r2_tot, [[
            "去重总计", "", f"共{len(dedup_sorted)}个实体SKU", "", "", "", "",
            f"=SUM(H{r2_s}:H{r2_e})", f"=SUM(I{r2_s}:I{r2_e})", f"=SUM(J{r2_s}:J{r2_e})",
            f"=SUM(K{r2_s}:K{r2_e})", f"=SUM(L{r2_s}:L{r2_e})", f"=SUM(M{r2_s}:M{r2_e})",
            "", "", f"=SUM(P{r2_s}:P{r2_e})", f"=SUM(Q{r2_s}:Q{r2_e})", "", ""
        ]])
        s2.Range(s2.Cells(r2_tot, 1), s2.Cells(r2_tot, n2)).Font.Bold = True
        s2.Range(s2.Cells(r2_tot, 1), s2.Cells(r2_tot, n2)).Interior.Color = C_SUB

        for idx, x in enumerate(dedup_sorted):
            r = r2_s + idx
            s2.Rows(r).RowHeight = 24
            for ci in (8, 9, 10, 11, 12, 13, 16, 17):
                s2.Cells(r, ci).NumberFormat = "#,##0"
            if x["clean_suggest_qty"] > 0:
                s2.Cells(r, 13).Interior.Color = C_GREEN_BG
                s2.Cells(r, 13).Font.Color = C_GREEN_TXT
                s2.Cells(r, 13).Font.Bold = True
            badge(s2.Cells(r, 1), x["tier"])
            s2.Cells(r, 18).WrapText = True
            s2.Cells(r, 19).WrapText = True
        for ci in (8, 9, 10, 11, 12, 13, 16, 17):
            s2.Cells(r2_tot, ci).NumberFormat = "#,##0"

        w2 = [21, 18, 12, 12, 24, 11, 10, 13, 11, 10, 9, 10, 13, 24, 18, 11, 8, 38, 30]
        for ci, w in enumerate(w2, 1):
            s2.Columns(ci).ColumnWidth = w
        freeze(s2, 4)

        # ================= SHEET 3: USER'S 8 ADDED ASINS DEEP VERDICT =================
        h3 = ["父ASIN", "产品类型", "结论评级", "亚马逊实盘(30d销/客单/★/退货)", "易数现货与在途(去重)", "TK 契合度核心优势", "风险排雷与给尹垂安的实操指令"]
        n3 = len(h3)
        style_banner(
            s3, n3,
            "点名加测 8 款莫桑石深度评估与发货裁决（结合 FastMoss 实盘 + 赛狐毛利 + 易数现货）",
            "8 款中：5 款直接升格/入选一期首发（现货充裕或毛利极强），2 款列为二期/配色测试，1 款建议暂缓避开内部低毛利重叠"
        )
        style_hdr(s3, 4, h3)

        added8_ids = ["B0GL244R9P", "B0FSDW1ZYB", "B0HQH6FT1G", "B0H11RGSLX", "B0HQH9X9N3", "B0H4YXS48D", "B0HJKH8W92", "B0G912B9YP"]
        p_map = {p["parent_asin"]: p for p in parents_raw}
        s3_rows = []
        extra_adv = {
            "B0GL244R9P": ("直接吃掉 FastMoss #1多件套($31.5万) + #22平背(+195%蓝海)双红利，且比3对平背(仅115现货)多13倍现货！", "立即可发！从a-us-xy优先调主力金/钛色(1817188/1817189)约500-760套，直接套用硅胶耳模+多耳洞叠戴20s爆款脚本"),
            "B0FSDW1ZYB": ("14K金4CT高奢视觉极强，净利率20.0%、TK保本ROAS仅2.68×，与白金款B0CT52MPGD形成“金银双炮”", "易数良品2,146件立即可发！因近7日亚马逊退货有抬头(18.1%)，仓库拣货发TK前务必全检耳扣松紧，配防掉硅胶后堵"),
            "B0HQH6FT1G": ("全店最抗烧利润王者！F136植入级钛平背，4.5★/0%退货，TK直卖保本ROAS仅1.63×，放量容错空间极大", "立即可发！从a-us-qj调约200-240对(1849299/1844108/1849300)；同时提醒亚马逊运营把标题错字Moissaite改为Moissanite"),
            "B0H11RGSLX": ("4.5★+月销$5.9万+对标FastMoss #21 EOM垂坠耳环(+248%)，且公司正在重押14,699件采购在途，供应链保障最强", "可发一期！先调主推1833022/1833025约150-300对(注意1532928为共享子件)，出仓前重点全检杠杆扣回弹力，压退货至<6%"),
            "B0HQH9X9N3": ("5对装F136医用钛套装，4.4★/0%退货/CVR 10.3%，天然对标FastMoss #1 Excook多对套装($31.5万/月)做流量钩子", "切忌照搬亚马逊$12.7亏本促销价！TK站内佣金仅6%，定价$19.99-$24.99+20%达人佣金立即可跑正利润；注意去重实体库存约222套(勿按444误算)"),
            "B0H4YXS48D": ("高客单($52.54)品牌光环绝对王牌，对标FastMoss #26 ForeverVast(+1,554%)与240单网球手链爆款视频", "本地良品仅剩11件，但有1,542件正在采购在途！现在先调5-8条拍素材+寄样给达人预热，大货到仓全检卡扣后立即作为二期主炮放量"),
            "B0HJKH8W92": ("灰钻莫桑石肚脐环视觉暗黑高级，ASP高达$28.28，适合做高客单差异化搭配色", "本地仅63件无在采且4.0★/退10.8%；不要单独建新链重投，直接调30-40件挂在B0H8CW9QTC白钻肚脐环下做高溢价SKU"),
            "B0G912B9YP": ("4.4★/CVR 8.34%动销稳定，易数有590件现货", "亚马逊广告前毛利仅$3.24(TK保本ROAS高达4.62×)且与1.3万现货的B0CT52MPGD高度重叠；TK首期建议集中弹药打B0CT52MPGD+B0FSDW1ZYB，此款暂缓"),
        }
        for pa in added8_ids:
            p = p_map[pa]
            ag = per_parent_agg.get(pa, {"tot_av": 0, "purch": 0})
            tier = TK_VERDICTS[pa][0]
            adv, risk = extra_adv[pa]
            s3_rows.append([
                pa, p["role"], tier,
                f"30d销{p['u30']}件 / ${p['asp']:.2f} / {p['rating']:.1f}★ / 退{p['ret_30d']:.1f}%",
                f"去重良品可用 {ag['tot_av']:,} 件 / 采购在途 {ag['purch']:,} 件",
                adv, risk
            ])
        bulk_write(s3, 5, s3_rows)
        for i in range(len(s3_rows)):
            r = 5 + i
            s3.Rows(r).RowHeight = 46
            badge(s3.Cells(r, 3), s3_rows[i][2])
            for ci in range(1, n3 + 1):
                s3.Cells(r, ci).WrapText = True
        w3 = [13, 22, 24, 28, 24, 42, 46]
        for ci, w in enumerate(w3, 1):
            s3.Columns(ci).ColumnWidth = w
        freeze(s3, 4)

        # ================= SHEET 4: FASTMOSS CREATIVES & BUDGET =================
        h4 = ["对应主打产品组", "FastMoss 实盘爆款视频ID", "实盘数据表现(28d)", "18–22秒黄金脚本公式（AI批量改写）", "TK首期日预算建议", "72h赛马考核红线"]
        n4 = len(h4)
        style_banner(
            s4, n4,
            "FastMoss 美区实盘可复制爆款素材库 & TK 三阶段投放预算节奏（给尹垂安投放/内容团队）",
            "核心发现：FastMoss 美区 Top 20 莫桑石带货视频 100% 挂 AD 标 + 多出自 500–3,000 粉自营矩阵号 + 头部店 45%–74% GMV 来自商品卡搜索收割"
        )
        style_hdr(s4, 4, h4)
        s4_rows = [
            ["Halo光环耳钉 (B0FJMB6LZ1) + 杠杆扣 (B0H11RGSLX)", "7710210919594216718 / 7715942515521670413", "22.5万播/99单(19s AD)；13.8万播/215单(10s AD)", "暗底强光慢转火彩 → 测钻笔滴滴亮绿灯 → #moissanitevsdiamond 对比$3,000真钻 → GRA证书开箱", "$70–$100/天 (ABO 5条变体)", "CTR<1.2%或花满1.5×Max CPA零单即关；ROAS≥2.7×立刻加注"],
            ["平背三剑客 (B0GL244R9P / B0HQH6FT1G / B0F9WJ5YW6 / B0DL44G9ZV)", "7713415894281555214 / 7714671223740878093", "54.6万播/135单($2,018, 20s AD)；平背链接28d暴涨+195.4%仅22达人", "白色硅胶耳模近景演示平背不扎耳(No More Stabbing in Your Sleep) + 3秒正确旋拧教学 + 3对/8件多耳洞叠戴", "$70–$100/天 (优先推ROAS 1.63×的B0HQH6FT1G与1,517现货B0GL244R9P)", "B0HQH6FT1G ROAS≥1.8×即赚钱；B0GL244R9P ROAS≥2.8×放量"],
            ["经典双色底座 (B0CT52MPGD白金 + B0FSDW1ZYB 14K金 + B0HQH9X9N3 5对套)", "7710385856145673485 + Excook #1 ($31.5万/28d)", "HELLOICE 12.9万播/78单；Excook单月35%高佣推爆$31.5万", "手机手电筒直射极速闪烁(3s留存钩子) + 测钻笔过检 + 金银双色/5对高性价比礼盒开箱 + 亚马逊月销7,000+背书", "$60–$90/天 + 开启18%–25%高佣达人池", "结合商品卡搜索自然单综合ROI≥3.2×持续扩预算"],
            ["穿刺独占蓝海 (B0H8CW9QTC白钻 + B0HJKH8W92灰钻配色)", "7715382514394598669 (@delza.mois 581粉)", "19.7万播/193单(~$6,415, 20s AD)；Top 30肚脐环0竞品", "痛点对比：廉价肚脐环发黑过敏 vs G23植入级钛防水不褪色 + 真莫桑石过测钻笔微距火彩(注意画面合规)", "$50–$60/天 (低CPC抢穿刺细分第一)", "站内CVR高达10.75%，ROAS≥3.0×立刻加码锁定品类第一"],
            ["4.8★叠戴项链 (B0G43SWYCN) + 二期网球手链 (B0H4YXS48D)", "7715326000401255694 (@ddmoissanstones 2,764粉)", "33.8万播/240单(20s AD)；ForeverVast手链套28d +1,554%", "夸夸情绪钩子(Be Prepared to Get Lots of Compliments!) + 自然光锁骨/手腕佩戴闪光 + 节日礼赠开箱", "一期$50/天测B0G43；网球手链1,542件到货后$150+/天强攻", "B0G43 ROAS≥2.5×即立刻触发供应链翻单补货"],
        ]
        bulk_write(s4, 5, s4_rows)
        for i in range(len(s4_rows)):
            r = 5 + i
            s4.Rows(r).RowHeight = 46
            for ci in range(1, n4 + 1):
                s4.Cells(r, ci).WrapText = True
        w4 = [26, 24, 28, 46, 24, 34]
        for ci, w in enumerate(w4, 1):
            s4.Columns(ci).ColumnWidth = w
        freeze(s4, 4)

        s1.Activate()
        xl.CalculateFullRebuild()

        # Verify 0 formula errors
        errs = []
        for ws in wb.Worksheets:
            vals = ws.UsedRange.Value
            if not vals:
                continue
            if not isinstance(vals, tuple):
                vals = ((vals,),)
            for ri, row in enumerate(vals, 1):
                if not isinstance(row, tuple):
                    row = (row,)
                for ci, v in enumerate(row, 1):
                    if isinstance(v, int) and v in (-2146826281, -2146826246, -2146826265, -2146826259, -2146826273, -2146826288):
                        errs.append((ws.Name, ri, ci, v))
                    elif isinstance(v, str) and v in ("#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!"):
                        errs.append((ws.Name, ri, ci, v))

        wb.SaveAs(OUT_XLSX, FileFormat=51)
        print(f"SAVED WORKBOOK: {OUT_XLSX}")
        print(f"FORMULA ERRORS: {len(errs)}")
        print("SHEET1_KPI_ROW5:", [s1.Cells(5, c).Value for c in range(1, 9)])
        print("DEDUP_TOTALS_ROW2:", [s2.Cells(r2_tot, c).Value for c in (8, 9, 10, 11, 12, 13)])
    finally:
        try:
            wb.Close(SaveChanges=False)
        except Exception:
            pass
        xl.Quit()


if __name__ == "__main__":
    main()
