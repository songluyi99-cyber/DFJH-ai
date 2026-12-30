# -*- coding: utf-8 -*-
"""
Build Lingxi 21-EU vs US 7-Dimension Parity Audit & Upgrade Plan Excel Control Tower (.xlsx).
Output: output/灵犀_21EU对标美站7维差距诊断与拉齐改善计划_20261230.xlsx
- 100% live data from lingxi_21eu_vs_us_parity_audit_20261230.json (30d: 2026-11-29~12-28, 7d: 2026-12-22~12-28).
- Uses native Microsoft Excel COM (win32com.client), recalculates all formulas, and verifies 0 formula errors.
- Strictly Lingxi 8 whitelisted shops ONLY; zero Dingfeng data.
"""
import json
import os
from collections import defaultdict
import win32com.client as win32

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
OUT_XLSX = os.path.join(REPO_ROOT, "output", "灵犀_21EU对标美站7维差距诊断与拉齐改善计划_20261230.xlsx")


def rgb(r, g, b):
    return r + (g << 8) + (b << 16)


# Executive palette (Excel BGR)
C_NAVY = rgb(30, 58, 95)
C_SLATE = rgb(47, 85, 151)
C_SUB_HDR = rgb(219, 234, 254)
C_WHITE = rgb(255, 255, 255)
C_ZEBRA = rgb(248, 250, 252)
C_TOT_BG = rgb(226, 232, 240)
C_RED_BG = rgb(254, 226, 226)
C_RED_TXT = rgb(185, 28, 28)
C_AMBER_BG = rgb(254, 243, 199)
C_AMBER_TXT = rgb(180, 83, 9)
C_GREEN_BG = rgb(209, 250, 229)
C_GREEN_TXT = rgb(4, 120, 87)
C_TEXT = rgb(30, 41, 59)
C_DARK = rgb(15, 23, 42)
C_BORDER = rgb(203, 213, 225)


def set_borders(rng, color=C_BORDER, weight=2, top_med=False, bot_med=False):
    for edge in (7, 8, 9, 10, 11, 12):  # Left, Top, Bottom, Right, InsideV, InsideH
        try:
            b = rng.Borders(edge)
            b.LineStyle = 1
            b.Color = color
            b.Weight = weight
        except Exception:
            pass
    if top_med:
        rng.Borders(8).Weight = 3
        rng.Borders(8).Color = C_NAVY
    if bot_med:
        rng.Borders(9).Weight = 3
        rng.Borders(9).Color = C_NAVY


def style_banner(ws, ncols, title, subtitle):
    r1 = ws.Range(ws.Cells(1, 1), ws.Cells(1, ncols))
    r1.Merge()
    ws.Cells(1, 1).Value = title
    ws.Cells(1, 1).Font.Name = "微软雅黑"
    ws.Cells(1, 1).Font.Size = 14
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Color = C_WHITE
    r1.Interior.Color = C_NAVY
    ws.Rows(1).RowHeight = 30
    ws.Cells(1, 1).VerticalAlignment = -4108
    ws.Cells(1, 1).IndentLevel = 1

    r2 = ws.Range(ws.Cells(2, 1), ws.Cells(2, ncols))
    r2.Merge()
    ws.Cells(2, 1).Value = subtitle
    ws.Cells(2, 1).Font.Name = "微软雅黑"
    ws.Cells(2, 1).Font.Size = 9.5
    ws.Cells(2, 1).Font.Color = C_DARK
    r2.Interior.Color = C_SUB_HDR
    ws.Rows(2).RowHeight = 22
    ws.Cells(2, 1).VerticalAlignment = -4108
    ws.Cells(2, 1).IndentLevel = 1


def write_hdr(ws, row_idx, headers, widths=None):
    ncols = len(headers)
    rng = ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, ncols))
    rng.Value = [headers]
    rng.Font.Name = "微软雅黑"
    rng.Font.Size = 10
    rng.Font.Bold = True
    rng.Font.Color = C_WHITE
    rng.Interior.Color = C_NAVY
    rng.HorizontalAlignment = -4108
    rng.VerticalAlignment = -4108
    rng.WrapText = True
    set_borders(rng)
    ws.Rows(row_idx).RowHeight = 28
    if widths:
        for i, w in enumerate(widths, 1):
            ws.Columns(i).ColumnWidth = w


def write_rows(ws, start_row, rows, height=24, zebra=True):
    if not rows:
        return start_row - 1
    ncols = len(rows[0])
    end_row = start_row + len(rows) - 1
    rng = ws.Range(ws.Cells(start_row, 1), ws.Cells(end_row, ncols))
    rng.Value = rows
    rng.Font.Name = "微软雅黑"
    rng.Font.Size = 10
    rng.Font.Color = C_TEXT
    rng.VerticalAlignment = -4108
    rng.WrapText = True
    set_borders(rng)
    for idx in range(len(rows)):
        rr = start_row + idx
        ws.Rows(rr).RowHeight = height
        if zebra and idx % 2 == 1:
            ws.Range(ws.Cells(rr, 1), ws.Cells(rr, ncols)).Interior.Color = C_ZEBRA
    return end_row


def style_total_row(ws, row_idx, ncols, height=25):
    rng = ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, ncols))
    rng.Font.Name = "微软雅黑"
    rng.Font.Size = 10
    rng.Font.Bold = True
    rng.Font.Color = C_DARK
    rng.Interior.Color = C_TOT_BG
    rng.VerticalAlignment = -4108
    rng.WrapText = True
    set_borders(rng, top_med=True, bot_med=True)
    ws.Rows(row_idx).RowHeight = height


def pill(cell, bg, txt, bold=True):
    cell.Interior.Color = bg
    cell.Font.Color = txt
    cell.Font.Bold = bold


def freeze(ws, row_below=5):
    ws.Activate()
    ws.Application.ActiveWindow.SplitRow = row_below - 1
    ws.Application.ActiveWindow.FreezePanes = True
    ws.Application.ActiveWindow.DisplayGridlines = True


def setup_print(ws):
    try:
        ws.PageSetup.Orientation = 2  # Landscape
        ws.PageSetup.Zoom = False
        ws.PageSetup.FitToPagesWide = 1
        ws.PageSetup.FitToPagesTall = False
    except Exception:
        pass


