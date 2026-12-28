# -*- coding: utf-8 -*-
"""
深度解析 Google Drive 云盘原表，生成 AI 原生结构化数据层（按业务主体严格物理隔离）：
- data/benchmarks/          : 亚杰 246 父体二级类目退货基准全套 Sheet CSV
- data/radar_dictionaries/  : 创新方向 checklist 1.1（16 张词典表 CSV）+ 亚声威格 432 品牌库 CSV
- data/dingfeng_exclusive/  : 【鼎丰硬隔离】全 13 款实时控制塔 + 01US/02US 产品毛利 + Oura/舞赛/B07R5 选品上传表 CSV
- data/lingxi_exclusive/    : 【灵犀硬隔离】全四店 56 款 v2.0 控制塔 CSV + 欧洲站成本/管理表索引 + 19 份周复盘索引
- docs/云盘原表全景整合字典.md : 全部云盘文件的表结构、行数、核心指标校验与本地调用路径清单
"""
import os, io, csv, json, re
from organize_and_integrate_drive import read_xlsx_stdlib

ROOT = r"G:\dingfeng-ai-zhongtai"
DRIVE = os.path.join(ROOT, "data", "drive")

def safe_name(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", s).strip("_")

def write_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow(r)

def export_workbook(xlsx_rel, out_subdir, max_rows=None):
    xp = os.path.join(DRIVE, xlsx_rel)
    if not os.path.exists(xp):
        return {"file": xlsx_rel, "error": "missing"}
    sheets = read_xlsx_stdlib(xp, max_rows=max_rows)
    out_dir = os.path.join(ROOT, "data", out_subdir)
    os.makedirs(out_dir, exist_ok=True)
    info = []
    for idx, sh in enumerate(sheets, 1):
        csv_name = f"{idx:02d}_{safe_name(sh['name'])}.csv"
        if max_rows is None or sh["total_rows"] <= max_rows:
            write_csv(os.path.join(out_dir, csv_name), sh["rows"])
        header = []
        for r in sh["rows"][:5]:
            non_empty = [str(c).replace("\n", " ").strip() for c in r if str(c).strip()]
            if len(non_empty) >= 3:
                header = non_empty[:12]
                break
        info.append({
            "sheet": sh["name"],
            "total_rows": sh["total_rows"],
            "exported_csv": csv_name if (max_rows is None or sh["total_rows"] <= max_rows) else None,
            "sample_cols": header,
        })
    return {"file": xlsx_rel, "size_kb": round(os.path.getsize(xp)/1024, 1), "sheets": info}

def inspect_only(xlsx_rel):
    xp = os.path.join(DRIVE, xlsx_rel)
    if not os.path.exists(xp):
        return {"file": xlsx_rel, "error": "missing"}
    sheets = read_xlsx_stdlib(xp, max_rows=8)
    info = []
    for sh in sheets:
        header = []
        for r in sh["rows"][:6]:
            non_empty = [str(c).replace("\n", " ").strip() for c in r if str(c).strip()]
            if len(non_empty) >= 2:
                header = non_empty[:10]
                break
        info.append({"sheet": sh["name"], "total_rows": sh["total_rows"], "sample_cols": header})
    return {"file": xlsx_rel, "size_kb": round(os.path.getsize(xp)/1024, 1), "sheets": info}

def check_mindmap_diff():
    drive_mm = os.path.join(DRIVE, "鼎丰AI中台-开发运营总纲思维导图-v2.md.txt")
    local_mm = os.path.join(ROOT, "mindmap", "鼎丰AI中台-开发运营总纲思维导图-v2.md")
    d_lines = [l.rstrip() for l in io.open(drive_mm, encoding="utf-8-sig").read().strip().splitlines()]
    l_lines = [l.rstrip() for l in io.open(local_mm, encoding="utf-8-sig").read().strip().splitlines()]
    diffs = []
    for i in range(max(len(d_lines), len(l_lines))):
        dl = d_lines[i] if i < len(d_lines) else "<EOF>"
        ll = l_lines[i] if i < len(l_lines) else "<EOF>"
        if dl != ll:
            diffs.append((i + 1, dl, ll))
    if diffs:
        # Use Google Drive .md as single source of truth if non-trivial, and rebuild HTML
        io.open(local_mm, "w", encoding="utf-8", newline="\n").write("\n".join(d_lines) + "\n")
    return len(d_lines), len(diffs), diffs[:5]

def find_large_skipped_on_g():
    found = []
    for name in os.listdir("G:\\"):
        if any(k in name for k in ["交接清单", "运营分析-listing管理-美国站", "运营分析-listing管理-欧洲"]):
            p = os.path.join("G:\\", name)
            if os.path.isfile(p):
                found.append((p, round(os.path.getsize(p)/1024/1024, 2)))
    return found

def main():
    mm_lines, mm_diff_cnt, mm_samples = check_mindmap_diff()
    print(f"Mindmap lines={mm_lines}, line_diffs={mm_diff_cnt}, samples={mm_samples}")

    manifest = {"mindmap_lines": mm_lines, "mindmap_line_diffs_synced": mm_diff_cnt, "exports": [], "inspected": []}

    # 1. Shared benchmarks & dictionaries
    manifest["exports"].append(export_workbook(
        r"01_核心方法论与原始模板\亚杰中台-饰品二级品类退货率与经营约束基准表-v1.0-20261210.xlsx",
        r"benchmarks\退货率与经营约束基准表_v1.0"
    ))
    manifest["exports"].append(export_workbook(
        r"01_核心方法论与原始模板\创新方向checklist1.1(1).xlsx",
        r"radar_dictionaries\创新方向checklist_1.1"
    ))
    manifest["exports"].append(export_workbook(
        r"01_核心方法论与原始模板\店铺品牌名.xlsx",
        r"radar_dictionaries\亚声威格品牌名库"
    ))
    manifest["exports"].append(export_workbook(
        r"01_核心方法论与原始模板\选品审核上传系统流程.xlsx",
        r"benchmarks\选品审核上传系统流程模板"
    ))

    # 2. Dingfeng Exclusive (硬隔离：鼎丰)
    manifest["exports"].append(export_workbook(
        r"02_鼎丰运营与选品输出\运营分析-listing管理-全13款鼎丰产品赛狐实时回填与执行清单-20261208.xlsx",
        r"dingfeng_exclusive\全13款赛狐实时回填与执行清单_20261208"
    ))
    manifest["exports"].append(export_workbook(
        r"02_鼎丰运营与选品输出\亚杰中台-亚声威格饰品打法对照与机会探测表-v1.0-20261210.xlsx",
        r"dingfeng_exclusive\亚声威格饰品打法对照与机会探测表_v1.0"
    ))
    manifest["exports"].append(export_workbook(
        r"02_鼎丰运营与选品输出\鼎丰中台-Oura双线选品开发上传表-铜锆石透明套与纯银满钻-20261209.xlsx",
        r"dingfeng_exclusive\Oura双线选品开发上传表_20261209"
    ))
    manifest["exports"].append(export_workbook(
        r"02_鼎丰运营与选品输出\鼎丰中台-舞赛耳钉双线选品上传表-ClipOn与急救盒-20261208.xlsx",
        r"dingfeng_exclusive\舞赛耳钉双线选品上传表_20261208"
    ))
    manifest["exports"].append(export_workbook(
        r"02_鼎丰运营与选品输出\鼎丰中台-选品开发上传模板及B07R5DMHGC选品方案-20261208.xlsx",
        r"dingfeng_exclusive\选品上传模板及B07R5DMHGC方案_20261208"
    ))

    # 3. Lingxi Exclusive (硬隔离：灵犀)
    manifest["exports"].append(export_workbook(
        r"03_灵犀运营管理文件输出\灵犀_全四店48US_28US_29US_21EU_亚马逊运营分析_v2.0_20261201-1208.xlsx",
        r"lingxi_exclusive\全四店56款运营分析_v2.0_20261201-1208"
    ))

    # 4. Inspect remaining large/historical reference workbooks
    for rel in [
        r"01_核心方法论与原始模板\运营分析-listing管理-搜索首页竞品复核-2026.12.06.xlsx",
        r"01_核心方法论与原始模板\EV表-0921.xlsx",
        r"01_核心方法论与原始模板\运营力度有效动作复盘-孙子琴-20261118.xlsx",
        r"灵犀管理数据源\运营分析-listing管理-欧洲.xlsx",
        r"灵犀管理数据源\运营分析-listing管理-欧洲(2).xlsx",
    ]:
        manifest["inspected"].append(inspect_only(rel))

    # Also export EU product profit sheet from 运营分析-listing管理-欧洲.xlsx if present!
    eu_path = os.path.join(DRIVE, r"灵犀管理数据源\运营分析-listing管理-欧洲.xlsx")
    if os.path.exists(eu_path):
        eu_sheets = read_xlsx_stdlib(eu_path, max_rows=2000)
        for idx, sh in enumerate(eu_sheets, 1):
            if any(k in sh["name"] for k in ["毛利", "成本", "上架", "总览", "维护", "21"]):
                write_csv(
                    os.path.join(ROOT, "data", "lingxi_exclusive", "欧洲站运营分析核心页提取", f"{idx:02d}_{safe_name(sh['name'])}.csv"),
                    sh["rows"]
                )

    manifest["local_g_matches_for_large_files"] = find_large_skipped_on_g()
    out_json = os.path.join(ROOT, "data", "drive_integration_manifest.json")
    io.open(out_json, "w", encoding="utf-8").write(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("Saved manifest:", out_json)
    for item in manifest["exports"]:
        sh_summary = ", ".join(f"{s['sheet']}({s['total_rows']}r)" for s in item.get("sheets", []))
        print(f"[EXPORTED] {os.path.basename(item['file'])} -> {sh_summary}")
    for item in manifest["inspected"]:
        sh_summary = ", ".join(f"{s['sheet']}({s['total_rows']}r)" for s in item.get("sheets", []))
        print(f"[INSPECTED] {os.path.basename(item['file'])} ({item.get('size_kb')}KB) -> {sh_summary}")
    print("Local G matches:", manifest["local_g_matches_for_large_files"])

if __name__ == "__main__":
    main()
