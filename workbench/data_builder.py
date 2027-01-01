# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.0 — Single-Listing 360° Workbench Data Aggregator
==================================================================
Aggregates ALL local daily pipeline outputs (Sellfox Batch 1/2, SellerSprite Batch 3/Caches,
4-Placement Live Report XLSX, Online Catalog 1,956 Child SKUs, Feishu Bi-Directional Profiles,
10-Day Historical Daily Archives, T+3/T+7 Action Backtest Ledger & Playbooks, Manager Brief)
into ONE unified, indexed dataset served by `workbench/server.py`.

Zero external dependencies (Python 3.8+ stdlib only), zero secrets, strictly read-only on source data.
"""
import glob
import json
import math
import os
import re
import socket
import statistics
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

WORKBENCH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(WORKBENCH_DIR)
TOOLS_DIR = os.path.join(REPO_ROOT, "tools")
DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
FEISHU_CFG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "feishu_lingxi.json")
OUT_CACHE_PATH = os.path.join(DATA_DIR, "lingxi_workbench_v40_latest.json")
YISHU_INV_PATH = os.path.join(DATA_DIR, "lingxi_yishu_inventory_latest.json")

if WORKBENCH_DIR not in sys.path:
    sys.path.insert(0, WORKBENCH_DIR)
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from wb_actions import load_audit_log
from verify_lingxi_v33_actions import make_silence_key, map_card_category_group, normalize_status, parse_product_field

MULTIWIN_PATH = os.path.join(DATA_DIR, "lingxi_multiwindow_metrics_latest.json")

SHOP_TO_YISHU_WH = {
    "48-US": "a-us-xy",
    "28-US": "a-us-qj",
    "29-US": "a-us-mj",
    "21-EU-DE": "a-eu-lj",
    "21-EU-UK": "a-eu-lj",
    "21-EU-FR": "a-eu-lj",
    "21-EU-ES": "a-eu-lj",
    "21-EU-IT": "a-eu-lj",
}

CST = timezone(timedelta(hours=8))
BASE_FEISHU_URL = "https://zvg57n9f64h.feishu.cn/base/CYgDbspOKaEfw1sha97cXWrOn7e"

SHOP_META = {
    "48-US": {"shop_id": "56706", "sf_name": "AMAZON-48-US", "mp": "US", "cur": "USD", "sym": "$", "fx": 1.0, "amz_host": "www.amazon.com"},
    "28-US": {"shop_id": "49440", "sf_name": "AMAZON-28-US", "mp": "US", "cur": "USD", "sym": "$", "fx": 1.0, "amz_host": "www.amazon.com"},
    "29-US": {"shop_id": "56580", "sf_name": "AMAZON-29-US", "mp": "US", "cur": "USD", "sym": "$", "fx": 1.0, "amz_host": "www.amazon.com"},
    "21-EU-DE": {"shop_id": "57143", "sf_name": "AMAZON-21-EU-DE", "mp": "DE", "cur": "EUR", "sym": "€", "fx": 1.08, "amz_host": "www.amazon.de"},
    "21-EU-UK": {"shop_id": "57140", "sf_name": "AMAZON-21-EU-UK", "mp": "UK", "cur": "GBP", "sym": "£", "fx": 1.27, "amz_host": "www.amazon.co.uk"},
    "21-EU-FR": {"shop_id": "57141", "sf_name": "AMAZON-21-EU-FR", "mp": "FR", "cur": "EUR", "sym": "€", "fx": 1.08, "amz_host": "www.amazon.fr"},
    "21-EU-ES": {"shop_id": "57139", "sf_name": "AMAZON-21-EU-ES", "mp": "ES", "cur": "EUR", "sym": "€", "fx": 1.08, "amz_host": "www.amazon.es"},
    "21-EU-IT": {"shop_id": "57142", "sf_name": "AMAZON-21-EU-IT", "mp": "IT", "cur": "EUR", "sym": "€", "fx": 1.08, "amz_host": "www.amazon.it"},
}
SID_TO_LABEL = {v["shop_id"]: k for k, v in SHOP_META.items()}
SFNAME_TO_LABEL = {v["sf_name"].upper(): k for k, v in SHOP_META.items()}


def _load_json(path, default=None):
    if not path or not os.path.exists(path):
        return default if default is not None else {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _fnum(v, d=0.0):
    if v is None or v == "" or v == "--":
        return d
    if isinstance(v, dict):
        v = v.get("value", d)
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", "").replace("€", "").replace("£", "").strip())
    except Exception:
        return d


def _detect_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _extract_pack_count(title):
    t = (title or "").lower()
    m = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pairs?|paare?|paires?|pares?|paia|对)\b", t)
    if m and 1 <= int(m.group(1)) <= 40:
        return int(m.group(1)), "pair"
    m = re.search(r"\b(\d{1,2})\s*[- ]?\s*(?:pcs|pieces?|pack|count|stück|stueck|pièces?|piezas?|pezzi)\b", t)
    if m and 1 <= int(m.group(1)) <= 40:
        return int(m.group(1)), "pc"
    m = re.search(r"(?:set\s+of|lot\s+de|pack\s+of)\s+(\d{1,2})\b", t)
    if m and 1 <= int(m.group(1)) <= 40:
        return int(m.group(1)), "pc"
    return 1, "unit"


def _parse_gate_icons(gate_summary):
    gs = str(gate_summary or "")
    out = {"profit": "⚪", "inventory": "⚪", "reputation": "⚪"}
    m1 = re.search(r"利润([🟢🟡🔴⚪])", gs)
    m2 = re.search(r"库存([🟢🟡🔴⚪])", gs)
    m3 = re.search(r"口碑([🟢🟡🔴⚪])", gs)
    if m1:
        out["profit"] = m1.group(1)
    if m2:
        out["inventory"] = m2.group(1)
    if m3:
        out["reputation"] = m3.group(1)
    return out


def _read_sellfox_xlsx(path):
    """Pure-stdlib streaming parser for Sellfox SP Placement .xlsx."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    t_tag = f"{{{ns_main}}}t"
    si_tag = f"{{{ns_main}}}si"
    row_tag = f"{{{ns_main}}}row"
    c_tag = f"{{{ns_main}}}c"
    v_tag = f"{{{ns_main}}}v"
    is_tag = f"{{{ns_main}}}is"

    with zipfile.ZipFile(path) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                for _ev, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == si_tag:
                        ss.append("".join(t.text or "" for t in elem.iter(t_tag)))
                        elem.clear()

        def col_idx(ref):
            n = 0
            for ch in ref:
                if ch.isalpha():
                    n = n * 26 + (ord(ch.upper()) - 64)
            return n - 1

        headers, rows = None, []
        with z.open("xl/worksheets/sheet1.xml") as f:
            for _ev, elem in ET.iterparse(f, events=("end",)):
                if elem.tag == row_tag:
                    vals = {}
                    max_i = -1
                    for c in elem.findall(c_tag):
                        ref = c.attrib.get("r", "")
                        ci = col_idx(ref) if ref else (max_i + 1)
                        max_i = max(max_i, ci)
                        ct = c.attrib.get("t")
                        v = c.find(v_tag)
                        if ct == "s" and v is not None and v.text is not None:
                            vals[ci] = ss[int(v.text)]
                        elif ct == "inlineStr":
                            iel = c.find(is_tag)
                            vals[ci] = "".join(t.text or "" for t in iel.iter(t_tag)) if iel is not None else ""
                        elif v is not None and v.text is not None:
                            vals[ci] = v.text
                        else:
                            vals[ci] = ""
                    arr = [vals.get(i, "") for i in range(max_i + 1)]
                    if headers is None:
                        headers = arr
                    else:
                        rows.append(arr)
                    elem.clear()
    return headers or [], rows


