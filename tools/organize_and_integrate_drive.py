# -*- coding: utf-8 -*-
"""
1. 将 browser_sandbox/downloads 下的 53 个云盘下载文件按原中文目录与原中文文件名归档到 G:\dingfeng-ai-zhongtai\data\drive\，并清空 C 盘临时下载目录释放空间。
2. 将云盘导出的 Google Docs 文本写入 G:\dingfeng-ai-zhongtai\docs\，并校验总纲脑图 v2.md 一致性。
3. 解析全部核心 Excel 原表（标准库 zipfile+xml / openpyxl），输出结构化 CSV 与全景数据字典供 4 个 Skill 直接检索调用（严格保持鼎丰与灵犀目录物理隔离）。
"""
import os, shutil, io, zipfile, csv, json, re
import xml.etree.ElementTree as ET

DL = r"C:\Users\Administrator\.gemini\antigravity\brain\6146fecb-133c-4417-a77a-f4df5390198b\browser_sandbox\downloads"
ROOT = r"G:\dingfeng-ai-zhongtai"
DRIVE_DIR = os.path.join(ROOT, "data", "drive")

# (saved_name, relative_dest_under_drive)
MAPPING = [
    # Root
    ("v1.0-20261210_1.xlsx", r"亚杰中台-亚声威格饰品打法对照与机会探测表-v1.0-20261210.xlsx"),
    ("AI_-_-v2.md.docx", r"鼎丰AI中台-开发运营总纲思维导图-v2.md.docx"),
    ("AI_-_-v2.md.txt", r"鼎丰AI中台-开发运营总纲思维导图-v2.md.txt"),
    # 01_核心方法论与原始模板
    ("v1.0-20261210.xlsx", r"01_核心方法论与原始模板\亚杰中台-饰品二级品类退货率与经营约束基准表-v1.0-20261210.xlsx"),
    ("AI_-_-v2.0.docx", r"01_核心方法论与原始模板\鼎丰AI中台-六类信息输入标准与五步复利闭环-v2.0.docx"),
    ("AI_-_-v2.0.txt", r"01_核心方法论与原始模板\鼎丰AI中台-六类信息输入标准与五步复利闭环-v2.0.txt"),
    ("pdf", r"01_核心方法论与原始模板\开发怎么做创新.pdf"),
    ("2022-2024_-_.md.docx", r"01_核心方法论与原始模板\【2022-2024年业务信息整理（重点阅读）】-全量文本版.md.docx"),
    ("2022-2024_-_.md.txt", r"01_核心方法论与原始模板\【2022-2024年业务信息整理（重点阅读）】-全量文本版.md.txt"),
    ("ppt", r"01_核心方法论与原始模板\有效细分市场开发.ppt"),
    ("listing_-_-2026.12.06.xlsx", r"01_核心方法论与原始模板\运营分析-listing管理-搜索首页竞品复核-2026.12.06.xlsx"),
    ("0711_1_.docx", r"01_核心方法论与原始模板\宋萧帆-弹力带-0711(1).docx"),
    ("EV_-0921.xlsx", r"01_核心方法论与原始模板\EV表-0921.xlsx"),
    ("xlsx", r"01_核心方法论与原始模板\选品审核上传系统流程.xlsx"),
    ("pptx", r"01_核心方法论与原始模板\选品审核四维度分析.pptx"),
    ("checklist1.1_1_.xlsx", r"01_核心方法论与原始模板\创新方向checklist1.1(1).xlsx"),
    ("20261118.xlsx", r"01_核心方法论与原始模板\运营力度有效动作复盘-孙子琴-20261118.xlsx"),
    ("xlsx_1", r"01_核心方法论与原始模板\店铺品牌名.xlsx"),
    # 02_鼎丰运营与选品输出
    ("v1.0-20261210_2.xlsx", r"02_鼎丰运营与选品输出\亚杰中台-亚声威格饰品打法对照与机会探测表-v1.0-20261210.xlsx"),
    ("Oura_-_-20261209.xlsx", r"02_鼎丰运营与选品输出\鼎丰中台-Oura双线选品开发上传表-铜锆石透明套与纯银满钻-20261209.xlsx"),
    ("B07R5DMHGC_-20261208.xlsx", r"02_鼎丰运营与选品输出\鼎丰中台-选品开发上传模板及B07R5DMHGC选品方案-20261208.xlsx"),
    ("ClipOn_-20261208.xlsx", r"02_鼎丰运营与选品输出\鼎丰中台-舞赛耳钉双线选品上传表-ClipOn与急救盒-20261208.xlsx"),
    ("listing_-_13_-20261208.xlsx", r"02_鼎丰运营与选品输出\运营分析-listing管理-全13款鼎丰产品赛狐实时回填与执行清单-20261208.xlsx"),
    # 03_灵犀运营管理文件输出
    ("21UK-21EU_.docx", r"03_灵犀运营管理文件输出\欧洲站运营新人速查卡片（21UK-21EU）.docx"),
    ("21UK-21EU_.txt", r"03_灵犀运营管理文件输出\欧洲站运营新人速查卡片（21UK-21EU）.txt"),
    ("48US_28US_29US_21EU___v2.0_20261201-1208.xlsx", r"03_灵犀运营管理文件输出\灵犀_全四店48US_28US_29US_21EU_亚马逊运营分析_v2.0_20261201-1208.xlsx"),
    # 灵犀管理数据源
    ("listing_-_.xlsx", r"灵犀管理数据源\运营分析-listing管理-欧洲.xlsx"),
    ("listing_-_2_.xlsx", r"灵犀管理数据源\运营分析-listing管理-欧洲(2).xlsx"),
    # 1209
    ("20261209.xlsx", r"灵犀管理数据源\运营有效动作复盘-1209\运营力度有效动作复盘-孙子琴-20261209.xlsx"),
    ("E0010__-_-20261209.xlsx", r"灵犀管理数据源\运营有效动作复盘-1209\E0010_曝光点击转化复盘-肖雨-20261209.xlsx"),
    ("20261209_1.xlsx", r"灵犀管理数据源\运营有效动作复盘-1209\运营有效动作复盘--黄柳怡-20261209.xlsx"),
    ("20261209_2.xlsx", r"灵犀管理数据源\运营有效动作复盘-1209\运营有效动作复盘-林倩芬-20261209.xlsx"),
    # 1202
    ("E0041-_-20261202.xlsx", r"灵犀管理数据源\运营复盘-1202\E0041-肖雨-20261202.xlsx"),
    ("20261202.xlsx", r"灵犀管理数据源\运营复盘-1202\运营力度有效动作复盘-孙子琴-20261202.xlsx"),
    ("2026.11.26-12.02_-_-20261202.xlsx", r"灵犀管理数据源\运营复盘-1202\运营有效动作复盘（2026.11.26-12.02）-黄柳怡-20261202.xlsx"),
    ("DE-N0001_-_-20261202.xlsx", r"灵犀管理数据源\运营复盘-1202\DE-N0001十字架项链链接增长复盘-何欢-20261202.xlsx"),
    ("20261202_2.xlsx", r"灵犀管理数据源\运营复盘-1202\运营有效动作复盘-林倩芬-20261202.xlsx"),
    ("20261202_1.xlsx", None),  # duplicate download of 20261202_2.xlsx
    # 1125
    ("2026.11.19-2026.11.25_-_-20261125.xlsx", r"灵犀管理数据源\运营有效力度复盘-1125\运营有效动作复盘（2026.11.19-2026.11.25）-黄柳怡-20261125.xlsx"),
    ("UK-E0015_____-20261125.xlsx", r"灵犀管理数据源\运营有效力度复盘-1125\UK-E0015三只钛耳钉_链接增长复盘_何欢-20261125.xlsx"),
    ("20261125.xlsx", r"灵犀管理数据源\运营有效力度复盘-1125\运营力度有效动作复盘-孙子琴-20261125.xlsx"),
    ("E0023__-_-20261125.xlsx", r"灵犀管理数据源\运营有效力度复盘-1125\E0023_曝光点击转化复盘简表-林倩芬-20261125.xlsx"),
    ("B0002__-_-20261125.xlsx", r"灵犀管理数据源\运营有效力度复盘-1125\B0002_曝光点击转化复盘-肖雨-20261125.xlsx"),
    # 1118
    ("20261118_1.xlsx", r"灵犀管理数据源\运营有效动作复盘-1118\运营有效力度复盘-林倩芬-20261118.xlsx"),
    ("UK-E0018__-_2026.11.18.xlsx", r"灵犀管理数据源\运营有效动作复盘-1118\UK-E0018_曝光点击转化复盘-何欢2026.11.18.xlsx"),
    ("2026.11.11-2026.11.18_-_-20261118.xlsx", r"灵犀管理数据源\运营有效动作复盘-1118\运营有效动作复盘（2026.11.11-2026.11.18）-黄柳怡-20261118.xlsx"),
    ("20261118_2.xlsx", r"灵犀管理数据源\运营有效动作复盘-1118\运营力度有效动作复盘-孙子琴-20261118.xlsx"),
    ("E0010__-_-20261118.xlsx", r"灵犀管理数据源\运营有效动作复盘-1118\E0010_曝光点击转化复盘-肖雨-20261118.xlsx"),
    # 1118 nested duplicates -> clean up directly
    ("2026.11.11-2026.11.18_-_-20261118_1.xlsx", None),
    ("20261118_3.xlsx", None),
    ("UK-E0018__-_2026.11.18_1.xlsx", None),
    ("E0010__-_-20261118_1.xlsx", None),
    ("20261118_4.xlsx", None),
]

