# -*- coding: utf-8 -*-
"""
Build Lingxi 4-Store 56-ASIN v3.1 Live Validation Control Tower Workbook (.xlsx)
Uses native Microsoft Excel COM (win32com.client), recalculates all formulas, and verifies 0 formula errors.
Strict 3-currency separation: USD (48/28/29-US) | EUR (21-EU DE/FR/ES) | GBP (21-EU-UK).
"""

import json
import os
import win32com.client as win32

AUDIT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_v31_audit_20261206_1212.json"
OUT_XLSX = r"G:\dingfeng-ai-zhongtai\output\灵犀_全四店56款_v3.1实盘检验控制塔_20261206-1212.xlsx"


def rgb(r, g, b):
    return r + (g << 8) + (b << 16)


# Color palette (Excel BGR)
C_NAVY = rgb(31, 78, 120)
C_DARK_SLATE = rgb(47, 85, 151)
C_SUB_HDR = rgb(217, 225, 242)
C_KPI_BG = rgb(242, 246, 252)
C_WHITE = rgb(255, 255, 255)
C_ZEBRA = rgb(249, 250, 252)
C_RED_BG = rgb(252, 228, 214)
C_RED_DARK = rgb(248, 203, 173)
C_RED_TXT = rgb(156, 0, 6)
C_AMBER_BG = rgb(255, 242, 204)
C_AMBER_TXT = rgb(156, 101, 0)
C_GREEN_BG = rgb(226, 239, 218)
C_GREEN_TXT = rgb(0, 97, 0)
C_GRAY_BG = rgb(237, 237, 237)
C_GRAY_TXT = rgb(89, 89, 89)
C_BORDER = rgb(208, 215, 222)


def style_title_banner(ws, max_col, title, subtitle):
    ws.Range(ws.Cells(1, 1), ws.Cells(1, max_col)).Merge()
    ws.Cells(1, 1).Value = title
    ws.Cells(1, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(1, 1).Font.Size = 14
    ws.Cells(1, 1).Font.Bold = True
    ws.Cells(1, 1).Font.Color = C_WHITE
    ws.Range(ws.Cells(1, 1), ws.Cells(1, max_col)).Interior.Color = C_NAVY
    ws.Rows(1).RowHeight = 30
    ws.Cells(1, 1).VerticalAlignment = -4108

    ws.Range(ws.Cells(2, 1), ws.Cells(2, max_col)).Merge()
    ws.Cells(2, 1).Value = subtitle
    ws.Cells(2, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(2, 1).Font.Size = 9.5
    ws.Cells(2, 1).Font.Color = rgb(60, 60, 60)
    ws.Range(ws.Cells(2, 1), ws.Cells(2, max_col)).Interior.Color = C_SUB_HDR
    ws.Rows(2).RowHeight = 22
    ws.Cells(2, 1).VerticalAlignment = -4108


def style_section_header(ws, row_idx, max_col, text):
    ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, max_col)).Merge()
    ws.Cells(row_idx, 1).Value = text
    ws.Cells(row_idx, 1).Font.Name = "Microsoft YaHei"
    ws.Cells(row_idx, 1).Font.Size = 11
    ws.Cells(row_idx, 1).Font.Bold = True
    ws.Cells(row_idx, 1).Font.Color = C_WHITE
    ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, max_col)).Interior.Color = C_DARK_SLATE
    ws.Rows(row_idx).RowHeight = 24
    ws.Cells(row_idx, 1).VerticalAlignment = -4108


def style_table_header(ws, row_idx, headers):
    n = len(headers)
    ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, n)).Value = [headers]
    rng = ws.Range(ws.Cells(row_idx, 1), ws.Cells(row_idx, n))
    rng.Font.Name = "Microsoft YaHei"
    rng.Font.Size = 9.5
    rng.Font.Bold = True
    rng.Font.Color = C_WHITE
    rng.Interior.Color = C_NAVY
    rng.HorizontalAlignment = -4108
    rng.VerticalAlignment = -4108
    rng.WrapText = True
    ws.Rows(row_idx).RowHeight = 30


def apply_borders(rng):
    for edge in (7, 8, 9, 10, 11, 12):
        try:
            b = rng.Borders(edge)
            b.LineStyle = 1
            b.Color = C_BORDER
            b.Weight = 2
        except Exception:
            pass


def bulk_write_rows(ws, start_row, rows_2d):
    if not rows_2d:
        return
    nrows = len(rows_2d)
    ncols = len(rows_2d[0])
    rng = ws.Range(ws.Cells(start_row, 1), ws.Cells(start_row + nrows - 1, ncols))
    rng.Value = rows_2d
    rng.Font.Name = "Microsoft YaHei"
    rng.Font.Size = 9
    rng.VerticalAlignment = -4108
    apply_borders(rng)
    for i in range(nrows):
        if i % 2 == 1:
            ws.Range(ws.Cells(start_row + i, 1), ws.Cells(start_row + i, ncols)).Interior.Color = C_ZEBRA


def color_badge(cell, text):
    s = str(text or "")
    if "红" in s or "P0-" in s or "整体亏损" in s or "站外失血" in s:
        cell.Interior.Color = C_RED_DARK
        cell.Font.Color = C_RED_TXT
        cell.Font.Bold = True
    elif "橙" in s or "黄" in s or "P1-" in s or "防误杀" in s:
        cell.Interior.Color = C_AMBER_BG
        cell.Font.Color = C_AMBER_TXT
        cell.Font.Bold = True
    elif "绿" in s or "P2-" in s:
        cell.Interior.Color = C_GREEN_BG
        cell.Font.Color = C_GREEN_TXT
        cell.Font.Bold = True
    elif "灰" in s or "清库存" in s or "停投" in s:
        cell.Interior.Color = C_GRAY_BG
        cell.Font.Color = C_GRAY_TXT


def freeze_below(ws, row_idx):
    ws.Activate()
    ws.Application.ActiveWindow.SplitRow = row_idx
    ws.Application.ActiveWindow.FreezePanes = True


