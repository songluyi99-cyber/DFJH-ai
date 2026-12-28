# -*- coding: utf-8 -*-
r"""
Clean Streamable-HTTP MCP client for SellerSprite `ss_mcp` using Windows native `curl.exe`
(Schannel strict TLS verification — NEVER disables certificate verification).
Reads credentials strictly from C:\Users\Administrator\.gemini\config\mcp_config.json.
"""
import json
import os
import subprocess
import tempfile
import time

MCP_CONFIG_PATH = r"C:\Users\Administrator\.gemini\config\mcp_config.json"


class SellerSpriteMCPClient:
    def __init__(self, server_name="ss_mcp"):
        cfg = json.load(open(MCP_CONFIG_PATH, encoding="utf-8"))["mcpServers"][server_name]
        self.url = cfg.get("serverUrl") or cfg.get("url")
        self.secret_key = cfg["headers"]["secret-key"]
        self.session_id = None
        self._req_id = 0
        self.total_charged = 0
        self.initialize()

    def _post(self, payload, timeout=45):
        hdr_fd, hdr_path = tempfile.mkstemp(prefix="ss_hdr_", suffix=".txt")
        os.close(hdr_fd)
        try:
            cmd = [
                "curl.exe", "-sS", "-X", "POST", self.url,
                "-D", hdr_path,
                "--max-time", str(timeout),
                "-H", "Content-Type: application/json",
                "-H", "Accept: application/json, text/event-stream",
                "-H", f"secret-key: {self.secret_key}",
            ]
            if self.session_id:
                cmd += ["-H", f"Mcp-Session-Id: {self.session_id}"]
            cmd += ["--data-binary", "@-"]
            proc = subprocess.run(
                cmd,
                input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"curl failed ({proc.returncode}): {proc.stderr.decode('utf-8', 'ignore')}")
            hdr_txt = open(hdr_path, encoding="utf-8", errors="ignore").read()
            for line in hdr_txt.splitlines():
                if line.lower().startswith("mcp-session-id:"):
                    self.session_id = line.split(":", 1)[1].strip()
            raw = proc.stdout.decode("utf-8", errors="ignore")
            parsed = None
            for line in raw.splitlines():
                if line.startswith("data:"):
                    parsed = json.loads(line[5:].strip())
            if parsed is None and raw.strip():
                parsed = json.loads(raw)
            return parsed
        finally:
            if os.path.exists(hdr_path):
                try:
                    os.remove(hdr_path)
                except Exception:
                    pass

    def initialize(self):
        self._req_id += 1
        res = self._post({
            "jsonrpc": "2.0", "id": self._req_id, "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "dingfeng-ai-zhongtai", "version": "3.3"},
            },
        })
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=15)
        except Exception:
            pass
        return res

    def call_tool(self, name, arguments=None, retries=2):
        for attempt in range(retries + 1):
            self._req_id += 1
            time.sleep(0.25)
            res = self._post({
                "jsonrpc": "2.0", "id": self._req_id, "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            })
            if not res:
                if attempt < retries:
                    self.initialize()
                    continue
                return {"error": "empty response"}
            if "error" in res:
                if attempt < retries:
                    time.sleep(0.6)
                    self.initialize()
                    continue
                return res
            result = res.get("result") or {}
            sc = result.get("structuredContent")
            if isinstance(sc, dict):
                billing = sc.get("billing") or {}
                self.total_charged += int(billing.get("chargedUnits") or 0)
                return sc
            content = result.get("content") or []
            out = {}
            for item in content:
                if item.get("type") == "text":
                    try:
                        j = json.loads(item["text"])
                        if isinstance(j, dict):
                            if "billing" in j:
                                self.total_charged += int((j["billing"] or {}).get("chargedUnits") or 0)
                            out.update(j)
                    except Exception:
                        out.setdefault("raw_text", []).append(item["text"])
            return out
        return {"error": "retries exhausted"}


if __name__ == "__main__":
    cli = SellerSpriteMCPClient("ss_mcp")
    q = cli.call_tool("quota_remaining", {})
    print("quota_remaining:", q.get("remainingUnits"), "charged:", cli.total_charged)
    # Minimal 1-ASIN probe for Batch 3 schema & cost check
    kw = cli.call_tool("keyword_asin_list", {"marketplace": "US", "asin": "B0H1R3ML7W", "size": 5})
    print("keyword_asin_list keys:", list(kw.keys()), "charged_so_far:", cli.total_charged)
    items = kw.get("items") or kw.get("data") or []
    if isinstance(items, dict):
        items = items.get("items") or items.get("list") or []
    if isinstance(items, list) and items:
        print("  kw[0]:", json.dumps(items[0], ensure_ascii=False)[:450])
    rel = cli.call_tool("asin_related_list", {"marketplace": "US", "asin": "B0H1R3ML7W", "size": 5})
    print("asin_related_list keys:", list(rel.keys()), "charged_so_far:", cli.total_charged)
    ritems = rel.get("items") or rel.get("data") or []
    if isinstance(ritems, dict):
        ritems = ritems.get("items") or ritems.get("list") or []
    if isinstance(ritems, list) and ritems:
        print("  rel[0]:", json.dumps(ritems[0], ensure_ascii=False)[:450])
    q2 = cli.call_tool("quota_remaining", {})
    print("quota after 2 probe calls:", q2.get("remainingUnits"), "total_charged:", cli.total_charged)