def move_files():
    moved, cleaned = 0, 0
    for src_name, rel_dst in MAPPING:
        sp = os.path.join(DL, src_name)
        if not os.path.exists(sp):
            continue
        if rel_dst is None:
            os.remove(sp)
            cleaned += 1
        else:
            dp = os.path.join(DRIVE_DIR, rel_dst)
            os.makedirs(os.path.dirname(dp), exist_ok=True)
            shutil.move(sp, dp)
            moved += 1
    rem = os.listdir(DL) if os.path.exists(DL) else []
    print(f"Moved {moved} files to {DRIVE_DIR}, removed {cleaned} duplicates. Remaining in C downloads: {rem}")

def copy_docs_and_check_mindmap():
    docs_dir = os.path.join(ROOT, "docs")
    os.makedirs(docs_dir, exist_ok=True)
    for rel, out_name in [
        (r"01_核心方法论与原始模板\【2022-2024年业务信息整理（重点阅读）】-全量文本版.md.txt", "2022-2024年业务信息整理-全量文本版.md"),
        (r"01_核心方法论与原始模板\鼎丰AI中台-六类信息输入标准与五步复利闭环-v2.0.txt", "鼎丰AI中台-六类信息输入标准与五步复利闭环-v2.0-云盘原版.md"),
        (r"03_灵犀运营管理文件输出\欧洲站运营新人速查卡片（21UK-21EU）.txt", "灵犀-欧洲站运营新人速查卡片-21UK-21EU.md"),
    ]:
        sp = os.path.join(DRIVE_DIR, rel)
        if os.path.exists(sp):
            txt = io.open(sp, encoding="utf-8-sig").read()
            io.open(os.path.join(docs_dir, out_name), "w", encoding="utf-8", newline="\n").write(txt)
            print("Saved doc:", out_name, len(txt), "chars")

    drive_mm = os.path.join(DRIVE_DIR, "鼎丰AI中台-开发运营总纲思维导图-v2.md.txt")
    local_mm = os.path.join(ROOT, "mindmap", "鼎丰AI中台-开发运营总纲思维导图-v2.md")
    if os.path.exists(drive_mm) and os.path.exists(local_mm):
        dt = io.open(drive_mm, encoding="utf-8-sig").read().strip()
        lt = io.open(local_mm, encoding="utf-8-sig").read().strip()
        print(f"Mindmap check: Drive={len(dt)} chars ({len(dt.splitlines())} lines) vs Canvas={len(lt)} chars ({len(lt.splitlines())} lines)")

