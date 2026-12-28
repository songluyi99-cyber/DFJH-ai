# -*- coding: utf-8 -*-
"""Read-only probe of Batch-1 Sellfox endpoints on Lingxi whitelisted shops with auto contract refresh."""
import hashlib, json, time, urllib.request
from collections import defaultdict

MCP_CONFIG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"
CONTRACTS_PATH = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\sellfox_contracts_v33.json"

LINGXI_SHOPS = ["56706", "49440", "56580", "57143", "57140", "57141", "57139", "57142"]
LINGXI_SHOPS_INT = [int(x) for x in LINGXI_SHOPS]

cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8"))["mcpServers"]["sellfox-lingxi"]
URL = cfg.get("serverUrl") or cfg.get("url")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
HEADERS.update(cfg["headers"])
FULL_CONTRACTS = json.load(open(CONTRACTS_PATH, encoding="utf-8"))


def raw_call(name, arguments):
    time.sleep(0.30)
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode("utf-8"), headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8")
    for line in raw.splitlines():
        if line.startswith("data:"):
            obj = json.loads(line[5:].strip())
            return json.loads(obj["result"]["content"][0]["text"])
    obj = json.loads(raw)
    return json.loads(obj["result"]["content"][0]["text"])


def refresh_contract(tool_id):
    cursor = None
    parts_buf = []
    found = None
    while True:
        args = {"tool_ids": [tool_id], "detail": False}
        if cursor:
            args["cursor"] = cursor
        res = raw_call("sf_describe", args)
        for t in res.get("tools") or []:
            if t.get("tool_id") == tool_id:
                found = t
        for p in res.get("contract_parts") or []:
            if p.get("tool_id") == tool_id:
                parts_buf.append(p)
        cursor = res.get("next_cursor")
        if not cursor or found:
            break
    if not found and parts_buf:
        parts_buf.sort(key=lambda x: x.get("part_index", 0))
        found = json.loads("".join(p.get("json_fragment", "") for p in parts_buf))
    if found:
        FULL_CONTRACTS[tool_id] = found
        json.dump(FULL_CONTRACTS, open(CONTRACTS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return found["contract_version"]
    raise RuntimeError(f"Failed to refresh contract for {tool_id}")


def sf_exec(tool_id, params, options=None):
    cv = FULL_CONTRACTS.get(tool_id, {}).get("contract_version") or refresh_contract(tool_id)
    for attempt in range(2):
        args = {"tool_id": tool_id, "contract_version": cv, "params": params}
        if options:
            args["options"] = options
        res = raw_call("sf_execute", args)
        if res.get("error_code") == "CONTRACT_VERSION_MISMATCH" and attempt == 0:
            cv = refresh_contract(tool_id)
            continue
        return res
    return res


def show(label, res, full=False):
    st = res.get("status")
    data = res.get("data")
    print(f"\n=== {label} | status={st} ===", flush=True)
    if st not in ("complete", "success"):
        print("  ERR:", str(res)[:600], flush=True)
        return data
    if isinstance(data, dict):
        rows = data.get("rows") or data.get("itemList") or data.get("list") or data.get("records")
        tot = data.get("total_count") or data.get("totalSize") or data.get("total")
        if isinstance(rows, list):
            print(f"  total={tot}, rows={len(rows)}", flush=True)
            if rows:
                s = json.dumps(rows[0], ensure_ascii=False)
                print("  sample[0]:", s if full else s[:1200], flush=True)
        else:
            s = json.dumps(data, ensure_ascii=False)
            print("  data:", s if full else s[:1200], flush=True)
    else:
        print("  data:", str(data)[:600], flush=True)
    return data


# 1. Reviews (recent 7 days across all 8 Lingxi shops)
show("1. get_review_detail_page_list (7d)", sf_exec("get_review_detail_page_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "start_date": "2026-12-08", "end_date": "2026-12-15", "date_type": "reviewDate"
}))

# 2. Coupons
d_coup = show("2. query_promotion_coupon_page_list", sf_exec("query_promotion_coupon_page_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "start_time": "2026-11-15", "end_time": "2027-01-31"
}))
if isinstance(d_coup, dict) and (d_coup.get("rows") or []):
    aid = d_coup["rows"][0].get("activityId")
    if aid:
        show("2b. query_promotion_coupon_detail", sf_exec("query_promotion_coupon_detail", {"activity_id": str(aid)}), full=True)

# 3. Seckill (BD/LD)
d_sk = show("3. query_promotion_seckill_page_list", sf_exec("query_promotion_seckill_page_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "start_time": "2026-11-15", "end_time": "2027-01-31"
}))
if isinstance(d_sk, dict) and (d_sk.get("rows") or []):
    aid = d_sk["rows"][0].get("activityId")
    if aid:
        show("3b. query_promotion_seckill_detail", sf_exec("query_promotion_seckill_detail", {"activity_id": str(aid)}), full=True)

# 4. VIP / Prime Exclusive Discounts
d_vip = show("4. query_promotion_vip_discount_page_list", sf_exec("query_promotion_vip_discount_page_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "start_time": "2026-11-15", "end_time": "2027-01-31"
}))
if isinstance(d_vip, dict) and (d_vip.get("rows") or []):
    aid = d_vip["rows"][0].get("activityId")
    if aid:
        show("4b. query_promotion_vip_discount_detail", sf_exec("query_promotion_vip_discount_detail", {"activity_id": str(aid)}), full=True)

# 5. Listing change log
show("5. get_product_change_record_list (7d)", sf_exec("get_product_change_record_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "date_type": "createTime", "start_date": "2026-12-08 00:00:00", "end_date": "2026-12-15 23:59:59"
}))

# 6. FBA shipments (active)
show("6. get_fba_shipment_page_list (90d active)", sf_exec("get_fba_shipment_page_list", {
    "page_no": 1, "page_size": 20, "shop_ids": LINGXI_SHOPS,
    "status": ["SHIPPED", "IN_TRANSIT", "DELIVERED", "CHECKED_IN", "RECEIVING"],
    "create_time_start": "2026-09-15 00:00:00", "create_time_end": "2026-12-15 23:59:59"
}))

# 7. Long-term storage fee
show("7. get_amazon_long_term_storage_fee_page_list (60d)", sf_exec("get_amazon_long_term_storage_fee_page_list", {
    "page_no": 1, "page_size": 20, "shop_id_list": LINGXI_SHOPS,
    "start_time": "2026-10-15", "end_time": "2026-12-15"
}))

# 8. Online product page list (sample 28-US, full first row)
show("8. get_online_product_page_list (49440)", sf_exec("get_online_product_page_list", {
    "page_no": 1, "page_size": 3, "shop_id_list": ["49440"]
}), full=True)

# 9. amz_profit_fields (sample 28-US, asin level, shipment caliber, int shop_ids)
show("9. amz_profit_fields (49440 asin 7d)", sf_exec("amz_profit_fields", {
    "shop_ids": [49440], "dimension": "asin", "profit_caliber_type": "shipment",
    "start_date": "2026-12-06", "end_date": "2026-12-12",
    "fields": ["fbaSalesQty", "fbaShipFee", "fbaWeightFee", "fbaShipAdj", "fbaWeightAdj", "storageFee", "longStorageFee", "coupon", "promoDiscount", "grossProfit", "grossProfitRate"],
    "page_no": 1, "page_size": 5
}), full=True)
