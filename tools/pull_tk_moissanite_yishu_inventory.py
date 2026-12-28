# -*- coding: utf-8 -*-
"""
Pull live Sellfox child SKU mappings + Yishu Middle-Platform (yishu-zhongtai) warehouse inventory & product specs
for ALL 15 Lingxi (GEMQUEEN) US Moissanite parent ASINs for TikTok Business Line Lead (尹垂安).
Strictly read-only; strictly isolated to Lingxi 48-US & 28-US; zero hardcoded secrets.
"""

import json
import time
import urllib.request
from collections import defaultdict

MCP_CFG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"
ALL_MOISS_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\lingxi_us_all_moissanite_20261215.json"
OUT_JSON = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\tk_15parents_yishu_inventory_20261215.json"

TARGETS = {
    # Original Wave 1 Top 5
    ("48-US", "B0FJMB6LZ1"): ("一期#1-Halo光环耳钉", "一期核心推荐", "56706"),
    ("48-US", "B0DL44G9ZV"): ("一期#2-3对装平背耳钉", "一期核心推荐", "56706"),
    ("48-US", "B0CT52MPGD"): ("一期#3-经典3CT耳钉", "一期核心推荐", "56706"),
    ("48-US", "B0G43SWYCN"): ("一期#4-4.8星叠戴项链", "一期核心推荐", "56706"),
    ("48-US", "B0H8CW9QTC"): ("一期#5-G23钛肚脐环", "一期核心推荐", "56706"),
    # User's 8 additional picks (some overlapped with flat-back/Wave-2)
    ("48-US", "B0H11RGSLX"): ("加测-杠杆扣莫桑耳钉", "加测评估", "56706"),
    ("48-US", "B0G912B9YP"): ("加测-经典莫桑耳钉(B0G9)", "加测评估", "56706"),
    ("48-US", "B0GL244R9P"): ("加测-8件装平背鼻钉/耳钉", "加测评估", "56706"),
    ("48-US", "B0FSDW1ZYB"): ("加测-14K金4CT莫桑耳钉", "加测评估", "56706"),
    ("48-US", "B0H4YXS48D"): ("加测-3mm莫桑网球手链", "加测评估", "56706"),
    ("28-US", "B0HQH6FT1G"): ("加测-F136医用钛平背(0退)", "加测评估", "49440"),
    ("48-US", "B0HJKH8W92"): ("加测-G23钛灰钻肚脐环", "加测评估", "56706"),
    ("28-US", "B0HQH9X9N3"): ("加测-5对装F136钛耳钉套", "加测评估", "49440"),
    # Additional Wave-1B & Wave-2 high-ticket reference
    ("48-US", "B0F9WJ5YW6"): ("并测-单对S925平背耳钉", "平背并测", "56706"),
    ("48-US", "B0HTTCCP2R"): ("二期储备-3mm网球项链", "二期高客单", "56706"),
}

NON_SHIPPABLE_WH_KEYWORDS = ["次品", "样品", "借出", "报废", "残次", "退货暂存", "待检", "问题"]

SF_CONTRACT = "99733119090cf3dcbaabd75271a6244aa3a22b13cab02e640a14be29cf68a157"
SHOPS = {"56706": "48-US", "49440": "28-US"}


def load_mcp_srv(name):
    cfg = json.load(open(MCP_CFG_PATH, encoding="utf-8"))
    srv = cfg["mcpServers"][name]
    url = srv.get("serverUrl") or srv.get("url")
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    headers.update(srv["headers"])
    return url, headers


SF_URL, SF_HDR = load_mcp_srv("sellfox-lingxi")
YS_URL, YS_HDR = load_mcp_srv("yishu-zhongtai")

_rid = 0


def mcp_call(url, headers, tool_name, args, timeout=45):
    global _rid
    _rid += 1
    payload = {"jsonrpc": "2.0", "id": _rid, "method": "tools/call", "params": {"name": tool_name, "arguments": args}}
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    for line in raw.splitlines():
        if line.startswith("data:"):
            obj = json.loads(line[5:].strip())
            txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
            return json.loads(txt) if txt else obj
    obj = json.loads(raw)
    txt = obj.get("result", {}).get("content", [{}])[0].get("text", "")
    return json.loads(txt) if txt else obj


def fnum(v, d=0.0):
    try:
        return float(str(v).replace(",", "").strip()) if v not in (None, "", "--", "-") else d
    except Exception:
        return d


def is_good_warehouse(wh_name):
    w = str(wh_name or "")
    if not w:
        return False
    return not any(k in w for k in NON_SHIPPABLE_WH_KEYWORDS)