def _load_live_placements_by_parent(child_to_parent, valid_parents):
    """Parse latest 7d SP Placement XLSX + latest SP Meta Cache to attach 4-placement campaigns to every Parent ASIN."""
    pl_files = sorted(glob.glob(os.path.join(DATA_DIR, "lingxi_sp_placements_*.xlsx")))
    meta_files = sorted(glob.glob(os.path.join(DATA_DIR, "lingxi_v35_b2_sp_meta_cache_*.json")))
    if not pl_files:
        return {}, ""

    pl_path = pl_files[-1]
    pl_tag = os.path.basename(pl_path).replace("lingxi_sp_placements_", "").replace(".xlsx", "")

    # Map (shop_label, campaign_id) -> set(parent_asin) using live sp_ads
    camp_parents = defaultdict(set)
    enabled_camps = {}
    if meta_files:
        mc = _load_json(meta_files[-1], {})
        enabled_camps = mc.get("enabled_camps") or {}
        inactive_ss = {"CAMPAIGN_PAUSED", "AD_POLICING_SUSPENDED", "ARCHIVED", "AD_GROUP_PAUSED", "CAMPAIGN_ARCHIVED", "AD_PAUSED"}
        for a in mc.get("sp_ads") or []:
            sid = str(a.get("_shop_id") or a.get("shopId") or "")
            sh = SID_TO_LABEL.get(sid)
            cid = str(a.get("campaignId") or "")
            if not sh or not cid or str(a.get("servingStatus") or "") in inactive_ss:
                continue
            ca = str(a.get("asin") or "").strip()
            pa = child_to_parent.get((sh, ca)) or (ca if (sh, ca) in valid_parents else "")
            if pa and (sh, pa) in valid_parents:
                camp_parents[(sh, cid)].add(pa)

    headers, rows = _read_sellfox_xlsx(pl_path)
    hidx = {h.strip(): i for i, h in enumerate(headers)}
    def g(r, name):
        i = hidx.get(name)
        return r[i] if (i is not None and i < len(r)) else ""

    pl_map = {
        "搜索结果顶部（首页）": "TOS", "搜索结果顶部(首页)": "TOS", "top of search": "TOS",
        "商品详情页": "PP", "product pages": "PP",
        "搜索结果其余位置": "ROS", "rest of search": "ROS",
        "off amazon": "Off-Amazon", "站外": "Off-Amazon",
    }

    by_camp = {}
    for r in rows:
        sh = SFNAME_TO_LABEL.get(g(r, "店铺").strip().upper())
        if not sh:
            continue
        run_state = g(r, "广告活动运行状态").strip()
        if run_state and run_state not in ("已开启", "enabled", "ENABLED"):
            continue
        cid = g(r, "广告活动ID").strip()
        cname = g(r, "广告活动").strip()
        raw_pl = g(r, "广告位").strip()
        pkey = pl_map.get(raw_pl) or pl_map.get(raw_pl.lower())
        if not cid or not pkey:
            continue
        rec = by_camp.setdefault((sh, cid), {
            "campaign_id": cid, "name": cname,
            "targeting_type": g(r, "定位类型").strip(),
            "placements": {p: {"cost": 0.0, "impr": 0, "clicks": 0, "orders": 0, "sales": 0.0} for p in ("TOS", "ROS", "PP", "Off-Amazon")},
        })
        pm = rec["placements"][pkey]
        pm["cost"] += _fnum(g(r, "广告花费"))
        pm["impr"] += int(_fnum(g(r, "广告曝光量")))
        pm["clicks"] += int(_fnum(g(r, "广告点击量")))
        pm["orders"] += int(_fnum(g(r, "广告订单量")))
        pm["sales"] += _fnum(g(r, "广告销售额"))

    out = defaultdict(list)
    for (sh, cid), rec in by_camp.items():
        parents = camp_parents.get((sh, cid), set())
        if not parents or len(parents) > 2:
            continue
        tot_cost = sum(p["cost"] for p in rec["placements"].values())
        tot_clicks = sum(p["clicks"] for p in rec["placements"].values())
        tot_orders = sum(p["orders"] for p in rec["placements"].values())
        tot_sales = sum(p["sales"] for p in rec["placements"].values())
        tot_impr = sum(p["impr"] for p in rec["placements"].values())
        if tot_cost <= 0 and tot_clicks == 0:
            continue
        pls_fmt = {}
        for pkey, pm in rec["placements"].items():
            pls_fmt[pkey] = {
                "cost": round(pm["cost"], 2),
                "impr": pm["impr"],
                "clicks": pm["clicks"],
                "orders": pm["orders"],
                "sales": round(pm["sales"], 2),
                "ctr": round(pm["clicks"] / pm["impr"], 4) if pm["impr"] > 0 else 0.0,
                "cvr": round(pm["orders"] / pm["clicks"], 4) if pm["clicks"] > 0 else 0.0,
                "cpa": round(pm["cost"] / pm["orders"], 2) if pm["orders"] > 0 else round(pm["cost"], 2),
                "acos": round(pm["cost"] / pm["sales"], 4) if pm["sales"] > 0 else (9.99 if pm["cost"] > 0 else 0.0),
            }
        camp_obj = {
            "campaign_id": cid,
            "name": rec["name"],
            "targeting_type": rec["targeting_type"],
            "total": {
                "cost": round(tot_cost, 2),
                "impr": tot_impr,
                "clicks": tot_clicks,
                "orders": tot_orders,
                "sales": round(tot_sales, 2),
                "cvr": round(tot_orders / tot_clicks, 4) if tot_clicks > 0 else 0.0,
                "cpa": round(tot_cost / tot_orders, 2) if tot_orders > 0 else round(tot_cost, 2),
                "acos": round(tot_cost / tot_sales, 4) if tot_sales > 0 else (9.99 if tot_cost > 0 else 0.0),
            },
            "placements": pls_fmt,
            "shared_parents": len(parents),
        }
        for pa in parents:
            out[(sh, pa)].append(camp_obj)

    for k in out:
        out[k].sort(key=lambda x: -x["total"]["cost"])
    return out, pl_tag