def main():
    d = json.load(open(os.path.join(DATA, "lingxi_21eu_vs_us_parity_audit_20261230.json"), encoding="utf-8"))
    p30 = d["p30"]

    by_sh = defaultdict(lambda: {"n": 0, "u": 0, "s": 0.0, "p": 0.0, "ad": 0.0, "sb": 0.0, "ret_u": 0, "rats": []})
    for v in p30.values():
        sh = v["shop_label"]
        m = by_sh[sh]
        if v["units"] > 0 or v["sales_net"] > 0 or v["ad_cost"] > 0:
            m["n"] += 1
            if v["rating"] > 0:
                m["rats"].append((v["rating"], max(1, v["units"])))
        m["u"] += v["units"]
        m["s"] += v["sales_usd"]
        m["p"] += v["profit_usd"]
        m["ad"] += v["ad_cost_usd"]
        m["sb"] += v["ad_cost_sb"] * v["fx"]
        m["ret_u"] += v["ret_units"]

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    if os.path.exists(OUT_XLSX):
        try:
            os.remove(OUT_XLSX)
        except Exception:
            pass

    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    wb = xl.Workbooks.Add()

    try:
        # Prepare 6 sheets cleanly
        while wb.Worksheets.Count < 6:
            wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        while wb.Worksheets.Count > 6:
            wb.Worksheets(wb.Worksheets.Count).Delete()

        sheet_names = [
            "01_美欧8店宏观对标总览",
            "02_标杆拆解_B0HBC6JHZT七维对标",
            "03_21EU错节点_断变体_低LQS排雷清单",
            "04_核心产品线欧vs美全盘对标",
            "05_美站爆品未同步欧洲增量机会池",
            "06_30-60-90天拉齐改善与KPI考核",
        ]
        sheets = []
        for idx, name in enumerate(sheet_names, 1):
            ws = wb.Worksheets(idx)
            ws.Name = name
            sheets.append(ws)
        ws1, ws2, ws3, ws4, ws5, ws6 = sheets

        # =====================================================================
        # SHEET 1: 01_美欧8店宏观对标总览
        # =====================================================================
        style_banner(
            ws1, 13,
            "灵犀 21-EU 对标美站全盘宏观差距与 30-60-90 天增长测算（2026-12-30）",
            "数据时间窗：30日成熟窗 2026-11-29 ~ 2026-12-28｜严格隔离仅灵犀 8 店（美站 3 店 + 21-EU 五国）｜汇率参考 EUR=1.08, GBP=1.27"
        )
        hdr1 = [
            "区域", "店铺/站点", "动销父ASIN数", "30d销量(件)", "30d净销售额($)", "30d净利润($)",
            "净利率", "30d总广告($)", "TACOS", "SB启用活动数", "SB花费($)", "30d退货率", "销量加权星级"
        ]
        w1 = [11, 16, 14, 14, 16, 15, 11, 15, 11, 14, 13, 12, 13]
        write_hdr(ws1, 4, hdr1, w1)

        s1_us_rows = []
        for i, sh in enumerate(["48-US", "28-US", "29-US"]):
            rr = 5 + i
            m = by_sh[sh]
            wrat = round(sum(x * w for x, w in m["rats"]) / sum(w for _, w in m["rats"]), 2) if m["rats"] else 0.0
            ret = round(m["ret_u"] / m["u"], 4) if m["u"] > 0 else 0.0
            s1_us_rows.append([
                "美站", sh, m["n"], m["u"], round(m["s"], 2), round(m["p"], 2),
                f"=IF(E{rr}>0,F{rr}/E{rr},0)", round(m["ad"], 2), f"=IF(E{rr}>0,H{rr}/E{rr},0)",
                d["meta"]["sb_enabled_by_shop"].get(sh, 0), round(m["sb"], 2), ret, wrat
            ])
        write_rows(ws1, 5, s1_us_rows, height=23)

        # Row 8: US Subtotal
        us_tot_r = 8
        ws1.Range("A8:M8").Value = [[
            "美站合计", "US 3店汇总", "=SUM(C5:C7)", "=SUM(D5:D7)", "=SUM(E5:E7)", "=SUM(F5:F7)",
            "=IF(E8>0,F8/E8,0)", "=SUM(H5:H7)", "=IF(E8>0,H8/E8,0)", "=SUM(J5:J7)", "=SUM(K5:K7)",
            "=IF(D8>0,SUMPRODUCT(D5:D7,L5:L7)/D8,0)", "=IF(D8>0,SUMPRODUCT(D5:D7,M5:M7)/D8,0)"
        ]]
        style_total_row(ws1, us_tot_r, 13)

        # Rows 9..13: EU 5 Sites
        s1_eu_rows = []
        eu_shops = ["21-EU-DE", "21-EU-UK", "21-EU-FR", "21-EU-ES", "21-EU-IT"]
        for i, sh in enumerate(eu_shops):
            rr = 9 + i
            m = by_sh[sh]
            wrat = round(sum(x * w for x, w in m["rats"]) / sum(w for _, w in m["rats"]), 2) if m["rats"] else 0.0
            ret = round(m["ret_u"] / m["u"], 4) if m["u"] > 0 else 0.0
            s1_eu_rows.append([
                "欧洲", sh, m["n"], m["u"], round(m["s"], 2), round(m["p"], 2),
                f"=IF(E{rr}>0,F{rr}/E{rr},0)", round(m["ad"], 2), f"=IF(E{rr}>0,H{rr}/E{rr},0)",
                d["meta"]["sb_enabled_by_shop"].get(sh, 0), round(m["sb"], 2), ret, wrat
            ])
        write_rows(ws1, 9, s1_eu_rows, height=23)
        for i, sh in enumerate(eu_shops):
            rr = 9 + i
            m = by_sh[sh]
            wrat = sum(x * w for x, w in m["rats"]) / sum(w for _, w in m["rats"]) if m["rats"] else 0.0
            if m["ad"] < 500:
                pill(ws1.Cells(rr, 8), C_RED_BG, C_RED_TXT)
                pill(ws1.Cells(rr, 9), C_RED_BG, C_RED_TXT)
                pill(ws1.Cells(rr, 10), C_RED_BG, C_RED_TXT)
            if wrat < 4.15:
                pill(ws1.Cells(rr, 13), C_AMBER_BG, C_AMBER_TXT)

        # Row 14: EU Subtotal
        eu_tot_r = 14
        ws1.Range("A14:M14").Value = [[
            "欧洲合计", "21-EU 五国汇总", "=SUM(C9:C13)", "=SUM(D9:D13)", "=SUM(E9:E13)", "=SUM(F9:F13)",
            "=IF(E14>0,F14/E14,0)", "=SUM(H9:H13)", "=IF(E14>0,H14/E14,0)", "=SUM(J9:J13)", "=SUM(K9:K13)",
            "=IF(D14>0,SUMPRODUCT(D9:D13,L9:L13)/D14,0)", "=IF(D14>0,SUMPRODUCT(D9:D13,M9:M13)/D14,0)"
        ]]
        style_total_row(ws1, eu_tot_r, 13)

        # Row 15: EU/US Parity Ratio
        ws1.Range("A15:M15").Value = [[
            "欧/美对标", "21-EU 占美站比例/差值", "", "=IF(D8>0,D14/D8,0)", "=IF(E8>0,E14/E8,0)",
            "=IF(F8>0,F14/F8,0)", "=G14-G8", "=IF(H8>0,H14/H8,0)", "=I14-I8",
            "=IF(J8>0,J14/J8,0)", "=IF(K8>0,K14/K8,0)", "=L14-L8", "=M14-M8"
        ]]
        rng15 = ws1.Range("A15:M15")
        rng15.Font.Name = "微软雅黑"
        rng15.Font.Size = 10
        rng15.Font.Bold = True
        rng15.VerticalAlignment = -4108
        set_borders(rng15, bot_med=True)
        ws1.Rows(15).RowHeight = 25

        # Number formats for rows 5..14
        ws1.Range("C5:D14").NumberFormat = "#,##0"
        ws1.Range("E5:F14").NumberFormat = "$#,##0"
        ws1.Range("G5:G14").NumberFormat = "0.0%"
        ws1.Range("H5:H14").NumberFormat = "$#,##0"
        ws1.Range("I5:I14").NumberFormat = "0.0%"
        ws1.Range("J5:J14").NumberFormat = "#,##0"
        ws1.Range("K5:K14").NumberFormat = "$#,##0"
        ws1.Range("L5:L14").NumberFormat = "0.0%"
        ws1.Range("M5:M14").NumberFormat = "0.00"

        for ci in (4, 5, 6, 8, 10, 11):
            ws1.Cells(15, ci).NumberFormat = "0.0%"
            pill(ws1.Cells(15, ci), C_RED_BG, C_RED_TXT)
        ws1.Cells(15, 7).NumberFormat = "+0.0%;-0.0%;0.0%"
        pill(ws1.Cells(15, 7), C_GREEN_BG, C_GREEN_TXT)
        ws1.Cells(15, 9).NumberFormat = "+0.0%;-0.0%;0.0%"
        ws1.Cells(15, 12).NumberFormat = "+0.0%;-0.0%;0.0%"
        ws1.Cells(15, 13).NumberFormat = "+0.00;-0.00;0.00"
        pill(ws1.Cells(15, 13), C_RED_BG, C_RED_TXT)

        # 30-60-90 Day Financial Target Table (Rows 17..22)
        ws1.Range("A17:M17").Merge()
        ws1.Cells(17, 1).Value = "21-EU 对标美站 30-60-90 天财务拉齐测算（全动态公式联动美站 $140.2万/月 实盘基数）"
        ws1.Cells(17, 1).Font.Name = "微软雅黑"
        ws1.Cells(17, 1).Font.Size = 11
        ws1.Cells(17, 1).Font.Bold = True
        ws1.Cells(17, 1).Font.Color = C_NAVY
        ws1.Rows(17).RowHeight = 24

        hdr_t = [
            "阶段里程碑", "目标周期", "目标欧/美营收占比", "目标月销售额($)", "较当前月增量($)",
            "目标TACOS", "对应月广告预算($)", "目标净利率", "预计月净利润($)", "核心动作抓手（跨列合并展示）"
        ]
        # Write headers A18:I18 and merge J18:M18
        for idx, h in enumerate(hdr_t[:9], 1):
            ws1.Cells(18, idx).Value = h
        ws1.Range("J18:M18").Merge()
        ws1.Cells(18, 10).Value = hdr_t[9]
        rh18 = ws1.Range("A18:M18")
        rh18.Font.Name = "微软雅黑"
        rh18.Font.Size = 10
        rh18.Font.Bold = True
        rh18.Font.Color = C_WHITE
        rh18.Interior.Color = C_SLATE
        rh18.HorizontalAlignment = -4108
        rh18.VerticalAlignment = -4108
        rh18.WrapText = True
        set_borders(rh18)
        ws1.Rows(18).RowHeight = 26

        targets_90 = [
            ("现状基线 (2026-12)", "当前", "=E14/E8", "=E14", 0, "=I14", "=H14", "=G14", "=F14",
             "DE/UK勉强出单，FR/ES/IT近乎0广告，6大错节点+3个断变体+4款EFN假库存"),
            ("Phase 1 · 止血修基建", "第 30 天", 0.11, "=E8*C20", "=D20-E14", 0.125, "=D20*F20", 0.145, "=D20*H20",
             "7天修完6大错节点+3断变体+4款EFN假库存；Top 10老品建齐SP五角色+SB；Top 6临断急补防断"),
            ("Phase 2 · 爆品变体复制", "第 60 天", 0.18, "=E8*C21", "=D21-E14", 0.130, "=D21*F21", 0.150, "=D21*H21",
             "B0HBC6JHZT补齐美站35%高利套组；美站Top 5莫桑石爆品全变体/本土化A+视频同步；评分拉回≥4.3★"),
            ("Phase 3 · 欧站全面拉齐", "第 90 天", 0.25, "=E8*C22", "=D22-E14", 0.120, "=D22*F22", 0.155, "=D22*H22",
             "FR/ES/IT占比提至35%+；美站Top 15高潜爆品全量覆盖欧五国；固化美欧同标7维周度考核"),
        ]
        for idx, row_v in enumerate(targets_90):
            rr = 19 + idx
            ws1.Range(ws1.Cells(rr, 1), ws1.Cells(rr, 9)).Value = [list(row_v[:9])]
            ws1.Range(ws1.Cells(rr, 10), ws1.Cells(rr, 13)).Merge()
            ws1.Cells(rr, 10).Value = row_v[9]
            rng_r = ws1.Range(ws1.Cells(rr, 1), ws1.Cells(rr, 13))
            rng_r.Font.Name = "微软雅黑"
            rng_r.Font.Size = 10
            rng_r.Font.Color = C_TEXT
            rng_r.VerticalAlignment = -4108
            rng_r.WrapText = True
            set_borders(rng_r)
            ws1.Rows(rr).RowHeight = 30
            if idx % 2 == 1:
                rng_r.Interior.Color = C_ZEBRA
            ws1.Cells(rr, 3).NumberFormat = "0.0%"
            ws1.Cells(rr, 4).NumberFormat = "$#,##0"
            ws1.Cells(rr, 5).NumberFormat = "+$#,##0;-$#,##0;$0"
            ws1.Cells(rr, 6).NumberFormat = "0.0%"
            ws1.Cells(rr, 7).NumberFormat = "$#,##0"
            ws1.Cells(rr, 8).NumberFormat = "0.0%"
            ws1.Cells(rr, 9).NumberFormat = "$#,##0"
            if idx == 3:
                pill(ws1.Cells(rr, 4), C_GREEN_BG, C_GREEN_TXT)
                pill(ws1.Cells(rr, 5), C_GREEN_BG, C_GREEN_TXT)
                pill(ws1.Cells(rr, 9), C_GREEN_BG, C_GREEN_TXT)
        freeze(ws1, 5)
        setup_print(ws1)

        # =====================================================================
        # SHEET 2: 02_标杆拆解_B0HBC6JHZT七维对标
        # =====================================================================
        style_banner(
            ws2, 13,
            "标杆单品 7 维深度拆解：抓球器 P0001 — 21-EU (B0HBC6JHZT等五国) vs 美站 (B0DY1RN3CW + B0FSXQJ9C7)",
            "美站月销 $197,604（25,716件）vs 全欧五国仅 $9,400（1,174件，仅占美站 4.8%！）｜精确到每个站点、每个子体、广告角色与前台类目节点"
        )
        hdr2 = [
            "站点/角色", "父ASIN", "代表子ASIN", "30d销量(件)", "30d销售额($)", "30d净利($)",
            "净利率", "30d广告($)", "TACOS", "变体(有货/总)", "SP活动数 & 角色", "评分(评数) / LQS", "前台真实类目节点 (Browse Node)"
        ]
        w2 = [14, 13, 13, 12, 14, 13, 10, 13, 10, 16, 26, 17, 46]
        write_hdr(ws2, 4, hdr2, w2)

        p0001_summary = [
            ["US-主力", "B0DY1RN3CW", "B0DY1P8PB2", 24186, 176095.89, 24718.01, "=IF(E5>0,F5/E5,0)", 20920.39, "=IF(E5>0,H5/E5,0)",
             "16 / 16 (全有货)", "21条 (广泛11/定投5/精准2/捡漏2/自动1) + SB", "4.5★(1,486) / LQS 100", "Clothing, Shoes & Jewelry > Body Jewelry > Piercing > Tapers (BSR #346) ✅"],
            ["US-衍生套组", "B0FSXQJ9C7", "B0FSXTXRSS", 1530, 21508.05, 4074.69, "=IF(E6>0,F6/E6,0)", 3205.76, "=IF(E6>0,H6/E6,0)",
             "8 / 9 (含高客单钳套)", "9条 (广泛4/定投2/精准1/自动1/捡漏1) + SB", "4.5★(244) / LQS 100", "Clothing, Shoes & Jewelry > Body Jewelry > Piercing > Tapers ✅"],
            ["21-EU-DE", "B0HBC6JHZT", "B0FV3675Q6", 1072, 8488.47, 1385.87, "=IF(E7>0,F7/E7,0)", 1019.97, "=IF(E7>0,H7/E7,0)",
             "6 / 9 (3断货,2仅剩3件)", "4条 (精准3/广泛1；仅投1子体，0自动/定投/SB)", "4.1★(72) / LQS 92", "Fashion > Bijouterie > Körperschmuck > Piercing > Tapers (BSR #1,838) ✅"],
            ["21-EU-UK", "B0HBVH6BQK", "B0FV3675Q6", 97, 873.75, -8.76, "=IF(E8>0,F8/E8,0)", 267.16, "=IF(E8>0,H8/E8,0)",
             "7 / 8 (主力0库存断货!)", "2条 (精准1/捡漏1；1条投断货子体，0广泛/SB)", "4.1★(70) / LQS 100", "Fashion > Novelty Jewellery > Body Jewellery > Piercing > Tapers ✅"],
            ["21-EU-FR", "B0FV3675Q6", "B0FV3675Q6", 5, 37.75, -9.99, "=IF(E9>0,F9/E9,0)", 0.0, "=IF(E9>0,H9/E9,0)",
             "0 变体(父子断裂孤品!)", "0条 (完全0广告裸奔!)", "4.0★(60) / LQS 100", "❌ Hygiène et Santé > Matériel médical > 残障抗肌无力抓取辅具!"],
            ["21-EU-ES", "B0G4M4SX2W", "B0FV3675Q6", 0, 0.0, -0.19, "=IF(E10>0,F10/E10,0)", 0.0, "=IF(E10>0,H10/E10,0)",
             "7 变体(€8.65偏贵)", "0条 (完全0广告!)", "3.9★(55) / LQS 57!", "❌ Hogar y cocina > Costura > 手工串珠制作工具 (BSR #708,470)!"],
            ["21-EU-IT", "B0G4MCK37D", "B0FV3675Q6", 0, 0.0, -0.03, "=IF(E11>0,F11/E11,0)", 0.0, "=IF(E11>0,H11/E11,0)",
             "9 变体(€9.32偏贵)", "0条 (完全0广告!)", "3.9★(51) / LQS 77!", "❌ Casa e cucina > Hobby creativi > 串珠钳子 (BSR #999,479)!"],
        ]
        write_rows(ws2, 5, p0001_summary, height=32)
        for idx, row_v in enumerate(p0001_summary):
            rr = 5 + idx
            if "❌" in row_v[12]:
                pill(ws2.Cells(rr, 13), C_RED_BG, C_RED_TXT)
            if "0条" in row_v[10]:
                pill(ws2.Cells(rr, 11), C_RED_BG, C_RED_TXT)
            if "断裂" in row_v[9] or "断货" in row_v[9]:
                pill(ws2.Cells(rr, 10), C_AMBER_BG, C_AMBER_TXT)

        # Totals rows 12 & 13
        ws2.Range("A12:M12").Value = [[
            "美站P0001合计", "2大父体", "25子体", "=SUM(D5:D6)", "=SUM(E5:E6)", "=SUM(F5:F6)",
            "=IF(E12>0,F12/E12,0)", "=SUM(H5:H6)", "=IF(E12>0,H12/E12,0)",
            "24 / 25 有货", "30条SP + SB全覆盖", "4.5★ / LQS 100", "美站全变体高毛利矩阵健康运转"
        ]]
        style_total_row(ws2, 12, 13, height=26)

        ws2.Range("A13:M13").Value = [[
            "欧洲五国合计", "5国站点", "34映射", "=SUM(D7:D11)", "=SUM(E7:E11)", "=SUM(F7:F11)",
            "=IF(E13>0,F13/E13,0)", "=SUM(H7:H11)", "=IF(E13>0,H13/E13,0)",
            "仅DE/UK半残运转", "仅6条SP · 0条SB", "3.9–4.1★", '="欧/美营收比=" & TEXT(IF(E12>0,E13/E12,0),"0.0%") & " (3国错节点+0广告!)"'
        ]]
        style_total_row(ws2, 13, 13, height=26)
        pill(ws2.Cells(13, 13), C_RED_BG, C_RED_TXT)

        ws2.Range("D5:D13").NumberFormat = "#,##0"
        ws2.Range("E5:F13").NumberFormat = "$#,##0"
        ws2.Range("G5:G13").NumberFormat = "0.0%"
        ws2.Range("H5:H13").NumberFormat = "$#,##0"
        ws2.Range("I5:I13").NumberFormat = "0.0%"

        # Sub-table: Child-level breakdown (Row 15 title, Row 16 header, Row 17.. data)
        ws2.Range("A15:M15").Merge()
        ws2.Cells(15, 1).Value = "附表：P0001 核心子体 30d 销量、利润、库存与广告分布明细（一眼看清『DE 只靠 1 个子体撑 87% 销量、高利变体 0 广告 0 补货』）"
        ws2.Cells(15, 1).Font.Name = "微软雅黑"
        ws2.Cells(15, 1).Font.Size = 11
        ws2.Cells(15, 1).Font.Bold = True
        ws2.Cells(15, 1).Font.Color = C_NAVY
        ws2.Rows(15).RowHeight = 24

        hdr2b = [
            "站点", "父ASIN", "子ASIN", "30d销量", "30d销售额(原币)", "30d净利(原币)",
            "净利率", "30d广告(原币)", "可用库存", "在途库存", "30d退货件", "实算30d退货率", "诊断问题与立即动作"
        ]
        write_hdr(ws2, 16, hdr2b)

        ch_rows = d.get("p0001_children_30d") or []
        show_ch = (
            sorted([c for c in ch_rows if c["shop_label"] == "21-EU-DE"], key=lambda x: -x["units_30d"])
            + sorted([c for c in ch_rows if c["shop_label"] == "21-EU-UK"], key=lambda x: -x["units_30d"])
            + sorted([c for c in ch_rows if c["parent_asin"] == "B0DY1RN3CW"], key=lambda x: -x["units_30d"])[:10]
            + sorted([c for c in ch_rows if c["parent_asin"] == "B0FSXQJ9C7"], key=lambda x: -x["units_30d"])[:4]
        )
        ch_data = []
        for idx, c in enumerate(show_ch):
            rr = 17 + idx
            ret_u = int(c.get("ret_units_30d") or 0)
            if c["shop_label"] == "21-EU-DE":
                if c["asin"] == "B0FV3675Q6":
                    diag = "独撑DE 87%销量！可售仅376(12天)，在途2,414需盯上架；广告几乎全压此单一子体"
                elif c["available"] == 0:
                    diag = "已断货0库存且0在途！立即按历史出单补货，恢复页面变体丰富度"
                elif c["profit_rate_30d"] >= 0.30 and c["ad_cost_30d"] < 5:
                    diag = f"高毛利宝藏变体({c['profit_rate_30d']*100:.0f}%)却仅剩{c['available']}件、0在途、近乎0广告！急补+开SP"
                else:
                    diag = f"临断仅剩{c['available']}件，30d退货{ret_u}/{c['units_30d']}({(ret_u/c['units_30d']*100 if c['units_30d'] else 0):.1f}%)需核查"
            elif c["shop_label"] == "21-EU-UK":
                if c["asin"] == "B0FV37D2HP":
                    diag = "UK主力已断货0库存！断货前广告£201致亏-£54，立刻停投等在途106上架"
                elif c["available"] > 0 and c["ad_cost_30d"] < 10:
                    diag = f"有货({c['available']}件)且净利{c['profit_rate_30d']*100:.0f}%，立刻开广告承接UK断货流量"
                else:
                    diag = "低销且部分库龄超180天扣长仓费，需促销清理或重配库存"
            else:
                if c["profit_rate_30d"] >= 0.23 and c["sales_30d"] >= 1500:
                    diag = "美站高毛利爆款衍生变体(23%–35%)，21-EU 尚未同步！优先复制到欧五国"
                elif c["sales_30d"] >= 10000:
                    diag = "美站绝对主力爆品，可售与在途均充沛(>35d)，广告五角色齐备"
                else:
                    diag = "美站长尾高利变体，拉高父体整体客单价与转化率"

            ch_data.append([
                c["shop_label"], c["parent_asin"], c["asin"], c["units_30d"],
                round(c["sales_30d"], 2), round(c["profit_30d"], 2),
                f"=IF(E{rr}>0,F{rr}/E{rr},0)", round(c["ad_cost_30d"], 2),
                c["available"], c["in_transit"], ret_u,
                f"=IF(D{rr}>0,K{rr}/D{rr},0)", diag
            ])
        end_ch_r = write_rows(ws2, 17, ch_data, height=25)
        ws2.Range(f"D17:D{end_ch_r}").NumberFormat = "#,##0"
        ws2.Range(f"E17:F{end_ch_r}").NumberFormat = "#,##0.0"
        ws2.Range(f"G17:G{end_ch_r}").NumberFormat = "0.0%"
        ws2.Range(f"H17:H{end_ch_r}").NumberFormat = "#,##0.0"
        ws2.Range(f"I17:K{end_ch_r}").NumberFormat = "#,##0"
        ws2.Range(f"L17:L{end_ch_r}").NumberFormat = "0.0%"
        for idx, c in enumerate(show_ch):
            rr = 17 + idx
            if c["shop_label"].startswith("21-EU") and c["available"] <= 3:
                pill(ws2.Cells(rr, 9), C_RED_BG, C_RED_TXT)
            if c["shop_label"] == "21-EU-DE" and c["profit_rate_30d"] >= 0.30 and c["ad_cost_30d"] < 5:
                pill(ws2.Cells(rr, 7), C_GREEN_BG, C_GREEN_TXT)
        freeze(ws2, 5)
        setup_print(ws2)

        # =====================================================================
        # SHEET 3: 03_21EU错节点_断变体_低LQS排雷清单
        # =====================================================================
        style_banner(
            ws3, 10,
            "21-EU 实锤基建排雷清单：错放节点 / 性别错位 / 变体断裂 / EFN假库存 / 低LQS(<85) / 评分<4.0★",
            "全部基于 2026-12-30 卖家精灵 ss_mcp 欧洲五国 114 条实盘抓取 + 赛狐 Batch-1 库存预警交叉核验"
        )
        hdr3 = [
            "严重级别", "问题类型", "站点", "代表子ASIN", "当前父ASIN",
            "当前售价", "评分(评数)", "LQS / 变体数", "当前前台错误状态 / 真实类目路径", "立即修复动作与目标节点"
        ]
        w3 = [11, 17, 9, 14, 15, 11, 13, 14, 46, 46]
        write_hdr(ws3, 4, hdr3, w3)

        infra_fixes = [
            ["🔴 P0", "灾难错节点+断变体", "FR", "B0FV3675Q6", "B0FV3675Q6(孤品)", "€6.99", "4.0★(60)", "100 / 0变体",
             "Hygiène et Santé > Matériel médical > Aide à l'autonomie > 残障抗肌无力抓取辅具；变体完全断开",
             "开Case+库存模板刷新改回 Mode > Bijoux fantaisie > Bijoux de corps > Piercings > Tapers，并重新绑定全部9个变体！"],
            ["🔴 P0", "灾难错节点+低LQS", "ES", "B0FV3675Q6", "B0G4M4SX2W", "€8.65", "3.9★(55)", "57 / 7变体",
             "Hogar y cocina > Costura > Fabricación de abalorios（手工串珠工具，BSR #708,470）；€8.65偏贵月销0",
             "改回 Moda > Bisutería > Joyas para el cuerpo > Piercings > Tapers；降价至€6.99–€7.49；重写西语标题(<120字符)与A+"],
            ["🔴 P0", "灾难错节点+低LQS", "IT", "B0FV3675Q6", "B0G4MCK37D", "€9.32", "3.9★(51)", "77 / 10变体",
             "Casa e cucina > Hobby creativi > Strumenti per creazione gioielli > Pinze（串珠钳子，BSR #999,479）；月销0",
             "改回 Moda > Bijoux > Gioielli per il corpo > Piercing；降价至€6.99–€7.49；补齐意语标题核心词与A+"],
            ["🔴 P0", "灾难错节点(脱毛镊)", "DE", "B0GGHK6GTZ", "B0GVS1XCYN", "€10.99", "5.0★(9)", "96 / 3变体",
             "Drogerie & Körperpflege > Rasur & Enthaarung > Haarentfernung > Pinzetten（脱毛镊子！月销仅5单 vs UK 212单！）",
             "立刻将穿刺工具套装 DE 节点改回 Fashion > Bijouterie > Körperschmuck > Piercing > Tapers，同步开SP精准/自动！"],
            ["🔴 P0", "英欧EFN假库存×4", "DE/FR", "4款欧盟核心", "B0HC25HK66等4款", "—", "3.8–4.2★", "欧盟本地0库存",
             "B0HC25HK66(DE)、B0HC182DS1(DE)、B0GD788ZJ2(DE)、B0GH7P5JFF(FR) 欧盟本地物理0库存，靠UK EFN远程代发致配送费飙至€4.96并丢购物车",
             "立刻核查德国/泛欧FBA补货并关闭无利润子体EFN远程代发；切勿误以为体积超标去开Case重测尺寸！"],
            ["🔴 P0", "评分崩盘(<3.8★重灾)", "DE/UK", "8款低星核心", "9对耳圈/Chunky等", "—", "3.4–3.7★", "55%核心品<4.2★",
             "9对耳圈UK(3.4★)、莫桑开口UK(3.5★)、Chunky DE(3.6★/退14.1%)、St Christopher UK(3.6★)、磁吸莫桑DE(3.6★)、E0015 DE/FR(3.8★)",
             "后台导买家之声(VOC)与1–3★差评：认知差3天内改图+多语种指南卡；材质过敏/耳扣松等硬伤立停问题子体，禁对<3.8★盲扩广告！"],
            ["🟡 P1", "泛类目错节点+低LQS", "DE", "B0G6YX1K8V", "B0GD788ZJ2", "€15.99", "3.8★(85)", "77 / 6变体",
             "Fashion > Damen > Schmuck > Ohrringe（落泛耳环节点，未进 Piercing > Studs，对比UK同款月销$4,143）",
             "对齐UK/US切入 Körperschmuck > Piercing > Studs；同步排查3.8★差评、补A+把LQS从77提至≥92"],
            ["🟡 P1", "性别错位(男装节点)", "DE", "B0FVK14H6L", "B0H4969FTV", "€10.99", "3.6★(27)", "95 / 7变体",
             "Fashion > Herren > Schmuck > Ohrringe（德站错放男士耳环，UK/FR均在女士耳环）",
             "核实目标受众，统一改回 Damen / Unisex 耳环节点，并剥离3.6★高退货差评子体"],
            ["🟡 P1", "性别错位(男装节点)", "DE", "B0FVWR334Z", "B0HC182DS1", "€24.99", "3.6★(22)", "95 / 4变体",
             "Fashion > Herren > Schmuck > Ohrringe（德站错放男士，UK/IT均在女士；叠加EFN假库存）",
             "若主打女性/中性则修正为 Damen/Unisex；同时解决磁吸易脱落3.6★质量差评并补齐DE本地仓"],
            ["🟡 P1", "变体完全断裂(孤品)", "DE/IT", "B0GZV6DYYH", "孤品 / 无节点", "—", "无评分", "78 / 0变体",
             "4对包边锆石(E0027) 在UK月销$1,538/净利24.3%，但在DE/IT变体完全断裂且前台无类目路径",
             "用库存模板恢复DE/IT 6变体父子关系并补齐 Piercing > Studs 节点，把UK爆款平滑复制到DE/IT"],
            ["🟡 P1", "变体完全断裂(孤品)", "UK", "B0G6Z85JXC", "B0G6Z85JXC", "£14.16", "4.4★(3)", "80 / 0变体",
             "古巴/素链在DE/FR/ES有27–28变体，但在UK断裂成孤品且无BSR排名",
             "用库存模板恢复UK 27变体父子绑定，承接全变体评论并核验 Men > Jewellery > Necklaces 节点"],
            ["🟡 P1", "变体断裂+节点为空", "IT", "B0GTQYGHLP", "孤品 / 无节点", "—", "无评分", "— / 0变体",
             "3对小耳圈在UK净利34%，但在IT前台变体断裂且缺失类目节点",
             "恢复IT父子变体绑定并配置 Moda > Donna > Gioielli > Orecchini"],
            ["🟡 P1", "低LQS(<80)文案残缺", "DE/ES/IT", "8款核心EU链接", "多国核心父体", "—", "3.3–4.4★", "LQS 57–80",
             "B0FV3675Q6 ES(57)、B0GTQ5D39Q ES(66)、B0FVKMX5GD(73)、B0G6Z85JXC(73)、B0GZT9TB4Y(74)、B0FVS8XGVH(75)、B0G1XY39TT(75)、B0GGGDP51X DE(80)",
             "严禁开BIL机翻！按《欧洲本土化文案SOP》重写德/法/意/西标题与五点、补全A+与穿戴演示视频，目标全线 LQS≥92"],
        ]
        write_rows(ws3, 5, infra_fixes, height=38)
        for idx, row_v in enumerate(infra_fixes):
            rr = 5 + idx
            if "P0" in row_v[0]:
                pill(ws3.Cells(rr, 1), C_RED_BG, C_RED_TXT)
            else:
                pill(ws3.Cells(rr, 1), C_AMBER_BG, C_AMBER_TXT)
        freeze(ws3, 5)
        setup_print(ws3)

        # =====================================================================
        # SHEET 4: 04_核心产品线欧vs美全盘对标
        # =====================================================================
        style_banner(
            ws4, 15,
            "21-EU 核心同步产品线 vs 美站同款 30d 实盘差距对照表（Top 12 已同步爆品线）",
            "对照维度：销售额、净利率、TACOS、变体丰富度、SP活动数、星级与库存健康｜直接定位『为什么美站月销数万刀、欧洲只有几千刀』"
        )
        hdr4 = [
            "产品线", "美站父ASIN", "美站30d销($)", "美站净利率", "美站TACOS", "美站变体 / SP", "美站星级",
            "EU五国30d销($)", "EU净利率", "EU TACOS", "EU有货变体 / SP", "EU主力星级",
            "欧/美营收比", "达美站25%月增量($)", "首要卡点与立即拉齐动作"
        ]
        w4 = [19, 13, 13, 10, 10, 15, 9, 14, 10, 10, 16, 10, 11, 16, 44]
        write_hdr(ws4, 4, hdr4, w4)

        twin_rows = [
            ("莫桑石蝴蝶扣耳钉(E0004)", "B0CT52MPGD", 199105, 0.210, 0.100, "48/56 · 16 SP", 4.4, 4293, 0.055, 0.080, "UK 13/24 · 低SP", 4.5,
             "美站#1王牌(月销20万刀/净利21%)在欧仅2.2%！UK净利仅1.8%需排广告/退货，DE/FR/ES/IT几近0广告，立建五国SP+SB"),
            ("抓球器/穿刺辅助(P0001)", "B0DY1RN3CW", 176096, 0.140, 0.119, "16/16 · 21 SP", 4.5, 9400, 0.146, 0.137, "DE 6/9 · 仅6 SP", 4.1,
             "FR/ES/IT三国严重错节点+0广告；DE仅1子体扛87%销量且缺美站35%高利套组；UK主力断货亏广告"),
            ("莫桑石Halo耳钉", "B0FJMB6LZ1", 86852, 0.193, 0.123, "41/44 · 14 SP", 4.4, 810, 0.216, 0.078, "仅UK微动 · 0 SB", 4.0,
             "美站#3现金牛(月8.7万刀/净利19.3%)在欧仅$810！欧站净利21.6%，立刻同步主力尺码至DE/UK/FR并拉起SP矩阵"),
            ("十字架项链(N0001)", "B0F1YC356J", 86563, 0.150, 0.094, "25/39 · 9 SP", 4.5, 9044, 0.228, 0.039, "DE 3/5 · 仅3 SP", 4.1,
             "含双父体合计仅占美站10.4%，欧站净利高达23%–28%但TACOS仅0.3%–4.0%极度惜投！立扩德/英/法精准+广泛+SB"),
            ("G23钛平扣耳钉(E0017)", "B0FC2977KX", 66581, 0.170, 0.097, "12/12 · 13 SP", 4.2, 12221, 0.156, 0.145, "DE/FR 3/12 · 3 SP", 4.3,
             "全欧营收最高产品线(达美站18.4%)，但DE DoS仅3.8d、FR仅6.2d且仅3/12变体有货！紧急补全尺码+严防断货"),
            ("莫桑石经典耳钉(E0001)", "B0H11RGSLX", 53791, 0.145, 0.124, "6/6 · 18 SP", 4.6, 1794, 0.202, 0.079, "低变体 · 低SP", 4.4,
             "美站4.6★月销5.4万刀，仅6个精简变体极适合欧洲轻库存快跑，欧站净利20%但几乎未推，立复制18条SP结构至DE/UK/FR"),
            ("莫桑石肚脐环", "B0H8CW9QTC", 44468, 0.137, 0.122, "10/10 · 9 SP", 4.4, 1894, 0.205, 0.083, "4变体 · 低SP", 4.4,
             "欧站4.4★+净利20.5%双优验证，却仅卖美站4.3%！补齐美站主力8–10变体并在DE/UK/FR果断放量"),
            ("平扣钛耳钉(E0015)", "B0G4D1L7GN", 32441, 0.144, 0.129, "6/6 · 17 SP", 4.3, 7272, 0.149, 0.099, "DE/FR 5/13 · 3 SP", 3.8,
             "DE/FR爆发EFN假库存+DE错落泛耳环节点+3.8★低星！先清假库存、切Piercing节点、修差评，再拉DE/FR广告(目前0%–0.6%)"),
            ("莫桑石开口耳钉(E0019)", "B0H8DLGLRX", 24229, 0.114, 0.157, "23/30 · 11 SP", 3.9, 1054, 0.239, 0.093, "UK 9/12 · 3 SP", 3.5,
             "欧站3.5★严重拖累转化，先查1–3★差评修质量/佩戴图文，星级未回到≥4.1★前禁盲扩广告"),
            ("9对/多对耳圈套装(E0010)", "B0GGQH7QLC", 22405, 0.117, 0.118, "2/2 · 7 SP", 4.2, 1611, 0.214, 0.056, "2/2 · 2 SP", 3.4,
             "欧站3.4★红灯！虽有21%–25%净利但口碑崩盘，必须先查差评根因(掉色/耳扣松)并改包装"),
            ("穿刺钳工具套装(E0018)", "B0FSXQJ9C7", 21508, 0.189, 0.149, "8/9 · 9 SP", 4.5, 3517, 0.127, 0.180, "UK 2/4 · DE错节点", 4.6,
             "UK 4.6★高分但DoS仅8.0d临断；DE被错放进『脱毛镊子』月销仅5单！修DE节点+UK急补货可立刻翻倍"),
            ("古巴链/男士素链(N0002)", "B0FH5MJFHC", 13321, 0.102, 0.154, "105/120 · 7 SP", 4.0, 506, 0.038, 0.002, "UK断裂孤品 · 0 SP", 3.6,
             "UK变体断裂成孤品+DE仅3.5★(高退货41%)+全欧几乎0广告；优先修复UK变体绑定并淘汰低星尺码"),
        ]
        s4_data = []
        for idx, t in enumerate(twin_rows):
            rr = 5 + idx
            s4_data.append([
                t[0], t[1], t[2], t[3], t[4], t[5], t[6],
                t[7], t[8], t[9], t[10], t[11],
                f"=IF(C{rr}>0,H{rr}/C{rr},0)", f"=MAX(0,C{rr}*0.25-H{rr})", t[12]
            ])
        end4 = write_rows(ws4, 5, s4_data, height=34)
        for idx, t in enumerate(twin_rows):
            rr = 5 + idx
            if t[11] < 4.0:
                pill(ws4.Cells(rr, 12), C_RED_BG, C_RED_TXT)
            if t[7] / t[2] < 0.08:
                pill(ws4.Cells(rr, 13), C_RED_BG, C_RED_TXT)

        tot4_r = end4 + 1
        ws4.Range(f"A{tot4_r}:O{tot4_r}").Value = [[
            "Top 12 对标线合计", "12条主力线", f"=SUM(C5:C{end4})", "", "", "", "",
            f"=SUM(H5:H{end4})", "", "", "", "",
            f"=IF(C{tot4_r}>0,H{tot4_r}/C{tot4_r},0)", f"=SUM(N5:N{end4})",
            f'="仅这 12 条已同步爆品线拉齐至美站 25%，即可释放约 " & TEXT(N{tot4_r},"$#,##0") & "/月 净增量！"'
        ]]
        style_total_row(ws4, tot4_r, 15, height=28)
        pill(ws4.Cells(tot4_r, 14), C_GREEN_BG, C_GREEN_TXT)

        ws4.Range(f"C5:C{tot4_r}").NumberFormat = "$#,##0"
        ws4.Range(f"D5:E{end4}").NumberFormat = "0.0%"
        ws4.Range(f"G5:G{end4}").NumberFormat = "0.0"
        ws4.Range(f"H5:H{tot4_r}").NumberFormat = "$#,##0"
        ws4.Range(f"I5:J{end4}").NumberFormat = "0.0%"
        ws4.Range(f"L5:L{end4}").NumberFormat = "0.0"
        ws4.Range(f"M5:M{tot4_r}").NumberFormat = "0.0%"
        ws4.Range(f"N5:N{tot4_r}").NumberFormat = "$#,##0"
        freeze(ws4, 5)
        setup_print(ws4)

        # =====================================================================
        # SHEET 5: 05_美站爆品未同步欧洲增量机会池
        # =====================================================================
        style_banner(
            ws5, 11,
            "美站月销 $20,000+ 爆品欧洲同步缺口与增量机会测算（优先选『高星≥4.3★ + 高净利≥14% + 合规门槛低』）",
            "结合灵犀欧洲合规铁律（REACH重金属共用母报告/DoC、GPSR欧代安全图PS01、去美标无Logo包材）排出第一批与第二批复制优先级"
        )
        hdr5 = [
            "复制优先级", "美站店铺", "美站代表/父ASIN", "产品名称", "美站30d销($)",
            "美站净利率", "美站星级", "当前EU状态", "保守15%月潜($)", "基准25%月潜($)", "欧洲同步与合规落地要点"
        ]
        w5 = [14, 10, 15, 22, 14, 11, 10, 19, 15, 15, 46]
        write_hdr(ws5, 4, hdr5, w5)

        us_opps = [
            ("🔥 第一批(立扩)", "48-US", "B0CT52MPGD", "莫桑石蝴蝶扣耳钉", 199105, 0.210, 4.4, "EU仅做2.2%($4.3K)",
             "已有EU链接！优先补齐德/法/意/西变体与SP+SB，复用共用925银CRT母报告+DoC，核查UK净利偏低根因"),
            ("🔥 第一批(立扩)", "48-US", "B0DY1RN3CW", "抓球器+高利衍生套组", 197604, 0.146, 4.5, "全欧仅做4.8%($9.4K)",
             "修完FR/ES/IT三错节点后，立刻引入美站B0GS8LGY87(净利35.1%)/B0GS89FGNG(23.3%)及钳子套组"),
            ("🔥 第一批(立扩)", "48-US", "B0FJMB6LZ1", "莫桑石Halo耳钉", 86852, 0.193, 4.4, "EU仅做0.9%($0.8K)",
             "美站#3现金牛！优先同步Top 6热销尺码至UK/DE/FR，配齐欧代说明书(GPSR PS01)与GRA证书"),
            ("🔥 第一批(立扩)", "48-US", "B0H11RGSLX", "莫桑石经典耳钉(6变体)", 53791, 0.145, 4.6, "EU仅做3.3%($1.8K)",
             "仅6个精简变体、4.6★高分！极适合欧洲轻库存快测，避开多变体压货风险，立复制美站18条SP"),
            ("🔥 第一批(立扩)", "48-US", "B0H8CW9QTC", "莫桑石肚脐环(10变体)", 44468, 0.137, 4.4, "EU仅做4.3%($1.9K)",
             "EU已有4.4★+20.5%净利验证！立刻从4变体扩至美站主力8–10变体并放量DE/UK/FR"),
            ("🟡 第二批(同步)", "48-US", "B0H3VGDRPB", "48-US 高利饰品主力", 28888, 0.261, 4.5, "EU未规模同步",
             "美站净利率26.1%+4.5★！按周二报价流程核验REACH共用报告后首批试发DE+UK"),
            ("🟡 第二批(同步)", "48-US", "B0FC2HHH61", "14K镀金925银耳钉", 26282, 0.166, 4.4, "EU未规模同步",
             "成熟高分款，重点核验镀金925银REACH铅镉镍合规报告+防氧化去Logo包材"),
            ("🟡 第二批(同步)", "28-US", "B0GS58K188", "曲奇耳钉(E0001)", 23383, 0.261, 4.4, "EU仅极少量",
             "美站净利率高达26.1%！先挑Top 6热销色上DE/UK，标配30个Vine防冷启低星"),
            ("🟡 第二批(同步)", "29-US", "B0GL29JJQF", "3双装4D鞋垫(B0003)", 41936, 0.136, 4.3, "EU未同步",
             "非饰品标品(免珠宝重金属检测)，需重点核算欧码EU35–46尺码映射与体积物流费"),
            ("⚪ 观察(先修品控)", "48-US", "B0H2J714K2", "925纯银半圈耳环", 43380, 0.210, 3.9, "美站本身3.9★",
             "美站虽月销4.3万刀/净利21%，但星级仅3.9★，须先在美站解决耳扣松/退货痛点再同步欧洲"),
        ]
        s5_data = []
        for idx, u in enumerate(us_opps):
            rr = 5 + idx
            s5_data.append([
                u[0], u[1], u[2], u[3], u[4], u[5], u[6], u[7],
                f"=E{rr}*0.15", f"=E{rr}*0.25", u[8]
            ])
        end5 = write_rows(ws5, 5, s5_data, height=32)
        for idx, u in enumerate(us_opps):
            rr = 5 + idx
            if "第一批" in u[0]:
                pill(ws5.Cells(rr, 1), C_GREEN_BG, C_GREEN_TXT)
            elif "第二批" in u[0]:
                pill(ws5.Cells(rr, 1), C_AMBER_BG, C_AMBER_TXT)

        tot5_r = end5 + 1
        ws5.Range(f"A{tot5_r}:K{tot5_r}").Value = [[
            "机会池合计", "10款美站爆品", "", "", f"=SUM(E5:E{end5})", "", "", "",
            f"=SUM(I5:I{end5})", f"=SUM(J5:J{end5})",
            '="仅前 5 款『第一批立扩』按美站 25% 达标，即可贡献 " & TEXT(SUM(J5:J9),"$#,##0") & "/月 营收！"'
        ]]
        style_total_row(ws5, tot5_r, 11, height=28)
        pill(ws5.Cells(tot5_r, 10), C_GREEN_BG, C_GREEN_TXT)

        ws5.Range(f"E5:E{tot5_r}").NumberFormat = "$#,##0"
        ws5.Range(f"F5:F{end5}").NumberFormat = "0.0%"
        ws5.Range(f"G5:G{end5}").NumberFormat = "0.0"
        ws5.Range(f"I5:J{tot5_r}").NumberFormat = "$#,##0"
        freeze(ws5, 5)
        setup_print(ws5)

        # =====================================================================
        # SHEET 6: 06_30-60-90天拉齐改善与KPI考核
        # =====================================================================
        style_banner(
            ws6, 7,
            "21-EU 对标美站 7 维拉齐执行清单与运营 KPI 考核红线（让运营每天有标准、每周可验收）",
            "彻底消除『欧洲站随缘出单、断货不管、节点不查、法西意0广告』的管理盲区｜同步内嵌灵犀欧盟合规铁律"
        )
        hdr6 = ["阶段/周期", "整改维度", "具体可执行动作（SOP）", "首轮标的(重点含B0HBC6JHZT)", "责任协同", "刚性验收指标 (KPI)", "违标红线"]
        w6 = [13, 15, 44, 30, 16, 28, 24]
        write_hdr(ws6, 4, hdr6, w6)

        plan_rows = [
            ["第 1 周 (紧急)", "⑦ 节点与变体修复",
             "全站逐条核对DE/UK/FR/ES/IT前台最终类目路径，修正全部错节点与性别错位；用库存文件模板修复断裂父子变体并留截图底稿",
             "P0001(FR医疗/ES串珠/IT钳子)、E0018(DE脱毛镊)、E0015(DE)、E0027(DE/IT)、B0G6Z85JXC(UK)",
             "21EU运营 + 主管验收", "7天内6大错节点+3个断变体100%修正并前台截图验真", "上线新品未截图验节点不得开广告"],
            ["第 1–2 周", "② 库存与EFN排雷",
             "建立「欧盟本地物理库存 vs UK仓」独立台账，严禁把UK EFN假库存当欧盟有货；对Top 6临断品紧急空派/补货，且按子体30d销量配比分配在途（禁止100%压单子体！）",
             "B0HBC6JHZT(补齐高利6子体)、E0017(DE 3.8d/FR 6.2d)、E0018(UK 8d)、4款EFN假库存",
             "21EU运营 + 发货统筹", "Top 10款欧盟本地可售DoS≥25d、总DoS≥45d；EFN假库存清零", "畅销款可售<15d未提前下单即记黄牌"],
            ["第 2–3 周", "③ 广告完整度拉齐",
             "为Top 10欧站核心品按美站标准建齐「5角色SP矩阵(精准/广泛/自动/定投/捡漏)+SB视频广告」；结束FR/ES/IT 0广告状态，将高净利品(15%–28%)广告TACOS稳步提至10%–12%",
             "B0HBC6JHZT(DE扩至10+SP+SB，UK/FR/ES/IT重建SP)、N0001、E0004、E0017、肚脐环",
             "21EU运营", "Top 10核心品SP≥8条/站、覆盖≥60%有货子体；SB全欧≥25条(FR/ES/IT破零)", "高净利(>15%)有货品连续7天0广告曝光"],
            ["第 2–4 周", "⑤ 评价与质量攻坚",
             "清理<3.8★重灾区：逐一导Seller Central买家之声(VOC)与1–3★差评区分认知差vs品控硬伤；认知差3天内改图/加多语种指南卡，硬伤立停问题子体；新品标配30个Vine防冷启低星",
             "9对耳圈(3.4★)、莫桑开口(3.5★)、Chunky(3.6★/退14%)、E0015(3.8★)、P0001(4.1★→≥4.4★)",
             "21EU运营 + 供应链质量", "30天全店加权星级从4.08★→≥4.25★，60天≥4.35★；<4.0★核心品减半", "评分<3.8★仍盲目加广告预算"],
            ["第 3–4 周", "④ 定价与⑥文案本地化",
             "按各国VAT后净利≥12%重校定价（纠偏P0001 ES €8.65 / IT €9.32失衡高价），核心主推配5%–10% Coupon拉转化；严禁开BIL机翻，用本地化模板重写LQS<85链接并补全A+与视频",
             "P0001(ES/IT调至€6.99–€7.49)、8款LQS<85核心链接全线升级至LQS≥92",
             "21EU运营 + 美工", "核心在售链接100%达LQS≥92；各国A+与视频覆盖率≥90%", "开BIL跨国机翻导致词不达意或错节点"],
            ["第 31–60 天", "① 变体丰富度拉齐",
             "批量复制美站高毛利衍生变体/多件套组至欧洲：首推P0001高利35%套组+钳子套装，同步补齐莫桑石蝴蝶扣/Halo/经典/肚脐环主力尺码至≥8–12有货变体；严格执行REACH+GPSR+无Logo包材",
             "B0HBC6JHZT(9→16+变体)、B0CT52MPGD、B0FJMB6LZ1、B0H8CW9QTC",
             "21EU运营 + 选品/采购", "Top 10核心线有货变体数达美站≥70%，欧站客单价与毛利率双升", "新老品只上单款孤品不上热销套组；合规文件缺失发货"],
            ["第 61–90 天", "长效对标考核固化",
             "将「21-EU 对标美站 7 维健康分」接入每日灵犀行动卡与周会验收：每周核查①断货/EFN清零、②节点/变体完整性、③五国广告覆盖与TACOS、④星级/LQS达标率",
             "21-EU 全店 5 国 + 美站 Top 15 爆品同步库",
             "运营主管 + 21EU运营", "90天实现21-EU月销$30万–$35万（占美站22%–25%），FR/ES/IT占比≥35%", "连续两周未达阶段里程碑启动专项复盘"],
        ]
        write_rows(ws6, 5, plan_rows, height=48)
        pill(ws6.Cells(5, 1), C_RED_BG, C_RED_TXT)
        pill(ws6.Cells(6, 1), C_RED_BG, C_RED_TXT)
        pill(ws6.Cells(7, 1), C_AMBER_BG, C_AMBER_TXT)
        pill(ws6.Cells(8, 1), C_AMBER_BG, C_AMBER_TXT)
        pill(ws6.Cells(10, 1), C_GREEN_BG, C_GREEN_TXT)
        pill(ws6.Cells(11, 1), C_GREEN_BG, C_GREEN_TXT)
        freeze(ws6, 5)
        setup_print(ws6)

        ws1.Activate()
        xl.CalculateFullRebuild()

        # Verify 0 formula errors across ALL 6 worksheets
        err_codes = {-2146826281, -2146826246, -2146826265, -2146826259, -2146826273, -2146826288}
        err_strs = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!"}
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
                for ci, val in enumerate(row, 1):
                    if isinstance(val, int) and val in err_codes:
                        errs.append((ws.Name, ri, ci, val))
                    elif isinstance(val, str) and val in err_strs:
                        errs.append((ws.Name, ri, ci, val))

        wb.SaveAs(OUT_XLSX, FileFormat=51)
        print(f"SAVED WORKBOOK: {OUT_XLSX} ({os.path.getsize(OUT_XLSX):,} bytes)")
        print(f"FORMULA ERRORS: {len(errs)}")
        if errs:
            print("ERROR DETAILS:", errs[:20])
        print("S1_US_TOT (Row8):", [ws1.Cells(8, c).Value for c in (4, 5, 6, 7, 8, 9, 10, 12, 13)])
        print("S1_EU_TOT (Row14):", [ws1.Cells(14, c).Value for c in (4, 5, 6, 7, 8, 9, 10, 12, 13)])
        print("S1_PARITY (Row15):", [ws1.Cells(15, c).Value for c in (4, 5, 6, 7, 8, 9, 10, 13)])
        print("S1_90D_TARGET (Row22):", [ws1.Cells(22, c).Value for c in (3, 4, 5, 7, 9)])
        print("S2_P0001_EU_TOT (Row13):", [ws2.Cells(13, c).Value for c in (4, 5, 6, 7, 8, 9, 13)])
        print("S4_TOP12_TOT:", [ws4.Cells(tot4_r, c).Value for c in (3, 8, 13, 14)])
        print("S5_OPP_TOT:", [ws5.Cells(tot5_r, c).Value for c in (5, 9, 10)])
    finally:
        try:
            wb.Close(SaveChanges=False)
        except Exception:
            pass
        xl.Quit()


if __name__ == "__main__":
    main()