def build_workbook():
    with open(AUDIT_JSON, encoding="utf-8") as f:
        data = json.load(f)

    asins = data["asins"]
    radar = data["promoted_oos_radar"]
    camps = data["campaign_diagnostics"]
    sb_camps = data["sb_diagnostics"]
    rev_q = data["review_backfill_queue"]
    sc = data["scorecard"]

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    if os.path.exists(OUT_XLSX):
        os.remove(OUT_XLSX)

    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.ScreenUpdating = False

    try:
        wb = xl.Workbooks.Add()
        # Ensure 5 sheets
        while wb.Worksheets.Count < 5:
            wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        while wb.Worksheets.Count > 5:
            wb.Worksheets(wb.Worksheets.Count).Delete()

        s1 = wb.Worksheets(1)
        s2 = wb.Worksheets(2)
        s3 = wb.Worksheets(3)
        s4 = wb.Worksheets(4)
        s5 = wb.Worksheets(5)

        s1.Name = "四店56款v3.1总览与双轨闸门"
        s2.Name = "主推纠偏与在投断货变体雷达"
        s3.Name = "活动级4版位(含站外)与SB诊断"
        s4.Name = "整体亏损与退货陡升改善清单"
        s5.Name = "v2.0与v3.1实盘纠偏对照"

        # ==============================================================
        # SHEET 1: 四店56款v3.1总览与双轨闸门
        # ==============================================================
        s1_headers = [
            "序号", "店铺/站点", "币种", "责任运营", "父ASIN", "产品简称",
            "Rule0使命阶段", "旧表主子ASIN", "v3.1动态主推#1", "主推纠偏",
            "7日销量", "7日净销售额", "7日广告花费", "SP花费", "SB/SBV花费",
            "TACOS", "7日ACOS", "7日CPA", "广告前毛利", "单单广告盈亏",
            "直接归因纯度", "7日整体净利", "7日净利率", "自然单占比",
            "自然CVR", "广告CVR", "父体可售", "父体在途", "加权DoS(天)",
            "30日退货率", "7日退货率", "类目P80红线", "星级",
            "闸门1:双轨利润", "闸门2:断货雷达", "闸门3:动态退货",
            "v2.0优先级", "v3.1优先级", "v3.1单变量执行指令"
        ]
        n1 = len(s1_headers)
        style_title_banner(
            s1, n1,
            "灵犀科技（48US / 28US / 29US / 21EU）全四店 56 款 v3.1 实盘检验控制塔（只读验证·未推飞书）",
            "数据锚点：2026-12-14（剔除T-0/T-1未成熟窗）| 成熟7日: 2026-12-06~12-12 | 14日: 11-29~12-12 | 30日: 11-13~12-12 | 严格隔离灵犀8店(非灵犀店铺=0) | 严格分币种(USD/EUR/GBP)"
        )

        # Currency-separated KPI summary block (Rows 3-7) driven by SUMIFS/COUNTIF formulas over Rows 10..65
        r_start = 10
        r_end = r_start + len(asins) - 1

        kpi_hdr = ["币种分盘口径（严禁跨币种混加）", "链接数", "7日总销量(件)", "7日净销售额", "7日总广告花费", "SP花费", "SB/SBV花费", "整体TACOS", "7日整体净利", "整体净利率", "整体亏损款数", "P0紧急止血款数", "主推纠偏款数", "清仓/停投隔离款数"]
        ws_kpi_r = 4
        s1.Range(s1.Cells(3, 1), s1.Cells(3, 14)).Merge()
        s1.Cells(3, 1).Value = "一、严格分币种大盘汇总（已修复 v2.0 将 21-EU-UK 错标 EUR 的口径误差；全部由下方 56 款明细公式实时汇总）"
        s1.Cells(3, 1).Font.Name = "Microsoft YaHei"
        s1.Cells(3, 1).Font.Size = 10
        s1.Cells(3, 1).Font.Bold = True
        s1.Cells(3, 1).Interior.Color = C_KPI_BG

        style_table_header(s1, ws_kpi_r, kpi_hdr)
        kpi_rows = [
            [
                "USD 美国三店 (48-US/28-US/29-US)",
                f'=COUNTIF($C${r_start}:$C${r_end},"USD")',
                f'=SUMIFS($K${r_start}:$K${r_end},$C${r_start}:$C${r_end},"USD")',
                f'=SUMIFS($L${r_start}:$L${r_end},$C${r_start}:$C${r_end},"USD")',
                f'=SUMIFS($M${r_start}:$M${r_end},$C${r_start}:$C${r_end},"USD")',
                f'=SUMIFS($N${r_start}:$N${r_end},$C${r_start}:$C${r_end},"USD")',
                f'=SUMIFS($O${r_start}:$O${r_end},$C${r_start}:$C${r_end},"USD")',
                '=IFERROR(E5/D5,0)',
                f'=SUMIFS($V${r_start}:$V${r_end},$C${r_start}:$C${r_end},"USD")',
                '=IFERROR(I5/D5,0)',
                f'=COUNTIFS($C${r_start}:$C${r_end},"USD",$V${r_start}:$V${r_end},"<0")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"USD",$AL${r_start}:$AL${r_end},"P0*")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"USD",$J${r_start}:$J${r_end},"已纠偏")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"USD",$AL${r_start}:$AL${r_end},"清库存*")',
            ],
            [
                "EUR 欧洲欧元区 (21-EU DE/FR/ES)",
                f'=COUNTIF($C${r_start}:$C${r_end},"EUR")',
                f'=SUMIFS($K${r_start}:$K${r_end},$C${r_start}:$C${r_end},"EUR")',
                f'=SUMIFS($L${r_start}:$L${r_end},$C${r_start}:$C${r_end},"EUR")',
                f'=SUMIFS($M${r_start}:$M${r_end},$C${r_start}:$C${r_end},"EUR")',
                f'=SUMIFS($N${r_start}:$N${r_end},$C${r_start}:$C${r_end},"EUR")',
                f'=SUMIFS($O${r_start}:$O${r_end},$C${r_start}:$C${r_end},"EUR")',
                '=IFERROR(E6/D6,0)',
                f'=SUMIFS($V${r_start}:$V${r_end},$C${r_start}:$C${r_end},"EUR")',
                '=IFERROR(I6/D6,0)',
                f'=COUNTIFS($C${r_start}:$C${r_end},"EUR",$V${r_start}:$V${r_end},"<0")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"EUR",$AL${r_start}:$AL${r_end},"P0*")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"EUR",$J${r_start}:$J${r_end},"已纠偏")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"EUR",$AL${r_start}:$AL${r_end},"清库存*")',
            ],
            [
                "GBP 英国站 (21-EU-UK 独立英镑口径)",
                f'=COUNTIF($C${r_start}:$C${r_end},"GBP")',
                f'=SUMIFS($K${r_start}:$K${r_end},$C${r_start}:$C${r_end},"GBP")',
                f'=SUMIFS($L${r_start}:$L${r_end},$C${r_start}:$C${r_end},"GBP")',
                f'=SUMIFS($M${r_start}:$M${r_end},$C${r_start}:$C${r_end},"GBP")',
                f'=SUMIFS($N${r_start}:$N${r_end},$C${r_start}:$C${r_end},"GBP")',
                f'=SUMIFS($O${r_start}:$O${r_end},$C${r_start}:$C${r_end},"GBP")',
                '=IFERROR(E7/D7,0)',
                f'=SUMIFS($V${r_start}:$V${r_end},$C${r_start}:$C${r_end},"GBP")',
                '=IFERROR(I7/D7,0)',
                f'=COUNTIFS($C${r_start}:$C${r_end},"GBP",$V${r_start}:$V${r_end},"<0")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"GBP",$AL${r_start}:$AL${r_end},"P0*")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"GBP",$J${r_start}:$J${r_end},"已纠偏")',
                f'=COUNTIFS($C${r_start}:$C${r_end},"GBP",$AL${r_start}:$AL${r_end},"清库存*")',
            ],
        ]
        bulk_write_rows(s1, 5, kpi_rows)
        # Format KPI block numbers
        for r_k, sym in ((5, "$"), (6, "€"), (7, "£")):
            s1.Cells(r_k, 1).Font.Bold = True
            s1.Cells(r_k, 2).NumberFormat = "0"
            s1.Cells(r_k, 3).NumberFormat = "#,##0"
            for col_c in (4, 5, 6, 7, 9):
                s1.Cells(r_k, col_c).NumberFormat = f'"{sym}"#,##0.00'
            s1.Cells(r_k, 8).NumberFormat = "0.0%"
            s1.Cells(r_k, 10).NumberFormat = "0.0%"
            for col_i in (11, 12, 13, 14):
                s1.Cells(r_k, col_i).NumberFormat = "0"

        style_section_header(s1, 8, n1, "二、灵犀四店 56 款核心链接 v3.1 全维度实盘诊断明细（Rule 0–Rule 8）")
        style_table_header(s1, 9, s1_headers)

        s1_rows = []
        for idx, a in enumerate(asins):
            r = r_start + idx
            purity_val = a["direct_purity"] if a["direct_purity"] is not None else ""
            s1_rows.append([
                a["seq"],
                a["shop_label"],
                a["currency"],
                a["owner"],
                a["parent_asin"],
                a["legacy_title"],
                a["mission_stage"],
                a["legacy_hero_child"],
                a["dynamic_hero_1"],
                "已纠偏" if a["hero_deviated"] else "一致",
                a["units_7d"],
                a["sales_net_7d"],
                a["ad_cost_7d"],
                a["ad_cost_sp"],
                round(a["ad_cost_sb"] + a["ad_cost_sbv"], 2),
                f"=IFERROR(M{r}/L{r},0)",
                a["acos_7d"],
                a["cpa_7d"],
                a["pre_ad_gp"],
                f"=IF(R{r}>0,S{r}-R{r},0)",
                purity_val,
                a["profit_7d"],
                f"=IFERROR(V{r}/L{r},0)",
                a["nat_share_7d"],
                a["nat_cvr_7d"],
                a["ad_cvr_7d"],
                a["available"],
                a["in_transit"],
                a["dos"],
                a["ret_rate_30d"],
                a["ret_rate_7d"],
                a["ret_p80"],
                a["rating"],
                a["gate1"],
                a["gate2"],
                a["gate3"],
                a["v2_priority"],
                a["v31_priority"],
                a["v31_action"],
            ])
        bulk_write_rows(s1, r_start, s1_rows)

        # Format Sheet 1 columns & badges
        for idx, a in enumerate(asins):
            r = r_start + idx
            s1.Rows(r).RowHeight = 24
            s1.Cells(r, 11).NumberFormat = "#,##0"
            for col_m in (12, 13, 14, 15, 18, 19, 20, 22):
                s1.Cells(r, col_m).NumberFormat = "#,##0.00"
            for col_p in (16, 17, 21, 23, 24, 25, 26, 30, 31, 32):
                s1.Cells(r, col_p).NumberFormat = "0.0%"
            s1.Cells(r, 27).NumberFormat = "#,##0"
            s1.Cells(r, 28).NumberFormat = "#,##0"
            s1.Cells(r, 29).NumberFormat = "0.0"
            s1.Cells(r, 33).NumberFormat = "0.0"
            if a["hero_deviated"]:
                s1.Cells(r, 10).Interior.Color = C_AMBER_BG
                s1.Cells(r, 10).Font.Color = C_AMBER_TXT
                s1.Cells(r, 10).Font.Bold = True
            if a["profit_7d"] < 0:
                s1.Cells(r, 22).Interior.Color = C_RED_DARK
                s1.Cells(r, 22).Font.Color = C_RED_TXT
                s1.Cells(r, 22).Font.Bold = True
            for col_b in (34, 35, 36, 38):
                color_badge(s1.Cells(r, col_b), s1.Cells(r, col_b).Value)
            s1.Cells(r, 39).WrapText = True

        s1_widths = [5, 10, 6, 11, 13, 22, 11, 13, 13, 8, 8, 12, 11, 10, 10, 8, 8, 8, 9, 9, 9, 11, 8, 9, 8, 8, 9, 8, 9, 9, 9, 9, 6, 16, 18, 15, 13, 18, 52]
        for ci, w in enumerate(s1_widths, 1):
            s1.Columns(ci).ColumnWidth = w
        freeze_below(s1, 9)

        # ==============================================================
        # SHEET 2: 主推纠偏与在投断货变体雷达
        # ==============================================================
        s2_h1 = [
            "店铺/站点", "父ASIN", "在投断货子ASIN", "SKU", "严重级别",
            "FBA可售", "在途/接收", "回溯日均销", "DoS(天)", "近7日广告花费",
            "近7日销量", "近30日销量", "活跃SP活动数", "涉及活动示例",
            "同父有货尺码交接候选", "v3.1立即执行指令"
        ]
        n2 = len(s2_h1)
        style_title_banner(
            s2, n2,
            "Rule 1 动态主推纠偏 & Rule 2 在投断货子体雷达（全灵犀 8 店 2,428 个真实在投广告商品扫描）",
            "过滤 50,733 条僵尸/已停活动广告商品后，实盘锁定 82 个在投断货/7日内临断子体（其中 58 个已零库存）与 44 款主推子体偏移链接"
        )

        # KPI Strip (Row 4-5)
        r_rad_s = 8
        r_rad_e = r_rad_s + len(radar) - 1
        s2_kpi_h = ["在投断货/临断子体总数", "红-在投零库存子体数", "橙-在投7日内临断子体数", "可立即尺码交接子体数", "在投断货子体7日广告总耗费(原币种直加参考)", "Rule 1 动态主推纠偏父ASIN数"]
        style_table_header(s2, 4, s2_kpi_h)
        bulk_write_rows(s2, 5, [[
            f"=COUNTA(C{r_rad_s}:C{r_rad_e})",
            f'=COUNTIF(E{r_rad_s}:E{r_rad_e},"红-在投零库存")',
            f'=COUNTIF(E{r_rad_s}:E{r_rad_e},"橙-在投7日内断货")',
            f'=COUNTIF(O{r_rad_s}:O{r_rad_e},"<>无同父充裕尺码")',
            f"=SUM(J{r_rad_s}:J{r_rad_e})",
            sc["rule1_hero_deviations_caught"],
        ]])
        for ci in (1, 2, 3, 4, 6):
            s2.Cells(5, ci).NumberFormat = "#,##0"
            s2.Cells(5, ci).Font.Bold = True
        s2.Cells(5, 5).NumberFormat = "#,##0.00"
        s2.Cells(5, 5).Font.Bold = True

        style_section_header(s2, 6, n2, f"一、Rule 2 在投断货子体雷达（全灵犀 8 店共 {len(radar)} 个；按零库存与 7 日广告耗费降序）")
        style_table_header(s2, 7, s2_h1)
        rad_rows = []
        for x in radar:
            rad_rows.append([
                x["shop_label"], x["parent_asin"], x["child_asin"], x["sku"], x["severity"],
                x["available"], x["in_transit"], x["eff_daily"], x["dos"], x["ad_cost_7d"],
                x["units_7d"], x["units_30d"], x["active_campaign_count"],
                " | ".join(x["sample_campaigns"][:2]),
                " / ".join(x["sibling_handover"]) if x["sibling_handover"] else "无同父充裕尺码",
                x["action"],
            ])
        bulk_write_rows(s2, r_rad_s, rad_rows)
        for i, x in enumerate(radar):
            r = r_rad_s + i
            s2.Rows(r).RowHeight = 22
            s2.Cells(r, 6).NumberFormat = "#,##0"
            s2.Cells(r, 7).NumberFormat = "#,##0"
            s2.Cells(r, 8).NumberFormat = "0.00"
            s2.Cells(r, 9).NumberFormat = "0.0"
            s2.Cells(r, 10).NumberFormat = "#,##0.00"
            color_badge(s2.Cells(r, 5), x["severity"])
            s2.Cells(r, 14).WrapText = True
            s2.Cells(r, 15).WrapText = True
            s2.Cells(r, 16).WrapText = True

        # Section B: Rule 1 Hero Deviations
        devs = sorted([a for a in asins if a["hero_deviated"]], key=lambda x: -x["ad_cost_7d"])
        sec2_r = r_rad_e + 2
        style_section_header(s2, sec2_r, n2, f"二、Rule 1 动态主推纠偏清单（{len(devs)} 款真实主推子体已偏离旧表静态主子ASIN，按 0.6×广告占比 + 0.4×销量占比 重算）")
        s2_h2 = [
            "店铺/站点", "责任运营", "父ASIN", "产品简称", "旧表静态主子ASIN",
            "v3.1动态主推#1", "主推#1得分", "主推#1 7日广告费", "主推#1 7日销量",
            "主推#1可售库存", "主推#1 DoS(天)", "动态主推#2", "动态主推#3",
            "子体总数", "滞销冗余子体数", "纠偏说明"
        ]
        style_table_header(s2, sec2_r + 1, s2_h2)
        dev_rows = []
        for a in devs:
            t = a["top3_heroes"]
            t1 = t[0] if len(t) > 0 else {}
            t2 = t[1] if len(t) > 1 else {}
            t3 = t[2] if len(t) > 2 else {}
            dev_rows.append([
                a["shop_label"], a["owner"], a["parent_asin"], a["legacy_title"], a["legacy_hero_child"],
                a["dynamic_hero_1"], t1.get("hero_score", 0), t1.get("ad_cost_7d", 0), t1.get("units_7d", 0),
                t1.get("available", 0), t1.get("dos", 0),
                f"{t2.get('child_asin','')} ({t2.get('hero_score',0)*100:.0f}%)" if t2 else "-",
                f"{t3.get('child_asin','')} ({t3.get('hero_score',0)*100:.0f}%)" if t3 else "-",
                a["child_count"], a["redundant_children_count"],
                "主推已切至高花费/高销量主力子体，后续广告与断货监控必须锚定新主推#1"
                + ("（且新主推#1已断货/临断！）" if a["hero_oos_lock"] else ""),
            ])
        bulk_write_rows(s2, sec2_r + 2, dev_rows)
        for i, a in enumerate(devs):
            r = sec2_r + 2 + i
            s2.Rows(r).RowHeight = 22
            s2.Cells(r, 7).NumberFormat = "0.0%"
            s2.Cells(r, 8).NumberFormat = "#,##0.00"
            s2.Cells(r, 11).NumberFormat = "0.0"
            if a["hero_oos_lock"]:
                s2.Cells(r, 10).Interior.Color = C_RED_DARK
                s2.Cells(r, 10).Font.Color = C_RED_TXT
                s2.Cells(r, 10).Font.Bold = True

        s2_widths = [10, 13, 13, 16, 15, 11, 10, 10, 9, 12, 9, 9, 10, 26, 26, 42]
        for ci, w in enumerate(s2_widths, 1):
            s2.Columns(ci).ColumnWidth = w
        freeze_below(s2, 7)

        # ==============================================================
        # SHEET 3: 活动级4版位(含站外)与SB诊断
        # ==============================================================
        s3_h1 = [
            "店铺", "父ASIN", "责任运营", "活动ID", "活动名称", "Rule4角色",
            "日预算", "7日总花费", "日均花费", "预算利用率", "7日订单", "7日销售额",
            "活动ACOS", "活动CPA", "父体广告前毛利", "站外策略",
            "TOS(点/单/CPA)", "ROS(点/单/CPA)", "PP(点/单/CPA)",
            "Off-Amazon花费", "Off-Amazon单数", "站外花费占比",
            "量级防误杀锁", "站外失血预警", "v3.1活动级精准指令"
        ]
        n3 = len(s3_h1)
        style_title_banner(
            s3, n3,
            "Rule 3 全 4 版位（含 Off-Amazon 站外）+ 量级防误杀锁 + SB 独立诊断 & Rule 4 预算利用率门控",
            "覆盖灵犀全 8 店 559 个开启 SP 活动（其中 282 个开启 MAXIMIZE_REACH，占比 50.4%）+ Top 20 高耗费 SP 活动 14 日双窗实盘（12-06~12-12 vs 11-29~12-05）+ Top 5 SB 活动"
        )

        r_c_s = 8
        r_c_e = r_c_s + len(camps) - 1
        s3_kpi_h = ["全8店开启SP活动数", "开启MAXIMIZE_REACH数", "站外风险敞口占比", "深度审计SP活动数", "触发站外失血止损数", "触发量级防误杀锁数", "预算利用率<70%数", "预算利用率≥80%数", "SB/SBV独立预警款数"]
        style_table_header(s3, 4, s3_kpi_h)
        bulk_write_rows(s3, 5, [[
            sc["rule3_global_enabled_sp_campaigns"],
            sc["rule3_global_maximize_reach_campaigns"],
            "=IFERROR(B5/A5,0)",
            f"=COUNTA(D{r_c_s}:D{r_c_e})",
            f'=COUNTIF(X{r_c_s}:X{r_c_e},"红-站外失血")',
            f'=COUNTIF(W{r_c_s}:W{r_c_e},"已触发防误杀")',
            f'=COUNTIFS(J{r_c_s}:J{r_c_e},"<0.7",H{r_c_s}:H{r_c_e},">0")',
            f'=COUNTIF(J{r_c_s}:J{r_c_e},">=0.8")',
            sc["rule3_sb_alert_asins"],
        ]])
        for ci in (1, 2, 4, 5, 6, 7, 8, 9):
            s3.Cells(5, ci).NumberFormat = "#,##0"
            s3.Cells(5, ci).Font.Bold = True
        s3.Cells(5, 3).NumberFormat = "0.0%"
        s3.Cells(5, 3).Font.Bold = True

        style_section_header(s3, 6, n3, "一、Top 20 核心 SP 活动 14 日双窗 4 版位实盘审计（公式实时计算预算利用率、活动 ACOS、站外花费占比）")
        style_table_header(s3, 7, s3_h1)

        c_rows = []
        for idx, c in enumerate(camps):
            r = r_c_s + idx
            tot = c["curr_7d_total"]
            pl = c["placements_curr_7d"]
            fmt_p = lambda k: f"{pl[k]['clicks']}c / {pl[k]['orders']}o / ${pl[k]['cpa']:.2f}"
            c_rows.append([
                c["shop_label"], c["parent_asin"], c["owner"], "'" + str(c["campaign_id"]),
                c["name"], c["role"], c["budget"], tot["cost"],
                f"=H{r}/7", f"=IFERROR(I{r}/G{r},0)",
                tot["orders"], tot["sales"], f"=IFERROR(H{r}/L{r},0)",
                tot["cpa"], c["parent_pre_ad_gp"], c["off_amazon_strategy"],
                fmt_p("TOS"), fmt_p("ROS"), fmt_p("PP"),
                pl["Off-Amazon"]["cost"], pl["Off-Amazon"]["orders"],
                f"=IFERROR(T{r}/H{r},0)",
                "已触发防误杀" if c["volume_lock_triggered"] else "样本达标/无冲突",
                "红-站外失血" if c["off_bleed_flag"] else ("黄-开启MAX_REACH" if c["off_strategy_risk"] else "绿-正常"),
                "；".join(c["actions"]),
            ])
        bulk_write_rows(s3, r_c_s, c_rows)
        for idx, c in enumerate(camps):
            r = r_c_s + idx
            s3.Rows(r).RowHeight = 32
            for col_m in (7, 8, 9, 12, 14, 15, 20):
                s3.Cells(r, col_m).NumberFormat = "#,##0.00"
            for col_p in (10, 13, 22):
                s3.Cells(r, col_p).NumberFormat = "0.0%"
            if c["volume_lock_triggered"]:
                color_badge(s3.Cells(r, 23), "防误杀")
            color_badge(s3.Cells(r, 24), s3.Cells(r, 24).Value)
            s3.Cells(r, 5).WrapText = True
            s3.Cells(r, 25).WrapText = True

        # Section B: SB Independent Diagnostics
        sec_sb_r = r_c_e + 2
        style_section_header(s3, sec_sb_r, n3, "二、Rule 3 SB / SBV 品牌广告独立诊断（美区 SB/SBV 占总广告花费 18.0% / 英国站 21.9%，不可再归入盲区）")
        sb_h = ["类型", "店铺", "关联父ASIN/活动ID", "产品简称 / SB活动名称", "币种", "日预算(或总广告)", "SB花费(7日)", "SBV花费(7日)", "SB ACOS", "SBV ACOS", "7日订单", "预算利用率", "v3.1 SB/SBV 建议"]
        style_table_header(s3, sec_sb_r + 1, sb_h)
        sb_rows = []
        for a in [x for x in asins if x["sb_alert"]]:
            sb_rows.append([
                "父ASIN级SB预警", a["shop_label"], a["parent_asin"], a["legacy_title"], a["currency"],
                a["ad_cost_7d"], a["ad_cost_sb"], a["ad_cost_sbv"], a["acos_sb"], a["acos_sbv"],
                a["ad_orders_7d"], "",
                f"SBV/SB ACOS 偏高（SB {a['acos_sb']*100:.1f}% / SBV {a['acos_sbv']*100:.1f}%），拆出对应 SBV 视频活动单独降价或暂停低效词",
            ])
        for s in sb_camps:
            sb_rows.append([
                "Top SB活动实盘", s["shop_label"], "'" + str(s["campaign_id"]), s["name"], s["currency"],
                s["budget"], s["cost_7d"], 0.0, s["acos_7d"], 0.0, s["orders_7d"], s["budget_util"],
                "预算打满且ACOS可控可小幅放量" if (s["budget_util"] >= 0.8 and s["acos_7d"] < 0.35) else (
                    "ACOS偏高需降价或否词" if s["acos_7d"] >= 0.38 else "预算未打满，保持低CPC收割或小幅提核心词出价"
                ),
            ])
        bulk_write_rows(s3, sec_sb_r + 2, sb_rows)
        for i in range(len(sb_rows)):
            r = sec_sb_r + 2 + i
            s3.Rows(r).RowHeight = 24
            for col_m in (6, 7, 8):
                s3.Cells(r, col_m).NumberFormat = "#,##0.00"
            for col_p in (9, 10, 12):
                if s3.Cells(r, col_p).Value != "":
                    s3.Cells(r, col_p).NumberFormat = "0.0%"
            if sb_rows[i][0] == "父ASIN级SB预警":
                color_badge(s3.Cells(r, 1), "黄")

        s3_widths = [8, 13, 11, 18, 28, 13, 9, 10, 9, 9, 8, 11, 9, 9, 11, 16, 17, 17, 17, 11, 9, 9, 14, 15, 52]
        for ci, w in enumerate(s3_widths, 1):
            s3.Columns(ci).ColumnWidth = w
        freeze_below(s3, 7)

        # ==============================================================
        # SHEET 4: 整体亏损与退货陡升改善清单
        # ==============================================================
        s4_h1 = [
            "分类", "店铺/站点", "币种", "责任运营", "父ASIN", "产品简称",
            "Rule0使命阶段", "7日销量", "7日净销售额", "7日广告花费", "TACOS",
            "7日整体净利", "7日净利率", "30日退货率", "星级", "v2.0优先级", "v3.1优先级", "改善抓手与执行路径"
        ]
        n4 = len(s4_h1)
        style_title_banner(
            s4, n4,
            "Rule 6 整体亏损/低利改善清单 & Rule 5 退货陡升与 1–3★ 差评待补抓队列",
            "注：SellerSprite MCP TLS 证书于 2026-12-14 过期，严格遵循零绕过红线；以下退货率与星级均取自赛狐 MCP 实时数据，29 款高风险链接已列队待证书续签后补抓原声或后台 VOC 复核"
        )

        # Section A: Overall Loss (6) + Low Margin (8)
        loss_low = sorted(
            [a for a in asins if a["overall_loss_flag"] or a["low_margin_flag"]],
            key=lambda x: (0 if x["overall_loss_flag"] else 1, x["profit_7d"])
        )
        style_section_header(s4, 4, n4, f"一、Rule 6 整体亏损（6 款，美区合计亏 -$648.16）与低利改善（8 款，0%–8% 净利率）清单")
        style_table_header(s4, 5, s4_h1)
        ll_rows = []
        for idx, a in enumerate(loss_low):
            r = 6 + idx
            cat = "红-整体亏损(清仓隔离)" if (a["overall_loss_flag"] and a["is_clearance_or_paused"]) else (
                "红-整体亏损(P0止血)" if a["overall_loss_flag"] else "黄-低利改善(0-8%)"
            )
            ll_rows.append([
                cat, a["shop_label"], a["currency"], a["owner"], a["parent_asin"], a["legacy_title"],
                a["mission_stage"], a["units_7d"], a["sales_net_7d"], a["ad_cost_7d"],
                f"=IFERROR(J{r}/I{r},0)", a["profit_7d"], f"=IFERROR(L{r}/I{r},0)",
                a["ret_rate_30d"], a["rating"], a["v2_priority"], a["v31_priority"], a["v31_action"],
            ])
        bulk_write_rows(s4, 6, ll_rows)
        for idx, a in enumerate(loss_low):
            r = 6 + idx
            s4.Rows(r).RowHeight = 26
            for col_m in (9, 10, 12):
                s4.Cells(r, col_m).NumberFormat = "#,##0.00"
            for col_p in (11, 13, 14):
                s4.Cells(r, col_p).NumberFormat = "0.0%"
            s4.Cells(r, 15).NumberFormat = "0.0"
            color_badge(s4.Cells(r, 1), ll_rows[idx][0])
            color_badge(s4.Cells(r, 17), a["v31_priority"])
            s4.Cells(r, 18).WrapText = True

        # Section B: Rule 5 Review Backfill Queue (29 ASINs)
        sec_r5 = 6 + len(loss_low) + 2
        style_section_header(s4, sec_r5, n4, f"二、Rule 5 退货率陡升（9 款）/ 超类目 P80（11 款）/ 低星 <4.2★（19 款）-> 29 款 VOC 差评补抓队列")
        s4_h2 = [
            "店铺/站点", "责任运营", "父ASIN", "动态主推#1", "产品简称",
            "星级", "近期新增评分数", "7日退货率", "14日退货率", "30日退货率",
            "类目P80红线", "近7日较30日变化", "30日退货件数", "30日不可售件数",
            "不可售占比", "触发原因", "1-3★差评补抓状态", "建议复核动作"
        ]
        style_table_header(s4, sec_r5 + 1, s4_h2)
        rev_sorted = sorted(rev_q, key=lambda x: (0 if "陡升" in x["trigger_reason"] else 1, -x["ret_30d_cnt"], x["rating"]))
        r5_rows = []
        for idx, x in enumerate(rev_sorted):
            r = sec_r5 + 2 + idx
            r5_rows.append([
                x["shop_label"], x["owner"], x["parent_asin"], x["dynamic_hero_1"], x["product_short"],
                x["rating"], x["rating_count"], x["ret_rate_7d"], x["ret_rate_14d"], x["ret_rate_30d"],
                x["ret_p80"], f"=H{r}-J{r}", x["ret_30d_cnt"], x["unsellable_30d"],
                f"=IFERROR(N{r}/M{r},0)", x["trigger_reason"], x["backfill_status"],
                "立即在卖家后台 Voice of the Customer 导出近14日退货原因，定位尺码/掉钻/包装破损并决定是否先停投问题子体",
            ])
        bulk_write_rows(s4, sec_r5 + 2, r5_rows)
        for idx, x in enumerate(rev_sorted):
            r = sec_r5 + 2 + idx
            s4.Rows(r).RowHeight = 26
            s4.Cells(r, 6).NumberFormat = "0.0"
            for col_p in (8, 9, 10, 11, 12, 15):
                s4.Cells(r, col_p).NumberFormat = "0.0%"
            if "陡升" in x["trigger_reason"]:
                color_badge(s4.Cells(r, 16), "红")
            else:
                color_badge(s4.Cells(r, 16), "黄")
            s4.Cells(r, 17).WrapText = True
            s4.Cells(r, 18).WrapText = True

        s4_widths = [18, 10, 13, 13, 22, 10, 12, 9, 10, 10, 10, 11, 10, 10, 9, 24, 34, 42]
        for ci, w in enumerate(s4_widths, 1):
            s4.Columns(ci).ColumnWidth = w
        freeze_below(s4, 5)

        # ==============================================================
        # SHEET 5: v2.0与v3.1实盘纠偏对照
        # ==============================================================
        s5_h = ["规则模块", "v2.0 原有盲区 / 运营痛点", "v3.1 新增门控与逻辑", "本次灵犀 56 款实盘触发数量", "实盘典型纠偏案例（含真实数值）", "业务价值评估"]
        n5 = len(s5_h)
        style_title_banner(
            s5, n5,
            "v2.0 vs v3.1 实盘检验纠偏对照总表（2026-12-14 灵犀四店 56 款只读实测）",
            "隔离校验：非灵犀店铺数 = 0 | 飞书写入次数 = 0 | 赛狐广告写操作 = 0 | 赛狐只读调用 = 538 次"
        )
        style_table_header(s5, 4, s5_h)

        cmp_rows = [
            [
                "口径净化：三币种严格隔离",
                "v2.0 将 21-EU-UK 10 款链接误标为 EUR 并与 DE/FR/ES 混加汇总",
                "按赛狐实时 currency 字段强制拆分 USD(36款) / EUR(10款) / GBP(10款) 三盘独立汇总",
                "10 款 UK 链接口径纠偏",
                "21-EU-UK 实为 GBP：7日净销 £3,890.25、广告 £550.53(TACOS 14.2%)、净利 £545.60；EUR 区 10 款净利率高达 22.8%，彻底消除汇率混算误差",
                "高（财务口径100%对齐）",
            ],
            [
                "Rule 0：8类使命阶段分层",
                "新品/清仓/节日款与爆款共用同一套 P0/P1/P2 标尺，导致误杀或误扩",
                "先贴 8 类使命标签（爆款/增长/现金牛/长尾/新品/节日/衰退/清仓）再定阈值",
                "56 款全覆盖（爆款15 / 长尾12 / 现金牛10 / 清仓7 / 增长7 / 新品2 / 衰退2 / 节日1）",
                "28-US B0FR27RQHQ 识别为节日脉冲款；28-US B0HP8ZDZPC 识别为新品冷启动（不与成熟爆款同标尺）",
                "高（消除一刀切误判）",
            ],
            [
                "Rule 1：动态 Top 1–3 主推子体锁定",
                "运营反馈#1：旧表静态主子ASIN已过时，不是当前真实主推",
                "每期按 0.6×子体广告占比 + 0.4×子体销量占比 动态锁定 Top 1–3 主推",
                f"{sc['rule1_hero_deviations_caught']} / 56 款（78.6%）检出偏移",
                "B0DY1RN3CW 旧表为B0GS8LGY87→实盘主推为B0DY1P8PB2($2,336广告/2,075件)；B0F1YC356J→B0DYYPB8RN($2,073广告)；B0GL29JJQF→B0GL2SF1WV($1,244广告)",
                "极高（直击运营头号痛点）",
            ],
            [
                "Rule 2：在投断货子体雷达 + 尺码交接",
                "运营反馈#2：缺主推断货判断，且无法识别哪些在投子体已零库存",
                "扫描 2,428 个真实在投子体（过滤50,733条已停幽灵记录）+ 3/7/14/30加权与断货前日销回溯 + 同父有货尺码交接",
                f"父体断货锁死 {sc['rule2_hero_oos_locks']} 款；在投断货/临断子体 {sc['rule2_promoted_oos_children_total']} 个（零库存 {sc['rule2_promoted_zero_stock_children']} 个，可尺码交接 {sc['rule2_promoted_oos_with_sibling_handover']} 个）",
                "Top 5 在投零库存子体7日仍在烧 $1,517.50（B0H1LR2M4Z 烧$520.83/可售0；B0H2JBWG4L 烧$423.61/12个活动在投/可售0；B0FNMPQKCD 烧$287.68/可售0无在途），且均有同父充裕尺码可即时交接",
                "极高（预计月省 $6,500+ 无效广告费）",
            ],
            [
                "Rule 3A：Off-Amazon 站外失血审计",
                "运营反馈#3：只看顶部和详情页，完全盲视站外表现",
                "全量扫描 offAmazonBudgetControlStrategy + 14日 4 版位（TOS/ROS/PP/Off-Amazon）实盘拆解",
                f"全8店 282 / 559（50.4%）活动开启 MAXIMIZE_REACH；Top 20 中抓出 1 个重度失血活动",
                "48-US B0FJMB6LZ1【自动】E0032-增加曝光量：站外7日烧 $234.18(占比19%)仅出8单，CPA高达 $29.27（而同活动PP CPA仅$5.32）；同时保护了 B0DY1RN3CW 站外CPA $3.53 的盈利投放不被误关",
                "极高（单活动月止血 ~$1,000）",
            ],
            [
                "Rule 3B：量级防误杀锁（双窗验证）",
                "飞书反馈高频驳回项：次位版位样本极小导致表观ACOS更优，v2.0误建议压降主力TOS",
                "强制门控：Clicks≥40、Orders≥5、次位点击≥首位15%、7日与14日双窗同向",
                f"Top 20 审计活动中 {sc['rule3_volume_lock_triggered_campaigns']} 个（40%）成功触发防误杀锁",
                "28-US B0F1YC356J【自动】N001-0.53：TOS 426点击/46单(CPA $14.64)，ROS仅45点击(10.6%<15%)/7单、PP仅23点击(<40)/3单，v3.1拦截错误切流指令，避免销量腰斩",
                "极高（大幅降低运营驳回率）",
            ],
            [
                "Rule 3C：SB / SBV 独立效率审计",
                "v2.0 仅审 SP 活动，对占总广告花费 18%–22% 的 SB/SBV 盲视",
                "独立提取 adCostSb / adCostSbv / acossb / acossbv + 抽检 Top 5 SB 活动",
                f"抓出 {sc['rule3_sb_alert_asins']} 款 SB/SBV 高ACOS预警链接",
                "美区 7 日 SB/SBV 花费达 $5,115.37（占总广告18.0%）；B0DY1RN3CW SBV ACOS 83.9%、B0H11RGSLX SBV ACOS 139.2%、B0FR8WTBR4 SBV 69.6% 均被精准点名",
                "高（补齐近1/5广告盲区）",
            ],
            [
                "Rule 4：活动角色 + 预算利用率门控",
                "运营反馈#4：广告建议笼统，且经常对花不满的活动盲目建议提预算",
                "精确到具体活动 ID + 6类角色 + 预算利用率（≥80%才提预算，<70%改提Bid/Bid+/拓词）",
                f"Top 20 活动中 {sc['rule4_budget_under_70_campaigns']} 个预算利用率<70%（拦截盲目提预算）；{sc['rule4_budget_over_80_campaigns']} 个≥80%",
                "48-US B0CT52MPGD【自动】E0003-0.37 预算$200仅花9%；B0H11RGSLX【广泛】预算$150仅花25%，v3.1禁止提预算，改为精准控价与拓词",
                "高（建议直接落到具体活动动作）",
            ],
            [
                "Rule 5：退货率陡升 + 19类目动态P80 + 差评队列",
                "运营反馈#5：缺乏近期退货陡升抓取与差评汇总机制",
                "7日/14日 vs 30日退货率跃升检测 + 19二级品类动态P80红线 + <4.2★ 自动入队",
                f"退货陡升 {sc['rule5_return_spike_asins']} 款 / 超P80 {sc['rule5_over_p80_asins']} 款 / <4.2★ {sc['rule5_low_rating_asins']} 款 -> 29 款 VOC 补抓队列",
                "48-US B0FC2977KX 退货由30日4.3%飙升至7日7.4%(79件，破P80 5.3%)；B0H11RGSLX 飙至7日13.7%(51件)；B0H3ZY61FH 飙至25.0%（注：卖家精灵TLS证书过期已诚实标注待补抓）",
                "高（提前2周发现批次质量事故）",
            ],
            [
                "Rule 6：双轨闸门1（整体亏损 + 归因纯度）",
                "运营反馈#6：只看单单广告毛利，漏掉整体亏损或净利微薄的链接",
                "新增父体整体净利<0强制升 P0-整体亏损止血、0-8%低利提醒，叠加直接归因纯度<50%预警",
                f"整体亏损 {sc['rule6_overall_loss_asins']} 款（美区合计-$648.16）/ 低利 {sc['rule6_low_margin_asins']} 款 / 归因纯度<50% {sc['rule6_purity_alert_asins']} 款",
                "28-US B0HP8ZDZPC(7日亏-$153.38/-11.0%)与 29-US B0HC5MQCS9(亏-$232.13/-193.5%, TACOS 94%)由v2.0的P1升格P0止血；B0CT52MPGD/B0FJMB6LZ1/B0FH5MJFHC 直接归因纯度仅39%-42%",
                "极高（守住公司整体净利底线）",
            ],
            [
                "Rule 7：清仓 / 停推前置隔离",
                "v2.0 把清库存老品误推为 P2-稳步扩量 或 P0-广告熔断，造成高频人工驳回",
                "融合飞书清仓标签与零花费状态，前置剥离进「清库存/停投观察」独立泳道",
                f"成功前置隔离 {sc['rule7_clearance_paused_filtered']} 款清库存链接",
                "28-US B0GCD763DM(-$75.01) 与 29-US B0H2VDRQPW(-$54.72) 在 v2.0 竟被标为「P2-稳步扩量」，v3.1 一键剥离至清库存泳道，彻底终结噪音推卡",
                "极高（消除无效推卡噪音）",
            ],
            [
                "Rule 8：自然 vs 广告 CVR 双轨拆解",
                "仅看整体转化率，无法区分「页面/价格不行」还是「广告流量泛」",
                "直接拆解赛狐 naturalConversionRate vs adConversionRate",
                f"检出 {sc['rule8_low_nat_cvr_asins']} 款自然CVR<5%的页面/定价瓶颈款",
                "当自然CVR<5%时先改主图/价格/变体而非盲目加价；当广告CVR弱于自然CVR 30%+时定向否词收口，避免把钱烧在低转化页面上",
                "中-高（精准分流页面优化 vs 广告调优）",
            ],
        ]
        bulk_write_rows(s5, 5, cmp_rows)
        for i in range(len(cmp_rows)):
            r = 5 + i
            s5.Rows(r).RowHeight = 48
            s5.Cells(r, 1).Font.Bold = True
            for ci in range(1, n5 + 1):
                s5.Cells(r, ci).WrapText = True
            if "极高" in cmp_rows[i][5]:
                color_badge(s5.Cells(r, 6), "绿")
            else:
                color_badge(s5.Cells(r, 6), "黄")

        s5_widths = [24, 30, 32, 22, 54, 22]
        for ci, w in enumerate(s5_widths, 1):
            s5.Columns(ci).ColumnWidth = w
        freeze_below(s5, 4)

        # Activate Sheet 1, full rebuild calculation, check 0 formula errors
        s1.Activate()
        xl.CalculateFullRebuild()

        err_cells = []
        for ws in wb.Worksheets:
            ur = ws.UsedRange
            vals = ur.Value
            if vals is None:
                continue
            if not isinstance(vals, tuple):
                vals = ((vals,),)
            for ri, row in enumerate(vals, 1):
                if not isinstance(row, tuple):
                    row = (row,)
                for ci, v in enumerate(row, 1):
                    if isinstance(v, int) and v in (-2146826281, -2146826246, -2146826265, -2146826259, -2146826273, -2146826288):
                        err_cells.append((ws.Name, ri, ci, v))
                    elif isinstance(v, str) and v.startswith("#") and v in ("#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!"):
                        err_cells.append((ws.Name, ri, ci, v))

        wb.SaveAs(OUT_XLSX, FileFormat=51)
        print(f"SAVED WORKBOOK: {OUT_XLSX}")
        print(f"FORMULA ERRORS: {len(err_cells)}")
        if err_cells:
            print("ERROR DETAILS:", err_cells[:20])
        # Print evaluated Sheet 1 KPI rows for verification
        for r_k in (5, 6, 7):
            print("KPI_ROW", r_k, [s1.Cells(r_k, c).Value for c in range(1, 15)])

    finally:
        try:
            wb.Close(SaveChanges=False)
        except Exception:
            pass
        xl.Quit()


if __name__ == "__main__":
    build_workbook()