def _load_historical_series():
    """Load up to 14 dated Batch-1 archive snapshots for real multi-day trend charts per Listing!"""
    files = sorted(glob.glob(os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_202*.json")))[-14:]
    series = defaultdict(list)
    for fp in files:
        d = _load_json(fp, {})
        adate = (d.get("meta") or {}).get("anchor_date")
        if not adate:
            m = re.search(r"(\d{4})(\d{2})(\d{2})", os.path.basename(fp))
            adate = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
        if not adate:
            continue
        for s in d.get("asin_gate_snapshots") or []:
            k = (s.get("shop_label"), s.get("parent_asin"))
            if not k[0] or not k[1]:
                continue
            series[k].append({
                "date": adate,
                "units_7d": int(s.get("units_7d") or 0),
                "sales_7d": round(_fnum(s.get("sales_7d")), 2),
                "profit_7d": round(_fnum(s.get("profit_7d")), 2),
                "profit_rate_7d": round(_fnum(s.get("profit_rate_7d")) * 100.0, 1),
                "ad_cost_7d": round(_fnum(s.get("ad_cost_7d")), 2),
                "tacos_7d": round(_fnum(s.get("tacos_7d")) * 100.0, 1),
                "cpa_7d": round(_fnum(s.get("cpa_7d")), 2),
                "dos": round(min(365.0, _fnum(s.get("dos"))), 1),
                "rating": round(_fnum(s.get("rating_curr")), 2),
                "ret_rate_30d": round(_fnum(s.get("ret_rate_30d")) * 100.0, 1),
            })
    return series


def _build_listing_supply_chain(sh, ch_rows, yishu_data, listing_dos, listing_u7):
    """Build dedicated Yishu-Zhongtai BOM Parent-Child Inventory, Assembly & Buyer-Chasing analysis."""
    wh = SHOP_TO_YISHU_WH.get(sh, "")
    if not yishu_data or not wh:
        return {
            "connected": False, "warehouse": wh, "snapshot_hour": "", "fetched_at": "",
            "summary": {
                "total_skus": len(ch_rows), "bom_skus": 0, "dom_arrived": 0, "dom_avail": 0,
                "dom_locked": 0, "dom_purchasing": 0, "pending_shelf": 0,
                "can_assemble_skus": 0, "in_assembly_skus": 0, "need_chase_skus": 0,
                "need_new_po_skus": 0, "buyers": [],
            },
            "items": [],
        }

    inv_map = yishu_data.get("inventory") or {}
    sib_map = yishu_data.get("sibling_stock") or {}
    bom_map = yishu_data.get("bom") or {}
    out_map = yishu_data.get("outsourcing") or {}
    pend_map = yishu_data.get("pending_shelf") or {}
    po_map = yishu_data.get("open_pos") or {}
    buyer_cache = yishu_data.get("buyer_cache") or {}
    prod_map = yishu_data.get("products") or {}
    ymeta = yishu_data.get("meta") or {}

    items = []
    tot_arrived = tot_avail = tot_locked = tot_purch = tot_pend = 0
    bom_skus = can_asm_cnt = in_asm_cnt = need_chase_cnt = need_po_cnt = 0
    all_buyers = []

    def _sku_buyer_info(sku_code):
        pos = po_map.get(sku_code) or []
        bc = buyer_cache.get(sku_code) or {}
        pi = prod_map.get(sku_code) or {}
        buyer = (pos[0].get("buyer") if pos else "") or bc.get("buyer") or ""
        supplier = (pos[0].get("supplier_code") if pos else "") or pi.get("supplier_code") or bc.get("supplier_code") or ""
        return buyer, supplier, pos, pi.get("name") or ""

    for ch in ch_rows:
        csku = str(ch.get("commodity_sku") or "").strip()
        if not csku:
            items.append({
                "asin": ch["asin"], "seller_sku": ch["sku"], "variation": ch["variation"],
                "is_hero": ch["is_hero"], "fba_avail": ch["available"], "fba_inbound": ch["inbound_total"],
                "commodity_sku": "", "warehouse": wh, "is_bom": False,
                "parent_total": 0, "parent_avail": 0, "parent_locked": 0,
                "parent_purchasing": 0, "parent_pending_shelf": 0,
                "outsourcing_orders": [], "open_pos": [], "buyer": "", "supplier_code": "",
                "sibling_whs": {}, "bom_children": [], "assemblable_sets": 0,
                "decision_level": "slate", "decision_tag": "⚪ 未绑定中台SKU",
                "decision_text": "赛狐在线商品未关联易数商品SKU，请检查映射", "chase_buyers": [],
            })
            continue

        inv_p = inv_map.get(f"{wh}|{csku}") or {}
        p_tot = int(inv_p.get("total_qty") or 0)
        p_av = int(inv_p.get("available_qty") or 0)
        p_lk = int(inv_p.get("locked_qty") or 0)
        p_pu = int(inv_p.get("purchasing_qty") or 0) + int(inv_p.get("process_ontheway_qty") or 0)
        p_pends = pend_map.get(f"{wh}|{csku}") or []
        p_pend_qty = sum(int(x.get("qty") or 0) for x in p_pends)
        p_outs = out_map.get(f"{wh}|{csku}") or []
        p_out_qty = sum(int(x.get("qty") or 0) for x in p_outs)
        p_buyer, p_supp, p_pos, p_name = _sku_buyer_info(csku)

        sibs = {w: v for w, v in (sib_map.get(csku) or {}).items() if w != wh and (v.get("total", 0) > 0)}

        tot_arrived += p_tot
        tot_avail += p_av
        tot_locked += p_lk
        tot_purch += p_pu
        tot_pend += p_pend_qty

        bom_defs = bom_map.get(csku) or []
        is_bom = len(bom_defs) > 0
        if is_bom:
            bom_skus += 1

        bom_children = []
        assemblable_sets = None
        bottleneck_children = []
        child_pend_total = 0
        child_buyers_set = []

        for bd in bom_defs:
            bsku = bd["child_sku"]
            ratio = float(bd.get("ratio") or 1.0)
            loss_r = float(bd.get("loss_rate") or 0.0)
            eff_ratio = max(0.0001, ratio * (1.0 + loss_r / 100.0))

            cinv = inv_map.get(f"{wh}|{bsku}") or {}
            c_tot = int(cinv.get("total_qty") or 0)
            c_av = int(cinv.get("available_qty") or 0)
            c_lk = int(cinv.get("locked_qty") or 0)
            c_pu = int(cinv.get("purchasing_qty") or 0) + int(cinv.get("process_ontheway_qty") or 0)
            c_pends = pend_map.get(f"{wh}|{bsku}") or []
            c_pend_q = sum(int(x.get("qty") or 0) for x in c_pends)
            child_pend_total += c_pend_q

            c_buyer, c_supp, c_pos, c_name = _sku_buyer_info(bsku)
            if c_buyer and c_buyer not in child_buyers_set:
                child_buyers_set.append(c_buyer)
            if c_buyer and c_buyer not in all_buyers:
                all_buyers.append(c_buyer)

            sets_avail = int(math.floor(c_av / eff_ratio))
            sets_tot = int(math.floor(c_tot / eff_ratio))
            if assemblable_sets is None or sets_avail < assemblable_sets:
                assemblable_sets = sets_avail

            c_sibs = {w: v for w, v in (sib_map.get(bsku) or {}).items() if w != wh and (v.get("total", 0) > 0)}
            c_obj = {
                "child_sku": bsku, "name": c_name, "ratio": ratio, "loss_rate": loss_r,
                "total_qty": c_tot, "available_qty": c_av, "locked_qty": c_lk,
                "purchasing_qty": c_pu, "pending_shelf_qty": c_pend_q,
                "sets_possible": sets_avail, "sets_total": sets_tot,
                "buyer": c_buyer, "supplier_code": c_supp,
                "open_pos": c_pos[:3], "sibling_whs": c_sibs,
                "is_bottleneck": False,
            }
            bom_children.append(c_obj)

        if p_buyer and p_buyer not in all_buyers:
            all_buyers.append(p_buyer)

        assemblable_sets = int(assemblable_sets or 0) if is_bom else 0
        if is_bom and bom_children:
            min_s = min(c["sets_possible"] for c in bom_children)
            for c in bom_children:
                if c["sets_possible"] == min_s and (min_s < 30 or c["available_qty"] == 0):
                    c["is_bottleneck"] = True
                    bottleneck_children.append(c)

        # Smart Supply-Chain Decision Engine (directly answers 林倩芬's 4 questions!)
        chase_buyers = []
        if p_out_qty > 0:
            in_asm_cnt += 1
            o0 = p_outs[0]
            dec_lvl, dec_tag = "indigo", f"🔧 组装加工中({p_out_qty}套)"
            dec_txt = f"已有在跑组装单 {o0['order_no']}（{o0['status']}，{p_out_qty}套，下单{o0['created_at'][:10]}），紧盯签收上架即可"
        elif is_bom and p_av < 30 and assemblable_sets >= 5:
            can_asm_cnt += 1
            dec_lvl, dec_tag = "indigo", f"🟣 子件齐套·可提交组装({assemblable_sets}套)"
            dec_txt = f"成品可用仅 {p_av} 件，但全部 {len(bom_children)} 个BOM子件在 {wh} 已到货齐套，可立即提交组装 {assemblable_sets} 套！"
        elif p_pend_qty > 0 or child_pend_total > 0:
            dec_lvl, dec_tag = "amber", f"🟡 已签收待质检上架({p_pend_qty + child_pend_total})"
            dec_txt = f"国内仓已签收但未上架（成品{p_pend_qty}/子件{child_pend_total}），请催仓库质检员尽快上架"
        elif is_bom and p_av < 30 and bottleneck_children and any(c["purchasing_qty"] > 0 for c in bottleneck_children):
            need_chase_cnt += 1
            bn_purch = [c for c in bottleneck_children if c["purchasing_qty"] > 0]
            chase_buyers = list(dict.fromkeys([c["buyer"] for c in bn_purch if c["buyer"]]))
            b_str = "、".join(chase_buyers) if chase_buyers else "待查采购"
            sku_str = "、".join(f"{c['child_sku']}(在采{c['purchasing_qty']})" for c in bn_purch[:2])
            po_str = bn_purch[0]["open_pos"][0]["po_no"] if bn_purch[0]["open_pos"] else ""
            sup_str = bn_purch[0]["supplier_code"]
            dec_lvl, dec_tag = "amber", f"🟠 瓶颈子件缺货·找采购【{b_str}】催货"
            dec_txt = f"卡在子件 {sku_str}（已到货0），请找采购【{b_str}】催供应商 {sup_str or '—'}" + (f"（PO: {po_str}）" if po_str else "") + "，到货即可提交组装"
        elif (not is_bom) and p_av < 30 and p_pu > 0:
            need_chase_cnt += 1
            if p_buyer:
                chase_buyers = [p_buyer]
            b_str = p_buyer or "待查采购"
            po_str = p_pos[0]["po_no"] if p_pos else ""
            dec_lvl, dec_tag = "amber", f"🟠 在采未到货·找采购【{b_str}】催货"
            dec_txt = f"成品在采 {p_pu} 件未到货，请找采购【{b_str}】催供应商 {p_supp or '—'}" + (f"（PO: {po_str}）" if po_str else "")
        elif p_lk > 0 and p_av == 0:
            dec_lvl, dec_tag = "slate", f"🔵 备货锁定待发({p_lk}件)"
            dec_txt = f"国内仓已到货 {p_lk} 件已锁定在备货/装箱发 FBA 流程中"
        elif p_av == 0 and p_lk == 0 and p_pu == 0 and (not is_bom or assemblable_sets == 0):
            need_po_cnt += 1
            bn_buyers = list(dict.fromkeys([c["buyer"] for c in bottleneck_children if c["buyer"]] + ([p_buyer] if p_buyer else [])))
            chase_buyers = bn_buyers
            b_hint = "、".join(bn_buyers) if bn_buyers else "对应采购"
            dec_lvl, dec_tag = "red", "🔴 国内无货且无在采·需下采购"
            if is_bom and bottleneck_children:
                bn_skus = "、".join(c["child_sku"] for c in bottleneck_children[:2])
                dec_txt = f"成品与瓶颈子件({bn_skus})均0库存且0在采，若需补货请联系【{b_hint}】下采购单"
            else:
                dec_txt = f"成品在 {wh} 0现货且0在采，若需补货请联系【{b_hint}】下采购单"
        else:
            dec_lvl, dec_tag = "green", f"🟢 成品现货充足({p_av}件)"
            dec_txt = f"{wh} 国内仓成品已到货可用 {p_av} 件（锁定 {p_lk} 件），可直接安排发 FBA"

        items.append({
            "asin": ch["asin"], "seller_sku": ch["sku"], "variation": ch["variation"],
            "is_hero": ch["is_hero"], "fba_avail": ch["available"], "fba_inbound": ch["inbound_total"],
            "commodity_sku": csku, "yishu_name": p_name, "warehouse": wh, "is_bom": is_bom,
            "parent_total": p_tot, "parent_avail": p_av, "parent_locked": p_lk,
            "parent_purchasing": p_pu, "parent_pending_shelf": p_pend_qty,
            "outsourcing_orders": p_outs[:3], "open_pos": p_pos[:3],
            "buyer": p_buyer, "supplier_code": p_supp, "sibling_whs": sibs,
            "bom_children": bom_children, "assemblable_sets": assemblable_sets,
            "decision_level": dec_lvl, "decision_tag": dec_tag, "decision_text": dec_txt,
            "chase_buyers": chase_buyers,
        })

    return {
        "connected": True,
        "warehouse": wh,
        "snapshot_hour": ymeta.get("snapshot_hour", ""),
        "fetched_at": ymeta.get("fetched_at", ""),
        "summary": {
            "total_skus": len(items),
            "bom_skus": bom_skus,
            "dom_arrived": tot_arrived,
            "dom_avail": tot_avail,
            "dom_locked": tot_locked,
            "dom_purchasing": tot_purch,
            "pending_shelf": tot_pend,
            "can_assemble_skus": can_asm_cnt,
            "in_assembly_skus": in_asm_cnt,
            "need_chase_skus": need_chase_cnt,
            "need_new_po_skus": need_po_cnt,
            "buyers": all_buyers[:8],
        },
        "items": items,
    }


def _load_feishu_pending_rid_map():
    """Map pending Feishu Bitable records -> record_id from latest snapshot so Workbench PUTs in 0.2s."""
    snaps = sorted(glob.glob(os.path.join(DATA_DIR, "feishu_v33_snapshots", "snapshot_*.json")))
    if not snaps:
        return {}
    recs = _load_json(snaps[-1], [])
    out = {}
    for rec in recs:
        fd = rec.get("fields") or {}
        if normalize_status(fd.get("处理状态")) != "待处理":
            continue
        sh, _, pa = parse_product_field(fd.get("产品与店铺"))
        ct = str(fd.get("细分场景") or "").strip()
        obj = str(fd.get("精确对象(活动/子体/货件)") or "").strip()
        if sh and pa and ct:
            out[make_silence_key(sh, pa, ct, obj)] = rec.get("record_id", "")
    return out


def build_workbench_dataset(port=8765, save_cache=True):
    t0 = time.time()
    b1 = _load_json(os.path.join(DATA_DIR, "lingxi_v33_batch1_cards_latest.json"), {})
    b2 = _load_json(os.path.join(DATA_DIR, "lingxi_v33_batch2_search_cards_latest.json"), {})
    b3 = _load_json(os.path.join(DATA_DIR, "lingxi_v33_batch3_ss_cards_latest.json"), {})
    full = _load_json(os.path.join(DATA_DIR, "lingxi_v33_full_cards_latest.json"), {})
    online = _load_json(os.path.join(DATA_DIR, "lingxi_v33_online_products_latest.json"), {})
    prof_data = _load_json(os.path.join(DATA_DIR, "lingxi_product_profiles_latest.json"), {})
    ledger = _load_json(os.path.join(DATA_DIR, "lingxi_v33_action_ledger.json"), {})
    silence = _load_json(os.path.join(DATA_DIR, "lingxi_v33_silence_registry_latest.json"), {})
    exact_idx = _load_json(os.path.join(DATA_DIR, "lingxi_v35_live_exact_index_latest.json"), {})
    ss_cache = _load_json(os.path.join(DATA_DIR, "lingxi_v33_ss_mcp_cache_20261215.json"), {})
    rank_attr = _load_json(os.path.join(DATA_DIR, "lingxi_v35_rank_attribution_cache.json"), {})
    manager_brief = _load_json(os.path.join(DATA_DIR, "lingxi_manager_brief_latest.json"), {})
    yishu_data = _load_json(YISHU_INV_PATH, {})
    multiwin = _load_json(MULTIWIN_PATH, {})
    mw_14_map = multiwin.get("m14") or {}
    mw_30_map = multiwin.get("m30") or {}
    audit_log = load_audit_log(limit=300)
    pending_rid_map = _load_feishu_pending_rid_map()
    fcfg = _load_json(FEISHU_CFG_PATH, {})

    snaps = b1.get("asin_gate_snapshots") or []
    anchor_date = (b1.get("meta") or {}).get("anchor_date") or datetime.now(CST).strftime("%Y-%m-%d")
    valid_parents = {(s["shop_label"], s["parent_asin"]) for s in snaps}

    # Index online child SKUs by (shop_label, parent_asin)
    children_by_parent = defaultdict(list)
    child_to_parent = {}
    parent_image = {}
    for r in online.get("rows") or []:
        sh = r.get("shop_label") or SID_TO_LABEL.get(str(r.get("shop_id") or ""))
        if not sh:
            continue
        pa = str(r.get("parentAsin") or "").strip()
        ca = str(r.get("asin") or "").strip()
        if not pa and (sh, ca) in valid_parents:
            pa = ca
        if not pa or (sh, pa) not in valid_parents:
            continue
        if ca:
            child_to_parent[(sh, ca)] = pa
        im = r.get("inventoryManage") or {}
        img_u = str(im.get("mainImage") or "").strip()
        if img_u and (sh, pa) not in parent_image:
            parent_image[(sh, pa)] = img_u
        inb_w = int(_fnum(im.get("inboundWorking")))
        inb_s = int(_fnum(im.get("inboundShipped")))
        inb_r = int(_fnum(im.get("inboundReceiving")))
        fc_tr = int(_fnum(im.get("reservedTransfer"))) + int(_fnum(im.get("reservedProcessing")))
        age_180 = int(_fnum(im.get("invAge181To270Days"))) + int(_fnum(im.get("invAge271To365Days"))) + int(_fnum(im.get("invAge365PlusDays")))
        children_by_parent[(sh, pa)].append({
            "asin": ca,
            "sku": str(r.get("sku") or ""),
            "commodity_sku": str(im.get("commoditySku") or ""),
            "variation": str(r.get("variationChildStr") or "") or "默认款式",
            "status": str(r.get("onlineStatus") or ""),
            "price": round(_fnum(r.get("listingPrice")), 2),
            "fba_fee": round(_fnum(r.get("fbaFees")), 2),
            "buybox": r.get("buyBoxWinner"),
            "available_raw": int(_fnum(im.get("available"))),
            "fc_transfer": fc_tr,
            "inbound_working": inb_w,
            "inbound_shipped": inb_s,
            "inbound_receiving": inb_r,
            "inbound_total": inb_w + inb_s + inb_r,
            "unfulfillable": int(_fnum(im.get("unfulfillable"))),
            "age_0_90": int(_fnum(im.get("invAge0to90Days"))),
            "age_91_180": int(_fnum(im.get("invAge91To180Days"))),
            "age_180_plus": age_180,
            "avg_cost": round(_fnum(im.get("avgInventoryCost")), 2),
            "image_url": img_u,
            # Phase-2 slots for `yishu-zhongtai` direct domestic warehouse & PO progress integration
            "yishu_arrived": None,
            "yishu_in_procurement": None,
        })

    # Parse live 7d 4-placement campaigns + historical daily archive trends
    camps_by_parent, pl_window_tag = _load_live_placements_by_parent(child_to_parent, valid_parents)
    hist_series = _load_historical_series()

    # Index active action cards + attach Feishu record_id & any Workbench direct feedback
    wb_fb_by_sk = {}
    wb_audit_by_parent = defaultdict(list)
    for ae in audit_log:
        sh_a = ae.get("shop_label") or ""
        pa_a = ae.get("parent_asin") or ""
        if sh_a and pa_a:
            wb_audit_by_parent[(sh_a, pa_a)].append(ae)
        sk_a = ae.get("silence_key")
        if ae.get("kind") == "card_feedback" and sk_a and sk_a not in wb_fb_by_sk:
            wb_fb_by_sk[sk_a] = ae

    cards_by_parent = defaultdict(list)
    all_cards_flat = []
    for c in (full.get("push_queue") or []) + (full.get("backlog_pool") or []):
        cc = dict(c)
        sk_c = make_silence_key(cc.get("shop_label"), cc.get("parent_asin"), cc.get("card_type"), cc.get("target_object"))
        cc["silence_key"] = sk_c
        cc["card_family"] = map_card_category_group(cc.get("card_type") or "")
        cc["feishu_record_id"] = pending_rid_map.get(sk_c, "")
        if sk_c in wb_fb_by_sk:
            ae = wb_fb_by_sk[sk_c]
            cc["wb_feedback"] = {
                "status": ae.get("status"), "operator": ae.get("operator"),
                "action_tags": ae.get("action_tags") or [], "before_after": ae.get("before_after") or "",
                "feedback": ae.get("feedback") or "", "timestamp": ae.get("timestamp") or "",
                "silence_until": ae.get("silence_until") or "", "feishu_synced": bool(ae.get("feishu_synced")),
            }
        cards_by_parent[(cc.get("shop_label"), cc.get("parent_asin"))].append(cc)
        all_cards_flat.append(cc)

    # Index Batch-2 raw terms/roots and Batch-3 rank-drop/opp details
    b2_by_parent = defaultdict(list)
    for c in b2.get("cards") or []:
        b2_by_parent[(c.get("shop_label"), c.get("parent_asin"))].append(c)
    b3_by_parent = defaultdict(list)
    for c in b3.get("cards") or []:
        b3_by_parent[(c.get("shop_label"), c.get("parent_asin"))].append(c)

    # Index active silence keys by (shop_label, parent_asin)
    silenced_by_parent = defaultdict(list)
    for sk, info in (silence.get("silenced_keys") or {}).items():
        if anchor_date < str(info.get("silence_until") or ""):
            parts = sk.split("|")
            if len(parts) >= 2:
                silenced_by_parent[(parts[0], parts[1])].append(info)

    # Index historical action backtest ledger by (shop_label, parent_asin)
    ledger_by_parent = defaultdict(list)
    for rec in (ledger.get("records") or {}).values():
        if not isinstance(rec, dict):
            continue
        sh_l = str(rec.get("shop_label") or "")
        pa_l = str(rec.get("parent_asin") or "")
        if sh_l and pa_l:
            ledger_by_parent[(sh_l, pa_l)].append({
                "record_id": rec.get("record_id", ""),
                "push_date": rec.get("push_date", ""),
                "feedback_date": rec.get("feedback_date", ""),
                "silence_until": rec.get("silence_until", ""),
                "card_type": rec.get("card_type", ""),
                "card_family": rec.get("card_family", ""),
                "owner": rec.get("owner", ""),
                "status": rec.get("status", ""),
                "feedback": rec.get("feedback", ""),
                "target_object": rec.get("target_object", ""),
                "verified_stage": rec.get("verified_stage", ""),
                "verified_date": rec.get("verified_date", ""),
                "verified_grade": rec.get("verified_grade", ""),
                "verified_verdict": rec.get("verified_verdict", ""),
                "verified_delta_text": rec.get("verified_delta_text", ""),
                "verified_summary": rec.get("verified_summary", ""),
                "playbook_tier": rec.get("playbook_tier", ""),
                "verified_sop": rec.get("verified_sop", ""),
            })
    for k in ledger_by_parent:
        ledger_by_parent[k].sort(key=lambda x: (x.get("feedback_date") or "", x.get("push_date") or ""), reverse=True)

    profiles = prof_data.get("profiles") or {}
    live_exact_map = exact_idx.get("exact_kws_by_parent") or {}
    paused_exact_map = exact_idx.get("paused_exact_kws_by_parent") or {}
    ad_impr_map = exact_idx.get("ad_impr_by_parent") or {}

    # Build Master Listing Index + Detailed 360° Objects
    listings_index = []
    listings_detail = {}

    tot_sales_usd = 0.0
    tot_profit_usd = 0.0
    tot_ad_usd = 0.0
    tot_units = 0
    owner_stats = defaultdict(lambda: {"count": 0, "sales_usd": 0.0, "profit_usd": 0.0, "p0_asins": 0, "cards": 0})
    shop_stats = defaultdict(lambda: {"count": 0, "sales_usd": 0.0, "profit_usd": 0.0})
    port_win = {
        w: {
            "units": 0, "sales_usd": 0.0, "profit_usd": 0.0, "ad_usd": 0.0,
            "owner_stats": defaultdict(lambda: {"count": 0, "sales_usd": 0.0, "profit_usd": 0.0, "p0_asins": 0, "cards": 0}),
            "shop_stats": defaultdict(lambda: {"count": 0, "sales_usd": 0.0, "profit_usd": 0.0}),
        }
        for w in ("7d", "14d", "30d")
    }
    stage_counts = Counter()
    quick_counts = Counter()

    for s in snaps:
        sh = s["shop_label"]
        pa = s["parent_asin"]
        ha = s.get("hero_asin") or pa
        key_str = f"{sh}|{pa}"
        smeta = SHOP_META.get(sh, {"mp": "US", "cur": "USD", "sym": "$", "fx": 1.0, "amz_host": "www.amazon.com"})
        mp, sym, fx = smeta["mp"], smeta["sym"], smeta["fx"]

        u7 = int(s.get("units_7d") or 0)
        sales_7d = round(_fnum(s.get("sales_7d")), 2)
        profit_7d = round(_fnum(s.get("profit_7d")), 2)
        ad_7d = round(_fnum(s.get("ad_cost_7d")), 2)
        sales_usd = round(sales_7d * fx, 2)
        profit_usd = round(profit_7d * fx, 2)
        ad_usd = round(ad_7d * fx, 2)
        pr = _fnum(s.get("profit_rate_7d"))
        dos = round(min(999.0, _fnum(s.get("dos"))), 1)

        tot_sales_usd += sales_usd
        tot_profit_usd += profit_usd
        tot_ad_usd += ad_usd
        tot_units += u7

        p_cards = cards_by_parent.get((sh, pa), [])
        p_cards.sort(key=lambda c: (c.get("prio_rank", 9), -_fnum(c.get("est_impact_usd"))))
        p0_cnt = sum(1 for c in p_cards if c.get("priority") == "🔴 P0")
        p1_cnt = sum(1 for c in p_cards if c.get("priority") == "🟡 P1")
        p2_cnt = sum(1 for c in p_cards if c.get("priority") == "🟢 P2")
        has_opp = any(str(c.get("card_type") or "").startswith("机会词") for c in p_cards)
        has_bounce = any(str(c.get("card_type") or "").startswith("复盘整改") for c in p_cards)
        efn_set = set(s.get("efn_mirror_asins") or [])
        efn_qty = int(s.get("efn_mirrored_qty") or 0)
        is_clr = bool(s.get("is_clearance")) or s.get("mission_stage") in ("清库存", "停推/清仓观察")
        is_bleed = (profit_7d < 0 and not is_clr)
        is_low_dos = (0 < dos < 15.0 and u7 >= 3 and not is_clr) or (int(s.get("avail") or 0) == 0 and u7 >= 3 and not is_clr)

        # Resolve image: prefer hero child image -> any child image -> SellerSprite keyword image
        ch_rows = list(children_by_parent.get((sh, pa), []))
        hero_img = ""
        for ch in ch_rows:
            ch["is_hero"] = (ch["asin"] == ha)
            ch["is_efn_mirror"] = (ch["asin"] in efn_set)
            ch["available"] = 0 if ch["is_efn_mirror"] else ch["available_raw"]
            if ch["is_hero"] and ch["image_url"]:
                hero_img = ch["image_url"]
        ch_rows.sort(key=lambda x: (not x["is_hero"], -x["available"], -x["inbound_total"], x["asin"]))
        img_url = hero_img or parent_image.get((sh, pa), "")

        ss_key = f"{mp}|{ha}"
        ss_det = (ss_cache.get("asin_detail") or {}).get(ss_key) or {}
        ss_kw_curr = (ss_cache.get("kw_curr") or {}).get(ss_key) or []
        ss_kw_prev = (ss_cache.get("kw_prev") or {}).get(ss_key) or []
        ss_related = (ss_cache.get("related") or {}).get(ss_key) or []
        if not img_url and ss_kw_curr:
            ma0 = (ss_kw_curr[0].get("matchedAsins") or [{}])[0]
            img_url = str(ma0.get("imageUrl") or "")

        gates = _parse_gate_icons(s.get("gate_summary"))
        hist_t = list(ledger_by_parent.get((sh, pa), []))
        # Prepend fresh Workbench direct feedback / proactive adjustments not yet in daily ledger
        existing_rids = {h.get("record_id") for h in hist_t if h.get("record_id")}
        for ae in wb_audit_by_parent.get((sh, pa), []):
            rid_a = ae.get("feishu_record_id") or ae.get("id")
            if rid_a and rid_a in existing_rids:
                continue
            hist_t.insert(0, {
                "record_id": rid_a,
                "push_date": ae.get("date", ""),
                "feedback_date": ae.get("date", ""),
                "timestamp": ae.get("timestamp", ""),
                "silence_until": ae.get("silence_until", ""),
                "card_type": ae.get("card_type", ""),
                "card_family": "🖥️ 中台直填",
                "owner": ae.get("operator", ""),
                "status": ae.get("status", ""),
                "action_tags": ae.get("action_tags") or [],
                "before_after": ae.get("before_after") or "",
                "feedback": ae.get("formatted_feedback") or ae.get("feedback") or "",
                "target_object": ae.get("target_object", ""),
                "verified_stage": "T+0中台留痕",
                "verified_date": ae.get("date", ""),
                "verified_grade": "⏳ 待T+3验真" if ae.get("kind") != "profile_edit" else "🧬 档案已同步",
                "verified_verdict": "",
                "verified_delta_text": "",
                "verified_summary": f"中台直填留痕（{'已同步飞书' if ae.get('feishu_synced') else '本地已存'}）｜{ae.get('before_after') or ''}",
                "playbook_tier": "",
                "verified_sop": "",
                "source": "workbench",
            })
        win_cnt = sum(1 for h in hist_t if "显著有效" in str(h.get("verified_grade") or ""))
        worse_cnt = sum(1 for h in hist_t if "恶化" in str(h.get("verified_grade") or ""))

        # Build dedicated Yishu-Zhongtai BOM Parent-Child Supply-Chain block
        sc_block = _build_listing_supply_chain(sh, ch_rows, yishu_data, dos, u7)
        sc_sum = sc_block["summary"]
        has_supply_action = bool(
            sc_sum["can_assemble_skus"] > 0
            or sc_sum["need_chase_skus"] > 0
            or (is_low_dos and sc_sum["need_new_po_skus"] > 0)
        )

        # Multi-window 7d / 14d / 30d KPIs for side-by-side comparison
        def _fmt_win(raw_m, fallback_u=0, fallback_s=0.0, fallback_p=0.0, fallback_pr=0.0, fallback_ad=0.0, fallback_tacos=0.0, fallback_cpa=0.0, fallback_cvr=0.0, fallback_nat=0.0):
            if raw_m:
                wu = int(raw_m.get("units") or 0)
                ws = round(_fnum(raw_m.get("sales")), 2)
                wp = round(_fnum(raw_m.get("profit")), 2)
                wpr = round(_fnum(raw_m.get("profit_rate")) * 100.0, 1)
                wad = round(_fnum(raw_m.get("ad_cost")), 2)
                wtac = round(_fnum(raw_m.get("tacos")) * 100.0, 1)
                wcpa = round(_fnum(raw_m.get("cpa")), 2)
                wcvr = round(_fnum(raw_m.get("cvr")) * 100.0, 1)
                wnat = round(_fnum(raw_m.get("nat_share")) * 100.0, 1)
            else:
                wu, ws, wp, wpr, wad, wtac, wcpa, wcvr, wnat = (
                    fallback_u, fallback_s, fallback_p, fallback_pr, fallback_ad,
                    fallback_tacos, fallback_cpa, fallback_cvr, fallback_nat,
                )
            return {
                "units": wu, "sales": ws, "sales_usd": round(ws * fx, 2),
                "profit": wp, "profit_usd": round(wp * fx, 2), "profit_rate": wpr,
                "ad_cost": wad, "ad_usd": round(wad * fx, 2), "tacos": wtac,
                "cpa": wcpa, "cvr": wcvr, "nat_share": wnat,
            }

        win_7_obj = _fmt_win(
            None, u7, sales_7d, profit_7d, round(pr * 100.0, 1), ad_7d,
            round(_fnum(s.get("tacos_7d")) * 100.0, 1), round(_fnum(s.get("cpa_7d")), 2),
            round(_fnum(s.get("order_cvr_7d")) * 100.0, 1), round(_fnum(s.get("nat_share_7d")) * 100.0, 1),
        )
        raw_m14 = s.get("metrics_14d") or mw_14_map.get(key_str)
        raw_m30 = s.get("metrics_30d") or mw_30_map.get(key_str)
        win_14_obj = _fmt_win(raw_m14) if raw_m14 else dict(win_7_obj)
        win_30_obj = _fmt_win(raw_m30) if raw_m30 else dict(win_7_obj)
        windows_map = {"7d": win_7_obj, "14d": win_14_obj, "30d": win_30_obj}

        # Portfolio stats accumulation (all 3 windows!)
        ow = s.get("owner") or "未分配"
        for wk, wv in windows_map.items():
            pw = port_win[wk]
            pw["units"] += wv["units"]
            pw["sales_usd"] = round(pw["sales_usd"] + wv["sales_usd"], 2)
            pw["profit_usd"] = round(pw["profit_usd"] + wv["profit_usd"], 2)
            pw["ad_usd"] = round(pw["ad_usd"] + wv["ad_usd"], 2)
            pw["owner_stats"][ow]["count"] += 1
            pw["owner_stats"][ow]["sales_usd"] = round(pw["owner_stats"][ow]["sales_usd"] + wv["sales_usd"], 2)
            pw["owner_stats"][ow]["profit_usd"] = round(pw["owner_stats"][ow]["profit_usd"] + wv["profit_usd"], 2)
            pw["owner_stats"][ow]["cards"] += len(p_cards)
            if p0_cnt > 0:
                pw["owner_stats"][ow]["p0_asins"] += 1
            pw["shop_stats"][sh]["count"] += 1
            pw["shop_stats"][sh]["sales_usd"] = round(pw["shop_stats"][sh]["sales_usd"] + wv["sales_usd"], 2)
            pw["shop_stats"][sh]["profit_usd"] = round(pw["shop_stats"][sh]["profit_usd"] + wv["profit_usd"], 2)

        owner_stats[ow]["count"] += 1
        owner_stats[ow]["sales_usd"] = round(owner_stats[ow]["sales_usd"] + sales_usd, 2)
        owner_stats[ow]["profit_usd"] = round(owner_stats[ow]["profit_usd"] + profit_usd, 2)
        owner_stats[ow]["cards"] += len(p_cards)
        if p0_cnt > 0:
            owner_stats[ow]["p0_asins"] += 1

        shop_stats[sh]["count"] += 1
        shop_stats[sh]["sales_usd"] = round(shop_stats[sh]["sales_usd"] + sales_usd, 2)
        shop_stats[sh]["profit_usd"] = round(shop_stats[sh]["profit_usd"] + profit_usd, 2)
        stage_counts[s.get("mission_stage") or "其他"] += 1

        quick_counts["all"] += 1
        if p0_cnt > 0:
            quick_counts["p0"] += 1
        if is_bleed:
            quick_counts["bleed"] += 1
        if is_low_dos:
            quick_counts["low_dos"] += 1
        if has_opp:
            quick_counts["opp"] += 1
        if efn_qty > 0:
            quick_counts["efn"] += 1
        if has_bounce or worse_cnt > 0:
            quick_counts["review"] += 1
        if is_clr:
            quick_counts["clearance"] += 1
        if s.get("owner_uncertain"):
            quick_counts["uncertain"] += 1
        if has_supply_action:
            quick_counts["supply_action"] += 1

        # Build organic keywords comparison table (MONTH vs LAST_30_DAYS)
        live_ex_list = live_exact_map.get(key_str) or []
        paused_ex_list = paused_exact_map.get(key_str) or []
        live_ex_set = set(live_ex_list)
        paused_ex_set = set(paused_ex_list)
        impr_lookup = ad_impr_map.get(key_str) or {}

        prev_rank_map = {}
        for it in ss_kw_prev:
            kw_p = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
            ma = (it.get("matchedAsins") or [{}])[0]
            rk = it.get("bestRank") or ma.get("rank")
            if kw_p and rk:
                prev_rank_map[kw_p] = int(rk)

        kw_table = []
        seen_kw = set()
        for it in ss_kw_curr:
            kw_c = re.sub(r"\s+", " ", str(it.get("keyword") or "").strip().lower())
            if not kw_c or kw_c in seen_kw:
                continue
            seen_kw.add(kw_c)
            ma = (it.get("matchedAsins") or [{}])[0]
            rk_c = it.get("bestRank") or ma.get("rank")
            rk_c = int(rk_c) if rk_c else None
            rk_p = prev_rank_map.get(kw_c)
            ad_rk = it.get("bestAdRank") or ma.get("adRank")
            kw_table.append({
                "keyword": kw_c,
                "vol": int(_fnum(it.get("searchVolume") or ma.get("searchVolume"))),
                "share": round(_fnum(it.get("trafficShare") or ma.get("trafficShare")) * 100.0, 1),
                "prev_rank": rk_p,
                "curr_rank": rk_c,
                "delta": (rk_c - rk_p) if (rk_c is not None and rk_p is not None) else None,
                "ad_rank": int(ad_rk) if ad_rk else None,
                "bid": round(_fnum(it.get("bid")), 2),
                "purchase_rate": round(_fnum(ma.get("purchaseRate")) * 100.0, 2),
                "impr_14d": int(impr_lookup.get(kw_c, 0)),
                "exact_status": "live" if kw_c in live_ex_set else ("paused" if kw_c in paused_ex_set else "none"),
            })
        kw_table.sort(key=lambda x: (-x["share"], -x["vol"]))

        # Build competitors comparison table
        our_price = round(_fnum(ss_det.get("price")) or (ch_rows[0]["price"] if ch_rows else 0.0), 2)
        our_title = str(ss_det.get("title") or s.get("live_title") or s["short_name"])
        our_pack, _ = _extract_pack_count(our_title)
        our_unit_p = round(our_price / our_pack, 2) if our_price > 0 else 0.0

        prof = profiles.get(key_str) or {}
        pinned_comps = set(prof.get("pinned_comp_asins") or [])
        comp_table = []
        for rc in ss_related:
            ca_c = str(rc.get("asin") or "").strip().upper()
            cb = str(rc.get("brand") or "").strip()
            if not ca_c or cb.lower() in {"gemqueen", "musecloud", "bootmoon", "lingxi"}:
                continue
            cp = round(_fnum(rc.get("price")), 2)
            ctit = str(rc.get("title") or "")
            cpack, _ = _extract_pack_count(ctit)
            cunit = round(cp / cpack, 2) if cp > 0 else 0.0
            comp_table.append({
                "asin": ca_c,
                "brand": cb[:18] or "竞品",
                "title": ctit[:85],
                "price": cp,
                "pack": cpack,
                "unit_price": cunit,
                "monthly_sales": int(_fnum(rc.get("monthlySales"))),
                "rating": round(_fnum(rc.get("rating")), 1),
                "reviews": int(_fnum(rc.get("reviewCount"))),
                "is_pinned": ca_c in pinned_comps,
                "relations": rc.get("relations") or [],
            })
        comp_table.sort(key=lambda x: (not x["is_pinned"], -x["monthly_sales"]))
        unit_prices_valid = [c["unit_price"] for c in comp_table[:6] if c["unit_price"] > 0]
        comp_unit_med = round(statistics.median(unit_prices_valid), 2) if unit_prices_valid else 0.0

        # Extract rank-drop root cause attribution (if any Batch-3 rank card exists)
        rank_cards_b3 = [c for c in b3_by_parent.get((sh, pa), []) if str(c.get("card_type") or "").startswith("核心词自然位")]
        rank_attribution_data = []
        for rcard in rank_cards_b3:
            rca = rcard.get("root_cause_attribution") or {}
            pkw = rca.get("primary_kw") or ""
            kw_top_asins = ((rank_attr.get("kw_asins") or {}).get(f"{mp}|{pkw}") or [])[:6] if pkw else []
            rank_attribution_data.append({
                "priority": rcard.get("priority"),
                "verdict": rca.get("verdict") or "",
                "primary_kw": pkw,
                "kw_mom_pct": rca.get("kw_mom_pct"),
                "kw_yoy_pct": rca.get("kw_yoy_pct"),
                "comp_unit_med": rca.get("comp_unit_med"),
                "our_unit_price": rca.get("our_unit_price"),
                "strong_new_cnt": rca.get("strong_new_cnt", 0),
                "trigger_evidence": rcard.get("trigger_evidence", ""),
                "single_action": rcard.get("single_action", ""),
                "top_kw_asins": [
                    {
                        "asin": str(x.get("asin") or ""), "brand": str(x.get("brand") or "")[:14],
                        "price": round(_fnum(x.get("price")), 2), "avg_price": round(_fnum(x.get("averagePrice")), 2),
                        "coupon": str(x.get("coupon") or ""), "monthly_sales": int(_fnum(x.get("monthlySales"))),
                        "sales_growth": round(_fnum(x.get("salesGrowth")), 1), "avail_date": str(x.get("availableDate") or "")[:10],
                        "rating": round(_fnum(x.get("rating")), 1), "reviews": int(_fnum(x.get("reviewCount"))),
                    }
                    for x in kw_top_asins
                ],
            })

        # Extract PPC Negations & 4-Track Opportunities for Tab 3
        neg_cards = [c for c in b2_by_parent.get((sh, pa), []) if str(c.get("card_type") or "").startswith("广告否词")]
        opp_cards = [c for c in (b2_by_parent.get((sh, pa), []) + b3_by_parent.get((sh, pa), [])) if str(c.get("card_type") or "").startswith("机会词")]

        listings_index.append({
            "key": key_str,
            "shop_label": sh,
            "marketplace": mp,
            "sym": sym,
            "fx": fx,
            "parent_asin": pa,
            "hero_asin": ha,
            "short_name": s.get("short_name") or pa,
            "live_title": s.get("live_title") or s.get("short_name") or pa,
            "owner": ow,
            "mission_stage": s.get("mission_stage") or "",
            "is_clearance": is_clr,
            "auto_enrolled": bool(s.get("auto_enrolled")),
            "owner_uncertain": bool(s.get("owner_uncertain")),
            "image_url": img_url,
            "units_7d": u7,
            "units_prev7d": int(s.get("units_prev7d") or 0),
            "sales_7d": sales_7d,
            "sales_usd": sales_usd,
            "profit_7d": profit_7d,
            "profit_usd": profit_usd,
            "profit_rate_7d": round(pr * 100.0, 1),
            "ad_cost_7d": ad_7d,
            "tacos_7d": round(_fnum(s.get("tacos_7d")) * 100.0, 1),
            "cpa_7d": round(_fnum(s.get("cpa_7d")), 2),
            "pre_ad_gp": round(_fnum(s.get("pre_ad_gp")), 2),
            "order_cvr_7d": round(_fnum(s.get("order_cvr_7d")) * 100.0, 1),
            "nat_share_7d": round(_fnum(s.get("nat_share_7d")) * 100.0, 1),
            "avail": int(s.get("avail") or 0),
            "fc_transfer": int(s.get("fc_transfer") or 0),
            "in_transit": int(s.get("in_transit") or 0),
            "dos": dos,
            "dos_onhand": round(min(999.0, _fnum(s.get("dos_onhand"))), 1),
            "dos_tot": round(min(999.0, _fnum(s.get("dos_tot"))), 1),
            "efn_mirrored_qty": efn_qty,
            "rating_curr": round(_fnum(s.get("rating_curr")), 1),
            "rcnt_curr": int(s.get("rcnt_curr") or 0),
            "ret_rate_30d": round(_fnum(s.get("ret_rate_30d")) * 100.0, 1),
            "ret_30d": int(s.get("ret_30d") or 0),
            "active_coupons": s.get("active_coupons") or [],
            "gates": gates,
            "gate_summary": s.get("gate_summary") or "",
            "card_count": len(p_cards),
            "p0_count": p0_cnt,
            "p1_count": p1_cnt,
            "p2_count": p2_cnt,
            "has_opp": has_opp,
            "has_bounce": has_bounce,
            "is_bleed": is_bleed,
            "is_low_dos": is_low_dos,
            "history_count": len(hist_t),
            "win_count": win_cnt,
            "worse_count": worse_cnt,
            "child_count": len(ch_rows),
            "has_supply_action": has_supply_action,
            "can_assemble_skus": sc_sum["can_assemble_skus"],
            "need_chase_skus": sc_sum["need_chase_skus"],
            "dom_arrived": sc_sum["dom_arrived"],
            "dom_purchasing": sc_sum["dom_purchasing"],
            "windows": windows_map,
        })

        listings_detail[key_str] = {
            "summary": listings_index[-1],
            "amz_url": f"https://{smeta['amz_host']}/dp/{ha}",
            "history_series": hist_series.get((sh, pa), []),
            "cards": p_cards,
            "silenced": silenced_by_parent.get((sh, pa), []),
            "timeline": hist_t,
            "children": ch_rows,
            "supply_chain": sc_block,
            "ads": {
                "placement_window": pl_window_tag,
                "campaigns": camps_by_parent.get((sh, pa), []),
                "negations": neg_cards,
                "opportunities": opp_cards,
                "live_exact_kws": live_ex_list[:80],
                "live_exact_total": len(live_ex_list),
                "paused_exact_kws": paused_ex_list[:80],
                "paused_exact_total": len(paused_ex_list),
            },
            "market": {
                "profile": {
                    "active_colors": prof.get("active_colors") or [],
                    "materials": prof.get("materials") or [],
                    "spec_display": prof.get("spec_display") or "",
                    "auto_excluded_attrs": prof.get("auto_excluded_attrs") or [],
                    "manual_excluded_attrs": prof.get("manual_excluded_attrs") or [],
                    "pinned_core_kws": prof.get("pinned_core_kws") or [],
                    "pinned_comp_asins": prof.get("pinned_comp_asins") or [],
                    "protected_no_neg_kws": prof.get("protected_no_neg_kws") or [],
                    "lifecycle_stage": prof.get("lifecycle_stage") or "",
                    "confirmed_owner": prof.get("confirmed_owner") or "",
                },
                "our_ss": {
                    "price": our_price,
                    "pack": our_pack,
                    "unit_price": our_unit_p,
                    "coupon": str(ss_det.get("coupon") or ""),
                    "monthly_sales": int(_fnum(ss_det.get("monthlySales"))),
                    "rating": round(_fnum(ss_det.get("rating")), 1),
                    "reviews": int(_fnum(ss_det.get("reviewCount"))),
                    "bsr": ss_det.get("bsr") or [],
                },
                "comp_unit_med": comp_unit_med,
                "competitors": comp_table[:10],
                "keywords": kw_table[:15],
                "rank_attribution": rank_attribution_data,
            },
        }

    # Default sort: highest 7d sales USD first
    listings_index.sort(key=lambda x: (-x["sales_usd"], -x["p0_count"], x["parent_asin"]))

    # Enrich flat all_cards list with Listing metadata so the top-level Per-Owner Pending Queue filters instantaneously
    idx_by_key = {x["key"]: x for x in listings_index}
    all_cards_enriched = []
    for c in all_cards_flat:
        k_c = f"{c.get('shop_label', '')}|{c.get('parent_asin', '')}"
        li = idx_by_key.get(k_c) or {}
        ce = dict(c)
        ce["listing_key"] = k_c if k_c in idx_by_key else ""
        ce["image_url"] = li.get("image_url", "")
        ce["short_name"] = li.get("short_name") or c.get("product_name") or c.get("parent_asin", "")
        ce["is_bleed"] = bool(li.get("is_bleed"))
        ce["is_low_dos"] = bool(li.get("is_low_dos"))
        ce["has_supply_action"] = bool(li.get("has_supply_action"))
        ce["efn_mirrored_qty"] = int(li.get("efn_mirrored_qty") or 0)
        ce["is_clearance"] = bool(li.get("is_clearance"))
        ce["has_opp"] = bool(li.get("has_opp"))
        ce["has_bounce"] = bool(li.get("has_bounce"))
        ce["worse_count"] = int(li.get("worse_count") or 0)
        ce["owner_uncertain"] = bool(li.get("owner_uncertain"))
        ce["sales_usd"] = float(li.get("sales_usd") or 0.0)
        all_cards_enriched.append(ce)
    all_cards_enriched.sort(key=lambda c: (0 if c.get("queue") == "主推送队列" else 1, c.get("prio_rank", 9), -_fnum(c.get("est_impact_usd"))))

    # Finalize portfolio 7d/14d/30d rollups
    portfolio_windows = {}
    for wk, pw in port_win.items():
        ts = pw["sales_usd"]
        tp = pw["profit_usd"]
        ta = pw["ad_usd"]
        portfolio_windows[wk] = {
            "total_units": pw["units"],
            "total_sales_usd": round(ts, 2),
            "total_profit_usd": round(tp, 2),
            "net_margin_pct": round((tp / ts * 100.0) if ts > 0 else 0.0, 1),
            "total_ad_usd": round(ta, 2),
            "tacos_pct": round((ta / ts * 100.0) if ts > 0 else 0.0, 1),
            "owner_stats": dict(pw["owner_stats"]),
            "shop_stats": dict(pw["shop_stats"]),
        }

    lan_ip = _detect_lan_ip()
    tid = fcfg.get("v33_table_id", "")
    prof_tid = fcfg.get("v33_profile_table_id", "")
    pb_tid = fcfg.get("v33_playbook_table_id", "")
    prof_vmap = fcfg.get("v33_profile_views") or {}
    vmap = fcfg.get("v33_views") or {}

    win_14d_meta = (b1.get("meta") or {}).get("win_14d") or (multiwin.get("meta") or {}).get("win_14d") or []

    dataset = {
        "meta": {
            "version": "v4.2-Workbench",
            "anchor_date": anchor_date,
            "win_7d": (b1.get("meta") or {}).get("win_7d") or [],
            "win_14d": win_14d_meta,
            "win_30d": (b1.get("meta") or {}).get("win_30d") or (multiwin.get("meta") or {}).get("win_30d") or [],
            "has_multiwindow": bool(mw_14_map or any(s.get("metrics_14d") for s in snaps)),
            "placement_window": pl_window_tag,
            "ss_cache_date": ss_cache.get("refreshed_date", ""),
            "yishu_connected": bool(yishu_data),
            "yishu_snapshot_hour": (yishu_data.get("meta") or {}).get("snapshot_hour", ""),
            "yishu_fetched_at": (yishu_data.get("meta") or {}).get("fetched_at", ""),
            "built_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
            "build_sec": round(time.time() - t0, 2),
            "total_listings": len(listings_index),
            "lan_ip": lan_ip,
            "lan_url": f"http://{lan_ip}:{port}",
            "feishu_urls": {
                "cards_table": f"{BASE_FEISHU_URL}?table={tid}" if tid else BASE_FEISHU_URL,
                "today_done": f"{BASE_FEISHU_URL}?table={tid}&view={vmap.get('✅ 今日已完成反馈', '')}" if tid else BASE_FEISHU_URL,
                "profile_table": f"{BASE_FEISHU_URL}?table={prof_tid}" if prof_tid else BASE_FEISHU_URL,
                "claim_view": f"{BASE_FEISHU_URL}?table={prof_tid}&view={prof_vmap.get('❓ 待确认责任运营(请填写)', '')}" if prof_tid else BASE_FEISHU_URL,
                "playbook_table": f"{BASE_FEISHU_URL}?table={pb_tid}" if pb_tid else BASE_FEISHU_URL,
            },
        },
        "portfolio": {
            "total_listings": len(listings_index),
            "total_units_7d": tot_units,
            "total_sales_usd_7d": round(tot_sales_usd, 2),
            "total_profit_usd_7d": round(tot_profit_usd, 2),
            "net_margin_pct": round((tot_profit_usd / tot_sales_usd * 100.0) if tot_sales_usd > 0 else 0.0, 1),
            "total_ad_usd_7d": round(tot_ad_usd, 2),
            "tacos_pct": round((tot_ad_usd / tot_sales_usd * 100.0) if tot_sales_usd > 0 else 0.0, 1),
            "total_active_cards": (full.get("meta") or {}).get("total_cards", 0),
            "push_queue_cards": (full.get("meta") or {}).get("push_queue_count", 0),
            "silenced_cards": (full.get("meta") or {}).get("silenced_3d_count", 0),
            "owner_stats": dict(owner_stats),
            "shop_stats": dict(shop_stats),
            "stage_counts": dict(stage_counts),
            "quick_counts": dict(quick_counts),
            "windows": portfolio_windows,
        },
        "manager_brief": manager_brief,
        "recent_audit_log": audit_log[:40],
        "all_cards": all_cards_enriched,
        "listings_index": listings_index,
        "listings_detail": listings_detail,
    }

    if save_cache:
        with open(OUT_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(dataset, f, ensure_ascii=False)
    return dataset


if __name__ == "__main__":
    ds = build_workbench_dataset()
    m = ds["meta"]
    p = ds["portfolio"]
    print(f"WORKBENCH_DATA_BUILT in {m['build_sec']}s | anchor={m['anchor_date']} | listings={m['total_listings']} | LAN={m['lan_url']}")
    print(f"  7d Portfolio: Sales=${p['total_sales_usd_7d']:,.0f} | Profit=${p['total_profit_usd_7d']:,.0f} ({p['net_margin_pct']}%) | Ad=${p['total_ad_usd_7d']:,.0f} (TACOS {p['tacos_pct']}%)")
    print(f"  Quick Counts: {p['quick_counts']}")
    sample_k = ds["listings_index"][0]["key"]
    sd = ds["listings_detail"][sample_k]
    print(f"  Top Listing Sample [{sample_k}]: hist={len(sd['history_series'])}d | children={len(sd['children'])} | camps={len(sd['ads']['campaigns'])} | cards={len(sd['cards'])} | timeline={len(sd['timeline'])} | comps={len(sd['market']['competitors'])} | kws={len(sd['market']['keywords'])}")