def pull_sellfox_children():
    print("[1/3] Pulling all child SKUs for 15 target Moissanite parents from Sellfox MCP...", flush=True)
    children = []
    for sid, sh in SHOPS.items():
        for p in range(1, 16):
            time.sleep(0.28)
            res = mcp_call(SF_URL, SF_HDR, "sf_execute", {
                "tool_id": "get_product_analyze_list",
                "contract_version": SF_CONTRACT,
                "options": {
                    "pagination": "normalized",
                    "product_analysis": {
                        "metrics": ["sevenSaleNum", "saleNum", "salePriceNet", "profitPrice", "adTotalCost", "available", "inTransit", "inboundShipped", "inboundReceiving", "returnRateFba"],
                        "row_fields": ["title", "skuList", "mskuList"],
                    },
                },
                "params": {
                    "shop_id_list": [sid], "dim_type": 1, "sub_type": 0, "merge_asin": False,
                    "start_date": "2026-11-14", "end_date": "2026-12-13",
                    "page_no": p, "page_size": 50,
                    "field_modules": ["PRODUCT_INFO", "PROFIT_INFO", "SALE_INFO", "INVENTORY_INFO", "FBA_INVENTORY_INFO", "REVIEW_PERFORMANCE_INFO", "AD_INFO"],
                },
            })
            if res.get("status") != "complete":
                print(f"  WARN Sellfox {sh} p={p}: {res.get('error_code')}", flush=True)
                break
            dt = res.get("data") or {}
            rows = dt.get("rows") or []
            for r in rows:
                pa = (r.get("parentAsinList") or [""])[0]
                if (sh, pa) not in TARGETS:
                    continue
                ca = (r.get("asinList") or [""])[0]
                skus = [str(x).strip() for x in (r.get("skuList") or []) if str(x).strip()]
                mskus = [str(x).strip() for x in (r.get("mskuList") or []) if str(x).strip()]
                fm = r.get("fieldsMap") or {}
                g = lambda k: fnum((fm.get(k) or {}).get("currValue"))
                u30 = int(g("saleNum"))
                sales30 = round(g("salePriceNet"), 2)
                role_name, group_name, _ = TARGETS[(sh, pa)]
                children.append({
                    "role": role_name, "group": group_name, "shop": sh,
                    "parent_asin": pa, "child_asin": ca,
                    "sku": skus[0] if skus else "", "all_skus": skus,
                    "msku": mskus[0] if mskus else "",
                    "title": str(r.get("title") or ""),
                    "u7": int(g("sevenSaleNum")), "u30": u30, "sales30": sales30,
                    "asp": round(sales30 / u30, 2) if u30 > 0 else 0.0,
                    "fba_avail": int(g("available")),
                    "fba_transit": int(g("inTransit") + g("inboundShipped") + g("inboundReceiving")),
                    "ret30": round(g("returnRateFba"), 2),
                })
            if len(rows) < 50 or p >= int(dt.get("total_pages") or 1):
                break
    print(f"  Mapped {len(children)} child SKUs across {len(set((c['shop'], c['parent_asin']) for c in children))} target parents.", flush=True)
    return children


def pull_yishu_for_skus(sku_list):
    print(f"[2/3] Querying Yishu Middle-Platform (list_inventory & list_products) for {len(sku_list)} unique SKUs...", flush=True)
    inv_by_sku = defaultdict(list)
    prod_by_sku = {}
    snapshot_hour = None

    # Query inventory in batches of 15 SKUs, paginating cleanly (page_size=20 max per Yishu contract!)
    for i in range(0, len(sku_list), 15):
        batch = sku_list[i:i + 15]
        page = 1
        snap_id = None
        while True:
            args = {
                "filters": [{"field": "sku", "op": "in", "value": batch}],
                "page": page,
                "page_size": 20,
            }
            if snapshot_hour:
                args["snapshot_hour"] = snapshot_hour
            if snap_id:
                args["snapshot_id"] = snap_id
            res = mcp_call(YS_URL, YS_HDR, "list_inventory", args)
            if not snapshot_hour and res.get("snapshot_hour"):
                snapshot_hour = res["snapshot_hour"]
            snap_id = res.get("snapshot_id") or snap_id
            items = res.get("items") or []
            for it in items:
                inv_by_sku[str(it.get("sku"))].append(it)
            if not res.get("has_more") or len(items) < 20 or page >= 30:
                break
            page += 1

    # Query products metadata in batches of 20 SKUs using exact same snapshot_hour
    for i in range(0, len(sku_list), 20):
        batch = sku_list[i:i + 20]
        args = {
            "filters": [{"field": "sku", "op": "in", "value": batch}],
            "page": 1,
            "page_size": 20,
        }
        if snapshot_hour:
            args["snapshot_hour"] = snapshot_hour
        res = mcp_call(YS_URL, YS_HDR, "list_products", args)
        for it in res.get("items") or []:
            prod_by_sku[str(it.get("sku"))] = it

    print(f"  Yishu snapshot_hour={snapshot_hour} | inventory SKUs hit={len(inv_by_sku)} | products hit={len(prod_by_sku)}", flush=True)
    return snapshot_hour, inv_by_sku, prod_by_sku