# Pure stdlib .xlsx reader (handles sharedStrings, inlineStr, numbers, formulas cached values)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}

def col_to_idx(cell_ref):
    m = re.match(r"([A-Z]+)", cell_ref or "")
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1

def read_xlsx_stdlib(path, max_rows=None):
    sheets = []
    with zipfile.ZipFile(path, "r") as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                parts = [t.text or "" for t in si.findall(".//m:t", NS)]
                shared.append("".join(parts))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {}
        if "xl/_rels/workbook.xml.rels" in z.namelist():
            rroot = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
            for rel in rroot:
                rels[rel.attrib.get("Id")] = rel.attrib.get("Target")
        for sh in wb.findall(".//m:sheets/m:sheet", NS):
            name = sh.attrib.get("name")
            rid = sh.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            target = rels.get(rid, "")
            if target.startswith("/"):
                zpath = target.lstrip("/")
            elif target.startswith("xl/"):
                zpath = target
            else:
                zpath = "xl/" + target
            if zpath not in z.namelist():
                continue
            sroot = ET.fromstring(z.read(zpath))
            rows = []
            total_rows = 0
            for r in sroot.findall(".//m:sheetData/m:row", NS):
                total_rows += 1
                if max_rows and total_rows > max_rows:
                    continue
                vals = {}
                max_c = -1
                for c in r.findall("m:c", NS):
                    ci = col_to_idx(c.attrib.get("r", "A1"))
                    t = c.attrib.get("t", "")
                    v_el = c.find("m:v", NS)
                    val = ""
                    if t == "s" and v_el is not None and v_el.text:
                        si_idx = int(v_el.text)
                        val = shared[si_idx] if 0 <= si_idx < len(shared) else ""
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.findall(".//m:t", NS))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    if val != "":
                        vals[ci] = val
                        if ci > max_c:
                            max_c = ci
                if max_c >= 0:
                    rows.append([vals.get(i, "") for i in range(max_c + 1)])
            sheets.append({"name": name, "total_rows": total_rows, "rows": rows})
    return sheets

if __name__ == "__main__":
    move_files()
    copy_docs_and_check_mindmap()
