# -*- coding: utf-8 -*-
"""Dump Sellfox (Lingxi) tool contracts via sf_describe, supporting cursor pagination AND contract_parts assembly. Read-only."""
import hashlib, json, sys, time, urllib.request
from collections import defaultdict

MCP_CONFIG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"
OUT = r"G:\dingfeng-ai-zhongtai\data\lingxi_exclusive\sellfox_contracts_v33.json"

cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8"))["mcpServers"]["sellfox-lingxi"]
URL = cfg.get("serverUrl") or cfg.get("url")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
HEADERS.update(cfg["headers"])


def call(name, arguments, rid=1):
    payload = {"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode("utf-8"), headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8")
    for line in raw.splitlines():
        if line.startswith("data:"):
            obj = json.loads(line[5:].strip())
            return json.loads(obj["result"]["content"][0]["text"])
    obj = json.loads(raw)
    return json.loads(obj["result"]["content"][0]["text"])


def describe(tool_ids):
    out, cursor = {}, None
    parts_buf = defaultdict(list)
    while True:
        args = {"tool_ids": tool_ids, "detail": True}
        if cursor:
            args["cursor"] = cursor
        res = call("sf_describe", args)
        for t in res.get("tools") or []:
            out[t["tool_id"]] = t
        for p in res.get("contract_parts") or []:
            parts_buf[p["tool_id"]].append(p)
        for e in res.get("errors") or []:
            print("ERR", e)
        cursor = res.get("next_cursor")
        if not cursor:
            break
        time.sleep(0.3)
    for tid, plist in parts_buf.items():
        plist.sort(key=lambda x: x.get("part_index", 0))
        joined = "".join(p.get("json_fragment", "") for p in plist)
        expected_sha = plist[0].get("sha256") or plist[0].get("full_sha256")
        actual_sha = hashlib.sha256(joined.encode("utf-8")).hexdigest()
        if expected_sha and expected_sha != actual_sha:
            print("WARN sha mismatch for", tid, expected_sha, actual_sha)
        try:
            out[tid] = json.loads(joined)
        except Exception as ex:
            print("ERR parse assembled", tid, ex, len(joined))
    return out


if __name__ == "__main__":
    ids = sys.argv[1:]
    try:
        existing = json.load(open(OUT, encoding="utf-8"))
    except Exception:
        existing = {}
    for i in range(0, len(ids), 5):
        existing.update(describe(ids[i:i + 5]))
    json.dump(existing, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for tid in ids:
        t = existing.get(tid)
        if not t:
            print("MISSING", tid); continue
        sch = t.get("inputSchema") or {}
        print("=====", tid, t.get("contract_version"))
        print(" required:", sch.get("required"))
        print(" params:", list((sch.get("properties") or {}).keys()))
        of = t.get("output_fields")
        if isinstance(of, list):
            print(" output:", [x if isinstance(x, str) else x.get("name") for x in of][:60])
        elif isinstance(of, dict):
            print(" output:", list(of.keys())[:60])
