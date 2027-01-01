# -*- coding: utf-8 -*-
"""
Lingxi (灵犀) v4.1 — Yishu-Zhongtai (易数中台) Supply-Chain & BOM Inventory Puller
===================================================================================
Pulls live hourly-snapshot supply-chain data strictly isolated to Lingxi's 4 domestic
warehouses (`a-us-xy`, `a-us-qj`, `a-us-mj`, `a-eu-lj`):
  1) `list_assembly_materials`  : Parent SKU -> BOM Child SKUs (ratio, loss_rate)
  2) `list_inventory`           : Domestic warehouse arrived (`total_quantity` = `available` + `locked`)
                                  & in-procurement (`purchasing_quantity` + `ontheway_qty_process`)
                                  for BOTH finished Parent SKUs AND all BOM Child SKUs
  3) `list_outsourcing_orders`  : Active (in-progress) assembly/outsourcing orders per parent SKU
  4) `list_procurement_progress`: Signed/arrived-at-dock goods pending QC/shelving
  5) `order.list_orders`        : Open Purchase Orders -> exact `buyer` (采购员), `purchase_order_no`,
                                  `supplier_code`, `status`, `create_time`, `abnormal_type`
  6) `list_products`            : Product Chinese short name & `preferred_supplier_code` for SKUs + BOM children

Outputs:
  `data/lingxi_exclusive/lingxi_yishu_inventory_latest.json`
  `data/lingxi_exclusive/lingxi_yishu_buyer_cache.json` (persistent SKU->buyer memory)

Zero hardcoded secrets: reads URL + Authorization dynamically from `~/.gemini/config/mcp_config.json`.
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TOOLS_DIR)
LINGXI_DATA_DIR = os.path.join(REPO_ROOT, "data", "lingxi_exclusive")
MCP_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".gemini", "config", "mcp_config.json")
ONLINE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_v33_online_products_latest.json")
OUT_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_yishu_inventory_latest.json")
BUYER_CACHE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_yishu_buyer_cache.json")
STATIC_CACHE_JSON = os.path.join(LINGXI_DATA_DIR, "lingxi_yishu_static_cache.json")

CST = timezone(timedelta(hours=8))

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
LINGXI_WAREHOUSES = ["a-us-xy", "a-us-qj", "a-us-mj", "a-eu-lj"]


def _fnum(v, d=0.0):
    if v is None or v == "":
        return d
    try:
        return float(v)
    except Exception:
        return d


def _fint(v, d=0):
    return int(round(_fnum(v, d)))


class YishuMcpClient:
    def __init__(self):
        cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8-sig"))
        ys = (cfg.get("mcpServers") or {}).get("yishu-zhongtai")
        if not ys:
            raise RuntimeError("`yishu-zhongtai` not found in ~/.gemini/config/mcp_config.json")
        self.url = ys.get("serverUrl") or ys.get("url")
        self.headers = dict(ys.get("headers") or {})
        self.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        })
        self._rid = 0

    def call_tool(self, name, arguments, retries=3):
        self._rid += 1
        rid = self._rid
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }).encode("utf-8")
        last_err = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(self.url, data=payload, headers=self.headers, method="POST")
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                parsed = None
                for line in raw.splitlines():
                    if line.startswith("data:"):
                        parsed = json.loads(line[5:].strip())
                        break
                if parsed is None:
                    parsed = json.loads(raw)
                if "error" in parsed:
                    raise RuntimeError(f"MCP error on {name}: {parsed['error']}")
                res = parsed.get("result") or {}
                if res.get("isError"):
                    txt = (res.get("content") or [{}])[0].get("text", "")
                    raise RuntimeError(f"Tool error on {name}: {txt[:300]}")
                txt = (res.get("content") or [{}])[0].get("text", "{}")
                return json.loads(txt)
            except Exception as e:
                last_err = e
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Yishu MCP {name} failed after {retries} retries: {last_err}")

    def fetch_all_pages(self, tool_name, filters, select_fields=None, sort=None, snapshot_hour=None, max_pages=120):
        # Bulletproof against hourly snapshot rollovers (e.g., 14:59 -> 15:00): restart cleanly from page 1!
        for restart in range(2):
            items = []
            page = 1
            snap_id = None
            snap_hr = snapshot_hour if restart == 0 else None
            expired = False
            while page <= max_pages:
                args = {"filters": filters, "page": page, "page_size": 50}
                if select_fields:
                    args["select_fields"] = select_fields
                if sort:
                    args["sort"] = sort
                if snap_id:
                    args["snapshot_id"] = snap_id
                elif snap_hr:
                    args["snapshot_hour"] = snap_hr
                try:
                    res = self.call_tool(tool_name, args, retries=2)
                except RuntimeError as e:
                    em = str(e)
                    if ("MCP_SNAPSHOT_VERSION_EXPIRED" in em or "version_expired" in em or "hour_unavailable" in em) and restart == 0:
                        expired = True
                        break
                    raise
                if not snap_id and res.get("snapshot_id"):
                    snap_id = res["snapshot_id"]
                if not snap_hr and res.get("snapshot_hour"):
                    snap_hr = res["snapshot_hour"]
                items.extend(res.get("items") or [])
                if not res.get("has_more"):
                    return items, snap_hr
                page += 1
            if not expired:
                return items, snap_hr
        return items, snap_hr


def _parse_sku_codes(raw):
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    s = str(raw).strip()
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except Exception:
            pass
    return [x.strip().strip('"').strip("'") for x in s.replace("，", ",").split(",") if x.strip()]


def pull_all(max_workers=4):
    t0 = time.time()
    client = YishuMcpClient()

    if not os.path.exists(ONLINE_JSON):
        raise FileNotFoundError(f"Missing {ONLINE_JSON}; run Batch 1 first.")
    op = json.load(open(ONLINE_JSON, encoding="utf-8"))

    # Collect all distinct active Lingxi commoditySkus + shop mapping
    parent_cskus = set()
    csku_to_whs = defaultdict(set)
    for r in op.get("rows") or []:
        sh = r.get("shop_label") or ""
        wh = SHOP_TO_YISHU_WH.get(sh)
        cs = str((r.get("inventoryManage") or {}).get("commoditySku") or "").strip()
        if cs and wh:
            parent_cskus.add(cs)
            csku_to_whs[cs].add(wh)

    sorted_parents = sorted(parent_cskus)
    print(f"[Yishu] Active Lingxi parent commoditySkus: {len(sorted_parents)}", flush=True)

    # 1. Pull Inventory for ALL 4 Lingxi warehouses in parallel (4 threads, 1 per warehouse)
    inv_by_wh_sku = {}
    snapshot_hour = None

    def _pull_wh_inv(wh):
        return wh, client.fetch_all_pages(
            "list_inventory",
            filters=[{"field": "warehouse", "op": "eq", "value": wh}],
            select_fields=[
                "sku", "warehouse", "total_quantity", "available_quantity",
                "locked_quantity", "unshipped_quantity", "purchasing_quantity", "ontheway_qty_process",
            ],
        )

    with ThreadPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(_pull_wh_inv, w) for w in LINGXI_WAREHOUSES]):
            wh, (rows, sh_hr) = fut.result()
            if sh_hr and not snapshot_hour:
                snapshot_hour = sh_hr
            for it in rows:
                sku = str(it.get("sku") or "").strip()
                if not sku:
                    continue
                k = f"{wh}|{sku}"
                cur = inv_by_wh_sku.get(k) or {
                    "warehouse": wh, "sku": sku,
                    "total_qty": 0, "available_qty": 0, "locked_qty": 0,
                    "unshipped_qty": 0, "purchasing_qty": 0, "process_ontheway_qty": 0,
                }
                cur["total_qty"] += _fint(it.get("total_quantity"))
                cur["available_qty"] += _fint(it.get("available_quantity"))
                cur["locked_qty"] += _fint(it.get("locked_quantity"))
                cur["unshipped_qty"] += _fint(it.get("unshipped_quantity"))
                cur["purchasing_qty"] += _fint(it.get("purchasing_quantity"))
                cur["process_ontheway_qty"] += _fint(it.get("ontheway_qty_process"))
                inv_by_wh_sku[k] = cur

    print(f"[Yishu] Step 1 Inventory pulled: {len(inv_by_wh_sku)} (wh,sku) rows | snapshot_hour={snapshot_hour} | {time.time()-t0:.1f}s", flush=True)

    # Load incremental static cache for BOM & Products (7-day TTL; refreshes only missing SKUs on daily runs!)
    static_cache = {"updated_date": "", "bom": {}, "products": {}}
    if os.path.exists(STATIC_CACHE_JSON):
        try:
            sc = json.load(open(STATIC_CACHE_JSON, encoding="utf-8"))
            age_ok = False
            if sc.get("updated_date"):
                d0 = datetime.strptime(sc["updated_date"], "%Y-%m-%d").date()
                age_ok = (datetime.now(CST).date() - d0).days < 7
            if age_ok:
                static_cache = sc
        except Exception:
            pass

    # 2. Pull BOM relationships (`list_assembly_materials`) in parallel batches of 50 (incremental over cache!)
    bom_map = defaultdict(list)
    cached_bom = static_cache.get("bom") or {}
    missing_bom_parents = []
    for ps in sorted_parents:
        if ps in cached_bom:
            bom_map[ps] = list(cached_bom[ps])
        else:
            missing_bom_parents.append(ps)

    def _pull_bom_batch(batch):
        rows, _ = client.fetch_all_pages(
            "list_assembly_materials",
            filters=[{"field": "parent_sku", "op": "in", "value": batch}],
            select_fields=["parent_sku", "child_sku", "ratio", "loss_rate"],
        )
        return batch, rows

    if missing_bom_parents:
        batches = [missing_bom_parents[i:i + 50] for i in range(0, len(missing_bom_parents), 50)]
        with ThreadPoolExecutor(max_workers=max(6, max_workers)) as ex:
            for fut in as_completed([ex.submit(_pull_bom_batch, b) for b in batches]):
                batch, rows = fut.result()
                for ps in batch:
                    cached_bom.setdefault(ps, [])
                for it in rows:
                    ps = str(it.get("parent_sku") or "").strip()
                    cs = str(it.get("child_sku") or "").strip()
                    if ps and cs:
                        bom_map[ps].append({
                            "child_sku": cs,
                            "ratio": round(_fnum(it.get("ratio"), 1.0), 4),
                            "loss_rate": round(_fnum(it.get("loss_rate"), 0.0), 2),
                        })

    # Deduplicate BOM rows & collect all BOM child SKUs
    bom_child_skus = set()
    clean_bom = {}
    for ps in sorted_parents:
        seen = {}
        for x in bom_map.get(ps) or []:
            seen[x["child_sku"]] = x
            bom_child_skus.add(x["child_sku"])
        vals = sorted(seen.values(), key=lambda z: z["child_sku"])
        cached_bom[ps] = vals
        if vals:
            clean_bom[ps] = vals
    bom_map = clean_bom

    print(f"[Yishu] Step 2 BOM ready: {len(bom_map)} BOM parents (queried {len(missing_bom_parents)} new) -> {len(bom_child_skus)} distinct child SKUs | {time.time()-t0:.1f}s", flush=True)

    # 3 & 4. Pull Active Outsourcing/Assembly Orders + Pending-Shelf Arrivals (2 fast calls)
    out_rows, _ = client.fetch_all_pages(
        "list_outsourcing_orders",
        filters=[
            {"field": "warehouse", "op": "in", "value": LINGXI_WAREHOUSES},
            {"field": "document_status", "op": "ne", "value": "已完成"},
            {"field": "document_status", "op": "ne", "value": "已作废"},
        ],
        select_fields=[
            "processing_order_no", "created_at", "document_status", "parent_sku",
            "processing_quantity", "warehouse", "signed_quantity", "shelved_quantity",
        ],
        sort=[{"field": "created_at", "direction": "desc"}],
    )
    outsourcing_by_wh_sku = defaultdict(list)
    for it in out_rows:
        wh = str(it.get("warehouse") or "").strip()
        ps = str(it.get("parent_sku") or "").strip()
        if wh and ps:
            outsourcing_by_wh_sku[f"{wh}|{ps}"].append({
                "order_no": it.get("processing_order_no") or "",
                "status": it.get("document_status") or "",
                "qty": _fint(it.get("processing_quantity")),
                "signed_qty": _fint(it.get("signed_quantity")),
                "shelved_qty": _fint(it.get("shelved_quantity")),
                "created_at": str(it.get("created_at") or "")[:16],
            })

    pend_rows, _ = client.fetch_all_pages(
        "list_procurement_progress",
        filters=[
            {"field": "warehouse", "op": "in", "value": LINGXI_WAREHOUSES},
            {"field": "shelf_completed_at", "op": "is_null", "value": True},
        ],
        select_fields=[
            "sku", "warehouse", "purchase_order_no", "supplier_code",
            "sign_received_quantity", "shelved_quantity", "qc_status", "qc_user", "sign_received_at",
        ],
    )
    pending_shelf_by_wh_sku = defaultdict(list)
    for it in pend_rows:
        if str(it.get("qc_status") or "") == "作废":
            continue
        wh = str(it.get("warehouse") or "").strip()
        sku = str(it.get("sku") or "").strip()
        sq = _fint(it.get("sign_received_quantity")) - _fint(it.get("shelved_quantity"))
        if wh and sku and sq > 0:
            pending_shelf_by_wh_sku[f"{wh}|{sku}"].append({
                "qty": sq,
                "po_no": it.get("purchase_order_no") or "",
                "supplier_code": it.get("supplier_code") or "",
                "qc_status": it.get("qc_status") or "待质检",
                "qc_user": it.get("qc_user") or "",
                "signed_at": str(it.get("sign_received_at") or "")[:16],
            })

    print(f"[Yishu] Step 3-4 Outsourcing={len(out_rows)} | PendingShelf={len(pend_rows)} | {time.time()-t0:.1f}s", flush=True)

    # 5. Pull Open Purchase Orders across XDC/PTC/GGC/Lingxi warehouses -> match to our relevant SKUs (parents + BOM children)
    all_relevant_skus = parent_cskus | bom_child_skus
    open_pos_by_sku = defaultdict(list)

    def _pull_open_pos_wh(wh_filter_val, is_in=False):
        flts = [
            {"field": "warehouse", "op": "in" if is_in else "eq", "value": wh_filter_val},
            {"field": "status", "op": "ne", "value": "已完成"},
            {"field": "status", "op": "ne", "value": "已作废"},
            {"field": "status", "op": "ne", "value": "已取消"},
        ]
        rows, _ = client.fetch_all_pages(
            "order.list_orders",
            filters=flts,
            select_fields=[
                "purchase_order_no", "buyer", "supplier_code", "warehouse",
                "status", "create_time", "purchase_quantity", "sku_codes", "abnormal_type",
            ],
            sort=[{"field": "create_time", "direction": "desc"}],
            max_pages=80,
        )
        return rows

    po_tasks = [("XDC", False), ("PTC", False), ("GGC", False), (LINGXI_WAREHOUSES, True)]
    total_po_scanned = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(_pull_open_pos_wh, w, is_in) for w, is_in in po_tasks]):
            for po in fut.result():
                total_po_scanned += 1
                codes = _parse_sku_codes(po.get("sku_codes"))
                matched = [c for c in codes if c in all_relevant_skus]
                if not matched:
                    continue
                rec = {
                    "po_no": po.get("purchase_order_no") or "",
                    "buyer": po.get("buyer") or "",
                    "supplier_code": po.get("supplier_code") or "",
                    "warehouse": po.get("warehouse") or "",
                    "status": po.get("status") or "",
                    "create_time": str(po.get("create_time") or "")[:10],
                    "qty": _fint(po.get("purchase_quantity")),
                    "abnormal": po.get("abnormal_type") or "",
                }
                for sku in matched:
                    open_pos_by_sku[sku].append(rec)

    # Sort each SKU's open POs newest first & cap top 5
    for sku in list(open_pos_by_sku.keys()):
        seen_po = {}
        for x in open_pos_by_sku[sku]:
            seen_po[x["po_no"]] = x
        open_pos_by_sku[sku] = sorted(seen_po.values(), key=lambda z: z["create_time"], reverse=True)[:5]

    print(f"[Yishu] Step 5 Open POs scanned={total_po_scanned} | matched_skus={len(open_pos_by_sku)} | {time.time()-t0:.1f}s", flush=True)

    # Load/update persistent SKU -> last_known_buyer cache (so even 0-open-PO SKUs retain known buyer!)
    buyer_cache = {}
    if os.path.exists(BUYER_CACHE_JSON):
        try:
            buyer_cache = json.load(open(BUYER_CACHE_JSON, encoding="utf-8"))
        except Exception:
            buyer_cache = {}
    for sku, polist in open_pos_by_sku.items():
        if polist and polist[0].get("buyer"):
            buyer_cache[sku] = {
                "buyer": polist[0]["buyer"],
                "supplier_code": polist[0].get("supplier_code") or "",
                "last_po_no": polist[0].get("po_no") or "",
                "last_po_date": polist[0].get("create_time") or "",
            }

    # 6. Pull product names & preferred suppliers (`list_products`) incrementally over static cache
    prod_info = dict(static_cache.get("products") or {})
    all_skus_sorted = sorted(all_relevant_skus)
    missing_prod_skus = [s for s in all_skus_sorted if s not in prod_info]

    def _pull_prod_batch(batch):
        rows, _ = client.fetch_all_pages(
            "list_products",
            filters=[{"field": "sku", "op": "in", "value": batch}],
            select_fields=["sku", "product_name", "preferred_supplier_code", "developer_name", "manager_name"],
        )
        return rows

    if missing_prod_skus:
        prod_batches = [missing_prod_skus[i:i + 50] for i in range(0, len(missing_prod_skus), 50)]
        with ThreadPoolExecutor(max_workers=max(6, max_workers)) as ex:
            for fut in as_completed([ex.submit(_pull_prod_batch, b) for b in prod_batches]):
                for it in fut.result():
                    s = str(it.get("sku") or "").strip()
                    if s:
                        prod_info[s] = {
                            "name": str(it.get("product_name") or "").strip()[:60],
                            "supplier_code": str(it.get("preferred_supplier_code") or "").strip(),
                            "developer": str(it.get("developer_name") or "").strip(),
                            "manager": str(it.get("manager_name") or "").strip(),
                        }

    print(f"[Yishu] Step 6 Products ready={len(prod_info)} (queried {len(missing_prod_skus)} new) | {time.time()-t0:.1f}s", flush=True)

    # Save static cache & buyer cache
    with open(STATIC_CACHE_JSON, "w", encoding="utf-8") as f:
        json.dump({
            "updated_date": static_cache.get("updated_date") or datetime.now(CST).strftime("%Y-%m-%d"),
            "bom": cached_bom,
            "products": prod_info,
        }, f, ensure_ascii=False)
    with open(BUYER_CACHE_JSON, "w", encoding="utf-8") as f:
        json.dump(buyer_cache, f, ensure_ascii=False, indent=1)

    # Compute sibling warehouse stock for cross-warehouse visibility (strictly within Lingxi's 4 warehouses only!)
    sibling_stock_by_sku = defaultdict(dict)
    for k, rec in inv_by_wh_sku.items():
        if rec["total_qty"] > 0 or rec["purchasing_qty"] > 0:
            sibling_stock_by_sku[rec["sku"]][rec["warehouse"]] = {
                "total": rec["total_qty"],
                "avail": rec["available_qty"],
                "locked": rec["locked_qty"],
                "purch": rec["purchasing_qty"] + rec["process_ontheway_qty"],
            }

    out = {
        "meta": {
            "version": "v4.1-YishuSupplyChain",
            "fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
            "snapshot_hour": snapshot_hour or "",
            "warehouses": LINGXI_WAREHOUSES,
            "shop_to_wh": SHOP_TO_YISHU_WH,
            "parent_skus_count": len(sorted_parents),
            "bom_parents_count": len(bom_map),
            "bom_children_count": len(bom_child_skus),
            "inv_rows_count": len(inv_by_wh_sku),
            "active_outsourcing_count": len(out_rows),
            "pending_shelf_count": sum(len(v) for v in pending_shelf_by_wh_sku.values()),
            "matched_open_po_skus": len(open_pos_by_sku),
            "elapsed_sec": round(time.time() - t0, 2),
        },
        "inventory": inv_by_wh_sku,
        "sibling_stock": dict(sibling_stock_by_sku),
        "bom": dict(bom_map),
        "outsourcing": dict(outsourcing_by_wh_sku),
        "pending_shelf": dict(pending_shelf_by_wh_sku),
        "open_pos": dict(open_pos_by_sku),
        "buyer_cache": buyer_cache,
        "products": prod_info,
    }
    os.makedirs(LINGXI_DATA_DIR, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"YISHU_PULL_DONE in {time.time()-t0:.2f}s -> {OUT_JSON}", flush=True)
    print("  META:", out["meta"], flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pull_all(max_workers=args.workers)


if __name__ == "__main__":
    main()