def main():
    children = pull_sellfox_children()
    all_skus = sorted(set(s for c in children for s in c["all_skus"] if s))
    snapshot_hour, inv_by_sku, prod_by_sku = pull_yishu_for_skus(all_skus)

    # Load parent 30d metrics from lingxi_us_all_moissanite_20261215.json
    all_m = json.load(open(ALL_MOISS_JSON, encoding="utf-8"))
    parent_meta = {(m["shop"], m["parent_asin"]): m for m in all_m}

    print("[3/3] Aggregating good-warehouse shippable stock & computing TK dispatch recommendations...", flush=True)
    enriched_children = []
    by_parent = defaultdict(list)

    for c in children:
        sku = c["sku"]
        inv_rows = inv_by_sku.get(sku, [])
        good_avail = 0
        good_total = 0
        good_locked = 0
        good_unshipped = 0
        defective_sample_qty = 0
        purchasing_qty = 0
        ontheway_process = 0
        wh_details = []
        pos_codes = []

        for ir in inv_rows:
            wh = str(ir.get("warehouse") or "")
            av = int(fnum(ir.get("available_quantity")))
            tot = int(fnum(ir.get("total_quantity")))
            lk = int(fnum(ir.get("locked_quantity")))
            unsh = int(fnum(ir.get("unshipped_quantity")))
            pq = int(fnum(ir.get("purchasing_quantity")))
            otw = int(fnum(ir.get("ontheway_qty_process")))
            # Avoid double-counting SKU-level purchasing_quantity across XDC & a-us-xy -> take max!
            purchasing_qty = max(purchasing_qty, pq)
            ontheway_process = max(ontheway_process, otw)

            if is_good_warehouse(wh):
                good_avail += av
                good_total += tot
                good_locked += lk
                good_unshipped += unsh
                if av > 0 or tot > 0:
                    wh_details.append(f"{wh}:{av}可用(锁{lk})")
                    if ir.get("position_code"):
                        pos_codes.append(f"{wh}:{ir['position_code']}")
            else:
                defective_sample_qty += tot

        prod = prod_by_sku.get(sku, {})
        # Recommended Batch-1 TK dispatch qty per child SKU:
        # Leave safe Amazon replenishment buffer if Amazon FBA DoS < 30d; if FBA >= 30d or local stock deep, allocate 40%-60% (capped nicely per SKU for Batch-1 test)
        daily_amz = c["u30"] / 30.0
        fba_dos = (c["fba_avail"] + c["fba_transit"]) / daily_amz if daily_amz > 0.1 else 999.0
        if good_avail <= 0:
            tk_alloc = 0
            alloc_note = "本地良品零库存(有采购在途可等)" if purchasing_qty > 0 else "本地无现货，需先下采"
        elif fba_dos < 25 and good_avail < 150:
            tk_alloc = min(good_avail, max(20, int(good_avail * 0.25)))
            alloc_note = "优先保亚马逊不断货，先调少量测品"
        elif good_avail >= 300:
            tk_alloc = min(300, int(good_avail * 0.50))
            alloc_note = "本地现货充裕，可直接首批调拨发TK海外仓/FBT"
        elif good_avail >= 100:
            tk_alloc = int(good_avail * 0.50)
            alloc_note = "本地有现货，可首批调拨测款"
        else:
            tk_alloc = int(good_avail * 0.50) if good_avail >= 20 else good_avail
            alloc_note = "本地少量现货，可先调做样品/首波测素材"

        ec = dict(c)
        ec.update({
            "yishu_good_avail": good_avail,
            "yishu_good_total": good_total,
            "yishu_good_locked": good_locked,
            "yishu_unshipped": good_unshipped,
            "yishu_purchasing": purchasing_qty,
            "yishu_ontheway_process": ontheway_process,
            "yishu_defective_sample": defective_sample_qty,
            "yishu_warehouses": " ; ".join(wh_details),
            "yishu_positions": " ; ".join(pos_codes[:2]),
            "supplier_code": prod.get("preferred_supplier_code", ""),
            "original_sku": prod.get("original_sku", ""),
            "product_spec_cn": str(prod.get("product_name") or "").replace("\n", " | ")[:180],
            "image_url": prod.get("image_url", ""),
            "fba_dos_incl_transit": round(fba_dos, 1),
            "tk_batch1_suggest_qty": tk_alloc,
            "tk_alloc_note": alloc_note,
        })
        enriched_children.append(ec)
        by_parent[(c["shop"], c["parent_asin"])].append(ec)

    # Summarize all 15 parents
    parent_summaries = []
    for (sh, pa), (role_name, group_name, _) in TARGETS.items():
        pm = parent_meta.get((sh, pa), {})
        chs = sorted(by_parent.get((sh, pa), []), key=lambda x: (-x["yishu_good_avail"], -x["u30"]))
        tot_good_avail = sum(x["yishu_good_avail"] for x in chs)
        tot_good_locked = sum(x["yishu_good_locked"] for x in chs)
        tot_purch = sum(x["yishu_purchasing"] for x in chs)
        tot_def = sum(x["yishu_defective_sample"] for x in chs)
        tot_suggest = sum(x["tk_batch1_suggest_qty"] for x in chs)
        asp = pm.get("asp", 0.0)
        gp = pm.get("pre_ad_gp", 0.0)
        tts_max_cpa = round(gp + asp * 0.08, 2) if asp > 0 else 0.0
        tts_roas = round(asp / tts_max_cpa, 2) if tts_max_cpa > 0 else 99.0
        amz_max_cpa = round(gp + asp * 0.10, 2) if asp > 0 else 0.0
        amz_roas = round(asp / amz_max_cpa, 2) if amz_max_cpa > 0 else 99.0

        parent_summaries.append({
            "role": role_name, "group": group_name, "shop": sh, "parent_asin": pa,
            "title": pm.get("title", ""),
            "sku_count": len(chs),
            "in_stock_sku_count": sum(1 for x in chs if x["yishu_good_avail"] > 0),
            "asp": asp, "u30": pm.get("u30", 0), "sales_30d": pm.get("sales_30d", 0.0),
            "profit_30d": pm.get("profit_30d", 0.0), "profit_rate_30d": pm.get("profit_rate_30d", 0.0),
            "pre_ad_gp": gp, "pre_ad_margin_pct": pm.get("pre_ad_margin_pct", 0.0),
            "tts_max_cpa": tts_max_cpa, "tts_be_roas": tts_roas,
            "amz_max_cpa": amz_max_cpa, "amz_be_roas": amz_roas,
            "cvr_30d": pm.get("cvr_30d", 0.0), "rating": pm.get("rating", 0.0),
            "ret_30d": pm.get("ret_30d_rate", 0.0),
            "fba_avail": pm.get("available", 0), "fba_transit": pm.get("in_transit", 0),
            "yishu_good_avail": tot_good_avail,
            "yishu_good_locked": tot_good_locked,
            "yishu_purchasing": tot_purch,
            "yishu_defective_sample": tot_def,
            "tk_batch1_suggest_total": tot_suggest,
            "top_ready_skus": [
                {"sku": x["sku"], "msku": x["msku"], "child_asin": x["child_asin"], "good_avail": x["yishu_good_avail"], "purch": x["yishu_purchasing"], "u30": x["u30"], "suggest": x["tk_batch1_suggest_qty"], "wh": x["yishu_warehouses"]}
                for x in chs[:5]
            ],
        })

    out = {
        "snapshot_hour": snapshot_hour,
        "generated_at": "2026-12-15",
        "parent_count": len(parent_summaries),
        "child_sku_count": len(enriched_children),
        "parents": parent_summaries,
        "children": enriched_children,
    }
    json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\nSAVED COMPLETE YISHU INVENTORY REPORT -> {OUT_JSON} (snapshot_hour={snapshot_hour})\n")
    print(f"{'角色':22s} | {'父ASIN':10s} | {'ASP':6s} | {'30d销':5s} | {'★':4s} | {'退30d':6s} | {'TTS保本':6s} | {'易数良品可用':8s} | {'易数在采':6s} | {'建议首批调拨':6s}")
    print("-" * 115)
    for p in parent_summaries:
        print(f"{p['role']:22s} | {p['parent_asin']:10s} | ${p['asp']:5.1f} | {p['u30']:5d} | {p['rating']:4.1f} | {p['ret_30d']:5.1f}% | {p['tts_be_roas']:5.2f}x | {p['yishu_good_avail']:10d} | {p['yishu_purchasing']:8d} | {p['tk_batch1_suggest_total']:8d}")


if __name__ == "__main__":
    main()
